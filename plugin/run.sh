#!/bin/sh
# Runs one of this plugin's hooks with whatever Python the machine has.
#
# The hooks were written for a fixed interpreter path recorded at install time.
# A plugin is installed by someone else, on a machine this has never seen, so
# the path has to be found rather than remembered. Each candidate is actually
# run before it is used: on Windows a bare `python` is often a Microsoft Store
# stub that exists on PATH, answers `command -v`, and then opens the Store
# instead of running anything.
#
# The argument may reach into a sibling folder, because the context system's
# hooks live next to the plugin's own: `../context-system/hook_stop.py`.
#
# Exit 0 when no Python is found. A hook that cannot run must not block the
# session: the router would stop naming skills, and the claim gate would refuse
# every reply.
DIR=$(dirname "$0")
SCRIPT="$DIR/$1"
[ -f "$SCRIPT" ] || exit 0

for CAND in python3 python; do
    if command -v "$CAND" >/dev/null 2>&1 && "$CAND" -c "" >/dev/null 2>&1; then
        exec "$CAND" -X utf8 "$SCRIPT"
    fi
done
if command -v py >/dev/null 2>&1 && py -3 -c "" >/dev/null 2>&1; then
    exec py -3 -X utf8 "$SCRIPT"
fi
exit 0
