"""A crafted LSC stream must not make the reader spin: CPU time grows about 4x when the input grows 4x.

Each test builds a SYNTHETIC stream whose size grows 4x and times `parse_stream` (or a query over the
result) with the repo's ratio helper. They guard shapes where a naive parser rescans: nesting, many
objects, many back references to one string, a long annotation, and instances of a class with the
deepest allowed superclass chain.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from linear_support import LinearTime  # noqa: E402
from lscstream import container, reader  # noqa: E402
from lscstream.container import classify, parse_stream  # noqa: E402
from lsc_synth import SC_SERIALIZABLE, SC_WRITE_METHOD, Enc  # noqa: E402
from test_lsc_zip import zip_with  # noqa: E402

OBJECT = 0x73
DEEPEST = reader.MAX_CLASS_CHAIN


def many_objects(n: int) -> bytes:
    e = Enc().header()
    desc = None
    for i in range(n):
        e.u8(OBJECT)
        if desc is None:
            desc = e.classdesc("demo.P", [("I", "a", None), ("L", "b", "Ljava/lang/String;")])
        else:
            e.ref(desc)
        e.handle()
        e.i32(i).null()
    return e.bytes()


def linked(n: int) -> bytes:
    e = Enc().header()
    desc = None
    for _ in range(n):
        e.u8(OBJECT)
        if desc is None:
            desc = e.classdesc("demo.Link", [("L", "next", "Ldemo/Link;")])
        else:
            e.ref(desc)
        e.handle()
    e.null()
    return e.bytes()


def refs_to_one_string(n: int) -> bytes:
    e = Enc().header()
    e.array(lambda en: en.classdesc("[Ljava.lang.String;"), n)
    first = e.string("shared")
    for _ in range(n - 1):
        e.ref(first)
    return e.bytes()


def long_annotation(n: int) -> bytes:
    e = Enc().header()
    e.u8(OBJECT).classdesc("demo.Log", [("I", "n", None)], SC_SERIALIZABLE | SC_WRITE_METHOD)
    e.handle()
    e.i32(0)
    for _ in range(n):
        e.block(b"ab")
    e.end_block()
    return e.bytes()


def deep_chain_instances(n: int) -> bytes:
    """`n` instances of a class that has the deepest allowed chain and writes one int."""
    e = Enc().header()
    e.u8(OBJECT)
    specs = [("demo.L%d" % i, [("I", "v", None)] if i == DEEPEST - 1 else [], SC_SERIALIZABLE) for i in range(DEEPEST)]
    handles = e.chain(specs)
    e.handle()
    e.i32(0)
    for i in range(n - 1):
        e.u8(OBJECT).ref(handles[0])
        e.handle()
        e.i32(i)
    return e.bytes()


class ParseTime(LinearTime):
    def check(self, build, small, big):
        self.assert_linear(lambda n: (lambda data=build(n): parse_stream(data)), small, big)

    def test_many_objects(self):
        self.check(many_objects, 5_000, 20_000)

    def test_objects_nested_in_objects(self):
        self.check(linked, 2_000, 8_000)

    def test_back_references_to_one_string(self):
        self.check(refs_to_one_string, 10_000, 40_000)

    def test_a_long_annotation(self):
        self.check(long_annotation, 10_000, 40_000)

    def test_instances_of_a_class_with_the_deepest_chain(self):
        self.check(deep_chain_instances, 2_000, 8_000)


class QueryTime(LinearTime):
    def test_instances_of_a_base_class_over_deep_chains(self):
        def make(n):
            stream = parse_stream(deep_chain_instances(n))
            return lambda: len(list(stream.instances("demo.L%d" % (DEEPEST - 1))))
        self.assert_linear(make, 2_000, 8_000)
        self.assertEqual(len(list(parse_stream(deep_chain_instances(3)).instances("demo.L%d" % (DEEPEST - 1)))), 3)


class ZipTime(LinearTime):
    def test_reading_every_member_of_a_project(self):
        """The archive is opened once; reopening per member would parse the whole directory each time."""
        header = Enc().header().bytes()

        def make(n):
            data = zip_with([("m%05d.lsc" % i, header) for i in range(n)])

            def run():
                info = classify(data)
                for member in info.members:
                    info.read_member(member.name)
            return run
        with mock.patch.object(container, "MAX_MEMBERS", 3200):  # over the cap no member would be read at all
            info = classify(zip_with([("m%05d.lsc" % i, header) for i in range(3200)]))
            self.assertEqual((info.kind, len(info.members)), (container.ZIP, 3200))
            self.assert_linear(make, 800, 3200)
