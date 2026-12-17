"""Hostile and damaged input to the LSC reader: every failure is an LscError that says what and where.

SYNTHETIC streams only. The reader will run on files from strangers, so each guard has an input that
reaches it and an assertion on its own message or offset (all guards raise the same type, so the type
alone cannot tell them apart). Caps are lowered through the module constants where the real one would
need a huge input.
"""

from __future__ import annotations

import io
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container, reader  # noqa: E402
from lscstream.container import PLAIN, UNKNOWN, classify, parse_stream, read_file  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lsc_synth import (  # noqa: E402
    SC_EXTERNALIZABLE, SC_SERIALIZABLE, SC_WRITE_METHOD, TC_BLOCKDATALONG, TC_LONGSTRING, Enc,
)

STR = "Ljava/lang/String;"
OBJECT = 0x73
HEADER_END = 22  # magic 4 + token and length 2 + four ints 16


def failure(test: unittest.TestCase, data: bytes) -> LscError:
    with test.assertRaises(LscError) as caught:
        parse_stream(data)
    return caught.exception


def rich_stream():
    """Every kind of content once, and the offsets at which a top-level item is complete."""
    e = Enc().header(8, 2, 100, 3)
    cuts = [len(e.out)]
    e.u8(OBJECT)
    node = e.chain([("demo.Node", [("I", "n", None), ("L", "next", "Ldemo/Node;"), ("L", "s", STR)], SC_SERIALIZABLE)])
    e.handle()
    e.i32(5)
    e.u8(OBJECT).ref(node[0])                                          # next: a second Node, by reference to its class
    e.handle()
    e.i32(6).null().null()
    e.string("text")
    cuts.append(len(e.out))
    e.array(lambda en: en.classdesc("[B"), 4)
    e.raw(b"\x00\x01\x02\x03")
    cuts.append(len(e.out))
    e.u8(OBJECT).classdesc("demo.Logger", [("I", "n", None)], SC_SERIALIZABLE | SC_WRITE_METHOD)
    e.handle()
    e.i32(1)
    e.block(b"ab")
    e.raw(bytes([TC_BLOCKDATALONG]) + struct.pack(">i", 2) + b"cd")
    e.string("tail")
    e.end_block()
    cuts.append(len(e.out))
    e.array(lambda en: en.classdesc("[Ljava.lang.Object;"), 2)
    e.ref(node[0])                                                     # an element that is a class descriptor
    e.null()
    cuts.append(len(e.out))
    e.raw(bytes([TC_LONGSTRING]) + struct.pack(">Q", 5) + b"hello")
    e.handle()
    cuts.append(len(e.out))
    return e.bytes(), cuts


class Truncation(unittest.TestCase):
    def test_every_prefix_is_an_lsc_error_except_those_ending_on_a_top_level_item(self):
        data, cuts = rich_stream()
        self.assertGreater(len(cuts), 4)
        ok = failed = 0
        for cut in range(len(data) + 1):
            prefix = data[:cut]
            if cut in cuts:
                parse_stream(prefix)  # a shorter but complete stream
                ok += 1
                continue
            error = failure(self, prefix)
            if cut < HEADER_END:                                       # not yet recognisable as a stream: no offset to give
                self.assertIsNone(error.offset, cut)
            else:
                self.assertTrue(HEADER_END <= error.offset <= cut, (cut, error))
            failed += 1
        self.assertEqual((ok, failed), (len(cuts), len(data) + 1 - len(cuts)))

    def test_the_sweep_has_a_control_a_truncated_stream_that_parses_would_fail_it(self):
        data, cuts = rich_stream()
        self.assertEqual(len(parse_stream(data).items), 5)
        self.assertEqual(parse_stream(data[:cuts[2]]).end_offset, cuts[2])


class Lengths(unittest.TestCase):
    """A length field larger than the bytes left is refused before anything is allocated or sliced."""

    def array_with_count(self, desc: str, count: int) -> bytes:
        e = Enc().header()
        e.array(lambda en: en.classdesc(desc), count)
        return e.bytes()

    def test_array_counts_are_checked_against_the_bytes_left(self):
        for desc in ("[B", "[I", "[J", "[Ljava.lang.String;", "[[I"):
            with self.subTest(desc):
                error = failure(self, self.array_with_count(desc, 2 ** 31 - 1))
                self.assertIn("array of 2147483647 elements does not fit", error.reason)
                self.assertEqual(error.offset, len(self.array_with_count(desc, 0)) - 4)

    def test_a_negative_array_count_is_refused(self):
        error = failure(self, self.array_with_count("[I", -1))
        self.assertIn("array of -1 elements", error.reason)

    def test_an_array_that_just_fits_parses(self):
        e = Enc().header()
        e.array(lambda en: en.classdesc("[I"), 2)
        e.i32(1).i32(2)
        self.assertEqual(parse_stream(e.bytes()).items[0].items, [1, 2])
        short = Enc().header()
        short.array(lambda en: en.classdesc("[I"), 2)
        short.i32(1).raw(b"\x00\x00\x00")                              # 7 bytes for 2 ints
        self.assertIn("array of 2 elements does not fit", failure(self, short.bytes()).reason)

    def test_a_block_longer_than_the_bytes_left(self):
        for length in (2 ** 31 - 1, 7):
            data = Enc().header().raw(bytes([TC_BLOCKDATALONG]) + struct.pack(">i", length) + b"abc").bytes()
            error = failure(self, data)
            self.assertEqual((error.reason, error.offset), ("truncated: %d bytes wanted, 3 left" % length, HEADER_END + 5))
        data = Enc().header().raw(bytes([TC_BLOCKDATALONG]) + struct.pack(">i", -1)).bytes()
        self.assertIn("truncated: -1 bytes wanted", failure(self, data).reason)
        data = Enc().header().raw(b"\x77\xff" + b"abc").bytes()
        self.assertEqual(failure(self, data).reason, "truncated: 255 bytes wanted, 3 left")

    def test_a_string_claiming_more_bytes_than_remain(self):
        data = Enc().header().raw(b"\x74" + struct.pack(">H", 65535) + b"abc").bytes()
        error = failure(self, data)
        self.assertEqual((error.reason, error.offset), ("truncated: 65535 bytes wanted, 3 left", HEADER_END + 3))
        for length in (2 ** 63 - 1, 2 ** 64 - 1):
            data = Enc().header().raw(bytes([TC_LONGSTRING]) + struct.pack(">Q", length) + b"abc").bytes()
            error = failure(self, data)
            self.assertEqual(error.offset, HEADER_END + 9)
            self.assertIn("bytes wanted, 3 left", error.reason)

    def test_a_field_count_larger_than_the_bytes_left(self):
        e = Enc().header()
        e.u8(0x72).u16(1).raw(b"A").raw(struct.pack(">Q", 1))
        e.handle()
        e.u8(SC_SERIALIZABLE).u16(65535).raw(b"abc")
        error = failure(self, e.bytes())
        self.assertEqual(error.reason, "65535 fields declared, too few bytes left")
        self.assertEqual(error.offset, len(e.bytes()) - 5)

    def test_an_unknown_field_type_code(self):
        e = Enc().header().u8(0x72)
        e.raw(b"\x00\x01A").raw(struct.pack(">Q", 1))
        e.handle()
        e.u8(SC_SERIALIZABLE).u16(1).raw(b"Q\x00\x01f")
        error = failure(self, e.bytes())
        self.assertEqual((error.reason, error.offset), ("unknown field type code 'Q'", len(e.bytes()) - 4))


class References(unittest.TestCase):
    def with_one_string(self) -> Enc:
        e = Enc().header()
        e.string("x")                                                  # handle 0
        return e

    def test_a_handle_that_points_nowhere(self):
        for handle in (1, 0x7E0000 - 1, 0, 0xFFFFFFFF, 0x7E0000 + 1, 0x7E0000 + 5):  # +1 is the next number to be given out
            e = self.with_one_string()
            e.u8(0x71).u32(handle)
            error = failure(self, e.bytes())
            self.assertIn("refers to nothing (1 numbered so far)", error.reason, hex(handle))
            self.assertEqual(error.offset, HEADER_END + 4)

    def test_the_first_and_last_valid_handles_resolve(self):
        e = self.with_one_string()
        e.ref(0)
        self.assertEqual(parse_stream(e.bytes()).items, ["x", "x"])

    def test_a_string_where_a_class_descriptor_is_required(self):
        e = self.with_one_string()
        e.u8(OBJECT).ref(0)
        error = failure(self, e.bytes())
        self.assertEqual((error.reason, error.offset), ("handle refers to str, not a class descriptor", HEADER_END + 4 + 1))

    def test_an_object_where_a_string_is_required(self):
        # a field's class name that is a reference to a class descriptor, and one that is null
        for name_token in (lambda e, desc: e.ref(desc), lambda e, desc: e.null()):
            e = Enc().header()
            desc = e.classdesc("demo.A")
            e.u8(0x72).raw(b"\x00\x01B").raw(struct.pack(">Q", 1))
            e.handle()
            e.u8(SC_SERIALIZABLE).u16(1).raw(b"L\x00\x01f")
            at = len(e.out)
            name_token(e, desc)
            error = failure(self, e.bytes())
            self.assertIn("a string was expected", error.reason)
            self.assertEqual(error.offset, at)

    def test_an_enum_constant_name_must_be_a_string(self):
        e = Enc().header()
        desc = e.classdesc("demo.Mode", flags=SC_SERIALIZABLE | 0x10)
        e.u8(0x7E).ref(desc)
        e.handle()
        e.ref(desc)
        self.assertIn("a string was expected", failure(self, e.bytes()).reason)

    def test_an_object_without_a_class_descriptor(self):
        for token, what in ((OBJECT, "an object"), (0x75, "an array"), (0x76, "a class object"), (0x7E, "an enum constant")):
            e = Enc().header().u8(token).null()
            self.assertEqual(failure(self, e.bytes()).reason, "%s without a class descriptor" % what)

    def test_an_array_class_must_look_like_one(self):
        for name in ("demo.NotArray", "[", "[Q"):
            e = Enc().header().u8(0x75)
            e.classdesc(name)
            error = failure(self, e.bytes())
            self.assertEqual((error.reason, error.offset), ("%r is not an array class" % name, HEADER_END))

    def test_an_unexpected_token(self):
        for token in (0x00, 0x78, 0xFF):                               # also TC_ENDBLOCKDATA outside an annotation
            error = failure(self, Enc().header().u8(token).bytes())
            self.assertEqual((error.reason, error.offset), ("unexpected token 0x%02x" % token, HEADER_END))
        self.assertIn("unexpected token 0x7f", failure(self, Enc().header().u8(OBJECT).u8(0x7F).bytes()).reason)


class ClassDescriptors(unittest.TestCase):
    def test_a_class_cannot_be_its_own_superclass(self):
        e = Enc().header()
        handle = e.desc_head("demo.A")
        e.ref(handle)
        error = failure(self, e.bytes())
        self.assertEqual((error.reason, error.offset), ("class demo.A has an unfinished class as its superclass", HEADER_END))

    def test_a_cycle_through_an_annotation(self):
        e = Enc().header()
        a = e.count
        e.desc_head("demo.A", annotation=lambda en: en.classdesc("demo.B", sup=a))
        e.null()
        error = failure(self, e.bytes())
        self.assertIn("class demo.B has an unfinished class as its superclass", error.reason)

    def test_an_object_inside_its_own_class_descriptor(self):
        e = Enc().header()
        a = e.count
        e.desc_head("demo.A", annotation=lambda en: en.u8(OBJECT).ref(a))
        e.null()
        error = failure(self, e.bytes())
        self.assertEqual(error.reason, "an object of class demo.A inside that class's own descriptor")

    def test_serializable_and_externalizable_together(self):
        e = Enc().header()
        e.classdesc("demo.Both", flags=SC_SERIALIZABLE | SC_EXTERNALIZABLE)
        error = failure(self, e.bytes())
        self.assertEqual((error.reason, error.offset), ("class demo.Both is both serializable and externalizable", HEADER_END))

    def chain_by_reference(self, depth: int) -> bytes:
        """`depth` classes, each naming the one before it as its superclass by reference."""
        e = Enc().header()
        previous = None
        for level in range(depth):
            previous = e.classdesc("demo.C%d" % level, sup=previous)
        return e.bytes()

    def test_the_superclass_chain_is_capped(self):
        limit = reader.MAX_CLASS_CHAIN
        stream = parse_stream(self.chain_by_reference(limit))
        self.assertEqual(max(d.depth for d in stream.handles if hasattr(d, "depth")), limit)
        error = failure(self, self.chain_by_reference(limit + 1))
        self.assertEqual(error.reason, "class demo.C%d has more than %d superclasses" % (limit, limit))

    def test_a_long_chain_written_in_place_hits_the_same_cap_not_the_stack(self):
        e = Enc().header()
        e.chain([("demo.D%d" % i, [], SC_SERIALIZABLE) for i in range(1000)])
        self.assertIn("more than %d superclasses" % reader.MAX_CLASS_CHAIN, failure(self, e.bytes()).reason)

    def test_a_class_chain_nested_a_hundred_thousand_deep(self):
        e = Enc().header()
        e.chain([("d", [], SC_SERIALIZABLE)] * 100_000)
        error = failure(self, e.bytes())
        self.assertEqual(error.reason, "nested more than %d levels deep" % reader.MAX_NESTING)


class Nesting(unittest.TestCase):
    def linked_objects(self, depth: int) -> bytes:
        """`depth` instances, each the `next` field of the one before."""
        e = Enc().header()
        desc = None
        for _ in range(depth):
            e.u8(OBJECT)
            if desc is None:
                desc = e.classdesc("demo.Link", [("L", "next", "Ldemo/Link;")])
            else:
                e.ref(desc)
            e.handle()
        e.null()
        return e.bytes()

    def test_input_depth_is_not_python_recursion(self):
        depth = 5_000                                                  # five times the default recursion limit
        self.assertGreater(depth, sys.getrecursionlimit())
        stream = parse_stream(self.linked_objects(depth))
        link, walked = stream.items[0], 0
        while link is not None:
            link, walked = link.get("next"), walked + 1
        self.assertEqual(walked, depth)

    def test_objects_nested_past_the_cap(self):
        error = failure(self, self.linked_objects(reader.MAX_NESTING))
        self.assertEqual(error.reason, "nested more than %d levels deep" % reader.MAX_NESTING)

    def test_a_parsed_deep_graph_can_be_dropped_and_queried_without_recursion(self):
        stream = parse_stream(self.linked_objects(5_000))
        self.assertEqual(len(list(stream.instances("demo.Link"))), 5_000)
        self.assertEqual(stream.histogram()["demo.Link"], 5_000)
        del stream


class Caps(unittest.TestCase):
    def test_the_object_count_is_capped(self):
        e = Enc().header()
        for i in range(11):
            e.string("s%d" % i)
        with mock.patch.object(reader, "MAX_HANDLES", 11):
            self.assertEqual(len(parse_stream(e.bytes()).handles), 11)
        with mock.patch.object(reader, "MAX_HANDLES", 10):
            self.assertEqual(failure(self, e.bytes()).reason, "more than 10 objects")

    def test_the_stream_size_is_capped(self):
        data = Enc().header().raw(b"\x74\x00\x01x").bytes()
        with mock.patch.object(reader, "MAX_FILE_BYTES", len(data)):
            parse_stream(data)
        with mock.patch.object(reader, "MAX_FILE_BYTES", len(data) - 1):
            error = failure(self, data)
        self.assertIn("over the %d byte limit" % (len(data) - 1), error.reason)
        self.assertIsNone(error.offset)

    def test_a_file_over_the_cap_is_refused_before_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.lsc"
            path.write_bytes(b"x" * 11)
            with mock.patch.object(container, "MAX_FILE_BYTES", 11):
                self.assertEqual(read_file(str(path)), b"x" * 11)
            with mock.patch.object(container, "MAX_FILE_BYTES", 10):
                with self.assertRaises(LscError) as caught:
                    read_file(str(path))
            self.assertIn("11 bytes is over the 10 byte limit", caught.exception.reason)

    def test_a_missing_file_and_a_directory_are_lsc_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in (str(Path(tmp) / "none.lsc"), tmp):
                with self.assertRaises(LscError) as caught:
                    read_file(path)
                self.assertIn("cannot be read", caught.exception.reason)


def read_member(data: bytes, name: str, limit: int = container.MAX_MEMBER_BYTES) -> bytes:
    return classify(data).read_member(name, limit)


def zip_with(members, compression=zipfile.ZIP_STORED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        for name, content in members:
            z.writestr(name, content)
    return buf.getvalue()


def patch(data: bytes, signature: bytes, offset: int, packed: bytes) -> bytes:
    """Overwrite bytes at `offset` from the first `signature` in the zip (a local header or a directory entry)."""
    at = data.index(signature) + offset
    return data[:at] + packed + data[at + len(packed):]


def lie_about_size(data: bytes, size: int) -> bytes:
    packed = struct.pack("<I", size)
    return patch(patch(data, b"PK\x03\x04", 22, packed), b"PK\x01\x02", 24, packed)


class ZipMembers(unittest.TestCase):
    def test_a_member_declaring_a_huge_size_is_refused_before_it_is_read(self):
        data = lie_about_size(zip_with([("a.lsc", b"0123456789")]), 2 ** 31 - 1)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("declares 2147483647 bytes, over the %d byte limit" % container.MAX_MEMBER_BYTES, caught.exception.reason)
        self.assertEqual(classify(data).members[0].size, 2 ** 31 - 1)  # listing it costs nothing

    def test_a_real_bomb_is_refused_by_its_declared_size(self):
        data = zip_with([("a.lsc", b"\x00" * (container.MAX_MEMBER_BYTES + 1))], zipfile.ZIP_DEFLATED)
        self.assertLess(len(data), 100_000)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("declares %d bytes" % (container.MAX_MEMBER_BYTES + 1), caught.exception.reason)

    def test_the_limit_is_inclusive(self):
        data = zip_with([("a.lsc", b"x" * 100)], zipfile.ZIP_DEFLATED)
        self.assertEqual(read_member(data, "a.lsc", limit=100), b"x" * 100)
        with self.assertRaises(LscError):
            read_member(data, "a.lsc", limit=99)

    def test_a_size_that_lies_low_is_caught_by_the_checksum_not_returned_short(self):
        data = lie_about_size(zip_with([("a.lsc", b"x" * 100)], zipfile.ZIP_DEFLATED), 10)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)

    def test_a_damaged_deflate_stream_is_an_lsc_error(self):
        data = bytearray(zip_with([("a.lsc", bytes(range(256)) * 40)], zipfile.ZIP_DEFLATED))
        at = 30 + len("a.lsc") + 20
        data[at] ^= 0xFF
        with self.assertRaises(LscError) as caught:
            read_member(bytes(data), "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)

    def test_an_encrypted_member_is_an_lsc_error_and_listed_as_unknown(self):
        data = zip_with([("a.lsc", Enc().header().bytes())])
        data = patch(patch(data, b"PK\x03\x04", 6, b"\x01\x00"), b"PK\x01\x02", 8, b"\x01\x00")
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)
        self.assertEqual(classify(data).members[0].kind, UNKNOWN)

    def test_a_zip_directory_that_is_too_large_is_refused_unread(self):
        data = zip_with([("m%05d" % i, b"") for i in range(6000)])
        self.assertGreater(len(data), container.ZIP_DIRECTORY_CAP)
        info = classify(data)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("directory of", info.reason)
        with self.assertRaises(LscError):
            read_member(data, "m00001")

    def test_members_cannot_add_up_past_the_total(self):
        data = zip_with([("a.lsc", b"x" * 60), ("b.lsc", b"y" * 60)])
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 120):
            info = classify(data)
            self.assertEqual((len(info.read_member("a.lsc")), len(info.read_member("b.lsc"))), (60, 60))
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 119):
            info = classify(data)
            info.read_member("a.lsc")
            with self.assertRaises(LscError) as caught:
                info.read_member("b.lsc")
            self.assertIn("together pass 119 bytes", caught.exception.reason)
            self.assertEqual(classify(data).read_member("b.lsc"), b"y" * 60)  # a fresh container starts again

    def test_only_a_zip_has_members_to_read(self):
        with self.assertRaises(LscError) as caught:
            classify(Enc().header().bytes()).read_member("a.lsc")
        self.assertEqual(caught.exception.reason, "not a zip project")

    def test_a_directory_at_the_cap_is_read(self):
        data = zip_with([("a.lsc", b"x")])
        size = struct.unpack_from("<I", data, data.rindex(b"PK\x05\x06") + 12)[0]
        with mock.patch.object(container, "ZIP_DIRECTORY_CAP", size):
            self.assertEqual(read_member(data, "a.lsc"), b"x")
        with mock.patch.object(container, "ZIP_DIRECTORY_CAP", size - 1):
            self.assertEqual(classify(data).kind, UNKNOWN)

    def test_a_zip_with_a_damaged_directory_is_unknown(self):
        data = zip_with([("a.lsc", b"x")])
        damaged = data.replace(b"PK\x01\x02", b"PK\x01\x00")
        self.assertNotEqual(damaged, data)
        info = classify(damaged)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("unreadable zip", info.reason)

    def test_a_zip_without_an_end_record_is_unknown_and_so_is_one_cut_in_it(self):
        for data in (b"PK\x03\x04" + b"\x00" * 40, zip_with([("a", b"x")])[:-10]):
            self.assertEqual((classify(data).kind, classify(data).reason), (UNKNOWN, "zip has no end record"))
        cut_end = b"PK\x03\x04" + b"\x00" * 10 + b"PK\x05\x06" + b"\x00" * 5
        self.assertEqual((classify(cut_end).kind, classify(cut_end).reason), (UNKNOWN, "zip has no end record"))

    def test_member_names_with_a_path_are_only_names(self):
        data = zip_with([("../../etc/x.lsc", Enc().header().bytes())])
        info = classify(data)
        self.assertEqual(([m.name for m in info.members], info.members[0].kind), (["../../etc/x.lsc"], PLAIN))
        self.assertEqual(len(read_member(data, "../../etc/x.lsc")), 22)


if __name__ == "__main__":
    unittest.main()
