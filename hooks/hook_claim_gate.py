# -*- coding: utf-8 -*-
"""Stop hook: do not let a reply claim something is done without evidence.

Reads the turn that just finished. If the final reply claims work is complete
and that same turn produced no verification artefact, the turn is blocked with
a reason naming what to go and check.

Blocks at most once per turn, so it can never loop. Never fails the session:
every error is swallowed and logged.

Off switch:  python install.py --gate off
"""
import io, json, os, re, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SYS = os.path.dirname(HERE)
# The context helper sits beside this system, not inside it. Working the path
# out from this file's own location is what lets the whole thing be cloned to
# another machine: hard-coding one folder meant the gate could import nothing
# anywhere else, and a gate that cannot import is a gate that does not run.
_HOOKS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(_HOOKS)), ".context-system"))
# Set by Claude Code when this runs from an installed plugin. A plugin has no
# workspace around it, so the folder check below has nothing to resolve
# against, and the copy of the context system a plugin carries reports the
# plugin's own directory as the workspace root.
AS_PLUGIN = bool(os.environ.get("CLAUDE_PLUGIN_ROOT"))
LOG = os.path.join(SYS, "hook.log")
STATE = os.path.join(SYS, "gate-state.json")
CONFIG = os.path.join(SYS, "gate.json")
# Quoted in the block message. Worked out from where this system is, because a
# hard-coded C:\Claude-Code pointed at a drive that does not hold it on any
# machine where the workspace lives elsewhere.
RQA = os.path.join(SYS, "skills", "responsive-qa", "rqa.js")
TAIL = 8 * 1024 * 1024

# --- a claim that work is finished -------------------------------------
CLAIM = re.compile(
    r"(?i)(?<![a-z])("
    r"done|fixed|resolved|completed?|working now|now works|it works|"
    r"is live|went live|deployed|shipped|all good|no issues|"
    r"verified|confirmed working|passing|ready to go|"
    # Romanised Hindi agrees the auxiliary with the gender and number of the
    # thing finished, and only the masculine singular of each was listed, so
    # "ho gayi" and "ho gaye" went straight through. Measured over the 2,630
    # replies recorded in this workspace: 241 of them claimed completion in a
    # form this pattern could not see at all, "ho gaye" alone 207 times. That
    # was the first real miss in this gate; every earlier bug was the gate
    # blocking honest work.
    r"ho ga(?:ya|yi|ye|i)|kar d(?:iya|iye|i)|kard(?:iya|iye|i)|"
    r"ban ga(?:ya|yi|ye|i)|chal rah(?:a|i|e)|theek hai|thik hai|"
    r"laga d(?:iya|iye|i)|lag ga(?:ya|yi|ye|i)|"
    r"fix kar d(?:iya|iye|i)|sahi ho ga(?:ya|yi|ye|i)|"
    r"poor(?:a|i) ho ga(?:ya|yi|ye|i)"
    r")(?![a-z])")

# --- language that means the reply is already being honest -------------
HEDGE = re.compile(
    r"(?i)(could not (verify|confirm|check|test)|not (yet )?(verified|tested|"
    r"confirmed)|unverified|i have not (checked|tested|verified)|"
    r"needs? (verifying|checking|testing)|please check|cannot confirm|"
    r"verify kar(na|ke) (nahi|pending)|test nahi kiya|abhi verify nahi)")

# --- a claim that is explicitly someone else's --------------------------
SECONDHAND = re.compile(
    r"(?i)(lovable (says|reported|claims)|the (agent|tool|build) (says|reported)|"
    r"according to|it reports|reported (as )?(done|success))")

# --- tool calls that count as evidence ---------------------------------
EVIDENCE_TOOLS = {
    "Read", "WebFetch", "NotebookRead",
}
EVIDENCE_TOOL_SUBSTR = (
    "screenshot", "browser_take_screenshot", "navigate", "get_page_text",
    "read_page", "javascript_tool", "browser_snapshot", "read_console",
    "read_network", "browser_evaluate", "browser_click", "browser_fill",
)
EVIDENCE_BASH = re.compile(
    r"(?i)\b("
    r"curl|wget|install\.py --status|"
    # This system's own measurement tools. The list held five of twenty eight,
    # all of them from the first week, so running the SEO, accessibility,
    # performance, security, mail or parity pass read as nothing checked at
    # all. job.py was the sharpest case: the one command that runs every check
    # for a job at once counted as having looked at nothing. Same bug as the
    # test-suite one below, which was fixed for suites and never for these.
    # gatetest.py pins this list against the tools on disk, so a tool added
    # later fails the suite until it is classified.
    r"rqa\.js|seo\.js|a11y\.js|perf\.js|security\.js|analytics\.js|look\.js|"
    r"study\.js|designmd\.js|exposure\.js|"
    r"check\.py|preflight\.py|recon\.py|mail\.py|parity\.py|copy\.py|"
    r"origin\.py|\bready\.py|"
    r"job\.py|watchrun\.py|rollback\.py|materials\.py|render\.py|"
    r"meeting\.py|runtests\.py|leakcheck\.py|verify\.py|selftest\.py|"
    r"memcheck\.py|audit\.py|audit_report\.py|estimate\.py|timespent\.py|"
    r"range\.py|"
    # This system verifies itself with suites named <thing>test.py and
    # <thing>test.js. Only gatetest.py was listed, so running ten of its
    # own suites and saying so was read as no evidence at all.
    r"(python|node)\s+\S*test\S*\.(py|js)|"
    r"npm (run )?(build|test|lint)|npx .*(build|test)|"
    r"pytest|jest|vitest|git diff|git status|git log|"
    r"md5sum|sha256sum|certutil|diff |cmp |"
    r"psql|sqlite3|supabase|wp (db|option|post) |"
    r"Invoke-WebRequest|Test-Path|Get-Content|Get-ChildItem"
    r")\b")


def heartbeat(where, msg):
    """A breadcrumb into the context system's heartbeat, when there is one.

    Each of these was c.heartbeat, and c was bound only inside the branch that
    imports the context system. Running as a plugin, that branch is skipped,
    so the gate reached its verdict on a real turn, raised UnboundLocalError
    on the very line that records the verdict, had it swallowed by the error
    handler, and let a reply through that the workspace install blocked. A
    verdict must never depend on whether its breadcrumb can be written.
    """
    try:
        import ctxlib as _c
        _c.heartbeat(where, msg)
    except Exception:
        pass


def log(msg):
    """One dated line per entry, and the file never grows without bound.

    This was called from exactly one place, the error handler, so hook.log held
    123 tracebacks and not one record of the gate blocking or allowing
    anything. There was no way to answer "is it running", "has it ever
    blocked", or "when did these start", and no timestamps to answer the last
    one with. A log that only records failures reads as a gate that only fails.
    """
    try:
        # 2 MB is a lot of lines and still opens instantly. Keeping the tail
        # rather than truncating, because the useful entry is the recent one.
        try:
            if os.path.getsize(LOG) > 2 * 1024 * 1024:
                keep = io.open(LOG, encoding="utf-8", errors="replace"
                               ).read()[-1024 * 1024:]
                io.open(LOG, "w", encoding="utf-8").write(
                    keep[keep.find("\n") + 1:])
        except OSError:
            pass
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with io.open(LOG, "a", encoding="utf-8") as fh:
            for i, line in enumerate(msg.rstrip().split("\n")):
                fh.write("%s  %s%s\n" % (stamp, "    " if i else "", line))
    except Exception:
        pass


def enabled():
    try:
        return bool(json.loads(io.open(CONFIG, encoding="utf-8").read()
                               ).get("enabled", True))
    except Exception:
        return True


def tail_rows(path, nbytes=TAIL):
    size = os.path.getsize(path)
    start = max(0, size - nbytes)
    with io.open(path, "rb") as fh:
        fh.seek(start)
        data = fh.read()
    if start:
        nl = data.find(b"\n")
        data = data[nl + 1:] if nl >= 0 else b""
    rows = []
    for line in data.decode("utf-8", "replace").splitlines():
        if '"user"' not in line and '"assistant"' not in line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    return rows


def typed_prompt(o):
    """A user row that is a prompt, judged without the origin field."""
    if o.get("type") != "user" or o.get("isMeta") or o.get("isSidechain") \
            or o.get("origin"):
        return False
    c = (o.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result"
               for b in c):
            return False
        c = " ".join(str(b.get("text") or "") for b in c
                     if isinstance(b, dict) and b.get("type") == "text")
    c = str(c or "").strip()
    return bool(c) and not c.startswith(
        ("<", "[Request interrupted", "[SYSTEM NOTIFICATION",
         "This session is being continued", "Caveat:"))


def last_turn(rows):
    """Everything after the final human message."""
    idx = None
    for i in range(len(rows) - 1, -1, -1):
        o = rows[i]
        if o.get("type") == "user" and o.get("origin", {}).get("kind") == "human":
            idx = i
            break
    if idx is None:
        # Not every surface writes origin. 24 of 108 sessions read on this
        # machine had prompts and not one row marked human, and in all of them
        # the gate returned here and looked like a pass.
        for i in range(len(rows) - 1, -1, -1):
            if typed_prompt(rows[i]):
                idx = i
                break
    if idx is None:
        return None, [], []
    ts = rows[idx].get("timestamp") or ""
    texts, tools = [], []
    for o in rows[idx + 1:]:
        if o.get("type") != "assistant":
            continue
        for b in (o.get("message", {}).get("content") or []):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                texts.append(b.get("text", ""))
            elif b.get("type") == "tool_use":
                tools.append((b.get("name") or "", b.get("input") or {}))
    return ts, texts, expand_batches(tools)


def expand_batches(tools):
    """A browser_batch is several tool calls in one, nested under
    input.actions. The evidence checks read each call's own name and its
    top-level action, so a screenshot taken inside a batch was invisible to
    them and a turn that had looked was blocked as if it had not. Found
    19 Nov 2026 from three such blocks in runs.log.

    Each step becomes a call of its own, named the way it would be named on
    its own (mcp__Claude_Browser__browser_batch + computer becomes
    mcp__Claude_Browser__computer). The batch itself is kept too, so nothing
    that already matched on it stops matching. A malformed batch is left as
    it is and counts for nothing.
    """
    out = []
    for name, inp in tools:
        out.append((name, inp))
        if not name.endswith("browser_batch"):
            continue
        steps = inp.get("actions") if isinstance(inp, dict) else None
        if not isinstance(steps, list):
            continue
        prefix = name[:-len("browser_batch")]
        for step in steps:
            if not isinstance(step, dict):
                continue
            sub = str(step.get("name") or "")
            sub_inp = step.get("input")
            if sub and isinstance(sub_inp, dict):
                out.append((prefix + sub, sub_inp))
    return out


# --- anything a human would judge with their eyes ----------------------
UI_FILE = re.compile(r"(?i)\.(tsx|jsx|ts|js|css|scss|sass|less|html?|vue|svelte|"
                     r"astro|php|twig|liquid|mdx)$")
VISUAL_CLAIM = re.compile(
    r"(?i)\b(page|site|website|hero|header|footer|nav|menu|button|"
    r"layout|design|responsive|mobile|desktop|tablet|looks?|ui|component|"
    r"animation|animate|scroll|hover|colou?r|font|spacing|padding|margin|"
    r"image|banner|card|grid|slider|carousel|modal|dropdown|form|"
    r"dikhta|dikh raha|layout thik|design thik)\b")
# "section" on its own is not evidence of a visual claim here. Every skill,
# every document and every brief this system writes is made of sections, so
# "the section already existed in the older skill" tripped the visual tier and
# demanded a screenshot of a Markdown file. A real visual use of the word
# arrives with page context on one side or a visual property on the other, and
# that is what this matches.
VISUAL_SECTION = re.compile(
    r"(?i)\b(?:(hero|page|landing|footer|header|nav|banner|top|bottom|first|"
    r"last|this)\s+sections?\b|sections?\s+(?:is|are|ko|ka|ki)?\s*"
    r"(overlap|cut|clipped|stacked|centred|centered|aligned|layout|spacing|"
    r"padding|margin|colou?r|background|height|width|gap|visible|hidden))")
VISUAL_EVIDENCE_ACTIONS = {"screenshot", "zoom"}
VISUAL_EVIDENCE_TOOL = re.compile(r"(?i)screenshot|gif_creator")
VISUAL_EVIDENCE_BASH = re.compile(r"(?i)\brqa\.js\b|--?screenshot|\brender\.py\b|"
                                  r"\bstudy\.js\b")
# opening an image file IS looking at it. Taking the screenshot and never
# reading it is the failure this tier exists for; reading one taken a moment
# ago is not.
IMAGE_FILE = re.compile(r"(?i)\.(png|jpe?g|webp|gif|bmp|avif)$")


def has_visual_evidence(tools):
    """Did anyone actually LOOK at the rendered result?

    Reading the DOM or the code is not looking. A page can pass every
    technical check and still be visibly broken, which is the whole reason
    this tier exists.
    """
    for name, inp in tools:
        if VISUAL_EVIDENCE_TOOL.search(name):
            return True, name.split("__")[-1]
        if name in ("Read", "NotebookRead") and \
                IMAGE_FILE.search(str(inp.get("file_path") or "")):
            return True, "read %s" % os.path.basename(
                str(inp.get("file_path")))
        if str(inp.get("action") or "").lower() in VISUAL_EVIDENCE_ACTIONS:
            return True, "%s(screenshot)" % name.split("__")[-1]
        if name.lower() in ("bash", "powershell"):
            if VISUAL_EVIDENCE_BASH.search(str(inp.get("command") or "")):
                return True, "rqa.js"
    return False, None


SENTENCE = re.compile(r"[^.!?\n]+[.!?\n]?")

# "chal raha / rahi / rahe" is the one claim form that can mean the opposite
# of itself. A site that runs is a claim. A job that is still running is a
# progress report, and blocking those is how a gate gets switched off.
# Measured over the 107 real uses in this workspace: the progress kind names
# the process within the three words before it, or says background. Checked
# both ways against the corpus, "Site chal rahi hai" stays a claim and
# "Deploy chal raha hai" does not become one. "abhi" is deliberately not in
# this list: it reads both ways, as in "Super Charge abhi theek chal raha hai".
PROGRESS = re.compile(
    r"(?i)\b(background|deploy|publish|sweep|runs?|agents?|checks?|loop|"
    r"migration|verification|confirmation|resize|subagent|sync|job)\b"
    r"(?:\s+\w+){0,2}\s*$")
RUNNING = re.compile(r"(?i)^chal rah[aie]$")


def progress_report(sentence, claim):
    """Is this "chal raha" a thing that works, or a job still running?"""
    if not RUNNING.match(claim.group(1)):
        return False
    return bool(PROGRESS.search(sentence[:claim.start()]))


def find_claim(prose):
    """The first claim in the reply that survives the sentence level filters.

    One pattern match is not enough on its own: the same words carry a claim
    or a progress report depending on what sits beside them, so the filtering
    has to happen per sentence and the search has to keep going afterwards.
    """
    for s in SENTENCE.findall(prose):
        for m in CLAIM.finditer(s):
            if not progress_report(s, m):
                return m
    return None


def claim_is_visual(prose):
    """Is the CLAIM itself about something visual?

    A reply can say "the tests pass" in one sentence and mention a button
    twenty lines later without claiming anything about how the button looks.
    Requiring both in the same sentence is the difference between catching a
    visual claim and catching the word "button".
    """
    for s in SENTENCE.findall(prose):
        if not (VISUAL_CLAIM.search(s) or VISUAL_SECTION.search(s)):
            continue
        if any(not relative_clause(s, m) and not progress_report(s, m)
               for m in CLAIM.finditer(s)):
            return True
    return False


def relative_clause(sentence, claim):
    """Is this claim word part of a phrase describing the thing, not a claim?

    Hinglish puts the subject first: "page theek ho gaya" is a claim about the
    page. Reversed, it describes instead - "dugna ho gaya page" is "the page
    that doubled", which is how a sentence explaining what a tool measures
    reads, and it was blocking replies that claimed nothing about any page.

    The test is strict adjacency: the visual word is the very next word, with
    only spaces between. "Done, the button looks right" keeps its comma and
    its article and still counts as a claim.
    """
    after = sentence[claim.end():]
    m = re.match(r"\s+(\w+)", after)
    if not m:
        return False
    nxt = m.group(1)
    return bool(VISUAL_CLAIM.fullmatch(nxt) or
                re.fullmatch(r"(?i)sections?", nxt))


# A .js is usually a page, and sometimes it is a command-line tool. This
# system is largely built out of the second kind, and demanding a screenshot
# of a page that was never written is how a gate gets switched off. Requiring
# a Node built-in is the line: a file that reads the filesystem or argv runs in
# Node, and no browser file does either. Checked against the file on disk,
# because an Edit only ever shows the fragment that changed.
SCRIPT_EXT = re.compile(r"(?i)\.(m?js|cjs|ts)$")
NODE_ONLY = re.compile(
    r"""require\(\s*["'](?:fs|path|os|http|https|child_process|zlib|crypto|"""
    r"""url|readline|net|stream|events)["']\s*\)"""
    r"|^\s*#!.*\bnode\b"
    r"|\bprocess\.argv\b"
    r"|^\s*module\.exports\b", re.M)


def is_node_script(path):
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(8000)
    except Exception:
        return False
    return bool(NODE_ONLY.search(head))


def touched_ui(tools):
    for name, inp in tools:
        if name not in ("Write", "Edit", "MultiEdit"):
            continue
        p = str(inp.get("file_path") or "")
        if not UI_FILE.search(p):
            continue
        if SCRIPT_EXT.search(p) and is_node_script(p):
            continue
        return True
    return False


def has_evidence(tools):
    """Did this turn actually go and look at something?"""
    for name, inp in tools:
        low = name.lower()
        if name in EVIDENCE_TOOLS:
            return True, name
        if any(s in low for s in EVIDENCE_TOOL_SUBSTR):
            return True, name
        # a browser "computer" tool carries the real action in its input
        act = str(inp.get("action") or "").lower()
        if act in ("screenshot", "zoom", "scroll", "left_click", "hover",
                   "read", "javascript_exec"):
            return True, "%s(%s)" % (name.split("__")[-1], act)
        if low in ("bash", "powershell"):
            cmd = str(inp.get("command") or "")
            m = EVIDENCE_BASH.search(cmd)
            if m:
                return True, "%s(%s)" % (name, m.group(1))
    return False, None


QUOTED = re.compile(r"```.*?```|`[^`]*`|\"[^\"\n]{0,200}\"|'[^'\n]{0,200}'|"
                    r"“[^”\n]{0,200}”", re.S)


def prose_only(text):
    """The reply's own words, with quoted speech and code removed.

    A reply that writes: when you say "publish kar diya", I will re-check
    is not claiming anything is done. Neither is a code block containing the
    word. Judging those as claims blocks honest work, and a gate that blocks
    honest work is a gate someone switches off.
    """
    return QUOTED.sub(" ", text)


def changed_something(tools):
    return any(n in ("Write", "Edit", "MultiEdit", "NotebookEdit") or
               (n.lower() in ("bash", "powershell") and
                re.search(r"(?i)\b(>|>>|tee|cp |mv |rm |sed -i|git (commit|push)|"
                          r"npm (i|install)|Set-Content|Out-File)\b",
                          str(i.get('command') or '')))
               for n, i in tools)


# --- a whole site was asked for ----------------------------------------
# hook_skill_router.py writes this when the request is for a whole site. The
# claim gate below asks "was anything looked at", and one screenshot answers
# it, so a site could be built, glanced at and handed over with ten of eleven
# steps never started. The first person to use the plugin on another account
# got exactly that, and had to ask whether the rest had been done.
BUILD_STATE = os.path.join(_HOOKS, ".build-state.json")
PAGE_FILE = re.compile(r"(?i)\.(tsx|jsx|html?|vue|svelte|astro|php)$")
# A page written from the shell is still a page written: a heredoc, a copy, or
# the scaffold.
PAGE_BASH = re.compile(r"(?i)(?:>|\btee\b|-FilePath|Set-Content)\s*[\"']?"
                       r"([^\s\"'|;&<>]+\.(?:tsx|jsx|html?|vue|svelte|astro|php))\b"
                       r"|(\bscaffold\.py\b)")
PRUNE = {"node_modules", ".git", ".next", ".nuxt", ".output", "dist", "build",
         "out", ".vercel", ".cache", "vendor", "__pycache__"}
MAX_BLOCKS = 6
BIG_TAIL = 96 * 1024 * 1024


def pages_written(rows, since):
    """Page files this session created after the request came in."""
    out = []
    for o in rows:
        if o.get("type") != "assistant" or (o.get("timestamp") or "") < since:
            continue
        for b in (o.get("message", {}).get("content") or []):
            if not isinstance(b, dict) or b.get("type") != "tool_use":
                continue
            inp = b.get("input") or {}
            name = str(b.get("name") or "")
            if name == "Write" and \
                    PAGE_FILE.search(str(inp.get("file_path") or "")):
                out.append(str(inp["file_path"]))
            elif name.lower() in ("bash", "powershell"):
                for m in PAGE_BASH.finditer(str(inp.get("command") or "")):
                    out.append(m.group(1) or "")
    return out


def proof_on_disk(roots, started, budget=4.0):
    """{file name: [paths]} for proof newer than the request.

    Time-boxed, because a session can be sitting in a folder that holds every
    project there is. The folders the pages were written to are read first.
    """
    want = {"direction.md", "look.json", "findings.json", "seo.json",
            "security.json"}
    got, seen, t0 = {}, set(), time.time()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        base = os.path.abspath(root)
        for dp, dn, fn in os.walk(base):
            if dp in seen or time.time() - t0 > budget:
                dn[:] = []
                continue
            seen.add(dp)
            dn[:] = [d for d in dn if d not in PRUNE]
            if dp[len(base):].count(os.sep) >= 7:
                dn[:] = []
            for f in fn:
                if f in want:
                    p = os.path.join(dp, f)
                    try:
                        if os.path.getmtime(p) >= started - 5:
                            got.setdefault(f, []).append(p)
                    except OSError:
                        pass
    return got


def newest_json(paths):
    try:
        p = max(paths, key=os.path.getmtime)
        return json.loads(io.open(p, encoding="utf-8").read())
    except Exception:
        return None


def build_gaps(got):
    """What a finished site build still owes, in the order to do it."""
    skill = lambda *p: os.path.join(SYS, "skills", *p)
    gaps = []
    d = got.get("direction.md")
    text = ""
    if d:
        try:
            text = io.open(max(d, key=os.path.getmtime), encoding="utf-8",
                           errors="ignore").read()
        except OSError:
            pass
    links = len(set(re.findall(r"https?://[^\s)>\]|\"']+", text)))
    if len(text) < 800 or links < 3:
        gaps.append(("direction.md", "the design was never decided: "
                     "direction.md with three real reference sites, one "
                     "direction and a layout for each section. Read %s and "
                     "redesign the page from it, do not write the file up "
                     "afterwards to fit the page you have"
                     % skill("web-build-standards", "design-first.md")))
    look = newest_json(got.get("look.json") or [])
    if not isinstance(look, dict) or "major" not in look:
        gaps.append(("look.json", "nobody measured whether it looks designed: "
                     "node \"%s\" <url> --out <dir>/look --full  then  "
                     "node \"%s\" <dir>/look/spec.json --out <dir>/look"
                     % (skill("study-reference", "study.js"),
                        skill("web-build-standards", "look.js"))))
    elif look.get("major"):
        what = "; ".join("%s (%s)" % (f.get("what"), f.get("detail"))
                         for f in look.get("findings") or []
                         if f.get("level") == "MAJOR")
        gaps.append(("look.json", "look.js still reports %s major: %s"
                     % (look["major"], what[:400])))
    for f, why, tool in (
            ("findings.json", "no responsive pass at the six widths",
             ("responsive-qa", "rqa.js")),
            ("seo.json", "no SEO pass", ("seo-complete", "seo.js")),
            ("security.json", "no security pass",
             ("security-pass", "security.js"))):
        if f not in got:
            gaps.append((f, "%s: node \"%s\" <url> --out <dir>/%s"
                         % (why, skill(*tool), tool[0])))
    return gaps


OWNED_UP = re.compile(
    r"(?i)(not (run|done|checked|tested|measured)|did not run|could not|"
    r"couldn't|skipped|left out|nahi (chala|hua|kiya|ho (paya|saka))|baaki)")


def check_build(sid, cwd, tpath, rows, final, tools):
    """The reason to hold this reply, or None."""
    try:
        state = json.loads(io.open(BUILD_STATE, encoding="utf-8").read())
    except Exception:
        return None
    b = state.get(sid)
    if not b or b.get("blocks", 0) >= MAX_BLOCKS:
        return None
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(b["started"] - 5))
    pages = pages_written(rows, since)
    if not pages:
        # A long build with screenshots in it outgrows the usual tail, and the
        # pages were written early.
        pages = pages_written(tail_rows(tpath, BIG_TAIL), since)
    # Nothing built yet, so there is nothing to hold: a question before the
    # work, a Lovable prompt, or a WordPress job that writes no page here.
    if not pages:
        return None
    if not (changed_something(tools) or find_claim(prose_only(final))):
        return None
    roots = []
    for p in pages:
        if not os.path.isabs(p):
            continue                      # relative to a shell we cannot see
        d = os.path.dirname(p)
        for _ in range(3):
            if d not in roots and d.count(os.sep) + d.count("/") >= 3:
                roots.append(d)
            d = os.path.dirname(d)
    roots.sort(key=len, reverse=True)
    gaps = build_gaps(proof_on_disk(roots[:8] + [cwd, b.get("cwd")],
                                    b["started"]))
    if not gaps:
        state.pop(sid, None)
        save_build(state)
        heartbeat("Gate", "build proof is all on disk")
        return None
    now_open = sorted(k for k, _ in gaps)
    # Held once whatever the reply says, because "shall I run the rest?" is the
    # failure this exists for. After that it is held while the list is getting
    # shorter, and let go once it is not and the reply says what is missing: a
    # machine with no browser must be able to finish.
    if b.get("blocks") and b.get("open") == now_open and OWNED_UP.search(final):
        heartbeat("Gate", "build incomplete, and the reply says so")
        return None
    b["blocks"] = b.get("blocks", 0) + 1
    b["open"] = now_open
    save_build(state)
    return (
        "A whole site was asked for and it is not finished. Still owed, in "
        "this order:\n\n%s\n\nDo these now, in this turn. Do not ask whether "
        "to, and do not hand the page over as a first version: the person "
        "asked once, for the whole thing. Serve the site locally if it has no "
        "URL yet. When a check finds something, fix the page and run it "
        "again.\n\nIf one of them truly cannot run here, or the person asked "
        "for less than a finished site, say which are missing and why, in the "
        "reply itself. That answer is allowed."
        % "\n".join("%d. %s" % (i, t) for i, (_, t) in enumerate(gaps, 1)))


def save_build(state):
    try:
        io.open(BUILD_STATE, "w", encoding="utf-8").write(json.dumps(state))
    except OSError:
        pass


def main():
    raw = sys.stdin.read()
    # Strip a byte order mark before parsing. Every one of the 123 GATE ERROR
    # tracebacks in hook.log was `Expecting value: line 1 column 1 (char 0)`
    # from this line: str.strip() does not remove U+FEFF, because it is not
    # whitespace, so a BOM-prefixed payload passed the guard and then failed to
    # parse. Reproduced by feeding this hook a BOM and watching the count go
    # from 123 to 124. When it threw, the gate exited without checking, so the
    # claim it was there to stop went out.
    raw = raw.lstrip("\ufeff\ufffe")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        log("GATE SKIPPED  unparseable payload, %d byte(s), starts %r"
            % (len(raw), raw[:40]))
        return
    if not enabled():
        return
    tpath = payload.get("transcript_path") or ""
    sid = payload.get("session_id") or ""
    cwd = payload.get("cwd") or ""
    if not tpath or not os.path.isfile(tpath):
        return

    # The folder check keeps the gate inside the workspace's own projects. It
    # needs the context system, and a plugin installed on another machine does
    # not have one. Running the gate on every folder is then the honest
    # default: it is the whole reason the plugin is installed.
    #
    # This was a bare import. Shipped as a plugin it raised ModuleNotFoundError
    # on every single reply, the error handler caught it, wrote it to hook.log
    # and exited 0, so the session looked fine and the gate had never once run.
    # Found by running this file out of a built plugin tree rather than by
    # reading it.
    # Scope guard, and only for the workspace install: keep the gate inside the
    # projects the context system tracks. As a plugin there is no such
    # workspace and the gate belongs in every folder, which is the whole reason
    # it was installed.
    #
    # Both halves were found by running this file out of a built plugin tree.
    # First the import raised ModuleNotFoundError on every reply, the error
    # handler caught it, wrote it to hook.log and exited 0, so the session
    # looked fine and the gate had never once run. Then putting the plugin's
    # bundled copy on the path fixed the import and broke it differently: that
    # copy reports the plugin directory as the workspace root, so every real
    # project folder failed the check and the gate returned just as silently.
    # A turn that edited a page and then said "Ho gaya" was blocked by the
    # workspace install and waved through by the plugin, which is how both
    # were caught.
    if not AS_PLUGIN:
        try:
            import ctxlib as c
            from hook_stop import resolve_folder
        except ImportError:
            pass
        else:
            if not resolve_folder(cwd, c.ROOT):
                return

    rows = tail_rows(tpath)
    ts, texts, tools = last_turn(rows)
    if not ts and os.path.getsize(tpath) > TAIL:
        # One long turn, a whole site with its screenshots, pushes its own
        # prompt out of the tail. That is the turn that most needs checking.
        rows = tail_rows(tpath, BIG_TAIL)
        ts, texts, tools = last_turn(rows)
    if not ts or not texts:
        return
    final = texts[-1]

    owed = check_build(sid, cwd, tpath, rows, final, tools)
    if owed:
        heartbeat("Gate", "BLOCKED: site build not finished")
        log("BLOCKED  site build not finished")
        sys.stdout.write(json.dumps({"decision": "block", "reason": owed}))
        return

    # already blocked this exact turn: never loop
    try:
        state = json.loads(io.open(STATE, encoding="utf-8").read())
    except Exception:
        state = {}
    if state.get(sid) == ts:
        return

    prose = prose_only(final)
    found = find_claim(prose)
    if not found:
        return
    if HEDGE.search(final):
        heartbeat("Gate", "claim is already hedged, allowed")
        return
    if not changed_something(tools):
        heartbeat("Gate", "no change made this turn, allowed")
        return
    claim = found.group(1)
    ok, how = has_evidence(tools)

    # Anything a person judges with their eyes needs an eye. Reading the code
    # or the DOM is not looking at it.
    visual = touched_ui(tools) or claim_is_visual(prose)
    if visual:
        seen, how_seen = has_visual_evidence(tools)
        if seen:
            heartbeat("Gate", "looked at it: %s" % how_seen)
            return
        state[sid] = ts
        try:
            io.open(STATE, "w", encoding="utf-8").write(json.dumps(state, indent=1))
        except Exception:
            pass
        heartbeat("Gate", "BLOCKED: visual claim '%s', never looked at it" % claim)
        log("BLOCKED  visual claim with no screenshot looked at")
        sys.stdout.write(json.dumps({"decision": "block", "reason": (
            "This reply says \"%s\" about something a person judges with their "
            "eyes, and nothing in this turn looked at it.%s\n\n"
            "Code review and a DOM read are not looking. A page can pass every "
            "technical check and still be visibly broken: text overflowing, a "
            "button cut off, sections overlapping, the wrong colour, an image "
            "that did not load.\n\n"
            "Open it and take screenshots at 390px and 1440px, then actually "
            "read them. If anything is wrong, fix it and look again before "
            "replying.\n\n"
            "  node \"%s\" <url> --out %s\n\n"
            "That screenshots six widths and reports what it measured. For a "
            "single check, the browser pane's screenshot action is enough.\n\n"
            "If the page cannot be reached from here, say so plainly and say "
            "what you would need. That answer is allowed."
            % (claim, "" if not ok else
               "  Something was checked (%s), but that is not the same as "
               "looking at the result." % how,
               RQA, os.path.join("<project>", ".claude-context", "qa")))}))
        return

    if ok:
        heartbeat("Gate", "evidence found: %s" % how)
        return

    secondhand = bool(SECONDHAND.search(final))
    state[sid] = ts
    try:
        io.open(STATE, "w", encoding="utf-8").write(json.dumps(state, indent=1))
    except Exception:
        pass
    heartbeat("Gate", "BLOCKED: claimed '%s' with no verification" % claim)

    reason = (
        "This reply says \"%s\" but nothing in this turn checked it. Files were "
        "changed and no verification artefact was produced.\n\n"
        "Go and verify it now, then reply. What counts, by the kind of claim:\n"
        "- a page works: load it and read the HTTP status, then screenshot it "
        "at 390px and 1440px\n"
        "- a form works: submit a real test and confirm the row, email or entry "
        "arrived\n"
        "- it is deployed: check the build hash changed, not that the tool said "
        "success\n"
        "- it is fixed: reproduce the failure first, then show it gone\n"
        "- content matches: diff it element by element, never a grep\n"
        "- code is correct: run the build or the tests\n\n"
        "If it genuinely cannot be checked from here, say so plainly in the "
        "reply and say what you would need. That answer is allowed and this "
        "will not block it again."
        % claim)
    if secondhand:
        reason += ("\n\nNote: this turn quotes another tool's own report. That is "
                   "a claim to verify, not evidence.")

    log("BLOCKED  %s" % reason.split("\n")[0][:160])
    sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("GATE ERROR\n" + traceback.format_exc())
    sys.exit(0)
