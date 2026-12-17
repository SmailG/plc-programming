"""Read the circuit out of a parsed plain FBD stream into the neutral model of circuit_model.py.

    circuit = extract_circuit(stream)

Everything is a loop over flat lists (the block vector, a block's connectors, the names table): the object graph is as deep as the
file, so nothing here follows it recursively. A block whose class has no mapping, a connector the table does not know, a source that
cannot be named and a ladder program are an `LscUnsupported` that names the class and the block number; nothing is skipped.
"""

from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, List, Optional, Set

from . import circuit_params
from .circuit_model import Assignment, Block, Circuit, LscUnsupported, Pin, clean_text, quote_clean, quote_text, safe_text
from .circuit_tables import (
    BLOCK_PKG, CONSTANT_CLASSES, FUNCTION_OF_CLASS, GENERATION_OF_HARDWARE, LADDER_DIAGRAM, NOT_READ_FIELDS, REFUSED_CLASSES, SOURCE_CLASSES,
    TARGET_CLASSES, hardware_simple_name, terminals,
)
from .errors import LscError
from .model import BlockData, ClassDesc, JArray, Obj, Stream

MAX_BLOCK_NUMBER = 9999  # the spec reads at most four digits
MAX_TITLE = 60
MAX_COMMENT = 100
MAX_IDENT = 20  # of a parameter identifier (`T`, `Off`, `P1`)
MAX_IN_CONNECTORS = 32     # of one block: the sample files' most is 5 (a shift register), so this is over six times it
MAX_PARAMETER_LINKS = 32   # parameter connections of one block: the most seen is 4
TEXT_WINDOW = 1000         # characters of a stored text any test reads (blank? a default comment?): a text many entries share is not rescanned
MAX_COMMENT_LINES = 2000  # comment lines one spec carries (the most one of 128 sample circuits needs is 218); the rest are one counted note
_TERMINAL_NAME = re.compile(r"(?:I|Q|AI|AQ|M|AM|F|X|S)\d{1,2}", re.A)
_SOFTWARE_FLAGS = frozenset({"M8"} | {"M%d" % n for n in range(25, 32)})  # named by Soft Comfort itself, in the language of the install
_DEFAULT_COMMENT = re.compile(r"\(.*\)", re.S)
_UNCONFIRMED_SOURCE = re.compile(r"[FS]\d+", re.A)  # F (TD function key) and S (shift register bit): mapped, but no oracle confirmed the mapping
COUNT_NOT_READ_AS_UNKNOWN = True  # a file that stores program-wide settings (NOT_READ_FIELDS) is "with unknowns": the converter does not read them


def vector_count(vector: Any, what: str) -> int:
    """The number of elements of a java.util.Vector (its `elementCount`, checked against the array); None is empty."""
    if vector is None:
        return 0
    count = vector.get("elementCount", default=None) if isinstance(vector, Obj) else None
    data = vector.get("elementData", default=None) if isinstance(vector, Obj) else None
    if not isinstance(count, int) or not isinstance(data, JArray) or not isinstance(data.items, list) or not 0 <= count <= len(data.items):
        raise LscError("%s is not a readable list" % what)
    return count


def vector_items(vector: Any, what: str, limit: Optional[int] = None) -> List[Any]:
    """The elements of a java.util.Vector (`elementCount` of the `elementData` array); None is empty.

    With `limit`, a vector of more elements is an LscUnsupported raised before any element is copied: a vector that many blocks share
    would otherwise be copied and walked once per block.
    """
    count = vector_count(vector, what)
    if limit is not None and count > limit:
        raise LscUnsupported("%s has %d entries; the converter reads at most %d" % (what, count, limit))
    return vector.get("elementData").items[:count] if count else []


def in_connectors(source: Obj, where: str) -> List[Any]:
    """The input connectors of a block; more than MAX_IN_CONNECTORS is refused before any is looked at (an array many blocks share)."""
    connectors = array_items(source.get("fInConnectors", default=None))
    if len(connectors) > MAX_IN_CONNECTORS:
        raise LscUnsupported("%s has %d input connectors; the converter reads at most %d" % (where, len(connectors), MAX_IN_CONNECTORS))
    return connectors


def array_items(array: Any) -> List[Any]:
    return array.items if isinstance(array, JArray) and isinstance(array.items, list) else []


def _simple(obj: Obj) -> str:
    return obj.class_name.rsplit(".", 1)[-1]


def _label(obj: Obj) -> str:
    """`PulseRelayBlock B7`: a block named for a message. The strings are the file's, so they are escaped."""
    return "%s %s%s" % (safe_text(_simple(obj), 60), safe_text(obj.get("fBlockNumberPrefix", default="?"), 8), safe_text(obj.get("fBlockNumber", default="?"), 12))


def _in_package(obj: Obj, package: str) -> Optional[str]:
    name = obj.class_name
    return name[len(package):] if name.startswith(package) and "." not in name[len(package):] else None


def _why_refused(obj: Obj) -> str:
    return REFUSED_CLASSES.get(_simple(obj), "no mapping for this class")


def _hardware(stream: Stream) -> str:
    diagram = stream.wiring_diagram()
    if diagram is None:
        raise LscUnsupported("the file has no circuit (no wiring diagram)")
    if diagram.class_name == LADDER_DIAGRAM:
        raise LscUnsupported("this is a ladder (LAD) program, which the spec cannot express; open it in Soft Comfort and use FBD")
    hardware = hardware_simple_name(stream.hardware_class())
    generation = GENERATION_OF_HARDWARE.get(hardware or "")
    if generation is None:
        raise LscUnsupported("the device class %s has no generation in the spec (0BA6, 0BA7, 0BA8)" % safe_text(hardware, 40))
    return generation


def _number(obj: Obj) -> int:
    number = obj.get("fBlockNumber", default=None)
    if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= MAX_BLOCK_NUMBER:
        raise LscUnsupported("%s has a block number the spec cannot write" % _label(obj))
    return number


def _source_token(owner: Any, where: str, members: FrozenSet[int]) -> str:
    """The spec's name for the block a connector reads from. An owner that is not in the diagram's block list (by identity, not by number: it
    could carry the number of a block that is) is refused: the spec would name a block the circuit does not have, or another one."""
    if not isinstance(owner, Obj):
        raise LscUnsupported("%s reads from something that is not a block" % where)
    simple = _in_package(owner, BLOCK_PKG)
    if simple in CONSTANT_CLASSES:
        return CONSTANT_CLASSES[simple]
    number = _number(owner)
    if simple in FUNCTION_OF_CLASS or simple in SOURCE_CLASSES:
        if id(owner) not in members:
            raise LscUnsupported("%s reads from %s, which is not in the block list" % (where, _label(owner)))
        return "B%d" % number if simple in FUNCTION_OF_CLASS else "%s%d" % (SOURCE_CLASSES[simple][1], number)
    raise LscUnsupported("%s reads from %s: %s" % (where, _label(owner), _why_refused(owner)))


def _read_pin(connector: Obj, where: str, members: FrozenSet[int]) -> Pin:
    """Name, source and negation of an input connector. Only the first output of the source is read; more are refused."""
    pin = Pin(safe_text(connector.get("fConnectorName", default=""), 24), None, bool(connector.get("fNegated", default=False)))
    many = connector.get("fPreviousConnectors", default=None)
    if isinstance(many, Obj) and vector_count(many, "the connections of an input"):
        raise LscUnsupported("%s input %s has more than one connection" % (where, pin.name))
    previous = connector.get("fPreviousConnector", default=None)
    if previous is not None:
        owner = previous.get("fOwner", default=None) if isinstance(previous, Obj) else None
        outs = array_items(owner.get("fOutConnectors", default=None)) if isinstance(owner, Obj) else []
        if not outs or outs[0] is not previous:
            raise LscUnsupported("%s input %s reads from an output other than the first" % (where, pin.name))
        pin.source = _source_token(owner, "%s input %s" % (where, pin.name), members)
    return pin


def _is_parameter_pin(connector: Obj) -> bool:
    return connector.get("fParameter", default=None) is not None


def _unconfirmed(block: Block, pin: Pin) -> None:
    """Mark an input that reads an F or S source: carried as the spec's F and S, but a mapping no oracle confirmed."""
    if pin.source is not None and _UNCONFIRMED_SOURCE.fullmatch(pin.source):
        block.unknown("input %s reads %s" % (pin.name, pin.source))
        block.notes.append("input %s reads %s: %s is a mapping no oracle confirmed" % (pin.name, pin.source, pin.source))


def _connected_parameter_pin(block: Block, connector: Obj, where: str, members: FrozenSet[int]) -> None:
    """A connector that carries a parameter is not a terminal; a connection on it would be lost silently, so it is reported."""
    pin = _read_pin(connector, where, members)
    if pin.source is not None:
        block.unknown("parameter pin %s also reads %s" % (pin.name, pin.source))
        block.notes.append("parameter pin %s also reads %s: the connection is not carried" % (quote_text(pin.name, 24), pin.source))


def _function_block(source: Obj, function: str, generation: str, members: FrozenSet[int]) -> Block:
    where = _label(source)
    block = Block(_number(source), function)
    if source.get("fBlockNumberPrefix", default=None) != "B":
        raise LscUnsupported("%s: a function block whose prefix is not B" % where)
    allowed = terminals(function, generation)
    for connector in in_connectors(source, where):
        if _is_parameter_pin(connector):
            _connected_parameter_pin(block, connector, where, members)
            continue
        pin = _read_pin(connector, where, members)
        if pin.name not in allowed:
            raise LscUnsupported("%s has an input named %r that the terminal table does not know for %s on %s (known: %s)" % (
                where, pin.name, function, generation, ", ".join(allowed) or "none"))
        if pin.name in block.pins:
            raise LscUnsupported("%s has two inputs named %r" % (where, pin.name))
        block.pins[pin.name] = pin
        _unconfirmed(block, pin)
    title = source.get("fUserDefinedName", default="")
    block.title = clean_text(title, MAX_TITLE) if isinstance(title, str) else ""
    circuit_params.decode(block, source, _parameter_links(source, where, members))
    return block


def _parameter_links(source: Obj, where: str, members: FrozenSet[int]) -> Dict[str, str]:
    """Parameters this block takes from another block: parameter identifier (`T`, `Off`, `P1`) -> source token."""
    links: Dict[str, str] = {}
    what = "%s: the parameter connections" % where
    for connector in vector_items(source.get("fParameterInConnectors", default=None), what, MAX_PARAMETER_LINKS):
        previous = connector.get("fPreviousConnector", default=None) if isinstance(connector, Obj) else None
        if previous is None:
            continue
        item = connector.get("parameterItem", default=None)
        ident = str(item.get("fIdentifier", default="?"))[:MAX_IDENT] if isinstance(item, Obj) else "?"
        links[ident] = _source_token(previous.get("fOwner", default=None), "%s parameter %s" % (where, safe_text(ident, MAX_IDENT)), members)
    return links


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


def _terminal_names(drawing: Any) -> Dict[str, str]:
    names = {}
    for key, value in hashtable(drawing.get("fInputNamesManager", default=None) if isinstance(drawing, Obj) else None).items():
        if isinstance(value, str) and value[:TEXT_WINDOW].strip() and _TERMINAL_NAME.fullmatch(key) and key not in _SOFTWARE_FLAGS:
            names[key] = clean_text(value, 80).replace("#", "_")
    return names


def _blocks(stream: Stream, circuit: Circuit) -> None:
    diagram = stream.wiring_diagram()
    targets: Set[str] = set()
    items = vector_items(diagram.get("fBlockVector", default=None), "the block list")
    members = frozenset(id(item) for item in items)
    for source in items:
        if not isinstance(source, Obj):
            raise LscUnsupported("the block list holds something that is not a block")
        simple = _in_package(source, BLOCK_PKG)
        if simple in FUNCTION_OF_CLASS:
            block = _function_block(source, FUNCTION_OF_CLASS[simple], circuit.generation, members)
            if block.number in circuit.blocks:
                raise LscUnsupported("block B%d is in the file twice" % block.number)
            circuit.blocks[block.number] = block
        elif simple in TARGET_CLASSES:
            _assignment(source, simple, circuit, targets, members)
        elif simple not in SOURCE_CLASSES and simple not in CONSTANT_CLASSES:
            raise LscUnsupported("%s: %s" % (_label(source), _why_refused(source)))


def _assignment(source: Obj, simple: str, circuit: Circuit, targets: Set[str], members: FrozenSet[int]) -> None:
    where = _label(source)
    prefix = SOURCE_CLASSES[simple][1]
    if source.get("fBlockNumberPrefix", default=None) != SOURCE_CLASSES[simple][0]:
        raise LscUnsupported("%s: a prefix that does not belong to the class" % where)
    target = "%s%d" % (prefix, _number(source))
    pins = [c for c in in_connectors(source, where) if not _is_parameter_pin(c)]
    if len(pins) != 1:
        raise LscUnsupported("%s has %d inputs, expected one" % (where, len(pins)))
    pin = _read_pin(pins[0], where, members)
    if target in targets:
        raise LscUnsupported("%s is in the file twice" % target)
    targets.add(target)
    if pin.source is None:
        return
    if _UNCONFIRMED_SOURCE.fullmatch(pin.source):
        circuit.unknown("%s reads %s" % (target, pin.source))
        circuit.notes.append("unconfirmed mapping: %s reads %s, and no oracle confirmed the %s mapping" % (target, pin.source, pin.source[0]))
    if pin.negated:
        circuit.unknown("%s reads !%s" % (target, pin.source))
        circuit.notes.append("not carried: %s reads !%s (an inverted source on an output): the spec cannot write it, put a NOT block between" % (target, pin.source))
        return
    circuit.assigns[target] = Assignment(target, pin.source)


def _is_default_comment(text: str) -> bool:
    """A blank text, or the placeholder Soft Comfort writes in parentheses (`(AND)`). Only the first TEXT_WINDOW characters are read:
    a longer text is never a placeholder."""
    head = text[:TEXT_WINDOW].strip()
    return not head or (len(text) <= TEXT_WINDOW and _DEFAULT_COMMENT.fullmatch(head) is not None)


def _comments(drawing: Any, circuit: Circuit) -> None:
    for key, value in hashtable(drawing.get("fCommentManager", default=None)).items():
        text = value.get("fText", default=None) if isinstance(value, Obj) else None
        if not isinstance(text, str) or _is_default_comment(text):
            continue
        match = re.fullmatch(r"B(\d{1,4})", key, re.A)
        if match and int(match.group(1)) in circuit.blocks:
            circuit.blocks[int(match.group(1))].notes.append("file text, comment: " + quote_clean(text, MAX_COMMENT))
        elif _TERMINAL_NAME.fullmatch(key):
            circuit.terminal_comments[key] = clean_text(text, MAX_COMMENT)


def _cap_comment_lines(circuit: Circuit) -> None:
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


def _not_read(stream: Stream, circuit: Circuit) -> None:
    """Name the program-wide settings the file stores (by the field names of its class descriptors) and the converter does not read."""
    stored = {field.name for handle in stream.handles if isinstance(handle, ClassDesc) for field in handle.fields}
    circuit.not_read = [name for name in NOT_READ_FIELDS if name in stored]
    if circuit.not_read and COUNT_NOT_READ_AS_UNKNOWN:
        circuit.unknown("settings not read: " + ", ".join(circuit.not_read))


def extract_circuit(stream: Stream) -> Circuit:
    """The circuit of a plain FBD stream. Raises LscUnsupported for what cannot be carried and LscError for a damaged structure."""
    circuit = Circuit(_hardware(stream))
    try:
        _blocks(stream, circuit)
        drawing = stream.items[-1] if stream.items else None
        circuit.ios.update(_terminal_names(drawing))
        _comments(drawing, circuit)
    except (KeyError, AttributeError, TypeError, IndexError, ValueError) as exc:
        if isinstance(exc, LscError):
            raise
        raise LscError("the circuit has an unexpected structure: %s" % safe_text(exc, 100))
    _not_read(stream, circuit)
    _cap_comment_lines(circuit)
    return circuit
