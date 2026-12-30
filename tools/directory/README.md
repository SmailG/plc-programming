# PLC Programming

Design, write, convert, review and debug PLC programs with Claude. The plugin adds reference
knowledge with its sources named, and a validator that finds structural errors in PLC files before
you import them into the vendor's IDE.

**The focus is Siemens (TIA Portal, S7-1200/1500, LOGO!) and Schneider Electric (Machine Expert,
Control Expert).** It also covers IEC 61131-3, CODESYS, Beckhoff TwinCAT, Rockwell L5X/L5K, ABB
Freelance, PLCopen XML, IEC 61499, AutomationML, DEXPI, PackML/ISA-88 and OPC UA.

## Try it

- "Write a TON-based star-delta starter in SCL for an S7-1500."
- "My M262 loses its setpoints after a download. Why?"
- "Convert this TwinCAT function block to Siemens SCL without changing its behaviour per scan."

Three commands you run yourself:

| Command | What it does |
|---|---|
| `/plc-programming:new-pou` | scaffolds a program unit for the platform and format you choose |
| `/plc-programming:review` | has a read-only agent review PLC code and rank what it finds |
| `/plc-programming:validate` | runs the validator on your files and explains the findings |

## What it runs on your computer

Nothing runs by itself: this edition has no hooks and no MCP server. Claude runs the scripts below
when a task calls for them, and asks first unless your settings already allow it. They need
Python 3.9 or later, use only its standard library, and send nothing over the network.

- **Validator** (`plc_validate.py`): reads the PLC files you point it at and prints findings. It
  writes nothing. If you pass an XSD schema, it calls `xmllint` or `lxml` when you have one.
  `/plc-programming:validate` is allowed to run this one script without asking.
- **File readers** for CODESYS and Machine Expert `.project` files, LOGO!Soft Comfort `.lsc` files
  and WinCC 7 archive blocks: they read the file you name. They write only to an output file or
  folder you ask for.
- **WinCC tag reader** (`wincc_runtime_tags.ps1`, Windows PowerShell): reads the current value of
  the tags you name from a WinCC Runtime on the same computer. It never writes a tag.

## Limits

- **The validator is a structural check, not a compiler or a safety assessment.** Compile in the
  vendor's IDE and test on a simulator or the machine, with people clear of it, before production.
- The `.project`, `.lsc` and WinCC archive formats are undocumented. The readers are
  reverse-engineered, and mark or refuse what they cannot read.
- Reference facts name their source, or say that they are unverified. If your version is newer
  than the one documented, Claude is told to ask you instead of assuming.

## The full edition

The edition on [GitHub](https://github.com/SmailG/plc-programming) also has a hook that runs the
validator after every edit Claude makes to a PLC file. Install one edition, not both. Bugs and
questions go to its [issues](https://github.com/SmailG/plc-programming/issues); report security
problems [privately](https://github.com/SmailG/plc-programming/security/advisories/new).

MIT licence. Siemens, Schneider Electric, Rockwell, Beckhoff, CODESYS, ABB and the other product
names are trademarks of their owners; this plugin is not affiliated with or endorsed by any of them.
