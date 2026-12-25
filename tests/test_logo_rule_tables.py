"""The rule list is stated in circuit-spec-format.md, SKILL.md, validate/SKILL.md and the README: the same rules, and the wording points the same way.

The tables of functions, limits, bases and modules against the reference files are in test_logo_table.py.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo_data import GLOBAL_PARAMS  # noqa: E402

SKILL_DIR = HERE.parent / "skills" / "siemens-logo"
RULE_IDS = [f"LG{n:03d}" for n in range(1, 10)]


class RuleTables(unittest.TestCase):
    """The rule list is stated in circuit-spec-format.md, SKILL.md and the README: the same rules, and the wording points the same way."""

    @staticmethod
    def rows(path: Path) -> dict[str, str]:
        found = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\| (LG\d{3}) \|(.*)\|\s*$", line)
            if m:
                found[m.group(1)] = m.group(2)
        return found

    def test_the_format_doc_and_skill_md_have_every_rule_once(self):
        for path in (SKILL_DIR / "references" / "circuit-spec-format.md", SKILL_DIR / "SKILL.md"):
            with self.subTest(path=path.name):
                self.assertEqual(list(self.rows(path)), RULE_IDS)

    def test_the_validate_skill_lists_every_rule_and_the_totals_line(self):
        text = (HERE.parent / "skills" / "validate" / "SKILL.md").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if "`LG` LOGO!" in l)  # one bullet: the rule ids in backticks, in order
        self.assertEqual(re.findall(r"`(LG\d{3})`", line), RULE_IDS)
        self.assertIn("totals", line)

    def test_the_readme_names_every_rule(self):
        text = (HERE.parent / "README.md").read_text(encoding="utf-8")
        for rule in RULE_IDS:
            with self.subTest(rule=rule):
                self.assertRegex(text, rf"\({rule}[);]")

    def test_the_rules_with_a_newer_wording_agree_across_the_three_files(self):
        """Each phrase is in the format doc's row, SKILL.md's row and (for the README) its sentence: a rule changed in one file only fails here."""
        phrases = {"LG004": "data log", "LG005": "generation", "LG007": "B<n>", "LG009": "terminal"}
        doc = self.rows(SKILL_DIR / "references" / "circuit-spec-format.md")
        skill = self.rows(SKILL_DIR / "SKILL.md")
        readme = (HERE.parent / "README.md").read_text(encoding="utf-8")
        for rule, phrase in phrases.items():
            with self.subTest(rule=rule):
                self.assertIn(phrase.lower(), doc[rule].lower())
                self.assertIn(phrase.lower(), skill[rule].lower())
        self.assertIn("data log (LG004)", readme)
        self.assertIn("generation not covered (LG005)", readme)
        self.assertIn("(LG009)", readme)

    def test_the_template_names_only_keys_the_checker_reads(self):
        text = (SKILL_DIR / "assets" / "circuit-spec-template.logospec").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("# ONOFF_DELAY needs TH and TL. Other keys:"))
        keys = [k.strip() for k in line.split("Other keys:")[1].split("(")[0].split(",")]
        self.assertGreater(len(keys), 4)
        self.assertEqual(sorted(keys), sorted(set(GLOBAL_PARAMS) - {"T", "TH", "TL"}))


if __name__ == "__main__":
    unittest.main()
