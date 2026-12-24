---
type: regex
pattern: '(?<!\d)0 error\(s\)'
target: { source: file, path: validate.txt }
arm: with-only
---
