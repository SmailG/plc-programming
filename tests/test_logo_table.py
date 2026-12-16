"""The function table in functions.md is what Claude reads and FUNCTIONS is what the checker uses: they must be the same table."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo_data import ALWAYS_RETENTIVE, FUNCTIONS  # noqa: E402

FUNCTIONS_MD = HERE.parent / "skills" / "siemens-logo" / "references" / "functions.md"


class FunctionTable(unittest.TestCase):
    ROW = re.compile(r"^\| `(\w+)` \|")

    @classmethod
    def rows(cls) -> dict[str, list[str]]:
        found = {}
        for line in (FUNCTIONS_MD).read_text(encoding="utf-8").splitlines():
            if cls.ROW.match(line):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                found[cells[0].strip("`")] = cells
        return found

    def test_every_cost_and_availability_cell_matches(self):
        rows = self.rows()
        self.assertEqual(sorted(rows), sorted(FUNCTIONS))
        for name, cells in rows.items():
            for gen, cell in zip(("0BA6", "0BA7", "0BA8"), cells[4:7]):
                with self.subTest(function=name, gen=gen):
                    if cell == "none":
                        self.assertNotIn(gen, FUNCTIONS[name])
                    elif cell == "?":
                        self.assertEqual(FUNCTIONS[name][gen], (None, 0))
                    else:
                        prog, _, rem = cell.partition("/")
                        self.assertEqual(FUNCTIONS[name][gen], (int(prog), int(rem or 0)))

    def test_the_always_retentive_functions_with_a_rem_cost_are_the_checkers(self):
        always = {name for name, cells in self.rows().items() if cells[3] == "always" and any("/" in c for c in cells[4:7])}
        self.assertEqual(always, ALWAYS_RETENTIVE)


if __name__ == "__main__":
    unittest.main()
