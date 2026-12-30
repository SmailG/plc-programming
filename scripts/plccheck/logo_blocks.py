"""Block-line rules of the LOGO! circuit spec checker: the `;` fields of each block (LG007) and its input count (LG009).

Kept apart from logo.py so that each module stays under the repo's length limit.
"""

from __future__ import annotations

import re

from .findings import error, warning
from .logo_data import (DISPUTED_INPUTS, FUNCTIONS, PARAM_ALLOWED, PARAM_KEYS, PLACEHOLDER, REQUIRED_TIMES, RET_NEAR_MISSES, TIME_KEYS,
                        TIME_SOURCES, TIME_VALUE, max_inputs)
from .logo_parse import REF, Spec
from .logo_refs import check_ref


def _time_rule(spec: Spec, avail: dict[str, int] | None, functions: dict[int, str], no: int, number: int, name: str, value: str | None) -> None:
    """T, TH or TL: a time in the manuals' form, or the actual value of a block that can give one."""
    if value is not None and TIME_VALUE.fullmatch(value):
        return
    if value is not None and re.fullmatch(r"B\d{1,4}", value, re.I | re.A):
        return _time_source(spec, avail, functions, no, number, name, value)
    spec.out.append(error("LG007", f"B{number}: {name.upper()}={(value or '')[:30]!r} is not a time: write seconds as 5.00s or 0.5s (to 99.99s), "
                                   "minutes as 05:30m (to 99:59m), hours as 12:30h (to 99:59h), or another block, T=B3", no))


def _time_source(spec: Spec, avail: dict[str, int] | None, functions: dict[int, str], no: int, number: int, name: str, value: str) -> None:
    """`T=B3`: the block must exist (LG003) and be one whose actual value the manuals let a time follow (the list is per generation)."""
    check_ref(value, spec, avail, no)
    func = functions.get(int(value[1:]))
    if spec.gen is not None and func in FUNCTIONS and func != "UDF" and func not in TIME_SOURCES[spec.gen]:
        spec.out.append(error("LG007", f"B{number}: {name.upper()}={value[:30]} follows {value[:30].upper()} ({func}), which gives no value to a time on "
                                       f"LOGO! {spec.gen} (references/circuit-spec-format.md lists the blocks a time can follow)", no))


def _key_problem(func: str, name: str) -> str | None:
    """Why `name` is not a key of `func` as far as the checker knows (the text after "B1: "), or None."""
    keys = PARAM_KEYS.get(func)
    if keys is None:  # no key list: the manuals' own names are not keys of this table, so only a misspelt ret is a finding
        return f"{name[:30]!r} looks like a misspelt ret; write ret=on or ret=off, or the memory count ignores it" if name in RET_NEAR_MISSES else None
    if name in PARAM_ALLOWED[func]:
        return None
    if not keys:
        return f"{func} takes no {name[:30]!r}, only ret=on or ret=off"
    return (f"{name[:30]!r} is not a parameter of {func} (it takes: {', '.join(keys + ('ret',))}); "
            "a typo such as rem for ret is ignored by the memory count")


def _parameter(spec: Spec, avail: dict[str, int] | None, functions: dict[int, str], no: int, number: int, func: str, name: str, value: str | None) -> None:
    problem = _key_problem(func, name)
    if problem is not None:
        spec.out.append(warning("LG007", f"B{number}: {problem}", no))
    elif value == PLACEHOLDER:
        spec.out.append(warning("LG007", f"B{number}: {name[:30]!r} is {PLACEHOLDER!r}: value not known yet; fill it in before the spec is entered in Soft Comfort", no))
    elif name.upper() in TIME_KEYS:
        _time_rule(spec, avail, functions, no, number, name, value)
    elif value is None:
        spec.out.append(warning("LG007", f"B{number}: {name[:30]!r} is not key=value", no))
    elif re.fullmatch(r"B\d{1,4}", value, re.I | re.A):  # `On=B9`: another block's value, which must exist (a time key checks its own above)
        check_ref(value, spec, avail, no)


def parameter_rules(spec: Spec, avail: dict[str, int] | None) -> None:
    """LG007: the `;` fields of each block: a key twice, a key the function does not take, a time that is missing or unreadable."""
    functions = {b[1]: b[2] for b in spec.blocks}
    for no, number, func, _, _ in (b for b in spec.blocks if b[2] in FUNCTIONS):  # an unknown function is LG004 of its own
        given: set[str] = set()
        for name, value in spec.params[number]:
            if name == "ret" and value is None:  # a bare `ret` is LG005 of its own
                continue
            if name in given:
                spec.out.append(error("LG007", f"B{number}: {name[:30]!r} is given twice; one value per parameter", no))
                continue
            given.add(name)
            _parameter(spec, avail, functions, no, number, func, name, value)
        for key in REQUIRED_TIMES.get(func, ()):
            if key.lower() not in given:
                spec.out.append(error("LG007", f"B{number}: {func} needs {key} (for example {key}=5.00s); it is not given", no))


def _connections(tokens: list[str]) -> list[str]:
    """The tokens that are connections: not a bare `X` (open) and not a word that is no connection at all."""
    return [token[:30] for token in tokens if token.upper() != "X" and REF.match(token)]


def input_count_rule(spec: Spec) -> None:
    """LG009: a connection after the last input terminal of the function. Fewer inputs than terminals are fine (an unused input has a default).

    The inputs are positional, so a surplus one has no terminal to land on. A bare `X` there is an open input and changes nothing; a token that
    is no connection at all (`T=5s` where a `;` is missing) is LG005 of its own. Where the sources disagree on one more terminal
    (DISPUTED_INPUTS: the message text's P) a connection in that place is a warning, and one past it an error.
    """
    for no, number, func, inputs, _ in spec.blocks:
        limit = max_inputs(func, spec.gen)
        if limit is None or spec.gen not in FUNCTIONS[func]:  # no generation, or a function it lacks (LG004 of its own): nothing to count on
            continue
        disputed = DISPUTED_INPUTS.get(func, 0)
        extra = _connections(inputs[limit + disputed:])
        if extra:
            total = limit + disputed
            have = "no input terminal" if total == 0 else f"{total} input terminal{'s' * (total != 1)}"
            note = " (the last counted only because the sources disagree)" if disputed else ""
            spec.out.append(error("LG009", f"B{number}: {func} has {have}{note} on LOGO! {spec.gen} (the order is in references/functions.md), "
                                           f"so {', '.join(extra[:3])} {'has' if len(extra) == 1 else 'have'} no terminal to land on", no))
            continue
        unsure = _connections(inputs[limit:limit + disputed])
        if unsure:
            spec.out.append(warning("LG009", f"B{number}: {func} has {limit} input terminal on LOGO! {spec.gen} in the 06/2023 system manual, but the 04/2011 "
                                             f"manual and the Soft Comfort help list a second, P: the sources disagree, so {unsure[0]} is not reported as "
                                             "an error (references/functions.md); check it in Soft Comfort", no))
