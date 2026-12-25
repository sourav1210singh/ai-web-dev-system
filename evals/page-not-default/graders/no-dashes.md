---
type: regex
pattern: '[\u2013\u2014]|&[mn]dash;|&#821[12];|&#x201[34];'
flags: i
match: not_contains
target: { source: file, path: index.html }
---
