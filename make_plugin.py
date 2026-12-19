# -*- coding: utf-8 -*-
"""Build the Claude Code plugin from this repository, and refuse to ship a
broken one.

    python make_plugin.py                 build ../ai-web-dev-system.plugin
    python make_plugin.py --out X.plugin  write it somewhere else
    python make_plugin.py --stage DIR     keep the staged tree for inspection
    python make_plugin.py --check         validate only, write nothing

Why this file exists. The first plugin was assembled by hand, and three
separate faults shipped inside it: the router read the wrong skills folder,
the claim gate died on an import before it could speak, and both failures
exited 0, so the plugin looked installed and did nothing. A hand-built
archive is rebuilt by hand every time, and the next hand misses something
else. Everything that goes in, everything that stays out, and every check
that has to pass is written down here instead.

What goes in is the whole system: the skills and the browser engine they
drive, the five hooks, the context system that gives a project its memory,
the agent, the templates, and the test suites that prove any of it. What
stays out is state: logs, caches, what the gate recorded about the last
reply, a transcript fixture, anything that belongs to the machine it was
built on. The gate's own on/off switch does ship, set to on, because a
plugin should arrive working.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "plugin")
DEFAULT_OUT = os.path.join(os.path.dirname(HERE), "ai-web-dev-system.plugin")

# Whole folders that go in as they are, minus the exclusions below.
TREES = ["skills", "agents", "templates", "context-system"]

# Files at the top of the repo that go in.
FILES = ["README.md", "install.py", "installtest.py", "runtests.py",
         "runteststest.py", "leakcheck.py", "leakchecktest.py",
         "make_plugin.py"]

# The hooks folder is assembled rather than copied, because hooks.json and
# run.sh live in plugin/ and the hook scripts live in hooks/.
HOOK_FILES = ["hook_skill_router.py", "hook_claim_gate.py",
              "gatetest.py", "routertest.py"]

# State, caches and machine-local leftovers. A plugin carrying another
# machine's hook.log is carrying that machine's project names.
EXCLUDE_NAMES = {
    "__pycache__", ".git", ".gitignore", ".gitattributes", ".claude-context",
    "node_modules", "hook.log", "runs.log", "gate-state.json", "audit.json",
    ".router-cache.json", ".state.json", "_test_transcripts", "inventory.json",
    ".DS_Store", "Thumbs.db",
}
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".log", ".tmp", ".bak", ".orig")

# A directory under skills/ that is not a skill. The browser engine is a
# library the tools drive; install.py only installs directories holding a
# SKILL.md, which is why this list exists in both places.
NOT_A_SKILL = {"_browser"}

# The one file allowed to say the name of the driver this system no longer
# uses, because it is the file that explains why it exists.
# make_plugin.py is on the list because it is the file that enforces the rule,
# and a check that trips over its own name is a check that gets switched off.
PLAYWRIGHT_ALLOWED = {"skills/_browser/chrome.js", "skills/_browser/chrometest.js",
                      "make_plugin.py"}

RESULTS = []


def ok(what, cond, detail=""):
    RESULTS.append(bool(cond))
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what,
                         "" if cond or not detail else "  -> " + str(detail)[:300]))
    return bool(cond)


def skip(path):
    name = os.path.basename(path)
    return name in EXCLUDE_NAMES or name.endswith(EXCLUDE_SUFFIX)


def copy_tree(src, dst):
    """Copy, dropping anything in the exclusion list at any depth."""
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if not skip(os.path.join(root, d))]
        rel = os.path.relpath(root, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for f in files:
            if skip(os.path.join(root, f)):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(target, f))


def stage(into):
    """Assemble the plugin tree. Returns the staging directory."""
    os.makedirs(into, exist_ok=True)

    meta = os.path.join(into, ".claude-plugin")
    os.makedirs(meta, exist_ok=True)
    shutil.copy2(os.path.join(SRC, "plugin.json"),
                 os.path.join(meta, "plugin.json"))

    for tree in TREES:
        s = os.path.join(HERE, tree)
        if os.path.isdir(s):
            copy_tree(s, os.path.join(into, tree))

    hooks = os.path.join(into, "hooks")
    os.makedirs(hooks, exist_ok=True)
    for f in HOOK_FILES:
        shutil.copy2(os.path.join(HERE, "hooks", f), os.path.join(hooks, f))
    shutil.copy2(os.path.join(SRC, "hooks.json"), os.path.join(hooks, "hooks.json"))
    # Written with unix line endings whatever this machine prefers: `sh` on a
    # mac reads a CRLF shebang line as a filename with a carriage return in it.
    io.open(os.path.join(hooks, "run.sh"), "w", encoding="utf-8",
            newline="\n").write(io.open(os.path.join(SRC, "run.sh"),
                                        encoding="utf-8").read())

    for f in FILES:
        p = os.path.join(HERE, f)
        if os.path.isfile(p):
            shutil.copy2(p, os.path.join(into, f))
    shutil.copy2(os.path.join(SRC, "INSTALL.md"), os.path.join(into, "INSTALL.md"))

    # The gate reads this for its on/off switch and writes gate-state.json
    # beside it. Shipped on, with no state: a plugin should arrive working.
    io.open(os.path.join(into, "gate.json"), "w", encoding="utf-8",
            newline="\n").write('{"enabled": true}\n')
    return into


def every_file(root):
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            full = os.path.join(dirpath, f)
            yield full, os.path.relpath(full, root).replace("\\", "/")


def validate(root):
    """Everything that has to be true before this is given to anyone."""
    rels = {rel: full for full, rel in every_file(root)}

    for must in ("INSTALL.md", "README.md", ".claude-plugin/plugin.json",
                 "hooks/hooks.json", "hooks/run.sh",
                 "hooks/hook_skill_router.py", "hooks/hook_claim_gate.py",
                 "context-system/hook_stop.py", "context-system/ctxlib.py",
                 "skills/_browser/chrome.js"):
        ok("ships %s" % must, must in rels)

    bad_json = []
    for rel, full in rels.items():
        if rel.endswith(".json"):
            try:
                json.loads(io.open(full, encoding="utf-8").read())
            except Exception as e:
                bad_json.append("%s: %s" % (rel, e))
    ok("every json file parses", not bad_json, "; ".join(bad_json))

    bad_py = []
    for rel, full in rels.items():
        if rel.endswith(".py"):
            # Compiled in memory, not to a file: py_compile writing to
            # os.devnull is "nul" on Windows and raises about a non-regular
            # file for every python file in the tree.
            try:
                compile(io.open(full, encoding="utf-8").read(), full, "exec")
            except SyntaxError as e:
                bad_py.append("%s: line %s %s" % (rel, e.lineno, e.msg))
            except Exception as e:
                bad_py.append("%s: %s" % (rel, str(e)[:120]))
    ok("every python file compiles", not bad_py, "; ".join(bad_py[:3]))

    node = shutil.which("node")
    if node:
        bad_js = []
        for rel, full in rels.items():
            if rel.endswith(".js") and "/vendor/" not in rel:
                r = subprocess.run([node, "--check", full],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    bad_js.append("%s: %s" % (rel, (r.stderr or "")[:100]))
        ok("every javascript file parses", not bad_js, "; ".join(bad_js[:3]))
    else:
        ok("node is here to check the javascript with", False,
           "node not found, so the js was NOT checked")

    # The failure that shipped last time: a hook whose command points at a
    # file the archive does not contain fails silently and reads as installed.
    hooks = json.loads(io.open(rels["hooks/hooks.json"], encoding="utf-8").read())
    missing, wired = [], 0
    for event, entries in (hooks.get("hooks") or {}).items():
        for entry in entries:
            for h in entry.get("hooks") or []:
                wired += 1
                m = re.search(r'run\.sh"?\s+(\S+)', h.get("command") or "")
                if not m:
                    missing.append("%s: no script in %r" % (event, h.get("command")))
                    continue
                target = os.path.normpath(os.path.join(root, "hooks", m.group(1)))
                if not os.path.isfile(target):
                    missing.append("%s -> %s" % (event, m.group(1)))
    ok("every hook command points at a file that is in the archive",
       not missing, "; ".join(missing))
    ok("all five hooks are wired", wired == 5, "%d wired" % wired)

    skills_dir = os.path.join(root, "skills")
    names = sorted(d for d in os.listdir(skills_dir)
                   if os.path.isdir(os.path.join(skills_dir, d)))
    no_md = [n for n in names if n not in NOT_A_SKILL
             and not os.path.isfile(os.path.join(skills_dir, n, "SKILL.md"))]
    ok("every skill folder has its SKILL.md", not no_md, ", ".join(no_md))
    ok("the skills are all here", len(names) - len(NOT_A_SKILL) >= 25,
       "%d skill folders" % (len(names) - len(NOT_A_SKILL)))

    # Every tool that opens a page has to reach the engine, and the engine has
    # to be reachable from where it sits. A relative require that resolves in
    # the repo and not in the archive is the same class of fault as the hook
    # path above.
    drivers = [rel for rel, full in rels.items()
               if rel.endswith(".js") and "_browser/chrome.js" in
               io.open(full, encoding="utf-8", errors="ignore").read()]
    unreachable = []
    for rel in drivers:
        base = os.path.dirname(os.path.join(root, rel))
        if not os.path.isfile(os.path.normpath(
                os.path.join(base, "..", "_browser", "chrome.js"))):
            unreachable.append(rel)
    ok("every tool that drives a browser can reach the engine from where it sits",
       not unreachable and len(drivers) >= 7,
       "%d tools, unreachable: %s" % (len(drivers), unreachable))

    leaked = [rel for rel in rels
              if os.path.basename(rel) in EXCLUDE_NAMES
              or rel.endswith(EXCLUDE_SUFFIX)
              or "/__pycache__/" in rel]
    ok("no state, cache or log file leaked in", not leaked, ", ".join(leaked[:6]))

    stray = []
    for rel, full in rels.items():
        if rel in PLAYWRIGHT_ALLOWED or not rel.endswith((".py", ".js", ".md", ".json")):
            continue
        if re.search(r"(?i)playwright", io.open(full, encoding="utf-8",
                                                errors="ignore").read()):
            stray.append(rel)
    ok("nothing in the archive asks for a browser driver this system dropped",
       not stray, ", ".join(stray[:6]))

    meta = json.loads(io.open(rels[".claude-plugin/plugin.json"],
                              encoding="utf-8").read())
    ok("plugin.json names the plugin and its version",
       meta.get("name") and meta.get("version") and meta.get("description"),
       json.dumps(meta)[:120])

    size = sum(os.path.getsize(f) for f in rels.values())
    print("\n  %d files, %.1f MB staged" % (len(rels), size / 1048576.0))
    return all(RESULTS)


def write_zip(root, out):
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in sorted(every_file(root), key=lambda x: x[1]):
            z.write(full, rel)
    if os.path.exists(out):
        os.remove(out)
    os.rename(tmp, out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--stage", default=None,
                    help="keep the staged tree here instead of a temp folder")
    ap.add_argument("--check", action="store_true",
                    help="validate only; write no archive")
    a = ap.parse_args()

    keep = bool(a.stage)
    staging = a.stage or tempfile.mkdtemp(prefix="plugin-build-")
    if os.path.isdir(staging) and keep:
        shutil.rmtree(staging, ignore_errors=True)
    print("staging %s" % staging)
    stage(staging)
    print("checking what is about to ship")
    good = validate(staging)

    if not good:
        print("\nNOT written: %d check(s) failed."
              % len([r for r in RESULTS if not r]))
        if not keep:
            shutil.rmtree(staging, ignore_errors=True)
        return 2
    if a.check:
        print("\nchecks pass; nothing written (--check)")
        if not keep:
            shutil.rmtree(staging, ignore_errors=True)
        return 0

    out = write_zip(staging, os.path.abspath(a.out))
    print("\n%s  (%.0f KB)" % (out, os.path.getsize(out) / 1024.0))
    if not keep:
        shutil.rmtree(staging, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
