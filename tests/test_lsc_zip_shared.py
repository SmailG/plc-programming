"""Zip projects whose entries share bytes, members that are zips themselves, and warnings from zipfile. SYNTHETIC input only."""

from __future__ import annotations

import contextlib
import io
import random
import sys
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from lscstream import container  # noqa: E402
from lscstream.container import UNKNOWN, ZIP, classify  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
import lsc_stream  # noqa: E402

from test_lsc_zip import circuit_bytes, shared_entry_zip, zip_with  # noqa: E402

PAYLOAD = circuit_bytes() + random.Random(14).getrandbits(8 * 4096).to_bytes(4096, "big")  # does not deflate
real_open = zipfile.ZipFile.open


def summary_of(data: bytes):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "p.mnp"
        path.write_bytes(data)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lsc_stream.main([str(path)])
    return code, out.getvalue(), err.getvalue()


class SharedBytes(unittest.TestCase):
    """Not every zipfile has a check of its own (3.9.2 and 3.9.6 do not), so this one must hold on every Python: no skip."""

    def test_entries_that_add_up_to_more_than_the_file_are_refused_before_any_is_opened(self):
        data = shared_entry_zip(b"a.lsc", PAYLOAD, len(PAYLOAD), 8)
        with mock.patch.object(zipfile.ZipFile, "open", autospec=True, side_effect=real_open) as opened:
            info = classify(data)
        self.assertEqual((info.kind, opened.call_count), (UNKNOWN, 0))
        self.assertIn("zip entries overlap: their compressed sizes add up to", info.reason)
        code, out, err = summary_of(data)
        self.assertEqual((code, err), (2, ""))
        self.assertIn("zip entries overlap", out)

    def test_entries_that_do_not_share_bytes_are_listed(self):
        data = zip_with([("a.lsc", PAYLOAD), ("b.lsc", PAYLOAD)])
        self.assertEqual(classify(data).kind, ZIP)

    def test_the_sum_may_be_exactly_the_size_of_the_file(self):
        data = zip_with([("a.lsc", PAYLOAD)])
        infos = zipfile.ZipFile(io.BytesIO(data)).infolist()
        container._refuse_shared_bytes(infos, sum(info.compress_size for info in infos))
        with self.assertRaises(LscError):
            container._refuse_shared_bytes(infos, sum(info.compress_size for info in infos) - 1)


class ZipInsideAZip(unittest.TestCase):
    def test_a_member_that_is_a_zip_is_reported_and_its_entries_are_never_listed(self):
        inner = zip_with([("secret-inner-name.lsc", circuit_bytes())])
        data = zip_with([("a.lsc", inner)])
        with mock.patch.object(container, "_open_zip", wraps=container._open_zip) as opened:
            code, out, _ = summary_of(data)
        self.assertEqual(opened.call_count, 1)  # the project itself, not the member
        self.assertEqual(code, 2)
        self.assertIn("a zip inside a zip, which is not opened", out)
        self.assertNotIn("secret-inner-name", out)
        self.assertEqual(classify(data).members[0].kind, UNKNOWN)


class OtherWarnings(unittest.TestCase):
    def test_a_warning_that_is_not_about_overlap_is_refused_in_its_own_words(self):
        def warn_of_something_else(archive, *args, **kwargs):
            warnings.warn("Something else: 'a.lsc'", UserWarning)
            return real_open(archive, *args, **kwargs)

        data = zip_with([("a.lsc", circuit_bytes())])
        with warnings.catch_warnings(record=True) as seen, mock.patch.object(zipfile.ZipFile, "open", warn_of_something_else):
            warnings.simplefilter("always")
            info = classify(data)
        self.assertEqual((info.kind, seen), (UNKNOWN, []))
        self.assertIn('zipfile warned while opening entry "a.lsc"', info.reason)
        self.assertIn("Something else", info.reason)
        self.assertNotIn("overlap", info.reason)


class MemberExitCodes(unittest.TestCase):
    def test_a_junk_or_bzip2_circuit_member_exits_2(self):
        for name, data in (("junk", zip_with([("a.lsc", b"junk")])), ("bzip2", zip_with([("a.lsc", circuit_bytes())], zipfile.ZIP_BZIP2))):
            with self.subTest(name):
                self.assertEqual(summary_of(data)[0], 2)


if __name__ == "__main__":
    unittest.main()
