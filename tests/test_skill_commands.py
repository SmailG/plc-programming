"""The script paths in the skills. Claude Code fills in `${CLAUDE_PLUGIN_ROOT}`, spelled exactly so, in the text of a SKILL.md and nowhere
in a reference file (docs: skills, Available string substitutions), so another spelling or place is a command that fails.

A Python interpreter followed by a word with `.py` in it is a candidate, with or without options, and its spelling is what is checked.
Apart from that, every `scripts/<name>` a skill mentions must exist."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
CANDIDATE = re.compile(r'(?<![\w./-])(?:python[0-9.]*|py)(?=[ \t\\])(?:[ \t]+-\S+|[ \t]*\\\n)*[ \t]*((?:"[^"\n]*"|[^\s`"])+)')
MENTION = re.compile(r"scripts/([\w-]+\.(?:py|ps1))")
IN_A_SKILL = re.compile(r'"\$\{CLAUDE_PLUGIN_ROOT\}/(scripts/\w+\.py)"')
IN_A_REFERENCE = re.compile(r'"PLUGIN/(scripts/\w+\.py)"')
RELATIVE = re.compile(r"(scripts/\w+\.py)")
SAYS_ITS_PATHS_ARE_RELATIVE = "lsc-reader.md"


def body(path: Path) -> str:
    """The text without the front matter, whose `allowed-tools` holds a pattern and not a command."""
    text = path.read_text(encoding="utf-8")
    return text.split("\n---\n", 1)[1] if text.startswith("---\n") else text


def commands(text: str) -> List[str]:
    return [word for word in CANDIDATE.findall(text) if ".py" in word]


def problem(word: str, wanted: "re.Pattern[str]") -> Optional[str]:
    match = wanted.fullmatch(word)
    if match is None:
        return "not spelled as " + wanted.pattern
    return None if (ROOT / match.group(1)).is_file() else "no such script"


def missing(text: str) -> List[str]:
    return [name for name in MENTION.findall(text) if not (ROOT / "scripts" / name).is_file()]


class SkillCommands(unittest.TestCase):
    def assert_commands(self, path, wanted):
        text = body(path)
        found = commands(text)
        with self.subTest(path.relative_to(ROOT).as_posix()):
            self.assertEqual([(word, problem(word, wanted)) for word in found if problem(word, wanted)], [])
            self.assertEqual(missing(text), [])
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

    def test_a_command_is_a_candidate_however_it_is_written(self):
        right = '"${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py"'
        for start in ("python3 ", "python3 -B ", "python ", "py -3 ", "python3.12 -I -B ", "python3 \\\n", "python3 -B \\\n  "):
            with self.subTest(start):
                self.assertEqual(commands("run `%s%s x`" % (start, right)), [right])

    def test_another_spelling_or_a_missing_script_is_a_problem(self):
        self.assertIsNone(problem('"${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py"', IN_A_SKILL))
        for word in ("scripts/plc_validate.py", "${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py", '"${CLAUDE_PLUGN_ROOT}/scripts/plc_validate.py"',
                     '"${CLAUDE_PLUGIN_ROOT}"/scripts/plc_validate.py', 'x"${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py"',
                     '"${CLAUDE_PLUGIN_ROOT}/scripts/no_such.py"'):
            with self.subTest(word):
                self.assertEqual(commands("python3 " + word), [word])
                self.assertIsNotNone(problem(word, IN_A_SKILL))
        self.assertEqual(missing('run "PLUGIN/scripts/no_such.py" or scripts/no_such.ps1, not scripts/plc_validate.py'), ["no_such.py", "no_such.ps1"])


if __name__ == "__main__":
    unittest.main()
