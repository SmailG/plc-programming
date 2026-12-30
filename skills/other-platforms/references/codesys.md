# CODESYS V3.5

It is the base of Schneider Machine Expert, ABB Automation Builder (AC500), Beckhoff
TwinCAT (historically), WAGO e!COCKPIT, Festo and many others. **Always ask which OEM
flavour and which CODESYS SP is underneath.** Libraries, devices and some menus differ.

## Versions

- **SP21** was announced 2025-03-18.
- **SP22** (2026-03-24) is current, at Patch 6 (2026-12-09).
- **SP23** is on the roadmap for Q1 2027.
- **CODESYS 4** 1.0 (2026-09-24) is a web IDE that reuses the V3 compilers with textual storage; ST and LD only.
  It looks like the product announced as CODESYS go! (inference).
- **The Python 2 / IronPython scriptengine will not be upgraded.** A new scripting
  solution was planned as part of CODESYS go!; whether CODESYS 4 has it is unverified.

## Storage and exchange

| Format | What it is |
|---|---|
| `.project` / `.library` | a single compressed file; binary as far as Git is concerned. A `.project` can be read without the IDE by `scripts/codesys_project.py`: [codesys-project-files.md](codesys-project-files.md) (undocumented format, reverse-engineered) |
| `.compiled-library-v3` | an encrypted library with no source |
| `*.export` | native XML, "fully compatible" with the project format |
| `*.xml` PLCopenXML | namespace `tc6_0200`; methods, properties and folders live in `addData` (see the `exchange-formats` skill); "100% compatibility cannot be guaranteed" |
| `*.iec6113110.xml` | IEC 61131-10 export and import. The commands must be added through Tools → Customize |
| **File-Based Storage** (`*.fbsproj`) | one text file per object; an object with children is a directory (`Timer.fb.st^/`). The files are `.st` (`PLC_PRG.prg.st`, `X.fb.st`, `.meth`, `.prop.st`, `.gvl`, `.struct`, `.enum`); LD, FBD, CFC and SFC objects are text with an implementation block, and objects without a text format, such as the device configuration, are `.xml.v3`. Version 1.0 (2026-08-06) needs V3.5.22 and a Professional Developer Edition licence, and is read-only without one. **Check which version the user has.** |

## Language extensions beyond the standard

- **POUs:** `PROPERTY` (Get/Set), `METHOD` (as separate objects), `INTERFACE`, `EXTENDS`,
  `IMPLEMENTS`, `SUPER^`, `THIS^`.
- **Pointers and references:** `POINTER TO`, `REFERENCE TO`, `__ISVALIDREF`, `ADR`, `SIZEOF`.
- **Variables:** `VAR_STAT`, `VAR_INST`, `PERSISTENT`.
- **Statements:** `AND_THEN`, `OR_ELSE`, `S=`/`R=` assignments, `__TRY`/`__CATCH` (on some
  targets), `__NEW`/`__DELETE`.
- **Pragmas:** `{attribute '…'}`, `{region}`, `{warning}`, `{IF defined(…)}`.
- **Graphical:** CFC and page-oriented CFC, and UML class and statechart diagrams (add-on)
  that compile to code.

## Static Analysis

- **Rules are numbered `SA<nnnn>`:**
  - SA0001: unreachable code.
  - SA0027: multiple uses of identifiers.
  - SA0033: unused variables. This one is also in the free *Static Analysis Light*.
  - SA0035 and SA0036: unused inputs and outputs.
- **Suppression:**
  - Per region: `{analysis -33}` … `{analysis +33}`.
  - Per object: `{attribute 'analysis' := '-33'}`.
- **Naming conventions** are set per scope and type, and violations report as `NC<n>`.
  `{attribute 'naming'}` controls exceptions.
- TwinCAT ships the same engine.
- SP22 reportedly added SARIF export (**unverified**).

## Scripting (headless export)

Scripts use `from scriptengine import projects`, `projects.primary`, `obj.get_children()`,
`obj.textual_declaration.text`, `obj.export_xml(...)` and `obj.export_native(...)`, and run
with `--runscript`. The exact parameter lists are unverified, so read the ScriptProject
documentation of the installed version.

## Git

CODESYS Git is part of the Professional Developer Edition and needs no local Git install.
Git with File-Based Storage as the backend is planned for Q1 2027 (release plan of 2026-12-17).

## Sources

- CODESYS online help: <https://content.helpme-codesys.com/>
- The CODESYS release notes and the 2025 Q3 roadmap (PDF on codesys.com).
- The File-Based Storage whitepaper (store.codesys.com).
