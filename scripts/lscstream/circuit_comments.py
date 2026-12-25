"""The text that sits beside a circuit in a Soft Comfort file: the names of terminals and the comments under blocks and terminals.

Both are tables of strings keyed by a terminal or block token. What they hold is file text: it is cleaned and quoted here, only the first
TEXT_WINDOW characters of a text are ever read, and at most MAX_COMMENT_LINES comment lines go into one spec.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple

from .circuit_model import CLEAN_WINDOW, Circuit, clean_text, quote_clean, quote_text
from .model import BlockData, Obj

MAX_NAME = 80
MAX_COMMENT = 100
MAX_KEY_SHOWN = 24         # of the key of a comment under anything but a block or a terminal
TEXT_WINDOW = 1000         # characters of a stored text any test reads (blank? a default comment?): a text many entries share is not rescanned
MAX_COMMENT_LINES = 2000  # comment lines one spec carries (the most one of 128 sample circuits needs is 218); the rest are one counted note
_TERMINAL_NAME = re.compile(r"(?:I|Q|AI|AQ|M|AM|F|X|S)\d{1,2}", re.A)
_SOFTWARE_FLAGS = frozenset({"M8"} | {"M%d" % n for n in range(25, 32)})  # named by Soft Comfort itself, in the language of the install
_BLOCK_KEY = re.compile(r"B\d+", re.A)  # of a block the circuit does not have, once the blocks it has are matched
_DEFAULT_COMMENT = re.compile(r"\(.*\)", re.S)


def hashtable(manager: Any) -> Dict[str, Any]:
    """The entries of the java.util.Hashtable a manager holds in `fHashtable` (the pairs follow its two counts, as annotation)."""
    table = manager.get("fHashtable", default=None) if isinstance(manager, Obj) else None
    pairs: Dict[str, Any] = {}
    for level in (table.data if isinstance(table, Obj) else []):
        if level.desc.name == "java.util.Hashtable" and level.annotation is not None:
            content = [item for item in level.annotation if not isinstance(item, BlockData)]
            for key, value in zip(content[0::2], content[1::2]):
                if isinstance(key, str):
                    pairs[key] = value
    return pairs


def clean_name(value: str) -> str:
    """A terminal name as the spec can write it. A compare puts the design's names through it as well, so both sides read alike."""
    return clean_text(value, MAX_NAME).replace("#", "_")


def _is_cut(value: str, cleaned: str) -> bool:
    return cleaned.endswith("...") and (len(cleaned) == MAX_NAME or len(value) > MAX_NAME * CLEAN_WINDOW)


def terminal_names(drawing: Any, circuit: Circuit) -> Tuple[Dict[str, str], Dict[str, str]]:
    """(names of terminals, names on the device flags). Soft Comfort names those flags itself, so the spec gets no IO line for
    them; a compare still holds a design that names one against the file's name. A name that had to be cut is an unknown of the
    circuit: two names that differ only after the cut would otherwise compare as equal."""
    names: Dict[str, str] = {}
    flags: Dict[str, str] = {}
    for key, value in hashtable(drawing.get("fInputNamesManager", default=None) if isinstance(drawing, Obj) else None).items():
        if isinstance(value, str) and value[:TEXT_WINDOW].strip() and _TERMINAL_NAME.fullmatch(key):
            cleaned = clean_name(value)
            if cleaned:  # a name of invisible characters only is no name
                (flags if key in _SOFTWARE_FLAGS else names)[key] = cleaned
                if _is_cut(value, cleaned):
                    circuit.unknown("the end of the name of %s" % key)
                    circuit.notes.append("not carried: the end of the name of %s (longer than %d characters)" % (key, MAX_NAME))
    return names, flags


def _is_default_comment(text: str) -> bool:
    """The placeholder Soft Comfort writes under a block, in parentheses (`(AND)`): a rule for block keys only, since under a
    terminal the parentheses may be the user's. Only the first TEXT_WINDOW characters are read: a longer text is never one."""
    return len(text) <= TEXT_WINDOW and _DEFAULT_COMMENT.fullmatch(text.strip()) is not None


def read_comments(drawing: Any, circuit: Circuit) -> None:
    others = []
    for key, value in hashtable(drawing.get("fCommentManager", default=None)).items():
        text = value.get("fText", default=None) if isinstance(value, Obj) else None
        if not isinstance(text, str) or not text[:TEXT_WINDOW].strip():
            continue
        match = re.fullmatch(r"B(\d{1,4})", key, re.A)
        if match and int(match.group(1)) in circuit.blocks:
            if not _is_default_comment(text):
                circuit.blocks[int(match.group(1))].notes.append("file text, comment: " + quote_clean(text, MAX_COMMENT))
        elif _TERMINAL_NAME.fullmatch(key):
            circuit.terminal_comments[key] = clean_text(text, MAX_COMMENT)
        elif not _BLOCK_KEY.fullmatch(key) and not _is_default_comment(text):  # under a constant (`High-1`), which has no line in the spec
            others.append("file text, comment under %s: %s" % (quote_text(key, MAX_KEY_SHOWN), quote_clean(text, MAX_COMMENT)))
    circuit.notes.extend(sorted(others))


def cap_comment_lines(circuit: Circuit) -> None:
    """Keep at most MAX_COMMENT_LINES comment lines (circuit notes, terminal comments, then block notes by number); say how many were left out.

    The unknown counts are not touched, so a cut note still counts where it was an unknown; the note about the cut counts as one more.
    """
    total = len(circuit.notes) + len(circuit.terminal_comments) + sum(len(block.notes) for block in circuit.blocks.values())
    if total <= MAX_COMMENT_LINES:
        return
    room = MAX_COMMENT_LINES
    del circuit.notes[room:]
    room -= len(circuit.notes)
    for token in sorted(circuit.terminal_comments)[room:]:
        del circuit.terminal_comments[token]
    room = max(0, room - len(circuit.terminal_comments))
    for number in sorted(circuit.blocks):
        notes = circuit.blocks[number].notes
        del notes[room:]
        room = max(0, room - len(notes))
    circuit.unknown("%d more comment lines not shown" % (total - MAX_COMMENT_LINES))
    circuit.notes.append("not carried: %d more comment lines not shown (at most %d are written)" % (total - MAX_COMMENT_LINES, MAX_COMMENT_LINES))
