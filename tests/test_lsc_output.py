"""Where the two programs write: the -o file, standard output that is redirected, closed or gone, and how much a compare prints.

SYNTHETIC files only, written to a temporary directory. The scripts run as processes where the outcome is the process's.
"""

from __future__ import annotations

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
from lscstream.errors import LscError  # noqa: E402
from lscstream.output import write_file  # noqa: E402
from test_lsc_cli_args import main_of  # noqa: E402
from test_lsc_to_logospec import complete_circuit, run  # noqa: E402

CONVERT, SUMMARY = "lsc_to_logospec.py", "lsc_stream.py"
NAME = "Pumpa čišćenje"


class TemporaryFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.input = self.tmp / "c.lsc"
        self.input.write_bytes(complete_circuit())

    def script(self, name, *args, env=None, **kw):
        kw.setdefault("capture_output", True)
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / name), *map(str, args)], timeout=60,
                              env=dict(os.environ, **(env or {})), **kw)


class OutputFile(TemporaryFiles):
    def write_to(self, target):
        return main_of(lsc_to_logospec, [str(self.input), "-o", str(target)])

    def use_umask(self, mask):
        self.addCleanup(os.umask, os.umask(mask))

    def assert_refused(self, target, why):
        code, out, err = self.write_to(target)
        self.assertEqual((code, out), (2, ""), err)
        self.assertIn("not written: " + why, err)

    @unittest.skipUnless(hasattr(os, "symlink"), "no symbolic links here")
    def test_a_symbolic_link_is_refused_and_its_target_is_untouched(self):
        other = self.tmp / "other.txt"
        other.write_text("keep me", encoding="utf-8")
        (self.tmp / "link").symlink_to(other)
        self.assert_refused(self.tmp / "link", "it is a symbolic link")
        self.assertEqual(other.read_text(encoding="utf-8"), "keep me")

    @unittest.skipUnless(hasattr(os, "symlink"), "no symbolic links here")
    def test_a_dangling_link_is_refused_and_its_target_is_not_created(self):
        (self.tmp / "link").symlink_to(self.tmp / "missing")
        self.assert_refused(self.tmp / "link", "it is a symbolic link")
        self.assertFalse((self.tmp / "missing").exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_a_named_pipe_nobody_reads_is_refused_without_waiting(self):
        os.mkfifo(self.tmp / "pipe")
        done = self.script(CONVERT, self.input, "-o", self.tmp / "pipe")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn(b"not written: it is not a regular file", done.stderr)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_a_named_pipe_somebody_reads_is_refused_and_gets_nothing(self):
        os.mkfifo(self.tmp / "pipe")
        reader = os.open(str(self.tmp / "pipe"), os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        self.assert_refused(self.tmp / "pipe", "it is not a regular file")
        self.assertEqual(os.read(reader, 100), b"")

    def test_a_directory_is_refused(self):
        self.assertEqual(self.write_to(self.tmp)[0], 2)

    def test_a_new_file_and_a_longer_old_file_hold_exactly_the_spec(self):
        spec = run(complete_circuit())[1].encode("utf-8")
        for name, old in (("new.logospec", None), ("old.logospec", b"x" * 100_000)):
            target = self.tmp / name
            if old is not None:
                target.write_bytes(old)
            self.assertEqual(self.write_to(target)[0], 0, name)
            self.assertEqual(target.read_bytes().replace(b"\r\n", b"\n"), spec, name)

    def test_a_write_that_fails_or_is_interrupted_leaves_the_old_file_and_nothing_else(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        before = sorted(os.listdir(self.tmp))
        for step in ("chmod", "replace"):
            for failure in (OSError(28, "No space left on device"), KeyboardInterrupt()):
                with self.subTest((step, type(failure).__name__)):
                    with mock.patch.object(os, step, side_effect=failure):
                        if isinstance(failure, OSError):
                            self.assert_refused(target, "No space left on device")
                        else:
                            self.assertRaises(KeyboardInterrupt, write_file, str(target), "new")
                    self.assertEqual(target.read_text(encoding="utf-8"), "my notes")
                    self.assertEqual(sorted(os.listdir(self.tmp)), before)

    def test_the_new_file_is_made_in_the_folder_of_the_old_one_and_only_its_owner_can_read_it(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        seen = []
        real = os.chmod

        def watch(path, mode):
            seen.append((Path(path).parent, os.stat(path).st_mode & 0o077))
            real(path, mode)

        self.use_umask(0o022)  # under a stricter one every new file would be private
        with mock.patch.object(os, "chmod", watch):
            self.assertEqual(self.write_to(target)[0], 0)
        self.assertEqual([folder for folder, _ in seen], [self.tmp])
        if os.name != "nt":
            self.assertEqual(seen[0][1], 0)

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "permissions do not bind here")
    def test_a_file_protected_while_the_text_is_written_is_not_replaced(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        real = os.fdopen

        def protect_then_open(*args, **kw):
            target.chmod(0o400)
            return real(*args, **kw)

        with mock.patch.object(os, "fdopen", protect_then_open):
            self.assertRaisesRegex(LscError, "it is write-protected", write_file, str(target), "new")
        self.assertEqual((target.read_text(encoding="utf-8"), target.stat().st_mode & 0o777), ("my notes", 0o400))
        self.assertEqual(sorted(os.listdir(self.tmp)), ["c.lsc", "old.logospec"])

    @unittest.skipIf(os.name == "nt", "no permission bits here")
    def test_a_new_file_follows_the_umask_and_one_removed_during_the_write_comes_back_with_its_permissions(self):
        self.use_umask(0o022)
        self.assertEqual(self.write_to(self.tmp / "new.logospec")[0], 0)
        self.assertEqual((self.tmp / "new.logospec").stat().st_mode & 0o777, 0o644)
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        target.chmod(0o640)
        real = os.fdopen

        def remove_then_open(*args, **kw):
            target.unlink()
            return real(*args, **kw)

        with mock.patch.object(os, "fdopen", remove_then_open):
            write_file(str(target), "new")
        self.assertEqual((target.read_text(encoding="utf-8"), target.stat().st_mode & 0o777), ("new", 0o640))

    @unittest.skipUnless(hasattr(os, "getgroups") and len(set(os.getgroups())) > 1, "needs a second group")
    def test_an_old_file_keeps_its_group_or_no_group_can_read_the_new_one(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        group = next(number for number in os.getgroups() if number != target.stat().st_gid)
        os.chown(target, -1, group)
        target.chmod(0o664)
        write_file(str(target), "new")
        self.assertEqual((target.stat().st_gid, target.stat().st_mode & 0o777), (group, 0o664))
        for old, new in ((0o664, 0o604), (0o604, 0o600), (0o640, 0o600)):
            os.chown(target, -1, group)
            target.chmod(old)
            with mock.patch.object(os, "chown", side_effect=PermissionError(1, "Operation not permitted")):
                write_file(str(target), "newer")
            self.assertEqual((target.read_text(encoding="utf-8"), target.stat().st_mode & 0o777), ("newer", new))

    def test_a_file_of_the_same_group_is_replaced_without_chown_which_windows_does_not_have(self):
        target = self.tmp / "old.logospec"
        write_file(str(target), "my notes")
        with mock.patch.object(os, "chown", side_effect=AssertionError("called"), create=True):
            write_file(str(target), "new")
        self.assertEqual(target.read_text(encoding="utf-8"), "new")

    @unittest.skipUnless(hasattr(os, "symlink") and hasattr(os, "O_NOFOLLOW"), "no symbolic links here")
    def test_a_link_that_appears_after_the_look_is_not_followed(self):
        other = self.tmp / "other.txt"
        other.write_text("keep me", encoding="utf-8")
        (self.tmp / "link").symlink_to(other)
        regular = os.lstat(other)
        with mock.patch.object(os, "lstat", lambda path: regular):
            self.assertRaises(LscError, write_file, str(self.tmp / "link"), "new")
        self.assertTrue((self.tmp / "link").is_symlink())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_a_pipe_that_appears_after_the_look_is_not_waited_for(self):
        os.mkfifo(self.tmp / "pipe")
        code = ("import os, sys\nsys.path.insert(0, sys.argv[1])\nfrom lscstream.errors import LscError\nfrom lscstream.output import write_file\n"
                "regular = os.lstat(sys.argv[2])\nos.lstat = lambda path: regular\n"
                "try:\n    write_file(sys.argv[3], 'new')\nexcept LscError:\n    sys.exit(7)\n")
        done = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS), str(self.input), str(self.tmp / "pipe")], timeout=20)
        self.assertEqual(done.returncode, 7)

    def test_a_file_the_system_does_not_let_us_write_is_refused_whatever_its_mode_says(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        real = os.open

        def deny_the_target(path, *args, **kw):
            if str(path) == str(target):
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kw)

        with mock.patch.object(os, "open", deny_the_target):
            self.assertRaisesRegex(LscError, "it is write-protected", write_file, str(target), "new")
        self.assertEqual(target.read_text(encoding="utf-8"), "my notes")

    def test_a_failed_cleanup_does_not_hide_why_the_file_was_not_written(self):
        full = mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device"))
        with full, mock.patch.object(os, "unlink", side_effect=OSError(5, "Input/output error")):
            self.assert_refused(self.tmp / "new.logospec", "No space left on device")

    def test_a_missing_folder_is_refused_in_the_words_of_the_option(self):
        self.assert_refused(self.tmp / "missing" / "out.logospec", "No such file or directory")

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "permissions do not bind here")
    def test_a_folder_that_cannot_be_written_is_refused(self):
        folder = self.tmp / "folder"
        folder.mkdir()
        (folder / "old.logospec").write_text("my notes", encoding="utf-8")
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        self.assert_refused(folder / "old.logospec", "Permission denied")
        self.assertEqual((folder / "old.logospec").read_text(encoding="utf-8"), "my notes")

    def test_text_that_cannot_be_written_whole_leaves_the_old_file_and_nothing_else(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        self.assertRaises(UnicodeEncodeError, write_file, str(target), "x" * 100_000 + "\ud800")
        self.assertEqual(target.read_text(encoding="utf-8"), "my notes")
        self.assertEqual(sorted(os.listdir(self.tmp)), ["c.lsc", "old.logospec"])

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0, "permissions do not bind here")
    def test_an_old_file_keeps_its_permissions_and_a_write_protected_one_is_refused(self):
        target = self.tmp / "old.logospec"
        target.write_text("my notes", encoding="utf-8")
        target.chmod(0o750)
        self.assertEqual(self.write_to(target)[0], 0)
        self.assertEqual(target.stat().st_mode & 0o777, 0o750)
        target.write_text("my notes", encoding="utf-8")
        target.chmod(0o440)
        self.assert_refused(target, "it is write-protected")
        self.assertEqual(target.read_text(encoding="utf-8"), "my notes")

    def test_a_refused_input_creates_no_output(self):
        self.input.write_bytes(b"not a circuit")
        self.assertEqual(self.write_to(self.tmp / "out.logospec")[0], 2)
        self.assertFalse((self.tmp / "out.logospec").exists())


def named_circuit() -> bytes:
    i1 = B("InputBlock", 1, prefix="I")
    gate = B("NotBlock", 1, [In("1", i1)])
    return circuit_bytes([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")], names={"I1": NAME})


class RedirectedOutput(TemporaryFiles):
    def test_a_redirected_spec_is_utf8_and_compares_as_identical_whatever_the_console_encoding(self):
        self.input.write_bytes(named_circuit())
        env = {"PYTHONIOENCODING": "cp1252"}
        spec = self.tmp / "d.logospec"
        with spec.open("wb") as handle:
            done = self.script(CONVERT, self.input, "--base", "12/24RCE", env=env, capture_output=False, stdout=handle, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(NAME.encode("utf-8"), spec.read_bytes())
        compared = self.script(CONVERT, self.input, "--compare", spec, env=env)
        self.assertEqual(compared.returncode, 0, compared.stdout + compared.stderr)

    def test_a_terminal_that_cannot_encode_a_character_gets_an_escape(self):
        class Terminal(io.TextIOWrapper):
            def isatty(self):
                return True

        raw = io.BytesIO()
        terminal = Terminal(raw, encoding="cp1252")
        with mock.patch.object(sys, "stdout", terminal):
            lsc_to_logospec._make_output_safe()
            terminal.write("ü 中")
            terminal.flush()
        self.assertEqual(raw.getvalue(), "ü \\u4e2d".encode("cp1252"))


class DesignEncodings(TemporaryFiles):
    DESIGN = "LOGO 0BA8\r\nBASE 12/24RCE\r\nIO I1 %s\r\nB1 NOT I1\r\nQ1 = B1\r\n"

    def test_a_design_is_decoded_as_the_validator_decodes_it(self):
        self.input.write_bytes(named_circuit())
        for name, data in (("utf-8 with a byte order mark", (self.DESIGN % NAME).encode("utf-8-sig")),
                           ("utf-16", (self.DESIGN % NAME).encode("utf-16"))):
            with self.subTest(name):
                (self.tmp / "d.logospec").write_bytes(data)
                code, out, err = main_of(lsc_to_logospec, [str(self.input), "--compare", str(self.tmp / "d.logospec")])
                self.assertEqual(code, 0, out + err)

    def test_a_cp1252_design_is_compared(self):
        self.input.write_bytes(named_circuit())
        (self.tmp / "d.logospec").write_bytes((self.DESIGN % "Ventil Süd").encode("cp1252"))
        code, out, _ = main_of(lsc_to_logospec, [str(self.input), "--compare", str(self.tmp / "d.logospec")])
        self.assertEqual(code, 1, out)
        self.assertIn('IO I1 name: design "Ventil S\\xfcd"', out)


class ClosedOutput(TemporaryFiles):
    def test_a_closed_standard_output_is_exit_2_in_both_programs(self):
        for program in (lsc_to_logospec, lsc_stream):
            closed = open(os.devnull, "w", encoding="utf-8")  # a real file: argparse asks it for its descriptor
            closed.close()
            err = io.StringIO()
            with self.subTest(program.__name__), mock.patch.object(sys, "stdout", closed), mock.patch.object(sys, "stderr", err):
                self.assertEqual(program.main([str(self.input)]), 2)
                self.assertIn("no standard output", err.getvalue())

    def with_no_reader(self, script, *args):
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            return self.script(script, *args, capture_output=False, stdout=write_end, stderr=subprocess.PIPE)
        finally:
            os.close(write_end)

    def assert_clean_failure(self, done):
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertNotIn(b"assignments", done.stderr)  # no summary of a conversion whose output was lost
        self.assertNotIn(b"Traceback", done.stderr)
        self.assertNotIn(b"Exception ignored", done.stderr)

    def large_circuit(self) -> bytes:
        i1 = B("InputBlock", 1, prefix="I")
        return circuit_bytes([i1] + [B("NotBlock", n, [In("1", i1)], title="t" * 50) for n in range(1, 500)])

    def test_a_pipe_nobody_reads_is_exit_2_without_a_traceback(self):
        design = self.tmp / "d.logospec"
        design.write_text("LOGO 0BA8\nBASE 12/24RCE\n", encoding="utf-8")
        for data in (complete_circuit(), self.large_circuit()):  # one that fits the buffer and one that does not
            self.input.write_bytes(data)
            for script, args in ((CONVERT, ()), (CONVERT, ("--compare", design)), (SUMMARY, ())):
                with self.subTest((script, args[:1], len(data))):
                    self.assert_clean_failure(self.with_no_reader(script, self.input, *args))

    @unittest.skipUnless(os.name == "posix", "closing the descriptor in the child is POSIX")
    def test_no_standard_output_at_all_is_exit_2(self):
        design = self.tmp / "d.logospec"
        design.write_text("LOGO 0BA8\nBASE 12/24RCE\nB1 NOT I1\nQ1 = B1\n", encoding="utf-8")
        for script, args in ((CONVERT, ()), (CONVERT, ("--compare", design)), (SUMMARY, ())):
            with self.subTest((script, args[:1])):
                done = self.script(script, self.input, *args, capture_output=False, stderr=subprocess.PIPE, preexec_fn=lambda: os.close(1))
                self.assert_clean_failure(done)
                self.assertIn(b"standard output", done.stderr)

    @unittest.skipUnless(os.name == "posix", "closing the descriptor in the child is POSIX")
    def test_no_standard_output_does_not_stop_a_conversion_into_a_file(self):
        done = self.script(CONVERT, self.input, "-o", self.tmp / "o.logospec", capture_output=False, stderr=subprocess.PIPE,
                           preexec_fn=lambda: os.close(1))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("B1 NOT I1", (self.tmp / "o.logospec").read_text(encoding="utf-8"))


class Sizes(TemporaryFiles):
    def test_each_list_of_a_compare_is_cut_and_the_counts_are_not(self):
        data = circuit_bytes([B("MessageBlock", n) for n in range(1, 8)])
        design = "LOGO 0BA8\nBASE 12/24RCE\n" + "".join("B%d AND\nQ%d = B%d\n" % (n, n, n) for n in range(1, 4))
        full = run(data, designed=design)
        with mock.patch.object(lsc_to_logospec, "MAX_COMPARE_LINES", 2):
            code, out, _ = run(data, designed=design)
        self.assertEqual(code, full[0])
        self.assertEqual(out.splitlines()[-1], full[1].splitlines()[-1])  # the counts line
        differences = sum(": error LC" in line for line in full[1].splitlines())
        skipped = sum(": warning LC090" in line for line in full[1].splitlines())
        self.assertGreater(min(differences, skipped), 2)
        self.assertEqual(sum(": error LC" in line for line in out.splitlines()), 2)
        self.assertEqual(sum(": warning LC090" in line for line in out.splitlines()), 2)
        self.assertIn("... and %d more\n" % (differences - 2), out)
        self.assertIn("... and %d more\n" % (skipped - 2), out)

    def test_a_list_at_the_cap_has_no_more_line(self):
        data = circuit_bytes([B("MessageBlock", n) for n in range(1, 3)])
        design = "LOGO 0BA8\nBASE 12/24RCE\nB1 MESSAGE\nB2 MESSAGE\n"
        with mock.patch.object(lsc_to_logospec, "MAX_COMPARE_LINES", 2):
            self.assertNotIn("more\n", run(data, designed=design)[1])

    def test_a_design_of_256_kib_is_read_and_one_byte_more_is_not(self):
        base = b"LOGO 0BA8\nBASE 12/24RCE\nB1 NOT I1\nQ1 = B1\n#"
        design = self.tmp / "d.logospec"
        for size, code in ((256 * 1024, 0), (256 * 1024 + 1, 2)):
            design.write_bytes(base + b"#" * (size - len(base)))
            got, _, err = main_of(lsc_to_logospec, [str(self.input), "--compare", str(design)])
            self.assertEqual(got, code, err)
        self.assertIn("over the %d byte limit" % (256 * 1024), err)


if __name__ == "__main__":
    unittest.main()
