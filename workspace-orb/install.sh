#!/usr/bin/env bash
# Install the workspace orb: checks dependencies, installs its KWin helper script,
# starts it at login and now, moves the system orb to Meta+F9 and gives Meta+F10
# to the workspace previews. Safe to run again.
set -euo pipefail
SRC="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
HERE="/customizations/workspace-orb"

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

for _cd in "$HERE/../orbs/common/check_deps.sh" "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"; do
    [ -f "$_cd" ] && { . "$_cd"; break; }        # (dnf or pacman; KDE-only needs left out elsewhere)
done
type orbit_kde >/dev/null 2>&1 || orbit_kde() { [ -z "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; }
check_deps \
    'required|cmd:python3|python3|Python 3' \
    'required|py:import gi|python3-gobject|PyGObject (python3-gobject)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the orb above windows)' \
    'required|py:import cairo; import gi; gi.require_foreign("cairo")|python3-cairo|Python cairo bindings (draws the dots and previews)' \
    'required|py:import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf; assert any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats())|librsvg2|SVG image loader (draws the app icons)' \
    'required|anycmd:qdbus-qt6 qdbus6 qdbus|qt6-qttools|qdbus (loads the KWin helper)' \
    'optional|cmd:kwriteconfig6|kf6-kconfig|kwriteconfig6 (sets up the shortcuts)' \
    "optional|path:$HOME/.local/share/icons/Lines|manual|Lines icon pack, for line-style app icons in the previews: run install.sh from the lines-icons folder"

# ---- files ------------------------------------------------------------------
if [ "$SRC" != "$HERE" ]; then
    mkdir -p "$HERE"
    cp -a "$SRC/." "$HERE/"
fi
chmod +x "$HERE/workspace-orb.py" "$HERE/start-workspace-orb.sh" "$HERE/toggle-workspace-orb.sh" "$HERE/set_shortcuts.py" "$HERE/backup-workspace-orb"

if orbit_kde; then
# ---- KWin helper (sends window layouts for the previews) ---------------------
KDIR="$HOME/.local/share/kwin/scripts/workspace-orb"
mkdir -p "$KDIR"
cp -a "$HERE/kwin/." "$KDIR/"
Q=$(command -v qdbus-qt6 || command -v qdbus6 || command -v qdbus || true)
if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kwinrc --group Plugins --key workspace-orbEnabled true
fi
if [ -n "$Q" ]; then
    "$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript workspace-orb >/dev/null 2>&1 || true
    "$Q" org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
    sleep 1
    if [ "$("$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded workspace-orb 2>/dev/null)" != "true" ]; then
        "$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "$KDIR/contents/code/main.js" workspace-orb >/dev/null 2>&1 || true
        "$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.start >/dev/null 2>&1 || true
    fi
    echo "KWin helper loaded: $("$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded workspace-orb 2>/dev/null)"
fi
else
    echo "Not KDE: no KWin helper needed (the orb reads Hyprland itself)."
fi

# ---- autostart ----------------------------------------------------------------
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/workspace-orb.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Workspace Orb
Exec=$HERE/start-workspace-orb.sh
X-KDE-AutostartScript=true
DESK

# ---- system orb moves to Meta+F9 (once) ----------------------------------------
SYS="/customizations/system-orb"
if [ -f "$SYS/install.sh" ] && grep -q 'SHORTCUT="Meta+F10"' "$SYS/install.sh"; then
    stamp=$(date +%F_%H-%M-%S)
    for f in install.sh toggle-system-orb.sh README.md backup-system-orb; do
        if [ -f "$HERE/system-orb-update/$f" ]; then
            [ -f "$SYS/$f" ] && cp "$SYS/$f" "$SYS/$f.bak-$stamp"
            install -m "$( [ "$f" = README.md ] && echo 644 || echo 755 )" "$HERE/system-orb-update/$f" "$SYS/$f"
        fi
    done
    sed -i 's/Meta+F10/Meta+F9/g' "$SYS/system-orb.py"     # only its help text mentions the key
    echo "System orb files updated for Meta+F9 (old copies kept as *.bak-$stamp)."
fi

# ---- backup-all now includes this orb -------------------------------------------
if [ -f "$HERE/backup-all" ] && [ -f /customizations/backup-all ] && ! grep -q workspace-orb /customizations/backup-all; then
    cp /customizations/backup-all "/customizations/backup-all.bak-$(date +%F_%H-%M-%S)"
    cat "$HERE/backup-all" > /customizations/backup-all      # write through, keeps the ~/.local/bin link
    echo "backup-all now includes the workspace orb."
fi

if orbit_kde; then
# ---- shortcuts ------------------------------------------------------------------
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
cat > "$APPS/workspace-orb-toggle.desktop" << DESK
[Desktop Entry]
Type=Application
Name=Toggle Workspace Orb
Exec=$HERE/toggle-workspace-orb.sh
NoDisplay=true
StartupNotify=false
X-KDE-GlobalAccel-CommandShortcut=true
DESK
if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kglobalshortcutsrc --group services --group sysmon-orb-toggle.desktop --key _launch "Meta+F9"
    kwriteconfig6 --file kglobalshortcutsrc --group services --group workspace-orb-toggle.desktop --key _launch "Meta+F10"
fi
kbuildsycoca6 >/dev/null 2>&1 || true
sleep 1
echo
echo "Shortcuts:"
python3 "$HERE/set_shortcuts.py" sysmon-orb-toggle.desktop=Meta+F9 workspace-orb-toggle.desktop=Meta+F10 \
    | sed 's/^/  /' || true
else
    echo "Not KDE: its shortcut comes from Orb-it's Hyprland file (Orb-it, Hyprland page)."
fi

# ---- start ----------------------------------------------------------------------
setsid -f "$HERE/start-workspace-orb.sh" >/dev/null 2>&1
echo
echo "Workspace orb installed and running (top centre)."
echo "  Meta+F10: workspace previews    Meta+F9: system orb"
if orbit_kde; then
echo "If a shortcut above says 'pending', it starts working after you log out and back in."
echo "If one says 'failed', set it in System Settings → Keyboard → Shortcuts:"
echo "  'Toggle Workspace Orb' → Meta+F10, 'Toggle System Orb' → Meta+F9."
fi
