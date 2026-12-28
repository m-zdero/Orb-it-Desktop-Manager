#!/usr/bin/env bash
# Super+Shift+N: every minimized window, back where it was.
exec python3 "$(dirname "$(readlink -f "$0")")/minimize.py" all
