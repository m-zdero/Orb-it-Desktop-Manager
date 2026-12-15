#!/usr/bin/env bash
# Hyprland: Launchpad, the dock (Orb-it's split dock, or nwg-dock-hyprland if you chose it), where the map puts it.
C="${CUSTOMIZATIONS:-/customizations}"
exec python3 "$C/hyprland/dock.py" start
