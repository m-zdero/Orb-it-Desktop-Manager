#!/usr/bin/env bash
# Orb-it on Hyprland: checks what the Hyprland parts need, then adds Orb-it's file to your Hyprland config
# (one line at the end; a copy of your config is kept beside it first). Safe to run again.
#   --yes   take the suggested answer to every question
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
C="$(dirname "$HERE")"
YES=0; [ "${1:-}" = "--yes" ] && YES=1
ask() { local a; if [ "$YES" = 1 ] || [ ! -t 0 ]; then [ "${2:-y}" = y ]; return; fi
        if [ "${2:-y}" = y ]; then read -r -p "$1 [Y/n] " a; [[ ! "$a" =~ ^[Nn] ]]; else read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy] ]]; fi; }

# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:hyprctl|hyprland|Hyprland itself' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1")|gtk-layer-shell|gtk-layer-shell (the orbs sit on the screen edges with it)' \
    'optional|cmd:nwg-drawer|nwg-drawer|nwg-drawer, the app grid in the middle of the dock (without it: Mission Control)' \
    'optional|cmd:brightnessctl|brightnessctl|brightnessctl, for the Time orb'"'"'s brightness slider' \
    'optional|cmd:grim|grim|grim, for Mission Control'"'"'s "screenshot"' \
    'optional|cmd:slurp|slurp|slurp, to pick the area for "snip"' \
    'optional|cmd:wl-copy|wl-clipboard|wl-clipboard, so screenshots land on the clipboard too' \
    'optional|cmd:cliphist|cliphist|cliphist, for Mission Control'"'"'s "clipboard history"' \
    'optional|cmd:hyprpm|hyprland-devel|hyprpm and Hyprland'"'"'s headers, to build the title bars (hyprbars)' \
    'optional|anycmd:kitty foot alacritty ghostty wezterm|kitty|a terminal (kitty), for commands Orb-it runs in one' \
    'optional|anycmd:pavucontrol pwvucontrol|pavucontrol|pavucontrol, for sound settings (the Time orb, Mission Control "sound")' \
    'optional|cmd:nm-connection-editor|nm-connection-editor|nm-connection-editor, for network settings ("wifi", "network")' \
    'optional|cmd:blueman-manager|blueman|Blueman, for Bluetooth settings ("bluetooth")' \
    'optional|anycmd:nwg-displays wdisplays|nwg-displays|nwg-displays, for screen layout ("display"; Fedora: the solopasha/hyprland COPR)' \

if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
    # bars your setup already has (Noctalia's, a Waybar…): the orbs take the place of a bar, so each is offered to be
    # turned off (Orb-it hides it at each login; its own settings aren't touched). Kept: the orbs sit below it.
    HIDE=""; BELOW=False
    hs() { CUSTOMIZATIONS="$C" python3 -c "import sys; sys.path.insert(0, '$C/orbs/common'); import hypr_setup as HS; $1" 2>/dev/null; }
    mapfile -t FOUND < <(hs 'print("\n".join(b["key"] + "|" + b["label"] + "|" + ("1" if b["can_hide"] else "0") for b in HS.other_bars()))')
    for line in "${FOUND[@]}"; do               # (a list first: the questions below read from your keyboard)
        IFS='|' read -r key label can <<<"$line"
        [ -n "$key" ] || continue
        echo
        echo "Your setup already has a bar: $label. The orbs take the place of a bar."
        if [ "$can" = 1 ]; then
            if ask "Turn $label off? (Orb-it hides it at each login; No: keep it, the orbs sit below it)"; then
                HIDE="$HIDE \"$key\","
            else
                BELOW=True
            fi
        else
            echo "Orb-it can't turn $label off: the orbs sit below it. (To have only the orbs, turn it off in its own settings.)"
            BELOW=True
        fi
    done
    hs "HS.save_settings(hide_bars=sorted(set(HS.hidden_bars() + [$HIDE])), orbs_below_bar=$BELOW); HS.hide_chosen()"
    echo
    if ask "Add Orb-it to your Hyprland config (shortcuts, and the orbs starting at login)?"; then
        CUSTOMIZATIONS="$C" python3 - <<'PY'
import os, sys
sys.path.insert(0, os.path.join(os.environ["CUSTOMIZATIONS"], "orbs", "common"))
import hypr_setup as HS
HS.write(reload=False)
ok = HS.include()
st = HS.status()
print(("Added to " + st["config"] + ": it loads " + st["file"]) if ok else
      "No Hyprland config yet: start Hyprland once, then run this again.")
for name, label, _s, _d in HS.BINDS:                 # a key of Orb-it's that something of yours uses too
    keys = HS.keys_for(name)
    clash = HS.conflicts(keys) if keys else []
    if clash:
        print(f"  {keys} ({label}) is also bound in your config: {', '.join(clash)}. Both run: take yours out to keep Orb-it's.")
h = __import__("orb_desktop").hypr()
if ok and h is not None:
    h.ask("reload")
PY
    fi
    if command -v hyprpm >/dev/null 2>&1 && ask "Build the title bars plugin (hyprbars) now? It takes a few minutes." n; then
        bash "$HERE/titlebars.sh" install && CUSTOMIZATIONS="$C" python3 -c "
import sys; sys.path.insert(0, '$C/orbs/common'); import hypr_setup as HS; HS.save_settings(titlebars=True); HS.write()"
    fi
    "$C/orbs/orbs" restart >/dev/null 2>&1 || "$C/orbs/orbs" start || true   # (with the bar choice above)
    if command -v ulauncher >/dev/null 2>&1; then                         # Mission Control, likewise
        pkill -f 'ulauncher\.main' 2>/dev/null || true
        setsid -f "$C/mission-control/ulauncher-clean" --hide-window >/dev/null 2>&1 </dev/null || true
    fi
    [ -f "$HERE/dock.py" ] && python3 "$HERE/dock.py" start || true
fi
echo "Orb-it's Universe-all page has a Hyprland card (your config, other bars, title bars); Launchpad has the dock."
