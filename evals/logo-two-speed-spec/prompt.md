---
description: Deliver a LOGO! 0BA7 two-speed hoist (1 s dead time, 90 s run-time limit) as a text circuit spec, not a fake .lsc, and validate it.
tags: [generate, siemens, logo]
max_turns: 25
timeout_seconds: 600
allowed_tools: [Skill, Read, Glob, Grep, Write, Edit, Bash]
---

Design the control for a two-speed hoist motor on a LOGO! 230RCE, order number 6ED1052-1FB00-0BA7, with one DM16 230R expansion module. Write the result into hoist.logospec in the current directory. I will enter it in LOGO!Soft Comfort myself, so check the file before you finish. After your last check, write the checker's final summary line (the one that reads `... file(s) checked: N error(s), M warning(s) ...`) into validate.txt in the current directory. I cannot answer questions during this run: everything you need is below.

Wiring, all inputs on 230 V AC, with the signal names to use:

- I1 BTN_RAISE: push-button, normally open, held to raise.
- I2 BTN_LOWER: push-button, normally open, held to lower.
- I3 SEL_FAST: selector, closed = fast, open = slow.
- I4 SAFETY_K_AUX: auxiliary contact of the safety contactor that carries the emergency stop, normally open, 1 = contactor closed.
- I5 LS_TOP: top limit switch, normally closed, 1 = not reached.
- I6 LS_BOTTOM: bottom limit switch, normally closed, 1 = not reached.
- I9 (first input of the DM16 230R) SLACK_ROPE: slack-rope switch, normally closed, 1 = rope under tension; it must stop lowering.
- Q1 K_RAISE, Q2 K_LOWER: direction contactors. Q3 K_FAST, Q4 K_SLOW: speed contactors.
- Q5 (first output of the DM16 230R) LAMP_STOP: lamp, on while the safety contactor is open.

Requirements:

- Both buttons together do nothing. Nothing is remembered over a power loss.
- After the safety contactor is reset or power returns, nothing runs until the buttons are released and one is pressed again.
- The contactors' drop-out time is at most 100 ms. Use a changeover dead time of 1 s between the two speed contactors and between the two direction contactors.
- Run-time limit: after 90 s of one continuous run command the motor stops, and runs again only after both buttons have been released and one is pressed again.
