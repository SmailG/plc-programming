"""The tables in the reference files are what Claude reads and logo_data.py is what the checker uses: they must be the same tables.

functions.md against FUNCTIONS, ALWAYS_RETENTIVE and MAX_INPUTS; generations-and-hardware.md (generation table, base modules, expansion modules)
against MAX_BLOCKS, MAX_BYTES, MAX_REM, LIMITS, SHIFT_BITS, SHIFT_REGISTERS, BASES and MODULES.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo_data import (ALWAYS_RETENTIVE, BASES, DISPUTED_INPUTS, FUNCTIONS, GLOBAL_PARAMS, LIMITS, MAX_BLOCKS, MAX_BYTES, MAX_INPUTS,  # noqa: E402
                                MAX_REM, MODULES, PARAM_KEYS, REQUIRED_TIMES, SHIFT_BITS, SHIFT_REGISTERS, max_inputs)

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


class ParameterTable(unittest.TestCase):
    """The parameter names the checker accepts per function are the ones functions.md lists in its "Inputs; parameters" column."""

    # Typed from the column (one entry per function whose cell names its parameters); "start value" is the key `StartVal`.
    DOCUMENTED = {
        "ON_DELAY": {"T"}, "OFF_DELAY": {"T"}, "RET_ON_DELAY": {"T"}, "WIPING_RELAY": {"T"},
        "ONOFF_DELAY": {"TH", "TL"}, "EDGE_WIPING_RELAY": {"TH", "TL"}, "ASYNC_PULSE": {"TH", "TL"}, "RANDOM_GENERATOR": {"TH", "TL"},
        "UPDOWN_COUNTER": {"On", "Off", "StartVal"}, "THRESHOLD_TRIGGER": {"On", "Off", "G_T"},
        "AI_THRESHOLD": {"gain", "offset", "On", "Off"}, "AI_COMPARATOR": {"gain", "offset", "On", "Off"},
        "AI_DIFFERENCE": {"gain", "offset", "On"}, "AI_WATCHDOG": {"gain", "offset"},
        "AI_AMPLIFIER": {"gain", "offset"}, "PWM": {"gain", "offset", "T"},
    }

    @staticmethod
    def words(cell: str) -> set[str]:
        return {w.lower() for w in re.findall(r"[A-Za-z_]+", cell)}

    def test_each_listed_key_is_in_the_functions_cell_and_nothing_else_is_listed(self):
        rows = FunctionTable.rows()
        listed = {name: set(keys) for name, keys in PARAM_KEYS.items() if keys}
        self.assertEqual(listed, self.DOCUMENTED)
        for name, keys in listed.items():
            for key in keys:
                with self.subTest(function=name, key=key):
                    self.assertIn(key.lower(), self.words(rows[name][2]))

    def test_functions_with_no_parameters_name_none_in_the_table(self):
        rows = FunctionTable.rows()
        for name, keys in PARAM_KEYS.items():
            if not keys:
                with self.subTest(function=name):
                    self.assertEqual(self.words(rows[name][2]) & {key.lower() for key in GLOBAL_PARAMS}, set(), rows[name][2])

    def test_the_required_times_are_the_ones_the_cell_gives(self):
        rows = FunctionTable.rows()
        self.assertEqual(sorted(REQUIRED_TIMES), sorted(["MULTI_SWITCH", "OFF_DELAY", "ON_DELAY", "ONOFF_DELAY", "RET_ON_DELAY",
                                                         "STAIRWAY_SWITCH", "WIPING_RELAY"]))
        for name, keys in REQUIRED_TIMES.items():
            for key in keys:
                with self.subTest(function=name, key=key):
                    self.assertIn(key.lower(), self.words(rows[name][2]))

    def test_the_global_names_cover_every_listed_key(self):
        self.assertLessEqual({key.lower() for keys in self.DOCUMENTED.values() for key in keys}, {key.lower() for key in GLOBAL_PARAMS})


class InputTerminals(unittest.TestCase):
    """The terminals before the first `;` of the "Inputs; parameters" cell are the checker's MAX_INPUTS, per generation."""

    ONLY = re.compile(r"^(.*?)\s*\((0BA\d) only\)$")

    @classmethod
    def terminals(cls, cell: str) -> list[tuple[str, tuple[str, ...]]]:
        """(terminal, generations it exists on) in order; "none" is no terminal."""
        head = cell.split(";")[0].strip()
        found = []
        for item in ([] if head == "none" else head.split(",")):
            m = cls.ONLY.match(item.strip())
            found.append((m.group(1), (m.group(2),)) if m else (item.strip(), GENERATIONS))
        return found

    def test_every_function_but_the_udf_has_a_count_and_nothing_else_has(self):
        self.assertEqual(sorted(MAX_INPUTS), sorted(set(FUNCTIONS) - {"UDF"}))
        self.assertTrue(FunctionTable.rows()["UDF"][2].startswith("depends"))  # a UDF's terminals depend on its contents: not counted

    def test_the_count_of_each_generation_is_the_number_of_terminals_listed(self):
        for name, cells in FunctionTable.rows().items():
            if name == "UDF":
                continue
            for gen in GENERATIONS:
                if gen not in FUNCTIONS[name]:
                    continue
                with self.subTest(function=name, gen=gen):
                    self.assertEqual(max_inputs(name, gen), len([t for t, gens in self.terminals(cells[2]) if gen in gens]), cells[2])

    def test_the_terminal_the_sources_disagree_on_is_named_in_the_function_table(self):
        # MAX_INPUTS keeps the count of the cell before its first `;` (En), so the disputed P is no silent second terminal: the cell says what the checker does with it.
        self.assertEqual(DISPUTED_INPUTS, {"MESSAGE": 1})
        for name in DISPUTED_INPUTS:
            with self.subTest(function=name):
                cell = FunctionTable.rows()[name][2]
                self.assertIn("LG009 warning", cell)
                self.assertIn("a third an error", cell)
                self.assertEqual(len(self.terminals(cell)), MAX_INPUTS[name])

    def test_the_shift_register_is_the_one_function_that_differs_between_generations(self):
        self.assertEqual(sorted(name for name, limit in MAX_INPUTS.items() if isinstance(limit, dict)), ["SHIFT_REGISTER"])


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
