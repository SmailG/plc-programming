"""Write a Circuit as `.logospec` text (the format of skills/siemens-logo/references/circuit-spec-format.md).

The writer states what the file does not say: the base module and the expansion modules are not stored in the files read so far, so
a header comment says so and no BASE line is invented (the validator then reports the missing BASE line, once). A `?` is the spec's
own "value not known yet"; every note is a `#` comment, which the spec parser drops.
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence

from .circuit_model import Block, Circuit, quote_clean, quote_text, safe_text
from .circuit_params import PARAM_KEYS
from .circuit_tables import GENERATION_ASSUMPTIONS, terminals

MAX_SHOWN = 100  # of one piece of file text in a comment, as stored (a title 60, a comment 100)
_TERMINAL_ORDER = re.compile(r"([A-Z]+)(\d+)", re.A)


def _terminal_sort_key(token: str):
    match = _TERMINAL_ORDER.fullmatch(token)
    return (match.group(1), int(match.group(2))) if match else (token, 0)


def input_tokens(block: Block, generation: str) -> List[str]:
    """The inputs in the function's terminal order; a terminal with nothing on it is `X`; trailing open terminals are left out."""
    tokens = []
    for name in terminals(block.function, generation):
        pin = block.pins.get(name)
        if pin is None or (pin.source is None and not pin.negated):
            tokens.append("X")
        else:
            tokens.append(("!" if pin.negated else "") + (pin.source or "X"))
    while tokens and tokens[-1] == "X":
        tokens.pop()
    return tokens


def field_words(block: Block) -> List[str]:
    keys = [key for key in PARAM_KEYS.get(block.function, ()) if key in block.params]
    words = ["%s=%s" % (key, block.params[key]) for key in keys]
    if block.retentive is not None:
        words.append("ret=%s" % block.retentive)
    return words


def block_line(block: Block, generation: str) -> str:
    head = " ".join(["B%d" % block.number, block.function] + input_tokens(block, generation))
    line = " ; ".join([head] + field_words(block))
    return line + ("  # file text, title: " + quote_clean(block.title, MAX_SHOWN) if block.title else "")


def header_lines(circuit: Circuit, source: str, saver: Optional[str], hardware: Optional[str], base: Optional[str],
                 modules: Sequence[str]) -> List[str]:
    lines = ["# Converted by scripts/lsc_to_logospec.py from %s" % quote_text(source, 100),
             "# Text after `file text` is quoted from the file, and so are the names after `raw:` and the name on an IO line: this tool did not write it",
             "# saver %s, device class %s" % (saver or "unknown", safe_text(hardware, 40)),
             "# Assumed mapping: " + "; ".join(GENERATION_ASSUMPTIONS)]
    if circuit.not_read:
        lines.append("# Not read (stored in the file, no line for it in the spec): " + ", ".join(circuit.not_read))
    if base is None:
        lines.append("# The base module and the expansion modules are not stored in the file: add the BASE and MODULE lines (the validator reports the missing BASE)")
    lines.append("LOGO " + circuit.generation)
    if base is not None:
        lines.append("BASE " + base)
    lines += ["MODULE " + module for module in modules]
    return lines


def write_logospec(circuit: Circuit, source: str, saver: Optional[str] = None, hardware: Optional[str] = None,
                   base: Optional[str] = None, modules: Sequence[str] = ()) -> str:
    lines = header_lines(circuit, source, saver, hardware, base, modules)
    lines += ["# " + note for note in circuit.notes]
    lines += ["IO %s %s" % (token, circuit.ios[token]) for token in sorted(circuit.ios, key=_terminal_sort_key)]
    lines += ["# %s file text, comment: %s" % (token, quote_clean(circuit.terminal_comments[token], MAX_SHOWN)) for token in sorted(circuit.terminal_comments, key=_terminal_sort_key)]
    for number in sorted(circuit.blocks):
        block = circuit.blocks[number]
        lines.append(block_line(block, circuit.generation))
        lines += ["#   B%d %s" % (number, note) for note in block.notes]
    lines += ["%s = %s" % (target, circuit.assigns[target].source) for target in sorted(circuit.assigns, key=_terminal_sort_key)]
    return "\n".join(lines) + "\n"
