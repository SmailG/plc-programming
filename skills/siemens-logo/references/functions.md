# Functions

Sources: **[M]** LOGO! manual 04/2011, A5E03556174-01 (0BA6 and 0BA7); **[S]** LOGO! 8 System Manual 06/2023, A5E33039675-AL (0BA8);
**[H]** LOGO!Soft Comfort V8.4 Online Help 06/2023. Section numbers and printed pages are in the last column; the
[S] sections number the same functions 4.2 and 4.4 as [M] (for 0BA8, read the matching section of [S] ch. 4).

The names in the first column are what a `.logospec` block line uses. Program and REM bytes per generation are the
"Memory requirements" tables: [M] §3.9, pp. 131-133 (0BA6, 0BA7) and [S] §3.10, pp. 128-130 (0BA8). "none" means the
function does not exist on that generation: [H] §5.6.1, pp. 444-445 gives the same availability, except that it marks the float/integer converters as LOGO! 8.FS4 and later only,
and the validator rule LG004 uses this table.
REM bytes are used only when the function is made retentive ([M] §3.9, p. 132: "Bytes in the Rem memory area if retentivity is enabled").
The validator counts them for a block with `ret=on`, and always for the functions marked **always** that have a REM cost (hours counter, PI controller).

## Contents

- How to read the table
- Constants, connectors and special flags

## How to read the table

| Column | Meaning |
|---|---|
| Inputs; parameters | **Before the first `;`: the terminals in the order a block line lists them** (`X` for one left open; `none` = the function has no input terminal; gates number theirs, as the logic tables do); after it, the parameters, which are never connections. A block line may give fewer inputs than the function has terminals, never more (LG009, see "Input counts" below). `Par`, `No` (cam) and `P` (priority) are not connected ([M] §4.3.1, p. 151; [S] §4.3.1, p. 144). Terminals are from the "Wiring" tables of [M] §4.4 and [S] §4.4 (the page is in the Source column), the gates' from their logic tables ([M] §4.2, pp. 143-149 and [S] §4.2, pp. 138-143: four input columns for AND, NAND, OR and NOR, "1 2 Q" for XOR, "1 Q" for NOT; [H] §5.2.1, p. 336 for the AND). The edge variants have no logic table: their four are from the note that four inputs are available for logic operations, which points at the list of all basic functions ([M] p. 77, referring to p. 142; [S] p. 68, referring to p. 136). |
| Retentive | `option`: a retentive setting exists ([H] §5.6.1 marks these "r"); `always`: weekly timer, yearly timer, hours counter, PI controller ([M] §4.3.4, p. 153; [S] §4.3.4, p. 146); `no`. Default is not retentive ([M] §4.3.4). |
| Bytes | program bytes, then " / REM bytes" if any. |

| Name in spec | Soft Comfort name | Inputs; parameters | Retentive | 0BA6 bytes | 0BA7 bytes | 0BA8 bytes | Source |
|---|---|---|---|---|---|---|---|
| `AND` | AND | 1, 2, 3, 4; an open input counts as 1 | no | 12 | 12 | 12 | M 4.2.1, p. 143 |
| `AND_EDGE` | AND with edge evaluation | 1, 2, 3, 4; 1 only if all inputs are 1 and one was 0 in the previous cycle | no | 12 | 12 | 12 | M 4.2.2, p. 144 |
| `NAND` | NAND | 1, 2, 3, 4; open = 1 | no | 12 | 12 | 12 | M 4.2.3, p. 145 |
| `NAND_EDGE` | NAND with edge evaluation | 1, 2, 3, 4; 1 only if one input is 0 and all were 1 in the previous cycle | no | 12 | 12 | 12 | M 4.2.4, p. 146 |
| `OR` | OR | 1, 2, 3, 4; open = 0 | no | 12 | 12 | 12 | M 4.2.5, p. 147 |
| `NOR` | NOR | 1, 2, 3, 4; open = 0 | no | 12 | 12 | 12 | M 4.2.6, p. 148 |
| `XOR` | XOR | 1, 2; no parameters | no | 8 | 8 | 8 | M 4.2.7, p. 149 |
| `NOT` | NOT | 1; no parameters | no | 4 | 8 | 8 | M 4.2.8, p. 149 |
| `ON_DELAY` | On-delay | Trg; T | option | 8 / 3 | 12 / 3 | 12 / 3 | M 4.4.1, p. 160 |
| `OFF_DELAY` | Off-delay | Trg, R; T. Q rises with Trg, falls T after Trg falls | option | 12 / 3 | 16 / 3 | 16 / 3 | M 4.4.2, p. 164 |
| `ONOFF_DELAY` | On-/Off-delay | Trg; TH, TL | option | 12 / 3 | 16 / 3 | 16 / 3 | M 4.4.3, p. 166 |
| `RET_ON_DELAY` | Retentive on-delay | Trg, R; T | option | 12 / 3 | 16 / 3 | 16 / 3 | M 4.4.4, p. 168 |
| `WIPING_RELAY` | Wiping relay (pulse output) | Trg; T | option | 8 / 3 | 12 / 3 | 12 / 3 | M 4.4.5, p. 170 |
| `EDGE_WIPING_RELAY` | Edge-triggered wiping relay | Trg, R; TL, TH and the number of pulses N (1 to 9) | option | 16 / 4 | 20 / 4 | 20 / 4 | M 4.4.6, p. 172 |
| `ASYNC_PULSE` | Asynchronous pulse generator | En, Inv; TH, TL | option | 12 / 3 | 16 / 3 | 16 / 3 | M 4.4.7, p. 175 |
| `RANDOM_GENERATOR` | Random generator | En; TH, TL | no | 12 | 16 | 16 | M 4.4.8, p. 177 |
| `STAIRWAY_SWITCH` | Stairway lighting switch | Trg; T and pre-warning | option | 12 / 3 | 16 / 3 | 16 / 3 | M 4.4.9, p. 179 |
| `MULTI_SWITCH` | Multiple function switch | Trg, R; T, TL (press this long for permanent light) and pre-warning | option | 16 / 3 | 20 / 3 | 20 / 3 | M 4.4.10, p. 182 |
| `WEEKLY_TIMER` | Weekly timer | none; cams | always | 20 | 22 | 24 | M 4.4.11, p. 185 |
| `YEARLY_TIMER` | Yearly timer | none; cam | always | 12 | 12 | 12 | M 4.4.12, p. 190 |
| `ASTRO_CLOCK` | Astronomical clock | none; longitude, latitude, time zone | no | none | 20 | 40 | M 4.4.13, p. 195 |
| `STOPWATCH` | Stopwatch | En, Lap, R; timebase TB (10 ms, s, m or h) | option | none | 28 / 17 | 28 / 19 | M 4.4.14, p. 198 |
| `UPDOWN_COUNTER` | Up/down counter | R, Cnt, Dir; On, Off thresholds, StartVal (start value) | option | 28 / 5 | 32 / 5 | 32 / 5 | M 4.4.15, p. 201 |
| `HOURS_COUNTER` | Hours counter | R, En, Ral; MI (maintenance interval), OT (operating time offset), Q to 0 setting | always | 28 / 9 | 36 / 9 | 36 / 13 | M 4.4.16, p. 205 |
| `THRESHOLD_TRIGGER` | Threshold trigger | Fre; On, Off, G_T | no | 16 | 16 | 20 | M 4.4.17, p. 210 |
| `AI_THRESHOLD` | Analog threshold trigger | Ax; gain, offset, On, Off | no | 16 | 20 | 20 | M 4.4.18, p. 213 |
| `AI_DIFFERENCE` | Analog differential trigger | Ax; gain, offset, On, Δ (difference value; no key) | no | 16 | 20 | 20 | M 4.4.19, p. 216 |
| `AI_COMPARATOR` | Analog comparator | Ax, Ay; gain, offset, On, Off | no | 24 | 24 | 24 | M 4.4.20, p. 218 |
| `AI_WATCHDOG` | Analog watchdog | En, Ax; gain, offset, Δ1, Δ2 (difference values; no key) | option | 20 / 3 | 24 / 3 | 24 / 3 | M 4.4.21, p. 223 |
| `AI_AMPLIFIER` | Analog amplifier | Ax; gain, offset (analog output) | no | 12 | 12 | 12 | M 4.4.22, p. 226 |
| `LATCHING_RELAY` | Latching relay | S, R; no parameters (reset wins) | option | 8 / 1 | 12 / 1 | 12 / 1 | M 4.4.23, p. 228 |
| `PULSE_RELAY` | Pulse relay | Trg, S, R; priority RS or SR | option | 12 / 1 | 12 / 1 | 12 / 1 | M 4.4.24, p. 229 |
| `MESSAGE` | Message texts | En; text, priority P, acknowledgement and display settings (the 04/2011 manual and the Soft Comfort help list the priority P as a second input, the 06/2023 system manual does not: a second connection is an LG009 warning, a third an error) | no | 8 | 12 | 12 | M 4.4.25, p. 231 |
| `SOFTKEY` | Softkey | En; switch settings | option | 8 / 2 | 12 / 2 | 12 / 2 | M 4.4.26, p. 243 |
| `SHIFT_REGISTER` | Shift register | In, Trg, Dir, R (0BA8 only); shift register byte index and bit | option | 12 / 1 | 16 / 1 | 16 / 1 | M 4.4.27, p. 245 |
| `AI_MUX` | Analog multiplexer | En, S1, S2; V1 to V4, decimals p | no | 20 | 20 | 20 | M 4.4.28, p. 248 |
| `AI_RAMP` | Analog ramp | En, Sel, St; Level 1, Level 2, MaxL, StSp, Rate | no | 36 | 40 | 40 | M 4.4.29, p. 251 |
| `PI_CONTROLLER` | PI controller | A/M, R, PV; SP, KC, TI, Dir, Mq, Min, Max, A, B, p | always | 40 / 2 | 44 / 2 | 44 / 2 | M 4.4.30, p. 256 |
| `PWM` | Pulse width modulator (PWM) | En, Ax; gain, offset, T (periodic time) | no | 24 | 30 | 32 | M 4.4.31, p. 261 |
| `MATH` | Mathematic instruction | En; operands, operators | no | 20 | 24 | 24 | M 4.4.32, p. 265 |
| `MATH_ERROR` | Mathematic instruction error detection | En, R; MathBN, error | no | 12 / 1 | 16 / 1 | 16 / 1 | M 4.4.33, p. 268 |
| `AI_FILTER` | Analog filter | Ax; sample count | no | none | 16 | 20 | M 4.4.34, p. 271 |
| `MAX_MIN` | Max/Min | En, S1, Ax; Mode, ERst | option | none | 20 / 6 | 20 / 7 | M 4.4.35, p. 273 |
| `AVERAGE` | Average value | En, R, Ax; St (sampling time), Sn (samples) | option | none | 32 / 16 | 32 / 20 | M 4.4.36, p. 276 |
| `FLOAT_TO_INT` | Float/Integer converter | none; Typ, VM, Res | no | none | none | 20 | S 4.4.37; **8.FS4 and later only**, H §5.3.6.12, p. 417 |
| `INT_TO_FLOAT` | Integer/Float converter | Ax; Typ, VM, Res | no | none | none | 24 | S 4.4.38; **8.FS4 and later only**, H §5.3.6.13, p. 420 |
| `UDF` | User-defined function | depends on the UDF | no | none | ? | ? | M ch. 5; S ch. 7 |

Notes on the table, each from the source named:

- Unused inputs: basic AND, NAND read an open input as 1; OR, NOR, XOR as 0 ([M] §4.2, pp. 143-149). An open special-function input is low ([M] §4.3.1, pp. 150-151). Because of these defaults a block line may give fewer inputs than the function has terminals ([M] §4.3.1, p. 150 and [S] §4.3.1, p. 144: "Unused logical inputs of special functions default to logical "0""); it may not give more (LG009).
- **Input counts that differ by source or generation.** Message texts: [M] §4.4.25 (p. 233) and [H] §5.3.6.3 (p. 386) and §5.3.6.4 (p. 393) list `En` and `P` in the connection table, while [S] §4.4.25 (p. 217) lists only `En` and puts the priority among the parameters; both manuals call `P` "an open input" where you define priorities and acknowledgement ([M] §4.3.1, p. 151; [S] §4.3.1, p. 144). The spec follows the manuals' own statement: `P` is configured, not connected, so a message text has one input. Shift register: `In`, `Trg`, `Dir` in [M] §4.4.27 (p. 245) and [H] §5.3.6.9 ("0BA7 to 0BA8", p. 412); `R` (reset) is added in [S] §4.4.27 (p. 226) and [H] §5.3.6.8 ("LOGO! 8.FS4 and later versions only", p. 410), so a 0BA8 block takes four inputs; the order number may not show the FS number, and the checker cannot tell a pre-8.FS4 device. Hours counter: `R`, `En`, `Ral` in both manuals ([M] §4.4.16, p. 205; [S] p. 191).
- Individual inputs of basic functions ([M] §4.2, p. 142) and of special functions ([M] §4.4, p. 156) can be inverted; in a spec write `!` before the connection.
- Latching relay: reset input R wins over S ([M] §4.4.23, p. 228). Pulse relay: parameter chooses R-priority or S-priority ([M] §4.4.24, p. 229).
- Off-delay: Q rises at once with Trg and falls T after Trg falls; R resets it ([M] §4.4.2, p. 164). Time ranges and accuracy per timebase are in [M] §4.4.1, p. 161 (seconds: 10 ms resolution, 99.99 max).
- Time parameter T may follow the actual value of another block (analog, counter, or on 0BA7 another timer) ([M] §4.4.1, pp. 161-162).
- Shift register: on 0BA6 only one per circuit program, on 0BA7 and 0BA8 up to four of eight bits each ([H] §5.3.6.9, p. 412; §5.3.6.10, p. 414).
- PWM, mathematic instruction and its error detection first appear in 0BA6 ([H] §5.6.1, p. 445).
- **Symmetrical pulse generator: not on 0BA6.** The 0BA6/0BA7 manual's special functions list only the asynchronous pulse generator ([M] §4.4, pp. 156-159) and [H] §5.3.1.7 (p. 307) says the symmetrical one is for 0BA3 devices
  only, with newer series using the asynchronous one. The function matrix ([H] §5.6.1, p. 444) still shows a symmetrical pulse generator in every series column; that row contradicts the other two statements and is not used. The validator does not know it (LG004); use `ASYNC_PULSE`.
- **Where the sources disagree on memory cost, the manual of the device wins.** [H] §5.6.2.1, "0BA7 and 0BA8" (pp. 447-448) gives one table for 0BA7 and 0BA8 together (it also lists the 0BA8-only float/integer converters); its figures equal the 0BA8 column and exceed the 0BA7 figures
  of [M] §3.9 (pp. 132-133) for ten functions: weekly timer 24 against 22, astronomical clock 40 against 20, stopwatch 19 REM against 17, hours counter 13 REM against 9, threshold trigger 20 against 16, analog watchdog 3 REM against none, PWM 32 against 30,
  analog filter 20 against 16, Max/Min 7 REM against 6, average value 20 REM against 16. The 0BA7 column carries the manual's figures, as the 0BA7 byte limit does (8400, [generations-and-hardware.md](generations-and-hardware.md)); the validator therefore reports a 0BA7 spec up to
  those differences later than the help's table would. **One exception, the analog watchdog's 3 REM bytes**: [H] §5.6.2.1 lists them on 0BA6, 0BA7 and 0BA8 (pp. 447-449), while [M] §3.9 and [S] §3.10 list none although the function itself offers
  retentivity ([M] §4.4.21, p. 223: "Retentivity: R = The status is retentive"). Which is right for a given device is **unverified**: Determine LOGO! decides.
- **Math error detection** has a REM cost (1 byte) in the memory tables of [M] §3.9 and [S] §3.10, but no retentivity parameter in its function description ([M] §4.4.33, p. 268; [S] §4.4.33). The sources disagree; a spec
  that writes `ret=on` on it is counted at 1 REM byte, and Determine LOGO! decides.
- UDF blocks: size depends on the blocks inside the UDF ([M] §3.9, p. 133; [S] §3.10, p. 130). The checker leaves them out of the byte sums and warns.

## Constants, connectors and special flags

| Item | Fact | Source |
|---|---|---|
| `Hi`, `Lo`, `X` | constant 1, constant 0, an input left open | [M] §4.1, p. 140 |
| M8 | 0BA6, 0BA7: startup flag, set in the first cycle of the circuit program and then reset; usable like any flag afterwards. 0BA8 calls it the initialization flag | [M] §4.1, p. 139; [H] p. 273; [S] §1.2, p. 18 |
| M25, M26 | backlight of the onboard display and of the TD; white on 0BA8 | [M] §4.1, p. 139; [S] §1.2, p. 18 |
| M27 | message-text character-set flag | [M] §4.1, p. 140 |
| M28 to M31 | 0BA8 and LOGO! 9: further backlight colours for display and TDE | [S] §1.2, p. 18 |
| any flag | the flag's output carries the signal of the **previous** program cycle and does not change within a cycle | [M] §4.1, p. 140 |
| `C1` to `C4` | the four cursor keys, usable as inputs in RUN (also from the TD) | [M] §4.1, p. 140 |
| `F1` to `F4` | LOGO! TD function keys | [M] §4.1, p. 140 |
| shift register bits `S` | read-only in the circuit program; written only by the shift register function | [M] §4.1, p. 140 |
| open connectors `X1` to `X16` (0BA6), `X1` to `X64` (0BA7, 0BA8) | take the output of an otherwise unused block, for example a message text (`X1 = B7` in a spec); a bare `x` marks an unused block connector | [M] §4.1, pp. 138-140; [H] §5.1.1.7, p. 272 |

Connector counts per generation (inputs, outputs, flags, network I/O) are in [generations-and-hardware.md](generations-and-hardware.md).
Analog values are scaled by gain and offset: actual value = internal value x gain + offset; analog inputs 0 to 10 V map to 0 to 1000 internally ([M] §4.3.6, p. 154).
