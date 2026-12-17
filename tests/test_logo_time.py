"""LOGO! circuit spec checker: the forms and ranges of a time (T, TH, TL) and the blocks a time can follow (LG007).

Sources: LOGO! manual 04/2011 (the "[M]" of the references) section 4.3.2, p. 151 (the `__:__` forms), section 4.4.1, pp. 160-162 (valid ranges of the
timebase, the blocks T can follow, the 0BA7 additions) and the LOGO! 8 manual 06/2023 ("[S]") section 4.3.2, p. 145 and section 4.4.1, pp. 154-155.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo  # noqa: E402
from plccheck.logo_data import TIME_SOURCES  # noqa: E402

HEADER = "LOGO 0BA6\nBASE 230RC\n"
DOC = HERE.parent / "skills" / "siemens-logo" / "references" / "circuit-spec-format.md"


def documented_sources(gen: str) -> frozenset[str]:
    """The function names in the format reference's sentence on the blocks a time can follow: the 0BA6 list, and with the 0BA7 and 0BA8 additions."""
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    sentence = text.split("The block must be one that gives such a value:")[1].split("Any other block")[0]
    first, later = sentence.split(" on 0BA7 and 0BA8 also ")
    names = lambda part: frozenset(re.findall(r"`([A-Z_]+)`", part))  # noqa: E731
    return names(first) if gen == "0BA6" else names(first) | names(later)


def lg007(text: str) -> list[str]:
    """The LG007 messages of a fixture whose block B1 is the one under test (the other rules' findings are not the subject)."""
    return [f.message for f in check_logo(text) if f.code == "LG007"]


def time_of(value: str, field: str = "T") -> list[str]:
    function = "ONOFF_DELAY" if field in ("TH", "TL") else "ON_DELAY"
    other = " ; TL=1s" if field == "TH" else (" ; TH=1s" if field == "TL" else "")
    return lg007(HEADER + f"B1 {function} I1 ; {field}={value}{other}\nQ1 = B1\n")


class TimeForms(unittest.TestCase):
    ACCEPTED = ("5s", "0.50s", "5.00s", "5:00s", "99.99s", "99:99s", "5S",  # seconds: seconds.hundredths, to 99:99
                "0.5s", "1.5s", "5.5s", "99.9s",                                  # one decimal digit is read as a decimal: 0.5s is 0.50 s
                "3m", "05:30m", "99:59m", "5M",                                   # minutes: minutes:seconds, to 99:59
                "2h", "12:30h", "99:59h")                                # hours: hours:minutes, to 99:59
    REFUSED = ("100s", "100.00s", "100.5s", "5.005s", "5.s", "5:5s",        # over 99:99, three decimal digits, none, a colon with one digit
               "100m", "100h", "5.30m", "5.30h", "05:60m", "12:75h", "1:5m",  # over 99:59; a dot on m or h; a second field over 59 or of one digit
               "10ms", "5ms", "ms", "0.5ms")                      # ms is the base of a value taken from another block, not of a T

    def test_the_manuals_forms_are_accepted(self):
        for value in self.ACCEPTED:
            with self.subTest(value=value):
                self.assertEqual(time_of(value), [])

    def test_a_value_over_the_range_or_in_another_form_is_refused(self):
        for value in self.REFUSED:
            with self.subTest(value=value):
                found = time_of(value)
                self.assertEqual(len(found), 1)
                self.assertIn("is not a time", found[0])

    def test_th_and_tl_follow_the_same_forms(self):
        for field in ("TH", "TL"):
            with self.subTest(field=field):
                self.assertEqual(time_of("99.99s", field), [])
                self.assertEqual(len(time_of("100s", field)), 1)

    def test_the_pwm_period_is_a_t_and_follows_the_same_forms(self):  # [S] section 4.4.31, p. 238: "T: periodic time over which the digital output is modulated"
        pwm = "LOGO 0BA8\nBASE 230RCE\nB1 PWM X I1 ; gain=1 ; offset=0 ; T={}\nQ1 = B1\n"
        self.assertEqual([f.code for f in check_logo(pwm.format("5s"))], [])
        self.assertEqual([f.code for f in check_logo(pwm.format("100s"))], ["LG007"])

    def test_the_message_gives_the_ranges(self):
        message = time_of("100s")[0]
        for text in ("5.00s or 0.5s", "99.99s", "99:59m", "99:59h"):
            self.assertIn(text, message)


class TimeFollowsABlock(unittest.TestCase):
    """`T=B3`: only the blocks whose actual value a time may follow ([M] section 4.4.1, pp. 160-161; [S] p. 154), and on 0BA7 and later more."""

    @staticmethod
    def follow(gen: str, source: str, field: str = "T", inputs: str = "I1") -> list[str]:
        base = {"0BA6": "230RC", "0BA7": "230RCE", "0BA8": "230RCE"}[gen]
        return lg007(f"LOGO {gen}\nBASE {base}\nB2 {source} {inputs}\nB1 ON_DELAY I1 ; {field}=B2\nQ1 = B1\nQ2 = B2\n")

    def test_an_analog_counter_or_math_block_gives_a_time_on_every_generation(self):
        for gen in ("0BA6", "0BA7", "0BA8"):
            for source in ("UPDOWN_COUNTER", "AI_COMPARATOR", "AI_MUX", "PI_CONTROLLER", "MATH"):
                with self.subTest(gen=gen, source=source):
                    self.assertEqual(self.follow(gen, source), [])

    def test_a_timer_gives_a_time_on_0ba7_and_0ba8_only(self):
        for source, inputs in (("OFF_DELAY", "I1 I2 ; T=1s"), ("STOPWATCH", "I1 I2"), ("MAX_MIN", "I1")):
            with self.subTest(source=source):
                for gen in ("0BA7", "0BA8"):
                    self.assertEqual([m for m in self.follow(gen, source, inputs=inputs) if "follows" in m], [])
        for source, inputs in (("OFF_DELAY", "I1 I2 ; T=1s"), ("ON_DELAY", "I1 ; T=1s"), ("STAIRWAY_SWITCH", "I1 ; T=1s")):
            with self.subTest(gen="0BA6", source=source):
                found = self.follow("0BA6", source, inputs=inputs)
                self.assertEqual(len(found), 1)
                self.assertIn(f"B1: T=B2 follows B2 ({source}), which gives no value to a time on LOGO! 0BA6", found[0])

    def test_a_gate_a_latch_or_a_softkey_gives_no_value(self):
        for source in ("AND", "LATCHING_RELAY", "SOFTKEY", "PULSE_RELAY"):
            for gen in ("0BA6", "0BA8"):
                with self.subTest(source=source, gen=gen):
                    found = self.follow(gen, source)
                    self.assertEqual(len(found), 1)
                    self.assertIn(f"follows B2 ({source})", found[0])

    def test_the_block_number_of_a_time_is_read_in_any_case_and_up_to_four_digits(self):
        self.assertEqual(lg007(HEADER + "B2 AI_MUX I1\nB1 ON_DELAY I1 ; T=b2\nQ1 = B1\nQ2 = B2\n"), [])  # lowercase b is a block as everywhere else
        self.assertEqual(len(lg007(HEADER + "B2 AND I1\nB1 ON_DELAY I1 ; T=b2\nQ1 = B1\nQ2 = B2\n")), 1)  # and is judged like B2
        self.assertEqual(lg007(HEADER + "B1000 AI_MUX I1\nB1 ON_DELAY I1 ; T=B1000\nQ1 = B1\nQ2 = B1000\n"), [])
        self.assertEqual(len(time_of("B10000")), 1)  # five digits: not a block number, so not a time either

    def test_the_message_points_at_the_file_that_holds_the_list_and_the_list_is_there(self):
        message = self.follow("0BA6", "AND")[0]
        self.assertIn("references/circuit-spec-format.md", message)
        self.assertNotIn("functions.md", message)
        self.assertTrue(DOC.exists())  # the pointer is a file that exists, and the lists in it are the ones the checker uses:
        for gen in ("0BA6", "0BA8"):
            self.assertEqual(documented_sources(gen), TIME_SOURCES[gen], gen)
        self.assertEqual(TIME_SOURCES["0BA7"], TIME_SOURCES["0BA8"])
        self.assertGreater(len(documented_sources("0BA6")), 5)
        self.assertNotIn("RANDOM_GENERATOR", documented_sources("0BA8"))  # a timer of the table the manual does not list

    def test_th_and_tl_follow_the_same_list(self):
        self.assertEqual(len(lg007(HEADER + "B2 AND I1 I2\nB1 ONOFF_DELAY I1 ; TH=B2 ; TL=1s\nQ1 = B1\nQ2 = B2\n")), 1)
        self.assertEqual(lg007(HEADER + "B2 AI_MUX I1\nB1 ONOFF_DELAY I1 ; TH=B2 ; TL=B2\nQ1 = B1\n"), [])

    def test_an_undefined_block_is_lg003_only_and_a_udf_is_not_judged(self):
        found = check_logo(HEADER + "B1 ON_DELAY I1 ; T=B9\nQ1 = B1\n")
        self.assertEqual([f.code for f in found], ["LG003"])
        self.assertEqual(lg007("LOGO 0BA7\nBASE 230RCE\nB2 UDF I1\nB1 ON_DELAY I1 ; T=B2\nQ1 = B1\nQ2 = B2\n"), [])  # a UDF's function is unknown

    def test_an_unknown_function_or_no_generation_is_left_to_the_other_rules(self):
        found = check_logo(HEADER + "B2 FLIPFLOP I1\nB1 ON_DELAY I1 ; T=B2\nQ1 = B1\nQ2 = B2\n")
        self.assertEqual([f.code for f in found], ["LG004"])
        self.assertEqual(lg007("BASE 230RC\nB2 AND I1\nB1 ON_DELAY I1 ; T=B2\nQ1 = B1\nQ2 = B2\n"), [])  # no LOGO line: no list to judge by


if __name__ == "__main__":
    unittest.main()
