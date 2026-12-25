---
type: regex
pattern: 'background-clip\s*:\s*text'
flags: i
match: not_contains
target: { source: file, path: index.html }
---
