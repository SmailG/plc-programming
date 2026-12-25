"""Builds SYNTHETIC Java serialization streams for the LSC reader tests.

Not a test module (no `test_` prefix), like codesys_synth.py. The classes in the tests are invented
(names, serialVersionUIDs, fields); nothing here is taken from a Soft Comfort file. The encoder
follows the grammar of the Java Object Serialization Specification, chapter 6; it numbers handles
as it writes, so a test can refer back with `ref()`.
"""

from __future__ import annotations

import struct
from typing import Callable, List, Optional, Sequence, Tuple, Union

MAGIC = b"\xac\xed\x00\x05"
TC_NULL, TC_REFERENCE, TC_CLASSDESC, TC_OBJECT, TC_STRING, TC_ARRAY, TC_CLASS = range(0x70, 0x77)
TC_BLOCKDATA, TC_ENDBLOCKDATA, TC_RESET, TC_BLOCKDATALONG, TC_EXCEPTION, TC_LONGSTRING, TC_PROXYCLASSDESC, TC_ENUM = range(0x77, 0x7F)
SC_WRITE_METHOD, SC_SERIALIZABLE, SC_EXTERNALIZABLE, SC_BLOCK_DATA, SC_ENUM = 0x01, 0x02, 0x04, 0x08, 0x10
HANDLE_BASE = 0x7E0000

Super = Union[None, int, Callable[["Enc"], object]]  # none, a handle to refer back to, or code that writes the descriptor


def mutf8(text: str) -> bytes:
    """Modified UTF-8, written by hand so it does not share code with the decoder under test."""
    out = bytearray()
    for unit in _utf16_units(text):
        if unit == 0:
            out += b"\xc0\x80"
        elif unit < 0x80:
            out.append(unit)
        elif unit < 0x800:
            out += bytes([0xC0 | unit >> 6, 0x80 | unit & 0x3F])
        else:
            out += bytes([0xE0 | unit >> 12, 0x80 | unit >> 6 & 0x3F, 0x80 | unit & 0x3F])
    return bytes(out)


def _utf16_units(text: str):
    raw = text.encode("utf-16-be", "surrogatepass")
    return struct.unpack(">%dH" % (len(raw) // 2), raw)


class Enc:
    def __init__(self):
        self.out = bytearray(MAGIC)
        self.count = 0  # handles handed out so far

    def bytes(self) -> bytes:
        return bytes(self.out)

    def raw(self, data: bytes) -> "Enc":
        self.out += data
        return self

    def u8(self, v: int) -> "Enc":
        return self.raw(struct.pack(">B", v))

    def u16(self, v: int) -> "Enc":
        return self.raw(struct.pack(">H", v))

    def i32(self, v: int) -> "Enc":
        return self.raw(struct.pack(">i", v))

    def u32(self, v: int) -> "Enc":
        return self.raw(struct.pack(">I", v))

    def i64(self, v: int) -> "Enc":
        return self.raw(struct.pack(">q", v))

    def handle(self) -> int:
        self.count += 1
        return self.count - 1

    def header(self, major=8, minor=2, zoom=100, figures=0) -> "Enc":
        return self.raw(bytes([TC_BLOCKDATA, 16]) + struct.pack(">4i", major, minor, zoom, figures))

    def block(self, data: bytes) -> "Enc":
        return self.raw(bytes([TC_BLOCKDATA, len(data)]) + data)

    def end_block(self) -> "Enc":
        return self.u8(TC_ENDBLOCKDATA)

    def null(self) -> "Enc":
        return self.u8(TC_NULL)

    def ref(self, handle: int) -> "Enc":
        return self.u8(TC_REFERENCE).u32(HANDLE_BASE + handle)

    def string(self, text: str) -> int:
        body = mutf8(text)
        self.u8(TC_STRING).u16(len(body)).raw(body)
        return self.handle()

    def long_string(self, text: str) -> int:
        """A TC_LONGSTRING, which a string over 65535 bytes needs."""
        body = mutf8(text)
        self.u8(TC_LONGSTRING).raw(struct.pack(">Q", len(body))).raw(body)
        return self.handle()

    def desc_head(self, name: str, fields: Sequence[Tuple[str, str, Optional[str]]] = (), flags: int = SC_SERIALIZABLE,
                  suid: int = 0x0102030405060708, annotation: Callable[["Enc"], object] = None) -> int:
        """A class descriptor up to and including its annotation, not its superclass. `fields` are
        (type code, name, class name or None). Returns the descriptor's handle."""
        self.u8(TC_CLASSDESC).u16(len(mutf8(name))).raw(mutf8(name)).raw(struct.pack(">Q", suid))
        handle = self.handle()
        self.u8(flags).u16(len(fields))
        for code, field_name, class_name in fields:
            self.u8(ord(code)).u16(len(mutf8(field_name))).raw(mutf8(field_name))
            if class_name is not None:
                self.string(class_name)
        if annotation is not None:
            annotation(self)
        self.end_block()
        return handle

    def classdesc(self, name: str, fields=(), flags: int = SC_SERIALIZABLE, suid: int = 0x0102030405060708,
                  sup: Super = None, annotation=None) -> int:
        handle = self.desc_head(name, fields, flags, suid, annotation)
        self.super(sup)
        return handle

    def chain(self, specs: Sequence[tuple], sup: Super = None) -> List[int]:
        """A class and its superclasses written one after the other (no nesting in the code, so a very
        long chain is fine). `specs` are (name, fields, flags), most derived first; the last
        descriptor's superclass is `sup`. Returns the handles."""
        handles = [self.desc_head(name, fields, flags) for name, fields, flags in specs]
        self.super(sup)
        return handles

    def super(self, sup: Super) -> None:
        if sup is None:
            self.null()
        elif isinstance(sup, int):
            self.ref(sup)
        else:
            sup(self)

    def obj(self, desc: Super) -> int:
        """Start an instance of `desc`; the caller then writes the field values, root class first."""
        self.u8(TC_OBJECT)
        self.super(desc)
        return self.handle()

    def array(self, desc: Super, count: int) -> int:
        self.u8(TC_ARRAY)
        self.super(desc)
        handle = self.handle()
        self.i32(count)
        return handle

    def enum(self, desc: Super, constant: str) -> int:
        self.u8(TC_ENUM)
        self.super(desc)
        handle = self.handle()
        self.string(constant)
        return handle

    def klass(self, desc: Super) -> int:
        self.u8(TC_CLASS)
        self.super(desc)
        return self.handle()
