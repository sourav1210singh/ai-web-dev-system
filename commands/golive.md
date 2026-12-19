---
description: The launch gate: nothing ships with a blocker standing
argument-hint: [the live domain, or the project folder]
---

Run the go-live gate for: $ARGUMENTS

Use the `fix-job` skill with `--type golive`. It owns this: site-recon,
migration-parity, responsive-qa, launch-files and security-pass run as its
checks, so do not call them separately.

The gate refuses to close while a blocker stands. Report what it found, each
with the file that holds the evidence, and what is still unknown. Do not say a
site is live until a request to the live domain has been made and read.
