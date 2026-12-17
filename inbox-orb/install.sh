#!/usr/bin/env bash
# Install the inbox orb: checks dependencies, starts it at login and now, adds its hooks to
# Claude Code and Codex (asks first; keeps backups), binds Meta+F8, frees Meta+F9 from KWin's "Present
# Windows (window class)" to the inbox (Ctrl+F7 still does that), and adds it to backup-all.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
# ---- dependency check -------------------------------------------------------
# Each entry: "required|optional" | test | dnf package (or "manual") | what it's for
#   tests: cmd:NAME, anycmd:"A B C" (any of them on PATH), py:CODE (python3 -c CODE works), path:FILE
#   package: a dnf package name or a file path (dnf installs whatever provides it)
# Lists what's missing, offers to install the packages with dnf, and explains
# anything that has to be installed by hand.
_dep_ok() {
    local test="$1" c
    case "$test" in
        cmd:*)    command -v "${test#cmd:}" >/dev/null 2>&1 ;;
        anycmd:*) for c in ${test#anycmd:}; do command -v "$c" >/dev/null 2>&1 && return 0; done; return 1 ;;
        py:*)     python3 -c "${test#py:}" >/dev/null 2>&1 ;;
        path:*)   [ -e "${test#path:}" ] ;;
        *)        return 1 ;;
    esac
}
check_deps() {
    local d level test pkg desc ok
    local -a miss_req=() miss_opt=() pkgs=() manual=()
    for d in "$@"; do
        IFS='|' read -r level test pkg desc <<<"$d"
        ok=0
        _dep_ok "$test" && ok=1
        [ "$ok" = 1 ] && continue
        if [ "$level" = required ]; then miss_req+=("$desc"); else miss_opt+=("$desc"); fi
        if [ "$pkg" = manual ]; then
            manual+=("$desc")
        elif [[ " ${pkgs[*]} " != *" $pkg "* ]]; then
            pkgs+=("$pkg")
        fi
    done
    [ ${#miss_req[@]} -eq 0 ] && [ ${#miss_opt[@]} -eq 0 ] && return 0

    echo
    if [ ${#miss_req[@]} -gt 0 ]; then
        echo "Missing (needed):"
        printf '  - %s\n' "${miss_req[@]}"
    fi
    if [ ${#miss_opt[@]} -gt 0 ]; then
        echo "Missing (optional, some features won't work without them):"
        printf '  - %s\n' "${miss_opt[@]}"
    fi

    if [ ${#pkgs[@]} -gt 0 ]; then
        if ! command -v dnf >/dev/null 2>&1; then
            echo "Install these with your package manager: ${pkgs[*]}"
        elif [ -t 0 ]; then
            read -r -p "Install ${pkgs[*]} with dnf now? [Y/n] " ans
            if [[ ! "$ans" =~ ^[Nn] ]]; then
                # skip packages your repos don't have instead of failing the whole install
                sudo dnf install -y --skip-unavailable "${pkgs[@]}" 2>/dev/null \
                    || sudo dnf install -y --skip-broken "${pkgs[@]}" \
                    || echo "dnf could not install everything; see the messages above."
            fi
        else
            echo "To install them: sudo dnf install ${pkgs[*]}"
        fi
    fi
    if [ ${#manual[@]} -gt 0 ]; then
        echo "Install these by hand:"
        printf '  - %s\n' "${manual[@]}"
    fi

    # re-check what's needed after the install attempt
    local -a still=()
    for d in "$@"; do
        IFS='|' read -r level test pkg desc <<<"$d"
        [ "$level" = required ] || continue
        ok=0
        _dep_ok "$test" && ok=1
        [ "$ok" = 1 ] || still+=("$desc")
    done
    if [ ${#still[@]} -gt 0 ]; then
        echo
        echo "Still missing something this needs:"
        printf '  - %s\n' "${still[@]}"
        if [ -t 0 ]; then
            read -r -p "Continue anyway? [y/N] " ans
            [[ "$ans" =~ ^[Yy] ]] || exit 1
        else
            exit 1
        fi
    fi
    echo
}
# -----------------------------------------------------------------------------

# the shared check (orbs/common/check_deps.sh) installs with pacman and the AUR as well as dnf: it takes over
# from the one above when it's there
for _shared in "$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")/orbs/common/check_deps.sh" \
               "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/orbs/common/check_deps.sh" \
               "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"; do
    # shellcheck source=/dev/null
    if [ -f "$_shared" ]; then . "$_shared"; break; fi
done

check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the orb)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for matching icons: run install.sh from the lines-icons folder (built-in copies are used until then)"

chmod +x "$HERE/inbox-orb.py" "$HERE/agent-event" "$HERE/claude-statusline-tap" "$HERE/close-all-orbs.sh" "$HERE/start-inbox-orb.sh" "$HERE/toggle-inbox-orb.sh" "$HERE/backup-inbox-orb" \
    "$HERE/install_hooks.py" "$HERE/shortcuts.py"

mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/inbox-orb.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Inbox Orb
Exec=$HERE/start-inbox-orb.sh
X-KDE-AutostartScript=true
DESK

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

# ---- Meta+F8 --------------------------------------------------------------------
SHORTCUT="Meta+F8"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
cat > "$APPS/inbox-orb-toggle.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Toggle Inbox Orb
Exec=$HERE/toggle-inbox-orb.sh
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
DESK
kbuildsycoca6 >/dev/null 2>&1 || true
echo
# KWin uses Meta+F9 (with Ctrl+F9) for "Toggle Present Windows (Current desktop)", and the system
# orb's shortcut is Meta+F9: take Meta+F9 off KWin (Ctrl+F9 keeps working).
if out=$(python3 "$HERE/shortcuts.py" free kwin Expose "Meta+F9" 2>&1) && [[ "$out" == ok* ]]; then
    echo "$out (Ctrl+F9 still toggles Present Windows for the current desktop)"
elif command -v kwriteconfig6 >/dev/null 2>&1; then
    cur="$(kreadconfig6 --file kglobalshortcutsrc --group kwin --key Expose 2>/dev/null || true)"
    if [ -n "$cur" ]; then
        active="${cur%%,*}"; rest="${cur#*,}"
        active="$(printf '%s' "$active" | sed -e 's/\\tMeta+F9//; s/^Meta+F9\\t//; s/^Meta+F9$/none/')"
        kwriteconfig6 --file kglobalshortcutsrc --group kwin --key Expose "$active,$rest"
        echo "Took Meta+F9 off Present Windows (current desktop) in kglobalshortcutsrc (after you log out and back in)."
    fi
fi
if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kglobalshortcutsrc --group services --group inbox-orb-toggle.desktop --key _launch "$SHORTCUT"
fi
out=$(python3 "$HERE/shortcuts.py" bind inbox-orb-toggle.desktop "$SHORTCUT" 2>&1 || true)
case "$out" in
    ok*) echo "Bound $SHORTCUT to open/close the inbox." ;;
    *)   echo "Bound $SHORTCUT to open/close the inbox (takes effect after you log out and back in)." ;;
esac

# ---- Meta+Del: close every open orb panel -----------------------------------------
cat > "$APPS/orbs-close-all.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Close All Orbs
Exec=$HERE/close-all-orbs.sh
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
DESK
kbuildsycoca6 >/dev/null 2>&1 || true
CLOSE_KEY="Meta+Del"
if grep -qE "(=|\\\\t)Meta\\+Del(,|\\\\t|\$)" "$HOME/.config/kglobalshortcutsrc" 2>/dev/null \
        && ! grep -q "orbs-close-all" "$HOME/.config/kglobalshortcutsrc" 2>/dev/null; then
    echo "$CLOSE_KEY is already used by something else; add a shortcut for $HERE/close-all-orbs.sh in System Settings → Shortcuts."
else
    command -v kwriteconfig6 >/dev/null 2>&1 && \
        kwriteconfig6 --file kglobalshortcutsrc --group services --group orbs-close-all.desktop --key _launch "$CLOSE_KEY"
    out=$(python3 "$HERE/shortcuts.py" bind orbs-close-all.desktop "$CLOSE_KEY" 2>&1 || true)
    case "$out" in
        ok*) echo "Bound $CLOSE_KEY to close every open orb panel." ;;
        *)   echo "Bound $CLOSE_KEY to close every open orb panel (takes effect after you log out and back in)." ;;
    esac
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
