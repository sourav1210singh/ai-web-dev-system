# -*- coding: utf-8 -*-
"""Is this project ready for real users, and which readiness work applies at all?

    python ready.py <project-dir>                  print the report
    python ready.py <project-dir> --out <folder>   also write ready.md, ready.json
    python ready.py <project-dir> --tier app       override the tier it worked out

Two jobs, in this order.

**First it works out what kind of project this is**, from the source rather
than from the brief: a brochure site, a site that takes leads, or an app with
accounts or payments. That decides which of the 32 usual "production ready"
items apply. Pasting all 32 at a five page site adds a cache, a queue and a
load balancer to something a static host already serves, and every one of them
is a thing that can break.

**Then it reads the source for the ones that can be read.** Ten patterns, each
with a file and a line. They are text patterns, not a compiler, so a finding is
a place to look and never a verdict on its own, and a clean run means those ten
were not seen. It says so in the report.

What it cannot see it lists as a question with an owner: backups, monitoring,
the way back. Nothing here connects to anything, runs the project, or reads a
.env file. If a secret-looking name turns up it prints the name, never a value.

Exit codes: 0 nothing blocking, 1 a blocker, 2 it could not check.
"""
import argparse
import io
import json
import os
import re
import sys

SKIP = {"node_modules", ".git", "dist", "build", ".next", ".output", "vendor",
        "coverage", ".turbo", ".vercel", "__pycache__", ".claude-context",
        "public", ".cache"}
EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
IS_TEST = re.compile(r"(\.(test|spec|stories|d)\.[a-z]+$)|(^|/)(__tests__|tests?|e2e)/")
IS_SERVER = re.compile(
    r"(^|/)(supabase/functions|api|server|functions|netlify|workers?|edge)/"
    r"|(^|/)route\.[jt]s$|\.server\.[jt]sx?$|(^|/)middleware\.[jt]s$")
MAX_FILE = 600000

BROCHURE, LEAD, APP = "brochure", "lead", "app"
TIERS = [BROCHURE, LEAD, APP]
TIER_SAYS = {
    BROCHURE: "a site people read. No form that stores anything, no accounts",
    LEAD: "a site that takes something from a visitor and stores or sends it",
    APP: "an app: people sign in, or money moves",
}

# ---------------------------------------------------------------- the 32 items
# (group, item, lowest tier it applies to, how it is settled)
# "never" means not until something has been measured that needs it.
ITEMS = [
    ("fast", "Images in WebP or AVIF, at the size shown", BROCHURE, "perf.js"),
    ("fast", "Images below the fold load lazily, the hero does not", BROCHURE, "perf.js"),
    ("fast", "Text is compressed (Brotli or gzip)", BROCHURE, "the host does it, perf.js confirms"),
    ("fast", "Long lists are paginated", LEAD, "ready.py: unbounded-read"),
    ("fast", "No query inside a loop (N+1)", LEAD, "ready.py: query-in-loop"),
    ("fast", "Search waits for the typing to stop", LEAD, "ready.py: search-no-debounce"),
    ("fast", "A cache such as Redis", "never", "after a measured slow query an index did not fix"),
    ("look", "Works from 320px to 2560px", BROCHURE, "rqa.js"),
    ("look", "Nothing jumps while loading (CLS 0.1 or less)", BROCHURE, "perf.js"),
    ("look", "Page and section transitions, off for reduced motion", BROCHURE, "study.js + look.js"),
    ("look", "A loading state shaped like the content", LEAD, "look at it on a slow connection"),
    ("look", "An empty state that says what to do next", LEAD, "open it with no data"),
    ("look", "Optimistic updates, with the undo when the save fails", APP, "make the save fail and watch"),
    ("secure", "Secret keys stay on the server", BROCHURE, "security.js, ready.py: public-secret"),
    ("secure", "Cookies HttpOnly, Secure, SameSite", BROCHURE, "security.js"),
    ("secure", "No SQL built from strings", LEAD, "ready.py: sql-string"),
    ("secure", "A limit on every public endpoint", LEAD, "ready.py: open-endpoint"),
    ("secure", "Passwords hashed slowly, by the auth provider", APP, "ready.py: fast-hash"),
    ("secure", "Roles enforced by the database, per row", APP, "security-pass, the two-account test"),
    ("scale", "Stateless server functions", LEAD, "the host forces it on serverless"),
    ("scale", "Slow work moved out of the request", APP, "ask: what takes over 2 seconds"),
    ("scale", "Idempotency keys wherever money moves", APP, "ready.py: payment-no-key"),
    ("scale", "Horizontal scaling", "never", "the host does it on serverless"),
    ("scale", "A load balancer", "never", "the host does it on serverless"),
    ("scale", "Circuit breakers", "never", "a timeout and one retry first"),
    ("reliable", "A timeout on every call to another service", LEAD, "ready.py: fetch-no-timeout"),
    ("reliable", "Backups that have been restored once", LEAD, "ask the owner"),
    ("reliable", "A way back from a bad deploy", BROCHURE, "rollback.py"),
    ("reliable", "Errors reach a person", LEAD, "ask the owner, then cause one"),
    ("reliable", "A test of the one path that earns money", LEAD, "forms-and-leads"),
    ("reliable", "p95 response time watched", APP, "the host's dashboard"),
    ("reliable", "Distributed tracing (OpenTelemetry)", "never", "with several services, not one"),
]

ASK = {
    LEAD: [
        "Backups: which plan is the database on, and has one ever been restored? "
        "Supabase backs up Pro and above daily and tells free projects to "
        "export their own. Files in Storage are not in a database backup.",
        "Errors: when the form's function fails at night, who finds out, and how?",
    ],
    APP: [
        "Roles: run the two-account test in security-pass. Nothing here can see "
        "whether one signed-in user can read another's rows.",
        "Money: has a payment been double-clicked, and a webhook been sent "
        "twice, in test mode?",
        "Slow work: which request takes over two seconds, and does the visitor "
        "wait for it?",
    ],
}


# ----------------------------------------------------------------- reading code
def blank_comments(src):
    """Comments replaced by spaces, so a rule described in a comment is not a
    finding and every line number still holds. Strings are left alone."""
    out, i, n, q = [], 0, len(src), None
    while i < n:
        c = src[i]
        if q:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 1
            elif c == q or (c == "\n" and q != "`"):
                q = None
            i += 1
            continue
        if c in "'\"`":
            q = c
            out.append(c)
        elif src.startswith("//", i) and (i == 0 or src[i - 1] != ":"):
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
            continue
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append(re.sub(r"[^\n]", " ", src[i:end]))
            i = end
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)


def closing(src, start):
    """Index just past the bracket that closes the one at `start`."""
    pair = {"(": ")", "{": "}", "[": "]"}
    want, q, i = [pair[src[start]]], None, start + 1
    while i < len(src) and want:
        c = src[i]
        if q:
            if c == "\\":
                i += 1
            elif c == q:
                q = None
        elif c in "'\"`":
            q = c
        elif c in pair:
            want.append(pair[c])
        elif c == want[-1]:
            want.pop()
        i += 1
    return i


def chain(src, start):
    """A method chain from `start` to the end of its statement."""
    i = start
    while i < len(src):
        c = src[i]
        if c in "([{":
            i = closing(src, i)
            continue
        if c in ";,)}]":
            break
        if c == "\n" and not re.match(r"\s*[.?]", src[i:i + 200]):
            break
        i += 1
    return src[start:i]


def line_of(src, i):
    return src.count("\n", 0, i) + 1


# Reads only. Writing item by item, or calling another service once per feed, is
# usually deliberate: tried on nine real projects, those were most of the hits
# and none of them was a fault.
QUERY = re.compile(r"\.from\(\s*['\"]\w+['\"]\s*\)\s*\.select\("
                   r"|\bprisma\.\w+\.(?:find|count|aggregate)")
# Who is calling is settled when a value is compared with a secret, not when a
# secret is merely mentioned: a handler that reads STRIPE_SECRET_KEY to call
# Stripe has checked nothing about its own caller.
KNOWS_CALLER = re.compile(
    r"constructEvent|verif|signature|hmac|svix|timingSafeEqual"
    r"|(?:!==?|===?)\s*[\w.]*secret\w*|secret\w*\s*(?:!==?|===?)", re.I)
HANDLER = re.compile(
    r"Deno\.serve|\bserve\(|createServerFn|\bhandlers\s*:"
    r"|export\s+(?:const|async\s+function|function)\s+(?:POST|GET|PUT|onRequest)"
    r"|export\s+default\s+(?:async\s+)?function|exports\.handler|export\s+const\s+handler")


# ------------------------------------------------------------------- the checks
def check_file(path, src):
    """[(severity, id, line, what)] for one file, comments already blanked."""
    out = []
    server = bool(IS_SERVER.search(path)) or "createServerFn" in src

    def add(sev, cid, i, what):
        out.append((sev, cid, line_of(src, i), what))

    # A secret given a name the build tool publishes
    for m in re.finditer(r"\b(?:VITE|NEXT_PUBLIC|REACT_APP|PUBLIC|EXPO_PUBLIC)_"
                         r"\w*(?:SECRET|SERVICE_ROLE|PRIVATE_KEY)\w*", src):
        add("BLOCKER", "public-secret", m.start(),
            "%s is published to every visitor by its prefix" % m.group(0))

    # SQL assembled from a string. A tagged template (sql`...`) is the safe
    # form and does not match, because there is no bracket before the backtick.
    for m in re.finditer(r"(?:\.(?:query|execute|raw|unsafe)|\$(?:query|execute)RawUnsafe)"
                         r"\s*\(\s*(?=[`'\"])", src):
        arg = src[m.end():closing(src, src.index("(", m.start())) - 1]
        first = re.match(r"`(?:\\.|[^`])*`|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'", arg, re.S)
        if not first or not re.search(r"\b(select|insert|update|delete)\b", first.group(0), re.I):
            continue
        joined = re.match(r"\s*\+", arg[first.end():])
        if (first.group(0)[0] == "`" and "${" in first.group(0)) or joined:
            add("BLOCKER", "sql-string", m.start(),
                "a query built from a string, so a visitor's text can become SQL")

    # A fast hash on a password
    for m in re.finditer(r"(?:createHash\(\s*['\"]|\b)(md5|sha-?1|sha-?256|sha-?512)\b", src, re.I):
        a = src.rfind("\n", 0, max(0, src.rfind("\n", 0, m.start()))) + 1
        b = src.find("\n", src.find("\n", m.end()) + 1)
        near = src[a:b if b > 0 else len(src)]
        if re.search(r"\b(password|passwd|pwd)\b", near, re.I):
            add("BLOCKER", "fast-hash", m.start(),
                "%s on a password. Use the auth provider, or Argon2id" % m.group(1))

    if server:
        # A webhook that believes anybody
        if "webhook" in path.lower() and HANDLER.search(src) \
                and not KNOWS_CALLER.search(src):
            add("BLOCKER", "webhook-unsigned", 0,
                "nothing here checks who sent this, so anyone can post an event")

        # Money moved with nothing to stop a retry doing it twice. A checkout
        # session is left out: making two charges nobody.
        for m in re.finditer(r"\.(paymentIntents|charges|refunds|subscriptions|transfers|payouts)"
                             r"\.create\s*\(", src):
            args = src[m.end() - 1:closing(src, m.end() - 1)]
            if "idempotencyKey" not in args:
                add("MAJOR", "payment-no-key", m.start(),
                    "%s.create with no idempotencyKey: a retry repeats it" % m.group(1))

        # A public endpoint that writes or spends with no limit in front of it
        spends = re.search(r"\.insert\(|resend|sendgrid|nodemailer|sendMail|"
                           r"api\.openai|openai\.|anthropic", src, re.I)
        limit = re.search(r"rate.?limit|turnstile|captcha|too many|\b429\b", src, re.I)
        signed = KNOWS_CALLER.search(src) or re.search(
            r"getUser\(|getClaims\(|requireAuth|\.middleware\(", src)
        if spends and not limit and not signed and HANDLER.search(src):
            add("MAJOR", "open-endpoint", spends.start(),
                "anyone can call this as often as they like, and it writes or sends")

        for m in re.finditer(r"\bfetch\s*\(", src):
            args = src[m.end() - 1:closing(src, m.end() - 1)]
            if "signal" not in args and re.search(r"https?://|env", args):
                add("MINOR", "fetch-no-timeout", m.start(),
                    "no timeout, so when that service hangs this does too")

    # A query per item. Paging, batching and retrying are loops on purpose.
    for m in re.finditer(r"\b(?:for|while)\s*(?:await\s*)?\(|\.(?:map|forEach)\(\s*async\b", src):
        opener = src.index("(", m.start())
        if m.group(0).startswith("."):
            body = src[opener:closing(src, opener)]
        else:
            j = closing(src, opener)
            k = re.match(r"\s*", src[j:]).end() + j
            if k >= len(src) or src[k] != "{":
                continue
            body = src[k:closing(src, k)]
        hit = QUERY.search(body)
        if hit and not re.search(r"\.range\(|\.in\(|cursor|offset|page|batch|chunk|attempt|retr",
                                 body, re.I):
            add("MINOR", "query-in-loop", m.start(),
                "one request per item. Fetch them in one, with .in() or a join")

    # A list with no end
    for m in re.finditer(r"\.from\(\s*['\"](\w+)['\"]\s*\)\s*\.select\(", src):
        c = chain(src, m.start())
        # Any filter counts as an end. It is not always one, but reporting every
        # filtered read gave 63 lines on one real app and nobody reads 63 lines.
        if not re.search(r"\.(limit|range|single|maybeSingle|csv|eq|in|match|gte?|lte?"
                         r"|contains|filter|textSearch|i?like)\(|head:\s*true", c):
            add("MINOR", "unbounded-read", m.start(),
                "every row of %s, however many there are by then" % m.group(1))

    # A request per keystroke
    for m in re.finditer(r"\buseEffect\s*\(", src):
        body = src[m.end() - 1:closing(src, m.end() - 1)]
        deps = re.search(r"\[([^\[\]]*)\]\s*\)$", body)
        if deps and re.search(r"search|query|term|keyword", deps.group(1), re.I) \
                and not re.search(r"debounc|deferred", deps.group(1), re.I) \
                and re.search(r"\bfetch\(|\.from\(|\.rpc\(", body) \
                and not re.search(r"setTimeout|debounce", body):
            add("MINOR", "search-no-debounce", m.start(),
                "a request for every key pressed. Wait about 300ms")
    return out


CHECKS = ["public-secret", "sql-string", "fast-hash", "webhook-unsigned",
          "payment-no-key", "open-endpoint", "fetch-no-timeout",
          "query-in-loop", "unbounded-read", "search-no-debounce"]
RANK = {"BLOCKER": 0, "MAJOR": 1, "MINOR": 2}

EVIDENCE = [
    (APP, "people sign in", re.compile(
        r"signInWith|signUp\(|auth\.getUser|auth\.getSession|useSession\(|"
        r"@clerk/|next-auth|better-auth|useAuth\(")),
    (APP, "money moves", re.compile(
        r"from\s+['\"](?:npm:)?stripe|@stripe/|razorpay|@paddle/|loadStripe", re.I)),
    (LEAD, "something is stored", re.compile(r"\.(?:insert|upsert)\(|prisma\.\w+\.create")),
    (LEAD, "a server handler takes a message", re.compile(
        r"method\s*[!=]==?\s*['\"]POST['\"]|"
        r"export\s+(?:async\s+)?function\s+(?:POST|onRequestPost)\b")),
    (LEAD, "a form is submitted", re.compile(r"onSubmit=|<form\b")),
]


def read_project(root):
    """{relative path: source with comments blanked}, and what was skipped."""
    files, skipped = {}, []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            if not n.endswith(EXTS):
                continue
            p = os.path.join(base, n)
            rel = os.path.relpath(p, root).replace("\\", "/")
            if IS_TEST.search(rel):
                continue
            try:
                if os.path.getsize(p) > MAX_FILE:
                    skipped.append(rel + " (too large)")
                    continue
                with io.open(p, encoding="utf-8", errors="replace") as f:
                    files[rel] = blank_comments(f.read())
            except OSError as e:
                skipped.append("%s (%s)" % (rel, e.__class__.__name__))
    return files, skipped


def tier_of(files):
    """(tier, [(why, file, line)]). The highest one with evidence wins."""
    found = []
    for tier, why, rx in EVIDENCE:
        for rel in sorted(files):
            m = rx.search(files[rel])
            if m:
                found.append((tier, why, rel, line_of(files[rel], m.start())))
                break
    best = max([TIERS.index(f[0]) for f in found] or [0])
    return TIERS[best], [f[1:] for f in found]


def applies(low, tier):
    return low != "never" and TIERS.index(low) <= TIERS.index(tier)


def assess(root, tier=None):
    files, skipped = read_project(root)
    if not files:
        return {"error": "no JavaScript or TypeScript source found in %s" % root}
    worked, why = tier_of(files)
    findings = []
    for rel in sorted(files):
        for sev, cid, line, what in check_file(rel, files[rel]):
            findings.append({"sev": sev, "id": cid, "file": rel, "line": line, "what": what})
    findings.sort(key=lambda f: (RANK[f["sev"]], f["id"], f["file"], f["line"]))
    t = tier or worked
    return {
        "root": os.path.abspath(root), "files": len(files), "skipped": skipped,
        "tier": t, "tier_worked_out": worked,
        "evidence": [{"why": w, "file": f, "line": l} for w, f, l in why],
        "findings": findings,
        "do": [dict(group=g, item=i, how=h) for g, i, low, h in ITEMS if applies(low, t)],
        "leave": [dict(group=g, item=i, how=h, never=low == "never")
                  for g, i, low, h in ITEMS if not applies(low, t)],
        "ask": [q for x in TIERS[:TIERS.index(t) + 1] for q in ASK.get(x, [])],
    }


def report(r):
    L = ["# Production readiness", "", "- Project: %s" % r["root"],
         "- Read: %d source files" % r["files"],
         "- Tier: **%s**, %s" % (r["tier"], TIER_SAYS[r["tier"]])]
    if r["tier"] != r["tier_worked_out"]:
        L.append("- The source says %s. The tier above was given by hand." % r["tier_worked_out"])
    for e in r["evidence"]:
        L.append("  - %s: %s:%d" % (e["why"], e["file"], e["line"]))
    for s in r["skipped"]:
        L.append("- **Not read:** %s" % s)
    L += ["", "## Found in the source", ""]
    if not r["findings"]:
        L.append("None of the %d patterns were seen. That is not the same as ready: "
                 "the list below still has to be settled." % len(CHECKS))
    shown = {}
    for f in r["findings"]:
        shown[f["id"]] = shown.get(f["id"], 0) + 1
        if shown[f["id"]] <= 6:
            L.append("- **%s** `%s` %s:%d. %s" % (f["sev"], f["id"], f["file"], f["line"], f["what"]))
    for cid, n in sorted(shown.items()):
        if n > 6:
            L.append("- and %d more `%s`, all in ready.json" % (n - 6, cid))
    if r["findings"]:
        L += ["", "These are text patterns. Open each one before changing it."]
    L += ["", "## Applies to this project", "", "| Item | Settled by |", "|---|---|"]
    L += ["| %s | %s |" % (i["item"], i["how"]) for i in r["do"]]
    L += ["", "## Leave out", "", "| Item | Why |", "|---|---|"]
    L += ["| %s | %s |" % (i["item"], ("not until needed: " + i["how"]) if i["never"]
                           else "nothing on this site needs it") for i in r["leave"]]
    if r["ask"]:
        L += ["", "## Only the owner can answer", ""] + ["- " + q for q in r["ask"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Production readiness, by tier")
    ap.add_argument("root")
    ap.add_argument("--out")
    ap.add_argument("--tier", choices=TIERS)
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        print("not a folder: %s" % a.root, file=sys.stderr)
        return 2
    r = assess(a.root, a.tier)
    if "error" in r:
        print(r["error"] + ". Nothing was checked.", file=sys.stderr)
        return 2
    md = report(r)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        for name, body in (("ready.md", md), ("ready.json", json.dumps(r, indent=1))):
            with io.open(os.path.join(a.out, name), "w", encoding="utf-8") as f:
                f.write(body)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(md)
    return 1 if any(f["sev"] == "BLOCKER" for f in r["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
