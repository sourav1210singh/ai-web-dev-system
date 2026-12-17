# -*- coding: utf-8 -*-
"""Is this copy the site's own, or did it come from somewhere else?

    python origin.py <page-or-dir-or-url> [more...] [options]

      --source PATH   Text that is ALLOWED to be reproduced: the client's own
                      old pages, a supplied content pack, anything they own.
                      Repeatable. Directory, file or URL.
      --out DIR       Write origin.json and origin.md here.
      --no-web        Skip the external pass. Self-overlap still runs.
      --sample N      How many phrases to put to a search engine (default 12).
      --json          Print the JSON to stdout.

WHY THIS EXISTS, AND WHAT IT IS NOT

A site built by a model is written by something that read the web, and it will
sometimes hand back a sentence the web already has. The client's visitor does
not care how it happened: a page carrying someone else's paragraph is a page
that can be taken down, outranked, or complained about. The copy on a site
should be the site's own.

This is NOT an AI detector and it does not score "how AI it reads". That is
copy.py's half of the job, next door in this same skill: filler vocabulary,
empty sentences, uniform cadence. This half asks a narrower and answerable
question, which is whether these exact words already exist elsewhere.

THE ONE EXEMPTION THAT MATTERS

When an existing client site is rebuilt, the new pages carry the old pages'
words on purpose. That is the job, not a defect, and migration-parity exists to
insist on it. So anything reachable through --source is marked as theirs and
taken out before the external pass runs. What is left is the text this build
actually wrote, and that is the only text judged for originality.

A run with no --source on a rebuild would therefore report the client's own
copy as taken from the client's own site. The report says, in its first lines,
how much of the text was covered by a source, so that mistake is visible rather
than buried.

WHY A SEARCH RESULT IS NOT A FINDING

The local SearxNG was measured before this was written. A quoted phrase that
really exists returned forty results; invented phrases returned none, except
one invented phrase that returned twenty once and zero a minute later. Some
engine behind it ignores the quotes, intermittently.

A check built on that count would be flaky, and a flaky check is worse than a
slow one because it gets believed when it is quiet and ignored when it is not.
So a search result here is a CANDIDATE. The candidate page is then fetched and
the phrase looked for in its actual text. Only a phrase found in the page it
was said to be on is reported. Everything else is counted and printed as
unconfirmed, never as a finding.

WHY SITE CHROME IS CUT BY POSITION, NOT BY FREQUENCY

Every page shares its nav, header and footer, so pairwise overlap without
removing them says every page is a duplicate of every other. The obvious fix is
to drop any phrase that appears on most pages. That fix is wrong here, and
wrong in the exact way this whole system exists to catch: thirty location pages
carrying one body with the town swapped share that body on 100 percent of
pages, so frequency would throw away the very thing being looked for. Chrome is
removed by where it sits in the document instead.

EXIT CODES

    0  checked, nothing found
    1  findings
    2  the external pass was asked for and could not run (no search engine
       reachable). NOT clean: the check did not happen. Start SearxNG with
       C:\\Claude-Code\\searxng-local\\start-searxng-hidden.vbs, or run the
       phrases through a search tool by hand, or pass --no-web to say plainly
       that only self-overlap was checked.
"""
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

SEARX = os.environ.get("SEARXNG_URL", "http://127.0.0.1:8888")
UA = "originality-check/1.0"
N = 8                      # words in a shingle
RUN_BLOCKER = 12           # a confirmed run this long on another domain
TIMEOUT = 25

# Removed by position, never by how often it appears. See the module docstring.
CHROME = ("nav", "header", "footer", "aside", "script", "style", "noscript",
          "template", "svg", "form", "select", "option")

# Whole class tokens only, never a substring of one.
CHROME_CLASS = frozenset((
    "nav", "navbar", "navigation", "main-nav", "site-nav", "menu", "main-menu",
    "site-menu", "header", "site-header", "page-header", "masthead",
    "footer", "site-footer", "page-footer", "colophon", "breadcrumb",
    "breadcrumbs", "cookie", "cookie-banner", "cookie-notice", "skip-link",
    "screen-reader-text", "sr-only", "visually-hidden"))


def fetch(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(3000000)
    enc = "utf-8"
    ct = ""
    try:
        ct = r.headers.get("Content-Type") or ""
    except Exception:
        pass
    m = re.search(r"charset=([\w-]+)", ct, re.I)
    if m:
        enc = m.group(1)
    return raw.decode(enc, "replace")


def main_text(html):
    """The words a visitor reads, with the furniture taken out."""
    s = html
    for tag in CHROME:
        s = re.sub(r"(?is)<%s\b.*?</%s\s*>" % (tag, tag), " ", s)
        s = re.sub(r"(?is)<%s\b[^>]*/?>" % tag, " ", s)
    before_class = s
    # A container whose class is EXACTLY a chrome name, for the pages that use
    # divs instead of the semantic tags above.
    #
    # This was a substring search over the class attribute, and it matched
    # Wikipedia's <html class="... vector-feature-main-menu-pinned ..."> on the
    # word "menu", then ate the document to </html>: 973,315 characters in,
    # 17 out, and every confirmation silently came back "phrase not present".
    # So the attribute is split into tokens and each compared whole, and the
    # rule is kept off html and body where a wrong match costs everything.
    def drop_chrome(m):
        tag = m.group(1).lower()
        if tag in ("html", "body", "main", "article"):
            return m.group(0)
        attrs = m.group(2) or ""
        role = re.search(r'role\s*=\s*"([^"]*)"', attrs, re.I)
        if role and role.group(1).strip().lower() in (
                "navigation", "banner", "contentinfo"):
            return " "
        cls = re.search(r'class\s*=\s*"([^"]*)"', attrs, re.I)
        if cls and any(t.lower() in CHROME_CLASS for t in cls.group(1).split()):
            return " "
        return m.group(0)

    s = re.sub(r"(?is)<(div|section|ul|aside|p|span)\b([^>]*)>.*?</\1\s*>",
               drop_chrome, s)
    # No stage of this is allowed to take the page with it. A rule that removes
    # nearly everything has matched something it should not have, and silently
    # returning an empty page turns every later check into a vacuous pass.
    #
    # The threshold is 200 words, not a handful. At five it fired on a page
    # that genuinely had nothing but a nav and a footer, restored the chrome,
    # counted fifteen words of address and cookie notice as body copy, and
    # reported the run as clean. A guard against losing a real page must not
    # invent content for a page that has none.
    after = len(re.sub(r"(?s)<[^>]+>", " ", s).split())
    stood = len(re.sub(r"(?s)<[^>]+>", " ", before_class).split())
    if after < 20 and stood > 200:
        sys.stderr.write("chrome rule emptied a page of %d words, using the "
                         "markup as it stood before it\n" % stood)
        s = before_class
    s = re.sub(r"(?s)<!--.*?-->", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&rsquo;", "'"),
                 ("&ldquo;", '"'), ("&rdquo;", '"')):
        s = s.replace(a, b)
    s = re.sub(r"&#x?[0-9a-fA-F]+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm(text):
    """Words, lowercased, punctuation gone. What two pages are compared on."""
    t = text.lower()
    t = re.sub(r"[\u2018\u2019\u201c\u201d]", "'", t)
    t = re.sub(r"[^a-z0-9'\s]+", " ", t)
    return [w for w in t.split() if w]


def shingles(words, n=N):
    return [" ".join(words[i:i + n]) for i in range(0, max(0, len(words) - n + 1))]


def longest_run(a_words, b_set, n=N):
    """Longest stretch of a_words whose every window is also in b_set."""
    best, run, start, best_at = 0, 0, 0, 0
    sh = shingles(a_words, n)
    for i, s in enumerate(sh):
        if s in b_set:
            if run == 0:
                start = i
            run += 1
            if run > best:
                best, best_at = run, start
        else:
            run = 0
    if not best:
        return 0, ""
    return best + n - 1, " ".join(a_words[best_at:best_at + best + n - 1])


# --------------------------------------------------------------- loading
def is_url(p):
    return p.startswith("http://") or p.startswith("https://")


def load_one(path):
    if is_url(path):
        return main_text(fetch(path))
    raw = io.open(path, encoding="utf-8", errors="replace").read()
    if path.lower().endswith((".html", ".htm", ".xhtml")):
        return main_text(raw)
    if path.lower().endswith((".md", ".markdown")):
        raw = re.sub(r"(?s)```.*?```", " ", raw)
        raw = re.sub(r"[#*_>`\[\]()!]", " ", raw)
    return re.sub(r"\s+", " ", raw).strip()


def collect(targets):
    """{label: text} for every page named, directory walked or URL given."""
    out = {}
    for t in targets:
        if is_url(t):
            try:
                out[t] = load_one(t)
            except Exception as e:
                out[t] = ""
                sys.stderr.write("could not read %s: %s\n" % (t, str(e)[:80]))
            continue
        if os.path.isdir(t):
            for root, dirs, files in os.walk(t):
                dirs[:] = [d for d in dirs
                           if d not in ("node_modules", ".git", "qa", "dist",
                                        "build", ".next", "assets", "images")]
                for f in sorted(files):
                    if f.lower().endswith((".html", ".htm", ".md", ".txt")):
                        p = os.path.join(root, f)
                        out[os.path.relpath(p, t).replace("\\", "/")] = load_one(p)
        elif os.path.isfile(t):
            out[os.path.basename(t)] = load_one(t)
        else:
            sys.stderr.write("no such page: %s\n" % t)
    return out


# ------------------------------------------------------------ the passes
def self_pass(pages):
    """Pages that are each other's copy, which is the AI location-page shape."""
    out = []
    sets = {k: set(shingles(norm(v))) for k, v in pages.items()}
    names = sorted(k for k in sets if len(sets[k]) >= 4)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            sa, sb = sets[a], sets[b]
            shared = sa & sb
            if not shared:
                continue
            frac = len(shared) / float(min(len(sa), len(sb)))
            run, quote = longest_run(norm(pages[a]), sb)
            if frac >= 0.80:
                sev = "BLOCKER"
            elif frac >= 0.50:
                sev = "MAJOR"
            elif frac >= 0.30:
                sev = "MINOR"
            else:
                continue
            out.append({
                "sev": sev, "kind": "same-words-twice", "a": a, "b": b,
                "overlap": round(frac, 3), "longest_run_words": run,
                "quote": quote[:220],
                "msg": "%s and %s share %d%% of their wording, and a run of %d "
                       "words." % (a, b, round(frac * 100), run)})
    out.sort(key=lambda r: -r["overlap"])
    return out


def source_pass(pages, sources):
    """What is the client's own, and therefore not this build's to answer for."""
    owned = set()
    for v in sources.values():
        owned |= set(shingles(norm(v)))
    cover = {}
    for k, v in pages.items():
        sh = set(shingles(norm(v)))
        if not sh:
            cover[k] = None
            continue
        cover[k] = round(len(sh & owned) / float(len(sh)), 3)
    return owned, cover


def searx(phrase, timeout=TIMEOUT):
    """Candidate URLs for an exact phrase. Raises if no engine is reachable."""
    q = urllib.parse.urlencode({"q": '"%s"' % phrase, "format": "json"})
    req = urllib.request.Request(SEARX + "/search?" + q,
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read(4000000).decode("utf-8", "replace"))
    return [x.get("url") for x in (d.get("results") or []) if x.get("url")]


def confirm(url, phrase, timeout=TIMEOUT):
    """Is the phrase actually on that page? The search engine's word is not
    evidence: one of them ignores the quotes, intermittently, measured."""
    try:
        text = " ".join(norm(main_text(fetch(url, timeout))))
    except Exception:
        return None
    return phrase in text


def pick_phrases(pages, owned, sample):
    """The most distinctive new phrases, spread across the pages."""
    picks = []
    per = max(1, sample // max(1, len(pages)))
    for k in sorted(pages):
        words = norm(pages[k])
        new = [s for s in shingles(words) if s not in owned]
        if not new:
            continue
        # Longest words first: a phrase of common short words is everywhere.
        new.sort(key=lambda s: -sum(len(w) for w in s.split()))
        seen, took = set(), 0
        for s in new:
            head = s.split()[0]
            if head in seen:
                continue
            seen.add(head)
            picks.append((k, s))
            took += 1
            if took >= per:
                break
    return picks[:sample]


def web_pass(pages, owned, sample, own_hosts):
    """Phrases of this build's own writing that already exist elsewhere."""
    picks = pick_phrases(pages, owned, sample)
    res = {"asked": len(picks), "searched": 0, "candidates": 0,
           "confirmed": [], "unconfirmed": 0, "unreachable": [], "ran": False,
           "nothing_to_ask": False}
    seen = {}
    if not picks:
        # Every phrase was covered by --source, so there is nothing of this
        # build's own writing to ask about. That is a finished answer on a full
        # migration, and it is NOT the same as the engine being unreachable.
        # Reporting it as "no search engine answered" was a false statement
        # produced by this file, caught running a job with --old-url set.
        res["nothing_to_ask"] = True
        return res
    for page, phrase in picks:
        try:
            urls = searx(phrase)
        except Exception as e:
            res["unreachable"].append(str(e)[:90])
            break
        res["ran"] = True
        res["searched"] += 1
        for u in urls[:4]:
            host = urllib.parse.urlparse(u).netloc.lower().replace("www.", "")
            if host in own_hosts:
                continue
            res["candidates"] += 1
            got = confirm(u, phrase)
            if got is True:
                # One lifted sentence produced four findings on the first real
                # run, because four sliding windows of it all confirmed on the
                # same page. They are one fact, so they are kept as one.
                key = (page, host)
                rec = seen.get(key)
                if rec is None:
                    seen[key] = {"page": page, "phrase": phrase, "url": u,
                                 "words": len(phrase.split()), "phrases": 1}
                else:
                    rec["phrases"] += 1
                    if distinctive(phrase) > distinctive(rec["phrase"]):
                        rec["phrase"] = phrase
                break
            if got is False:
                res["unconfirmed"] += 1

    # How long the shared stretch really is. An eight-word window is the
    # smallest thing this looks for, not the size of what was taken, and the
    # difference between eight words and forty is the difference between a
    # coincidence and a paragraph. One extra fetch per site to find out.
    for rec in seen.values():
        try:
            other = set(shingles(norm(main_text(fetch(rec["url"])))))
            run, quote = longest_run(norm(pages[rec["page"]]), other)
            if run > rec["words"]:
                rec["words"], rec["phrase"] = run, quote
        except Exception:
            pass
    res["confirmed"] = sorted(seen.values(), key=lambda r: -r["words"])
    return res


def distinctive(phrase):
    """How unlikely this run is to be a coincidence: long words carry it."""
    return sum(1 for w in phrase.split() if len(w) >= 6)


def build_report(pages, sources, want_web, sample):
    own_hosts = set()
    for k in list(pages) + list(sources):
        if is_url(k):
            own_hosts.add(urllib.parse.urlparse(k).netloc.lower()
                          .replace("www.", ""))
    owned, cover = source_pass(pages, sources)
    findings = self_pass(pages)
    web = {"ran": False, "asked": 0, "searched": 0, "candidates": 0,
           "confirmed": [], "unconfirmed": 0, "unreachable": [],
           "skipped": not want_web}
    if want_web:
        web = web_pass(pages, owned, sample, own_hosts)
        web["skipped"] = False
        for c in web["confirmed"]:
            d = distinctive(c["phrase"])
            findings.append({
                "sev": "BLOCKER" if d >= 3 else "MAJOR",
                "kind": "words-already-elsewhere", "a": c["page"],
                "b": c["url"], "overlap": None,
                "longest_run_words": c["words"], "quote": c["phrase"],
                "msg": "%s carries a run of %d words that is also on %s, "
                       "confirmed by reading that page.%s"
                       % (c["page"], c["words"], c["url"],
                          "" if c.get("phrases", 1) < 2 else
                          " %d separate phrases from this page confirmed there."
                          % c["phrases"])})
    words_total = sum(len(norm(v)) for v in pages.values())
    covered = [k for k, c in cover.items() if c is not None and c >= 0.60]
    return {
        "pages": len(pages),
        "words": words_total,
        "sources": len(sources),
        "source_coverage": cover,
        "mostly_migrated": sorted(covered),
        "web": web,
        "findings": findings,
        "blockers": sum(1 for f in findings if f["sev"] == "BLOCKER"),
        "checked_externally": bool(web.get("ran")),
    }


def write_md(d, path):
    L = []
    L.append("# Whose words these are")
    L.append("")
    L.append("%d page(s), %d word(s) of body copy, %d source page(s) given."
             % (d["pages"], d["words"], d["sources"]))
    L.append("")
    L.append("Quotes below are shown as they were compared: lowercased, with "
             "punctuation removed. That is how two pages are matched, so it is "
             "what the match actually was.")
    L.append("")
    if not d["sources"]:
        L.append("NO SOURCE GIVEN. Every word here is treated as this build's "
                 "own. If this is a rebuild of an existing site, pass the old "
                 "pages with --source or the client's own copy will be read "
                 "back to them as taken from someone else.")
    else:
        L.append("Pages mostly carried over from the source, and so not this "
                 "build's to answer for: %s"
                 % (", ".join(d["mostly_migrated"]) or "none"))
    L.append("")
    w = d["web"]
    if w.get("skipped"):
        L.append("THE EXTERNAL PASS DID NOT RUN. --no-web was given, so this "
                 "report covers overlap between these pages only. It says "
                 "nothing about whether the words exist elsewhere.")
    elif w.get("nothing_to_ask"):
        L.append("NOTHING TO ASK EXTERNALLY. Every phrase on these pages was "
                 "covered by the source, so there is none of this build's own "
                 "writing to look for elsewhere. On a full migration that is "
                 "the finished answer, not a gap.")
    elif not w.get("ran"):
        L.append("THE EXTERNAL PASS COULD NOT RUN: no search engine answered. "
                 "%s This is not a clean result. Start SearxNG, or put the "
                 "phrases through a search tool by hand."
                 % ("; ".join(w.get("unreachable") or [])[:140]))
    else:
        L.append("Asked %d phrase(s), searched %d, opened %d candidate page(s), "
                 "confirmed %d, and did not confirm %d (the engine offered them, "
                 "the page did not contain the phrase)."
                 % (w["asked"], w["searched"], w["candidates"],
                    len(w["confirmed"]), w["unconfirmed"]))
    L.append("")
    if not d["findings"]:
        L.append("No overlap found above the reporting threshold.")
    for f in d["findings"]:
        L.append("## %s  %s" % (f["sev"], f["kind"]))
        L.append("")
        L.append(f["msg"])
        if f.get("quote"):
            L.append("")
            L.append("> " + f["quote"])
        L.append("")
    io.open(path, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0 if argv else 2

    def opt_all(flag):
        out, i = [], 0
        while i < len(argv):
            if argv[i] == flag and i + 1 < len(argv):
                out.append(argv[i + 1])
                i += 2
            else:
                i += 1
        return out

    srcs = opt_all("--source")
    outs = opt_all("--out")
    samples = opt_all("--sample")
    skip = {"--source", "--out", "--sample"}
    targets, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a in skip:
            i += 2
            continue
        if not a.startswith("--"):
            targets.append(a)
        i += 1
    if not targets:
        sys.stderr.write("nothing to check. Give a page, a directory or a URL.\n")
        return 2
    try:
        sample = int(samples[0]) if samples else 12
    except ValueError:
        sample = 12

    pages = collect(targets)
    pages = {k: v for k, v in pages.items() if v}
    if not pages:
        # Still write the report. A caller that asked for --out and got no file
        # cannot tell "nothing was wrong" from "nothing happened", and fix-job
        # hit exactly that: the job said originality ran and there was no
        # origin.json anywhere to read.
        if outs:
            od = outs[0]
            if not os.path.isdir(od):
                os.makedirs(od)
            blank = {"pages": 0, "words": 0, "sources": 0, "findings": [],
                     "blockers": 0, "checked_externally": False,
                     "source_coverage": {}, "mostly_migrated": [],
                     "not_checked": "no body copy was found at %s"
                                    % ", ".join(targets)[:200],
                     "web": {"ran": False, "skipped": False, "asked": 0,
                             "searched": 0, "candidates": 0, "confirmed": [],
                             "unconfirmed": 0, "unreachable": []}}
            io.open(os.path.join(od, "origin.json"), "w", encoding="utf-8",
                    newline="\n").write(json.dumps(blank, indent=2,
                                                   sort_keys=True))
            io.open(os.path.join(od, "origin.md"), "w", encoding="utf-8",
                    newline="\n").write(
                "# Whose words these are\n\nNOT CHECKED. No body copy was "
                "found at %s, so nothing was compared. This is not a clean "
                "result.\n" % ", ".join(targets)[:200])
        # The leakcheck lesson, written into this file deliberately: a check
        # that found nothing to look at reported CLEAN here for a month. An
        # empty run is a failed run, not a passed one.
        sys.stderr.write("NOT CHECKED: none of those targets held any body "
                         "copy. This is not a clean result.\n")
        return 2
    sources = {k: v for k, v in collect(srcs).items() if v} if srcs else {}

    d = build_report(pages, sources, "--no-web" not in argv, sample)

    if outs:
        od = outs[0]
        if not os.path.isdir(od):
            os.makedirs(od)
        io.open(os.path.join(od, "origin.json"), "w", encoding="utf-8",
                newline="\n").write(json.dumps(d, indent=2, sort_keys=True))
        write_md(d, os.path.join(od, "origin.md"))
    if "--json" in sys.argv:
        print(json.dumps(d, indent=2, sort_keys=True))
        return 1 if d["findings"] else 0

    print("%d page(s), %d word(s), %d source page(s)."
          % (d["pages"], d["words"], d["sources"]))
    if not d["sources"]:
        print("NO SOURCE GIVEN: every word treated as this build's own.")
    elif d["mostly_migrated"]:
        print("Carried over from the source: %s"
              % ", ".join(d["mostly_migrated"]))
    w = d["web"]
    if w.get("skipped"):
        print("EXTERNAL PASS SKIPPED (--no-web). Self-overlap only.")
    elif w.get("nothing_to_ask"):
        print("NOTHING TO ASK EXTERNALLY: every phrase came from the source.")
    elif not w.get("ran"):
        print("EXTERNAL PASS COULD NOT RUN: no search engine answered.")
    else:
        print("Searched %d phrase(s), opened %d page(s), confirmed %d, "
              "unconfirmed %d." % (w["searched"], w["candidates"],
                                   len(w["confirmed"]), w["unconfirmed"]))
    for f in d["findings"]:
        print("%-8s %-24s %s" % (f["sev"], f["kind"], f["msg"][:96]))
    if d["findings"]:
        print("\n%d finding(s), %d blocker(s)."
              % (len(d["findings"]), d["blockers"]))
        return 1
    if not w.get("ran") and not w.get("skipped") \
            and not w.get("nothing_to_ask"):
        return 2
    print("\nNothing found above the reporting threshold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
