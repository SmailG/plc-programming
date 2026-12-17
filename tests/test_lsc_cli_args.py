"""scripts/lsc_to_logospec.py and scripts/lsc_stream.py: arguments that must be refused, output encodings, and what an unexpected error exits with.

SYNTHETIC files only, written to a temporary directory.
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))

import lsc_stream  # noqa: E402
import lsc_to_logospec  # noqa: E402

from lsc_circuit_synth import B, In, circuit_bytes  # noqa: E402
from test_lsc_to_logospec import complete_circuit, run  # noqa: E402


def titled_circuit(title: str) -> bytes:
    i1 = B("InputBlock", 1, prefix="I")
    gate = B("NotBlock", 1, [In("1", i1)], title=title)
    return circuit_bytes([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")], names={"I1": title})


def main_of(module, args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = module.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class OutputPath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input = Path(self.tmp.name) / "c.bin"  # not named like a circuit file, so only the same-file test can refuse it
        self.input.write_bytes(complete_circuit())

    def test_an_output_that_is_the_input_is_refused_and_the_input_is_untouched(self):
        before = self.input.read_bytes()
        code, _, err = main_of(lsc_to_logospec, [str(self.input), "-o", str(self.input)])
        self.assertEqual(code, 2)
        self.assertIn("same file as the input", err)
        self.assertEqual(self.input.read_bytes(), before)

    def test_an_output_that_reaches_the_input_by_another_spelling_a_link_or_a_hard_link_is_refused(self):
        before = self.input.read_bytes()
        link, hard = Path(self.tmp.name) / "sym.logospec", Path(self.tmp.name) / "hard.logospec"
        link.symlink_to(self.input)
        os.link(self.input, hard)
        for target in (link, hard, Path(self.tmp.name) / "." / "c.bin"):
            with self.subTest(target=target.name):
                self.assertEqual(main_of(lsc_to_logospec, [str(self.input), "-o", str(target)])[0], 2)
        self.assertEqual(self.input.read_bytes(), before)

    def test_an_output_named_like_a_circuit_file_is_refused(self):
        for name in ("out.lsc", "out.LLD", "out.mnp"):
            with self.subTest(name=name):
                target = Path(self.tmp.name) / name
                code, _, err = main_of(lsc_to_logospec, [str(self.input), "-o", str(target)])
                self.assertEqual(code, 2)
                self.assertIn("named like a circuit file", err)
                self.assertFalse(target.exists())

    def test_an_ordinary_output_is_written(self):
        target = Path(self.tmp.name) / "out.logospec"
        self.assertEqual(main_of(lsc_to_logospec, [str(self.input), "-o", str(target)])[0], 0)
        self.assertIn("B1 NOT I1", target.read_text(encoding="utf-8"))


class Options(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input = Path(self.tmp.name) / "c.lsc"
        self.input.write_bytes(complete_circuit())
        self.design = Path(self.tmp.name) / "d.logospec"
        self.design.write_text("LOGO 0BA8\nB1 NOT I1\nQ1 = B1\n", encoding="utf-8")

    def test_compare_with_a_convert_option_is_a_usage_error(self):
        for extra in (["--base", "230RC"], ["--module", "AM2"], ["-o", str(Path(self.tmp.name) / "o.logospec")]):
            with self.subTest(extra=extra):
                code, out, err = main_of(lsc_to_logospec, [str(self.input), "--compare", str(self.design)] + extra)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("--compare cannot be combined with", err)

    def test_base_and_module_with_a_line_break_or_a_control_character_are_refused(self):
        for flag in ("--base", "--module"):
            for value in ("230RC\nQ1 = Hi", "x\x1b[2J", "a\rb", "", "   ", "é", "x" * 200):
                with self.subTest(flag=flag, value=value[:12]):
                    code, out, err = main_of(lsc_to_logospec, [str(self.input), flag, value])
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(flag, err)

    def test_the_names_the_spec_knows_are_accepted(self):
        for value in ("230RC", "12/24RCE", "DM8 230R", "LOGO! 24CE", "AM2 PT100"):
            code, out, _ = main_of(lsc_to_logospec, [str(self.input), "--base", value, "--module", value])
            self.assertEqual(code, 0, value)
            self.assertIn("BASE " + value + "\n", out)


class Encodings(unittest.TestCase):
    TITLE = "Pumpa čišćenje 中文 ü"

    def run_script(self, script: str, path: Path, encoding: str):
        env = dict(os.environ, PYTHONIOENCODING=encoding)
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), str(path)], capture_output=True, env=env, timeout=60)

    def test_the_converter_survives_a_console_that_cannot_encode_the_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(titled_circuit(self.TITLE))
            done = self.run_script("lsc_to_logospec.py", path, "cp1252")
        self.assertEqual((done.returncode, done.stderr.decode("cp1252")[:15]), (0, "lsc_to_logospec"), done.stderr)
        text = done.stdout.decode("cp1252")
        self.assertIn("\\u4e2d\\u6587", text)  # what cp1252 cannot encode is written as an escape
        self.assertIn("\xfc", text)               # and what it can is written as itself

    def test_a_usage_error_naming_a_character_the_console_cannot_encode_is_exit_2_in_both(self):
        for script in ("lsc_to_logospec.py", "lsc_stream.py"):
            with self.subTest(script):
                env = dict(os.environ, PYTHONIOENCODING="cp1252")
                done = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), "x.lsc", "--\u4e2d"], capture_output=True, env=env, timeout=60)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn(b"\\u4e2d", done.stderr)

    def test_a_difference_that_quotes_a_name_from_the_file_prints_it_escaped(self):
        design = "LOGO 0BA8\nBASE 12/24RCE\nB1 NOT I1\nQ1 = B1\n"
        status, out, _ = run(titled_circuit(self.TITLE), designed=design)
        self.assertEqual(status, 1)
        self.assertIn("IO I1 name: design none, file", out)
        self.assertIn("\\u010d", out)
        self.assertNotIn("\u010d", out)

    def test_the_summary_survives_it_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(titled_circuit(self.TITLE))
            done = self.run_script("lsc_stream.py", path, "cp1252")
        self.assertEqual(done.returncode, 0, done.stderr)


class UnexpectedErrors(unittest.TestCase):
    def test_an_exception_nobody_planned_for_exits_2_with_one_clean_line_in_the_converter(self):
        with mock.patch.object(lsc_to_logospec, "read_file", side_effect=RuntimeError("boom \x1b[2J\nline two")):
            code, out, err = main_of(lsc_to_logospec, ["x.lsc"])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err.count("\n"), 1)
        self.assertIn("unexpected error (RuntimeError)", err)
        self.assertNotIn("\x1b", err)

    def test_the_same_in_the_compare_mode_and_in_the_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = Path(tmp) / "d.logospec"
            design.write_text("LOGO 0BA8\nBASE 12/24RCE\n", encoding="utf-8")
            with mock.patch.object(lsc_to_logospec, "read_file", side_effect=MemoryError("x")):
                code, _, err = main_of(lsc_to_logospec, ["x.lsc", "--compare", str(design)])
        self.assertEqual(code, 2)
        self.assertIn("unexpected error (MemoryError)", err)
        with mock.patch.object(lsc_stream, "read_file", side_effect=RecursionError("deep")):
            code, out, err = main_of(lsc_stream, ["x.lsc"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("unexpected error (RecursionError)", err)

    def test_a_keyboard_interrupt_is_not_swallowed(self):
        with mock.patch.object(lsc_to_logospec, "read_file", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                lsc_to_logospec.main(["x.lsc"])


if __name__ == "__main__":
    unittest.main()
