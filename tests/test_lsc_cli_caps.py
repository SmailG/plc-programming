"""scripts/lsc_stream.py prints a bounded amount of text from a file: each string cut, each list cut with a count of the rest.

SYNTHETIC files only, written to a temporary directory.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import unittest
import zipfile
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_stream  # noqa: E402
from lsc_synth import Enc  # noqa: E402
from test_lsc_cli import circuit, run  # noqa: E402
from test_lsc_sinks import control_characters  # noqa: E402


def classes(names) -> bytes:
    e = Enc().header()
    for name in names:
        e.u8(0x73).classdesc(name)
        e.handle()
    return e.bytes()


def zip_of(members) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, content in members:
            z.writestr(name, content)
    return buf.getvalue()


class Strings(unittest.TestCase):
    def test_a_long_class_name_is_cut(self):
        _, out, _ = run(classes(["demo." + "N" * 5000]))
        self.assertLess(max(len(line) for line in out.splitlines()), lsc_stream.MAX_TEXT + 40)
        self.assertIn("N" * 20 + "...", out)

    def test_a_long_version_field_is_cut_and_escaped(self):
        e = Enc().header()
        e.u8(0x73).classdesc("DE.siemens.ad.logo.util.Version", [("I", "majorVersion", None), ("L", "buildTime", "Ljava/lang/String;")])
        e.handle()
        e.i32(8).string("t\x1b[2J\n" + "Z" * 5000)
        _, out, _ = run(e.bytes())
        line = [line for line in out.splitlines() if line.startswith("saver version")][0]
        self.assertLess(len(line), 120)
        self.assertEqual(control_characters(out), [])

    def test_a_quote_in_a_member_name_cannot_end_the_quoted_name(self):
        _, out, _ = run(zip_of([("it's \"x\" \\ y.txt", b"1")]))
        kept = "/" if os.sep == "\\" else "\\\\"  # zipfile itself turns a backslash into / on Windows
        self.assertIn('member "it\'s \\"x\\" ' + kept + ' y.txt": 1 bytes, not a circuit file', out)

    def test_an_error_line_on_stderr_is_cut(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            lsc_stream.main(["/nonexistent/" + "n" * 5000])
        self.assertLess(len(err.getvalue()), 500)


class Lists(unittest.TestCase):
    def test_the_class_histogram_shows_the_top_rows_and_counts_the_rest(self):
        names = ["demo.C%03d" % k for k in range(lsc_stream.MAX_CLASS_ROWS + 25)]
        code, out, _ = run(classes(names))
        rows = [line for line in out.splitlines() if line.startswith("  ") and "demo.C" in line]
        self.assertEqual((code, len(rows)), (0, lsc_stream.MAX_CLASS_ROWS))
        self.assertIn("  ... and 25 more classes (25 instances)", out)
        self.assertIn("objects: %d instances of %d classes" % (len(names), len(names)), out)

    def test_a_histogram_of_exactly_the_cap_has_no_more_line(self):
        _, out, _ = run(classes(["demo.C%03d" % k for k in range(lsc_stream.MAX_CLASS_ROWS)]))
        self.assertNotIn("more classes", out)

    def test_the_member_list_is_cut_with_a_count_of_the_rest(self):
        total = lsc_stream.MAX_MEMBER_ROWS + 30
        code, out, _ = run(zip_of([("f%03d.txt" % k, b"x") for k in range(total)]))
        listed = [line for line in out.splitlines() if line.startswith("member ")]
        self.assertEqual((code, len(listed)), (0, lsc_stream.MAX_MEMBER_ROWS))
        self.assertIn("... and 30 more members", out)
        self.assertIn("members: %d" % total, out)

    def test_circuit_members_past_the_cap_are_not_summarised_and_the_exit_code_says_so(self):
        total = lsc_stream.MAX_MEMBER_ROWS + 3
        code, out, _ = run(zip_of([("c%03d.lsc" % k, circuit()) for k in range(total)]))
        self.assertEqual(out.count("--- member "), lsc_stream.MAX_MEMBER_ROWS)
        self.assertIn("3 more circuit members not summarised", out)
        self.assertEqual(code, 1)


class SharedParseBudget(unittest.TestCase):
    def test_the_members_of_a_zip_share_one_parse_budget_in_the_summary(self):
        from lscstream import byte_reader, reader
        member = circuit()
        with mock.patch.object(byte_reader, "MAX_CELLS", 1_000):
            cells = reader.read_objects(member)[3]
        data = zip_of([("%d.lsc" % n, member) for n in range(5)])
        with mock.patch.object(byte_reader, "MAX_CELLS", cells * 2 + cells // 2):  # room for two members and a half
            code, out, _ = run(data, "p.mnp")
        self.assertEqual(code, 2)
        self.assertEqual(out.count("saver version"), 2)
        self.assertEqual(out.count("  not read: the parse budget of the whole project"), 3)
        self.assertNotIn("damaged", out)  # the members after the spent budget are not called damaged

    def test_a_circuit_too_big_for_a_whole_budget_of_its_own_is_still_called_damaged(self):
        from lscstream import byte_reader, reader
        member = circuit()
        with mock.patch.object(byte_reader, "MAX_CELLS", 1_000):
            cells = reader.read_objects(member)[3]
        with mock.patch.object(byte_reader, "MAX_CELLS", cells - 1):
            for data, name in ((member, "c.lsc"), (zip_of([("a.lsc", member)]), "p.mnp")):
                with self.subTest(name):
                    code, out, _ = run(data, name)
                    self.assertEqual(code, 2)
                    self.assertIn("damaged: more than %d stored values (the parse budget)" % (cells - 1), out)
                    self.assertNotIn("not read:", out)


class ZipMessages(unittest.TestCase):
    def test_the_message_of_an_unreadable_member_quotes_a_cut_name(self):
        """zipfile's own message for a local header that disagrees with the directory quotes both names, whole: here 12 kB of file text."""
        raw = bytearray(zip_of([("x" * 4000 + ".lsc", circuit())]))
        raw[30] = ord("y")  # the first byte of the name in the local header
        code, out, _ = run(bytes(raw), "p.mnp")
        self.assertEqual(code, 2)
        self.assertIn("damaged: member", out)
        self.assertLess(max(len(line) for line in out.splitlines()), lsc_stream.MAX_MESSAGE + 40)


if __name__ == "__main__":
    unittest.main()
