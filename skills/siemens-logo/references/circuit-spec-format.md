# Circuit spec format (`.logospec`)

LOGO!Soft Comfort stores programs in `.lsc` (FBD), `.lld` (LAD), `.lma` (UDF), `.lgo` and project files; none of these is documented for third-party writing in the sources used for this plugin, and Soft Comfort V8.3 and later
encrypts the diagrams it saves ([generations-and-hardware.md](generations-and-hardware.md), File types). This skill therefore writes a plain-text **circuit spec** instead: the block list a person enters by
hand in Soft Comfort in the FBD editor, simulates there, and then downloads. It is not importable.
Never present it, or any other file, as an `.lsc`.

`scripts/plc_validate.py` recognises the `.logospec` suffix only. A name such as `lift.logo.txt` has the
suffix `.txt` and is not checked. Templates: [../assets/circuit-spec-template.logospec](../assets/circuit-spec-template.logospec)
and the worked example [../assets/two-speed-motor.logospec](../assets/two-speed-motor.logospec).

## Lines

One statement per line. `#` starts a comment that runs to the end of the line. Blank lines are ignored.

| Line | Meaning |
|---|---|
| `LOGO 0BA6` | Generation: `0BA6`, `0BA7` or `0BA8`. Required, once. LOGO! 9 is not accepted (no source in hand). |
| `BASE 230RC` | Base module as printed on it (`12/24RC`, `24`, `24C`, `24RC`, `230RC`, `12/24RCE`, `230RCE`, `24CE`, `24RCE`, with `o` or `Eo` for the version without display). A leading `LOGO!` is ignored. Required, once. |
| `MODULE DM8 230R` | An expansion module, one line each: `DM8 12/24R`, `DM8 24`, `DM8 24R`, `DM8 230R`, `DM16 24`, `DM16 24R`, `DM16 230R`, `AM2`, `AM2 PT100`, `AM2 RTD`, `AM2 AQ`. |
| `IO I1 NAME` | Optional. Names a terminal and checks that it exists on this hardware. Put the meaning in the comment. |
| `B7 ON_DELAY B3 X ; T=5.00s ; ret=off` | A function block. Number, function, inputs in the function's own order, then `;`-separated fields. |
| `Q1 = B7` | Drives an output, analog output or flag (`Q`, `AQ`, `M`, `AM`, `NQ`, `NAQ`) from one source. |

Function names are in [functions.md](functions.md) (`AND`, `ON_DELAY`, `LATCHING_RELAY`, ...). Block
numbers are the numbers Soft Comfort shows above each block; they need not be consecutive.

## Connections

A connection is `I1`, `AI2`, `Q3`, `AQ1`, `M8`, `AM1`, `B7` (another block's output), `C1`..`C4` (cursor keys),
`NI`/`NAI`/`NQ`/`NAQ` (network, 0BA7 and later), `S` (shift register bit) and `F` (TD function key), the constants
`Hi` and `Lo`, and `X` for an input left open. A leading `!` inverts that one input. `S` and `F` are
accepted but not range-checked.

- Order in the file does not matter, and a block may name a block defined later. **A block output may not feed an upstream input in the same path** (no recursion):
  [M] §3.5 Rule 2, p. 79; [S] §3.4, p. 71; [H] §3.2.1.5, p. 194. For feedback, route the signal through a flag (`M1 = B3`, then read `M1`) or an output, as the worked example does.
  The validator does **not** detect a recursion; check it in Soft Comfort.
- A block output is used by writing its `B` number as an input elsewhere or as the source of an output line.
- Fields after the inputs are free `key=value` words, except `ret=on` or `ret=off` (retentive, default `off`),
  which the memory check reads. Write times and thresholds as `T=5.00s`, `On=10`, and so on.

## Checks (`LG` rules)

| Rule | Severity | Catches |
|---|---|---|
| LG001 | error | More blocks, program bytes or retentive (REM) bytes than the generation allows, summed from the per-function costs in [functions.md](functions.md). One finding per resource, at the block that crosses it. A `UDF` block (size depends on its contents) is a warning and is left out of the sums. |
| LG002 | error | An output or flag written by more than one `=` line. |
| LG003 | error | A block that is not defined; a terminal or flag beyond what the generation or the configured base and modules provide; a module that cannot sit on that base (230 V and low-voltage digital modules are not interchangeable); a base that is not a device of that generation. |
| LG004 | error | A function the generation does not have (for example `UDF` on 0BA6) or a name not in the table. |
| LG005 | error | Syntax: missing or repeated header, unknown base or module, generation not covered, unreadable line, bad `ret`, block number defined twice, writing to an input. |

Limits it uses: blocks 200 (0BA6) and 400 (0BA7, 0BA8); program bytes 3800, 8000 and 8500; REM 250. The 0BA7
byte limit is 8400 in the 04/2011 manual and 8000 in the 06/2023 Soft Comfort help ([generations-and-hardware.md](generations-and-hardware.md)); the lower figure is used
so a passing spec fits under either. Always-retentive functions (`HOURS_COUNTER`, `PI_CONTROLLER`) count their REM bytes
without `ret=on`. The REM sum can still read **low**: the manual's own sample counts the stairway switch's REM bytes (total 6) although only one block of the sample is marked retentive, so
Rem cost is not always tied to the retentive setting in the way this rule assumes ([M] §3.9, p. 134; unverified). Check Determine LOGO!.

What it cannot see: input counts of a function, parameter ranges, whether the logic is right, behaviour at power
loss, wiring, or the cost of functions whose table row is missing. **LOGO!Soft Comfort's Tools, Determine LOGO!
(function key F2) stays the authority on memory** ([H] §2.2, p. 35, and §5.6.2.2, pp. 451-452); a clean result here is "structurally plausible", not
"it will download".
