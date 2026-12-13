#!/usr/bin/env bash
# Install the Lines icon theme + auto-updater for the current user.
#   ./install.sh            install, generate icons, switch Plasma to Lines
#   ./install.sh --no-apply install and generate, but keep your current icon theme
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APPLY=1; [[ "${1:-}" == "--no-apply" ]] && APPLY=0

BIN="$HOME/.local/bin"; SHARE="$HOME/.local/share/lines-icons"
CFG="$HOME/.config/lines-icons"; UNITS="$HOME/.config/systemd/user"
mkdir -p "$BIN" "$SHARE" "$CFG" "$UNITS"

install -m 755 "$HERE/bin/lines-icons-update" "$BIN/"
install -m 644 "$HERE/share/"* "$SHARE/"
install -m 644 "$HERE/systemd/"* "$UNITS/"

# Remember the theme you use now; Lines inherits from it so only app icons change.
read_cfg() { for k in kreadconfig6 kreadconfig5; do command -v $k >/dev/null && { $k "$@"; return; }; done; }
CURRENT="$(read_cfg --file kdeglobals --group Icons --key Theme || true)"
[[ -z "$CURRENT" || "$CURRENT" == "Lines" ]] && CURRENT="$(sed -n 's/^previous *= *//p' "$CFG/config.ini" 2>/dev/null || true)"
[[ -z "$CURRENT" ]] && CURRENT="breeze"

if [[ ! -f "$CFG/config.ini" ]]; then
cat > "$CFG/config.ini" <<CONF
[style]
# Line colour (Plasma recolours to your colour scheme automatically) and stroke width
color = #e8e8ec
stroke = 1.75

[theme]
inherits = $CURRENT,breeze,hicolor
previous = $CURRENT

[skip]
# launchers (desktop file ids, wildcards ok) that should keep their own icon
patterns = taskbar-spacer-*
CONF
fi
[[ -f "$CFG/map.tsv" ]] || printf '# Your overrides: <desktop id or icon name><TAB><lucide icon name | monogram>\n# e.g.\n# org.kde.konsole.desktop\tsquare-terminal\n' > "$CFG/map.tsv"

"$BIN/lines-icons-update"

systemctl --user daemon-reload
systemctl --user enable --now lines-icons.path lines-icons.timer

if (( APPLY )); then
  for p in /usr/libexec/plasma-changeicons /usr/lib64/libexec/plasma-changeicons /usr/lib/libexec/plasma-changeicons "$(command -v plasma-changeicons || true)"; do
    [[ -x "$p" ]] && { "$p" Lines; APPLIED=1; break; }
  done
  if [[ -z "${APPLIED:-}" ]]; then
    kwriteconfig6 --file kdeglobals --group Icons --key Theme Lines 2>/dev/null || true
    echo "Set icon theme to Lines (log out/in if icons don't refresh)."
  fi
fi
# the launchers only take Lines' icon names while Lines is the icon theme: now that it is, once more
(( APPLY )) && "$BIN/lines-icons-update" >/dev/null || true
echo "Done. Lines is installed and watching for new apps."
