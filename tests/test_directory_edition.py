"""The edition for Anthropic's directory: no hooks, nothing missing, and within the directory's file rules.

The file rules are from https://claude.com/docs/plugins/pre-submission-checklist (read 2026-12-30),
the icon's from the advice that `claude plugin validate` 2.1.358 prints when a plugin has none.
"""

from __future__ import annotations

import json
import os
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
# A path in backticks. It may be relative to the plugin, the file, or the skill that the sentence names.
CODE_PATH = re.compile(r"`((?:agents|assets|docs|evals|hooks|references|scripts|skills|tests)/[^`\s*<>]+)`")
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
        self.assertLessEqual(set(self.manifest), {
            "$schema", "name", "version", "description", "author", "homepage", "repository", "license",
            "keywords", "icon", "documentationUrl", "supportUrl"}, "a new key may declare something that runs")
        for path in [*self.out.glob("skills/*/SKILL.md"), *self.out.glob("agents/*.md")]:
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text.split("---", 2)[1], r"(?m)^(hooks|mcpServers):", str(path))
            self.assertNotRegex(text, r"!`|(?m:^```!)", f"{path} runs a command when it loads")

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

    def test_every_path_in_backticks_exists(self):
        bases = [self.out, *self.out.glob("skills/*")]
        found = [(path, target) for path in self.out.rglob("*.md")
                 for target in CODE_PATH.findall(path.read_text(encoding="utf-8"))]
        self.assertGreater(len(found), 5)
        for path, target in found:
            self.assertTrue(any((base / target).exists() for base in [*bases, path.parent]), f"{path.name}: {target}")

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


@unittest.skipIf(os.name == "nt", "CI publishes from Linux")
class Publish(unittest.TestCase):
    """publish.sh against a local bare repository standing in for GitHub."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for who in ("AUTHOR", "COMMITTER"):
            self.env.update({f"GIT_{who}_NAME": "t", f"GIT_{who}_EMAIL": "t@example.com"})
        self.remote, self.work = self.tmp / "remote.git", self.tmp / "work"
        self.git(self.tmp, "init", "-q", "--bare", str(self.remote))
        self.work.mkdir()
        listed = subprocess.run(["git", "ls-files", "-z", "--", "tools/directory", ".claude-plugin", "LICENSE", "agents",
                                 "skills/validate", "scripts/plc_validate.py"], cwd=ROOT, capture_output=True, check=True)
        for rel in filter(None, listed.stdout.decode().split("\0")):
            (self.work / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, self.work / rel)
        self.git(self.work, "init", "-q", "-b", "main")
        self.git(self.work, "remote", "add", "origin", str(self.remote))
        self.old = self.commit("one")

    def git(self, where, *args):
        return subprocess.run(["git", *args], cwd=where, env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, licence):
        (self.work / "LICENSE").write_text(licence, encoding="utf-8")
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-q", "-m", licence)
        self.git(self.work, "push", "-q", "origin", "main")
        return self.git(self.work, "rev-parse", "HEAD")

    def publish(self):
        r = subprocess.run(["bash", "tools/directory/publish.sh"], cwd=self.work, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def published(self):
        return self.git(self.remote, "show", "directory:LICENSE"), int(self.git(self.remote, "rev-list", "--count", "directory"))

    def test_it_publishes_a_change_once_and_never_an_older_commit(self):
        self.publish()
        self.assertEqual(self.published(), ("one", 1))
        self.assertIn("up to date", self.publish())
        self.commit("two")
        self.publish()
        self.assertEqual(self.published(), ("two", 2))
        self.git(self.work, "checkout", "-q", self.old)
        self.assertIn("skipped", self.publish())
        self.assertEqual(self.published(), ("two", 2))


if __name__ == "__main__":
    unittest.main()
