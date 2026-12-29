#!/usr/bin/env bash
# The rocket in the middle of Launchpad's dock: Mission Control opens (started first if it isn't running).
C="${CUSTOMIZATIONS:-/customizations}"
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
start="$HOME/.local/bin/ulauncher-clean"; [ -x "$start" ] || start="$C/mission-control/ulauncher-clean"
pgrep -u "$(id -u)" -f 'ulauncher\.main|ulauncher-clean' >/dev/null 2>&1 || \
    setsid -f "$start" --hide-window >/dev/null 2>&1 </dev/null
for _ in $(seq 40); do sleep 0.15; running && toggle; done
exit 1
