"""LOGO! circuit spec checker, part two (test_logo.py has the first rules): syntax edge cases, LG006 recursion,
the memory limits at their exact byte (flags nobody writes: test_logo_flags.py).
Each rule has a catch and a valid control (the tables are pinned in test_logo_table.py)."""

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
from plccheck.logo_data import FUNCTIONS  # noqa: E402

HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"
VALIDATE = HERE.parent / "scripts" / "plc_validate.py"
RELAYS = "".join(f"B{n} EDGE_WIPING_RELAY X X ; ret = on\n" for n in range(1, 64))  # 4 REM bytes each: 63 are over 250


def check_logo(text: str) -> list:
    """The findings without LG008 (a block nothing reads): these specs are one-line fixtures for the other rules, and LG008 has its
    own exact tests in test_logo_review.py."""
    return [f for f in _check_logo(text) if f.code != "LG008"]


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


def numbered(*parts: tuple[str, int]) -> str:
    """Blocks B1, B2, ... one `AND I1 X`-style line per (function, count) in order; the inputs are open."""
    lines, n = [], 0
    for function, count in parts:
        for _ in range(count):
            n += 1
            lines.append(f"B{n} {function} X" + (" ; T=1s" if function == "OFF_DELAY" else ""))  # a timer needs its time (LG007)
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


class NeverRaises(unittest.TestCase):
    """The hook turns an exception into exit 1, which does not block: any text must come back as findings."""

    LINES = ("B1 AND BB3 X", "B1 AND BTN1 X", "B1 AND M1.2 X", "B1 AND !!B1 X", "B1 AND ; ; ;", "B1", "B1 =", "B AND I1", "B0 AND I1 X",
             "B1 AND I1 ; ret=", "IO X1 A", "IO =", "Q1 = X", "Q1 =", "= B1", "Q1 = B1 B2", "Q99999 = B1", "X0 = B1", "S.1 = B1",
             "LOGO", "BASE", "MODULE", "IO", "=", ";", "#", "\x00", "\u2028",
             "B1 AND I X", "B1 AND AI X", "B1 AND B X", "B1 AND S X", "B1 AND !I X", "B1 AND ret=on", "B1 AND I1 X ; RET")

    def test_no_line_raises_with_or_without_a_header(self):
        for head in ("", "LOGO 0BA6\n", HEADER, "BASE 230RC\n"):
            for line in self.LINES:
                with self.subTest(head=head[:9], line=line):
                    self.assertIsInstance(check_logo(head + line + "\n"), list)

    def test_a_connector_that_only_starts_like_a_block_or_a_flag_is_unknown(self):
        for token in ("BB3", "BTN1", "BX7", "MM1", "NQX1"):
            with self.subTest(token=token):
                self.assertEqual(codes(HEADER + f"B1 AND {token} X\n"), ["LG003@4"])
        for token in ("I", "AI", "B", "S", "!I", "M", "NQ"):  # a kind with no number is no connector (only Hi, Lo and X stand alone)
            with self.subTest(bare=token):
                self.assertEqual(codes(HEADER + f"B1 AND {token} X\n"), ["LG003@4"])
        self.assertEqual(codes(HEADER + "B1 AND Hi Lo\nB2 AND X I1\n"), [])  # control: the bare constants and X are fine
        for token in ("M1.2", "AM1.2", "NQ1.2"):  # a dotted number is no flag, so no "never written" and no crash
            with self.subTest(token=token):
                self.assertEqual(codes("LOGO 0BA7\nBASE 230RCE\nB1 AND " + token + " X\n"), ["LG003@3"])


class RetentiveField(unittest.TestCase):
    def test_spaces_around_the_equals_sign_are_read(self):
        self.assertEqual(codes(HEADER + RELAYS), ["LG001@66"])
        for spelling in ("ret =on", "ret= on", "RET = On", "ret=ON"):
            with self.subTest(spelling=spelling):
                self.assertEqual(codes(HEADER + RELAYS.replace("ret = on", spelling)), ["LG001@66"])
        self.assertEqual(codes(HEADER + RELAYS.replace("ret = on", "TH=5s ; ret=on")), ["LG001@66"])  # a field before ret does not hide it
        found = codes(HEADER + RELAYS.replace("ret = on", "TH= ; ret=on"))  # an `=` ends with its own field: `ret=on` is read ...
        self.assertIn("LG001@66", found)
        self.assertEqual(sum(code.startswith("LG007") for code in found), 63)  # ... and the empty TH is a finding of its own
        self.assertEqual(codes(HEADER + RELAYS.replace("ret = on", "ret = off")), [])  # control
        self.assertEqual(codes(HEADER + "".join(RELAYS.splitlines(True)[:62])), [])  # control: 62 fit

    def test_a_bare_ret_word_is_a_syntax_error(self):
        self.assertEqual(codes(HEADER + "B1 AND I1 X ; ret on\n"), ["LG005@4", "LG007@4"])  # and `on` is no key=value word
        for bare in ("RET", "Ret", "ret"):  # any case, alone in the field
            with self.subTest(bare=bare):
                self.assertEqual(codes(HEADER + f"B1 AND I1 X ; {bare}\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T = 5s ; ret = on\n"), [])  # control


class HeaderAndLines(unittest.TestCase):
    def test_tabs_indent_trailing_blanks_and_lowercase(self):
        for text in ("LOGO\t0BA6\nBASE\t230RC\nMODULE\tDM8 230R\nIO\tI1 START\nB1\tAND\tI1\tX\nQ1\t=\tB1\n",
                     "  LOGO 0BA6  \n\tBASE 230RC \n   MODULE DM8 230R\t\n  B1 AND I1 X   \n  Q1 = B1  \n",
                     "logo 0ba6\nbase 230rc\nmodule dm8 230r\nio i1 start\nb1 and i1 x\nq1 = b1\n",
                     HEADER + "B1 AND I1 X\nQ1=B1\n"):
            with self.subTest(text=text[:20]):
                self.assertEqual(codes(text), [])

    def test_lowercase_connectors_take_part_in_the_graph_rules(self):
        self.assertEqual(codes("logo 0ba6\nbase 230rc\nb1 and b2 x\nb2 and b1 x\nb3 and m1 x\n"), ["LG006@3", "LG003@5"])

    def test_line_numbers_follow_cr_crlf_lf_only(self):
        for newline in ("\n", "\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                self.assertEqual(codes(newline.join(["LOGO 0BA6", "BASE 230RC", "B1 AND B9 X", ""])), ["LG003@3"])
        # U+2028, form feed and vertical tab are not line ends here (str.splitlines would split at each).
        self.assertEqual(codes(HEADER + "# note \x0c\x0b more\nB1 AND B9 X\n"), ["LG003@5"])

    def test_a_duplicate_block_number_is_not_counted_twice(self):
        text = "LOGO 0BA6\nBASE 230RC\n" + numbered(("AND", 200)) + "B1 AND I1 X\n"
        self.assertEqual(codes(text), ["LG005@203"])  # no LG001 for a 201st block

    def test_ret_in_the_input_field_is_an_unreadable_connection_not_a_retentive_setting(self):
        # Before the first `;` the words are inputs: `ret=on` there is no connection and must not count REM bytes.
        self.assertEqual(codes(HEADER + "B1 AND I1 ret=on\n"), ["LG005@4"])
        self.assertEqual(codes(HEADER + RELAYS.replace(" X X ; ret = on", " X ret=on")), ["LG005@%d" % n for n in range(4, 67)])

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

    def test_an_io_name_is_the_whole_text_after_the_terminal(self):
        # Two buttons that share their first word are two names; only the same full text, in any case or spacing, repeats.
        self.assertEqual(codes(HEADER + "IO I1 PB start\nIO I2 PB stop\n"), [])
        self.assertEqual(codes(HEADER + "IO I1 PB start now\nIO I2 PB stop now\n"), [])  # not only the first or the last word
        self.assertEqual(codes(HEADER + "IO I1 PB start\nIO I2 pb   START  # again\n"), ["LG005@5"])
        self.assertEqual(codes(HEADER + "IO I1 PB start\nIO I2 PB\n"), [])
        self.assertEqual(codes(HEADER + "IO I1 PB\nIO I2 PB\n"), ["LG005@5"])
        self.assertEqual(codes(HEADER + "IO I1 A B\nIO I2 AB\n"), [])  # the words stay apart: "A B" is not "AB"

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

    def test_a_written_open_connector_read_back_is_one_finding_in_or_out_of_range(self):
        # X7 is written and X99 is not on the hardware, but both are open connectors, which no input can take: one LG003 each.
        text = HEADER + "B1 AND I1 X\nX7 = B1\nB2 AND X7 X\nB3 AND X99 X\nQ1 = X7\n"
        self.assertEqual(codes(text), ["LG003@6", "LG003@7", "LG003@8"])
        self.assertEqual(codes(HEADER + "B1 AND I1 X\nX7 = B1\nB2 AND I1 X\n"), [])  # control: written, never read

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

    def test_0ba7_program_memory_is_exactly_8400_bytes(self):
        head = "LOGO 0BA7\nBASE 230RCE\n"
        fits = numbered(("AI_RAMP", 210))  # 210 * 40 = 8400
        self.assertEqual(codes(head + fits), [])
        found = check_logo(head + fits + "B211 AND X\n")
        self.assertEqual([(f.code, f.line) for f in found], [("LG001", 213)])
        self.assertIn("8412", found[0].message)

    def test_the_limit_plus_four_bytes_is_over_on_0ba7_and_0ba8(self):
        # One over each limit by the smallest step (4 bytes), made from mixed costs so a wrong per-function cost shows.
        for gen, parts, total, shown in (("0BA8", (("AI_RAMP", 211), ("AND", 4), ("OFF_DELAY", 1)), 8504, "8504"),
                                         ("0BA7", (("AI_RAMP", 209), ("AND", 3), ("NOT", 1)), 8404, "8404")):
            with self.subTest(gen=gen):
                self.assertEqual(sum(FUNCTIONS[f][gen][0] * c for f, c in parts), total)
                head = f"LOGO {gen}\nBASE 230RCE\n"
                found = check_logo(head + numbered(*parts))
                self.assertEqual([(f.code, f.line) for f in found], [("LG001", sum(c for _, c in parts) + 2)])
                self.assertIn(shown, found[0].message)
                self.assertEqual(codes(head + numbered(*parts[:-1])), [])  # control: without the last block it fits

    def test_a_pi_controller_is_retentive_whatever_ret_says(self):
        head = "LOGO 0BA8\nBASE 230RCE\n"
        self.assertEqual(codes(head + numbered(("PI_CONTROLLER", 125)).replace(" X\n", " X ; ret=off\n")), [])  # 125 * 2 = 250
        self.assertEqual(codes(head + numbered(("PI_CONTROLLER", 126)).replace(" X\n", " X ; ret=off\n")), ["LG001@128"])


if __name__ == "__main__":
    unittest.main()
