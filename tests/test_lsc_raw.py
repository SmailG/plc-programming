"""The raw summary of a parameter object (what a `?` comment shows), the amplifier's range check on odd field types, and the text windows.
SYNTHETIC streams only."""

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
from lscstream.circuit_params import raw_values  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402

from lsc_circuit_synth import B, Cls, Graph, In, Inst, PKG, STR, amplifier, circuit_bytes  # noqa: E402
from lsc_synth import Enc  # noqa: E402


def raw_of(fields, **values) -> str:
    """raw_values of one object with these (type code, name) fields and values."""
    enc = Enc().header()
    Graph(enc).ref_or_write(Inst(Cls("demo.Raw", [(code, name, STR if code == "L" else None) for code, name in fields]), **values))
    return raw_values(parse_stream(enc.bytes()).items[-1])


class Credentials(unittest.TestCase):
    def test_a_field_whose_name_says_what_it_holds_is_never_shown(self):
        for name in ("fPsw1", "fPWD", "fMySecret", "fApiKey", "fPasswd", "fPASS", "fkeyBits"):
            with self.subTest(name):
                self.assertEqual(raw_of([("I", "fOk"), ("I", name)], fOk=5, **{name: 7}), "fOk=5")

    def test_a_name_with_none_of_those_words_is_shown(self):
        self.assertEqual(raw_of([("I", "fPas"), ("I", "fPw")], fPas=1, fPw=2), "fPas=1, fPw=2")

    def test_a_name_longer_than_the_window_it_is_searched_in_is_reported_as_not_shown(self):
        field = "fxxxxxxxxxxxxpassword"
        with mock.patch.object(circuit_params, "RAW_NAME_LOOK", 10):
            self.assertNotIn("=1", raw_of([("I", field)], **{field: 1}))
            self.assertIn("not shown", raw_of([("I", field)], **{field: 1}))
        self.assertEqual(raw_of([("I", field)], **{field: 1}), "")  # the real window reaches it


class Cuts(unittest.TestCase):
    def test_a_long_field_name_is_cut_in_the_entry(self):
        shown = raw_of([("I", "a" * 60)], **{"a" * 60: 1})
        self.assertEqual(shown, "a" * 21 + "...=1")

    def test_a_long_path_is_cut(self):
        outer, inner = "p" * 40, "q" * 40
        enc = Enc().header()
        Graph(enc).ref_or_write(Inst(Cls("demo.Outer", [("L", outer, "Ldemo/Inner;")]), **{outer: Inst(Cls("demo.Inner", [("I", inner, None)]), **{inner: 3})}))
        shown = raw_values(parse_stream(enc.bytes()).items[-1])
        where = shown.rsplit("=", 1)[0]
        self.assertEqual(len(where), 48)
        self.assertTrue(where.endswith("..."))

    def test_a_string_is_quoted_up_to_24_characters_and_longer_ones_by_their_length(self):
        self.assertEqual(raw_of([("L", "fS")], fS="x" * 24), 'fS="%s"' % ("x" * 24))
        self.assertEqual(raw_of([("L", "fS")], fS="x" * 25), "fS=<text of 25 characters>")


class RangeFieldsOfOtherTypes(unittest.TestCase):
    """The samples store the four range fields as ints; a file that stores them as something else is not confirmed by them."""

    def block(self, parameter):
        i1 = B("InputBlock", 1, prefix="I")
        return extract_circuit(parse_stream(circuit_bytes([i1, B("AmplifierBlock", 1, [In("Ax", i1), In("Par", param=parameter)])]))).blocks[1]

    def test_floats_that_would_agree_are_not_a_confirmation(self):
        block = self.block(amplifier("Sensor0to10V", 200, 0, (0.0, 2000.0), (0.0, 1000.0), range_code="F"))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_booleans_that_would_agree_are_not_a_confirmation(self):
        block = self.block(amplifier("Sensor0to10V", 100, 0, (False, True), (False, True), range_code="Z"))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})

    def test_a_fraction_of_a_unit_at_the_low_end_is_not_lost_either(self):
        # 27 % of 1 is 0.27: a stored low end of 0 is not what that gives
        block = self.block(amplifier("Sensor0to10V", 27, 0, (0, 270), (1, 1000)))
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})
        self.assertEqual(self.block(amplifier("Sensor0to10V", 200, 0, (2, 2000), (1, 1000))).params, {"gain": "2.0", "offset": "0"})


class Windows(unittest.TestCase):
    def circuit(self, names=None, comment=None):
        i1 = B("InputBlock", 1, prefix="I")
        return extract_circuit(parse_stream(circuit_bytes([i1, B("NotBlock", 1, [In("1", i1)])], names=names or {}, comments={"B1": comment} if comment else None)))

    def test_a_terminal_name_blank_for_the_whole_window_is_dropped_whatever_follows(self):
        self.assertEqual(self.circuit(names={"I1": " " * 1000 + "x"}).ios, {})
        self.assertIn("I1", self.circuit(names={"I1": " " * 999 + "x"}).ios)

    def test_a_long_text_whose_window_is_a_parenthesised_placeholder_is_still_a_comment(self):
        text = "(" + "x" * 998 + ")" + "tail"  # the first 1000 characters are `(...)`, the text goes on
        self.assertEqual(len(self.circuit(comment=text).blocks[1].notes), 1)
        self.assertEqual(self.circuit(comment="(" + "x" * 998 + ")").blocks[1].notes, [])


if __name__ == "__main__":
    unittest.main()
