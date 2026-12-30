"""Reference rules of the LOGO! circuit spec checker: does one connection name a block or a terminal this hardware has (LG003, LG005).

Kept apart from logo.py so that each module stays under the repo's length limit.
"""

from __future__ import annotations

from .findings import error
from .logo_data import CONSTANTS, SHIFT_BITS, SHIFT_REGISTERS
from .logo_parse import REF, Spec


def _shift_bit(token: str, digits: str, spec: Spec, no: int) -> None:
    """S1 to S8 on every generation; S1.1 to S4.8 on 0BA7 and 0BA8 only."""
    register, _, bit = digits.partition(".")
    dotted = bool(bit)
    ok = 1 <= int(bit or register) <= SHIFT_BITS and (not dotted or 1 <= int(register) <= SHIFT_REGISTERS[spec.gen])
    if not ok or (dotted and spec.gen == "0BA6"):
        want = "S1 to S8" if spec.gen == "0BA6" else "S1 to S8 or S1.1 to S4.8"
        spec.out.append(error("LG003", f"{token.lstrip('!')} is not a shift register bit of LOGO! {spec.gen} ({want})", no))


def check_ref(token: str, spec: Spec, avail: dict[str, int] | None, no: int, sink: bool = False) -> None:
    m = REF.match(token)
    if m is None:
        spec.out.append(error("LG005", f"cannot read connection {token[:60]!r}", no))
        return
    name, kind, digits = token.lstrip("!")[:60], m.group(2).upper(), m.group(3)
    if kind in CONSTANTS and digits is None:
        return
    if kind == "B" and digits is not None:
        if "." in digits:
            spec.out.append(error("LG003", f"{name} is not a block number: only shift register bits (S1.1 to S4.8) have a dot", no))
        elif int(digits) not in spec.numbers:
            spec.out.append(error("LG003", f"{name} refers to a block that is not defined", no))
        return
    if kind == "X" and not sink:
        spec.out.append(error("LG003", f"{name} is an open connector that takes the output of an unused block ({name} = B7), "
                                       "not an input; leave an input open with a bare X", no))
        return
    if avail is None:
        return
    unknown = digits is None or (kind != "S" and (kind not in avail or "." in digits))
    if unknown:
        spec.out.append(error("LG003", f"{name} is not a connector this checker knows "
                                       f"(I, AI, Q, AQ, M, AM, C, NI, NAI, NQ, NAQ, B, S, F, Hi, Lo, X)", no))
    elif kind == "S":
        _shift_bit(token, digits, spec, no)
    elif not 1 <= int(digits) <= avail[kind]:
        have = f"{kind}1 to {kind}{avail[kind]}" if avail[kind] else f"no {kind}"
        spec.out.append(error("LG003", f"{kind}{digits} is not on this hardware ({spec.gen}, {spec.base}): it has {have}", no))
