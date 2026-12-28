#!/usr/bin/env bash
# Keyboard shortcut (Super+F9): open/close the system orb.
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/system-orb.pid"
pid="$(cat "$PIDFILE" 2>/dev/null)"
if [ -n "$pid" ] && grep -qa "system-orb.py" "/proc/$pid/cmdline" 2>/dev/null; then
    exec kill -USR1 "$pid"
fi
for pid in $(pgrep -f '^(/usr/bin/)?python3[0-9.]* [^ ]*system-orb/system-orb\.py'); do
    [ "$(readlink "/proc/$pid/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ] && kill -USR1 "$pid"
done
