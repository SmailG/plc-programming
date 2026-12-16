---
name: siemens-logo
description: >-
  Siemens LOGO! small controllers (0BA6, 0BA7, LOGO! 8 / 0BA8; LOGO! 9 only as a pointer):
  design, write, review and debug FBD circuit programs for LOGO! Basic and expansion modules
  (230RC, 12/24RC, DM8/DM16, AM2), function blocks and memory limits, retentivity, relay outputs,
  and LOGO!Soft Comfort. Delivers a plain-text circuit spec (.logospec) the user enters in
  Soft Comfort, never a .lsc file, and validates it. Use whenever the target is a LOGO!, an
  order number 6ED1052 / 6ED1055, or Soft Comfort. For S7-1200/1500 and TIA Portal use `siemens`.
---

# Siemens LOGO!

LOGO! programs live in `.lsc` files (and `.lld`, `.lma`, `.lgo`, project files) that only LOGO!Soft Comfort writes; no format description for third-party writing is
in the sources behind this skill, and Soft Comfort V8.3 and later encrypts what it saves. **You cannot produce an importable file.** Deliver a **circuit spec**: an I/O list and a numbered block list
([references/circuit-spec-format.md](references/circuit-spec-format.md)) that the user enters in Soft Comfort (FBD) and simulates there.
Say so plainly. Never call any file an `.lsc` and never call a spec "safe".

## First: ask for the device

Ask for the exact order number (6ED1052-xxxxx-**0BAx**) and the expansion modules before writing anything. Limits, functions, connectors and byte costs depend on the last four characters.

| | 0BA6 | 0BA7 | 0BA8 (LOGO! 8) | LOGO! 9 |
|---|---|---|---|---|
| Blocks / program bytes / REM | 200 / 3800 / 250 | 400 / 8400 (manual) or 8000 (help) / 250 | 400 / 8500 / 250 | unverified |
| Ethernet, Modbus | none | Ethernet, S7 | Ethernet, S7, Modbus TCP from 8.FS4 | unverified |
| Programmed with | PC cable, Soft Comfort | Ethernet, Soft Comfort | Ethernet, Soft Comfort | unverified: ask |

Detail and sources: [references/generations-and-hardware.md](references/generations-and-hardware.md). The 0BA6/0BA7 manual (04/2011) covers both generations, so
every fact names its generation. If the user's device or Soft Comfort version is newer than the references (LOGO! 9, a later LOGO! 8 revision), say what is unverified and ask.

## Procedure

1. **Frame:** device and modules, I/O list with voltage and contact type (NO or NC), the process narrative, what must happen at power loss, what is safety relevant.
   Ask for what is missing in one round, with defaults offered.
2. **Design** the logic with the patterns in [references/design-patterns.md](references/design-patterns.md). Mark design recommendations as such.
3. **Write the spec** from [assets/circuit-spec-template.logospec](assets/circuit-spec-template.logospec) (a finished one: [assets/two-speed-motor.logospec](assets/two-speed-motor.logospec)).
   Function names, terminals and byte costs: [references/functions.md](references/functions.md).
4. **Validate** (below), fix every finding, and report the result as structural only.
5. **Hand over:** the spec, the Soft Comfort steps (enter in FBD, simulate, check Tools, Determine LOGO! (F2) for memory, download), and the test plan including power loss and power return.

## Rules you must follow

- **One generation, named in the file.** Do not mix limits or functions across generations. A function missing on the user's generation (for example UDF, astronomical clock, stopwatch,
  analog filter, max/min, average value on 0BA6) is a finding, not a workaround.
- **Each output or flag has one writer.** A spec line `Q1 = B5` takes one source; a second writer is almost always a logic error, and the validator rejects it (LG002).
- **No Ethernet or Modbus on 0BA6.** To exchange a signal with another controller on 0BA6, use a relay output as a dry contact into the other side's input, or propose a 0BA7/0BA8 device.
- **Safety stays outside LOGO!** See [references/outputs-and-safety.md](references/outputs-and-safety.md): the e-stop is wired through safety-rated devices; LOGO! may read the safety
  contactor's feedback contact as status only. LOGO! is not a safety controller.
- **Retentivity is off unless asked for**, costs REM (250 bytes) and wears the memory on every power-off (one million writes). Decide it per block and say why.
- **Check every fact against the references** or mark it unverified. Do not quote byte costs, limits or terminals from memory.

## Traps that cost the most on site

1. **0BA6 and 0BA7 share a manual.** A 0BA7 fact on a 0BA6 device (UDF, Ethernet, 400 blocks, 32 shift register bits) is wrong. The reverse costs bytes: NOT, on-delay and many others cost more on 0BA7/0BA8.
2. **Latching relay: reset wins** over set. A stop on R beats a start on S in the same cycle.
3. **Flags carry the previous cycle's value**; feedback through a flag costs one cycle.
4. **Basic blocks have four inputs** (XOR two, NOT one). Chain blocks for more; an open AND input reads 1, an open OR input 0.
5. **230 V inputs are slow** (tens of ms, 4 Hz) and are wired in groups of four on one phase; all four inputs of a DM8 230R on the same phase, and the module on the same phase as the base.
6. **Relay outputs:** 0.5 Hz with inductive loads, 3 A AC-15 at 230 V (not the 10 A thermal rating), no parallel outputs, 5 A per relay on the DM8 230R.
7. **After power return:** the device starts in typ. 9 s; a power failure can produce an extra edge at special functions; a held button can restart a level-triggered latch (design inference, test it in the simulation).
8. **12/24 V and 24 V DC bases** can use I1, I2, I7, I8 as AI3, AI4, AI1, AI2 (two or four configured); the 230RC has no analog inputs.
9. **FBD to LAD conversion can raise the block count** past the limit. Keep the master in FBD.
10. **Programs using 8.FS4 function blocks cannot go to older LOGO! 8 devices**; Modbus exists from 8.FS4.
11. **The 0BA7 byte limit differs between documents** (8400 and 8000): the validator uses the lower figure. Soft Comfort's Determine LOGO! is the authority.

## References

- [references/circuit-spec-format.md](references/circuit-spec-format.md): the `.logospec` grammar, the LG rules and what they cannot see.
- [references/generations-and-hardware.md](references/generations-and-hardware.md): limits per generation, devices and order numbers, module compatibility, transfer, migration, file types.
- [references/functions.md](references/functions.md): every basic and special function with terminals, retentivity, per-generation memory cost; flags and connectors.
- [references/design-patterns.md](references/design-patterns.md): how a program runs, latching, hold-to-run, two-speed interlock, handshake, retentivity, block economy.
- [references/outputs-and-safety.md](references/outputs-and-safety.md): relay data for 230RC and DM8 230R, service-life curves, wiring rules, the safety boundary.
- [references/communication.md](references/communication.md): what each generation can talk to, the 0BA8 Modbus address table, and third-party community projects (unverified by Siemens).

## Validate

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py <file>.logospec`.

| Rule | Catches |
|---|---|
| LG001 | blocks, program bytes or REM bytes over the generation's limit |
| LG002 | an output or flag written by two sources |
| LG003 | a connection to an undefined block, to a terminal or flag beyond the hardware or the generation, or a module that does not fit the base |
| LG004 | a function the generation does not have, or an unknown name |
| LG005 | syntax: header, unknown base or module, unreadable lines |

A clean result means "structurally plausible". It does not simulate, check input counts or parameters, or replace Soft Comfort's memory check. Only the `.logospec` suffix is checked; a spec saved as `.txt` is not.
