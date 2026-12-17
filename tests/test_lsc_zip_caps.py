"""The zip layer's caps on what a `.mnp` can make the reader do: compression methods, zip64, member count, and inflated bytes.

SYNTHETIC input only. A member's compression method is patched into a stored zip, so a test needs no real LZMA or zstd data and runs on every
Python version (zstd is known to `zipfile` from 3.14 only). Decompressors are replaced by a function that fails the test, so a reader that
opens a member it should not has not merely survived a small input.
"""

from __future__ import annotations

import io
import struct
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container  # noqa: E402
from lscstream.container import PLAIN, UNKNOWN, ZIP, classify  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lsc_synth import Enc  # noqa: E402

from test_lsc_zip import patch, zip_with  # noqa: E402

BZIP2, LZMA, DEFLATE64, ZSTD = 12, 14, 9, 93


def with_method(data: bytes, method: int) -> bytes:
    packed = struct.pack("<H", method)
    return patch(patch(data, b"PK\x03\x04", 8, packed), b"PK\x01\x02", 10, packed)


def forbidden(*args, **kwargs):
    raise AssertionError("a decompressor was built for a member the reader should not open")


class CompressionMethods(unittest.TestCase):
    def circuit_zip(self, method: int) -> bytes:
        return with_method(zip_with([("a.lsc", Enc().header().bytes() + b"\xff" * 64)]), method)

    def test_a_member_in_a_method_other_than_stored_or_deflate_is_unknown_and_not_opened(self):
        for method in (BZIP2, LZMA, DEFLATE64, ZSTD):
            with self.subTest(method=method), mock.patch("bz2.BZ2Decompressor", forbidden), mock.patch("lzma.LZMADecompressor", forbidden):
                info = classify(self.circuit_zip(method))
                self.assertEqual((info.kind, info.members[0].kind), (ZIP, UNKNOWN))
                with self.assertRaises(LscError) as caught:
                    info.read_member("a.lsc")
                self.assertIn("compression method %d, which is not read" % method, caught.exception.reason)

    def test_a_real_bzip2_or_lzma_member_is_listed_without_being_inflated(self):
        for compression in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
            with self.subTest(compression=compression), mock.patch("bz2.BZ2Decompressor", forbidden), mock.patch("lzma.LZMADecompressor", forbidden):
                data = zip_with([("a.lsc", b"\x00" * 2_000_000)], compression)
                self.assertLess(len(data), 20_000)
                member = classify(data).members[0]
                self.assertEqual((member.kind, member.size), (UNKNOWN, 2_000_000))

    def test_stored_and_deflate_members_are_still_read(self):
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            data = zip_with([("a.lsc", Enc().header().bytes())], compression)
            info = classify(data)
            self.assertEqual(info.members[0].kind, PLAIN)
            self.assertEqual(len(info.read_member("a.lsc")), 22)

    def test_a_member_that_is_not_a_circuit_name_is_not_opened_whatever_its_method(self):
        with mock.patch("lzma.LZMADecompressor", forbidden):
            info = classify(with_method(zip_with([("a.xml", b"<x/>")]), LZMA))
        self.assertIsNone(info.members[0].kind)


def zip64_of(data: bytes, shrink_classic_directory: bool) -> bytes:
    """The same zip with a zip64 end record and locator before the end record; optionally the classic record claims a tiny directory."""
    end = data.rindex(b"PK\x05\x06")
    entries, size, offset = struct.unpack_from("<HII", data, end + 10)
    record = b"PK\x06\x06" + struct.pack("<QHHIIQQQQ", 44, 45, 45, 0, 0, entries, entries, size, offset)
    locator = b"PK\x06\x07" + struct.pack("<IQI", 0, end, 1)
    classic = bytearray(data[end:])
    if shrink_classic_directory:
        struct.pack_into("<I", classic, 12, 46)
    return data[:end] + record + locator + bytes(classic)


class Zip64(unittest.TestCase):
    def test_a_zip64_record_is_not_honoured_even_when_the_classic_record_looks_small(self):
        data = zip_with([("m%05d" % i, b"") for i in range(6000)])  # a directory over the cap
        self.assertEqual(classify(data).kind, UNKNOWN)
        bypass = zip64_of(data, shrink_classic_directory=True)
        info = classify(bypass)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("zip64", info.reason)

    def test_zipfile_would_have_read_it_the_control(self):
        data = zip_with([("a.lsc", b"x")])
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(zip64_of(data, False))).infolist()), 1)
        self.assertEqual(classify(data).kind, ZIP)

    def test_a_zip_without_a_locator_is_read(self):
        self.assertEqual(classify(zip_with([("a.lsc", b"x")])).kind, ZIP)


class MemberCount(unittest.TestCase):
    def test_a_project_with_more_members_than_the_cap_is_unknown(self):
        data = zip_with([("m%d.xml" % i, b"x") for i in range(4)])
        with mock.patch.object(container, "MAX_MEMBERS", 4):
            self.assertEqual(classify(data).kind, ZIP)
        with mock.patch.object(container, "MAX_MEMBERS", 3):
            info = classify(data)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("4 members, over the 3 the reader lists", info.reason)


class InflatedBytes(unittest.TestCase):
    def bad_checksum(self, content: bytes) -> bytes:
        data = zip_with([("a.lsc", content)])
        return patch(patch(data, b"PK\x03\x04", 14, b"\x01\x02\x03\x04"), b"PK\x01\x02", 16, b"\x01\x02\x03\x04")

    def test_a_member_that_fails_its_checksum_still_counts_against_the_total(self):
        data = self.bad_checksum(b"x" * 100)
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 250):
            info = classify(data)
            for _ in range(2):
                with self.assertRaises(LscError) as caught:
                    info.read_member("a.lsc")
                self.assertIn("cannot be read", caught.exception.reason)
            with self.assertRaises(LscError) as caught:
                info.read_member("a.lsc")
            self.assertIn("together pass 250 bytes", caught.exception.reason)

    def test_the_same_member_listed_many_times_is_refused_before_the_total_is_spent(self):
        data = self.bad_checksum(b"x" * 100)
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 1000):
            info = classify(data)
            messages = []
            for _ in range(20):
                try:
                    info.read_member("a.lsc")
                except LscError as exc:
                    messages.append(exc.reason)
        self.assertEqual(sum("cannot be read" in m for m in messages), 10)
        self.assertEqual(sum("together pass" in m for m in messages), 10)


if __name__ == "__main__":
    unittest.main()
