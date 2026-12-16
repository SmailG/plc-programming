"""The tables in the reference files are what Claude reads and logo_data.py is what the checker uses: they must be the same tables.

functions.md against FUNCTIONS and ALWAYS_RETENTIVE; generations-and-hardware.md (generation table, base modules, expansion modules)
against MAX_BLOCKS, MAX_BYTES, MAX_REM, LIMITS, SHIFT_BITS, SHIFT_REGISTERS, BASES and MODULES.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo_data import (ALWAYS_RETENTIVE, BASES, FUNCTIONS, LIMITS, MAX_BLOCKS, MAX_BYTES, MAX_REM, MODULES, SHIFT_BITS,  # noqa: E402
                                SHIFT_REGISTERS)

REFERENCES = HERE.parent / "skills" / "siemens-logo" / "references"
FUNCTIONS_MD = REFERENCES / "functions.md"
HARDWARE_MD = REFERENCES / "generations-and-hardware.md"
GENERATIONS = ("0BA6", "0BA7", "0BA8")
MODULES_HEADING = "## Base and expansion modules the validator knows"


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


def section_tables(heading: str) -> list[list[list[str]]]:
    """The body rows (cells, without the header and the `---` line) of each table under a `## ` heading, in order."""
    lines = HARDWARE_MD.read_text(encoding="utf-8").splitlines()
    tables: list[list[list[str]]] = []
    current = None
    for line in lines[lines.index(heading) + 1:]:
        if line.startswith("## "):
            break
        if not line.startswith("|"):
            current = None
            continue
        if current is None:
            current = []
            tables.append(current)
        current.append([c.strip() for c in line.strip().strip("|").split("|")])
    return [table[2:] for table in tables]


class HardwareTables(unittest.TestCase):
    """Every cell of the hardware tables in generations-and-hardware.md is the checker's number."""

    @staticmethod
    def numbers(cell: str, pattern: str) -> tuple[int, ...]:
        m = re.search(pattern, cell)
        assert m, f"{pattern!r} not found in {cell!r}"
        return tuple(int(g) for g in m.groups())

    def generation_rows(self) -> dict[str, list[str]]:
        rows = {cells[0]: cells[1:4] for cells in section_tables("## Generation table")[0]}
        for label, cells in rows.items():  # "same" and "same counts" repeat the cell to the left
            for i in (1, 2):
                if cells[i].startswith("same"):
                    cells[i] = cells[i - 1]
        return rows

    def test_the_generation_table_has_every_row_the_checker_reads(self):
        self.assertEqual(sorted(self.generation_rows()), sorted([
            "Blocks", "Program bytes", "Program bytes the validator uses", "Retentive memory (REM)", "Digital flags", "Analog flags",
            "Open connectors", "Shift register bits", "I / AI / Q / AQ", "Cursor keys", "TD / TDE function keys",
            "Network I/O (NI, NAI, NQ, NAQ)", "Ethernet", "Programming", "Program card", "UDF, data log", "Text display"]))

    def test_blocks_bytes_and_rem(self):
        rows = self.generation_rows()
        for i, gen in enumerate(GENERATIONS):
            with self.subTest(gen=gen):
                self.assertEqual(self.numbers(rows["Blocks"][i], r"^(\d+)"), (MAX_BLOCKS[gen],))
                self.assertEqual(self.numbers(rows["Program bytes the validator uses"][i], r"^(\d+)"), (MAX_BYTES[gen],))
                self.assertEqual(self.numbers(rows["Retentive memory (REM)"][i], r"^(\d+)"), (MAX_REM,))

    def test_flags_open_connectors_cursor_and_function_keys(self):
        rows = self.generation_rows()
        for i, gen in enumerate(GENERATIONS):
            with self.subTest(gen=gen):
                self.assertEqual(self.numbers(rows["Digital flags"][i], r"^M1 to M(\d+)"), (LIMITS[gen]["M"],))
                self.assertEqual(self.numbers(rows["Analog flags"][i], r"^AM1 to AM(\d+)"), (LIMITS[gen]["AM"],))
                self.assertEqual(self.numbers(rows["Open connectors"][i], r"^X1 to X(\d+)"), (LIMITS[gen]["X"],))
                self.assertEqual(self.numbers(rows["Cursor keys"][i], r"^C1 to C(\d+)"), (LIMITS[gen]["C"],))
                self.assertEqual(self.numbers(rows["TD / TDE function keys"][i], r"^F1 to F(\d+)"), (LIMITS[gen]["F"],))

    def test_shift_register_bits_and_registers(self):
        for gen, cell in zip(GENERATIONS, self.generation_rows()["Shift register bits"]):
            with self.subTest(gen=gen):
                if cell.startswith("S1.1"):
                    registers, bits = self.numbers(cell, r"^S1\.1 to S(\d+)\.(\d+)")
                else:
                    registers, bits = 1, self.numbers(cell, r"^S1 to S(\d+)")[0]
                self.assertEqual((registers, bits), (SHIFT_REGISTERS[gen], SHIFT_BITS))

    def test_terminal_and_network_counts(self):
        rows = self.generation_rows()
        for i, gen in enumerate(GENERATIONS):
            with self.subTest(gen=gen):
                counts = self.numbers(rows["I / AI / Q / AQ"][i], r"I1-I(\d+), AI1-AI(\d+), Q1-Q(\d+), AQ1-AQ(\d+)")
                self.assertEqual(counts, tuple(LIMITS[gen][k] for k in ("I", "AI", "Q", "AQ")))
                cell = rows["Network I/O (NI, NAI, NQ, NAQ)"][i]
                network = (0, 0, 0, 0) if cell == "none" else self.numbers(cell, r"^(\d+) / (\d+) / (\d+) / (\d+)")
                self.assertEqual(network, tuple(LIMITS[gen][k] for k in ("NI", "NAI", "NQ", "NAQ")))

    def test_the_generation_table_pins_every_limit_the_checker_has(self):
        # Every key of LIMITS is read above; a key added to the data and not to the doc fails here.
        read = {"I", "AI", "Q", "AQ", "M", "AM", "C", "F", "X", "NI", "NAI", "NQ", "NAQ"}
        for gen in GENERATIONS:
            self.assertEqual(set(LIMITS[gen]), read)

    @staticmethod
    def names(cell: str) -> list[str]:
        return [re.sub(r"[\s_-]", "", name).upper() for name in cell.split(",")]

    def test_base_modules(self):
        expected = {}
        for cells in section_tables(MODULES_HEADING)[0]:
            gens, analog, supply = tuple(cells[1].replace(" ", "").split(",")), int(cells[2]), cells[3]
            for name in self.names(cells[0]):
                expected[name] = (gens, analog, supply)
        self.assertEqual(expected, BASES)

    def test_expansion_modules(self):
        expected = {}
        for cells in section_tables(MODULES_HEADING)[1]:
            counts = tuple(int(c) for c in cells[1:5])
            for name in self.names(cells[0]):
                expected[name] = counts + (cells[5], tuple(cells[6].replace(" ", "").split(",")))
        self.assertEqual(expected, MODULES)


if __name__ == "__main__":
    unittest.main()
