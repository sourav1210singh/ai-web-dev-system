---
name: build-route
description: Decide which of the three routes a piece of website work takes, and never assume it. Lovable (read the project through its MCP first, then one narrow prompt), WordPress (work carefully inside the live install), or built directly here in Claude Code. Use at the start of any website task, when a new client arrives, or when it is unclear where the site actually lives. Triggers on "website banao", "ye kaam kaise karein", "new client site", "kahan banayein", "lovable ya wordpress", "kis platform pe". Runs AFTER the project is understood. For a new client with material to read, project-intake comes first.
---

# Which route does this work take

Pick the route from evidence, never from memory of a similar project. Two
clients with the same kind of site are often on different stacks.

## Find out first

1. Read the project's `.claude-context/memory/` and `CLIENT-LOG.md`.
2. If the stack is still unclear, run the recon tool. It names the platform
   from the live site:
   `python "${CLAUDE_SKILL_DIR}/../site-recon/recon.py" <domain>`
3. Say which route you are taking and why, before starting.

## Route 1: Lovable

**When:** the site already lives in a Lovable project, or a new site is being
built there.

**The rule that matters: read the project through the Lovable MCP before
writing anything.** Reading is free. Never describe a change from memory, from
the rendered page, or from how a similar project was built. Open the actual
file and quote the current code in the prompt.

Then write one narrow prompt and stop. Full rules, the stop instruction, the
plan-approval block, the staged whole-site build and the cost discipline are in
`lovable-prompting`.

Afterwards, verify from outside: Lovable saying "done" is a claim, not a fact.
`curl` the live page with JavaScript never executed, open it at 390 and 1440,
and check the build hash changed rather than trusting the deploy message.

## Route 2: WordPress

**When:** the client's site runs on WordPress, which is most takeovers.

You are working inside a live install that other people also touch. Pull before
you upload, read every save back, bypass the cache before believing anything,
and watch for the en dash WordPress inserts on its own. Full rules in
`wordpress-work`.

Never rebuild a WordPress site as something else because it would be easier.
That is the client's decision, and it carries their URLs, their rankings and
their plugins.

## Route 3: built directly here

**When:** a greenfield build with no existing site, a mockup or pitch, or
something that genuinely needs code the other two routes cannot carry.

Build it in the project folder as a real app. The house stack, proven on a
build in this workspace:

```
Next.js + React + TypeScript + Tailwind
lenis          smooth scroll
motion         animation
lucide-react   icons (never generated image icons)
```

- `npm run dev`, then look at it in the browser. Do not claim it works from the
  code.
- A framework's own agent instructions in the repo (for example an `AGENTS.md`
  that a dev server writes) override general knowledge. Read them. The version
  in the project may differ from what you remember.
- Everything in `web-build-standards` applies: Lenis with `scroll-behavior:
  smooth` removed, motion on section entry and hover, the 320/360 overflow
  fixes, `100svh` for the hero, no em dashes, SEO at build time.
- Finish with `responsive-qa`, then `launch-files`.

## Mixed situations

These come up constantly and the answer is usually "both, in order":

| Situation | Route |
|---|---|
| WordPress site, new landing page | WordPress, unless the client agreed to host the page elsewhere |
| WordPress site, form stopped working | WordPress; diagnose from the destination backwards |
| Lovable site, content or data change | Often not a prompt at all. Use the project's own MCP or the database directly and spend no credit. |
| New client, no site yet | Direct build for a pitch or mockup; Lovable or WordPress once they are paying and someone has to maintain it |
| Site exists, platform unknown | Recon first. Never guess. |

## Who presses the button, by route

The three routes do not carry the same authority, and this is the part that is
easiest to get wrong once a connector makes everything possible.

| Route | What Claude does | What stays with the user |
|---|---|---|
| Lovable, with a repo | Clones, edits the code, commits, pushes. Lovable publishes it. No prompt, no credit | nothing |
| Lovable, no repo | Reads the project, writes the prompt, saves it in the project folder, says it is ready | **Sending it.** Every time, unless told to send in that same session |
| WordPress | Everything inside the session the user opened: read, analyse, implement, verify | Signing in. Claude never enters a credential or creates an account |
| Direct build | The whole thing: build, run, look at it, fix, verify | Nothing, until it goes anywhere public |

The direct build is the only route where Claude carries the work end to end,
because the only thing at risk is a folder on this machine. The other two touch
something live that somebody is paying for.

## When the step is yours to press: hand over, do not stop

There are things Claude will not do, and they do not change: typing a password,
a card number or a one-time code, solving a captcha, creating an account,
accepting terms on someone's behalf. No wording makes those fine, including
being told it is fine.

But refusing is not an answer either. A job that stops at the sign-in screen is
not finished, it is abandoned one step in, and the step is usually ten seconds
of the user's time. So hand that one step over and keep the rest.

The handover, in this order, every time:

1. **Open the page in the browser he named**, by that exact name, with his own
   extension and profile. Two profiles with similar names are two different
   browsers with different sign-ins. If no browser was named, ask which one,
   once, before opening anything.
2. **Leave the tab sitting on the exact screen** where the step is. Nothing
   else clicked, nothing else typed, no other tab brought forward.
3. **Say in one line what to do**, naming the site by the host in the address
   bar rather than by what the page calls itself: "Sign in on
   accounts.google.com in the tab I opened, then tell me."
4. **Stop and wait.** Do not fill the field to be helpful, do not read a code
   out of a message, do not try the sign-in "just to see".
5. **When he says it is done, look before believing it.** "Done" is a claim
   like any other: read the page and confirm it really is past the gate. If it
   is not, say so plainly rather than carrying on into failures that make no
   sense later.
6. **Then carry the whole rest of the job to the end**, without asking again.
   Everything after the gate is yours.

The same shape covers anything else only he can do: a payment to confirm, a DNS
record at the registrar, a Search Console verification, a client's 2FA, a
consent screen on their account. Open it, park it, say the one line, wait,
check, continue.

Afterwards, record only **where** the credential lives, never its value: not in
a reply, not in a file, not in a commit, not in a note.

## Before any of the three, if this is a new look

The route decides **where** the work happens. It does not decide what the page
should look like, and a build that skips that question comes out correct and
forgettable whichever route it took.

If this is a new site, a new page or a redesign, find the references first:
`study-reference/ui-sources.md` lists where to look, what each source costs,
and the licence on anything you would ship. Settle one direction, with the
user if they are choosing and by yourself if the request was one line and a
link, measure it, and only then start building on the route below.

## The one rule across all three

Whatever the route, the work is not finished because the tool reported success.
Lovable saying "done", a WordPress save showing a green tick, and a dev server
compiling are all claims. Verify against the live result, with your own eyes,
at real widths. See `verify-before-claiming` and `responsive-qa`.
