#!/usr/bin/env bash
set -e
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
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1"); from gi.repository import GtkLayerShell|gtk-layer-shell|gtk-layer-shell (keeps the pill above windows)' \
    'optional|py:import dateutil|python3-dateutil|python3-dateutil (repeating calendar events)' \
    'optional|cmd:wpctl|wireplumber|wpctl (volume slider)' \
    'optional|cmd:bluetoothctl|bluez|bluetoothctl (Bluetooth button)' \
    'optional|cmd:nmcli|NetworkManager|nmcli (Wi-Fi button)' \
    'optional|cmd:kscreen-doctor|/usr/bin/kscreen-doctor|kscreen-doctor (display layout button)' \
    'optional|cmd:powerprofilesctl|/usr/bin/powerprofilesctl|powerprofilesctl (power profiles in the battery menu)' \
    'optional|anycmd:qdbus-qt6 qdbus6 qdbus|/usr/bin/qdbus-qt6|qdbus-qt6 (brightness, mute on-screen display)' \
    'optional|anycmd:mariadb mysql|mariadb|MariaDB client (reads your Akonadi calendars)' \
    "optional|path:$HOME/.local/share/lines-icons/glyphs.json|manual|Lines icon pack, for line icons in the pill: run install.sh from the lines-icons folder"
mkdir -p ~/.config/waybar ~/.config/autostart
# Point ~/.config/waybar/scripts at this folder. A real folder there is moved aside, never deleted.
if [ -L ~/.config/waybar/scripts ]; then
    rm ~/.config/waybar/scripts
elif [ -e ~/.config/waybar/scripts ]; then
    mv ~/.config/waybar/scripts ~/.config/waybar/scripts.bak-"$(date +%Y%m%d-%H%M%S)"
fi
ln -s "$HERE" ~/.config/waybar/scripts
chmod +x "$HERE"/*.sh "$HERE/time-orb.py"
cat << DESK > ~/.config/autostart/time-orb.desktop
[Desktop Entry]
Type=Application
Name=Time Orb
Exec=$HERE/start-time-orb.sh
X-KDE-AutostartScript=true
DESK
setsid -f "$HERE/start-time-orb.sh" >/dev/null 2>&1
