#!/usr/bin/env bash
# Keyboard shortcut (Super+F12): open/close the focus orb.
#   toggle-focus-orb.sh --start-pause   starts, pauses or resumes it without opening it.
SIG=USR1
[ "${1:-}" = "--start-pause" ] && SIG=USR2
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/focus-orb.pid"
pid="$(cat "$PIDFILE" 2>/dev/null)"
if [ -n "$pid" ] && grep -qa "focus-orb.py" "/proc/$pid/cmdline" 2>/dev/null; then
    exec kill -"$SIG" "$pid"
fi
for pid in $(pgrep -f '^(/usr/bin/)?python3[0-9.]* [^ ]*focus-orb/focus-orb\.py'); do
    [ "$(readlink "/proc/$pid/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ] && kill -"$SIG" "$pid"
done
