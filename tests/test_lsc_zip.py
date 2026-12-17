"""Hostile and damaged zip members (`.mnp`): the caps of the container layer, each with an input that reaches it. SYNTHETIC input only."""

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
from lscstream.container import PLAIN, UNKNOWN, classify  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lsc_synth import Enc  # noqa: E402

def read_member(data: bytes, name: str, limit: int = container.MAX_MEMBER_BYTES) -> bytes:
    return classify(data).read_member(name, limit)


def zip_with(members, compression=zipfile.ZIP_STORED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        for name, content in members:
            z.writestr(name, content)
    return buf.getvalue()


def patch(data: bytes, signature: bytes, offset: int, packed: bytes) -> bytes:
    """Overwrite bytes at `offset` from the first `signature` in the zip (a local header or a directory entry)."""
    at = data.index(signature) + offset
    return data[:at] + packed + data[at + len(packed):]


def lie_about_size(data: bytes, size: int) -> bytes:
    packed = struct.pack("<I", size)
    return patch(patch(data, b"PK\x03\x04", 22, packed), b"PK\x01\x02", 24, packed)


class ZipMembers(unittest.TestCase):
    def test_a_member_declaring_a_huge_size_is_refused_before_it_is_read(self):
        data = lie_about_size(zip_with([("a.lsc", b"0123456789")]), 2 ** 31 - 1)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("declares 2147483647 bytes, over the %d byte limit" % container.MAX_MEMBER_BYTES, caught.exception.reason)
        self.assertEqual(classify(data).members[0].size, 2 ** 31 - 1)  # listing it costs nothing

    def test_a_real_bomb_is_refused_by_its_declared_size(self):
        data = zip_with([("a.lsc", b"\x00" * (container.MAX_MEMBER_BYTES + 1))], zipfile.ZIP_DEFLATED)
        self.assertLess(len(data), 100_000)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("declares %d bytes" % (container.MAX_MEMBER_BYTES + 1), caught.exception.reason)

    def test_the_limit_is_inclusive(self):
        data = zip_with([("a.lsc", b"x" * 100)], zipfile.ZIP_DEFLATED)
        self.assertEqual(read_member(data, "a.lsc", limit=100), b"x" * 100)
        with self.assertRaises(LscError):
            read_member(data, "a.lsc", limit=99)

    def test_a_size_that_lies_low_is_caught_by_the_checksum_not_returned_short(self):
        data = lie_about_size(zip_with([("a.lsc", b"x" * 100)], zipfile.ZIP_DEFLATED), 10)
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)

    def test_a_damaged_deflate_stream_is_an_lsc_error(self):
        data = bytearray(zip_with([("a.lsc", bytes(range(256)) * 40)], zipfile.ZIP_DEFLATED))
        at = 30 + len("a.lsc") + 20
        data[at] ^= 0xFF
        with self.assertRaises(LscError) as caught:
            read_member(bytes(data), "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)

    def test_an_encrypted_member_is_an_lsc_error_and_listed_as_unknown(self):
        data = zip_with([("a.lsc", Enc().header().bytes())])
        data = patch(patch(data, b"PK\x03\x04", 6, b"\x01\x00"), b"PK\x01\x02", 8, b"\x01\x00")
        with self.assertRaises(LscError) as caught:
            read_member(data, "a.lsc")
        self.assertIn("cannot be read", caught.exception.reason)
        self.assertEqual(classify(data).members[0].kind, UNKNOWN)

    def test_a_zip_directory_that_is_too_large_is_refused_unread(self):
        data = zip_with([("m%05d" % i, b"") for i in range(6000)])
        self.assertGreater(len(data), container.ZIP_DIRECTORY_CAP)
        info = classify(data)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("directory of", info.reason)
        with self.assertRaises(LscError):
            read_member(data, "m00001")

    def test_members_cannot_add_up_past_the_total(self):
        data = zip_with([("a.lsc", b"x" * 60), ("b.lsc", b"y" * 60)])
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 120):
            info = classify(data)
            self.assertEqual((len(info.read_member("a.lsc")), len(info.read_member("b.lsc"))), (60, 60))
        with mock.patch.object(container, "MAX_MEMBERS_TOTAL", 119):
            info = classify(data)
            info.read_member("a.lsc")
            with self.assertRaises(LscError) as caught:
                info.read_member("b.lsc")
            self.assertIn("together pass 119 bytes", caught.exception.reason)
            self.assertEqual(classify(data).read_member("b.lsc"), b"y" * 60)  # a fresh container starts again

    def test_only_a_zip_has_members_to_read(self):
        with self.assertRaises(LscError) as caught:
            classify(Enc().header().bytes()).read_member("a.lsc")
        self.assertEqual(caught.exception.reason, "not a zip project")

    def test_a_directory_at_the_cap_is_read(self):
        data = zip_with([("a.lsc", b"x")])
        size = struct.unpack_from("<I", data, data.rindex(b"PK\x05\x06") + 12)[0]
        with mock.patch.object(container, "ZIP_DIRECTORY_CAP", size):
            self.assertEqual(read_member(data, "a.lsc"), b"x")
        with mock.patch.object(container, "ZIP_DIRECTORY_CAP", size - 1):
            self.assertEqual(classify(data).kind, UNKNOWN)

    def test_a_zip_with_a_damaged_directory_is_unknown(self):
        data = zip_with([("a.lsc", b"x")])
        damaged = data.replace(b"PK\x01\x02", b"PK\x01\x00")
        self.assertNotEqual(damaged, data)
        info = classify(damaged)
        self.assertEqual(info.kind, UNKNOWN)
        self.assertIn("unreadable zip", info.reason)

    def test_a_zip_without_an_end_record_is_unknown_and_so_is_one_cut_in_it(self):
        for data in (b"PK\x03\x04" + b"\x00" * 40, zip_with([("a", b"x")])[:-10]):
            self.assertEqual((classify(data).kind, classify(data).reason), (UNKNOWN, "zip has no end record"))
        cut_end = b"PK\x03\x04" + b"\x00" * 10 + b"PK\x05\x06" + b"\x00" * 5
        self.assertEqual((classify(cut_end).kind, classify(cut_end).reason), (UNKNOWN, "zip has no end record"))

    def test_member_names_with_a_path_are_only_names(self):
        data = zip_with([("../../etc/x.lsc", Enc().header().bytes())])
        info = classify(data)
        self.assertEqual(([m.name for m in info.members], info.members[0].kind), (["../../etc/x.lsc"], PLAIN))
        self.assertEqual(len(read_member(data, "../../etc/x.lsc")), 22)


if __name__ == "__main__":
    unittest.main()
