#!/usr/bin/env bash
# Super+F11: open/close everything in the pill.
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/time-orb.pid"
pid="$(cat "$PIDFILE" 2>/dev/null)"
if [ -n "$pid" ] && grep -qa "time-orb.py" "/proc/$pid/cmdline" 2>/dev/null; then
    exec kill -USR1 "$pid"
fi
# fallback: whichever path the pill was started from
for pid in $(pgrep -f '^(/usr/bin/)?python3[0-9.]* [^ ]*time-orb/time-orb\.py'); do
    [ "$(readlink "/proc/$pid/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ] && kill -USR1 "$pid"
done
