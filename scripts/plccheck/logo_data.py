"""Tables for the LOGO! circuit spec checker: limits, hardware and the per-function memory costs.

Every number is from a Siemens document named beside it; see skills/siemens-logo/references/.
"""

from __future__ import annotations

import re

GENERATIONS = ("0BA6", "0BA7", "0BA8")
# Sources: 0BA6 and 0BA7 Siemens LOGO! manual 04/2011 A5E03556174-01 section 3.9 (limits, memory
# tables), 0BA8 LOGO! 8 system manual 06/2023 A5E33039675-AL section 3.10. The 0BA7 byte limit is 8400 in the
# device manual (preface p. 5, section 3.9 pp. 130 and 134) and in the LOGO!Soft Comfort V8.4 online help 06/2023 section 1.5 (p. 23);
# the help's section 5.6.2.2 (p. 451) says 8000. The manual of the device wins over the one line of a software help that
# contradicts its own section 1.5, so 8400 is used; a spec between 8000 and 8400 bytes is therefore not reported
# (Determine LOGO! decides).
# The help's memory table (section 5.6.2.1, "0BA7 and 0BA8", pp. 447-448) is one table for both generations and lists the 0BA8-only converters;
# for ten functions its figures exceed the 0BA7 cost in the 2011 manual (section 3.9, pp. 132-133). The manual of the device wins, as for the
# byte limit. One exception: the analog watchdog carries the help's 3 REM bytes on all three generations (tables pp. 447-449), because the
# manual's table lists none for a function whose own description offers retentivity (section 4.4.21, p. 223).
MAX_BLOCKS = {"0BA6": 200, "0BA7": 400, "0BA8": 400}
MAX_BYTES = {"0BA6": 3800, "0BA7": 8400, "0BA8": 8500}
MAX_REM = 250
# Connector counts per generation: manual 04/2011 sections 2.1 and 4.1, system manual 06/2023
# sections 3.1 (p. 64) and 3.2 (p. 65), help section 5.1.1.7 (p. 272: open connectors X, 16 on 0BA6 and 64 on 0BA7 and 0BA8).
# F1 to F4 are the TD (TDE on 0BA8) function keys ([M] section 4.1, p. 140; [S] p. 81).
# The hardware (base + modules) can narrow I, AI, Q and AQ further.
LIMITS = {
    "0BA6": {"I": 24, "AI": 8, "Q": 16, "AQ": 2, "M": 27, "AM": 6, "C": 4, "F": 4, "X": 16,
             "NI": 0, "NAI": 0, "NQ": 0, "NAQ": 0},
    "0BA7": {"I": 24, "AI": 8, "Q": 16, "AQ": 2, "M": 27, "AM": 16, "C": 4, "F": 4, "X": 64,
             "NI": 64, "NAI": 32, "NQ": 64, "NAQ": 16},
    "0BA8": {"I": 24, "AI": 8, "Q": 20, "AQ": 8, "M": 64, "AM": 64, "C": 4, "F": 4, "X": 64,
             "NI": 64, "NAI": 32, "NQ": 64, "NAQ": 16},
}
# Shift register bits: S1 to S8 on 0BA6 ([H] section 5.3.6.10, p. 414); S1.1 to S4.8 on 0BA7 and 0BA8 ([M] section 4.1, [S] section 3.2,
# [H] section 5.1.1.6, p. 272, which also names S1 to S8 for 0BA8). Registers per circuit program: one on 0BA6, four on 0BA7 and 0BA8
# ([H] section 5.3.6.9, p. 412).
SHIFT_BITS = 8
SHIFT_REGISTERS = {"0BA6": 1, "0BA7": 4, "0BA8": 4}
# The one flag the device drives itself, so reading it needs no `=` line: M8, which is high in the first cycle only ([M] section 4.1,
# p. 139; [H] p. 273; [S] section 4.1, "Startup flag M8"). M25 to M27 (backlight, character set) and M28 to M31 (the further 0BA8
# backlight colours) are flags that the circuit program writes ([M] section 4.1, pp. 139-140; [H] p. 273: "use the outputs of timers,
# message texts, or other function blocks to activate the backlight flags"), so a read of one that no line writes is constant 0.
SYSTEM_FLAGS = {"M8"}
# Connectors that only a `=` line can write; reading one that no line writes reads constant 0.
NEEDS_WRITER = {"M", "AM", "NQ", "NAQ"}
# Except that on a networked generation a partner can write M and AM: the Modbus address space of 0BA8 lists both as R/W ([H] section
# 2.8.1.20, p. 65), and the digital and analog flags are among the data a base module shares with S7/Modbus by VM address, 0BA7 and later
# ([H] section 2.8.5.44, pp. 169-171). Only the 0BA8 Modbus table gives a direction: that a 0BA7 or an S7 partner can WRITE a flag is
# unverified. The read is then a warning, not an error. 0BA6 has no Ethernet, and NQ and NAQ are written by the circuit program only:
# those stay errors.
PARTNER_WRITABLE = {"M", "AM"}
NETWORKED = {"0BA7", "0BA8"}
WRITABLE = {"Q", "AQ", "M", "AM", "NQ", "NAQ", "X"}  # X: an open connector takes the output of an otherwise unused block ([H] p. 272)
CONSTANTS = {"HI", "LO", "X"}
# Functions of LOGO! 8.FS4 and later only ([H] function matrix, section 5.6.1, p. 445, and sections 5.3.6.12 and 5.3.6.13): a program
# that uses them cannot go to an older LOGO! 8 device. The generation `0BA8` does not tell the FS number.
FS4_FUNCTIONS = {"FLOAT_TO_INT", "INT_TO_FLOAT"}

# Base modules: name -> (generations, onboard analog-capable inputs, supply class). Manual 04/2011
# chapter 1 (an unnumbered chapter; versions table p. 24, App. E p. 363: 0BA7 has only the 12/24RCE and 230RCE) for 0BA6 and 0BA7, and
# system manual 06/2023 section 1.2 for 0BA8; all have 8 DI and 4 outputs.
_BASES = (
    ("0BA6", "12/24RC 24 24C 12/24RCO 24O 24CO", 4, "low"), ("0BA6", "24RC 24RCO", 0, "low"),
    ("0BA6", "230RC 230RCO", 0, "230"),
    ("0BA7 0BA8", "12/24RCE", 4, "low"), ("0BA7 0BA8", "230RCE", 0, "230"),
    ("0BA8", "24CE 12/24RCEO 24CEO", 4, "low"), ("0BA8", "24RCE 24RCEO", 0, "low"), ("0BA8", "230RCEO", 0, "230"),
)
BASES = {name: (tuple(gens.split()), ai, cls) for gens, names, ai, cls in _BASES for name in names.split()}
# Expansion modules: name -> (digital inputs, digital outputs, analog inputs, analog outputs, class, generations).
# Compatibility between a base and a module: manual 04/2011 section 2.1.3 (230 V modules only on 230 V bases).
# AM2 PT100 is in the 0BA6/0BA7 manual but not in the LOGO! 8 module lists ([S] section 1.2, p. 25, and section 2.1.4, p. 37).
_ALL = "0BA6 0BA7 0BA8"
_MODULES = (
    ("DM812/24R DM824 DM824R", 4, 4, 0, 0, "low", _ALL), ("DM8230R", 4, 4, 0, 0, "230", _ALL),
    ("DM1624 DM1624R", 8, 8, 0, 0, "low", _ALL), ("DM16230R", 8, 8, 0, 0, "230", _ALL),
    ("AM2 AM2RTD", 0, 0, 2, 0, "any", _ALL), ("AM2PT100", 0, 0, 2, 0, "any", "0BA6 0BA7"), ("AM2AQ", 0, 0, 0, 2, "any", _ALL),
)
# The connector kinds a module adds, in the column order of MODULES, with the words a finding uses.
MODULE_KINDS = (("I", "digital inputs"), ("Q", "digital outputs"), ("AI", "analog inputs"), ("AQ", "analog outputs"))
MODULES = {name: row[1:-1] + (tuple(row[-1].split()),) for row in _MODULES for name in row[0].split()}

_FUNCTION_ROWS = """
# function            0BA6 prog/rem   0BA7 prog/rem   0BA8 prog/rem   ("-" = no such function on that generation)
AND                   12/0  12/0  12/0
AND_EDGE              12/0  12/0  12/0
NAND                  12/0  12/0  12/0
NAND_EDGE             12/0  12/0  12/0
OR                    12/0  12/0  12/0
NOR                   12/0  12/0  12/0
XOR                    8/0   8/0   8/0
NOT                    4/0   8/0   8/0
ON_DELAY               8/3  12/3  12/3
OFF_DELAY             12/3  16/3  16/3
ONOFF_DELAY           12/3  16/3  16/3
RET_ON_DELAY          12/3  16/3  16/3
WIPING_RELAY           8/3  12/3  12/3
EDGE_WIPING_RELAY     16/4  20/4  20/4
ASYNC_PULSE           12/3  16/3  16/3
RANDOM_GENERATOR      12/0  16/0  16/0
STAIRWAY_SWITCH       12/3  16/3  16/3
MULTI_SWITCH          16/3  20/3  20/3
WEEKLY_TIMER          20/0  22/0  24/0
YEARLY_TIMER          12/0  12/0  12/0
ASTRO_CLOCK            -    20/0  40/0
STOPWATCH              -    28/17 28/19
UPDOWN_COUNTER        28/5  32/5  32/5
HOURS_COUNTER         28/9  36/9  36/13
THRESHOLD_TRIGGER     16/0  16/0  20/0
AI_THRESHOLD          16/0  20/0  20/0
AI_DIFFERENCE         16/0  20/0  20/0
AI_COMPARATOR         24/0  24/0  24/0
AI_WATCHDOG           20/3  24/3  24/3
AI_AMPLIFIER          12/0  12/0  12/0
PWM                   24/0  30/0  32/0
MATH                  20/0  24/0  24/0
MATH_ERROR            12/1  16/1  16/1
AI_MUX                20/0  20/0  20/0
AI_RAMP               36/0  40/0  40/0
PI_CONTROLLER         40/2  44/2  44/2
AI_FILTER              -    16/0  20/0
MAX_MIN                -    20/6  20/7
AVERAGE                -    32/16 32/20
LATCHING_RELAY         8/1  12/1  12/1
PULSE_RELAY           12/1  12/1  12/1
MESSAGE               8/0   12/0  12/0
SOFTKEY                8/2  12/2  12/2
SHIFT_REGISTER        12/1  16/1  16/1
FLOAT_TO_INT           -     -    20/0
INT_TO_FLOAT           -     -    24/0
UDF                    -    ?     ?
"""
# Manual 04/2011 section 4.3.4 (p. 153) and system manual 06/2023 section 4.3.4 (p. 146): always retentive, so their REM bytes
# count whether or not `ret=on` is written. (Weekly and yearly timers are always retentive too but have no REM cost in these tables.)
ALWAYS_RETENTIVE = {"HOURS_COUNTER", "PI_CONTROLLER"}


def _parse_functions() -> dict[str, dict[str, tuple[int | None, int]]]:
    table: dict[str, dict[str, tuple[int | None, int]]] = {}
    for row in _FUNCTION_ROWS.splitlines():
        if not row.strip() or row.lstrip().startswith("#"):
            continue
        name, *cells = row.split()
        costs = {}
        for gen, cell in zip(GENERATIONS, cells):
            if cell == "-":
                continue
            # "?" is a UDF: its size is that of the blocks inside it, which the spec does not carry.
            prog, _, rem = cell.partition("/")
            costs[gen] = (None, 0) if cell == "?" else (int(prog), int(rem))
        table[name] = costs
    return table


FUNCTIONS = _parse_functions()


# Input terminals per function: how many connections a block line can carry before its first `;`. The maximum, because the manuals give an
# unused input a default (below): the number before the first `;` of the "Inputs; parameters" cell of functions.md, which test_logo_table.py
# compares. An int is the same on every generation; a dict gives the generations where it differs (the shift register's reset input R is in the
# LOGO! 8 manual, [S] section 4.4.27, p. 226, and the help's 8.FS4 shift register, section 5.3.6.9; the 0BA6/0BA7 manual, section 4.4.27,
# p. 245, and the help's "0BA7 to 0BA8" one, section 5.3.6.10, have In, Trg, Dir). A UDF is left out: its terminals depend on its contents.
# Unused inputs: "Unused logical inputs of special functions default to logical "0"" ([M] section 4.3.1, p. 150; [S] p. 144), "At an unused
# block input (x): x = 1" for AND and NAND and 0 for OR, NOR and XOR ([M] section 4.2, pp. 143-149), so there is no minimum.
MAX_INPUTS: dict[str, int | dict[str, int]] = {
    **{name: 4 for name in ("AND", "AND_EDGE", "NAND", "NAND_EDGE", "OR", "NOR")}, "XOR": 2, "NOT": 1,
    **{name: 0 for name in ("WEEKLY_TIMER", "YEARLY_TIMER", "ASTRO_CLOCK", "FLOAT_TO_INT")},
    **{name: 1 for name in ("ON_DELAY", "ONOFF_DELAY", "WIPING_RELAY", "RANDOM_GENERATOR", "STAIRWAY_SWITCH", "THRESHOLD_TRIGGER",
                            "AI_THRESHOLD", "AI_DIFFERENCE", "AI_AMPLIFIER", "MESSAGE", "SOFTKEY", "MATH", "AI_FILTER", "INT_TO_FLOAT")},
    **{name: 2 for name in ("OFF_DELAY", "RET_ON_DELAY", "EDGE_WIPING_RELAY", "ASYNC_PULSE", "MULTI_SWITCH", "AI_COMPARATOR",
                            "AI_WATCHDOG", "LATCHING_RELAY", "PWM", "MATH_ERROR")},
    **{name: 3 for name in ("STOPWATCH", "UPDOWN_COUNTER", "HOURS_COUNTER", "PULSE_RELAY", "AI_MUX", "AI_RAMP", "PI_CONTROLLER", "MAX_MIN",
                            "AVERAGE")},
    "SHIFT_REGISTER": {"0BA6": 3, "0BA7": 3, "0BA8": 4},
}


# Terminals the sources disagree on, past the MAX_INPUTS count: the message text's priority input P is an input in [M] section 4.4.25 (p. 233) and in
# the help (sections 5.3.6.3 and 5.3.6.4, pp. 386 and 392), and a parameter of the block in [S] section 4.4.25 (p. 214). A connection there is
# a warning, one past it an error. functions.md names the dispute in the function's cell, which test_logo_table.py checks.
DISPUTED_INPUTS = {"MESSAGE": 1}


def max_inputs(function: str, gen: str) -> int | None:
    """The most inputs a block of this function takes on this generation; None for a function the table does not know (UDF)."""
    limit = MAX_INPUTS.get(function)
    return limit.get(gen) if isinstance(limit, dict) else limit


# Block parameters (the `;` fields of a block line). `ret` is the one every function may carry. The keys are the ones circuit-spec-format.md
# defines in its "Parameter keys" table, each with the manual's own name; functions.md lists them per function in its "Inputs; parameters"
# column and test_logo_table.py checks both. A function with a list here warns on any other key and names its own keys; a function that names
# no key there is left out of PARAM_KEYS and warns only on a near-miss of `ret` (RET_NEAR_MISSES), because the manuals' own names for its
# parameters (`MI`, `OT`, `SP`, `Mode`, `St`, `Sn`) are not keys of this table. Functions with no parameters take `ret` only.
TIME_KEYS = ("T", "TH", "TL")
PARAM_KEYS = {
    **{name: () for name in ("AND", "AND_EDGE", "NAND", "NAND_EDGE", "OR", "NOR", "XOR", "NOT", "LATCHING_RELAY")},
    **{name: ("T",) for name in ("ON_DELAY", "OFF_DELAY", "RET_ON_DELAY", "WIPING_RELAY")},
    **{name: ("TH", "TL") for name in ("ONOFF_DELAY", "EDGE_WIPING_RELAY", "ASYNC_PULSE", "RANDOM_GENERATOR")},
    "UPDOWN_COUNTER": ("On", "Off", "StartVal"), "THRESHOLD_TRIGGER": ("On", "Off", "G_T"),
    "AI_THRESHOLD": ("gain", "offset", "On", "Off"), "AI_COMPARATOR": ("gain", "offset", "On", "Off"),
    "AI_DIFFERENCE": ("gain", "offset", "On"), "AI_WATCHDOG": ("gain", "offset"),
    "AI_AMPLIFIER": ("gain", "offset"), "PWM": ("gain", "offset", "T"),
}
# The key names of that table: the union of PARAM_KEYS and the astronomical clock's (functions.md names no keys for it).
GLOBAL_PARAMS = ("T", "TH", "TL", "On", "Off", "G_T", "gain", "offset", "StartVal", "longitude", "latitude")
PARAM_ALLOWED = {name: frozenset({key.lower() for key in keys} | {"ret"}) for name, keys in PARAM_KEYS.items()}
# The spellings of `ret` that a person writes for the retentive setting (lower case): on a function with no key list they are the one thing that
# warns, since the memory count would ignore them.
RET_NEAR_MISSES = frozenset({"rem", "retain", "retentive", "retention", "r"})
# A value written for a parameter whose value cannot be read yet (a transcription of an existing program): `T=?`. One warning each.
PLACEHOLDER = "?"
# The time a block cannot do without: the timers whose cell lists T (or TH and TL for the on-/off-delay) as its parameter.
# STAIRWAY_SWITCH and MULTI_SWITCH list "T and pre-warning". The other TH/TL functions are read when given, not required.
REQUIRED_TIMES = {**{name: ("T",) for name in ("ON_DELAY", "OFF_DELAY", "RET_ON_DELAY", "WIPING_RELAY", "STAIRWAY_SWITCH", "MULTI_SWITCH")},
                  "ONOFF_DELAY": ("TH", "TL")}
# A time as the manuals' time-base table gives it ([M] section 4.3.2, p. 151 and section 4.4.1, p. 161; [S] section 4.3.2, p. 145 and
# section 4.4.1, p. 154): the display is `__:__`, seconds as seconds:hundredths (to 99:99), minutes as minutes:seconds (to 99:59), hours as
# hours:minutes (to 99:59). So `5.00s` (or `5s`, `5:00s`, and `5.5s`, read as 5.50 s), `05:30m` is 5 min 30 s, `12:30h` is 12 h 30 min; two digits at most before the
# colon, and `m` and `h` take a colon (`5.30m` would read as 5.3 min or as 5 min 30 s). The 10 ms base is the stopwatch's TB, and `ms` is the base
# of a value taken from another block ([M] p. 162), so neither is a T written in a spec. A second field over 59 on `m` and `h` is not a time.
TIME_VALUE = re.compile(r"\d{1,2}(?:\.\d{1,2}|:\d{2})?s|\d{1,2}(?::[0-5]\d)?[mh]", re.I | re.A)
# The functions whose actual value can give T, TH or TL (`T=B3`): [M] section 4.4.1, pp. 160-161 (the 0BA6 list, and the 0BA7 additions "if
# your LOGO! is a LOGO! 0BA7") and [S] section 4.4.1, p. 154 (the same list as 0BA7). The lists in the other timers' sections are shorter for some
# timers (the on-/off-delay's has two entries, [S] p. 159); this is the on-delay's, the longest, so a function missing from it is certainly refused.
_TIME_SOURCES_0BA6 = frozenset({"AI_COMPARATOR", "AI_THRESHOLD", "AI_AMPLIFIER", "AI_MUX", "AI_RAMP", "MATH", "PI_CONTROLLER", "UPDOWN_COUNTER"})
_TIME_SOURCES_LATER = _TIME_SOURCES_0BA6 | {"AI_FILTER", "AVERAGE", "MAX_MIN", "ON_DELAY", "OFF_DELAY", "ONOFF_DELAY", "RET_ON_DELAY",
                                           "WIPING_RELAY", "EDGE_WIPING_RELAY", "ASYNC_PULSE", "STAIRWAY_SWITCH", "MULTI_SWITCH",
                                           "STOPWATCH", "THRESHOLD_TRIGGER"}
TIME_SOURCES = {"0BA6": _TIME_SOURCES_0BA6, "0BA7": _TIME_SOURCES_LATER, "0BA8": _TIME_SOURCES_LATER}

# Functions whose output may stay unread (LG008). A message text shows its text on the display, and the manual's own example for an open
# connector is its output (`X1 = B7`, [H] section 5.1.1.7, p. 272; functions.md, Constants, connectors and special flags). A shift register
# is read through its bits S1 to S8, which "are written only by the shift register function" (functions.md, same table). No other function
# in functions.md is described as having no usable output.
OUTPUT_MAY_STAY_OPEN = {"MESSAGE", "SHIFT_REGISTER"}
