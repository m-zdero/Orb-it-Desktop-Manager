#!/usr/bin/env bash
# Hyprland, at login: Orb-it opens again if it was open when the last session ended (as KDE brings back the apps
# you had open). Closing Orb-it yourself means it stays closed next time. What it did: ~/.local/state/orbs/login.log
ST="${XDG_STATE_HOME:-$HOME/.local/state}/orbs"
log() { mkdir -p "$ST"; echo "$(date '+%F %T') orb-it: $*" >> "$ST/login.log"; }
if [ "$(cat "$ST/orb-it-open" 2>/dev/null)" != 1 ]; then
    log "not opened (it was closed at the end of the last session)"
    exit 0
fi
C="${CUSTOMIZATIONS:-/customizations}"
sleep 2                                   # (after the orbs: it shows them running)
log "opened again (it was open at the end of the last session)"
exec "$C/orb-it/start-orb-it.sh"
