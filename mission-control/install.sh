#!/usr/bin/env bash
# Install Mission Control: the one box that does the thing, in a launcher window from Ulauncher 5. Checks what it
# needs, links its commands into ~/.local/bin, starts it at login and now. Its shortcut is picked in Orb-it
# (Mission Control: click the shortcut at the top). Safe to run again; anything of yours it would replace is kept
# beside it as NAME.before-orbit.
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
    'required|cmd:ulauncher|ulauncher|Ulauncher 5 (the Mission Control window)' \
    'required|py:import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk|gtk3|GTK 3 for Python' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (opens it at its spot on the Trajectory map)' \
    'optional|anycmd:kwriteconfig6 kwriteconfig5|kf6-kconfig|kwriteconfig6 (saves its shortcut)' \
    'optional|anycmd:qdbus-qt6 qdbus6 qdbus|qt6-qttools|qdbus (opens the app launcher for "apps")' \
    'optional|cmd:notify-send|libnotify|notify-send (its notifications)' \
    'optional|cmd:ghostty|ghostty|Ghostty (where $ commands run; another terminal can be set up by hand)'

keep() {                                     # what's there and isn't ours: kept beside, never deleted
    local p="$1"
    if [ -e "$p" ] && [ ! -L "$p" ]; then mv "$p" "$p.before-orbit" && echo "  kept your $p as $p.before-orbit"; fi
}

BIN="$HOME/.local/bin"
mkdir -p "$BIN"
for b in mission-control mission_control_math.py ulauncher-clean open-dashboard backup-launcher; do
    keep "$BIN/$b"
    ln -sfn "$HERE/$b" "$BIN/$b"
done
chmod +x "$HERE/mission-control" "$HERE/ulauncher-clean" "$HERE/open-dashboard" "$HERE/backup-launcher" \
    "$HERE/keep-in-front"
echo "Commands in $BIN: mission-control, ulauncher-clean, open-dashboard, backup-launcher"

AUTO="$HOME/.config/autostart/ulauncher.desktop"
mkdir -p "$(dirname "$AUTO")"
if ! grep -q "ulauncher-clean" "$AUTO" 2>/dev/null; then
    keep "$AUTO"
    cat > "$AUTO" <<EOF
[Desktop Entry]
Name=Ulauncher
Comment=Mission Control (Orb-it)
Exec=$BIN/ulauncher-clean --hide-window
Icon=ulauncher
Type=Application
X-GNOME-Autostart-enabled=true
EOF
fi
echo "Starts at login: $AUTO"

pkill -f 'ulauncher\.main' 2>/dev/null || true
if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
    setsid -f "$BIN/ulauncher-clean" --hide-window >/dev/null 2>&1 && echo "Mission Control is running"
fi
echo
echo "Mission Control is installed. Pick its shortcut in Orb-it: Mission Control, click the shortcut at the top."
