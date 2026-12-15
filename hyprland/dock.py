#!/usr/bin/env python3
"""Hyprland: Launchpad, the dock. On KDE it's a Plasma panel (Fancy Tasks NG); here it's nwg-dock-hyprland,
put where the Trajectory map has the dock and drawn in Orb-it's colours.

  dock.py start     start it (if the map has a dock spot and it isn't running)
  dock.py restart   stop and start (after the map or its settings change)
  dock.py stop
  dock.py args      print the command it would run

Its settings are in ~/.config/orbs/dock.json ({"size": 44, "autohide": false, "launcher": true}); the apps you
pin are the dock's own (right-click an app in the dock: Pin), kept by nwg-dock-hyprland itself.
The look goes to ~/.config/nwg-dock-hyprland/orbit.css, Orb-it's own file there: a style.css of yours is left alone.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import placement as PL  # noqa: E402

HOME = os.path.expanduser("~")
CONF = os.path.join(HOME, ".config", "orbs", "dock.json")
CSS_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "nwg-dock-hyprland")
CSS_NAME = "orbit.css"
DEFAULTS = {"size": 44, "autohide": False, "launcher": True}
ALIGN = {"left": "start", "center": "center", "right": "end"}


def settings():
    try:
        with open(CONF) as f:
            d = json.load(f)
        return {**DEFAULTS, **(d if isinstance(d, dict) else {})}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def spot():
    """The dock's spot on the map ("b3"…) and the screen's name (None: every screen / the main one)."""
    d = PL.load()
    if d["mode"] == "same":
        return PL.dock_spot(d["same"]), None
    for key, lay in d["screens"].items():
        s = PL.dock_spot(lay)
        if s:
            return s, (key if "@" not in key else None)
    return None, None


def css():
    try:
        import theme as TH
        c = TH.color
    except Exception:
        def c(n):
            return {"background": "#11181c", "card": "#182127", "card_hover": "#1d2830", "text": "#e6eef3",
                    "blue": "#4fb3ff"}[n]
    return f"""/* Orb-it's look for nwg-dock-hyprland. Orb-it rewrites this file; your own style.css is yours. */
window {{ background: transparent; }}
#box {{
    background-color: {c("background")};
    border: 1px solid alpha({c("text")}, 0.10);
    border-radius: 18px;
    padding: 6px 8px;
}}
button {{ background: transparent; border: none; border-radius: 12px; padding: 4px; color: {c("text")}; }}
button:hover {{ background-color: {c("card_hover")}; }}
button:focus {{ box-shadow: inset 0 0 0 2px {c("blue")}; }}
#active {{ border-bottom: 3px solid {c("blue")}; }}
"""


def write_css():
    os.makedirs(CSS_DIR, exist_ok=True)
    p = os.path.join(CSS_DIR, CSS_NAME)
    text = css()
    try:
        if open(p).read() == text:
            return
    except OSError:
        pass
    with open(p + ".tmp", "w") as f:
        f.write(text)
    os.replace(p + ".tmp", p)


def args():
    s, screen = spot()
    if not s or s not in PL.DOCK_PLACES:
        return None
    loc, al = PL.DOCK_PLACES[s]
    st = settings()
    cmd = ["nwg-dock-hyprland", "-p", loc, "-a", ALIGN.get(al, "center"), "-i", str(int(st["size"])),
           "-s", CSS_NAME, "-mb", "6", "-mt", "6", "-ml", "6", "-mr", "6"]
    cmd += ["-d"] if st.get("autohide") else ["-r", "-x"]
    if not st.get("launcher"):
        cmd.append("-nolauncher")
    elif shutil.which("nwg-drawer"):
        cmd += ["-c", "nwg-drawer"]
    else:
        cmd += ["-c", os.path.join(C, "hyprland", "toggle-mission-control.sh")]
    if screen:
        cmd += ["-o", screen]
    return cmd


def pids():
    try:
        out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "nwg-dock-hyprla"], capture_output=True,
                             text=True).stdout                     # (process names are cut to 15 letters)
    except OSError:
        return []
    return [int(p) for p in out.split()]


def stop():
    ps = pids()
    for p in ps:
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass
    for _ in range(20):
        if not pids():
            break
        time.sleep(0.1)
    return bool(ps)


def start():
    if pids():
        return "running"
    cmd = args()
    if cmd is None:
        return "off the map"
    if not shutil.which(cmd[0]):
        return "nwg-dock-hyprland is not installed"
    write_css()
    subprocess.Popen(["setsid", "-f"] + cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL)
    return "started"


def main(argv):
    what = argv[0] if argv else "start"
    if what == "start":
        print(start())
    elif what == "restart":
        stop()
        print(start())
    elif what == "stop":
        print("stopped" if stop() else "was not running")
    elif what == "args":
        print(" ".join(args() or ["(off the map)"]))
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
