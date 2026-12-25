"""Opt-in: the converter against real Soft Comfort files, which are never committed.

    LSC_SAMPLES=/path/to/dir python3 -m unittest tests.test_lsc_convert_corpus -v

Every plain `.lsc` or `.lld` under the directory either converts or is refused with a reason from the list below (a ladder program, a class
the spec cannot carry, a device class it does not cover), and never raises anything else. The converted text goes through the validator and every
finding is collected: the only error allowed is the missing BASE line (the files do not say which base module the program is for), and the
warnings must be of the kinds below. A finding of any other kind fails the test with its file, so a reader bug is not lost in a count. Each converted file is also compared with its own spec: no difference, and as many items not compared as the conversion has unknowns. Encrypted
files and zips are skipped (the container layer's tests cover them). Without the variable the test is skipped. The files are other
people's: they are read as bytes, nothing in them is run.
"""

from __future__ import annotations

import collections
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import circuit_params  # noqa: E402
from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.circuit_model import LscUnsupported  # noqa: E402
from lscstream.container import PLAIN, classify, parse_stream, read_file  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from plccheck.logo import check_logo  # noqa: E402

from test_lsc_corpus import sample_files  # noqa: E402

SAMPLES = os.environ.get("LSC_SAMPLES")
EXPECTED_REFUSALS = (
    "this is a ladder (LAD) program",
    "the device class",                      # Logo4, Logo5, Asi0, Unknown: no generation in the spec
    "UDFBlock", "DeputyBlock", "DataLogBlock", "KeyInputBlock", "NetworkNodeBlock", "AnalogNetworkNodeBlock", "SOutputBlock", "SAnalogOutputBlock",
)
# Warnings a real program legitimately gets: `?` placeholders (LG007), an output nothing reads (LG008), a flag only a partner can write (LG003),
# a name given to two terminals (LG005).
EXPECTED_WARNINGS = {"LG003", "LG005", "LG007", "LG008"}
EXPECTED_ERROR = "missing the BASE <module> line"


@unittest.skipUnless(SAMPLES and os.path.isdir(SAMPLES), "set LSC_SAMPLES to a directory of .lsc/.lld files to run the converter corpus test")
class ConvertCorpus(unittest.TestCase):
    def test_every_plain_file_converts_or_is_refused_for_a_named_reason_and_the_spec_validates(self):
        counts = collections.Counter()
        refusals = collections.Counter()
        findings = collections.Counter()
        for path in sample_files(SAMPLES):
            label = str(path.relative_to(SAMPLES))
            if not str(path).lower().endswith((".lsc", ".lld")):
                continue
            data = read_file(str(path))
            if classify(data).kind != PLAIN:
                counts["skipped (not plain)"] += 1
                continue
            with self.subTest(label):
                stream = parse_stream(data)
                try:
                    circuit = extract_circuit(stream)
                except LscUnsupported as exc:
                    self.assertTrue(any(name in str(exc) for name in EXPECTED_REFUSALS), "%s: %s" % (label, exc))
                    refusals[str(exc).split(":")[0][:60]] += 1
                    counts["refused"] += 1
                    continue
                text = write_logospec(circuit, path.name)
                counts["converted, complete" if circuit.total_unknowns() == 0 else "converted, with unknowns"] += 1
                designed, syntax = circuit_from_spec(text)  # the compare of a file with its own spec: no difference, and every unknown is not compared
                self.assertEqual(syntax, [], label)
                differences, not_compared = compare(designed, circuit)
                self.assertEqual([f.format(label) for f in differences], [], label)
                self.assertEqual(len(not_compared), circuit.total_unknowns(), label)
                for finding in check_logo(text):
                    findings[(finding.severity, finding.code)] += 1
                    if finding.severity == "error":
                        self.assertEqual(finding.message, EXPECTED_ERROR, "%s: %s" % (label, finding.format(label)))
                    else:
                        self.assertIn(finding.code, EXPECTED_WARNINGS, "%s: %s" % (label, finding.format(label)))
        self.assertGreater(sum(n for what, n in counts.items() if not what.startswith("skipped")), 0, "no plain .lsc or .lld file under " + str(SAMPLES))
        print("files: %s" % dict(counts))
        print("refusals: %s" % dict(refusals))
        print("validator findings (severity, code): %s" % dict(sorted(findings.items())))

    def test_a_0_to_10_v_amplifier_is_decoded_exactly_when_its_stored_range_agrees_with_its_gain_and_offset(self):
        seen = collections.Counter()
        real = circuit_params._amplifier

        def watch(block, parameter, raws):
            real(block, parameter, raws)
            sensor = parameter.follow("fMeasurement", "fSensor")
            if not sensor.class_name.endswith("Sensor0to10V"):
                return
            values = [sensor.get(name, default=None) for name in ("fGain", "fOffset", "fMinMeasuredValue", "fMaxMeasuredValue", "fMinInternalValue", "fMaxInternalValue")]
            gain, offset, low, high, internal_low, internal_high = values
            agrees = (all(isinstance(v, int) and not isinstance(v, bool) for v in values)
                      and low * 100 == internal_low * gain + offset * 100 and high * 100 == internal_high * gain + offset * 100)
            decoded = block.params["gain"] != "?"
            seen[("decoded" if decoded else "placeholder", "agrees" if agrees else "disagrees")] += 1
            self.assertEqual(decoded, agrees, "block B%d: stored %s" % (block.number, values))

        with mock.patch.object(circuit_params, "_amplifier", watch):
            for path in sample_files(SAMPLES):
                if str(path).lower().endswith((".lsc", ".lld")) and classify(read_file(str(path))).kind == PLAIN:
                    try:
                        extract_circuit(parse_stream(read_file(str(path))))
                    except LscUnsupported:
                        pass
        print("0-10 V amplifiers: %s" % dict(seen))


if __name__ == "__main__":
    unittest.main()
