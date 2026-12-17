"""LOGO! circuit spec checker: LG009, more inputs on a block line than the function has terminals.

The numbers are the terminals of the manuals' "Wiring" tables ([M] LOGO! manual 04/2011 section 4.4, [S] LOGO! 8 manual 06/2023 section 4.4) and
the gates' logic tables (section 4.2); the pin to the functions.md table is in test_logo_table.py. Every rule has an input it must catch and one it
must accept.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo  # noqa: E402

BASES = {"0BA6": "230RC", "0BA7": "230RCE", "0BA8": "230RCE"}
INPUTS = [f"I{n}" for n in range(1, 9)]


def head(gen: str = "0BA6") -> str:
    return f"LOGO {gen}\nBASE {BASES[gen]}\n"


def lg009(text: str) -> list[tuple[int, str]]:
    """(line, message) of every LG009 finding: the other rules' findings on these one-block fixtures (a missing T, an unread block) are not the subject."""
    return [(f.line, f.message) for f in check_logo(text) if f.code == "LG009"]


def block_with(function: str, count: int, gen: str = "0BA6") -> str:
    return head(gen) + f"B1 {function} {' '.join(INPUTS[:count])}\n"


class SurplusInputs(unittest.TestCase):
    # function, generation, the number of terminals in the manual
    MANUAL = (("AND", "0BA6", 4), ("NAND_EDGE", "0BA7", 4), ("NOR", "0BA8", 4), ("XOR", "0BA6", 2), ("NOT", "0BA8", 1),
              ("ON_DELAY", "0BA6", 1), ("OFF_DELAY", "0BA7", 2), ("PULSE_RELAY", "0BA6", 3), ("STOPWATCH", "0BA7", 3),
              ("HOURS_COUNTER", "0BA8", 3), ("AI_MUX", "0BA6", 3), ("PI_CONTROLLER", "0BA8", 3),
              ("MAX_MIN", "0BA7", 3), ("AVERAGE", "0BA8", 3), ("INT_TO_FLOAT", "0BA8", 1), ("LATCHING_RELAY", "0BA6", 2))

    def test_the_terminals_fit_and_one_more_does_not(self):
        for function, gen, terminals in self.MANUAL:
            with self.subTest(function=function, gen=gen):
                self.assertEqual(lg009(block_with(function, terminals, gen)), [])
                found = lg009(block_with(function, terminals + 1, gen))
                self.assertEqual([line for line, _ in found], [3])
                self.assertIn(f"B1: {function} has {terminals} input terminal", found[0][1])
                self.assertIn(f"{INPUTS[terminals]} has no terminal to land on", found[0][1])

    def test_a_function_without_input_terminals_takes_no_connection(self):
        for function, gen in (("WEEKLY_TIMER", "0BA6"), ("YEARLY_TIMER", "0BA7"), ("ASTRO_CLOCK", "0BA7"), ("FLOAT_TO_INT", "0BA8")):
            with self.subTest(function=function):
                self.assertEqual(lg009(head(gen) + f"B1 {function}\n"), [])
                self.assertEqual(lg009(head(gen) + f"B1 {function} X X\n"), [])  # a bare X reads as open
                found = lg009(head(gen) + f"B1 {function} I1\n")
                self.assertEqual(len(found), 1)
                self.assertIn("has no input terminal", found[0][1])

    def test_the_shift_register_has_a_reset_input_on_0ba8_only(self):
        # [M] section 4.4.27 (0BA6, 0BA7): In, Trg, Dir. [S] section 4.4.27 (0BA8): In, Trg, Dir, R.
        for gen, terminals in (("0BA6", 3), ("0BA7", 3), ("0BA8", 4)):
            with self.subTest(gen=gen):
                self.assertEqual(lg009(block_with("SHIFT_REGISTER", terminals, gen)), [])
                self.assertEqual(len(lg009(block_with("SHIFT_REGISTER", terminals + 1, gen))), 1)

    def test_fewer_inputs_than_terminals_are_fine(self):
        # An unused input has a default ([M] section 4.3.1, p. 150), so there is no minimum.
        for text in ("B1 AND I1\n", "B1 LATCHING_RELAY\n", "B1 OFF_DELAY\n", "B1 STOPWATCH I1\n"):
            with self.subTest(block=text):
                self.assertEqual(lg009(head("0BA7") + text), [])


def lg009_findings(text: str) -> list:
    return [f for f in check_logo(text) if f.code == "LG009"]


class MessageTextPriorityInput(unittest.TestCase):
    """[M] section 4.4.25, p. 233 and the Soft Comfort help (5.3.6.3, 5.3.6.4) list an input P on the message text; the LOGO! 8 manual 06/2023 does not.
    The sources disagree, so a second connection is a warning and a third an error."""

    def test_a_second_input_is_a_warning_on_every_generation_and_names_the_disagreement(self):
        for gen in ("0BA6", "0BA7", "0BA8"):
            with self.subTest(gen=gen):
                found = lg009_findings(block_with("MESSAGE", 2, gen))
                self.assertEqual([(f.severity, f.line) for f in found], [("warning", 3)])
                self.assertIn("disagree", found[0].message)
                self.assertIn("I2", found[0].message)
                self.assertIn("references/functions.md", found[0].message)

    def test_a_third_input_is_an_error_that_counts_the_disputed_terminal(self):
        for gen in ("0BA6", "0BA7", "0BA8"):
            with self.subTest(gen=gen):
                found = lg009_findings(block_with("MESSAGE", 3, gen))
                self.assertEqual([(f.severity, f.line) for f in found], [("error", 3)])  # one finding: the second input is not reported again
                self.assertIn("MESSAGE has 2 input terminals", found[0].message)
                self.assertIn("the last counted only because the sources disagree", found[0].message)
                self.assertIn("I3 has no terminal to land on", found[0].message)
                self.assertNotIn("I2", found[0].message)

    def test_the_position_decides_not_the_count(self):
        self.assertEqual(lg009(head() + "B1 MESSAGE I1 X\n"), [])  # an open second input is nothing
        found = lg009_findings(head() + "B1 MESSAGE I1 X I4\n")  # the connection is in the third place
        self.assertEqual([f.severity for f in found], ["error"])
        self.assertEqual(lg009_findings(head() + "B1 MESSAGE I1\n"), [])

    def test_no_other_function_gets_the_allowance(self):
        self.assertEqual([f.severity for f in lg009_findings(head() + "B1 NOT I1 I2\n")], ["error"])
        self.assertEqual([f.severity for f in lg009_findings(head() + "B1 SOFTKEY I1 I2\n")], ["error"])


class WhatCountsAsAnInput(unittest.TestCase):
    def test_a_bare_x_past_the_last_terminal_is_open_and_not_counted(self):
        self.assertEqual(lg009(head() + "B1 ON_DELAY I1 X X ; T=5s\n"), [])
        self.assertEqual(len(lg009(head() + "B1 ON_DELAY I1 X I2 ; T=5s\n")), 1)  # a connection after the X is a surplus input

    def test_a_lowercase_x_is_open_too(self):
        self.assertEqual(lg009(head() + "B1 ON_DELAY I1 x x ; T=5s\n"), [])

    def test_inverted_inputs_and_constants_count(self):
        self.assertEqual(len(lg009(head() + "B1 NOT I1 !I2\n")), 1)
        self.assertEqual(len(lg009(head() + "B1 NOT I1 Hi\n")), 1)
        self.assertEqual(len(lg009(head() + "B1 NOT I1 !X\n")), 1)

    def test_a_block_and_a_flag_count(self):
        self.assertEqual(len(lg009(head() + "B1 AND I1 I2\nB2 NOT B1 B1\nQ1 = B2\n")), 1)
        self.assertEqual(lg009(head() + "B1 AND I1 I2\nB2 NOT B1\nQ1 = B2\n"), [])  # control: the one input NOT has

    def test_a_word_that_is_no_connection_is_lg005_not_lg009(self):
        # A `;` forgotten before T=5s: the word is no connection; LG005 reports it and the count ignores it.
        found = check_logo(head() + "B1 ON_DELAY I1 T=5s\n")
        self.assertEqual([f.code for f in found if f.code in ("LG005", "LG009")], ["LG005"])

    def test_one_finding_per_block_naming_up_to_three_surplus_inputs(self):
        found = lg009(head() + "B1 ON_DELAY I1 I2 I3 I4 I5 I6 ; T=5s\n")
        self.assertEqual(len(found), 1)
        self.assertIn("I2, I3, I4 have no terminal", found[0][1])
        self.assertNotIn("I5", found[0][1])


class WhereTheRuleDoesNotApply(unittest.TestCase):
    def test_a_udf_has_no_known_terminal_count(self):
        self.assertEqual(lg009(head("0BA7") + "B1 UDF I1 I2 I3 I4 I5 I6\n"), [])

    def test_an_unknown_function_and_a_missing_header_leave_it_to_the_other_rules(self):
        self.assertEqual(lg009(head() + "B1 FLIPFLOP I1 I2 I3 I4 I5 I6\n"), [])
        self.assertEqual(lg009("BASE 230RC\nB1 AND I1 I2 I3 I4 I5 I6\n"), [])  # no LOGO line: no generation to count on

    def test_a_function_the_generation_lacks_is_lg004_only(self):
        found = check_logo(head("0BA6") + "B1 STOPWATCH I1 I2 I3 I4\n")
        self.assertEqual({f.code for f in found if f.code in ("LG004", "LG009")}, {"LG004"})

    def test_the_findings_are_errors(self):
        found = [f for f in check_logo(block_with("AND", 5)) if f.code == "LG009"]
        self.assertEqual([f.severity for f in found], ["error"])


if __name__ == "__main__":
    unittest.main()
