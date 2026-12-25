"""Corners of the converter and compare that no other test pins: each of these behaviours could be lost with every other test still passing. SYNTHETIC."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import circuit_comments  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import (AMPLIFIER_PARAMETER, MEASUREMENT, PKG, B, Cls, In, Inst, circuit_bytes, named,  # noqa: E402
                               relay_parameter)
from test_lsc_to_logospec import run  # noqa: E402


def extracted(*blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(list(blocks), **kw)))


class Corners(unittest.TestCase):
    def test_a_constant_on_a_flag_compares_with_its_own_spec(self):
        high = B("HighBlock", 1)
        circuit = extracted(high, B("MarkerBlock", 25, [In("1", high)], prefix="M"))
        text = write_logospec(circuit, "c.lsc")
        self.assertIn("M25 = Hi\n", text)
        self.assertEqual(compare(circuit_from_spec(text)[0], circuit), ([], []))

    def test_an_offset_that_is_not_a_whole_number_is_a_placeholder(self):
        sensor = Cls(PKG + "dialog.comp.Measurement$SensorNoSensor", [("I", "fGain", None), ("F", "fOffset", None)])
        parameter = Inst(AMPLIFIER_PARAMETER, fMeasurement=Inst(MEASUREMENT, fSensor=Inst(sensor, fGain=40, fOffset=7.5)))
        block = extracted(B("AmplifierBlock", 1, [In("Ax"), In("Par", param=parameter)])).blocks[1]
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_the_raw_values_leave_out_the_data_version_of_a_class(self):
        cls = Cls(PKG + "Versioned", [("I", "serializedDataVersion", None), ("I", "plain", None)])
        block = extracted(B("MathDetectionBlock", 1, [In("P", param=Inst(cls, serializedDataVersion=3, plain=7))])).blocks[1]
        self.assertIn("plain=7", block.notes[0])
        self.assertNotIn("ataVersion", block.notes[0])

    def test_a_lowercase_x_in_a_design_is_an_open_input(self):
        i2 = B("InputBlock", 2, prefix="I")
        circuit = extracted(i2, B("LatchingRelayBlock", 1, [In("S"), In("R", i2), In("Par", param=relay_parameter())]))
        self.assertEqual(compare(circuit_from_spec("LOGO 0BA8\nB1 LATCHING_RELAY x I2\n")[0], circuit), ([], []))

    def test_the_raw_values_of_at_most_three_parameters_of_a_block_are_shown(self):
        cls = named(PKG + "Counted", [("I", "which", None)])
        pins = [In("P%d" % n, param=Inst(cls, which=n)) for n in range(1, 5)]
        note = extracted(B("MathDetectionBlock", 1, pins)).blocks[1].notes[0]
        self.assertIn("which=3", note)
        self.assertNotIn("which=4", note)

    def test_the_terminal_comments_that_stay_under_the_line_cap_are_the_first_in_order(self):
        with mock.patch.object(circuit_comments, "MAX_COMMENT_LINES", 2):
            circuit = extracted(B("InputBlock", 1, prefix="I"), comments={"I3": "third", "I1": "first", "I2": "second"})
        self.assertEqual(sorted(circuit.terminal_comments), ["I1", "I2"])

    def test_a_parameter_pin_on_an_output_is_not_one_of_its_inputs(self):
        i1 = B("InputBlock", 1, prefix="I")
        data = circuit_bytes([i1, B("OutputBlock", 1, [In("1", i1), In("Par", param=relay_parameter())], prefix="Q")])
        code, out, err = run(data)
        self.assertEqual(code, 0, err)
        self.assertIn("Q1 = I1\n", out)

    def test_a_connection_on_a_parameter_pin_of_an_output_is_an_unknown(self):
        i1, i2 = B("InputBlock", 1, prefix="I"), B("InputBlock", 2, prefix="I")
        data = circuit_bytes([i1, i2, B("OutputBlock", 1, [In("1", i1), In("Par", i2, param=relay_parameter())], prefix="Q")])
        code, out, err = run(data)
        self.assertEqual(code, 1, err)
        self.assertIn('# not carried: Q1 parameter pin "Par" also reads I2\n', out)
        self.assertIn("Q1 = I1\n", out)


if __name__ == "__main__":
    unittest.main()
