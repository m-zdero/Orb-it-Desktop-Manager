#!/usr/bin/env bash
# Install the inbox orb: checks dependencies, starts it now (Hyprland starts it at login: hyprland/install.sh), adds
# its hooks to Claude Code and Codex (asks first; keeps backups), and adds it to backup-all. Its shortcut (Super+F8)
# is in Orb-it's Hyprland file.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
# ---- dependency check (orbs/common/check_deps.sh: dnf or pacman) -----------------
. "$(dirname "$HERE")/orbs/common/check_deps.sh" 2>/dev/null || . "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the orb)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for matching icons: run install.sh from the lines-icons folder (built-in copies are used until then)"

chmod +x "$HERE/inbox-orb.py" "$HERE/agent-event" "$HERE/claude-statusline-tap" "$HERE/close-all-orbs.sh" "$HERE/start-inbox-orb.sh" "$HERE/toggle-inbox-orb.sh" "$HERE/backup-inbox-orb" \
    "$HERE/install_hooks.py"


# ---- agent hooks ---------------------------------------------------------------
echo
echo "For Codex and Claude to show up in the inbox (working, finished, waiting for your approval),"
echo "they run a small hook that records their state. That means adding hooks to"
echo "~/.claude/settings.json and ~/.codex/hooks.json (your other settings stay as they are,"
echo "each file is backed up next to itself first)."
if [ -t 0 ]; then
    read -r -p "Add the hooks now? [Y/n] " ans
    if [[ ! "$ans" =~ ^[Nn] ]]; then
        python3 "$HERE/install_hooks.py"
        echo "Codex asks you to trust new hooks: in Codex, type /hooks and trust the inbox-orb ones."
        echo "Sessions that are already running pick the hooks up when they next start."
    else
        echo "Skipped. Run $HERE/install_hooks.py any time (--remove takes them out again)."
    fi
    echo
    echo "To show how much of your Claude plan is left, the inbox reads it from Claude Code's status line:"
    echo "a small tap goes in front of your status line command, saves the numbers and runs your command"
    echo "as before, so your status line looks the same. (Codex's numbers come from its session files.)"
    read -r -p "Put the tap in front of Claude Code's status line? [Y/n] " ans
    if [[ ! "$ans" =~ ^[Nn] ]]; then
        python3 "$HERE/install_hooks.py" --statusline
    else
        echo "Skipped. Run $HERE/install_hooks.py --statusline any time."
    fi
else
    echo "Run $HERE/install_hooks.py to add the hooks, and with --statusline for Claude's usage"
    echo "(--remove takes it all out again)."
fi


# ---- backup-all: add the inbox as a part, once (keeps a copy of the script as it was) ----
BA="/customizations/workspace-orb/backup-all"
if [ -f "$BA" ] && ! grep -q "inbox-orb" "$BA"; then
    cp -p "$BA" "$BA.bak-$(date +%Y-%m-%d_%H-%M-%S)"
    python3 - "$BA" << 'PY'
import sys
p = sys.argv[1]
s = open(p).read()
anchor = next((a for a in ('    "Focus orb|$C/focus-orb/backup-focus-orb|focus-orb-backup-"\n',
                           '    "Workspace orb|$C/workspace-orb/backup-workspace-orb|workspace-orb-backup-"\n') if a in s), None)
if anchor:
    s = s.replace(anchor, anchor + '    "Inbox orb|$C/inbox-orb/backup-inbox-orb|inbox-orb-backup-"\n', 1)
line = next((l for l in ('     focus-orb-backup-*.tar.gz      -> restore.sh   (the focus orb)\n',
                         '  4. workspace-orb-backup-*.tar.gz     -> restore.sh\n') if l in s), None)
if line:
    s = s.replace(line, line + '     inbox-orb-backup-*.tar.gz         -> restore.sh   (the inbox)\n', 1)
open(p, "w").write(s)
PY
    grep -q "inbox-orb" "$BA" && echo "Added the inbox to backup-all."
fi

setsid -f "$HERE/start-inbox-orb.sh" >/dev/null 2>&1
echo "Inbox installed and running (bottom-left corner)."
