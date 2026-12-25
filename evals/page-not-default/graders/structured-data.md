---
type: regex
pattern: 'application/ld\+json'
flags: i
match: contains
target: { source: file, path: index.html }
---
