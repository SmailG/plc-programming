"""Parse a Java Object Serialization stream (protocol version 5) into the graph in model.py.

Data only: nothing in the input is executed or loaded as a class. The parser is a set of
generators driven by one loop over an explicit stack, so the depth of the input never becomes
Python recursion; a depth cap, a handle cap, a file size cap and a budget on stored values bound the rest. Every read goes
through `ByteReader.take` (byte_reader.py), the one place that checks a length against the bytes left.

Not supported, each failing with a message that names it: TC_RESET, TC_EXCEPTION, proxy class
descriptors, and an externalizable class that does not write block data (protocol version 1).
No sample needed one.
"""

from __future__ import annotations

from typing import Any, Generator, List, Optional, Tuple

from .byte_reader import I32, PRIMITIVES, U8, U16, U32, U64, ByteReader, CellBudget
from .circuit_model import quote_text
from .errors import LscError
from .model import (
    SC_BLOCK_DATA, SC_EXTERNALIZABLE, SC_SERIALIZABLE, SC_WRITE_METHOD, BlockData, ClassData, ClassDesc, ClassRef, Field, JArray,
    JEnum, Obj,
)

MAGIC = b"\xac\xed\x00\x05"
MAX_FILE_BYTES = 16 * 1024 * 1024  # the largest sample is 781,436 bytes
MAX_HANDLES = 250_000            # strings, descriptors, instances and arrays together; the largest sample has 34,591
MAX_NESTING = 50_000             # generators on the explicit stack (memory, not Python recursion); the samples reach 836
MAX_CLASS_CHAIN = 100            # a class and its superclasses (the samples reach 12)
NAME_SHOWN = 60                  # characters of a class name in a message
HANDLE_BASE = 0x7E0000

TC_NULL, TC_REFERENCE, TC_CLASSDESC, TC_OBJECT, TC_STRING, TC_ARRAY, TC_CLASS = range(0x70, 0x77)
TC_BLOCKDATA, TC_ENDBLOCKDATA, TC_RESET, TC_BLOCKDATALONG, TC_EXCEPTION, TC_LONGSTRING, TC_PROXYCLASSDESC, TC_ENUM = range(0x77, 0x7F)
_UNSUPPORTED = {TC_RESET: "TC_RESET", TC_EXCEPTION: "TC_EXCEPTION", TC_PROXYCLASSDESC: "a proxy class descriptor"}

_OBJECT_CODES = "L["
_FIELD_CODES = "".join(PRIMITIVES) + _OBJECT_CODES

_Gen = Generator[Any, Any, Any]


class _Reader(ByteReader):
    def __init__(self, data: bytes, limit: int):
        super().__init__(data, limit)
        self.handles: List[Any] = []

    def add(self, value: Any) -> Any:
        if len(self.handles) >= MAX_HANDLES:
            raise LscError("more than %d objects" % MAX_HANDLES, self.pos)
        self.handles.append(value)
        return value

    def lookup(self, handle: int, at: int) -> Any:
        index = handle - HANDLE_BASE
        if index < 0 or index >= len(self.handles):
            raise LscError("handle 0x%x refers to nothing (%d numbered so far)" % (handle, len(self.handles)), at)
        return self.handles[index]

    def type_string(self) -> str:
        """A string where only a string may stand (a field's class name, an enum constant)."""
        start = self.pos
        tc = self.num(U8)
        if tc == TC_STRING:
            return self.add(self.text(self.num(U16)))
        if tc == TC_LONGSTRING:
            return self.add(self.text(self.num(U64)))
        value = self.lookup(self.num(U32), start) if tc == TC_REFERENCE else None
        if not isinstance(value, str):
            raise LscError("a string was expected (token 0x%02x)" % tc, start)
        return value

    # The generators below yield the sub-parse they need (another generator) and are sent its result.

    def top_level(self) -> _Gen:
        items: List[Any] = []
        while self.pos < self.end:
            self.spend(1, self.pos)
            items.append((yield self.content()))
        return items

    def content(self) -> _Gen:
        tc = self.peek()
        if tc == TC_BLOCKDATA or tc == TC_BLOCKDATALONG:
            self.pos += 1
            start = self.take(self.num(U8) if tc == TC_BLOCKDATA else self.num(I32))
            return BlockData(self.data[start:self.pos])
        return (yield self.object())

    def annotation(self) -> _Gen:
        items: List[Any] = []
        while self.peek() != TC_ENDBLOCKDATA:
            self.spend(1, self.pos)
            items.append((yield self.content()))
        self.pos += 1
        return items

    def object(self) -> _Gen:
        start = self.pos
        tc = self.num(U8)
        if tc == TC_NULL:
            return None
        if tc == TC_REFERENCE:
            return self.lookup(self.num(U32), start)
        if tc == TC_STRING:
            return self.add(self.text(self.num(U16)))
        if tc == TC_LONGSTRING:
            return self.add(self.text(self.num(U64)))
        if tc == TC_CLASSDESC:
            self.pos = start
            return (yield self.class_desc())
        parse = {TC_OBJECT: self.new_object, TC_ARRAY: self.new_array, TC_CLASS: self.new_class, TC_ENUM: self.new_enum}.get(tc)
        if parse is None:
            raise LscError(self.unexpected(tc), start)
        return (yield parse())

    def unexpected(self, tc: int) -> str:
        if tc in _UNSUPPORTED:
            return "%s is not supported" % _UNSUPPORTED[tc]
        return "unexpected token 0x%02x" % tc

    def class_desc(self) -> _Gen:
        start = self.pos
        tc = self.num(U8)
        if tc == TC_NULL:
            return None
        if tc == TC_REFERENCE:
            desc = self.lookup(self.num(U32), start)
            if not isinstance(desc, ClassDesc):
                raise LscError("handle refers to %s, not a class descriptor" % type(desc).__name__, start)
            return desc
        if tc != TC_CLASSDESC:
            raise LscError("a class descriptor was expected: " + self.unexpected(tc), start)
        desc = self.add(ClassDesc(self.text(self.num(U16)), self.num(U64)))
        desc.flags = self.num(U8)
        desc.fields = self.fields()
        desc.annotation = yield self.annotation()
        sup = yield self.class_desc()
        self.finish_desc(desc, sup, start)
        return desc

    def fields(self) -> Tuple[Field, ...]:
        start = self.pos
        count = self.num(U16)
        if count * 3 > self.end - self.pos:  # a field is at least a type code and a two-byte name length
            raise LscError("%d fields declared, too few bytes left" % count, start)
        self.spend(count, start)
        fields = []
        for _ in range(count):
            at = self.pos
            code = chr(self.num(U8))
            if code not in _FIELD_CODES:
                raise LscError("unknown field type code %r" % code, at)
            name = self.text(self.num(U16))
            fields.append(Field(code, name, self.type_string() if code in _OBJECT_CODES else None))
        return tuple(fields)

    def finish_desc(self, desc: ClassDesc, sup: Any, start: int) -> None:
        if sup is not None and sup.depth is None:
            raise LscError("class %s has an unfinished class as its superclass" % quote_text(desc.name, NAME_SHOWN), start)
        if desc.flags & SC_SERIALIZABLE and desc.flags & SC_EXTERNALIZABLE:
            raise LscError("class %s is both serializable and externalizable" % quote_text(desc.name, NAME_SHOWN), start)
        desc.depth = 1 if sup is None else sup.depth + 1
        if desc.depth > MAX_CLASS_CHAIN:
            raise LscError("class %s has more than %d superclasses" % (quote_text(desc.name, NAME_SHOWN), MAX_CLASS_CHAIN), start)
        desc.super = sup

    def required_desc(self, what: str) -> _Gen:
        start = self.pos
        desc = yield self.class_desc()
        if desc is None:
            raise LscError("%s without a class descriptor" % what, start)
        return desc

    def new_object(self) -> _Gen:
        start = self.pos - 1
        desc = yield self.required_desc("an object")
        if desc.depth is None:
            raise LscError("an object of class %s inside that class's own descriptor" % quote_text(desc.name, NAME_SHOWN), start)
        obj = self.add(Obj(desc))
        for level in desc.data_levels():
            if level.flags & SC_EXTERNALIZABLE and not level.flags & SC_BLOCK_DATA:
                raise LscError("externalizable class %s does not write block data (protocol version 1)" % quote_text(level.name, NAME_SHOWN), start)
            self.spend(1, start)
            part = ClassData(level)
            obj.data.append(part)
            if level.flags & SC_SERIALIZABLE:
                self.spend(len(level.fields), start)
                for field in level.fields:
                    part.values[field.name] = (yield self.object()) if field.type_code in _OBJECT_CODES else self.primitive(field.type_code)
                has_annotation = bool(level.flags & SC_WRITE_METHOD)
            else:
                has_annotation = True  # externalizable, block data protocol: everything it wrote is annotation
            if has_annotation:
                part.annotation = yield self.annotation()
        return obj

    def new_array(self) -> _Gen:
        start = self.pos - 1
        desc = yield self.required_desc("an array")
        if len(desc.name) < 2 or desc.name[0] != "[" or desc.name[1] not in _FIELD_CODES:
            raise LscError("%s is not an array class" % quote_text(desc.name, NAME_SHOWN), start)
        array = self.add(JArray(desc))
        at = self.pos
        count = self.num(I32)
        code = desc.name[1]
        size = PRIMITIVES[code][1] if code in PRIMITIVES else 1  # a reference is at least one token byte
        if count < 0 or count * size > self.end - self.pos:
            raise LscError("array of %d elements does not fit in the bytes left" % count, at)
        self.spend(1 if code == "B" else count, at)
        if code in PRIMITIVES:
            array.items = self.primitive_items(code, count, size)
        else:
            array.items = []
            for _ in range(count):
                array.items.append((yield self.object()))
        return array

    def new_class(self) -> _Gen:
        desc = yield self.required_desc("a class object")
        return self.add(ClassRef(desc))

    def new_enum(self) -> _Gen:
        desc = yield self.required_desc("an enum constant")
        enum = self.add(JEnum(desc))
        enum.name = self.type_string()
        return enum


def drive(reader: _Reader, root: _Gen) -> Any:
    """Run a generator that yields sub-generators, on an explicit stack."""
    stack = [root]
    result: Any = None
    while stack:
        try:
            wanted = stack[-1].send(result)
        except StopIteration as done:
            stack.pop()
            result = done.value
            continue
        if len(stack) >= MAX_NESTING:
            raise LscError("nested more than %d levels deep" % MAX_NESTING, reader.pos)
        stack.append(wanted)
        result = None
    return result


def read_objects(data: bytes, budget: Optional[CellBudget] = None) -> Tuple[List[Any], List[Any], int, int]:
    """Parse the contents after the magic, which the caller has checked. Returns (top-level items, handles, end offset, stored values).

    The values it stores are taken from `budget` (a stream parsed with none gets a whole one), whether it parses or not."""
    if len(data) > MAX_FILE_BYTES:
        raise LscError("%d bytes is over the %d byte limit" % (len(data), MAX_FILE_BYTES))
    budget = budget if budget is not None else CellBudget()
    reader = _Reader(data, budget.remaining)
    reader.pos = 4
    try:
        items = drive(reader, reader.top_level())
    finally:
        budget.remaining = max(0, budget.remaining - reader.cells)
    return items, reader.handles, reader.pos, reader.cells
