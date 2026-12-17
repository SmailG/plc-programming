#!/usr/bin/env python3
"""Turn a plain LOGO!Soft Comfort function block diagram (`.lsc`) into the plugin's `.logospec` text, or compare a design with one.

    lsc_to_logospec.py FILE.lsc [-o OUT.logospec] [--base 230RC] [--module "DM8 230R"]...
    lsc_to_logospec.py FILE.lsc --compare DESIGNED.logospec

Convert: the spec goes to stdout (or OUT), a summary to stderr. Exit 0 the circuit was converted completely, 1 it was converted with
unknowns (a `?` for a parameter that is not decoded, or a `#` comment for something the spec cannot carry), 2 refused or unreadable
(encrypted, not an LSC file, damaged, a ladder program, a block class with no mapping, a device class the spec does not cover).
The base module and expansion modules are not stored in the files read so far: give them with --base and --module, or the spec has
no BASE line and the validator reports that.

Compare: one line per difference between the design and the file, by block number, then a count. Exit 0 identical, 1 differences,
2 could not compare (the file is refused, or the design has syntax errors). A `?` on either side is listed as not compared.

A file saved encrypted is reported and never read. Strings from the file are printed escaped or cleaned. Standard library only; Python 3.9+.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lscstream.circuit import extract_circuit  # noqa: E402
from lscstream.circuit_compare import circuit_from_spec, compare  # noqa: E402
from lscstream.circuit_model import Circuit, LscUnsupported, safe_text  # noqa: E402
from lscstream.container import ENCRYPTED, ENCRYPTED_NOTE, PLAIN, ZIP, classify, parse_stream, read_file  # noqa: E402
from lscstream.errors import LscError  # noqa: E402
from lscstream.logospec_text import write_logospec  # noqa: E402
from lscstream.model import Stream  # noqa: E402

EXIT_OK, EXIT_UNKNOWNS, EXIT_REFUSED = 0, 1, 2
EXIT_IDENTICAL, EXIT_DIFFERENT, EXIT_CANNOT = 0, 1, 2
MAX_SPEC_BYTES = 4 * 1024 * 1024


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
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    unknowns = circuit.total_unknowns()
    print("lsc_to_logospec: %d blocks, %d assignments, %d unknowns (? placeholders and items not carried)" % (
        len(circuit.blocks), len(circuit.assigns), unknowns), file=sys.stderr)
    return EXIT_OK if unknowns == 0 else EXIT_UNKNOWNS


def run_compare(args: argparse.Namespace) -> int:
    spec_path = Path(args.compare)
    if spec_path.stat().st_size > MAX_SPEC_BYTES:
        raise LscError("the designed spec is over %d bytes" % MAX_SPEC_BYTES)
    designed, syntax = circuit_from_spec(spec_path.read_text(encoding="utf-8"))
    if syntax or not designed.generation:
        for finding in syntax:
            print(finding.format(args.compare), file=sys.stderr)
        raise LscError("the designed spec has syntax errors: cannot compare")
    _, actual = load_circuit(args.file)
    differences, not_compared = compare(designed, actual)
    for finding in differences:
        print(finding.format(args.compare))
    if not_compared:
        print("not compared (a ? on either side):")
        for finding in not_compared:
            print(finding.format(args.compare))
    print("%d difference(s), %d item(s) not compared; compared by block number only" % (len(differences), len(not_compared)))
    return EXIT_IDENTICAL if not differences else EXIT_DIFFERENT


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Convert a plain LOGO!Soft Comfort .lsc to .logospec, or compare a designed spec with one.")
    parser.add_argument("file", help="a plain function block diagram (.lsc)")
    parser.add_argument("-o", "--output", help="write the spec here instead of stdout")
    parser.add_argument("--base", help="the base module, as BASE writes it (not stored in the file)")
    parser.add_argument("--module", action="append", default=[], help="an expansion module, as MODULE writes it (repeatable)")
    parser.add_argument("--compare", metavar="DESIGNED", help="compare this designed .logospec with the circuit in FILE")
    args = parser.parse_args(argv)
    try:
        return run_compare(args) if args.compare else convert(args)
    except (LscError, OSError, UnicodeDecodeError) as exc:
        print("lsc_to_logospec: %s%s" % ("refused: " if isinstance(exc, LscUnsupported) else "", safe_text(exc, 300)), file=sys.stderr)
    return EXIT_REFUSED if not args.compare else EXIT_CANNOT


if __name__ == "__main__":
    sys.exit(main())
