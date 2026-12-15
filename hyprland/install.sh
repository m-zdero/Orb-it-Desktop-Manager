#!/usr/bin/env bash
# Orb-it on Hyprland: checks what the Hyprland parts need, then adds Orb-it's file to your Hyprland config
# (one line at the end; a copy of your config is kept beside it first). Safe to run again.
#   --yes   take the suggested answer to every question
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
C="$(dirname "$HERE")"
YES=0; [ "${1:-}" = "--yes" ] && YES=1
ask() { local a; if [ "$YES" = 1 ] || [ ! -t 0 ]; then [ "${2:-y}" = y ]; return; fi
        if [ "${2:-y}" = y ]; then read -r -p "$1 [Y/n] " a; [[ ! "$a" =~ ^[Nn] ]]; else read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy] ]]; fi; }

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

if [ -z "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
    echo "This isn't a Hyprland session: run this again from Hyprland to add Orb-it to its config."
    echo "(The packages can be checked from anywhere: carrying on with that.)"
fi

for _cd in "$HERE/../orbs/common/check_deps.sh" "${CUSTOMIZATIONS:-/customizations}/orbs/common/check_deps.sh"; do
    [ -f "$_cd" ] && { . "$_cd"; break; }        # (dnf or pacman; KDE-only needs left out elsewhere)
done
type orbit_kde >/dev/null 2>&1 || orbit_kde() { [ -z "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; }
check_deps \
    'required|cmd:hyprctl|hyprland|Hyprland itself' \
    'required|py:import gi; gi.require_version("GtkLayerShell", "0.1")|gtk-layer-shell|gtk-layer-shell (the orbs sit on the screen edges with it)' \
    'optional|cmd:waybar|waybar|Waybar, the status bar (and the tray the Time orb shows)' \
    'optional|cmd:nwg-dock-hyprland|nwg-dock-hyprland|nwg-dock-hyprland, the dock (Fedora: the solopasha/hyprland COPR has it)' \
    'optional|cmd:nwg-drawer|nwg-drawer|nwg-drawer, the app grid behind the dock'"'"'s apps button' \
    'optional|cmd:brightnessctl|brightnessctl|brightnessctl, for the Time orb'"'"'s brightness slider' \
    'optional|cmd:grim|grim|grim, for Mission Control'"'"'s "screenshot"' \
    'optional|cmd:slurp|slurp|slurp, to pick the area for "snip"' \
    'optional|cmd:wl-copy|wl-clipboard|wl-clipboard, so screenshots land on the clipboard too' \
    'optional|cmd:cliphist|cliphist|cliphist, for Mission Control'"'"'s "clipboard history"' \
    'optional|cmd:hyprpm|hyprland-devel|hyprpm and Hyprland'"'"'s headers, to build the title bars (hyprbars)'

if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
    echo
    if ask "Add Orb-it to your Hyprland config (shortcuts, and the orbs starting at login)?"; then
        CUSTOMIZATIONS="$C" python3 - <<'PY'
import os, sys
sys.path.insert(0, os.path.join(os.environ["CUSTOMIZATIONS"], "orbs", "common"))
import hypr_setup as HS
HS.write(reload=False)
ok = HS.include()
st = HS.status()
print(("Added to " + st["config"] + ": it loads " + st["file"]) if ok else
      "No Hyprland config yet: start Hyprland once, then run this again.")
h = __import__("orb_desktop").hypr()
if ok and h is not None:
    h.ask("reload")
PY
    fi
    if command -v hyprpm >/dev/null 2>&1 && ask "Build the title bars plugin (hyprbars) now? It takes a few minutes." n; then
        bash "$HERE/titlebars.sh" install && CUSTOMIZATIONS="$C" python3 -c "
import sys; sys.path.insert(0, '$C/orbs/common'); import hypr_setup as HS; HS.save_settings(titlebars=True); HS.write()"
    fi
    "$C/orbs/orbs" start || true
    [ -x "$HERE/start-bar.sh" ] && "$HERE/start-bar.sh" || true
    [ -f "$HERE/dock.py" ] && python3 "$HERE/dock.py" start || true
fi
echo "Orb-it's Hyprland page (in Orb-it) turns the bar, the dock and the title bars on and off."
