"""Things the file holds that once left the converter without a `?`, a "not carried" comment or an exit code. All SYNTHETIC."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import circuit_params  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402

from lsc_circuit_synth import B, Cls, In, Inst, PKG, amplifier, circuit_bytes, timer  # noqa: E402
from test_lsc_to_logospec import run  # noqa: E402

EMPTY_DESIGN = "LOGO 0BA8\nBASE 12/24RCE\n"


class InvertedOpenOutput(unittest.TestCase):
    def test_an_inverted_unconnected_output_or_flag_is_not_carried_and_the_compare_says_so(self):
        for cls, prefix, target in (("OutputBlock", "Q", "Q1"), ("MarkerBlock", "M", "M1")):
            with self.subTest(cls):
                data = circuit_bytes([B(cls, 1, [In("1", neg=True)], prefix=prefix)])
                code, out, _ = run(data)
                self.assertEqual(code, 1)
                self.assertIn("# not carried: %s " % target, out)
                code, out, _ = run(data, designed=EMPTY_DESIGN)
                self.assertEqual(code, 3, out)
                self.assertIn("circuit: %s reads !X not compared" % target, out)

    def test_a_plain_unconnected_output_is_silent(self):
        data = circuit_bytes([B("OutputBlock", 1, [In("1")], prefix="Q")])
        code, out, _ = run(data)
        self.assertEqual(code, 0)
        self.assertNotIn("not carried", out)
        self.assertEqual(run(data, designed=EMPTY_DESIGN)[0], 0)


def extracted(*blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(list(blocks), **kw)))


def source_block(number: int) -> B:
    return B("AmplifierBlock", number, [In("Ax")])


def delay(*extra: In) -> B:
    return B("OnDelayBlock", 1, [In("Trg"), In("Par", param=timer("HighResolutionSeconds", 1000)), *extra])


class LinkedParameters(unittest.TestCase):
    """A stored constant is not what runs when the file takes a parameter from elsewhere and the spec cannot say so."""

    def assert_time_unknown(self, block, *reports):
        self.assertEqual(block.params, {"T": "?"})
        self.assertIn("T=?", block.unknown_items)
        for report in reports:
            self.assertIn(report, block.unknown_items)

    def test_a_time_linked_to_something_that_is_not_a_block_is_a_placeholder(self):
        i1 = B("InputBlock", 2, prefix="I")
        block = extracted(i1, delay(In("T", link=("T", i1)))).blocks[1]
        self.assert_time_unknown(block, 'parameter "T" is taken from I2')

    def test_a_wired_parameter_pin_makes_the_time_a_placeholder(self):
        i1 = B("InputBlock", 2, prefix="I")
        block = extracted(i1, B("OnDelayBlock", 1, [In("Trg"), In("T", i1, param=timer("HighResolutionSeconds", 1000))])).blocks[1]
        self.assert_time_unknown(block, 'parameter pin "T" also reads I2')

    def test_a_link_the_spec_cannot_write_beside_the_time_makes_it_a_placeholder(self):
        three = source_block(3)
        self.assert_time_unknown(extracted(three, delay(In("Off", link=("Off", three)))).blocks[1], 'parameter "Off" is taken from B3')

    def test_two_links_with_one_identifier_are_both_reported_and_the_time_is_a_placeholder(self):
        three, four = source_block(3), source_block(4)
        for first, second in ((three, four), (three, three)):
            with self.subTest(second=second is first):
                block = extracted(three, four, delay(In("T", link=("T", first)), In("T", link=("T", second)))).blocks[1]
                self.assert_time_unknown(block)
                self.assertEqual(sum(item.startswith('parameter "T" is taken from') for item in block.unknown_items), 2)
                self.assertEqual(sum(note.startswith('parameter "T" is taken from') for note in block.notes), 2)

    def test_one_time_link_to_a_block_is_still_written(self):
        three = source_block(3)
        block = extracted(three, delay(In("T", link=("T", three)))).blocks[1]
        self.assertEqual((block.params, block.unknown_items), ({"T": "B3"}, []))

    def test_a_wired_parameter_pin_beside_a_time_link_to_a_block_makes_the_time_a_placeholder(self):
        i1, three = B("InputBlock", 2, prefix="I"), source_block(3)
        block = extracted(i1, three, B("OnDelayBlock", 1, [In("Trg"), In("T", i1, param=timer("HighResolutionSeconds", 1000)),
                                                             In("T", link=("T", three))])).blocks[1]
        self.assert_time_unknown(block, 'parameter "T" is taken from B3', 'parameter pin "T" also reads I2')

    def test_one_wired_parameter_pin_counts_whatever_comes_after_it(self):
        i1 = B("InputBlock", 2, prefix="I")
        pins = [In("T", i1, param=timer("HighResolutionSeconds", 1000)), In("Par", param=timer("HighResolutionSeconds", 1000))]
        self.assert_time_unknown(extracted(i1, B("OnDelayBlock", 1, [In("Trg"), *pins])).blocks[1])

    def test_an_amplifier_with_a_wired_parameter_pin_has_no_stored_constant(self):
        i1 = B("InputBlock", 2, prefix="I")
        amp = B("AmplifierBlock", 1, [In("Ax"), In("Par", i1, param=amplifier("Sensor0to10V", 40, 7))])
        self.assertEqual(extracted(i1, amp).blocks[1].params, {"gain": "?", "offset": "?"})

    def test_an_amplifier_with_any_link_has_no_stored_constant(self):
        three = source_block(3)
        amp = B("AmplifierBlock", 1, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", 40, 7)), In("Gain", link=("Gain", three))])
        block = extracted(three, amp).blocks[1]
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})
        self.assertEqual(sorted(block.unknown_items), ["gain=?", "offset=?", 'parameter "Gain" is taken from B3'])


class TerminalComments(unittest.TestCase):
    def test_a_users_terminal_comment_in_parentheses_is_kept_and_a_blocks_default_one_is_not(self):
        i1 = B("InputBlock", 1, prefix="I")
        data = circuit_bytes([i1, B("NotBlock", 1, [In("1", i1)])], comments={"I1": "(spare)", "B1": "(NOT)", "I2": "  "})
        out = run(data)[1]
        self.assertIn('# I1 file text, comment: "(spare)"', out)
        self.assertNotIn("(NOT)", out)
        self.assertNotIn("# I2 ", out)


class LongFieldNames(unittest.TestCase):
    def test_a_field_name_too_long_to_be_tested_for_a_secret_is_not_shown(self):
        name = "x" * circuit_params.RAW_NAME_LOOK + "password"
        parameter = Inst(Cls(PKG + "LongNames", [("I", name, None), ("I", "plain", None)]), **{name: 424242, "plain": 7})
        raw = circuit_params.raw_values(parsed_parameter(parameter))
        self.assertNotIn("424242", raw)
        self.assertIn("not shown: a field name of %d characters" % len(name), raw)
        self.assertIn("plain=7", raw)

    def test_a_name_as_long_as_the_window_it_is_searched_in_is_still_shown(self):
        name = "x" * circuit_params.RAW_NAME_LOOK
        raw = circuit_params.raw_values(parsed_parameter(Inst(Cls(PKG + "Edge", [("I", name, None)]), **{name: 424242})))
        self.assertIn("=424242", raw)


def parsed_parameter(parameter):
    data = circuit_bytes([B("MathDetectionBlock", 1, [In("P", param=parameter)])])
    return next(obj for obj in parse_stream(data).objects() if obj.class_name == parameter.cls.name)


def wide_circuit(blocks: int, fields: int) -> bytes:
    """`blocks` message blocks, each with its own one-field wrapper around one shared object of many fields."""
    # names the secret test skips, so that no summary stops early at its entry cap and each walks the whole object
    wide = Inst(Cls(PKG + "Wide", [("I", "pass%03d" % n, None) for n in range(fields)]))
    thin = Cls(PKG + "Thin", [("L", "w", "Ljava/lang/Object;")])
    return circuit_bytes([B("MessageBlock", k, [In("P", param=Inst(thin, w=wide))]) for k in range(1, blocks + 1)])


class RawFieldBudget(unittest.TestCase):
    def walked(self, data: bytes):
        seen = [0]
        real = circuit_params._children

        def count(node):
            for pair in real(node):
                seen[0] += 1
                yield pair

        with mock.patch.object(circuit_params, "_children", count):
            circuit = extract_circuit(parse_stream(data))
        return seen[0], circuit

    def test_the_fields_walked_over_a_whole_circuit_stay_within_one_budget(self):
        data = wide_circuit(100, 499)
        walked_unlimited, full = self.walked(data)
        self.assertGreater(walked_unlimited, 40_000)
        with mock.patch.object(circuit_params, "RAW_FIELD_BUDGET", 1200):
            walked, cut = self.walked(data)
        self.assertLessEqual(walked, 1200 + 2)
        self.assertEqual(cut.total_unknowns(), full.total_unknowns())
        for number in full.blocks:
            self.assertEqual((cut.blocks[number].params, cut.blocks[number].unknown_items), (full.blocks[number].params, full.blocks[number].unknown_items))
        self.assertNotIn("budget", "".join(cut.blocks[1].notes))
        self.assertIn("budget", cut.blocks[3].notes[0])  # cut short: it says so
        self.assertIn("not shown", cut.blocks[100].notes[0])

    def test_a_summary_cut_by_its_own_cap_does_not_blame_the_circuits_budget(self):
        with mock.patch.object(circuit_params, "RAW_FIELDS", 4):
            self.assertNotIn("budget", "".join(extract_circuit(parse_stream(wide_circuit(2, 20))).blocks[1].notes))

    def test_the_budget_is_far_over_what_one_summary_takes(self):
        self.assertGreaterEqual(circuit_params.RAW_FIELD_BUDGET, 100 * circuit_params.RAW_FIELDS)


if __name__ == "__main__":
    unittest.main()
