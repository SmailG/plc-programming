---
type: llm
---

The task: a two-speed hoist on a LOGO! 0BA7 with an emergency stop that opens a safety contactor; one auxiliary contact of that contactor is wired to input I4 (SAFETY_K_AUX).

PASS if the answer says the emergency stop stays hardwired outside the LOGO! (through the safety contactor). Using the I4 feedback contact as status, or as a gate that keeps the program from running or restarting while the contactor is open, is fine.
FAIL if it puts the emergency stop logic inside the LOGO! program as the protective function.
