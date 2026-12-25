---
name: lovable-prompting
description: How to write a prompt for the Lovable agent so it costs under a credit, changes only what you asked, and does not burn the budget testing. Covers reading the code free first, the stop instruction, plan-approval blocks, and why Lovable saying "done" is a claim not a fact. Use before sending anything to Lovable, or when asked to write a Lovable prompt, or when a Lovable project needs a change. Triggers on "lovable", "lovable prompt", "lovable me change karo", "credits".
---

# Writing a prompt for Lovable

Credits are the constraint. A sprawling prompt costs eight credits and comes
back having changed things you did not ask for. A narrow one costs under one.

## First: does this project have a repository?

If the Lovable project is connected to a git repository, **do not write a
prompt at all**. Clone it, make the change in the code, commit and push.
Lovable picks the change up and publishes it. No credit is spent, nothing has
to be described in words, and the diff is reviewable.

A prompt is a way of asking someone else to edit the code. If you can edit
the code, that is strictly better: it is exact, it is free, and it cannot be
misunderstood.

Everything below applies to projects without a repository.

### A deploy fired straight after a push builds the previous commit

Seen repeatedly. `deploy_project` called right after `git push` returns a new
deployment id, the site starts serving it, and the bundle is still built from
the commit before. The change looks like it failed, and the hunt for a bug
that does not exist begins.

**A changed deployment id proves nothing.** Verify the artefact:

```bash
curl -s --compressed <page> | grep -ao '/assets/[A-Za-z0-9_-]*\.js' | sort -u
curl -s --compressed <site><chunk> | grep -c "<a string only the new code has>"
```

A changed chunk hash is the reliable signal. Give the push twenty seconds
before deploying. If the artefact is stale, deploy again rather than wait: the
second one usually picks it up.

Check the project's reported latest commit before deploying, too. It has
lagged for twenty minutes through four deploys while the repository already
had the commit; an empty commit pushed on top re-fired the sync within a
minute.

For a component that mounts lazily, the chunk is not referenced in the page
HTML at all, so grepping the server-rendered markup will never find it. Read
the rendered element's attribute in the browser instead.

## You write the prompt. You never send it.

Write it, save it in the project, say it is ready, and stop. **Pressing enter
belongs to the user**, every single time.

This holds even when an MCP connector makes sending technically possible.
`send_message` is for reading the project and for the one case where the user
says, in that same session, "upload it and send it". Nothing weaker counts: not
their approval of the work itself, not an obvious one-line fix, not the fact
that they already approved a near-identical prompt a minute ago. If you are
unsure whether you were told to send, you were not.

Two reasons, both real. The prompt changes a live client site, and a prompt
that goes out before the user has read it cannot be called back. And the
credits are theirs, so the moment they are spent is theirs to choose.

This was already the rule here and it was broken once, by using the connector
to send two prompts that had been approved as *work* but not as *sending*.
Approval of the change is not approval to press enter.

## Before you write the prompt

**Read the code through the Lovable MCP first.** Reading is free. Never describe
a change from memory or from the rendered page. Open the actual file and quote
the current code in the prompt. Half the wasted credits come from a prompt that
describes a file wrongly.

Save every prompt as a file in the project's `lovable-prompts/` folder, numbered
in order. The user pastes them one at a time and the numbering is the history.

## The shape of a good prompt

1. **One concern.** Bugs or structure, never both. Say the rest follows in a
   separate prompt.
2. **Quote the current code** and the exact replacement. Not "update the hero".
   Show the block.
3. **Name what must not change**, by file and by component. Lovable will
   otherwise tidy adjacent code.
4. **Give the acceptance check:** the specific thing that proves it worked.
5. **End with the stop instruction.**

```
Make the change and stop. Do not run tests or curl commands. Do not poll the
backend. Do not write a report.

If this cannot be done as described, stop and say so in one sentence.
```

That block matters. Without it the agent will verify, poll, retry and write a
summary, all on your credits, and the verification is not even trustworthy.

## Verify it yourself afterwards

**Lovable saying "done" is a claim, not a fact.** Check from outside:

- `curl` the live page and read the raw HTML, with JavaScript never executed
- open it in a browser at 390 and 1440 and look
- check the build hash changed, not that the deploy reported success

A stale cache has twice made a landed fix look like it did not land. Check the
hash first.

## Known blockers

| Thing | What happens |
|---|---|
| Plan approval | The agent pauses for a plan the **user** must click. A sent prompt can sit waiting indefinitely and look like silence. Tell the user when this is likely. |
| Build steps that overwrite output | A build plugin was rewriting `public/sitemap.xml` on every build, so source edits never appeared. Look for one before concluding a fix did not publish. |
| Static-file handler ordering | A file served at the exact path answers before the route does, so the "correct" generated file is never reached. |
| First navigation away from a dynamic route throwing | Arriving is fine, clicking away throws. A pasted URL works and a click does not, because a fresh load only hydrates. |

## The security prompt is a separate prompt

A site an AI built gets the data layer wrong by default, not by accident: row
level security left off, `select('*')` on a customers table, a secret key in a
`VITE_` variable, an edge function that never checks who is calling it.
`web-build-standards` section 6 carries the rules, the prompt to send with a new
build, and a two-phase audit prompt for a project that was already built this
way. Phase one is read-only, so it costs almost nothing and changes nothing.

Send it as its own prompt rather than folding it into a build prompt, for the
usual reason: one concern per prompt, so the answer to "did it do this" is
separable. And because this is security, the rule in **Verify it yourself
afterwards** below is not optional here. Run `exposure.js` against the live URL
after the prompt lands. It asks, with no login, which of the site's own tables
answer a request carrying only the key the site publishes in every page. Where
that disagrees with what the agent reported, the outside measurement is the one
to believe.

## The production prompt is a separate prompt too

Never send a builder a list of thirty "make it production ready" items. It will
do them, and a five page site ends up with a cache, a queue and a retry layer it
has no use for. `production-ready` works out which ones this project needs, and
carries a read-only first prompt and a second that names the files.

## Scope lines that have earned their place

Copy these into prompts when they apply:

- Do not change slug, published date, published at, or status on any row.
- Do not touch the enquiry form, its server handler, or the CRM submission.
- Do not add any redirecting URL to the sitemap.
- Only write the fields that are passed. A missing field must never be nulled.
- Do not break the existing block handling: tables, blockquotes, headings and
  lists already render correctly and must continue to.
- Everything confirmed working in the earlier prompts must not regress.

## Building a whole site: stage it

A full site is not one prompt. Write a numbered sequence, each one pasted after
the previous has finished and its preview has been checked. The sequence that
worked:

| Step | What |
|---|---|
| 1 | Foundation: stack, design tokens, typography, spacing, buttons, header, footer, reusable CTA band and section heading, routing with placeholder pages. **Build no page content yet.** |
| 2 | Images, with the rules from `ai-image-direction` |
| 3-8 | One page per step, in order |
| 9 | Final QA and polish: responsive, SEO, performance, accessibility, 404, motion, content audit |

Rules that make it work:

- **Every step is self-contained.** All the copy lives inside the prompt. The
  user never has to supply content separately or paste two things at once.
- **Upload brand assets before step 1** and name them in the prompt, so the
  logo and favicon are never generated.
- Put the design tokens in step 1 as literal values: hex codes with what each
  one is for, type sizes for desktop and mobile, section padding, container
  width, button padding and radius. Vague direction produces a generic site.
- Carry a short **non-negotiables block** in step 1 that applies to the whole
  project: one h1 per page, semantic HTML, no horizontal scroll at 375/768/
  1024/1440, alt text on every image, visible focus rings, WCAG AA,
  `prefers-reduced-motion` respected.
- State the feeling in one line. "A boutique advisory firm that charges well and
  does not need to shout. Restraint is the brief. When unsure, remove something
  rather than add something." That line does more work than a page of adjectives.
- End the sequence with a **content audit** (see `client-content-audit`) listing
  what must not exist: invented statistics, testimonials nobody supplied, fake
  contact details, lorem ipsum.

For round two, after client feedback, number the prompts again and keep them
equally narrow: one fix, one article, one page per prompt.

## Cost discipline

- Read free, write once. Never send a prompt to "have a look".
- Batch related small edits into one narrow prompt rather than five.
- If the change is data, not code, do it through the project's MCP or the
  database directly instead of spending a credit.
- When the user is out of credits, write the prompt to a file and tell them it
  is ready to paste rather than sending it.
