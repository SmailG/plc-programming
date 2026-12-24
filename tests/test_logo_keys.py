"""LOGO! circuit spec checker: which `;` keys draw a warning (LG007) and the placeholder `?` for a value not known yet.

A function with a documented key list (PARAM_KEYS) warns on any other key and names its own keys; a function without one has parameters the
manuals name in their own words (`MI`, `OT`, `SP`, `Mode`, `St`, `Sn`), so it warns only on a near-miss of `ret`, the one key the checker reads.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

from logo_support import raw_check_logo  # noqa: E402
import plccheck.logo as logo  # noqa: E402
from plccheck.logo import logo_summary  # noqa: E402
from plccheck.logo_data import PLACEHOLDER, RET_NEAR_MISSES  # noqa: E402

HEAD = "LOGO 0BA8\nBASE 230RCE\n"


def lg(text: str) -> list[tuple[str, str, int | None]]:
    """(severity, message, line) of every LG005 and LG007 finding; the other rules' findings on these one-block fixtures are not the subject."""
    return [(f.severity, f.message, f.line) for f in raw_check_logo(HEAD + text) if f.code in ("LG005", "LG007")]


def severities(text: str) -> list[str]:
    return [severity for severity, _, _ in lg(text)]


class KeysOfAFunctionWithoutAList(unittest.TestCase):
    # The manuals' own parameter names ([S] section 4.4, the "Parameters" cell of each function): hours counter MI and OT, PI controller SP,
    # Max/Min Mode, average value St and Sn.
    OWN_NAMES = ("HOURS_COUNTER I1 I2 I3 ; MI=100 ; OT=0", "PI_CONTROLLER I1 I2 I3 ; SP=500", "MAX_MIN I1 I2 I3 ; Mode=1",
                 "AVERAGE I1 I2 I3 ; St=1 ; Sn=10", "PULSE_RELAY I1 I2 I3 ; ret=on ; Anything=1")

    def test_the_manuals_own_parameter_names_draw_nothing(self):
        for block in self.OWN_NAMES:
            with self.subTest(block=block):
                self.assertEqual(lg(f"B1 {block}\nQ1 = B1\n"), [])

    def test_a_near_miss_of_ret_warns_and_says_what_to_write(self):
        for key in ("rem", "REM", "retain", "retentive", "retention", "r"):
            with self.subTest(key=key):
                found = lg(f"B1 PULSE_RELAY I1 I2 ; {key}=on\nQ1 = B1\n")
                self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])
                self.assertIn("ret=on or ret=off", found[0][1])
                self.assertIn(f"'{key.lower()}'", found[0][1])

    def test_a_bare_word_is_not_key_value_and_a_time_key_is_still_read(self):
        found = lg("B1 PULSE_RELAY I1 I2 ; foo\nQ1 = B1\n")
        self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])
        self.assertIn("not key=value", found[0][1])
        for block in ("STAIRWAY_SWITCH I1 ; T=banana", "HOURS_COUNTER I1 I2 I3 ; T=banana"):  # no key list, but a time is a time
            with self.subTest(block=block):
                self.assertEqual(severities(f"B1 {block}\nQ1 = B1\n"), ["error"])
        self.assertEqual(lg("B1 STAIRWAY_SWITCH I1 ; T=5s\nQ1 = B1\n"), [])  # control


class KeysOfAFunctionWithAList(unittest.TestCase):
    def test_an_unknown_key_lists_this_functions_keys_not_the_global_union(self):
        found = lg("B1 UPDOWN_COUNTER I1 I2 ; zzz=1\nQ1 = B1\n")
        self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])
        self.assertIn("'zzz' is not a parameter of UPDOWN_COUNTER (it takes: On, Off, StartVal, ret)", found[0][1])
        self.assertNotIn("gain", found[0][1])
        self.assertIn("(it takes: T, ret)", lg("B1 ON_DELAY I1 ; T=5s ; rem=on\nQ1 = B1\n")[0][1])

    def test_a_function_that_takes_only_ret_says_it_takes_no_such_key(self):
        found = lg("B1 AND I1 X ; T=5s\nQ1 = B1\n")
        self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])
        self.assertIn("AND takes no 't'", found[0][1])
        self.assertIn("only ret", found[0][1])
        self.assertEqual(lg("B1 AND I1 X ; ret=off\nQ1 = B1\n"), [])  # control

    def test_a_valid_key_of_another_function_warns_here(self):
        self.assertEqual(severities("B1 ASYNC_PULSE I1 X ; T=5s\nQ1 = B1\n"), ["warning"])  # TH and TL, not T


class PlaceholderForAValueNotKnownYet(unittest.TestCase):
    """`T=?`: a transcription of a program whose parameter cannot be read. A warning per placeholder, never an error."""

    def test_a_timer_without_its_time_needs_the_placeholder_to_pass(self):
        self.assertEqual(severities("B1 ON_DELAY I1 ; ret=off\nQ1 = B1\n"), ["error"])  # control: no T at all is still an error
        found = lg("B1 ON_DELAY I1 ; T=?\nQ1 = B1\n")
        self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])
        self.assertIn("B1", found[0][1])
        self.assertIn("'t'", found[0][1])
        self.assertIn("value not known yet", found[0][1])

    def test_each_time_of_the_on_off_delay_counts_and_warns_once(self):
        self.assertEqual(severities("B1 ONOFF_DELAY I1 ; TH=? ; TL=?\nQ1 = B1\n"), ["warning", "warning"])
        self.assertEqual(severities("B1 ONOFF_DELAY I1 ; TH=? ; TL=1s\nQ1 = B1\n"), ["warning"])
        self.assertEqual(severities("B1 ONOFF_DELAY I1 ; TH=?\nQ1 = B1\n"), ["warning", "error"])  # TL is missing, not unknown

    def test_it_is_accepted_for_any_parameter_of_any_function(self):
        for block, keys in (("UPDOWN_COUNTER I1 I2", ("On", "Off", "StartVal")), ("AI_AMPLIFIER I1", ("gain", "offset")), ("PWM I1 I2", ("gain", "offset", "T"))):
            with self.subTest(block=block):
                fields = " ; ".join(f"{key}=?" for key in keys)
                self.assertEqual(severities(f"B1 {block} ; {fields}\nQ1 = B1\n"), ["warning"] * len(keys))
        self.assertEqual(severities("B1 HOURS_COUNTER I1 I2 I3 ; MI=?\nQ1 = B1\n"), ["warning"])  # the manual's own name for a parameter, also unknown yet

    def test_the_spaced_form_is_read_too(self):
        self.assertEqual(severities("B1 ON_DELAY I1 ; T = ?\nQ1 = B1\n"), ["warning"])

    def test_an_unknown_key_with_the_placeholder_warns_once(self):
        found = lg("B1 ON_DELAY I1 ; T=5s ; foo=?\nQ1 = B1\n")
        self.assertEqual(len(found), 1)
        self.assertIn("'foo' is not a parameter of ON_DELAY", found[0][1])  # the key itself is the finding, the placeholder adds none
        found = lg("B1 AND I1 X ; T=?\nQ1 = B1\n")
        self.assertEqual(len(found), 1)
        self.assertIn("AND takes no 't'", found[0][1])

    def test_the_placeholder_is_not_a_time_and_a_repeated_key_is_still_an_error(self):
        for value in ("??", "?s", "5?", "B?"):
            with self.subTest(value=value):
                self.assertEqual(severities(f"B1 ON_DELAY I1 ; T={value}\nQ1 = B1\n"), ["error"])
        self.assertEqual(severities("B1 ON_DELAY I1 ; T=? ; T=?\nQ1 = B1\n"), ["warning", "error"])

    def test_the_retentive_setting_may_be_unknown_and_counts_as_off(self):
        found = lg("B1 UPDOWN_COUNTER I1 I2 ; ret=?\nQ1 = B1\n")
        self.assertEqual([(severity, line) for severity, _, line in found], [("warning", 3)])  # no LG005: the placeholder is not a wrong ret value
        self.assertIn("'ret'", found[0][1])
        self.assertIn("REM 0/250", logo_summary(HEAD + "B1 UPDOWN_COUNTER I1 I2 ; ret=?\nQ1 = B1\n"))
        self.assertIn("REM 5/250", logo_summary(HEAD + "B1 UPDOWN_COUNTER I1 I2 ; ret=on\nQ1 = B1\n"))  # control
        self.assertEqual(severities("B1 UPDOWN_COUNTER I1 I2 ; ret=maybe\nQ1 = B1\n"), ["error"])  # control: another value is still refused


class TheModuleDocstringExample(unittest.TestCase):
    def test_its_block_line_draws_no_finding(self):
        line = next(l for l in logo.__doc__.splitlines() if l.strip().startswith("B1 ")).split("#")[0]  # the header lines of the example are on the lines above it
        self.assertEqual([f.code for f in raw_check_logo("LOGO 0BA6\nBASE 230RC\n" + line + "\nQ1 = B1\n")], [])


class DocumentedInTheFormatReference(unittest.TestCase):
    DOC = (HERE.parent / "skills" / "siemens-logo" / "references" / "circuit-spec-format.md").read_text(encoding="utf-8")

    def test_each_near_miss_of_ret_and_the_placeholder_are_named(self):
        for key in RET_NEAR_MISSES:
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", self.DOC)
        self.assertIn(f"`{PLACEHOLDER}`", self.DOC)
        self.assertIn("`T=?`", self.DOC)


if __name__ == "__main__":
    unittest.main()
