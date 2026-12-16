#!/usr/bin/env bash
# Hyprland, at login: the bars you turned off for the orbs (Waybar, Noctalia's…; Orb-it, Universe-all → Hyprland) are hidden
# again, for this session only: their own settings aren't touched. A shell that starts slowly shows its bar after
# this runs, so it's hidden again as it comes, for half a minute.
C="${CUSTOMIZATIONS:-/customizations}"
hide() { CUSTOMIZATIONS="$C" python3 -c "
import sys; sys.path.insert(0, '$C/orbs/common'); import hypr_setup as HS
if HS.hidden_bars(): HS.hide_chosen()" 2>/dev/null; }
for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 3; hide; done
