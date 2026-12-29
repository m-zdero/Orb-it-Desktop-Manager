#!/usr/bin/env bash
# At login: Launchpad's dock, where the Trajectory map puts it (once the desktop is there to draw on).
C="${CUSTOMIZATIONS:-$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)}"
wait_for_display() {
    # The display this was started with wins if it's really there. Else the session's (after logging out and
    # back in, autostart can run before KWin is up, with the previous session's display name), but only a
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
exec python3 "$C/launchpad-dock/dock.py" start
