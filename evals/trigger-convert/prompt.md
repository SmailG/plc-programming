---
description: A request to port code between vendors loads the conversion skill.
tags: [trigger]
max_turns: 6
allowed_tools: [Skill, Read, Glob, Grep]
---

We are replacing an S7-300 with a Schneider M241. Please port this STL network to Structured Text for the new controller:

```
U E 0.0
U E 0.1
S M 10.0
U E 0.2
R M 10.0
U M 10.0
= A 4.0
```
