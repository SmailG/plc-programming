"""The parser's budget on stored values: what it counts, that the count is exact, and that it refuses before memory grows.

SYNTHETIC streams only. A parsed class level, field value, annotation item or array element costs a Python object, and a 100-class
chain with write methods costs about 180 times the bytes it is read from; a count of those cells, not of bytes, is what bounds memory.
The budget is lowered through the module constant so each test needs a few dozen cells.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import byte_reader, reader  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.errors import LscBudgetSpent, LscError  # noqa: E402
from lsc_synth import SC_SERIALIZABLE, SC_WRITE_METHOD, Enc  # noqa: E402

from test_lsc_hostile import OBJECT, failure  # noqa: E402


def level_chain(levels: int, instances: int) -> bytes:
    """`instances` objects of a class with `levels` classes in its chain, each writing only an end-of-annotation byte."""
    e = Enc().header()
    handles = e.chain([("demo.W%d" % i, [], SC_SERIALIZABLE | SC_WRITE_METHOD) for i in range(levels)])
    for index in range(instances):
        e.u8(OBJECT)
        e.ref(handles[0])
        e.handle()
        for _ in range(levels):
            e.end_block()
    return e.bytes()


def int_array(count: int) -> bytes:
    e = Enc().header()
    e.array(lambda en: en.classdesc("[I"), count)
    e.raw(b"\x00\x00\x00\x07" * count)
    return e.bytes()


def parsed_with(budget: int, data: bytes):
    with mock.patch.object(byte_reader, "MAX_CELLS", budget):
        return parse_stream(data)


def refused_with(test: unittest.TestCase, budget: int, data: bytes):
    with mock.patch.object(byte_reader, "MAX_CELLS", budget):
        return failure(test, data)


class Budget(unittest.TestCase):
    def assert_exact(self, data: bytes, cells: int):
        """The stream parses with a budget of `cells` and is refused with one less."""
        parsed_with(cells, data)
        error = refused_with(self, cells - 1, data)
        self.assertEqual(error.reason, "more than %d stored values (the parse budget)" % (cells - 1))

    def test_each_class_level_of_an_instance_and_each_top_level_item_is_a_cell(self):
        self.assert_exact(level_chain(10, 3), 2 + 3 * (10 + 1))  # the header block and the class chain are top-level items too

    def test_a_chain_of_write_method_classes_is_refused_long_before_its_memory_is_spent(self):
        data = level_chain(reader.MAX_CLASS_CHAIN - 1, 50)
        error = refused_with(self, 500, data)
        self.assertIn("stored values", error.reason)
        self.assertLess(error.offset, len(data) // 2)

    def test_each_element_of_a_primitive_array_is_a_cell(self):
        self.assert_exact(int_array(100), 2 + 100)

    def test_each_element_of_an_object_array_is_a_cell(self):
        e = Enc().header()
        e.array(lambda en: en.classdesc("[Ljava.lang.Object;"), 50)
        e.raw(b"\x70" * 50)
        self.assert_exact(e.bytes(), 2 + 50)

    def test_a_byte_array_is_one_cell_however_long(self):
        e = Enc().header()
        e.array(lambda en: en.classdesc("[B"), 5000)
        e.raw(b"\x00" * 5000)
        self.assert_exact(e.bytes(), 3)  # the header block, the array as an item, the array's one cell

    def test_each_field_value_of_an_instance_is_a_cell(self):
        e = Enc().header()
        e.u8(OBJECT)
        e.classdesc("demo.Wide", [("I", "f%d" % k, None) for k in range(30)])
        e.handle()
        e.raw(b"\x00" * 120)
        self.assert_exact(e.bytes(), 2 + 1 + 30 + 30)  # the declared fields count too

    def test_each_annotation_item_is_a_cell(self):
        e = Enc().header()
        e.u8(OBJECT)
        e.classdesc("demo.Logger", [], SC_SERIALIZABLE | SC_WRITE_METHOD)
        e.handle()
        for _ in range(20):
            e.block(b"ab")
        e.end_block()
        self.assert_exact(e.bytes(), 2 + 1 + 20)

    def test_each_declared_field_of_a_class_is_a_cell(self):
        e = Enc().header()
        e.u8(0x76)  # TC_CLASS
        e.classdesc("demo.Declared", [("I", "f%d" % k, None) for k in range(40)])
        e.handle()
        self.assert_exact(e.bytes(), 2 + 40)

    def test_the_cells_a_stream_used_are_reported(self):
        self.assertEqual(parse_stream(level_chain(10, 3)).cells, 35)

    def test_the_budget_is_well_above_what_a_real_circuit_needs_and_no_more(self):
        self.assertGreaterEqual(byte_reader.MAX_CELLS, 4 * 206_625)  # four times the cells of the largest sample file
        self.assertLessEqual(byte_reader.MAX_CELLS, 1_000_000)  # a stream that spends it costs seconds and hundreds of MB (starve.mnp, deep4.mnp)


class SharedBudget(unittest.TestCase):
    """The members of one zip share a budget: many small hostile members cost one budget, not one each."""

    def test_streams_parsed_with_one_budget_spend_it_together(self):
        data = level_chain(10, 3)  # 35 cells
        with mock.patch.object(byte_reader, "MAX_CELLS", 100):
            budget = byte_reader.CellBudget()
            self.assertEqual(parse_stream(data, budget).cells, 35)
            self.assertEqual(budget.remaining, 65)
            parse_stream(data, budget)
            self.assertEqual(budget.remaining, 30)
            with self.assertRaises(LscError) as caught:
                parse_stream(data, budget)
        self.assertIn("100 stored values", caught.exception.reason)
        self.assertEqual(budget.remaining, 0)

    def test_a_stream_that_meets_a_spent_shared_budget_says_the_projects_budget_is_spent_and_not_that_it_is_damaged(self):
        data = level_chain(10, 3)  # 35 cells
        with mock.patch.object(byte_reader, "MAX_CELLS", 100):
            budget = byte_reader.CellBudget()
            parse_stream(data, budget)
            parse_stream(data, budget)
            with self.assertRaises(LscBudgetSpent) as caught:
                parse_stream(data, budget)  # 30 left: this stream would have fitted a budget of its own
            parse_stream(data)  # and does
            with self.assertRaises(LscBudgetSpent):
                parse_stream(data, budget)  # nothing left at all
        self.assertEqual(caught.exception.reason, "the parse budget of the whole project (100 stored values, shared by its members) is spent; "
                                                  "this member was not read to its end")

    def test_a_stream_too_big_for_a_whole_budget_of_its_own_is_still_the_plain_error(self):
        data = level_chain(10, 3)
        with mock.patch.object(byte_reader, "MAX_CELLS", 34):
            for budget in (None, byte_reader.CellBudget()):
                with self.subTest(budget=budget), self.assertRaises(LscError) as caught:
                    parse_stream(data, budget)
                self.assertNotIsInstance(caught.exception, LscBudgetSpent)
                self.assertEqual(caught.exception.reason, "more than 34 stored values (the parse budget)")

    def test_what_a_stream_spent_before_it_failed_is_not_given_back(self):
        data = level_chain(10, 3)[:-9]  # truncated: damaged after most of its cells
        with mock.patch.object(byte_reader, "MAX_CELLS", 100):
            budget = byte_reader.CellBudget()
            with self.assertRaises(LscError):
                parse_stream(data, budget)
        self.assertLess(budget.remaining, 100)

    def test_a_stream_parsed_with_no_budget_gets_a_whole_one(self):
        with mock.patch.object(byte_reader, "MAX_CELLS", 40):
            self.assertEqual(parse_stream(level_chain(10, 3)).cells, 35)
            self.assertEqual(parse_stream(level_chain(10, 3)).cells, 35)


if __name__ == "__main__":
    unittest.main()
