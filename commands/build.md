---
description: Build or rebuild a client site, the whole chain, with a proof file for every step
argument-hint: [the brief, a URL, or a folder of material]
---

Treat this as a whole job, not a question: $ARGUMENTS

Run it with the `fix-job` skill (`--type build`), and work the chain the skill
router prints for this request in order, starting the next step as soon as the
one before it is done rather than asking between steps.

A link and nothing else is a full brief. Design it first, by
`web-build-standards/design-first.md`: find the references yourself, write
`direction.md`, build every page, then improve it for at least two rounds.
Do not hand over a first version and offer to run the rest.

Every step names a file it has to leave on disk. A step whose proof file does
not exist is not done: do it now rather than reporting it. Say which steps were
skipped and why, never silently.

Read the project's CONTEXT file and open everything named in the brief before
asking anything. Ask what is genuinely left, once, all together, each question
with your own recommendation.
