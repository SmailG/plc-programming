"""LOGO! circuit spec: header spelling, bounded messages, open sources, the loops that must go on after a finding, the example's arming delay."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from logo_support import HEADER, codes, raw_check_logo  # noqa: E402
from plccheck.logo import logo_summary  # noqa: E402
from plccheck.logo_parse import parse  # noqa: E402

SKILL = HERE.parent / "skills" / "siemens-logo"
EXAMPLE = SKILL / "assets" / "two-speed-motor.logospec"


class Header(unittest.TestCase):
    def test_the_product_spelling_with_an_exclamation_mark_is_the_same_header(self):
        self.assertEqual(codes("LOGO! 0BA6\nBASE LOGO! 230RC\nB1 AND I1\nQ1 = B1\n"), [])
        self.assertEqual(codes("LOGO! 0BA6\nLOGO 0BA6\nBASE 230RC\n"), ["LG005@2"])  # both spellings are one key
        self.assertEqual(codes("LOGOS 0BA6\nBASE 230RC\n"), ["LG005@None", "LG005@1"])  # control: not any word that starts like it

    def test_a_base_name_may_hold_an_underscore(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24_RC\nB1 AND I1\nQ1 = B1\n"), [])


class OpenSource(unittest.TestCase):
    def test_an_open_input_is_no_source_of_an_output_or_flag(self):
        for line in ("Q1 = X", "Q1 = x", "M1 = X"):
            with self.subTest(line=line):
                self.assertEqual(codes(HEADER + line + "\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "Q1 = Lo\nB1 AND I1 X\nX1 = B1\n"), [])  # control: a constant, an open input, a parked output


class ChecksGoOnAfterAFinding(unittest.TestCase):
    def test_functions_are_checked_without_a_generation(self):
        self.assertIn("LG004@3", codes("BASE 230RC\nB1 AND I1\nB2 FOO I1\n"))

    def test_modules_after_a_known_one_are_checked_on_an_unknown_base(self):
        self.assertIn("LG005@4", codes("LOGO 0BA6\nBASE NOPE\nMODULE DM8 230R\nMODULE FOO\n"))

    def test_a_loop_behind_an_undefined_block_is_found(self):
        self.assertIn("LG006", {c[:5] for c in codes(HEADER + "B1 AND B9 B2\nB2 AND B1\nQ1 = B1\n")})


class MessagesAreBounded(unittest.TestCase):
    """The hook hands the messages to Claude: a token of any length from the file must not come back whole."""

    def test_no_message_grows_with_the_token(self):
        big = "A" * 100_000
        for line in (f"LOGO 0BA6\nBASE {big}\nQ1 = I99", f"LOGO {big}", f"MODULE {big}", f"IO !{big}1", f"IO {big}1", f"IO I1 {big}\nIO I2 {big}", f"B1 {big} I1",
                     f"B1 AND {big}", f"B1 AND {big}1", f"B1 AND ?{big}", f"{big}1 = B1", f"Q1 = !{big}", f"Q1 = {big}", big,
                     f"B1 AND I1 ; {big}=1", f"B1 AND I1 ; ret={big}", f"B1 ON_DELAY I1 ; T={big}"):
            with self.subTest(line=line[:16]):
                head = HEADER if not line.startswith("LOGO") else ""
                found = raw_check_logo(head + line + "\n")
                self.assertTrue(found)
                self.assertLess(max(len(f.message) for f in found), 700)


class Example(unittest.TestCase):
    def test_the_latch_arms_through_an_on_delay(self):
        """At power return a held button may be read after I7: an undelayed arm condition would take it as released and start the motor."""
        spec = parse(EXAMPLE.read_text(encoding="utf-8"))
        blocks = {number: (func, inputs) for _, number, func, inputs, _ in spec.blocks}
        latches = [inputs for func, inputs in blocks.values() if func == "LATCHING_RELAY"]
        self.assertEqual(len(latches), 1)
        delay = int(latches[0][0][1:])
        func, inputs = blocks[delay]
        self.assertEqual(func, "ON_DELAY")
        self.assertIn(("t", "0.50s"), spec.params[delay])  # the docs state 0.5 s; a zero delay protects nothing
        self.assertEqual(blocks[int(inputs[0][1:])][0], "AND")

    def test_the_documented_totals_line_is_the_examples(self):
        doc = (SKILL / "references" / "circuit-spec-format.md").read_text(encoding="utf-8")
        quoted = re.search(r"`(LOGO! 0BA6 totals: blocks [^`]+)`", doc).group(1)
        self.assertEqual(quoted, logo_summary(EXAMPLE.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
