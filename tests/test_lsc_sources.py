"""What the circuit reader does with a source it cannot trust: an owner outside the block list, block number 0, a parameter pin that is also
wired, the F and S mappings no oracle confirmed, and the program-wide settings it never reads. SYNTHETIC streams only."""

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
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.circuit_tables import NOT_READ_FIELDS  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from lscstream.model import ClassDesc, Field  # noqa: E402

from lsc_circuit_synth import B, In, circuit_bytes, timer  # noqa: E402


def read(blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(blocks, **kw)))


class OwnerOutsideTheBlockList(unittest.TestCase):
    def test_a_function_block_source_that_is_not_in_the_block_list_is_refused_even_when_its_number_belongs_to_a_listed_block(self):
        i1 = B("InputBlock", 1, prefix="I")
        real = B("NotBlock", 1, [In("1", i1)])
        ghost = B("NotBlock", 1, [In("1", i1)])  # the same number as `real`, and not in the list
        out = B("OutputBlock", 1, [In("1", ghost)], prefix="Q")
        with self.assertRaises(LscUnsupported) as caught:
            read([i1, real, out])
        self.assertIn("not in the block list", caught.exception.reason)

    def test_the_same_circuit_with_the_source_listed_is_read(self):
        i1 = B("InputBlock", 1, prefix="I")
        gate = B("NotBlock", 1, [In("1", i1)])
        self.assertEqual(read([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")]).assigns["Q1"].source, "B1")

    def test_a_ghost_with_a_number_nothing_else_has_is_refused_too(self):
        i1 = B("InputBlock", 1, prefix="I")
        ghost = B("NotBlock", 7, [In("1", i1)])
        with self.assertRaises(LscUnsupported):
            read([i1, B("NotBlock", 1, [In("1", ghost)])])

    def test_a_terminal_source_that_is_not_in_the_block_list_is_refused_too(self):
        ghost = B("InputBlock", 1, prefix="I")
        with self.assertRaises(LscUnsupported):
            read([B("NotBlock", 1, [In("1", ghost)])])


class BlockNumberZero(unittest.TestCase):
    def test_block_number_0_is_refused_for_a_function_block_and_for_a_terminal(self):
        zero_gate, zero_input = B("NotBlock", 0, [In("1")]), B("InputBlock", 0, prefix="I")
        for name, blocks in (("function block", [zero_gate]), ("terminal read by a block", [zero_input, B("NotBlock", 1, [In("1", zero_input)])])):
            with self.subTest(name):
                with self.assertRaises(LscUnsupported) as caught:
                    read(blocks)
                self.assertIn("block number the spec cannot write", caught.exception.reason)

    def test_block_number_1_and_the_largest_are_read(self):
        self.assertEqual(sorted(read([B("NotBlock", 1, [In("1")]), B("NotBlock", 9999, [In("1")])]).blocks), [1, 9999])
        with self.assertRaises(LscUnsupported):
            read([B("NotBlock", 10000, [In("1")])])


class ConnectedParameterPin(unittest.TestCase):
    def test_a_parameter_pin_that_is_also_wired_says_so_and_counts_as_an_unknown(self):
        i1 = B("InputBlock", 1, prefix="I")
        delay = B("OnDelayBlock", 1, [In("Trg", i1), In("Par", i1, param=timer("HighResolutionSeconds", 5000))])
        circuit = read([i1, delay])
        self.assertEqual(circuit.blocks[1].unknown_items, ["parameter pin Par also reads I1"])
        self.assertIn("also reads I1: the connection is not carried", circuit.blocks[1].notes[0])

    def test_a_parameter_pin_that_is_not_wired_adds_nothing(self):
        i1 = B("InputBlock", 1, prefix="I")
        self.assertEqual(read([i1, B("OnDelayBlock", 1, [In("Trg", i1), In("Par", param=timer("HighResolutionSeconds", 5000))])]).total_unknowns(), 0)

    def test_a_parameter_pin_wired_to_a_block_the_reader_cannot_name_is_refused(self):
        i1 = B("InputBlock", 1, prefix="I")
        udf = B("UDFBlock", 3)
        with self.assertRaises(LscUnsupported):
            read([i1, udf, B("OnDelayBlock", 1, [In("Trg", i1), In("Par", udf, param=timer("HighResolutionSeconds", 5000))])])


class UnconfirmedMappings(unittest.TestCase):
    def test_a_function_key_or_a_shift_register_bit_read_by_a_block_is_marked_and_counted(self):
        for cls, prefix, token in (("TDFunctionKeyInputBlock", "F", "F1"), ("ShiftRegisterInputBlock", "S", "S1")):
            with self.subTest(token):
                source = B(cls, 1, prefix=prefix)
                circuit = read([source, B("NotBlock", 1, [In("1", source)])])
                self.assertEqual(circuit.blocks[1].pins["1"].source, token)  # still carried
                self.assertEqual(circuit.blocks[1].unknown_items, ["input 1 reads %s" % token])
                self.assertIn("%s is a mapping no oracle confirmed" % token, circuit.blocks[1].notes[0])

    def test_an_output_fed_by_one_is_marked_on_the_circuit_and_still_assigned(self):
        key = B("TDFunctionKeyInputBlock", 4, prefix="F")
        circuit = read([key, B("OutputBlock", 1, [In("1", key)], prefix="Q")])
        self.assertEqual(circuit.assigns["Q1"].source, "F4")
        self.assertEqual(circuit.unknown_items, ["Q1 reads F4"])
        text = write_logospec(circuit, "c.lsc", base="12/24RCE")
        self.assertIn("# unconfirmed mapping: Q1 reads F4", text)
        self.assertIn("Q1 = F4", text)

    def test_the_confirmed_sources_are_not_marked(self):
        i1 = B("InputBlock", 1, prefix="I")
        ai1 = B("AnalogInputBlock", 1, prefix="AI")
        self.assertEqual(read([i1, ai1, B("AndBlock", 1, [In("1", i1), In("2", ai1)])]).total_unknowns(), 0)


class SettingsNotRead(unittest.TestCase):
    def stream(self, *names):
        stream = parse_stream(circuit_bytes([B("InputBlock", 1, prefix="I")]))
        desc = ClassDesc("demo.Props", 1)
        desc.fields = tuple(Field("I", name, None) for name in names)
        stream.handles.append(desc)
        return stream

    def test_the_settings_a_file_stores_are_named_once_in_the_header_and_count_as_one_unknown(self):
        circuit = extract_circuit(self.stream("fPassword", "fAnalogInput2_or_4", "fSomethingElse"))
        self.assertEqual(circuit.not_read, ["fAnalogInput2_or_4", "fPassword"])  # the table's order, and only the ones the file has
        self.assertEqual(circuit.total_unknowns(), 1)
        text = write_logospec(circuit, "c.lsc", base="12/24RCE")
        self.assertIn("# Not read (stored in the file, no line for it in the spec): fAnalogInput2_or_4, fPassword", text)
        self.assertEqual(sum(1 for line in text.splitlines() if "Not read" in line), 1)

    def test_a_file_that_stores_none_of_them_has_no_line_and_no_unknown(self):
        circuit = extract_circuit(self.stream("fSomethingElse"))
        self.assertEqual((circuit.not_read, circuit.total_unknowns()), ([], 0))
        self.assertNotIn("Not read", write_logospec(circuit, "c.lsc", base="12/24RCE"))

    def test_the_table_names_each_setting_once(self):
        self.assertEqual(len(NOT_READ_FIELDS), len(set(NOT_READ_FIELDS)))
        circuit = extract_circuit(self.stream(*NOT_READ_FIELDS))
        self.assertEqual(circuit.not_read, list(NOT_READ_FIELDS))

    def test_the_name_is_written_once_and_no_value_with_it(self):
        text = write_logospec(extract_circuit(self.stream("fPassword")), "c.lsc", base="12/24RCE")
        self.assertIn("fPassword", text)
        self.assertEqual([line for line in text.splitlines() if "fPassword" in line], [line for line in text.splitlines() if "Not read" in line])

    def test_one_constant_decides_whether_it_counts(self):
        with mock.patch.object(circuit_module, "COUNT_NOT_READ_AS_UNKNOWN", False):
            circuit = extract_circuit(self.stream("fPassword"))
        self.assertEqual((circuit.not_read, circuit.total_unknowns()), (["fPassword"], 0))


if __name__ == "__main__":
    unittest.main()
