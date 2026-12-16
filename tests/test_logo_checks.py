"""LOGO! circuit spec checker, part two (test_logo.py has the first rules): syntax edge cases, LG006 recursion, flags nobody writes,
the memory limits at their exact byte, and the function table against functions.md. Each rule has a catch and a valid control."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo  # noqa: E402
from plccheck.logo_data import ALWAYS_RETENTIVE, FUNCTIONS  # noqa: E402

HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"
SKILL = HERE.parent / "skills" / "siemens-logo"
EXAMPLE = SKILL / "assets" / "two-speed-motor.logospec"
VALIDATE = HERE.parent / "scripts" / "plc_validate.py"
RELAYS = "".join(f"B{n} EDGE_WIPING_RELAY X X ; ret = on\n" for n in range(1, 64))  # 4 REM bytes each: 63 are over 250


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


def numbered(*parts: tuple[str, int]) -> str:
    """Blocks B1, B2, ... one `AND I1 X`-style line per (function, count) in order; the inputs are open."""
    lines, n = [], 0
    for function, count in parts:
        for _ in range(count):
            n += 1
            lines.append(f"B{n} {function} X")
    return "\n".join(lines) + "\n"


class Numbers(unittest.TestCase):
    def test_a_dotted_number_is_only_for_shift_register_bits(self):
        self.assertEqual(codes(HEADER + "B1 AND B1.2 X\n"), ["LG003@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1.2 X\n"), ["LG003@4"])
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND S1.2 X\n"), [])  # control: the documented form

    def test_oversized_and_non_ascii_numbers_are_unreadable_not_a_crash(self):
        for token in ("B" + "1" * 5000, "I" + "1" * 5000, "AI" + "9" * 5000, "I١", "B١", "S1.٢"):
            with self.subTest(token=token[:12]):
                self.assertEqual(codes(HEADER + f"B1 AND {token} X\n"), ["LG005@4"])
        for line in ("B" + "1" * 5000 + " AND I1 X", "B١ AND I1 X", "Q" + "1" * 5000 + " = B1", "Q١ = B1"):
            with self.subTest(line=line[:12]):
                self.assertEqual(codes(HEADER + line + "\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B9999 AND I1 X\nQ1 = B9999\n"), [])  # control: four digits are fine

    def test_hook_exits_2_not_1_on_such_a_spec(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.logospec"
            path.write_text(HEADER + "B1 AND B1.2 X\nB2 AND I" + "1" * 5000 + " X\n", encoding="utf-8")
            event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}}
            r = subprocess.run([sys.executable, str(VALIDATE), "--hook"], input=json.dumps(event), capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stderr[-300:])
        self.assertIn("LG003", r.stderr)
        self.assertIn("LG005", r.stderr)


class RetentiveField(unittest.TestCase):
    def test_spaces_around_the_equals_sign_are_read(self):
        self.assertEqual(codes(HEADER + RELAYS), ["LG001@66"])
        for spelling in ("ret =on", "ret= on", "RET = On", "ret=ON"):
            with self.subTest(spelling=spelling):
                self.assertEqual(codes(HEADER + RELAYS.replace("ret = on", spelling)), ["LG001@66"])
        self.assertEqual(codes(HEADER + RELAYS.replace("ret = on", "ret = off")), [])  # control
        self.assertEqual(codes(HEADER + "".join(RELAYS.splitlines(True)[:62])), [])  # control: 62 fit

    def test_a_bare_ret_word_is_a_syntax_error(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; ret on\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; T = 5s ; ret = on\n"), [])  # control


class HeaderAndLines(unittest.TestCase):
    def test_tabs_indent_trailing_blanks_and_lowercase(self):
        for text in ("LOGO\t0BA6\nBASE\t230RC\nMODULE\tDM8 230R\nIO\tI1 START\nB1\tAND\tI1\tX\nQ1\t=\tB1\n",
                     "  LOGO 0BA6  \n\tBASE 230RC \n   MODULE DM8 230R\t\n  B1 AND I1 X   \n  Q1 = B1  \n",
                     "logo 0ba6\nbase 230rc\nmodule dm8 230r\nio i1 start\nb1 and i1 x\nq1 = b1\n",
                     HEADER + "B1 AND I1 X\nQ1=B1\n"):
            with self.subTest(text=text[:20]):
                self.assertEqual(codes(text), [])

    def test_line_numbers_follow_cr_crlf_lf_only(self):
        for newline in ("\n", "\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                self.assertEqual(codes(newline.join(["LOGO 0BA6", "BASE 230RC", "B1 AND B9 X", ""])), ["LG003@3"])
        # U+2028, form feed and vertical tab are not line ends here (str.splitlines would split at each).
        self.assertEqual(codes(HEADER + "# note \x0c\x0b more\nB1 AND B9 X\n"), ["LG003@5"])

    def test_a_duplicate_block_number_is_not_counted_twice(self):
        text = "LOGO 0BA6\nBASE 230RC\n" + numbered(("AND", 200)) + "B1 AND I1 X\n"
        self.assertEqual(codes(text), ["LG005@203"])  # no LG001 for a 201st block

    def test_a_missing_or_unknown_base_still_checks_the_generation_limit(self):
        self.assertEqual(codes("LOGO 0BA6\nB1 AND I25 X\n"), ["LG005@None", "LG003@2"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nB1 AND I25 X\n"), ["LG005@2", "LG003@3"])
        self.assertEqual(codes("LOGO 0BA6\nBASE 777RC\nB1 AND I24 X\n"), ["LG005@2"])  # control

    def test_the_same_output_under_two_spellings_is_one_output(self):
        for target in ("Q1", "M3", "AQ1"):
            head = "LOGO 0BA6\nBASE 12/24RC\nMODULE AM2 AQ\nB1 AND I1 X\n"
            with self.subTest(target=target):
                spelled = target[:-1] + "0" + target[-1]
                self.assertEqual(codes(head + f"{target} = B1\n{spelled} = B1\n"), ["LG002@6"])
                self.assertEqual(codes(head + f"{target} = B1\n"), [])  # control

    def test_io_lines_name_a_terminal_and_a_name_once(self):
        self.assertEqual(codes(HEADER + "IO I1 A\nIO I01 B\n"), ["LG005@5"])
        self.assertEqual(codes(HEADER + "IO I1 A\nIO I2 a\n"), ["LG005@5"])
        self.assertEqual(codes(HEADER + "IO I1 A\nIO I2 B\nIO Q1\nIO Q2\n"), [])  # control

    def test_an_output_line_takes_a_connection_but_no_inversion_and_a_block_is_no_target(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nQ1 = !B1\n"), ["LG005@5"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nB2 = B1\n"), ["LG005@5"])  # not "unknown function ="
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nQ1 = B1\nQ2 = I1\nQ3 = Hi\n"), [])  # control


class Connectors(unittest.TestCase):
    def test_open_connectors_take_a_block_output(self):
        for gen, base, last in (("0BA6", "230RC", 16), ("0BA7", "230RCE", 64), ("0BA8", "230RCE", 64)):
            with self.subTest(gen=gen):
                head = f"LOGO {gen}\nBASE {base}\nB1 AND I1 X\n"
                self.assertEqual(codes(head + f"X{last} = B1\n"), [])
                self.assertEqual(codes(head + f"X{last + 1} = B1\n"), ["LG003@4"])

    def test_an_open_connector_is_not_an_input_but_a_bare_x_is(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X1\n"), ["LG003@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X\n"), [])

    def test_shift_register_bits_and_function_keys_follow_the_generation(self):
        for gen, base, ok, bad in (("0BA6", "230RC", ("S1", "S8", "F1", "F4"), ("S9", "S0", "S1.1", "F5", "F0")),
                                   ("0BA7", "230RCE", ("S1.1", "S4.8", "S8", "F4"), ("S5.1", "S1.9", "S1.0", "S0.1", "F5")),
                                   ("0BA8", "230RCE", ("S1.1", "S4.8", "F1"), ("S5.1", "S1.9", "F5"))):
            head = f"LOGO {gen}\nBASE {base}\n"
            for token in ok:
                with self.subTest(gen=gen, ok=token):
                    self.assertEqual(codes(head + f"B1 AND {token} X\n"), [])
            for token in bad:
                with self.subTest(gen=gen, bad=token):
                    self.assertEqual(codes(head + f"B1 AND {token} X\n"), ["LG003@3"])

    def test_shift_registers_per_program(self):
        for gen, base, limit in (("0BA6", "230RC", 1), ("0BA7", "230RCE", 4), ("0BA8", "230RCE", 4)):
            with self.subTest(gen=gen):
                head = f"LOGO {gen}\nBASE {base}\n"
                self.assertEqual(codes(head + numbered(("SHIFT_REGISTER", limit))), [])
                found = check_logo(head + numbered(("SHIFT_REGISTER", limit + 1)))
                self.assertEqual([(f.code, f.line) for f in found], [("LG001", limit + 3)])
                self.assertIn("shift register", found[0].message)

    def test_network_outputs_and_flags_can_be_written_network_inputs_cannot(self):
        head = "LOGO 0BA7\nBASE 230RCE\nB1 AND I1 X\n"
        self.assertEqual(codes(head + "NQ1 = B1\nNAQ1 = B1\nAM1 = B1\n"), [])
        self.assertEqual(codes(head + "NI1 = B1\n"), ["LG005@4"])


class ModuleLists(unittest.TestCase):
    def test_am2_pt100_is_not_a_logo_8_module(self):
        self.assertEqual(codes("LOGO 0BA8\nBASE 12/24RCE\nMODULE AM2 PT100\n"), ["LG003@3"])
        for gen, base, module in (("0BA6", "12/24RC", "AM2 PT100"), ("0BA7", "12/24RCE", "AM2 PT100"), ("0BA8", "12/24RCE", "AM2 RTD")):
            with self.subTest(gen=gen):
                self.assertEqual(codes(f"LOGO {gen}\nBASE {base}\nMODULE {module}\n"), [])

    def test_functions_of_logo_8_fs4_and_later_warn_on_0ba8(self):
        found = check_logo("LOGO 0BA8\nBASE 230RCE\nB1 FLOAT_TO_INT X\nB2 INT_TO_FLOAT X\nB3 AND X X\n")
        self.assertEqual([(f.severity, f.code, f.line) for f in found], [("warning", "LG004", 3), ("warning", "LG004", 4)])
        self.assertIn("FS", found[0].message)


class Lg003UnwrittenFlags(unittest.TestCase):
    def test_the_example_without_one_flag_writer_fails(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        self.assertEqual(codes(text), [])  # control
        mutated = text.replace("M1 = B3", "# M1 = B3", 1)
        self.assertNotEqual(mutated, text)
        found = check_logo(mutated)
        self.assertEqual([f.code for f in found], ["LG003"])
        self.assertIn("M1", found[0].message)

    def test_every_flag_kind_that_needs_a_writer(self):
        head = "LOGO 0BA7\nBASE 230RCE\nB1 AND I1 X\n"
        for token in ("M1", "AM1", "NQ1", "NAQ1", "!M1", "M01"):
            with self.subTest(token=token):
                self.assertEqual(codes(head + f"B2 AND {token} X\n"), ["LG003@4"])
                self.assertEqual(codes(head + f"B2 AND {token} X\n{token.lstrip('!')} = B1\n"), [])  # control: written

    def test_inputs_outputs_and_the_device_driven_flags_need_no_writer(self):
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND NI1 NAI1\nB2 AND Q1 Hi\n"), [])
        for gen, base, flags in (("0BA6", "230RC", "M8 M25 M26 M27"), ("0BA7", "230RCE", "M8 M25 M26 M27"),
                                 ("0BA8", "230RCE", "M8 M25 M26 M27 M28 M29 M30 M31")):
            for flag in flags.split():
                with self.subTest(gen=gen, flag=flag):
                    self.assertEqual(codes(f"LOGO {gen}\nBASE {base}\nB1 AND {flag} X\n"), [])
        self.assertEqual(codes("LOGO 0BA8\nBASE 230RCE\nB1 AND M32 X\n"), ["LG003@3"])  # control: not a system flag
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND M28 X\n"), ["LG003@3"])  # out of range: one finding
        self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND M0 X\n"), ["LG003@3"])  # M0 is no flag: one finding

    def test_a_flag_is_reported_once_at_its_first_read_also_when_read_by_an_output_line(self):
        text = "LOGO 0BA7\nBASE 230RCE\nQ1 = M5\nB1 AND M5 X\nB2 AND !M5 X\n"
        self.assertEqual(codes(text), ["LG003@3"])


class Lg006Recursion(unittest.TestCase):
    def test_blocks_that_feed_each_other_or_themselves(self):
        self.assertEqual(codes(HEADER + "B1 AND B2 X\nB2 AND B1 X\n"), ["LG006@4"])
        self.assertEqual(codes(HEADER + "B1 AND B1 X\n"), ["LG006@4"])
        self.assertIn("B1 feeds itself", check_logo(HEADER + "B1 AND B1 X\n")[0].message)
        self.assertEqual(codes(HEADER + "B1 AND B2 X\nB2 AND B2 X\n"), ["LG006@5"])  # one finding, though B2 is also a root
        self.assertEqual(codes(HEADER + "B1 AND !B1 X\n"), ["LG006@4"])
        self.assertEqual(codes(HEADER + "B1 AND I1 B3\nB2 AND B1 X\nB3 AND B2 X\n"), ["LG006@4"])  # longer loop, one finding
        self.assertEqual(codes(HEADER + "B1 AND B2 X\nB2 AND B1 X\nB3 AND B4 X\nB4 AND B3 X\n"), ["LG006@4", "LG006@6"])

    def test_only_the_members_of_the_loop_are_named(self):
        found = check_logo(HEADER + "B4 AND I1 X\nB1 AND B2 B4\nB2 AND B1 X\nB5 AND B2 X\n")
        self.assertEqual([f.code for f in found], ["LG006"])
        self.assertTrue(all(name not in found[0].message for name in ("B4", "B5")), found[0].message)

    def test_a_path_is_open_when_it_goes_through_a_flag_an_output_or_a_diamond(self):
        self.assertEqual(codes(HEADER + "B1 AND M1 X\nM1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND Q1 X\nQ1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND B2 B3\nB2 AND B4 X\nB3 AND B4 X\nB4 AND I1 X\n"), [])
        self.assertEqual(codes(HEADER + "B1 AND B2 X\nB2 AND I1 X\n"), [])

    def test_a_chain_of_thousands_does_not_hit_the_recursion_limit(self):
        n = 3000
        chain = "LOGO 0BA8\nBASE 230RCE\n" + "".join(f"B{i} AND B{i + 1} X\n" for i in range(1, n)) + f"B{n} AND I1 X\n"
        self.assertEqual({f.code for f in check_logo(chain)}, {"LG001"})
        ring = chain.replace(f"B{n} AND I1 X", f"B{n} AND B1 X")
        self.assertEqual({f.code for f in check_logo(ring)}, {"LG001", "LG006"})


class MemoryLimitsAtTheByte(unittest.TestCase):
    def test_0ba6_program_memory_is_exactly_3800_bytes(self):
        head = "LOGO 0BA6\nBASE 230RC\n"
        fits = numbered(("AI_RAMP", 104), ("NOT", 14))  # 104 * 36 + 14 * 4 = 3800
        self.assertEqual(sum(FUNCTIONS[f]["0BA6"][0] * c for f, c in (("AI_RAMP", 104), ("NOT", 14))), 3800)
        self.assertEqual(codes(head + fits), [])
        found = check_logo(head + fits + "B119 NOT X\n")
        self.assertEqual([(f.code, f.line) for f in found], [("LG001", 121)])
        self.assertIn("3804", found[0].message)

    def test_0ba8_program_memory_is_exactly_8500_bytes(self):
        head = "LOGO 0BA8\nBASE 230RCE\n"
        fits = numbered(("AI_RAMP", 211), ("AND", 5))  # 211 * 40 + 5 * 12 = 8500
        self.assertEqual(codes(head + fits), [])
        found = check_logo(head + fits + "B217 AND X\n")
        self.assertEqual([(f.code, f.line) for f in found], [("LG001", 219)])
        self.assertIn("8512", found[0].message)

    def test_a_pi_controller_is_retentive_whatever_ret_says(self):
        head = "LOGO 0BA8\nBASE 230RCE\n"
        self.assertEqual(codes(head + numbered(("PI_CONTROLLER", 125)).replace(" X\n", " X ; ret=off\n")), [])  # 125 * 2 = 250
        self.assertEqual(codes(head + numbered(("PI_CONTROLLER", 126)).replace(" X\n", " X ; ret=off\n")), ["LG001@128"])


class FunctionTable(unittest.TestCase):
    """The table in functions.md is what Claude reads, FUNCTIONS is what the checker uses: they must be the same table."""

    ROW = re.compile(r"^\| `(\w+)` \|")

    @classmethod
    def rows(cls) -> dict[str, list[str]]:
        found = {}
        for line in (SKILL / "references" / "functions.md").read_text(encoding="utf-8").splitlines():
            if cls.ROW.match(line):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                found[cells[0].strip("`")] = cells
        return found

    def test_every_cost_and_availability_cell_matches(self):
        rows = self.rows()
        self.assertEqual(sorted(rows), sorted(FUNCTIONS))
        for name, cells in rows.items():
            for gen, cell in zip(("0BA6", "0BA7", "0BA8"), cells[4:7]):
                with self.subTest(function=name, gen=gen):
                    if cell == "none":
                        self.assertNotIn(gen, FUNCTIONS[name])
                    elif cell == "?":
                        self.assertEqual(FUNCTIONS[name][gen], (None, 0))
                    else:
                        prog, _, rem = cell.partition("/")
                        self.assertEqual(FUNCTIONS[name][gen], (int(prog), int(rem or 0)))

    def test_the_always_retentive_functions_with_a_rem_cost_are_the_checkers(self):
        always = {name for name, cells in self.rows().items() if cells[3] == "always" and any("/" in c for c in cells[4:7])}
        self.assertEqual(always, ALWAYS_RETENTIVE)


if __name__ == "__main__":
    unittest.main()
