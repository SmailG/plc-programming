"""`--compare`: the designed spec has to pass the validator's error rules first, or it is not compared. SYNTHETIC files only."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from plccheck.logo import check_logo  # noqa: E402

from test_lsc_to_logospec import complete_circuit, run  # noqa: E402

HEAD = "LOGO 0BA8\nBASE 12/24RCE\n"
GOOD = HEAD + "B1 NOT I1\nQ1 = B1\n"


def errors_of(text: str):
    return sorted({f.code for f in check_logo(text) if f.severity == "error"})


class DesignErrors(unittest.TestCase):
    """What the compare would read wrongly if it did not refuse: each of these is a validator error, and each one compares as identical to the file."""

    CASES = (
        ("an inverted output source", HEAD + "B1 NOT I1\nQ1 = !B1\n", "LG005"),
        ("a parameter given twice", HEAD + "B1 NOT I1 ; T=5s ; T=6s\nQ1 = B1\n", "LG007"),
        ("an output assigned twice", HEAD + "B1 NOT I1\nQ1 = B1\nQ1 = I1\n", "LG002"),
        ("a block defined twice", HEAD + "B1 NOT I1\nB1 NOT I2\nQ1 = B1\n", "LG005"),
        ("no BASE line", "LOGO 0BA8\nB1 NOT I1\nQ1 = B1\n", "LG005"),
    )

    def test_the_validator_calls_each_of_them_an_error_and_a_good_design_none(self):
        for name, text, code in self.CASES:
            with self.subTest(name):
                self.assertEqual(errors_of(text), [code])
        self.assertEqual(errors_of(GOOD), [])

    def test_each_is_refused_with_exit_2_the_validators_line_and_no_comparison(self):
        for name, text, code in self.CASES:
            with self.subTest(name):
                status, out, err = run(complete_circuit(), designed=text)
                self.assertEqual((status, out), (2, ""))
                self.assertIn("error %s" % code, err)
                self.assertIn("so it cannot be compared", err)

    def test_the_file_the_inverted_output_hides_would_have_compared_identical_without_the_check(self):
        from lscstream.circuit_compare import circuit_from_spec, compare
        from lscstream.circuit import extract_circuit
        from lscstream.container import parse_stream
        designed, _ = circuit_from_spec(HEAD + "B1 NOT I1\nQ1 = !B1\n")
        differences, _ = compare(designed, extract_circuit(parse_stream(complete_circuit())))
        self.assertEqual(differences, [])  # the library alone cannot see it: the check before it is what refuses

    def test_a_warning_does_not_stop_the_compare(self):
        design = HEAD + "B1 ASYNC_PULSE I1 ; TH=? ; TL=1m\nQ1 = B1\n"
        self.assertEqual(errors_of(design), [])
        self.assertTrue([f for f in check_logo(design) if f.severity == "warning"])
        self.assertNotEqual(run(complete_circuit(), designed=design)[0], 2)

    def test_a_design_with_no_logo_line_says_why(self):
        status, _, err = run(complete_circuit(), designed="BASE 12/24RCE\nB1 NOT I1\nQ1 = B1\n")  # only the LOGO line is missing
        self.assertEqual(status, 2)
        self.assertIn("missing the LOGO <generation> line", err)

    def test_a_design_that_cannot_be_read_says_why(self):
        import contextlib, io, tempfile
        import lsc_to_logospec
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.lsc"
            path.write_bytes(complete_circuit())
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(lsc_to_logospec.main([str(path), "--compare", str(Path(tmp) / "none.logospec")]), 2)
        self.assertIn("none.logospec: cannot be read", err.getvalue())

    def test_at_most_twenty_errors_are_printed(self):
        text = HEAD + "".join("B%d NOT I1\nB%d NOT I2\n" % (n, n) for n in range(1, 40)) + "Q1 = B1\n"
        status, _, err = run(complete_circuit(), designed=text)
        self.assertEqual(status, 2)
        self.assertEqual(err.count("error LG005"), 20)
        self.assertIn("error(s) the validator reports", err)


if __name__ == "__main__":
    unittest.main()
