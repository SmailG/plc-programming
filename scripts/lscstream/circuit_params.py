"""Block parameters out of the object graph: the few whose decoding an oracle file confirmed, a `?` for the rest.

Decoded (each against a PDF print, a screenshot or a README that sits beside a public sample, checked by hand):
  time T of ON_DELAY, OFF_DELAY, STAIRWAY_SWITCH, stored in milliseconds, for the units HighResolutionSeconds ("05:00s") and Minutes ("02:00m");
  gain and offset of AI_AMPLIFIER for the sensor kinds 0 to 10 V and none (gain stored times 100); the kind itself has no key and is
    reported as not carried;
  the retentive setting `ret=off` of ON_DELAY, OFF_DELAY, STAIRWAY_SWITCH, LATCHING_RELAY, PULSE_RELAY, ASYNC_PULSE (stored false is "Rem = off").
Everything else is `?` with the raw stored values in a comment. No oracle shows a retentive block, so a stored true is `ret=?`.
"""

from __future__ import annotations

import collections
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .circuit_model import PLACEHOLDER, Block, quote_text, safe_text
from .circuit_tables import RETENTIVE_FUNCTIONS
from .model import JArray, Obj

PARAM_KEYS: Dict[str, Tuple[str, ...]] = {  # logo_data.PARAM_KEYS, plus the timers that need a time (REQUIRED_TIMES); tests pin both
    "ON_DELAY": ("T",), "OFF_DELAY": ("T",), "RET_ON_DELAY": ("T",), "WIPING_RELAY": ("T",), "STAIRWAY_SWITCH": ("T",), "MULTI_SWITCH": ("T",),
    "ONOFF_DELAY": ("TH", "TL"), "EDGE_WIPING_RELAY": ("TH", "TL"), "ASYNC_PULSE": ("TH", "TL"), "RANDOM_GENERATOR": ("TH", "TL"),
    "UPDOWN_COUNTER": ("On", "Off", "StartVal"), "THRESHOLD_TRIGGER": ("On", "Off", "G_T"),
    "AI_THRESHOLD": ("gain", "offset", "On", "Off"), "AI_COMPARATOR": ("gain", "offset", "On", "Off"),
    "AI_DIFFERENCE": ("gain", "offset", "On"), "AI_WATCHDOG": ("gain", "offset"), "AI_AMPLIFIER": ("gain", "offset"),
    "PWM": ("gain", "offset", "T"),
}
# What a block carries that the spec has no key for: reported in a comment, counted as unknown.
NOT_CARRIED: Dict[str, str] = {
    "PULSE_RELAY": "priority RS or SR", "STAIRWAY_SWITCH": "pre-warning times", "MULTI_SWITCH": "pre-warning and the switch settings",
    "MESSAGE": "text, priority and acknowledgement", "WEEKLY_TIMER": "the cams", "YEARLY_TIMER": "the cam",
    "ASTRO_CLOCK": "longitude, latitude and time zone", "STOPWATCH": "the timebase", "HOURS_COUNTER": "maintenance interval and settings",
    "AI_DIFFERENCE": "the difference value", "AI_WATCHDOG": "the difference values", "SHIFT_REGISTER": "register and bit",
    "AI_MUX": "the values V1 to V4", "PI_CONTROLLER": "all its parameters", "MATH": "operands and operators",
    "MATH_ERROR": "its settings", "AI_FILTER": "the sample count", "MAX_MIN": "its settings", "SOFTKEY": "its settings",
}
LINKED = "not written, because the file takes a parameter from elsewhere for this"
CONFIRMED_TIMER_FUNCTIONS = ("ON_DELAY", "OFF_DELAY", "STAIRWAY_SWITCH")
CONFIRMED_REM_OFF = ("ON_DELAY", "OFF_DELAY", "STAIRWAY_SWITCH", "LATCHING_RELAY", "PULSE_RELAY", "ASYNC_PULSE")
CONFIRMED_SENSORS = ("Measurement$Sensor0to10V", "Measurement$SensorNoSensor")
RANGE_CHECKED_SENSOR = "Measurement$Sensor0to10V"  # its gain and offset are decoded only when its stored measured range agrees with them
RANGE_FIELDS = ("fMinMeasuredValue", "fMaxMeasuredValue", "fMinInternalValue", "fMaxInternalValue")
MAX_SECONDS_MS = 99_990       # 99.99 s, the largest a time in seconds can be
MAX_MINUTES_MS = 99 * 60_000 + 59_000  # 99:59 m
RAW_NODES = 60                # objects looked at for one raw summary
RAW_DEPTH = 3
RAW_ENTRIES = 10
RAW_FIELDS = 500              # fields looked at for one raw summary, whatever they are (a parameter object that many blocks share is summarised once per circuit)
RAW_FIELD_BUDGET = 200_000    # fields looked at for all raw summaries of one circuit (the largest sample: 2,086); spent, only the raw text is lost
RAW_SPENT = "not shown: the circuit's budget of fields for raw values is spent"
RAW_NAME_LOOK = 100           # characters of a field name the deny tests read
RAW_NAME_CHARS = 24           # of a field name, and RAW_PATH_CHARS of the whole path to it
RAW_PATH_CHARS = 48
RAW_STRING_CHARS = 24         # a string value longer than this is reported by its length only
_SKIP_FIELDS = frozenset({"fOwner", "fWiringDiagram", "fHardware", "fBlock", "blockParameter", "fSimulationParameter", "drawing"})
_SECRET_NAME = re.compile(r"pass|psw|pwd|secret|key", re.I)  # a field that may hold a credential is neither shown nor entered

# logo_data.TIME_VALUE, split by unit: seconds read `.` and `:` as hundredths, minutes and hours read `:` only and the field after it is under 60.
_SECONDS = re.compile(r"(\d{1,2})(?:\.(\d{1,2})|:(\d{2}))?s", re.I | re.A)
_LONG = re.compile(r"(\d{1,2})(?::([0-5]\d))?([mh])", re.I | re.A)


def format_time(unit: str, millis: Any) -> Optional[str]:
    """A stored time as the spec writes it, or None for a unit or value that no oracle confirmed."""
    if not isinstance(millis, int) or isinstance(millis, bool) or millis < 0:
        return None
    if unit == "HighResolutionSeconds" and millis % 10 == 0 and millis <= MAX_SECONDS_MS:
        return "%d.%02ds" % (millis // 1000, millis % 1000 // 10)
    if unit == "Minutes" and millis % 1000 == 0 and millis <= MAX_MINUTES_MS:
        return "%02d:%02dm" % (millis // 60_000, millis % 60_000 // 1000)
    return None


def time_millis(text: str) -> Optional[int]:
    """A time written the spec's way (`5.00s`, `5:30s`, `05:30m`, `12:30h`, `5m`) in milliseconds, or None when it is not one."""
    word = text.strip()
    match = _SECONDS.fullmatch(word)
    if match is not None:
        fraction = match.group(2) or match.group(3) or ""
        hundredths = int(fraction.ljust(2, "0")) if fraction else 0
        return int(match.group(1)) * 1000 + hundredths * 10
    match = _LONG.fullmatch(word)
    if match is None:
        return None
    unit_ms, sub_ms = (60_000, 1000) if match.group(3).lower() == "m" else (3_600_000, 60_000)
    return int(match.group(1)) * unit_ms + int(match.group(2) or 0) * sub_ms


def format_gain(stored: Any) -> Optional[str]:
    """A gain stored times 100 (700 is 7.0, -65 is -0.65)."""
    if not isinstance(stored, int) or isinstance(stored, bool):
        return None
    text = ("%.2f" % (stored / 100)).rstrip("0")
    return text + "0" if text.endswith(".") else text


def _raw_entry(where: str, value: Any) -> str:
    if isinstance(value, str):
        return "%s=%s" % (where, quote_text(value, RAW_STRING_CHARS) if len(value) <= RAW_STRING_CHARS else "<text of %d characters>" % len(value))
    return "%s=%s" % (where, safe_text(value, 24))


def raw_values(root: Any) -> str:
    """The scalar fields stored in an object, a few levels deep, for a comment. Bounded, breadth first, no recursion.

    Only numbers, flags and short strings are shown (a string by its length when long), a field whose name looks like a credential is
    neither shown nor entered, a field whose name is too long to be tested for that is not shown either, and a field name and the path
    to it are cut, so the stored names cannot lengthen or forge a line.
    """
    return _summary(root, RAW_FIELDS)[0]


def _summary(root: Any, allowed: int) -> Tuple[str, int, bool]:
    """(text, fields looked at, whether `allowed` ran out with fields left to look at) for `raw_values`."""
    found: List[str] = []
    queue = collections.deque([("", root, 0)])
    seen = {id(root)}
    looked = fields = 0
    cut = False
    while queue and looked < RAW_NODES and len(found) < RAW_ENTRIES:
        path, node, depth = queue.popleft()
        looked += 1
        for name, value in _children(node):
            if len(found) >= RAW_ENTRIES:
                break
            if fields >= allowed:
                cut = True
                break
            fields += 1
            head = name[:RAW_NAME_LOOK]  # a name can be 64 KB long and many objects share it
            if name in _SKIP_FIELDS or "ataVersion" in head or _SECRET_NAME.search(head):
                continue
            if len(name) > RAW_NAME_LOOK:
                found.append("%s=<not shown: a field name of %d characters>" % (_field_path(path, name), len(name)))
                continue
            if isinstance(value, Obj) and depth < RAW_DEPTH and id(value) not in seen:
                seen.add(id(value))
                queue.append((_field_path(path, name) + ".", value, depth + 1))
            elif isinstance(value, (bool, int, float, str)):
                found.append(_raw_entry(_field_path(path, name), value))
    return ", ".join(found), fields, cut or (fields >= allowed and bool(queue) and len(found) < RAW_ENTRIES)


def _field_path(path: str, name: str) -> str:
    """The path to a field, cut; built for a field that is shown or entered only, since the most of a wide object's fields are neither."""
    return safe_text(path + safe_text(name, RAW_NAME_CHARS), RAW_PATH_CHARS)


def _children(node: Any):
    if isinstance(node, Obj):
        for _, name, value in node.fields():
            yield name, value
            if isinstance(value, Obj) and value.class_name.startswith("DE.siemens.ad.logo.model.") and name == "fParamTime":
                yield name + "Unit", value.class_name.rsplit(".", 1)[-1]


def parameter_objects(block: Obj) -> List[Tuple[str, Obj]]:
    """(pin name, parameter object) for each in-connector that carries one: the connector with a non-null `fParameter`."""
    found = []
    connectors = block.get("fInConnectors", default=None)
    for connector in (connectors.items if isinstance(connectors, JArray) and isinstance(connectors.items, list) else []):
        parameter = connector.get("fParameter", default=None) if isinstance(connector, Obj) else None
        if isinstance(parameter, Obj):
            found.append((str(connector.get("fConnectorName", default="")), parameter))
    return found


class Raws:
    """`raw_values` of each parameter object a circuit shows, computed once however many keys, notes or blocks ask for it. One per circuit:
    the objects stay alive as long as the stream does, so an `id` names one of them. All of them together look at most at
    RAW_FIELD_BUDGET fields: many small objects around one wide object would otherwise each walk it again."""

    def __init__(self) -> None:
        self._done: Dict[int, str] = {}
        self._left = RAW_FIELD_BUDGET

    def of(self, parameter: Any) -> str:
        key = id(parameter)
        if key not in self._done:
            if self._left <= 0:
                return RAW_SPENT
            allowed = min(RAW_FIELDS, self._left)
            text, looked, cut = _summary(parameter, allowed)
            self._left -= looked
            if cut and allowed < RAW_FIELDS:  # the circuit's budget cut it, not the cap of one summary
                text = text + ", " + RAW_SPENT if text else RAW_SPENT
            self._done[key] = text
        return self._done[key]


def decode(block: Block, source: Obj, raws: Raws, links: Sequence[Tuple[str, str]] = (), wired: bool = False) -> None:
    """Fill the block's parameters, retentive setting, notes and unknowns from the file's block object.

    `links` are the parameters the file takes from another block, (parameter identifier, source token) each; `wired` says that
    a parameter's own connector is connected too. Only one time of STAIRWAY_SWITCH, ON_DELAY or OFF_DELAY taken from one block
    is written (`T=B4`, as the README beside a sample describes it); any other link is reported and not carried, and then no
    stored constant of the block is written, since it may not be what runs. `raws` is the circuit's cache of raw summaries.
    """
    links = list(links)
    pars = parameter_objects(source)
    first = pars[0][1] if pars else None
    keys = PARAM_KEYS.get(block.function, ())
    if block.function in CONFIRMED_TIMER_FUNCTIONS and first is not None:
        times = [token for ident, token in links if ident == "T"]
        if len(times) == 1 and times[0].startswith("B") and not wired:
            block.params["T"] = times[0]
            links.remove(("T", times[0]))
        elif links or wired:
            _unknown_param(block, "T", first, raws, LINKED)
        else:
            _time(block, first)
    elif block.function == "AI_AMPLIFIER" and first is not None:
        if links or wired:
            for key in keys:
                _unknown_param(block, key, first, raws, LINKED)
        else:
            _amplifier(block, first, raws)
    else:
        for key in keys:
            _unknown_param(block, key, first, raws)
    _retention(block, first)
    _unkeyed_settings(block, [parameter for _, parameter in pars])
    for ident, token in sorted(links):
        block.unknown("parameter %s is taken from %s" % (quote_text(ident, 20), token))
        block.notes.append("parameter %s is taken from %s: not carried" % (quote_text(ident, 20), token))
    if block.function in NOT_CARRIED:
        block.unknown("not carried: %s" % NOT_CARRIED[block.function])
        shown = [raw for raw in (raws.of(p) for _, p in pars[:3]) if raw]
        block.notes.append("not carried (the spec has no key): %s; raw: %s" % (NOT_CARRIED[block.function], "; ".join(shown) or "none"))


def _unknown_param(block: Block, key: str, parameter: Optional[Obj], raws: Raws, why: str = "not decoded for") -> None:
    block.params[key] = PLACEHOLDER
    block.unknown("%s=?" % key)
    block.notes.append("%s=? %s %s; raw: %s" % (key, why, block.function, raws.of(parameter) if parameter is not None else "none"))


def _time(block: Block, parameter: Obj) -> None:
    unit = parameter.follow("fTimer", "fParamTime")
    name = unit.class_name.rsplit(".", 1)[-1] if isinstance(unit, Obj) else "none"
    millis = unit.get("fTime", default=None) if isinstance(unit, Obj) else None
    text = format_time(name, millis)
    if text is None:
        block.params["T"] = PLACEHOLDER
        block.unknown("T=?")
        block.notes.append("T=? stored as %s %s ms (not a unit or value an oracle confirmed)" % (quote_text(name, 60), safe_text(millis, 24)))
    else:
        block.params["T"] = text


def _unkeyed_settings(block: Block, parameters: Sequence[Obj]) -> None:
    """Settings the spec has no key for, reported only where the file stores something other than the off or 0 of nearly every sample
    block: reported everywhere, no compare could be complete. Each is reported once a block, whichever parameter object stores it."""
    for name, what in (("fProtection", "parameter protection"), ("fDecimalPlace", "the decimal places shown")):
        stored = next(filter(None, (parameter.get(name, default=None) for parameter in parameters)), None)
        if stored:
            block.unknown("not carried: " + what)
            shown = safe_text(stored, 24) if isinstance(stored, int) else "a value of another type"  # that could be 16 MiB of text
            block.notes.append("not carried (the spec has no key): %s, stored as %s" % (what, shown))


def _is_whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _agrees_with_range(sensor: Obj, stored_gain: Any, offset: Any) -> bool:
    """Whether the sensor's stored measured range is what its stored gain (percent) and offset give over its internal range, in whole numbers:
    measured * 100 == internal * gain + offset * 100 at both ends. Every 0-10 V sample block with a stored gain that was checked against a
    printed circuit satisfies it; a stored gain of 0 beside a range that rises over the internal range does not, and is not the
    0.0 it would print as."""
    low, high, internal_low, internal_high = (sensor.get(name, default=None) for name in RANGE_FIELDS)
    if not all(_is_whole(value) for value in (low, high, internal_low, internal_high, stored_gain, offset)):
        return False
    return low * 100 == internal_low * stored_gain + offset * 100 and high * 100 == internal_high * stored_gain + offset * 100


def _amplifier(block: Block, parameter: Obj, raws: Raws) -> None:
    sensor = parameter.follow("fMeasurement", "fSensor")
    kind = sensor.class_name.rsplit(".", 1)[-1] if isinstance(sensor, Obj) else "none"
    stored_gain = sensor.get("fGain", default=None) if isinstance(sensor, Obj) else None
    gain = format_gain(stored_gain)
    offset = sensor.get("fOffset", default=None) if isinstance(sensor, Obj) else None
    if kind not in CONFIRMED_SENSORS or gain is None or not _is_whole(offset):
        why = "the stored gain and offset are not the displayed ones"
    elif kind == RANGE_CHECKED_SENSOR and not _agrees_with_range(sensor, stored_gain, offset):
        why = "the stored gain and offset do not agree with the stored measured range"
    else:
        block.params["gain"], block.params["offset"] = gain, str(offset)
        block.unknown("not carried: the sensor setting")
        block.notes.append("not carried (the spec has no key): the sensor setting, stored as %s" % quote_text(kind, 60))
        return
    for key in ("gain", "offset"):
        block.params[key] = PLACEHOLDER
    block.unknown("gain=?")
    block.unknown("offset=?")
    block.notes.append("gain=? offset=? sensor %s: %s; raw: %s" % (quote_text(kind, 60), why, raws.of(sensor)))


def _retention(block: Block, parameter: Optional[Obj]) -> None:
    if block.function not in RETENTIVE_FUNCTIONS:
        return
    remanence = parameter.get("fRemanence", default=None) if parameter is not None else None
    stored = remanence.get("fRemanence", default=None) if isinstance(remanence, Obj) else None
    if stored is False and block.function in CONFIRMED_REM_OFF:
        block.retentive = "off"
        return
    block.retentive = PLACEHOLDER
    block.unknown("ret=?")
    block.notes.append("ret=? stored remanence %s for %s (only 'off' on %s has an oracle)" % (
        safe_text(stored, 12), block.function, ", ".join(CONFIRMED_REM_OFF)))
