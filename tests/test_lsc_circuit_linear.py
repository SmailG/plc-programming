"""A crafted circuit must not make the converter spin: CPU time grows about 4x when the input grows 4x.

Each test builds a SYNTHETIC stream four times larger than the small one and times reading the circuit out of the parsed stream and writing
the spec (the stream is parsed outside the timer: test_linear_lsc.py times the parser). The shapes are the ones a naive reader rescans:
every block reading the one before it, many outputs, many terminal names and comments, and one block with a very long input list.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from linear_support import LinearTime  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import parse_stream  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402

from lsc_circuit_synth import B, In, circuit_bytes, relay_parameter, timer  # noqa: E402


def convert(stream, refusal_ok=False):
    def run():
        try:
            return write_logospec(extract_circuit(stream), "t.lsc")
        except LscUnsupported:
            if not refusal_ok:
                raise
    return run


class LinearConversion(LinearTime):
    def test_a_chain_of_blocks_each_reading_the_one_before(self):
        def make(n):
            blocks = [B("InputBlock", 1, prefix="I")]
            for k in range(2, n + 2):
                blocks.append(B("OnDelayBlock", k, [In("Trg", blocks[-1]), In("T", param=timer("HighResolutionSeconds", 1000 + k))]))
            return convert(parse_stream(circuit_bytes(blocks)))
        self.assert_linear(make, 250, 1000)

    def test_many_outputs_names_and_comments(self):
        def make(n):
            source = B("InputBlock", 1, prefix="I")
            outs = [B("OutputBlock", k, [In("1", source)], prefix="Q") for k in range(1, n + 1)]
            names = {"Q%d" % k: "name %d" % k for k in range(1, n + 1)}
            comments = {"Q%d" % k: "comment %d" % k for k in range(1, n + 1)}
            return convert(parse_stream(circuit_bytes([source] + outs, names=names, comments=comments)))
        self.assert_linear(make, 250, 1000)

    def test_one_block_with_a_very_long_list_of_parameter_connectors(self):
        def make(n):
            gate = B("PulseRelayBlock", 1, [In("Trg"), In("S"), In("R")] + [In("Par%d" % k, param=relay_parameter()) for k in range(n)])
            return convert(parse_stream(circuit_bytes([gate])), refusal_ok=True)  # past the connector cap it is a refusal, at the first one
        self.assert_linear(make, 500, 2000)

    def test_comparing_a_chain_with_a_designed_spec_of_the_same_size(self):
        def make(n):
            blocks = [B("InputBlock", 1, prefix="I")]
            lines = ["LOGO 0BA8"]
            for k in range(2, n + 2):
                blocks.append(B("NotBlock", k, [In("1", blocks[-1])]))
                lines.append("B%d NOT %s" % (k, "I1" if k == 2 else "B%d" % (k - 1)))
            actual = extract_circuit(parse_stream(circuit_bytes(blocks)))
            designed = circuit_from_spec("\n".join(lines) + "\n")[0]
            return lambda: compare(designed, actual)
        self.assert_linear(make, 250, 1000)
