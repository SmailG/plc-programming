"""Builds SYNTHETIC LOGO!Soft Comfort circuit streams for the converter tests.

Not a test module. Every class layout and value here is invented for the tests; nothing is copied from a Soft Comfort file. The
class NAMES are the ones the converter looks for (they are its interface), so a stream built here reaches the same code a real file does.
Objects are written depth first with back references, as a Java serializer does, so a block that reads from an earlier block
costs one reference; list sources before the blocks that read them.
"""

from __future__ import annotations

import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

from lsc_synth import SC_SERIALIZABLE, SC_WRITE_METHOD, TC_OBJECT, Enc

STR = "Ljava/lang/String;"
PKG = "DE.siemens.ad.logo.model."
BLOCK_PKG = PKG + "block."
HEADER_END_FIELDS = None


class Cls:
    def __init__(self, name: str, fields: Sequence[Tuple[str, str, Optional[str]]] = (), parent: Optional["Cls"] = None, flags: int = SC_SERIALIZABLE):
        self.name, self.fields, self.parent, self.flags = name, tuple(fields), parent, flags

    def chain(self) -> List["Cls"]:
        links, cls = [], self
        while cls is not None:
            links.append(cls)
            cls = cls.parent
        return links[::-1]  # root first


class Inst:
    def __init__(self, cls: Cls, **values: Any):
        self.cls, self.values, self.annotation = cls, dict(values), []

    def at(self, cls_name: str, field: str, value: Any) -> "Inst":
        self.values[(cls_name, field)] = value
        return self


class Arr:
    """An array. `shared=True`: written once, and every later reference to the same object is a back reference."""

    def __init__(self, name: str, items: Sequence[Any], shared: bool = False):
        self.name, self.items, self.shared = name, list(items), shared


class Shared(str):
    """A string that is written once however many fields hold it (a Java serializer writes one string object once)."""


class Graph:
    """Writes an object graph into an Enc."""

    def __init__(self, enc: Enc):
        self.e = enc
        self.descs: Dict[int, int] = {}
        self.handles: Dict[int, int] = {}

    def desc(self, cls: Cls) -> None:
        if id(cls) in self.descs:
            self.e.ref(self.descs[id(cls)])
            return
        handle = self.e.desc_head(cls.name, cls.fields, cls.flags)
        self.descs[id(cls)] = handle
        if cls.parent is None:
            self.e.null()
        else:
            self.desc(cls.parent)

    def value(self, code: str, v: Any) -> None:
        e = self.e
        if code == "I":
            e.i32(v or 0)
        elif code == "J":
            e.i64(v or 0)
        elif code == "Z":
            e.u8(1 if v else 0)
        elif code == "F":
            e.raw(struct.pack(">f", v or 0.0))
        elif code == "S":
            e.raw(struct.pack(">h", v or 0))
        else:
            self.ref_or_write(v)

    def ref_or_write(self, v: Any) -> None:
        e = self.e
        if v is None:
            e.null()
        elif isinstance(v, Shared):
            if id(v) in self.handles:
                e.ref(self.handles[id(v)])
            else:
                self.handles[id(v)] = e.long_string(str(v))
        elif isinstance(v, str):
            e.string(v)
        elif isinstance(v, Arr) and v.shared and id(v) in self.handles:
            e.ref(self.handles[id(v)])
        elif isinstance(v, Arr):
            handle = e.array(lambda en: en.classdesc(v.name), len(v.items))
            if v.shared:
                self.handles[id(v)] = handle
            for item in v.items:
                self.ref_or_write(item)
        elif id(v) in self.handles:
            e.ref(self.handles[id(v)])
        else:
            e.u8(TC_OBJECT)
            self.desc(v.cls)
            self.handles[id(v)] = e.handle()
            for cls in v.cls.chain():
                for code, name, _ in cls.fields:
                    self.value(code, v.values.get((cls.name, name), v.values.get(name)))
                if cls.flags & SC_WRITE_METHOD:
                    for item in (v.annotation.get(cls.name, []) if isinstance(v.annotation, dict) else v.annotation):
                        e.block(item) if isinstance(item, bytes) else self.ref_or_write(item)
                    e.end_block()


# ---- the invented class layouts -------------------------------------------------------------------------------------------------

VECTOR = Cls("java.util.Vector", [("I", "capacityIncrement", None), ("I", "elementCount", None), ("[", "elementData", "[Ljava/lang/Object;")])
HASHTABLE = Cls("java.util.Hashtable", [("F", "loadFactor", None), ("I", "threshold", None)], flags=SC_SERIALIZABLE | SC_WRITE_METHOD)
BLOCK = Cls(PKG + "Block", [("I", "fBlockNumber", None), ("L", "fBlockNumberPrefix", STR), ("L", "fUserDefinedName", STR),
                            ("[", "fInConnectors", "[L" + PKG + "InBlockConnector;"), ("[", "fOutConnectors", "[L" + PKG + "OutBlockConnector;"),
                            ("L", "fParameterInConnectors", "Ljava/util/Vector;")])
CONNECTOR = Cls(PKG + "BlockConnector", [("Z", "fNegated", None), ("L", "fConnectorName", STR), ("L", "fOwner", "L" + PKG + "Block;")])
IN_CONNECTOR = Cls(PKG + "InBlockConnector", [("L", "fConnectorName", STR), ("L", "fPreviousConnector", "L" + PKG + "OutBlockConnector;"),
                                              ("L", "fPreviousConnectors", "Ljava/util/Vector;")], CONNECTOR)
BINARY_IN = Cls(PKG + "BinaryInBlockConnector", [], IN_CONNECTOR)
PARAMETER_IN = Cls(PKG + "ParameterInBlockConnector", [("L", "fParameter", "L" + PKG + "BlockParameter;")], IN_CONNECTOR)
PARAMETER_ANALOG_IN = Cls(PKG + "ParameterAnalogInBlockConnector", [("L", "parameterItem", "L" + PKG + "ParameterItem;")], IN_CONNECTOR)
PARAMETER_ITEM = Cls(PKG + "ParameterItem", [("L", "fIdentifier", STR)])
OUT_CONNECTOR = Cls(PKG + "OutBlockConnector", [], CONNECTOR)
UNIT_FIELDS = [("J", "fTime", None)]
TIMER = Cls(PKG + "Timer", [("L", "fParamTime", "L" + PKG + "TimeUnit;")])
REMANENCE = Cls(PKG + "Remanence", [("Z", "fRemanence", None)])
TIMER_PARAMETER = Cls(PKG + "OnDelayParameter", [("L", "fTimer", "L" + PKG + "Timer;"), ("L", "fRemanence", "L" + PKG + "Remanence;")])
PLAIN_PARAMETER = Cls(PKG + "LatchingRelayParameter", [("L", "fRemanence", "L" + PKG + "Remanence;"), ("L", "fState", STR)])
AMPLIFIER_PARAMETER = Cls(PKG + "AmplifierParameter", [("L", "fMeasurement", "Ljava/lang/Object;")])
MEASUREMENT = Cls(PKG + "Measurement", [("L", "fSensor", "Ljava/lang/Object;")])
SENSOR_FIELDS = [("I", "fGain", None), ("I", "fOffset", None)]
RANGE_FIELDS = [("I", "fMinMeasuredValue", None), ("I", "fMaxMeasuredValue", None), ("I", "fMinInternalValue", None), ("I", "fMaxInternalValue", None)]
WIRING = Cls(PKG + "WiringDiagram", [("L", "fHardware", "Ljava/lang/Object;"), ("L", "fBlockVector", "Ljava/util/Vector;")])
LADDER = Cls("DE.siemens.ad.kop.model.WiringDiagramKop", [], WIRING)
NAMES = Cls(PKG + "InputNamesManager", [("L", "fHashtable", "Ljava/util/Hashtable;")])
COMMENTS = Cls(PKG + "CommentManager", [("L", "fHashtable", "Ljava/util/Hashtable;")])
COMMENT = Cls(PKG + "CommentParameter", [("L", "fText", STR)])
DRAWING = Cls("DE.siemens.ad.pdraw.standard.LogoDrawing", [("L", "fWiringDiagram", "L" + PKG + "WiringDiagram;"),
                                                           ("L", "fInputNamesManager", "L" + PKG + "InputNamesManager;"),
                                                           ("L", "fCommentManager", "L" + PKG + "CommentManager;")])
_class_cache: Dict[Any, Cls] = {}


def named(name: str, fields: Sequence = (), parent: Optional[Cls] = None) -> Cls:
    """One Cls per name and layout, so two instances of a class share a descriptor and no test depends on which layout came first."""
    key = (name, tuple(fields), id(parent))
    if key not in _class_cache:
        _class_cache[key] = Cls(name, fields, parent)
    return _class_cache[key]


def hashtable(pairs: Dict[str, Any]) -> Inst:
    table = Inst(HASHTABLE, loadFactor=0.75, threshold=8)
    table.annotation = [struct.pack(">ii", 11, len(pairs))]
    for key, value in pairs.items():
        table.annotation += [key, value]
    return table


class In:
    """An input of a block: a pin name, the block it reads from, whether inverted, or a parameter it carries."""

    def __init__(self, name: str, src: Optional["B"] = None, neg: bool = False, param: Optional[Inst] = None, link: Optional[Tuple[str, "B"]] = None):
        self.name, self.src, self.neg, self.param, self.link = name, src, neg, param, link


class B:
    """A block of the invented circuit: `B("OnDelayBlock", 3, [In("Trg", i1), In("T", param=timer(5000))])`."""

    def __init__(self, cls: str, number: int, inputs: Sequence[In] = (), prefix: str = "B", title: str = "", package: str = BLOCK_PKG,
                 extra: Optional[Dict[str, Any]] = None):
        self.inst = Inst(named(package + cls, [], BLOCK), fBlockNumber=number, fBlockNumberPrefix=prefix, fUserDefinedName=title)
        self.out = Inst(OUT_CONNECTOR, fNegated=False, fConnectorName="", fOwner=self.inst)
        connectors = []
        for pin in (p for p in inputs if p.link is None):
            klass = PARAMETER_IN if pin.param is not None else BINARY_IN
            con = Inst(klass, fNegated=pin.neg, fPreviousConnector=pin.src.out if pin.src else None, fOwner=self.inst, fParameter=pin.param)
            con.at(CONNECTOR.name, "fConnectorName", "").at(IN_CONNECTOR.name, "fConnectorName", pin.name)
            connectors.append(con)
        self.inst.values.update(fInConnectors=Arr("[L" + PKG + "InBlockConnector;", connectors), fOutConnectors=Arr("[L" + PKG + "OutBlockConnector;", [self.out]),
                                **(extra or {}))
        links = [Inst(PARAMETER_ANALOG_IN, fPreviousConnector=pin.link[1].out if pin.link[1] else None, fOwner=self.inst,
                      parameterItem=Inst(PARAMETER_ITEM, fIdentifier=pin.link[0])) for pin in inputs if pin.link]
        if links:
            self.inst.values["fParameterInConnectors"] = Inst(VECTOR, elementCount=len(links), elementData=Arr("[Ljava/lang/Object;", links))


def timer(unit: str, millis: int, rem: Optional[bool] = False) -> Inst:
    unit_cls = named(PKG + unit, UNIT_FIELDS)
    rem_inst = None if rem is None else Inst(REMANENCE, fRemanence=rem)
    return Inst(TIMER_PARAMETER, fTimer=Inst(TIMER, fParamTime=Inst(unit_cls, fTime=millis)), fRemanence=rem_inst)


def relay_parameter(rem: Optional[bool] = False) -> Inst:
    return Inst(PLAIN_PARAMETER, fRemanence=None if rem is None else Inst(REMANENCE, fRemanence=rem))


def amplifier(sensor: str, gain: int, offset: int, measured: Optional[Tuple[Any, Any]] = None, internal: Tuple[Any, Any] = (0, 1000),
              ranges: bool = True, range_code: str = "I") -> Inst:
    """An amplifier parameter. The stored measured range is, by default, what the stored gain and offset imply over the internal range
    (as in every sample that has one); `measured` stores another, `ranges=False` stores none. `range_code` is the field type of the four
    range fields (`I` as in the samples; `F` or `Z` for a file that stores something else there)."""
    if not ranges:
        sensor_cls = named(PKG + "dialog.comp.Measurement$" + sensor, SENSOR_FIELDS)
        return Inst(AMPLIFIER_PARAMETER, fMeasurement=Inst(MEASUREMENT, fSensor=Inst(sensor_cls, fGain=gain, fOffset=offset)))
    low, high = measured if measured is not None else tuple(value * gain // 100 + offset for value in internal)
    fields = SENSOR_FIELDS + [(range_code, name, None) for _, name, _ in RANGE_FIELDS]
    name = PKG + "dialog.comp.Measurement$" + sensor
    sensor_cls = named(name, fields) if range_code == "I" else Cls(name, fields)  # `named` keeps one layout per class name
    return Inst(AMPLIFIER_PARAMETER, fMeasurement=Inst(MEASUREMENT, fSensor=Inst(
        sensor_cls, fGain=gain, fOffset=offset, fMinMeasuredValue=low, fMaxMeasuredValue=high, fMinInternalValue=internal[0], fMaxInternalValue=internal[1])))


def circuit_bytes(blocks: Sequence[B], hardware: Optional[str] = "Logo8", ladder: bool = False, names: Optional[Dict[str, str]] = None,
                  comments: Optional[Dict[str, str]] = None, count: Optional[int] = None) -> bytes:
    """A plain stream: header block, then the drawing as the last top-level object. `count` overrides the vector's element count."""
    hardware_inst = None if hardware is None else Inst(named(PKG + "hardware." + hardware, [], None))
    vector = Inst(VECTOR, elementCount=len(blocks) if count is None else count, elementData=Arr("[Ljava/lang/Object;", [b.inst for b in blocks]))
    diagram = Inst(LADDER if ladder else WIRING, fHardware=hardware_inst, fBlockVector=vector)
    name_table = hashtable(dict(names or {}))
    comment_table = hashtable({k: Inst(COMMENT, fText=v) for k, v in (comments or {}).items()})
    drawing = Inst(DRAWING, fWiringDiagram=diagram, fInputNamesManager=Inst(NAMES, fHashtable=name_table),
                   fCommentManager=Inst(COMMENTS, fHashtable=comment_table))
    enc = Enc().header(8, 2, 100, 0)
    Graph(enc).ref_or_write(drawing)
    return enc.bytes()
