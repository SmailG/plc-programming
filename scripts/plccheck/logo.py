"""LOGO! circuit spec (`.logospec`): a plain-text block list a person enters in LOGO!Soft Comfort.

This checks the text spec only: there is no `.lsc` writer, and the reader of a plain `.lsc` (scripts/lsc_to_logospec.py) produces this text. Line grammar (full description
and an example in skills/siemens-logo/references/circuit-spec-format.md):

    LOGO 0BA6                       generation: 0BA6, 0BA7 or 0BA8
    BASE 230RC                      base module
    MODULE DM8 230R                 zero or more expansion modules, one per line
    IO I1 S_FAST  # free text       optional: names a terminal, which must exist on this hardware
    B1 ON_DELAY !I2 ; ret=off ; T=5s  # block: function, inputs, then ; fields; # starts a comment
    Q1 = B5                         an output or flag is written by exactly one source

Rules: LG001 resource limit (blocks, program bytes, retentive bytes, shift registers), LG002 an output or flag written twice (a warning
for M8, the device's start-up flag), LG003 a connection to a block or terminal that is not defined or not on this hardware (or a module
that cannot sit on this base, or modules over the generation's connector maximum), a flag that is read and never written (only a warning
for M and AM on 0BA7 and 0BA8, where a network partner may write them), LG004 a function the generation lacks (a warning for the LOGO! 8.FS4
functions), LG005 syntax, LG006 blocks that feed each other (recursion), LG007 block parameters (a key twice, a missing or unreadable
time; an unknown key is a warning), LG008 a block whose output nothing reads (warning), LG009 more inputs on a block line than the
function has terminals (a warning for the second input of a message text, where the manuals disagree). Soft Comfort's Determine LOGO! stays the authority.
"""

from __future__ import annotations

import re

from .findings import Finding, error, warning
from .logo_blocks import input_count_rule, parameter_rules
from .logo_data import (ALWAYS_RETENTIVE, BASES, CONSTANTS, FS4_FUNCTIONS, FUNCTIONS, LIMITS, MAX_BLOCKS, MAX_BYTES, MAX_REM, MODULE_KINDS,
                        MODULES, NEEDS_WRITER, NETWORKED, OUTPUT_MAY_STAY_OPEN, PARTNER_WRITABLE, SHIFT_REGISTERS,
                        SYSTEM_FLAGS, WRITABLE)
from .logo_graph import feedback_groups, unwritten_reads
from .logo_parse import PLAIN_KEY, REF, Spec, key as _key, parse as _parse
from .logo_refs import check_ref


def _hardware(spec: Spec) -> dict[str, int] | None:
    """Connector counts of this base plus modules, or None when the header cannot be trusted."""
    if spec.gen is None:
        return None
    avail = dict(LIMITS[spec.gen])
    base = BASES.get(spec.base) if spec.base is not None else None
    if spec.base is not None and base is None:
        spec.out.append(error("LG005", f"unknown base module {spec.base!r}; known: {', '.join(sorted(BASES))}", spec.header.get("BASE")))
    supply = base[2] if base else None  # unknown: the 230 V / low-voltage rule cannot apply
    if base and spec.gen not in base[0]:
        spec.out.append(error("LG003", f"base {spec.base} is not a LOGO! {spec.gen} device (it is {' / '.join(base[0])})", spec.header.get("BASE")))
    totals = {"I": 8, "Q": 4, "AI": base[1], "AQ": 0} if base else None
    _module_rules(spec, supply, totals, avail, base[1] if base else 0)
    return avail if totals is None else {kind: min(n, totals.get(kind, n)) for kind, n in avail.items()}


def _module_rules(spec: Spec, supply: str | None, totals: dict[str, int] | None, avail: dict[str, int], optional_ai: int) -> None:
    """Each module against the generation and the base's supply; adds its connectors to `totals` (None: base unknown).

    A kind is reported once, at the module that takes it over the generation's maximum. The base's onboard analog inputs are
    optional ("configure two or four", generations-and-hardware.md), so only the modules' own analog inputs are held to the maximum.
    """
    over: set[str] = set()
    for no, name in spec.modules:
        module = MODULES.get(name)
        if module is None:
            spec.out.append(error("LG005", f"unknown module {name[:60]!r}; known: {', '.join(sorted(MODULES))}", no))
            continue
        di, do, ai, aq, voltage, module_gens = module
        if spec.gen not in module_gens:
            spec.out.append(error("LG003", f"module {name} is not in the LOGO! {spec.gen} module list (it is {' / '.join(module_gens)})", no))
        if supply is not None and voltage != "any" and voltage != supply:
            spec.out.append(error("LG003", f"module {name} cannot sit on base {spec.base}: 230 V and low-voltage digital "
                                           "modules are not interchangeable", no))
        if totals is None:
            continue
        for (kind, label), n in zip(MODULE_KINDS, (di, do, ai, aq)):
            totals[kind] += n
            have = totals[kind] - (optional_ai if kind == "AI" else 0)
            if have > avail[kind] and kind not in over:
                over.add(kind)
                # Modules have as many outputs as inputs, so I21 to I24 need more than 16 Q: the table does not say that is invalid.
                make = warning if kind == "Q" else error
                spec.out.append(make("LG003", f"module {name} takes the {label} to {have}, over the {avail[kind]} of LOGO! {spec.gen}", no))


def _io_rules(spec: Spec, avail: dict[str, int] | None) -> None:
    terminals: dict[str, int] = {}
    names: dict[str, int] = {}
    for no, terminal, name in spec.ios:
        m = REF.match(terminal)
        if m and (m.group(1) or (m.group(3) is None and m.group(2).upper() in CONSTANTS)):
            spec.out.append(error("LG005", f"IO {terminal[:60]!r} is not a terminal: name one such as I1, Q1 or M5 (not an inverted input or a constant)", no))
            continue
        check_ref(terminal, spec, avail, no, sink=True)  # naming X1 is not reading it
        for what, seen, value in (("terminal", terminals, _key(terminal) or terminal.upper()),
                                  ("name", names, name.upper() if name else None)):
            if value is not None and value in seen:
                make = error if what == "terminal" else warning  # a repeated name is a naming slip that blocks nothing
                spec.out.append(make("LG005", f"IO {what} {value[:60]} is given again (first on line {seen[value]})", no))
            elif value is not None:
                seen[value] = no


def _connection_rules(spec: Spec, avail: dict[str, int] | None) -> None:
    _io_rules(spec, avail)
    parameter_rules(spec, avail)
    input_count_rule(spec)
    written: dict[str, int] = {}
    reads: list[tuple[int, str]] = []
    for no, _, _, inputs, _ in spec.blocks:
        for token in inputs:
            check_ref(token, spec, avail, no)
            reads.append((no, token))
    for no, target, source in spec.assigns:
        reads.append((no, source))  # a read even when the line is rejected below: no LG008 cascade for its source
        kind = re.match(r"[A-Za-z]+", target).group(0)
        if kind not in WRITABLE:
            spec.out.append(error("LG005", f"{target[:60]} cannot be written; only {', '.join(sorted(WRITABLE))} take a source", no))
            continue
        check_ref(target, spec, avail, no, sink=True)
        if source.startswith("!"):
            spec.out.append(error("LG005", f"{target} = {source[:60]}: only function inputs can be inverted; put a NOT block in between", no))
        elif source.upper() == "X":
            spec.out.append(error("LG005", f"{target} = X: an open input is no source; write Lo for a constant 0, or leave the line out", no))
        else:
            check_ref(source, spec, avail, no)
        key = _key(target)
        if key in written:
            spec.out.append(error("LG002", f"{target} is written by line {written[key]} and again here; one source per output or flag", no))
        if key in SYSTEM_FLAGS:  # functions.md: after the first cycle M8 is "usable like any flag", so a warning
            spec.out.append(warning("LG002", f"{target} is the start-up flag the device sets in the first cycle; a line that writes it "
                                             "competes with the device in that cycle", no))
        written.setdefault(key, no)
    _unwritten_rule(spec, reads, set(written))
    _unread_rule(spec, reads)
    _recursion_rule(spec)


def _unwritten_rule(spec: Spec, reads: list[tuple[int, str]], written: set[str]) -> None:
    """A flag or network output that is read and written by no `=` line reads constant 0."""
    top = LIMITS[spec.gen] if spec.gen else {}
    keys = []
    for no, token in reads:
        m = PLAIN_KEY.fullmatch(_key(token) or "")  # a dotted number such as M1.2 is no flag (LG003 of its own)
        # out of range is also an LG003 of its own
        if m and m.group(1) in NEEDS_WRITER and 1 <= int(m.group(2)) <= top.get(m.group(1), 10**4):
            keys.append((no, m.group(0)))
    for no, key in unwritten_reads(sorted(keys, key=lambda read: read[0]), written, SYSTEM_FLAGS):
        if spec.gen in NETWORKED and re.match(r"[A-Z]+", key).group(0) in PARTNER_WRITABLE:
            spec.out.append(warning("LG003", f"{key} is read but no line writes it (add '{key} = B<n>'); it reads constant 0 "
                                             "unless an HMI/Modbus/S7 partner writes it", no))
        else:
            spec.out.append(error("LG003", f"{key} is read but no line writes it (add '{key} = B<n>'); it would read constant 0", no))


def _unread_rule(spec: Spec, reads: list[tuple[int, str]]) -> None:
    """LG008: a block whose output nothing reads (no block input, no `=` source, no `key=B<n>` value). IO lines are no read.

    A block with an unknown function is left to LG004: advice to wire the output of a function that does not exist is noise.
    """
    read = {int(m.group(2)) for _, token in reads if (m := PLAIN_KEY.fullmatch(_key(token) or "")) and m.group(1) == "B"}
    for params in spec.params.values():
        read.update(int(value[1:]) for _, value in params if value and re.fullmatch(r"B\d{1,4}", value, re.I | re.A))
    for no, number, func, _, _ in spec.blocks:
        if number not in read and func not in OUTPUT_MAY_STAY_OPEN and func in FUNCTIONS:  # an unknown function is LG004 of its own
            spec.out.append(warning("LG008", f"B{number} {func}: nothing reads its output: wire it to a block input or an output line, "
                                             f"or park it on an open connector (X1 = B{number}) if it is meant to stay open", no))


def _recursion_rule(spec: Spec) -> None:
    edges: dict[int, list[int]] = {}
    for _, number, _, inputs, _ in spec.blocks:
        plain = (PLAIN_KEY.fullmatch(_key(token) or "") for token in inputs)
        edges[number] = [int(m.group(2)) for m in plain if m and m.group(1) == "B"]
    for group in feedback_groups(edges):
        names = ", ".join(f"B{n}" for n in group)
        who = f"{names} feeds itself" if len(group) == 1 else f"{names} feed each other"
        spec.out.append(error("LG006", f"{who} through block outputs (no recursion): route one connection "
                                       "through a flag or an output, as the worked example does", spec.numbers[group[0]]))


def _resource_rules(spec: Spec) -> tuple[int, int, int, int]:
    """LG001 and LG004 per block; returns the totals the limits are held to: blocks, program bytes, REM bytes, UDF blocks left out."""
    gen = spec.gen
    prog = rem = shifts = udfs = 0
    reported: set[str] = set()
    for count, (no, number, func, _, retentive) in enumerate(spec.blocks, start=1):
        costs = FUNCTIONS.get(func)
        if costs is None:
            is_data_log = func.replace("_", "").replace("-", "") == "DATALOG"
            spec.out.append(error("LG004", f"B{number}: a data log is not a block of this spec: it is the element L, one per circuit program with "
                                           "input En (0BA7 and later), which Soft Comfort configures; leave it out and configure it there"
                                  if is_data_log else f"B{number}: unknown function {func[:60]}; see references/functions.md for the names", no))
        elif gen is not None and gen not in costs:
            spec.out.append(error("LG004", f"B{number}: {func} does not exist on LOGO! {gen}", no))
        elif gen is not None:
            cost, rem_cost = costs[gen]
            if cost is None:
                udfs += 1
                spec.out.append(warning("LG001", f"B{number}: UDF size depends on its contents; the byte and REM totals leave it out", no))
            else:
                prog += cost
            rem += rem_cost if retentive or func in ALWAYS_RETENTIVE else 0
            shifts += func == "SHIFT_REGISTER"
            if func in FS4_FUNCTIONS:
                spec.out.append(warning("LG004", f"B{number}: {func} needs LOGO! 8.FS4 or later; the order number does not show the FS "
                                                 "number, so ask for it (an older LOGO! 8 cannot take the program)", no))
        if gen is None:
            continue
        for what, value, limit, unit in (("blocks", count, MAX_BLOCKS[gen], "blocks"), ("program memory", prog, MAX_BYTES[gen], "bytes"),
                                         ("retentive memory", rem, MAX_REM, "bytes"),
                                         ("shift registers", shifts, SHIFT_REGISTERS[gen], "registers")):
            if value > limit and what not in reported:
                reported.add(what)
                spec.out.append(error("LG001", f"{what} reach {value} {unit} at B{number}, over the {limit} of LOGO! {gen}", no))
    return len(spec.blocks), prog, rem, udfs


def logo_summary(text: str) -> str | None:
    """One line with the totals LG001 holds to its limits, for the CLI to print; None when no generation says what the limits are."""
    spec = _parse(text)
    if spec.gen is None:
        return None
    blocks, prog, rem, udfs = _resource_rules(spec)
    left_out = f"; {udfs} UDF block{'s' * (udfs != 1)} not counted" if udfs else ""
    return (f"LOGO! {spec.gen} totals: blocks {blocks}/{MAX_BLOCKS[spec.gen]}, program memory {prog}/{MAX_BYTES[spec.gen]} bytes, "
            f"REM {rem}/{MAX_REM} bytes{left_out} (estimate; compare Tools -> Determine LOGO!)")


def check_logo(text: str) -> list[Finding]:
    spec = _parse(text)
    for key, what in (("LOGO", "LOGO <generation>"), ("BASE", "BASE <module>")):
        if key not in spec.header:
            spec.out.append(error("LG005", f"missing the {what} line", None))
    avail = _hardware(spec)
    _resource_rules(spec)
    _connection_rules(spec, avail)
    return sorted(spec.out, key=lambda f: (f.line or 0, f.code))
