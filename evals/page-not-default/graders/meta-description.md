---
type: regex
pattern: '<meta[^>]+name="description"'
flags: i
match: contains
target: { source: file, path: index.html }
---
