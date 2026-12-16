#!/usr/bin/env bash
# Hyprland, at login: Orb-it opens again if it was open when the last session ended (as KDE brings back the apps
# you had open). Closing Orb-it yourself means it stays closed next time.
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/orbs/orb-it-open"
[ "$(cat "$STATE" 2>/dev/null)" = 1 ] || exit 0
C="${CUSTOMIZATIONS:-/customizations}"
sleep 2                                   # (after the orbs: it shows them running)
exec "$C/orb-it/start-orb-it.sh"
