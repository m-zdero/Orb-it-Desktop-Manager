#!/usr/bin/env bash
# Hyprland: Orb-it's status bar (Waybar, with Orb-it's layout and colours), when Orb-it's Hyprland page has it on.
# The bars you chose to turn off for it (Orb-it's Hyprland page, or the installer's question: Waybar, Noctalia's
# bar…) are hidden again here at each login, for the session only: their own settings aren't touched, and turning
# Orb-it's bar off brings them back.
C="${CUSTOMIZATIONS:-/customizations}"
command -v waybar >/dev/null 2>&1 || { echo "start-bar: waybar is not installed" >&2; exit 0; }
OWN="${XDG_CONFIG_HOME:-$HOME/.config}/orbs/waybar"
mkdir -p "$OWN"
# your edits to the bar go in ~/.config/orbs/waybar (copied there the first time); updates never replace them
[ -f "$OWN/config.jsonc" ] || cp "$C/hyprland/waybar/config.jsonc" "$OWN/config.jsonc"
[ -f "$OWN/style.css" ] || cp "$C/hyprland/waybar/style.css" "$OWN/style.css"
ours() { pgrep -u "$(id -u)" -f "waybar -c $OWN/config.jsonc" >/dev/null; }
hide() { CUSTOMIZATIONS="$C" python3 -c "
import sys; sys.path.insert(0, '$C/orbs/common'); import hypr_setup as HS; HS.hide_chosen()" 2>/dev/null; }
if ! ours; then
    sleep 2                               # (at login: your setup's own bar starts first)
    hide
    setsid -f waybar -c "$OWN/config.jsonc" -s "$OWN/style.css" >/dev/null 2>&1 </dev/null
fi
# a shell that starts slowly (Noctalia…) shows its bar after this: hide it again as it comes, for half a minute
( for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 3; hide; done ) >/dev/null 2>&1 &
