"""The bounded byte cursor under the stream parser in reader.py: numbers, text and primitive arrays read from `bytes`, and the budget on stored values.

Every read goes through `ByteReader.take`, the one place that checks a length against the bytes left. `spend` counts the values the parser is about to
build against the limit it was given; the streams of one container (the members of a zip) draw that limit from one `CellBudget`.
"""

from __future__ import annotations

import struct
from typing import Any

from .errors import LscBudgetSpent, LscError

MAX_CELLS = 1_000_000            # stored values: a class level of an instance, a field value, an annotation item, a declared field, an array
                                 # element (a byte array is one) and a top-level item. The largest of 128 plain sample files uses 206,625, so
                                 # this is about five times that. Each is a Python object: a 100-class chain of write-method classes cost 180 times its bytes

U8, U16, U32, I32, U64 = (struct.Struct(f) for f in (">B", ">H", ">I", ">i", ">Q"))
# type code -> (struct format letter, size in bytes)
PRIMITIVES = {
    "B": ("b", 1), "C": ("H", 2), "D": ("d", 8), "F": ("f", 4), "I": ("i", 4), "J": ("q", 8), "S": ("h", 2), "Z": ("B", 1),
}
_PRIMITIVE_STRUCTS = {code: struct.Struct(">" + fmt) for code, (fmt, _) in PRIMITIVES.items()}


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


class ByteReader:
    def __init__(self, data: bytes, limit: int):
        self.data = data
        self.end = len(data)
        self.pos = 0
        self.cells = 0
        self.limit = limit

    def spend(self, cells: int, at: int) -> None:
        """Count stored values against the limit before they are built."""
        self.cells += cells
        if self.cells <= self.limit:
            return
        if self.limit < MAX_CELLS:  # a budget that earlier streams of the container drew on: this stream's own size is not what ran out
            raise LscBudgetSpent("the parse budget of the whole project (%d stored values, shared by its members) is spent; "
                                 "this member was not read to its end" % MAX_CELLS, at)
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

    def text(self, length: int) -> str:
        start = self.take(length)
        try:
            return decode_modified_utf8(self.data[start:start + length])
        except UnicodeDecodeError:
            raise LscError("string is not valid modified UTF-8", start)

    def primitive(self, code: str) -> Any:
        value = self.num(_PRIMITIVE_STRUCTS[code])
        return chr(value) if code == "C" else bool(value) if code == "Z" else value

    def primitive_items(self, code: str, count: int, size: int) -> Any:
        start = self.take(count * size)
        if code == "B":
            return self.data[start:start + count]
        values = struct.unpack_from(">%d%s" % (count, PRIMITIVES[code][0]), self.data, start)
        return [chr(v) for v in values] if code == "C" else [bool(v) for v in values] if code == "Z" else list(values)

