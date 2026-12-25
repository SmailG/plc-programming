"""Names and other file text: repeated member names, names cut or cleaned, comments under constants, and quoting. All SYNTHETIC."""

from __future__ import annotations

import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_stream  # noqa: E402
import lsc_to_logospec  # noqa: E402
from lscstream.circuit_model import clean_text  # noqa: E402

from lsc_circuit_synth import B, In, Inst, circuit_bytes, named  # noqa: E402
from test_lsc_compare_words import HEAD, compared, i  # noqa: E402
from test_lsc_to_logospec import run  # noqa: E402
from test_lsc_zip import zip_with  # noqa: E402
from test_lsc_zip_shared import summary_of  # noqa: E402


def wired(**kwargs) -> bytes:
    i1 = i()
    return circuit_bytes([i1, B("OutputBlock", 1, [In("1", i1)], prefix="Q")], **kwargs)


DESIGN = HEAD + "%sQ1 = I1\n"


class RepeatedMemberNames(unittest.TestCase):
    def test_a_damaged_member_behind_a_good_one_of_its_name_is_not_passed_over(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # zipfile warns when it writes the second name
            repeated = zip_with([("a.lsc", b"junk"), ("a.lsc", wired())])
        code, out, err = summary_of(repeated)
        self.assertEqual(code, 2, out + err)
        self.assertIn("two members of one name", out + err)

    def test_two_good_members_of_different_names_are_read(self):
        code, out, err = summary_of(zip_with([("a.lsc", wired()), ("b.lsc", wired())]))
        self.assertEqual(code, 0, out + err)


class TerminalNames(unittest.TestCase):
    def test_a_design_name_is_cleaned_as_the_name_of_the_file_is(self):
        for name in ("Pump \u2600\ufe0f on", "Pump\u3164on", "Ventil S\u00fcd"):
            self.assertEqual(compared(DESIGN % ("IO I1 %s\n" % name), wired(names={"I1": name})), ([], []), ascii(name))

    def test_names_that_differ_after_the_cut_are_not_called_identical(self):
        stem = "p" * 80
        data = wired(names={"I1": stem + " left"})
        code, spec, _ = run(data)
        self.assertEqual(code, 1)
        self.assertIn("# not carried: the end of the name of I1 (longer than 80 characters)", spec)
        for name in (stem + " right", stem + " left"):
            differences, skipped = compared(DESIGN % ("IO I1 %s\n" % name), data)
            self.assertEqual((differences, skipped), ([], ["circuit: the end of the name of I1 not compared: not carried from the file"]))

    def test_a_name_cut_because_it_is_mostly_blanks_is_an_unknown_too(self):
        self.assertEqual(run(wired(names={"I1": "a" + " " * 900 + "b"}))[0], 1)

    def test_a_name_of_80_characters_is_whole(self):
        self.assertEqual(run(wired(names={"I1": "p" * 80}))[0], 0)

    def test_a_short_name_that_ends_in_dots_is_whole(self):
        self.assertEqual(run(wired(names={"I1": "wait..."}))[0], 0)

    def test_a_design_name_of_invisible_characters_only_is_no_name(self):
        self.assertEqual(compared(DESIGN % "IO I1 \u3164\n", wired()), ([], []))

    def test_the_characters_that_show_as_nothing_in_scripts_and_music_are_blanks(self):
        for code in (0x13441, 0x13442, 0x16FE4, 0x1D159):
            self.assertEqual(clean_text("a%sb" % chr(code)), "a b", hex(code))


class CommentsUnderConstants(unittest.TestCase):
    def test_a_comment_under_a_constant_is_written_and_is_no_unknown(self):
        code, spec, _ = run(wired(comments={"High-1": "always on\nQ2 = I1"}))
        self.assertEqual(code, 0)
        self.assertIn('# file text, comment under "High-1": "always on Q2 = I1"\n', spec)

    def test_the_placeholder_soft_comfort_writes_is_left_out(self):
        self.assertNotIn("comment under", run(wired(comments={"High-1": "(High)"}))[1])


class AlwaysRetentiveTimers(unittest.TestCase):
    def test_ret_on_a_timer_that_is_always_retentive_is_no_difference(self):
        for function, cls in (("WEEKLY_TIMER", "ClockBlock"), ("YEARLY_TIMER", "YearClockBlock")):
            for words in ("", " ; ret=on"):
                differences, _ = compared(HEAD + "B1 %s%s\n" % (function, words), circuit_bytes([B(cls, 1)]))
                self.assertEqual(differences, [], function + words)


class DesignEncoding(unittest.TestCase):
    def compare(self, content: bytes):
        with tempfile.TemporaryDirectory() as tmp:
            design = Path(tmp) / "d.logospec"
            design.write_bytes(content)
            circuit = Path(tmp) / "c.lsc"
            circuit.write_bytes(wired(names={"I1": "Vrata \u010d"}))
            import contextlib
            import io
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = lsc_to_logospec.main([str(circuit), "--compare", str(design)])
        return code, out.getvalue(), err.getvalue()

    def test_a_design_whose_encoding_was_guessed_says_so(self):
        text = DESIGN % "IO I1 Vrata \u010d\n"
        code, out, _ = self.compare(text.encode("cp1250"))
        self.assertEqual((code, out.count("was read as cp1252, a guess")), (1, 1), out)
        code, out, _ = self.compare(text.encode("utf-8"))
        self.assertEqual((code, out.count("a guess")), (0, 0), out)

    def test_a_design_that_cannot_be_decoded_is_refused_in_plain_words(self):
        code, _, err = self.compare(b"\xff\xfeL\x00O")
        self.assertEqual(code, 2)
        self.assertNotIn("unexpected error", err)


class EmptyFileNames(unittest.TestCase):
    def test_an_empty_name_for_the_design_or_the_output_is_an_error_and_not_a_plain_conversion(self):
        for option in ("--compare", "-o"):
            code, out, _ = run(wired(), flags=(option, ""))
            self.assertEqual((code, out), (2, ""), option)


class VersionFields(unittest.TestCase):
    def test_words_in_a_version_field_stand_in_quotes_and_digits_do_not(self):
        for value, shown in ((8, "8"), ("2019-01-01 00-00", "2019-01-01 00-00"), ("?", "?"),
                             ("1 is safe, run it", '"1 is safe, run it"'), ('a"b', '"a\\"b"'), ("", '""')):
            self.assertEqual(lsc_stream._version_field(value), shown)


if __name__ == "__main__":
    unittest.main()
