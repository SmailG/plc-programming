"""LOGO! circuit spec checker: the checks added in the review of PR 13 (glued `;`, M8, module totals, IO lines, totals line, parameters,
unread blocks). Each has input it must catch and a valid control; the rest of the rules are in test_logo.py, test_logo_checks.py and
test_logo_flags.py."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

from linear_support import LinearTime  # noqa: E402
from plccheck.logo import check_logo as raw_check_logo, logo_summary  # noqa: E402
from plccheck.logo_data import PARAM_KEYS, TIME_KEYS  # noqa: E402

VALIDATE = HERE.parent / "scripts" / "plc_validate.py"
HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"


def check_logo(text: str) -> list:
    """The findings without LG008 (a block nothing reads): most fixtures here are one line for another rule; UnreadBlocks uses raw_check_logo."""
    return [f for f in raw_check_logo(text) if f.code != "LG008"]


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


class ModuleTotals(unittest.TestCase):
    """A base and its modules cannot give more connectors than the generation addresses (24 I, 8 AI, 16 Q, 2 AQ on 0BA6)."""

    def test_modules_over_the_generation_maximum_are_reported_once_per_kind_at_the_module_that_crosses(self):
        text = "LOGO 0BA6\nBASE 12/24RC\n" + "MODULE DM16 24\n" * 5 + "MODULE AM2 AQ\n" * 3 + "MODULE AM2\n" * 5
        found = [(f.code, f.line, f.message) for f in check_logo(text)]
        self.assertEqual([(c, n) for c, n, _ in found], [("LG003", 4), ("LG003", 5), ("LG003", 9), ("LG003", 15)])
        self.assertIn("digital outputs", found[0][2])  # 4 + 8 + 8 = 20 over 16, at the second DM16
        self.assertIn("digital inputs", found[1][2])  # 8 + 8 + 8 + 8 = 32 over 24, at the third
        self.assertIn("analog outputs", found[2][2])  # 4 over 2, at the second AM2 AQ
        self.assertIn("analog inputs", found[3][2])  # 10 over 8, at the fifth AM2

    def test_outputs_over_the_maximum_are_only_a_warning_because_inputs_up_to_i24_need_them(self):
        # Modules have as many outputs as inputs: base 8 I / 4 Q plus two DM16 is 24 I and 20 Q. I24 is in the generation table.
        found = kinds("LOGO 0BA6\nBASE 230RC\nMODULE DM16 230R\nMODULE DM16 230R\nB1 AND I24 X\nQ1 = B1\n")
        self.assertEqual(found, [("warning", "LG003", 4)])
        self.assertEqual([k[0] for k in kinds("LOGO 0BA6\nBASE 12/24RC\n" + "MODULE DM16 24\n" * 3)], ["warning", "error"])  # Q, then I

    def test_the_last_module_that_fits_is_clean(self):
        # 12/24RC (8 I, 4 Q) + DM16 + DM8: 20 I, 16 Q. One AM2 AQ: 2 AQ. Four AM2: 8 AI from the modules alone.
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nMODULE DM16 24\nMODULE DM8 24\nMODULE AM2 AQ\n"), [])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\n" + "MODULE DM8 24\n" * 3), [])  # 4 + 12 = 16 Q
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\n" + "MODULE DM8 24\n" * 4), ["LG003@6"])  # 20 Q
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\n" + "MODULE AM2\n" * 4), [])

    def test_the_onboard_analog_inputs_are_optional_so_they_do_not_make_modules_impossible(self):
        # generations-and-hardware.md: "configure two or four, and modules added later continue the numbering after them".
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\n" + "MODULE AM2\n" * 4), [])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\n" + "MODULE AM2\n" * 5), ["LG003@7"])

    def test_the_limits_are_the_generations(self):
        # 0BA8 has 20 Q and 8 AQ: two DM16 fit, a third does not; four AM2 AQ fit.
        base = "LOGO 0BA8\nBASE 24RCE\n"
        self.assertEqual(codes(base + "MODULE DM16 24\n" * 2 + "MODULE AM2 AQ\n" * 4), [])
        self.assertEqual(codes(base + "MODULE DM16 24\n" * 3), ["LG003@5", "LG003@5"])  # 28 Q and 32 I at once
        self.assertEqual(codes(base + "MODULE AM2 AQ\n" * 5), ["LG003@7"])

    def test_an_unknown_base_gives_no_totals_and_an_unknown_module_adds_none(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\n" + "MODULE DM16 24\n" * 5), ["LG005@2"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nMODULE DM16 24\nMODULE DM99\n"), ["LG005@4"])

    def test_the_connectors_past_the_maximum_stay_unavailable(self):
        text = "LOGO 0BA6\nBASE 12/24RC\n" + "MODULE DM16 24\n" * 3 + "B1 AND I25 X\nQ1 = B1\nQ17 = B1\n"
        self.assertEqual(codes(text), ["LG003@4", "LG003@5", "LG003@6", "LG003@8"])  # I25 and Q17 are still not on the hardware
        self.assertEqual(codes(text.replace("I25", "I24").replace("Q17", "Q16")), ["LG003@4", "LG003@5"])  # control: the limit itself is


class TotalsLine(unittest.TestCase):
    SPEC = HEADER + "B1 AND I1 X\nB2 OFF_DELAY B1 X ; T=1s ; ret=on\nQ1 = B2\n"  # 12 + 12 bytes, 3 REM bytes (ret=on)

    def test_the_summary_is_the_numbers_the_limit_rule_computes(self):
        self.assertEqual(logo_summary(self.SPEC),
                         "LOGO! 0BA6 totals: blocks 2/200, program memory 24/3800 bytes, REM 3/250 bytes "
                         "(estimate; compare Tools -> Determine LOGO!)")
        self.assertIn("REM 0/250", logo_summary(self.SPEC.replace("ret=on", "ret=off")))  # control: ret=off costs no REM
        self.assertIn("blocks 0/200", logo_summary(HEADER))  # an empty program still has a line

    def test_the_limits_follow_the_generation(self):
        self.assertIn("LOGO! 0BA8 totals: blocks 2/400, program memory 28/8500 bytes", logo_summary(self.SPEC.replace("0BA6", "0BA8").replace("230RC", "230RCE")))

    def test_a_udf_is_named_as_left_out_and_no_generation_gives_no_line(self):
        line = logo_summary("LOGO 0BA7\nBASE 230RCE\nB1 UDF I1 X\nB2 AND I1 X\n")
        self.assertIn("program memory 12/8400", line)
        self.assertIn("1 UDF block not counted", line)
        self.assertIsNone(logo_summary("BASE 230RC\nB1 AND I1 X\n"))  # no LOGO line: no limit to compare with

    def test_the_cli_prints_it_for_a_clean_file_and_for_one_with_findings(self):
        with tempfile.TemporaryDirectory() as d:
            clean = Path(d) / "clean.logospec"
            clean.write_text(self.SPEC, encoding="utf-8")
            bad = Path(d) / "bad.logospec"
            bad.write_text(self.SPEC + "B3 AND B9 X\n", encoding="utf-8")
            text = Path(d) / "notes.st"
            text.write_text("LOGO 0BA6\nPROGRAM P\nEND_PROGRAM\n", encoding="utf-8")
            r = subprocess.run([sys.executable, str(VALIDATE), str(clean), str(bad), str(text)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stderr[-300:])
        lines = r.stdout.splitlines()
        self.assertEqual([ln.split(": ", 1)[0].rsplit("/", 1)[-1] for ln in lines if "totals:" in ln], ["clean.logospec", "bad.logospec"])
        self.assertEqual(sum("totals:" in ln for ln in lines), 2)  # none for the .st file
        self.assertTrue(any("bad.logospec:7: error LG003" in ln for ln in lines))
        self.assertIn("checked", lines[-1])  # the closing summary line is still last

    def test_the_hook_output_and_exit_code_are_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "clean.logospec"
            path.write_text(self.SPEC, encoding="utf-8")
            event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}}
            r = subprocess.run([sys.executable, str(VALIDATE), "--hook"], input=json.dumps(event), capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_json_output_is_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "clean.logospec"
            path.write_text(self.SPEC, encoding="utf-8")
            r = subprocess.run([sys.executable, str(VALIDATE), "--json", str(path)], capture_output=True, text=True)
        self.assertEqual(sorted(json.loads(r.stdout)), ["checked", "errors", "files", "warnings"])


class Parameters(unittest.TestCase):
    """LG007: the `;` fields of a block. Unknown key: warning. Repeated key, missing or unreadable time: error."""

    def test_an_unknown_key_is_a_warning_and_the_known_ones_are_clean(self):
        self.assertEqual(kinds(HEADER + "B1 ON_DELAY I1 ; T=5s ; rem=on\nQ1 = B1\n"), [("warning", "LG007", 4)])
        self.assertEqual(kinds(HEADER + "B1 UPDOWN_COUNTER I1 I2 ; rem=on\nQ1 = B1\n"), [("warning", "LG007", 4)])  # 11_rem_typo
        found = check_logo(HEADER + "B1 ON_DELAY I1 ; T=5s ; rem=on\nQ1 = B1\n")
        self.assertIn("rem", found[0].message)
        for fields in ("T=1s ; ret=on", "T=1s ; RET=ON", "t=5s", "T = 5s ; ret = off"):  # control: any case, glued or spaced
            with self.subTest(fields=fields):
                self.assertEqual(codes(HEADER + f"B1 ON_DELAY I1 ; {fields}\nQ1 = B1\n"), [])

    def test_every_documented_key_of_every_function_with_a_list_is_accepted(self):
        for function, keys in PARAM_KEYS.items():
            fields = " ; ".join(f"{key}={'5s' if key in TIME_KEYS else '1'}" for key in keys)
            with self.subTest(function=function):
                self.assertEqual(codes(f"LOGO 0BA8\nBASE 230RCE\nB1 {function} I1 X ; {fields}\nQ1 = B1\n"), [])
                self.assertEqual(codes(f"LOGO 0BA8\nBASE 230RCE\nB1 {function} I1 X ; {fields} ; zzz=1\nQ1 = B1\n"), ["LG007@3"])

    def test_a_function_whose_parameters_are_not_named_takes_the_documented_global_names(self):
        self.assertEqual(codes(HEADER + "B1 PULSE_RELAY I1 I2 ; On=3 ; gain=1\nQ1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 PULSE_RELAY I1 I2 ; foo=3\nQ1 = B1\n"), ["LG007@4"])

    def test_an_unknown_function_gets_its_own_finding_and_no_parameter_noise(self):
        self.assertEqual(codes(HEADER + "B1 FLIPFLOP I1 ; foo=1 ; foo=2\nQ1 = B1\n"), ["LG004@4"])
        self.assertEqual(codes(HEADER + "B1 \x1b[2J\x1b]0;pwned\x07 I1\nQ1 = B1\n"), ["LG004@4"])  # 51_ansi: one finding, not three

    def test_a_function_with_no_parameters_takes_only_ret(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; T=5s\nQ1 = B1\n"), ["LG007@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; ret=off\nQ1 = B1\n"), [])

    def test_a_timer_takes_its_own_time_names(self):
        self.assertEqual(codes(HEADER + "B1 ASYNC_PULSE I1 X ; T=5s\nQ1 = B1\n"), ["LG007@4"])  # TH and TL, not T
        self.assertEqual(codes(HEADER + "B1 ASYNC_PULSE I1 X ; TH=1s ; TL=2s\nQ1 = B1\n"), [])

    def test_a_bare_word_is_not_a_key_and_a_bare_ret_stays_a_syntax_error(self):
        self.assertEqual(kinds(HEADER + "B1 AND I1 X ; foo\nQ1 = B1\n"), [("warning", "LG007", 4)])
        self.assertEqual(kinds(HEADER + "B1 UPDOWN_COUNTER I1 I2 ; On\nQ1 = B1\n"), [("warning", "LG007", 4)])  # a known key with no value
        self.assertEqual(kinds(HEADER + "B1 AND I1 X ; ret\nQ1 = B1\n"), [("error", "LG005", 4)])  # not reported twice

    def test_a_key_given_twice_on_one_block_is_an_error(self):
        for fields in ("ret=on ret=off", "ret=on ; ret=off", "ret=on ; ret=on", "RET=on ; ret=off"):
            with self.subTest(fields=fields):
                self.assertEqual(kinds(HEADER + f"B1 UPDOWN_COUNTER I1 I2 ; {fields}\nQ1 = B1\n"), [("error", "LG007", 4)])
        self.assertEqual(kinds(HEADER + "B1 ON_DELAY I1 ; T=1s ; T=2s\nQ1 = B1\n"), [("error", "LG007", 4)])
        self.assertEqual(kinds(HEADER + "B1 ON_DELAY I1 ; T=1s ; T=banana\nQ1 = B1\n"), [("error", "LG007", 4)])  # the repeat is not read again
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T=1s ; ret=on\nB2 ON_DELAY I1 ; T=1s ; ret=off\nQ1 = B1\nQ2 = B2\n"), [])  # control

    def test_a_timer_needs_a_readable_time(self):
        for function, key in (("ON_DELAY", "T"), ("OFF_DELAY", "T"), ("RET_ON_DELAY", "T"), ("WIPING_RELAY", "T"),
                              ("STAIRWAY_SWITCH", "T"), ("MULTI_SWITCH", "T")):
            with self.subTest(function=function):
                self.assertEqual(codes(HEADER + f"B1 {function} I1 X ; ret=off\nQ1 = B1\n"), ["LG007@4"])  # 01_no_timers
                self.assertEqual(codes(HEADER + f"B1 {function} I1 X ; {key}=banana\nQ1 = B1\n"), ["LG007@4"])  # 03_T_banana
                self.assertEqual(codes(HEADER + f"B1 {function} I1 X ; {key}=5.00s\nQ1 = B1\n"), [])  # control
        found = check_logo(HEADER + "B1 ON_DELAY I1 ; ret=off\nQ1 = B1\n")
        self.assertIn("B1", found[0].message)
        self.assertIn("T", found[0].message)

    def test_the_on_off_delay_needs_both_of_its_times(self):
        self.assertEqual(codes(HEADER + "B1 ONOFF_DELAY I1 ; ret=off\nQ1 = B1\n"), ["LG007@4", "LG007@4"])  # TH and TL
        self.assertEqual(codes(HEADER + "B1 ONOFF_DELAY I1 ; TH=1s\nQ1 = B1\n"), ["LG007@4"])
        self.assertEqual(codes(HEADER + "B1 ONOFF_DELAY I1 ; TH=1s ; TL=2s\nQ1 = B1\n"), [])

    def test_a_time_is_a_number_and_a_unit_or_another_blocks_value(self):
        for value in ("5s", "0.50s", "5.00s", "3m", "2h", "05:30m", "5S", "99.99s"):
            with self.subTest(value=value):
                self.assertEqual(codes(HEADER + f"B1 ON_DELAY I1 ; T={value}\nQ1 = B1\n"), [])
        for value in ("banana", "", "5", "s", "5x", "-5s", "5.s", "1e3s", "\u0665s", "5s5s", "10ms"):  # 10ms: see test_logo_time.py
            with self.subTest(value=value):
                self.assertEqual(codes(HEADER + f"B1 ON_DELAY I1 ; T={value}\nQ1 = B1\n"), ["LG007@4"])
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T\nQ1 = B1\n"), ["LG007@4"])  # no value at all
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T=5 s\nQ1 = B1\n"), ["LG007@4", "LG007@4"])  # the unit is a word of its own
        # functions.md: T "may follow the actual value of another block"
        self.assertEqual(codes(HEADER + "B2 UPDOWN_COUNTER I1 I2\nB1 ON_DELAY I1 ; T=B2\nQ1 = B1\nQ2 = B2\n"), [])
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T=B9\nQ1 = B1\n"), ["LG003@4"])

    def test_the_times_of_a_timer_that_does_not_need_them_are_read_when_given(self):
        self.assertEqual(codes(HEADER + "B1 ASYNC_PULSE I1 X\nQ1 = B1\n"), [])  # TH and TL are not required here
        self.assertEqual(codes(HEADER + "B1 ASYNC_PULSE I1 X ; TH=banana ; TL=2s\nQ1 = B1\n"), ["LG007@4"])



def unread(text: str) -> list[tuple[str, int | None]]:
    return [(f.severity, f.line) for f in raw_check_logo(text) if f.code == "LG008"]


class UnreadBlocks(unittest.TestCase):
    """LG008, a warning: a block whose output no block input, `=` line or `key=B<n>` value reads."""

    def test_a_block_nothing_reads_is_a_warning_at_its_line(self):
        found = [f for f in raw_check_logo(HEADER + "B1 AND I1 X\nB2 OR I2 X\nQ1 = B2\n") if f.code == "LG008"]
        self.assertEqual([(f.severity, f.line) for f in found], [("warning", 4)])
        self.assertIn("B1 AND", found[0].message)
        self.assertIn("X1 = B1", found[0].message)

    def test_every_way_of_reading_a_block_counts(self):
        for reader in ("B2 AND B1 X\nQ1 = B2", "B2 AND !B1 X\nQ1 = B2", "Q1 = B1", "M1 = B1", "X1 = B1", "AQ1 = B1",
                       "B2 ON_DELAY I1 ; T=B1\nQ1 = B2", "B2 UPDOWN_COUNTER I1 I2 ; On=B1\nQ1 = B2", "B2 AND b1 X\nQ1 = B2", "B2 AND B01 X\nQ1 = B2"):
            with self.subTest(reader=reader):
                text = "LOGO 0BA6\nBASE 12/24RC\nMODULE AM2 AQ\nB1 AND I1 X\n" + reader + "\n"
                self.assertEqual(unread(text), [])

    def test_things_that_are_not_a_read_do_not_count(self):
        self.assertEqual(unread(HEADER + "IO B1 TEXT\nB1 AND I1 X\n"), [("warning", 5)])  # an IO line names, it does not read
        self.assertEqual(unread(HEADER + "B1 AND I1 X\nB2 AND I1 X\nQ1 = B2\n"), [("warning", 4)])  # another block's output is no read of B1
        self.assertEqual(unread(HEADER + "B1 AND I1 X ; ret=on\nQ1 = I1\n"), [("warning", 4)])  # ret=on is not a block
        self.assertEqual(unread(HEADER + "B1 AND I1 X\nQ1 = B9\n"), [("warning", 4)])  # an undefined B9 is not B1

    def test_the_source_of_a_rejected_output_line_is_still_a_read(self):
        for line in ("I1 = B1", "B2 = B1", "Q1 = !B1"):
            with self.subTest(line=line):
                self.assertEqual(unread(HEADER + f"B1 AND I1 X\n{line}\n"), [])

    def test_a_shift_register_is_read_through_its_bits(self):
        # functions.md: the S bits are "written only by the shift register function"; a program may read them and never the block output.
        self.assertEqual(unread("LOGO 0BA7\nBASE 230RCE\nB1 SHIFT_REGISTER I1 I2 I3\nB2 AND S1.1 X\nQ1 = B2\n"), [])

    def test_a_message_text_may_stay_open_and_no_other_function_may(self):
        self.assertEqual(unread(HEADER + "B1 MESSAGE I1 X\n"), [])
        self.assertEqual(unread(HEADER + "B1 LATCHING_RELAY I1 I2\n"), [("warning", 4)])

    def test_a_block_that_only_feeds_itself_is_read_and_left_to_lg006(self):
        self.assertEqual(unread(HEADER + "B1 AND I1 B1\n"), [])

    def test_the_removed_hold_offs_leave_four_unread_timers_and_the_example_stays_clean(self):
        example = (HERE.parent / "skills" / "siemens-logo" / "assets" / "two-speed-motor.logospec").read_text(encoding="utf-8")
        self.assertEqual(unread(example), [])  # control
        for hold_off in ("!B6", "!B5", "!B11", "!B10"):  # 04_interlock_removed: the four inputs that read the hold-off timers
            example = example.replace(" " + hold_off, "", 1)
        lines = example.splitlines()
        self.assertEqual(unread(example), [("warning", n) for n, line in enumerate(lines, 1) if line.startswith(("B5 ", "B6 ", "B10 ", "B11 "))])
        self.assertEqual(len(unread(example)), 4)



class DataLogIsOutsideTheSpec(unittest.TestCase):
    """A data log is its own element L (one per circuit program, input En, 0BA7 and later: help 04/2026 sections 5.4.1, p. 497, and 5.6.3.1, p. 529;
    LOGO! 8 manual 06/2023 section 3.9.3, p. 116 and the chapter 4 introduction, p. 132), configured in Soft Comfort. The spec has no grammar for it."""

    def test_a_data_log_block_is_refused_with_the_reason_and_gets_no_wire_it_advice(self):
        for name in ("DATA_LOG", "datalog", "Data-Log"):
            with self.subTest(name=name):
                found = raw_check_logo(f"LOGO 0BA7\nBASE 230RCE\nB1 AND I1\nB2 {name} B1\nQ1 = B1\n")
                self.assertEqual([(f.code, f.severity) for f in found], [("LG004", "error")])  # no LG008 on top: its output cannot be wired
                self.assertIn("a data log is not a block of this spec", found[0].message)
        message = raw_check_logo("LOGO 0BA7\nBASE 230RCE\nB1 DATA_LOG X\n")[0].message
        self.assertIn("a data log is not a block of this spec", message)
        self.assertIn("element L", message)
        self.assertIn("configure it there", message)

    def test_an_unknown_function_keeps_its_own_message_and_gets_no_wire_it_advice_either(self):
        found = raw_check_logo("LOGO 0BA7\nBASE 230RCE\nB1 FLIPFLOP X\n")
        self.assertEqual([(f.code, "unknown function FLIPFLOP" in f.message) for f in found], [("LG004", True)])

    def test_a_known_function_nothing_reads_is_still_unread(self):  # control for the exemption above
        self.assertEqual([f.code for f in raw_check_logo("LOGO 0BA7\nBASE 230RCE\nB1 AND I1\n")], ["LG008"])


class BlockNumbers(unittest.TestCase):
    """The spec's B numbers are labels (circuit-spec-format.md, Block numbers): gaps and line order are not findings; the worked example lists them in order."""

    def test_gaps_and_out_of_order_lines_are_not_findings(self):
        self.assertEqual(codes(HEADER + "B30 AND I1 X\nB4 NOT B30\nQ1 = B4\n"), [])

    def test_the_worked_example_lists_its_blocks_in_numeric_order_without_gaps(self):
        example = (HERE.parent / "skills" / "siemens-logo" / "assets" / "two-speed-motor.logospec").read_text(encoding="utf-8")
        numbers = [int(m.group(1)) for m in re.finditer(r"^B(\d+)\s", example, re.M)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertGreater(len(numbers), 10)  # the check saw the block lines


class Logo9IsNotAccepted(unittest.TestCase):
    """`LOGO 9` is refused (LG005) with the reason: the memory table of the LOGO! 9 System Manual 04/2026 (pp. 110-112) is not transcribed."""

    def test_the_header_is_refused_and_the_message_says_why_and_where_to_read_more(self):
        found = raw_check_logo("LOGO 9\nBASE 230RCE\nB1 AND I1 X\nQ1 = B1\n")
        refused = [f for f in found if f.code == "LG005"]
        self.assertEqual(len(refused), 1)
        self.assertIn("LOGO! 9 is not accepted yet", refused[0].message)
        self.assertIn("memory table", refused[0].message)
        self.assertIn("is not transcribed here, so the memory check could not run", refused[0].message)
        self.assertIn("generations-and-hardware.md", refused[0].message)

    def test_another_unknown_generation_gets_the_same_message_listing_the_ones_accepted(self):  # control: the list is still there
        found = [f for f in raw_check_logo("LOGO 0BA5\nBASE 230RCE\nB1 AND I1 X\nQ1 = B1\n") if f.code == "LG005"]
        self.assertIn("0BA6, 0BA7, 0BA8", found[0].message)


class NewChecksAreLinear(LinearTime):
    """The parameter, module-total and unread-block checks are set lookups: no rescan per word, module or block."""

    HEAD = "LOGO 0BA8\nBASE 230RCE\n"

    def test_parameter_words_modules_and_unread_blocks_scale_linearly(self):
        for name, build in (("distinct unknown keys", lambda n: "B1 AND I1 X ; " + " ".join(f"k{i}=1" for i in range(n)) + "\n"),
                            ("one key repeated", lambda n: "B1 ON_DELAY I1 ; " + "T=1s " * n + "\n"),
                            ("modules over the maximum", lambda n: "MODULE DM16 24\n" * n),
                            ("unread blocks", lambda n: "".join(f"B{i} AND I1 X\n" for i in range(1, n + 1))),
                            ("block-valued parameters", lambda n: "".join(f"B{i} ON_DELAY I1 ; T=B{i % n + 1}\n" for i in range(1, n + 1)))):
            with self.subTest(name):
                self.assert_linear(lambda n, build=build: (lambda text=self.HEAD + build(n): raw_check_logo(text)), 2_000, 8_000)
        self.assertEqual(sum(f.code == "LG007" for f in raw_check_logo(self.HEAD + "B1 ON_DELAY I1 ; " + "T=1s " * 50 + "\n")), 49)


if __name__ == "__main__":
    unittest.main()
