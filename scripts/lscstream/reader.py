"""Parse a Java Object Serialization stream (protocol version 5) into the graph in model.py.

Data only: nothing in the input is executed or loaded as a class. The parser is a set of
generators driven by one loop over an explicit stack, so the depth of the input never becomes
Python recursion; a depth cap, a handle cap, a file size cap and a budget on stored values bound the rest. Every read goes
through `_Reader.take`, the one place that checks a length against the bytes left.

Not supported, each failing with a message that names it: TC_RESET, TC_EXCEPTION, proxy class
descriptors, and an externalizable class that does not write block data (protocol version 1).
No sample needed one.
"""

from __future__ import annotations

import struct
from typing import Any, Generator, List, Tuple

from .errors import LscError
from .model import (
    SC_BLOCK_DATA, SC_EXTERNALIZABLE, SC_SERIALIZABLE, SC_WRITE_METHOD, BlockData, ClassData, ClassDesc, ClassRef, Field, JArray,
    JEnum, Obj,
)

MAGIC = b"\xac\xed\x00\x05"
MAX_FILE_BYTES = 16 * 1024 * 1024  # the largest sample is under 0.5 MB
MAX_HANDLES = 1_000_000          # strings, descriptors, instances and arrays together
MAX_NESTING = 50_000             # generators on the explicit stack (memory, not Python recursion); the samples reach 836
MAX_CLASS_CHAIN = 100            # a class and its superclasses (the samples reach 12)
MAX_CELLS = 2_100_000            # stored values: a class level of an instance, a field value, an annotation item, a declared field, an array
                                 # element (a byte array is one) and a top-level item. The largest of 128 plain sample files uses 206,625, so
                                 # this is ten times that. Each is a Python object: a 100-class chain of write-method classes cost 180 times its bytes
HANDLE_BASE = 0x7E0000

TC_NULL, TC_REFERENCE, TC_CLASSDESC, TC_OBJECT, TC_STRING, TC_ARRAY, TC_CLASS = range(0x70, 0x77)
TC_BLOCKDATA, TC_ENDBLOCKDATA, TC_RESET, TC_BLOCKDATALONG, TC_EXCEPTION, TC_LONGSTRING, TC_PROXYCLASSDESC, TC_ENUM = range(0x77, 0x7F)
_UNSUPPORTED = {TC_RESET: "TC_RESET", TC_EXCEPTION: "TC_EXCEPTION", TC_PROXYCLASSDESC: "a proxy class descriptor"}

_U8, _U16, _U32, _I32, _U64 = (struct.Struct(f) for f in (">B", ">H", ">I", ">i", ">Q"))
# type code -> (struct format letter, size in bytes)
_PRIMITIVES = {
    "B": ("b", 1), "C": ("H", 2), "D": ("d", 8), "F": ("f", 4), "I": ("i", 4), "J": ("q", 8), "S": ("h", 2), "Z": ("B", 1),
}
_PRIMITIVE_STRUCTS = {code: struct.Struct(">" + fmt) for code, (fmt, _) in _PRIMITIVES.items()}
_OBJECT_CODES = "L["
_FIELD_CODES = "".join(_PRIMITIVES) + _OBJECT_CODES

_Gen = Generator[Any, Any, Any]


def decode_modified_utf8(raw: bytes) -> str:
    """Java's modified UTF-8: NUL as C0 80 and supplementary characters as two three-byte surrogates."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    text = raw.replace(b"\xc0\x80", b"\x00").decode("utf-8", "surrogatepass")
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le")


class CellBudget:
    """The stored values still available to the streams of one container: the members of a zip share the budget one stream has, so many
    small members cannot each cost a whole one."""

    def __init__(self) -> None:
        self.remaining = MAX_CELLS


class _Reader:
    def __init__(self, data: bytes, limit: int):
        self.data = data
        self.end = len(data)
        self.pos = 0
        self.handles: List[Any] = []
        self.cells = 0
        self.limit = limit

    def spend(self, cells: int, at: int) -> None:
        """Count stored values against MAX_CELLS before they are built."""
        self.cells += cells
        if self.cells > self.limit:
            raise LscError("more than %d stored values (the parse budget)" % MAX_CELLS, at)

    def take(self, n: int) -> int:
        """Advance over `n` bytes and return the offset they start at, or raise if fewer are left."""
        start = self.pos
        if n < 0 or n > self.end - start:
            raise LscError("truncated: %d bytes wanted, %d left" % (n, self.end - start), start)
        self.pos = start + n
        return start

    def num(self, st: struct.Struct) -> Any:
        return st.unpack_from(self.data, self.take(st.size))[0]

    def peek(self) -> int:
        if self.pos >= self.end:
            raise LscError("truncated: a token was expected", self.pos)
        return self.data[self.pos]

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

    def text(self, length: int) -> str:
        start = self.take(length)
        try:
            return decode_modified_utf8(self.data[start:start + length])
        except UnicodeDecodeError:
            raise LscError("string is not valid modified UTF-8", start)

    def type_string(self) -> str:
        """A string where only a string may stand (a field's class name, an enum constant)."""
        start = self.pos
        tc = self.num(_U8)
        if tc == TC_STRING:
            return self.add(self.text(self.num(_U16)))
        if tc == TC_LONGSTRING:
            return self.add(self.text(self.num(_U64)))
        value = self.lookup(self.num(_U32), start) if tc == TC_REFERENCE else None
        if not isinstance(value, str):
            raise LscError("a string was expected (token 0x%02x)" % tc, start)
        return value

    def primitive(self, code: str) -> Any:
        value = self.num(_PRIMITIVE_STRUCTS[code])
        return chr(value) if code == "C" else bool(value) if code == "Z" else value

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
            start = self.take(self.num(_U8) if tc == TC_BLOCKDATA else self.num(_I32))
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
        tc = self.num(_U8)
        if tc == TC_NULL:
            return None
        if tc == TC_REFERENCE:
            return self.lookup(self.num(_U32), start)
        if tc == TC_STRING:
            return self.add(self.text(self.num(_U16)))
        if tc == TC_LONGSTRING:
            return self.add(self.text(self.num(_U64)))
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
        tc = self.num(_U8)
        if tc == TC_NULL:
            return None
        if tc == TC_REFERENCE:
            desc = self.lookup(self.num(_U32), start)
            if not isinstance(desc, ClassDesc):
                raise LscError("handle refers to %s, not a class descriptor" % type(desc).__name__, start)
            return desc
        if tc != TC_CLASSDESC:
            raise LscError("a class descriptor was expected: " + self.unexpected(tc), start)
        desc = self.add(ClassDesc(self.text(self.num(_U16)), self.num(_U64)))
        desc.flags = self.num(_U8)
        desc.fields = self.fields()
        desc.annotation = yield self.annotation()
        sup = yield self.class_desc()
        self.finish_desc(desc, sup, start)
        return desc

    def fields(self) -> Tuple[Field, ...]:
        start = self.pos
        count = self.num(_U16)
        if count * 3 > self.end - self.pos:  # a field is at least a type code and a two-byte name length
            raise LscError("%d fields declared, too few bytes left" % count, start)
        self.spend(count, start)
        fields = []
        for _ in range(count):
            at = self.pos
            code = chr(self.num(_U8))
            if code not in _FIELD_CODES:
                raise LscError("unknown field type code %r" % code, at)
            name = self.text(self.num(_U16))
            fields.append(Field(code, name, self.type_string() if code in _OBJECT_CODES else None))
        return tuple(fields)

    def finish_desc(self, desc: ClassDesc, sup: Any, start: int) -> None:
        if sup is not None and sup.depth is None:
            raise LscError("class %s has an unfinished class as its superclass" % desc.name, start)
        if desc.flags & SC_SERIALIZABLE and desc.flags & SC_EXTERNALIZABLE:
            raise LscError("class %s is both serializable and externalizable" % desc.name, start)
        desc.depth = 1 if sup is None else sup.depth + 1
        if desc.depth > MAX_CLASS_CHAIN:
            raise LscError("class %s has more than %d superclasses" % (desc.name, MAX_CLASS_CHAIN), start)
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
            raise LscError("an object of class %s inside that class's own descriptor" % desc.name, start)
        obj = self.add(Obj(desc))
        for level in desc.data_levels():
            if level.flags & SC_EXTERNALIZABLE and not level.flags & SC_BLOCK_DATA:
                raise LscError("externalizable class %s does not write block data (protocol version 1)" % level.name, start)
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
            raise LscError("%r is not an array class" % desc.name, start)
        array = self.add(JArray(desc))
        at = self.pos
        count = self.num(_I32)
        code = desc.name[1]
        size = _PRIMITIVES[code][1] if code in _PRIMITIVES else 1  # a reference is at least one token byte
        if count < 0 or count * size > self.end - self.pos:
            raise LscError("array of %d elements does not fit in the bytes left" % count, at)
        self.spend(1 if code == "B" else count, at)
        if code in _PRIMITIVES:
            array.items = self.primitive_items(code, count, size)
        else:
            array.items = []
            for _ in range(count):
                array.items.append((yield self.object()))
        return array

    def primitive_items(self, code: str, count: int, size: int) -> Any:
        start = self.take(count * size)
        if code == "B":
            return self.data[start:start + count]
        values = struct.unpack_from(">%d%s" % (count, _PRIMITIVES[code][0]), self.data, start)
        return [chr(v) for v in values] if code == "C" else [bool(v) for v in values] if code == "Z" else list(values)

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
