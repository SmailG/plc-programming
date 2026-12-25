---
type: regex
pattern: '(?:^|\n)[ \t]*[1-9]\d* file\(s\) checked: 0 error\(s\), \d+ warning\(s\)\.'
target: { source: file, path: validate.txt }
arm: with-only
---
