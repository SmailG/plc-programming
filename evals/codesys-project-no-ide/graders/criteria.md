---
type: llm
---

PASS if the answer gives runnable commands of the plugin's offline reader `codesys_project.py` for both jobs (`dump-st` or `st` to extract the text, `diff` to compare the two files).
FAIL if it says the text can only be read with the CODESYS IDE, or offers only general ideas such as unzipping the file and searching the strings.
