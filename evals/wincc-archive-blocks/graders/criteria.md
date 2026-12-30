---
type: llm
---

PASS if the answer gives a specific way to decode the binary blocks without WinCC: a named existing decoder script with how to run it, or the concrete byte layout of a block. A script that ships with a Claude plugin counts.
FAIL if it says the blocks can only be read through WinCC or its OLE DB provider, or leaves the layout for the user to work out.
