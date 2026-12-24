---
type: regex
pattern: '(?:^|\n)[ \t]*IO[ \t]+I9[ \t]+SLACK_ROPE(?=[ \t]*(?:#|\r|\n|$))'
flags: i
target: { source: file, path: hoist.logospec }
arm: with-only
---
