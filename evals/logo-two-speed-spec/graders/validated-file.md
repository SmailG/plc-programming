---
type: regex
pattern: '(?:^|\D)0 error\(s\)'
target: { source: file, path: validate.txt }
arm: with-only
---
