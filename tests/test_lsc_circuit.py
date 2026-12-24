"""The converter's reading of a circuit out of a (synthetic) plain FBD stream: blocks, inputs by connector name, parameters, outputs.

Every stream is built in lsc_circuit_synth.py from invented layouts; no Soft Comfort file or bytes from one are used.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from plccheck.logo import check_logo  # noqa: E402

from lsc_circuit_synth import OUT_CONNECTOR, VECTOR, Arr, B, In, Inst, amplifier, circuit_bytes, relay_parameter, timer  # noqa: E402


def read(blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(blocks, **kw)))


def text(blocks, **kw):
    return write_logospec(read(blocks, **kw), "t.lsc")


def lines(blocks, **kw):
    return [ln for ln in text(blocks, **kw).splitlines() if not ln.startswith("#")]


def inp(number=1):
    return B("InputBlock", number, prefix="I")


class Structure(unittest.TestCase):
    def test_blocks_come_out_in_numeric_order_with_the_files_own_numbers(self):
        i1 = inp()
        a, b = B("NotBlock", 12, [In("1", i1)]), B("NotBlock", 3, [In("1", i1)])
        self.assertEqual(lines([i1, a, b])[1:], ["B3 NOT I1", "B12 NOT I1"])

    def test_inputs_are_written_in_the_functions_terminal_order_whatever_order_the_file_stores_them(self):
        i1, i2 = inp(1), inp(2)
        relay = B("LatchingRelayBlock", 1, [In("R", i2), In("S", i1), In("Par", param=relay_parameter())])
        self.assertEqual(lines([i1, i2, relay])[1], "B1 LATCHING_RELAY I1 I2 ; ret=off")
        swapped = B("LatchingRelayBlock", 1, [In("S", i2), In("R", i1), In("Par", param=relay_parameter())])
        self.assertEqual(lines([i1, i2, swapped])[1], "B1 LATCHING_RELAY I2 I1 ; ret=off")

    def test_an_open_terminal_between_two_connected_ones_is_x_and_trailing_open_ones_are_left_out(self):
        i1 = inp()
        gate = B("AndBlock", 1, [In("1", i1), In("2"), In("3"), In("4", i1)])
        short = B("AndBlock", 2, [In("1", i1), In("2"), In("3"), In("4")])
        self.assertEqual(lines([i1, gate, short])[1:], ["B1 AND I1 X X I1", "B2 AND I1"])

    def test_a_negated_input_is_written_with_a_bang(self):
        i1 = inp()
        self.assertEqual(lines([i1, B("OffDelayBlock", 1, [In("Trg", i1, neg=True), In("R", i1), In("T", param=timer("HighResolutionSeconds", 2000))])])[1],
                         "B1 OFF_DELAY !I1 I1 ; T=2.00s ; ret=off")

    def test_constants_and_terminals_are_named_the_specs_way(self):
        high, low = B("HighBlock", 0, prefix="High"), B("LowBlock", 0, prefix="Low")
        ai, m, q, f, s = (B("AnalogInputBlock", 2, prefix="AI"), B("MarkerBlock", 5, [In("1")], prefix="M"), B("OutputBlock", 1, [In("1")], prefix="Q"),
                          B("TDFunctionKeyInputBlock", 4, prefix="F"), B("ShiftRegisterInputBlock", 3, prefix="S"))
        gate = B("AndBlock", 1, [In("1", high), In("2", low), In("3", ai), In("4", m)])
        gate2 = B("OrBlock", 2, [In("1", q), In("2", f), In("3", s)])
        self.assertEqual(lines([high, low, ai, m, q, f, s, gate, gate2])[1:], ["B1 AND Hi Lo AI2 M5", "B2 OR Q1 F4 S3"])

    def test_assignments_cover_outputs_flags_analog_outputs_and_open_connectors(self):
        i1 = inp()
        n = B("NotBlock", 1, [In("1", i1)])
        outs = [B("OutputBlock", 2, [In("1", n)], prefix="Q"), B("MarkerBlock", 3, [In("1", n)], prefix="M"),
                B("AnalogOutputBlock", 1, [In("1", n)], prefix="AQ"), B("AnalogMarkerBlock", 4, [In("1", n)], prefix="AM"),
                B("VirtualOutputBlock", 7, [In("1", n)], prefix="X"), B("OutputBlock", 9, [In("1")], prefix="Q")]
        self.assertEqual(lines([i1, n] + outs)[2:], ["AM4 = B1", "AQ1 = B1", "M3 = B1", "Q2 = B1", "X7 = B1"])

    def test_an_inverted_output_source_is_reported_and_not_written(self):
        i1 = inp()
        circuit = read([i1, B("OutputBlock", 1, [In("1", i1, neg=True)], prefix="Q")])
        self.assertEqual(circuit.assigns, {})
        self.assertEqual(circuit.unknowns, 1)
        self.assertIn("Q1 reads !I1", circuit.notes[0])

    def test_a_title_and_a_comment_become_comments_and_a_default_comment_does_not(self):
        i1 = inp()
        gate = B("AndBlock", 1, [In("1", i1)], title="Door")
        out = text([i1, gate], comments={"B1": "(AND)", "I1": "Push button"})
        self.assertIn('B1 AND I1  # file text, title: "Door"', out)
        self.assertIn('# I1 file text, comment: "Push button"', out)
        self.assertNotIn("(AND)", out)
        self.assertIn('file text, comment: "seen"', text([i1, gate], comments={"B1": "seen"}))

    def test_terminal_names_become_io_lines_without_the_flags_the_software_names_itself(self):
        out = text([inp()], names={"I1": "Start", "Q1": "", "M8": "Initialization Flag", "M27": "x", "M3": "Pump  run", "I2": "a#b"})
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("IO")], ["IO I1 Start", "IO I2 a_b", "IO M3 Pump run"])

    def test_a_name_that_tries_to_start_a_new_line_stays_one_line(self):
        out = text([inp()], names={"I1": "x\nB9 AND I1\rQ1 = B9"})
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith(("B", "Q"))], [])
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("IO")]), 1)


class Refusals(unittest.TestCase):
    def refused(self, blocks, **kw):
        with self.assertRaises(LscUnsupported) as caught:
            read(blocks, **kw)
        return str(caught.exception)

    def test_a_class_with_no_mapping_is_an_error_naming_the_class_and_the_number(self):
        self.assertIn('"FutureBlock" B7', self.refused([inp(), B("FutureBlock", 7, [In("1")])]))

    def test_a_refused_class_gives_its_reason(self):
        message = self.refused([B("DataLogBlock", 2, [In("En")])])
        self.assertIn('"DataLogBlock" B2', message)
        self.assertIn("data log", message)

    def test_a_source_of_a_refused_class_names_the_class_the_block_and_the_pin(self):
        key = B("KeyInputBlock", 2, prefix="K")  # not in the block list: the block that reads it is the first to meet it
        message = self.refused([B("AndBlock", 4, [In("1", key)])])
        self.assertIn('"AndBlock" B4 input "1" reads from "KeyInputBlock" K2', message)

    def test_a_connector_the_table_does_not_know_is_an_error_naming_it(self):
        message = self.refused([B("OnDelayBlock", 5, [In("Trg"), In("Frobnicate")])])
        self.assertIn("'Frobnicate'", message)
        self.assertIn("ON_DELAY", message)
        self.assertIn('"OnDelayBlock" B5', message)

    def test_the_shift_registers_reset_terminal_exists_on_0ba8_only(self):
        i1 = inp()
        blocks = lambda: [i1, B("ShiftRegisterBlock", 1, [In("In"), In("Trg"), In("Dir"), In("R", i1)])]
        self.assertIn("'R'", self.refused(blocks(), hardware="Logo7"))
        self.assertEqual(lines(blocks(), hardware="Logo8")[1], "B1 SHIFT_REGISTER X X X I1 ; ret=?")

    def test_a_ladder_program_is_refused_with_the_way_out(self):
        message = self.refused([inp()], ladder=True)
        self.assertIn("ladder", message)
        self.assertIn("FBD", message)

    def test_a_device_class_the_spec_does_not_cover_is_refused_and_the_covered_ones_map(self):
        for hardware in ("Logo4", "Logo5", "Asi0", "Unknown"):
            with self.subTest(hardware):
                self.assertIn(hardware, self.refused([inp()], hardware=hardware))
        self.assertIn("has no generation", self.refused([inp()], hardware=None))
        for hardware, generation in (("Logo6", "0BA6"), ("Logo7", "0BA7"), ("Logo7ES1", "0BA7"), ("Logo8", "0BA8"), ("Logo8Update1", "0BA8")):
            with self.subTest(hardware):
                self.assertEqual(read([inp()], hardware=hardware).generation, generation)

    def test_a_block_with_two_sources_on_one_input_is_refused(self):
        i1 = inp()
        gate = B("NotBlock", 1, [In("1", i1)])
        gate.inst.values["fInConnectors"].items[0].values["fPreviousConnectors"] = _vector_of(i1.out)
        self.assertIn("more than one connection", self.refused([i1, gate]))

    def test_two_blocks_with_one_number_are_refused(self):
        i1 = inp()
        self.assertIn("B1 is in the file twice", self.refused([i1, B("NotBlock", 1, [In("1", i1)]), B("AndBlock", 1, [In("1", i1)])]))

    def test_two_outputs_with_one_name_are_refused(self):
        self.assertIn("Q1 is in the file twice", self.refused([B("OutputBlock", 1, [In("1")], prefix="Q"), B("OutputBlock", 1, [In("1")], prefix="Q")]))

    def test_a_number_the_spec_cannot_write_and_a_wrong_prefix_are_refused(self):
        self.assertIn("block number", self.refused([B("AndBlock", 10000)]))
        self.assertIn("block number", self.refused([B("AndBlock", -1)]))
        self.assertIn("prefix is not B", self.refused([B("AndBlock", 1, prefix="T")]))
        self.assertIn("prefix that does not belong", self.refused([B("OutputBlock", 1, [In("1")], prefix="B")]))

    def test_an_input_that_reads_from_a_later_output_of_its_source_is_refused(self):
        i1 = inp()
        i1.inst.values["fOutConnectors"].items.insert(0, Inst(OUT_CONNECTOR, fOwner=i1.inst))
        self.assertIn("other than the first", self.refused([i1, B("NotBlock", 1, [In("1", i1)])]))


def _vector_of(connector):
    return Inst(VECTOR, elementCount=1, elementData=Arr("[Ljava/lang/Object;", [connector]))


class Hostile(unittest.TestCase):
    def test_a_block_count_beyond_the_array_is_an_lsc_error(self):
        with self.assertRaises(LscError) as caught:
            read([inp()], count=5)
        self.assertIn("block list", str(caught.exception))

    def test_a_negative_block_count_is_an_lsc_error(self):
        with self.assertRaises(LscError):
            read([inp()], count=-1)

    def test_a_parameter_object_of_the_wrong_shape_is_an_lsc_error_and_not_a_traceback(self):
        with self.assertRaises(LscError) as caught:
            read([B("OnDelayBlock", 1, [In("Trg"), In("T", param=relay_parameter())])])
        self.assertIn("unexpected structure", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
