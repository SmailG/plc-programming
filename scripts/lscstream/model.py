"""The object graph a parsed stream is made of, and the queries over it.

Classes use identity equality and a shallow repr on purpose: the graph is cyclic and as deep as the
file, so a generated `__eq__` or `__repr__` would recurse over it.
"""

from __future__ import annotations

import collections
from typing import Any, Dict, Iterator, List, Optional, Tuple

SC_WRITE_METHOD = 0x01
SC_SERIALIZABLE = 0x02
SC_EXTERNALIZABLE = 0x04
SC_BLOCK_DATA = 0x08

FIGURE_BASE = "CH.ifa.draw.standard.AbstractFigure"
WIRING_DIAGRAM = "DE.siemens.ad.logo.model.WiringDiagram"
VERSION = "DE.siemens.ad.logo.util.Version"

_MISSING = object()

Field = collections.namedtuple("Field", "type_code name class_name")


class ClassDesc:
    """A class descriptor. `depth` is None until the descriptor is complete (its superclass read)."""

    __slots__ = ("name", "suid", "flags", "fields", "annotation", "super", "depth", "_levels")

    def __init__(self, name: str, suid: int):
        self.name = name
        self.suid = suid
        self.flags = 0
        self.fields: Tuple[Field, ...] = ()
        self.annotation: List[Any] = []
        self.super: Optional["ClassDesc"] = None
        self.depth: Optional[int] = None
        self._levels: Optional[Tuple["ClassDesc", ...]] = None

    def __repr__(self) -> str:
        return "<ClassDesc %s>" % self.name

    def chain(self) -> Iterator["ClassDesc"]:
        """This class, then its superclasses, most derived first. Only meaningful once `depth` is set. Walked on each call and
        kept by nobody: a tuple for each of the classes a file can hold, a hundred long, is gigabytes."""
        cls: Optional[ClassDesc] = self
        while cls is not None:
            yield cls
            cls = cls.super

    def is_a(self, name: str) -> bool:
        return any(cls.name == name for cls in self.chain())

    def data_levels(self) -> Tuple["ClassDesc", ...]:
        """The classes of the chain that write bytes for an instance, in stream order (root first).

        A class with no fields and no write method or external content writes nothing, so it is
        left out: the work and memory of an instance stay bounded by the bytes it was read from.
        An externalizable class writes all of its instance itself, so its superclasses write nothing.
        """
        if self._levels is None:
            chain = (self,) if self.flags & SC_EXTERNALIZABLE else self.chain()
            self._levels = tuple(cls for cls in chain if cls.writes_data())[::-1]
        return self._levels

    def writes_data(self) -> bool:
        if self.flags & SC_SERIALIZABLE:
            return bool(self.fields) or bool(self.flags & SC_WRITE_METHOD)
        return bool(self.flags & SC_EXTERNALIZABLE)


class ClassData:
    """What one class of an instance's chain wrote: its field values and its annotation, if any."""

    __slots__ = ("desc", "values", "annotation")

    def __init__(self, desc: ClassDesc):
        self.desc = desc
        self.values: Dict[str, Any] = {}
        self.annotation: Optional[List[Any]] = None


class Obj:
    """An instance. `data` holds one ClassData per class that wrote bytes, root class first."""

    __slots__ = ("desc", "data")

    def __init__(self, desc: ClassDesc):
        self.desc = desc
        self.data: List[ClassData] = []

    def __repr__(self) -> str:
        return "<Obj %s>" % self.desc.name

    @property
    def class_name(self) -> str:
        return self.desc.name

    def is_a(self, name: str) -> bool:
        """True when the object's class is `name` or extends it."""
        return self.desc.is_a(name)

    def get(self, name: str, declaring: Optional[str] = None, default: Any = _MISSING) -> Any:
        """The value of field `name`, searching from the most derived class up.

        Class names repeat field names down a chain (`serializedDataVersion`), so `declaring` names
        the class that declares the one wanted. A missing field is a KeyError unless `default` is given.
        """
        for level in reversed(self.data):
            if declaring is not None and level.desc.name != declaring:
                continue
            if name in level.values:
                return level.values[name]
        if default is not _MISSING:
            return default
        raise KeyError("%s has no field %r%s" % (self.desc.name, name, "" if declaring is None else " in " + declaring))

    def fields(self) -> Iterator[Tuple[str, str, Any]]:
        """(declaring class, field name, value), root class first."""
        for level in self.data:
            for name, value in level.values.items():
                yield level.desc.name, name, value

    def follow(self, *names: str) -> Any:
        """Follow a path of fields from this object; None as soon as a link is null."""
        value: Any = self
        for name in names:
            if value is None:
                return None
            if not isinstance(value, Obj):
                raise KeyError("cannot read field %r of a %s" % (name, type(value).__name__))
            value = value.get(name)
        return value


class BlockData:
    """A run of raw bytes written between objects (TC_BLOCKDATA)."""

    __slots__ = ("data",)

    def __init__(self, data: bytes):
        self.data = data

    def __repr__(self) -> str:
        return "<BlockData %d bytes>" % len(self.data)


class JArray:
    """An array: `items` is bytes for byte[], otherwise a list."""

    __slots__ = ("desc", "items")

    def __init__(self, desc: ClassDesc, items: Any = None):
        self.desc = desc
        self.items = items

    def __repr__(self) -> str:
        return "<JArray %s>" % self.desc.name


class JEnum:
    __slots__ = ("desc", "name")

    def __init__(self, desc: ClassDesc, name: Optional[str] = None):
        self.desc = desc
        self.name = name

    def __repr__(self) -> str:
        return "<JEnum %s.%s>" % (self.desc.name, self.name)


class ClassRef:
    """A class object (TC_CLASS) used as a value."""

    __slots__ = ("desc",)

    def __init__(self, desc: ClassDesc):
        self.desc = desc

    def __repr__(self) -> str:
        return "<ClassRef %s>" % self.desc.name


class Stream:
    """A parsed plain LSC stream.

    header: the four ints of the first block (saver major, saver minor, a zoom-like value, number of
        figure objects). items: every top-level content after that block. handles: every object the
        stream numbered, in stream order (strings, descriptors, instances, arrays). end_offset: how far
        the parser got; it equals `size` for a stream that parsed. cells: the stored values the parser built (byte_reader.MAX_CELLS bounds it).
    """

    __slots__ = ("header", "items", "handles", "end_offset", "size", "cells")

    def __init__(self, header: Tuple[int, int, int, int], items: List[Any], handles: List[Any], end_offset: int, size: int, cells: int = 0):
        self.header = header
        self.items = items
        self.handles = handles
        self.end_offset = end_offset
        self.size = size
        self.cells = cells

    def objects(self) -> Iterator[Obj]:
        """Every instance in the stream, in the order the stream numbered them."""
        return (h for h in self.handles if isinstance(h, Obj))

    def instances(self, class_name: str, subclasses: bool = True) -> Iterator[Obj]:
        """Instances of `class_name`; with `subclasses`, also of every class that extends it."""
        for obj in self.objects():
            if obj.desc.name == class_name or (subclasses and obj.desc.is_a(class_name)):
                yield obj

    def single(self, class_name: str) -> Obj:
        """The one instance of `class_name` (or a subclass); anything else is a LookupError."""
        found = list(self.instances(class_name))
        if len(found) != 1:
            raise LookupError("expected one %s, found %d" % (class_name, len(found)))
        return found[0]

    def histogram(self) -> "collections.Counter[str]":
        """Instance count per class name."""
        return collections.Counter(obj.desc.name for obj in self.objects())

    def saver_version(self) -> Optional[Obj]:
        """The last `util.Version` in the stream, or None.

        Every save appends a history entry holding the saving program's Version, and the last one
        carried the header's major and minor in every plain sample file (test_lsc_corpus.py checks
        it). An earlier Version can be much older: a file converted from V4 keeps its V4 entries.
        """
        last = None
        for version in self.instances(VERSION):
            last = version
        return last

    def wiring_diagram(self) -> Optional[Obj]:
        """The circuit: the `fWiringDiagram` of the last top-level object (the drawing), or None.

        Do not pick it by class name. A ladder file holds a `WiringDiagramKop` (a subclass, the
        ladder) and can also hold a plain `WiringDiagram` that no drawing refers to, the same circuit as
        function blocks; six of the sample files have both.
        """
        drawing = self.items[-1] if self.items else None
        diagram = drawing.get("fWiringDiagram", default=None) if isinstance(drawing, Obj) else None
        return diagram if isinstance(diagram, Obj) else None

    def hardware_class(self) -> Optional[str]:
        """The class name of the circuit's `fHardware`, or None."""
        diagram = self.wiring_diagram()
        hardware = diagram.get("fHardware", default=None) if diagram is not None else None
        return hardware.class_name if isinstance(hardware, Obj) else None

    def top_level_figures(self) -> List[Obj]:
        """The leading top-level objects that are figures (extend CH.ifa.draw.standard.AbstractFigure)."""
        figures: List[Obj] = []
        for item in self.items:
            if not (isinstance(item, Obj) and item.is_a(FIGURE_BASE)):
                break
            figures.append(item)
        return figures
