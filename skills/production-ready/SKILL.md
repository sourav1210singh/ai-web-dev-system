---
name: production-ready
description: What "production ready" means for this particular site, and what to leave out. Works out from the source whether it is a brochure site, a site that takes leads or an app with accounts and payments, then settles only the readiness work that tier needs. Covers what happens behind the page, which no other skill here owns, such as a query per item, lists with no end, a public endpoint with no limit, a call with no timeout, a payment that a retry repeats, a webhook that believes anybody, backups nobody has restored, and loading and empty states. Ships ready.py, which reads the project's source and names the file and line, and a two-phase prompt for the builder. Use when an app or a site with a database, a login or payments is being built, handed over or launched, and whenever somebody arrives with a long list of "make it production ready" prompts. Triggers on "production ready", "production level", "prod ready", "scalable banao", "scale karega", "backend check karo", "app ready hai", "N+1", "rate limit", "idempotency", "database slow", "backup hai", "load handle karega", "redis lagana"
---

# Production ready, for this site and not for every site

There is a standard list that gets passed round, about 32 items long: caching,
queues, load balancing, circuit breakers, tracing and so on. Most of it is good
advice for somebody. Sent whole to an AI builder on a five page site, it adds a
cache, a queue and a retry layer to something a static host already serves, and
each of those is a new thing that can fail at night.

So the first question is never "have we done all 32". It is **which of them
does this site have a use for**.

## Run it first

```bash
python "C:\Claude-Code\.ai-system\skills\production-ready\ready.py" <project-dir> \
  --out <project>\.claude-context\qa\ready
```

It needs the source, not a URL. It only reads: it does not run the project,
connect to anything or open a `.env` file. It writes `ready.md` and
`ready.json`, and exits 1 on a blocker, 2 when it found nothing to read.

It works out the tier from the code and shows the line that decided it:

| Tier | What puts it there | What it needs |
|---|---|---|
| **brochure** | nothing is stored and nobody signs in | speed, layout, headers, a way back. The other skills already measure all of it |
| **lead** | a form, or a write to a database | the above, plus limits, timeouts, backups, and errors that reach a person |
| **app** | sign-in, or money | the above, plus roles enforced per row, idempotency, and slow work moved out of the request |

## What it finds in the source

| Check | Level | Why it matters |
|---|---|---|
| `public-secret` | blocker | A `VITE_` or `NEXT_PUBLIC_` name is published to every visitor, whatever is in it |
| `sql-string` | blocker | A query built from a string turns a visitor's text into SQL. Use parameters |
| `fast-hash` | blocker | MD5 and SHA are built to be fast, which is what a password guesser wants |
| `webhook-unsigned` | blocker | Anyone who finds the address can post an event. Check the provider's signature |
| `payment-no-key` | major | A timeout followed by a retry moves the money twice. Stripe takes an idempotency key on every POST |
| `open-endpoint` | major | A public endpoint that writes, emails or calls an AI model, with nothing to stop one person calling it ten thousand times |
| `fetch-no-timeout` | minor | When the other service hangs, this one hangs with it |
| `query-in-loop` | minor | The N+1. Fine with ten rows, and the reason a list takes nine seconds at a thousand |
| `unbounded-read` | minor | No limit and no filter. It works until the table grows |
| `search-no-debounce` | minor | A request for every key pressed |

**These are text patterns, so open each one before changing it.** They were
tried on nine real projects before being kept, and the first version was wrong
on several: it called a webhook unsigned when it compared a shared secret, a
mail helper a public endpoint, and an ordered write a performance fault. Those
cases are in the tests now. The next wrong one will be new.

A clean run means ten patterns were not seen. It does not mean ready.

## What the host already does

Check these rather than building them. On Vercel, Netlify, Cloudflare or
Lovable, a load balancer, horizontal scaling and stateless functions come with
the platform. Text compression does too: Vercel serves Brotli to any browser
that asks, and `perf.js` reports it when a server does not.

Passwords belong to the auth provider. OWASP's first choice is Argon2id with at
least 19 MiB of memory. Supabase Auth uses bcrypt, salted, which is acceptable
and **not a reason to write your own**. A hand-written login is a bigger risk
than the difference between the two.

## What to leave until something asks for it

| Item | What has to be true first |
|---|---|
| Redis or another cache | a slow query was measured, and an index and a limit did not fix it |
| Circuit breakers | timeouts and one retry are in place and a dependency still takes the site down |
| Distributed tracing | there is more than one service to trace between |
| Horizontal scaling, a load balancer | you run your own servers |

One exception worth knowing. Counting requests for a rate limit needs a store
that outlives one function call, and Supabase's own example uses Redis for
that. That is a counter, not a cache.

## What only a person can answer

`ready.py` prints these for the tier. Ask them once, together.

- **Backups.** Which plan, and has one been restored? Supabase backs up daily
  on Pro and above, keeps seven days on Pro, and tells free projects to export
  their own. **Files in Storage are not in a database backup**, so a client's
  uploaded documents need their own copy.
- **Errors.** When the form's function fails at two in the morning, who finds
  out? "It is in the logs" means nobody.
- **Roles.** Whether one signed-in user can read another's rows needs two real
  accounts. `security-pass` has the four steps.
- **Money.** Double-click pay in test mode. Send the same webhook twice.

## The states a visitor sees while it is not working

No tool here reads these, so open them. For every screen that loads data:

1. **Loading.** Slow the connection down. A block the shape of the content
   holds the layout still; a spinner in the middle does not.
2. **Empty.** Sign in as somebody with no data. It says what will be here and
   gives the one action that puts it there.
3. **Failed.** Block the request. It says what happened and offers a retry, and
   what was typed is still there.
4. **Optimistic.** If a change shows before it is saved, make the save fail.
   It has to go back and say so. A like can do this. A payment or a booking
   never can.

## The prompt, in two phases

Write it and stop. The user sends it. Phase one changes nothing, so it is cheap
and it can be compared with what `ready.py` found.

**Phase one, read only:**

> Read this project and change nothing. Tell me, with the file and line for
> each: every endpoint that can be called without signing in, and what limits
> how often; every call to another service, and its timeout; every place a
> database read happens inside a loop; every list read with no limit; every
> place money moves, and what stops a retry repeating it; every webhook, and
> how it checks the sender; and every screen that loads data and has no empty
> or failed state. If you cannot tell, say so. Do not fix anything yet.

**Phase two, once the list is agreed:**

> Fix only these items: [the agreed list, with files]. Do not add a cache, a
> queue, a new service or a new dependency. Do not change the design, the copy
> or any URL. If an item cannot be fixed without one of those, stop and tell
> me which one and why. For each fix, tell me how to make the old fault happen
> so I can see that it no longer does.

Then run `ready.py` again on the new source, and make each fault happen
yourself. The builder saying it is done is a claim.

## Where this sits

- `web-build-standards` section 6: the data rules, before and during the build.
- `security-pass`: the same site from outside, with no login.
- `responsive-qa`: speed, weight and layout shift, measured in a browser.
- `forms-and-leads`: whether the lead arrives.
- **This skill:** what happens behind the page when it is busy, slow or broken.

It is not a load test, a penetration test or a dependency audit, and the
handover should say so.

Sources read on 25 December 2026: OWASP Password Storage Cheat Sheet, Stripe's
idempotent requests and webhook pages, and Supabase's pages on backups,
password security, rate limiting and securing the API, and Vercel's on
compression.
