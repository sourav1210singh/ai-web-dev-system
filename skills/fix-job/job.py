# -*- coding: utf-8 -*-
"""The fix job runner: state, parallel diagnosis, and a before/after diff.

    python job.py new <name> --domain <d> [--dir <project>] [--route <r>]
    python job.py diagnose <id>              # all checks at once, saved
    python job.py gate <id> --awaiting user-paste --note "prompt file path"
    python job.py resume <id>                # user has done their part
    python job.py verify <id>                # re-check, diff against before
    python job.py watch <id>                 # live site: what changed since last time
    python job.py status [<id>] | list
    python job.py close <id> --summary "..."

What this does and does not do. It holds the state, runs the deterministic
checks in parallel, and diffs the result against the snapshot taken before the
change. It does not decide anything. Reading the project, writing the prompt,
judging a screenshot and talking to the client are Claude's work, and the
skill beside this file says how.

The gate stage exists because a Lovable prompt is never sent by Claude and a
WordPress session is opened by the user. The job waits there on purpose.
"""
import io, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(HERE)
CHECK = os.path.join(SKILLS, "launch-files", "check.py")
RQA = os.path.join(SKILLS, "responsive-qa", "rqa.js")
PERF = os.path.join(SKILLS, "responsive-qa", "perf.js")
A11Y = os.path.join(SKILLS, "responsive-qa", "a11y.js")
ANALYTICS = os.path.join(SKILLS, "forms-and-leads", "analytics.js")
SECURITY = os.path.join(SKILLS, "security-pass", "security.js")
EXPOSURE = os.path.join(SKILLS, "security-pass", "exposure.js")
SEO = os.path.join(SKILLS, "seo-complete", "seo.js")
ORIGIN = os.path.join(SKILLS, "copy-standards", "origin.py")
STUDY = os.path.join(SKILLS, "study-reference", "study.js")
LOOK = os.path.join(SKILLS, "web-build-standards", "look.js")
MAIL = os.path.join(SKILLS, "forms-and-leads", "mail.py")
ROLLBACK = os.path.join(HERE, "rollback.py")
PARITY = os.path.join(SKILLS, "migration-parity", "parity.py")

# Each type runs its own checks and takes its own path. intake changes
# nothing, so it has no gate and no verify. golive refuses to close while a
# blocker is still standing, because that is the whole point of a launch gate.
JOB_TYPES = {
    "fix": {
        "stages": ["route", "read", "diagnose", "apply", "verify", "close"],
        "checks": ["launch", "responsive", "parity"],
        "gate": True, "strict": False,
        "what": "something on a live site is wrong and has to change",
    },
    "intake": {
        "stages": ["recon", "diagnose", "report", "close"],
        # security reads only, and a key left in a new client's bundle is the
        # most valuable thing there is to find on day one.
        "checks": ["recon", "launch", "responsive", "security",
                   "exposure"],
        "gate": False, "strict": False,
        "what": "a new client: find out what exists before touching anything",
    },
    "golive": {
        "stages": ["diagnose", "apply", "verify", "close"],
        # rollback is a precondition of the launch rather than a measurement
        # of the site, which is why it belongs to this type alone.
        "checks": ["launch", "responsive", "parity", "security", "rollback",
                   "seo", "mail", "exposure", "originality"],
        "gate": True, "strict": True,
        "what": "the launch gate: nothing ships with a blocker standing",
    },
    # Why has traffic fallen. A diagnosis, not a fix: it changes nothing and
    # ends with a prioritised plan. The checks are the ones that can actually
    # be measured from here - the Search Console half is human work and the
    # skill says so rather than pretending otherwise.
    "drop": {
        "stages": ["recon", "diagnose", "report", "close"],
        "checks": ["recon", "launch", "seo", "security", "mail"],
        "gate": False, "strict": False,
        "what": "rankings or traffic fell: find out why before changing anything",
    },
    # A job that ends at handover is a job that finds out from the client.
    # This one is meant to be run again on the same id, weekly, and it reports
    # what has CHANGED rather than producing another audit nobody reads.
    # Building a site, as one job, from one request. Everything else here
    # starts from a site that already exists: fix and drop diagnose a live one,
    # intake reads a new client's, golive gates a launch, watch guards what
    # shipped. There was no type for the work itself, so a build was never a
    # job, which is why the launch gate was reached by somebody remembering to
    # reach it. strict, because a site with a blocker standing is not built.
    "build": {
        "stages": ["route", "read", "apply", "verify", "close"],
        # look is the only check that asks whether anybody designed it. Every
        # other one passes an empty white page. parity runs when the job was
        # opened with --old-url, which is what makes a rebuild a rebuild.
        "checks": ["launch", "responsive", "look", "parity", "perf", "a11y",
                   "seo", "security", "exposure", "analytics", "originality"],
        "gate": True, "strict": True,
        "what": "a new site or a redesign, built here, from one request",
    },
    "watch": {
        "stages": ["diagnose", "report"],
        "checks": ["launch", "responsive", "perf", "a11y", "analytics",
                   "security", "seo", "mail", "exposure", "originality"],
        "gate": False, "strict": False,
        "what": "a site that is already live: has anything broken since last time",
    },
}
# The checks a snapshot can actually produce. Kept here so a type naming a
# check nothing runs is a test failure rather than a quiet gap: a job would
# list the check, run nothing for it, and report no problems found, which reads
# exactly like a check that passed.
CHECK_NAMES = ("launch", "responsive", "parity", "recon", "perf", "a11y",
               "analytics", "security", "exposure", "rollback", "seo", "mail",
               "originality", "look")

ROUTES = ("lovable", "wordpress", "direct")


def spec(job):
    return JOB_TYPES.get(job.get("type") or "fix", JOB_TYPES["fix"])


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def jobs_dir(project):
    d = os.path.join(project, ".claude-context", "jobs")
    os.makedirs(d, exist_ok=True)
    return d


def find(job_id, project):
    p = os.path.join(jobs_dir(project), job_id + ".json")
    if not os.path.isfile(p):
        return None, p
    return json.loads(io.open(p, encoding="utf-8").read()), p


def save(job, path):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(job, indent=1, ensure_ascii=False) + "\n")


def log(job, line):
    job.setdefault("history", []).append("%s  %s" % (now(), line))


# --- the deterministic checks, run together -----------------------------
def run_check(domain):
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", "-I", CHECK, domain],
                           capture_output=True, text=True, timeout=240)
        return p.stdout or p.stderr
    except Exception as e:
        return "check.py could not run: %s" % e


def run_rqa(url, out):
    if not os.path.isfile(RQA):
        return {"error": "rqa.js not found"}
    try:
        subprocess.run(["node", RQA, url, "--out", out],
                       capture_output=True, text=True, timeout=600)
    except Exception as e:
        return {"error": "rqa.js could not run: %s" % e}
    f = os.path.join(out, "findings.json")
    if not os.path.isfile(f):
        return {"error": "rqa.js produced no findings.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "findings.json unreadable: %s" % e}


def run_perf(url, out):
    """What the page costs to load. Returns the parsed report or an error."""
    if not os.path.isfile(PERF):
        return {"error": "perf.js not found"}
    try:
        subprocess.run(["node", PERF, url, "--out", out],
                       capture_output=True, text=True, timeout=600)
    except Exception as e:
        return {"error": "perf.js could not run: %s" % e}
    f = os.path.join(out, "perf.json")
    if not os.path.isfile(f):
        return {"error": "perf.js produced no perf.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "perf.json unreadable: %s" % e}


def run_a11y(url, out):
    if not os.path.isfile(A11Y):
        return {"error": "a11y.js not found"}
    try:
        subprocess.run(["node", A11Y, url, "--out", out],
                       capture_output=True, text=True, timeout=900)
    except Exception as e:
        return {"error": "a11y.js could not run: %s" % e}
    f = os.path.join(out, "a11y.json")
    if not os.path.isfile(f):
        return {"error": "a11y.js produced no a11y.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "a11y.json unreadable: %s" % e}


def run_analytics(url, out):
    if not os.path.isfile(ANALYTICS):
        return {"error": "analytics.js not found"}
    try:
        subprocess.run(["node", ANALYTICS, url, "--out", out],
                       capture_output=True, text=True, timeout=420)
    except Exception as e:
        return {"error": "analytics.js could not run: %s" % e}
    f = os.path.join(out, "analytics.json")
    if not os.path.isfile(f):
        return {"error": "analytics.js produced no analytics.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "analytics.json unreadable: %s" % e}


def run_security(url, out):
    if not os.path.isfile(SECURITY):
        return {"error": "security.js not found"}
    try:
        subprocess.run(["node", SECURITY, url, "--out", out],
                       capture_output=True, text=True, timeout=420)
    except Exception as e:
        return {"error": "security.js could not run: %s" % e}
    f = os.path.join(out, "security.json")
    if not os.path.isfile(f):
        return {"error": "security.js produced no security.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "security.json unreadable: %s" % e}


def run_exposure(url, out):
    """What a request with no login can read. See security-pass/SKILL.md.

    Separate from run_security because the question is different: security.js
    reads what the server sent to the browser, this reads what the server will
    hand to anybody who asks without logging in. A launch gate that checks the
    headers and never checks whether the customer table answers a public
    request is a gate with a hole in the middle of it.
    """
    if not os.path.isfile(EXPOSURE):
        return {"error": "exposure.js not found"}
    try:
        subprocess.run(["node", EXPOSURE, url, "--out", out],
                       capture_output=True, text=True, timeout=420)
    except Exception as e:
        return {"error": "exposure.js could not run: %s" % e}
    f = os.path.join(out, "exposure.json")
    if not os.path.isfile(f):
        return {"error": "exposure.js produced no exposure.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "exposure.json unreadable: %s" % e}


def run_look(url, out):
    """Was the page designed, measured. study.js reads it, look.js judges it."""
    if not (os.path.isfile(STUDY) and os.path.isfile(LOOK)):
        return {"error": "study.js or look.js not found"}
    try:
        subprocess.run(["node", STUDY, url, "--out", out, "--full"],
                       capture_output=True, text=True, timeout=600)
        subprocess.run(["node", LOOK, os.path.join(out, "spec.json"),
                        "--out", out],
                       capture_output=True, text=True, timeout=60)
    except Exception as e:
        return {"error": "the look check could not run: %s" % e}
    f = os.path.join(out, "look.json")
    if not os.path.isfile(f):
        return {"error": "look.js produced no look.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "look.json unreadable: %s" % e}


def look_problems(data):
    if not isinstance(data, dict) or data.get("error"):
        return ["look: %s" % (data or {}).get("error", "did not run")]
    return ["%s: %s, %s" % (f.get("level"), f.get("what"), f.get("detail"))
            for f in data.get("findings") or [] if f.get("level") == "MAJOR"]


def run_mail(domain):
    """Will the client's mail authenticate. Takes a domain, not a URL."""
    if not os.path.isfile(MAIL):
        return {"error": "mail.py not found"}
    host = re.sub(r"^https?://", "", domain or "").strip("/").split("/")[0]
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", MAIL, host, "--json"],
                           capture_output=True, text=True, timeout=300)
    except Exception as e:
        return {"error": "mail.py could not run: %s" % e}
    try:
        return json.loads(p.stdout)
    except Exception as e:
        return {"error": "mail.py gave no readable report: %s" % e}


def mail_problems(data):
    if not isinstance(data, dict) or data.get("error"):
        return ["mail: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    # Counted every time. An SPF lookup count that creeps up to the limit is
    # the thing a weekly run should catch before it crosses.
    out.append("spf: %s of %s lookup(s)"
               % ((data.get("lookups") or {}).get("count", "?"), 10))
    return out


def run_origin(url, out, old_url):
    """Whose words these are.

    old_url is the client's own old site, which is exactly the text a rebuild
    is SUPPOSED to carry. Passing it as --source is the difference between
    "this page reproduces someone else's copy" and "this page reproduces the
    client's, which is the job". The field already existed for
    migration-parity, so a rebuild gets the exemption with nothing extra asked
    of whoever opened the job.
    """
    if not os.path.isfile(ORIGIN):
        return {"error": "origin.py not found"}
    args = [sys.executable, "-I", ORIGIN, url, "--out", out]
    if old_url:
        args += ["--source", old_url]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    except Exception as e:
        return {"error": "origin.py could not run: %s" % e}
    f = os.path.join(out, "origin.json")
    if not os.path.isfile(f):
        return {"error": "origin.py produced no origin.json: %s"
                         % ((p.stderr or p.stdout or "").strip()[:120])}
    try:
        d = json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "origin.json unreadable: %s" % e}
    d["exit"] = p.returncode
    return d


def origin_problems(data):
    """Copy that exists elsewhere, and whether the question was even asked."""
    if not isinstance(data, dict) or data.get("error"):
        return ["originality: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("msg", "")[:150]))
    w = data.get("web") or {}
    if w.get("skipped"):
        out.append("NOT CHECKED externally: the external pass was skipped, so "
                   "this says nothing about copy existing elsewhere")
    elif w.get("nothing_to_ask"):
        out.append("every phrase came from the source, so there was nothing of "
                   "this build's own writing to look for elsewhere")
    elif not w.get("ran"):
        out.append("NOT CHECKED externally: no search engine answered. This is "
                   "not a clean result")
    if not data.get("sources"):
        out.append("no --source given: if this is a rebuild, the client's own "
                   "carried-over copy is being judged as this build's writing")
    out.append("pages: %s read, %s word(s) of body copy"
               % (data.get("pages", 0), data.get("words", 0)))
    return out


def run_seo(url, out):
    if not os.path.isfile(SEO):
        return {"error": "seo.js not found"}
    try:
        subprocess.run(["node", SEO, url, "--out", out],
                       capture_output=True, text=True, timeout=900)
    except Exception as e:
        return {"error": "seo.js could not run: %s" % e}
    f = os.path.join(out, "seo.json")
    if not os.path.isfile(f):
        return {"error": "seo.js produced no seo.json"}
    try:
        return json.loads(io.open(f, encoding="utf-8").read())
    except Exception as e:
        return {"error": "seo.json unreadable: %s" % e}


def seo_problems(data):
    """BLOCKER and MAJOR, then the counts seo-complete asks for by name."""
    if not isinstance(data, dict) or data.get("error"):
        return ["seo: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    c = data.get("counts") or {}
    out.append("pages: %s read, %s link(s) checked, %s broken"
               % (c.get("pages read", 0), c.get("internal links checked", 0),
                  c.get("internal links broken", 0)))
    return out


def run_rollback(project):
    """Is there a way back from this launch. Takes a folder, not a URL."""
    if not os.path.isfile(ROLLBACK):
        return {"error": "rollback.py not found"}
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", "-I", ROLLBACK,
                            project, "--json"],
                           capture_output=True, text=True, timeout=120)
    except Exception as e:
        return {"error": "rollback.py could not run: %s" % e}
    try:
        return json.loads(p.stdout)
    except Exception as e:
        return {"error": "rollback.py gave no readable report: %s" % e}


def rollback_problems(data):
    if not isinstance(data, dict) or data.get("error"):
        return ["rollback: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    if not out:
        out.append("plan: executable as written, verified %s"
                   % ((data.get("plan") or {}).get("verified_on") or "?"))
    return out


def exposure_problems(data):
    """BLOCKER and MAJOR only, then counted lines for the weekly diff.

    The counted lines are the point of running this weekly. A table that was
    refused last week and answers this week is the single most useful thing a
    watch job can tell anybody, and it would be invisible if only findings were
    carried: an open table and a closed one both produce one line each.
    """
    if not isinstance(data, dict) or data.get("error"):
        return ["exposure: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    tables = data.get("tables") or []
    if tables:
        by = {}
        for t in tables:
            by[t.get("state") or "unmeasured"] = by.get(t.get("state")
                                                        or "unmeasured", 0) + 1
        out.append("counted: %d table(s) asked, %s"
                   % (len(tables),
                      ", ".join("%d %s" % (v, k) for k, v in sorted(by.items()))))
    elif (data.get("dataApi") or {}).get("origin"):
        out.append("counted: a Data API was found and not probed")
    else:
        out.append("counted: no browser-side database client found")
    return out


def security_problems(data):
    """BLOCKER and MAJOR only, then a counted line for the weekly diff.

    The severity prefix is load-bearing: blockers() keys off it to decide what
    stops a launch, so a counted line must never start with BLOCKER.
    """
    if not isinstance(data, dict) or data.get("error"):
        return ["security: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    # Counted every time. A header that quietly disappears in a deploy, or a
    # third-party script that appears, is exactly what a weekly run is for and
    # no threshold catches it.
    out.append("surface: %d third party script origin(s), %d cookie(s), %d script(s) read"
               % (len(data.get("thirdParty") or []), data.get("cookies") or 0,
                  data.get("scriptsScanned") or 0))
    return out


def analytics_problems(data):
    if not isinstance(data, dict) or data.get("error"):
        return ["analytics: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    # Counted every time, because a tag that quietly stops firing is the
    # thing a watch exists to see.
    hits = [h for h in data.get("hits") or [] if h.get("kind") == "hit"]
    ids = sorted({h.get("tid") for h in hits if h.get("tid")})
    out.append("tags: %d hit(s)%s" % (len(hits),
               (" to " + ", ".join(ids)) if ids else ""))
    return out


def perf_problems(data):
    """One line per finding, stable enough to diff against the last run."""
    if not isinstance(data, dict) or data.get("error"):
        return ["perf: %s" % (data or {}).get("error", "did not run")]
    out = []
    for f in data.get("findings") or []:
        if f.get("sev") in ("BLOCKER", "MAJOR"):
            out.append("%s: %s" % (f.get("sev"), f.get("title")))
    kb = round((data.get("totalBytes") or 0) / 1024)
    # Weight is reported every time, not only when it is over budget: a page
    # that doubles between two runs is the finding, and no threshold catches
    # that on its own.
    out.append("weight: %d KB over %d requests" % (kb, data.get("requests") or 0))
    return out


def a11y_problems(data):
    if not isinstance(data, dict) or data.get("error"):
        return ["a11y: %s" % (data or {}).get("error", "did not run")]
    out = []
    for row in data.get("rows") or []:
        where = "%s @%s" % (row.get("route", "/"), row.get("width", "?"))
        for v in row.get("violations") or []:
            if v.get("impact") in ("critical", "serious"):
                out.append("%s: %s x%d" % (where, v.get("id"), v.get("nodes", 0)))
        for n in (row.get("sr") or {}).get("notes") or []:
            if n.get("sev") == "MAJOR":
                out.append("%s: %s - %s" % (where, n.get("kind"), n.get("detail")))
        if (row.get("focus") or {}).get("invisible"):
            out.append("%s: focus not visible on %d control(s)"
                       % (where, len(row["focus"]["invisible"])))
        sr = row.get("sr") or {}
        # Counted rather than judged, so a later run can see them disappear.
        out.append("%s: %d form(s), %d submit(s), %d mailto, %d tel"
                   % (where, sr.get("forms", 0), sr.get("submits", 0),
                      sr.get("mailto", 0), sr.get("tel", 0)))
    return out


def run_recon(domain, out):
    """Everything discoverable about a domain, for an intake job.

    recon.py writes a report to --out and prints only progress to stdout, so
    the report has to be read from the file. Without --out it writes a
    recon-<domain> folder into the current directory, which on one run landed
    client data inside the published repository.
    """
    recon = os.path.join(SKILLS, "site-recon", "recon.py")
    if not os.path.isfile(recon):
        return "recon.py not found"
    try:
        subprocess.run([sys.executable, "-X", "utf8", "-I", recon, domain,
                        "--out", out], capture_output=True, text=True,
                       timeout=400)
    except Exception as e:
        return "recon.py could not run: %s" % e
    md = os.path.join(out, "recon.md")
    if not os.path.isfile(md):
        return "recon.py produced no report"
    try:
        return io.open(md, encoding="utf-8", errors="replace").read()
    except Exception as e:
        return "recon report unreadable: %s" % e


def recon_facts(text):
    """The facts worth putting in front of a person, not the whole report.

    The report is markdown: `## Section` headings and `- **Key:** value`
    bullets. Anything that reads as a failure or a disagreement is kept too,
    because that is the part someone has to act on.
    """
    if not text or not text.lstrip().startswith("#"):
        return [text.strip()] if text and len(text) < 200 else []
    keep, section = [], ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("## "):
            section = s[3:].split("(")[0].strip()
            continue
        m = re.match(r"^- \*\*(.+?):\*\*\s*(.*)$", s)
        if m:
            key, val = m.group(1), m.group(2)
            keep.append("%s%s: %s" % (section + " / " if section else "",
                                      key, val[:150]))
            continue
        if re.search(r"(?i)^- .*(failed|disagree|mismatch|not found|"
                     r"no .* record|expires)", s):
            keep.append("%s%s" % (section + " / " if section else "",
                                  s[2:][:150]))
    return keep[:30]


def launch_problems(text):
    """The lines in check.py output that are actually wrong."""
    bad = []
    for line in (text or "").splitlines():
        # The last two were left out until 26 Dec 2026, so a run that reached
        # nothing at all was printed as clean.
        if re.search(r"(?i)MISSING|BLOCKED|WRONG DOMAIN|NOT A FILE|not set|"
                     r"unexpected HTTP|could not be fetched|"
                     r"^\s+favicon\s+0 bytes", line):
            bad.append(line.strip())
    return bad


def _rqa_rows(data):
    """Every finding, with the width it was seen at.

    rqa.js nests its findings per viewport. Reading only a top-level list
    silently reports a broken page as clean, which is worse than not checking
    at all, so every shape it can return is handled here.
    """
    if isinstance(data, list):
        return [(r.get("width", 0), r) for r in data if isinstance(r, dict)]
    rows = []
    for vp in (data.get("viewports") or []):
        if not isinstance(vp, dict):
            continue
        w = vp.get("width", 0)
        for r in (vp.get("findings") or []):
            if isinstance(r, dict):
                rows.append((w, r))
    for r in (data.get("findings") or []):
        if isinstance(r, dict):
            rows.append((r.get("width", 0), r))
    return rows


def parity_problems(text):
    """What parity.py found, or that it could not look.

    It was run with --quiet and read from its output, and under --quiet there
    is no output, so every comparison ever made here was printed as clean.
    """
    out = [l.strip() for l in (text or "").splitlines()
           if l.strip().startswith("- ")]
    m = re.search(r"(\d+) compared, \d+ with missing content, (\d+) could not",
                  text or "")
    if not m:
        return ["parity: did not run"]
    if int(m.group(2)):
        out.insert(0, "- parity: %s page(s) could not be compared" % m.group(2))
    return out[:20]


def rqa_problems(data):
    if isinstance(data, dict) and data.get("error"):
        return ["responsive QA: " + data["error"]]
    if isinstance(data, dict) and not data.get("viewports") \
            and not data.get("findings") and not data.get("counts"):
        return ["responsive QA: findings file had no results in it"]

    # the same fault shows at several widths; report it once with the widths
    grouped = {}
    for w, r in _rqa_rows(data):
        sev = str(r.get("sev") or r.get("severity") or "").upper()
        if sev not in ("BLOCKER", "MAJOR"):
            continue
        key = (sev, r.get("kind") or "", r.get("msg") or r.get("message") or "")
        grouped.setdefault(key, set()).add(int(w or 0))
    out = []
    for (sev, kind, msg), widths in sorted(grouped.items()):
        at = ", ".join("%dpx" % w for w in sorted(widths) if w)
        out.append("%s %s: %s%s" % (sev, kind or "finding", msg,
                                    ("  [%s]" % at) if at else ""))
    # A width that never loaded has no findings, which is not the same as none.
    dead = [v for v in (data.get("viewports") or [] if isinstance(data, dict)
                        else []) if isinstance(v, dict) and v.get("error")]
    if dead:
        out.append("BLOCKER not measured: the page did not load at %s: %s"
                   % (", ".join("%spx" % v.get("width", "?") for v in dead),
                      str(dead[0]["error"]).splitlines()[0][:120]))
    return out


def snapshot(job, label):
    """Run every check that applies, at the same time."""
    domain = job["domain"]
    url = domain if domain.startswith("http") else "https://" + domain
    out = os.path.join(job["project"], ".claude-context", "qa",
                       "%s-%s" % (job["id"], label))
    os.makedirs(out, exist_ok=True)

    wants = spec(job)["checks"]
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_check = ex.submit(run_check, domain) if "launch" in wants else None
        f_rqa = ex.submit(run_rqa, url, out) if "responsive" in wants else None
        f_recon = (ex.submit(run_recon, domain, os.path.join(out, "recon"))
                   if "recon" in wants else None)
        f_perf = (ex.submit(run_perf, url, os.path.join(out, "perf"))
                  if "perf" in wants else None)
        f_a11y = (ex.submit(run_a11y, url, os.path.join(out, "a11y"))
                  if "a11y" in wants else None)
        f_an = (ex.submit(run_analytics, url, os.path.join(out, "analytics"))
                if "analytics" in wants else None)
        f_sec = (ex.submit(run_security, url, os.path.join(out, "security"))
                 if "security" in wants else None)
        f_exp = (ex.submit(run_exposure, url, os.path.join(out, "exposure"))
                 if "exposure" in wants else None)
        f_rb = (ex.submit(run_rollback, job["project"])
                if "rollback" in wants else None)
        f_seo = (ex.submit(run_seo, url, os.path.join(out, "seo"))
                 if "seo" in wants else None)
        f_org = (ex.submit(run_origin, url, os.path.join(out, "origin"),
                           job.get("old_url"))
                 if "originality" in wants else None)
        f_look = (ex.submit(run_look, url, os.path.join(out, "look"))
                  if "look" in wants else None)
        f_mail = (ex.submit(run_mail, domain)
                  if "mail" in wants else None)
        f_par = None
        if "parity" in wants and job.get("old_url"):
            f_par = ex.submit(
                lambda: subprocess.run(
                    [sys.executable, "-X", "utf8", "-I", PARITY,
                     job["old_url"], url, "--out", out],
                    capture_output=True, text=True, timeout=600).stdout)
        check_txt = f_check.result() if f_check else ""
        rqa_data = f_rqa.result() if f_rqa else None
        perf_data = f_perf.result() if f_perf else None
        a11y_data = f_a11y.result() if f_a11y else None
        an_data = f_an.result() if f_an else None
        sec_data = f_sec.result() if f_sec else None
        exp_data = f_exp.result() if f_exp else None
        rb_data = f_rb.result() if f_rb else None
        seo_data = f_seo.result() if f_seo else None
        org_data = f_org.result() if f_org else None
        mail_data = f_mail.result() if f_mail else None
        look_data = f_look.result() if f_look else None
        recon_txt = f_recon.result() if f_recon else ""
        par_txt = f_par.result() if f_par else ""

    snap = {
        "taken": now(),
        "launch": launch_problems(check_txt) if f_check else [],
        "responsive": rqa_problems(rqa_data) if f_rqa else [],
        "parity": (parity_problems(par_txt) if f_par else
                   ["parity: not compared, the job has no --old-url"]
                   if "parity" in wants else []),
        "recon": recon_facts(recon_txt) if f_recon else [],
        "perf": perf_problems(perf_data) if f_perf else [],
        "a11y": a11y_problems(a11y_data) if f_a11y else [],
        "analytics": analytics_problems(an_data) if f_an else [],
        "security": security_problems(sec_data) if f_sec else [],
        "exposure": exposure_problems(exp_data) if f_exp else [],
        "rollback": rollback_problems(rb_data) if f_rb else [],
        "seo": seo_problems(seo_data) if f_seo else [],
        "mail": mail_problems(mail_data) if f_mail else [],
        "originality": origin_problems(org_data) if f_org else [],
        "look": look_problems(look_data) if f_look else [],
        "ran": [k for k in ("launch", "responsive", "parity", "recon",
                            "perf", "a11y", "analytics", "security",
                            "exposure", "rollback", "seo", "mail",
                            "originality", "look")
                if k in wants],
        "qa_dir": out,
        "raw_launch": check_txt,
    }
    job.setdefault("snapshots", {})[label] = snap
    return snap


def blockers(snap):
    """Everything that should stop a launch.

    Security contributes only its BLOCKER lines. A missing CSP is a real
    finding and it is not a reason to refuse a launch: a gate that will not
    open for the normal state of the web is a gate people learn to force. A
    key in the bundle or a readable .env is a different matter.
    """
    sec = [l for l in (snap.get("security") or []) if l.startswith("BLOCKER")]
    # Same rule for the rollback plan: a missing TTL or an unnamed trigger is
    # worth saying and is not worth refusing a launch over. A plan nobody has
    # verified, a backup that is not there, or an old origin that has already
    # gone is a different matter - there is no way back at all.
    rb = [l for l in (snap.get("rollback") or []) if l.startswith("BLOCKER")]
    # SEO the same way: a missing meta description is reported and does not
    # hold a launch. A broken internal link, a noindexed page or two addresses
    # both serving the site does.
    seo = [l for l in (snap.get("seo") or []) if l.startswith("BLOCKER")]
    # Mail the same way. A p=none DMARC is reported and does not hold a launch.
    # No MX, two SPF records, SPF over the lookup limit or +all do: each of
    # those means the client's mail is broken or unauthenticated the moment the
    # site goes live, and the enquiry form is the thing being launched.
    mail = [l for l in (snap.get("mail") or []) if l.startswith("BLOCKER")]
    # And the exposure pass. A directory listing or a user list is MAJOR and
    # does not hold a launch. A table that answers a request with no login
    # does, every time: that is the client's own records being served to
    # anybody who asks, and there is no version of shipping it that is fine.
    exp = [l for l in (snap.get("exposure") or []) if l.startswith("BLOCKER")]
    # A page that measures as a skeleton or as the default generated page holds
    # the build. A look check that could not run does not, but it is printed.
    look = [l for l in (snap.get("look") or []) if l.startswith("MAJOR")]
    # Something to convert and nothing counting it. Tagged BLOCKER by its own
    # tool and passed over here until a real build job closed over it.
    an = [l for l in (snap.get("analytics") or []) if l.startswith("BLOCKER")]
    return ((snap.get("launch") or []) + (snap.get("responsive") or [])
            + sec + rb + seo + mail + exp + look + an)


def digest(snap, title):
    L = ["## %s  (%s)" % (title, snap["taken"]), ""]
    ran = snap.get("ran") or ["launch", "responsive", "parity"]
    if snap.get("recon"):
        L.append("**What the domain says about itself**")
        L += ["  " + r for r in snap["recon"][:24]]
        L.append("")
    for key, head in (("launch", "Launch files"),
                      ("responsive", "Responsive QA"),
                      ("look", "Was it designed"),
                      ("parity", "Content parity"),
                      ("perf", "Load"),
                      ("a11y", "Accessibility"),
                      ("analytics", "Analytics"),
                      ("security", "Security"),
                      ("exposure", "What is readable with no login"),
                      ("originality", "Whose words these are"),
                      ("rollback", "Rollback plan"),
                      ("seo", "SEO"),
                      ("mail", "Mail authentication")):
        if key not in ran:
            continue
        rows = snap.get(key) or []
        L.append("**%s** - %s" % (head, "clean" if not rows
                                  else "%d problem(s)" % len(rows)))
        L += ["  - " + r for r in rows[:12]]
        L.append("")
    L.append("Screenshots: %s" % snap["qa_dir"])
    L.append("")
    L.append("Read the screenshots before saying anything about how it looks.")
    return "\n".join(L)


# --- commands -----------------------------------------------------------
def cmd_new(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    jid = re.sub(r"[^a-z0-9]+", "-", (a.get("name") or "fix").lower()).strip("-")
    jid = "%s-%s" % (jid[:28], time.strftime("%m%d%H%M"))
    jtype = (a.get("type") or "fix").lower()
    if jtype not in JOB_TYPES:
        print("type must be one of: %s" % ", ".join(sorted(JOB_TYPES)))
        return 2
    job = {"id": jid, "name": a.get("name") or jid, "domain": a["domain"],
           "project": project, "type": jtype, "route": a.get("route"),
           "old_url": a.get("old-url"),
           "stage": JOB_TYPES[jtype]["stages"][0],
           "awaiting": None, "created": now(), "history": [], "snapshots": {}}
    if job["route"] and job["route"] not in ROUTES:
        print("route must be one of: %s" % ", ".join(ROUTES))
        return 2
    log(job, "%s job opened for %s" % (jtype, job["domain"]))
    if job["route"] and jtype == "fix":
        job["stage"] = "read"
        log(job, "route set to %s" % job["route"])
    save(job, os.path.join(jobs_dir(project), jid + ".json"))
    print("job %s opened  (%s, %s)" % (jid, jtype, job["domain"]))
    print("%s" % JOB_TYPES[jtype]["what"])
    print("stages: %s" % " -> ".join(JOB_TYPES[jtype]["stages"]))
    print("stage: %s" % job["stage"])
    if jtype == "fix":
        print("\nnext: establish the route from evidence, then")
    elif jtype == "intake":
        print("\nintake changes nothing. It reads, and it reports.")
    else:
        print("\nnext: measure before anything ships")
    print("  python job.py diagnose %s --dir \"%s\"" % (jid, project))
    return 0


def cmd_diagnose(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s in %s" % (a["id"], path))
        return 2
    sp = spec(job)
    print("running %s together...\n" % ", ".join(sp["checks"]))
    snap = snapshot(job, "before")
    log(job, "diagnosed: %d launch, %d responsive, %d parity"
        % (len(snap["launch"]), len(snap["responsive"]), len(snap["parity"])))
    print(digest(snap, "Before"))

    if job.get("type") == "intake":
        job["stage"] = "report"
        save(job, path)
        print("\nstage: report. Nothing here changes anything.")
        print("Write up the facts, the risks, and the short list of what has")
        print("to come from the client. Then:")
        print("  python job.py close %s --summary \"...\"" % job["id"])
        return 0

    job["stage"] = "apply"
    save(job, path)
    if sp["strict"]:
        standing = blockers(snap)
        print("\n%d blocker(s) standing. Nothing ships until these are gone."
              % len(standing) if standing else
              "\nNothing is blocking a launch on these checks.")
    print("\nstage: apply. Lovable and WordPress stop at the gate:")
    print("  python job.py gate %s --awaiting user-paste --note \"<file>\""
          % job["id"])
    return 0


def cmd_gate(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s" % a["id"])
        return 2
    job["awaiting"] = a.get("awaiting") or "user"
    job["awaiting_note"] = a.get("note") or ""
    job["stage"] = "apply"
    log(job, "waiting on the user: %s %s" % (job["awaiting"],
                                             job["awaiting_note"]))
    save(job, path)
    print("job %s is waiting on you: %s" % (job["id"], job["awaiting"]))
    if job["awaiting_note"]:
        print("  %s" % job["awaiting_note"])
    print("\nwhen that is done:  python job.py resume %s" % job["id"])
    return 0


def cmd_resume(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s" % a["id"])
        return 2
    job["awaiting"] = None
    job["stage"] = "verify"
    log(job, "user confirmed their part; verifying")
    save(job, path)
    print("job %s resumed, stage: verify" % job["id"])
    print("  python job.py verify %s" % job["id"])
    return 0


def cmd_verify(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s" % a["id"])
        return 2
    before = (job.get("snapshots") or {}).get("before")
    snap = snapshot(job, "after")
    job["stage"] = "close"
    save(job, path)
    print(digest(snap, "After"))

    if not before:
        print("No before snapshot, so there is nothing to compare against.")
        return 1
    print("## What changed\n")
    worse = False
    for key, head in (("launch", "Launch files"),
                      ("responsive", "Responsive QA"),
                      ("parity", "Content parity"),
                      ("look", "Was it designed"),
                      # So a verify says whether borrowed copy was fixed, or
                      # introduced by the edit that was just made.
                      ("originality", "Whose words these are")):
        b, af = set(before.get(key) or []), set(snap.get(key) or [])
        fixed, new = sorted(b - af), sorted(af - b)
        print("**%s**" % head)
        for r in fixed:
            print("  FIXED  %s" % r)
        for r in new:
            print("  NEW    %s" % r)
            worse = True
        if not fixed and not new:
            print("  no change")
        print("")
    log(job, "verified: %s" % ("new problems appeared" if worse else "no regressions"))
    save(job, path)
    if worse:
        print("Something is worse than before. Fix that before closing.")
        return 1
    print("Nothing regressed. Look at the screenshots, then close:")
    print("  python job.py close %s --summary \"...\"" % job["id"])
    return 0


WATCH_KEYS = (("launch", "Launch files"), ("responsive", "Responsive QA"),
              ("perf", "Load"), ("a11y", "Accessibility"),
              ("analytics", "Analytics"), ("security", "Security"),
              ("seo", "SEO"), ("mail", "Mail authentication"))


def cmd_watch(a):
    """Run the checks again on a live site and report only what CHANGED.

    A job that ends at handover is a job that finds out from the client. The
    point of this one is the diff: another full audit every week is a thing
    nobody reads, while four lines saying what is different gets read.
    """
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s" % a["id"])
        return 2
    snaps = job.setdefault("snapshots", {})
    previous = sorted(k for k in snaps if k.startswith("watch-"))
    # Numbered, not stamped. now() is minute-precision, so two runs in the
    # same minute shared a label, the second overwrote the first, and the
    # diff was then against itself - reporting no change on a site that had
    # just lost its contact form. The time it was taken is inside the
    # snapshot, where it belongs.
    label = "watch-%03d" % (len(previous) + 1)
    snap = snapshot(job, label)
    job["stage"] = "report"
    save(job, path)

    if not previous:
        print(digest(snap, "First watch"))
        print("\nNothing to compare against yet. This run is the baseline;")
        print("run it again in a week and it will report the difference.")
        log(job, "watch baseline taken")
        save(job, path)
        return 0

    before = snaps[previous[-1]]
    print("# Watch: %s\n" % job["domain"])
    print("Comparing against %s.\n" % before.get("taken", previous[-1]))
    worse, changed = [], False
    for key, head in WATCH_KEYS:
        b, af = set(before.get(key) or []), set(snap.get(key) or [])
        if not b and not af:
            continue
        fixed, new = sorted(b - af), sorted(af - b)
        if not fixed and not new:
            continue
        changed = True
        print("**%s**" % head)
        for r in fixed:
            print("  GONE   %s" % r)
        for r in new:
            print("  NEW    %s" % r)
            worse.append("%s: %s" % (head, r))
        print("")

    if not changed:
        print("Nothing has changed since the last run.\n")
        print("That is the answer, and it is worth saying to the client as")
        print("plainly as a list of problems would be.")
    log(job, "watch: %d new, %s" % (len(worse), "changed" if changed else "no change"))
    save(job, path)

    if worse:
        print("## Act on these\n")
        for w in worse:
            print("- %s" % w)
        print("")
        print("A NEW line here is something that was working and is not now.")
        print("Open the screenshots in %s before deciding what it means."
              % snap.get("qa_dir"))
        return 1
    return 0


def cmd_close(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    job, path = find(a["id"], project)
    if not job:
        print("no job %s" % a["id"])
        return 2
    # a launch gate that closes over a standing blocker is not a gate
    if spec(job)["strict"]:
        snaps = job.get("snapshots") or {}
        latest = snaps.get("after") or snaps.get("before")
        standing = blockers(latest) if latest else []
        if standing and not a.get("force"):
            print("This is a %s job and %d blocker(s) are still standing:"
                  % (job.get("type", "golive"), len(standing)))
            for r in standing[:10]:
                print("  - %s" % r)
            print("\nFix them and run verify again. If this is going out")
            print("anyway as someone's decision, record that decision and")
            print("pass --force, so the file says it was a choice.")
            return 1

    job["stage"] = "closed"
    job["summary"] = a.get("summary") or ""
    if a.get("force"):
        log(job, "CLOSED OVER STANDING BLOCKERS by explicit decision")
    log(job, "closed: %s" % job["summary"])
    save(job, path)
    print("job %s closed" % job["id"])
    print("Record it in CLIENT-LOG.md and reply to the client.")
    # Only a file check, not the comparison: measuring actual hours reads every
    # transcript and takes a minute or two, which is too much to put on every
    # close. Closing is the moment the habit has to be prompted, though, since
    # nobody goes looking for this later.
    est = os.path.join(job["project"], ".claude-context", "estimate.json")
    if os.path.isfile(est):
        print("\nThis project has a recorded estimate. Worth comparing now:")
        print('  python "%s" compare "%s"'
              % (os.path.join(os.path.dirname(os.path.dirname(SKILLS)),
                              ".context-system", "worklog", "estimate.py"),
                 os.path.basename(job["project"].rstrip("/\\"))))
    return 0


def cmd_status(a):
    project = os.path.abspath(a.get("dir") or os.getcwd())
    d = jobs_dir(project)
    ids = [a["id"]] if a.get("id") else \
        [f[:-5] for f in sorted(os.listdir(d)) if f.endswith(".json")]
    if not ids:
        print("no jobs in %s" % d)
        return 0
    for jid in ids:
        job, _p = find(jid, project)
        if not job:
            continue
        print("%-34s %-9s %-10s %s" % (
            job["id"], job.get("stage"), job.get("route") or "-",
            ("WAITING: " + job["awaiting"]) if job.get("awaiting") else ""))
        if a.get("id"):
            print("  domain: %s" % job["domain"])
            for h in job.get("history", []):
                print("    %s" % h)
    return 0


def parse_args(argv):
    out, i = {}, 0
    pos = []
    while i < len(argv):
        t = argv[i]
        if t.startswith("--"):
            k = t[2:]
            v = argv[i + 1] if i + 1 < len(argv) and \
                not argv[i + 1].startswith("--") else "true"
            out[k] = v
            i += 2 if v != "true" else 1
        else:
            pos.append(t)
            i += 1
    return pos, out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    pos, flags = parse_args(rest)
    a = dict(flags)
    if cmd == "new":
        a["name"] = pos[0] if pos else "fix"
        if not a.get("domain"):
            print("new needs --domain")
            return 2
        return cmd_new(a)
    if cmd in ("list", "status"):
        a["id"] = pos[0] if pos else None
        return cmd_status(a)
    if not pos:
        print("%s needs a job id" % cmd)
        return 2
    a["id"] = pos[0]
    fn = {"diagnose": cmd_diagnose, "gate": cmd_gate, "resume": cmd_resume,
          "verify": cmd_verify, "watch": cmd_watch,
          "close": cmd_close}.get(cmd)
    if not fn:
        print(__doc__)
        return 2
    return fn(a)


if __name__ == "__main__":
    sys.exit(main())
