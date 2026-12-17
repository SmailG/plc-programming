"""LOGO! circuit spec checker (.logospec): each rule has input it must catch and a valid control.

Memory limits are tested at their boundary (the last spec that fits, then one block more), which also
pins the per-function costs; the cost table itself is checked against the manual's worked example.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import plc_validate  # noqa: E402
from plccheck.logo import check_logo as _check_logo, logo_summary  # noqa: E402
from plccheck.logo_data import FUNCTIONS  # noqa: E402

HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"
EXAMPLE = HERE.parent / "skills" / "siemens-logo" / "assets" / "two-speed-motor.logospec"


def check_logo(text: str) -> list:
    """The findings without LG008 (a block nothing reads): these specs are one-line fixtures for the other rules, and LG008 has its
    own exact tests in test_logo_review.py."""
    return [f for f in _check_logo(text) if f.code != "LG008"]


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


def only(text: str) -> set[str]:
    return {f.code for f in check_logo(text)}


def blocks(function: str, count: int, tail: str = "X ; ret=off") -> str:
    return "".join(f"B{n} {function} {tail}\n" for n in range(1, count + 1))


class ValidSpecs(unittest.TestCase):
    def test_the_shipped_example_and_template_are_clean(self):
        for path in (EXAMPLE, EXAMPLE.with_name("circuit-spec-template.logospec")):
            with self.subTest(path.name):
                self.assertEqual([f.code for f in _check_logo(path.read_text(encoding="utf-8"))], [])  # unfiltered: LG008 counts here

    def test_a_block_may_name_a_block_defined_later(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 B2\nB2 NOT I2\nQ1 = B1\n"), [])

    def test_comment_only_and_blank_lines_are_ignored(self):
        self.assertEqual(codes("# only a comment\n\n" + HEADER + "   # indented comment\n"), [])


class Lg001Resources(unittest.TestCase):
    def test_block_limit_per_generation(self):
        for gen, base, limit in (("0BA6", "230RC", 200), ("0BA7", "230RCE", 400), ("0BA8", "230RCE", 400)):
            with self.subTest(gen=gen):
                head = f"LOGO {gen}\nBASE {base}\n"
                self.assertEqual(codes(head + blocks("AND", limit)), [])
                self.assertEqual(codes(head + blocks("AND", limit + 1)), [f"LG001@{limit + 1 + 2}"])

    def test_program_memory_limit_per_generation(self):
        # An analog ramp costs 36 bytes on 0BA6 and 40 on 0BA7 and 0BA8, so each limit is hit before the block limit.
        for gen, base, fits in (("0BA6", "230RC", 105), ("0BA7", "230RCE", 210), ("0BA8", "230RCE", 212)):
            with self.subTest(gen=gen):
                head = f"LOGO {gen}\nBASE {base}\n"
                self.assertEqual(codes(head + blocks("AI_RAMP", fits)), [])
                found = check_logo(head + blocks("AI_RAMP", fits + 1))
                self.assertEqual([(f.code, f.line) for f in found], [("LG001", fits + 3)])
                self.assertIn("program memory", found[0].message)

    def test_0ba7_takes_the_manuals_8400_bytes_not_the_helps_8000(self):
        # 201 analog ramps are 8040 bytes: over the help's 8000, under the manual's 8400, so the manual's figure lets them pass.
        head = "LOGO 0BA7\nBASE 230RCE\n"
        self.assertEqual(codes(head + blocks("AI_RAMP", 201)), [])
        self.assertIn("over the 8400 of LOGO! 0BA7", check_logo(head + blocks("AI_RAMP", 211))[0].message)

    def test_retentive_memory_counts_only_retentive_blocks(self):
        # Edge-triggered wiping relay: 4 bytes of REM when retentive. 62 fit in 250, 63 do not.
        retentive = blocks("EDGE_WIPING_RELAY", 63, "X X ; ret=on")
        self.assertEqual(codes(HEADER + blocks("EDGE_WIPING_RELAY", 62, "X X ; ret=on")), [])
        self.assertEqual(codes(HEADER + retentive), ["LG001@66"])
        self.assertEqual(codes(HEADER + retentive.replace("ret=on", "ret=off")), [])

    def test_retentive_limit_is_exactly_250_bytes(self):
        base = blocks("EDGE_WIPING_RELAY", 62, "X X ; ret=on")  # 248 bytes
        latches = "".join(f"B{n} LATCHING_RELAY X X ; ret=on\n" for n in range(63, 66))  # 1 byte each
        self.assertEqual(codes(HEADER + base + "".join(latches.splitlines(True)[:2])), [])
        self.assertEqual(codes(HEADER + base + latches), ["LG001@68"])

    def test_hours_counter_is_retentive_without_a_flag(self):
        # 9 REM bytes each: 27 fit, 28 do not, whether or not ret is written (manual 04/2011 section 4.3.4).
        self.assertEqual(codes(HEADER + blocks("HOURS_COUNTER", 27, "X X X")), [])
        self.assertEqual(codes(HEADER + blocks("HOURS_COUNTER", 28, "X X X")), ["LG001@31"])

    def test_each_limit_is_reported_once_at_the_block_that_crosses_it(self):
        found = check_logo("LOGO 0BA6\nBASE 230RC\n" + blocks("AI_RAMP", 110))
        self.assertEqual([(f.code, f.line) for f in found], [("LG001", 108)])

    def test_a_udf_leaves_its_size_out_and_says_so(self):
        found = check_logo("LOGO 0BA7\nBASE 230RCE\nB1 UDF X\n")
        self.assertEqual([(f.severity, f.code) for f in found], [("warning", "LG001")])

    def test_memory_table_reproduces_the_manuals_worked_example(self):
        # B1 OR, B2 AND, B3 yearly timer, B4 on-delay (retentive), B5 stairway switch, B6 AND:
        # manual 04/2011 section 3.9 gives 68 bytes on 0BA6 and 76 on 0BA7; system manual 06/2023 section 3.10 gives 76 on 0BA8.
        sample = ("OR", "AND", "YEARLY_TIMER", "ON_DELAY", "STAIRWAY_SWITCH", "AND")
        for gen, want in (("0BA6", 68), ("0BA7", 76), ("0BA8", 76)):
            self.assertEqual(sum(FUNCTIONS[f][gen][0] for f in sample), want, gen)
        self.assertEqual(FUNCTIONS["ON_DELAY"]["0BA6"][1] + FUNCTIONS["STAIRWAY_SWITCH"]["0BA6"][1], 6)


class Lg002DoubleWriter(unittest.TestCase):
    def test_an_output_or_flag_written_twice(self):
        for target in ("Q1", "M3", "AM1", "AQ1"):
            with self.subTest(target=target):
                text = "LOGO 0BA6\nBASE 12/24RC\nMODULE AM2 AQ\nB1 AND I1 X\nB2 AND I2 X\n"
                self.assertEqual(codes(text + f"{target} = B1\n{target} = B2\n"), ["LG002@7"])

    def test_two_outputs_may_share_a_source_and_two_blocks_may_share_an_input(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 I2\nB2 AND I1 I2\nQ1 = B1\nQ2 = B1\nQ3 = B2\n"), [])


class Lg003Connections(unittest.TestCase):
    def test_reference_to_an_undefined_block(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 B9\n"), ["LG003@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 !B9\n"), ["LG003@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nQ1 = B2\n"), ["LG003@5"])

    def test_terminals_beyond_the_configured_hardware(self):
        # 230RC (I1-I8, Q1-Q4) plus DM8 230R (I9-I12, Q5-Q8): the last terminal exists, the next does not.
        for ok, bad in (("I12", "I13"), ("Q8", "Q9")):
            with self.subTest(bad=bad):
                self.assertEqual(codes(HEADER + f"B1 AND {ok} X\nB2 AND {bad} X\n"), ["LG003@5"])
        self.assertEqual(codes(HEADER + "B1 AND X X\nQ9 = B1\n"), ["LG003@5"])
        self.assertEqual(codes(HEADER + "IO I12 OK\nIO I13 TOO_FAR\n"), ["LG003@5"])

    def test_zero_is_not_a_terminal(self):
        self.assertEqual(codes(HEADER + "B1 AND I0 X\n"), ["LG003@4"])

    def test_analog_inputs_come_from_the_base_or_an_analog_module(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nB1 AI_AMPLIFIER AI1\n"), ["LG003@3"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nMODULE AM2\nB1 AI_AMPLIFIER AI1\nB2 AI_AMPLIFIER AI3\n"), ["LG003@5"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nB1 AI_AMPLIFIER AI4\nB2 AI_AMPLIFIER AI5\n"), ["LG003@4"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nMODULE AM2\nB1 AI_AMPLIFIER AI6\n"), [])

    def test_analog_outputs_need_an_analog_output_module(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nB1 AI_AMPLIFIER AI1\nAQ1 = B1\n"), ["LG003@4"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nMODULE AM2 AQ\nB1 AI_AMPLIFIER AI1\nAQ2 = B1\n"), [])

    def test_flag_and_network_counts_follow_the_generation(self):
        cases = (("M27", "M28", "0BA6", "230RC"), ("M27", "M28", "0BA7", "230RCE"), ("AM6", "AM7", "0BA6", "230RC"),
                 ("AM16", "AM17", "0BA7", "230RCE"), ("M64", "M65", "0BA8", "230RCE"), ("AM64", "AM65", "0BA8", "230RCE"),
                 ("NI64", "NI65", "0BA7", "230RCE"), ("NAI32", "NAI33", "0BA8", "230RCE"), ("C4", "C5", "0BA6", "230RC"))
        for ok, bad, gen, base in cases:
            with self.subTest(bad=bad, gen=gen):
                head = f"LOGO {gen}\nBASE {base}\n"
                flag = ok[0] in "MA"  # a flag that is read needs a writer (LG003), and is checked at its writer as well
                self.assertEqual(codes(head + f"B1 AND {ok} X\n" + (f"B2 AND I1 X\n{ok} = B2\n" if flag else "")), [])
                self.assertEqual(codes(head + f"B1 AND {bad} X\n" + (f"B2 AND I1 X\n{bad} = B2\n" if flag else "")),
                                 ["LG003@3", "LG003@5"] if flag else ["LG003@3"])
                self.assertEqual(codes(head + f"B1 AND {bad} X\n"), ["LG003@3"])  # out of range and unwritten: reported once
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nB1 AND NI1 X\n"), ["LG003@3"])  # network I/O is 0BA7 and later

    def test_output_count_is_capped_by_the_generation_not_only_by_the_modules(self):
        modules = "MODULE DM16 230R\nMODULE DM16 230R\n"  # 4 + 8 + 8 = 20 relay outputs
        self.assertEqual(codes("LOGO 0BA8\nBASE 230RCE\n" + modules + "B1 AND I1 X\nQ20 = B1\n"), [])
        # Two DM16 230R on a 0BA7 declare 20 outputs where it addresses 16: reported at the second module, and Q17 is still not there.
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\n" + modules + "B1 AND I1 X\nQ16 = B1\nQ17 = B1\n"), ["LG003@4", "LG003@7"])

    def test_connectors_this_checker_does_not_range_check(self):
        self.assertEqual(codes(HEADER + "B1 AND S1 F4\nB2 AND Hi Lo\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND Z7 X\n"), ["LG003@4"])

    def test_base_and_module_must_belong_together(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nMODULE DM8 24R\n"), ["LG003@3"])  # low-voltage module on a 230 V base
        self.assertEqual(codes("LOGO 0BA6\nBASE 24RC\nMODULE DM8 230R\n"), ["LG003@3"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 24RC\nMODULE DM8 24R\nMODULE AM2\n"), [])
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RCE\n"), ["LG003@2"])  # an Ethernet base is 0BA7 and later
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RC\n"), ["LG003@2"])
        self.assertEqual(codes("LOGO 0BA8\nBASE 24CE\n"), [])


class CostTable(unittest.TestCase):
    def test_the_0ba7_costs_are_the_device_manuals_where_the_help_table_differs(self):
        """LOGO! manual 04/2011 section 3.9, pp. 132-133 (0BA7). The help's combined 0BA7/0BA8 table (06/2023 p. 447) is larger for these."""
        manual_0ba7 = {
            "WEEKLY_TIMER": (22, 0), "ASTRO_CLOCK": (20, 0), "STOPWATCH": (28, 17), "HOURS_COUNTER": (36, 9),
            "THRESHOLD_TRIGGER": (16, 0), "PWM": (30, 0), "AI_FILTER": (16, 0), "MAX_MIN": (20, 6), "AVERAGE": (32, 16),
            "AND": (12, 0), "AI_RAMP": (40, 0),  # controls: a function the two sources agree on
        }
        for name, cost in manual_0ba7.items():
            with self.subTest(name):
                self.assertEqual(FUNCTIONS[name]["0BA7"], cost)

    def test_the_analog_watchdog_keeps_the_helps_3_rem_bytes_on_every_generation(self):
        # The manuals' memory tables list none; the function offers retentivity (M 4.4.21, p. 223), the help's tables give 3.
        self.assertEqual([FUNCTIONS["AI_WATCHDOG"][g] for g in ("0BA6", "0BA7", "0BA8")], [(20, 3), (24, 3), (24, 3)])


class Lg004Functions(unittest.TestCase):
    def test_function_missing_on_the_generation(self):
        for function, absent, present in (("UDF", "0BA6", "0BA7"), ("ASTRO_CLOCK", "0BA6", "0BA7"), ("AVERAGE", "0BA6", "0BA8"),
                                          ("FLOAT_TO_INT", "0BA7", "0BA8")):
            base = {"0BA6": "230RC", "0BA7": "230RCE", "0BA8": "230RCE"}
            with self.subTest(function=function):
                self.assertEqual(only(f"LOGO {absent}\nBASE {base[absent]}\nB1 {function} X\n"), {"LG004"})
                errors = [f for f in check_logo(f"LOGO {present}\nBASE {base[present]}\nB1 {function} X\n") if f.severity == "error"]
                self.assertEqual(errors, [])

    def test_0ba6_has_pwm_and_math_which_older_series_lack(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 12/24RC\nB1 PWM X AI1\nB2 MATH X\n"), [])

    def test_unknown_function_name(self):
        self.assertEqual(codes(HEADER + "B1 FLIPFLOP I1 I2\n"), ["LG004@4"])

    def test_function_names_are_case_insensitive(self):
        self.assertEqual(codes(HEADER + "B1 and I1 I2\nb2 Latching_Relay B1 X\n"), [])


class Lg005Syntax(unittest.TestCase):
    def test_header_problems(self):
        self.assertEqual(codes("BASE 230RC\n"), ["LG005@None"])
        self.assertEqual(codes("LOGO 0BA6\n"), ["LG005@None"])
        self.assertEqual(codes("LOGO 0BA6\nLOGO 0BA7\nBASE 230RC\n"), ["LG005@2"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nBASE 24RC\n"), ["LG005@3"])

    def test_generations_outside_the_sources_are_refused(self):
        for gen in ("0BA5", "LOGO9", "9"):
            with self.subTest(gen=gen):
                self.assertEqual(codes(f"LOGO {gen}\nBASE 230RC\nB1 AND I1 X\n"), ["LG005@1"])

    def test_unknown_base_and_module(self):
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nB1 AND I1 X\n"), ["LG005@2"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 230RC\nMODULE DM99\n"), ["LG005@3"])
        self.assertEqual(codes("LOGO 0BA6\nBASE LOGO! 230RC\nMODULE LOGO! DM8-230R\n"), [])

    def test_unreadable_lines_and_fields(self):
        self.assertEqual(codes(HEADER + "this is not a line\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; ret=maybe\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 5x\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "IO\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nB1 OR I1 X\n"), ["LG005@5"])

    def test_an_input_cannot_be_written(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nI2 = B1\n"), ["LG005@5"])


class Findings(unittest.TestCase):
    def test_findings_are_in_line_order_with_the_file_line(self):
        found = check_logo(HEADER + "B1 AND I1 B9\nB2 FLIPFLOP I1 X\nB3 AND I13 X\n")
        self.assertEqual([(f.line, f.code) for f in found], [(4, "LG003"), (5, "LG004"), (6, "LG003")])
        self.assertTrue(all(f.severity == "error" for f in found))


class Registration(unittest.TestCase):
    SCRIPT = HERE.parent / "scripts" / "plc_validate.py"
    BAD = HEADER + "B1 AND I1 B9\n"

    def hook(self, path: Path) -> subprocess.CompletedProcess:
        event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}}
        return subprocess.run([sys.executable, str(self.SCRIPT), "--hook"], input=json.dumps(event), capture_output=True, text=True)

    def test_only_the_logospec_suffix_selects_the_checker(self):
        for name, fmt in (("a.logospec", "logo"), ("a.LOGOSPEC", "logo"), ("a.txt", None), ("a.logo.txt", None), ("a.csv", "csv"),
                          ("a.logo", None)):
            with self.subTest(name=name):
                self.assertEqual(plc_validate.detect(Path(name)), fmt)

    def test_hook_blocks_a_bad_spec_and_ignores_the_same_text_in_a_text_file(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "lift.logospec"
            bad.write_text(self.BAD, encoding="utf-8")
            r = self.hook(bad)
            self.assertEqual(r.returncode, 2)
            self.assertIn("LG003", r.stderr)
            other = Path(d) / "notes.txt"  # `.logo.txt` is also a .txt: test_only_the_logospec_suffix_selects_the_checker
            other.write_text(self.BAD, encoding="utf-8")
            r = self.hook(other)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            good = Path(d) / "ok.logospec"
            good.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(self.hook(good).returncode, 0)

    def test_cli_reports_the_findings_and_the_format_is_selectable(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "lift.logospec"
            bad.write_text(self.BAD, encoding="utf-8")
            r = subprocess.run([sys.executable, str(self.SCRIPT), "--json", str(bad)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            data = json.loads(r.stdout)
            self.assertEqual(data["files"][0]["format"], "logo")
            self.assertEqual([f["code"] for f in data["files"][0]["findings"]], ["LG003", "LG008"])  # B1 reads an undefined block and nothing reads B1
            plain = Path(d) / "lift.dat"
            plain.write_text(self.BAD, encoding="utf-8")
            r = subprocess.run([sys.executable, str(self.SCRIPT), "--format", "logo", str(plain)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)

    def test_the_totals_line_comes_from_the_text_that_was_checked(self):
        """The file is read once: a file that vanishes (or changes) after its check cannot crash or contradict the totals line."""
        real = plc_validate.check_logo
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "ok.logospec"
            spec.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")

            def check_then_delete(text):
                found = real(text)
                spec.unlink()  # between the check and the report
                return found

            out = io.StringIO()
            with mock.patch.object(plc_validate, "check_logo", check_then_delete), contextlib.redirect_stdout(out):
                code = plc_validate.main([str(spec)])
        self.assertEqual(code, 0)
        self.assertIn(f"{spec}: {logo_summary(EXAMPLE.read_text(encoding='utf-8'))}", out.getvalue())
        self.assertIn("1 file(s) checked: 0 error(s), 0 warning(s)", out.getvalue())

    def test_a_json_run_has_no_totals_line(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "ok.logospec"
            spec.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                plc_validate.main(["--json", str(spec)])
            self.assertNotIn("totals", out.getvalue())


if __name__ == "__main__":
    unittest.main()
