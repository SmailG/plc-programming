"""The script paths in the skills. Claude Code fills in `${CLAUDE_PLUGIN_ROOT}`, spelled exactly so, in the text of a SKILL.md and nowhere
in a reference file (docs: skills, Available string substitutions), so another spelling or place is a command that fails.

Every `python3 <something>.py` is a candidate, however it is spelled; the spelling is what is checked."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANDIDATE = re.compile(r'python3[ \t]+("[^"\n]*"|[^\s`]+)')
IN_A_SKILL = re.compile(r'"\$\{CLAUDE_PLUGIN_ROOT\}/(scripts/\w+\.py)"')
IN_A_REFERENCE = re.compile(r'"PLUGIN/(scripts/\w+\.py)"')
RELATIVE = re.compile(r"(scripts/\w+\.py)")
SAYS_ITS_PATHS_ARE_RELATIVE = "lsc-reader.md"


def body(path: Path) -> str:
    """The text without the front matter, whose `allowed-tools` holds a pattern and not a command."""
    text = path.read_text(encoding="utf-8")
    return text.split("\n---\n", 1)[1] if text.startswith("---\n") else text


def commands(text: str) -> list:
    return [word for word in CANDIDATE.findall(text) if ".py" in word]


class SkillCommands(unittest.TestCase):
    def assert_commands(self, path, wanted):
        found = commands(body(path))
        for word in found:
            with self.subTest(path.relative_to(ROOT).as_posix(), command=word):
                match = wanted.fullmatch(word)
                self.assertIsNotNone(match, "not spelled as %s" % wanted.pattern)
                self.assertTrue((ROOT / match.group(1)).is_file(), "no such script")
        return len(found)

    def test_a_skill_names_a_script_that_exists_by_the_quoted_plugin_path(self):
        self.assertGreater(sum(self.assert_commands(path, IN_A_SKILL) for path in sorted(ROOT.glob("skills/*/SKILL.md"))), 0)

    def test_a_reference_file_names_a_script_that_exists_and_says_where_it_is(self):
        total = 0
        for path in sorted(ROOT.glob("skills/*/references/*.md")):
            relative = path.name == SAYS_ITS_PATHS_ARE_RELATIVE
            count = self.assert_commands(path, RELATIVE if relative else IN_A_REFERENCE)
            with self.subTest(path.name):
                self.assertNotIn("${CLAUDE_PLUGIN_ROOT", body(path))
                if count and not relative:
                    self.assertIn("`PLUGIN`", body(path))
            total += count
        self.assertGreater(total, 0)

    def test_a_command_is_a_candidate_however_it_is_spelled(self):
        for word in ("scripts/a.py", '"${CLAUDE_PLUGN_ROOT}/scripts/a.py"', "PLUGIN/scripts/a.py", '"PLUGIN/scripts/missing-script.py"'):
            self.assertEqual(commands("run `python3 %s x`" % word), [word])


if __name__ == "__main__":
    unittest.main()
