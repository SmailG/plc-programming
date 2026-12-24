"""What kind of file this is, the members of a `.mnp` zip, and the entry point that parses a stream.

    data = read_file(path)                  # bytes, size-capped, a regular file only
    info = classify(data)                   # Container: kind, header ints, zip members
    stream = parse_stream(data)             # Stream, for kind PLAIN only
    inner = info.read_member(member.name)   # bytes of a zip member, read in memory under caps

Kinds are told apart from the first bytes only. An encrypted file (header `ac ed 00 05 77 71`) is
reported as such and never read further: nothing here attempts to decrypt it.
"""

from __future__ import annotations

import io
import os
import stat
import struct
import warnings
import zipfile
import zlib
from typing import List, Optional, Tuple

from .circuit_model import quote_text
from .errors import LscError
from .byte_reader import CellBudget
from .reader import MAGIC, MAX_FILE_BYTES, read_objects
from .model import Stream

PLAIN = "plain"
ENCRYPTED = "encrypted"
ZIP = "zip"
UNKNOWN = "unknown"

PLAIN_BLOCK = b"\x77\x10"        # TC_BLOCKDATA, 16 bytes: the four header ints
ENCRYPTED_BLOCK = b"\x77\x71"    # TC_BLOCKDATA, 113 bytes: the four ints, a fifth, 93 high-entropy bytes
HEADER_INTS = struct.Struct(">4i")
ZIP_MAGIC = b"PK\x03\x04"
ZIP_END = b"PK\x05\x06"
ZIP64_LOCATOR = b"PK\x06\x07"   # 20 bytes before the end record when a zip64 end record exists; zipfile then reads the sizes from that record
ZIP_DIRECTORY_CAP = 256 * 1024   # a project holds a handful of entries; a longer directory is parsed eagerly into memory
MAX_MEMBERS = 256                # the one sample project has 2; a member is opened and sniffed, so the count is bounded
OPENED_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)  # no other decompressor (bzip2, LZMA, zstd) is ever built for a member
MAX_MEMBER_BYTES = MAX_FILE_BYTES
MAX_MEMBERS_TOTAL = 4 * MAX_MEMBER_BYTES   # inflated bytes one container hands out, over all its members
SNIFF_BYTES = 64
NAME_SHOWN = 60                  # characters of a file-chosen entry name in a message
OVERLAP_MESSAGE = "Overlapped entries"   # how zipfile's warning and its BadZipFile about overlapping entries both begin
CIRCUIT_SUFFIXES = (".lsc", ".lld")
_ZIP_READ_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OverflowError, OSError, ValueError)

ENCRYPTED_NOTE = ("encrypted: the help of LOGO!Soft Comfort 04/2026 (p. 62) says diagrams saved by V8.3 or later "
                  "are encrypted; this reader does not decrypt them")


class Member:
    """One zip entry: its name, its declared uncompressed size, and for a circuit file its kind."""

    __slots__ = ("name", "size", "kind")

    def __init__(self, name: str, size: int, kind: Optional[str]):
        self.name = name
        self.size = size
        self.kind = kind

    def __repr__(self) -> str:
        return "<Member %r %d bytes %s>" % (self.name, self.size, self.kind)


class Container:
    """kind: PLAIN, ENCRYPTED, ZIP or UNKNOWN. header: the four ints of a stream, else None.
    members: a zip's entries. reason: why a file is UNKNOWN.

    A zip is opened once, by `classify`, and `read_member` reads from that open archive: reopening
    would parse the whole directory again for every member.
    """

    __slots__ = ("kind", "header", "members", "reason", "_archive", "_inflated")

    def __init__(self, kind: str, header: Optional[Tuple[int, int, int, int]] = None, members: Tuple[Member, ...] = (),
                 reason: str = "", archive: Optional[zipfile.ZipFile] = None):
        self.kind = kind
        self.header = header
        self.members = members
        self.reason = reason
        self._archive = archive
        self._inflated = 0

    def read_member(self, name: str, limit: int = MAX_MEMBER_BYTES) -> bytes:
        """One zip member, read in memory, never to disk.

        Only stored and deflated members are opened. The declared size is checked before anything is
        inflated, and counted against the total before the read starts and never given back, so a
        member that fails its checksum, or one listed many times, spends it too. zipfile stops an entry
        at its declared size (checked on 3.9 and 3.14) and the read is asked for that size and no more: a
        read of `limit` bytes makes the decompressor inflate up to `limit` first and cut the result after,
        which for many entries that share one deflate stream is `limit` bytes of work each.
        """
        if self._archive is None:
            raise LscError("not a zip project")
        try:
            info = self._archive.getinfo(name)
            if info.compress_type not in OPENED_METHODS:
                raise LscError("member %r uses compression method %d, which is not read (stored and deflate are)" % (name, info.compress_type))
            if info.file_size > limit:
                raise LscError("member %r declares %d bytes, over the %d byte limit" % (name, info.file_size, limit))
            if self._inflated + info.file_size > MAX_MEMBERS_TOTAL:
                raise LscError("members read so far and %r together pass %d bytes" % (name, MAX_MEMBERS_TOTAL))
            self._inflated += info.file_size
            content = _read_entry(self._archive, info, info.file_size)
        except LscError:
            raise
        except KeyError:
            raise LscError("no member named %r" % name)
        except _ZIP_READ_ERRORS as exc:
            raise LscError("member %r cannot be read (%s: %s)" % (name, type(exc).__name__, exc))
        return content


def read_regular(path: str, cap: int) -> bytes:
    """The bytes of a regular file of at most `cap` bytes. Opened without blocking and checked with fstat, so a named pipe is refused
    instead of waited for, and read for at most cap + 1 bytes, so a file that grows after the size check is refused too."""
    try:
        handle = os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)), "rb")
    except OSError as exc:
        raise LscError("%s: cannot be read (%s)" % (path, exc.strerror or exc))
    try:
        with handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise LscError("%s: cannot be read (not a regular file)" % path)
            if info.st_size > cap:
                raise LscError("%s: %d bytes is over the %d byte limit" % (path, info.st_size, cap))
            data = handle.read(cap + 1)
    except OSError as exc:
        raise LscError("%s: cannot be read (%s)" % (path, exc.strerror or exc))
    if len(data) > cap:
        raise LscError("%s: more than %d bytes: over the limit" % (path, cap))
    return data


def read_file(path: str) -> bytes:
    """The file's bytes, refusing one over MAX_FILE_BYTES before reading it, and anything that is not a regular file."""
    return read_regular(path, MAX_FILE_BYTES)


def classify(data: bytes) -> Container:
    if data[:4] == MAGIC:
        return _classify_stream(data)
    if data[:4] == ZIP_MAGIC:
        return _classify_zip(data)
    return Container(UNKNOWN, reason="neither a Java serialization stream nor a zip file")


def _classify_stream(data: bytes) -> Container:
    first = data[4:6]
    if first == PLAIN_BLOCK and len(data) >= 6 + HEADER_INTS.size:
        return Container(PLAIN, header=HEADER_INTS.unpack_from(data, 6))
    if first == ENCRYPTED_BLOCK and len(data) >= 6 + HEADER_INTS.size:
        return Container(ENCRYPTED, header=HEADER_INTS.unpack_from(data, 6))
    return Container(UNKNOWN, reason="a Java serialization stream, but its first block is not an LSC header")


def _classify_zip(data: bytes) -> Container:
    try:
        archive = _open_zip(data)
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            raise LscError("zip project with %d members, over the %d the reader lists" % (len(infos), MAX_MEMBERS))
        _refuse_shared_bytes(infos, len(data))
        members = tuple(_member(archive, info) for info in infos)
        _refuse_repeated_names(infos)
    except LscError as exc:
        return Container(UNKNOWN, reason=exc.reason)
    except _ZIP_READ_ERRORS as exc:
        return Container(UNKNOWN, reason="unreadable zip (%s)" % exc)
    return Container(ZIP, members=members, archive=archive)


def _refuse_repeated_names(infos: List[zipfile.ZipInfo]) -> None:
    """zipfile finds a member by its name and returns the last of that name: the others would never be read, and that one would be
    read (and inflated) once for each."""
    if len({info.filename for info in infos}) != len(infos):
        raise LscError("zip project with two members of one name, which cannot be told apart: not read")


def classify_member(data: bytes) -> Container:
    """`classify` for the bytes of a zip member. A zip inside a zip is not opened, so its entries are never listed or read."""
    if data[:4] == ZIP_MAGIC:
        return Container(UNKNOWN, reason="a zip inside a zip, which is not opened")
    return classify(data)


def _refuse_shared_bytes(infos: List[zipfile.ZipInfo], size: int) -> None:
    """Entries whose compressed sizes add up to more than the whole file share bytes, and each pass over such an entry does the
    work again. Not every zipfile notices an overlap (3.9.2 and 3.9.6 do not), so this is checked before any entry is opened;
    after it, reading every entry once reads at most `size` compressed bytes."""
    total = sum(info.compress_size for info in infos)
    if total > size:
        raise LscError("zip entries overlap: their compressed sizes add up to %d bytes in a file of %d: possible zip bomb, not read" % (total, size))


def _open_zip(data: bytes) -> zipfile.ZipFile:
    """Open an archive after checking, from its end record, that its directory is small.

    zipfile parses the whole central directory into memory, and a file under the size limit can
    hold hundreds of thousands of entries.
    """
    end = data.rfind(ZIP_END)
    if end < 0 or end + 22 > len(data):
        raise LscError("zip has no end record")
    if data[max(end - 20, 0):max(end - 16, 0)] == ZIP64_LOCATOR:
        raise LscError("zip64 project: its sizes are read from a record this reader does not check, so it is not opened")
    directory_size = struct.unpack_from("<I", data, end + 12)[0]
    if directory_size > ZIP_DIRECTORY_CAP:
        raise LscError("zip directory of %d bytes is over the %d byte limit" % (directory_size, ZIP_DIRECTORY_CAP))
    return zipfile.ZipFile(io.BytesIO(data))


def _read_entry(archive: zipfile.ZipFile, info: zipfile.ZipInfo, size: int) -> bytes:
    """The first `size` bytes of an entry. Entries that overlap (a zip bomb shape) are refused, however this Python's zipfile notices them.
    Measured: for entries with one header offset 3.14.8 warns (and so do 3.12.14 and 3.13.13) and the warning prints the entry's name,
    whole, to stderr, while 3.12.3 and 3.11.13 raise BadZipFile with the name in its message (3.9.25 by CI); for a partial overlap
    (different header offsets) 3.14.8 and 3.12.3 both raise; 3.9.2 and 3.9.6 check neither. Either way the name would reach the terminal
    uncapped, so both become the same LscError, with the name escaped and cut. A warning about anything else is a refusal in its own
    words. Any other BadZipFile goes on as it was: the caller calls the member unreadable."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            with archive.open(info) as stream:
                return stream.read(size)
        except Warning as warned:
            if str(warned).startswith(OVERLAP_MESSAGE):
                raise _overlap_refusal(info)
            raise LscError("zipfile warned while opening entry %s (%s), so it is not read" % (
                quote_text(info.filename, NAME_SHOWN), quote_text(warned, NAME_SHOWN)))
        except zipfile.BadZipFile as exc:
            if str(exc).startswith(OVERLAP_MESSAGE):  # zipfile has no subclass for it: the message is all there is to tell it by
                raise _overlap_refusal(info)
            raise


def _overlap_refusal(info: zipfile.ZipInfo) -> LscError:
    return LscError("zip entries overlap (entry %s shares bytes with another): possible zip bomb, not read" % quote_text(info.filename, NAME_SHOWN))


def _member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> Member:
    kind = None
    if info.filename.lower().endswith(CIRCUIT_SUFFIXES):
        if info.compress_type not in OPENED_METHODS:
            return Member(info.filename, info.file_size, UNKNOWN)
        try:
            kind = classify_member(_read_entry(archive, info, SNIFF_BYTES)).kind
        except LscError:  # overlapping entries: the whole archive is refused, not listed with an unknown member
            raise
        except _ZIP_READ_ERRORS:
            kind = UNKNOWN
    return Member(info.filename, info.file_size, kind)


def parse_stream(data: bytes, budget: Optional[CellBudget] = None) -> Stream:
    """Parse a plain LSC stream into its object graph. An encrypted file, a zip or anything else is an LscError.

    `budget` is shared by the streams of one zip project (the stored values they may build together); with none, the stream gets its own."""
    info = classify(data)
    if info.kind == ENCRYPTED:
        raise LscError(ENCRYPTED_NOTE)
    if info.kind != PLAIN:
        raise LscError("not a plain LSC stream: " + (info.reason or info.kind))
    items, handles, end, cells = read_objects(data, budget)
    return Stream(info.header, items[1:], handles, end, len(data), cells)  # items[0] is the header block classify read
