"""Many blocks that share one large object must not make the converter quadratic.

A Java serializer writes an object once and refers back to it, so a small file can have N blocks that all hold one array, vector, string
or parameter object of size M, and a reader that walks the shared object once per block does N x M work. Each test builds a SYNTHETIC
stream whose block count and shared object both grow with the size, and times reading the circuit and writing the spec (the stream is parsed
outside the timer). A refusal is a result too: the thunk accepts an LscUnsupported, because a converter that refuses the shape at
the first block has not spun.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from linear_support import LinearTime  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import (  # noqa: E402
    B, CONNECTOR, IN_CONNECTOR, PARAMETER_ANALOG_IN, PARAMETER_IN, PARAMETER_ITEM, PKG, VECTOR, Arr, Cls, In, Inst, Shared, circuit_bytes,
    relay_parameter,
)

SMALL, BIG = 250, 1000


def convert(data: bytes):
    stream = parse_stream(data)

    def run():
        try:
            return write_logospec(extract_circuit(stream), "t.lsc")
        except LscUnsupported:
            return None
    return run


def parameter_pin(k: int) -> Inst:
    return Inst(PARAMETER_IN, fNegated=False, fPreviousConnector=None, fParameter=relay_parameter()).at(
        CONNECTOR.name, "fConnectorName", "").at(IN_CONNECTOR.name, "fConnectorName", "Par%d" % k)


class SharedObjects(LinearTime):
    def test_blocks_sharing_one_array_of_in_connectors(self):
        def make(n):
            shared = Arr("[L" + PKG + "InBlockConnector;", [parameter_pin(k) for k in range(n)], shared=True)
            blocks = [B("NotBlock", k, [In("1")]) for k in range(1, n + 1)]
            for block in blocks:
                block.inst.values["fInConnectors"] = shared
            return convert(circuit_bytes(blocks))
        self.assert_linear(make, SMALL, BIG)

    def test_blocks_sharing_one_vector_of_parameter_connections(self):
        def make(n):
            links = [Inst(PARAMETER_ANALOG_IN, fPreviousConnector=None, parameterItem=Inst(PARAMETER_ITEM, fIdentifier="P%d" % k)) for k in range(n)]
            shared = Inst(VECTOR, elementCount=n, elementData=Arr("[Ljava/lang/Object;", links))
            blocks = [B("OnDelayBlock", k, [In("Trg")]) for k in range(1, n + 1)]
            for block in blocks:
                block.inst.values["fParameterInConnectors"] = shared
            return convert(circuit_bytes(blocks))
        self.assert_linear(make, SMALL, BIG)

    def test_blocks_sharing_one_parameter_object_with_many_fields(self):
        def make(n):
            cls = Cls(PKG + "WideParameter", [("I", "f%d" % k, None) for k in range(n)])
            shared = Inst(cls, **{"f%d" % k: k for k in range(n)})
            blocks = [B("OnOffDelayBlock", k, [In("Trg"), In("Par", param=shared)]) for k in range(1, n + 1)]
            return convert(circuit_bytes(blocks))
        self.assert_linear(make, SMALL, BIG)

    def test_blocks_sharing_three_wide_parameter_objects_that_the_raw_summary_cuts(self):
        def make(n):
            fields = 600  # more than circuit_params.RAW_FIELDS, so every summary stops at its budget
            cls = Cls(PKG + "Hollow", [("L", "f%d" % k, "Ljava/lang/Object;") for k in range(fields)])
            shared = [Inst(cls, **{"f%d" % k: None for k in range(fields)}) for _ in range(3)]
            blocks = [B("MessageBlock", k, [In("P%d" % j, param=shared[j]) for j in range(3)]) for k in range(1, n + 1)]
            return convert(circuit_bytes(blocks))
        self.assert_linear(make, SMALL, BIG)

    def test_blocks_sharing_one_long_title(self):
        def make(n):
            title = Shared("t" * (500 * n))
            return convert(circuit_bytes([B("NotBlock", k, [In("1")], title=title) for k in range(1, n + 1)]))
        self.assert_linear(make, SMALL // 5, BIG // 5)

    def test_terminal_names_sharing_one_long_string(self):
        def make(n):
            keys = ["%s%d" % (prefix, k) for prefix in ("I", "Q", "M", "AI", "AQ", "X", "F", "S", "AM") for k in range(1, 100)]
            long_name = Shared("n" * (500 * n))
            return convert(circuit_bytes([B("NotBlock", 1, [In("1")])], names={key: long_name for key in keys[:n]}))
        self.assert_linear(make, SMALL // 5, BIG // 5)

    def test_comments_sharing_one_long_text(self):
        def make(n):
            text = Shared("c" * (500 * n))
            blocks = [B("NotBlock", k, [In("1")]) for k in range(1, n + 1)]
            return convert(circuit_bytes(blocks, comments={"B%d" % k: text for k in range(1, n + 1)}))
        self.assert_linear(make, SMALL // 5, BIG // 5)


if __name__ == "__main__":
    unittest.main()
