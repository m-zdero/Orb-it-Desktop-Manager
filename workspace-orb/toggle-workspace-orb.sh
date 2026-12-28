#!/usr/bin/env bash
# Keyboard shortcut (Super+F10): open/close the workspace previews.
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/workspace-orb.pid"
pid="$(cat "$PIDFILE" 2>/dev/null)"
if [ -n "$pid" ] && grep -qa "workspace-orb.py" "/proc/$pid/cmdline" 2>/dev/null; then
    exec kill -USR1 "$pid"
fi
for pid in $(pgrep -f '^(/usr/bin/)?python3[0-9.]* [^ ]*workspace-orb/workspace-orb\.py'); do
    [ "$(readlink "/proc/$pid/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ] && kill -USR1 "$pid"
done
