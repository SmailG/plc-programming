# plc-programming: a Claude Code & Antigravity plugin

This plugin lets AI coding assistants (Claude Code, Antigravity / Gemini) **design, write, extend, convert, review and debug PLC programs**
through conversation, backed by standards knowledge that was checked against sources
(September 2026) and by a validator that uses only the Python standard library.

**The focus is Siemens (TIA Portal / S7) and Schneider Electric (Machine Expert / M2xx,
Control Expert / M340–M580).** It also covers the vendor-neutral standards and the other
major platforms.

## Install

### Claude Code

```bash
claude plugin marketplace add SmailG/plc-programming
claude plugin install plc-programming@plc-programming
```

For development without installing, run `claude --plugin-dir .` from a checkout of this
repository.

### Antigravity / Gemini

Install globally across all workspaces:

```bash
git clone https://github.com/SmailG/plc-programming.git ~/.gemini/config/plugins/plc-programming
```

Or for a single workspace:

```bash
git clone https://github.com/SmailG/plc-programming.git .agents/plugins/plc-programming
```

## What is inside

| Component | Invocation | Purpose |
|---|---|---|
| `develop` skill | automatic, or `/plc-programming:develop` | frame → requirements → design → code → validate → test plan; changing existing code safely |
| `debug` skill | automatic, or `/plc-programming:debug` | evidence-first diagnosis, with a catalogue of PLC failure patterns |
| `convert` skill | automatic, or `/plc-programming:convert` | port between languages, dialects and exchange formats without changing behaviour per scan |
| `siemens` skill | automatic | TIA Portal, S7-1200/1500, SCL/LAD/FBD/STL/GRAPH, SimaticML, SIMATIC SD, AX, PROFINET/S7/OPC UA, Safety Integrated |
| `siemens-logo` skill | automatic | Siemens LOGO! 0BA6/0BA7/0BA8: circuit specs (text block lists for LOGO!Soft Comfort, never `.lsc`; a plain `.lsc` is read into a spec), function and memory tables, relay outputs, safety boundary |
| `schneider` skill | automatic | Machine Expert (M241/M251/M262), Control Expert (M340/M580), Automation Expert, Modbus, EtherNet/IP, OPC UA |
| `iec-61131-3` skill | automatic | Ed.2–Ed.4, the five languages, POUs, OOP, data types, the standard library, PLCopen guidelines, Motion and Safety |
| `exchange-formats` skill | automatic | PLCopen XML (TC6 v2.0/v2.01), IEC 61131-10, AutomationML (IEC 62714), DEXPI / ISO 15926 |
| `other-platforms` skill | automatic | Beckhoff TwinCAT, CODESYS (incl. reading a binary `.project` offline: ST, build identity, version diff, cross-reference), ABB Freelance (PRT/CSV) / AC500 / 800xA, Rockwell L5X/L5K, Siemens WinCC 7 Tag Logging fast-archive blocks to CSV (offline decoder) |
| `iec-61499` skill | automatic | event-driven FBs, ECC, 4diac file formats |
| `packml-isa88-opcua` skill | automatic | PackML states and PackTags, ISA-88 / IEC 61512, OPC UA (OPC 30000/30001/30050) |
| `/plc-programming:new-pou` | user only | scaffold a POU for a chosen platform and format |
| `/plc-programming:review` | user only | ranked review by the `plc-reviewer` agent |
| `/plc-programming:validate` | user only | run the validator and explain the findings |
| `plc-reviewer` agent | delegated | read-only review against the checklist in `skills/develop/references/review-checklist.md` |
| PostToolUse hook | automatic | validates every PLC file written or edited (Claude Code; the Antigravity version is included but untested); errors are fed back. A `.xml`, `.sub` or `.st` file whose content shows no PLC format is left alone. Set `PLC_VALIDATE_HOOK=0` to disable it |

## The validator

The commands from here on run from the plugin's own folder; from anywhere else, put that folder in
front of `scripts/`.

![Demo: the validator catches a missing END_IF in a Structured Text function block; an AI edit, shown as a diff, adds END_IF, and the validator passes](docs/assets/plc-demo.gif)

```bash
python3 scripts/plc_validate.py <files-or-dirs> [--format FMT] [--xsd schema.xsd] [--json] [--strict]
```

It needs Python 3.9 or later and nothing else. It is a **structural** check, not a
compiler: it resolves no types and no symbols across files.

| Prefix | Format | Examples of what it catches |
|---|---|---|
| `ST` | IEC ST, Siemens SCL sources, TwinCAT/CODESYS ST, Logix ST | unbalanced blocks (ST002), IF without THEN (ST003), EXIT outside a loop (ST005), `=` used as assignment (ST010), REAL equality (ST020), timer/edge/counter instances not called exactly once per scan (ST030–ST033), duplicate declarations (ST040) |
| `PX` | PLCopen XML v2.0/v2.01, IEC 61131-10 | required headers, duplicate `localId`, dangling `refLocalId`, SFC initial step, qualifier and duration rules, POUs hidden in vendor addData |
| `SM` / `SD` | SimaticML / SIMATIC SD | namespace version against the TIA version, duplicate `ID`/`UId`, dangling wires, invalid interface sections |
| `TC` | TwinCAT `.TcPOU/.TcDUT/.TcGVL/.TcIO` | declaration name against object name and file name, duplicate GUIDs, embedded ST |
| `LG` | LOGO! circuit spec `.logospec` | blocks, program bytes, retentive bytes or shift registers over the generation's limit (LG001), an output or flag written twice (LG002), a connection to an undefined block, a terminal the hardware lacks or a flag nobody writes (LG003; only a warning for `M` and `AM` on 0BA7 and 0BA8), a function the generation lacks, or a data log (LG004), syntax and a generation not covered (LG005), blocks that feed each other (LG006), block parameters: a repeated key, a missing or unreadable time, a time outside the manuals' forms or `T=B<n>` of a block that gives no value, an unknown key as a warning, for functions that have a key list (LG007), a block nothing reads, as a warning (LG008), more inputs on a block line than the function has terminals (LG009) |
| `LX` | Rockwell L5X / L5K | rung syntax, operand counts (old and v36 IEC mnemonics), duplicate tags, OTE on the same bit in several rungs |
| `CX` | Control Expert XEF/XSY | duplicate variables, shared addresses, embedded ST |
| `FB` | IEC 61499 `.fbt/.adp` | WITH targets, ECC states, algorithms, events, network connections |
| `AM` / `DX` / `CS` | AutomationML, DEXPI, CSV tag lists | IDs, links, refURI targets, duplicate names |

The official XSDs (PLCopen TC6, IEC 61131-10) are **not bundled** because their licences
do not clearly permit redistribution. Download them from
<https://www.plcopen.org/downloads/> and pass `--xsd`.

## The CODESYS `.project` reader

```bash
python3 scripts/codesys_project.py list project.project
python3 scripts/codesys_project.py st project.project <name|guid>
python3 scripts/codesys_project.py dump-st project.project out/
python3 scripts/codesys_project.py graph project.project <name|guid> [--json]
python3 scripts/codesys_project.py info project.project
python3 scripts/codesys_project.py diff old.project new.project [<name|guid>]
python3 scripts/codesys_project.py xref project.project <name>
```

Reads a CODESYS 3.5 / EcoStruxure Machine Expert `.project` without the IDE (standard
library only, Python 3.9+). **The format is undocumented**: the reader is reverse-engineered
and was checked on Machine Expert V2.x files only. ST text and the object inventory are
decoded (`dump-st` writes every ST POU and every GVL and DUT declaration); graphical (LD/FBD)
records are listed with every interpretation marked as a heuristic, and the wiring is not
decoded. `info` prints each application's CodeId / DataId (a lead to which saved project the
controller runs; the IDE's comparison decides) and the last save time; `diff` compares two
versions of a POU or of the whole project with ids and offsets left out; `xref` lists every use
of a name, by name only (heuristic). Damaged, encrypted or oversized zip entries are reported,
not crashed on. Prefer a PLCopen XML export from the IDE when you
can get one, and verify graphical logic in the IDE. Details:
[codesys-project-files.md](skills/other-platforms/references/codesys-project-files.md).

## The WinCC Tag Logging archive decoder

```bash
python3 scripts/wincc_binvalues.py dump.txt > tag.csv     # or one block as hex on standard input
```

Decodes the fast-archive blocks (`TagCompressed.BinValues`) of a Siemens WinCC 7 Tag Logging
segment to CSV (`timestamp,value,quality`) without WinCC (standard library only, Python 3.9+).
**The format is undocumented**: the decoder is reverse-engineered on WinCC 7.5 SP2 and untested
on other versions. It raises an error for a block that fails its checks; it does not check some
header bytes, and a damaged value inside the stream can still decode. The compressed archive
type is not decoded and the signedness of the 32-bit integer code is a guess. A block that fails
is reported by line and the others are still written. Attach copies of the segments to a
separate SQL Server instance, never a live WinCC. The workflow, the query and what is established:
[wincc-tag-logging-archive.md](skills/other-platforms/references/wincc-tag-logging-archive.md).

The newest block of a tag, and a check that the dump line was not wrapped:

```bash
python3 scripts/wincc_latest_block.py sql --database SEGMENT --id 1 > query.sql
python3 scripts/wincc_latest_block.py check dump.txt
```

A current value, including a tag that is not archived, comes from the running WinCC Runtime
through 32-bit PowerShell (`scripts/wincc_runtime_tags.ps1`). Use that when the HMI is already
subscribed and a second OPC UA session to the PLC is the wrong move. Quality 4 is a bad read.
[wincc-runtime-tags.md](skills/other-platforms/references/wincc-runtime-tags.md).

## The LOGO!Soft Comfort file reader

`scripts/lsc_to_logospec.py` turns a plain (not encrypted) `.lsc` function block diagram into a
`.logospec` and compares a designed spec with the circuit in a file. Plain files are a Java
object serialization stream; the reader is written from observation of public sample files. A
parameter is decoded only where a printout, screenshot or README confirmed it, and every other
value is a `?` with the stored raw values in a comment. A ladder file, a block class with no
mapping and a file saved encrypted are refused, never guessed at. A compare lists everything the
converter could not carry out of the file as not compared, and exits 3, not 0, when it found no
difference but left items uncompared. The program-wide settings a file stores (password field, network,
analog modes, memory mapping, messages) are named, never read, and are outside every exit code.

```bash
python3 scripts/lsc_to_logospec.py program.lsc --base 230RCE -o program.logospec   # exit 0 everything expressible read, 1 with unknowns, 2 refused
python3 scripts/lsc_to_logospec.py program.lsc --compare design.logospec           # exit 0 identical, 1 differences, 3 no difference but items not compared, 2 could not compare
```

What is decoded, what is `?` and what is refused:
[lsc-reader.md](skills/siemens-logo/references/lsc-reader.md). `scripts/lsc_stream.py` prints a
summary of what a file holds.

## Tests and evals

```bash
python3 -m unittest discover -s tests                   # validator, templates, skill integrity
claude plugin eval . --trust-plugin --allow-tools Write Edit "Bash(python3 *)" --no-publish
```

- **Unit tests:** every validator rule is exercised by an input it must catch and by a
  valid control it must pass. The `.project` reader is tested on synthetic projects built in
  the test, never on a real program, and the WinCC decoder on synthetic blocks, never on real archive data. Every shipped template and every `iecst` code block in the
  skills must lint clean.
- **Evals:** they compare the plugin against a no-plugin baseline on edition facts, SFC
  semantics, a classic scan-cycle bug, PLCopen XML generation, SimaticML namespaces,
  ABB Freelance PRT, the Logix v36 mnemonics, LOGO! 0BA6 and 0BA7 limits and circuit specs,
  M262 behaviour, and the offline CODESYS and WinCC readers. The `trigger-*` cases check that a
  plain request loads the right skill, and that an ordinary programming request loads none.
- **`plcopen-generate` does not separate plugin from baseline.** Both arms score 1.00:
  the baseline already writes the namespace and headers its regex graders check, and no
  grader type can run `plc_validate.py` on the output. Its with-only `validated` grader
  shows the plugin makes Claude run the validator; the score shows nothing more.
- **On macOS, Bash-granting cases refuse to start** while `~/.docker` holds symlinks, which
  Docker Desktop creates. `DOCKER_CONFIG` does not help. Quit Docker Desktop, then
  `mv ~/.docker ~/.docker.eval-bak`, run the eval, and move it back. On Linux, install
  `bubblewrap` and `socat` instead.

## Accuracy policy

The reference files state what was verified and cite sources. Anything that could not be
verified is marked as such, not stated as fact. Examples:

- the internal layout of an ABB Freelance `.prt`;
- the SimaticML namespaces for TIA V21;
- the current version of EcoStruxure Automation Expert.

When a user's version is newer than the one documented here, the skills tell Claude to
ask, not to assume.

## Contributing and licence

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Report
security issues privately, as described in [SECURITY.md](SECURITY.md).

[MIT](LICENSE). Siemens, Schneider Electric, Rockwell, Beckhoff, CODESYS, ABB and the other
product names are trademarks of their owners; this plugin is not affiliated with or endorsed by
any of them.
