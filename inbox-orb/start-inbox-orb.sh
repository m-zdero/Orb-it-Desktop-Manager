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
# startup can run before Hyprland is ready, with the previous session's display name).
wait_for_display() {
    # The display this was started with wins if it's really there. Else the session's (after logging out and
    # back in, startup can run before Hyprland is ready, with the previous session's display name), but only a
    # display that exists: a stale or nested one (a test's wayland-2, say) would leave the app on X11.
    local rt="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" k v i s
    for i in $(seq 1 60); do
        if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$rt/$WAYLAND_DISPLAY" ]; then return 0; fi
        while IFS='=' read -r k v; do
            case "$k" in
                WAYLAND_DISPLAY) [ -S "$rt/$v" ] && export WAYLAND_DISPLAY="$v" ;;
                DISPLAY) [ -n "${DISPLAY:-}" ] || export DISPLAY="$v" ;;
            esac
        done < <(systemctl --user show-environment 2>/dev/null)
        if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$rt/$WAYLAND_DISPLAY" ]; then return 0; fi
        if [ "$i" -ge 10 ]; then                  # 5 s on: whichever Wayland display there is, if there's only one
            set -- "$rt"/wayland-[0-9]*
            s=""; for v in "$@"; do [ -S "$v" ] && { [ -z "$s" ] && s="$v" || s="many"; }; done
            if [ -n "$s" ] && [ "$s" != many ]; then export WAYLAND_DISPLAY="${s##*/}"; return 0; fi
        fi
        sleep 0.5
    done
    return 0    # try anyway; the app reports its own error if there is still no display
}
wait_for_display
# Orbs are layer-shell surfaces on Wayland. A GDK_BACKEND=x11 passed on from a terminal or another app would
# make them ordinary X11 windows (in the taskbar, tiled, no orb), so it isn't passed on to them.
if [ -n "${WAYLAND_DISPLAY:-}" ]; then unset GDK_BACKEND; fi

exec python3 "$HERE/inbox-orb.py"
