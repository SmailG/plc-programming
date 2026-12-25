#!/usr/bin/env python3
"""Turn a plain LOGO!Soft Comfort function block diagram (`.lsc`) into the plugin's `.logospec` text, or compare a design with one.

    lsc_to_logospec.py FILE.lsc [-o OUT.logospec] [--base 230RC] [--module "DM8 230R"]...
    lsc_to_logospec.py FILE.lsc --compare DESIGNED.logospec

Convert: the spec goes to stdout (or OUT), a summary to stderr. Exit 0 every block, connection, parameter and assignment the spec can
express was read, 1 it was converted with unknowns (a `?` for a parameter that is not decoded, or a `#` comment for something the spec
cannot carry), 2 refused or unreadable (encrypted, not an LSC file, damaged, a ladder program, a block class with no mapping, a device
class the spec does not cover). The base module and expansion modules are not stored in the files read so far: give them with --base and
--module, or the spec has no BASE line and the validator reports that. The program-wide settings a file stores are named in a
`# Not read` header line and are not an unknown: they are outside the exit codes.

Compare: one line per difference between the design and the file, by block number, then a count. Exit 0 identical (everything the spec
can express matched) and nothing left uncompared, 1 differences, 3 no difference found but items not compared (everything the converter
could not carry out of the file, listed under its block: this is NOT "identical"), 2 could not compare (the file is refused, or the
design cannot be read or has an error the validator reports, which are printed). One fixed note, printed every time before the count,
says the program-wide settings are not read and not compared; they are no part of any exit code.

-o writes only a regular file or a new one: a symbolic link, a named pipe or a device is refused (exit 2). Redirected output
is UTF-8. A standard output that is needed and closed, or whose reader is gone, is exit 2. A compare prints at most 2000 lines of each list.

A file saved encrypted is reported and never read. Strings from the file are printed escaped or cleaned. Standard library only; Python 3.9+.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare, design_errors, flag_notes  # noqa: E402
from lscstream.circuit_model import Circuit, LscUnsupported, safe_text  # noqa: E402
from lscstream.circuit_tables import NOT_READ_FIELDS  # noqa: E402
from lscstream.container import ENCRYPTED, ENCRYPTED_NOTE, PLAIN, ZIP, classify, parse_stream, read_file, read_regular  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from lscstream.model import Stream  # noqa: E402
from lscstream.output import forget_closed_stdout, silence_stdout, write_file  # noqa: E402
from plccheck.findings import Finding  # noqa: E402
from plccheck.tabular import decode  # noqa: E402

EXIT_OK, EXIT_UNKNOWNS, EXIT_REFUSED = 0, 1, 2
EXIT_IDENTICAL, EXIT_DIFFERENT, EXIT_CANNOT, EXIT_UNCOMPARED = 0, 1, 2, 3
MAX_SPEC_BYTES = 256 * 1024  # of a design: a full 400-block spec written by hand is far under it
MAX_COMPARE_LINES = 2000  # of each list a compare prints; the counts and the exit code are over the whole list
MAX_DESIGN_ERRORS = 20  # of the validator's errors in a design that are printed
SETTINGS_NOTE = ("note: program-wide settings (%s) are not read and not compared; they are no unknown and do not change the exit code; "
                 "decimal places a block stores are listed with the block"
                 % ", ".join(NOT_READ_FIELDS))
GUESSED_NOTE = ("note: the design is not UTF-8 or UTF-16 and was read as cp1252, a guess: letters outside Western European may be read wrong "
                "and show as a different name; save it as UTF-8 to be sure")
MAX_LINE = 400  # of one line printed from a finding or a message
CIRCUIT_SUFFIXES = (".lsc", ".lld", ".mnp")  # an output with one of these names is refused: it would pass for a circuit file
_MODULE_NAME = re.compile(r"[ -~]{1,60}")  # printable ASCII only, which is what the names of the spec are (`230RC`, `DM8 230R`, `LOGO! 24CE`)


def load_circuit(path: str) -> Tuple[Stream, Circuit]:
    """The stream and circuit of a plain FBD file; any other file is an LscError that says why, in the container layer's words."""
    data = read_file(path)
    info = classify(data)
    if info.kind == ENCRYPTED:
        raise LscError(ENCRYPTED_NOTE)
    if info.kind == ZIP:
        raise LscError("a zip (.mnp network project): extract the .lsc inside and convert that")
    if info.kind != PLAIN:
        raise LscError("not a circuit file: " + info.reason)
    stream = parse_stream(data)
    return stream, extract_circuit(stream)


def convert(args: argparse.Namespace) -> int:
    stream, circuit = load_circuit(args.file)
    header = stream.header
    text = write_logospec(circuit, Path(args.file).name, "%d.%d" % header[:2], (stream.hardware_class() or "").rsplit(".", 1)[-1],
                          args.base, args.module)
    if args.output is not None:
        write_file(args.output, text)
    else:
        sys.stdout.write(text)
        sys.stdout.flush()  # a reader that is gone is an error before the summary says what was converted
    unknowns = circuit.total_unknowns()
    print("lsc_to_logospec: %d blocks, %d assignments, %d unknowns (? placeholders and items not carried)" % (
        len(circuit.blocks), len(circuit.assigns), unknowns), file=sys.stderr)
    return EXIT_OK if unknowns == 0 else EXIT_UNKNOWNS


def run_compare(args: argparse.Namespace) -> int:
    text, encoding = decode(read_regular(args.compare, MAX_SPEC_BYTES))  # as the validator reads it: a BOM, UTF-16, or else cp1252
    errors = design_errors(text)  # the validator's errors, a missing LOGO or BASE line included; its warnings do not stop the compare
    if errors:
        for finding in errors[:MAX_DESIGN_ERRORS]:
            print(safe_text(finding.format(args.compare), MAX_LINE), file=sys.stderr)
        raise LscError("the designed spec has %d error(s) the validator reports, so it cannot be compared" % len(errors))
    designed, _ = circuit_from_spec(text)
    _, actual = load_circuit(args.file)
    differences, not_compared = compare(designed, actual)
    _print_findings(differences, args.compare)
    if not_compared:
        print("not compared (items the file holds that the spec cannot carry, and a ? or a word without a value in the design):")
        _print_findings(not_compared, args.compare)
    print(SETTINGS_NOTE)
    if "guessed" in encoding:
        print(GUESSED_NOTE)
    for note in flag_notes(designed, actual):
        print(safe_text(note, MAX_LINE))
    print("%d difference(s), %d item(s) not compared; compared by block number only" % (len(differences), len(not_compared)))
    if differences:
        return EXIT_DIFFERENT
    if not_compared:
        print("no difference found, but %d item(s) were not compared: this is not a statement that the two are identical" % len(not_compared))
        return EXIT_UNCOMPARED
    return EXIT_IDENTICAL


def _print_findings(findings: List[Finding], path: str) -> None:
    for finding in findings[:MAX_COMPARE_LINES]:
        print(safe_text(finding.format(path), MAX_LINE))
    if len(findings) > MAX_COMPARE_LINES:
        print("... and %d more" % (len(findings) - MAX_COMPARE_LINES))


def _module_name(text: str) -> str:
    if not _MODULE_NAME.fullmatch(text) or not text.strip():
        raise argparse.ArgumentTypeError("%s is not a module name: 1 to 60 printable ASCII characters, no line breaks" % safe_text(text, 40))
    return text


def _refuse_output(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """The output must not be the input (by any spelling, link or hard link) and must not be named like a circuit file."""
    if args.output.lower().endswith(CIRCUIT_SUFFIXES):
        parser.error("-o %s: an output named like a circuit file (%s) is refused" % (safe_text(args.output, 80), ", ".join(CIRCUIT_SUFFIXES)))
    if os.path.exists(args.output) and os.path.exists(args.file) and os.path.samefile(args.output, args.file):  # any spelling, link or hard link
        parser.error("-o %s is the same file as the input: it would be overwritten" % safe_text(args.output, 80))


def _make_output_safe() -> None:
    """Redirected output is UTF-8, so that a spec written to a file is read back as it was. A terminal that cannot encode a
    character (cp1252) gets an escape for it instead of a traceback. Only stdout needs it: Python's stderr already escapes."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is None:
        return
    if sys.stdout.isatty():
        reconfigure(errors="backslashreplace")
    else:
        reconfigure(encoding="utf-8", errors="backslashreplace")


def _run(args: argparse.Namespace) -> int:
    if sys.stdout is None and args.output is None:
        raise LscError("there is no standard output to write to")
    code = run_compare(args) if args.compare is not None else convert(args)  # an empty name (an unset variable) is no file, not no option
    if sys.stdout is not None:
        sys.stdout.flush()  # inside the caller's try: what cannot be written is exit 2, not a traceback at shutdown
    return code


def main(argv: Optional[List[str]] = None) -> int:
    forget_closed_stdout()
    _make_output_safe()
    parser = argparse.ArgumentParser(description="Convert a plain LOGO!Soft Comfort .lsc to .logospec, or compare a designed spec with one.")
    parser.add_argument("file", help="a plain function block diagram (.lsc)")
    parser.add_argument("-o", "--output", help="write the spec here instead of stdout")
    parser.add_argument("--base", type=_module_name, help="the base module, as BASE writes it (not stored in the file)")
    parser.add_argument("--module", type=_module_name, action="append", default=[], help="an expansion module, as MODULE writes it (repeatable)")
    parser.add_argument("--compare", metavar="DESIGNED", help="compare this designed .logospec with the circuit in FILE")
    args = parser.parse_args(argv)
    if args.compare is not None and (args.base or args.module or args.output is not None):
        parser.error("--compare cannot be combined with --base, --module or -o: they belong to the conversion")
    if args.output is not None:
        _refuse_output(args, parser)
    try:
        return _run(args)
    except (LscError, OSError, UnicodeDecodeError) as exc:
        print("lsc_to_logospec: %s%s" % ("refused: " if isinstance(exc, LscUnsupported) else "", safe_text(exc, 300)), file=sys.stderr)
    except Exception as exc:  # nothing planned for this: exit 2, never the 1 that means "converted with unknowns"
        print("lsc_to_logospec: unexpected error (%s): %s" % (type(exc).__name__, safe_text(exc, 300)), file=sys.stderr)
    silence_stdout()
    return EXIT_REFUSED if args.compare is None else EXIT_CANNOT


if __name__ == "__main__":
    sys.exit(main())
