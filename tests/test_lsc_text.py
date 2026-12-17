"""The text helpers every piece of file text goes through (safe_text, clean_text) and what they do with a huge or odd string. Plain strings in, no streams."""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from lscstream.circuit_model import clean_text, quote_text, safe_text  # noqa: E402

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


class WorkDoesNotGrowWithTheString(unittest.TestCase):
    """Slice first, transform after: a string that many blocks share must cost the same for each of them."""

    def cpu(self, call) -> float:
        start = time.process_time()
        call()
        return time.process_time() - start

    def test_safe_text_and_quote_text_look_only_at_the_limit(self):
        text = "\n" * HUGE
        self.assertLess(self.cpu(lambda: safe_text(text, 20)), CPU_BUDGET)
        self.assertLess(self.cpu(lambda: quote_text(text, 20)), CPU_BUDGET)

    def test_clean_text_looks_only_at_its_window(self):
        self.assertLess(self.cpu(lambda: clean_text("x " * HUGE, 20)), CPU_BUDGET)


if __name__ == "__main__":
    unittest.main()
