#!/usr/bin/env bash
# Start (or restart) the workspace orb. Only ever stops the orb itself.
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PIDFILE="${XDG_RUNTIME_DIR:-/tmp/$(id -u)}/workspace-orb.pid"
ORB_RE='^(/usr/bin/)?python3[0-9.]* [^ ]*workspace-orb/workspace-orb\.py'

same_session() { [ "$(readlink "/proc/$1/ns/pid" 2>/dev/null)" = "$(readlink /proc/$$/ns/pid)" ]; }   # (not a sandbox's stand-in)
stop_pid() {
    local pid="$1"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null || return 0
    same_session "$pid" || return 0
    grep -qa "workspace-orb.py" "/proc/$pid/cmdline" 2>/dev/null || return 0
    kill -TERM "$pid" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || return 0; sleep 0.2; done
    kill -KILL "$pid" 2>/dev/null
}
[ -f "$PIDFILE" ] && stop_pid "$(cat "$PIDFILE" 2>/dev/null)"
for pid in $(pgrep -f "$ORB_RE"); do [ "$pid" != "$$" ] && stop_pid "$pid"; done

# Wait for this session's display. After logging out and back in, autostart can run
# before KWin is up, with the previous session's display name: pick up the current
# one from the session environment and wait (up to 30 s) until it actually exists.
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

exec python3 "$HERE/workspace-orb.py"
