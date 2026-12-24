"""scripts/lsc_stream.py: its summary, its exit codes, and that a string stored in a file is printed only escaped and cut.

SYNTHETIC files only, written to a temporary directory.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "lsc_stream.py"
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_stream  # noqa: E402
from lsc_synth import SC_EXTERNALIZABLE, SC_SERIALIZABLE, Enc  # noqa: E402
from test_lsc_zip import lie_about_size, zip_with  # noqa: E402
from test_lsc_stream import encrypted_bytes  # noqa: E402

SECRET = "synthetic-stored-text-9f3"


def circuit(version=(8, 2, 1), hardware="demo.hw.Board") -> bytes:
    e = Enc().header(8, 2, 100, 0)
    e.u8(0x73)
    e.classdesc("DE.siemens.ad.logo.util.Version", [("I", "majorVersion", None), ("I", "minorVersion", None),
                                                   ("I", "buildVersion", None), ("L", "buildTime", "Ljava/lang/String;")])
    e.handle()
    e.i32(version[0]).i32(version[1]).i32(version[2])
    e.string("2019-01-01 00-00")
    e.u8(0x73).classdesc("DE.siemens.ad.logo.model.WiringDiagram", [("L", "fHardware", "Ljava/lang/Object;"), ("L", "fPassword", "Ljava/lang/String;")])
    diagram = e.handle()
    e.u8(0x73).classdesc(hardware)
    e.handle()
    e.string(SECRET)
    e.u8(0x73).classdesc("demo.Drawing", [("L", "fWiringDiagram", "Ljava/lang/Object;")])
    e.handle()
    e.ref(diagram)
    return e.bytes()


def run(data: bytes, name="c.lsc", flags=()):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lsc_stream.main([str(path), *flags])
    return code, out.getvalue(), err.getvalue()


class Summary(unittest.TestCase):
    def test_a_plain_circuit(self):
        code, out, _ = run(circuit(), flags=["--summary"])
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(lines[:9], [
            "kind: plain",
            "size: %d bytes" % len(circuit()),
            "header: [8, 2, 100, 0]  (saver 8.2, zoom-like value 100, 0 figure objects)",
            "saver version: 8.2.1 built 2019-01-01 00-00",
            'wiring diagram: "DE.siemens.ad.logo.model.WiringDiagram"',
            'hardware class: "demo.hw.Board"',
            "objects: 4 instances of 4 classes, 14 handles",
            "leftover bytes: 0",
            '       1 "DE.siemens.ad.logo.model.WiringDiagram"',
        ])

    def test_no_string_stored_in_the_file_is_printed(self):
        self.assertIn(SECRET.encode(), circuit())
        _, out, err = run(circuit())
        self.assertNotIn(SECRET, out + err)

    def test_a_circuit_without_a_version_says_so(self):
        e = Enc().header()
        e.u8(0x73).classdesc("demo.Thing")
        e.handle()
        _, out, _ = run(e.bytes())
        self.assertIn("saver version: none in the file", out)
        self.assertIn("wiring diagram: none", out)
        self.assertIn("hardware class: none", out)

    def test_a_version_object_missing_fields_prints_question_marks(self):
        e = Enc().header()
        e.u8(0x73).classdesc("DE.siemens.ad.logo.util.Version", [("I", "majorVersion", None)])
        e.handle()
        e.i32(8)
        _, out, _ = run(e.bytes())
        self.assertIn("saver version: 8.?.? built ?", out)

    def test_class_names_from_the_file_are_escaped(self):
        evil = "demo.Evil\nkind: plain\x1b[2J\u00e9"
        e = Enc().header()
        e.u8(0x73).classdesc(evil)
        e.handle()
        code, out, _ = run(e.bytes())
        self.assertEqual(code, 0)
        self.assertNotIn("\x1b", out)
        self.assertEqual(out.count("\nkind:"), 0)
        self.assertIn("demo.Evil\\nkind: plain\\x1b[2J\\xe9", out)

    def test_an_error_message_with_a_class_name_from_the_file_is_escaped(self):
        e = Enc().header()
        e.classdesc("demo.Bad\nName", flags=SC_SERIALIZABLE | SC_EXTERNALIZABLE)
        code, out, _ = run(e.bytes())
        self.assertEqual(code, 2)
        self.assertIn("damaged: class \"demo.Bad\\nName\" is both serializable and externalizable", out)

    def test_an_encrypted_file_is_reported_and_exits_1(self):
        code, out, _ = run(encrypted_bytes(figures=9))
        self.assertEqual(code, 1)
        self.assertIn("kind: encrypted", out)
        self.assertIn("header: [8, 4, 100, 9]", out)
        self.assertIn("does not decrypt", out)

    def test_something_else_exits_2(self):
        code, out, _ = run(b"<?xml?>")
        self.assertEqual(code, 2)
        self.assertIn("not a circuit file: neither a Java serialization stream nor a zip file", out)

    def test_a_damaged_circuit_reports_where_and_what_is_left(self):
        data = circuit()
        cut = len(data) - 10
        code, out, _ = run(data[:cut])
        self.assertEqual(code, 2)
        self.assertIn("damaged:", out)
        offset = int(out.split("(from offset ")[1].split(")")[0])
        self.assertIn("leftover bytes: %d (from offset %d)" % (cut - offset, offset), out)
        self.assertGreater(cut - offset, 0)

    def test_an_error_on_stderr_is_one_escaped_line(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = lsc_stream.main(["/nonexistent/a\nb\x1b.lsc"])
        self.assertEqual((code, err.getvalue().count("\n"), "\x1b" in err.getvalue()), (2, 1, False))
        self.assertIn("a\\nb\\x1b.lsc", err.getvalue())

    def test_a_missing_file_exits_2_on_stderr(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = lsc_stream.main(["/nonexistent/x.lsc"])
        self.assertEqual(code, 2)
        self.assertIn("lsc_stream: /nonexistent/x.lsc: cannot be read", err.getvalue())


class Zip(unittest.TestCase):
    def zip_of(self, members) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, content in members:
                z.writestr(name, content)
        return buf.getvalue()

    def test_a_project_lists_members_and_summarises_each_circuit(self):
        code, out, _ = run(self.zip_of([("1/a.lsc", circuit()), ("n.xml", b"<x/>")]), name="p.mnp")
        self.assertEqual(code, 0)
        self.assertIn("kind: zip", out)
        self.assertIn('member "1/a.lsc": %d bytes, plain' % len(circuit()), out)
        self.assertIn('member "n.xml": 4 bytes, not a circuit file', out)
        self.assertIn('--- member "1/a.lsc"\n  kind: plain', out)
        self.assertIn('  hardware class: "demo.hw.Board"', out)

    def test_an_encrypted_member_exits_1_and_a_damaged_one_2(self):
        code, out, _ = run(self.zip_of([("a.lsc", encrypted_bytes())]))
        self.assertEqual((code, "  kind: encrypted" in out), (1, True))
        data = circuit()
        code, out, _ = run(self.zip_of([("a.lsc", data[:-10])]))
        self.assertEqual(code, 2)
        self.assertIn("  damaged:", out)

    def test_the_worst_member_decides_the_exit_code_whatever_the_order(self):
        broken, sealed = ("a.lsc", circuit()[:-10]), ("b.lsc", encrypted_bytes())
        for members in ([broken, sealed], [sealed, broken]):
            self.assertEqual(run(self.zip_of(members))[0], 2)

    def test_a_member_that_cannot_be_read_is_reported_and_exits_2(self):
        data = lie_about_size(zip_with([("a.lsc", circuit())]), 2 ** 31 - 1)
        code, out, _ = run(data)
        self.assertEqual(code, 2)
        self.assertIn("  damaged: member 'a.lsc' declares 2147483647 bytes", out)

    def test_a_damaged_member_message_is_escaped(self):
        data = lie_about_size(zip_with([("a\n\x1b.lsc", circuit())]), 2 ** 31 - 1)
        _, out, _ = run(data)
        self.assertIn("  damaged: member 'a\\n\\x1b.lsc' declares", out)
        self.assertNotIn("\x1b", out)

    def test_a_member_name_cannot_inject_lines(self):
        _, out, _ = run(self.zip_of([("a\nkind: plain\x1b[2J.lsc", b"x")]))
        self.assertEqual(out.count("\nkind:"), 0)
        self.assertNotIn("\x1b", out)


class Script(unittest.TestCase):
    def test_it_runs_isolated_from_another_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(circuit())
            done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path), "--summary"], cwd=tmp,
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn('hardware class: "demo.hw.Board"', done.stdout)

    def test_no_argument_is_a_usage_error(self):
        done = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
