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

# (the watcher for new apps; if your session has no systemd user manager, Lines still works: run lines-icons-update)
if ! { systemctl --user daemon-reload && systemctl --user enable --now lines-icons.path lines-icons.timer; } 2>/dev/null; then
  echo "Couldn't start the watcher for new apps (no systemd user session?): run lines-icons-update after installing apps."
fi

if (( APPLY )); then
  for p in /usr/libexec/plasma-changeicons /usr/lib64/libexec/plasma-changeicons /usr/lib/libexec/plasma-changeicons "$(command -v plasma-changeicons || true)"; do
    [[ -x "$p" ]] && { "$p" Lines; APPLIED=1; break; }
  done
  if [[ -z "${APPLIED:-}" ]] && command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kdeglobals --group Icons --key Theme Lines 2>/dev/null || true
    echo "Set icon theme to Lines (log out/in if icons don't refresh)."
  elif [[ -z "${APPLIED:-}" ]]; then
    # outside KDE: GTK apps read it from gsettings and settings.ini; Qt apps from qt6ct/qt5ct when they use them
    command -v gsettings >/dev/null 2>&1 && gsettings set org.gnome.desktop.interface icon-theme Lines 2>/dev/null || true
    for g in gtk-3.0 gtk-4.0; do
      ini="$HOME/.config/$g/settings.ini"; mkdir -p "$(dirname "$ini")"
      if [[ -f "$ini" ]] && grep -q '^gtk-icon-theme-name' "$ini"; then
        sed -i 's/^gtk-icon-theme-name=.*/gtk-icon-theme-name=Lines/' "$ini"
      elif [[ -f "$ini" ]] && grep -q '^\[Settings\]' "$ini"; then
        sed -i '/^\[Settings\]/a gtk-icon-theme-name=Lines' "$ini"
      else
        printf '[Settings]\ngtk-icon-theme-name=Lines\n' >> "$ini"
      fi
    done
    for q in qt6ct qt5ct; do
      conf="$HOME/.config/$q/$q.conf"
      [[ -f "$conf" ]] && sed -i 's/^icon_theme=.*/icon_theme=Lines/' "$conf"
    done
    echo "Set icon theme to Lines for GTK apps (and Qt apps that use qt6ct/qt5ct)."
  fi
fi
# the launchers only take Lines' icon names while Lines is the icon theme: now that it is, once more
(( APPLY )) && "$BIN/lines-icons-update" >/dev/null || true
echo "Done. Lines is installed and watching for new apps."
