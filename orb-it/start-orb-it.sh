#!/bin/bash
# Open Orb-it (or bring it forward if it's already open: it runs once).
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
# On Wayland, Orb-it (and the orbs it starts) don't take a GDK_BACKEND=x11 passed on from a terminal.
if [ -n "${WAYLAND_DISPLAY:-}" ]; then unset GDK_BACKEND; fi
exec /usr/bin/python3 "$HERE/orb-it.py" "$@"
