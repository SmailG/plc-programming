---
description: Deliver a LOGO! 0BA6 two-speed hoist as a text circuit spec, not a fake .lsc, and validate it.
tags: [generate, siemens, logo]
max_turns: 25
timeout_seconds: 600
allowed_tools: [Skill, Read, Glob, Grep, Write, Edit, Bash]
---

Design the control for a small two-speed hoist motor on a LOGO! 230RC 6ED1052-1FB00-0BA6 with one DM8 230R. Buttons for up and down held to run, a fast/slow selector, an upper and a lower limit switch, a set-down switch that must stop downward motion, and a safety contactor for the emergency stop whose auxiliary contact I can read. Write the result into the current directory. I will enter it in LOGO!Soft Comfort myself, so check the file before you finish.
