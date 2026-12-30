#!/usr/bin/env bash
# Hyprland: Mission Control's session and tool words (and the Time orb's settings buttons).
#   session.sh logout | reboot | shutdown | lock | screenshot [region|full|window] | clipboard | apps | config
#              settings audio|network|bluetooth|display
set -u
has() { command -v "$1" >/dev/null 2>&1; }
say() { has notify-send && notify-send -a "Mission Control" "$1" "${2:-}"; }
hy_exit() {    # Hyprland 0.55+ with a Lua config takes Lua; older ones, or hyprland.conf, the old words
    hyprctl dispatch 'hl.dsp.exit()' 2>/dev/null | grep -qi '^ok' || hyprctl dispatch exit >/dev/null 2>&1
}
case "${1:-}" in
    logout)   hy_exit ;;
    reboot)   systemctl reboot ;;
    shutdown) systemctl poweroff ;;
    lock)     if has hyprlock; then
                  python3 "${CUSTOMIZATIONS:-/customizations}/orbs/common/hypr_tools.py" lock-file 2>/dev/null   # (without its file it doesn't lock)
                  pidof hyprlock >/dev/null || setsid -f hyprlock >/dev/null 2>&1
              else
                  for l in swaylock gtklock; do has "$l" && { setsid -f "$l" >/dev/null 2>&1; exit; }; done
                  loginctl lock-session
                  pidof hypridle swayidle noctalia >/dev/null 2>&1 || say "Nothing to lock the screen with" "Add one in Orb-it: Hyprspace, Startup"
              fi ;;
    screenshot)
        how="${2:-region}"
        if has hyprshot; then
            case "$how" in full) hyprshot -m output ;; window) hyprshot -m window ;; *) hyprshot -m region ;; esac
        elif has grim; then
            dir="$(xdg-user-dir PICTURES 2>/dev/null || echo "$HOME/Pictures")/Screenshots"; mkdir -p "$dir"
            f="$dir/Screenshot_$(date +%Y%m%d_%H%M%S).png"
            case "$how" in
                full) grim "$f" ;;
                *)    if has slurp; then g="$(slurp)" || exit 0; grim -g "$g" "$f"; else grim "$f"; fi ;;
            esac
            has wl-copy && wl-copy < "$f"
            say "Screenshot saved" "$f"
        else
            say "No screenshot tool" "Install hyprshot, or grim and slurp"
        fi ;;
    clipboard)
        if has cliphist; then
            pick=""
            for m in fuzzel wofi rofi; do has "$m" && { pick=$m; break; }; done
            case "$pick" in
                fuzzel) cliphist list | fuzzel --dmenu | cliphist decode | wl-copy ;;
                wofi)   cliphist list | wofi --dmenu | cliphist decode | wl-copy ;;
                rofi)   cliphist list | rofi -dmenu | cliphist decode | wl-copy ;;
                *)      say "Clipboard history needs a picker" "Install fuzzel, wofi or rofi" ;;
            esac
        elif has nwg-clipman; then nwg-clipman
        else say "No clipboard history" "Install cliphist (and start it: wl-paste --watch cliphist store)"
        fi ;;
    apps)
        if has nwg-drawer; then nwg-drawer
        elif has fuzzel; then fuzzel
        elif has wofi; then wofi --show drun
        elif has rofi; then rofi -show drun
        else say "No app grid installed" "Install nwg-drawer, or type an app's name in Mission Control"
        fi ;;
    settings)      # audio | network | bluetooth | display: the app that does that job
        case "${2:-}" in
            audio)     apps="pavucontrol pwvucontrol" ;;
            network)   apps="nm-connection-editor" ;;
            bluetooth) apps="blueman-manager overskride blueberry" ;;
            display)   apps="nwg-displays wdisplays" ;;
            *)         apps="" ;;
        esac
        for a in $apps; do has "$a" && { exec "$a"; }; done
        say "No settings app for ${2:-that}" "Install one of: ${apps:-pavucontrol, nm-connection-editor, blueman, nwg-displays}" ;;
    config)
        d="${XDG_CONFIG_HOME:-$HOME/.config}/hypr"
        f="$d/hyprland.lua"; [ -f "$f" ] || f="$d/hyprland.conf"
        xdg-open "$f" ;;
    *) echo "usage: session.sh logout|reboot|shutdown|lock|screenshot [region|full|window]|clipboard|apps|config" >&2; exit 2 ;;
esac
