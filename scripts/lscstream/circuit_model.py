"""The neutral circuit model: what a LOGO! program is, apart from the file or text it was read from.

A `Circuit` is built from a Soft Comfort file (circuit.py) or from a designed `.logospec` (circuit_compare.py)
and written as spec text (logospec_text.py). Inputs are held by connector name, so a swapped S and R shows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .errors import LscError

PLACEHOLDER = "?"
CLEAN_WINDOW = 8  # clean_text looks at this many times `limit` characters of its input, so a huge string costs the same as a short one
# Characters `isprintable` accepts that show as nothing (fillers, variation selectors, the blank braille pattern): text a reader of
# the spec would not see. Combining marks in general (category Mn) stay, since accents are among them.
_INVISIBLE_RANGES = ((0x34F, 0x34F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2800, 0x2800), (0x3164, 0x3164),
                     (0xFE00, 0xFE0F), (0xFFA0, 0xFFA0), (0x13441, 0x13442), (0x16FE4, 0x16FE4), (0x1D159, 0x1D159),
                     (0xE0100, 0xE01EF))
_INVISIBLE = frozenset(chr(code) for first, last in _INVISIBLE_RANGES for code in range(first, last + 1))


class LscUnsupported(LscError):
    """A readable file with something in it that the spec cannot carry and this converter does not guess at:
    a ladder program, a block class with no mapping, a connector the table does not know."""


def _escaped(ch: str, quoted: bool) -> str:
    if quoted and ch in '"\\':
        return "\\" + ch
    if " " <= ch <= "~":
        return ch
    return ch.encode("unicode_escape").decode("ascii")


def _render(value: object, limit: int, quoted: bool) -> str:
    """The first `limit` characters of the text, escaped; a cut or a text whose escapes do not fit ends in `...`. The slice comes
    first, so the work does not grow with the string."""
    text = str(value)
    pieces = [_escaped(ch, quoted) for ch in text[:limit]]
    if len(text) <= limit and sum(map(len, pieces)) <= limit:
        return "".join(pieces)
    shown, used = [], 0
    for piece in pieces:
        if used + len(piece) > limit - 3:
            break
        shown.append(piece)
        used += len(piece)
    return "".join(shown) + "..."


def safe_text(value: object, limit: int = 80) -> str:
    """The one helper for text that came from a file and goes to a terminal, a message or a spec comment: every character outside
    printable ASCII is escaped (`\\n`, `\\x1b`, `\\u2028`), at most `limit` characters long."""
    return _render(value, limit, False)


def quote_text(value: object, limit: int = 80) -> str:
    """`safe_text` in double quotes, with `"` and `\\` escaped, so file text inside a comment cannot be mistaken for the words around it."""
    return '"' + _render(value, limit, True) + '"'


def clean_text(value: object, limit: int = 80) -> str:
    """Text from a file for a name in the spec or a quoted comment: printable characters that show only (any other becomes a blank,
    so a title cannot end its line and start another), blanks collapsed, at most `limit` characters."""
    text = str(value)
    window = text[:limit * CLEAN_WINDOW]
    cleaned = " ".join("".join(ch if ch.isprintable() and ch not in _INVISIBLE else " " for ch in window).split())
    return cleaned if len(cleaned) <= limit and len(window) == len(text) else cleaned[:limit - 3] + "..."


def quote_clean(value: object, limit: int = 80) -> str:
    """`clean_text` in double quotes with `"` and `\\` escaped: printable text from a file (accents and all) marked as the file's."""
    return '"' + clean_text(value, limit).replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass
class Pin:
    """One input terminal: where it reads from (a token such as `B3`, `I1`, `Hi`, or None when open) and whether inverted."""

    name: str
    source: Optional[str] = None
    negated: bool = False


@dataclass
class Block:
    number: int
    function: str
    pins: Dict[str, Pin] = field(default_factory=dict)          # by connector name
    params: Dict[str, str] = field(default_factory=dict)        # key as the spec writes it -> value or PLACEHOLDER
    retentive: Optional[str] = None                             # "on", "off", PLACEHOLDER, or None (no setting stored)
    title: str = ""
    notes: List[str] = field(default_factory=list)              # raw values and items the spec cannot carry (comment lines)
    unknown_items: List[str] = field(default_factory=list)      # one entry per placeholder or item not carried, in the words the compare lists
    line: Optional[int] = None                                  # line in the spec this came from (designed side only)
    extra_inputs: int = 0                                       # inputs written past the function's terminals (designed side only)
    unread_words: List[str] = field(default_factory=list)       # `;` words with no value, so nothing to compare (designed side only)

    def unknown(self, what: str) -> None:
        self.unknown_items.append(what)

    @property
    def unknowns(self) -> int:
        return len(self.unknown_items)


@dataclass
class Assignment:
    target: str
    source: str
    line: Optional[int] = None


@dataclass
class Circuit:
    generation: str
    blocks: Dict[int, Block] = field(default_factory=dict)
    assigns: Dict[str, Assignment] = field(default_factory=dict)  # target token -> source
    ios: Dict[str, str] = field(default_factory=dict)             # terminal token -> name
    flag_names: Dict[str, str] = field(default_factory=dict)      # names the file keeps on the device flags (no IO line; file side only)
    terminal_comments: Dict[str, str] = field(default_factory=dict)  # terminal token -> the comment under it in the diagram
    notes: List[str] = field(default_factory=list)                # circuit-level comment lines (assumptions, items not carried)
    unknown_items: List[str] = field(default_factory=list)        # as on a Block: the circuit-level items not carried
    not_read: List[str] = field(default_factory=list)             # names of the program-wide settings the file stores and the converter does not read

    def unknown(self, what: str) -> None:
        self.unknown_items.append(what)

    @property
    def unknowns(self) -> int:
        return len(self.unknown_items)

    def total_unknowns(self) -> int:
        """Every placeholder and item not carried, in the circuit and in its blocks: what the exit code and the compare's "not compared" count."""
        return self.unknowns + sum(block.unknowns for block in self.blocks.values())
