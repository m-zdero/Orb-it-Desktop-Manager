#!/usr/bin/env python3
"""Launchpad's dock: Orb-it's own split dock (split_dock.py, beside this: your apps either side of an app grid,
following Launchpad's layout rules), or nwg-dock-hyprland if you'd rather
("kind": "nwg" in dock.json). Either is put where the Trajectory map has the dock, in Orb-it's colours.

  dock.py start     start it (if the map has a dock spot and it isn't running)
  dock.py restart   stop and start (after the map or its settings change)
  dock.py stop
  dock.py args      print the command it would run
  dock.py sync      restart it if the map or its settings changed (what Orb-it's Trajectory map calls)

Its settings are in ~/.config/orbs/dock.json ({"kind": "orbit", "size": 44, "autohide": false, "launcher": true}).
The split dock's pinned apps are in ~/.config/orbs/dock-pinned.json (right-click an app in the dock: Pin);
nwg-dock-hyprland keeps its own.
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
DEFAULTS = {"kind": "orbit", "size": 44, "autohide": False, "launcher": True}
SPLIT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "split_dock.py")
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
    if st.get("kind", "orbit") != "nwg":                  # Orb-it's split dock
        return ["python3", SPLIT, "--spot", s, "--size", str(int(st["size"])),
                "--autohide", "1" if st.get("autohide") else "0"]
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


def running():
    """{pid: command line} of either dock."""
    out = {}
    for how in (["-x", "nwg-dock-hyprla"], ["-f", "split_dock.py"]):   # (process names are cut to 15 letters)
        try:
            got = subprocess.run(["pgrep", "-u", str(os.getuid()), "-a"] + how, capture_output=True,
                                 text=True).stdout
        except OSError:
            continue
        for line in got.splitlines():
            pid, _, cmd = line.partition(" ")
            if pid.isdigit() and int(pid) != os.getpid() and "pgrep" not in cmd:
                out[int(pid)] = cmd
    return out


def pids():
    return list(running())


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
    if cmd[0] == "nwg-dock-hyprland":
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
    elif what == "sync":
        want = args()
        have = list(running().values())
        if want is None:
            print("stopped" if stop() else "off the map")
        elif have != [" ".join(want)]:
            stop()
            print(start())
        else:
            print("as it should be")
    elif what == "args":
        print(" ".join(args() or ["(off the map)"]))
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
