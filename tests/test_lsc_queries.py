"""The questions a parsed stream answers: saver version, the circuit's diagram, the hardware class, histogram. SYNTHETIC streams only."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lsc_synth import Enc  # noqa: E402

from test_lsc_stream import DIAGRAM, VERSION, parse  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
