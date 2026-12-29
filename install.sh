#!/usr/bin/env bash
# Install Orb-it: Desktop Manager for the current user.
#
#   git clone https://github.com/m-zdero/Orb-it-Desktop-Manager
#   cd Orb-it-Desktop-Manager && ./install.sh
#
# Puts everything in /customizations (the orbs look for themselves there; it asks for your password once to
# make that folder yours), then runs each part's own installer, which checks what it needs and offers to
# install missing packages with dnf. Safe to run again: to update, git pull, then ./install.sh again.
# Options: --yes (take the suggested answer to every question), --no-dock, --keep-icons.
set -euo pipefail
SRC="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
C="/customizations"
YES=0; DOCK=ask; ICONS=ask
for a in "$@"; do
    case "$a" in
        --yes) YES=1 ;;
        --no-dock) DOCK=no ;;
        --keep-icons) ICONS=no ;;
        -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $a (./install.sh --help)"; exit 1 ;;
    esac
done
ask() {   # ask "question" y|n  -> 0 for yes; the second word is the answer when you just press Enter
    local def="${2:-y}" a
    if [ "$YES" = 1 ] || [ ! -t 0 ]; then [ "$def" = y ]; return; fi
    if [ "$def" = y ]; then read -r -p "$1 [Y/n] " a; [[ ! "$a" =~ ^[Nn] ]]
    else read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy] ]]; fi
}
step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
FAILED=()
part() {  # part "Name" command...  -> runs one part's installer; if it stops, says so and goes on
    local name="$1"; shift
    if ! "$@"; then
        echo "!! $name didn't finish. To try again later: $*"
        FAILED+=("$name: $*")
    fi
}
PARTS=(orbs inbox-orb system-orb workspace-orb time-orb focus-orb orb-it lines-icons mission-control
       launchpad-dock fancytasksng-custom-backup)

# ---- is this the right kind of desktop? -------------------------------------------------------
if [ "$(id -u)" = 0 ]; then
    echo "Run this as yourself, not as root (it asks for your password when it needs it)."; exit 1
fi
if [ "${XDG_CURRENT_DESKTOP:-}" != "KDE" ] || [ "${XDG_SESSION_TYPE:-}" != "wayland" ]; then
    echo "Orb-it is made for KDE Plasma 6 on Wayland (this session: ${XDG_CURRENT_DESKTOP:-unknown} on ${XDG_SESSION_TYPE:-unknown})."
    ask "Install anyway?" n || exit 1
fi
if command -v plasmashell >/dev/null 2>&1; then
    v="$(plasmashell --version 2>/dev/null | grep -oE '[0-9]+' | head -1 || true)"
    if [ -n "$v" ] && [ "$v" -lt 6 ]; then echo "Orb-it needs Plasma 6 (this is Plasma $v)."; exit 1; fi
fi
command -v pacman >/dev/null 2>&1 || command -v dnf >/dev/null 2>&1 || \
    echo "No pacman or dnf here: each part lists the packages it needs, for you to install by hand."

# ---- the files, into /customizations ----------------------------------------------------------
step "Files"
if [ "$SRC" != "$C" ]; then
    if [ ! -d "$C" ]; then
        echo "Making $C (your password, once, to make the folder; it will belong to you)…"
        sudo install -d -o "$(id -u)" -g "$(id -g)" -m 755 "$C"
    elif [ ! -w "$C" ]; then
        echo "$C is there but isn't yours, so nothing can be put in it."
        echo "To make it yours: sudo chown $(id -un): $C   (then run ./install.sh again)"; exit 1
    fi
    for p in "${PARTS[@]}"; do
        if [ -e "$C/$p" ] && [ ! -e "$C/orbs/orbs" ]; then
            echo "$C/$p is there already and doesn't look like Orb-it. Move it away first."; exit 1
        fi
    done
    for p in "${PARTS[@]}" setup-fancy-split-dock.sh README.md USER-GUIDE.md LICENSE CHANGES.md; do
        [ -e "$SRC/$p" ] && cp -a "$SRC/$p" "$C/"
    done
    cp -a "$SRC/install.sh" "$C/install.sh"
    mkdir -p "$C/backups"
    echo "Copied to $C."
else
    mkdir -p "$C/backups"
    echo "Already in $C."
fi

# ---- each part's own installer ----------------------------------------------------------------
step "Lines icons"
if [ "$ICONS" = no ] || ! ask "Switch your app icons to Lines (line icons that match the orbs)?"; then
    part "Lines icons" bash "$C/lines-icons/install.sh" --no-apply
else
    part "Lines icons" bash "$C/lines-icons/install.sh"
fi

step "The orbs command"
part "The orbs command" bash "$C/orbs/install.sh"
# what came from the public copy (needs git, which the orbs command offers), so updates can tell the files you
# change yourself from the ones they may replace
python3 "$C/orbs/common/orbit_update.py" record "$SRC" || echo "(Couldn't note what was installed: updates will start from what's here.)"

for o in inbox system workspace time focus; do
    step "${o^} orb"
    part "${o^} orb" bash "$C/$o-orb/install.sh"
done

step "Mission Control"
part "Mission Control" bash "$C/mission-control/install.sh"

step "Orb-it"
part "Orb-it" python3 "$C/orb-it/install-icon.py"

step "Launchpad (the dock)"
if [ "$DOCK" != no ] && [ "$(python3 "$C/launchpad-dock/dock.py" kind)" = plasma ]; then
    echo "You use the split dock in a Plasma panel: that stays as it is. Orb-it → Launchpad → Which dock switches"
    echo "to Orb-it's own, which needs no panel or widget."
elif [ "$DOCK" != no ] && ask "Turn on Launchpad's dock: your apps, either side of a rocket, at the bottom of the screen?"; then
    part "Launchpad" python3 "$C/launchpad-dock/dock.py" setup
    echo "Plasma's own panel stays: to be without it, right-click it, Enter Edit Mode, Remove Panel."
else
    echo "Skipped. Later: Orb-it → Launchpad → Show the dock"
fi

# ---- done -------------------------------------------------------------------------------------
step "Done"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo "Some parts didn't finish (the messages above say why):"
    printf '  - %s\n' "${FAILED[@]}"
    echo
fi
"$HOME/.local/bin/orbs" doctor || true
echo
echo "Open Orb-it from your app launcher (\"Orb-it\") to place the orbs, pick their shortcuts and more."
echo "Shortcuts: Meta+F8 inbox, Meta+F9 system, Meta+F10 workspace, Meta+F11 time, Meta+F12 focus."
echo "Anything looks wrong? Orb-it's Doctor, or: orbs doctor"
echo "Updates: Orb-it checks once a day and asks first (Universe-all → Updates: or automatic). Or: orbs update"
