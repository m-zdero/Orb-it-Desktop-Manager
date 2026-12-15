#!/usr/bin/env bash
# Hyprland: the status bar (Waybar) with Orb-it's layout and colours. Leaves a Waybar you already run alone.
C="${CUSTOMIZATIONS:-/customizations}"
command -v waybar >/dev/null 2>&1 || { echo "start-bar: waybar is not installed" >&2; exit 0; }
pgrep -u "$(id -u)" -x waybar >/dev/null && exit 0
OWN="${XDG_CONFIG_HOME:-$HOME/.config}/orbs/waybar"
mkdir -p "$OWN"
# your edits to the bar go in ~/.config/orbs/waybar (copied there the first time); updates never replace them
[ -f "$OWN/config.jsonc" ] || cp "$C/hyprland/waybar/config.jsonc" "$OWN/config.jsonc"
[ -f "$OWN/style.css" ] || cp "$C/hyprland/waybar/style.css" "$OWN/style.css"
exec setsid -f waybar -c "$OWN/config.jsonc" -s "$OWN/style.css" >/dev/null 2>&1 </dev/null
