#!/usr/bin/env bash
# Hyprland: Launchpad, the dock (nwg-dock-hyprland, pinned apps from Orb-it's Launchpad page).
C="${CUSTOMIZATIONS:-/customizations}"
command -v nwg-dock-hyprland >/dev/null 2>&1 || { echo "start-dock: nwg-dock-hyprland is not installed" >&2; exit 0; }
pgrep -u "$(id -u)" -f "nwg-dock-hyprland" >/dev/null && exit 0
exec python3 "$C/hyprland/dock.py" start
