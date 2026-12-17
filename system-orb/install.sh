#!/usr/bin/env bash
# Install the system orb: checks dependencies, starts it at login, starts it now,
# and binds Meta+F9 to open/close it (if that shortcut is free).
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
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the rings and gauge)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the line icons)' \
    'optional|cmd:plasma-systemmonitor|plasma-systemmonitor|System Monitor (right-click / “Open System Monitor”)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for the row icons: run install.sh from the lines-icons folder"

chmod +x "$HERE/system-orb.py" "$HERE/start-system-orb.sh" "$HERE/toggle-system-orb.sh"

mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/system-orb.desktop" << DESK
[Desktop Entry]
Type=Application
Name=System Orb
Exec=$HERE/start-system-orb.sh
X-KDE-AutostartScript=true
DESK

# Meta+F9 -> toggle-system-orb.sh, the same way Plasma stores custom command shortcuts.
SHORTCUT="Meta+F9"
APPS="$HOME/.local/share/applications"
if command -v kwriteconfig6 >/dev/null 2>&1; then
    if grep -qF "=$SHORTCUT," "$HOME/.config/kglobalshortcutsrc" 2>/dev/null \
            && ! grep -q "sysmon-orb-toggle" "$HOME/.config/kglobalshortcutsrc" 2>/dev/null; then
        echo "$SHORTCUT is already used by something else; add a shortcut for $HERE/toggle-system-orb.sh in System Settings → Shortcuts."
    else
        mkdir -p "$APPS"
        cat > "$APPS/sysmon-orb-toggle.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Toggle System Orb
Exec=$HERE/toggle-system-orb.sh
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
DESK
        kbuildsycoca6 >/dev/null 2>&1 || true      # Plasma reads launchers from this cache
        kwriteconfig6 --file kglobalshortcutsrc --group services --group sysmon-orb-toggle.desktop --key _launch "$SHORTCUT"
        echo "Bound $SHORTCUT to open/close the orb (takes effect after you log out and back in)."
    fi
fi

setsid -f "$HERE/start-system-orb.sh" >/dev/null 2>&1
echo "System orb installed and running (top-left corner)."
