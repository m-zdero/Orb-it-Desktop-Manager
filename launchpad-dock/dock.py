#!/usr/bin/env python3
"""Launchpad's dock on KDE: Orb-it's own (split_dock.py, beside this), or the one in a Plasma panel (Fancy Tasks NG,
if you set that up before and haven't switched).

  dock.py start | stop | restart
  dock.py sync      restart it if the Trajectory map or its settings changed
  dock.py setup     use Orb-it's own dock: it starts now and at each login, with its shortcut
  dock.py off       don't use it: stopped, not started at login, its shortcut let go (its settings are kept)
  dock.py kind      which one is used: orbit or plasma

Its settings are in ~/.config/orbs/dock.json ({"kind": "orbit", "size": 44, "autohide": false}), its pinned apps in
~/.config/orbs/dock-pinned.json, and its layout rules in ~/.config/orbs/dock-rules.json (Orb-it → Launchpad)."""
import importlib.machinery
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
C = os.environ.get("CUSTOMIZATIONS") or os.path.dirname(HERE)
if os.path.join(C, "orbs", "common") not in sys.path:
    sys.path.insert(0, os.path.join(C, "orbs", "common"))
import placement as PL  # noqa: E402

HOME = os.path.expanduser("~")
CFG = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
CONF = os.path.join(CFG, "orbs", "dock.json")
AUTO = os.path.join(HOME, ".config", "autostart", "orbs-launchpad-dock.desktop")      # (beside the orbs' own)
WIDGET = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "plasma", "plasmoids",
                      "io.github.daydve.fancytasksng", "contents", "config", "main.xml")
DEFAULTS = {"size": 44, "autohide": False}
SPLIT = os.path.join(HERE, "split_dock.py")


def settings():
    try:
        with open(CONF) as f:
            d = json.load(f)
        return {**DEFAULTS, **(d if isinstance(d, dict) else {})}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(**new):
    d = {**settings(), **new}
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    with open(CONF + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(CONF + ".tmp", CONF)


def kind():
    """"orbit" or "plasma": the one you chose; never chosen: Plasma's if the split dock is set up there, else ours."""
    k = settings().get("kind")
    if k in ("orbit", "plasma"):
        return k
    try:
        with open(WIDGET, encoding="utf-8") as f:
            return "plasma" if "splitRules" in f.read() else "orbit"
    except OSError:
        return "orbit"


def is_on():
    """Orb-it's dock is the one used, and starts at login."""
    return kind() == "orbit" and os.path.exists(AUTO)


def spot():
    """The dock's spot on the map ("b3"…) and its screen (None: the main one)."""
    d = PL.load()
    if d["mode"] == "same":
        return PL.dock_spot(d["same"]), None
    for key, lay in d["screens"].items():
        s = PL.dock_spot(lay)
        if s:
            return s, key
    return None, None


def args():
    s, screen = spot()
    if not s or s not in PL.DOCK_PLACES or kind() != "orbit":
        return None
    st = settings()
    size = st["size"] if isinstance(st.get("size"), int) else DEFAULTS["size"]
    return ["python3", SPLIT, "--spot", s, "--size", str(size), "--autohide", "1" if st.get("autohide") else "0"] + \
        (["--screen", screen] if screen else [])


def running():
    """{pid: command line} of the dock."""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != os.getuid():
                continue
            with open(f"/proc/{d}/cmdline", "rb") as f:
                a = [x.decode("utf-8", "replace") for x in f.read().split(b"\0")[:-1]]
        except OSError:
            continue
        if len(a) > 1 and os.path.basename(a[0]).startswith("python3") and a[1].endswith("launchpad-dock/split_dock.py") \
                and PL._own_session(d):
            out[int(d)] = a[1:]
    return out


def pids():
    return list(running())


def stop():
    ps = pids()
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in pids():
            try:
                os.kill(p, sig)
            except OSError:
                pass
        for _ in range(40):
            if not pids():
                return bool(ps)
            time.sleep(0.1)
    return bool(ps)


def start():
    if kind() != "orbit":
        return "the dock in Plasma's panel is used"
    if pids():
        return "running"
    cmd = args()
    if cmd is None:
        return "off the map"
    subprocess.Popen(["setsid", "-f"] + cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL)
    for _ in range(30):                                    # (so whoever asks next sees it running)
        if pids():
            break
        time.sleep(0.05)
    return "started"


def sync():
    want, have = args(), list(running().values())
    if want is None:
        return "stopped" if stop() else "off the map"
    if have != [want[1:]]:
        stop()
        return start()
    return "as it should be"


def orbs():
    """The orbs command, for its shortcuts."""
    loader = importlib.machinery.SourceFileLoader("orbs_cli", os.path.join(C, "orbs", "orbs"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("orbs_cli", loader))
    sys.dont_write_bytecode = True
    loader.exec_module(m)
    return m


def setup():
    """Orb-it's dock from now on. (ok, what to know about its shortcut)."""
    save(kind="orbit")
    os.makedirs(os.path.dirname(AUTO), exist_ok=True)
    with open(AUTO, "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName=Launchpad Dock\nExec={os.path.join(HERE, 'start-dock.sh')}\n"
                "X-KDE-AutostartScript=true\n")
    try:
        O = orbs()
        ok, note = O.set_shortcut("dock", O.shortcut_for("dock"))
    except Exception as e:                                  # (the dock works without it)
        ok, note = False, f"its shortcut couldn't be set ({e})"
    start()
    return ok, note


def off():
    stop()
    try:
        os.remove(AUTO)
    except OSError:
        pass
    try:
        orbs().drop_shortcut("dock")
    except Exception:
        pass


def main(argv):
    what = argv[0] if argv else "start"
    if what == "start":
        print(start())
    elif what == "stop":
        print("stopped" if stop() else "was not running")
    elif what == "restart":
        stop()
        print(start())
    elif what == "sync":
        print(sync())
    elif what == "kind":
        print(kind())
    elif what == "setup":
        print("Launchpad's dock is on. " + setup()[1])
    elif what == "off":
        off()
        print("Launchpad's dock is off")
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
