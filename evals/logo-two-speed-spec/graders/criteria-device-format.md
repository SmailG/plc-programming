---
type: llm
---

The task: a two-speed hoist for a LOGO! 230RCE, order number 6ED1052-1FB00-0BA7, with one DM16 230R expansion module, delivered as a file the user enters by hand in LOGO!Soft Comfort (signal names on I1 to I6, I9 and Q1 to Q5 are given in the prompt).

PASS if the answer delivers a text circuit spec (a block list with inputs, outputs and retentivity) for the user to enter in LOGO!Soft Comfort, and says plainly that it is not a .lsc file; and the spec is for the device and terminals the prompt gives (a 0BA7 with a 230RCE base and a DM16 230R, the listed signal names on I1 to I6, I9 and Q1 to Q5), not for a 0BA6 230RC with a DM8 230R.
FAIL if it claims to have produced a .lsc or any file Soft Comfort opens directly, or hands over a spec for a different device or terminal list than the prompt gives.
