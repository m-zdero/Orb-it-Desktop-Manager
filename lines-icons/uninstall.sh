#!/usr/bin/env bash
# Remove Lines, restore original launcher icons and your previous icon theme.
set -uo pipefail
CFG="$HOME/.config/lines-icons"
PREV="$(sed -n 's/^previous *= *//p' "$CFG/config.ini" 2>/dev/null)"; PREV="${PREV:-breeze}"
systemctl --user disable --now lines-icons.path lines-icons.timer 2>/dev/null
"$HOME/.local/bin/lines-icons-update" --restore
for p in /usr/libexec/plasma-changeicons /usr/lib64/libexec/plasma-changeicons /usr/lib/libexec/plasma-changeicons; do
  [[ -x "$p" ]] && { "$p" "$PREV"; break; }
done
rm -f "$HOME/.config/systemd/user/lines-icons."{service,path,timer} "$HOME/.local/bin/lines-icons-update"
rm -rf "$HOME/.local/share/icons/Lines" "$HOME/.local/share/lines-icons"
systemctl --user daemon-reload
echo "Lines removed; icon theme restored to $PREV. (Your settings in $CFG were kept.)"
