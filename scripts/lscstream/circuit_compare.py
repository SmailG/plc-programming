"""Compare a designed `.logospec` with the circuit read from a Soft Comfort file, block by block, by block number.

    designed = circuit_from_spec(text)               # (Circuit, syntax findings of the spec)
    differences, not_compared = compare(designed, actual)

Only the plain by-number compare exists: Soft Comfort may number the blocks differently from a design, and no attempt is made to
match the two graphs. A block number on one side with no counterpart is reported, and so is the reason that may be behind it.
Everything the converter could not carry out of the file is "not compared" and listed apart from the differences: each
placeholder (`?`) and each item it wrote as a comment (a parameter it has no key for, a link between blocks, an inverted output
source), under its block, once. A design's own `?` against a value the file holds is listed too. So a count of 0 not compared
means that nothing the spec can express was left out (the program-wide settings are outside it: `lsc_to_logospec.py` prints one fixed note about them), and the count of a file against its own converted spec is the conversion's count of unknowns.
"""

from __future__ import annotations

import dataclasses
import re
from typing import List, Optional, Tuple

from plccheck.findings import Finding, error, warning
from plccheck.logo import check_logo
from plccheck.logo_data import ALWAYS_RETENTIVE, GLOBAL_PARAMS
from plccheck.logo_parse import REF, Spec, key as terminal_key, parse

from .circuit_comments import clean_name
from .circuit_model import PLACEHOLDER, Assignment, Block, Circuit, Pin, quote_text
from .circuit_params import time_millis
from .circuit_tables import TERMINALS, terminals

TIME_KEYS = ("t", "th", "tl")
NUMERIC_KEYS = ("gain", "offset")
MAX_LONELY_SHOWN = 12
MAX_NAME_SHOWN = 120
NO_RETENTION_SETTING = ALWAYS_RETENTIVE | {"WEEKLY_TIMER", "YEARLY_TIMER"}  # always retentive too (functions.md); they cost no Rem memory, so not in the first
_BLOCK_REF = re.compile(r"B\d{1,4}", re.I | re.A)
KEY_SPELLING = {key.lower(): key for key in GLOBAL_PARAMS}  # the spec reads keys in any case; one spelling for both sides


def canon(token: str) -> str:
    """One spelling for a connection: `Q01` and `q1` are `Q1`, `hi` is `HI`."""
    return terminal_key(token) or token.upper()


def split_token(token: str) -> Pin:
    """`!I1` -> negated I1; `X` is an open input."""
    match = REF.match(token)
    negated = bool(match and match.group(1))
    bare = token[1:] if negated else token
    source = None if bare.upper() == "X" else canon(bare)
    return Pin("", source, negated)


def _spec_block(spec: Spec, line: int, number: int, function: str, tokens: List[str], generation: str) -> Block:
    block = Block(number, function, line=line)
    names = terminals(function, generation) if function in TERMINALS else ()
    for position, token in enumerate(tokens):
        pin = split_token(token)
        if position < len(names):
            pin.name = names[position]
            block.pins[pin.name] = pin
        elif pin.source is not None or pin.negated:
            block.extra_inputs += 1
    for name, value in spec.params.get(number, []):
        if value is None or (name == "ret" and not value):
            block.unread_words.append(name)
        elif name == "ret":
            block.retentive = value.lower()
        else:
            block.params[KEY_SPELLING.get(name, name)] = value
    return block


def design_errors(text: str) -> List[Finding]:
    """The errors the validator finds in a designed spec. A design that fails them is not compared: `Q1 = !I1` would read as `Q1 = I1`
    (the negation is dropped when the two sides are put on one footing) and a key or an assignment written twice would keep only the last."""
    return [finding for finding in check_logo(text) if finding.severity == "error"]


def circuit_from_spec(text: str) -> Tuple[Circuit, List[Finding]]:
    """The circuit a spec text describes, and the syntax findings of reading it (a spec with an error cannot be compared)."""
    spec = parse(text)
    circuit = Circuit(spec.gen or "")
    for line, number, function, tokens, _ in spec.blocks:
        circuit.blocks[number] = _spec_block(spec, line, number, function, tokens, circuit.generation)
    for line, target, source in spec.assigns:
        circuit.assigns[canon(target)] = Assignment(canon(target), canon(source), line)
    for line, token, name in spec.ios:
        if name is not None and terminal_key(token):
            circuit.ios[terminal_key(token)] = clean_name(name)
    return circuit, list(spec.out)  # the spec reader reports only errors


def _same_value(key: str, designed: str, actual: str) -> bool:
    key = key.lower()
    if _BLOCK_REF.fullmatch(designed) and _BLOCK_REF.fullmatch(actual):
        return canon(designed) == canon(actual)
    if key in TIME_KEYS and time_millis(designed) is not None and time_millis(actual) is not None:
        return time_millis(designed) == time_millis(actual)
    if key in NUMERIC_KEYS:
        try:
            return float(designed) == float(actual)
        except ValueError:
            pass
    return designed.lower() == actual.lower()


def _show(pin: Optional[Pin]) -> str:
    return "open" if pin is None or (pin.source is None and not pin.negated) else ("!" if pin.negated else "") + (pin.source or "X")


def _compare_inputs(number: int, designed: Block, actual: Block, generation: str, out: List[Finding]) -> None:
    line = designed.line
    for name in terminals(designed.function, generation):
        d, a = designed.pins.get(name), actual.pins.get(name)
        if _show(d) == _show(a):
            continue
        if d is not None and a is not None and d.source == a.source and d.source is not None:
            out.append(error("LC004", "B%d input %s: negation differs (design %s, file %s)" % (number, name, _show(d), _show(a)), line))
        else:
            out.append(error("LC003", "B%d input %s: design %s, file %s" % (number, name, _show(d), _show(a)), line))
    if designed.extra_inputs:
        out.append(error("LC003", "B%d: the design connects %d input(s) past the terminals of %s" % (number, designed.extra_inputs, designed.function), line))


def _design_placeholder(number: int, name: str, line: Optional[int], skipped: List[Finding]) -> None:
    skipped.append(warning("LC090", "B%d %s not compared: the design has ?" % (number, name), line))


def _compare_params(number: int, designed: Block, actual: Block, out: List[Finding], skipped: List[Finding]) -> None:
    for name in sorted(set(designed.params) | set(actual.params)):
        d, a = designed.params.get(name), actual.params.get(name)
        if a == PLACEHOLDER:  # the file side's `?` is listed with the block's unknown items, once, whatever the design holds
            continue
        if d == PLACEHOLDER and a is not None:
            _design_placeholder(number, name, designed.line, skipped)
        elif d is None or a is None:
            out.append(error("LC005", "B%d parameter %s: %s" % (number, name, "only in the file (%s)" % a if d is None else "only in the design (%s)" % d), designed.line))
        elif not _same_value(name, d, a):
            out.append(error("LC005", "B%d parameter %s: design %s, file %s" % (number, name, d, a), designed.line))
    _compare_retention(number, designed, actual, out, skipped)


def _compare_retention(number: int, designed: Block, actual: Block, out: List[Finding], skipped: List[Finding]) -> None:
    d_ret, a_ret = designed.retentive or "off", actual.retentive or "off"
    if designed.function in NO_RETENTION_SETTING or a_ret == PLACEHOLDER:  # nothing to set, or the file's `?`, listed with the block
        return
    if d_ret == PLACEHOLDER and actual.retentive is None:  # the function has no such setting
        out.append(error("LC005", "B%d parameter ret: only in the design (?)" % number, designed.line))
    elif d_ret == PLACEHOLDER:
        _design_placeholder(number, "ret", designed.line, skipped)
    elif d_ret != a_ret:
        out.append(error("LC006", "B%d retentive: design %s, file %s" % (number, d_ret, a_ret), designed.line))


def _compare_blocks(designed: Circuit, actual: Circuit, out: List[Finding], skipped: List[Finding]) -> None:
    for number in sorted(set(designed.blocks) | set(actual.blocks)):
        d, a = designed.blocks.get(number), actual.blocks.get(number)
        for item in (a.unknown_items if a else ()):
            skipped.append(warning("LC090", "B%d %s not compared: not carried from the file" % (number, item), d.line if d else None))
        for word in (d.unread_words if d else ()):
            skipped.append(warning("LC090", "B%d word %r not compared: the design gives it no value" % (number, word[:40]), d.line))
        if d is None or a is None:
            out.append(error("LC001", "B%d only in the %s (%s)" % (number, "file" if d is None else "design", (a or d).function), d.line if d else None))
        elif d.function != a.function:
            out.append(error("LC002", "B%d function: design %s, file %s (inputs and parameters not compared)" % (number, d.function, a.function), d.line))
        else:
            _compare_inputs(number, d, a, designed.generation, out)
            _compare_params(number, d, a, out, skipped)


def _compare_assigns_and_names(designed: Circuit, actual: Circuit, out: List[Finding]) -> None:
    for target in sorted(set(designed.assigns) | set(actual.assigns)):
        d, a = designed.assigns.get(target), actual.assigns.get(target)
        if d is None or a is None:
            out.append(error("LC007", "%s is driven only in the %s (%s)" % (target, "file" if d is None else "design", (a or d).source), d.line if d else None))
        elif d.source != a.source:
            out.append(error("LC007", "%s source: design %s, file %s" % (target, d.source, a.source), d.line))
    in_file = dict(actual.ios, **{token: name for token, name in actual.flag_names.items() if token in designed.ios})
    for token in sorted(set(designed.ios) | set(in_file)):
        d, a = designed.ios.get(token), in_file.get(token)
        if (d or "").lower() != (a or "").lower():
            out.append(error("LC008", "IO %s name: design %s, file %s" % (token, _shown_name(d), _shown_name(a))))


def _shown_name(name: Optional[str]) -> str:
    return quote_text(name, MAX_NAME_SHOWN) if name else "none"


def flag_notes(designed: Circuit, actual: Circuit) -> List[str]:
    """What to say about the names on device flags that the design does not give: they cannot be told from the names Soft Comfort
    puts there itself, so they are no difference, and they are said rather than left out in silence."""
    left = sorted((token for token in actual.flag_names if token not in designed.ios), key=lambda token: int(token[1:]))
    if not left:
        return []
    return ["note: Soft Comfort names the device flags itself. The design gives no name for these, so they are not compared and not in the count:"] + [
        "  %s %s" % (token, quote_text(actual.flag_names[token], MAX_NAME_SHOWN)) for token in left]


def _canonical(circuit: Circuit) -> Circuit:
    """The same circuit with every source spelled as the spec reader spells it (`Hi` as `HI`), so the two sides compare as text."""
    blocks = {n: dataclasses.replace(b, pins={k: dataclasses.replace(p, source=p.source and canon(p.source)) for k, p in b.pins.items()})
              for n, b in circuit.blocks.items()}
    assigns = {t: dataclasses.replace(a, source=canon(a.source)) for t, a in circuit.assigns.items()}
    return dataclasses.replace(circuit, blocks=blocks, assigns=assigns)


def compare(designed: Circuit, actual: Circuit) -> Tuple[List[Finding], List[Finding]]:
    """(differences, not compared). Both sorted as found: blocks by number, then assignments, then names."""
    actual = _canonical(actual)
    out: List[Finding] = []
    skipped: List[Finding] = []
    if designed.generation != actual.generation:
        out.append(error("LC011", "generation: design %s, file %s" % (designed.generation, actual.generation)))
    skipped.extend(warning("LC090", "circuit: %s not compared: not carried from the file" % item) for item in actual.unknown_items)
    _compare_blocks(designed, actual, out, skipped)
    _compare_assigns_and_names(designed, actual, out)
    lonely = sorted(n for n in set(designed.blocks) ^ set(actual.blocks))
    if lonely:
        shown = ", ".join("B%d" % n for n in lonely[:MAX_LONELY_SHOWN]) + (", ..." if len(lonely) > MAX_LONELY_SHOWN else "")
        out.append(error("LC010", "block numbers %s have no counterpart: the compare is by block number only, and Soft Comfort may number blocks "
                                  "differently from the design (no graph matching is done)" % shown))
    return out, skipped
