"""LOGO! circuit spec checker: block parameters (LG007), unread blocks (LG008), the data log, block numbers and the `LOGO 9` refusal. Each has input it
must catch and a valid control; the other checks added in the review of PR 13 are in test_logo_review.py."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

from linear_support import LinearTime  # noqa: E402
from logo_support import HEADER, check_logo, codes, kinds, raw_check_logo  # noqa: E402
from plccheck.logo_data import PARAM_KEYS, TIME_KEYS  # noqa: E402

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

    def test_a_function_whose_parameters_are_not_named_takes_any_key_but_a_misspelt_ret(self):  # more in test_logo_keys.py
        self.assertEqual(codes(HEADER + "B1 PULSE_RELAY I1 I2 ; On=3 ; gain=1 ; foo=3\nQ1 = B1\n"), [])
        self.assertEqual(codes(HEADER + "B1 PULSE_RELAY I1 I2 ; rem=on\nQ1 = B1\n"), ["LG007@4"])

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

    def test_a_block_valued_parameter_that_is_not_a_time_must_name_a_block_that_exists(self):
        counter = HEADER + "B1 UPDOWN_COUNTER I1 I2 ; On={}\nQ1 = B1\n"
        self.assertEqual(codes(counter.format("B9")), ["LG003@4"])
        self.assertEqual(codes(counter.format("b9")), ["LG003@4"])  # any case, as in the inputs
        self.assertEqual(codes(counter.format("B1")), [])  # control: a block that exists
        self.assertEqual(codes(counter.format("5")), [])  # control: a number is no block reference
        self.assertEqual(codes(HEADER + "B1 ON_DELAY I1 ; T=B9\nQ1 = B1\n"), ["LG003@4"])  # a time key is still reported once, not twice

    def test_a_block_valued_parameter_that_is_not_a_time_counts_as_a_read_for_lg008(self):
        reader = HEADER + "B2 AND I1 X\nB1 UPDOWN_COUNTER I1 I2 ; On=B2\nQ1 = B1\n"
        self.assertEqual(unread(reader), [])
        self.assertEqual(unread(reader.replace("On=B2", "On=5")), [("warning", 4)])  # control: without the reference B2 is unread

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
                       "B2 ON_DELAY I1 ; T=B1\nQ1 = B2", "B2 UPDOWN_COUNTER I1 I2 ; On=B1\nQ1 = B2", "B2 AND b1 X\nQ1 = B2", "B2 AND B01 X\nQ1 = B2",
                       "B2 ON_DELAY I1 ; T=b1\nQ1 = B2"):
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

    def test_a_softkey_is_no_exception_it_has_an_output_to_wire(self):
        self.assertEqual(unread(HEADER + "B1 SOFTKEY I1\n"), [("warning", 4)])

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
