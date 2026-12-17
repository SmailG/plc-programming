"""Opt-in: the reader against real Soft Comfort files, which are never committed.

    LSC_SAMPLES=/path/to/dir python3 -m unittest tests.test_lsc_corpus -v

Walks every `.lsc`, `.lld` and `.mnp` under the directory and checks, for each, what the container layer
promises: a plain stream parses to its last byte, its drawing names a wiring diagram, the last Version
object agrees with the header's saver version, and the header's figure count equals the leading top-level
figures; an encrypted one is classified as such and refused; a zip's circuit members are held to the same. It prints one line per file and the block classes it saw. Without the
variable the test is skipped. The files are other people's: they are read as bytes, nothing in them is run.
"""

from __future__ import annotations

import collections
import os
import sys
import unittest
from pathlib import Path
from typing import Iterator, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from lscstream.container import ENCRYPTED, PLAIN, ZIP, classify, parse_stream, read_file  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.model import WIRING_DIAGRAM  # noqa: E402

SAMPLES = os.environ.get("LSC_SAMPLES")
SUFFIXES = (".lsc", ".lld", ".mnp")


def sample_files(root: str) -> Iterator[Path]:
    for directory, _, names in os.walk(root):
        for name in sorted(names):
            if name.lower().endswith(SUFFIXES):
                yield Path(directory) / name


@unittest.skipUnless(SAMPLES and os.path.isdir(SAMPLES), "set LSC_SAMPLES to a directory of .lsc/.lld/.mnp files to run the corpus test")
class Corpus(unittest.TestCase):
    blocks = collections.Counter()
    kinds = collections.Counter()

    def check_circuit(self, label: str, data: bytes) -> Tuple[str, str]:
        info = classify(data)
        self.kinds[info.kind] += 1
        if info.kind == ENCRYPTED:
            with self.assertRaises(LscError):
                parse_stream(data)
            return info.kind, "header=%s" % (info.header,)
        self.assertEqual(info.kind, PLAIN, "%s is neither plain nor encrypted: %s" % (label, info.reason))
        stream = parse_stream(data)
        self.assertEqual((stream.end_offset, stream.header), (len(data), info.header), label)
        diagram = stream.wiring_diagram()
        self.assertIsNotNone(diagram, label)
        self.assertTrue(diagram.is_a(WIRING_DIAGRAM), label)
        # a ladder file can hold a second, plain WiringDiagram (the function block form) that no drawing refers to
        self.assertIn(len(list(stream.instances(WIRING_DIAGRAM))), (1, 2), label)
        version = stream.saver_version()
        self.assertIsNotNone(version, label)
        self.assertEqual((version.get("majorVersion"), version.get("minorVersion")), stream.header[:2], label)
        self.assertEqual(len(stream.top_level_figures()), stream.header[3], label)
        histogram = stream.histogram()
        for name, count in histogram.items():
            if name.endswith("Block"):
                self.blocks[name] += count
        return info.kind, "header=%s objects=%d leftover=%d diagram=%s hardware=%s" % (
            stream.header, sum(histogram.values()), len(data) - stream.end_offset,
            diagram.class_name.rsplit(".", 1)[-1], stream.hardware_class())

    def test_every_file(self):
        count = 0
        for path in sample_files(SAMPLES):
            label = str(path.relative_to(SAMPLES))
            with self.subTest(label):
                data = read_file(str(path))
                info = classify(data)
                if info.kind == ZIP:
                    for member in info.members:
                        if member.kind is not None:
                            kind, detail = self.check_circuit(label + "::" + member.name, info.read_member(member.name))
                            print("%-9s %s::%s %s" % (kind, label, member.name, detail))
                else:
                    kind, detail = self.check_circuit(label, data)
                    print("%-9s %s %s" % (kind, label, detail))
                count += 1
        self.assertGreater(count, 0, "no .lsc, .lld or .mnp file under " + SAMPLES)
        print("files: %d; kinds: %s" % (count, dict(self.kinds)))
        print("block classes (instances): " + ", ".join("%s=%d" % kv for kv in sorted(self.blocks.items())))


if __name__ == "__main__":
    unittest.main()
