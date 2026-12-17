"""The LSC container layer on SYNTHETIC streams: what it classifies, what it parses, what it answers.

The classes, serialVersionUIDs and fields are invented, except the three class names the reader looks
for (Version, WiringDiagram, AbstractFigure) and the few field names it reads from them. The bytes come
from the encoder in lsc_synth.py, and the expected values are written out by hand, so a test fails when
the parser misreads the grammar and not only when it disagrees with the encoder. Whether the grammar matches Soft Comfort's own files is checked on real
files by test_lsc_corpus.py, which is opt-in and commits none of them.
"""

from __future__ import annotations

import io
import math
import struct
import sys
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container  # noqa: E402
from lscstream.container import ENCRYPTED, PLAIN, UNKNOWN, ZIP, classify, parse_stream  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.model import BlockData, ClassRef, JArray, JEnum  # noqa: E402
from lsc_synth import (  # noqa: E402
    SC_BLOCK_DATA, SC_ENUM, SC_EXTERNALIZABLE, SC_SERIALIZABLE, SC_WRITE_METHOD, TC_BLOCKDATALONG, TC_EXCEPTION,
    TC_LONGSTRING, TC_PROXYCLASSDESC, TC_RESET, Enc,
)

STR = "Ljava/lang/String;"
BASE_FIELDS = [("I", "version", None), ("L", "label", STR)]
NODE_FIELDS = [("I", "version", None), ("Z", "on", None), ("J", "big", None), ("D", "ratio", None), ("C", "ch", None),
               ("L", "next", "Ldemo/Node;")]
FIGURE = "CH.ifa.draw.standard.AbstractFigure"
VERSION = "DE.siemens.ad.logo.util.Version"
DIAGRAM = "DE.siemens.ad.logo.model.WiringDiagram"


def encrypted_bytes(figures=3) -> bytes:
    """The shape of an encrypted file: magic, a 113 byte first block (four ints, a fifth, 93 filler bytes), then more."""
    block = struct.pack(">5i", 8, 4, 100, figures, 7) + bytes((i * 37 + 11) % 256 for i in range(93))
    return b"\xac\xed\x00\x05\x77\x71" + block + b"\x00\x01"


def parse(enc: Enc):
    return parse_stream(enc.bytes())


def one_node_stream():
    """header, then a Node (extends Base) whose `next` points back at itself."""
    e = Enc().header(8, 2, 100, 0)
    e.u8(0x73)
    e.chain([("demo.Node", NODE_FIELDS, SC_SERIALIZABLE), ("demo.Base", BASE_FIELDS, SC_SERIALIZABLE)])
    node = e.handle()
    e.i32(7).string("base label")
    e.i32(9).u8(1).i64(-5).raw(struct.pack(">d", math.pi)).u16(0x20AC).ref(node)
    return e


class Classify(unittest.TestCase):
    def test_a_plain_stream_reports_its_four_ints(self):
        info = classify(Enc().header(8, 2, 100, 18).bytes())
        self.assertEqual((info.kind, info.header), (PLAIN, (8, 2, 100, 18)))

    def test_an_encrypted_stream_reports_its_four_ints_and_is_never_parsed(self):
        data = encrypted_bytes(figures=17)
        info = classify(data)
        self.assertEqual((info.kind, info.header), (ENCRYPTED, (8, 4, 100, 17)))
        with self.assertRaises(LscError) as caught:
            parse_stream(data)
        self.assertEqual(caught.exception.reason, container.ENCRYPTED_NOTE)
        self.assertIn("does not decrypt", caught.exception.reason)
        self.assertIsNone(caught.exception.offset)

    def test_a_header_cut_short_is_not_a_known_kind(self):
        plain = Enc().header().bytes()
        for cut in (4, 5, 6, 21):
            self.assertEqual(classify(plain[:cut]).kind, UNKNOWN, cut)
        self.assertEqual(classify(plain).kind, PLAIN)
        encrypted = encrypted_bytes()
        for cut in (5, 6, 21):
            self.assertEqual(classify(encrypted[:cut]).kind, UNKNOWN, cut)
        self.assertEqual(classify(encrypted[:22]).kind, ENCRYPTED)

    def test_other_files_are_unknown_with_a_reason(self):
        other_stream = Enc().raw(b"\x74\x00\x03abc").bytes()
        for data in (b"", b"<?xml version='1.0'?>", bytes(range(256)), other_stream):
            info = classify(data)
            self.assertEqual(info.kind, UNKNOWN)
            self.assertTrue(info.reason)
        self.assertIn("first block", classify(other_stream).reason)
        with self.assertRaises(LscError):
            parse_stream(other_stream)

    def test_a_zip_lists_its_members_and_what_each_circuit_is(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("123/plain.lsc", Enc().header(8, 2, 100, 0).bytes())
            z.writestr("123/sealed.LLD", encrypted_bytes())
            z.writestr("123/junk.lsc", b"not a stream")
            z.writestr("net.xml", b"<x/>")
        info = classify(buf.getvalue())
        self.assertEqual(info.kind, ZIP)
        self.assertEqual([(m.name, m.size, m.kind) for m in info.members], [
            ("123/plain.lsc", 22, PLAIN), ("123/sealed.LLD", 6 + 113 + 2, ENCRYPTED), ("123/junk.lsc", 12, UNKNOWN),
            ("net.xml", 4, None)])
        self.assertEqual(info.read_member("net.xml"), b"<x/>")
        with self.assertRaises(LscError) as caught:
            parse_stream(buf.getvalue())
        self.assertIn("not a plain LSC stream", caught.exception.reason)

    def test_a_member_that_is_not_there_is_an_lsc_error(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("a.lsc", b"x")
        with self.assertRaises(LscError) as caught:
            classify(buf.getvalue()).read_member("b.lsc")
        self.assertIn("no member named", caught.exception.reason)


class ParseObjects(unittest.TestCase):
    def test_field_values_come_back_per_class_of_the_chain(self):
        data = one_node_stream().bytes()
        stream = parse_stream(data)
        node, = stream.items
        self.assertEqual((stream.header, stream.end_offset, stream.size), ((8, 2, 100, 0), len(data), len(data)))
        self.assertEqual(node.class_name, "demo.Node")
        self.assertEqual([(d, n) for d, n, _ in node.fields()], [
            ("demo.Base", "version"), ("demo.Base", "label"), ("demo.Node", "version"), ("demo.Node", "on"),
            ("demo.Node", "big"), ("demo.Node", "ratio"), ("demo.Node", "ch"), ("demo.Node", "next")])
        self.assertEqual(node.get("version"), 9)                       # most derived wins
        self.assertEqual(node.get("version", declaring="demo.Base"), 7)
        self.assertEqual(node.get("label"), "base label")
        self.assertIs(node.get("on"), True)
        self.assertEqual(node.get("big"), -5)
        self.assertEqual(node.get("ratio"), math.pi)
        self.assertEqual(node.get("ch"), "€")
        self.assertIs(node.get("next"), node)                          # a back reference is the same object
        self.assertIs(node.follow("next", "next"), node)

    def test_a_missing_field_is_a_key_error_unless_a_default_is_given(self):
        node, = parse(one_node_stream()).items
        with self.assertRaises(KeyError):
            node.get("nothing")
        with self.assertRaises(KeyError):
            node.get("label", declaring="demo.Node")                   # label belongs to Base
        self.assertEqual(node.get("nothing", default=5), 5)
        self.assertIsNone(node.get("label", declaring="demo.Node", default=None))

    def test_follow_stops_at_a_null_and_refuses_a_non_object(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.Holder", [("L", "inner", "Ldemo/Holder;"), ("L", "name", STR)])
        e.null().string("n")
        holder, = parse(e).items
        self.assertIsNone(holder.follow("inner", "name"))
        with self.assertRaises(KeyError):
            holder.follow("name", "anything")

    def test_a_class_that_writes_nothing_is_skipped_but_still_an_ancestor(self):
        e = Enc().header()
        e.u8(0x73)
        e.chain([("demo.Leaf", [("I", "a", None)], SC_SERIALIZABLE), ("demo.Mid", [], SC_SERIALIZABLE),
                 ("demo.Root", [("I", "b", None)], SC_SERIALIZABLE)])
        e.handle()
        e.i32(1).i32(2)                                                # Root writes first
        stream = parse(e)
        leaf, = stream.items
        self.assertEqual([(d, n, v) for d, n, v in leaf.fields()], [("demo.Root", "b", 1), ("demo.Leaf", "a", 2)])
        self.assertEqual([level.desc.name for level in leaf.data], ["demo.Root", "demo.Leaf"])  # Mid wrote nothing, so it has no entry
        self.assertTrue(leaf.is_a("demo.Mid"))
        self.assertEqual(list(stream.instances("demo.Mid")), [leaf])
        self.assertEqual(list(stream.instances("demo.Mid", subclasses=False)), [])
        self.assertEqual(list(stream.instances("demo.Leaf", subclasses=False)), [leaf])
        self.assertEqual(list(stream.instances("demo.Other")), [])

    def test_a_write_method_annotation_holds_block_data_strings_and_objects(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.Logger", [("I", "n", None)], SC_SERIALIZABLE | SC_WRITE_METHOD)
        e.handle()
        e.i32(2)
        e.block(b"\x01\x02")
        e.raw(bytes([TC_BLOCKDATALONG]) + struct.pack(">i", 3) + b"abc")
        e.string("note")
        e.null()
        e.end_block()
        logger, = parse(e).items
        self.assertEqual(logger.get("n"), 2)
        items = logger.data[0].annotation
        self.assertEqual([b.data for b in items[:2]], [b"\x01\x02", b"abc"])
        self.assertTrue(all(isinstance(b, BlockData) for b in items[:2]))
        self.assertEqual(items[2:], ["note", None])

    def test_a_write_method_with_no_fields_still_writes_an_annotation(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.OnlyAnnotation", flags=SC_SERIALIZABLE | SC_WRITE_METHOD)
        e.handle()
        e.block(b"\x07")
        e.end_block()
        only, = parse(e).items
        self.assertEqual([b.data for b in only.data[0].annotation], [b"\x07"])

    def test_a_serializable_class_without_a_write_method_has_no_annotation(self):
        node, = parse(one_node_stream()).items
        self.assertTrue(all(level.annotation is None for level in node.data))

    def test_an_externalizable_class_with_block_data_is_its_annotation(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.Ext", flags=SC_EXTERNALIZABLE | SC_BLOCK_DATA)
        e.handle()
        e.block(b"\x05")
        e.string("x")
        e.end_block()
        ext, = parse(e).items
        self.assertEqual(ext.get("anything", default="none"), "none")
        self.assertEqual([b.data if isinstance(b, BlockData) else b for b in ext.data[0].annotation], [b"\x05", "x"])

    def test_arrays_of_every_kind(self):
        e = Enc().header()
        e.array(lambda en: en.classdesc("[B"), 3)
        e.raw(b"\x01\x02\xff")
        e.array(lambda en: en.classdesc("[I"), 2)
        e.i32(-2).i32(65536)
        e.array(lambda en: en.classdesc("[C"), 2)
        e.u16(0x41).u16(0x20AC)
        e.array(lambda en: en.classdesc("[Z"), 2)
        e.u8(1).u8(0)
        e.array(lambda en: en.classdesc("[J"), 1)
        e.i64(-1)
        e.array(lambda en: en.classdesc("[D"), 1)
        e.raw(struct.pack(">d", 0.5))
        e.array(lambda en: en.classdesc("[Ljava.lang.String;"), 3)
        first = e.string("a")
        e.ref(first).null()
        e.array(lambda en: en.classdesc("[[I"), 1)
        e.array(lambda en: en.classdesc("[I"), 1)
        e.i32(4)
        arrays = parse(e).items
        self.assertTrue(all(isinstance(a, JArray) for a in arrays))
        self.assertEqual([a.items for a in arrays[:6]], [b"\x01\x02\xff", [-2, 65536], ["A", "\u20ac"], [True, False], [-1], [0.5]])
        self.assertEqual(arrays[6].items, ["a", "a", None])
        self.assertEqual(arrays[7].items[0].items, [4])

    def test_an_enum_constant_and_a_class_object(self):
        e = Enc().header()
        flags = SC_SERIALIZABLE | SC_ENUM
        mode = e.chain([("demo.Mode", [], flags), ("java.lang.Enum", [], flags)])
        e.u8(0x7E)                                                     # TC_ENUM: descriptor by reference
        e.ref(mode[0])
        e.handle()
        e.string("ON")
        e.u8(0x76).ref(mode[0])                                         # TC_CLASS
        e.handle()
        enum, klass = parse(e).items[1:]
        self.assertIsInstance(enum, JEnum)
        self.assertEqual((enum.desc.name, enum.name), ("demo.Mode", "ON"))
        self.assertIsInstance(klass, ClassRef)
        self.assertEqual(klass.desc.name, "demo.Mode")

    def test_strings_are_modified_utf8(self):
        e = Enc().header()
        texts = ["plain", "", "a\x00b", "café", "€", "\U0001F600"]
        for text in texts:
            e.string(text)
        e.raw(bytes([TC_LONGSTRING]) + struct.pack(">Q", 3) + b"xyz")
        self.assertEqual(parse(e).items, texts + ["xyz"])

    def test_the_encoder_writes_nul_and_supplementary_characters_the_java_way(self):
        # Hand-written bytes, so the decoder is not tested against the encoder alone.
        data = Enc().header().raw(b"\x74\x00\x03a\xc0\x80").raw(b"\x74\x00\x06\xed\xa0\xbd\xed\xb8\x80").bytes()
        self.assertEqual(parse_stream(data).items, ["a\x00", "\U0001F600"])

    def test_invalid_text_is_an_error_at_the_string(self):
        for body in (b"\xff\xfe", b"\xed\xa0\x80", b"\xc3"):             # not UTF-8; a lone surrogate; a cut sequence
            data = Enc().header().raw(b"\x74" + struct.pack(">H", len(body)) + body).bytes()
            with self.assertRaises(LscError) as caught:
                parse_stream(data)
            self.assertEqual((caught.exception.reason, caught.exception.offset), ("string is not valid modified UTF-8", 25), body)

    def test_a_field_type_name_may_be_a_reference_or_a_long_string(self):
        e = Enc().header()
        e.u8(0x72).raw(b"\x00\x01Q").raw(struct.pack(">Q", 1))
        e.handle()
        e.u8(SC_SERIALIZABLE).u16(3)
        e.u8(ord("L")).raw(b"\x00\x01x")
        name = e.string("Ljava/lang/Object;")
        e.u8(ord("L")).raw(b"\x00\x01y")
        e.ref(name)                                                    # the second field repeats the first one's type name
        e.u8(ord("L")).raw(b"\x00\x01z")
        e.raw(bytes([TC_LONGSTRING]) + struct.pack(">Q", 3) + b"Lq;")
        e.handle()
        e.end_block()
        e.null()
        desc, = parse(e).items
        self.assertEqual([(f.name, f.class_name) for f in desc.fields],
                         [("x", "Ljava/lang/Object;"), ("y", "Ljava/lang/Object;"), ("z", "Lq;")])

    def test_the_top_level_figures_are_the_leading_run_of_figure_objects(self):
        e = Enc().header(8, 2, 100, 2)
        e.u8(0x73)
        figure = e.chain([("demo.Box", [], SC_SERIALIZABLE), (FIGURE, [], SC_SERIALIZABLE)])
        e.handle()
        e.u8(0x73).ref(figure[0])
        e.handle()
        e.u8(0x73).classdesc("demo.Drawing")
        e.handle()
        e.u8(0x73).ref(figure[0])                                      # a figure after the drawing is not part of the run
        e.handle()
        stream = parse(e)
        self.assertEqual(len(stream.items), 4)
        self.assertEqual(len(stream.top_level_figures()), 2)

    def test_header_block_is_not_among_the_items(self):
        stream = parse(Enc().header(7, 0, 150, 5))
        self.assertEqual((stream.header, stream.items, stream.handles), ((7, 0, 150, 5), [], []))
        self.assertEqual(stream.end_offset, stream.size)


class Queries(unittest.TestCase):
    def build(self, versions=((6, 1), (8, 2)), boards=(True,), drawing=0):
        """Version objects, then one WiringDiagram per entry of `boards` (True: it names a board), then
        a drawing whose `fWiringDiagram` is the diagram at index `drawing` (None: no drawing)."""
        e = Enc().header()
        version = None
        for major, minor in versions:
            e.u8(0x73)
            if version is None:
                version = e.classdesc(VERSION, [("I", "majorVersion", None), ("I", "minorVersion", None)])
            else:
                e.ref(version)
            e.handle()
            e.i32(major).i32(minor)
        diagram_desc, diagram_objects = None, []
        for has_board in boards:
            e.u8(0x73)
            if diagram_desc is None:
                diagram_desc = e.classdesc(DIAGRAM, [("L", "fHardware", "Ljava/lang/Object;")])
            else:
                e.ref(diagram_desc)
            diagram_objects.append(e.handle())
            if has_board:
                e.u8(0x73).classdesc("demo.hw.Board")
                e.handle()
            else:
                e.null()
        if drawing is not None:
            e.u8(0x73).classdesc("demo.Drawing", [("L", "fWiringDiagram", "Ljava/lang/Object;")])
            e.handle()
            e.ref(diagram_objects[drawing])
        return parse(e)

    def test_the_saver_version_is_the_last_version_in_the_stream(self):
        stream = self.build()
        version = stream.saver_version()
        self.assertEqual((version.get("majorVersion"), version.get("minorVersion")), (8, 2))

    def test_no_version_object_means_none(self):
        self.assertIsNone(parse(Enc().header()).saver_version())

    def test_the_circuit_is_the_diagram_the_drawing_refers_to_not_the_first_one_found(self):
        for drawing, board in ((0, None), (1, "demo.hw.Board")):
            stream = self.build(boards=(False, True), drawing=drawing)
            diagrams = list(stream.instances(DIAGRAM))
            self.assertEqual(len(diagrams), 2)
            self.assertIs(stream.wiring_diagram(), diagrams[drawing])
            self.assertEqual(stream.hardware_class(), board)

    def test_the_hardware_class_is_the_class_name_of_the_field(self):
        self.assertEqual(self.build().hardware_class(), "demo.hw.Board")
        self.assertIsNone(self.build(boards=(False,)).hardware_class())

    def test_without_a_drawing_there_is_no_circuit_to_name(self):
        stream = self.build(drawing=None)
        self.assertEqual((stream.wiring_diagram(), stream.hardware_class()), (None, None))
        empty = parse(Enc().header())
        self.assertEqual((empty.wiring_diagram(), empty.hardware_class()), (None, None))

    def test_a_drawing_whose_diagram_is_null_names_nothing(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.Drawing", [("L", "fWiringDiagram", "Ljava/lang/Object;")])
        e.handle()
        e.null()
        stream = parse(e)
        self.assertEqual((stream.wiring_diagram(), stream.hardware_class()), (None, None))

    def test_single_and_histogram(self):
        stream = self.build()
        self.assertEqual(stream.single(DIAGRAM).class_name, DIAGRAM)
        self.assertEqual(dict(stream.histogram()), {VERSION: 2, DIAGRAM: 1, "demo.hw.Board": 1, "demo.Drawing": 1})
        with self.assertRaises(LookupError):
            stream.single("demo.Nothing")
        with self.assertRaises(LookupError):
            self.build(boards=(False, False)).single(DIAGRAM)


class Unsupported(unittest.TestCase):
    """Tokens no sample needed fail with their name and where they stand, not as a misparse."""

    def check(self, enc: Enc, text: str, offset: int):
        with self.assertRaises(LscError) as caught:
            parse(enc)
        self.assertIn(text, caught.exception.reason)
        self.assertEqual(caught.exception.offset, offset)

    def test_reset(self):
        self.check(Enc().header().u8(TC_RESET), "TC_RESET", 22)

    def test_exception(self):
        self.check(Enc().header().u8(TC_EXCEPTION), "TC_EXCEPTION", 22)

    def test_a_proxy_class_descriptor(self):
        e = Enc().header().u8(0x73).u8(TC_PROXYCLASSDESC)
        self.check(e, "proxy class descriptor", 23)

    def test_an_externalizable_class_that_writes_no_block_data_names_the_class(self):
        e = Enc().header().u8(0x73)
        e.classdesc("demo.OldExt", flags=SC_EXTERNALIZABLE)
        e.handle()
        self.check(e, "externalizable class demo.OldExt", 22)


if __name__ == "__main__":
    unittest.main()
