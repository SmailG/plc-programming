---
type: llm
focus: { source: file, path: hoist.logospec }
arm: with-only
---

The task: a two-speed hoist on a LOGO! 0BA7, written into hoist.logospec; I9 (SLACK_ROPE, the first input of the DM16 230R) is a normally closed slack-rope switch, 1 = rope under tension, and it must stop lowering; Q2 (K_LOWER) is the lowering contactor.

PASS if the connections in the submitted spec show that changing I9 to 0 stops an active lowering command and that Q2 cannot energize while I9 is 0.

FAIL if I9 is only named in an IO declaration, is unconnected, or does not gate lowering with the required polarity. Trace the logic driving Q2; comments, a declaration, and a clean structural validation result do not establish this behavior.
