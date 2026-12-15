#!/usr/bin/env bash
# Hyprland: title bars on windows (the hyprbars plugin, through Hyprland's plugin manager hyprpm).
#   titlebars.sh install   fetch and build it once (needs Hyprland's headers; can take a few minutes)
#   titlebars.sh load      at login: load the plugins hyprpm has, then re-read the config so the bars get Orb-it's look
#   titlebars.sh off       stop loading it
set -u
command -v hyprpm >/dev/null 2>&1 || { echo "titlebars: hyprpm (Hyprland's plugin manager) is not installed" >&2; exit 1; }
case "${1:-load}" in
    install)
        hyprpm update && { hyprpm list 2>/dev/null | grep -q hyprland-plugins || hyprpm add https://github.com/hyprwm/hyprland-plugins; } \
            && hyprpm enable hyprbars && hyprpm reload -n && hyprctl reload >/dev/null ;;
    load) hyprpm reload -n >/dev/null 2>&1; sleep 0.5; hyprctl reload >/dev/null 2>&1 ;;
    off)  hyprpm disable hyprbars && hyprpm reload -n ;;
    *) echo "usage: titlebars.sh install|load|off" >&2; exit 2 ;;
esac
