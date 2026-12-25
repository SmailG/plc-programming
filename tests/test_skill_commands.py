"""The script paths in the skills. Claude Code fills in `${CLAUDE_PLUGIN_ROOT}`, spelled exactly so, in the text of a SKILL.md and nowhere
in a reference file (docs: skills, Available string substitutions), so another spelling or place is a command that fails."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = re.compile(r'"PLUGIN/(scripts/\w+\.\w+)"')
SAYS_ITS_PATHS_ARE_RELATIVE = "lsc-reader.md"
COMMAND = re.compile(r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/(scripts/\w+\.py)"')


class SkillCommands(unittest.TestCase):
    def test_a_skill_names_a_script_that_exists_by_the_quoted_plugin_path(self):
        found = 0
        for path in sorted(ROOT.glob("skills/*/SKILL.md")):
            text = path.read_text(encoding="utf-8")
            scripts = COMMAND.findall(text)
            with self.subTest(path.parent.name):
                self.assertEqual(text.count("${CLAUDE_PLUGIN_ROOT"), len(scripts))
                self.assertEqual([name for name in scripts if not (ROOT / name).is_file()], [])
            found += len(scripts)
        self.assertGreater(found, 0)

    def test_a_reference_file_does_not_use_the_variable(self):
        files = sorted(ROOT.glob("skills/*/references/*.md"))
        self.assertTrue(files)
        self.assertEqual([path.name for path in files if "${CLAUDE_PLUGIN_ROOT" in path.read_text(encoding="utf-8")], [])

    def test_a_reference_file_names_a_script_that_exists_and_says_where_it_is(self):
        found = 0
        for path in sorted(ROOT.glob("skills/*/references/*.md")):
            text = path.read_text(encoding="utf-8")
            scripts = PLUGIN.findall(text)
            with self.subTest(path.name):
                self.assertEqual([name for name in scripts if not (ROOT / name).is_file()], [])
                if scripts:
                    self.assertIn("`PLUGIN`", text)
                if path.name != SAYS_ITS_PATHS_ARE_RELATIVE:
                    self.assertNotIn("python3 scripts/", text)
            found += len(scripts)
        self.assertGreater(found, 0)


if __name__ == "__main__":
    unittest.main()
