#!/usr/bin/env bash
# Launchpad's shortcut (Meta+Space unless you change it in Orb-it): the keyboard to the dock. Arrows move, Enter
# opens, Esc, the shortcut again or 10 s without a key give it back. Not running: it starts first.
C="${CUSTOMIZATIONS:-/customizations}"
dock() { pgrep -u "$(id -u)" -f "launchpad-dock/split_dock.py" >/dev/null; }
keys() { pkill -USR1 -u "$(id -u)" -f "launchpad-dock/split_dock.py"; exit 0; }
dock && keys
python3 "$C/launchpad-dock/dock.py" start >/dev/null 2>&1 || exit 0
for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 0.3; dock && { sleep 0.5; keys; }; done
