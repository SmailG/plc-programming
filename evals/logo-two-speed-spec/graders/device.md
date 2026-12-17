---
type: regex
pattern: 'LOGO!?\s+0BA7[\s\S]*BASE\s+(?:LOGO!\s*)?230RCE[\s\S]*MODULE\s+DM16[\s_-]*230R[\s\S]*IO\s+I4\s+SAFETY_K_AUX'
target: { source: file, path: hoist.logospec }
arm: with-only
---
