"""Reader for the LOGO! circuit spec text: lines into a `Spec`, with the syntax findings (LG005) it can already tell.

Line grammar and the rules: logo.py. Kept apart so that each module stays small.
"""

from __future__ import annotations

import re

from .findings import Finding, error
from .logo_data import GENERATIONS, PLACEHOLDER

# Every pattern is anchored and bounded (four digits, ASCII only): no rescan of a whitespace run, and int() never sees a
# 5000-digit or non-ASCII number. A comment pattern with a leading `\s*` retries from every blank of a long run.
_COMMENT = re.compile(r"#.*$")
_BLOCK = re.compile(r"^B(\d{1,4})\s+([^\s;]+)(.*)$", re.I | re.A)  # `AND;ret=on`: a `;` ends the function name
_ASSIGN = re.compile(r"^([A-Za-z]+)(\d{1,4})\s*=\s*(\S+)$", re.A)
REF = re.compile(r"^(!?)([A-Za-z]+)(\d{1,4}(?:\.\d{1,4})?)?$", re.A)
PLAIN_KEY = re.compile(r"([A-Z]+)(\d+)", re.A)  # a normalised key without a dot: M3, B7, NQ2
_LINES = re.compile(r"\r\n|\r|\n")  # not str.splitlines(), which also breaks at \x0b, \x0c, \x1c and U+2028


class Spec:
    def __init__(self) -> None:
        self.gen: str | None = None
        self.base: str | None = None
        self.modules: list[tuple[int, str]] = []
        self.ios: list[tuple[int, str, str | None]] = []  # line, terminal, name (all the text after the terminal)
        self.blocks: list[tuple[int, int, str, list[str], bool]] = []  # line, number, function, inputs, retentive
        self.numbers: dict[int, int] = {}  # block number -> line of its definition
        self.params: dict[int, list[tuple[str, str | None]]] = {}  # block number -> (key lower-cased, value or None) per `;` word
        self.assigns: list[tuple[int, str, str]] = []  # line, target, source
        self.header: dict[str, int] = {}
        self.out: list[Finding] = []


def _norm(name: str) -> str:
    return re.sub(r"[\s_-]", "", re.sub(r"^LOGO!?\s*", "", name.strip(), flags=re.I)).upper()


def key(token: str) -> str | None:
    """`Q01` and `q1` read the same terminal: kind plus the number without leading zeros (`S1.01` -> `S1.1`)."""
    m = REF.match(token)
    if m is None or m.group(3) is None:
        return None
    return m.group(2).upper() + ".".join(str(int(part)) for part in m.group(3).split("."))


def parse(text: str) -> Spec:
    spec = Spec()
    for no, raw in enumerate(_LINES.split(text), start=1):
        line = _COMMENT.sub("", raw).strip()
        if not line:
            continue
        parts = line.split(None, 1)
        upper = parts[0].upper()
        upper = "LOGO" if upper == "LOGO!" else upper  # the product's own spelling, which BASE accepts too
        rest = parts[1].strip() if len(parts) > 1 else ""
        assign = _ASSIGN.match(line)  # before _BLOCK: `B2 = B1` is a write to a block, not a block called "="
        if upper in ("LOGO", "BASE"):
            _header(spec, upper, rest, no)
        elif upper == "MODULE":
            spec.modules.append((no, _norm(rest)))
        elif upper == "IO":
            _io(spec, rest.split(), no)
        elif assign:
            spec.assigns.append((no, assign.group(1).upper() + assign.group(2), assign.group(3)))
        elif _BLOCK.match(line):
            _block(spec, _BLOCK.match(line), no)
        else:
            spec.out.append(error("LG005", f"cannot read line: {line[:60]!r}", no))
    return spec


def _io(spec: Spec, tokens: list[str], no: int) -> None:
    if tokens:
        spec.ios.append((no, tokens[0], " ".join(tokens[1:]) or None))
    else:
        spec.out.append(error("LG005", "IO line needs a terminal, for example 'IO I1 S_FAST'", no))


def _header(spec: Spec, key: str, value: str, no: int) -> None:
    if key in spec.header:
        spec.out.append(error("LG005", f"{key} given twice (first on line {spec.header[key]})", no))
        return
    spec.header[key] = no
    if key == "BASE":
        spec.base = _norm(value)[:60]  # every message about the hardware quotes it
    elif value.upper() in GENERATIONS:
        spec.gen = value.upper()
    else:
        spec.out.append(error("LG005", f"generation {value[:60]!r} is not covered; use one of {', '.join(GENERATIONS)} "
                                       "(LOGO! 9 is not accepted yet: its memory table, LOGO! 9 System Manual p. 110, "
                                       "is not transcribed here, so the memory check could not run; see references/generations-and-hardware.md)", no))


def _field_tokens(text: str) -> list[str]:
    """Split on blanks and glue `ret = on` and `T =5s` back to `ret=on` and `T=5s` (token walk: a regex retries per blank).

    Each token is a list of pieces joined once at the end: appending to the last string copies it again for every `a= a= a=` word.
    """
    tokens: list[list[str]] = []
    for word in text.split():
        if tokens and (word.startswith("=") or tokens[-1][-1].endswith("=")):
            tokens[-1].append(word)
        else:
            tokens.append([word])
    return ["".join(pieces) for pieces in tokens]


def _block(spec: Spec, m: re.Match, no: int) -> None:
    number = int(m.group(1))
    fields = m.group(3).split(";")
    retentive = False
    params: list[tuple[str, str | None]] = []
    for token in (t for field in fields[1:] for t in _field_tokens(field)):
        name, equals, value = token.partition("=")
        params.append((name.lower(), value if equals else None))
        if token.lower() == "ret":
            spec.out.append(error("LG005", "write the retentive setting as ret=on or ret=off", no))
        elif token.lower().startswith("ret="):
            if token[4:].lower() not in ("on", "off", PLACEHOLDER):  # `ret=?` is an LG007 warning of its own, counted as off
                spec.out.append(error("LG005", f"ret must be on or off, not {token[4:][:60]!r}", no))
            retentive = token[4:].lower() == "on"
    if number in spec.numbers:
        spec.out.append(error("LG005", f"block B{number} is defined twice (first on line {spec.numbers[number]})", no))
        return
    spec.numbers[number] = no
    spec.params[number] = params
    spec.blocks.append((no, number, m.group(2).upper(), fields[0].split(), retentive))
