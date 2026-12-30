#!/usr/bin/env python3
"""Build the edition of this plugin for Anthropic's plugin directory.

Usage: python3 tools/directory/build.py OUT_DIR     (OUT_DIR must be empty or not exist)

The directory refuses hooks from an organization that is not Verified, so this edition leaves them
out. Everything else is copied unchanged from the files git tracks; only the README is its own
(README.md beside this script). Never edit the output: change the source and build again.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = Path(__file__).resolve().parent / "README.md"
# An allowlist, so that a new file or folder stays out until someone decides that it belongs.
SHIPPED = (".claude-plugin/plugin.json", ".claude-plugin/icon.png", "LICENSE", "agents", "scripts", "skills")


def build(out: Path) -> list[str]:
    """Write the edition to `out` and return the paths in it."""
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    listed = subprocess.run(["git", "ls-files", "-z", "--", *SHIPPED], cwd=ROOT, capture_output=True, check=True)
    paths = [p for p in listed.stdout.decode("utf-8").split("\0") if p]
    for shipped in SHIPPED:
        if not any(p == shipped or p.startswith(shipped + "/") for p in paths):
            raise SystemExit(f"git tracks no file for {shipped}")
    for rel in paths:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    shutil.copyfile(README, out / "README.md")
    return [*paths, "README.md"]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(f"{len(build(Path(sys.argv[1])))} files in {sys.argv[1]}")
