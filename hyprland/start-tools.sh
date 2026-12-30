#!/usr/bin/env bash
# Hyprland, at login: the programs you turned on in Orb-it's Hyprspace that nothing else starts (the wallpaper, the sleep
# timers, the night light); and the power mode and brightness for each kind of power, if you chose any.
# With a night light that goes by the sun, its times are moved along now and then.
C="${CUSTOMIZATIONS:-/customizations}"
T="$C/orbs/common/hypr_tools.py"
for p in $(python3 "$T" start); do
    pgrep -u "$(id -u)" -x "$p" >/dev/null 2>&1 && continue
    command -v "$p" >/dev/null 2>&1 && { setsid -f "$p" >/dev/null 2>&1; [ "$p" = hyprsunset ] && night=1; }
done
setsid -f python3 -S "$C/orbs/common/power.py" watch >/dev/null 2>&1       # (it stops by itself if there's nothing to do)
[ -n "${night:-}" ] || exit 0
while sleep 21600; do
    pgrep -u "$(id -u)" -x hyprsunset >/dev/null 2>&1 || exit 0
    python3 "$T" sun
done
