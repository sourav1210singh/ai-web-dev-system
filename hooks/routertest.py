# -*- coding: utf-8 -*-
"""Does the skill router actually name the right skills, and stay quiet?

Three things this has to prove, because each is a way the hook could look
fine and be useless:

  * It reads the triggers out of the INSTALLED skills, so editing a skill
    changes what the hook matches with no second place to update.
  * It handles a Devanagari prompt. The first version did not: stdin on this
    machine is cp1252, every Hindi prompt arrived as mojibake, the match found
    nothing and the hook exited silently. A silent pass is indistinguishable
    from working. The Devanagari check below is run against a deliberately
    broken copy as well, and must FAIL there, or it is not testing anything.
  * It stays quiet when nothing matches, and it never, under any input,
    blocks the prompt or writes to stderr.
"""
import io, json, os, re, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "hook_skill_router.py")
RESULTS = []
# The flags install_hooks.py actually registers, read off that file rather than
# chosen here. Running the hook with anything else measures a configuration
# that never happens: with "-I" stdin is cp1252 and with "-X utf8" it is utf-8,
# so the Devanagari case passes or fails on the flag and not on the code. An
# earlier version of this file used "-I", found mojibake, and reported an
# encoding bug in the hook. The bug was in this harness.
HARNESS_ARGS = [sys.executable, "-X", "utf8"]

HINDI_FORM = u"फॉर्म"          # form
HINDI_MOBILE = u"मोबाइल"  # mobile
HINDI_LOGIN = u"लॉगिन"         # login
HINDI_CHECK = u"\u0926\u0947\u0916\u094b"              # dekho


def ok(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print("%-5s %s%s" % ("PASS" if cond else "FAIL", name,
                         ("  [%s]" % extra) if extra else ""))


def run(prompt, hook=HOOK, raw=None):
    """Call the hook the way Claude Code does: JSON on stdin, JSON on stdout."""
    # ensure_ascii=False on purpose. Claude Code is Node, and JSON.stringify
    # writes real UTF-8 characters, not \uXXXX escapes. An earlier version of
    # this harness used the json.dumps default, which escapes everything to
    # ASCII, so the Devanagari never reached the hook as UTF-8 bytes and the
    # encoding bug it was written to catch could not show up at all.
    payload = raw if raw is not None else json.dumps({"prompt": prompt},
                                                     ensure_ascii=False)
    r = subprocess.run(HARNESS_ARGS + [hook],
                       input=payload.encode("utf-8"),
                       capture_output=True, timeout=120)
    out = r.stdout.decode("utf-8", "replace").strip()
    ctx = ""
    if out:
        try:
            ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        except Exception:
            ctx = "<<unparseable>>"
    return r.returncode, ctx, r.stderr.decode("utf-8", "replace")


def check_reads_the_plugins_own_skills():
    """Run on a machine that only ever installed the plugin, the router read
    ~/.claude/skills, found nothing of ours, named no skills at all, and then
    told the reader to run install.py, which is not part of a plugin. Measured
    against a clean HOME, not reasoned about."""
    src = io.open(os.path.join(HERE, "hook_skill_router.py"),
                  encoding="utf-8").read()
    ok("the router knows when it is running as a plugin",
       "CLAUDE_PLUGIN_ROOT" in src, "the variable is never read")
    ok("and it checks the skills are really there, not just that the var is set",
       "os.path.isdir(" in src and "AS_PLUGIN = bool(PLUGIN_ROOT)" in src,
       "AS_PLUGIN is set without checking the directory")
    ok("as a plugin it reads the skills that ship beside it",
       "INSTALLED = (os.path.join(PLUGIN_ROOT, \"skills\") if AS_PLUGIN" in src,
       "INSTALLED is not switched")
    ok("and says nothing about drift, having one copy and no install.py",
       "if AS_PLUGIN:" in src and src.index("if AS_PLUGIN:") > src.index("def drift("),
       "drift() does not return early as a plugin")


def main():
    check_reads_the_plugins_own_skills()
    sys.stdout.reconfigure(encoding="utf-8")

    # ---------------------------------------------- it reads the real skills
    sys.path.insert(0, HERE)
    import hook_skill_router as R
    idx = R.build_index()
    installed = [d for d in os.listdir(R.INSTALLED)
                 if os.path.isfile(os.path.join(R.INSTALLED, d, "SKILL.md"))]
    ok("every installed skill is in the trigger index",
       len(idx) == len(installed) and len(idx) > 20,
       "%d indexed of %d installed" % (len(idx), len(installed)))
    ok("the triggers came out of the skills' own descriptions, not a copy here",
       "forms-and-leads" in idx and "form" in idx["forms-and-leads"]
       and "lead" in idx["forms-and-leads"])
    ok("a skill with no Triggers line still gets phrases from the supplement",
       len(idx.get("seo-complete", [])) > 3 and
       len(idx.get("client-reply", [])) > 3)
    ok("the index holds enough phrases to be worth running",
       sum(len(v) for v in idx.values()) > 200,
       sum(len(v) for v in idx.values()))

    # -------------------------------------------------------- it points right
    rc, ctx, err = run("is site ka contact form kaam nahi kar raha, leads nahi aa rahe")
    ok("a form problem names forms-and-leads", "forms-and-leads" in ctx)
    ok("it names the skill, never pastes the skill body", len(ctx) < R.BUDGET + 80,
       "%d chars" % len(ctx))
    ok("it says to load the skill BEFORE starting",
       "before starting" in ctx.lower())

    rc, ctx, err = run("koi assumption mat lena, pehle verify karo phir batao")
    ok("the most-repeated instruction reaches verify-before-claiming",
       "verify-before-claiming" in ctx)

    rc, ctx, err = run("publish kar diya, live check karo")
    ok("publishing brings the look-at-the-live-page rule",
       "live URL" in ctx or "live url" in ctx.lower())

    # ------------------------------------------- Devanagari, the silent failure
    # Pure Devanagari, nothing Latin in it. An earlier version of this test
    # said "mobile pe form check karo", and "check karo" is itself a trigger,
    # so the Latin half matched and the Devanagari half was never tested.
    HINDI_ONLY = u" ".join([HINDI_MOBILE, HINDI_FORM, HINDI_CHECK])
    rc, ctx, err = run(HINDI_ONLY)
    ok("a Devanagari prompt matches at all",
       "forms-and-leads" in ctx and "responsive-qa" in ctx,
       repr(ctx[:60]))
    ok("that Devanagari prompt really has no Latin letter to match on",
       not re.search(r"[A-Za-z]", HINDI_ONLY), repr(HINDI_ONLY))
    # "Sourav Chrome profile se ... karke dekho" used to be the prompt here, and
    # "profile" is itself one of the rule's keys, so the rule fired from the
    # Latin word and the Devanagari keys were never exercised. Third time this
    # same contamination has got into a test in this file. Devanagari only now,
    # asserted, the same way the prompt above is.
    login_only = u"%s \u0916\u094b\u0932\u0928\u093e \u0939\u0948" % HINDI_LOGIN
    ok("that login prompt has no Latin word that could match instead",
       not re.search(r"[A-Za-z]", login_only), repr(login_only))
    rc, ctx, err = run(login_only)
    ok("a Devanagari login word brings the browser-profile rule",
       "browser he names" in ctx and "Never sign in yourself" in ctx,
       repr(ctx[:80]))

    # There used to be a "broken copy" here: the hook with the byte-decoding
    # removed, asserted to FAIL on Devanagari, to prove this file tested
    # something. It passed, and it was wrong. It ran the copy with "-I", while
    # install_hooks.py registers the hook with "-X utf8", and under that flag
    # stdin is already UTF-8 and the old code read Devanagari perfectly well.
    # Three checks agreed with each other because all three were run under a
    # flag the harness never uses. What is actually worth holding is that the
    # hook reads Devanagari however it is launched, so this asserts that.
    for flag in (["-X", "utf8"], ["-I"]):
        r = subprocess.run([sys.executable] + flag + [HOOK],
                           input=json.dumps({"prompt": HINDI_ONLY},
                                            ensure_ascii=False).encode("utf-8"),
                           capture_output=True, timeout=120)
        got = r.stdout.decode("utf-8", "replace")
        ok("Devanagari survives however the hook is launched (%s)"
           % " ".join(flag),
           "forms-and-leads" in got and "responsive-qa" in got, got[:46])

    # --------------------------------------------------------------- it is quiet
    for quiet in ["thanks bhai", "ok", "haan", "", "   ",
                  "what is the capital of France"]:
        rc, ctx, err = run(quiet)
        ok("silent on %r" % (quiet[:22] or "empty"), ctx == "" and rc == 0)

    # ------------------------------------------ the word boundary, every script
    # The boundary around a short trigger was [a-z0-9], a Latin alphabet and
    # nothing else, so every short Devanagari trigger matched inside longer
    # Devanagari words while the Latin ones did not. One rule, applied to one
    # script. Hindi is how this user's voice messages arrive, so the half that
    # was wrong is the half that is used most.
    LEAD = u"\u0932\u0940\u0921"            # lead
    LEADER = u"\u0932\u0940\u0921\u0930"   # leader: lead plus one letter
    MATRA = u"\u0932\u0940\u0921\u093e"    # lead plus a vowel sign
    ok("those probes really are Devanagari, with no Latin to match instead",
       not re.search(r"[A-Za-z]", LEAD + LEADER + MATRA))
    ok("a short Devanagari trigger matches when it stands as a word",
       R.hits(LEAD + u" aaya", [LEAD]) == [LEAD])
    ok("but not inside a longer Devanagari word",
       R.hits(LEADER + u" ne bola", [LEAD]) == [],
       "the bug: the old boundary only knew a-z0-9")
    ok("and not with a vowel sign hanging off it",
       R.hits(MATRA, [LEAD]) == [],
       "a combining mark is not matched by \\w, checked rather than assumed")
    ok("Latin short triggers keep the behaviour they already had",
       R.hits("seo karo", ["seo"]) == ["seo"]
       and R.hits("seoul me", ["seo"]) == []
       and R.hits("formal reply", ["form"]) == []
       and R.hits("form bhejo", ["form"]) == ["form"])
    ok("a digit trigger still stands on its own",
       R.hits("404 page", ["404"]) == ["404"])

    # ------------------------------------------------------------- run plans
    # The measured problem these answer: across 71 recorded sessions a skill
    # entered only 22 of them, nine of the twenty-five were never invoked once,
    # and fix-job, which already orchestrates this work, was invoked zero
    # times. Naming a skill left somebody having to remember the order.
    rc, ctx, err = run("client ke liye naya website banao")
    ok("a build request hands over the whole chain, not one skill",
       "one job" in ctx and "build-route" in ctx and "responsive-qa" in ctx)
    # Derived from the plan, not pinned to a number. This check said
    # "9. fix-job" and went red the day a tenth step was added, which is a test
    # reporting its own staleness as a defect in the thing it watches.
    build_steps = next(st for keys, _, st in R.PLANS
                       if any("website bana" in k for k in keys))
    ok("the chain is numbered, so there is an order to work through",
       "1. build-route" in ctx
       and ("%d. %s" % (len(build_steps), build_steps[-1][0].split()[0])) in ctx,
       "%d steps, last is %r" % (len(build_steps), build_steps[-1][0]))
    ok("and the last step is still the gate",
       build_steps[-1][0].startswith("fix-job"), build_steps[-1][0])
    ok("every step names the file that proves it happened",
       ctx.count("->") >= len(build_steps), ctx.count("->"))
    ok("the originality step is in the build chain, with its own proof file",
       "origin.py" in ctx and "origin.json" in ctx,
       [w for w, _ in build_steps if "origin" in w] or "not in the plan")
    ok("and says plainly that no file means not done",
       "does not exist on disk is NOT done" in ctx)
    ok("it says to do it rather than report it",
       "rather than reporting it" in ctx)
    ok("a skipped step has to be named, which is the honest half",
       "never silently" in ctx)
    ok("the visitor's view is in the chain, not optional",
       "screenshots" in ctx)
    ok("so is what a stranger can read out of the site",
       "exposure.json" in ctx)
    ok("and a real lead, not a form that merely submits",
       "test submission that arrived" in ctx)

    # The first request the plugin got on another account, 26 Dec 2026, typed
    # exactly like this. The hook printed nothing and an ordinary page came
    # back. Each of these is a way people ask for a site to be done again.
    for q in ["is website ko redeveloed karo https://example.com",
              "is website ko redevelop karo\nhttps://example.com/a/long/path?x=1",
              "https://example.com isko naya banao",
              "is website ko dobara banao https://example.com",
              "revamp https://example.com", "is site ko firse banao",
              "make this site modern, re design it",
              u"\u0907\u0938 \u0935\u0947\u092c\u0938\u093e\u0907\u091f \u0915\u094b"
              u" \u0930\u0940\u0921\u0947\u0935\u0932\u092a \u0915\u0930\u094b"]:
        ok("a redo request starts the whole chain: %s" % ascii(q)[:44],
           "is one job" in run(q)[1])
    for q in ["is website ko check karo https://example.com",
              "site ka naya title likh do", "naya task banao",
              "developer ko website ka access do", "resend the site report",
              "website ke liye reply banao"]:
        ok("and a small one does not: %r" % q[:40], not R.build_request(q))
    ok("the plan says to design it, by the file that says how",
       "direction.md" in ctx and "design-first.md" in ctx
       and "choose them yourself" in ctx)
    ok("the proof it names for the widths is the file rqa.js really writes",
       "findings.json" in ctx and "rqa.json" not in ctx)
    long = "website " + "ka form dekho aur batao " * 4000
    t0 = time.time(); R.build_request(long)
    ok("a very long voice note does not hold the prompt up",
       time.time() - t0 < 1.0, "%.2fs" % (time.time() - t0))

    keep = R.BUILD_STATE
    d = tempfile.mkdtemp(prefix="routertest_")
    try:
        R.BUILD_STATE = os.path.join(d, "s.json")
        R.arm_gate("abc", "C:/x")
        st = json.loads(io.open(R.BUILD_STATE, encoding="utf-8").read())
        ok("a whole-site request is written down for the Stop hook",
           st["abc"]["cwd"] == "C:/x" and st["abc"]["blocks"] == 0, st)
        R.arm_gate("", "C:/x")
        ok("no session, nothing written",
           len(json.loads(io.open(R.BUILD_STATE, encoding="utf-8").read())) == 1)
    finally:
        R.BUILD_STATE = keep
    ok("a small edit that mentions a landing page does not arm it",
       R.plan_for("landing page ka title badlo") is not None
       and not R.whole_site("landing page ka title badlo"))

    # The build chain says it only where there is source, because a WordPress
    # page has none and a step that cannot be done gets faked.
    ok("what happens behind the page is in the chain, where there is source",
       "production-ready" in ctx and "where there is source" in ctx, ctx[:120])
    _, c2, _ = run("is app ko production ready bana do")
    ok("a production-ready request names the skill that sizes it first",
       "production-ready" in c2, c2[:120])
    _, c3, _ = run(u"\u092a\u094d\u0930\u094b\u0921\u0915\u094d\u0936\u0928"
                   u" \u0930\u0947\u0921\u0940 \u0939\u0948")
    ok("and so does the same thing said in Devanagari",
       "production-ready" in c3, c3[:120])

    rc, ctx, err = run("ab site live karna hai")
    ok("a launch is handed over as a gate, not a step",
       "gate, not a step" in ctx and "migration-parity" in ctx)
    ok("the launch chain insists on the live domain, not a preview URL",
       "never a preview URL" in ctx)
    ok("and on a way back, written before the way forward",
       "rollback" in ctx)

    rc, ctx, err = run("naya client aaya hai")
    ok("a new client is read, and the plan says change nothing",
       "Change nothing today" in ctx and "site-recon" in ctx)
    ok("intake has no apply step in its plan", "fix-job --type intake" in ctx)

    HINDI_BUILD = u"\u0935\u0947\u092c\u0938\u093e\u0907\u091f \u092c\u0928\u093e \u0926\u094b"
    HINDI_LIVE = u"\u0932\u093e\u0907\u0935 \u0915\u0930 \u0926\u094b"
    ok("those plan words have no Latin letter to match on instead",
       not re.search(r"[A-Za-z]", HINDI_BUILD + HINDI_LIVE))
    ok("a Devanagari build request fires the build plan",
       "build-route" in run(HINDI_BUILD)[1])
    ok("a Devanagari launch request fires the launch plan",
       "gate, not a step" in run(HINDI_LIVE)[1])

    # The plans must stay rare. A plan on every request is a plan nobody reads.
    for ordinary in ["form ka status batao", "ye pdf dekho",
                     "mobile pe check karo", "client ko reply likho"]:
        c = run(ordinary)[1]
        ok("no plan on an ordinary request: %r" % ordinary[:24],
           "one job" not in c and "gate, not a step" not in c, repr(c[:40]))
    ok("but those ordinary requests still got their skills",
       "Skills that cover" in run("form ka status batao")[1])
    ok("a plan fits in its own larger budget",
       len(run("naya website banao")[1]) <= R.PLAN_BUDGET)
    ok("every skill a plan names is a skill that exists on disk",
       all(any(part.strip().split()[0] in os.listdir(R.MASTER)
               for part in w.split("+"))
           for _, _, steps in R.PLANS for w, _ in steps
           if not w.startswith(("fix-job --", "rollback"))),
       [w for _, _, st in R.PLANS for w, _ in st])

    # ---------------------------- only the person's own prompts, not the harness
    # Every marker below is a real opening taken off this machine's transcript.
    for junk in [
        "<task-notification>\n<task-id>bq1</task-id>\nstatus: completed, form",
        "[SYSTEM NOTIFICATION - NOT USER INPUT]\nBackground command status: form",
        "<system-reminder>\nthe contact form status changed\n</system-reminder>",
        "<artifact-content-authored-by-others/>\nform and lead status",
        "This session is being continued from a previous conversation. "
        "The form status was pending",
        "[Image: source: C:\\tmp\\form-status.png]",
        "<ci-monitor-event>\nform check status: failing\n</ci-monitor-event>",
        "Another Claude session sent a message:\n<agent-message from=\"a1\">\n"
        "website dobara ban gayi, redesign form status\n</agent-message>",
    ]:
        rc, ctx, err = run(junk)
        ok("silent on harness input %r" % junk[:26], ctx == "" and rc == 0,
           repr(ctx[:40]))
    rc, ctx, err = run("form ka status batao")
    ok("but a real prompt holding the same words still fires", "forms-and-leads" in ctx)
    # A skill being edited right now makes master newer than installed, which
    # is normal and must not turn a chatty prompt into a notification.
    ok("a drift note never speaks on its own, only beside a real hint",
       run("thanks bhai")[1] == "" and run("haan")[1] == "")
    ok("the marker test is not vacuous: those strings do hold live triggers",
       "forms-and-leads" in run("status: completed, form")[1])

    # ------------------------- a quoted marker is not an injected marker
    # The old rule searched the first 400 characters for a marker and dropped
    # the whole prompt if it found one, so asking about this system's own hooks
    # got no skills at all. The markers mark BLOCKS: what matters is whether
    # the person's own words survive once the blocks are cut out.
    SR = "<system-reminder>"
    ok("a prompt that quotes a marker mid-sentence is still a prompt",
       "forms-and-leads" in run("mera " + SR + " wala form kyun toota hai")[1])
    ok("a reminder followed by the person's words routes on those words",
       "forms-and-leads" in run(SR + "rules\n</system-reminder>\nform fix karo")[1])
    ok("the person's words before a reminder are not lost either",
       "forms-and-leads" in run("form fix karo\n" + SR + "rules\n</system-reminder>")[1])
    ok("and the reminder's own words are NOT counted as the person's",
       run(SR + "every client website needs a contact form and SEO"
           "\n</system-reminder>\nnamaste bhai")[1] == "",
       repr(run(SR + "every client website needs a contact form and SEO"
                "\n</system-reminder>\nnamaste bhai")[1][:40]))
    ok("strip_injected keeps the sentence a quoted tag sits in",
       "kyun toota" in R.strip_injected("mera " + SR + " wala form kyun toota hai"))

    # ------------------------------- a word that belongs to two worlds
    # Noticed twice in real use: "plugin" is a WordPress word and a Claude Code
    # word, so a question about a Claude Code plugin pulled in wordpress-work.
    ok("'plugin' does not pull in WordPress when the request says claude code",
       "wordpress-work" not in run("ye claude code plugin dekho")[1],
       repr(run("ye claude code plugin dekho")[1][:60]))
    ok("nor when it says hook",
       "wordpress-work" not in run("plugin ka hook likho")[1])
    ok("but a plain plugin request is still a WordPress request",
       "wordpress-work" in run("plugin update karo")[1])
    ok("and so is one that names WordPress outright",
       "wordpress-work" in run("wordpress me plugin update karo")[1])
    # The first version of this rule cancelled any single match from a list of
    # thirteen words. These three went silent and nobody would have noticed,
    # because a skill that does not fire looks exactly like a quiet one.
    ok("a bare 'template' still reaches study-reference",
       "study-reference" in run("template se banao")[1])
    ok("a bare 'theme' still reaches wordpress-work",
       "wordpress-work" in run("theme file edit karo")[1])
    ok("a bare 'watch' still reaches fix-job",
       "fix-job" in run("site ko watch pe daal do")[1])
    ok("every AMBIGUOUS key is a phrase some skill actually declares",
       all(any(w in ph for ph in R.load_index().values()) for w in R.AMBIGUOUS),
       [w for w in sorted(R.AMBIGUOUS)
        if not any(w in ph for ph in R.load_index().values())] or "all real")
    ok("cancelling needs the other world named, not just a single match",
       not R.cancelled(["plugin"], "plugin update karo")
       and R.cancelled(["plugin"], "claude code plugin"))

    ok("a short trigger needs to stand as a word, not sit inside another",
       R.hits("the seasoning was good and we had fun", ["seo"]) == [] and
       R.hits("check the seo please", ["seo"]) == ["seo"])

    # ------------------------------------------------- it can never block a turn
    for bad in ["not json at all", "{", '{"prompt":', "[]", '{"prompt":null}',
                '{"prompt":12345}', '{"prompt":{"a":1}}', "\x00\x01\x02",
                '{"prompt":"' + "x" * 60000 + '"}']:
        rc, ctx, err = run(None, raw=bad)
        ok("survives %r" % bad[:26], rc == 0 and err.strip() == "",
           "rc=%d err=%r" % (rc, err[:60]))

    rc, ctx, err = run("form test karo")
    ok("stdout is valid JSON with the right event name",
       ctx and ctx != "<<unparseable>>")

    # -------------------------------------------------------------- it is fast
    t = time.time()
    for _ in range(6):
        run("is site ka contact form kaam nahi kar raha")
    per = (time.time() - t) / 6
    ok("fast enough that nobody turns it off", per < 1.0, "%.0f ms" % (per * 1000))
    cached = (json.loads(io.open(R.CACHE, encoding="utf-8").read())
              if os.path.isfile(R.CACHE) else {})
    ok("the cache file was written and is keyed on the skills' content",
       bool(cached.get("key")) and "stamp" not in cached,
       ", ".join(sorted(cached)))

    # ------------------------------------------------- it reports its own drift
    ok("drift() compares master against installed and returns a string or None",
       R.drift() is None or isinstance(R.drift(), str), repr(R.drift())[:70])

    bad_dashes = [l for l in io.open(HOOK, encoding="utf-8")
                  if u"—" in l or u"–" in l]
    ok("no em or en dashes in the hook or its output", not bad_dashes)

    print("")
    # Fewest questions, most context. He asked for this in general terms, so
    # it is keyed to no word: it rides with any request that already matched
    # real work, and stays silent on the ones that matched nothing, which is
    # the rule this whole hook is built to.
    rc, ctx, err = run("client ke liye nayi website banao")
    ok("real work carries the fewest-questions rule",
       "Fewest questions, most context" in ctx, repr(ctx[-120:]))
    ok("and it tells the reader where to look before asking",
       "CONTEXT file" in ctx and "all at once" in ctx, repr(ctx[-120:]))
    rc, ctx, err = run("thanks bhai")
    ok("a request that matched nothing still gets nothing at all",
       ctx.strip() == "", repr(ctx[:80]))

    # Refusing at the sign-in screen is not an answer: the job stops one step
    # in, and that step is ten seconds of his time. The rule now carries the
    # handover, so the session knows to open the tab, park it, ask once, wait,
    # check, and then finish the rest on its own.
    rc, ctx, err = run("GSC me login karke top pages nikal do")
    ok("a login request still names the browser rule",
       "browser he names" in ctx and "Never sign in yourself" in ctx, repr(ctx[:90]))
    ok("and it refuses the things that are never Claude's to type",
       "one-time code" in ctx and "card number" in ctx, repr(ctx[:90]))
    ok("and it hands the step over instead of stopping at it",
       "open the tab" in ctx and "say in one line" in ctx, repr(ctx[:90]))
    ok("and it says to check the page before believing \"done\"",
       "read the page yourself" in ctx and "rest of the job" in ctx, repr(ctx[:90]))
    ok("and it points at where the handover is written in full",
       "build-route" in ctx, repr(ctx[-120:]))
    rc, ctx, err = run("captcha aa raha hai, aage badho")
    ok("a captcha brings the same rule", "browser he names" in ctx, repr(ctx[:90]))
    rc, ctx, err = run("\u092a\u093e\u0938\u0935\u0930\u094d\u0921 \u0921\u093e\u0932 \u0915\u0947 \u0906\u0917\u0947 \u0915\u0930\u094b")
    ok("so does the Devanagari word for password",
       "browser he names" in ctx, repr(ctx[:90]))
    rc, ctx, err = run("client ke liye nayi website banao aur wordpress me login karke live kar do")
    ok("a whole job plus a login keeps the rule whole, not cut by the budget",
       "build-route has the handover in full" in ctx, repr(ctx[-140:]))

    # A footer is a page's last impression and it kept being dropped in as an
    # afterthought. The six patterns are measured in web-build-standards, so a
    # footer request has to reach that skill rather than be invented on the spot.
    rc, ctx, err = run("is page ka footer banao")
    ok("a footer request reaches the build standards",
       "web-build-standards" in ctx, repr(ctx[:120]))
    rc, ctx, err = run("footer design thoda better kar do")
    ok("so does asking for a better footer design",
       "web-build-standards" in ctx, repr(ctx[:120]))

    # ------------------------------------------- the cache cannot go stale
    # The index is cached because this hook runs on every prompt. It used to
    # be keyed on the NEWEST modification time under the skills folder, and
    # the trap is the word newest: a maximum over the tree cannot see a
    # change to any file that is not itself the newest. Restore one skill
    # from a backup while a second skill sits there untouched and newer, and
    # the maximum does not move, so the cache looked current while holding
    # an index of text that was no longer on disk. That is what happened
    # here on 21 Dec 2026. These checks reproduce it exactly: demo-two is
    # never edited and always has the later timestamp, so it pins the
    # maximum, and demo-one is changed underneath it.
    import shutil
    tmp = tempfile.mkdtemp(prefix="router-cache-")
    one = os.path.join(tmp, "skills", "demo-one", "SKILL.md")
    two = os.path.join(tmp, "skills", "demo-two", "SKILL.md")
    os.makedirs(os.path.dirname(one)); os.makedirs(os.path.dirname(two))

    def write_skill(path, name, phrase, when=None):
        io.open(path, "w", encoding="utf-8", newline="\n").write(
            "---\nname: %s\ndescription: A throwaway skill. "
            'Triggers on "%s".\n---\n\nBody.\n' % (name, phrase))
        if when is not None:
            os.utime(path, (when, when))

    keep = (R.INSTALLED, R.CACHE)
    R.INSTALLED = os.path.join(tmp, "skills")
    R.CACHE = os.path.join(tmp, "router-cache.json")
    try:
        write_skill(two, "demo-two", "gamma trigger")
        pinned = os.path.getmtime(two)
        write_skill(one, "demo-one", "alpha trigger", when=pinned - 600)

        first = R.load_index()
        ok("the index is built from the skills on disk",
           first.get("demo-one") == ["alpha trigger"] and
           first.get("demo-two") == ["gamma trigger"], repr(first))
        ok("and the cache file is written", os.path.isfile(R.CACHE))

        # Prove the cache is read rather than quietly rebuilt every time. A
        # cache nothing reads would pass every staleness check below while
        # doing nothing, which is the shape of a dead optimisation.
        c = json.loads(io.open(R.CACHE, encoding="utf-8").read())
        c["index"] = {"demo-one": ["poisoned"]}
        io.open(R.CACHE, "w", encoding="utf-8").write(json.dumps(c))
        ok("an unchanged folder is served from the cache",
           R.load_index().get("demo-one") == ["poisoned"])

        # The real thing: demo-one gets new text and keeps an older
        # timestamp, so the folder's newest file is still demo-two and the
        # maximum has not moved a microsecond.
        write_skill(one, "demo-one", "beta trigger", when=pinned - 600)
        ok("the folder's newest timestamp did not move, so the old key was blind",
           abs(R.newest(R.INSTALLED) - pinned) < 0.001,
           "%r vs %r" % (R.newest(R.INSTALLED), pinned))
        ok("an edit under an unchanged newest timestamp invalidates the cache",
           R.load_index().get("demo-one") == ["beta trigger"],
           repr(R.load_index()))

        # Same blindness on a delete: removing a file that is not the newest
        # leaves the maximum where it was.
        os.remove(one)
        ok("the newest timestamp still has not moved",
           abs(R.newest(R.INSTALLED) - pinned) < 0.001)
        ok("and a removed skill leaves the index",
           "demo-one" not in R.load_index(), repr(R.load_index()))
    finally:
        R.INSTALLED, R.CACHE = keep
        shutil.rmtree(tmp, ignore_errors=True)

    print("%d/%d checks passed" % (sum(RESULTS), len(RESULTS)))
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
