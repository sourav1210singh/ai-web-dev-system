# -*- coding: utf-8 -*-
"""Does the originality check catch borrowed copy without accusing honest copy?

Three of these checks exist because the first version of origin.py failed them
on its first real run, and the failures are the useful part of this file.

A class-attribute search for "menu" matched Wikipedia's
<html class="... vector-feature-main-menu-pinned ..."> and removed the document
to </html>: 973,315 characters in, 17 out. Every confirmation after that came
back "the phrase is not on that page", so a page carrying a lifted paragraph
read as clean. Class tokens are now compared whole.

The guard added against that then fired on a page that genuinely had nothing
but a nav and a footer, restored the chrome, counted fifteen words of postal
address as body copy, and reported the run as clean. A guard against losing a
real page must not invent content for a page that has none.

And one lifted sentence produced four findings, because four sliding windows of
it confirmed on the same page. They are one fact.

Everything here runs offline. The search engine and the page fetches are
stubbed, because a suite that needs the network is a suite that gets skipped,
and a flaky check is worse than a slow one.

    python origintest.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import origin as O  # noqa: E402

RESULTS = []


def ok(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("PASS " if cond else "FAIL ", name,
                       ("  [" + str(extra)[:120] + "]") if extra else ""))


NAV = "<nav><a href=/>Home</a><a href=/about>About</a></nav>"
FOOT = ('<div class="site-footer">Harbour Dental, 12 Sea Street, Whitstable '
        'CT5. Registered in England 04421190. Privacy. Cookies.</div>')


def page(body):
    return "<html><body>%s<main>%s</main>%s</body></html>" % (NAV, body, FOOT)


# ------------------------------------------------------------- the basics
ok("words are compared lowercased with the punctuation gone",
   O.norm("The Dentist's chair, again!") == ["the", "dentist's", "chair",
                                             "again"],
   O.norm("The Dentist's chair, again!"))
ok("a shingle is a run of eight words",
   O.shingles(["a"] * 10) == [" ".join(["a"] * 8)] * 3,
   len(O.shingles(["a"] * 10)))
ok("text shorter than a shingle produces none", O.shingles(["a", "b"]) == [])
# photosynthetic, organisms, convert, sunlight. Counted by hand after the first
# run of this check said four and the expectation said three: the expectation
# was the thing that was wrong.
ok("distinctiveness counts the words of six letters or more",
   O.distinctive("the quick brown photosynthetic organisms convert sunlight") == 4,
   O.distinctive("the quick brown photosynthetic organisms convert sunlight"))
ok("and nothing at all in a line of short words",
   O.distinctive("we can do it for you by the end of the day") == 0)

a_words = O.norm("one two three four five six seven eight nine ten eleven")
b_set = set(O.shingles(O.norm("zero one two three four five six seven eight "
                              "nine ten eleven twelve")))
run, quote = O.longest_run(a_words, b_set)
ok("the longest shared stretch is measured, not just the window size",
   run == 11, "%d words: %s" % (run, quote[:40]))

# ----------------------------------------------------- what counts as body
t = O.main_text(page("<p>Root canal work is done over two visits here.</p>"))
ok("the nav is not body copy", "About" not in t, t[:60])
ok("a footer div whose class token is exactly site-footer is not body copy",
   "Registered in England" not in t, t[:60])
ok("but the body itself survives", "Root canal work" in t, t[:60])

# The Wikipedia failure, as a check rather than a story.
#
# The first version of this check put the offending class on <html>, which the
# rule skips anyway, so a substring match passed it just as happily as a token
# match: the check could not tell the two apart. The class goes on a div that
# has to survive, which is the only shape that distinguishes them.
# Two blocks, so the rescue guard cannot stand in for the rule. A substring
# match removes the first block and leaves the second, which is more than the
# twenty words the guard waits for, so nothing is restored and the loss shows.
# The second version of this check was still passing a substring mutation
# because the guard quietly put the page back.
WIKIISH = ('<html class="client-nojs vector-feature-main-menu-pinned-'
           'clientpref-1"><body>'
           '<div class="vector-feature-main-menu-pinned-clientpref-1">'
           '<main><p>%s</p></main></div>'
           '<div class="prose"><p>%s</p></div>'
           '</body></html>'
           % (" ".join(["photosynthetic organisms convert sunlight"] * 60),
              " ".join(["a separate paragraph of its own"] * 8)))
t2 = O.main_text(WIKIISH)
ok("a class that merely contains 'menu' inside a longer token is left alone",
   len(O.norm(t2)) > 200, "%d words survived" % len(O.norm(t2)))
ok("and that check does not lean on the rescue guard to pass",
   len(O.norm(O.main_text(WIKIISH.replace(
       '<div class="prose">', '<div class="x">')))) > 200)

t3 = O.main_text("<html><body>%s%s</body></html>" % (NAV, FOOT))
ok("a page that is nothing but chrome yields no body copy at all",
   len(O.norm(t3)) == 0, "%d words" % len(O.norm(t3)))

BIG = "<p>" + " ".join(["genuine sentence about dentistry"] * 80) + "</p>"
t4 = O.main_text('<html><body><div class="nav">%s</div></body></html>' % BIG)
ok("but a real page emptied by the chrome rule is restored, not lost",
   len(O.norm(t4)) > 200, "%d words" % len(O.norm(t4)))

# --------------------------------------------------- the site's own pages
BODY = ("<p>Our %s surgery opens at eight on weekdays and keeps an emergency "
        "slot free every morning. Three chairs, one hygienist, and a ramp at "
        "the side entrance. Parking is free for two hours opposite.</p>")
twins = {"whitstable.html": O.main_text(page(BODY % "Whitstable")),
         "herne-bay.html": O.main_text(page(BODY % "Herne Bay"))}
f = O.self_pass(twins)
ok("two pages that are one body with the town swapped are a blocker",
   f and f[0]["sev"] == "BLOCKER" and f[0]["overlap"] >= 0.8,
   f[0]["msg"][:90] if f else "nothing found")
ok("and the report says how long the shared run is",
   f and f[0]["longest_run_words"] >= 20,
   f[0]["longest_run_words"] if f else 0)

diff = {"a.html": O.main_text(page("<p>Root canal work is done over two visits "
                                   "here, because we would rather dress the "
                                   "tooth than rush the filling.</p>")),
        "b.html": O.main_text(page("<p>Children under six are seen free on the "
                                   "NHS list. Bring the red book, and mention "
                                   "any inhaler before we start.</p>"))}
ok("pages that share only their nav and footer are not flagged",
   O.self_pass(diff) == [], O.self_pass(diff))

# --------------------------------------- the client's own words are theirs
OLDTEXT = ("Harbour Dental has looked after families in Whitstable since 1998. "
           "A mixed NHS and private practice with three surgeries and a "
           "hygienist, keeping one emergency appointment free each weekday.")
rebuilt = {"about.html": OLDTEXT}
owned, cover = O.source_pass(rebuilt, {"old/about.html": OLDTEXT})
ok("a page carried over from the old site is marked as carried over",
   cover["about.html"] == 1.0, cover)
ok("and none of its phrases go to the external pass",
   O.pick_phrases(rebuilt, owned, 12) == [],
   len(O.pick_phrases(rebuilt, owned, 12)))
ok("with no source given, the same page would have been searched in full",
   len(O.pick_phrases(rebuilt, set(), 12)) > 0,
   len(O.pick_phrases(rebuilt, set(), 12)))
_, cover2 = O.source_pass(rebuilt, {"old/other.html": "Something else entirely "
                                    "about a different business in another "
                                    "town that shares no wording with it."})
ok("a page that is NOT in the source is not marked as carried over",
   cover2["about.html"] == 0.0, cover2)

# ------------------------------------- a search result is not a finding
# Several distinct sentences, so several distinct phrases get picked and all
# confirm on the same site. With one sentence the merge check was vacuous: one
# phrase makes one record whether the merging works or not.
NEW = {"new.html": (
    "Bespoke orthodontic retainer fittings are taken in our Whitstable "
    "harbour surgery on Tuesday mornings only. "
    "Replacement denture relines are quoted before any impression is taken, "
    "including the laboratory charge nobody mentions. "
    "Emergency extractions under local anaesthetic are kept to one appointment "
    "wherever the surrounding bone allows it. "
    "Hygienist appointments run thirty minutes and include a periodontal "
    "pocket chart every second visit.")}
real_searx, real_confirm, real_fetch = O.searx, O.confirm, O.fetch
try:
    O.searx = lambda p, timeout=0: ["https://someone-else.test/page",
                                    "https://other.test/x"]
    O.confirm = lambda u, p, timeout=0: u.startswith("https://someone-else")
    O.fetch = lambda u, timeout=0: "<html><body><main><p>nothing</p></main></body></html>"
    w = O.web_pass(NEW, set(), 6, set())
    ok("a phrase confirmed on another site is reported",
       len(w["confirmed"]) == 1, w["confirmed"])
    ok("and all its windows are one finding, not four",
       len(w["confirmed"]) == 1
       and w["confirmed"][0].get("phrases", 0) >= 2,
       "%d record(s), %d phrase(s) merged into the first"
       % (len(w["confirmed"]),
          w["confirmed"][0].get("phrases", 0) if w["confirmed"] else 0))
    ok("a candidate the page did not actually contain is counted, not reported",
       w["unconfirmed"] == 0 or all(
           c["url"].startswith("https://someone-else") for c in w["confirmed"]),
       w["unconfirmed"])
    ok("the pass records that it ran", w["ran"] is True)

    O.confirm = lambda u, p, timeout=0: False
    w2 = O.web_pass(NEW, set(), 6, set())
    ok("nothing is reported when no candidate holds the phrase",
       w2["confirmed"] == [] and w2["unconfirmed"] > 0,
       "%d unconfirmed" % w2["unconfirmed"])

    O.confirm = lambda u, p, timeout=0: True
    w3 = O.web_pass(NEW, set(), 6, {"someone-else.test", "other.test"})
    ok("the site's own addresses are never counted against it",
       w3["confirmed"] == [] and w3["candidates"] == 0, w3["candidates"])

    def dead(p, timeout=0):
        raise IOError("connection refused")
    O.searx = dead
    w4 = O.web_pass(NEW, set(), 6, set())
    ok("an unreachable engine is recorded as not having run",
       w4["ran"] is False and w4["unreachable"], w4["unreachable"])

    # Nothing left to ask is not the same as being unable to ask. A job run
    # with --old-url covered every phrase from the source, and the report said
    # "no search engine answered", which was simply untrue: it was never asked.
    asked = []
    O.searx = lambda p, timeout=0: asked.append(p) or []
    owned_all = set(O.shingles(O.norm(NEW["new.html"])))
    w5 = O.web_pass(NEW, owned_all, 6, set())
    ok("a page wholly covered by the source asks nothing, and says so",
       w5["nothing_to_ask"] is True and w5["ran"] is False and asked == [],
       "%d search(es) made" % len(asked))
    ok("and that is not reported as an unreachable engine",
       not w5["unreachable"], w5["unreachable"])
finally:
    O.searx, O.confirm, O.fetch = real_searx, real_confirm, real_fetch

# ---------------------------------------------- what the exit code means
tmp = tempfile.mkdtemp(prefix="origintest-")
try:
    site = os.path.join(tmp, "site")
    os.makedirs(site)
    io.open(os.path.join(site, "whitstable.html"), "w",
            encoding="utf-8").write(page(BODY % "Whitstable"))
    io.open(os.path.join(site, "herne-bay.html"), "w",
            encoding="utf-8").write(page(BODY % "Herne Bay"))
    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    io.open(os.path.join(empty, "chrome.html"), "w",
            encoding="utf-8").write("<html><body>%s%s</body></html>" % (NAV, FOOT))

    def run(args, env=None):
        e = dict(os.environ)
        e.update(env or {})
        p = subprocess.run([sys.executable, "-I",
                            os.path.join(HERE, "origin.py")] + args,
                           capture_output=True, cwd=tmp, timeout=300, env=e)
        return p.returncode, ((p.stdout or b"") + (p.stderr or b"")).decode(
            "utf-8", "replace")

    rc, out = run([site, "--no-web"])
    ok("findings exit 1", rc == 1 and "BLOCKER" in out, "exit %d" % rc)
    ok("and the report says the external pass did not run",
       "SKIPPED" in out, out.strip().split("\n")[-1][:70])
    ok("and that no source was given", "NO SOURCE GIVEN" in out)

    rc, out = run([os.path.join(site, "whitstable.html"), "--no-web"])
    ok("one page on its own, with nothing to compare, exits 0",
       rc == 0, "exit %d" % rc)

    rc, out = run([empty])
    ok("a run that found no body copy exits 2, never 0",
       rc == 2 and "NOT CHECKED" in out, "exit %d %s" % (rc, out[:60]))

    rc, out = run([os.path.join(site, "whitstable.html"), "--sample", "2"],
                  {"SEARXNG_URL": "http://127.0.0.1:9"})
    ok("an external pass that could not run exits 2, never 0",
       rc == 2 and "COULD NOT RUN" in out, "exit %d %s" % (rc, out[:60]))

    rc, out = run(["--help"])
    ok("--help is not an error", rc == 0 and "originality" not in out[:1],
       "exit %d" % rc)
    rc, out = run(["no-such-page-anywhere.html", "--no-web"])
    ok("a target that does not exist exits 2", rc == 2, "exit %d" % rc)

    qa = os.path.join(tmp, "qa")
    rc, out = run([site, "--no-web", "--out", qa])
    ok("it writes origin.json and origin.md where it was told",
       os.path.isfile(os.path.join(qa, "origin.json"))
       and os.path.isfile(os.path.join(qa, "origin.md")),
       sorted(os.listdir(qa)) if os.path.isdir(qa) else "no qa dir")
    md = io.open(os.path.join(qa, "origin.md"), encoding="utf-8").read()
    ok("the report warns that no source was given on a rebuild",
       "NO SOURCE GIVEN" in md)
    ok("and says the quotes are shown normalised, which is how they matched",
       "lowercased" in md)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

passed = sum(1 for r in RESULTS if r)
print("\n%d/%d checks passed" % (passed, len(RESULTS)))
sys.exit(0 if passed == len(RESULTS) else 1)
