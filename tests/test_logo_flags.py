"""LOGO! circuit spec checker, flags nobody writes (LG003): an error without a network, a warning for M and AM on 0BA7 and 0BA8, and the
one flag the device drives itself (M8). Split from test_logo_checks.py, which has the other syntax, recursion and memory-limit cases."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo as _check_logo  # noqa: E402

EXAMPLE = HERE.parent / "skills" / "siemens-logo" / "assets" / "two-speed-motor.logospec"
VALIDATE = HERE.parent / "scripts" / "plc_validate.py"


def check_logo(text: str) -> list:
    """The findings without LG008 (a block nothing reads): these specs are one-line fixtures for the other rules, and LG008 has its
    own exact tests in test_logo_review.py."""
    return [f for f in _check_logo(text) if f.code != "LG008"]


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


class Lg003UnwrittenFlags(unittest.TestCase):
    def test_the_example_without_one_flag_writer_fails(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        self.assertEqual(codes(text), [])  # control
        mutated = text.replace("M1 = B3", "# M1 = B3", 1)
        self.assertNotEqual(mutated, text)
        found = check_logo(mutated)
        self.assertEqual([f.code for f in found], ["LG003"])
        self.assertIn("M1", found[0].message)

    def test_a_flag_nobody_writes_is_an_error_without_a_network(self):
        # 0BA6 has no Ethernet, so only an `=` line can set a flag: reading one that no line writes is constant 0.
        head = "LOGO 0BA6\nBASE 230RC\nB1 AND I1 X\n"
        for token in ("M1", "AM1", "!M1", "M01"):
            with self.subTest(token=token):
                found = check_logo(head + f"B2 AND {token} X\n")
                self.assertEqual([(f.severity, f.code, f.line) for f in found], [("error", "LG003", 4)])
                self.assertEqual(codes(head + f"B2 AND {token} X\n{token.lstrip('!')} = B1\n"), [])  # control: written

    def test_a_flag_a_network_partner_may_write_is_a_warning_on_0ba7_and_0ba8(self):
        # [H] p. 65 lists M and AM as R/W over Modbus (0BA8); an HMI, Modbus or S7 partner can write them, so the checker cannot say
        # constant 0. Network outputs (NQ, NAQ) only a block or `=` line writes: still an error.
        for gen in ("0BA7", "0BA8"):
            head = f"LOGO {gen}\nBASE 230RCE\nB1 AND I1 X\n"
            for token in ("M1", "AM1", "!M1", "M01"):
                with self.subTest(gen=gen, token=token):
                    found = check_logo(head + f"B2 AND {token} X\n")
                    self.assertEqual([(f.severity, f.code, f.line) for f in found], [("warning", "LG003", 4)])
                    self.assertIn("unless an HMI/Modbus/S7 partner writes it", found[0].message)
                    self.assertEqual(codes(head + f"B2 AND {token} X\n{token.lstrip('!')} = B1\n"), [])  # control: written
            for token in ("NQ1", "NAQ1", "!NQ1"):
                with self.subTest(gen=gen, token=token):
                    found = check_logo(head + f"B2 AND {token} X\n")
                    self.assertEqual([(f.severity, f.code, f.line) for f in found], [("error", "LG003", 4)])
                    self.assertNotIn("partner", found[0].message)
                    self.assertEqual(codes(head + f"B2 AND {token} X\n{token.lstrip('!')} = B1\n"), [])  # control: written

    def test_an_unwritten_flag_with_no_logo_line_is_an_error(self):
        # No generation to judge by: nothing says a partner can write it.
        self.assertEqual([(f.severity, f.code) for f in check_logo("BASE 230RC\nB1 AND M5 X\n")],
                         [("error", "LG005"), ("error", "LG003")])

    def test_the_hook_blocks_an_unwritten_flag_on_0ba6_and_lets_the_0ba8_warning_through(self):
        spec = "B1 AND M5 I1\nQ1 = B1\n"
        with tempfile.TemporaryDirectory() as d:
            for gen, base, code in (("0BA8", "230RCE", 0), ("0BA7", "230RCE", 0), ("0BA6", "230RC", 2)):
                path = Path(d) / f"{gen}.logospec"
                path.write_text(f"LOGO {gen}\nBASE {base}\n{spec}", encoding="utf-8")
                event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}}
                r = subprocess.run([sys.executable, str(VALIDATE), "--hook"], input=json.dumps(event), capture_output=True, text=True)
                with self.subTest(gen=gen):
                    self.assertEqual(r.returncode, code, r.stderr[-300:])
                    self.assertIn("LG003", r.stderr + r.stdout)

    def test_inputs_outputs_and_the_start_up_flag_need_no_writer(self):
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND NI1 NAI1\nB2 AND Q1 Hi\n"), [])
        for gen, base in (("0BA6", "230RC"), ("0BA7", "230RCE"), ("0BA8", "230RCE")):
            with self.subTest(gen=gen):  # the device sets M8 itself in the first cycle ([M] section 4.1, p. 139)
                self.assertEqual(codes(f"LOGO {gen}\nBASE {base}\nB1 AND M8 X\n"), [])
        self.assertEqual(codes("LOGO 0BA8\nBASE 230RCE\nB1 AND M32 X\n"), ["LG003@3"])  # control: not the start-up flag
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND M28 X\n"), ["LG003@3"])  # out of range: one finding
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND M0 X\n"), ["LG003@3"])  # M0 is no flag: one finding

    def test_the_display_flags_are_written_by_the_program_so_a_read_needs_a_writer(self):
        # [M] section 4.1, pp. 139-140 and [H] p. 273: only M8 is set by the device. M25 to M27 (M28 to M31 on 0BA8) are backlight and
        # character-set flags that the circuit program sets; with no line writing one, a read of it is constant 0.
        for gen, base, flags in (("0BA6", "230RC", "M25 M26 M27"), ("0BA7", "230RCE", "M25 M26 M27"),
                                 ("0BA8", "230RCE", "M25 M26 M27 M28 M29 M30 M31")):
            for flag in flags.split():
                with self.subTest(gen=gen, flag=flag):
                    found = check_logo(f"LOGO {gen}\nBASE {base}\nB1 AND {flag} X\n")
                    self.assertEqual([(f.code, f.line) for f in found], [("LG003", 3)])
                    self.assertIn(flag, found[0].message)
                    self.assertEqual(codes(f"LOGO {gen}\nBASE {base}\nB1 AND I1 X\n{flag} = B1\n"), [])  # control: the program writes it

    def test_a_flag_is_reported_once_at_its_first_read_also_when_read_by_an_output_line(self):
        text = "LOGO 0BA7\nBASE 230RCE\nQ1 = M5\nB1 AND M5 X\nB2 AND !M5 X\n"
        self.assertEqual(codes(text), ["LG003@3"])


if __name__ == "__main__":
    unittest.main()
