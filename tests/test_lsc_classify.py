"""What the container layer calls a file (plain, encrypted, zip, unknown) and the zip members it lists. SYNTHETIC streams only."""

from __future__ import annotations

import io
import sys
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container  # noqa: E402
from lscstream.container import ENCRYPTED, PLAIN, UNKNOWN, ZIP, classify, parse_stream  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lsc_synth import Enc  # noqa: E402

from test_lsc_stream import encrypted_bytes  # noqa: E402
class Classify(unittest.TestCase):
    def test_a_plain_stream_reports_its_four_ints(self):
        info = classify(Enc().header(8, 2, 100, 18).bytes())
        self.assertEqual((info.kind, info.header), (PLAIN, (8, 2, 100, 18)))

    def test_an_encrypted_stream_reports_its_four_ints_and_is_never_parsed(self):
        data = encrypted_bytes(figures=17)
        info = classify(data)
        self.assertEqual((info.kind, info.header), (ENCRYPTED, (8, 4, 100, 17)))
        with self.assertRaises(LscError) as caught:
            parse_stream(data)
        self.assertEqual(caught.exception.reason, container.ENCRYPTED_NOTE)
        self.assertIn("does not decrypt", caught.exception.reason)
        self.assertIsNone(caught.exception.offset)

    def test_a_header_cut_short_is_not_a_known_kind(self):
        plain = Enc().header().bytes()
        for cut in (4, 5, 6, 21):
            self.assertEqual(classify(plain[:cut]).kind, UNKNOWN, cut)
        self.assertEqual(classify(plain).kind, PLAIN)
        encrypted = encrypted_bytes()
        for cut in (5, 6, 21):
            self.assertEqual(classify(encrypted[:cut]).kind, UNKNOWN, cut)
        self.assertEqual(classify(encrypted[:22]).kind, ENCRYPTED)

    def test_other_files_are_unknown_with_a_reason(self):
        other_stream = Enc().raw(b"\x74\x00\x03abc").bytes()
        for data in (b"", b"<?xml version='1.0'?>", bytes(range(256)), other_stream):
            info = classify(data)
            self.assertEqual(info.kind, UNKNOWN)
            self.assertTrue(info.reason)
        self.assertIn("first block", classify(other_stream).reason)
        with self.assertRaises(LscError):
            parse_stream(other_stream)

    def test_a_zip_lists_its_members_and_what_each_circuit_is(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("123/plain.lsc", Enc().header(8, 2, 100, 0).bytes())
            z.writestr("123/sealed.LLD", encrypted_bytes())
            z.writestr("123/junk.lsc", b"not a stream")
            z.writestr("net.xml", b"<x/>")
        info = classify(buf.getvalue())
        self.assertEqual(info.kind, ZIP)
        self.assertEqual([(m.name, m.size, m.kind) for m in info.members], [
            ("123/plain.lsc", 22, PLAIN), ("123/sealed.LLD", 6 + 113 + 2, ENCRYPTED), ("123/junk.lsc", 12, UNKNOWN),
            ("net.xml", 4, None)])
        self.assertEqual(info.read_member("net.xml"), b"<x/>")
        with self.assertRaises(LscError) as caught:
            parse_stream(buf.getvalue())
        self.assertIn("not a plain LSC stream", caught.exception.reason)

    def test_a_member_that_is_not_there_is_an_lsc_error(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("a.lsc", b"x")
        with self.assertRaises(LscError) as caught:
            classify(buf.getvalue()).read_member("b.lsc")
        self.assertIn("no member named", caught.exception.reason)


if __name__ == "__main__":
    unittest.main()
