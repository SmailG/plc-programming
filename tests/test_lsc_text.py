"""The text helpers every piece of file text goes through (safe_text, clean_text) and what they do with a huge or odd string. Plain strings in, and one synthetic stream to see the spec."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_model import clean_text, quote_text, safe_text  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import B, In, circuit_bytes  # noqa: E402
from linear_support import cpu_clock  # noqa: E402

HUGE = 4_000_000        # characters; escaping all of them takes over a second
CPU_BUDGET = 0.25       # seconds of CPU for a call that must not look past its limit


class Escaping(unittest.TestCase):
    def test_delete_is_escaped_like_any_other_control_character(self):
        self.assertEqual(safe_text("a\x7fb"), "a\\x7fb")
        self.assertEqual(quote_text("a\x7fb"), '"a\\x7fb"')

    def test_a_text_that_fits_but_whose_escapes_do_not_is_cut_with_dots_inside_the_limit(self):
        shown = safe_text("\n" * 10, 12)  # ten characters, twenty once escaped
        self.assertLessEqual(len(shown), 12)
        self.assertTrue(shown.endswith("..."), shown)
        self.assertEqual(safe_text("\n" * 6, 12), "\\n" * 6)  # exactly twelve: fits, no dots

    def test_clean_text_marks_a_cut_even_when_what_was_looked_at_cleans_to_something_short(self):
        # the first 8 * limit characters are blanks but for two letters; the text goes on past them
        self.assertEqual(clean_text("ab" + " " * 1000 + "tail", 10), "ab...")
        self.assertEqual(clean_text("ab", 10), "ab")


class InvisibleCharacters(unittest.TestCase):
    """`isprintable` accepts characters that show as nothing, which can carry a message a reader of the spec does not see."""

    BLANKED = [0x34F, 0x115F, 0x1160, 0x17B4, 0x17B5, *range(0x180B, 0x1810), 0x2800, 0x3164, *range(0xFE00, 0xFE10), 0xFFA0,
               *range(0xE0100, 0xE01F0)]

    def test_each_invisible_character_is_blanked(self):
        for code in self.BLANKED:
            with self.subTest(hex(code)):
                self.assertEqual(clean_text("a" + chr(code) + "b"), "a b")

    def test_letters_ideographs_and_a_combining_accent_stay(self):
        for text in ("\u00e9", "\u4e2d\u6587", "e\u0301", "\u05d0\u05b8", "\u27ff\u2801", "\u034e\u0350"):
            with self.subTest(text=ascii(text)):
                self.assertEqual(clean_text(text), text)

    def test_they_are_gone_from_a_name_a_title_and_a_comment_in_the_spec(self):
        hidden = "".join(map(chr, self.BLANKED))
        i1 = B("InputBlock", 1, prefix="I")
        gate = B("NotBlock", 1, [In("1", i1)], title="ti" + hidden[:40] + "tle")
        data = circuit_bytes([i1, gate], names={"I1": "na" + hidden + "me", "I2": hidden[:5]}, comments={"B1": "com" + hidden[-40:] + "ment"})
        out = write_logospec(extract_circuit(parse_stream(data)), "c.lsc")
        self.assertEqual([ch for ch in out if ord(ch) in self.BLANKED], [])
        for shown in ("IO I1 na me\n", 'title: "ti tle"', 'comment: "com ment"'):
            self.assertIn(shown, out)
        self.assertNotIn("IO I2", out)  # a name of invisible characters only is no name


class WorkDoesNotGrowWithTheString(unittest.TestCase):
    """Slice first, transform after: a string that many blocks share must cost the same for each of them."""

    def cpu(self, call) -> float:
        start = cpu_clock()
        call()
        return cpu_clock() - start

    def test_safe_text_and_quote_text_look_only_at_the_limit(self):
        text = "\n" * HUGE
        self.assertLess(self.cpu(lambda: safe_text(text, 20)), CPU_BUDGET)
        self.assertLess(self.cpu(lambda: quote_text(text, 20)), CPU_BUDGET)

    def test_clean_text_looks_only_at_its_window(self):
        self.assertLess(self.cpu(lambda: clean_text("x " * HUGE, 20)), CPU_BUDGET)


if __name__ == "__main__":
    unittest.main()
