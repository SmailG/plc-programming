"""Depth and size caps of the LSC reader, each with an input that reaches it. SYNTHETIC streams only."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container, reader  # noqa: E402
from lscstream.container import parse_stream, read_file  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lsc_synth import SC_SERIALIZABLE, Enc  # noqa: E402

from test_lsc_hostile import OBJECT, failure  # noqa: E402

def classes_over_one_chain(n: int, length: int) -> bytes:
    """A chain of `length` classes, then `n` objects each of its own class extending it."""
    e = Enc().header()
    e.u8(OBJECT)
    chain = e.chain([("demo.L%d" % i, [], SC_SERIALIZABLE) for i in range(length)])
    e.handle()
    for i in range(n):
        e.u8(OBJECT)
        e.classdesc("demo.C%d" % i, sup=chain[0])
        e.handle()
    return e.bytes()


class ClassMemory(unittest.TestCase):
    def kept_after_queries(self, data: bytes) -> int:
        """Bytes still held after a parse and a question about what each class extends."""
        tracemalloc.start()
        try:
            before = tracemalloc.get_traced_memory()[0]
            stream = parse_stream(data)
            self.assertEqual(list(stream.instances("demo.NoSuchClass")), [])
            return tracemalloc.get_traced_memory()[0] - before
        finally:
            tracemalloc.stop()

    def test_the_length_of_a_chain_costs_nothing_for_each_class_on_it(self):
        """A file can hold hundreds of thousands of classes on one long chain: a tuple of the chain kept per class is gigabytes."""
        short = self.kept_after_queries(classes_over_one_chain(3_000, 1))
        long = self.kept_after_queries(classes_over_one_chain(3_000, reader.MAX_CLASS_CHAIN - 1))
        self.assertLess(long - short, 300_000)  # a chain kept for each of the 3,000 classes would be over 2 MB

    def test_the_handle_cap_is_far_over_the_largest_sample_and_small_enough_to_hold(self):
        self.assertEqual(reader.MAX_HANDLES, 250_000)


class Nesting(unittest.TestCase):
    def linked_objects(self, depth: int) -> bytes:
        """`depth` instances, each the `next` field of the one before."""
        e = Enc().header()
        desc = None
        for _ in range(depth):
            e.u8(OBJECT)
            if desc is None:
                desc = e.classdesc("demo.Link", [("L", "next", "Ldemo/Link;")])
            else:
                e.ref(desc)
            e.handle()
        e.null()
        return e.bytes()

    def test_input_depth_is_not_python_recursion(self):
        depth = 5_000                                                  # five times the default recursion limit
        self.assertGreater(depth, sys.getrecursionlimit())
        stream = parse_stream(self.linked_objects(depth))
        link, walked = stream.items[0], 0
        while link is not None:
            link, walked = link.get("next"), walked + 1
        self.assertEqual(walked, depth)

    def test_objects_nested_past_the_cap(self):
        error = failure(self, self.linked_objects(reader.MAX_NESTING))
        self.assertEqual(error.reason, "nested more than %d levels deep" % reader.MAX_NESTING)

    def test_a_parsed_deep_graph_can_be_dropped_and_queried_without_recursion(self):
        stream = parse_stream(self.linked_objects(5_000))
        self.assertEqual(len(list(stream.instances("demo.Link"))), 5_000)
        self.assertEqual(stream.histogram()["demo.Link"], 5_000)
        del stream


class Caps(unittest.TestCase):
    def test_the_object_count_is_capped(self):
        e = Enc().header()
        for i in range(11):
            e.string("s%d" % i)
        with mock.patch.object(reader, "MAX_HANDLES", 11):
            self.assertEqual(len(parse_stream(e.bytes()).handles), 11)
        with mock.patch.object(reader, "MAX_HANDLES", 10):
            self.assertEqual(failure(self, e.bytes()).reason, "more than 10 objects")

    def test_the_stream_size_is_capped(self):
        data = Enc().header().raw(b"\x74\x00\x01x").bytes()
        with mock.patch.object(reader, "MAX_FILE_BYTES", len(data)):
            parse_stream(data)
        with mock.patch.object(reader, "MAX_FILE_BYTES", len(data) - 1):
            error = failure(self, data)
        self.assertIn("over the %d byte limit" % (len(data) - 1), error.reason)
        self.assertIsNone(error.offset)

    def test_a_file_over_the_cap_is_refused_before_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.lsc"
            path.write_bytes(b"x" * 11)
            with mock.patch.object(container, "MAX_FILE_BYTES", 11):
                self.assertEqual(read_file(str(path)), b"x" * 11)
            with mock.patch.object(container, "MAX_FILE_BYTES", 10):
                with self.assertRaises(LscError) as caught:
                    read_file(str(path))
            self.assertIn("11 bytes is over the 10 byte limit", caught.exception.reason)

    def test_a_missing_file_and_a_directory_are_lsc_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in (str(Path(tmp) / "none.lsc"), tmp):
                with self.assertRaises(LscError) as caught:
                    read_file(path)
                self.assertIn("cannot be read", caught.exception.reason)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipes here")
    def test_a_named_pipe_is_refused_not_waited_for(self):
        with tempfile.TemporaryDirectory() as tmp:
            fifo = str(Path(tmp) / "pipe.lsc")
            os.mkfifo(fifo)
            code = "import sys; sys.path.insert(0, %r); from lscstream.container import read_file; from lscstream.errors import LscError\n" \
                   "try:\n    read_file(sys.argv[1])\nexcept LscError as exc:\n    print(exc.reason)\n" % str(HERE.parent / "scripts")
            done = subprocess.run([sys.executable, "-I", "-c", code, fifo], capture_output=True, text=True, timeout=10)
        self.assertIn("not a regular file", done.stdout)

    def test_the_read_is_asked_for_one_byte_more_than_the_cap_and_no_more(self):
        asked = []
        real_fdopen = os.fdopen

        class Spy:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self.handle.__exit__(*exc)

            def fileno(self):
                return self.handle.fileno()

            def read(self, size=-1):
                asked.append(size)
                return self.handle.read(size)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "g.lsc"
            path.write_bytes(b"x" * 5)
            with mock.patch.object(os, "fdopen", lambda fd, mode: Spy(real_fdopen(fd, mode))), mock.patch.object(container, "MAX_FILE_BYTES", 9):
                self.assertEqual(read_file(str(path)), b"x" * 5)
        self.assertEqual(asked, [10])

    def test_a_file_that_grows_past_the_cap_after_the_size_check_is_refused(self):
        class SmallWhenChecked:
            st_mode, st_size = stat.S_IFREG, 3  # what fstat said; the file holds 10 bytes by the time it is read

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "g.lsc"
            path.write_bytes(b"x" * 10)
            with mock.patch.object(os, "fstat", return_value=SmallWhenChecked()), mock.patch.object(container, "MAX_FILE_BYTES", 9):
                with self.assertRaises(LscError) as caught:
                    read_file(str(path))
        self.assertIn("more than 9 bytes", caught.exception.reason)


if __name__ == "__main__":
    unittest.main()
