"""Caps of the converter: how much of a circuit's text and structure it will carry before it says so or refuses.

SYNTHETIC streams only. The cap constants are lowered through the module so a test needs a handful of blocks, not thousands; the real values
and the corpus maxima they were chosen from are in the comment above each constant in circuit.py.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import circuit as circuit_module  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import B, In, circuit_bytes  # noqa: E402


def comments_circuit(count: int):
    i1 = B("InputBlock", 1, prefix="I")
    outs = [B("OutputBlock", k, [In("1", i1)], prefix="Q") for k in range(1, count + 1)]
    comments = {"Q%d" % k: "comment %d" % k for k in range(1, count + 1)}
    return parse_stream(circuit_bytes([i1] + outs, comments=comments))


class CommentLines(unittest.TestCase):
    def test_comment_lines_past_the_cap_are_replaced_by_one_counted_note(self):
        with mock.patch.object(circuit_module, "MAX_COMMENT_LINES", 10):
            circuit = extract_circuit(comments_circuit(25))
        text = write_logospec(circuit, "t.lsc")
        shown = [line for line in text.splitlines() if "file text, comment" in line]
        self.assertEqual(len(shown), 10)
        self.assertIn("# not carried: 15 more comment lines not shown (at most 10 are written)", text)
        self.assertEqual(circuit.total_unknowns(), 1)

    def test_a_circuit_at_the_cap_loses_nothing_and_counts_no_unknown(self):
        with mock.patch.object(circuit_module, "MAX_COMMENT_LINES", 10):
            circuit = extract_circuit(comments_circuit(10))
        self.assertEqual(len(circuit.terminal_comments), 10)
        self.assertEqual(circuit.total_unknowns(), 0)
        self.assertNotIn("not shown", write_logospec(circuit, "t.lsc"))

    def test_notes_that_carry_an_unknown_keep_their_count_when_their_line_is_cut(self):
        i1 = B("InputBlock", 1, prefix="I")
        blocks = [i1] + [B("MessageBlock", k, [In("En", i1)]) for k in range(1, 8)]
        with mock.patch.object(circuit_module, "MAX_COMMENT_LINES", 3):
            circuit = extract_circuit(parse_stream(circuit_bytes(blocks)))
        self.assertEqual(circuit.total_unknowns(), 7 + 1)
        self.assertEqual(sum(len(b.notes) for b in circuit.blocks.values()) + len(circuit.notes), 3 + 1)


if __name__ == "__main__":
    unittest.main()
