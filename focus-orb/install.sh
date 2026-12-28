#!/usr/bin/env bash
# Install the focus orb: checks dependencies, starts it now (Hyprland starts it at login, and its shortcut,
# Super+F12, is in Orb-it's Hyprland file: hyprland/install.sh), and adds the timer to backup-all.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the rings)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    'optional|anycmd:canberra-gtk-play pw-play paplay|pipewire-utils|a sound player, for the chime when time is up' \
    'optional|py:import dateutil|python3-dateutil|python3-dateutil, for repeating calendar events' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for matching icons: run install.sh from the lines-icons folder (built-in copies are used until then)"

chmod +x "$HERE/focus-orb.py" "$HERE/start-focus-orb.sh" "$HERE/toggle-focus-orb.sh" "$HERE/backup-focus-orb"



# The other orbs share orb_link.py, layout.py and theme.py from /customizations/orbs/common,
# so they already tell the focus orb where they are.
[ -d /customizations/orbs/common ] || echo "Note: /customizations/orbs/common is missing; restore the orbs backup."

# backup-all: add the timer as a part, once (keeps a copy of the script as it was).
BA="/customizations/workspace-orb/backup-all"
if [ -f "$BA" ] && ! grep -q "focus-orb" "$BA"; then
    cp -p "$BA" "$BA.bak-$(date +%Y-%m-%d_%H-%M-%S)"
    python3 - "$BA" << 'PY'
import sys
p = sys.argv[1]
s = open(p).read()
part = '    "Workspace orb|$C/workspace-orb/backup-workspace-orb|workspace-orb-backup-"\n'
line = '  4. workspace-orb-backup-*.tar.gz     -> restore.sh\n'
if part in s:
    s = s.replace(part, part + '    "Focus orb|$C/focus-orb/backup-focus-orb|focus-orb-backup-"\n', 1)
if line in s:
    s = s.replace(line, line + '     focus-orb-backup-*.tar.gz      -> restore.sh   (the focus orb)\n', 1)
s = s.replace("# Back up everything: Mission Control, the Time orb, the system orb, the workspace orb and the split dock.",
              "# Back up everything: Mission Control, the Time orb, the system orb, the workspace orb, the focus orb and the split dock.")
open(p, "w").write(s)
PY
    grep -q "focus-orb" "$BA" && echo "Added the focus orb to backup-all."
fi

setsid -f "$HERE/start-focus-orb.sh" >/dev/null 2>&1
echo "Focus orb installed and running (bottom-right corner)."
