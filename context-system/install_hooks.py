# -*- coding: utf-8 -*-
"""Install (or remove) the context-system hooks in the user settings.json.

    python install_hooks.py            # install / repair
    python install_hooks.py --remove   # uninstall, leaving other hooks intact

Existing settings are read, merged and backed up; nothing else is touched.
"""
import io, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
TAG = "claude-context-system"
PY = sys.executable


# This file runs from two places: the repo, where the hooks are in a sibling
# folder, and the installed copy beside the projects, where .ai-system is a
# child of the workspace. Assuming the second registered the claim gate at
# C:\...\.ai-system\.ai-system\hooks when run from the repo, which is the
# command this file's own docstring gives, and a hook registered at a path
# that does not exist never runs and never says so. Pick the candidate that
# actually holds the hook rather than the one that should.
_PARENT = os.path.dirname(HERE)
_CANDIDATES = (os.path.join(_PARENT, "hooks"),
               os.path.join(_PARENT, ".ai-system", "hooks"))
# Both AI hooks, not just the gate. The router was added later and nothing
# here looked for it, so a tree holding the gate and not the router registered
# the router at a path that does not exist.
_AI_SCRIPTS = ("hook_claim_gate.py", "hook_skill_router.py")
AI_HOOKS = next((p for p in _CANDIDATES
                 if all(os.path.isfile(os.path.join(p, f))
                        for f in _AI_SCRIPTS)), None)


def missing_hooks():
    """Which AI hook files no candidate directory holds."""
    if AI_HOOKS:
        return []
    out = []
    for f in _AI_SCRIPTS:
        if not any(os.path.isfile(os.path.join(c, f)) for c in _CANDIDATES):
            out.append(f)
    return out or list(_AI_SCRIPTS)


def hook_entry(script, status=None, matcher=None):
    base = AI_HOOKS if script.startswith(("hook_claim", "hook_skill")) else HERE
    # The comment above _CANDIDATES says a hook registered at a path that does
    # not exist never runs and never says so, and then the fallback did exactly
    # that: when neither candidate held the file it registered the second one
    # anyway. Refuse instead. A loud failure at install time is the whole point
    # of having looked.
    if base is None:
        # AI_HOOKS is None when no candidate directory holds both hooks, and
        # os.path.join(None, ...) raises a TypeError before the message below
        # is ever built. installtest caught that on the first run of the check.
        raise RuntimeError(
            "refusing to register %s: no directory holds %s. Looked in: %s"
            % (script, " and ".join(missing_hooks()), ", ".join(_CANDIDATES)))
    target = os.path.join(base, script)
    if not os.path.isfile(target):
        raise RuntimeError(
            "refusing to register %s: no file at %s. Looked in: %s"
            % (script, target, ", ".join(_CANDIDATES)))
    h = {"type": "command", "command": PY,
         "args": ["-X", "utf8", os.path.join(base, script)],
         "timeout": 30, "_tag": TAG}
    if status:
        h["statusMessage"] = status
    g = {"hooks": [h]}
    if matcher:
        g["matcher"] = matcher
    return g


def is_ours(group):
    return any(isinstance(h, dict) and h.get("_tag") == TAG
               for h in (group.get("hooks") or []))


def load():
    if not os.path.isfile(SETTINGS):
        return {}
    return json.loads(io.open(SETTINGS, encoding="utf-8").read() or "{}")


def main():
    remove = "--remove" in sys.argv
    cfg = load()
    if os.path.isfile(SETTINGS):
        bak = SETTINGS + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(SETTINGS, bak)
        print("backup: %s" % bak)

    hooks = cfg.setdefault("hooks", {})
    wanted = {
        "SessionStart": hook_entry("hook_session_start.py"),
        # The front of the work. Everything else here runs after something has
        # already happened, which is why skills entered only 22 of 71 sessions.
        "UserPromptSubmit": hook_entry("hook_skill_router.py",
                                       "Finding the skills"),
        "Stop": [hook_entry("hook_stop.py", "Saving project context"),
                 hook_entry("hook_claim_gate.py", "Checking the claim")],
        "PostToolUse": hook_entry("hook_guard_write.py", None,
                                  "Write|Edit|MultiEdit|NotebookEdit"),
    }
    for event, entry in wanted.items():
        groups = [g for g in (hooks.get(event) or []) if not is_ours(g)]
        if not remove:
            # an event may carry more than one of our hooks
            groups.extend(entry if isinstance(entry, list) else [entry])
        if groups:
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    if not hooks:
        cfg.pop("hooks", None)

    io.open(SETTINGS, "w", encoding="utf-8", newline="\n").write(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    print("%s: %s" % ("removed from" if remove else "installed into", SETTINGS))
    print(json.dumps(cfg.get("hooks", {}), indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
