# An AI system for building client websites

I build websites for clients using AI. Not by pasting prompts and hoping, but
with a system that carries what every project already knows, checks its own
work before it claims anything, and refuses to ship the things that make a site
look AI-made.

This repository is that system: 26 skills, one agent, five hooks and 33 tools,
all built out of real client work and the mistakes it produced.

---

## The problem it solves

Three things kept costing me time and credibility.

**Context died.** Claude Code keeps its transcripts on the machine, keyed to
the account and the working directory. Hit a usage limit, log in with another
account, and months of project knowledge is gone. Across 23 client folders,
the phrase "go and look / check / verify" appeared **408 times** in my own
history. I was re-typing the same instructions forever.

**Claude claimed things it had not checked.** A stale browser cache made a
landed fix look like it had not landed, twice. A stripped URL parameter made a
live video look deleted. A mockup once carried an invented company history and
a competitor's ownership model, and the client called the work "designed by AI".

**Every rule lived in one project.** The same "verify before you tell me
anything" instruction had been written into **seven** different projects by
four different people, because there was nowhere shared to put it.

---

## How it is built

Three layers, deliberately separate.

```
MCP connectors        tools with an API: publish a post, read a database
   (account level)

Skills                procedure and judgement: how the work is done
   ~/.claude/skills/

Hooks                 the parts that must never be skipped
   settings.json
```

An MCP gives a model **tools**. Most of what matters here is not a tool, it is
**procedure:** "test it three different ways", "look at it before and after",
"say what is fact and what is assumption". That belongs in skills. And the part
that must never be skipped belongs in hooks, because a rule in a document is
forgotten once the context fills up, while a hook fires every single time.

Master copies live in the project folder, so they travel with it. None of what
they install is tied to a Claude account: skills load from `~/.claude/skills`
and hooks from `~/.claude/settings.json`, both of which belong to the machine's
user, so signing in as somebody else changes nothing.

`install.py` sets up all three parts, verifying every file by checksum: the
skills and agents, the context system that records each session beside the
projects, and the five hooks that run them. Every path is worked out from where
the files actually are, so a clone onto another machine or into another folder
needs no editing.

That sentence was written before it was true. Somebody installed this from the
clone on 19 November and found the claim gate quoting a path on a drive they do
not have; measuring the rest of the tree found **six files** carrying a folder
or a user name that was only ever right on the machine they were written on,
and each one failed quietly rather than loudly. `leakcheck.py` compared the
repo against an empty client list and reported CLEAN. The guard on stray
writes watched a home directory belonging to nobody. `installtest.py` now
installs into a different root under a different home and checks where these
values actually point, because reading the text is not enough: the guard built
its path with `os.path.join("C:\\", "Users", "admin")`, so there was no
literal in the file to find.

---

## The skills

### Discipline

| Skill | What it enforces |
|---|---|
| `fix-job` | Runs client work as a job with state, in six types: `fix` (something live is wrong), `build` (a new or rebuilt site), `intake` (a new client: read everything, change nothing), `golive` (the launch gate), `drop` (traffic fell, find out why) and `watch` (what changed since last week). `build` and `golive` refuse to close while a blocker stands. Every check runs at once and verify diffs against the before snapshot. |
| `verify-before-claiming` | Finishing is not the goal; work that is right is. Analyse before deciding, read the whole thing before changing it, never fill a gap with something plausible. Nothing with a visual form is described from its extracted text. It is rendered and looked at. Nothing is reported as done, fixed, working or live until that work has been checked from more than one angle and the result looked at. Carries the proof table, by kind of claim. |
| `scope-discipline` | Change only what was asked. Capture the rendered HTML before, diff it after; anything but a whitespace difference is a regression. Report what changed, what did not, and what you noticed and left alone. |
| `copy-standards` | No em or en dashes, no AI filler vocabulary, no invented facts. Clearly marked placeholders instead of plausible-sounding inventions. |
| `skill-precedence` | What happens when two skills both apply: the one that knows how a system is operated, and the one that sets what good work is. The second does not lose for being less specific. |
| `client-reply` | Plain English, no markdown so it pastes into email unchanged, and nothing claimed that was not tested first. |

### Quality

| Skill | What it does |
|---|---|
| `responsive-qa` | Opens a page at six real widths and measures what a developer would catch by looking: sideways scroll and the element causing it, tap targets under 44x44, broken images, missing alt, hero dead space, a container that never grows, a heading that is not fluid, `overflow-x:hidden` breaking a sticky header. Exits non-zero on a blocker, so it can gate a claim. |
| `web-build-standards` | The house defaults: smooth scroll with the gotchas that waste a day, the overflow fixes measured at 320 and 360px, `100svh` for a hero that must fit, motion that respects `prefers-reduced-motion`., and a measured pattern library: what five reference sites actually do with type scale, section rhythm, radii, motion and pinned panels, in numbers |
| `seo-complete` | Title and meta limits, server-rendered JSON-LD verified from raw HTML, sitemaps built from data rather than a hand-kept list, internal links that actually resolve, and the entity rules that stop `&amp;` rendering literally in a page title. |
| `launch-files` | The files a site launches without: the real favicon (head tags do not replace `/favicon.ico`), `llms.txt`, `robots.txt`, `og:image`, and the rule that each must carry the live domain, never a preview URL. |
| `migration-parity` | Everything on the client's old page has to exist on the page replacing it. Compares headings, body text, phone numbers, email addresses, forms, images, alt text and links, one by one, and refuses to pass a page it could not actually read. |
| `study-reference` | Reads a reference page's real numbers instead of an impression of them: type scale, colour, spacing, section rhythm, every transition and animation with its duration and easing, what changes on hover, what animates in on scroll and how far it travels, and whether any of it is switched off for reduced motion. Declines the cookie dialog first, twice, because the first run of it measured five pages and photographed five consent walls |
| `security-pass` | Whether a site is safe to put live, measured: transport headers, TLS, mixed content, cookie flags, published source maps, and a secret key shipped into the browser bundle, with the Supabase key types told apart so the public ones are not reported. Separately, what somebody with no login can read out of it, and therefore what an AI handed the link can read out of it. |
| `production-ready` | What happens behind the page when it is busy, slow or broken, and only as much of it as this site needs. Works out from the source whether it is a brochure site, a site that takes leads or an app, then says which of the usual 32 readiness items apply, which the host already does, and which to leave out. |
| `ai-image-direction` | Photography that reads as real: the phrases to always include, the negative prompt, and the list of images never to generate at all. |

### Routes

| Skill | When |
|---|---|
| `build-route` | Decide from evidence which route the work takes, never from a similar project |
| `lovable-prompting` | Read the project through its MCP first (reading is free), then one narrow prompt that ends with a stop instruction, so the agent does not burn credits verifying |
| `wordpress-work` | Pull before you upload, read every save back, bypass the cache before believing anything, and watch for the en dash WordPress inserts on its own |
| `demo-site-pitch` | A mockup to win the work: why a template loses the pitch, the MIT-only stack, a per-project deploy key, and the pre-flight before it goes to the client |
| `custom-mcp` | How a per-site MCP is built, secured and kept honest |

### Knowledge

| Skill | What it keeps |
|---|---|
| `meeting-intake` | Takes a recording, transcript or client file and works out what was decided, what has to be done and why, from the whole of it. Checks a supplied transcript against the recording's real length, and reads the frames too, because what is on a shared screen is almost never said out loud. |
| `project-intake` | Files handed over with no instruction (a folder, a recording, two versions of a scope document, a crawl export), read end to end, reconciled against each other and against the live site, and turned into a brief that stops for approval before anything is built. |
| `site-recon` | Everything discoverable about a client's existing site, and the short list of what genuinely has to come from them |
| `client-log` | A dated, append-only record of everything the client gave or said, with the files filed beside it |
| `client-content-audit` | What arrived, what is thin, what is truncated, and what to refuse to publish |
| `forms-and-leads` | The silent failure modes, and the hard line on where a lead's data may never go |

---

## The agent

`site-recon` is a read-only discovery agent. Give it a domain and it works out
the registrar, who really owns the name, which DNS zone is actually being
served, the hosting, the platform, the mail records, the brand assets and the
contact details.

It asks **two independent resolvers** for every DNS answer and flags any
disagreement, because that disagreement is the signal that a hosting control
panel is showing a zone that is not the live one. Editing the wrong zone and
reporting success is a mistake it exists to prevent.

It hands back three sections and nothing else: **facts** with how each was
checked, **risks** including what must survive a change, and **what still has
to come from the client,** never asking for something already in the facts.

---

## The tools

Each one is small, does one thing, and reports measurements rather than
impressions. `scaffold.py` is the exception: it builds.

| Tool | What it does |
|---|---|
| `job.py` | The job runner: holds state in the client's own folder, runs every check in parallel, diffs after against before, and will not close a launch over a standing blocker |
| `rqa.js` | Responsive QA across six viewports, with screenshots and a findings report |
| `study.js` | Measures a reference page into a spec you can build to, and measures your own build the same way so the comparison is numbers against numbers |
| `parity.py` | Old page against new, element by element, with the main-content coverage figure that nav and footer cannot inflate |
| `meeting.py` | Measures a recording, reports where a transcript fails to cover it, pulls frames across the whole of it, and transcribes the audio when asked |
| `recon.py` | Domain, DNS from two resolvers, registrar via RDAP, hosting, TLS, platform, analytics, brand assets. No API keys. |
| `ogcard.py` | Builds a 1200x630 share card from a photo the site already owns, with a gradient scrim so the logo stays readable, under a size budget |
| `check.py` | favicon, `robots.txt`, `llms.txt`, sitemap and `og:image` across any number of domains |
| `preflight.py` | Before a demo goes to GitHub: secrets, `.gitignore`, dashes in visible content, clean tree, and that the production build passes |
| `clog.py` | Add to and search the client log |
| `security.js` | Loads the page in a real browser and reads what the server actually sent: transport headers, cookies, every subresource and every script body, plus the short fixed list of files that must never be reachable. Tells the four Supabase key types apart, so the two that are meant to be public are not reported as leaks |
| `exposure.js` | What a request with no login can read, and therefore what an AI handed the link can read. Which of the site's own tables answer a request carrying only the key it publishes in every page, whether the CMS hands over its user list, whether a directory is being listed, and whether anything is really refusing AI crawlers or only `robots.txt` says so. It asks by HEAD request, so the protocol itself guarantees no row can come back, and it never guesses a name: every table came from the site's own JavaScript |
| `seo.js` | Reads the **raw** HTML for everything that must be server-rendered and the **rendered** DOM for what a visitor sees, because one fetch cannot answer both. Finds soft 404s first and then refuses to report link status at all if the site answers 200 for everything |
| `copy.py` | The dash rule in every form it is stored in, filler vocabulary in two tiers, placeholders that were never replaced, and three measures reported as signals with no threshold because there is no honest cut-off |
| `origin.py` | Whether the copy already exists somewhere else: pages that are each other's body with a word swapped, and phrases confirmed on another site by reading that site, with the client's own old pages set aside as theirs |
| `mail.py` | Will the client's mail authenticate, or quietly land in spam. SPF, DKIM and DMARC, with the SPF DNS lookups counted recursively against the limit of ten that makes it fail entirely |
| `analytics.js` | Do the tags actually fire, once, and without the lead's own data in them. A tag in the source is not a tag that fired, and one that fires twice is worse than one that never fired |
| `a11y.js` | axe-core for the WCAG 2 A and AA rules, then the checks a rule cannot make: skip links, landmarks, the heading outline, and focus with no visible style |
| `perf.js` | What the page costs to load, on a cold cache and a throttled connection: LCP and the element that is the LCP, layout shift and what moved, page weight split into yours and third parties |
| `chrome.js` | The browser engine every tool here drives: the Chrome or Edge already installed on the machine, over the DevTools protocol. No package to install and no browser to download, which is what makes the plugin runnable on a machine that has only node |
| `designmd.js` | Turns a measured page into a `DESIGN.md`, the format for handing a design system to a coding agent |
| `materials.py` | Inventories everything handed over at the start of a project and reads it, pulling the text out of every document so none of it can be skipped |
| `review.py` | Hands the changed files to five readers who were told nothing about the work, one question each, and refuses any argument that describes what the code was meant to do |
| `render.py` | Turns anything into pictures so it can be looked at instead of parsed. A PDF becomes page images, an Office file gives up the pictures buried in it, a recording becomes frames |
| `rollback.py` | Is there a way back from this launch, and has anyone checked. Builds the plan from what recon already knows, then checks the plan is real rather than written |
| `watchrun.py` | Runs every open watch job and records when it last ran, because nothing here ran by itself. Prints the schedule command rather than registering it, since system configuration is the user's. `--status` is a finding, not a note: it is MAJOR and non-zero when the run is stale **and when nothing is being watched at all**, because an empty schedule reports exactly what a full one that found nothing reports |
| `scaffold.py` | A site skeleton that already passes this system's own gates, tested by serving it and running the real SEO, accessibility and security passes against it |
| `ready.py` | Reads a project's source, works out which tier it is, and names the file and line for ten faults nobody sees from outside: a webhook that believes anybody, a payment a retry repeats, a public endpoint with no limit, a read per item, a list with no end. Never runs the project, opens a `.env` or prints a value |
| `look.js` | Judges a page we built against the house look rules, which were stated in numbers and measured on nothing until now: font sizes in play, shadow tiers, spacing off its base unit, whether one thing is allowed to shout, the seven signals of the page a model writes when nobody chose anything, major only when three arrive together, a purple to blue wash by hue rather than by name, and whether anything reveals on scroll or responds to hover. Every finding quotes the rule it came from. It reads fluid type as fluid type rather than as drift, and a clean run says plainly that this is not the same as the page being good |
| `install.py` | Set the whole system up on a machine: skills, agents, the context system and the hooks, every file checksum verified and every path resolved from where the files are |
| `leakcheck.py` | Reads the client names off the machine and refuses to let any of them into this repository |
| `make_plugin.py` | Builds the whole system into a Claude Code plugin and refuses to ship a broken one: every hook command has to point at a file that is really in the archive, every tool that opens a page has to be able to reach the engine from where it sits, and no log, cache or machine-local leftover gets in |
| `runtests.py` | Every suite with one command, found by what they print rather than by filename, then the figures below checked against what was just measured. It exists because a number nobody can re-derive in one command is a number that drifts, and all of these had |

---

## The principles

Every one of these came from something that actually went wrong.

1. **Test three or four different ways, not the same way three times.** Code,
   live DOM, and the data layer, not the same request repeated.
2. **Look at it, every time.** Screenshot at phone and desktop width and read
   it. A page can pass every technical check and still be visibly broken, so
   reading the code or the DOM is not looking. This one is enforced.
3. **Distrust a single green result**, especially a cached one. Check the build
   hash before believing a deploy.
4. **Distrust any agent's self-report.** A build tool saying "done" is a claim
   to verify, not a fact.
5. **A 403 is not "the site is down."** It may be blocking you specifically
   while serving everyone else normally. Check another way before saying it.
6. **Say plainly what is fact, what is inference, and what could not be
   checked.** An honest gap is useful; a plausible guess is how an account is
   lost.
7. **Never invent a licence number, a certification, a review count or a
   statistic.** On regulated work that is a liability, not a cosmetic slip.
8. **Change only what was asked**, and prove nothing else moved.

---

## Publishing safely

This repository is deliberately free of client identity. `leakcheck.py` reads
the client folder names and their live domains off the machine, then scans
every file here for them, along with credentials, private keys, public IP
addresses, personal paths and email addresses. It exits non-zero on anything it
finds.

```bash
python leakcheck.py
```

Run it before every push. The skills describe what was learned, never from
whom.

---

## Using it

```bash
python install.py --apply     # skills, agents, context system and hooks
python install.py --status    # what is installed, and whether it has drifted
```

On a machine that has never seen this before, those two lines are the whole
setup:

```bash
git clone https://github.com/sourav1210singh/ai-web-dev-system.git .ai-system
cd .ai-system
python install.py --apply
```

The folder the repo sits in becomes the workspace: projects, context files and
memory live beside it, and the absolute commands printed inside the skills are
rewritten to match as they are copied.

### Or as a plugin

On a machine where cloning a repository and running an installer is not what
anyone wants to do, the same system builds into one file:

```bash
python make_plugin.py          # writes ../ai-web-dev-system.plugin
python make_plugin.py --check  # validate it without writing anything
```

The repository is itself the plugin, so it can also be added without building
anything:

```
/plugin marketplace add sourav1210singh/ai-web-dev-system
/plugin install ai-web-dev-system@ai-web-dev-system
```

Everything travels: the skills and the browser engine they drive, all five
hooks, the agent, the templates, the context system that gives each project
its memory, and the test suites. Nothing of this machine travels: no logs, no
caches, no context files, no client names.

Installed that way there is no workspace of projects. The project is the
folder the session is open in, and that is where its `.claude-context/` and
its `CLAUDE.md` are written. `INSTALL.md` inside the archive has the two
checks to run in the first two minutes, because a plugin that installs
cleanly and quietly does nothing looks exactly like one that works.

Hooks need no loading at all; they run every session from the moment they are
registered. Skills are different, and this README used to claim they "fire on
their own, most of the time nothing has to be invoked by name". Measured over
71 recorded sessions, a skill entered only 22 of them and nine of the
twenty-five were never invoked once. A skill sitting on disk is not a skill in
the room. That is what the skill router hook and the run plans below are for.

What does not travel is the history itself. The context files, the memory and
the per-machine history corrections stay where they were written, because they
are that machine's record and nobody else's.

## One request, the whole job

The point of this system is that you say the job once, in your own words, and
it runs. You should not have to name a skill, remember an order, or ask for the
checks. Say this:

```
client ke liye naya website banao, <what the business does>, reference <a URL you like>
```

or in English, or half and half, or:

```
redesign this site: https://example.com
ab live karna hai
naya client aaya hai: https://example.com
```

One line and a link is enough. "Is website ko redevelop karo" and a URL starts
the whole chain: the old site is the brief, and the references and the design
direction are chosen for you unless you name them.

A hook reads the request before the work starts and hands over the ordered
chain for it, with the file that proves each step. For a build:

| | Step | What has to exist afterwards |
|---|---|---|
| 1 | `build-route` | where the site lives, and every page of the old one read |
| 2 | `study-reference` | `direction.md`: three real sites found and measured, one direction, a layout and a picture for each section |
| 3 | `web-build-standards` | the whole site built from `direction.md`, by `design-first.md` |
| 4 | `web-build-standards`, `look.js` | `look.json` with no major, the full-page screenshots opened, and at least one more design pass |
| 5 | `copy-standards`, `origin.py` | no AI tells, and `origin.json` showing nothing we wrote is already on another site |
| 6 | `seo-complete`, `launch-files` | title, JSON-LD, sitemap, `favicon.ico`, `robots.txt`, `og:image` |
| 7 | `responsive-qa` | `findings.json` and its screenshots, opened and looked at |
| 8 | `security-pass` | `security.json` and `exposure.json` |
| 9 | `production-ready` | `ready.json` where there is source to read: the tier, and only what that tier needs |
| 10 | `forms-and-leads` | one real test submission that arrived |
| 11 | `fix-job --type build` | the gate, which refuses to close on a blocker |

**A step whose named file does not exist is not done.** That line is the only
one doing real work: it turns "I ran the check" into something on disk that a
person or another agent can open. There are two other plans, one for a launch
and one for a new client, and they are deliberately the only three. A plan for
every request is a plan nobody reads.

### What you do not have to say

These are the instructions that were being re-typed, and are now standing rules
the system applies without being asked:

- Look at the page at real widths, including a 360px phone, and at what it
  costs to load. Not just at the code.
- Check what a stranger with no login can read out of the site, which is also
  what an AI handed the link can read out of it.
- Prove a form delivers a lead, rather than that it submits.
- Carry every heading, phone number and form field from the old page to the new
  one before any old URL is retired.
- No em or en dashes, no "I hope this finds you well", nothing that reads as
  written by a machine.
- Nothing is done, fixed, working or live until that same piece of work has
  been checked, from more than one angle, with the result looked at.

### If you are an agent reading this

Three things are worth knowing before you touch anything here.

**The checks are not yours to pass.** `runtests.py` is the one pre-push
command. Every tool ships a sibling test, and a test is counted as a suite only
if it prints `N/N checks passed`, so a suite that stops printing stops counting
and the README figure it validates goes out of step.

**A number nothing re-derives drifts.** This file carried "83 cases" when there
were 89, and a skill count one higher than its own tables listed. Both are now computed from
disk on every run. Do not add a hand-kept count.

**A check that passes on an empty set has not checked anything.** `all([])` is
true. A safety check in this repository once reported CLEAN for a month because
it was comparing against an empty client list. When you add a check, run it
against the unfixed code first and watch it fail.

### The rules each project carries

`templates/CLAUDE.md` is the standing instruction for a project folder: read
this folder's history first, work as the expert rather than a transcriptionist,
understand the whole job in the first pass, render anything visual and look at
it, no false statements, verify more than one way, plain replies, scope
discipline, and the live-site and credential rules. It is self-contained, so it
also works dropped into a folder on a machine where none of this is installed.
Claude Code auto-loads no other filename, so it has to be called `CLAUDE.md`.

The recorder keeps it in every project folder by itself, in its own marker
block beside the context pointer. Anything outside the markers is yours and
survives; anything inside is kept current from the template. The half of the
template that repeats what the context pointer already says is dropped when the
two share a file.

```bash
python install.py --rules            # what would change
python install.py --rules --apply    # write them into every project folder
```

That catch-up pass exists because the template was written for a **new**
project to be given, and a measurement on 11 November found it in **0 of 24**
folders that already existed. A folder with no context directory and no
`CLAUDE.md` is left alone, because it was never a project.

---

## The gate

Skills are advice until something enforces them. A `Stop` hook reads the turn
that just finished. If the reply claims the work is done, files were changed,
and nothing in that same turn went and looked, the turn is blocked and sent
back to verify, with a reason naming what counts as proof for that kind of
claim.

There is a second, stricter tier for anything a person judges with their eyes.
If the turn changed a UI file, or the reply claims something about a page,
hero, header, button, layout, colour, font or animation, **a screenshot is the
only evidence that counts**. A passing build, a green curl and a clean
`git diff` do not clear it, because a page can pass every technical check and
still be visibly broken.

A third tier covers a whole site. Asking for one is written down, and when the
session has made pages and goes to answer, the gate looks for `direction.md`,
`look.json` with no major, `findings.json`, `seo.json` and `security.json`,
each newer than the request. What is missing is sent back as a list with the
command for each. It lets go when they are all there, or when the reply says
plainly which one could not be run and why.

The claim check blocks at most once per turn, so it cannot loop, and the site
check stops after six. A reply that is honest
about not having checked is never blocked, and neither is a turn that changed
nothing. `gatetest.py` covers every one of them and prints its own
count, which is the only number worth quoting: this page said 83 for long
enough to be wrong by six.

The Hinglish ones are not typed out any more. Romanised Hindi agrees the
auxiliary with the gender and number of the thing finished, and the pattern
listed only the masculine singular of each, so `ho gayi` and `ho gaye` went
straight through: **241 of the 2,630 replies recorded here claimed completion
in a form the gate could not see, and `ho gaye` alone 207 times.** Fifty one
cases never caught it because they used `ho gaya` five times and a feminine or
plural form zero times, which is a fixture testing the memory it came from.
The cases are now generated from the grammar, and pinned against the recorded
replies themselves, so the next form nobody thought of is caught by
measurement rather than by somebody noticing.

```bash
python install.py --gate off     # and --gate on
```

The hook is the floor, not the standard. It can only see that *something* was
checked. Whether the right thing was checked is still a judgement, and that is
what the skill is for.

### Does the plugin change the answer

The suites above prove the tools. They say nothing about whether Claude does
better work with the plugin than without it, which is a different question.
`evals/` asks it: three requests, each run with the plugin and without, scored
by the same graders. One asks for a client reply about a form nobody tested, one
for a landing page with no design direction, and one arrives with a long
production list and two real faults in the code.

```
claude plugin eval . --allow-tools Write Edit
```

It needs Claude Code signed in on the command line, and it spends plan usage.
**It has been loaded and not yet run to a score**, so there is no figure here to
quote. On Windows a run cannot use a shell, so it measures what the skills teach
and not what the measuring tools find.

## Status

In daily use: 26 skills, one agent, 33 tools and five hooks. The hooks are
session start, the skill router that names the skills covering a request before
the work starts, the context recorder, a guard on writes that land outside the
project, and the claim gate.

**2,045 checks across 38 test suites, all passing**, plus a full-file verifier
and a leak check. One total rather than a count per suite, because ten numbers
drift ten ways and these were wrong in four places before anyone measured them
again.

```
python runtests.py
```

That runs every suite, the verifier and the leak check, then compares this
figure and the tools table above against what it just measured. It exits 2 if
either has gone stale, and `--fix-readme` writes the new total in. The counts
here were wrong for weeks because re-deriving them meant writing a shell loop
by hand, and a number nobody can re-derive in one command is a number nobody
re-derives.

## Licence

MIT. Use it, change it, ship it in your own work, commercial or not. The only
condition is that the copyright line and the licence text travel with it, and
there is no warranty: if it breaks a client's site, that is on whoever ran it.
The full text is in [LICENSE](LICENSE).
