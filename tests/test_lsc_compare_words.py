"""`--compare`: words of a design it cannot compare, keys and values it must read alike, and names on the device flags. All SYNTHETIC."""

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
from test_lsc_to_logospec import run  # noqa: E402

HEAD = "LOGO 0BA8\nBASE 12/24RCE\n"


def i(number: int = 1) -> B:
    return B("InputBlock", number, prefix="I")


def compared(design: str, data: bytes, syntax_errors: bool = False):
    designed, syntax = circuit_from_spec(design)
    assert syntax_errors or not syntax, syntax
    differences, skipped = compare(designed, extract_circuit(parse_stream(data)))
    return [f.message for f in differences], [f.message for f in skipped]


def delayed() -> bytes:
    i1 = i()
    on = B("OnDelayBlock", 1, [In("Trg", i1), In("T", param=timer("HighResolutionSeconds", 5000))])
    return circuit_bytes([i1, on, B("OutputBlock", 1, [In("1", on)], prefix="Q")])


DELAY = HEAD + "B1 ON_DELAY I1 ; T=5s%s\nQ1 = B1\n"


class WordsWithoutAValue(unittest.TestCase):
    def test_each_word_the_design_gives_no_value_is_listed_as_not_compared(self):
        for words, listed in ((" ; ret:on", ["ret:on"]), (" ; Rem on", ["rem", "on"]), (" ; ret", ["ret"]), (" ; ret=", ["ret"])):
            with self.subTest(words):
                # a bare `ret` is a validator error, so only a caller of the API gets as far as the compare with it
                differences, skipped = compared(DELAY % words, delayed(), syntax_errors=True)
                self.assertEqual(differences, [])
                self.assertEqual(skipped, ["B1 word %r not compared: the design gives it no value" % word for word in listed])

    def test_the_command_exits_3_and_not_0(self):
        for words in (" ; ret:on", " ; Rem on"):
            code, out, _ = run(delayed(), designed=DELAY % words)
            self.assertEqual(code, 3, out)

    def test_a_design_with_only_key_value_words_still_compares_as_identical(self):
        self.assertEqual(run(delayed(), designed=DELAY % " ; ret=off")[0], 0)


class AlwaysRetentive(unittest.TestCase):
    def test_ret_is_not_compared_on_a_function_that_is_always_retentive(self):
        for cls, function in (("HoursCounterBlock", "HOURS_COUNTER"), ("PIDBlock", "PI_CONTROLLER")):
            for ret in ("on", "?", "off"):
                with self.subTest((function, ret)):
                    differences, skipped = compared(HEAD + "B1 %s ; ret=%s\n" % (function, ret), circuit_bytes([B(cls, 1)]))
                    self.assertEqual(differences, [])
                    self.assertEqual([s for s in skipped if "ret" in s], [])

    def test_ret_on_another_function_is_still_compared(self):
        differences, _ = compared(HEAD + "B1 AND ; ret=on\n", circuit_bytes([B("AndBlock", 1)]))
        self.assertEqual(differences, ["B1 retentive: design on, file off"])


class PlaceholderInTheDesign(unittest.TestCase):
    def test_a_placeholder_on_a_key_the_file_block_does_not_have_is_a_difference(self):
        differences, skipped = compared(DELAY % " ; TH=?", delayed())
        self.assertEqual((differences, skipped), (["B1 parameter TH: only in the design (?)"], []))
        differences, skipped = compared(HEAD + "B1 AND ; ret=?\n", circuit_bytes([B("AndBlock", 1)]))
        self.assertEqual((differences, skipped), (["B1 parameter ret: only in the design (?)"], []))

    def test_a_placeholder_against_a_value_the_file_holds_is_still_not_compared(self):
        differences, skipped = compared(HEAD + "B1 ON_DELAY I1 ; T=? ; ret=?\nQ1 = B1\n", delayed())
        self.assertEqual(differences, [])
        self.assertEqual(skipped, ["B1 T not compared: the design has ?", "B1 ret not compared: the design has ?"])


class BlockReferences(unittest.TestCase):
    def test_a_block_reference_in_a_value_is_the_same_with_leading_zeros(self):
        source = B("AmplifierBlock", 3, [In("Ax"), In("Par", param=amplifier("Sensor0to10V", 40, 7))])
        on = B("OnDelayBlock", 1, [In("Trg"), In("T", param=timer("Reference", 0)), In("T", link=("T", source))])
        data = circuit_bytes([source, on])
        design = HEAD + "B3 AI_AMPLIFIER ; gain=0.4 ; offset=7\nB1 ON_DELAY ; T=%s ; ret=off\n"
        for written in ("B3", "B03", "b0003"):
            self.assertEqual(compared(design % written, data), ([], ["B3 not carried: the sensor setting not compared: not carried from the file"]), written)
        self.assertEqual(compared(design % "B4", data)[0], ["B1 parameter T: design B4, file B3"])


class DeviceFlagNames(unittest.TestCase):
    def data(self, names):
        i1 = i()
        return circuit_bytes([i1, B("MarkerBlock", 8, [In("1", i1)], prefix="M")], names=names)

    DESIGN = HEAD + "%sM8 = I1\n"

    def test_an_equal_name_on_a_device_flag_is_no_difference(self):
        for token in ("M8", "M08"):
            self.assertEqual(compared(self.DESIGN % ("IO %s Boot marker\n" % token), self.data({"M8": "Boot marker"})), ([], []))
        self.assertEqual(run(self.data({"M8": "Boot marker"}), designed=self.DESIGN % "IO M8 Boot marker\n")[0], 0)

    def test_another_name_than_the_file_holds_is_a_difference(self):
        differences, _ = compared(self.DESIGN % "IO M8 Start flag\n", self.data({"M8": "Boot marker"}))
        self.assertEqual(differences, ['IO M8 name: design "Start flag", file "Boot marker"'])
        differences, _ = compared(self.DESIGN % "IO M8 Start flag\n", self.data({}))
        self.assertEqual(differences, ['IO M8 name: design "Start flag", file none'])

    def test_a_flag_name_the_design_does_not_give_is_said_to_be_left_out(self):
        code, out, _ = run(self.data({"M8": "Boot marker", "M27": "Blink"}), designed=self.DESIGN % "IO M8 Boot marker\n")
        self.assertEqual(code, 0, out)
        self.assertIn('not in the count:\n  M27 "Blink"\n', out)
        self.assertNotIn("M8 ", out)

    def test_eight_long_flag_names_are_all_shown_in_the_order_of_their_numbers(self):
        numbers = [8] + list(range(25, 32))
        code, out, _ = run(self.data({"M%d" % n: "%d " % n + "w" * 70 for n in numbers}), designed=self.DESIGN % "")
        shown = [line for line in out.splitlines() if line.startswith("  M")]
        self.assertEqual((code, shown), (0, ['  M%d "%d %s"' % (n, n, "w" * 70) for n in numbers]))

    def test_no_note_when_the_file_names_no_device_flag_or_the_design_names_each(self):
        for names, io_lines in (({}, ""), ({"M8": "Boot marker"}, "IO M8 Boot marker\n")):
            self.assertNotIn("device flag", run(self.data(names), designed=self.DESIGN % io_lines)[1])

    def test_the_converted_spec_still_has_no_io_line_for_a_device_flag(self):
        self.assertNotIn("IO M8", run(self.data({"M8": "Boot marker"}))[1])


if __name__ == "__main__":
    unittest.main()
