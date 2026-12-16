#!/usr/bin/env python3
"""Hyprland, for the whole session: the bars you turned off for the orbs (Orb-it, Universe-all → Hyprland) stay
off. Each is hidden at login, and again whenever its shell puts it back: a bar shell that starts after this one,
reloads its settings, or makes its bars afresh when a screen changes, shows them again by itself. So this listens
to Hyprland and hides a bar of yours as soon as it appears. Their own settings aren't touched.

What it did goes in ~/.local/state/orbs/login.log (bar names and times only)."""
import fcntl
import os
import sys
import time

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
from gi.repository import GLib  # noqa: E402
import hypr_setup as HS  # noqa: E402
import orb_desktop as DT  # noqa: E402

LOG = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "orbs", "login.log")
LOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "orbit-bar-watch.lock")


def log(*parts):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > 100000:
            os.replace(LOG, LOG + ".old")
        with open(LOG, "a") as f:
            f.write(time.strftime("%F %T ") + " ".join(str(p) for p in parts) + "\n")
    except OSError:
        pass


pending = {}


def hide(key, why):
    pending.pop(key, None)
    if key in HS.hidden_bars():
        log("bars:", key, "hidden" if HS.hide_bar(key) else "couldn't be hidden", f"({why})")
    return False


def soon(key, why, ms):
    if key not in pending:
        pending[key] = GLib.timeout_add(ms, hide, key, why)


def event(ev, data):
    if ev == "openlayer":
        k = HS._known(data.strip())
        if k and k[0] in HS.hidden_bars():
            soon(k[0], "it appeared", 400)
    elif ev in ("configreloaded", "monitoradded", "monitoraddedv2"):
        for key in HS.hidden_bars():
            soon(key, ev, 1500)


def main():
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # (one for the session)
    except OSError:
        return 0
    h = DT.hypr()
    if h is None:
        log("bars: Hyprland isn't answering: nothing hidden")
        return 1
    if not HS.hidden_bars():
        return 0
    log("bars: watching for", ", ".join(HS.hidden_bars()))
    for s in (1, 3, 6, 10, 20):                            # (a shell still starting: once it's up)
        for key in HS.hidden_bars():
            GLib.timeout_add_seconds(s, hide, key, f"login +{s}s")
    h.listen(event)
    sig_dir = os.path.dirname(h.event_path)

    def still_here():                                     # Hyprland gone (logged out): stop
        if not os.path.isdir(sig_dir):
            loop.quit()
            return False
        return True
    GLib.timeout_add_seconds(10, still_here)
    loop = GLib.MainLoop()
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
