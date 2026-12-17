#!/usr/bin/env bash
# Install the focus orb: checks dependencies, starts it at login, starts it now,
# binds Meta+F12 to open/close it (if that shortcut is free), offers to give the other orbs
# the newer orb_link.py, and adds the timer to backup-all.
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
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the rings)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    'optional|anycmd:canberra-gtk-play pw-play paplay|pipewire-utils|a sound player, for the chime when time is up' \
    'optional|anycmd:mariadb mysql|mariadb|MariaDB client, to read your Merkuro calendar from Akonadi (the time orb uses it too)' \
    'optional|py:import dateutil|python3-dateutil|python3-dateutil, for repeating calendar events' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for matching icons: run install.sh from the lines-icons folder (built-in copies are used until then)"

chmod +x "$HERE/focus-orb.py" "$HERE/start-focus-orb.sh" "$HERE/toggle-focus-orb.sh" "$HERE/backup-focus-orb"

mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/focus-orb.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Focus Orb
Exec=$HERE/start-focus-orb.sh
X-KDE-AutostartScript=true
DESK

# Meta+F12 -> toggle-focus-orb.sh, the same way the system orb binds Meta+F9.
SHORTCUT="Meta+F12"
APPS="$HOME/.local/share/applications"
if command -v kwriteconfig6 >/dev/null 2>&1; then
    KEY_RE="(=|\\\\t)${SHORTCUT//+/\\+}(,|\\\\t|\$)"      # KDE writes the tab between keys as \t
    if grep -qE "$KEY_RE" "$HOME/.config/kglobalshortcutsrc" 2>/dev/null \
            && ! grep -q "pomodoro-orb-toggle" "$HOME/.config/kglobalshortcutsrc" 2>/dev/null; then
        echo "$SHORTCUT is already used by something else; add a shortcut for $HERE/toggle-focus-orb.sh in System Settings → Shortcuts."
    else
        mkdir -p "$APPS"
        cat > "$APPS/pomodoro-orb-toggle.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Toggle Focus Orb
Exec=$HERE/toggle-focus-orb.sh
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
DESK
        kbuildsycoca6 >/dev/null 2>&1 || true      # Plasma reads launchers from this cache
        kwriteconfig6 --file kglobalshortcutsrc --group services --group pomodoro-orb-toggle.desktop --key _launch "$SHORTCUT"
        echo "Bound $SHORTCUT to open/close the focus orb (takes effect after you log out and back in)."
    fi
fi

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
