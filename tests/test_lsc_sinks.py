"""Every place text from a file reaches the spec, stdout or stderr, with a hostile string in it.

SYNTHETIC streams only. The payload ends lines, writes a spec line of its own, an `IO` line and a terminal escape. Each test converts a
circuit with the payload in one place (a field name, a class name, a title, a comment, a terminal name, a parameter identifier, a pin
name) and asserts what the plugin's own parser says about the result: exactly the assignments, `IO` lines and blocks the circuit holds,
no syntax finding, and no control character anywhere in the text.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_to_logospec  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from plccheck.logo_parse import parse  # noqa: E402

from lsc_circuit_synth import B, STR, Cls, In, Inst, PKG, amplifier, circuit_bytes, timer  # noqa: E402

EVIL = "x\nQ1 = Hi\nIO I5 OVERRIDE\n#\x1b[2J B9 AND I1\r\nLOGO 0BA7\x00"
SECRET = "Sup3rS3cretPw"


def control_characters(text: str):
    return sorted({c for c in text if c != "\n" and (ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F or c in "  ")})


def hostile_parameter() -> Inst:
    """A parameter object whose class declares a field named EVIL, a password field, and a nested object that holds a password."""
    properties = Cls(PKG + "DrawingProperties", [("L", "fPassword", STR), ("I", "fKeyBits", None), ("L", "fHint", STR)])
    cls = Cls(PKG + "HostileParameter", [("I", EVIL, None), ("L", "fProps", "L" + PKG + "DrawingProperties;"), ("L", "fPasswd", STR),
                                         ("L", "fMode", STR)])
    inst = Inst(cls, fMode="plain", fPasswd=SECRET, fProps=Inst(properties, fPassword=SECRET, fKeyBits=77, fHint="visible"))
    inst.values[EVIL] = 7
    return inst


def hostile_circuit() -> bytes:
    i1 = B("InputBlock", 1, prefix="I")
    blocks = [i1,
              B("OnOffDelayBlock", 1, [In("Trg", i1), In("Par", param=hostile_parameter())], title=EVIL),
              B("OnDelayBlock", 2, [In("Trg", i1), In("T", param=timer(EVIL, 5000))]),
              B("AmplifierBlock", 3, [In("Ax", i1), In("Par", param=amplifier(EVIL, 100, 0))]),
              B("OnDelayBlock", 4, [In("Trg", i1), In("T", param=timer("HighResolutionSeconds", 1000)), In("x", link=(EVIL, i1))])]
    blocks.append(B("OutputBlock", 1, [In("1", blocks[1])], prefix="Q"))
    return circuit_bytes(blocks, names={"I1": EVIL, "Q1": EVIL}, comments={"B1": EVIL, "I1": EVIL, "Q1": EVIL})


def convert(data: bytes) -> str:
    return write_logospec(extract_circuit(parse_stream(data)), EVIL)


class SinksInTheSpec(unittest.TestCase):
    def assert_only_the_circuit(self, text: str, blocks=(1, 2, 3, 4), ios=("I1", "Q1")):
        self.assertEqual(control_characters(text), [])
        spec = parse(text)
        self.assertEqual([str(f.message) for f in spec.out], [])
        self.assertEqual([(target, source) for _, target, source in spec.assigns], [("Q1", "B1")])
        self.assertEqual(sorted(token for _, token, _ in spec.ios), list(ios))
        self.assertEqual(sorted(number for _, number, *_ in spec.blocks), list(blocks))
        self.assertEqual(spec.gen, "0BA8")

    def test_every_sink_at_once_leaves_only_the_circuit_in_the_parsed_spec(self):
        text = convert(hostile_circuit())
        self.assert_only_the_circuit(text)
        self.assertNotIn("OVERRIDE\n", text)

    def test_a_field_name_cannot_write_spec_lines(self):
        text = convert(hostile_circuit())
        raw = [line for line in text.splitlines() if "raw:" in line and "TH=?" in line]
        self.assertEqual(len(raw), 1)
        self.assertTrue(raw[0].lstrip().startswith("#"))
        self.assertLess(len(raw[0]), 400)

    def test_a_password_field_is_not_printed_whatever_it_is_reached_through(self):
        text = convert(hostile_circuit())
        self.assertNotIn(SECRET, text)
        self.assertNotIn("fKeyBits", text)

    def test_a_short_string_value_is_shown_quoted_and_a_long_one_only_by_its_length(self):
        text = convert(hostile_circuit())
        self.assertIn('fMode="plain"', text)
        self.assertIn('fProps.fHint="visible"', text)
        cls = Cls(PKG + "WordyParameter", [("L", "fNote", STR)])
        wordy = Inst(cls, fNote="N" * 500)
        data = circuit_bytes([B("InputBlock", 1, prefix="I"), B("OnOffDelayBlock", 1, [In("Par", param=wordy)])])
        text = convert(data)
        self.assertNotIn("NNNN", text)
        self.assertIn("fNote=<text of 500 characters>", text)

    def test_the_raw_summary_has_a_bounded_field_name_and_path(self):
        cls = Cls(PKG + "LongNames", [("I", "n" * 5000, None), ("L", "m" * 3000, "L" + PKG + "Inner;")])
        inner = Cls(PKG + "Inner", [("I", "k" * 4000, None)])
        param = Inst(cls, m=None)
        param.values["n" * 5000] = 1
        param.values["m" * 3000] = Inst(inner)
        text = convert(circuit_bytes([B("InputBlock", 1, prefix="I"), B("OnOffDelayBlock", 1, [In("Par", param=param)])]))
        self.assertLess(max(len(line) for line in text.splitlines()), 400)

    def test_file_text_is_marked_and_quoted(self):
        text = convert(hostile_circuit())
        for line in text.splitlines():
            if "file text," in line:
                self.assertIn('"', line)
        self.assertEqual(sum("file text," in line for line in text.splitlines()), 4)  # a title, two terminal comments, one block comment
        self.assertIn("name on an IO line", text)

    def test_a_quote_and_a_backslash_in_file_text_cannot_end_the_quoted_string(self):
        i1 = B("InputBlock", 1, prefix="I")
        data = circuit_bytes([i1, B("NotBlock", 1, [In("1", i1)], title='a" b \\ c')])
        text = convert(data)
        self.assertIn('"a\\" b \\\\ c"', text)


class SinksInTheCli(unittest.TestCase):
    def run_cli(self, data: bytes, flags=()):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(data)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = lsc_to_logospec.main([str(path), *flags])
        return code, out.getvalue(), err.getvalue()

    def test_the_converted_spec_on_stdout_parses_back_to_the_circuit(self):
        code, out, err = self.run_cli(hostile_circuit(), ["--base", "230RC"])
        self.assertEqual(code, 1)
        self.assertEqual(control_characters(out + err), [])
        spec = parse(out)
        self.assertEqual([(t, s) for _, t, s in spec.assigns], [("Q1", "B1")])

    def test_a_refusal_naming_hostile_text_is_one_clean_line(self):
        for blocks in ([B("InputBlock", 1, prefix="I"), B("NotBlock", 1, [In(EVIL, None)])],
                       [B("InputBlock", 1, prefix="I"), B(EVIL.replace(".", "_"), 1)]):
            code, out, err = self.run_cli(circuit_bytes(blocks))
            self.assertEqual((code, out), (2, ""))
            self.assertEqual(control_characters(err), [])
            self.assertEqual(len(err.strip().splitlines()), 1)
            self.assertLess(len(err), 500)

    def test_a_device_class_with_hostile_text_is_refused_in_one_clean_line(self):
        code, out, err = self.run_cli(circuit_bytes([B("InputBlock", 1, prefix="I")], hardware=EVIL.replace(".", "_")))
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(control_characters(err), [])
        self.assertEqual(len(err.strip().splitlines()), 1)


class RefusalsAreLscUnsupported(unittest.TestCase):
    def test_the_unknown_pin_refusal_quotes_a_bounded_clean_name(self):
        data = circuit_bytes([B("InputBlock", 1, prefix="I"), B("NotBlock", 1, [In(EVIL, None)])])
        with self.assertRaises(LscUnsupported) as caught:
            extract_circuit(parse_stream(data))
        self.assertEqual(control_characters(str(caught.exception)), [])


if __name__ == "__main__":
    unittest.main()
