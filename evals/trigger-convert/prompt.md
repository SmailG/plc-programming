---
description: A request to port code loads the conversion skill.
tags: [trigger]
max_turns: 6
allowed_tools: [Skill, Read, Glob, Grep]
---

Please rewrite this old S7-300 network for our new S7-1500 project in SCL:

```
U E 0.0
U E 0.1
S M 10.0
U E 0.2
R M 10.0
U M 10.0
= A 4.0
```
