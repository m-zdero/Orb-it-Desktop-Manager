# Shared by the part installers (sourced, not run): what a part needs, checked the same way everywhere, and
# installed with the package manager this computer has (dnf on Fedora/Nobara, pacman on Arch/CachyOS).
#
#   check_deps 'required|TEST|FEDORA-PACKAGE|what it is for' ...
#     TEST: cmd:NAME, anycmd:"A B C" (any of them), py:CODE (python3 -c CODE works), path:FILE
#     FEDORA-PACKAGE: a Fedora package name (other systems get it translated below), a file path, or "manual"
#   orbit_kde   true when the KDE-only steps (Plasma shortcuts, KWin scripts) apply to this session
#
# Outside KDE (Hyprland, or no Plasma installed at all), anything only KDE uses is left out of the check.

orbit_kde() {
    [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ] && return 1
    if [ -n "${XDG_CURRENT_DESKTOP:-}" ] && [[ "${XDG_CURRENT_DESKTOP}" != *KDE* ]]; then return 1; fi
    command -v plasmashell >/dev/null 2>&1 || command -v kwriteconfig6 >/dev/null 2>&1
}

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

# only KDE needs these: outside it they aren't asked for
_dep_kde_only() {
    case "$1" in
        *kwriteconfig*|*kreadconfig*|*qdbus*|*kscreen-doctor*|*plasma-systemmonitor*|*mariadb*) return 0 ;;
    esac
    return 1
}

_pkg_tool() {
    if command -v pacman >/dev/null 2>&1 && ! command -v dnf >/dev/null 2>&1; then echo pacman
    elif command -v dnf >/dev/null 2>&1; then echo dnf
    else echo none; fi
}

# a Fedora package name as pacman knows it ("" when it isn't in Arch's own repositories: see _aur)
_pkg_arch() {
    case "$1" in
        python3) echo python ;;
        python3-gobject) echo python-gobject ;;
        python3-cairo) echo python-cairo ;;
        python3-dateutil) echo python-dateutil ;;
        librsvg2) echo librsvg ;;
        pipewire-utils) echo pipewire ;;
        NetworkManager) echo networkmanager ;;
        bluez) echo bluez-utils ;;
        /usr/bin/powerprofilesctl) echo power-profiles-daemon ;;
        hyprland-devel) echo "hyprland cmake meson cpio pkgconf gcc" ;;
        ulauncher) echo "" ;;
        /*) echo "" ;;
        *) echo "$1" ;;
    esac
}

# in the AUR instead (an AUR helper such as paru, which CachyOS has, installs these)
_aur() {
    case "$1" in
        ulauncher) echo ulauncher ;;
    esac
}

check_deps() {
    local d level test pkg desc ok tool p a
    local -a miss_req=() miss_opt=() pkgs=() manual=() aur=()
    local kde=1
    orbit_kde || kde=0
    tool="$(_pkg_tool)"
    for d in "$@"; do
        IFS='|' read -r level test pkg desc <<<"$d"
        [ "$kde" = 0 ] && _dep_kde_only "$test" && continue
        _dep_ok "$test" && continue
        if [ "$level" = required ]; then miss_req+=("$desc"); else miss_opt+=("$desc"); fi
        if [ "$pkg" = manual ]; then
            manual+=("$desc")
            continue
        fi
        if [ "$tool" = pacman ]; then
            a="$(_aur "$pkg")"
            if [ -n "$a" ]; then
                [[ " ${aur[*]} " != *" $a "* ]] && aur+=("$a")
                continue
            fi
            p="$(_pkg_arch "$pkg")"
            [ -z "$p" ] && { manual+=("$desc"); continue; }
        else
            p="$pkg"
        fi
        for a in $p; do
            [[ " ${pkgs[*]} " != *" $a "* ]] && pkgs+=("$a")
        done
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
        case "$tool" in
            dnf)
                if [ -t 0 ]; then
                    read -r -p "Install ${pkgs[*]} with dnf now? [Y/n] " ans
                    if [[ ! "$ans" =~ ^[Nn] ]]; then
                        sudo dnf install -y --skip-unavailable "${pkgs[@]}" 2>/dev/null \
                            || sudo dnf install -y --skip-broken "${pkgs[@]}" \
                            || echo "dnf could not install everything; see the messages above."
                    fi
                else
                    echo "To install them: sudo dnf install ${pkgs[*]}"
                fi ;;
            pacman)
                if [ -t 0 ]; then
                    read -r -p "Install ${pkgs[*]} with pacman now? [Y/n] " ans
                    if [[ ! "$ans" =~ ^[Nn] ]]; then
                        sudo pacman -S --needed --noconfirm "${pkgs[@]}" \
                            || echo "pacman could not install everything; see the messages above."
                    fi
                else
                    echo "To install them: sudo pacman -S --needed ${pkgs[*]}"
                fi ;;
            *)
                echo "Install these with your package manager: ${pkgs[*]}" ;;
        esac
    fi
    if [ ${#aur[@]} -gt 0 ]; then
        local helper=""
        for a in paru yay; do command -v "$a" >/dev/null 2>&1 && { helper=$a; break; }; done
        if [ -n "$helper" ] && [ -t 0 ]; then
            read -r -p "${aur[*]} is in the AUR. Install it with $helper now? [Y/n] " ans
            [[ ! "$ans" =~ ^[Nn] ]] && "$helper" -S --needed "${aur[@]}"
        else
            echo "From the AUR (with an AUR helper such as paru): ${aur[*]}"
        fi
    fi
    if [ ${#manual[@]} -gt 0 ]; then
        echo "Install these by hand:"
        printf '  - %s\n' "${manual[@]}"
    fi

    local -a still=()
    for d in "$@"; do
        IFS='|' read -r level test pkg desc <<<"$d"
        [ "$level" = required ] || continue
        [ "$kde" = 0 ] && _dep_kde_only "$test" && continue
        _dep_ok "$test" || still+=("$desc")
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
