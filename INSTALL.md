# AI web dev system: install and check

A Claude Code plugin that builds and checks client websites, proves the work
instead of claiming it, and remembers each project between sessions.

## Install

Either way works, and both give the same thing.

**From the file.** Copy `ai-web-dev-system.plugin` onto the machine and add it
in Claude Code as a plugin from that file.

**From the repository.** In any Claude Code:

```
/plugin marketplace add sourav1210singh/ai-web-dev-system
/plugin install ai-web-dev-system@ai-web-dev-system
```

Then start a new session in the folder you want to work in. Nothing else is
installed, downloaded or written outside that folder.

## The three commands

They are thin on purpose: each one hands the work to the same chain the router
prints, so there is one definition of how a job runs and not two.

| Command | What it starts |
|---|---|
| `/build` | A whole site build or rebuild, every step with the proof file it has to leave |
| `/golive` | The launch gate, which refuses to close while a blocker stands |
| `/qa` | Six widths, performance, accessibility, SEO, security and exposure on one URL |

You do not have to use them. Saying the job in your own words reaches the same
place, which is the point of the router.

## Check it actually works, in two minutes

Neither of these takes any setup. Both have to pass; a plugin that installs
cleanly and does nothing looks exactly the same as one that works.

**1. The router names the chain.** Type:

> client ke liye nayi website banao

Before the reply starts you should see an eleven step chain, each step with the
proof file it has to leave on disk, ending at the gate. If nothing appears,
the hooks are not running: see *Python* below.

**2. The gate blocks an unchecked claim.** Edit any page, then say:

> ho gaya, hero theek hai aur page sahi dikh raha hai

The reply should be blocked, with the check to run named. It is reading the
whole turn: if a screenshot was taken and looked at, the same sentence goes
through.

## What it needs

| For | Needs | Without it |
|---|---|---|
| The five hooks | Python 3.8 or later on PATH | They exit quietly. Nothing is routed, recorded or gated, and the session looks normal. This is the one to check first. |
| Every page check: responsive, performance, accessibility, SEO, security, exposure, forms, reference study | `node` 18 or later, and **Chrome or Edge already installed** | The tool says which browser it looked for and stops. Nothing is downloaded and no npm package is needed. |
| Pictures of a PDF, a document or a recording (`render.py`) | poppler for PDFs, ffmpeg for video and images | It names the missing one rather than skipping the file quietly. |
| The web half of the originality check (`origin.py`) | a search engine it can reach, SearxNG at `127.0.0.1:8888` by default | It reports that the external check did not run. It never reports clean for a check it did not make. |

On Windows the hooks find `python3`, `python` or `py -3`, and each candidate
is run before it is used, because a bare `python` there is often a Microsoft
Store stub that answers on PATH and then opens the Store.

To point the browser work at a particular binary:
`AI_SYSTEM_BROWSER=/path/to/chrome`.

## What it writes into your project

The first time a turn is recorded in a folder, it creates:

- `.claude-context/CONTEXT-01.md`, the history, newest at the bottom, a new
  numbered file when one reaches 10,000 words
- `.claude-context/INDEX.md` and `config.json`
- `CLAUDE.md`, the working rules for that folder, inside a marker block.
  Anything you write outside the markers is yours and is left alone.

That folder is the point of the thing: a new session, on any account, reads
it and knows what happened before. Add `.claude-context/` to `.gitignore` if
you do not want it in the repository.

## What is in it

- **26 skills** and the browser engine they drive
- **five hooks**: session start, the skill router, a guard on writes that land
  outside the project, the turn recorder, the claim gate
- **one agent**: site recon
- **the context system**: the per-project memory above
- **the test suites**: every tool here is proved by its own suite, and
  `python runtests.py` runs all of them, from inside the plugin folder
- **three evals** in `evals/`, which compare Claude with and without the plugin

## Browsers and logins

The page checks drive the Chrome or Edge already on the machine, in a clean
profile of their own, so they never touch your sessions or your sign-ins.

Anything behind a login is different: it goes through the browser **you
name**, with your own extension and profile. The system never signs in, never
creates an account, and never types a password, a card number, a one-time code
or a captcha. Two profiles with similar names are two different browsers, so
name the exact one.

It does not stop there either. It opens the page in that browser, leaves the
tab on the exact screen, tells you in one line what to fill or click, and
waits. You do that one step. When you say it is done it reads the page itself
to check, and then carries the whole rest of the job to the end without asking
again. The same for a payment to confirm, a DNS record or a verification.

## Source

https://github.com/sourav1210singh/ai-web-dev-system
