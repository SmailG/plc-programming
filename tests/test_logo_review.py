"""LOGO! circuit spec checker: the checks added in the review of PR 13 (glued `;`, M8, module totals, IO lines, totals line, parameters,
unread blocks). Each has input it must catch and a valid control; the rest of the rules are in test_logo.py, test_logo_checks.py and
test_logo_flags.py."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo  # noqa: E402

VALIDATE = HERE.parent / "scripts" / "plc_validate.py"
HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


def kinds(text: str) -> list[tuple[str, str, int | None]]:
    return [(f.severity, f.code, f.line) for f in check_logo(text)]


class SemicolonGluedToTheFunction(unittest.TestCase):
    def test_a_field_may_follow_the_function_name_without_a_blank(self):
        self.assertEqual(codes(HEADER + "B1 WEEKLY_TIMER; ret=off\nQ1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND;ret=on\nQ1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND I1 I2;ret=off\nQ1 = B1\n"), [])  # control: glued to the last input worked before

    def test_the_glued_field_is_read_not_dropped(self):
        relays = "".join(f"B{n} EDGE_WIPING_RELAY;ret=on\n" for n in range(1, 64))  # 4 REM bytes each: 63 are over 250
        self.assertEqual(codes(HEADER + relays), ["LG001@66"])
        self.assertEqual(codes(HEADER + relays.replace("ret=on", "ret=off")), [])  # control
        self.assertEqual(codes(HEADER + "B1 AND;ret=maybe\n"), ["LG005@4"])

    def test_an_unknown_function_is_still_reported_by_its_name_alone(self):
        found = check_logo(HEADER + "B1 FLIPFLOP; ret=off\n")
        self.assertEqual([(f.code, f.line) for f in found], [("LG004", 4)])
        self.assertIn("unknown function FLIPFLOP; see", found[0].message)  # the `;` is the message's own, not the name's


class ModulesWithoutAKnownBase(unittest.TestCase):
    def test_an_unknown_base_does_not_hide_a_bad_module(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nMODULE DM99\n"), ["LG005@2", "LG005@3"])
        self.assertEqual(codes("LOGO 0BA6\nMODULE DM99\n"), ["LG005@None", "LG005@2"])  # no BASE line at all
        self.assertEqual(codes("LOGO 0BA8\nBASE 777RC\nMODULE AM2 PT100\n"), ["LG005@2", "LG003@3"])  # not in the 0BA8 module list

    def test_a_good_module_on_an_unknown_base_adds_nothing(self):
        # The supply class of an unknown base is unknown, so the 230 V / low-voltage rule cannot apply.
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nMODULE DM8 230R\nMODULE DM8 24\n"), ["LG005@2"])

    def test_the_generation_limits_still_apply_to_connections(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nMODULE DM99\nB1 AND I25 X\n"), ["LG005@2", "LG005@3", "LG003@4"])


class DuplicateIoName(unittest.TestCase):
    def test_the_same_name_on_two_terminals_is_a_warning(self):
        self.assertEqual(kinds(HEADER + "IO I1 start\nIO I2 START\n"), [("warning", "LG005", 5)])
        self.assertEqual(kinds(HEADER + "IO I1 PB\nIO Q1 PB\n"), [("warning", "LG005", 5)])

    def test_the_same_terminal_twice_and_distinct_names_are_unchanged(self):
        self.assertEqual(kinds(HEADER + "IO I1 A\nIO I01 B\n"), [("error", "LG005", 5)])  # one terminal, two lines: still an error
        self.assertEqual(kinds(HEADER + "IO I1 A\nIO I1 A\n"), [("error", "LG005", 5), ("warning", "LG005", 5)])  # both repeated
        self.assertEqual(kinds(HEADER + "IO I1 A\nIO I2 B\n"), [])  # control


class IoLines(unittest.TestCase):
    def test_naming_an_open_connector_is_not_reading_it_as_an_input(self):
        self.assertEqual(codes(HEADER + "IO X1 UNUSED\nB1 AND I1 X\nX1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "IO X17 TOO_FAR\n"), ["LG003@4"])  # control: the number is still checked (0BA6 has X1 to X16)
        self.assertEqual(codes(HEADER + "B1 AND X1 X\n"), ["LG003@4"])  # control: as a block input X1 is still wrong

    def test_naming_a_flag_is_not_reading_it(self):
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nIO M5 LATCH_FLAG\nIO NQ1 NET_OUT\n"), [])
        self.assertEqual(codes(HEADER + "IO M5 LATCH_FLAG\nB1 AND M5 X\n"), ["LG003@5"])  # control: a real read still needs a writer

    def test_an_io_line_for_something_that_is_no_terminal_is_unreadable(self):
        for terminal in ("!I1", "Hi", "Lo", "X", "hi"):
            with self.subTest(terminal=terminal):
                self.assertEqual(codes(HEADER + f"IO {terminal} NAME\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "IO I1 NAME\nIO Q1 NAME2\nIO B1 TEXT\nB1 AND I1 X\n"), [])  # control: terminals and a block

    def test_a_meaningless_io_line_does_not_count_as_a_given_terminal(self):
        self.assertEqual(codes(HEADER + "IO !I1 A\nIO I1 B\n"), ["LG005@4"])


class CliOutputEncoding(unittest.TestCase):
    def test_a_non_ascii_name_in_a_finding_does_not_crash_a_legacy_console(self):
        # A fullwidth digit is not ASCII, so the connection is unreadable and the message quotes it; cp1252 cannot encode it.
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "wide.logospec"
            path.write_text(HEADER + "B1 AND I\uff11\nQ1 = B1\n", encoding="utf-8")
            env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
            r = subprocess.run([sys.executable, str(VALIDATE), str(path)], capture_output=True, env=env)
        self.assertEqual(r.returncode, 1, r.stderr[-300:])
        self.assertNotIn(b"Traceback", r.stderr)
        self.assertIn(b"LG005", r.stdout)
        self.assertIn(b"I\\uff11", r.stdout)  # escaped, not dropped


class StartupFlagWrite(unittest.TestCase):
    BODY = "B1 AND I1 X\n{target} = B1\nB2 AND M8 X\nQ1 = B2\n"

    def test_a_line_that_writes_m8_is_a_warning_on_every_generation(self):
        # [M] section 4.1, p. 139 and functions.md: the device sets M8 in the first cycle, then it is "usable like any flag", so a
        # warning, not an error.
        for gen, base in (("0BA6", "230RC"), ("0BA7", "230RCE"), ("0BA8", "230RCE")):
            for target in ("M8", "m8", "M08"):
                with self.subTest(gen=gen, target=target):
                    found = check_logo(f"LOGO {gen}\nBASE {base}\n" + self.BODY.format(target=target))
                    self.assertEqual([(f.severity, f.code, f.line) for f in found], [("warning", "LG002", 4)])
                    self.assertIn("first cycle", found[0].message)

    def test_other_flags_and_a_plain_read_of_m8_are_clean(self):
        for target in ("M9", "M25", "M7"):  # M25 to M27 are written by the program, so they are ordinary flags here
            with self.subTest(target=target):
                self.assertEqual(codes(HEADER + self.BODY.format(target=target).replace("B2 AND M8 X", f"B2 AND {target} X")), [])
        self.assertEqual(codes(HEADER + "B1 AND M8 X\nQ1 = B1\n"), [])  # control: reading the start-up flag needs no writer

    def test_a_second_writer_of_m8_is_both_a_double_write_and_the_startup_warning(self):
        text = HEADER + "B1 AND I1 X\nM8 = B1\nM8 = B1\n"
        self.assertEqual(kinds(text), [("warning", "LG002", 5), ("error", "LG002", 6), ("warning", "LG002", 6)])


if __name__ == "__main__":
    unittest.main()
