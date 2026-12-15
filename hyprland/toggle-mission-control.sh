#!/usr/bin/env bash
# Hyprland: Mission Control's shortcut (Super on its own, by default). Opens or closes the launcher, starting
# it first if it isn't running (and it's on the Trajectory map).
C="${CUSTOMIZATIONS:-/customizations}"
call() {
    if command -v ulauncher-toggle >/dev/null 2>&1; then ulauncher-toggle >/dev/null 2>&1; return; fi
    gdbus call --session --dest net.launchpad.ulauncher --object-path /net/launchpad/ulauncher \
        --method net.launchpad.ulauncher.toggle_window >/dev/null 2>&1
}
call && exit 0
setsid -f "$C/mission-control/ulauncher-clean" >/dev/null 2>&1 </dev/null
for _ in $(seq 30); do sleep 0.2; call && exit 0; done
exit 1
