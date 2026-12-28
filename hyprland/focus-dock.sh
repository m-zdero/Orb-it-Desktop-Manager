#!/usr/bin/env bash
# Super+Space: the keyboard to Launchpad's dock (split_dock.py takes it on SIGUSR1: arrows move, Enter opens,
# Esc, Super+Space again or 10 s without a key give it back). nwg-dock-hyprland, if you chose it, can't take it.
C="${CUSTOMIZATIONS:-/customizations}"
grep -qs '"kind": *"nwg"' "${XDG_CONFIG_HOME:-$HOME/.config}/orbs/dock.json" && exit 0
pkill -USR1 -u "$(id -u)" -f "hyprland/split_dock.py" && exit 0
python3 "$C/hyprland/dock.py" start >/dev/null 2>&1 || exit 0      # (not running: start it, then hand it the keys)
for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.3
    pgrep -u "$(id -u)" -f "hyprland/split_dock.py" >/dev/null && { sleep 0.5; pkill -USR1 -u "$(id -u)" -f "hyprland/split_dock.py"; exit 0; }
done
