#!/usr/bin/env python3
"""Look inside a Siemens LOGO!Soft Comfort circuit file without the program.

    lsc_stream.py FILE [--summary]

FILE is a `.lsc` (function block diagram) or `.lld` (ladder) file, or a `.mnp` network project.
The summary prints the file's kind, the four header ints, the saving program's version, the
class of the circuit's wiring diagram and of its hardware, a count of objects per class and the
bytes left unread. A `.mnp` is a zip: its members are listed and each plain circuit in it is summarised.

Some circuit files are encrypted (Soft Comfort help 04/2026 p. 62: circuit diagrams saved in V8.3 or
later). They are recognised by their first block and reported; nothing here tries to read them. The
rest are Java Object Serialization streams, observed on public sample files and not documented by
Siemens. This is the container layer: it does not read circuits out of the stream.

The only text from a file that is printed is class names, the saving program's version fields (major, minor, build,
build time), the zip member names and the messages that quote them. Each is escaped (anything but printable ASCII
becomes `\\n`, `\\x1b`, `\\u00e9`) and cut at 120 characters, and class names, member names and a version field that is not digits stand in quotes; the class list shows 40 rows and the member list 64,
each with a count of the rest. Block texts, names, comments and the stored password field are never printed.

Exit: 0 every circuit was read, 1 a file was recognised but not read (encrypted, or circuit members past the 64 summarised),
2 usage, or a file or a zip member that is unreadable, damaged or not a circuit (a `.lsc` member that is junk, a zip, or
compressed in a way that is not read, such as bzip2). A zip member that meets the
budget its project shares (the members together may build as many stored values as one stream) is reported as `not read`, not as `damaged`:
the members before it used the budget, and nothing is known about the member itself.
Standard library only; Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lscstream.circuit_model import quote_text, safe_text  # noqa: E402
from lscstream.container import (  # noqa: E402
    ENCRYPTED, ENCRYPTED_NOTE, PLAIN, ZIP, Container, classify, classify_member, parse_stream, read_file,
)
from lscstream.errors import LscBudgetSpent, LscError  # noqa: E402
from lscstream.byte_reader import CellBudget  # noqa: E402
from lscstream.output import forget_closed_stdout, silence_stdout  # noqa: E402

EXIT_OK, EXIT_NOT_READ, EXIT_FATAL = 0, 1, 2
_DIGITS = re.compile(r"[0-9 .:/?-]+")
MAX_TEXT = 120        # characters of one string from a file
MAX_MESSAGE = 300     # characters of an error message that quotes one
MAX_VERSION_FIELD = 40
MAX_CLASS_ROWS = 40   # rows of the class histogram
MAX_MEMBER_ROWS = 64  # members listed, and circuit members summarised


def _text(value: object, limit: int = MAX_TEXT) -> str:
    """Text that came from a file, safe for a terminal and for line-based reading: escaped, cut."""
    return safe_text(value, limit)


def _version_field(value: object) -> str:
    """A version number or a date in digits as it is; any other text is the file's own words, so it stands in quotes."""
    text = _text(value, MAX_VERSION_FIELD)
    return text if _DIGITS.fullmatch(text) else quote_text(value, MAX_VERSION_FIELD)


def _header_line(info: Container) -> str:
    major, minor, zoom, figures = info.header or (0, 0, 0, 0)
    return "header: %r  (saver %d.%d, zoom-like value %d, %d figure objects)" % (list(info.header or ()), major, minor, zoom, figures)


def summarize_stream(data: bytes, indent: str = "", budget: Optional[CellBudget] = None,
                     info: Optional[Container] = None) -> Tuple[List[str], int]:
    """Summary lines and an exit code for the bytes of one circuit file; `info` for a caller that has classified them."""
    info = info or classify(data)
    lines = ["kind: " + info.kind, "size: %d bytes" % len(data)]
    if info.header is not None:
        lines.append(_header_line(info))
    if info.kind == ENCRYPTED:
        lines.append(ENCRYPTED_NOTE)
        return [indent + line for line in lines], EXIT_NOT_READ
    if info.kind != PLAIN:
        lines.append("not a circuit file: " + _text(info.reason, MAX_MESSAGE))
        return [indent + line for line in lines], EXIT_FATAL
    try:
        stream = parse_stream(data, budget)
    except LscBudgetSpent as exc:  # the members before this one used the budget: nothing is known about this one
        lines.append("not read: %s" % _text(exc, MAX_MESSAGE))
        return [indent + line for line in lines], EXIT_FATAL
    except LscError as exc:
        leftover = len(data) - (exc.offset or 0)
        lines += ["damaged: %s" % _text(exc, MAX_MESSAGE), "leftover bytes: %d (from offset %d)" % (leftover, exc.offset or 0)]
        return [indent + line for line in lines], EXIT_FATAL
    version = stream.saver_version()
    lines.append("saver version: " + ("none in the file" if version is None else "%s.%s.%s built %s" % tuple(
        _version_field(version.get(name, default="?")) for name in ("majorVersion", "minorVersion", "buildVersion", "buildTime"))))
    diagram = stream.wiring_diagram()
    lines.append("wiring diagram: %s" % ("none" if diagram is None else quote_text(diagram.class_name, MAX_TEXT)))
    hardware = stream.hardware_class()
    lines.append("hardware class: %s" % ("none" if hardware is None else quote_text(hardware, MAX_TEXT)))
    histogram = stream.histogram()
    lines.append("objects: %d instances of %d classes, %d handles" % (sum(histogram.values()), len(histogram), len(stream.handles)))
    lines.append("leftover bytes: %d" % (stream.size - stream.end_offset))
    ranked = sorted(histogram.items(), key=lambda kv: (-kv[1], kv[0]))
    lines += ["  %6d %s" % (count, quote_text(name, MAX_TEXT)) for name, count in ranked[:MAX_CLASS_ROWS]]
    if len(ranked) > MAX_CLASS_ROWS:
        lines.append("  ... and %d more classes (%d instances)" % (len(ranked) - MAX_CLASS_ROWS, sum(count for _, count in ranked[MAX_CLASS_ROWS:])))
    return [indent + line for line in lines], EXIT_OK


def summarize_zip(data: bytes, info: Container) -> Tuple[List[str], int]:
    lines = ["kind: zip", "size: %d bytes" % len(data), "members: %d" % len(info.members)]
    code = EXIT_OK
    for member in info.members[:MAX_MEMBER_ROWS]:
        lines.append("member %s: %d bytes, %s" % (quote_text(member.name, MAX_TEXT), member.size, member.kind or "not a circuit file"))
    if len(info.members) > MAX_MEMBER_ROWS:
        lines.append("... and %d more members" % (len(info.members) - MAX_MEMBER_ROWS))
    circuits = [member for member in info.members if member.kind is not None]
    budget = CellBudget()  # the members share what one stream may build
    for member in circuits[:MAX_MEMBER_ROWS]:
        lines.append("--- member %s" % quote_text(member.name, MAX_TEXT))
        try:
            inner = info.read_member(member.name)
        except LscError as exc:
            lines.append("  damaged: %s" % _text(exc, MAX_MESSAGE))
            code = max(code, EXIT_FATAL)
            continue
        inner_lines, inner_code = summarize_stream(inner, "  ", budget, classify_member(inner))
        lines += inner_lines
        code = max(code, inner_code)
    if len(circuits) > MAX_MEMBER_ROWS:
        lines.append("%d more circuit members not summarised" % (len(circuits) - MAX_MEMBER_ROWS))
        code = max(code, EXIT_NOT_READ)
    return lines, code


def summarize(path: str) -> Tuple[List[str], int]:
    data = read_file(path)
    info = classify(data)
    if info.kind == ZIP:
        return summarize_zip(data, info)
    return summarize_stream(data)


def _make_output_safe() -> None:
    """A console that cannot encode a character gets an escape for it instead of a traceback. What this prints is already escaped ASCII;
    Python's stderr escapes what it cannot encode by itself."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="backslashreplace")


def main(argv: Optional[List[str]] = None) -> int:
    forget_closed_stdout()
    _make_output_safe()
    parser = argparse.ArgumentParser(description="Summarise a LOGO!Soft Comfort circuit file (.lsc, .lld, .mnp).")
    parser.add_argument("file")
    parser.add_argument("--summary", action="store_true", help="print the summary (the default and only mode)")
    args = parser.parse_args(argv)
    try:
        lines, code = summarize(args.file)
    except LscError as exc:
        print("lsc_stream: %s" % _text(exc, MAX_MESSAGE), file=sys.stderr)
        return EXIT_FATAL
    except Exception as exc:  # nothing planned for this: exit 2, never the 1 that means "recognised but not read"
        print("lsc_stream: unexpected error (%s): %s" % (type(exc).__name__, _text(exc, MAX_MESSAGE)), file=sys.stderr)
        return EXIT_FATAL
    return _write(lines, code)


def _write(lines: List[str], code: int) -> int:
    """Print the summary; with no standard output, or a reader that is gone, exit 2."""
    try:
        if sys.stdout is None:
            raise OSError("there is no standard output")
        print("\n".join(lines))
        sys.stdout.flush()
    except (OSError, ValueError) as exc:
        print("lsc_stream: the summary could not be written (%s)" % _text(exc, MAX_MESSAGE), file=sys.stderr)
        silence_stdout()
        return EXIT_FATAL
    return code


if __name__ == "__main__":
    sys.exit(main())
