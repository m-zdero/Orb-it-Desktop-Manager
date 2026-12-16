#!/usr/bin/env bash
# Hyprland, at login: the bars you turned off for the orbs (Waybar, Noctalia's…; Orb-it, Universe-all → Hyprland)
# are hidden, and kept hidden for the session (a shell that starts late, reloads, or remakes its bars shows them
# again by itself): bar_watch.py, beside this. Their own settings aren't touched.
C="${CUSTOMIZATIONS:-/customizations}"
exec python3 "$C/hyprland/bar_watch.py"
