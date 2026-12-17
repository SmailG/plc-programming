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

from lscstream import circuit as circuit_module, circuit_comments as comments_module, circuit_params  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lscstream.circuit_model import LscUnsupported  # noqa: E402

from lsc_circuit_synth import (  # noqa: E402
    B, PARAMETER_ANALOG_IN, PARAMETER_ITEM, PKG, VECTOR, Arr, Cls, In, Inst, circuit_bytes, relay_parameter,
)


def comments_circuit(count: int):
    i1 = B("InputBlock", 1, prefix="I")
    outs = [B("OutputBlock", k, [In("1", i1)], prefix="Q") for k in range(1, count + 1)]
    comments = {"Q%d" % k: "comment %d" % k for k in range(1, count + 1)}
    return parse_stream(circuit_bytes([i1] + outs, comments=comments))


class CommentLines(unittest.TestCase):
    def test_comment_lines_past_the_cap_are_replaced_by_one_counted_note(self):
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 10):
            circuit = extract_circuit(comments_circuit(25))
        text = write_logospec(circuit, "t.lsc")
        shown = [line for line in text.splitlines() if "file text, comment" in line]
        self.assertEqual(len(shown), 10)
        self.assertIn("# not carried: 15 more comment lines not shown (at most 10 are written)", text)
        self.assertEqual(circuit.total_unknowns(), 1)

    def test_a_circuit_at_the_cap_loses_nothing_and_counts_no_unknown(self):
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 10):
            circuit = extract_circuit(comments_circuit(10))
        self.assertEqual(len(circuit.terminal_comments), 10)
        self.assertEqual(circuit.total_unknowns(), 0)
        self.assertNotIn("not shown", write_logospec(circuit, "t.lsc"))

    def test_the_circuit_notes_are_cut_first_and_at_the_cap(self):
        i1 = B("InputBlock", 1, prefix="I")
        outs = [B("OutputBlock", k, [In("1", i1, neg=True)], prefix="Q") for k in range(1, 5)]  # four inverted outputs: four circuit notes
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 2):
            circuit = extract_circuit(parse_stream(circuit_bytes([i1] + outs)))
        self.assertEqual(len(circuit.notes), 2 + 1)
        self.assertEqual(circuit.total_unknowns(), 4 + 1)

    def test_what_the_terminal_comments_use_is_not_left_for_the_block_notes(self):
        i1 = B("InputBlock", 1, prefix="I")
        pulses = [B("AsymPulseGeneratorBlock", k, [In("En", i1)]) for k in range(1, 4)]  # TH and TL are `?` with a note each: six block notes
        outs = [B("OutputBlock", k, [In("1", pulses[0])], prefix="Q") for k in (1, 2)]
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 3):
            circuit = extract_circuit(parse_stream(circuit_bytes([i1] + pulses + outs, comments={"Q1": "a", "Q2": "b"})))
        block_notes = sum(len(b.notes) for b in circuit.blocks.values())
        self.assertEqual((len(circuit.terminal_comments), block_notes, len(circuit.notes)), (2, 1, 1))

    def test_notes_that_carry_an_unknown_keep_their_count_when_their_line_is_cut(self):
        i1 = B("InputBlock", 1, prefix="I")
        blocks = [i1] + [B("MessageBlock", k, [In("En", i1)]) for k in range(1, 8)]
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 3):
            circuit = extract_circuit(parse_stream(circuit_bytes(blocks)))
        self.assertEqual(circuit.total_unknowns(), 7 + 1)
        self.assertEqual(sum(len(b.notes) for b in circuit.blocks.values()) + len(circuit.notes), 3 + 1)


class ConnectorCaps(unittest.TestCase):
    def read(self, block):
        return extract_circuit(parse_stream(circuit_bytes([B("InputBlock", 1, prefix="I"), block])))

    def pulse_relay_with(self, parameter_pins: int):
        return B("PulseRelayBlock", 1, [In("Trg"), In("S"), In("R")] + [In("Par%d" % k, param=relay_parameter()) for k in range(parameter_pins)])

    def test_a_block_with_more_in_connectors_than_the_cap_is_refused_naming_the_block_and_the_count(self):
        with mock.patch.object(circuit_module, "MAX_IN_CONNECTORS", 8):
            with self.assertRaises(LscUnsupported) as caught:
                self.read(self.pulse_relay_with(6))
        self.assertIn("PulseRelayBlock B1 has 9 input connectors; the converter reads at most 8", caught.exception.reason)

    def test_a_block_with_exactly_the_cap_is_read(self):
        with mock.patch.object(circuit_module, "MAX_IN_CONNECTORS", 8):
            self.assertEqual(self.read(self.pulse_relay_with(5)).blocks[1].function, "PULSE_RELAY")

    def test_an_output_with_more_in_connectors_than_the_cap_is_refused_too(self):
        i1 = B("InputBlock", 1, prefix="I")
        out = B("OutputBlock", 1, [In("1", i1)] + [In("Par%d" % k, param=relay_parameter()) for k in range(9)], prefix="Q")
        with mock.patch.object(circuit_module, "MAX_IN_CONNECTORS", 8):
            with self.assertRaises(LscUnsupported) as caught:
                extract_circuit(parse_stream(circuit_bytes([i1, out])))
        self.assertIn("OutputBlock Q1 has 10 input connectors", caught.exception.reason)

    def links(self, count: int):
        items = [Inst(PARAMETER_ANALOG_IN, fPreviousConnector=None, parameterItem=Inst(PARAMETER_ITEM, fIdentifier="P%d" % k)) for k in range(count)]
        vector = Inst(VECTOR, elementCount=count, elementData=Arr("[Ljava/lang/Object;", items))
        block = B("OnDelayBlock", 1, [In("Trg")])
        block.inst.values["fParameterInConnectors"] = vector
        return block

    def test_a_block_with_more_parameter_connections_than_the_cap_is_refused(self):
        with mock.patch.object(circuit_module, "MAX_PARAMETER_LINKS", 4):
            with self.assertRaises(LscUnsupported) as caught:
                self.read(self.links(5))
        self.assertIn("OnDelayBlock B1: the parameter connections has 5 entries; the converter reads at most 4", caught.exception.reason)
        with mock.patch.object(circuit_module, "MAX_PARAMETER_LINKS", 4):
            self.assertEqual(self.read(self.links(4)).blocks[1].function, "ON_DELAY")


class RawSummary(unittest.TestCase):
    def convert_wide(self, fields: int):
        cls = Cls(PKG + "Wide", [("I", "f%d" % k, None) for k in range(fields)])
        param = Inst(cls, **{"f%d" % k: k for k in range(fields)})
        blocks = [B("InputBlock", 1, prefix="I"), B("OnOffDelayBlock", 1, [In("Trg"), In("Par", param=param)])]
        return extract_circuit(parse_stream(circuit_bytes(blocks))).blocks[1]

    def test_the_summary_stops_at_ten_entries(self):
        note = self.convert_wide(50).notes[0]
        self.assertIn("f9=9", note)
        self.assertNotIn("f10=10", note)

    def test_the_summary_stops_at_the_field_budget(self):
        with mock.patch.object(circuit_params, "RAW_FIELDS", 4):
            note = self.convert_wide(50).notes[0]
        self.assertIn("raw: f0=0, f1=1, f2=2, f3=3", note)
        self.assertNotIn("f4=4", note)

    def test_the_raw_summary_of_one_parameter_is_computed_once_for_all_its_keys(self):
        with mock.patch.object(circuit_params, "raw_values", wraps=circuit_params.raw_values) as spy:
            block = self.convert_wide(5)
        self.assertEqual((len(circuit_params.PARAM_KEYS["ONOFF_DELAY"]), spy.call_count), (2, 1))
        self.assertEqual(len(block.notes), 3)  # TH, TL and the retentive setting

    def test_a_parameter_object_that_many_blocks_hold_is_summarised_once_for_the_whole_circuit(self):
        shared = [Inst(Cls(PKG + "Shared%d" % j, [("I", "v", None)]), v=j) for j in range(3)]
        blocks = [B("MessageBlock", k, [In("P%d" % j, param=shared[j]) for j in range(3)]) for k in range(1, 7)]
        with mock.patch.object(circuit_params, "raw_values", wraps=circuit_params.raw_values) as spy:
            circuit = extract_circuit(parse_stream(circuit_bytes(blocks)))
        self.assertEqual(spy.call_count, 3)  # six blocks, three objects
        notes = [block.notes[-1] for block in circuit.blocks.values()]
        self.assertEqual(len(notes), 6)
        self.assertEqual(len(set(notes)), 1)
        self.assertIn("raw: v=0; v=1; v=2", notes[0])

    def test_a_field_that_is_not_shown_costs_no_text_work(self):
        def text_calls(fields: int) -> int:
            cls = Cls(PKG + "Hollow", [("L", "f%d" % k, "Ljava/lang/Object;") for k in range(fields)])
            blocks = [B("InputBlock", 1, prefix="I"), B("OnOffDelayBlock", 1, [In("Trg"), In("Par", param=Inst(cls, **{"f%d" % k: None for k in range(fields)}))])]
            stream = parse_stream(circuit_bytes(blocks))
            with mock.patch.object(circuit_params, "safe_text", wraps=circuit_params.safe_text) as spy:
                extract_circuit(stream)
            return spy.call_count
        self.assertEqual(text_calls(400), text_calls(8))


class Windows(unittest.TestCase):
    def comment_notes(self, text: str):
        i1 = B("InputBlock", 1, prefix="I")
        circuit = extract_circuit(parse_stream(circuit_bytes([i1, B("NotBlock", 1, [In("1", i1)])], comments={"B1": text})))
        return circuit.blocks[1].notes

    def test_a_default_comment_in_parentheses_or_a_blank_one_is_dropped(self):
        self.assertEqual(self.comment_notes("(AND)"), [])
        self.assertEqual(self.comment_notes("   "), [])

    def test_a_long_text_in_parentheses_is_a_comment_not_a_default_one(self):
        self.assertEqual(len(self.comment_notes("(" + "x" * comments_module.TEXT_WINDOW + ")")), 1)

    def test_a_text_that_is_blank_only_at_its_start_is_a_comment(self):
        self.assertEqual(len(self.comment_notes(" " * 10 + "x")), 1)

    def test_a_text_blank_for_the_whole_window_is_dropped_whatever_follows(self):
        self.assertEqual(self.comment_notes(" " * comments_module.TEXT_WINDOW + "x"), [])


if __name__ == "__main__":
    unittest.main()
