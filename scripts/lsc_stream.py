#!/usr/bin/env python3
"""Look inside a Siemens LOGO!Soft Comfort circuit file without the program.

    lsc_stream.py FILE [--summary]

FILE is a `.lsc` (function block diagram) or `.lld` (ladder) file, or a `.mnp` network project.
The summary prints the file's kind, the four header ints, the saving program's version, the
hardware class of the wiring diagram, a count of objects per class and the bytes left unread.
A `.mnp` is a zip: its members are listed and each plain circuit in it is summarised.

Files saved by Soft Comfort V8.3 or later are encrypted. They are recognised and reported;
nothing here tries to read them. The format of the others is a Java Object Serialization stream,
observed on public sample files; it is not documented by Siemens. This is the container layer:
it does not read circuits out of the stream.

Strings stored in the file (block texts, names, the stored password field) are never printed.

Exit: 0 every circuit was read, 1 a file was recognised but not read (encrypted, or a zip member
that was not a plain circuit), 2 usage or a file that is unreadable or damaged.
Standard library only; Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lscstream.container import (  # noqa: E402
    ENCRYPTED, ENCRYPTED_NOTE, PLAIN, ZIP, Container, classify, parse_stream, read_file, read_member,
)
from lscstream.errors import LscError  # noqa: E402

EXIT_OK, EXIT_NOT_READ, EXIT_FATAL = 0, 1, 2


def _header_line(info: Container) -> str:
    major, minor, zoom, figures = info.header or (0, 0, 0, 0)
    return "header: %r  (saver %d.%d, zoom-like value %d, %d figure objects)" % (list(info.header or ()), major, minor, zoom, figures)


def summarize_stream(data: bytes, indent: str = "") -> Tuple[List[str], int]:
    """Summary lines and an exit code for the bytes of one circuit file."""
    info = classify(data)
    lines = ["kind: " + info.kind, "size: %d bytes" % len(data)]
    if info.header is not None:
        lines.append(_header_line(info))
    if info.kind == ENCRYPTED:
        lines.append(ENCRYPTED_NOTE)
        return [indent + line for line in lines], EXIT_NOT_READ
    if info.kind != PLAIN:
        lines.append("not a circuit file: " + info.reason)
        return [indent + line for line in lines], EXIT_FATAL
    try:
        stream = parse_stream(data)
    except LscError as exc:
        leftover = len(data) - (exc.offset or 0)
        lines += ["damaged: %s" % exc, "leftover bytes: %d (from offset %d)" % (leftover, exc.offset or 0)]
        return [indent + line for line in lines], EXIT_FATAL
    version = stream.saver_version()
    lines.append("saver version: " + ("none in the file" if version is None else "%s.%s.%s built %s" % (
        version.get("majorVersion", default="?"), version.get("minorVersion", default="?"),
        version.get("buildVersion", default="?"), version.get("buildTime", default="?"))))
    lines.append("hardware class: %s" % stream.hardware_class())
    histogram = stream.histogram()
    lines.append("objects: %d instances of %d classes, %d handles" % (sum(histogram.values()), len(histogram), len(stream.handles)))
    lines.append("leftover bytes: %d" % (stream.size - stream.end_offset))
    lines += ["  %6d %s" % (count, name) for name, count in sorted(histogram.items(), key=lambda kv: (-kv[1], kv[0]))]
    return [indent + line for line in lines], EXIT_OK


def summarize_zip(data: bytes, info: Container) -> Tuple[List[str], int]:
    lines = ["kind: zip", "size: %d bytes" % len(data), "members: %d" % len(info.members)]
    code = EXIT_OK
    for member in info.members:
        lines.append("member %s: %d bytes, %s" % (ascii(member.name), member.size, member.kind or "not a circuit file"))
    for member in info.members:
        if member.kind is None:
            continue
        lines.append("--- member %s" % ascii(member.name))
        try:
            inner = read_member(data, member.name)
        except LscError as exc:
            lines.append("  damaged: %s" % exc)
            code = max(code, EXIT_FATAL)
            continue
        inner_lines, inner_code = summarize_stream(inner, "  ")
        lines += inner_lines
        code = max(code, inner_code)
    return lines, code


def summarize(path: str) -> Tuple[List[str], int]:
    data = read_file(path)
    info = classify(data)
    if info.kind == ZIP:
        return summarize_zip(data, info)
    return summarize_stream(data)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Summarise a LOGO!Soft Comfort circuit file (.lsc, .lld, .mnp).")
    parser.add_argument("file")
    parser.add_argument("--summary", action="store_true", help="print the summary (the default and only mode)")
    args = parser.parse_args(argv)
    try:
        lines, code = summarize(args.file)
    except LscError as exc:
        print("lsc_stream: %s" % exc, file=sys.stderr)
        return EXIT_FATAL
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
