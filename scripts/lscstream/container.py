"""What kind of file this is, the members of a `.mnp` zip, and the entry point that parses a stream.

    data = read_file(path)                  # bytes, size-capped
    info = classify(data)                   # Container: kind, header ints, zip members
    stream = parse_stream(data)             # Stream, for kind PLAIN only
    inner = info.read_member(member.name)   # bytes of a zip member, read in memory under caps

Kinds are told apart from the first bytes only. An encrypted file (header `ac ed 00 05 77 71`) is
reported as such and never read further: nothing here attempts to decrypt it.
"""

from __future__ import annotations

import io
import os
import struct
import zipfile
import zlib
from typing import Optional, Tuple

from .errors import LscError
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
ZIP_DIRECTORY_CAP = 256 * 1024   # a project holds a handful of entries; a longer directory is parsed eagerly into memory
MAX_MEMBER_BYTES = MAX_FILE_BYTES
MAX_MEMBERS_TOTAL = 4 * MAX_MEMBER_BYTES   # inflated bytes one container hands out, over all its members
SNIFF_BYTES = 64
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

        The declared size is checked before anything is inflated. zipfile stops an entry at its
        declared size (checked on 3.9 and 3.14) and the read is asked for at most `limit` bytes
        besides. What this container has returned in total is capped too, so many members just under
        the limit cannot add up.
        """
        if self._archive is None:
            raise LscError("not a zip project")
        try:
            info = self._archive.getinfo(name)
            if info.file_size > limit:
                raise LscError("member %r declares %d bytes, over the %d byte limit" % (name, info.file_size, limit))
            if self._inflated + info.file_size > MAX_MEMBERS_TOTAL:
                raise LscError("members read so far and %r together pass %d bytes" % (name, MAX_MEMBERS_TOTAL))
            with self._archive.open(info) as stream:
                content = stream.read(limit)
        except LscError:
            raise
        except KeyError:
            raise LscError("no member named %r" % name)
        except _ZIP_READ_ERRORS as exc:
            raise LscError("member %r cannot be read (%s: %s)" % (name, type(exc).__name__, exc))
        self._inflated += len(content)
        return content


def read_file(path: str) -> bytes:
    """The file's bytes, refusing one over MAX_FILE_BYTES before reading it."""
    try:
        size = os.stat(path).st_size
        if size > MAX_FILE_BYTES:
            raise LscError("%s: %d bytes is over the %d byte limit" % (path, size, MAX_FILE_BYTES))
        with open(path, "rb") as handle:
            return handle.read(MAX_FILE_BYTES)
    except OSError as exc:
        raise LscError("%s: cannot be read (%s)" % (path, exc.strerror or exc))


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
        members = tuple(_member(archive, info) for info in archive.infolist())
    except LscError as exc:
        return Container(UNKNOWN, reason=exc.reason)
    except _ZIP_READ_ERRORS as exc:
        return Container(UNKNOWN, reason="unreadable zip (%s)" % exc)
    return Container(ZIP, members=members, archive=archive)


def _open_zip(data: bytes) -> zipfile.ZipFile:
    """Open an archive after checking, from its end record, that its directory is small.

    zipfile parses the whole central directory into memory, and a file under the size limit can
    hold hundreds of thousands of entries.
    """
    end = data.rfind(ZIP_END)
    if end < 0 or end + 22 > len(data):
        raise LscError("zip has no end record")
    directory_size = struct.unpack_from("<I", data, end + 12)[0]
    if directory_size > ZIP_DIRECTORY_CAP:
        raise LscError("zip directory of %d bytes is over the %d byte limit (or zip64, which is not read)"
                       % (directory_size, ZIP_DIRECTORY_CAP))
    return zipfile.ZipFile(io.BytesIO(data))


def _member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> Member:
    kind = None
    if info.filename.lower().endswith(CIRCUIT_SUFFIXES):
        try:
            with archive.open(info) as stream:
                kind = classify(stream.read(SNIFF_BYTES)).kind
        except _ZIP_READ_ERRORS:
            kind = UNKNOWN
    return Member(info.filename, info.file_size, kind)


def parse_stream(data: bytes) -> Stream:
    """Parse a plain LSC stream into its object graph. An encrypted file, a zip or anything else is an LscError."""
    info = classify(data)
    if info.kind == ENCRYPTED:
        raise LscError(ENCRYPTED_NOTE)
    if info.kind != PLAIN:
        raise LscError("not a plain LSC stream: " + (info.reason or info.kind))
    items, handles, end, cells = read_objects(data)
    return Stream(info.header, items[1:], handles, end, len(data), cells)  # items[0] is the header block classify read
