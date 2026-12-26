# -*- coding: utf-8 -*-
"""UserPromptSubmit hook: name the skills that apply, before the work starts.

Why this exists. Measured over 12 Nov to 12 Dec 2026, across 71 sessions and
189,396 transcript lines, a skill entered the session in only 22 of them, and
nine of the twenty-five were never invoked once, including
verify-before-claiming, which the user restated by hand in more than seventy
messages. The skills were not wrong. Nothing put them in front of the work.
The claim gate runs at Stop, which is after a reply is already written, so the
only enforcement in the system was retrospective.

This hook is the front half. It names the skills and carries a
few short standing rules, never a skill body: the bodies
come to 253 KB and would flood every turn.

Three rules it is built to, each from a failure already recorded in memory:

  * Silence beats noise. A check people learn to ignore is worse than no check,
    so when nothing matches this writes nothing at all.
  * It must stay fast. A check that gets slow stops being run, so the trigger
    index is cached and keyed on the skills' own content.
  * It reads the INSTALLED skills, not the master, because the installed copy
    is what Claude actually loads. It also compares the two and says so when
    they differ, which is the exact failure that left five skills eighteen days
    stale with nobody noticing.

It can never block a prompt. Any error at all exits silently.
"""
import hashlib, io, json, os, re, sys, time

HOME = os.path.expanduser("~")
MASTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "skills")
# Shipped as a plugin, the skills Claude loads are the ones inside the plugin,
# so those are the installed copy and there is no second one to drift from.
# Measured rather than assumed: run against a clean HOME, which is what a
# machine that only ever installed the plugin looks like, this named no skills
# at all for "ye form kaam nahi kar raha" and then told the reader to run
# install.py, a file a plugin user does not have. CLAUDE_PLUGIN_ROOT is set by
# Claude Code when the hook runs from a plugin, and the skills directory is
# checked as well, so a stale variable cannot send it somewhere empty.
PLUGIN_ROOT = os.environ.get("CLAUDE_PLUGIN_ROOT") or ""
AS_PLUGIN = bool(PLUGIN_ROOT) and os.path.isdir(
    os.path.join(PLUGIN_ROOT, "skills"))
INSTALLED = (os.path.join(PLUGIN_ROOT, "skills") if AS_PLUGIN
             else os.path.join(HOME, ".claude", "skills"))
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     ".router-cache.json")
# Written here when a whole site is asked for, read by hook_claim_gate.py.
BUILD_STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           ".build-state.json")

# Bump when the shape of a cached index changes, so an old cache written by
# an older copy of this file is not trusted on its content key alone.
CACHE_VERSION = 2

# How much of a SKILL.md the frontmatter description can occupy. The index is
# built from this much and the cache key covers exactly the same bytes, so a
# change the index would not have seen cannot invalidate it either.
HEAD_BYTES = 6000
MAX_SKILLS = 4
BUDGET = 1600
# A run plan replaces the skill list rather than sitting beside it, so it needs
# its own ceiling. Nine steps with their proof is about 800 characters; this
# leaves room for the standing rules that still ride along.
PLAN_BUDGET = 2600

# Triggers the skills do not carry themselves. Two have no "Triggers on" line
# at all, and none carry Devanagari, which is how this user's voice messages
# arrive. Hinglish in Latin script is already covered by the skills.
SUPPLEMENT = {
    "client-reply": ["client ko reply", "client ko bata", "reply do", "reply de",
                     "email draft", "draft karo", "message bhej", "client reply",
                     "follow up", "followup", "\u0930\u093f\u092a\u094d\u0932\u093e\u092f",
                     "\u0921\u094d\u0930\u093e\u092b\u094d\u091f", "\u092e\u0947\u0932"],
    "seo-complete": ["seo", "meta", "schema", "canonical", "breadcrumb",
                     "sitemap", "indexing", "404", "redirect", "robots.txt",
                     "title tag", "meta description", "geo", "aeo",
                     "\u0930\u093f\u0921\u093e\u092f\u0930\u0947\u0915\u094d\u091f"],
    "forms-and-leads": ["\u092b\u0949\u0930\u094d\u092e", "\u092b\u093e\u0930\u094d\u092e",
                        "\u0932\u0940\u0921", "\u0932\u0940\u0921\u094d\u0938"],
    "responsive-qa": ["\u092e\u094b\u092c\u093e\u0907\u0932", "\u0938\u094d\u0915\u094d\u0930\u0940\u0928",
                      "\u0930\u093f\u0938\u094d\u092a\u093e\u0928\u094d\u0938\u093f\u0935"],
    "verify-before-claiming": [
        "verify", "test karo", "check karo", "assumption", "assume",
        "hallucinat", "halucinat", "sure ho", "confirm",
        "\u0935\u0947\u0930\u0940\u092b\u093e\u0907", "\u091f\u0947\u0938\u094d\u091f",
        "\u0928\u0939\u0940\u0902 \u0915\u0930\u0928\u093e", "\u0905\u091c\u092e\u094d\u092a\u0936\u0928",
        "\u090f\u091c\u092e\u094d\u092a\u0936\u0928", "\u0939\u0947\u0932\u0941\u0938\u093f\u0928\u0947\u091f",
        "\u0935\u093f\u091c\u0941\u0905\u0932\u093e\u0907\u091c"],
    "production-ready": ["\u092a\u094d\u0930\u094b\u0921\u0915\u094d\u0936\u0928 \u0930\u0947\u0921\u0940",
                         "\u0938\u094d\u0915\u0947\u0932\u0947\u092c\u0932"],
    "scope-discipline": ["sirf ye", "mat chhed", "mat cherna", "mat karna",
                         "only this", "do not change", "read only", "read-only",
                         "edit mat", "delete mat",
                         "\u0938\u093f\u0930\u094d\u092b", "\u092e\u0924 \u0915\u0930\u094b"],
    "fix-job": ["kitna hua", "kya bacha", "kitna bacha", "status", "what is left",
                "pending", "kaam bacha", "\u0915\u094d\u092f\u093e \u092c\u091a\u093e",
                "\u0938\u094d\u091f\u0947\u091f\u0938"],
}

# The things he repeated most that no skill owns. Conditional, never always on.
# ---------------------------------------------------------------- run plans
# Some requests are a whole job, not one task, and naming the skills for them
# is not enough: over 71 recorded sessions a skill entered only 22, nine of the
# twenty-five were never invoked once, and fix-job, which already orchestrates
# this exact work, was invoked zero times. Somebody had to remember. These
# plans hand over the ORDER and, for each step, the file that has to exist
# before the step counts as done, so one request starts the chain instead of
# one task. A step with no file is not done, which is the only line here that
# does any real work: it turns "I ran the check" into something on disk.
#
# Kept to a handful on purpose. A plan for every request is a plan nobody
# reads, which is the failure these were written to escape.
PLANS = [
    (["website banao", "site banao", "page banao", "landing page",
      "build a site", "build a website", "new website", "naya site",
      "redesign", "rebuild", "website bana do", "site bana do",
      u"\u0935\u0947\u092c\u0938\u093e\u0907\u091f \u092c\u0928\u093e",
      u"\u0938\u093e\u0907\u091f \u092c\u0928\u093e",
      u"\u0930\u0940\u0921\u093f\u091c\u093e\u0907\u0928"],
     "Building or rebuilding a site is one job, and one line with a link is "
     "enough of a brief for all of it. Run the steps in order and start the "
     "next as soon as the one before is done, without being asked in between. "
     "Given no reference and no direction, choose them yourself, say which in "
     "one line and carry on.",
     [("build-route", "where the site lives, and every page of the old one read"),
      ("study-reference", "direction.md: three real sites found and measured, "
       "one direction, a layout and a picture for each section"),
      ("web-build-standards", "the whole site from direction.md, by "
       "design-first.md. The scaffold is wiring, never the design"),
      ("web-build-standards look.js", "look.json with 0 major, the full-page "
       "screenshots opened, then at least one more design pass"),
      ("copy-standards + origin.py",
       "no AI tells, and origin.json: nothing we wrote is already on another "
       "site, with the client's old pages passed as --source"),
      ("seo-complete + launch-files",
       "title, JSON-LD, sitemap, favicon.ico, robots.txt, og:image"),
      ("responsive-qa", "findings.json AND its screenshots, opened and looked at"),
      ("security-pass", "security.json and exposure.json"),
      ("production-ready",
       "ready.json where there is source to read: only what that tier needs"),
      ("forms-and-leads", "one real test submission that arrived"),
      ("fix-job --type build", "the gate, which refuses to close on a blocker")]),

    (["go live", "launch karna", "live karna", "launch kar do", "publish karna",
      "cutover", "live kar do", "ab live",
      u"\u0932\u093e\u0907\u0935 \u0915\u0930", u"\u0932\u0949\u0928\u094d\u091a"],
     "A launch is a gate, not a step. Nothing ships while a blocker stands.",
     [("fix-job --type golive", "job.json, with the gate open"),
      ("migration-parity", "every old page's content found on the new one"),
      ("launch-files", "each file carrying the LIVE domain, never a preview URL"),
      ("responsive-qa", "findings.json and the screenshots"),
      ("security-pass", "qa/security.json and qa/exposure.json"),
      ("rollback", "the way back, written down before the way forward")]),

    (["naya client", "new client", "intake", "client aaya", "onboard",
      u"\u0928\u092f\u093e \u0915\u094d\u0932\u093e\u0907\u0902\u091f"],
     "A new client is read before anything is touched. Change nothing today.",
     [("fix-job --type intake", "job.json, type intake, which has no apply"),
      ("site-recon", "recon.json: DNS, host, CMS, mail, who owns what"),
      ("security-pass", "a key in the bundle is the day-one find"),
      ("client-log", "what they sent and said, dated, in the project")]),
]


# "Make this site again" in the words people type it in.
#
# The plan above was keyed to fixed phrases, and on 26 Dec 2026 the first real
# use of the plugin on another account was "is website ko redeveloed karo" and
# a link. Not one phrase matched, so the hook printed nothing, no chain was
# started, and the page that came back was an ordinary one. A list of phrases
# cannot hold every spelling, so this asks for two things near each other
# instead: a word for doing it over, and a site or a link for it to be done to.
_SITE = (r"(?:web\s?-?sites?|sites?|web\s?-?pages?|home\s?-?pages?|landing|"
         r"https?://|www\.|"
         u"\u0935\u0947\u092c\u0938\u093e\u0907\u091f|\u0938\u093e\u0907\u091f|\u092a\u0947\u091c)")
_AGAIN = (r"(?:\bre-?\s?dev[a-z]*|\bre-?\s?des[a-z]*n[a-z]*|\bre-?build[a-z]*|"
          r"\bre-?vamp[a-z]*|\bre-?make\b|\bre-?creat[a-z]*|\bmake-?\s?over\b|"
          r"\bmoderni[sz]e\b|"
          u"\u0930[\u0940\u093f]\\s?\u0921\u0947\u0935|\u0930[\u0940\u093f]\\s?\u0921\u093f\u091c)")
_MAKE = (r"(?:\bbana(?:o|do|\s?do|\s?de|na|ni|kar|\s?ke)\b|\bbnao\b|\bbanwa[a-z]*|"
         u"\u092c\u0928\u093e)")
_NEW = (r"(?:\bna(?:ya|yi|ye|i)\b|\bnew\b|\bdo?u?bara\b|\b(?:phir|fir)\s?se\b|"
        r"\b(?:better|modern|premium|ac+h+[aie])\b|"
        u"\u0928\u092f\u093e|\u0928\u0908|\u0926\u094b\u092c\u093e\u0930\u093e|\u0926\u0941\u092c\u093e\u0930\u093e|\u092b\u093f\u0930 \u0938\u0947)")
_REACH = 60
_SITE, _AGAIN, _MAKE, _NEW = [re.compile(x, re.I)
                              for x in (_SITE, _AGAIN, _MAKE, _NEW)]
# A link is long and sits between the two words, so it is folded to its scheme
# before the distance is measured.
_LINK = re.compile(r"(https?://|www\.)\S+", re.I)


def _together(text, *kinds):
    """One of each kind within reach of the others, in any order.

    Positions rather than one big pattern: a pattern that tries every order
    with a gap between each is slow on a long pasted voice note, and this hook
    runs on every prompt.
    """
    spots = [[m.start() for m in k.finditer(text)] for k in kinds]
    if not all(spots):
        return False
    return any(all(any(abs(b - a) <= _REACH for b in other)
                   for other in spots[1:]) for a in spots[0])


def arm_gate(session, cwd):
    """Tell the Stop hook that this session was asked for a whole site.

    A plan is advice until something checks it, and advice is what the first
    outside user got: a page, and "no, I will do it now" when asked whether
    the rest had been done. hook_claim_gate.py reads this and holds the reply
    until the proof files are there.
    """
    if not session:
        return
    try:
        st = json.loads(io.open(BUILD_STATE, encoding="utf-8").read())
    except Exception:
        st = {}
    t = time.time()
    st = {k: v for k, v in st.items() if t - v.get("started", 0) < 3 * 86400}
    st[session] = {"started": t, "cwd": cwd or "", "blocks": 0}
    try:
        io.open(BUILD_STATE, "w", encoding="utf-8").write(json.dumps(st))
    except OSError:
        pass


def build_request(low):
    t = _LINK.sub(r"\1", low)
    return _together(t, _AGAIN, _SITE) or _together(t, _MAKE, _NEW, _SITE)


# The phrases above that can only mean a whole site. "landing page" and
# "redesign" on their own also turn up in small edits, and holding a one-line
# fix to an eleven step chain is how a gate gets switched off.
WHOLE_SITE = ["website banao", "site banao", "build a site", "build a website",
              "website bana do", "site bana do",
              u"\u0935\u0947\u092c\u0938\u093e\u0907\u091f \u092c\u0928\u093e"]


def whole_site(low):
    return build_request(low) or bool(hits(low, WHOLE_SITE))


def plan_for(low):
    """The first plan whose words are in this request, or None."""
    for n, (keys, why, steps) in enumerate(PLANS):
        if hits(low, [k.lower() for k in keys]) or (n == 0 and build_request(low)):
            return why, steps
    return None


CONTEXT_FIRST = (
    "Fewest questions, most context: read the project's CONTEXT file, open "
    "every file and page named, and check what the job already knows BEFORE "
    "asking anything. Then ask what none of those can answer, all at once, "
    "each with your own recommendation. Decide the ordinary calls yourself.")

STANDING = [
    (["login", "logged in", "log in", "sign in", "signin", "password",
      "otp", "2fa", "captcha", "verify karo", "profile", "gsc", "gtm",
      "webflow", "wp-admin", "wordpress", "lovable", "open karo", "extension",
      "browser",
      "\u092a\u094d\u0930\u094b\u092b\u093e\u0907\u0932", "\u0932\u0949\u0917\u093f\u0928",
      "\u092a\u093e\u0938\u0935\u0930\u094d\u0921"],
     "Anything behind a login goes through the browser he names, by that exact "
     "name, with his own extension and profile. Two profiles with similar names "
     "are different browsers. Never sign in yourself, never create an account, "
     "never type a password, a card number or a one-time code. Do not stop "
     "there either: open the tab, leave it on the exact screen, say in one line "
     "what to fill or click, naming the host in the address bar, then wait. "
     "When he says it is done, read the page yourself before believing it, and "
     "carry the whole rest of the job to the end. build-route has the handover "
     "in full."),
    (["publish", "published", "deploy", "live kar", "live ho", "go live",
      "\u092a\u092c\u094d\u0932\u093f\u0936", "\u0932\u093e\u0907\u0935"],
     "After publishing: open the live URL and look at the thing that changed, "
     "at phone and desktop width, before saying anything about it."),
    (["reply", "email", "message", "client ko", "draft", "sheet", "doc",
      "\u0930\u093f\u092a\u094b\u0930\u094d\u091f"],
     "Writing for him or a client: short plain English, no em or en dashes, "
     "no markdown, one copy block. Name the page URL and the section, then "
     "old site versus ours versus what you propose. Always complete URLs."),
    (["old site", "purani", "migration", "rebuild", "redesign", "carry over",
      "\u092e\u093e\u0907\u0917\u094d\u0930\u0947\u0936\u0928", "\u092a\u0941\u0930\u093e\u0928\u0940"],
     "Parity is every heading, paragraph, phone number, form field, image, alt "
     "text and link. Check the old page itself, not your memory of it."),
    (["form", "lead", "enquiry", "\u092b\u0949\u0930\u094d\u092e", "\u0932\u0940\u0921"],
     "Form work starts with an inventory: every form on the site, its trigger, "
     "its fields and where its lead lands. Four forms in these projects submit "
     "nowhere. Decide where the real test runs before building, because it "
     "cannot be run on a live client site."),
]


# Not everything that arrives on UserPromptSubmit is the user asking for
# something. The harness also submits background task notifications, compaction
# summaries, artifact notices and image markers through the same event, and this
# hook answered one of those in its first hour: a finished background command
# carried the word "status" and the router helpfully suggested fix-job to
# nobody. These markers are read off the transcript, not guessed: they are the
# literal openings the harness writes.
NOT_A_PROMPT = (
    "<task-notification>",
    "SYSTEM NOTIFICATION - NOT USER INPUT",
    "<system-reminder>",
    "<artifact-content-authored-by-others/>",
    "<ci-monitor-event>",
    "This session is being continued from a previous conversation",
    "[Image: source:",
    # A subagent's report arrives as a prompt. One that had built a site was
    # read here as somebody asking for one, on 26 Dec 2026.
    "Another Claude session sent a message:",
    "<agent-message",
)


# The injected blocks that arrive wrapped in a tag, and so can be cut out
# cleanly. The rest of NOT_A_PROMPT is plain text with no closing marker.
WRAPPED = (("<system-reminder>", "</system-reminder>"),
           ("<task-notification>", "</task-notification>"),
           ("<ci-monitor-event>", "</ci-monitor-event>"))


def strip_injected(text):
    """The person's own words, with the harness's wrapped blocks cut out."""
    out = text
    for open_t, close_t in WRAPPED:
        while True:
            i = out.find(open_t)
            if i < 0:
                break
            j = out.find(close_t, i)
            if j >= 0:
                out = out[:i] + out[j + len(close_t):]
            else:
                # No closing tag. Whether the rest belongs to the person turns
                # on WHERE the tag is, not on whether it was closed: a real
                # task notification arrives unclosed and starts the text, which
                # routertest caught the moment the first guess said otherwise.
                # At the start, everything after it is the harness's. Mid-text,
                # it is a tag the person typed, so only the tag goes.
                if out[:i].strip():
                    out = out[:i] + out[i + len(open_t):]
                else:
                    out = out[:i]
    return out


def is_a_prompt(text):
    """A real request from the person, not something the harness injected.

    This was a substring search over the first 400 characters, so a real
    request that merely QUOTED one of these markers was dropped and the person
    got no skills for it. Asking about the system's own hooks is a normal
    thing to do here, and that is exactly the request it silently refused.

    The markers mark injected blocks, so the question is whether anything of
    the person's own is left once those blocks are cut out. A prompt that is
    only an injected block has nothing left; a prompt that quotes one still
    has its own words.
    """
    # No startswith shortcut here. A prompt that OPENS with a system reminder
    # and then carries the person's own words is still their prompt, and that
    # is the ordinary shape of one in this harness.
    rest = strip_injected(text)
    # The unwrapped markers have no closing tag to cut to, so if one of those
    # is present the text is treated as injected, as before.
    for m in NOT_A_PROMPT:
        if not any(m == o for o, _ in WRAPPED) and m in rest:
            return False
    return len(rest.strip()) >= 3


def read_payload():
    # Read bytes and decode UTF-8 ourselves, which is correct whatever the
    # interpreter was launched with.
    #
    # An earlier comment here said sys.stdin.read() mangles every Devanagari
    # prompt on this machine. That was measured with "-I", and install_hooks.py
    # registers this hook with "-X utf8", where stdin is already UTF-8 and
    # sys.stdin.read() reads Devanagari correctly. The bug was in the test
    # harness, not in the path that runs, and three separate checks agreed with
    # each other because all three were run under the wrong flag. Decoding the
    # bytes here is still right, because it does not depend on the flag at all,
    # but it fixed nothing that was broken in production.
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    except Exception:
        raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}


def prompt_of(p):
    return (p.get("prompt") or p.get("user_prompt") or
            (p.get("message") or {}).get("content") or "")


def newest(root):
    hi = 0.0
    for dp, _, fn in os.walk(root):
        for f in fn:
            try: hi = max(hi, os.path.getmtime(os.path.join(dp, f)))
            except OSError: pass
    return hi


def parse_triggers(desc):
    """Pull the quoted phrases out of a skill's own 'Triggers on ...' line."""
    m = re.search(r"Triggers on\s+(.+)$", desc, re.S | re.I)
    if not m:
        return []
    return [q.strip().lower() for q in re.findall(r'"([^"]{2,60})"', m.group(1))]


def read_heads():
    """The front of every installed SKILL.md, which is all the index is built
    from. Read once and used twice: to decide whether the cache is still
    good, and, when it is not, to build the new index without reading the
    same files again."""
    out = []
    if not os.path.isdir(INSTALLED):
        return out
    for name in sorted(os.listdir(INSTALLED)):
        p = os.path.join(INSTALLED, name, "SKILL.md")
        if not os.path.isfile(p):
            continue
        try:
            out.append((name, io.open(p, encoding="utf-8",
                                      errors="ignore").read(HEAD_BYTES)))
        except OSError:
            continue
    return out


def index_key(heads):
    """What the cached index is keyed on: the content it was built from.

    This was a modification time, and a modification time answers a question
    nobody asked. A file restored from a backup, checked out from an older
    commit, or copied in with its timestamp preserved is older than the
    cache stamp while being different from what the cache holds, so the
    router went on matching against skills that were no longer on disk. That
    happened here on 21 Dec 2026 and cost a wrong test result before anyone
    suspected the cache. Content cannot lie about itself.

    SUPPLEMENT is folded in because it adds trigger phrases of its own, so
    editing this file has to invalidate the cache as surely as editing a
    skill does. Measured the same day: 3.8ms against 7.7ms for the walk it
    replaces, because 26 small reads beat stat-ing every file under them."""
    h = hashlib.sha256()
    h.update(("v%d\n" % CACHE_VERSION).encode("utf-8"))
    h.update(repr(sorted((k, sorted(v)) for k, v in SUPPLEMENT.items()))
             .encode("utf-8"))
    for name, head in heads:
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        h.update(head.encode("utf-8", "replace"))
        h.update(b"\0")
    return h.hexdigest()


def build_index(heads=None):
    idx = {}
    if heads is None:
        heads = read_heads()
    for name, head in heads:
        d = re.search(r"^description:\s*(.+?)(?:\n[a-z_]+:|\n---)", head,
                      re.S | re.M)
        phrases = parse_triggers(d.group(1) if d else "")
        phrases += [x.lower() for x in SUPPLEMENT.get(name, [])]
        seen, keep = set(), []
        for x in phrases:
            if x not in seen:
                seen.add(x); keep.append(x)
        if keep:
            idx[name] = keep
    return idx


def load_index():
    heads = read_heads()
    key = index_key(heads)
    try:
        c = json.loads(io.open(CACHE, encoding="utf-8").read())
        if c.get("key") == key and c.get("index"):
            return c["index"]
    except Exception:
        pass
    idx = build_index(heads)
    try:
        io.open(CACHE, "w", encoding="utf-8").write(
            json.dumps({"key": key, "index": idx,
                        "built": time.strftime("%Y-%m-%d %H:%M:%S")}))
    except OSError:
        pass
    return idx


# What counts as "still inside a word" on either side of a short trigger.
#
# The boundary used to be [a-z0-9], which is a Latin alphabet and nothing else.
# Devanagari characters are not in it, so every short Devanagari trigger
# matched inside longer Devanagari words: \u0932\u0940\u0921 (lead) fired on
# \u0932\u0940\u0921\u0930 (leader), while the Latin "lead" correctly did not
# fire on "leads". The same rule, applied to one script only.
#
# \w covers letters and digits in every script, but NOT a Devanagari combining
# mark: re.match(r"\w", "\u093e") is False, measured rather than assumed. So
# the vowel signs, the virama and the nasal signs are named explicitly, or a
# trigger would still match with a matra hanging off it.
WORDISH = (r"[\w"
           r"\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963"
           r"\u0981-\u0983\u09bc-\u09cd"      # Bengali, same shape
           r"]")


def hits(text, phrases):
    """A short phrase must stand as a word; a long one may sit inside another."""
    found = []
    for p in phrases:
        if len(p) <= 4:
            if re.search(r"(?<!%s)%s(?!%s)" % (WORDISH, re.escape(p), WORDISH),
                         text):
                found.append(p)
        elif p in text:
            found.append(p)
    return found


# Words that are real triggers for their skill but also ordinary words
# somewhere else. On their own they are not enough; with any second phrase
# from the same skill they count normally.
# A phrase that is a real trigger for its skill AND an ordinary word in some
# other world, with the words that mean the other world is the one in play.
#
# The blanket version of this rule listed thirteen words and cancelled any
# single match among them. Eight of the thirteen were never declared by a skill
# at all, and cancelling the other five broke three real triggers that were
# measured going silent: "template se banao", "theme file edit karo" and
# "site ko watch pe daal do". Only "plugin" has the problem this is for, and
# only when the request names the other world.
AMBIGUOUS = {
    "plugin": ("claude code", "claude-code", ".plugin", "mcp", "skill",
               "hook", "subagent", "slash command"),
}


def cancelled(h, low):
    """True when a skill's only match is a word the request means otherwise."""
    if len(h) != 1:
        return False
    others = AMBIGUOUS.get(h[0])
    return bool(others) and any(o in low for o in others)




def drift():
    """The failure this system had no detector running for: the copy Claude
    loads is not the copy that was edited."""
    if AS_PLUGIN:
        # One copy, which Claude loads directly. Nothing to compare, and the
        # install.py this note tells you to run is not part of a plugin.
        return None
    try:
        if not os.path.isdir(MASTER):
            return None
        if newest(MASTER) - newest(INSTALLED) > 2:
            return ("The skills in %s are newer than the installed copy Claude "
                    "loads. Run `python .ai-system\\install.py --status`, and "
                    "`--apply` if it reports drift." % MASTER)
    except Exception:
        pass
    return None


def main():
    payload = read_payload()
    text = prompt_of(payload)
    if not isinstance(text, str) or len(text.strip()) < 3:
        sys.exit(0)
    if not is_a_prompt(text):
        sys.exit(0)
    # Match on the person's words, not on the harness's. A system reminder
    # listing the project rules contains "website", "form" and "client", and
    # those were being counted as if the person had typed them.
    low = strip_injected(text).lower()

    idx = load_index()
    scored = []
    for name, phrases in idx.items():
        h = hits(low, phrases)
        # "ye claude code plugin dekho" pulled in wordpress-work on the single
        # word "plugin", twice noticed in real use. Cancelled only when the
        # request also names the world the word belongs to instead.
        if cancelled(h, low):
            h = []
        if h:
            scored.append((len(h), name, h))
    scored.sort(key=lambda r: (-r[0], r[1]))

    lines = []
    plan = plan_for(low)
    if plan and whole_site(low):
        arm_gate(payload.get("session_id"), payload.get("cwd"))
    if plan:
        why, steps = plan
        lines.append(why)
        lines.append("")
        for i, (what, proof) in enumerate(steps, 1):
            lines.append("  %d. %-22s -> %s" % (i, what, proof))
        lines.append("")
        lines.append("A step whose named proof does not exist on disk is NOT "
                     "done: do it now rather than reporting it. Say which "
                     "steps were skipped and why, never silently.")
        if scored:
            others = [n for _, n, _ in scored
                      if not any(n in w for _, s2 in [plan] for w, _ in s2)]
            if others:
                lines.append("Also matched: " + ", ".join(others[:5]))
    elif scored:
        lines.append("Skills that cover this request. Load the ones that apply "
                     "with the Skill tool before starting, not after:")
        for _, name, h in scored[:MAX_SKILLS]:
            lines.append("  %s   (matched: %s)" % (name, ", ".join(h[:3])))
        extra = len(scored) - MAX_SKILLS
        if extra > 0:
            lines.append("  %d more also match: %s"
                         % (extra, ", ".join(n for _, n, _ in scored[MAX_SKILLS:])))

    notes = [t for keys, t in STANDING if hits(low, [k.lower() for k in keys])]
    # Rides along with any real work, keyed to nothing, because the request it
    # answers was general: ask fewer questions and understand more before
    # asking. A question he can answer with "dekh lo" is a question that should
    # have been a file read.
    if lines:
        notes.append(CONTEXT_FIRST)
    if notes:
        lines.append("")
        lines.append("Standing rules this request touches:")
        for n in notes:
            lines.append("  - " + n)

    # Drift rides along with a hint; it never speaks on its own. Editing a
    # skill makes master newer than installed, which is the normal state in the
    # middle of working on one, and a hook that announced it on every "thanks
    # bhai" would be the noise this hook was just made quiet to avoid. It still
    # arrives the next time a skill matches, which is when it changes anything.
    if lines:
        d = drift()
        if d:
            lines.append("")
            lines.append("Note: " + d)

    if not lines:
        sys.exit(0)

    ctx = "\n".join(lines)
    cap = PLAN_BUDGET if plan else BUDGET
    if len(ctx) > cap:
        # Cut from the END of the standing rules, never into the plan: the
        # steps and their proof are the part that changes what happens.
        ctx = ctx[:cap].rsplit("\n", 1)[0]
    out = json.dumps({"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit", "additionalContext": ctx}})
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Never let this stand between the user and their prompt.
        sys.exit(0)
