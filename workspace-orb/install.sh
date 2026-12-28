#!/usr/bin/env bash
# Install the workspace orb: checks dependencies and starts it now (Hyprland starts it at login, and its shortcut,
# Super+F10, is in Orb-it's Hyprland file: hyprland/install.sh). Safe to run again.
set -euo pipefail
SRC="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
HERE="/customizations/workspace-orb"

# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the dots and previews)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the app icons)' \
    "optional|path:$HOME/.local/share/icons/Lines|manual|Lines icon pack, for line-style app icons in the previews: run install.sh from the lines-icons folder"

# ---- files ------------------------------------------------------------------
if [ "$SRC" != "$HERE" ]; then
    mkdir -p "$HERE"
    cp -a "$SRC/." "$HERE/"
fi
chmod +x "$HERE/workspace-orb.py" "$HERE/start-workspace-orb.sh" "$HERE/toggle-workspace-orb.sh" "$HERE/backup-workspace-orb"


# ---- backup-all now includes this orb -------------------------------------------
if [ -f "$HERE/backup-all" ] && [ -f /customizations/backup-all ] && ! grep -q workspace-orb /customizations/backup-all; then
    cp /customizations/backup-all "/customizations/backup-all.bak-$(date +%F_%H-%M-%S)"
    cat "$HERE/backup-all" > /customizations/backup-all      # write through, keeps the ~/.local/bin link
    echo "backup-all now includes the workspace orb."
fi


# ---- start ----------------------------------------------------------------------
setsid -f "$HERE/start-workspace-orb.sh" >/dev/null 2>&1
echo
echo "Workspace orb installed and running (top centre)."
echo "  Super+F10: workspace previews"
