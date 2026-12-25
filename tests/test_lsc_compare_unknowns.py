"""`--compare`: what the converter could not carry from the file is listed as not compared, never passed over.

The invariant: compare(a file, the spec converted from that same file) reports as many items not compared as the conversion has unknowns,
and no difference. Everything is SYNTHETIC.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import circuit_comments as comments_module  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from plccheck.logo_parse import parse  # noqa: E402

from lsc_circuit_synth import B, In, amplifier, circuit_bytes, relay_parameter, timer  # noqa: E402


def every_kind_of_unknown() -> bytes:
    """One block of each kind of unknown the converter has: an undecoded time, a retentive block, a sensor, a link, a function the spec has
    no key for, undecoded keys, and an output read through a negation."""
    i1, i2 = B("InputBlock", 1, prefix="I"), B("InputBlock", 2, prefix="I")
    on_delay = B("OnDelayBlock", 1, [In("Trg", i1), In("Par", param=timer("Minutes", 60500))])                       # T=?
    latch = B("LatchingRelayBlock", 2, [In("S", i1), In("R", i2), In("Par", param=relay_parameter(True))])         # ret=?
    amp = B("AmplifierBlock", 3, [In("Ax"), In("Par", param=amplifier("SensorPT100", 0, 0))])                       # gain=? offset=?
    pulse = B("PulseRelayBlock", 4, [In("Trg", i1), In("S"), In("R"), In("Par", param=relay_parameter(False))])      # not carried
    counter = B("CounterBlock", 5, [In("R"), In("Cnt", i1), In("Dir"), In("Par", param=relay_parameter(False)), In("Off", link=("Off", i2))])  # keys and a link
    gen = B("AsymPulseGeneratorBlock", 6, [In("En", i1), In("Par", param=timer("Minutes", 60000))])                 # TH=? TL=?
    return circuit_bytes([i1, i2, on_delay, latch, amp, pulse, counter, gen,
                          B("OutputBlock", 1, [In("1", on_delay, neg=True)], prefix="Q"),                      # Q1 reads !B1
                          B("OutputBlock", 2, [In("1", latch)], prefix="Q")], names={"I1": "start", "I2": "stop"})


def converted(data: bytes):
    circuit = extract_circuit(parse_stream(data))
    return circuit, write_logospec(circuit, "c.lsc", base="12/24RCE")


class Invariant(unittest.TestCase):
    def check(self, data: bytes):
        circuit, text = converted(data)
        designed, syntax = circuit_from_spec(text)
        self.assertEqual(syntax, [])
        differences, not_compared = compare(designed, circuit)
        self.assertEqual([f.message for f in differences], [])
        self.assertEqual(len(not_compared), circuit.total_unknowns(), [f.message for f in not_compared])
        return circuit, not_compared

    def test_a_file_with_every_kind_of_unknown_compares_with_its_own_spec_as_all_not_compared(self):
        circuit, not_compared = self.check(every_kind_of_unknown())
        self.assertGreaterEqual(circuit.total_unknowns(), 12)
        listed = "\n".join(f.message for f in not_compared)
        for what in ("B1 T=?", "B2 ret=?", "B3 gain=?", "B3 offset=?", "B4 not carried", "B6 TH=?", "B5 On=?", "B5 parameter \"Off\"", "Q1 reads !B1"):
            with self.subTest(what):
                self.assertIn(what, listed)

    def test_a_complete_file_has_nothing_not_compared(self):
        i1 = B("InputBlock", 1, prefix="I")
        gate = B("NotBlock", 1, [In("1", i1)])
        circuit, not_compared = self.check(circuit_bytes([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")]))
        self.assertEqual((circuit.total_unknowns(), not_compared), (0, []))

    def test_the_note_that_comment_lines_were_cut_is_listed_too(self):
        i1 = B("InputBlock", 1, prefix="I")
        outs = [B("OutputBlock", n, [In("1", i1)], prefix="Q") for n in range(1, 6)]
        with mock.patch.object(comments_module, "MAX_COMMENT_LINES", 2):
            circuit, not_compared = self.check(circuit_bytes([i1] + outs, comments={"Q%d" % n: "c%d" % n for n in range(1, 6)}))
        self.assertEqual(circuit.total_unknowns(), 1)
        self.assertIn("3 more comment lines not shown", not_compared[0].message)

    def test_each_item_points_at_its_blocks_line_in_the_design_and_a_circuit_item_at_none(self):
        i1 = B("InputBlock", 1, prefix="I")
        relay = B("LatchingRelayBlock", 1, [In("S", i1), In("R"), In("Par", param=relay_parameter(True))])
        circuit, text = converted(circuit_bytes([i1, relay, B("OutputBlock", 1, [In("1", i1, neg=True)], prefix="Q")]))
        designed, _ = circuit_from_spec(text)
        _, not_compared = compare(designed, circuit)
        lines = {f.message.split(" not compared")[0]: f.line for f in not_compared}
        self.assertEqual(lines, {"B1 ret=?": designed.blocks[1].line, "circuit: Q1 reads !I1": None})

    def test_a_file_side_placeholder_is_listed_once_not_twice(self):
        circuit, not_compared = self.check(every_kind_of_unknown())
        listed = [f.message for f in not_compared]
        self.assertEqual(len(listed), len(set(listed)))


class FileSideAgainstADesign(unittest.TestCase):
    def test_the_file_side_items_are_listed_even_when_the_design_has_a_real_value(self):
        circuit, text = converted(every_kind_of_unknown())
        designed, _ = circuit_from_spec(text.replace("ret=?", "ret=on"))
        differences, not_compared = compare(designed, circuit)
        self.assertEqual([f.message for f in differences], [])
        self.assertIn("B2 ret=?", "\n".join(f.message for f in not_compared))
        self.assertEqual(len(not_compared), circuit.total_unknowns())

    def test_a_file_ret_unknown_against_a_design_ret_on_is_not_compared_and_not_a_difference(self):
        i1 = B("InputBlock", 1, prefix="I")
        relay = B("LatchingRelayBlock", 1, [In("S", i1), In("R"), In("Par", param=relay_parameter(True))])
        circuit, text = converted(circuit_bytes([i1, relay, B("OutputBlock", 1, [In("1", relay)], prefix="Q")]))
        designed, _ = circuit_from_spec(text.replace("ret=?", "ret=on"))
        differences, not_compared = compare(designed, circuit)
        self.assertEqual(([f.code for f in differences], [f.code for f in not_compared]), ([], ["LC090"]))

    def test_a_design_placeholder_against_a_known_file_value_is_listed_as_the_designs(self):
        i1 = B("InputBlock", 1, prefix="I")
        relay = B("LatchingRelayBlock", 1, [In("S", i1), In("R"), In("Par", param=relay_parameter(False))])
        circuit, text = converted(circuit_bytes([i1, relay, B("OutputBlock", 1, [In("1", relay)], prefix="Q")]))
        designed, _ = circuit_from_spec(text.replace("ret=off", "ret=?") if "ret=off" in text else text.replace("LATCHING_RELAY I1", "LATCHING_RELAY I1 ; ret=?"))
        _, not_compared = compare(designed, circuit)
        self.assertEqual([f.message for f in not_compared], ["B1 ret not compared: the design has ?"])

    def test_an_output_read_through_a_negation_is_not_identical_to_a_design_without_it(self):
        i1 = B("InputBlock", 1, prefix="I")
        circuit, _ = converted(circuit_bytes([i1, B("OutputBlock", 1, [In("1", i1, neg=True)], prefix="Q")]))
        designed, _ = circuit_from_spec("LOGO 0BA8\nBASE 12/24RCE\n")
        differences, not_compared = compare(designed, circuit)
        self.assertEqual(len(not_compared), 1)
        self.assertIn("Q1 reads !I1", not_compared[0].message)

    def test_the_design_parses_the_converted_spec_without_errors(self):
        _, text = converted(every_kind_of_unknown())
        self.assertEqual([f for f in parse(text).out if f.severity == "error"], [])


if __name__ == "__main__":
    unittest.main()
