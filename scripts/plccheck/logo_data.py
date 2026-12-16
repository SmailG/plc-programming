"""Tables for the LOGO! circuit spec checker: limits, hardware and the per-function memory costs.

Every number is from a Siemens document named beside it; see skills/siemens-logo/references/.
"""

from __future__ import annotations

GENERATIONS = ("0BA6", "0BA7", "0BA8")
# Sources: 0BA6 and 0BA7 Siemens LOGO! manual 04/2011 A5E03556174-01 section 3.9 (limits, memory
# tables), 0BA8 LOGO! 8 system manual 06/2023 A5E33039675-AL section 3.10. The 0BA7 byte limit is
# 8400 in the manual and 8000 in LOGO!Soft Comfort V8.4 online help 06/2023 section 5.6.2.2: the
# lower figure is used so that a spec that passes here fits under either.
# Where the help's combined 0BA7/0BA8 memory table (section 5.6.2.2, p. 447) is larger than the 0BA7 cost in the 2011
# manual, or lists REM bytes the manuals do not (analog watchdog: 3, all generations), the larger figure is used:
# the check must not pass a spec the larger figure would reject. Rows: weekly timer, astronomical clock,
# stopwatch, hours counter, threshold trigger, analog watchdog, PWM, analog filter, max/min, average value.
MAX_BLOCKS = {"0BA6": 200, "0BA7": 400, "0BA8": 400}
MAX_BYTES = {"0BA6": 3800, "0BA7": 8000, "0BA8": 8500}
MAX_REM = 250
# Connector counts per generation: manual 04/2011 sections 2.1 and 4.1, system manual 06/2023
# sections 3.2 and 3.4. The hardware (base + modules) can narrow I, AI, Q and AQ further.
LIMITS = {
    "0BA6": {"I": 24, "AI": 8, "Q": 16, "AQ": 2, "M": 27, "AM": 6, "C": 4, "NI": 0, "NAI": 0, "NQ": 0, "NAQ": 0},
    "0BA7": {"I": 24, "AI": 8, "Q": 16, "AQ": 2, "M": 27, "AM": 16, "C": 4, "NI": 64, "NAI": 32, "NQ": 64, "NAQ": 16},
    "0BA8": {"I": 24, "AI": 8, "Q": 20, "AQ": 8, "M": 64, "AM": 64, "C": 4, "NI": 64, "NAI": 32, "NQ": 64, "NAQ": 16},
}
UNCHECKED = {"S", "F"}  # shift register bits and TD function keys: recognised, not range-checked
WRITABLE = {"Q", "AQ", "M", "AM", "NQ", "NAQ"}
CONSTANTS = {"HI", "LO", "X"}

# Base modules: name -> (generations, onboard analog-capable inputs, supply class). Manual 04/2011
# section 1.2 (0BA6, 0BA7) and system manual 06/2023 section 1.2 (0BA8); all have 8 DI and 4 outputs.
_BASES = (
    ("0BA6", "12/24RC 24 24C 12/24RCO 24O 24CO", 4, "low"), ("0BA6", "24RC 24RCO", 0, "low"),
    ("0BA6", "230RC 230RCO", 0, "230"),
    ("0BA7 0BA8", "12/24RCE", 4, "low"), ("0BA7 0BA8", "230RCE", 0, "230"),
    ("0BA8", "24CE 12/24RCEO 24CEO", 4, "low"), ("0BA8", "24RCE 24RCEO", 0, "low"), ("0BA8", "230RCEO", 0, "230"),
)
BASES = {name: (tuple(gens.split()), ai, cls) for gens, names, ai, cls in _BASES for name in names.split()}
# Expansion modules: name -> (digital inputs, digital outputs, analog inputs, analog outputs, class).
# Compatibility between a base and a module: manual 04/2011 section 2.1.3 (230 V modules only on 230 V bases).
_MODULES = (
    ("DM812/24R DM824 DM824R", 4, 4, 0, 0, "low"), ("DM8230R", 4, 4, 0, 0, "230"),
    ("DM1624 DM1624R", 8, 8, 0, 0, "low"), ("DM16230R", 8, 8, 0, 0, "230"),
    ("AM2 AM2PT100 AM2RTD", 0, 0, 2, 0, "any"), ("AM2AQ", 0, 0, 0, 2, "any"),
)
MODULES = {name: row[1:] for row in _MODULES for name in row[0].split()}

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
WEEKLY_TIMER          20/0  24/0  24/0
YEARLY_TIMER          12/0  12/0  12/0
ASTRO_CLOCK            -    40/0  40/0
STOPWATCH              -    28/19 28/19
UPDOWN_COUNTER        28/5  32/5  32/5
HOURS_COUNTER         28/9  36/13 36/13
THRESHOLD_TRIGGER     16/0  20/0  20/0
AI_THRESHOLD          16/0  20/0  20/0
AI_DIFFERENCE         16/0  20/0  20/0
AI_COMPARATOR         24/0  24/0  24/0
AI_WATCHDOG           20/3  24/3  24/3
AI_AMPLIFIER          12/0  12/0  12/0
PWM                   24/0  32/0  32/0
MATH                  20/0  24/0  24/0
MATH_ERROR            12/1  16/1  16/1
AI_MUX                20/0  20/0  20/0
AI_RAMP               36/0  40/0  40/0
PI_CONTROLLER         40/2  44/2  44/2
AI_FILTER              -    20/0  20/0
MAX_MIN                -    20/7  20/7
AVERAGE                -    32/20 32/20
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
# count whether or not `ret=on` is written.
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
