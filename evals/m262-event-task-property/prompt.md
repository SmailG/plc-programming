---
description: A PROPERTY referenced in an event task causes a watchdog exception at download.
tags: [knowledge, hard, schneider]
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
---

Modicon M262: I moved a call into an event task. It builds without errors, but right after the download the controller stops with a watchdog exception. The called code is tiny; it only reads a PROPERTY of a function block. Before the move it ran fine in MAST. What is the cause?
