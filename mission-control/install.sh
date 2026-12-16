#!/usr/bin/env bash
# Install Mission Control: the one box that does the thing, in a launcher window from Ulauncher 5. Checks what it
# needs, links its commands into ~/.local/bin and starts it now (at login, Orb-it's Hyprland file starts it). Its
# shortcut is picked in Orb-it (Mission Control: click the shortcut at the top). Safe to run again; anything of yours it would replace is kept
# beside it as NAME.before-orbit.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|cmd:ulauncher|ulauncher|Ulauncher 5 (the Mission Control window)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3 for Python' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (opens it at its spot on the Trajectory map)' \
    'optional|cmd:notify-send|libnotify|notify-send (its notifications)' \
    'optional|anycmd:kitty foot alacritty ghostty wezterm|kitty|a terminal (where $ commands run)'

keep() {                                     # what's there and isn't ours: kept beside, never deleted
    local p="$1"
    if [ -e "$p" ] && [ ! -L "$p" ]; then mv "$p" "$p.before-orbit" && echo "  kept your $p as $p.before-orbit"; fi
}

BIN="$HOME/.local/bin"
mkdir -p "$BIN"
for b in mission-control mission_control_math.py ulauncher-clean backup-launcher; do
    keep "$BIN/$b"
    ln -sfn "$HERE/$b" "$BIN/$b"
done
chmod +x "$HERE/mission-control" "$HERE/ulauncher-clean" "$HERE/backup-launcher"
echo "Commands in $BIN: mission-control, ulauncher-clean, backup-launcher"

# the orbs' style on the launcher, light or dark as the orbs are (only while it still has Ulauncher's own
# default: a theme you picked yourself stays)
python3 - "$(dirname "$HERE")" <<'PY' || true
import json, os, sys
C = sys.argv[1]
sys.path[:0] = [os.path.join(C, "orb-it"), os.path.join(C, "orbs", "common")]
cfg = os.path.expanduser("~/.config/ulauncher/settings.json")
try:
    theme = json.load(open(cfg)).get("theme-name")
except (OSError, ValueError):
    theme = None
if theme in (None, "", "light", "dark"):
    import mission_core as K
    ok, said = K.use_orbit_theme()
    print("Theme: " + ("the orbs' style" if ok else said))
PY
pkill -u "$(id -u)" -f 'ulauncher\.main' 2>/dev/null || true
if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
    setsid -f "$BIN/ulauncher-clean" --hide-window >/dev/null 2>&1 && echo "Mission Control is running"
fi
echo
echo "Mission Control is installed. Pick its shortcut in Orb-it: Mission Control, click the shortcut at the top."
