#!/usr/bin/env bash
# Install the system orb: checks dependencies and starts it now (Hyprland starts it at login, and its shortcut,
# Super+F9, is in Orb-it's Hyprland file: hyprland/install.sh).
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the rings and gauge)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for the row icons: run install.sh from the lines-icons folder"

chmod +x "$HERE/system-orb.py" "$HERE/start-system-orb.sh" "$HERE/toggle-system-orb.sh"



setsid -f "$HERE/start-system-orb.sh" >/dev/null 2>&1
echo "System orb installed and running (top-left corner)."
