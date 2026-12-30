---
description: Decode TagCompressed.BinValues of a WinCC 7 fast archive offline.
tags: [knowledge, hard, wincc]
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
---

I attached a swapped-out WinCC 7.5 Tag Logging segment (the TLG_F .mdf) to a spare SQL Server. The table TagCompressed has a column BinValues with binary data. How do I turn that into timestamp and value rows without WinCC? And when I average the values, is there something I must filter out?
