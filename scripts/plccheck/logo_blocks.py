"""Block-line rules of the LOGO! circuit spec checker: the `;` fields of each block (LG007).

Kept apart from logo.py so that each module stays under the repo's length limit.
"""

from __future__ import annotations

import re

from .findings import error, warning
from .logo_data import FUNCTIONS, GLOBAL_ALLOWED, GLOBAL_PARAMS, PARAM_ALLOWED, PARAM_KEYS, REQUIRED_TIMES, TIME_KEYS, TIME_VALUE
from .logo_parse import Spec
from .logo_refs import check_ref


def _time_rule(spec: Spec, avail: dict[str, int] | None, no: int, number: int, name: str, value: str | None) -> None:
    """T, TH or TL: a number and a unit, or another block's value (functions.md: T "may follow the actual value of another block")."""
    if value is not None and TIME_VALUE.fullmatch(value):
        return
    if value is not None and re.fullmatch(r"B\d{1,4}", value, re.I | re.A):
        return check_ref(value, spec, avail, no)
    spec.out.append(error("LG007", f"B{number}: {name.upper()}={(value or '')[:30]!r} is not a time: write a number and a unit "
                                   "such as T=5.00s (s, m or h), or another block, T=B3", no))


def parameter_rules(spec: Spec, avail: dict[str, int] | None) -> None:
    """LG007: the `;` fields of each block: a key twice, a key the function does not take, a time that is missing or unreadable."""
    for no, number, func, _, _ in (b for b in spec.blocks if b[2] in FUNCTIONS):  # an unknown function is LG004 of its own
        allowed = PARAM_ALLOWED.get(func, GLOBAL_ALLOWED)
        given: set[str] = set()
        for name, value in spec.params[number]:
            if name == "ret" and value is None:  # a bare `ret` is LG005 of its own
                continue
            if name in given:
                spec.out.append(error("LG007", f"B{number}: {name[:30]!r} is given twice; one value per parameter", no))
                continue
            given.add(name)
            if name not in allowed:
                known = ", ".join(PARAM_KEYS.get(func, GLOBAL_PARAMS) + ("ret",))
                spec.out.append(warning("LG007", f"B{number}: {name[:30]!r} is not a parameter of {func} that this checker knows "
                                                 f"(known: {known}); a typo such as rem for ret is ignored by the memory count", no))
            elif name.upper() in TIME_KEYS:
                _time_rule(spec, avail, no, number, name, value)
            elif value is None:
                spec.out.append(warning("LG007", f"B{number}: {name[:30]!r} is not key=value", no))
        for key in REQUIRED_TIMES.get(func, ()):
            if key.lower() not in given:
                spec.out.append(error("LG007", f"B{number}: {func} needs {key} (for example {key}=5.00s); it is not given", no))
