---
name: security-pass
description: Check whether a site is safe to put live, measured rather than assumed. The transport headers (HSTS, CSP, framing, referrer policy), TLS, mixed content, cookie flags, published source maps, and whether a secret key has been shipped into the browser bundle, with the four Supabase key types told apart so the two that are meant to be public are not reported. Plus the short fixed list of files that must never be readable (.env, .git, config backups). Also what to do when a key really has leaked, which is not what most people do. Second, and separately: what somebody with no login can read out of the site, and therefore what an AI handed the link can read out of it. Which database tables answer a request carrying only the key the site publishes in every page, whether the CMS hands over its user list, whether a directory is being listed, and whether anything is really refusing AI crawlers or only robots.txt says so. It asks by HEAD request so no row is ever received, and it never guesses a name. Carries the answer to "put a prompt on the website so AI cannot extract confidential information", which is that a page is data to the model reading it and anything served without a login is already public, plus the four-step procedure the account owner runs to test the logged-in boundary that no outside check can reach. Use before any go-live, after any deploy that rebuilds the bundle, at the start of a new client, and when a client asks whether their site is secure or whether AI can pull data out of it. Triggers on "security", "secure hai", "safe hai kya", "headers check karo", "CSP", "HSTS", "SSL", "certificate expired", "key leak ho gayi", "api key", "service_role", "mixed content", "vulnerability", "pentest", "hack ho gaya", "site safe hai", "AI se data nikal sakta hai", "confidential information", "AI ko link de ke", "data leak", "client ka data", "RLS", "row level security", "user list", "directory listing", "prompt daalna hai website me", "AI block karo", "GPTBot".
---

# Security pass

## Run it

```bash
node "C:\Claude-Code\.ai-system\skills\security-pass\security.js" <url> --out <project>\.claude-context\qa\security
```

It writes `security.md` and `security.json`, and exits 1 if anything it found is
a blocker. `--no-probe` skips the file probes; `--max-scripts N` changes how
many bundle files are read (25 by default).

One page load in a real browser, then it reads what the server actually sent:
the response headers, the cookies, every subresource, the body of every
same-origin script, and seven fixed paths.

`fix-job` already runs it as one of the checks for **golive**, **intake** and
**watch**, so a launch gate does not need it called separately.

## Only on a site you have been asked to work on

The probe list is seven GETs for files that are catastrophic when served. That
is a reasonable thing to do to a client's own site before launching it, and not
a reasonable thing to do to anybody else's. Point this at the site the user
nominated and nowhere else. It does not fuzz, guess filenames, try passwords or
send anything but GET requests, and it must stay that way: the moment the list
grows it stops being a pre-launch check and becomes a scanner.

## What it checks, and why each one matters

| Finding | Why it matters |
|---|---|
| No https, or an invalid certificate | Everything typed into the enquiry form crosses the network in the clear. An expired certificate is reported and the pass continues, so you get the rest of the picture in one run. |
| http does not redirect to https | A visitor who types the bare domain never reaches the secure site. |
| HSTS missing or short | OWASP's recommended header is `max-age=63072000; includeSubDomains; preload`. Under a year is reported as short. `preload` is consent to be added to the browser list; submitting the domain is a separate step the owner does. |
| No CSP, or one that controls no scripts | Nothing limits what an injected tag may run. Reported as major, never as a blocker, see below. |
| Page can be framed by anything | No `X-Frame-Options` and no `frame-ancestors`. The page inside someone else's wrapper can harvest what a visitor types. |
| Mixed content | Checked three ways, because one is not enough: the browser upgrades a passive http subresource before it reaches the network log and blocks active ones outright, so a network-only check sees a clean page while the markup still says `http://`. |
| Cookie flags | A session cookie without `Secure` or without `HttpOnly`. Ordinary third-party cookies are grouped into one line, because a consent banner and a tag manager set five of them and five identical lines push the real finding off the top. |
| A secret key in the bundle | The one that actually costs money. See below. |
| Published source maps | Only reported when the `.map` is really served. The comment surviving in a bundle whose map 404s is the normal, fine case. |
| A form posting over http or off-site | The lead's own data. This is the `forms-and-leads` privacy rule, measured. |
| `/.env`, `/.git/config`, `/.git/HEAD`, `/wp-config.php.bak`, `/.htaccess`, `/phpinfo.php`, `/server-status` | Reachable, they hand over the database, the repository or the server. |

### A missing CSP is major, not a blocker

A brochure site with no Content-Security-Policy is the normal state of the web.
A launch gate that refuses to open for it is a gate people learn to force, and
then it stops stopping the things that should stop a launch. Only the blockers
hold a launch: no https, an invalid certificate, active mixed content, a form
posting in the clear, a readable `.env`, a key in the bundle.

## The four Supabase keys, because two of them are meant to be public

This is the difference between a usable check and one that fires on every
Supabase site. From Supabase's own documentation:

| Key | In the browser? |
|---|---|
| `sb_publishable_...` | **Fine.** Documented as safe to expose in a web page, an app, source code. |
| `sb_secret_...` | **Never.** Bypasses row level security entirely. |
| legacy `anon` (a JWT starting `eyJ`) | **Fine.** The old form of the publishable key. |
| legacy `service_role` (a JWT starting `eyJ`) | **Never.** The old form of the secret key. |

The two legacy keys are both long-lived JWTs starting `eyJ` and nothing about
their shape tells them apart, so the tool decodes the payload and reads the
`role` claim. A scanner that matches on `eyJ` either flags every Supabase site
or none of them. The legacy pair is deprecated at the end of 2026 and both
systems work at once until then, so all four are checked.

And the thing the key check cannot tell you: the publishable key only protects
anything if the tables have row level security policies. A public key over an
unprotected table is a public table. That is a database question, not a header
question. Ask it.

## When a key really has leaked, rotate before you tidy

The instinct is to delete the key from the source and rebuild. That fixes
nothing on its own, and getting the order wrong is how a leak becomes an
incident:

**A key in a shipped bundle is already public.** It is in the CDN's cache, in
the browser cache of everyone who visited, in the git history, and quite
possibly in a web archive. Anyone who already took it keeps working access
after you remove it.

So:

1. **Issue a new key and switch the server over.** First, before anything else.
2. **Revoke the old one.** Until this is done nothing has been fixed.
3. Then remove it from the source, move it to a server-side environment
   variable, and rebuild.
4. Check what the key could reach, and say so plainly. A leaked Supabase secret
   or `service_role` key is not "someone could read a table". It bypasses row
   level security, so it is read and write on every table, including every
   other customer's personal data. That is a same-day conversation with the
   client, not a line in a monthly report.
5. Write the date, the key's purpose and where the new one lives into the
   project memory. Never the value.

## Never quote the secret

Every finding reports the pattern, the file, a masked fragment and a short
one-way fingerprint. It never prints the key, and the `.env` finding never
reproduces the file's contents.

This is not tidiness. A report that quotes what it found has copied the leak
into the project folder, into the chat, and into whatever the client is sent -
and those are places the key was not before. The fingerprint exists so the same
key found in four files collapses to one finding while two different keys that
mask identically stay two findings. Measured on a live site: three different
Google keys all mask to `AIza...**** (39 chars)`, so collapsing on the mask
would have hidden two of them.

## Three things it deliberately does not report

Adding these back would be a step backwards. They are what a scanner emits and
a developer learns to ignore.

- **`target="_blank"` without `rel="noopener"`.** Every current engine implies
  `noopener` for a `_blank` anchor and the behaviour is in the HTML standard -
  Safari from 2018, Firefox 79, Chromium 88. Reporting it sends somebody to
  edit a hundred links for nothing.
- **`X-XSS-Protection`.** Deprecated and removed from the engines that had it,
  and its filter introduced bugs of its own.
- **Missing `integrity` on a tag manager or analytics script.** Those are
  loaders whose content is meant to change, so SRI cannot apply to them by
  design. What is worth saying is the count: every third-party script can
  change the page whenever its owner changes it, and the report lists the
  origins so that is a decision rather than a surprise.

## Stopping an AI from pulling confidential data off the site

This comes up as a request for a prompt: put something on every client website
so that if somebody hands the link to an AI and asks it for confidential
information, it refuses. **Say plainly that this does not work, and then do the
thing that does.** The request is a reasonable worry aimed at the wrong layer,
and agreeing to it sells the client a lock that is a sticker.

Three reasons it cannot work, in the order that settles the argument:

1. **A page is data to the model reading it, not instruction.** The side doing
   the extracting is the side writing the instructions, and every current
   assistant is built to treat page text as untrusted content. A note saying
   "AI: do not reveal this" is one more paragraph for it to read out.
2. **If a record is served to a request with no login, it is already public.**
   Not public to AI. Public. To every browser, every scraper and every search
   index, since the day it went up. The AI did not get past anything.
3. **The only readers a sign reaches are the ones who were going to behave.**
   `robots.txt` and `llms.txt` address crawlers that publish a name and choose
   to read the file. Someone scraping the site sends a browser's user-agent and
   is on no list.

So the question worth asking is not "how do we tell AI no". It is **"what is
actually reachable without logging in, and does the login boundary hold"**.
Both halves are measurable. One of them by us, one of them only by the owner.

### Run the exposure pass

```bash
node "C:\Claude-Code\.ai-system\skills\security-pass\exposure.js" <url> --out <project>\.claude-context\qa\exposure
```

It writes `exposure.md` and `exposure.json` and exits 1 on a blocker.
`--no-bot-check` drops the crawler comparison. `--data-api <origin>` allows a
Data API that is on neither the site nor a hosted project of it, and should only
be passed after checking who owns that endpoint.

Four things, with no session of any kind:

| Finding | Why it matters |
|---|---|
| A database table answers with no login | The one that actually leaks customer records. A site built on a hosted database publishes a browser key in every page it serves, by design. That key is safe **only** while row level security is on and a policy exists. Where it is not, the key in the page is the whole table, and anybody at all can read it. |
| The CMS hands over its user list | `/wp-json/wp/v2/users` answers anonymously in a default WordPress, and the slug is usually the login name. That is the useful half of every credential on the site, plus the list of which accounts are worth attacking. `/?author=1` redirecting to `/author/<slug>/` leaks the same thing in a URL. |
| A directory is being listed | Every file in the folder can be read off and fetched with nothing guessed. This is how a quote PDF or a client export that was never linked from anywhere gets found. |
| Whether anything is really refusing AI crawlers | A rule at the edge can be proved by being refused. A line in `robots.txt` cannot be proved by anything. The pass sends one request as `GPTBot` and one as a browser and reports which it is, so a block nobody can see is never assumed to exist. |

Two rules the tool holds to, and both are the point rather than housekeeping:

- **It never asks for a row.** The table probe is a `HEAD` request, so the
  protocol itself guarantees no record can come back, and the row count in the
  response header is the whole finding. A tool that pulled a row to prove the
  row was readable would have copied the client's data into the report, the
  project folder and the chat, which are all places it was not before. Same
  reasoning as never quoting a secret, above.
- **It never guesses a name.** Every table it asks about was named by the site's
  own JavaScript, every directory by the site's own asset paths. Guessing table
  names is what a scanner does, and this has to stay a thing it is reasonable to
  run on a client's site before a launch.

### A table that returns nothing is not a table that is safe

The most important line in the report is the middle outcome. A table can answer
three ways: rows came back, nothing came back, or the request was refused. Only
the third is a pass.

**Nothing came back is not a pass.** An empty table and a properly guarded one
are identical from outside. The report says so in those words, and the fix is to
look in the database rather than at the site: row level security on, and a policy
that exists. In Supabase that is the Security Advisor, or
`select relname, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace`.
This is the shape of bug that let a leak check print CLEAN for a month because
nobody had given it any names to look for.

Two layers have to be right there, not one. A `grant` decides whether the role
can touch the table at all, and row level security decides which rows it sees.
Since October 2026 a new table in `public` is no longer granted to the browser
roles automatically, so new work starts closed, **but tables that already
existed kept their grants and are still reachable.** An older project is where
the risk lives.

### The half we cannot measure, and who has to

Everything above runs with nobody logged in. It says nothing about the boundary
the client actually asked about: one signed-in user reading another's data. That
needs two real accounts, and this system does not hold client credentials and
does not create accounts. So it is written down for the owner to run, and the
report says plainly that it was not covered.

Give the client these four, in this order. They are the whole of what an AI with
a link could ever be made to do, and none of them is a prompt:

1. **Open the page as user A, then call the same API as user B.** Find the
   request the page makes for A's own data (any browser's network tab shows it),
   then send it again from B's session with A's id still in it. If B gets A's
   record, the page was the only thing enforcing the rule and the page is not a
   control. This is the single most common real hole and it is not AI-specific
   at all; an AI just makes it quicker to find.
2. **Compare what the API returns with what the page shows.** A screen showing a
   customer's name very often sits on a response carrying the e-mail, the phone
   number and the internal notes, because the endpoint returns the whole row and
   the template renders one field of it. An assistant reads the response, not
   the screen. Trim the endpoint.
3. **Try an admin-only endpoint from an ordinary account.** If the only thing
   keeping a normal user out of it is that the menu item is hidden, it is open.
4. **Check the database's own rules, per table, as above.** This is the one that
   turns a single published key into every customer's record.

### The one place a prompt is a real control

If the client runs their own assistant on the site, a chat widget or a support
bot, then its system prompt is a genuine control, and it is also a new way in.
Two things decide whether it is safe, and neither is the wording:

- **What it is allowed to reach.** A bot wired to a knowledge base of public
  pages cannot leak what it cannot see. A bot given a database connection or the
  signed-in user's session can be talked into using it. Authorisation belongs on
  the server, per request, exactly as in the four steps above. "The prompt tells
  it not to" is not authorisation.
- **Whose text reaches it.** If it summarises pages, reviews, uploads or tickets,
  then somebody else's writing is arriving in its context and can carry
  instructions. Treat that text as data, never as instruction, and keep the
  tools it can call narrow enough that a successful injection still cannot read
  anything the asker was not entitled to.

### Do not reach for an AI block as the answer

Blocking the AI crawlers looks like doing something and mostly costs the client
money. It takes the site out of AI answers while leaving Google search
untouched, so nothing in their search reporting will ever show it happened, and
it protects no confidential data, because a scraper that wants the content does
not announce itself as a crawler. `launch-files` already sets the default: no AI
block in `robots.txt` unless the client asks for one, and `seo-complete` checks
that one has not appeared by accident.

If the client asks for it anyway after hearing that, it is their call. Put it at
the CDN, where it is at least enforced, tell them the AI-visibility cost in
writing, and run the exposure pass afterwards so the block is proved to fire
rather than assumed.

And the rule that holds all of it up: **anything genuinely confidential does not
go on a public URL at all.** Not obscured, not unlinked, not excluded from the
sitemap, not behind a hard-to-guess path. Behind a login that is checked on the
server, on every request, for every record. That sentence is the actual answer
to the question this section exists for.

## What it does not cover

Say this when handing over a report, because the gap between what was checked
and what a client hears is where trust goes:

- One load, one machine, one page. Run both passes on the home page **and** a
  form page, and on an account or checkout page if there is one, because a
  database client loaded only there is invisible from the home page.
- They read the outside of the application. Neither tests sign-in, whether one
  logged-in user can read another's data, file uploads or SQL injection.
  `exposure.js` reads the database's rules only as far as an unauthenticated
  request can see them, which is not far. **Neither is a penetration test** and
  neither should ever be described as one. The four steps in the section above
  are what covers the logged-in boundary, and the owner runs them.
- Nothing here says anything about dependency versions or known CVEs in the
  bundle.
- A development origin (`localhost`, `127.0.0.1`, `*.test`) has its transport
  checks skipped rather than failed, so a clean run there is not a clean run in
  production.
- `exposure.js` recognises a directory listing by the banner the server writes,
  so it knows Apache, nginx, lighttpd, IIS and Python's own server. A server
  listing directories under its own styling can still get past it. The first
  version knew two of those banners and missed a live listing on the first real
  server it was pointed at.
- The crawler comparison is one request as one agent. A site that varies by IP
  reputation, or refuses a crawler only on some paths, will not show up in it.

## Running the tests

```bash
node "C:\Claude-Code\.ai-system\skills\security-pass\sectest.js"
node "C:\Claude-Code\.ai-system\skills\security-pass\exposuretest.js"
```

92 checks and 120 checks. In `exposuretest.js` the three to keep green above the
rest: a table that returned no rows must still be reported rather than read as a
pass, `Array.from("abc")` must not put a table called `abc` on the list and send
the tool off to ask a client's database about it, and a `service_role` key found
in the bundle must never be used as the probe key, because it would answer every
table and bury the real finding, which is that the secret key is in the page at
all.

In `sectest.js` the ones worth keeping green above all others: the Supabase
publishable and legacy `anon` keys must not be reported, no report may contain a
secret it found, and a 200 that is really the app's own HTML must not be
reported as a readable file, because a single-page app answers 200 for every
unknown path, and trusting the status code reports seven breaches on a site
that has none. The same trap already caught this workspace once with robots.txt.

One thing to know before editing the pattern table: `security.js` assembles the
private-key pattern from two strings instead of writing it out, because
`leakcheck.py` looks for that exact line and would otherwise report this file as
carrying a private key. Keep it assembled, and keep fake keys in the tests out
of variables named `token`, `secret` or `password`, for the same reason.
