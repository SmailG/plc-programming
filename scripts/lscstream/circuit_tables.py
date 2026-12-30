"""Tables that map what a Soft Comfort file stores onto the names of the `.logospec` format.

Observed on public sample files, not taken from a Siemens document. A mapping is listed in
skills/siemens-logo/references/lsc-reader.md with whether an oracle file (a PDF print, a screenshot or a README
beside a sample) confirmed it. TERMINALS is pinned to functions.md by a test (test_lsc_circuit_tables.py).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

BLOCK_PKG = "DE.siemens.ad.logo.model.block."
LADDER_DIAGRAM = "DE.siemens.ad.kop.model.WiringDiagramKop"

# Instantiated hardware class (simple name) -> the spec's generation. Assumptions: the class number is the device generation
# (Logo6 = 0BA6, Logo7 = 0BA7, Logo8 = 0BA8) and Logo7ES1 (an "ES" variant) and Logo8Update1 (a later firmware) are the same
# generation as their base. No oracle names a device for any class. Logo4 and Logo5 (0BA4, 0BA5), Asi0 and Unknown have no
# generation in the spec and are refused.
GENERATION_OF_HARDWARE: Dict[str, str] = {
    "Logo6": "0BA6", "Logo7": "0BA7", "Logo7ES1": "0BA7", "Logo8": "0BA8", "Logo8Update1": "0BA8",
}
GENERATION_ASSUMPTIONS = ("Logo6 -> 0BA6, Logo7 -> 0BA7, Logo8 -> 0BA8 (the class number is taken to be the device generation)",
                          "Logo7ES1 -> 0BA7 and Logo8Update1 -> 0BA8 (a variant or later firmware of the same generation)")

# Function block class (simple name, in BLOCK_PKG) -> function name of the spec.
FUNCTION_OF_CLASS: Dict[str, str] = {
    "AndBlock": "AND", "PecAndBlock": "AND_EDGE", "NandBlock": "NAND", "PecNandBlock": "NAND_EDGE", "OrBlock": "OR", "NorBlock": "NOR",
    "XorBlock": "XOR", "NotBlock": "NOT",
    "OnDelayBlock": "ON_DELAY", "OffDelayBlock": "OFF_DELAY", "OnOffDelayBlock": "ONOFF_DELAY", "RetentiveOnDelayBlock": "RET_ON_DELAY",
    "WipingRelayBlock": "WIPING_RELAY", "WipingRelayPECBlock": "EDGE_WIPING_RELAY", "AsymPulseGeneratorBlock": "ASYNC_PULSE",
    "StairsSwitchBlock": "STAIRWAY_SWITCH", "ComfortSwitchBlock": "MULTI_SWITCH",
    "ClockBlock": "WEEKLY_TIMER", "YearClockBlock": "YEARLY_TIMER", "AstronomicalClockBlock": "ASTRO_CLOCK", "StopWatchBlock": "STOPWATCH",
    "CounterBlock": "UPDOWN_COUNTER", "HoursCounterBlock": "HOURS_COUNTER",
    "TriggerBlock": "THRESHOLD_TRIGGER", "AnalogTriggerBlock": "AI_THRESHOLD", "AnalogDeltaTriggerBlock": "AI_DIFFERENCE",
    "AnalogComparatorBlock": "AI_COMPARATOR", "AnalogWatchdogBlock": "AI_WATCHDOG", "AmplifierBlock": "AI_AMPLIFIER",
    "LatchingRelayBlock": "LATCHING_RELAY", "PulseRelayBlock": "PULSE_RELAY", "MessageBlock": "MESSAGE", "ShiftRegisterBlock": "SHIFT_REGISTER",
    "AnalogMuxBlock": "AI_MUX", "PIDBlock": "PI_CONTROLLER", "PWMBlock": "PWM", "AnalogMathsBlock": "MATH", "MathDetectionBlock": "MATH_ERROR",
    "AnalogFilterBlock": "AI_FILTER", "MaxMinBlock": "MAX_MIN",
}

# Terminals of a function in the order a block line lists them, as the file names them (`InBlockConnector.fConnectorName`).
# Pinned to the first part of the "Inputs; parameters" cell of functions.md. The parameter pins (`Par`, `T`, `No 1`, `P`) are
# not terminals: they are the connectors that carry a parameter object, and the reader tells them apart by that.
_GATE4 = ("1", "2", "3", "4")
TERMINALS: Dict[str, Tuple[str, ...]] = {
    "AND": _GATE4, "AND_EDGE": _GATE4, "NAND": _GATE4, "NAND_EDGE": _GATE4, "OR": _GATE4, "NOR": _GATE4, "XOR": ("1", "2"), "NOT": ("1",),
    "ON_DELAY": ("Trg",), "OFF_DELAY": ("Trg", "R"), "ONOFF_DELAY": ("Trg",), "RET_ON_DELAY": ("Trg", "R"), "WIPING_RELAY": ("Trg",),
    "EDGE_WIPING_RELAY": ("Trg", "R"), "ASYNC_PULSE": ("En", "Inv"), "RANDOM_GENERATOR": ("En",), "STAIRWAY_SWITCH": ("Trg",),
    "MULTI_SWITCH": ("Trg", "R"), "WEEKLY_TIMER": (), "YEARLY_TIMER": (), "ASTRO_CLOCK": (), "STOPWATCH": ("En", "Lap", "R"),
    "UPDOWN_COUNTER": ("R", "Cnt", "Dir"), "HOURS_COUNTER": ("R", "En", "Ral"), "THRESHOLD_TRIGGER": ("Fre",), "AI_THRESHOLD": ("Ax",),
    "AI_DIFFERENCE": ("Ax",), "AI_COMPARATOR": ("Ax", "Ay"), "AI_WATCHDOG": ("En", "Ax"), "AI_AMPLIFIER": ("Ax",),
    "LATCHING_RELAY": ("S", "R"), "PULSE_RELAY": ("Trg", "S", "R"), "MESSAGE": ("En",), "SOFTKEY": ("En",),
    "SHIFT_REGISTER": ("In", "Trg", "Dir", "R"), "AI_MUX": ("En", "S1", "S2"), "AI_RAMP": ("En", "Sel", "St"),
    "PI_CONTROLLER": ("A/M", "R", "PV"), "PWM": ("En", "Ax"), "MATH": ("En",), "MATH_ERROR": ("En", "R"), "AI_FILTER": ("Ax",),
    "MAX_MIN": ("En", "S1", "Ax"), "AVERAGE": ("En", "R", "Ax"), "FLOAT_TO_INT": (), "INT_TO_FLOAT": ("Ax",),
}
SHIFT_REGISTER_RESET_GENERATIONS = ("0BA8",)  # the fourth terminal R exists on 0BA8 only (functions.md)

# Constant and terminal blocks: class (simple name, in BLOCK_PKG) -> (the prefix the file stores, the spec connector kind).
# F (TD function key) is read as the spec's F: the names table of the files uses the same id (`F4`). Not a mapping an oracle confirmed.
SOURCE_CLASSES: Dict[str, Tuple[str, str]] = {
    "InputBlock": ("I", "I"), "AnalogInputBlock": ("AI", "AI"), "OutputBlock": ("Q", "Q"), "AnalogOutputBlock": ("AQ", "AQ"),
    "MarkerBlock": ("M", "M"), "AnalogMarkerBlock": ("AM", "AM"), "VirtualOutputBlock": ("X", "X"),
    "TDFunctionKeyInputBlock": ("F", "F"), "ShiftRegisterInputBlock": ("S", "S"),
}
# The classes whose in-connector holds what drives them: `Q1 = B7`.
TARGET_CLASSES = ("OutputBlock", "AnalogOutputBlock", "MarkerBlock", "AnalogMarkerBlock", "VirtualOutputBlock")
CONSTANT_CLASSES = {"HighBlock": "Hi", "LowBlock": "Lo"}
# Classes with a known name and no mapping, with the reason; any other class is refused with "no mapping".
REFUSED_CLASSES: Dict[str, str] = {
    "UDFBlock": "a user-defined function: its contents are not read",
    "DeputyBlock": "a connection point of a user-defined function",
    "DataLogBlock": "a data log, which the spec cannot express",
    "NetworkNodeBlock": "a network input or output: the file's N prefix is not confirmed to be the spec's NI, NQ",
    "AnalogNetworkNodeBlock": "a network analog input or output: not confirmed to be the spec's NAI, NAQ",
    "SOutputBlock": "an S output: its meaning in the spec is not confirmed",
    "SAnalogOutputBlock": "an S analog output: its meaning in the spec is not confirmed",
    "KeyInputBlock": "a cursor key: its K prefix is not confirmed to be the spec's C",
}

# Settings the file stores for the whole program, by the field name its class descriptors carry. The converter never reads their values and the spec has no line
# for them; a file that stores one gets a `Not read` header line naming the field (never a value), and no unknown: they are outside the exit codes. Which ones matter to a program (analog
# outputs at STOP, the analog input mode, network and access settings, the program password, the decimal place of an analog display) is for the reader of
# the file to check in Soft Comfort: a field listed here says it is stored, not what it holds.
NOT_READ_FIELDS = ("fAnalogOutputFixedValuesMap", "fAnalogOutputTypesMap", "fAnalogInput2_or_4", "fNetworkInfo", "fPassword", "fDecimalPlace",
                   "fBlockVMMapping", "fMessageGlobalInfo", "fEmailEventMapping")

# Functions with a retentive setting ("option" in functions.md).
RETENTIVE_FUNCTIONS = frozenset({
    "ON_DELAY", "OFF_DELAY", "ONOFF_DELAY", "RET_ON_DELAY", "WIPING_RELAY", "EDGE_WIPING_RELAY", "ASYNC_PULSE", "STAIRWAY_SWITCH",
    "MULTI_SWITCH", "STOPWATCH", "UPDOWN_COUNTER", "AI_WATCHDOG", "LATCHING_RELAY", "PULSE_RELAY", "SOFTKEY", "SHIFT_REGISTER",
    "MAX_MIN", "AVERAGE",
})


def terminals(function: str, generation: str) -> Tuple[str, ...]:
    names = TERMINALS[function]
    if function == "SHIFT_REGISTER" and generation not in SHIFT_REGISTER_RESET_GENERATIONS:
        return names[:3]
    return names


def hardware_simple_name(class_name: Optional[str]) -> Optional[str]:
    return None if class_name is None else class_name.rsplit(".", 1)[-1]
