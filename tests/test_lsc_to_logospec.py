"""scripts/lsc_to_logospec.py: what it prints, its exit codes in both modes, and that the spec it writes passes the validator.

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

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "lsc_to_logospec.py"
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import lsc_to_logospec  # noqa: E402
from plccheck.logo import check_logo  # noqa: E402

from lscstream.circuit_tables import NOT_READ_FIELDS  # noqa: E402
from lsc_circuit_synth import B, Cls, In, Inst, circuit_bytes, relay_parameter, timer  # noqa: E402
from lsc_synth import SC_SERIALIZABLE, Enc  # noqa: E402
from test_lsc_zip import zip_with  # noqa: E402
from test_lsc_stream import encrypted_bytes  # noqa: E402


def complete_circuit() -> bytes:
    i1 = B("InputBlock", 1, prefix="I")
    gate = B("NotBlock", 1, [In("1", i1)])
    return circuit_bytes([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")])


def circuit_with_settings(*names: str) -> bytes:
    """A complete circuit whose file also stores program-wide settings: the field names are in the class descriptors, as in every real file."""
    i1 = B("InputBlock", 1, prefix="I")
    i1.inst.cls = Cls(i1.inst.cls.name, [("I", name, None) for name in names], i1.inst.cls.parent)
    gate = B("NotBlock", 1, [In("1", i1)])
    return circuit_bytes([i1, gate, B("OutputBlock", 1, [In("1", gate)], prefix="Q")])


def circuit_with_unknowns() -> bytes:
    i1 = B("InputBlock", 1, prefix="I")
    pulse = B("AsymPulseGeneratorBlock", 1, [In("En", i1), In("Par", param=timer("Minutes", 60000))])
    return circuit_bytes([i1, pulse, B("OutputBlock", 1, [In("1", pulse)], prefix="Q")])


def run(data: bytes, flags=(), name="c.lsc", designed=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)
        args = [str(path), *flags]
        if designed is not None:
            spec = Path(tmp) / "design.logospec"
            spec.write_text(designed, encoding="utf-8")
            args += ["--compare", str(spec)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lsc_to_logospec.main(args)
    return code, out.getvalue(), err.getvalue()


class Convert(unittest.TestCase):
    def test_a_complete_circuit_exits_0_and_prints_the_spec(self):
        code, out, err = run(complete_circuit())
        self.assertEqual(code, 0)
        self.assertIn("LOGO 0BA8", out)
        self.assertIn("B1 NOT I1", out)
        self.assertIn("1 blocks, 1 assignments, 0 unknowns", err)

    def test_a_circuit_with_unknowns_exits_1_and_says_how_many(self):
        code, out, err = run(circuit_with_unknowns())
        self.assertEqual(code, 1)
        self.assertIn("TH=?", out)
        self.assertIn("2 unknowns", err)

    def test_the_spec_is_written_to_a_file_with_o(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.logospec"
            code, out, _ = run(complete_circuit(), ["-o", str(target)])
            self.assertEqual((code, out), (0, ""))
            self.assertIn("B1 NOT I1", target.read_text(encoding="utf-8"))

    def test_base_and_modules_given_on_the_command_line_complete_the_header(self):
        _, out, _ = run(complete_circuit(), ["--base", "12/24RCE", "--module", "DM8 24", "--module", "AM2"])
        self.assertIn("BASE 12/24RCE\nMODULE DM8 24\nMODULE AM2\n", out)
        self.assertNotIn("are not stored in the file", out)

    def test_without_a_base_the_header_says_so_and_the_validator_reports_only_that(self):
        _, out, _ = run(complete_circuit())
        self.assertIn("not stored in the file", out)
        self.assertEqual([f.message for f in check_logo(out) if f.severity == "error"], ["missing the BASE <module> line"])

    def test_with_a_base_a_complete_circuit_passes_the_validator_without_a_finding(self):
        _, out, _ = run(complete_circuit(), ["--base", "12/24RCE"])
        self.assertEqual(check_logo(out), [])

    def test_a_ladder_program_a_class_with_no_mapping_and_a_damaged_file_exit_2_with_a_message(self):
        code, out, err = run(circuit_bytes([B("FutureBlock", 7)]))
        self.assertEqual((code, out), (2, ""))
        self.assertIn('refused: "FutureBlock" B7', err)
        code, _, err = run(circuit_bytes([], ladder=True))
        self.assertEqual(code, 2)
        self.assertIn("ladder", err)
        code, _, err = run(complete_circuit()[:-9])
        self.assertEqual(code, 2)
        self.assertIn("truncated", err)

    def test_an_encrypted_file_gets_the_container_layers_message_and_nothing_else(self):
        code, out, err = run(encrypted_bytes())
        self.assertEqual((code, out), (2, ""))
        self.assertIn("does not decrypt", err)

    def test_a_file_that_is_not_an_lsc_file_and_a_missing_file_exit_2(self):
        code, _, err = run(b"hello, this is text")
        self.assertEqual(code, 2)
        self.assertIn("not a circuit file", err)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(lsc_to_logospec.main(["/nonexistent/none.lsc"]), 2)

    def test_a_zip_is_refused_with_its_own_message(self):
        code, out, err = run(zip_with([("a.lsc", complete_circuit())]), name="n.mnp")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("zip", err)
        self.assertNotIn("not a circuit file", err)

    def test_what_a_file_says_is_escaped_in_the_message(self):
        stray = Cls("evil\x1b[31mName", [], None, SC_SERIALIZABLE | 0x04)  # serializable and externalizable at once: the reader refuses it by class name
        from lsc_circuit_synth import Graph
        enc = Enc().header(8, 2, 100, 0)
        Graph(enc).ref_or_write(Inst(stray))
        code, _, err = run(enc.bytes())
        self.assertEqual(code, 2)
        self.assertIn("evil\\x1b[31mName", err)
        self.assertNotIn("\x1b", err)

    def test_a_long_string_from_the_file_is_shortened_in_the_message(self):
        from lsc_circuit_synth import Graph
        enc = Enc().header(8, 2, 100, 0)
        Graph(enc).ref_or_write(Inst(Cls("long" * 400, [], None, SC_SERIALIZABLE | 0x04)))
        _, _, err = run(enc.bytes())
        self.assertLess(len(err), 400)
        self.assertIn("...", err)

    def test_an_inverted_output_is_a_comment_in_the_spec_and_an_unknown(self):
        i1 = B("InputBlock", 1, prefix="I")
        code, out, _ = run(circuit_bytes([i1, B("OutputBlock", 1, [In("1", i1, neg=True)], prefix="Q")]))
        self.assertEqual(code, 1)
        self.assertIn("# not carried: Q1 reads !I1", out)

    def test_the_header_names_the_saver_and_says_unknown_when_the_file_gives_none(self):
        from lscstream.circuit import extract_circuit
        from lscstream.container import parse_stream
        from lscstream.logospec_text import write_logospec
        circuit = extract_circuit(parse_stream(complete_circuit()))
        self.assertIn("# saver unknown, device class ", write_logospec(circuit, "t.lsc"))
        self.assertIn("# saver 8.4, device class Logo8", write_logospec(circuit, "t.lsc", "8.4", "Logo8"))

    def test_terminal_names_are_written_in_numeric_order(self):
        names = {"I10": "ten", "I2": "two", "I1": "one"}
        _, out, _ = run(circuit_bytes([B("InputBlock", 1, prefix="I")], names=names))
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("IO ")], ["IO I1 one", "IO I2 two", "IO I10 ten"])

    def test_it_runs_as_a_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(complete_circuit())
            done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("B1 NOT I1", done.stdout)


class Compare(unittest.TestCase):
    DESIGN = "LOGO 0BA8\nBASE 12/24RCE\nB1 NOT I1\nQ1 = B1\n"

    def test_identical_exits_0_and_says_so(self):
        code, out, _ = run(complete_circuit(), designed=self.DESIGN)
        self.assertEqual(code, 0)
        self.assertIn("0 difference(s), 0 item(s) not compared", out)

    def test_a_difference_exits_1_with_one_line_per_difference_and_a_count(self):
        code, out, _ = run(complete_circuit(), designed=self.DESIGN.replace("NOT I1", "NOT I2"))
        self.assertEqual(code, 1)
        self.assertIn("design.logospec:3: error LC003: B1 input 1: design I2, file I1", out)
        self.assertTrue(out.rstrip().endswith("1 difference(s), 0 item(s) not compared; compared by block number only"))

    def test_not_compared_items_are_listed_apart_and_make_the_exit_code_3_when_nothing_differs(self):
        code, out, _ = run(circuit_with_unknowns(), designed="LOGO 0BA8\nBASE 12/24RCE\nB1 ASYNC_PULSE I1 ; TH=1m ; TL=1m ; ret=off\nQ1 = B1\n")
        self.assertEqual(code, 3)
        self.assertIn("not compared (", out)
        self.assertIn("2 item(s) not compared", out)
        self.assertIn("not a statement that the two are identical", out)

    def test_a_difference_is_exit_1_even_when_items_are_not_compared(self):
        code, out, _ = run(circuit_with_unknowns(), designed="LOGO 0BA8\nBASE 12/24RCE\nB1 ASYNC_PULSE I2 ; TH=1m ; TL=1m ; ret=off\nQ1 = B1\n")
        self.assertEqual(code, 1)
        self.assertNotIn("not a statement", out)

    def test_a_file_compared_with_its_own_converted_spec_is_exit_3_with_as_many_items_as_the_conversion_has_unknowns(self):
        code, spec, err = run(circuit_with_unknowns(), ["--base", "12/24RCE"])
        self.assertEqual(code, 1)
        unknowns = int(err.split(" assignments, ")[1].split(" unknowns")[0])
        code, out, _ = run(circuit_with_unknowns(), designed=spec)
        self.assertEqual(code, 3)
        self.assertIn("0 difference(s), %d item(s) not compared" % unknowns, out)

    def test_a_complete_file_compared_with_its_own_converted_spec_is_exit_0(self):
        _, spec, _ = run(complete_circuit(), ["--base", "12/24RCE"])
        self.assertEqual(run(complete_circuit(), designed=spec)[0], 0)

    def test_a_design_with_a_syntax_error_cannot_be_compared(self):
        code, out, err = run(complete_circuit(), designed="LOGO 0BA8\nBASE 12/24RCE\nnot a line\n")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("LG005", err)
        self.assertIn("cannot be compared", err)

    def test_a_design_with_no_generation_cannot_be_compared(self):
        self.assertEqual(run(complete_circuit(), designed="B1 NOT I1\n")[0], 2)

    def test_a_file_that_is_refused_cannot_be_compared(self):
        code, _, err = run(circuit_bytes([B("FutureBlock", 7)]), designed=self.DESIGN)
        self.assertEqual(code, 2)
        self.assertIn("refused", err)
        self.assertEqual(run(encrypted_bytes(), designed=self.DESIGN)[0], 2)

    def test_a_design_that_is_not_there_or_is_too_big_cannot_be_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, spec = Path(tmp) / "c.lsc", Path(tmp) / "d.logospec"
            path.write_bytes(complete_circuit())
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(lsc_to_logospec.main([str(path), "--compare", str(spec)]), 2)
            spec.write_bytes(b"#" * (lsc_to_logospec.MAX_SPEC_BYTES + 1))
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(lsc_to_logospec.main([str(path), "--compare", str(spec)]), 2)
            self.assertIn("over", err.getvalue())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_a_design_that_is_a_named_pipe_cannot_be_compared_and_is_not_waited_for(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, fifo = Path(tmp) / "c.lsc", Path(tmp) / "d.logospec"
            path.write_bytes(complete_circuit())
            os.mkfifo(str(fifo))
            done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path), "--compare", str(fifo)], capture_output=True, text=True, timeout=10)
        self.assertEqual(done.returncode, 2)
        self.assertIn("not a regular file", done.stderr)

    def test_a_design_that_is_not_text_cannot_be_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, spec = Path(tmp) / "c.lsc", Path(tmp) / "d.logospec"
            path.write_bytes(complete_circuit())
            spec.write_bytes(b"\xff\xfe\x00bad")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(lsc_to_logospec.main([str(path), "--compare", str(spec)]), 2)


class ProgramWideSettings(unittest.TestCase):
    """Settings the file stores for the whole program are named and never read: outside both exit codes, not an unknown and not an item not compared."""

    def test_a_file_that_stores_them_converts_with_exit_0_and_names_them_in_the_header(self):
        code, out, err = run(circuit_with_settings("fPassword", "fDecimalPlace"), ["--base", "12/24RCE"])
        self.assertEqual(code, 0)
        self.assertIn("# Not read (stored in the file, no line for it in the spec): fPassword, fDecimalPlace", out)
        self.assertIn("0 unknowns", err)

    def test_a_file_that_stores_them_compared_with_its_own_spec_is_exit_0(self):
        data = circuit_with_settings("fPassword", "fNetworkInfo")
        _, spec, _ = run(data, ["--base", "12/24RCE"])
        code, out, _ = run(data, designed=spec)
        self.assertEqual(code, 0)
        self.assertIn("0 difference(s), 0 item(s) not compared", out)
        self.assertNotIn("not compared (", out)

    def test_a_compare_always_prints_one_line_that_names_every_setting_it_does_not_read(self):
        for data in (complete_circuit(), circuit_with_settings("fPassword")):
            with self.subTest(stores_one=data != complete_circuit()):
                _, out, _ = run(data, designed=Compare.DESIGN)
                notes = [line for line in out.splitlines() if "program-wide settings" in line]
                self.assertEqual(len(notes), 1)
                self.assertTrue(all(name in notes[0] for name in NOT_READ_FIELDS), notes[0])
                self.assertIn("not read and not compared", notes[0])
                self.assertNotIn("LC090", notes[0])

    def test_the_line_comes_before_the_count_and_does_not_change_the_exit_code_of_a_difference(self):
        code, out, _ = run(circuit_with_settings("fPassword"), designed=Compare.DESIGN.replace("NOT I1", "NOT I2"))
        self.assertEqual(code, 1)
        lines = out.rstrip().splitlines()
        self.assertIn("program-wide settings", lines[-2])
        self.assertTrue(lines[-1].endswith("1 difference(s), 0 item(s) not compared; compared by block number only"))

    def test_a_real_unknown_still_makes_exit_3_beside_the_settings(self):
        data = circuit_with_unknowns()
        _, spec, _ = run(data, ["--base", "12/24RCE"])
        code, out, _ = run(data, designed=spec)
        self.assertEqual(code, 3)
        self.assertIn("program-wide settings", out)


if __name__ == "__main__":
    unittest.main()
