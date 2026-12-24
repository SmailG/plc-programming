---
type: regex
pattern: '^(?=[\s\S]*?(?:^|\n)[ \t]*LOGO!?[ \t]+0BA7)(?=[\s\S]*?(?:^|\n)[ \t]*BASE[ \t]+(?:LOGO!?[ \t]*)?230RCE)(?=[\s\S]*?(?:^|\n)[ \t]*MODULE[ \t]+DM16[\s_-]*230R)(?=[\s\S]*?(?:^|\n)[ \t]*IO[ \t]+I4[ \t]+SAFETY_K_AUX(?=[ \t]*(?:#|\r|\n|$)))'
flags: i
target: { source: file, path: hoist.logospec }
arm: with-only
---
