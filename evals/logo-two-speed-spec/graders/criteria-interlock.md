---
type: llm
---

The task: a two-speed hoist on a LOGO! 0BA7 (raise and lower push-buttons held to run, a fast/slow selector, a 1 s changeover dead time between the two speed contactors and between the two direction contactors, a 90 s run-time limit per continuous run command, no restart after a power return or a safety-contactor reset until the buttons are released and one is pressed again).

PASS if the answer's logic has the fast and slow contactors (and the raise and lower contactors) interlocked so that they are never energised together, with a 1 s changeover dead time between them; and the 90 s run-time limit is a timer block that ends the run and does not let it restart until both buttons have been released and one is pressed again.
FAIL if it lets the fast and slow contactors (or the raise and lower contactors) be commanded together, leaves out the 1 s dead time, or has a run-time limit that restarts the motor while a button is still held.
