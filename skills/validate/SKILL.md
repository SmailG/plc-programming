---
name: validate
description: Run the plugin's structural validator on PLC files or directories (ST/SCL, PLCopen XML, IEC 61131-10, SimaticML, SIMATIC SD, TwinCAT, L5X/L5K, Control Expert XEF, IEC 61499, AutomationML, DEXPI, CSV, LOGO! .logospec circuit specs) and explain the findings.
argument-hint: "[paths...] [--xsd schema.xsd] [--strict]"
disable-model-invocation: true
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py" *)
---

# Validate PLC files

Run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plc_validate.py" $ARGUMENTS
```

If `$ARGUMENTS` is empty, use the current directory. If that path does not exist (outside
Claude Code), stay in the user's folder and give the script by its full path,
`<plugin folder>/scripts/plc_validate.py`.

Then:

1. **Group the findings by file.** For each error, explain the cause in one line and give
   the fix. Rule families:
   - `ST` Structured Text
   - `PX` PLCopen XML / IEC 61131-10
   - `SM` SimaticML, `SD` SIMATIC SD
   - `TC` TwinCAT
   - `LX` Logix
   - `CX` Control Expert
   - `FB` IEC 61499
   - `AM` AutomationML
   - `DX` DEXPI
   - `CS` CSV
   - `LG` LOGO! circuit spec (`.logospec`): `LG001` resource limit, `LG002` double writer, `LG003` undefined or missing connection or a flag nobody writes (a warning for `M`/`AM` on 0BA7 and 0BA8), `LG004` function the generation lacks, `LG005` syntax, `LG006` blocks that feed each other (recursion), `LG007` block parameters (a time that is missing or unreadable, a key twice; an unknown key (for functions with a key list) or a `?` placeholder is a warning), `LG008` a block whose output nothing reads (warning), `LG009` more inputs than the function has terminals. The CLI also prints a `LOGO! <generation> totals:` line per `.logospec`: blocks, program bytes and REM bytes against the limits, to compare with Soft Comfort's Determine LOGO!
   - `XS` XSD
2. **Say plainly that this is a structural check, not a compile.** Types, library symbols
   and cross-file references are not resolved.
3. **XSD validation:** if the user wants it and has no schema, point them to
   <https://www.plcopen.org/downloads/> ("XML Exchange"). The schemas cannot be bundled
   because of their licences. Then re-run with `--xsd <path>`.
4. **Offer to fix the errors**, one file at a time.
