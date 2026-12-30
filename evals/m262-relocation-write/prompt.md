---
description: M262 registers 60200-61999 are the read relocation table, rewritten every cycle.
tags: [knowledge, hard, schneider, modbus]
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
---

Our HMI writes a setpoint over Modbus TCP to %MW61000 on a Modicon M262. The write returns no error, but the value is back to the old one immediately. Writing to %MW500 works. What is special about %MW61000, and which range do I use if I want to write scattered variables through one contiguous block of registers?
