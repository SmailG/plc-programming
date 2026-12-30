#!/usr/bin/env python3
"""Structural validator for PLC source and exchange files. Standard library only.

    plc_validate.py FILE_OR_DIR... [--format FMT] [--xsd SCHEMA.xsd] [--json] [--strict]
    plc_validate.py --hook      (Claude Code / Antigravity PostToolUse hook: reads the event on stdin)

Recognised: IEC ST / Siemens SCL (.st .scl), SIMATIC SD (.s7dcl), PLCopen XML TC6
v2.0/v2.01, IEC 61131-10, SimaticML, TwinCAT (.TcPOU .TcDUT .TcGVL .TcIO), Rockwell
L5X/L5K, Control Expert XEF/XSY, IEC 61499 (.fbt .adp .sub), AutomationML (.aml),
DEXPI, CSV tag lists, LOGO! circuit specs (.logospec).

A clean result means "structurally plausible". It is not a compile: no type checking,
no cross-file symbol resolution. Say so when reporting results.

Exit: 0 no errors, 1 errors (or warnings with --strict), 2 usage problem.
In --hook mode: exit 2 with the errors on stderr so Claude sees them; warnings are
returned as additionalContext; files that are not PLC files are ignored silently, and so is a
.xml, .sub or .st file with no sign of a PLC format in its content.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from plccheck.aml import check_aml  # noqa: E402
from plccheck.dexpi import check_dexpi  # noqa: E402
from plccheck.findings import Finding, error, warning  # noqa: E402
from plccheck.iec61499 import ROOTS as FB_ROOTS, check_iec61499  # noqa: E402
from plccheck.logix import check_l5k, check_l5x  # noqa: E402
from plccheck.logo import check_logo, logo_summary  # noqa: E402
from plccheck.plcopen import IEC_61131_10_NS, TC6_NAMESPACES, check_iec61131_10, check_plcopen  # noqa: E402
from plccheck.schneider import ROOTS as CX_ROOTS, check_control_expert  # noqa: E402
from plccheck.simaticml import check_simatic_sd, check_simaticml  # noqa: E402
from plccheck.st import check_st_file  # noqa: E402
from plccheck.tabular import check_csv, decode  # noqa: E402
from plccheck.twincat import check_twincat  # noqa: E402
from plccheck.xmlutil import XmlError, parse_bytes, sniff_root  # noqa: E402

FORMATS = ("st", "simatic-sd", "plcopen", "iec61131-10", "simaticml", "twincat", "l5x", "l5k",
           "control-expert", "iec61499", "aml", "dexpi", "csv", "logo")
TEXT_EXT = {".st": "st", ".scl": "st", ".iecst": "st", ".s7dcl": "simatic-sd", ".l5k": "l5k", ".csv": "csv",
            ".logospec": "logo"}
XML_EXT = {".xml", ".tcpou", ".tcdut", ".tcgvl", ".tcio", ".l5x", ".fbt", ".adp", ".sub", ".aml",
           ".xef", ".xsy", ".sys", ".res", ".dev", ".seg"}
# In hook mode, never judge files that are ambiguous outside PLC work.
HOOK_SKIP = {"csv"}
# Other tools use these suffixes too (.xml anything, .sub subtitles, .st StringTemplate and Smalltalk), so
# the hook judges such a file only when its content says PLC. The CLI, told to look, judges them all.
XML_MARKER = re.compile(rb"plcopen\.org/xml|www\.iec\.ch/public/TC65|siemens\.com/automation"
                        rb"|<(?:[^\s<>/:]+:)?(?:SW\.|(?:Engineering|TcPlcObject|RSLogix5000Content|FEFExchangeFile"
                        rb"|VariablesExchangeFile|FBType|AdapterType|SubAppType|CAEXFile|PlantModel)\b)")
# THEN, CASE and a declaration keyword that starts a line count in capitals only ("then" and "type" are English
# words); in lower case a declaration needs its whole form. The bytes before the keyword are blanks or a byte order
# mark.
ST_MARKER = re.compile(rb":=|\bTHEN\b|(?i:\bEND_[A-Z]|\bFUNCTION_BLOCK\b|\bVAR_[A-Z])"
                       rb"|^[ \t\xef\xbb\xbf\xfe\xff]*(?:(?:PROGRAM|FUNCTION|TYPE|VAR|INTERFACE|CONFIGURATION"
                       rb"|METHOD|ACTION|CLASS|NAMESPACE)\b|CASE\b[^\r\n]*\bOF\b"
                       rb"|(?i:VAR[ \t]*\r?$|PROGRAM[ \t]+\w+[ \t]*\r?$|(?:FUNCTION|TYPE)[ \t]+\w+[ \t]*:(?!:)))", re.M)


# A StringTemplate definition, `name(args) ::= <<`. A `::=` elsewhere can be a comment or a string in ST.
TEMPLATE = re.compile(rb'^(?:\xef\xbb\xbf)?[ \t]*@?[A-Za-z_][\w./]*[ \t]*(?:\([^\r\n]*?\)[ \t]*|\([^()]{0,1000}\)[ \t]*)?'
                      rb'::=\s*(?:<<|<%|"|\[)', re.M)


def detect(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        return TEXT_EXT[ext]
    if ext not in XML_EXT:
        return None
    root = sniff_root(path)
    if root is None:
        return "xml-broken" if ext not in (".sys", ".res", ".dev", ".seg") else None
    ns, tag = root
    if tag == "project" and ns in TC6_NAMESPACES:
        return "plcopen"
    if tag == "Project" and ns == IEC_61131_10_NS:
        return "iec61131-10"
    if tag == "Document":
        return "simaticml"
    if tag == "TcPlcObject":
        return "twincat"
    if tag == "RSLogix5000Content":
        return "l5x"
    if tag in CX_ROOTS:
        return "control-expert"
    if tag in FB_ROOTS:
        return "iec61499"
    if tag == "CAEXFile":
        return "aml"
    if tag == "PlantModel":
        return "dexpi"
    return None


def run_xsd(path: Path, xsd: Path) -> list[Finding]:
    if shutil.which("xmllint"):
        proc = subprocess.run(["xmllint", "--nonet", "--noout", "--schema", str(xsd), str(path)], capture_output=True, text=True)
        out = []
        for line in proc.stderr.splitlines():
            if " validates" in line or not line.strip():
                continue
            parts = line.split(":", 2)
            lineno = int(parts[1]) if len(parts) > 2 and parts[1].strip().isdigit() else None
            out.append(error("XS001", line.split(":", 2)[-1].strip() if lineno else line.strip(), lineno))
        return out
    try:
        from lxml import etree  # type: ignore
    except ImportError:
        return [warning("XS000", "XSD validation skipped: neither xmllint nor lxml is available")]
    schema = etree.XMLSchema(etree.parse(str(xsd)))
    doc = etree.parse(str(path))
    if schema.validate(doc):
        return []
    return [error("XS001", e.message, e.line) for e in schema.error_log]


def check_file(path: Path, fmt: str | None, xsd: Path | None = None, summaries: dict[Path, str | None] | None = None) -> tuple[str | None, list[Finding]]:
    fmt = fmt or detect(path)
    if fmt is None:
        return None, []
    data = path.read_bytes()
    if fmt == "xml-broken":
        try:
            parse_bytes(data)
        except XmlError as exc:
            return fmt, [error("XML001", str(exc), exc.line)]
        return None, []
    if fmt in ("st", "simatic-sd", "l5k", "logo"):
        text, _ = decode(data)
        findings = {"st": check_st_file, "simatic-sd": check_simatic_sd, "l5k": check_l5k, "logo": check_logo}[fmt](text)
        if fmt == "logo" and summaries is not None:
            summaries[path] = logo_summary(text)  # from the text the findings came from, not a second read of the file
        return fmt, findings
    if fmt == "csv":
        return fmt, check_csv(data)
    try:
        root = parse_bytes(data)
    except XmlError as exc:
        return fmt, [error("XML001", str(exc), exc.line)]
    checker = {
        "plcopen": lambda r: check_plcopen(r),
        "iec61131-10": lambda r: check_iec61131_10(r),
        "simaticml": lambda r: check_simaticml(r),
        "twincat": lambda r: check_twincat(r, path),
        "l5x": lambda r: check_l5x(r),
        "control-expert": lambda r: check_control_expert(r),
        "iec61499": lambda r: check_iec61499(r),
        "aml": lambda r: check_aml(r, path),
        "dexpi": lambda r: check_dexpi(r),
    }[fmt]
    findings = checker(root)
    if xsd is not None:
        findings = run_xsd(path, xsd) + findings
    return fmt, findings


def iter_paths(args: list[str]):
    for a in args:
        p = Path(a)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and ".git" not in child.parts:
                    yield child
        else:
            yield p


def looks_like_plc(path: Path) -> bool:
    """False for a file whose suffix other tools share and whose content has no sign of a PLC format."""
    ext = path.suffix.lower()
    if ext not in (".xml", ".sub", ".st"):
        return True
    data = path.read_bytes().replace(b"\0", b"")  # UTF-16 text becomes its ASCII characters
    if ext == ".st":
        return TEMPLATE.search(data) is None and ST_MARKER.search(data) is not None
    return XML_MARKER.search(data) is not None


def event_path(event: object) -> Path | None:
    """The edited file named by a Claude Code or Antigravity event; None when the event has another shape."""
    def as_dict(value: object) -> dict:
        return value if isinstance(value, dict) else {}

    event = as_dict(event)
    tool_input = as_dict(event.get("tool_input"))
    tool_args = as_dict(as_dict(event.get("toolCall")).get("args"))
    raw = (
        tool_input.get("file_path")
        or tool_input.get("notebook_path")
        or tool_args.get("TargetFile")
        or tool_args.get("TargetFilePath")
        or tool_args.get("path")
    )
    if not isinstance(raw, str) or not raw:
        return None
    cwd = event.get("cwd")
    return Path(cwd) / raw if isinstance(cwd, str) else Path(raw)  # an absolute raw replaces cwd


def hook_main() -> int:
    if os.environ.get("PLC_VALIDATE_HOOK", "1") == "0":
        return 0
    try:
        event = json.load(sys.stdin)
    except (ValueError, RecursionError):  # not JSON, not text, or nested too deep
        return 0
    path = event_path(event)
    if path is None:
        return 0
    try:
        if not path.is_file():
            return 0
    except (OSError, ValueError):  # a name too long, or with a null byte: no such file
        return 0
    try:
        fmt = detect(path)
        if fmt is None or fmt in HOOK_SKIP or not looks_like_plc(path):
            return 0
        fmt, findings = check_file(path, fmt)
    except Exception as exc:  # a validator bug must never break the user's edit loop
        print(f"plc_validate internal error on {path.name}: {exc!r}", file=sys.stderr)
        return 1
    errors = [f for f in findings if f.severity == "error"]
    warnings_ = [f for f in findings if f.severity == "warning"]
    if errors:
        lines = [f.format(path.name) for f in errors + warnings_]
        print(f"plc_validate ({fmt}) found {len(errors)} error(s) in {path.name}:\n" + "\n".join(lines), file=sys.stderr)
        return 2
    if warnings_:
        ctx = f"plc_validate ({fmt}) warnings for {path.name}:\n" + "\n".join(f.format(path.name) for f in warnings_)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": ctx}}))
    elif "toolCall" in event or "conversationId" in event:
        # Antigravity PostToolUse hook expects an empty JSON object on stdout
        print("{}")
    return 0


def _print_report(results: list, summaries: dict[Path, str | None]) -> None:
    """The findings of each file, and after a `.logospec`'s own the LOGO! totals line."""
    # A message can quote a non-ASCII name (a fullwidth digit); a console encoding such as cp1252 cannot encode it, so escape it.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="backslashreplace")
    for path, fmt, findings in results:
        for f in findings:
            print(f.format(str(path)))
        if fmt == "logo":  # also with no findings: the totals to compare with Soft Comfort's Determine LOGO!
            summary = summaries.get(path)
            if summary:
                print(f"{path}: {summary}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--format", choices=FORMATS, help="skip auto-detection")
    ap.add_argument("--xsd", type=Path, help="also validate XML against this schema (xmllint or lxml; imported schemas must be local files)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict", action="store_true", help="warnings fail the run")
    ap.add_argument("--hook", action="store_true", help="run as a Claude Code or Antigravity PostToolUse hook")
    args = ap.parse_args(argv)
    if args.hook:
        return hook_main()
    if not args.paths:
        ap.print_usage(sys.stderr)
        return 2
    results = []
    summaries: dict[Path, str | None] = {}
    checked = 0
    for path in iter_paths(args.paths):
        if not path.exists():
            print(f"{path}: not found", file=sys.stderr)
            return 2
        fmt, findings = check_file(path, args.format, args.xsd, summaries)
        if fmt is None:
            continue
        checked += 1
        results.append((path, fmt, findings))
    n_err = sum(f.severity == "error" for _, _, fs in results for f in fs)
    n_warn = sum(f.severity == "warning" for _, _, fs in results for f in fs)
    if args.json:
        print(json.dumps({
            "checked": checked, "errors": n_err, "warnings": n_warn,
            "files": [{"path": str(p), "format": fmt, "findings": [f.as_dict(str(p)) for f in fs]} for p, fmt, fs in results],
        }, indent=2))
    else:
        _print_report(results, summaries)
        print(f"{checked} file(s) checked: {n_err} error(s), {n_warn} warning(s). Structural checks only, not a compile.")
    if checked == 0:
        print("no recognised PLC files", file=sys.stderr)
        return 2
    return 1 if n_err or (args.strict and n_warn) else 0


if __name__ == "__main__":
    sys.exit(main())
