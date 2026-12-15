#!/usr/bin/env bash
# Remove Lines, restore original launcher icons and your previous icon theme.
set -uo pipefail
CFG="$HOME/.config/lines-icons"
PREV="$(sed -n 's/^previous *= *//p' "$CFG/config.ini" 2>/dev/null)"; PREV="${PREV:-Adwaita}"
systemctl --user disable --now lines-icons.path lines-icons.timer 2>/dev/null
"$HOME/.local/bin/lines-icons-update" --restore
command -v gsettings >/dev/null 2>&1 && gsettings set org.gnome.desktop.interface icon-theme "$PREV" 2>/dev/null
for g in gtk-3.0 gtk-4.0; do
  ini="$HOME/.config/$g/settings.ini"
  [[ -f "$ini" ]] && sed -i "s/^gtk-icon-theme-name=Lines\$/gtk-icon-theme-name=$PREV/" "$ini"
done
for q in qt6ct qt5ct; do
  conf="$HOME/.config/$q/$q.conf"
  [[ -f "$conf" ]] && sed -i "s/^icon_theme=Lines\$/icon_theme=$PREV/" "$conf"
done
rm -f "$HOME/.config/systemd/user/lines-icons."{service,path,timer} "$HOME/.local/bin/lines-icons-update"
rm -rf "$HOME/.local/share/icons/Lines" "$HOME/.local/share/lines-icons"
systemctl --user daemon-reload
echo "Lines removed; icon theme restored to $PREV. (Your settings in $CFG were kept.)"
