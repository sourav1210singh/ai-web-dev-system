# -*- coding: utf-8 -*-
"""Hand the work to readers who were never told what it was supposed to do.

Why this exists. The claim gate catches a sentence that claims an outcome with
no check behind it. It cannot catch work that was done wrong and then described
accurately. Nothing here could, because every check in this system is run by
the same model that did the work, and that model decides whether to run it.

Measured, in the session that produced this file. Four mistakes were made. The
model's own judgement caught none of them:

  * it reasoned about an encoding bug three times instead of measuring, and was
    wrong all three times;
  * it wrote a test whose payload the harness can never send, so the test could
    not fail no matter what the code did;
  * it put a real client's name into a test fixture;
  * it added a tool and left it unclassified.

leakcheck.py caught the third. gatetest.py caught the fourth. Both are checks
the model did not write and cannot argue with. That is the whole design rule
here: a reader that can be talked to can be talked around, so these readers are
not told the intent, the plan, or what the author believes the code does.

What it does
    Works out what changed from the FILESYSTEM, never from the transcript.
    Writes one self-contained brief per angle, holding only the artifact and a
    fixed question. Prints the prompts to run.

    python review.py --since-hours 4
    python review.py --paths a.py b.js
    python review.py --since-hours 4 --out DIR

Why the filesystem. A list of changed files taken from Write and Edit tool
calls misses every file written through a shell heredoc, and this file was
written that way. A source of truth that quietly returns nothing is worse than
no source at all.

It takes no argument describing the work. That is deliberate and enforced: the
one thing that makes an independent read independent is that the author does
not get to frame it.
"""
import argparse, hashlib, io, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {"node_modules", "__pycache__", ".git", "vendor", ".venv",
             "dist", "build", ".next", "browsers", "playwright-browsers",
             # Its own output. Found by one of the readers this file exists to
             # run: a second pass over the same root picked up the briefs from
             # the first and folded them into the new one, so the readers would
             # have spent their budget reading each other.
             "review-briefs"}
SKIP_EXT = {".pyc", ".map", ".lock", ".png", ".jpg", ".jpeg", ".gif", ".webp",
            ".ico", ".pdf", ".zip", ".mp4", ".woff", ".woff2", ".ttf", ".exe",
            ".log"}
# Machine-written state, not work. The first run of this file handed a reader
# 103 KB of repeated tracebacks out of a hook log, which is tokens spent on
# nothing and noise around the files that mattered.
SKIP_NAMES = {"gate-state.json", "gate.json", "runs.log", "audit.json",
              "inventory.json", "session_routes.json", "local_history.json"}
# Skipping every dotted directory skipped this entire system, which lives in
# .ai-system, and the walk then carried on into the sibling client folders and
# offered five readers forty files of somebody's site. A review that quietly
# looks at the wrong tree is worse than one that looks at nothing.
DOTTED_KEPT = {".ai-system", ".context-system", ".claude", ".github"}
MAX_INLINE = 60000
MAX_FILES = 40

# One angle per reader, and each one is a failure this system has already had.
# They are separate readers on purpose: a single reader given five questions
# answers the first and skims the rest, and five readers who can see each
# other's answers converge instead of disagreeing.
ANGLES = [
    ("vacuous",
     "Find every check in this code that would still pass if the thing it "
     "checks were broken. For each one, name the exact change to the code "
     "under test that the check would not notice. If a test builds its own "
     "input, say whether that input can actually occur in production."),
    ("contract",
     "For each function, class and comment: does the code do what its own "
     "name, docstring and comments say it does? List every place the words "
     "and the behaviour disagree, quoting both."),
    ("failure",
     "Give concrete inputs or states that make this code produce a wrong "
     "result, crash, or hang. Real values, not categories. Say what the output "
     "would be and what it should have been."),
    ("silent",
     "Find every place this code can fail without saying so: a swallowed "
     "exception, a bare except, an early return, an exit code of zero on a "
     "failed path, a default that hides a missing value, a log that records "
     "errors but never successes. For each, say what a person would see and "
     "what they would wrongly conclude."),
    ("scope",
     "Does anything here name a real client, a credential, a token, a personal "
     "path or an email address? Does anything change behaviour outside what "
     "these files are plainly for? Does anything duplicate or contradict "
     "another file shown here? Quote each one."),
]

PREAMBLE = """You are reviewing code you have not seen before.

You have not been told what it is for, what it was meant to fix, who wrote it,
or whether it works. That is deliberate. Do not ask. Do not assume the code is
correct, and do not assume it is wrong.

Read every line of every file below before answering.

Your question, and nothing else:

%s

Rules for your answer:
  - Quote the file and line for every point. A point with no line number is
    not a finding.
  - Say "nothing found" if you find nothing. Do not pad.
  - Do not suggest rewrites or improvements. Report defects only.
  - If you cannot tell, say which file or fact you would need.
"""


def changed(root, since, explicit, dropped=None):
    """What actually changed on disk. Not what anyone says changed."""
    dropped = dropped if dropped is not None else [0]
    if explicit:
        out, missing = [], []
        for p in explicit:
            p = os.path.abspath(p)
            if os.path.isfile(p):
                out.append(p)
            else:
                missing.append(p)
        if missing:
            sys.stderr.write("these paths do not exist and were NOT reviewed:\n")
            for m in missing:
                sys.stderr.write("  " + m + "\n")
        return out
    hits = []
    for dp, dns, names in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS
                  and not (d.startswith(".") and d not in DOTTED_KEPT)]
        for n in names:
            if os.path.splitext(n)[1].lower() in SKIP_EXT:
                continue
            if n in SKIP_NAMES or n.startswith("."):
                dropped[0] += 1
                continue
            p = os.path.join(dp, n)
            try:
                if os.path.getmtime(p) >= since:
                    hits.append(p)
            except OSError:
                pass
    hits.sort(key=lambda p: -os.path.getmtime(p))
    return hits


def read_text(p):
    try:
        return io.open(p, encoding="utf-8", errors="replace").read()
    except OSError as e:
        return "<<could not read: %s>>" % e


def sha(p):
    try:
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest()[:12]
    except OSError:
        return "?"


def artifact(files, root):
    """The files themselves, with nothing said about them."""
    parts = ["FILES UNDER REVIEW (%d)\n" % len(files)]
    for p in files:
        rel = os.path.relpath(p, root)
        try:
            size = os.path.getsize(p)
        except OSError:
            size = -1
        parts.append("  %s   %d bytes   sha256:%s" % (rel, size, sha(p)))
    parts.append("")
    for p in files:
        rel = os.path.relpath(p, root)
        t = read_text(p)
        parts.append("=" * 70)
        parts.append("FILE: %s" % rel)
        parts.append("=" * 70)
        if len(t) > MAX_INLINE:
            head = t[:MAX_INLINE // 2]
            tail = t[-MAX_INLINE // 2:]
            cut = len(t) - MAX_INLINE
            tail_starts = t[:len(t) - len(tail)].count("\n") + 1
            parts.append(head)
            parts.append("\n<<%d characters omitted from the middle of this "
                         "file. The text after this note starts at line %d of "
                         "the real file, so count line numbers from there, not "
                         "from the top of this block. Say so if your answer "
                         "needs the omitted part.>>\n" % (cut, tail_starts))
                         
            parts.append(tail)
        else:
            parts.append(t)
        parts.append("")
    return "\n".join(parts)


def write_briefs(files, root, out):
    if not os.path.isdir(out):
        os.makedirs(out)
    body = artifact(files, root)
    made = []
    for name, question in ANGLES:
        p = os.path.join(out, "review-%s.md" % name)
        io.open(p, "w", encoding="utf-8", newline="\n").write(
            (PREAMBLE % question) + "\n\n" + body)
        made.append((name, p))
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True, description=__doc__.split("\n")[0])
    ap.add_argument("--since-hours", type=float, default=None)
    ap.add_argument("--paths", nargs="*", default=None)
    ap.add_argument("--root", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true")
    # Anything that smells like the author explaining the work is refused.
    for banned in ("--context", "--intent", "--purpose", "--task", "--note",
                   "--describe", "--summary", "--goal"):
        ap.add_argument(banned, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)

    for banned in ("context", "intent", "purpose", "task", "note",
                   "describe", "summary", "goal"):
        if getattr(a, banned, None):
            sys.stderr.write(
                "review.py takes no description of the work.\n"
                "The author framing the review is the thing this is built to\n"
                "prevent: a reader told what the code is meant to do reports\n"
                "back that it does it. Pass files, not explanations.\n")
            return 2

    root = os.path.abspath(a.root or os.getcwd())
    dropped = [0]
    if a.paths:
        files = changed(root, 0, a.paths, dropped)
        empty_msg = "none of those paths is a file, so there is nothing to review"
    elif a.since_hours:
        files = changed(root, time.time() - a.since_hours * 3600, None, dropped)
        empty_msg = "nothing changed in that window, so there is nothing to review"
    else:
        sys.stderr.write("give --since-hours N or --paths FILE [FILE ...]\n")
        return 2

    if not files:
        # Never on stdout alone. An empty review and a working one both printed
        # a short line and exited 0, which is the shape of a check that passed
        # because it was handed nothing to look at.
        sys.stderr.write(empty_msg + "\n")
        if dropped[0]:
            sys.stderr.write("%d file(s) were skipped as logs, state or "
                             "dotfiles.\n" % dropped[0])
        return 0
    trimmed = len(files) > MAX_FILES
    if trimmed:
        sys.stderr.write("%d files changed. Only the newest %d are in the "
                         "briefs; the rest were NOT reviewed.\n"
                         % (len(files), MAX_FILES))
    files = files[:MAX_FILES]
    tops = sorted({os.path.relpath(f, root).split(os.sep)[0] for f in files})
    if len(tops) > 3:
        sys.stderr.write("these files come from %d different top-level "
                         "folders: %s\n" % (len(tops), ", ".join(tops)))

    out = a.out or os.path.join(root, "review-briefs")
    # Also drop anything already inside the chosen output folder, in case it
    # was pointed somewhere the name-based skip above would not catch.
    outabs = os.path.abspath(out) + os.sep
    files = [f for f in files if not os.path.abspath(f).startswith(outabs)]
    if not files:
        if not a.quiet:
            print("nothing changed in that window, so there is nothing to review")
        return 0
    made = write_briefs(files, root, out)
    if a.quiet:
        return 0

    print("%d file(s) under review%s:" % (
        len(files), ", newest %d of more" % MAX_FILES if trimmed else ""))
    for p in files:
        print("  " + os.path.relpath(p, root))
    print("")
    print("%d brief(s) written. Run every one as its own agent, in parallel,"
          % len(made))
    print("each with no other context than its file:")
    print("")
    for name, p in made:
        print('  Agent(subagent_type="general-purpose",')
        print('        description="Review: %s",' % name)
        print('        prompt="Read %s and answer only the question in it.")'
              % os.path.normpath(p))
    print("")
    print("Do not tell them what the code is for, and do not pass them your")
    print("own reading of it. Read their findings before writing a reply, and")
    print("report the ones that disagree with you as well as the ones that do not.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
