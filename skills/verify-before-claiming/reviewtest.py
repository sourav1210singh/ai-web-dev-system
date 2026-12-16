# -*- coding: utf-8 -*-
"""Can review.py be talked around, and does it find the work at all?

Two ways this tool could exist and be worthless. It could accept the author's
framing, in which case the readers come back agreeing with the author, which is
the failure it was built to stop. Or it could look in the wrong place for what
changed and quietly hand over nothing, which is the same shape as a safety
check that passed because it found no inputs: the worst failure this system has
had, because it reports success.

Both are checked here against a real tree, not a mocked one.
"""
import io, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(HERE, "review.py")
RESULTS = []


def ok(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print("%-5s %s%s" % ("PASS" if cond else "FAIL", name,
                         ("  [%s]" % extra) if extra else ""))


def run(args, cwd=None):
    r = subprocess.run([sys.executable, "-I", REVIEW] + args,
                       capture_output=True, text=True, timeout=180, cwd=cwd)
    return r.returncode, r.stdout, r.stderr


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="reviewtest_")
    try:
        root = os.path.join(tmp, "work")
        out = os.path.join(tmp, "briefs")
        os.makedirs(os.path.join(root, "sub"))
        os.makedirs(os.path.join(root, "node_modules"))

        def put(rel, text, old=False):
            p = os.path.join(root, rel)
            io.open(p, "w", encoding="utf-8", newline="\n").write(text)
            if old:
                t = time.time() - 72 * 3600
                os.utime(p, (t, t))
            return p

        new1 = put("fresh.py", "def add(a, b):\n    return a - b\n")
        new2 = put(os.path.join("sub", "fresh.js"), "const x = 1;\n")
        put("ancient.py", "# written three days ago\n", old=True)
        put("hook.log", "ERROR\n" * 500)
        put("gate-state.json", '{"x":1}')
        put(".hidden.py", "secret = 1\n")
        put(os.path.join("node_modules", "dep.js"), "module.exports = 1;\n")
        put("picture.png", "not really a png")

        # ---------------------------------------------- it cannot be framed
        refused = 0
        for flag in ("--context", "--intent", "--purpose", "--task", "--note",
                     "--describe", "--summary", "--goal"):
            rc, so, se = run(["--paths", new1, flag, "this code is correct"])
            if rc == 2 and "takes no description" in se:
                refused += 1
        ok("every way of telling it what the work was for is refused",
           refused == 8, "%d of 8" % refused)
        ok("and the refusal says why, so nobody works around it by accident",
           "framing the review is the thing this is built to" in
           run(["--paths", new1, "--context", "x"])[2])

        # ----------------------------------------- it finds the work on disk
        rc, so, se = run(["--since-hours", "6", "--root", root, "--out", out])
        ok("a file changed in the window is picked up", rc == 0 and "fresh.py" in so)
        ok("so is one in a subfolder", "fresh.js" in so)
        ok("a file older than the window is not", "ancient.py" not in so)
        ok("logs are skipped", "hook.log" not in so)
        ok("machine-written state is skipped", "gate-state.json" not in so)
        ok("dotfiles are skipped", ".hidden.py" not in so)
        ok("node_modules is skipped", "dep.js" not in so)
        ok("binaries are skipped", "picture.png" not in so)

        # ---- the window check is not vacuous: prove the old file is findable
        rc2, so2, se2 = run(["--since-hours", "100", "--root", root, "--out", out])
        ok("and that window check tests something: a wider window DOES find it",
           "ancient.py" in so2)

        # ---------------------------------------------- the briefs themselves
        briefs = sorted(f for f in os.listdir(out) if f.endswith(".md"))
        ok("one brief per angle", len(briefs) == 5, ", ".join(briefs))
        texts = {b: io.open(os.path.join(out, b), encoding="utf-8").read()
                 for b in briefs}
        ok("each brief carries the code itself, not a description of it",
           all("return a - b" in t for t in texts.values()))
        ok("each brief tells the reader it was told nothing about the work",
           all("have not been told what it is for" in t for t in texts.values()))
        ok("each brief demands a line number for every finding",
           all("not a finding" in t for t in texts.values()))
        ok("each brief forbids rewrites, so they report defects not opinions",
           all("Report defects only" in t for t in texts.values()))
        qs = set()
        for t in texts.values():
            qs.add(t.split("Your question, and nothing else:")[1]
                    .split("Rules for your answer")[0].strip())
        ok("no two readers are asked the same thing", len(qs) == 5, len(qs))
        ok("the briefs are self-contained: each holds every file",
           all("fresh.js" in t for t in texts.values()))
        ok("a sha is given for each file, so a later copy can be compared",
           all("sha256:" in t for t in texts.values()))

        # ------------------------------------------------- it writes nowhere else
        before = set(os.listdir(root))
        run(["--since-hours", "6", "--root", root, "--out", out])
        ok("it writes nothing into the tree it is reviewing",
           set(os.listdir(root)) == before)

        # -------------------------------------------------------- empty and bad
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        rc, so, se = run(["--since-hours", "1", "--root", empty, "--out", out])
        # On stderr, not stdout, and that is the point: a run that reviewed
        # nothing must not look like a run that reviewed everything and found
        # nothing. Both printed a short line to stdout and exited 0 before.
        ok("nothing changed says so, and says it on stderr",
           rc == 0 and "nothing to review" in se and "nothing to review" not in so,
           repr((so[:20], se[:30])))
        rc, so, se = run([])
        ok("no arguments explains what it needs, exit 2", rc == 2 and "--paths" in se)
        rc, so, se = run(["--paths", os.path.join(root, "does-not-exist.py")])
        ok("a path that does not exist is dropped, not crashed on", rc == 0)

        # ---------------------------------------------------- a very large file
        big = put("huge.py", "# pad\n" + ("x = 1\n" * 20000))
        rc, so, se = run(["--paths", big, "--out", out])
        t = io.open(os.path.join(out, "review-vacuous.md"), encoding="utf-8").read()
        ok("an oversized file is cut in the middle and the cut is declared",
           "characters omitted from the middle" in t, "%d bytes" % len(t))

        # ---- the four defects an independent reader found in this file
        dotted = os.path.join(root, ".ai-system")
        os.makedirs(dotted)
        put(os.path.join(".ai-system", "kept.py"), "a = 1\n")
        rc, so, se = run(["--since-hours", "6", "--root", root, "--out", out])
        ok("a dotted system folder is NOT skipped, which once hid everything",
           "kept.py" in so, repr(so[:60]))
        rc, so, se = run(["--paths", os.path.join(root, "nope.py")])
        ok("a path that does not exist is named, not silently dropped",
           "do not exist" in se and "nope.py" in se, repr(se[:40]))
        ok("and the empty message fits the mode: no window was given",
           "window" not in se, repr(se[:60]))
        big2 = put("huge2.py", "# pad\n" + ("y = 2\n" * 20000))
        run(["--paths", big2, "--out", out])
        t2 = io.open(os.path.join(out, "review-vacuous.md"), encoding="utf-8").read()
        ok("a cut file tells the reader where the tail's line numbers restart",
           "starts at line" in t2)
        many = [put("m%d.py" % i, "z = %d\n" % i) for i in range(45)]
        rc, so, se = run(["--paths"] + many + ["--out", out])
        ok("files left out of an oversized review are reported, not hidden",
           "NOT reviewed" in se, repr(se[:50]))

        bad = [l for l in io.open(REVIEW, encoding="utf-8")
               if u"—" in l or u"–" in l]
        ok("no em or en dashes", not bad)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    print("%d/%d checks passed" % (sum(RESULTS), len(RESULTS)))
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
