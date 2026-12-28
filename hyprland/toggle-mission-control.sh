#!/usr/bin/env bash
# Hyprland: Mission Control's shortcut (Super on its own, by default). Opens or closes the launcher once, starting
# it first if it isn't running (and it's on the Trajectory map).
#
# Once only: the launcher is asked to open or close one time for each press, whatever it answers. (Asking again
# when an answer didn't come back clean made it open and close over and over, a few times a second.)
#
# With --sent (the shortcut): Hyprland has already told the launcher itself, which is quicker. If it's listening,
# there's nothing left to do here; if not (it isn't running, or is an older one), it's asked the usual way.
C="${CUSTOMIZATIONS:-/customizations}"
if [ "${1:-}" = "--sent" ]; then
    pid=$(cat "${XDG_RUNTIME_DIR:-/tmp}/orbit-mission-control.listening" 2>/dev/null)
    [ -n "$pid" ] && grep -qsa ulauncher "/proc/$pid/cmdline" && exit 0
fi
running() {
    gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
        --method org.freedesktop.DBus.NameHasOwner net.launchpad.ulauncher 2>/dev/null | grep -q true
}
toggle() {
    if command -v ulauncher-toggle >/dev/null 2>&1; then ulauncher-toggle >/dev/null 2>&1
    else gdbus call --session --dest net.launchpad.ulauncher --object-path /net/launchpad/ulauncher \
             --method net.launchpad.ulauncher.toggle_window >/dev/null 2>&1; fi
    exit 0
}
running && toggle
pgrep -u "$(id -u)" -f 'ulauncher\.main|mission-control/ulauncher-clean' >/dev/null 2>&1 || \
    setsid -f "$C/mission-control/ulauncher-clean" --hide-window >/dev/null 2>&1 </dev/null
for _ in $(seq 40); do sleep 0.15; running && toggle; done
exit 1
