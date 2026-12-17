# Generations and hardware

Sources, cited in square brackets with section and printed page:

- **[M]** Siemens, *LOGO!* manual, 04/2011, A5E03556174-01. Covers 0BA6 **and** 0BA7; every fact below names its generation.
- **[S]** Siemens, *LOGO! 8 System Manual*, 06/2023, A5E33039675-AL (0BA8 and the LOGO! 8.FS4 to 8.4 revisions).
- **[H]** *LOGO!Soft Comfort V8.4 Online Help*, Operating Instructions, 06/2023 (covers 0BA0 to 0BA8).
- **[H26]** *LOGO!Soft Comfort V9.0 Online Help*, Operating Instructions, 04/2026 (printed pages differ from [H]).
- **[M9]** Siemens, *LOGO! System Manual*, 04/2026, A5E55100103-AA (LOGO! 9).

Where the table says "unverified" no document in hand states it: **ask the user** (or the current Siemens documentation)
rather than assume. For 0BA6 and 0BA7 the generation is the last four characters of the order number, for example
6ED1052-1FB00-**0BA6**. **That does not hold for LOGO! 8**: its order numbers end in 0BA8, 0BA0, 0BA1 or 0BA2 (table below), all of which are `LOGO 0BA8` in a spec.

## Generation table

| | 0BA6 | 0BA7 | 0BA8 (LOGO! 8) | LOGO! 9 |
|---|---|---|---|---|
| Blocks | 200 [M] §3.9, p. 130 | 400 [M] §3.9, p. 130 | 400 [S] §3.10, p. 128 | unverified |
| Program bytes | 3800 [M] p. 130; [H] §5.6.2.2, p. 451 | 8400 [M] p. 130, preface p. 5 and the worked example p. 134 ("Memory space limits in LOGO! 0BA7 8400"), and [H] §1.5, p. 23; **8000** [H] §5.6.2.2, p. 451 only ([H] itself gives both; the manual of the device wins) | 8500 [S] p. 128; [H] p. 451 | unverified |
| Program bytes the validator uses | 3800 | 8400 (the device manual's figure; a spec of 8001 to 8400 bytes is not reported, see the row above) | 8500 | unverified |
| Retentive memory (REM) | 250 bytes [M] p. 130 | 250 [M] | 250 [S] | unverified |
| Digital flags | M1 to M27 [M] §4.1, p. 139 | M1 to M27 [M] §4.1 | M1 to M64 [S] §3.2, p. 65 | unverified |
| Analog flags | AM1 to AM6 | AM1 to AM16 | AM1 to AM64 | unverified |
| Open connectors | X1 to X16 | X1 to X64 | X1 to X64 | unverified |
| Shift register bits | S1 to S8 | S1.1 to S4.8 | S1.1 to S4.8 | unverified |
| I / AI / Q / AQ | I1-I24, AI1-AI8, Q1-Q16, AQ1-AQ2 [M] ch. 1, p. 16 | same | I1-I24, AI1-AI8, Q1-Q20, AQ1-AQ8 [S] §3.2, p. 65 | unverified |
| Cursor keys | C1 to C4 [M] §4.1, p. 140 | C1 to C4 [M] §4.1, p. 140 | C1 to C4 [S] §4.1, p. 136 | unverified |
| TD / TDE function keys | F1 to F4 [M] §4.1, p. 140 | F1 to F4 [M] §4.1, p. 140 | F1 to F4 [S] §4.1, p. 136 | unverified |
| Network I/O (NI, NAI, NQ, NAQ) | none | 64 / 32 / 64 / 16, only if configured in Soft Comfort V7.0 [M] preface, p. 5; table note, p. 72 | same counts, Soft Comfort V8.1 or later [S] §3.2 | unverified |
| Ethernet | none | every 0BA7 base module: only the 12/24RCE and 230RCE exist, both with Ethernet and an SD slot ([M] preface, p. 4; versions table, ch. 1, p. 24; App. E, p. 363) | every base module [S] preface, p. 6 | unverified |
| Programming | PC cable or USB PC cable [M] §9.2, p. 315; Soft Comfort: "PC Cable (0BA6 and prior only)" [H] §2.8, p. 81 | Ethernet only [M] preface, p. 4 | Ethernet [H] p. 82 ("0BA7 and later only") | unverified |
| Program card | LOGO! Memory Card, Battery Card, Memory/Battery Card [M] ch. 8, p. 303 | standard SD card only; the 0BA6 cards are not supported [M] ch. 8, p. 303 | micro SD [S] preface, p. 8 | unverified |
| UDF, data log | no | yes ([M] chapters 5 and 6 are headed "0BA7 only") | yes ([S] chapters 7 and 8) | unverified |
| Text display | LOGO! TD, used with 0BA6 or 0BA7 only [M] §2.1.4, p. 38 | LOGO! TD | LOGO! TDE [S] §1.2, p. 24; [H] §1.8, p. 27 | unverified |

A test (`tests/test_logo_table.py`) reads the two tables below and the generation table's rows for blocks, bytes, REM, flags, open connectors, shift register bits, terminals, network I/O, cursor keys and function keys, and compares each cell with the validator's data, so a change to one without the other fails. The Ethernet, programming, program card, UDF and display rows are not compared. Function availability per generation is in [functions.md](functions.md). LOGO! 9 (reported released in 2026) is **unverified**
in every respect here: no manual was available. Ask which LOGO! 9 documentation applies and read it; do not extend the
0BA8 numbers to it.

## Base and expansion modules the validator knows

Spec names are case-insensitive and ignore blanks, `_` and `-`; a base name may have a leading `LOGO!`. Supply class: `low` is 12/24 V DC, 24 V DC or 24 V AC/DC, `230` is 115 to 240 V AC/DC, `any` is a module with no
supply-class restriction. Onboard analog-capable inputs are I1, I2, I7, I8 of the base (see the paragraph under "Devices used in the first project").
Sources: 0BA6 and 0BA7 [M] ch. 1 (versions table p. 24; modules p. 25), §2.1.3, pp. 36-37, App. E, p. 363; 0BA8 [S] §1.2, pp. 24-25 and §2.1.4, p. 37.

| Base modules | Generations | Onboard analog-capable inputs | Supply class |
|---|---|---|---|
| 12/24RC, 24, 24C, 12/24RCo, 24o, 24Co | 0BA6 | 4 | low |
| 24RC, 24RCo | 0BA6 | 0 | low |
| 230RC, 230RCo | 0BA6 | 0 | 230 |
| 12/24RCE | 0BA7, 0BA8 | 4 | low |
| 230RCE | 0BA7, 0BA8 | 0 | 230 |
| 24CE, 12/24RCEo, 24CEo | 0BA8 | 4 | low |
| 24RCE, 24RCEo | 0BA8 | 0 | low |
| 230RCEo | 0BA8 | 0 | 230 |

| Expansion modules | DI | DO | AI | AQ | Supply class | Generations |
|---|---|---|---|---|---|---|
| DM8 12/24R, DM8 24, DM8 24R | 4 | 4 | 0 | 0 | low | 0BA6, 0BA7, 0BA8 |
| DM8 230R | 4 | 4 | 0 | 0 | 230 | 0BA6, 0BA7, 0BA8 |
| DM16 24, DM16 24R | 8 | 8 | 0 | 0 | low | 0BA6, 0BA7, 0BA8 |
| DM16 230R | 8 | 8 | 0 | 0 | 230 | 0BA6, 0BA7, 0BA8 |
| AM2, AM2 RTD | 0 | 0 | 2 | 0 | any | 0BA6, 0BA7, 0BA8 |
| AM2 PT100 | 0 | 0 | 2 | 0 | any | 0BA6, 0BA7 |
| AM2 AQ | 0 | 0 | 0 | 2 | any | 0BA6, 0BA7, 0BA8 |

## Devices used in the first project

| Device | Order number | Source |
|---|---|---|
| LOGO! 230RC (115 to 240 V AC/DC, 8 digital inputs, 4 relay outputs 10 A) | 6ED1052-1FB00-0BA6 | [M] App. E, p. 363; versions table ch. 1, p. 24 |
| LOGO! 230RCo (same, no display) | 6ED1052-2FB00-0BA6 | [M] App. E, p. 363 |
| LOGO! 230RCE (0BA7, Ethernet) | 6ED1052-1FB00-0BA7 | [M] App. E, p. 363 |
| LOGO! DM8 230R (4 digital inputs, 4 relay outputs 5 A) | 6ED1055-1FB00-**0BA1** for a 0BA6; **the 6ED1055-1FB00-0BA2 listed in the 2023 help is LOGO! 8 only** | [M] App. E, p. 363; ch. 1, p. 25; [H] p. 443; [S] §2.1.4, p. 37 |
| LOGO! DM16 230R (8 inputs in two groups of 4, 8 relays 5 A) | 6ED1055-1FB10-0BA0 | [M] App. E, p. 363 |
| LOGO! PC cable; USB PC cable | 6ED1057-1AA00-0BA0; 6ED1057-1AA01-0BA0 | [M] App. E, p. 364 |

A 230RC has no analog inputs; its I1 to I8 are digital only. An analog expansion module (AM2, AM2 PT100, AM2 RTD) adds
two analog inputs each, AM2 AQ two analog outputs [M] ch. 1, p. 25; §4.1, p. 138. 12/24 V and 24 V DC base modules can use I1, I2, I7, I8 as AI3, AI4, AI1, AI2:
configure two or four, and modules added later continue the numbering after them [M] §4.1, p. 138.

## Modules that fit together

- A 230 V base takes only DM8 230R and DM16 230R as digital expansion; a 12/24 V or 24 V base takes only the DM8 12/24R,
  DM8 24, DM8 24R, DM16 24 and DM16 24R. Analog modules and communication modules attach to either [M] §2.1.3, pp. 36-37.
- The mechanical coding pins prevent the wrong voltage class [M] ch. 1, p. 16.
- DM8 230R and DM16 230R must run from the same supply type (DC or AC) and the **same phase** as the 230 V base [M] §2.3.1, p. 46.
- LOGO! TD works with 0BA6 and 0BA7 only; an ES7 TD can be used on 0BA6 without the 0BA7 functions [M] §2.1.4, p. 38.
- Which 0BA8 base accepts which module: [S] §2.1 tables. The AM2 PT100 is in the 0BA6/0BA7 manual; the LOGO! 8 module lists show AM2, AM2 RTD
  and AM2 AQ only ([S] §1.2, p. 25, and §2.1.4, p. 37). Treat the AM2 PT100 as **unsupported** on LOGO! 8; the validator refuses it.
- **Expansion modules belong to a series.** The LOGO! 8 modules (`6ED1055-1xxxx-0BA2`) work only with LOGO! 8 base modules ([S] §2.1.4, p. 37), and "LOGO! 8 device series are incompatible with
  any previous device series" ([S] preface, p. 8). **A DM8 230R bought today may be the -0BA2 version, which does not fit a 0BA6** (the owner's is the -0BA1, [M] App. E, p. 363; the -0BA2 is the one listed in the 2023 Soft Comfort help,
  [H] p. 443): read the suffix before ordering a spare for a 0BA6. Moving to LOGO! 8 means replacing the expansion modules as well.

## Program transfer and software

- LOGO!Soft Comfort V8.4 can create circuit programs for older hardware series, and lists which devices a program fits under
  Tools, Select Hardware / Determine LOGO! (F2); programs that use the new function blocks or parameters of 8.FS4 cannot be downloaded to devices
  before 8.FS4 [H] §1.8, p. 27.
- Soft Comfort V8.4's function matrix lists 0BA6 as a supported series [H] §5.6.1, pp. 444-445. Whether a current PC and Soft Comfort version
  still installs and drives the PC cable driver for a 0BA6 is **unverified**; try it before the site visit.
- A circuit program can be written from the device's front keys or in Soft Comfort; the program on a 0BA6 can be stored on its memory card and copied to another
  0BA6 [M] ch. 8, p. 303. The 0BA7 does not take the 0BA6 cards (table above).
- **LOGO! 8 order numbers** ([S] preface, p. 3; [H] §1.8, p. 27; all are `LOGO 0BA8` in a spec): `6ED1052-xxx00-0BA8` FS01 to FS03 is LOGO! 8 (0BA8 Standard); `6ED1052-xxx00-0BA8` FS04 to FS06 and
  `6ED1052-xxx08-0BA0` are LOGO! 8.FS4; `6ED1052-xxx08-0BA1` is 8.3; `6ED1052-xxx08-0BA2` is 8.4. Modbus and the float/integer converters need 8.FS4 or later ([H] §5.6.1, p. 445), so the suffix is not enough:
  ask for the FS number printed on the device when either matters.

## Moving a program between generations

- **0BA6 to 0BA7 or 0BA8:** more room (blocks, bytes, flags) and extra functions. Several functions cost more bytes on the newer generation (for example
  NOT 4 to 8 bytes, on-delay 8 to 12), so a spec near the 0BA6 limit grows [M] §3.9, pp. 131-133; [S] §3.10, pp. 128-130. Run the check with `LOGO 0BA8`.
  Moving to a 0BA8 also means new expansion modules (see above).
  Whether a given 0BA6 program behaves identically on a 0BA8 is **unverified**; simulate and test on the device.
- **0BA8 to 0BA6:** fails for any function 0BA6 lacks (astronomical clock, stopwatch, analog filter, max/min, average value, float/integer converters, UDF),
  for more than 200 blocks or 3800 bytes, and for flags above M27 or AM6. LG003 and LG004 flag these.
- Converting between FBD and LAD can raise the block count [H] §2.7.3.6, pp. 45-46 (UDF blocks cannot be converted). The spec is FBD only.

## File types

Soft Comfort opens and saves the file types below ([H26] = LOGO!Soft Comfort V9.0 Online Help 04/2026: §2.8.1.2 File -> Open, pp. 59-60; §2.8.1.6 File -> Save As, p. 62; the 06/2023 help [H] has the same list at pp. 53-57):

| Extension | What the help says it is |
|---|---|
| `.lsc` | "LOGO!Soft Comfort File FBD (*.lsc)" [H26] p. 59; the default for FBD programs, p. 62 |
| `.lld` | "LOGO!Soft Comfort File LAD (*.lld)" [H26] p. 59; the default for LAD programs, p. 62 |
| `.lma` | "LOGO! UDF File" [H26] p. 59 (printed `*.Ima` in the help); the default for UDF programs, p. 62 (UDF blocks exist from 0BA7, see the table above) |
| `.lgo` | "LOGO!Soft Standard File (*.lgo)", "the older LOGO!Soft version" format ([H26] p. 62): "LOGO!Soft Comfort does not save graphical information about block positions when you save your program" and exporting a program with functions Soft Standard lacks gives an error. "LOGO! 0BA8 and later versions do not support the .lgo type of files" ([H26] p. 60) |
| `.bin` | "Binary dump", "only for FBD programs to be saved on an SD card" ([H26] p. 62). Nothing about its layout is documented in the sources used here |
| `.lnp`, `.mnp`, `.snp`, `.wnp` | "LSC Network Project File" ([H26] p. 59), by device: `.lnp` for LOGO! V8.0 or earlier devices, `.mnp` for V8.2 or Modbus devices, `.snp` for V8.3 or V8.4 devices, `.wnp` for V9.0 or later devices, a LOGO! 9 TDE, or a project with User Defined Web Projects ([H26] p. 59) |
| `.pdf`, `.jpg`, `.bmp` | pictures of the circuit program; they hold no logic ([H26] p. 59; [H] p. 58) |

Encryption: "Circuit diagrams saved in LOGO!Soft Comfort V8.3 or later versions are encrypted." and "Network projects saved as (*.snp) or (*.wnp) file are encrypted." ([H26] §2.8.1.5, p. 62).
Automation: no command line, batch or scripting interface for Soft Comfort was found in the 06/2023 and 04/2026 helps (a search of both for command line, script, batch, automation and API found nothing about driving the program); that is a search result, not a statement that none exists.

This skill therefore does not write a Soft Comfort file and does not read one; it describes no file's internal layout. The deliverable is a text circuit spec that the technician enters by hand ([circuit-spec-format.md](circuit-spec-format.md)).

**Connector names** can be imported: in Edit -> Input/output Names, "you can click the Import button to import a .CSV file from your PC containing the terminal name information to LOGO!Soft Comfort" and the Export button saves the name records as a .CSV file ([H26] §2.8.2.17, p. 85; [H] p. 73). The help does not document the column layout, so ask the technician to export a file from their own Soft Comfort first and fill that template with the names from the spec's `IO` lines.

## Status and replacement

Discontinuation and replacement of 0BA6 devices: **unverified** (no document in hand states it). Ask the user, or check the current Siemens
product lifecycle page, before recommending a 0BA6 for a new design.
