"""The neutral circuit model: what a LOGO! program is, apart from the file or text it was read from.

A `Circuit` is built from a Soft Comfort file (circuit.py) or from a designed `.logospec` (circuit_compare.py)
and written as spec text (logospec_text.py). Inputs are held by connector name, so a swapped S and R shows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .errors import LscError

PLACEHOLDER = "?"
_UNPRINTABLE = re.compile(r"[^\x20-\x7e]")


class LscUnsupported(LscError):
    """A readable file with something in it that the spec cannot carry and this converter does not guess at:
    a ladder program, a block class with no mapping, a connector the table does not know."""


def safe_text(value: object, limit: int = 80) -> str:
    """Text that came from a file, safe for a terminal and for line-based reading: escaped, at most `limit` characters."""
    text = _UNPRINTABLE.sub(lambda m: m.group().encode("unicode_escape").decode("ascii"), str(value))
    return text if len(text) <= limit else text[:limit - 3] + "..."


def clean_text(value: object, limit: int = 80) -> str:
    """Text from a file for a comment or a name in the spec: printable characters only (any other becomes a blank, so a title
    cannot end its line and start another), blanks collapsed, at most `limit` characters."""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in str(value)).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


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
    unknowns: int = 0                                           # placeholders and items not carried, for the exit code
    line: Optional[int] = None                                  # line in the spec this came from (designed side only)
    extra_inputs: int = 0                                       # inputs written past the function's terminals (designed side only)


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
    terminal_comments: Dict[str, str] = field(default_factory=dict)  # terminal token -> the comment under it in the diagram
    notes: List[str] = field(default_factory=list)                # circuit-level comment lines (assumptions, items not carried)
    unknowns: int = 0

    def total_unknowns(self) -> int:
        return self.unknowns + sum(block.unknowns for block in self.blocks.values())
