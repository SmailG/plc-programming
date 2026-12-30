"""Read the circuit out of a parsed plain FBD stream into the neutral model of circuit_model.py.

    circuit = extract_circuit(stream)

Everything is a loop over flat lists (the block vector, a block's connectors, the names table): the object graph is as deep as the
file, so nothing here follows it recursively. A block whose class has no mapping, a connector the table does not know, a source that
cannot be named and a ladder program are an `LscUnsupported` that names the class and the block number; nothing is skipped.
"""

from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from . import circuit_params
from .circuit_comments import cap_comment_lines, read_comments, terminal_names
from .circuit_model import Assignment, Block, Circuit, LscUnsupported, Pin, clean_text, quote_text, safe_text
from .circuit_tables import (
    BLOCK_PKG, CONSTANT_CLASSES, FUNCTION_OF_CLASS, GENERATION_OF_HARDWARE, LADDER_DIAGRAM, NOT_READ_FIELDS, REFUSED_CLASSES, SOURCE_CLASSES,
    TARGET_CLASSES, hardware_simple_name, terminals,
)
from .errors import LscError
from .model import ClassDesc, JArray, Obj, Stream

MAX_BLOCK_NUMBER = 9999  # the spec reads at most four digits
MAX_TITLE = 60
MAX_IDENT = 20  # of a parameter identifier (`T`, `Off`, `P1`)
MAX_IN_CONNECTORS = 32     # of one block: the sample files' most is 5 (a shift register), so this is over six times it
MAX_PARAMETER_LINKS = 32   # parameter connections of one block: the most seen is 4
_PREFIX = re.compile(r"[A-Z]{1,3}", re.A)
_UNCONFIRMED_SOURCE = re.compile(r"[FS]\d+", re.A)  # F (TD function key) and S (shift register bit): mapped, but no oracle confirmed the mapping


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
    """`"PulseRelayBlock" B7`: a block named for a message. The strings are the file's, so they are quoted; a tag of the usual
    shape (a short prefix and a number) reads as it is."""
    prefix, number = obj.get("fBlockNumberPrefix", default="?"), obj.get("fBlockNumber", default="?")
    if isinstance(prefix, str) and _PREFIX.fullmatch(prefix) and isinstance(number, int):
        tag = "%s%d" % (prefix, number)
    else:
        tag = "%s %s" % (quote_text(prefix, 8), quote_text(number, 12))
    return "%s %s" % (quote_text(_simple(obj), 60), tag)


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
        raise LscUnsupported("the device class %s has no generation in the spec (0BA6, 0BA7, 0BA8)" % quote_text(hardware, 40))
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
        raise LscUnsupported("%s input %s has more than one connection" % (where, quote_text(pin.name, 24)))
    previous = connector.get("fPreviousConnector", default=None)
    if previous is not None:
        owner = previous.get("fOwner", default=None) if isinstance(previous, Obj) else None
        outs = array_items(owner.get("fOutConnectors", default=None)) if isinstance(owner, Obj) else []
        if not outs or outs[0] is not previous:
            raise LscUnsupported("%s input %s reads from an output other than the first" % (where, quote_text(pin.name, 24)))
        pin.source = _source_token(owner, "%s input %s" % (where, quote_text(pin.name, 24)), members)
    return pin


def _is_parameter_pin(connector: Obj) -> bool:
    return connector.get("fParameter", default=None) is not None


def _unconfirmed(block: Block, pin: Pin) -> None:
    """Mark an input that reads an F or S source: carried as the spec's F and S, but a mapping no oracle confirmed."""
    if pin.source is not None and _UNCONFIRMED_SOURCE.fullmatch(pin.source):
        block.unknown("input %s reads %s" % (pin.name, pin.source))
        block.notes.append("input %s reads %s: %s is a mapping no oracle confirmed" % (pin.name, pin.source, pin.source))


def _connected_parameter_pin(block: Block, connector: Obj, where: str, members: FrozenSet[int]) -> bool:
    """A connector that carries a parameter is not a terminal; a connection on it would be lost silently, so it is reported.
    True when there is one."""
    pin = _read_pin(connector, where, members)
    if pin.source is not None:
        block.unknown("parameter pin %s also reads %s" % (quote_text(pin.name, 24), pin.source))
        block.notes.append("parameter pin %s also reads %s: the connection is not carried" % (quote_text(pin.name, 24), pin.source))
    return pin.source is not None


def _function_block(source: Obj, function: str, generation: str, members: FrozenSet[int], raws: circuit_params.Raws) -> Block:
    where = _label(source)
    block = Block(_number(source), function)
    if source.get("fBlockNumberPrefix", default=None) != "B":
        raise LscUnsupported("%s: a function block whose prefix is not B" % where)
    allowed = terminals(function, generation)
    wired = False
    for connector in in_connectors(source, where):
        if _is_parameter_pin(connector):
            wired = _connected_parameter_pin(block, connector, where, members) or wired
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
    circuit_params.decode(block, source, raws, _parameter_links(source, where, members), wired)
    return block


def _parameter_links(source: Obj, where: str, members: FrozenSet[int]) -> List[Tuple[str, str]]:
    """Parameters this block takes from another block: (parameter identifier such as `T`, `Off`, `P1`; source token) for each
    connection, two with one identifier both. In every sample link the source is a connector of its own class
    (`ParameterAnalogOutBlockConnector`) that is not among the block's `fOutConnectors`, so the first-output rule of an input does not apply."""
    links: List[Tuple[str, str]] = []
    what = "%s: the parameter connections" % where
    for connector in vector_items(source.get("fParameterInConnectors", default=None), what, MAX_PARAMETER_LINKS):
        previous = connector.get("fPreviousConnector", default=None) if isinstance(connector, Obj) else None
        if previous is None:
            continue
        item = connector.get("parameterItem", default=None)
        ident = str(item.get("fIdentifier", default="?"))[:MAX_IDENT] if isinstance(item, Obj) else "?"
        token = _source_token(previous.get("fOwner", default=None), "%s parameter %s" % (where, quote_text(ident, MAX_IDENT)), members)
        links.append((ident, token))
    return links


def _blocks(stream: Stream, circuit: Circuit) -> None:
    diagram = stream.wiring_diagram()
    targets: Set[str] = set()
    items = vector_items(diagram.get("fBlockVector", default=None), "the block list")
    members = frozenset(id(item) for item in items)
    raws = circuit_params.Raws()  # a parameter object many blocks hold is summarised once, not once per block
    for source in items:
        if not isinstance(source, Obj):
            raise LscUnsupported("the block list holds something that is not a block")
        simple = _in_package(source, BLOCK_PKG)
        if simple in FUNCTION_OF_CLASS:
            block = _function_block(source, FUNCTION_OF_CLASS[simple], circuit.generation, members, raws)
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
    for connector in in_connectors(source, where):
        if _is_parameter_pin(connector):
            extra = _read_pin(connector, where, members)
            if extra.source is not None:
                circuit.unknown("%s parameter pin %s also reads %s" % (target, quote_text(extra.name, 24), extra.source))
                circuit.notes.append("not carried: %s parameter pin %s also reads %s" % (target, quote_text(extra.name, 24), extra.source))
    if len(pins) != 1:
        raise LscUnsupported("%s has %d inputs, expected one" % (where, len(pins)))
    pin = _read_pin(pins[0], where, members)
    if target in targets:
        raise LscUnsupported("%s is in the file twice" % target)
    targets.add(target)
    if pin.source is None:
        if pin.negated:
            circuit.unknown("%s reads !X" % target)
            circuit.notes.append("not carried: %s is an inverted, unconnected input (!X): the spec cannot write it" % target)
        return
    if _UNCONFIRMED_SOURCE.fullmatch(pin.source):
        circuit.unknown("%s reads %s" % (target, pin.source))
        circuit.notes.append("unconfirmed mapping: %s reads %s, and no oracle confirmed the %s mapping" % (target, pin.source, pin.source[0]))
    if pin.negated:
        circuit.unknown("%s reads !%s" % (target, pin.source))
        circuit.notes.append("not carried: %s reads !%s (an inverted source on an output): the spec cannot write it, put a NOT block between" % (target, pin.source))
        return
    circuit.assigns[target] = Assignment(target, pin.source)


def _not_read(stream: Stream, circuit: Circuit) -> None:
    """Name the program-wide settings the file stores (by the field names of its class descriptors) and the converter does not read. They are named,
    never an unknown: every real file stores some, and they are outside what the exit codes speak for."""
    stored = {field.name for handle in stream.handles if isinstance(handle, ClassDesc) for field in handle.fields}
    circuit.not_read = [name for name in NOT_READ_FIELDS if name in stored]


def extract_circuit(stream: Stream) -> Circuit:
    """The circuit of a plain FBD stream. Raises LscUnsupported for what cannot be carried and LscError for a damaged structure."""
    circuit = Circuit(_hardware(stream))
    try:
        _blocks(stream, circuit)
        drawing = stream.items[-1] if stream.items else None
        circuit.ios, circuit.flag_names = terminal_names(drawing, circuit)
        read_comments(drawing, circuit)
    except (KeyError, AttributeError, TypeError, IndexError, ValueError) as exc:
        if isinstance(exc, LscError):
            raise
        raise LscError("the circuit has an unexpected structure: %s" % quote_text(exc, 100))
    _not_read(stream, circuit)
    cap_comment_lines(circuit)
    return circuit
