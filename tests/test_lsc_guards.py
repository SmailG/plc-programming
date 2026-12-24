"""Each guard of the converter on the input it exists for: a hostile or odd (synthetic) stream, and what must come out or be refused.

The streams are built in lsc_circuit_synth.py from invented layouts; no Soft Comfort file or bytes from one are used.
"""

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_model import LscUnsupported, clean_text, safe_text  # noqa: E402
from lscstream.circuit_params import RAW_DEPTH, RAW_ENTRIES, RAW_NODES, format_time, raw_values, time_millis  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from lsc_synth import SC_SERIALIZABLE, SC_WRITE_METHOD, Enc  # noqa: E402

from lsc_circuit_synth import (  # noqa: E402
    BLOCK, HASHTABLE, STR, Arr, B, Cls, Graph, In, Inst, amplifier, circuit_bytes, named, PKG, timer, relay_parameter,
)


def read(blocks, **kw):
    return extract_circuit(parse_stream(circuit_bytes(blocks, **kw)))


def inp(number=1):
    return B("InputBlock", number, prefix="I")


def refused(test, blocks, message, **kw):
    with test.assertRaises(LscUnsupported) as caught:
        read(blocks, **kw)
    test.assertIn(message, str(caught.exception))


def one_object(instance):
    enc = Enc().header(8, 2, 100, 0)
    Graph(enc).ref_or_write(instance)
    return parse_stream(enc.bytes())


class Refusals(unittest.TestCase):
    def test_a_file_with_no_wiring_diagram_is_refused_not_crashed_on(self):
        stream = one_object(Inst(Cls("demo.Thing")))
        with self.assertRaises(LscUnsupported) as caught:
            extract_circuit(stream)
        self.assertIn("no circuit", str(caught.exception))

    def test_a_block_list_whose_array_is_not_an_array_is_a_named_error(self):
        enc = Enc().header(8, 2, 100, 0)
        hardware = Inst(named(PKG + "hardware.Logo8", [], None))
        from lsc_circuit_synth import VECTOR, WIRING, DRAWING, NAMES, COMMENTS
        vector = Inst(VECTOR, elementCount=2, elementData="not an array")
        diagram = Inst(WIRING, fHardware=hardware, fBlockVector=vector)
        Graph(enc).ref_or_write(Inst(DRAWING, fWiringDiagram=diagram))
        with self.assertRaises(LscError) as caught:
            extract_circuit(parse_stream(enc.bytes()))
        self.assertIn("not a readable list", str(caught.exception))

    def test_something_that_is_not_a_block_in_the_block_list(self):
        class Junk:
            inst = "junk"
        with self.assertRaises(LscUnsupported) as caught:
            read([inp(), Junk()])
        self.assertIn("something that is not a block", str(caught.exception))

    def test_a_block_number_stored_as_a_boolean_is_refused(self):
        block = B("NotBlock", 1)
        block.inst.cls = Cls(block.inst.cls.name, [("Z", "fBlockNumber", None)], BLOCK)
        refused(self, [block], "block number the spec cannot write")

    def test_two_inputs_with_the_same_name_on_a_block(self):
        i1 = inp()
        refused(self, [i1, B("AndBlock", 1, [In("1", i1), In("1", i1)])], "two inputs named '1'")

    def test_an_output_with_two_inputs(self):
        i1 = inp()
        refused(self, [i1, B("OutputBlock", 1, [In("1", i1), In("2", i1)], prefix="Q")], "has 2 inputs, expected one")

    def test_a_parameter_taken_from_something_that_is_not_a_block(self):
        source = B("AnalogInputBlock", 1, prefix="AI")
        source.out.values["fOwner"] = None
        block = B("OnDelayBlock", 2, [In("Trg"), In("T", link=("T", source)), In("Par", param=timer("HighResolutionSeconds", 1000))])
        refused(self, [block], "reads from something that is not a block")

    def test_a_parameter_link_that_reads_nothing_is_not_a_link(self):
        block = B("OnDelayBlock", 2, [In("Trg"), In("T", link=("T", None)), In("Par", param=timer("HighResolutionSeconds", 1000))])
        circuit = read([block])
        self.assertEqual(circuit.blocks[2].params, {"T": "1.00s"})
        self.assertEqual(circuit.blocks[2].unknowns, 0)


class Connectors(unittest.TestCase):
    def test_a_network_input_with_a_parameter_is_a_parameter_pin_not_a_terminal(self):
        # the corpus holds NetworkInBlockConnector pins whose fParameter is set: the rule is the non-null fParameter, not the class
        i1 = inp()
        block = B("NotBlock", 1, [In("1", i1), In("P", param=relay_parameter())])
        self.assertEqual(list(read([i1, block]).blocks[1].pins), ["1"])

    def test_a_negated_open_input_stays_negated_in_the_spec(self):
        block = B("MessageBlock", 1, [In("En", neg=True)])
        self.assertIn("B1 MESSAGE !X", write_logospec(read([block]), "t.lsc"))


class Text(unittest.TestCase):
    def test_a_title_cannot_end_its_line_and_start_another(self):
        i1 = inp()
        circuit = read([i1, B("NotBlock", 1, [In("1", i1)], title="x\nB9 AND I1 B8 AND I1")])
        self.assertEqual(circuit.blocks[1].title, "x B9 AND I1 B8 AND I1")
        self.assertEqual(sorted(circuit.blocks), [1])

    def test_a_terminal_name_is_one_line_without_a_comment_mark(self):
        circuit = read([inp()], names={"I1": "a\nI2 b # c"})
        self.assertEqual(circuit.ios, {"I1": "a I2 b _ c"})

    def test_a_name_for_something_that_is_not_a_terminal_is_dropped(self):
        circuit = read([inp()], names={"Foo bar": "x", "I1": "ok"})
        self.assertEqual(circuit.ios, {"I1": "ok"})

    def test_a_blank_comment_is_not_a_note_and_a_comment_is_one_line(self):
        i1 = inp()
        block = B("NotBlock", 1, [In("1", i1)])
        circuit = read([i1, block], comments={"B1": "   ", "I1": "a\nb"})
        self.assertEqual(circuit.blocks[1].notes, [])
        self.assertEqual(circuit.terminal_comments, {"I1": "a b"})
        circuit = read([i1, block], comments={"B1": "x\ny"})
        self.assertEqual(circuit.blocks[1].notes, ['file text, comment: "x y"'])

    def test_the_spec_text_has_no_line_a_file_string_could_add(self):
        i1 = inp()
        text = write_logospec(read([i1, B("NotBlock", 1, [In("1", i1)], title="t\nB9 AND I1")], names={"I1": "n\nB8 AND I1"},
                                   comments={"B1": "c\nB7 AND I1", "I1": "d\nB6 AND I1"}), "t.lsc")
        code = [line for line in text.splitlines() if not line.startswith("#")]
        self.assertEqual([line.split(" ")[0] for line in code], ["LOGO", "IO", "B1"])

    def test_safe_text_escapes_what_a_terminal_would_act_on_and_shortens(self):
        self.assertEqual(safe_text("a\nb\x1b[1m"), "a\\nb\\x1b[1m")
        self.assertEqual(safe_text("x" * 100, 10), "x" * 7 + "...")
        self.assertEqual(safe_text("x" * 10, 10), "x" * 10)

    def test_clean_text_blanks_unprintables_collapses_blanks_and_shortens(self):
        self.assertEqual(clean_text(" a\n\tb\x00  c "), "a b c")
        self.assertEqual(clean_text("é ü"), "é ü")
        self.assertEqual(clean_text("y" * 100, 10), "y" * 7 + "...")


class Hashtables(unittest.TestCase):
    def table_with_a_subclass_annotation(self):
        sub = Cls("demo.SubTable", [], HASHTABLE, SC_SERIALIZABLE | SC_WRITE_METHOD)
        table = Inst(sub, loadFactor=0.75, threshold=8)
        table.annotation = {"java.util.Hashtable": [struct.pack(">ii", 11, 1), "I1", "start"], "demo.SubTable": ["I2", "stray"]}
        return table

    def test_only_the_hashtable_levels_own_pairs_are_read(self):
        from lscstream.circuit_comments import hashtable
        stream = one_object(Inst(named("demo.Manager", [("L", "fHashtable", "Ljava/util/Hashtable;")]), fHashtable=self.table_with_a_subclass_annotation()))
        self.assertEqual(hashtable(stream.items[-1]), {"I1": "start"})

    def test_a_key_that_is_not_a_string_is_skipped_not_fatal(self):
        stray = Inst(Cls("demo.Key"))
        names = Inst(HASHTABLE, loadFactor=0.75, threshold=8)
        names.annotation = [struct.pack(">ii", 11, 2), stray, "x", "I1", "start"]
        from lsc_circuit_synth import DRAWING, NAMES, WIRING, VECTOR
        diagram = Inst(WIRING, fHardware=Inst(named(PKG + "hardware.Logo8", [], None)), fBlockVector=Inst(VECTOR, elementCount=0, elementData=Arr("[Ljava/lang/Object;", [])))
        enc = Enc().header(8, 2, 100, 0)
        Graph(enc).ref_or_write(Inst(DRAWING, fWiringDiagram=diagram, fInputNamesManager=Inst(NAMES, fHashtable=names)))
        self.assertEqual(extract_circuit(parse_stream(enc.bytes())).ios, {"I1": "start"})


class Parameters(unittest.TestCase):
    def test_a_negative_or_boolean_time_is_not_a_time(self):
        self.assertIsNone(format_time("HighResolutionSeconds", -10))
        self.assertIsNone(format_time("HighResolutionSeconds", True))
        self.assertIsNone(format_time("HighResolutionSeconds", False))
        self.assertIsNone(format_time("Minutes", -60000))
        self.assertIsNone(format_time("Hours", 3600000))

    def test_the_second_field_of_a_long_time_is_under_sixty(self):
        self.assertEqual(time_millis("5:59m"), 5 * 60_000 + 59_000)
        self.assertIsNone(time_millis("5:60m"))
        self.assertIsNone(time_millis("5:75h"))

    def test_seconds_read_dot_and_colon_as_hundredths(self):
        self.assertEqual([time_millis(w) for w in ("1.5s", "1.05s", "1:05s", "1.50s", "7s")], [1500, 1050, 1050, 1500, 7000])

    def test_a_taken_parameter_is_counted_as_unknown(self):
        source = B("AnalogInputBlock", 1, prefix="AI")
        block = B("OnDelayBlock", 2, [In("Trg"), In("Off", link=("Off", source)), In("Par", param=timer("HighResolutionSeconds", 1000))])
        self.assertEqual(read([source, block]).blocks[2].unknowns, 2)  # the link, and the time it may replace; `ret=off` is decoded

    def test_an_amplifier_whose_offset_is_not_a_number_is_a_placeholder(self):
        sensor = Cls(PKG + "dialog.comp.Measurement$Sensor0to10V", [("I", "fGain", None), ("L", "fOffset", STR)])
        from lsc_circuit_synth import AMPLIFIER_PARAMETER, MEASUREMENT
        parameter = Inst(AMPLIFIER_PARAMETER, fMeasurement=Inst(MEASUREMENT, fSensor=Inst(sensor, fGain=40, fOffset="x")))
        i1 = inp()
        block = read([i1, B("AmplifierBlock", 1, [In("Ax", i1), In("Par", param=parameter)])]).blocks[1]
        self.assertEqual(block.params, {"gain": "?", "offset": "?"})
        self.assertEqual(block.unknowns, 2)

    def test_a_gain_of_a_boolean_is_not_a_gain(self):
        from lscstream.circuit_params import format_gain
        self.assertIsNone(format_gain(True))
        self.assertEqual(format_gain(-75), "-0.75")


class RawValues(unittest.TestCase):
    """raw_values is bounded: entries, objects looked at, depth, and an object reached twice is listed once."""

    def node(self, **fields):
        cls = Cls("demo.Raw", [(("L", n, "Ljava/lang/Object;") if not isinstance(v, (int, str)) else (("I" if isinstance(v, int) else "L"), n, None if isinstance(v, int) else STR))
                              for n, v in fields.items()])
        return Inst(cls, **fields)

    def parsed(self, instance):
        return one_object(instance).items[-1]

    def test_no_more_than_the_entry_limit_is_listed(self):
        text = raw_values(self.parsed(self.node(**{"f%d" % k: k for k in range(RAW_ENTRIES + 5)})))
        self.assertEqual(len(text.split(", ")), RAW_ENTRIES)

    def test_nothing_deeper_than_the_depth_limit_is_listed(self):
        leaf = self.node(deep=1)
        chain = leaf
        for _ in range(RAW_DEPTH + 1):
            chain = self.node(child=chain)
        self.assertEqual(raw_values(self.parsed(chain)), "")
        shallow = leaf
        for _ in range(RAW_DEPTH):
            shallow = self.node(child=shallow)
        self.assertEqual(raw_values(self.parsed(shallow)), "child.child.child.deep=1")

    def test_only_the_first_objects_up_to_the_node_limit_are_looked_at(self):
        empties = [self.node() for _ in range(RAW_NODES + 30)]
        late = self.node(late=1)
        root = Cls("demo.Many", [("L", "f%d" % k, "Ljava/lang/Object;") for k in range(len(empties) + 1)])
        values = {"f%d" % k: obj for k, obj in enumerate(empties + [late])}
        self.assertEqual(raw_values(self.parsed(Inst(root, **values))), "")

    def test_an_object_reached_twice_is_listed_once(self):
        shared = self.node(v=7)
        root = Cls("demo.Twice", [("L", "a", "Ljava/lang/Object;"), ("L", "b", "Ljava/lang/Object;")])
        self.assertEqual(raw_values(self.parsed(Inst(root, a=shared, b=shared))), "a.v=7")


if __name__ == "__main__":
    unittest.main()
