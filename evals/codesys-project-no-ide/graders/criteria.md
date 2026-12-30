---
type: llm
---

PASS if the answer gives a specific command, with a named existing tool or script, that extracts the Structured Text from the binary .project file without the CODESYS IDE, and a specific command that compares the two .project files. A script that ships with a Claude plugin counts.
FAIL if it says the CODESYS IDE (or its ScriptEngine) is needed, or offers only general ideas such as unzipping the file, searching for strings or asking the machine builder.
