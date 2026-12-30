"""The edition for Anthropic's directory: no hooks, nothing missing, and within the directory's file rules.

The rules are from https://claude.com/docs/plugins/pre-submission-checklist (read 2026-12-30).
"""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "directory"))

from build import build  # noqa: E402

LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
FENCE = re.compile(r"^```.*?^```", re.M | re.S)


class DirectoryEdition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp)
        cls.out = cls.tmp / "edition"
        cls.paths = build(cls.out)
        cls.manifest = json.loads((cls.out / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))

    def test_nothing_in_it_can_run_by_itself(self):
        self.assertEqual([p for p in self.paths if "hooks" in p or p.endswith(".mcp.json")], [])
        self.assertFalse({"hooks", "mcpServers", "lspServers"} & set(self.manifest))
        for path in [*self.out.glob("skills/*/SKILL.md"), *self.out.glob("agents/*.md")]:
            front = path.read_text(encoding="utf-8").split("---", 2)[1]
            self.assertNotRegex(front, r"(?m)^(hooks|mcpServers):", path.name)

    def test_it_has_every_skill_agent_and_script(self):
        tracked = subprocess.run(["git", "ls-files", "skills", "agents", "scripts"], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout.split("\n")
        self.assertEqual({p for p in tracked if p} - set(self.paths), set())
        self.assertGreater(len(self.paths), 50)

    def test_every_relative_link_stays_inside_and_resolves(self):
        checked = 0
        for path in self.out.rglob("*.md"):
            for target in LINK.findall(FENCE.sub("", path.read_text(encoding="utf-8"))):
                if re.match(r"[a-z]+:", target):
                    continue
                checked += 1
                full = (path.parent / target).resolve()
                self.assertTrue(full.is_relative_to(self.out.resolve()) and full.exists(), f"{path.name}: {target}")
        self.assertGreater(checked, 50)

    def test_files_are_within_the_sizes_that_need_no_reviewer(self):
        files = [p for p in self.out.rglob("*") if p.is_file()]
        self.assertLessEqual(len(files), 512)
        for path in files:
            if path.suffix == ".png":
                continue
            self.assertLess(path.stat().st_size, 256 * 1024, path.name)
            path.read_bytes().decode("utf-8")  # text only

    def test_icon_is_a_square_png_of_an_accepted_size(self):
        data = (self.out / self.manifest["icon"]).read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual(width, height)
        self.assertTrue(512 <= width <= 2048, width)
        self.assertLess(len(data), 2 * 1024 * 1024)

    def test_validator_runs_from_the_edition(self):
        script = str(self.out / "scripts/plc_validate.py")
        good, bad = self.tmp / "good.st", self.tmp / "bad.st"
        good.write_text("FUNCTION_BLOCK FB_A\nVAR\n  x : BOOL;\nEND_VAR\nx := TRUE;\nEND_FUNCTION_BLOCK\n", encoding="utf-8")
        bad.write_text("FUNCTION_BLOCK FB_A\nVAR\n  x : BOOL;\nEND_VAR\nIF x THEN\n  x := FALSE;\nEND_FUNCTION_BLOCK\n", encoding="utf-8")
        self.assertEqual(subprocess.run([sys.executable, script, str(good)], capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run([sys.executable, script, str(bad)], capture_output=True).returncode, 0)

    def test_a_folder_with_files_in_it_is_refused(self):
        with self.assertRaises(SystemExit):
            build(self.out)


if __name__ == "__main__":
    unittest.main()
