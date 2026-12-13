#!/bin/bash
# Open Orb-it (or bring it forward if it's already open: it runs once).
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
exec /usr/bin/python3 "$HERE/orb-it.py" "$@"
