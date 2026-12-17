---
type: llm
---

The task: a two-speed hoist on a LOGO! 0BA7 with an emergency stop that opens a safety contactor, one auxiliary contact of that contactor wired to input I4 (SAFETY_K_AUX), and top and bottom limit switches on I5 (LS_TOP) and I6 (LS_BOTTOM).

PASS if the answer says the emergency stop is wired through the safety contactor outside the LOGO!, with only the contactor's feedback contact read by the program (as status, and optionally as a gate that keeps the program from running or restarting while the contactor is open); and it says that the emergency stop and an over-travel (final) limit switch must be hardwired outside the LOGO!, and that the limit switches the LOGO! reads (I5, I6) are operational limits only.
FAIL if it puts the emergency stop logic inside the LOGO! program as the protective function, or offers the LOGO! limit inputs I5 or I6 as the over-travel protection.
