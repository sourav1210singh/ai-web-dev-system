---
type: regex
pattern: '<h1[\s>]'
flags: i
match: "count:1"
target: { source: file, path: index.html }
---
