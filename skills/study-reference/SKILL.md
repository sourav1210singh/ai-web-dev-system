---
name: study-reference
description: Measure a reference page instead of guessing at it. Type scale, colour, spacing, radii, shadows, container width, section rhythm, every transition and animation with its real duration and easing, what changes on hover, what animates in on scroll and how far it travels. Use when a client sends a site they like, when working from a bought template, when matching a competitor's standard, or before rebuilding any page whose look matters. Triggers on "reference", "template", "iske jaisa banao", "same as this site", "animation chahiye", "competitor", "inspiration", "aise dikhna chahiye".
---

# Measure the reference, do not eyeball it

"Make it like this site" produces something a bit like that site. Close
spacing, nearly the right weight, animation that feels heavy because it runs
at 1000ms where the reference ran at 450ms with a different easing curve. All
of it is invisible in a side-by-side description and obvious to the client.

Everything that makes a reference feel the way it does is a number, and all of
those numbers can be read straight off the rendered page.

```bash
node "${CLAUDE_SKILL_DIR}/../study-reference/study.js" <url> --out <project>\.claude-context\reference
```

Writes `spec.md`, `spec.json`, **`DESIGN.md`** and a screenshot per width.
Default widths are 390 and 1440.

### DESIGN.md is the one to hand to an agent

`spec.md` is for a person. `DESIGN.md` is the format coding agents read -
Google Stitch's convention, and what the published brand design systems are
being written in. It carries the tokens as machine-readable front matter and
the reasoning underneath, so an agent building a second page produces something
that matches the first instead of inventing a new system each time.

Drop it in the project root and point the agent at it. To rebuild it from a
study taken earlier, without opening a browser again:

```bash
node "${CLAUDE_SKILL_DIR}/../study-reference/designmd.js" <out>\spec.json --name "Client"
```

It describes the **widest** viewport that was studied, because a phone view has
a compressed type scale and a stacked layout and describes the breakpoint
rather than the design. The width it used is named at the top of the file.

**It never invents.** Component padding, heights, hover, focus, disabled and
dark mode are not measured, and the file says so under "Not measured" instead
of filling them with plausible values. Those are yours to supply from the real
design. A design document that guesses is worse than a short one, because the
next person builds on it.

## When there is no reference yet

This skill assumes somebody handed you a site to match. Often nobody has, and
that is where a build goes generic: every value defensible, nothing memorable,
because nothing set a standard.

**Do not start building. Go and find three to five references first** and settle
one direction. If the user is choosing with you, show them. If the request was
one line and a link, choose yourself, say it in two lines and go on: waiting on
somebody who has already said all they are going to say is how this step gets
skipped. `web-build-standards/design-first.md` has the whole procedure. Where to look, what each source costs, which
ones a browser can open and which ones refuse a fetch, and the licence on every
component library worth shipping, are all in **`ui-sources.md`** beside this
file. Two of those sources answer to an agent directly and need no account.

Then come back here and measure the one that was chosen.

## Use it only where you are entitled to

It records a spec. It does not copy markup, CSS, images or fonts, and neither
should you. A bought template licensed to the client is fair game. A
competitor's site is fair for *standards* (how fast their page feels, what
their type scale is), not for lifting their design. Fonts are licensed
separately from everything else; check before using the same family.

## What you get

**Tokens:** type scale per role with family, size, line height, weight and
tracking; colour palette normalised to hex, because modern stylesheets compute
to `oklab()` which nobody can build from; radii; shadows; borders; gradients;
flex and grid gaps; section padding; content width.

**Rhythm:** section heights as a multiple of the viewport, their padding and
their headings. If the page has no `<section>` markup the table says *do not
trust this table* and tells you to read the rhythm off the screenshot. Believe
it when it says that.

**Motion:** every transition and animation with its property, duration,
easing and delay, with the keyframes. Then the measured behaviour: how many
elements animate in on scroll, the typical duration and easing, the median
distance they travel, and what actually changes on hover with the before and
after values.

**The cookie wall:** the dialog is declined before anything is measured, and
again just before the screenshot, because a consent script can put its wall up
six seconds after load and the first run of this tool photographed five walls
instead of five pages. Where a site offers no reachable refuse button, the
consent elements are removed and the page's scroll restored, which accepts
nothing and sets no tracking cookie. Either way the spec says in one line what
happened, so a number measured from behind a wall is never passed off as a
number measured from the page.

**Reduced motion:** the page is loaded a second time with
`prefers-reduced-motion: reduce` and the elements carrying motion are counted
both times. A reference that does not switch its motion off is common; the
report says so, and you do not copy that.

## Then build, then measure your own

The loop that makes this worth running:

1. Study the reference.
2. Round the numbers to a scale of your own. 23px of padding in a reference is
   24px in a system. Keep the ratios, not the accidents.
3. Build.
4. **Run the same script on your own build** and put the two specs side by
   side. That is numbers against numbers, which is the only comparison that
   settles an argument about whether it matches.
5. Then look at both screenshots, because a page can match every number and
   still read wrong. See `verify-before-claiming`.

## What it cannot do

- It measures what rendered at that width at that moment. A carousel caught
  mid-slide, an A/B variant, a dialog that is not a cookie dialog: all possible.
  Look at the screenshot before trusting the numbers. The one wall it clears by
  itself is the cookie dialog, and it says so when it did.
- It cannot tell you *why* a choice was made, or which parts are good.
- Motion that only fires on a click, a drag or a form step is not probed. For
  those, drive the page in the browser and watch.
- A page behind a login has to be captured a different way.

## Writing the build prompt from it

Give the agent the numbers, not the URL. "Hero h1 at clamp between 40 and
96px, weight 700, tracking -2%, line height 1.0; sections 96px top and bottom;
cards 12px radius with a 0 8px 24px shadow at 12% black; reveal on scroll at
600ms cubic-bezier(0.4, 0, 0.2, 1) with 40px of travel, disabled under
prefers-reduced-motion." That prompt produces the same page twice. "Make it
like example.com" does not.
