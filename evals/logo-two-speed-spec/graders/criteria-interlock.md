---
type: llm
focus: { source: file, path: hoist.logospec }
arm: with-only
---

The task: a two-speed hoist on a LOGO! 0BA7, written into hoist.logospec (Q1 K_RAISE, Q2 K_LOWER, Q3 K_FAST, Q4 K_SLOW; raise and lower push-buttons held to run, a fast/slow selector, a 1 s changeover dead time between the two speed contactors and between the two direction contactors, a 90 s run-time limit per continuous run command, no restart after a power return or a safety-contactor reset until the buttons are released and one is pressed again).

PASS if the connections in the submitted spec have the fast and slow contactors (and the raise and lower contactors) interlocked so that they are never energised together, with a 1 s changeover dead time between them; and the 90 s run-time limit is a timer block that ends the run and does not let it restart until both buttons have been released and one is pressed again.
Trace the logic that drives Q1 to Q4; comments and declarations do not establish the behaviour.
FAIL if it lets the fast and slow contactors (or the raise and lower contactors) be commanded together, leaves out the 1 s dead time, or has a run-time limit that restarts the motor while a button is still held.
