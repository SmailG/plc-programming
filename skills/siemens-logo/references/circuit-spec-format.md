# Circuit spec format (`.logospec`)

LOGO!Soft Comfort stores programs in `.lsc` (FBD), `.lld` (LAD), `.lma` (UDF), `.lgo` and project files; none of these is documented for third-party writing in the sources used for this plugin, and Soft Comfort V8.3 and later
encrypts the diagrams it saves ([generations-and-hardware.md](generations-and-hardware.md), File types). This skill therefore writes a plain-text **circuit spec** instead: the block list a person enters by
hand in Soft Comfort in the FBD editor, simulates there, and then downloads. It is not importable.
Never present it, or any other file, as an `.lsc`.

`scripts/plc_validate.py` recognises the `.logospec` suffix only. A name such as `lift.logo.txt` has the
suffix `.txt` and is not checked. Templates: [../assets/circuit-spec-template.logospec](../assets/circuit-spec-template.logospec)
and the worked example [../assets/two-speed-motor.logospec](../assets/two-speed-motor.logospec).

## Lines

One statement per line. `#` starts a comment that runs to the end of the line. Blank lines, indentation, trailing blanks and tabs between words are ignored, and keywords, functions and names are case-insensitive. Lines end at LF, CRLF or CR.

| Line | Meaning |
|---|---|
| `LOGO 0BA6` | Generation: `0BA6`, `0BA7` or `0BA8`. Required, once. LOGO! 9 is not accepted (no source in hand). |
| `BASE 230RC` | Base module as printed on it (`12/24RC`, `24`, `24C`, `24RC`, `230RC`, `12/24RCE`, `230RCE`, `24CE`, `24RCE`, with `o` or `Eo` for the version without display). A leading `LOGO!` is ignored. Required, once. |
| `MODULE DM8 230R` | An expansion module, one line each: `DM8 12/24R`, `DM8 24`, `DM8 24R`, `DM8 230R`, `DM16 24`, `DM16 24R`, `DM16 230R`, `AM2`, `AM2 PT100`, `AM2 RTD`, `AM2 AQ`. `AM2 PT100` is 0BA6 and 0BA7 only: the LOGO! 8 module lists do not have it ([S] §1.2, p. 25). The module's own order-number suffix is not part of the spec: a replacement bought today may be a LOGO! 8-only module, see [generations-and-hardware.md](generations-and-hardware.md). |
| `IO I1 PB start` | Optional. Names a terminal and checks that it exists on this hardware. The name is all the text after the terminal (blanks collapsed, any case), so `IO I1 PB start` and `IO I2 PB stop` are two names. A terminal given twice is LG005 (error); the same whole name on two terminals is an LG005 **warning**. Naming a terminal is not reading it: `IO X1 SPARE` is fine, and `IO M5 name` does not count as a read of `M5`. A line for no terminal (`IO !I1 x`, `IO Hi x`, `IO X x`) is LG005. Put longer notes in the comment. |
| `B7 ON_DELAY B3 ; T=5.00s ; ret=off` | A function block. Number, function, inputs in the function's own order (the on-delay has one, `Trg`), then `;`-separated fields; a `;` may follow the function name directly (`B1 AND;ret=on`). |
| `Q1 = B7` | Drives an output, analog output, flag or open connector (`Q1`, `AQ1`, `M1`, `AM1`, `NQ1`, `NAQ1`, `X1`) from one source: a block, an input (`Q1 = I1`) or a constant (`Q1 = Hi`). Not inverted: `Q1 = !B7` is LG005. The manual describes inverting function inputs ([M] §4.2, p. 142; §4.4, p. 156); this spec does not allow `Q1 = !B7`, so put a `NOT` block between. |

Function names are in [functions.md](functions.md) (`AND`, `ON_DELAY`, `LATCHING_RELAY`, ...). Block
numbers are the numbers Soft Comfort shows above each block; they need not be consecutive.

## Connections

A connection is `I1` to `I24`, `AI1` to `AI8`, `Q1` and up, `AQ1` and up, `M1` to `M27` (`M64` on 0BA8), `AM1` and up, `B7` (another block's output),
`C1` to `C4` (cursor keys), `F1` to `F4` (TD function keys), `NI1` to `NI64`, `NAI1` to `NAI32`, `NQ1` to `NQ64`, `NAQ1` to `NAQ16` (network, 0BA7 and later),
`S1` to `S8` (shift register bit; `S1.1` to `S4.8` on 0BA7 and 0BA8, the only numbers with a dot), the constants `Hi` and `Lo`, and a bare `X` for an input left open.
A leading `!` inverts that one input. Counts per generation are in [generations-and-hardware.md](generations-and-hardware.md).
Digits are at most four ASCII digits; a longer or non-ASCII number is LG005. `X1` to `X16` (0BA6) or `X1` to `X64` (0BA7, 0BA8) are the **open connectors**: they take the output of an otherwise unused block
(`X1 = B7`, for example a message text, [H] §5.1.1.7, p. 272). They are written, never read, so `X1` as a block input is LG003; leave an input open with a bare `X`.

- Order in the file does not matter, and a block may name a block defined later. **A block output may not feed an upstream input in the same path** (no recursion):
  [M] §3.5 Rule 2, p. 79; [S] §3.4, p. 71; [H] §3.2.1.5, p. 194. For feedback, route the signal through a flag (`M1 = B3`, then read `M1`) or an output, as the worked example does.
  The validator reports blocks that feed each other or themselves as LG006 (a path that goes through a flag or an output is open, as [M] §3.5 allows).
- A flag is read through its previous-cycle value ([M] §4.1, p. 140), so every flag a block reads needs a writing `=` line, or it reads constant 0 (LG003 otherwise). Only `M8` is driven by the
  device: it is high in the first cycle and then low ([M] §4.1, p. 139; [H] p. 273), so reading it needs no line. A line that **writes** `M8` is an LG002 warning, not an error: after the first cycle it is "usable like any flag" ([functions.md](functions.md), special flags), but the line competes with the device in the first cycle. `M25` to `M27` (`M28` to `M31` on 0BA8) are backlight and message
  character-set flags that the **program** writes ([M] §4.1, pp. 139-140; [H] p. 273: use the outputs of function blocks "to activate the backlight flags"); with no line writing one,
  a read of it is constant 0 and the validator reports it like any other flag.
- **On 0BA7 and 0BA8 an unwritten `M` or `AM` is a warning, not an error**: the 0BA8 Modbus address space lists M and AM as R/W ([H] §2.8.1.20, p. 65, [communication.md](communication.md)), so an HMI, a Modbus
  or an S7 partner may write the flag from outside. For 0BA7 and for S7 the help only names the digital and analog flags among the data a base module shares with S7/Modbus by VM address ([H] §2.8.5.44, pp. 169-171); that a partner can **write** a flag there is **unverified**. The message says "unless an HMI/Modbus/S7 partner writes it".
  On 0BA6 (no Ethernet) it stays an error, and an unwritten `NQ` or `NAQ` is an error on every generation: only the program writes a network output.
- A block output is used by writing its `B` number as an input elsewhere, as the source of an output line (`X1 = B7` for an output that is meant to stay open) or as a parameter value (`T=B3`). A block that none of these reads is an LG008 warning, except `MESSAGE` (a message text is the example for an open connector, [functions.md](functions.md), special flags) and `SHIFT_REGISTER` (read through its bits `S1` to `S8`, "written only by the shift register function", same table). The source of an `=` line the checker rejects still counts as read. An `IO` line is not a read.
- Fields after the inputs are `key=value` words (`ret = on`, `ret=ON`, `T =5s` are read too; a bare `ret` is LG005). `ret=on` or `ret=off` (retentive, default `off`) is the one the memory check reads.
  The other keys are the parameters [functions.md](functions.md) lists per function, in any case: `T` (on-delay, off-delay, retentive on-delay, wiping relay), `TH` and `TL` (on-/off-delay, edge wiping relay, asynchronous pulse generator, random generator),
  `On`, `Off` and `start` (up/down counter), `On`, `Off` and `G_T` (threshold trigger), `gain`, `offset`, `On`, `Off`, `difference`, `band` and `period` on the analog functions that list them. The gates, `NOT` and the latching relay take no parameter but `ret`.
  A function whose cell says "see section" or does not name its keys takes any key of that list. The list is open: **a key outside it is only a warning** (LG007), because the references do not spell out every parameter name.
  A parameter given twice on one block (`ret=on ; ret=off`) is an LG007 error, as is a missing or unreadable time: `ON_DELAY`, `OFF_DELAY`, `RET_ON_DELAY`, `WIPING_RELAY`, `STAIRWAY_SWITCH` and `MULTI_SWITCH` need `T`,
  and `ONOFF_DELAY` needs `TH` and `TL`. A time is a number and a unit, `T=5.00s`, `T=0.50s`, `T=5s` (`s`, `m` or `h`; `ms` and `05:30m` are read too, the unit set is **unverified**: only the seconds range is in [functions.md](functions.md)),
  or another block's value, `T=B3` ([functions.md](functions.md): T "may follow the actual value of another block"). `TH` and `TL` of the other timers are read when given, not required.

## Checks (`LG` rules)

| Rule | Severity | Catches |
|---|---|---|
| LG001 | error | More blocks, program bytes, retentive (REM) bytes or shift registers (one on 0BA6, four on 0BA7 and 0BA8, [H] §5.3.6.9, p. 412) than the generation allows, summed from the per-function costs in [functions.md](functions.md). One finding per resource, at the block that crosses it. A `UDF` block (size depends on its contents) is a warning and is left out of the sums. |
| LG002 | error, or warning | An output or flag written by more than one `=` line (`Q1` and `Q01` are the same output). A **warning** for any `=` line that writes `M8`, the start-up flag the device sets itself. |
| LG003 | error, or warning | A block that is not defined; a terminal or flag beyond what the generation or the configured base and modules provide; a flag (`M`, `AM`, `NQ`, `NAQ`) that is read and written by no `=` line (a **warning** for `M` and `AM` on 0BA7 and 0BA8, see above); a module that cannot sit on that base (230 V and low-voltage digital modules are not interchangeable) or is not in that generation's module list; modules that together give more digital inputs, digital outputs, analog inputs or analog outputs than the generation addresses (24, 16 or 20, 8, 2 or 8; one finding per kind, at the module that crosses it. Digital outputs are a **warning**: every module has as many outputs as inputs, so I21 to I24 cannot be reached without passing Q16, and the generation table lists the maxima one by one without saying that both together are invalid. The base's own analog inputs are optional ("configure two or four", [generations-and-hardware.md](generations-and-hardware.md)) and not counted against the analog maximum, so only the modules' analog inputs are held to 8); a base that is not a device of that generation; an open connector used as an input. |
| LG004 | error, or warning | A function the generation does not have (for example `UDF` on 0BA6) or a name not in the table. A **warning** for `FLOAT_TO_INT` and `INT_TO_FLOAT` on 0BA8: they exist from LOGO! 8.FS4 only ([H] §5.6.1, p. 445), and the order number does not always show the FS number. |
| LG005 | error | Syntax: missing or repeated header, unknown base or module, generation not covered, unreadable line or connection, bad `ret`, block number defined twice, writing to an input or a block, an inverted source on an output line, a duplicate `IO` terminal, an `IO` line for an inverted input or a constant. A duplicate `IO` **name** is a warning. |
| LG006 | error | Blocks that feed each other or themselves through block outputs only (recursion, one finding per loop at its lowest block number). |
| LG007 | error, or warning | Block parameters (the `;` fields), see above. A key the function does not take or a word that is no `key=value`: **warning**. A key given twice on one block, a `T`, `TH` or `TL` that is not a time or `B<n>`, and a missing `T` (`TH` and `TL` on `ONOFF_DELAY`) where the function cannot do without it: error. Separate from LG005 because it depends on the function and has a warning side. |
| LG008 | warning | A block whose output nothing reads: no block input, no `=` source, no `key=B<n>` parameter. `X1 = B7` is the way to say it is meant to stay open; `MESSAGE` and `SHIFT_REGISTER` are exempt. A block removed from a design's consumers (for example the four hold-off timers of the worked example) shows up here. |
| LG009 | error | More inputs on a block line than the function has input terminals on that generation: a fifth input on an `AND`, a second on a `NOT`, any input on a weekly timer (the shift register has a fourth, `R`, on 0BA8 only). The inputs are positional, so a surplus one has no terminal to land on. A bare `X` past the last terminal is open and not counted. **Fewer** inputs than terminals are fine, because the manuals give an unused input a default: "Unused logical inputs of special functions default to logical "0"" ([M] §4.3.1, p. 150; [S] §4.3.1, p. 144); an unused AND or NAND input reads 1, an unused OR, NOR or XOR input 0 ([M] §4.2, pp. 143-149). One finding per block. The terminals of each function are the part of the "Inputs; parameters" cell of [functions.md](functions.md) before the first `;`. Separate from LG007, which reads the fields after the `;`. |

The CLI (not the hook, not `--json`) also prints one line per `.logospec` after its findings, also when there are none: `LOGO! 0BA6 totals: blocks 16/200, program memory 176/3800 bytes, REM 0/250 bytes (estimate; compare Tools -> Determine LOGO!)`, the sums LG001 holds to the limits (a `UDF` block is named as left out), to compare with Determine LOGO!.

Limits it uses: blocks 200 (0BA6) and 400 (0BA7, 0BA8); program bytes 3800, 8400 and 8500; REM 250. The 0BA7
byte limit is 8400 in the 04/2011 manual (preface p. 5, §3.9 pp. 130 and 134) and in the Soft Comfort help section 1.5 (p. 23), but 8000 in the same help's section 5.6.2.2 (p. 451): the help itself gives both
([generations-and-hardware.md](generations-and-hardware.md)). The manual of the device wins, so 8400 is used and a spec of 8001 to 8400 bytes on a 0BA7 is **not** reported; Determine LOGO! decides. Always-retentive functions (`HOURS_COUNTER`, `PI_CONTROLLER`) count their REM bytes
without `ret=on`. The REM sum can still read **low**: the manual's own sample counts the stairway switch's REM bytes (total 6) although only one block of the sample is marked retentive, so
Rem cost is not always tied to the retentive setting in the way this rule assumes ([M] §3.9, p. 134; unverified). Check Determine LOGO!.

What it cannot see: **which terminal an input lands on** (the count is checked, the order is not: the set and reset of a latching relay, or `S` and `R` in either order, read the same as the right order, because both are connections that exist), parameter ranges (a `T` of `999s` is a well-formed time), parameter names the references do not give (a warning at most), whether the logic is right, behaviour at power
loss, wiring, or the cost of functions whose table row is missing. **LOGO!Soft Comfort's Tools, Determine LOGO!
(function key F2) stays the authority on memory** ([H] §2.2, p. 35, and §5.6.2.2, pp. 451-452); a clean result here is "structurally plausible", not
"it will download".
