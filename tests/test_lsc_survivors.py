"""Small corners of the converter and the compare that mutation testing showed nothing pinned. SYNTHETIC streams only."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_to_logospec  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402

from lsc_circuit_synth import B, In, amplifier, circuit_bytes  # noqa: E402
from test_lsc_to_logospec import complete_circuit  # noqa: E402


def read(blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(blocks, **kw)))


class Comments(unittest.TestCase):
    def test_a_comment_for_a_block_the_circuit_does_not_have_is_dropped_without_an_error(self):
        i1 = B("InputBlock", 1, prefix="I")
        circuit = read([i1, B("NotBlock", 1, [In("1", i1)])], comments={"B9": "ghost", "B12345": "five digits", "B1": "real"})
        self.assertEqual(circuit.blocks[1].notes, ['file text, comment: "real"'])
        self.assertEqual((circuit.terminal_comments, circuit.notes), ({}, []))


class OutputBlocks(unittest.TestCase):
    def test_an_output_with_no_input_or_with_two_is_refused_with_the_count(self):
        i1 = B("InputBlock", 1, prefix="I")
        for inputs, count in (([], 0), ([In("1", i1), In("2", i1)], 2)):
            with self.subTest(count):
                with self.assertRaises(LscUnsupported) as caught:
                    read([i1, B("OutputBlock", 1, inputs, prefix="Q")])
                self.assertIn("has %d inputs, expected one" % count, caught.exception.reason)


class Compared(unittest.TestCase):
    DESIGN = "LOGO 0BA8\nB1 NOT I1\nQ1 = B1\n"

    def compare(self, design, data=None):
        designed, _ = circuit_from_spec(design)
        return compare(designed, extract_circuit(parse_stream(data or complete_circuit())))

    def test_a_negated_open_input_past_the_terminals_is_a_difference_a_plain_one_is_not(self):
        self.assertEqual(self.compare(self.DESIGN.replace("NOT I1", "NOT I1 X"))[0], [])
        differences, _ = self.compare(self.DESIGN.replace("NOT I1", "NOT I1 !X"))
        self.assertEqual([d.code for d in differences], ["LC003"])
        self.assertIn("past the terminals", differences[0].message)

    def test_gain_and_offset_compare_as_numbers_not_as_text(self):
        i1 = B("InputBlock", 1, prefix="I")
        data = circuit_bytes([i1, B("AmplifierBlock", 1, [In("Ax", i1), In("Par", param=amplifier("Sensor0to10V", 200, 170))])])
        design = "LOGO 0BA8\nB1 AI_AMPLIFIER I1 ; gain=%s ; offset=%s\n"
        differences, skipped = self.compare(design % ("2.0", "170"), data)
        self.assertEqual((differences, [f.message for f in skipped]), ([], ["B1 not carried: the sensor setting not compared: not carried from the file"]))
        differences, skipped = self.compare(design % ("2", "170.0"), data)
        self.assertEqual((differences, [f.message for f in skipped]), ([], ["B1 not carried: the sensor setting not compared: not carried from the file"]))
        differences, _ = self.compare(design % ("2.0", "171"), data)
        self.assertEqual([d.code for d in differences], ["LC005"])
        differences, _ = self.compare(design % ("2.0", "abc"), data)  # not a number: compared as text, and different
        self.assertEqual([d.code for d in differences], ["LC005"])


class Header(unittest.TestCase):
    def test_the_header_names_the_file_not_the_directory_it_was_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "plant.lsc"
            path.parent.mkdir()
            path.write_bytes(complete_circuit())
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(lsc_to_logospec.main([str(path)]), 0)
        self.assertIn("# Converted by scripts/lsc_to_logospec.py from \"plant.lsc\"\n", out.getvalue())
        self.assertNotIn(tmp, out.getvalue())


if __name__ == "__main__":
    unittest.main()
