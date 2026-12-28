#!/usr/bin/env bash
# Install the time orb: checks dependencies and starts it now (Hyprland starts it at login, and its shortcut,
# Super+F11, is in Orb-it's Hyprland file: hyprland/install.sh).
set -e
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the pill above windows)' \
    'optional|py:import dateutil|python3-dateutil|python3-dateutil (repeating calendar events)' \
    'optional|cmd:wpctl|wireplumber|wpctl (volume slider)' \
    'optional|cmd:bluetoothctl|bluez|bluetoothctl (Bluetooth button)' \
    'optional|cmd:nmcli|NetworkManager|nmcli (Wi-Fi button)' \
    'optional|cmd:powerprofilesctl|/usr/bin/powerprofilesctl|powerprofilesctl (power profiles in the battery menu)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for line icons in the pill: run install.sh from the lines-icons folder"
chmod +x "$HERE"/*.sh "$HERE/time-orb.py"
setsid -f "$HERE/start-time-orb.sh" >/dev/null 2>&1
