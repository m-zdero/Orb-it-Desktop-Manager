#!/usr/bin/env bash
# Start (or restart) the inbox orb. Only ever stops the inbox itself.
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/inbox-orb.pid"
ORB_RE='^(/usr/bin/)?python3[0-9.]* [^ ]*inbox-orb/inbox-orb\.py'

same_session() { [ "$(readlink "/proc/$1/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ]; }   # (not a sandbox's stand-in)
stop_pid() {
    local pid="$1"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null || return 0
    same_session "$pid" || return 0
    grep -qa "inbox-orb.py" "/proc/$pid/cmdline" 2>/dev/null || return 0
    kill -TERM "$pid" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || return 0; sleep 0.2; done
    kill -KILL "$pid" 2>/dev/null
}
[ -f "$PIDFILE" ] && stop_pid "$(cat "$PIDFILE" 2>/dev/null)"
for pid in $(pgrep -f "$ORB_RE"); do [ "$pid" != "$$" ] && stop_pid "$pid"; done

# Wait for this session's display (same as the system orb: after logging out and back in,
# autostart can run before KWin is up, with the previous session's display name).
wait_for_display() {
    local rt="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" k v i
    for i in $(seq 1 60); do
        while IFS='=' read -r k v; do
            case "$k" in WAYLAND_DISPLAY|DISPLAY) export "$k=$v" ;; esac
        done < <(systemctl --user show-environment 2>/dev/null)
        if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$rt/$WAYLAND_DISPLAY" ]; then return 0; fi
        sleep 0.5
    done
    return 0    # try anyway; the app reports its own error if there is still no display
}
wait_for_display

exec python3 "$HERE/inbox-orb.py"
