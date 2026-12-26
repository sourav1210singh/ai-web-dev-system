---
name: web-build-standards
description: The house defaults for every website built or changed here, with Lenis smooth scroll, motion, small-phone fixes, a hero that fits the screen, sections built from measured references, no AI-tell styling, SEO basics, forms that submit, and the security rules AI builders miss, such as row level security and no secret key in the browser. Ships a tested scaffold and the prompts for an AI builder. Use when given a link to redo, even in one line, and on any new page, section or redesign. Triggers on "website banao", "page banao", "landing page", "redesign", "section add karo", "footer", "footer banao", "footer design", "reference site", "iske jaisa section", "flat lag raha hai", "animation nahi hai", "build a site", "scaffold", "naya site shuru karo", "starter", "secure website banao", "AI se data na nikle", "code inject na kar sake", "hack na ho", "confidential data", "RLS", "lovable site secure karo", "redevelop", "revamp", "naya look", or any request that produces front-end output.
---

# House build standards

## A link and one line is a whole job

"Redevelop this website" and a URL is the usual request, and it asks for a
finished site: designed, built, checked. Not a first version with the rest
offered afterwards. Do all of it in the one go:

1. Read every page of the old site, and keep its facts, words and photographs.
2. **Design before code.** Follow **`design-first.md`** beside this file: find
   and measure three references yourself, then write `direction.md` with one
   direction, a layout for each section and the one thing people will remember.
3. Build every page from that file.
4. Measure the look with `study.js` and `look.js` until there is no major, open
   the full-page screenshots, name the five weakest things, fix them, repeat.
5. Words and `origin.py`, SEO and launch files, `responsive-qa`,
   `security-pass`, `production-ready` where there is source, the form.
6. Hand over with what was checked, what it found, and what is still owed.

The live site is not touched. Build beside it, in the project folder, and say
which route would ship it. In a plugin install a hook holds the reply until the
proof files exist; without the hook the list is yours to keep.

The tools are in the folders beside this one. Where `design-first.md` says
`<study-reference>`, that is `${CLAUDE_SKILL_DIR}/../study-reference`, and the
same for the others.

## A route file is not private to its route

In TanStack Start a route splits into a lazy component chunk and a shared part
holding the loader, the head and anything evaluated at module scope. Every
shared part lands in the entry chunk that all visitors download, because the
generated route tree imports all of them.

So a top-level import in one route file is paid for by someone reading a
different page. On one build the entry chunk was 293 KB gzipped and a third of
it belonged to three pages: a whole database client pulled in by generated
middleware the app never used, and a page's content file sitting next to a
head helper. Moving the helper and awaiting the client inside each function
took it to 184 KB.

Do not guess which import is costing you; guessing wasted two builds there.
Add a throwaway Rollup plugin to the Vite config, group each chunk's modules
by package or source path, sum the rendered lengths and print the top thirty.
Append to the report rather than overwrite it, because the plugin runs once
per build environment. Delete it before committing.

Every one of these exists because it was asked for on a real project, usually
more than once. Apply them by default. If one does not fit, say which and why
rather than skipping it silently.

## Pick the references before you write anything

The standards below stop a page being wrong. They do not make it good. A build
that meets every one of them and was designed from nobody's example comes out
generically correct and forgettable, and that is the usual complaint about a
site built this way.

So the first step of any new site, page or redesign is not code:

1. Open three to five real references. `study-reference/ui-sources.md` lists
   where, what each costs, which ones refuse a scraper, and the licence on
   every component library worth shipping. Two sources answer to an agent
   directly with no account.
2. Choose **one** direction. Where the user has named a taste or is choosing
   with you, it is their call. On a one-line request it is yours: say it in two
   lines and go on.
3. Measure it with `study.js`, which writes `DESIGN.md`.
4. Hand that file to the scaffold below with `--design`.

Skipping to step 4 with no reference is how a page ends up defensible and dull.

## Start from the scaffold for the wiring, never for the design

The page it writes is three plain sections with no picture and no typeface of
its own. That is on purpose, so it can carry any design, and it means the body
is there to be replaced. Shipped as it is, `look.js` calls it a skeleton.

```bash
python "${CLAUDE_SKILL_DIR}/../web-build-standards/scaffold.py" \
  <out-dir> --name "Business Name" --domain example.com [--design <DESIGN.md>]
```

Everything else in this system measures. This builds, and it exists because the
gap was countable: thirteen tools that check a page against these standards and
nothing that produced a page meeting them, so every default below had to be
reapplied by hand on every build and the expensive ones were the ones quietly
skipped.

It writes plain HTML, which is the one output every route can start from and
the only one the gates can run against without a build step. Port it to React
or into a child theme from there.

**What makes it more than a template is the test beside it.** `scaffoldtest.py`
generates a site, serves it, and runs the real passes - `seo.js`, `a11y.js`,
`security.js` - against the output, which must report **no blockers**. If a
standard changes and the scaffold stops meeting it, that test fails. It has
already earned its keep twice: it caught a `nap-no-address` finding against the
scaffold's own structured data, and it found a false positive in `seo.js` where
a two-word H1 could never match the first three words of a longer title that
opened with exactly those words.

With `--design`, tokens come from a `DESIGN.md` written by `study-reference`,
which closes the loop: measure a real page, write the tokens, build with them,
then measure the result.

**Two findings it ships with on purpose**, both minor and both honest:

- **Thin content.** A scaffold has no copy. `client-content-audit` is the skill
  for getting that from the client, and publishing a skeleton is the thing it
  exists to prevent.
- **A placeholder figure.** Every number on the page reads `PLACEHOLDER`,
  because an invented figure is the fastest way to lose a project. The README
  it writes lists replacing them as step one.

The phone number it ships is `0113 496 0000`, inside Ofcom's range reserved for
documentation, so it can never reach a real person. `telephone` and `address`
are deliberately **absent** from the JSON-LD: a phone with no postal address is
reported by `seo.js`, and a placeholder address is read by a validator as the
real thing, so both go in together once the client has confirmed them.

---

## 1. The page must not feel flat

The exact complaint, 2026-10-06: *"tumne jo banaya h wo website flat lag raha h
koi animation nahi and scroll karne pe glide kare like lenis ka use karo."*

**Smooth scroll: Lenis.** On any React/Next/Lovable build, add Lenis at the
root so the page glides instead of jumping.

```bash
npm i lenis
```

Mount it once in a client component at the layout root, start a RAF loop, and
destroy on unmount.

**Three gotchas that have already cost time:**

| Gotcha | What happens |
|---|---|
| `scroll-behavior: smooth` in your CSS | Fights Lenis and makes scrolling feel broken. **Remove it** from `globals.css` wherever Lenis is used. |
| Testing by jumping in dev-tools | Bypasses Lenis entirely, so it looks like it is not working. **Scroll with the mouse wheel** to test. |
| Anchor links | Native `#hash` jumps skip Lenis. Route them through `lenis.scrollTo(target)`. |

**Motion.** A static page reads as AI-made. Add, at minimum:

- Section reveal on scroll: fade + 16-24px rise, 500-700ms, a soft ease such as
  `cubic-bezier(0.16, 1, 0.3, 1)`, staggered 60-100ms between siblings.
- Hover on anything clickable: a lift of 4-8px, or a scale of 1.02-1.03, plus a
  shadow change. 150-250ms.
- Image hover: a slow zoom to 1.05 inside `overflow:hidden`.

Use `framer-motion` / `motion` for React, or an IntersectionObserver with CSS
transitions for plain HTML and WordPress.

**Always respect `prefers-reduced-motion`.** Wrap reveals and parallax in
`@media (prefers-reduced-motion: no-preference)` and disable Lenis when the user
asks for reduced motion. Skipping this is an accessibility failure, not a style
choice.

**Sticky header.** A header that reacts to scroll was asked for repeatedly, for
example *"scroll karne pe pill shape me ho jaye, centre me ho jaye"*: full-width
and flush at the top, then on scroll it pulls into a centred rounded pill with a
max width and a blurred background. Transition the width, radius, padding and
background, not `position`.

### Patterns worth copying, measured

Six sites were handed over as examples of good work. All five that are live were
opened on 21 December 2026 at 390px and 1440px with `study.js`, cookie dialogs
declined first, and every number below is off those pages. They are not a style
to copy; they are the range a careful site sits in, and the answer when a client
asks why a heading is that size.

`node skills/study-reference/study.js <url> --out <dir>` produces the same
report for any reference a client sends. Do that rather than guessing, and
rather than trusting a screenshot.

**Type: the headline roughly doubles from phone to desktop, and no more.**

| Site | h1 at 390 | h1 at 1440 | Ratio | Body at 1440 | Families |
|---|---|---|---|---|---|
| deltacafes.com | 42px | 77.3px | 1.84 | 16px | 2 |
| zenarate.com | 32px | 64px | 2.00 | 16px | 4 |
| auar.io | 39.7px | 88px | 2.22 | 14px | 1 |
| agencyhabitat.com | 37px | 70px | 1.89 | 18px | 2 |

Four sites, four different designers, and the ratio sits between 1.84 and 2.22.
A hero that is 36px on a phone and 120px on a laptop is not bold, it is
unbuilt: nobody checked the phone. Body copy stays between 14px and 18px at
1440 on all of them. Two type families is the norm, a display face and a
grotesque; auar.io ships one and loses nothing.

**Rhythm: sections are shorter than people think.**

Between 7 and 13 sections per page. Most are 0.3 to 1.2 times the viewport
height; the full-height ones are the hero and the closing call to action, not
the middle. The exceptions are deliberate: zenarate.com has one 4.13x section,
which is the pinned scroll sequence, and deltacafes.com one at 2.15x, which is
an interactive quiz. Section padding at 1440 runs 50px to 166px top, and
collapses to 24px to 135px at 390.

**Shape: one radius family per site, used everywhere.**

auar.io uses 3px and nothing else. agencyhabitat.com uses a full pill (9999px)
for buttons and 20px for cards. zenarate.com runs 8/16/20/80/200px. The rule is
not which number, it is that a page using four unrelated radii looks assembled
rather than designed.

**Motion: short, few, and consistent.**

Interface transitions measured at 0.2s to 0.675s. Scroll reveals, where they
exist, are 1s and travel 35px to 50px on auar.io, which is the one that reads
best. The easings in use are real curves, not `ease`:
`cubic-bezier(0.77, 0, 0.175, 1)`, `cubic-bezier(0.19, 1, 0.22, 1)`,
`cubic-bezier(0.215, 0.61, 0.355, 1)`, and one overshoot,
`cubic-bezier(0.34, 1.56, 0.64, 1)`, used only on a small element.

How much actually animates in on scroll, measured below the fold: 1 element of
400 on deltacafes, 6 of 143 on normalisboring, 8 of 367 on agencyhabitat, 36 of
400 on auar, 40 of 400 on zenarate. Between a quarter of a percent and ten
percent. A page where everything rises into view is a page nobody measured.

**Pinned panels and blurred bars, with the numbers.**

- deltacafes.com: a 900px sticky panel (exactly 100vh) and a fixed bar at
  `backdrop-filter: blur(24px)` over `rgba(110, 110, 110, 0.65)`.
- agencyhabitat.com: a sticky 90px header and a fixed panel at `blur(20px)` over
  `rgba(134, 75, 88, 0.6)`, which is its own maroon at 60 percent rather than
  grey.
- zenarate.com: a fixed 98px nav, a sticky 684px panel and a sticky 900px
  section, which is the pinned sequence.
- auar.io: a fixed 56px header that does not change on scroll at all.

The blur tint is always the page's own colour, never neutral grey. That is the
difference between frosted and dirty.

**Hover, where anything happens at all.**

auar.io fades a link to 60 percent opacity over 0.25s. agencyhabitat.com gives
a nav item a solid background and a scale of 1.015 by 0.983, a squash rather
than a lift, over 0.2s. On the other three nothing measurable changes on a
link, because their hover work is on cards and media instead.

**Images: the half nobody looks at.**

deltacafes ships 144 images, 143 with `srcset` and none lazy. zenarate ships
135 with 134 lazy but only 41 with `srcset`. auar ships 52, 46 with `srcset`,
47 lazy. agencyhabitat ships 7, because its page is SVG and type.
normalisboring ships 29 with neither `srcset` nor lazy loading, and it is the
heaviest page of the five for what it shows. Ship both: `srcset` for the size,
`loading="lazy"` for everything below the fold, and never lazy-load the hero.

**What none of them do, so do not copy it.**

All five keep every transition and animation running under
`prefers-reduced-motion: reduce`. Measured both ways: the counts are identical
on four of them and within three elements on the fifth. It is the most common
accessibility failure on good-looking sites, and it is one media query.

**A process drawn as a line figure.** Where a page has to explain how something
works, a single line drawing that comes apart in steps does it better than three
icon cards, and it is not a stock picture. Worth it for a product or a method
with parts. Not for a trade, where a photograph of the real job wins. The rules
that keep it from looking like decoration:

- One stroke colour and one accent. The accent marks the part being talked
  about and nothing else, and there are no fills, glows or shadows.
- No words inside the drawing. The step names sit beside it as real text.
- It is composed at rest, because the still frame is what most people see.
- The hover area is where the part started, not where it has moved to. Get this
  wrong and it flickers as the part slides out from under the pointer.
- Parts move outward from the one touched, 30 to 60ms apart.
- It stops when off screen, and under reduced motion it shows the final state.

[Hairline](https://github.com/lucasmarkes/hairline) (MIT, npm
`@lucasmarkes/hairline`) ships 33 of these for React or plain DOM, and the rules
above are drawn from the ten it publishes.

### The footer

**The footer is the last thing anyone sees, so it gets built, not dropped in.**
Six footers worth copying, every number below measured on 21 December 2026 at
1440x900 with the system's own browser, not read off a screenshot.

| Pattern | Measured on | What it actually is |
|---|---|---|
| Frosted glass | deltacafes.com/en | A panel with `backdrop-filter: blur(12px)`, background `rgba(20, 14, 7, 0.4)` and `border-radius: 8px`, 1397px wide in a 1440px window, laid over a `position: sticky` panel that is exactly 100vh and holds the photograph. |
| Stretching letters | normalisboring.es | The name at display size, glyphs stretched vertically and deliberately cropped by the viewport. Each character is its own element with its own transform. The footer section is 1396px tall. |
| Background reveal | zenarate.com | The closing CTA section is `position: sticky` and exactly 100vh, so it stays put while the footer rises over it. |
| Parallax | zenarate.com | Inside that pinned section the image carries its own translate, 32px on the section against 5px on the image, so it drifts slower than the page. |
| Staircase | auar.io | The closing line is split into one span per word, and the footer takes an `inview` class when it enters, so the words rise in sequence instead of together. |
| Hover photos | agencyhabitat.com | Every letter of the wordmark is a slot with a clip path and a hidden image. Hovering a letter swaps it for a photograph of the same width. Confirmed by hovering one and looking at the result. |

**How each is built.**

- *Frosted glass.* One element, not three: `backdrop-filter: blur(12px)` plus a
  tinted background around 40 percent opacity. Without the tint the text fails
  contrast the moment the photo behind it is light. Give the panel a radius and
  inset it 20-24px so the sharp photograph still shows along the edges, which is
  what makes it read as glass rather than as a grey box.
- *Stretching letters.* `font-size: clamp(5rem, 22vw, 20rem)` with
  `line-height: 0.8`, and `transform: scaleY()` only if the typeface has no
  width axis. Crop with `overflow: clip` on the footer itself, never on `body`.
- *Background reveal.* The panel is `position: sticky; top: 0; height: 100vh`
  and the footer that follows it has a higher `z-index` and an opaque
  background. No scroll listener, no library.
- *Parallax.* Move the inner image by a fraction of the scroll, 0.1 to 0.2, with
  `transform: translate3d`. Anything larger reads as a bug on a laptop trackpad.
- *Staircase.* Split per word, not per character, for a sentence; per character
  only for a single word. Reveal with an IntersectionObserver that adds one
  class, and stagger with `transition-delay: calc(var(--i) * 60ms)`.
- *Hover photos.* The letter is a mask, the photo sits behind it, and the slot
  keeps the letter's width so nothing reflows on hover. Preload the images or
  the first hover shows an empty hole.

**The rules none of these override.**

- A footer is navigation before it is a poster. Every link is real text in the
  DOM, reachable by keyboard and readable by a crawler. A phone number, an
  address or an email inside an image or an SVG path does not count as present.
- Wrap all of it in `@media (prefers-reduced-motion: no-preference)`. A pinned
  panel and a parallax drift are exactly what that setting exists for.
- None of these ship to a phone unchanged. Hover photos have no hover, a 100vh
  pinned panel eats a small screen, and display letters overflow. Build the
  plain stacked footer first and add the effect at the breakpoint where it fits.
- `backdrop-filter` is expensive. One blurred element, not a blurred element per
  column, and never blur something that is 100vh and moving.
- The legal row is the one that ends up on top of a photograph. Measure its
  contrast, 4.5:1, rather than trusting it.
- Check it the way the rest of this file is checked: `rqa.js` at 390 and 1440,
  then open the pictures and look at them. Then tab into the footer and confirm
  every link takes visible focus.

---

## 2. Responsive is a hard requirement, not a pass

The rule is: **open it at 320px and 360px and nothing may be wider than the
screen.** 360px is the most common Android width and it is where the bugs are.

Run the QA before claiming anything. See the `responsive-qa` skill.

**The overflow fixes that solved this on a live site** (measured at 320 and
360px, desktop unchanged). Start from these, then re-measure:

```css
/* grid and flex children refuse to shrink below their content without this */
.grid > *, .flex-row > * { min-width: 0; }

/* long unbroken words and headings */
h1, h2, h3 { overflow-wrap: break-word; }
@media (max-width: 480px) { h1, h2, h3 { hyphens: auto; } }

/* label/value rows that cannot wrap */
.row { flex-wrap: wrap; }
.row b, .row a { overflow-wrap: anywhere; }

/* two up instead of four on a phone */
.stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }

/* long button text pushing the second button off screen */
.hero-cta .btn { white-space: normal; text-align: center; justify-content: center; }
```

`min-width: 0` on grid/flex children fixes more overflow than anything else.
Reach for it first.

**Hero must fit the first screen.** Standing rule on every landing page: the
whole hero (heading, copy, CTAs, form button) visible with no scrolling, on
any device.

```css
.hero { min-height: calc(100vh - var(--header-h));
        min-height: calc(100svh - var(--header-h)); }
```

`svh` matters: on mobile browsers `vh` includes the address bar, so `100vh`
alone pushes the CTA under it. On short laptops (max-height ~900px) compress the
padding rather than letting the hero grow.

Also: tap targets 44x44 minimum, body text never below 14px on mobile (12px is
the absolute floor), and test a real 320px width, not just the dev-tools preset.

---

## 3. It must not read or look AI-made

A client once called a mockup *"designed by AI"* and the project was nearly
lost. That is the bar.

**Punctuation.** No em dash (—, `&#8212;`, U+2014) and no en dash (–, `&#8211;`)
anywhere in client-facing copy. This has been asked for on 12 projects.

> **Gotcha:** dashes are often stored as the HTML entity `&#8212;`, so searching
> for the literal character finds nothing. Search for both the character and the
> entity, in the database as well as the source.

Replace with a comma, a colon, a full stop or a rewritten sentence, not with a
hyphen surrounded by spaces, which is its own tell.

**Other tells to avoid:** emoji in body copy, "startup gradient" purple-to-blue
washes, playful 3D illustrations, "Unlock/Supercharge/Elevate your..." headlines,
three-column feature grids with generic icons, and stock photos that are
obviously AI-rendered.

**Facts.** Never invent company history, founding dates, certifications, licence
numbers, team names or review counts. A mockup once carried an invented history
and a competitor's ownership model. Put a clearly marked placeholder and ask,
every time.

**Whose words these are.** A model writing copy is a model that read the web,
and it will sometimes hand back a sentence the web already has. The visitor does
not care how it happened: the page reads as someone else's, and it can be taken
down, outranked or complained about. So every page this system writes is checked
before it is called done:

```
python ../copy-standards/origin.py <site-dir-or-url> --out qa/origin
```

Rebuilding an existing client site is the exception, and it is the normal case.
The new pages are meant to carry the old pages' words. Pass the old site and
everything reachable through it is set aside before anything is judged:

```
python ../copy-standards/origin.py <new-site> --source <old-site-or-url> --out qa/origin
```

`fix-job` passes the job's `old_url` for you, so a job opened with `--old-url`
gets that exemption with nothing extra to remember. Run a rebuild without it and
the report says so in its opening lines, because otherwise the client's own copy
is read back to them as taken from someone else. The rule and the exit codes are
in copy-standards. Exit 2 means the check did not happen, which is not the same
as nothing being wrong.

**Say this to the builder, in the copy instructions.** It does not replace the
check, because a prompt is a claim until something measures it, but it is what
stops most of it happening in the first place:

> Write the body copy for this site yourself, from the brief and the facts I
> have given you. Do not reuse sentences from other companies' websites, from
> the reference sites, or from anything you have read. Where a fact is missing,
> write a clearly marked placeholder and tell me. If you have carried any
> wording over from material I supplied, say which page it came from.

### The structural tells, which are harder to spot than the words

These come from reading how real brand design systems are written down. They
are what separates a page built from a system from a page assembled section by
section.

**One system, stated in tokens, referenced everywhere.** A component gets
`{colors.primary}` and `{spacing.lg}`, never `#ff385c` and `24px`. The
hard-coded one is the component that gets missed when the palette changes, and
a page where three buttons are three slightly different reds is the giveaway.

**Six to eight font sizes, not fourteen.** A scale a person can hold in their
head is small. Count the distinct sizes on a finished page; if it is into
double figures, that is drift, not design.

**Display weights stay modest, and there is one loud moment.** Strong systems
let photography and whitespace carry hierarchy and keep headings quieter than
instinct says. Airbnb's homepage h1 is 28px; the single loud thing on the whole
site is the 64px rating number, because a rating is the one number people are
looking for. Pick the one thing on the page that deserves to shout, and let
nothing else compete with it.

**Flat by default. One shadow tier, not a ladder.** In a system worth copying,
most surfaces carry no shadow at all and there is a single shadow definition
for the few that lift. Depth comes from surface colour, spacing and rounded
clipping. A drop shadow on every card is the single fastest way to make a page
read as generated.

**State the base unit and stay on it.** 4px with a 2px micro-step, or 8px. A
scale on a 4px base and one on an 8px base look identical in a screenshot and
produce different components, so write it down rather than leaving it to be
inferred.

**Section padding has a normal range.** Roughly 64px vertical for a dense,
card-heavy page; 80-96px for marketing. Far outside that in either direction is
a decision to make deliberately, not by accident.

**When the brand font is not licensed for this build**, name the substitute in
writing and say what was adjusted to match, usually the closest open-source
face plus a small line-height correction. Leaving it unsaid means the next
person picks a different one and the site drifts between pages.

`study-reference` measures all of this off a real page and writes it out as a
`DESIGN.md` that can be handed straight to an agent.

### The default page, and how to rebuild one

Ask a model for a landing page and give it no direction, and it writes the same
one each time: dark ground, violet glow, a small pill saying "The future of
something", a centred headline with its second line in a gradient, one pill
button, and three equal cards with an icon each. The product changes and the
page does not, so a visitor who has seen three of them knows what they are
looking at.

**No single part of that is wrong.** Good sites centre a hero. Good sites put a
label over a heading. What gives the page away is all of it arriving together,
so `look.js` reports each one as minor and only calls it major at three:

| Signal | What to do instead |
|---|---|
| Gradient-filled text | One solid colour. Size does the work |
| A framework's stock violet on the buttons | A colour mixed for this client. The check matches the exact swatch, so a client whose brand is violet is not punished |
| Coloured glow, a shadow with no direction | A lift with an offset, or nothing |
| A small label above most headings | Keep one if it says something the heading does not. Delete the line and read the page: if nothing was lost, it was decoration |
| A row of equal icon cards | Vary the widths, lead with the one that matters, or set them as a list |
| Emoji as icons | One line icon set, or none |
| Everything in the hero on one centre line | Break one thing off it, or let a real picture of the product carry the screen |

**The opposite failure is the plain page**, and it is the one people describe
as "simple, nothing special". Nothing on it is wrong, because there is nothing
on it. `look.js` counts these on a front page, and three together is a major:

| Signal | Careful sites, measured | The starter page |
|---|---|---|
| Picture on the first screen | 41 to 100 percent of it | 0 |
| Picture over the whole page | 24 to 87 percent | 0 |
| A typeface that was chosen | always | system fallback |
| Largest heading at 1440 | 44 to 88px | 40px |
| Length | 6.5 to 13 screens | 1.4 |
| Background colours | usually 2 to 4 | 1 |

Measured on 26 December 2026 on auar.io, deltacafes.com, zenarate.com,
agencyhabitat.com and linear.app. The limits in the tool sit well below these,
so a quiet page passes. The answer to a major here is a design,
`design-first.md` step 3, not a photograph dropped into the hero.

**Swapping the violet for cream and a serif is not the fix.** Cream paper, a
high-contrast serif and a terracotta accent is the second most recognised
generated look, and it is where a model goes when told to avoid the first.

**Decide first, then rebuild in this order.** Write five lines before touching
anything: what the product does and for whom, two or three words for its
character, the real place or material it belongs to, the one or two moments that
get the colour and the detail, and one small detail only this business would
have. "Clean", "modern", "sleek" and "premium" are not allowed as the words,
because they describe every template. Show those lines to the user and, unless
they are choosing with you, carry on:

1. **Spacing**, because everything reads differently once the rhythm is right
2. **Colour**
3. **Icons**
4. **Copy**, before type and layout, because the length of the headline decides
   its size and where it can sit
5. **Type**
6. **Layout**
7. **Details**: states, borders, radii, alignment
8. **Visuals**
9. **Motion**, last, because it should suit a page that already works without it

Finish one across the whole page before starting the next. Sections, facts and
their order stay as they are, which is `scope-discipline`: a restyle that also
drops a paragraph is a regression.

**The test at the end:** cover the logo. If the page could belong to a different
business, it is not finished, however clean it is.

The five lines and the nine passes are adapted from
[unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky, CC BY 4.0,
reworded and joined to this system's own rules. The signals were cross-checked
against it and against [Hallmark](https://github.com/Nutlope/hallmark) by
Together AI, MIT. The counting is ours. Two of Hallmark's rules were
not taken: it refuses every small label above a heading, and by default every
drawn illustration. That is stricter than client work can be, where the brand
often arrives with both.

### Count it on your own page, do not eyeball it

Every number above was stated here and measured on nothing. Point the same
measurement at what you just built:

```bash
node "${CLAUDE_SKILL_DIR}/../study-reference/study.js" <your-url> --out <project>\.claude-context\qa\look
node "${CLAUDE_SKILL_DIR}/../web-build-standards/look.js" <project>\.claude-context\qa\look\spec.json --out <project>\.claude-context\qa\look
```

It judges the widest view and every finding quotes the rule it came from, so
it is a measurement and not an opinion: font sizes in play, shadow tiers,
whether spacing sits on a base unit, whether one thing is allowed to shout,
a purple to blue wash by hue rather than by name, the signals of the default
page and of the plain page above, section rhythm, and from section 1 whether anything reveals on scroll or responds to hover. A major
exits non-zero, so it can gate a claim.

**Two things it will not do.** It does not say the page is good. A clean run
means nothing measured here is wrong, and a person still has to look at it.
And it reads fluid type correctly rather than punishing it: `clamp()` computes
to fractional pixels, so a page obeying section 2 shows ten values where the
design has six roles, and it says so instead of calling it drift.

---

## 4. SEO is part of the build, not a later pass

Ship every page with these already in place. The full audit lives in the
`seo-complete` skill; this is the build-time minimum:

- One visible `<h1>`, and headings in order with no skipped levels
- `<title>` under ~60 characters, meta description 150-160, both unique per page
- `alt` on every content image, describing the image, never the filename.
  Decorative images get `alt=""`.
- Canonical URL, `lang` attribute, favicon, OG and Twitter image
- JSON-LD appropriate to the page: Organization or LocalBusiness, Service,
  Article, FAQPage, plus BreadcrumbList
- Internal links to the related pages, with real anchor text
- Images sized for their slot with `srcset`, `loading="lazy"` below the fold,
  and explicit `width`/`height` so the layout does not shift

On a rebuild, nothing the old page ranked for may silently disappear. Use the
`migration-parity` skill.

---

## 5. Forms have to actually submit

Forms are the most common thing to break here: 396 mentions across 18 projects.

**Never claim a form works without submitting a real test and confirming the
submission arrived:** the row in the database, the email in the inbox, the
entry in the admin. Seeing a success message is not confirmation.

Known traps already hit:

| Trap | Where |
|---|---|
| WPForms HTML pasted as static markup, the nonce is dead and submissions silently vanish | WordPress |
| reCAPTCHA token expiring before submit, giving "error trying to send your message" | any |
| Synthetic JS clicks in the WP admin that look saved but are not | WordPress |
| Replacing a page and losing the lead form that was quietly working | landing pages |

Also check: a real success state, visible validation messages, labels bound to
inputs, correct `type` and `autocomplete`, and no `required` field that cannot be
completed on mobile.

---

## 6. It must not be built as a data leak

Everything above is about how the site looks and behaves. This one is about what
it hands over, and it is the only standard here whose failure costs the client
something they cannot undo.

The worry arrives in the wrong shape, so get the shape right first. It arrives
as "put a prompt on the website so an AI cannot extract confidential data".
**A prompt on the page cannot do that**, and `security-pass` carries the long
version of why: a page is data to the model reading it, not instruction, and
anything served to a request with no login is already public to every browser
and scraper, not just to AI.

**A prompt to the builder is a different thing and it does work.** That is the
one below. It is the difference between asking the finished site to refuse and
telling the thing that writes it what to write.

### The rules, in the order they actually get broken

These are written for a React app on a hosted database, because that is what an
AI builder produces, and almost every one of them is something a prompt-built
site gets wrong by default rather than by accident.

1. **Authorisation belongs on the server, per request, per record.** A hidden
   menu item is not a control. A page that only fetches the signed-in user's
   rows is not a control either, because the next person sends the request
   themselves with somebody else's id in it. The database has to refuse it.
2. **Row level security on, with a policy, on every table, before any real data
   goes in.** The browser key is published in every page the site serves, on
   purpose, because that is how the browser talks to the data. That key is safe
   only while RLS is on. Where it is not, the key in the page is the whole
   table. This is the single most common real hole in an AI-built site.
3. **Return only the columns the page renders.** `select('*')` on a customers
   table ships the email, the phone number and the internal notes to the
   browser so a template can print the first name. An assistant reads the
   response, not the screen. Name the columns.
4. **A secret key never reaches the browser.** `service_role` and
   `sb_secret_...` live in a server environment variable or an edge function
   and nowhere else. Anything prefixed `VITE_` or `NEXT_PUBLIC_` is published
   by definition, whatever it is called.
5. **An edge function has to check who is calling it.** One that holds the
   service key and does not verify the caller's token is a public admin API
   with extra steps.
6. **Nothing a user typed is ever rendered as markup or built into a query.**
   No `dangerouslySetInnerHTML` or `innerHTML` with anything that came from a
   person, a URL, a form or a database row somebody else can write to.
   Parameterised queries only, never SQL assembled from strings. This is the
   code injection half of the worry and it is a build-time decision.
7. **Uploads are restricted and not executable.** Type and size checked on the
   server rather than in the picker, stored in a private bucket with signed
   URLs when they are not meant to be public, and served from somewhere that
   cannot run them.
8. **Ship the headers.** The scaffold already carries a real
   Content-Security-Policy, HSTS, `nosniff`, `frame-ancestors 'none'` and
   `form-action 'self'` in both `_headers` and `vercel.json`. Those turn an
   injected tag from a breach into a blocked request, so do not loosen the CSP
   to make a third-party script work without saying so.
9. **Nothing genuinely confidential goes on a public URL at all.** Not
   obscured, not unlinked, not left out of the sitemap, not behind a path that
   is hard to guess. Behind the login, with rule 1 enforcing it.

### A prompt is a claim until something measures it

This matters more than the wording of the prompt. Lovable saying "done" is a
claim, which `lovable-prompting` already says, and a security prompt is the
worst possible place to accept one. So the order is always:

1. Send the prompt.
2. Run `exposure.js` from `security-pass` against the live URL. It asks, with no
   login, which of the site's own tables answer a request carrying only the
   published key. That is the measurement the prompt was for.
3. Run `security.js` too, which catches a secret key that reached the bundle.
4. Rules 1 and 5 cannot be measured from outside, because they need two real
   accounts. `security-pass` carries the four-step procedure for the account
   owner, and the report says plainly that it was not covered.

A site that was prompted and never measured is in exactly the state it was in
before the prompt, as far as anybody knows.

### The prompt for a new build

Goes with every new site, alongside the look and SEO instructions rather than
instead of them. Paste it as its own prompt, not merged into the build prompt,
so the answer to "did it do this" is separable.

```
Security rules for this project. Apply them to every table, route, query and
upload you create from now on, including ones added in later prompts.

1. Enable row level security on every table in the public schema, and write a
   policy for each one, before any real data goes in. A table with RLS off is
   readable by anyone holding the publishable key, and that key is in every
   page this site serves.
2. Every read and write of a row that belongs to a user must be restricted by
   that user's id in a policy on the database, not only by a filter in the
   query. Assume the request will be sent by hand with someone else's id in it.
3. In every select, name the columns the page actually renders. Do not use
   select('*') on any table holding personal data.
4. The service role key and any secret key must never appear in client code or
   in any variable prefixed VITE_ or NEXT_PUBLIC_. If something needs one, put
   it in an edge function.
5. Every edge function must verify the caller's auth token and reject the
   request when it is missing or invalid, before doing anything else.
6. Never pass user-supplied text to dangerouslySetInnerHTML or innerHTML, and
   never build a SQL string from it. Use parameters.
7. For file uploads, check type and size on the server, and use a private
   bucket with signed URLs unless the files are meant to be public.
8. Do not loosen the Content-Security-Policy, and do not remove any security
   header, to make a third-party script work. Tell me instead.

Tell me in one short list which of these you had to change something to meet,
and which were already true. Name the tables you enabled RLS on.

Make the changes and stop. Do not run tests or curl commands. Do not poll the
backend. Do not write a report.

If this cannot be done as described, stop and say so in one sentence.
```

### The prompt for a site that was already built

Two phases, deliberately. A single prompt that audits and fixes at once rewrites
things nobody asked about and spends the budget proving it. Phase one is
read-only and cheap. Read the project through the Lovable MCP first, free,
before either of them.

Phase one, which changes nothing:

```
Read-only audit. Change no files and no database settings in this prompt.

Report, as a short list and nothing else:

1. Every table in the public schema, and for each one: is row level security
   enabled, and does at least one policy exist.
2. Every table holding personal data that is read with select('*').
3. Every place a service role key or a secret key appears in client code, or in
   a variable prefixed VITE_ or NEXT_PUBLIC_.
4. Every edge function, and for each one: does it verify the caller's auth
   token before doing anything else.
5. Every use of dangerouslySetInnerHTML or innerHTML, and whether what it
   renders can contain text a user supplied.
6. Every storage bucket, and whether it is public or private.

Report and stop. Change nothing. Do not run tests or curl commands. Do not poll
the backend. Do not write a summary beyond the list.
```

Then one fix prompt per item, naming the item and the table. Not all of them at
once. Reading the audit and deciding the order is the user's call, and item 1 is
almost always first.

Before phase one, run `exposure.js` against the live site yourself. It answers
part of question 1 from outside, with no login and no credits, and it does it
without trusting the builder's own account of its work. Where the two disagree,
the outside measurement is the one to believe.

### What this does not reach

Say it when handing anything over, because the gap between what was checked and
what a client hears is where trust goes. The rules above are build-time
instructions and the two passes measure the outside. Neither reaches: whether
one signed-in user can read another's data, the database's own policies as
opposed to whether RLS is switched on, known vulnerabilities in the project's
dependencies, or anything on a page the passes were not pointed at. None of it
is a penetration test.

---

## 7. Per stack

**Lovable / React / Next:** Lenis, framer-motion, Tailwind, shadcn all apply
directly. Read the code free through the Lovable MCP before spending credits,
and keep the prompt narrow. Lovable's agent pauses for plan approval that only
the user can click, so a sent prompt may sit waiting. Lovable saying "done" is a
claim to verify, not a fact.

**WordPress:** no npm. Use an IntersectionObserver plus CSS transitions for
reveals, and a small vanilla smooth-scroll instead of Lenis unless the theme
already bundles it. Put CSS in the child theme, never in the parent. On a server
the client also edits, pull before uploading or their work is destroyed.

**Webflow:** native interactions instead of libraries; header and footer are
components, and shared classes need combo classes rather than edits.

---

## Before saying a page is done

0. `direction.md` was written before the page, and the page has been through at
   least two rounds of its own five weakest things
1. `responsive-qa` has run and its blockers and majors are fixed
2. Scrolled with the mouse. It glides, sections reveal, hovers respond
3. Hero fits the first screen at 390px and on a 900px-tall laptop
4. Searched for em dash and en dash, as characters **and** as entities
5. A real form submission was made and its arrival confirmed
6. Title, description, H1, alts, canonical, schema in place
7. Screenshots taken at 390, 768 and 1440 and actually looked at
8. `look.js` has run against your own build and its majors are fixed, so the
   page is not flat, not a shadow ladder, and not carrying fourteen font sizes
9. `security.js` and `exposure.js` have run against the live URL and no blocker
   is standing, so no key reached the bundle and no table answers a request
   with no login. The security prompt having been sent is not this check: a
   prompt is a claim until something measures it
