"""The converter's tables are the repo's tables: terminals against functions.md and logo_data.py, keys against PARAM_KEYS, retention against
the "Retentive" column. Like test_logo_table.py, so a row edited on one side fails here.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit_params import NOT_CARRIED, PARAM_KEYS  # noqa: E402
from lscstream.circuit_tables import (  # noqa: E402
    FUNCTION_OF_CLASS, GENERATION_OF_HARDWARE, RETENTIVE_FUNCTIONS, SOURCE_CLASSES, TARGET_CLASSES, TERMINALS, terminals,
)
from plccheck.logo_data import FUNCTIONS, GENERATIONS, PARAM_KEYS as CHECKER_KEYS, REQUIRED_TIMES, max_inputs  # noqa: E402

from test_logo_table import FunctionTable  # noqa: E402


def terminal_cell(cells):
    """The part of the "Inputs; parameters" cell before the first `;`, as a list of terminal names."""
    head = cells[2].split(";")[0].replace("(0BA8 only)", "").strip()
    return () if head == "none" else tuple(word.strip() for word in head.split(","))


class TerminalTable(unittest.TestCase):
    def test_every_function_has_the_terminals_functions_md_lists_in_the_same_order(self):
        rows = {name: cells for name, cells in FunctionTable.rows().items() if name != "UDF"}  # a UDF's terminals are its own: refused
        self.assertEqual(sorted(TERMINALS), sorted(rows))
        for name, cells in rows.items():
            with self.subTest(name):
                self.assertEqual(TERMINALS[name], terminal_cell(cells))

    def test_the_terminal_count_is_the_checkers_input_count_on_every_generation(self):
        for name in TERMINALS:
            for generation in GENERATIONS:
                limit = max_inputs(name, generation)
                if limit is not None:
                    with self.subTest((name, generation)):
                        self.assertEqual(len(terminals(name, generation)), limit)

    def test_only_the_shift_registers_reset_terminal_depends_on_the_generation(self):
        differing = {name for name in TERMINALS for gen in GENERATIONS if terminals(name, gen) != TERMINALS[name]}
        self.assertEqual(differing, {"SHIFT_REGISTER"})


class FunctionTables(unittest.TestCase):
    def test_every_mapped_function_is_one_the_checker_knows(self):
        self.assertLessEqual(set(FUNCTION_OF_CLASS.values()), set(FUNCTIONS))
        self.assertLessEqual(set(NOT_CARRIED), set(FUNCTIONS))

    def test_two_classes_never_map_to_one_function(self):
        values = list(FUNCTION_OF_CLASS.values())
        self.assertEqual(len(values), len(set(values)))

    def test_the_keys_to_write_are_the_checkers_keys_plus_the_required_times(self):
        for name, keys in PARAM_KEYS.items():
            with self.subTest(name):
                self.assertEqual(keys, CHECKER_KEYS.get(name) or REQUIRED_TIMES.get(name))
        for name, keys in CHECKER_KEYS.items():
            if keys:
                self.assertEqual(PARAM_KEYS[name], keys)
        for name, keys in REQUIRED_TIMES.items():
            self.assertIn(name, PARAM_KEYS)

    def test_the_functions_with_a_retentive_setting_are_the_option_rows_of_functions_md(self):
        options = {name for name, cells in FunctionTable.rows().items() if cells[3] == "option"}
        self.assertEqual(RETENTIVE_FUNCTIONS, options)

    def test_the_generations_the_hardware_maps_to_are_the_specs(self):
        self.assertLessEqual(set(GENERATION_OF_HARDWARE.values()), set(GENERATIONS))
        self.assertEqual(set(GENERATION_OF_HARDWARE.values()), set(GENERATIONS))

    def test_terminal_classes_use_the_prefix_the_spec_calls_the_kind(self):
        self.assertTrue(all(re.fullmatch(r"[A-Z]+", prefix) and kind == prefix for prefix, kind in SOURCE_CLASSES.values()))
        self.assertLessEqual(set(TARGET_CLASSES), set(SOURCE_CLASSES))


if __name__ == "__main__":
    unittest.main()
