#!/usr/bin/env bash
# Hyprland: Orb-it's optional status bar (Waybar pills between the orbs, in Orb-it's colours), when Orb-it's Hyprland
# page has it on. It's off unless you turn it on: the orbs take the place of a bar. (Other bars: hide-bars.sh.)
C="${CUSTOMIZATIONS:-/customizations}"
command -v waybar >/dev/null 2>&1 || { echo "start-bar: waybar is not installed" >&2; exit 0; }
OWN="${XDG_CONFIG_HOME:-$HOME/.config}/orbs/waybar"
mkdir -p "$OWN"
# your edits to the bar go in ~/.config/orbs/waybar (copied there the first time); updates never replace them
[ -f "$OWN/config.jsonc" ] || cp "$C/hyprland/waybar/config.jsonc" "$OWN/config.jsonc"
[ -f "$OWN/style.css" ] || cp "$C/hyprland/waybar/style.css" "$OWN/style.css"
ours() { pgrep -u "$(id -u)" -f "waybar -c $OWN/config.jsonc" >/dev/null; }
ours && exit 0
setsid -f waybar -c "$OWN/config.jsonc" -s "$OWN/style.css" >/dev/null 2>&1 </dev/null
