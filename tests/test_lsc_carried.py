"""Things the file holds that once left the converter without a `?`, a "not carried" comment or an exit code. All SYNTHETIC."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lsc_circuit_synth import B, In, circuit_bytes  # noqa: E402
from test_lsc_to_logospec import run  # noqa: E402

EMPTY_DESIGN = "LOGO 0BA8\nBASE 12/24RCE\n"


class InvertedOpenOutput(unittest.TestCase):
    def test_an_inverted_unconnected_output_or_flag_is_not_carried_and_the_compare_says_so(self):
        for cls, prefix, target in (("OutputBlock", "Q", "Q1"), ("MarkerBlock", "M", "M1")):
            with self.subTest(cls):
                data = circuit_bytes([B(cls, 1, [In("1", neg=True)], prefix=prefix)])
                code, out, _ = run(data)
                self.assertEqual(code, 1)
                self.assertIn("# not carried: %s " % target, out)
                code, out, _ = run(data, designed=EMPTY_DESIGN)
                self.assertEqual(code, 3, out)
                self.assertIn("circuit: %s reads !X not compared" % target, out)

    def test_a_plain_unconnected_output_is_silent(self):
        data = circuit_bytes([B("OutputBlock", 1, [In("1")], prefix="Q")])
        code, out, _ = run(data)
        self.assertEqual(code, 0)
        self.assertNotIn("not carried", out)
        self.assertEqual(run(data, designed=EMPTY_DESIGN)[0], 0)


if __name__ == "__main__":
    unittest.main()
