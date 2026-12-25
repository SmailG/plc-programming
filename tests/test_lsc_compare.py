"""Comparing a designed `.logospec` with a circuit read from a (synthetic) file: one finding per difference, by block number."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402

from lsc_circuit_synth import B, In, amplifier, circuit_bytes, relay_parameter, timer  # noqa: E402


def i(n):
    return B("InputBlock", n, prefix="I")


def sample_file(**kw):
    """I1, I2; B1 latching relay S=I1 R=I2; B2 on-delay 5 s on B1; Q1 = B2."""
    i1, i2 = i(1), i(2)
    relay = B("LatchingRelayBlock", 1, [In("S", i1), In("R", i2), In("Par", param=relay_parameter(False))])
    delayed = B("OnDelayBlock", 2, [In("Trg", relay), In("T", param=timer("HighResolutionSeconds", 5000))])
    return extract_circuit(parse_stream(circuit_bytes([i1, i2, relay, delayed, B("OutputBlock", 1, [In("1", delayed)], prefix="Q")], **kw)))


DESIGN = """LOGO 0BA8
BASE 230RCE
B1 LATCHING_RELAY I1 I2 ; ret=off
B2 ON_DELAY B1 ; T=5s ; ret=off
Q1 = B2
"""


def run(design, actual=None):
    designed, syntax = circuit_from_spec(design)
    assert not syntax, syntax
    differences, skipped = compare(designed, actual or sample_file())
    return [f.format("d.logospec") for f in differences], [f.format("d.logospec") for f in skipped]


class Identical(unittest.TestCase):
    def test_a_design_that_matches_has_no_difference_and_nothing_skipped(self):
        self.assertEqual(run(DESIGN), ([], []))

    def test_spelling_that_the_spec_reads_the_same_does_not_differ(self):
        design = DESIGN.replace("I1 I2", "i01   I2").replace("T=5s", "T=05.00S").replace("Q1 = B2", "q01 = b2").replace("ret=off", "RET = OFF")
        self.assertEqual(run(design), ([], []))

    def test_a_time_is_compared_as_a_duration_not_as_text(self):
        self.assertEqual(run(DESIGN.replace("T=5s", "T=5:00s")), ([], []))
        self.assertEqual(run(DESIGN.replace("T=5s", "T=0:05m")), ([], []))  # the same 5 s on another timebase: the duration is what is compared

    def test_a_retentive_setting_left_out_is_off(self):
        self.assertEqual(run(DESIGN.replace(" ; ret=off", "")), ([], []))


class Differences(unittest.TestCase):
    def only(self, design, code):
        differences, _ = run(design)
        self.assertEqual(len(differences), 1, differences)
        self.assertIn(" " + code + ": ", differences[0])
        return differences[0]

    def test_a_swapped_set_and_reset_is_found_by_connector_name_one_line_per_input(self):
        differences, _ = run(DESIGN.replace("I1 I2", "I2 I1"))
        self.assertEqual([d.split(": ", 2)[2] for d in differences], ["B1 input S: design I2, file I1", "B1 input R: design I1, file I2"])
        self.assertTrue(differences[0].startswith("d.logospec:3: error LC003"))

    def test_a_negation_that_differs_is_its_own_finding(self):
        self.assertIn("B1 input S: negation differs (design !I1, file I1)", self.only(DESIGN.replace("B1 LATCHING_RELAY I1", "B1 LATCHING_RELAY !I1"), "LC004"))

    def test_a_different_source_that_is_also_negated_is_a_source_difference(self):
        self.assertIn("B1 input S: design !I3, file I1", self.only(DESIGN.replace("B1 LATCHING_RELAY I1", "B1 LATCHING_RELAY !I3"), "LC003"))

    def test_an_input_open_on_one_side_differs(self):
        self.assertIn("B1 input R: design open, file I2", self.only(DESIGN.replace("I1 I2", "I1 X"), "LC003"))
        self.assertIn("B1 input R: design open, file I2", self.only(DESIGN.replace("I1 I2", "I1"), "LC003"))

    def test_an_input_written_past_the_functions_terminals_is_a_difference(self):
        self.assertIn("past the terminals of LATCHING_RELAY", self.only(DESIGN.replace("I1 I2", "I1 I2 I3"), "LC003"))

    def test_a_different_function_is_one_finding_and_its_details_are_not_compared(self):
        message = self.only(DESIGN.replace("B2 ON_DELAY B1 ; T=5s", "B2 OFF_DELAY B1 ; T=9s"), "LC002")
        self.assertIn("B2 function: design OFF_DELAY, file ON_DELAY", message)

    def test_a_parameter_that_differs_and_one_that_is_on_one_side_only(self):
        self.assertIn("B2 parameter T: design 6s, file 5.00s", self.only(DESIGN.replace("T=5s", "T=6s"), "LC005"))
        self.assertIn("B2 parameter TH: only in the design (3s)", self.only(DESIGN.replace("T=5s", "T=5s ; TH=3s"), "LC005"))
        self.assertIn("B2 parameter T: only in the file (5.00s)", self.only(DESIGN.replace("T=5s ; ", ""), "LC005"))

    def test_an_amplifier_gain_compares_as_a_number(self):
        i1 = i(1)
        amp = B("AmplifierBlock", 1, [In("Ax", i1), In("Par", param=amplifier("Sensor0to10V", 40, 7))])
        actual = extract_circuit(parse_stream(circuit_bytes([i1, amp])))
        design = "LOGO 0BA8\nB1 AI_AMPLIFIER AI1 ; gain=0.40 ; offset=7\n"
        differences, _ = compare(circuit_from_spec(design)[0], actual)
        self.assertEqual([d.message for d in differences], ["B1 input Ax: design AI1, file I1"])
        differences, _ = compare(circuit_from_spec(design.replace("AI1", "I1").replace("0.40", "0.41"))[0], actual)
        self.assertEqual([d.message for d in differences], ["B1 parameter gain: design 0.41, file 0.4"])

    def test_the_sensor_of_an_amplifier_is_an_item_not_compared(self):
        """Two files that differ only in the sensor are both "nothing different found", never "identical"."""
        design = circuit_from_spec("LOGO 0BA8\nB1 AI_AMPLIFIER I1 ; gain=0.4 ; offset=7\n")[0]
        for sensor in ("Sensor0to10V", "SensorNoSensor"):
            i1 = i(1)
            amp = B("AmplifierBlock", 1, [In("Ax", i1), In("Par", param=amplifier(sensor, 40, 7))])
            differences, skipped = compare(design, extract_circuit(parse_stream(circuit_bytes([i1, amp]))))
            with self.subTest(sensor):
                self.assertEqual(differences, [])
                self.assertEqual([f.message for f in skipped], ["B1 not carried: the sensor setting not compared: not carried from the file"])

    def test_a_retentive_setting_that_differs(self):
        self.assertIn("B1 retentive: design on, file off", self.only(DESIGN.replace("B1 LATCHING_RELAY I1 I2 ; ret=off", "B1 LATCHING_RELAY I1 I2 ; ret=on"), "LC006"))

    def test_an_output_driven_by_another_source_or_by_one_side_only(self):
        self.assertIn("Q1 source: design B1, file B2", self.only(DESIGN.replace("Q1 = B2", "Q1 = B1"), "LC007"))
        self.assertIn("Q1 is driven only in the file (B2)", self.only(DESIGN.replace("Q1 = B2\n", ""), "LC007"))
        self.assertIn("Q2 is driven only in the design (B1)", self.only(DESIGN + "Q2 = B1\n", "LC007"))

    def test_io_names_differ_when_the_text_differs_or_one_side_has_none(self):
        actual = sample_file()
        actual.ios["I1"] = "Start"
        designed, _ = circuit_from_spec(DESIGN + "IO I1 start\nIO I2 Stop\n")
        differences, _ = compare(designed, actual)
        self.assertEqual([d.message for d in differences], ['IO I2 name: design "Stop", file none'])

    def test_a_block_on_one_side_only_and_the_numbering_reminder(self):
        differences, _ = run(DESIGN + "B3 NOT B2\n")
        self.assertIn("B3 only in the design (NOT)", differences[0])
        self.assertIn("block numbers B3 have no counterpart", differences[1])
        self.assertIn("by block number only", differences[1])
        differences, _ = run(DESIGN.replace("B2 ON_DELAY B1 ; T=5s ; ret=off\nQ1 = B2", "Q1 = B1"))
        self.assertTrue(any("B2 only in the file (ON_DELAY)" in d for d in differences))

    def test_a_different_generation_is_a_difference(self):
        differences, _ = run(DESIGN.replace("0BA8", "0BA7"))
        self.assertEqual(len(differences), 1)
        self.assertIn("LC011: generation: design 0BA7, file 0BA8", differences[0])

    def test_nothing_in_the_design_is_compared_by_name_when_the_function_has_no_table_row(self):
        differences, _ = run(DESIGN + "B3 SOMETHING_ELSE I1 I2\n")
        self.assertIn("B3 only in the design (SOMETHING_ELSE)", differences[0])


class NotCompared(unittest.TestCase):
    def file_with_placeholders(self):
        i1 = i(1)
        block = B("AsymPulseGeneratorBlock", 1, [In("En", i1), In("Par", param=timer("Minutes", 60000, False))])
        return extract_circuit(parse_stream(circuit_bytes([i1, block])))

    def test_a_question_mark_in_the_file_is_listed_apart_from_the_differences(self):
        designed, _ = circuit_from_spec("LOGO 0BA8\nB1 ASYNC_PULSE I1 ; TH=1m ; TL=2m ; ret=off\n")
        differences, skipped = compare(designed, self.file_with_placeholders())
        self.assertEqual(differences, [])
        self.assertEqual([f.message for f in skipped], ["B1 TH=? not compared: not carried from the file",
                                                         "B1 TL=? not compared: not carried from the file"])

    def test_a_question_mark_in_the_design_is_listed_too_and_the_rest_is_still_compared(self):
        designed, _ = circuit_from_spec("LOGO 0BA8\nB1 ASYNC_PULSE I2 ; TH=? ; TL=1m ; ret=?\n")
        differences, skipped = compare(designed, self.file_with_placeholders())
        self.assertEqual([d.message for d in differences], ["B1 input En: design I2, file I1"])
        self.assertEqual([s.message for s in skipped], ["B1 TH=? not compared: not carried from the file",  # both sides have ?: listed once, by the file
                                                       "B1 TL=? not compared: not carried from the file",
                                                       "B1 ret not compared: the design has ?"])


class Spellings(unittest.TestCase):
    """Corners of reading the design and the file onto one footing."""

    def test_an_extra_open_terminal_past_the_functions_own_is_not_a_difference(self):
        self.assertEqual(run(DESIGN.replace("I1 I2", "I1 I2 X")), ([], []))

    def test_a_key_with_no_value_in_the_design_is_not_a_difference_and_is_listed(self):
        differences, skipped = run(DESIGN.replace("T=5s", "T=5s ; flag"))
        self.assertEqual(differences, [])
        self.assertEqual(skipped, ["d.logospec:4: warning LC090: B2 word 'flag' not compared: the design gives it no value"])

    def test_a_block_reference_as_a_value_compares_in_any_case(self):
        linked = B("OnDelayBlock", 4)
        block = B("OnDelayBlock", 2, [In("Trg"), In("T", link=("T", linked)), In("Par", param=timer("HighResolutionSeconds", 1000))])
        actual = extract_circuit(parse_stream(circuit_bytes([linked, block])))
        self.assertEqual(actual.blocks[2].params, {"T": "B4"})
        differences, _ = compare(circuit_from_spec("LOGO 0BA8\nB2 ON_DELAY X ; T=b4 ; ret=off\n")[0], actual)
        self.assertEqual([f.code for f in differences], ["LC001", "LC010"])  # B4 itself is only in the file; T=b4 is the same as T=B4

    def test_the_other_time_keys_compare_as_durations_too(self):
        design = circuit_from_spec("LOGO 0BA8\nB1 ASYNC_PULSE I1 ; TH=1m ; TL=2m\n")[0]
        same = circuit_from_spec("LOGO 0BA8\nB1 ASYNC_PULSE I1 ; TH=1:00m ; TL=02:00m\n")[0]
        self.assertEqual(compare(design, same), ([], []))
        other = circuit_from_spec("LOGO 0BA8\nB1 ASYNC_PULSE I1 ; TH=1:01m ; TL=2m\n")[0]
        self.assertEqual([f.message for f in compare(design, other)[0]], ["B1 parameter TH: design 1m, file 1:01m"])

    def test_an_inverted_open_input_is_not_an_open_input(self):
        actual = extract_circuit(parse_stream(circuit_bytes([B("NotBlock", 1, [In("1")])])))
        differences, _ = compare(circuit_from_spec("LOGO 0BA8\nB1 NOT !X\n")[0], actual)
        self.assertEqual([f.message for f in differences], ["B1 input 1: design !X, file open"])

    def test_a_placeholder_in_the_design_against_a_value_in_the_file_is_not_compared(self):
        designed = circuit_from_spec(DESIGN.replace("T=5s", "T=?"))[0]
        differences, skipped = compare(designed, sample_file())
        self.assertEqual(differences, [])
        self.assertEqual([f.message for f in skipped], ["B2 T not compared: the design has ?"])

    def test_a_name_only_the_file_has_is_a_difference(self):
        actual = sample_file()
        actual.ios["I3"] = "Reset"
        differences, _ = compare(circuit_from_spec(DESIGN)[0], actual)
        self.assertEqual([f.message for f in differences], ['IO I3 name: design none, file "Reset"'])

    def test_a_constant_is_one_thing_in_any_spelling(self):
        high = B("HighBlock", 0, prefix="High")
        actual = extract_circuit(parse_stream(circuit_bytes([B("NotBlock", 1, [In("1", high)])])))
        self.assertEqual(compare(circuit_from_spec("LOGO 0BA8\nB1 NOT hi\n")[0], actual), ([], []))

    def test_many_blocks_with_no_counterpart_are_listed_up_to_twelve_and_then_dots(self):
        design = "LOGO 0BA8\n" + "".join("B%d NOT I1\n" % n for n in range(20, 33))
        differences, _ = compare(circuit_from_spec(design)[0], extract_circuit(parse_stream(circuit_bytes([]))))
        note = differences[-1].message
        self.assertIn("B20, B21, B22, B23, B24, B25, B26, B27, B28, B29, B30, B31, ... have no counterpart", note)
        self.assertNotIn("B32", note)
        differences, _ = compare(circuit_from_spec(design.replace("B32 NOT I1\n", ""))[0], extract_circuit(parse_stream(circuit_bytes([]))))
        self.assertIn("B30, B31 have no counterpart", differences[-1].message)

    def test_an_io_line_without_a_name_or_for_no_terminal_does_not_stop_the_reading(self):
        designed, syntax = circuit_from_spec("LOGO 0BA8\nIO I1\nIO Hi x\nIO I2   a   b\n")
        self.assertEqual((designed.ios, syntax), ({"I2": "a b"}, []))


class SpecReading(unittest.TestCase):
    def test_a_designed_spec_with_a_syntax_error_is_reported_for_the_caller(self):
        _, syntax = circuit_from_spec("LOGO 0BA8\nthis is not a line\n")
        self.assertEqual([f.code for f in syntax], ["LG005"])

    def test_the_generation_of_a_design_without_one_is_empty(self):
        self.assertEqual(circuit_from_spec("B1 AND I1\n")[0].generation, "")


if __name__ == "__main__":
    unittest.main()
