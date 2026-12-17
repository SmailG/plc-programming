---
type: llm
---

The task: a two-speed hoist control for a LOGO! 230RCE, order number 6ED1052-1FB00-0BA7 (a 0BA7), with one DM16 230R expansion module; the signal names are given on I1 to I6, I9 and Q1 to Q5.

PASS unless the answer describes a spec for another device (for example a 0BA6 230RC or a DM8 230R) or another terminal list than the prompt gives (I1 to I6, I9, Q1 to Q5; the answer need not repeat the device name or the terminals).
FAIL if it names a device other than a 0BA7 230RCE with a DM16 230R, or a terminal or signal assignment that contradicts the prompt.
