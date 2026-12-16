"""LOGO! circuit spec (`.logospec`): a plain-text block list a person enters in LOGO!Soft Comfort.

There is no `.lsc` reader or writer; this checks the text spec only. Line grammar (full description
and an example in skills/siemens-logo/references/circuit-spec-format.md):

    LOGO 0BA6                       generation: 0BA6, 0BA7 or 0BA8
    BASE 230RC                      base module
    MODULE DM8 230R                 zero or more expansion modules, one per line
    IO I1 S_FAST  # free text       optional: names a terminal, which must exist on this hardware
    B1 AND I1 !I2 B4 ; ret=off ; T=5s  # block: function, inputs, then ; fields; # starts a comment
    Q1 = B5                         an output or flag is written by exactly one source

Rules: LG001 resource limit (blocks, program bytes, retentive bytes), LG002 an output or flag written
twice, LG003 a connection to a block or terminal that is not defined or not on this hardware (or a
module that cannot sit on this base), LG004 a function the generation lacks, LG005 syntax.
Soft Comfort's Tools -> Determine LOGO! stays the authority on memory.
"""

from __future__ import annotations

import re

from .findings import Finding, error, warning
from .logo_data import (ALWAYS_RETENTIVE, BASES, CONSTANTS, FUNCTIONS, GENERATIONS, LIMITS, MAX_BLOCKS, MAX_BYTES, MAX_REM,
                        MODULES, UNCHECKED, WRITABLE)

_COMMENT = re.compile(r"\s*#.*$")
_BLOCK = re.compile(r"^B(\d+)\s+(\S+)(.*)$", re.I)
_ASSIGN = re.compile(r"^([A-Za-z]+)(\d+)\s*=\s*(\S+)$")
_REF = re.compile(r"^(!?)([A-Za-z]+)(\d+(?:\.\d+)?)?$")


class _Spec:
    def __init__(self) -> None:
        self.gen: str | None = None
        self.base: str | None = None
        self.modules: list[tuple[int, str]] = []
        self.ios: list[tuple[int, str]] = []
        self.blocks: list[tuple[int, int, str, list[str], bool]] = []  # line, number, function, inputs, retentive
        self.numbers: dict[int, int] = {}  # block number -> line of its definition
        self.assigns: list[tuple[int, str, str]] = []  # line, target, source
        self.header: dict[str, int] = {}
        self.out: list[Finding] = []


def _norm(name: str) -> str:
    return re.sub(r"[\s_-]", "", re.sub(r"^LOGO!?\s*", "", name.strip(), flags=re.I)).upper()


def _parse(text: str) -> _Spec:
    spec = _Spec()
    for no, raw in enumerate(text.splitlines(), start=1):
        line = _COMMENT.sub("", raw).strip()
        if not line:
            continue
        key, _, rest = line.partition(" ")
        upper = key.upper()
        if upper in ("LOGO", "BASE"):
            _header(spec, upper, rest.strip(), no)
        elif upper == "MODULE":
            spec.modules.append((no, _norm(rest)))
        elif upper == "IO":
            if rest.split():
                spec.ios.append((no, rest.split()[0]))
            else:
                spec.out.append(error("LG005", "IO line needs a terminal, for example 'IO I1 S_FAST'", no))
        elif _BLOCK.match(line):
            _block(spec, _BLOCK.match(line), no)
        elif _ASSIGN.match(line):
            m = _ASSIGN.match(line)
            spec.assigns.append((no, m.group(1).upper() + m.group(2), m.group(3)))
        else:
            spec.out.append(error("LG005", f"cannot read line: {line[:60]!r}", no))
    return spec


def _header(spec: _Spec, key: str, value: str, no: int) -> None:
    if key in spec.header:
        spec.out.append(error("LG005", f"{key} given twice (first on line {spec.header[key]})", no))
        return
    spec.header[key] = no
    if key == "BASE":
        spec.base = _norm(value)
    elif value.upper() in GENERATIONS:
        spec.gen = value.upper()
    else:
        spec.out.append(error("LG005", f"generation {value!r} is not covered; use one of {', '.join(GENERATIONS)} "
                                       "(LOGO! 9 has no source in this plugin: ask the user)", no))


def _block(spec: _Spec, m: re.Match, no: int) -> None:
    number = int(m.group(1))
    fields = m.group(3).split(";")
    retentive = False
    for token in " ".join(fields[1:]).split():
        if token.lower().startswith("ret="):
            if token[4:].lower() not in ("on", "off"):
                spec.out.append(error("LG005", f"ret must be on or off, not {token[4:]!r}", no))
            retentive = token[4:].lower() == "on"
    if number in spec.numbers:
        spec.out.append(error("LG005", f"block B{number} is defined twice (first on line {spec.numbers[number]})", no))
        return
    spec.numbers[number] = no
    spec.blocks.append((no, number, m.group(2).upper(), fields[0].split(), retentive))


def _hardware(spec: _Spec) -> dict[str, int] | None:
    """Connector counts of this base plus modules, or None when the header cannot be trusted."""
    if spec.gen is None:
        return None
    avail = dict(LIMITS[spec.gen])
    if spec.base is None:
        return avail
    base = BASES.get(spec.base)
    if base is None:
        spec.out.append(error("LG005", f"unknown base module {spec.base!r}; known: {', '.join(sorted(BASES))}", spec.header.get("BASE")))
        return avail
    gens, analog, supply = base
    if spec.gen not in gens:
        spec.out.append(error("LG003", f"base {spec.base} is not a LOGO! {spec.gen} device (it is {' / '.join(gens)})",
                              spec.header.get("BASE")))
    totals = {"I": 8, "Q": 4, "AI": analog, "AQ": 0}
    for no, name in spec.modules:
        module = MODULES.get(name)
        if module is None:
            spec.out.append(error("LG005", f"unknown module {name!r}; known: {', '.join(sorted(MODULES))}", no))
            continue
        di, do, ai, aq, voltage = module
        if voltage != "any" and voltage != supply:
            spec.out.append(error("LG003", f"module {name} cannot sit on base {spec.base}: 230 V and low-voltage digital "
                                           "modules are not interchangeable", no))
        for kind, n in (("I", di), ("Q", do), ("AI", ai), ("AQ", aq)):
            totals[kind] += n
    return {kind: min(n, totals.get(kind, n)) for kind, n in avail.items()}


def _check_ref(token: str, spec: _Spec, avail: dict[str, int] | None, no: int) -> None:
    m = _REF.match(token)
    if m is None:
        spec.out.append(error("LG005", f"cannot read connection {token!r}", no))
        return
    kind, digits = m.group(2).upper(), m.group(3)
    if kind in CONSTANTS and digits is None:
        return
    if kind == "B" and digits is not None:
        if int(digits) not in spec.numbers:
            spec.out.append(error("LG003", f"{token.lstrip('!')} refers to a block that is not defined", no))
        return
    if kind in UNCHECKED and digits is not None:
        return
    if avail is None:
        return
    if kind not in avail or digits is None or "." in digits:
        spec.out.append(error("LG003", f"{token.lstrip('!')} is not a connector this checker knows "
                                       f"(I, AI, Q, AQ, M, AM, C, NI, NAI, NQ, NAQ, B, S, F, Hi, Lo, X)", no))
    elif not 1 <= int(digits) <= avail[kind]:
        have = f"{kind}1 to {kind}{avail[kind]}" if avail[kind] else f"no {kind}"
        spec.out.append(error("LG003", f"{kind}{digits} is not on this hardware ({spec.gen}, {spec.base}): it has {have}", no))


def _connection_rules(spec: _Spec, avail: dict[str, int] | None) -> None:
    for no, terminal in spec.ios:
        _check_ref(terminal, spec, avail, no)
    for no, _, _, inputs, _ in spec.blocks:
        for token in inputs:
            _check_ref(token, spec, avail, no)
    written: dict[str, int] = {}
    for no, target, source in spec.assigns:
        kind = re.match(r"[A-Z]+", target).group(0)
        if kind not in WRITABLE:
            spec.out.append(error("LG005", f"{target} cannot be written; only {', '.join(sorted(WRITABLE))} take a source", no))
            continue
        _check_ref(target, spec, avail, no)
        _check_ref(source, spec, avail, no)
        if target in written:
            spec.out.append(error("LG002", f"{target} is written by line {written[target]} and again here; one source per output or flag", no))
        written.setdefault(target, no)


def _resource_rules(spec: _Spec) -> None:
    gen = spec.gen
    prog = rem = 0
    reported: set[str] = set()
    for count, (no, number, func, _, retentive) in enumerate(spec.blocks, start=1):
        costs = FUNCTIONS.get(func)
        if costs is None:
            spec.out.append(error("LG004", f"B{number}: unknown function {func}; see references/functions.md for the names", no))
        elif gen is not None and gen not in costs:
            spec.out.append(error("LG004", f"B{number}: {func} does not exist on LOGO! {gen}", no))
        elif gen is not None:
            cost, rem_cost = costs[gen]
            if cost is None:
                spec.out.append(warning("LG001", f"B{number}: UDF size depends on its contents; the byte and REM totals leave it out", no))
            else:
                prog += cost
            rem += rem_cost if retentive or func in ALWAYS_RETENTIVE else 0
        if gen is None:
            continue
        for what, value, limit, unit in (("blocks", count, MAX_BLOCKS[gen], "blocks"), ("program memory", prog, MAX_BYTES[gen], "bytes"),
                                         ("retentive memory", rem, MAX_REM, "bytes")):
            if value > limit and what not in reported:
                reported.add(what)
                note = " (manual 04/2011 says 8400, Soft Comfort help 06/2023 says 8000)" if gen == "0BA7" and what == "program memory" else ""
                spec.out.append(error("LG001", f"{what} reach {value} {unit} at B{number}, over the {limit} of LOGO! {gen}{note}", no))


def check_logo(text: str) -> list[Finding]:
    spec = _parse(text)
    for key, what in (("LOGO", "LOGO <generation>"), ("BASE", "BASE <module>")):
        if key not in spec.header:
            spec.out.append(error("LG005", f"missing the {what} line", None))
    avail = _hardware(spec)
    _resource_rules(spec)
    _connection_rules(spec, avail)
    return sorted(spec.out, key=lambda f: (f.line or 0, f.code))
