#!/usr/bin/env python3
"""Plugged in (ac), on battery (battery), or on battery and low (low: under the Time orb's "Battery low"), and what goes with
each. The timers Orb-it writes for hypridle ask this, and it looks after the power mode and the brightness you chose for each
in Orb-it's Hyprspace, Startup.

  power.py now                     ac, battery or low
  power.py on battery low for 300  says yes (0) if it's one of these. If it only became that after the time was up, the time
                                   starts over: unplugging it doesn't put it to sleep at once
  power.py when battery low for 300 [dim] 'COMMAND'   for a hypridle that can't ask (before 0.1.8): waits for that itself, until:
  power.py back [undim] ['COMMAND']                   …you're back
  power.py dim 'COMMAND'           dims the screen, once, until:
  power.py undim 'COMMAND'         …puts it back
  power.py fits                    the power mode and brightness for how it is now, if that changed
  power.py watch                   the same, whenever it changes"""
import fcntl
import glob
import json
import os
import select
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state"), "orbs")
RUN = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/orbs-{os.getuid()}", "orbs-power")
SUPPLY = os.environ.get("ORBS_POWER_SUPPLY") or "/sys/class/power_supply"
CHOSEN = os.path.join(CONF, "orbs", "hyprspace.json")      # "power": {"low": {"mode": "power-saver", "bright": 30}, …}
STATES = ("ac", "battery", "low")
MODES = (("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"), ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"))


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _json(path):
    try:
        d = json.loads(_text(path) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _put(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(path + ".tmp", path)


def _run(*cmd):
    """What it said, or None."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


# ------------------------------------------------------------------ how it is now
def batteries():
    """The computer's own (not a mouse's)."""
    return sorted(os.path.dirname(p) for p in glob.glob(f"{SUPPLY}/*/type")
                  if _text(p).strip() == "Battery" and _text(os.path.join(os.path.dirname(p), "scope")).strip() != "Device")


def low_at():
    """The Time orb's "Battery low", in percent."""
    n = _json(os.path.join(CONF, "time-orb", "settings.json")).get("battery_low")
    return n if isinstance(n, int) and not isinstance(n, bool) else 25


def now():
    bats = batteries()
    if not bats:
        return "ac"
    chargers = [os.path.dirname(p) for p in glob.glob(f"{SUPPLY}/*/online")]
    kinds = {c: _text(c + "/type").strip() for c in chargers}
    if any(kinds[c] in ("Mains", "USB") and _text(c + "/online").strip() not in ("", "0") for c in chargers):
        return "ac"                                        # (holding at its charge limit too, or on a charger too weak to fill it)
    if "Mains" not in kinds.values() and "Discharging" not in [_text(b + "/status").strip() for b in bats]:
        return "ac"                                        # (nothing here says whether the charger's in)
    try:
        return "low" if int(_text(bats[0] + "/capacity")) < low_at() else "battery"
    except ValueError:
        return "battery"


def on(states, secs):
    """The time only runs while the computer's awake (a monotonic clock), as the timers' does."""
    note = os.path.join(RUN, "not-" + "-".join(states) + f"-{secs}")
    t = time.monotonic()
    if now() not in states:
        os.makedirs(RUN, exist_ok=True)
        with open(note, "w") as f:
            f.write(str(t))
        return False
    try:
        return t - float(_text(note) or -1e9) >= secs - 1
    except ValueError:
        return True


BACK = os.path.join(RUN, "back")


def when(states, secs, do):
    t = time.monotonic()
    while not on(states, secs):
        time.sleep(float(os.environ.get("ORBS_POWER_ASK") or 30))
        if float(_text(BACK) or 0) > t or _run("pgrep", "-u", str(os.getuid()), "-x", "hypridle") is None:
            return                                         # (you're back; or nobody would say so)
    do()


def back():
    os.makedirs(RUN, exist_ok=True)
    with open(BACK, "w") as f:
        f.write(str(time.monotonic()))


# ------------------------------------------------------------------ dimming
DIMMED = os.path.join(RUN, "dimmed")


def dim(cmd):
    """Once: a second timer that dims it again would have the dimmed brightness put back."""
    os.makedirs(RUN, exist_ok=True)
    try:
        os.mkdir(DIMMED)
    except FileExistsError:
        return
    subprocess.run(["/bin/sh", "-c", cmd])


def undim(cmd):
    try:
        os.rename(DIMMED, DIMMED + "-was")                 # (each timer that dims it puts it back: the first one does)
    except OSError:
        return
    subprocess.run(["/bin/sh", "-c", cmd])
    os.rmdir(DIMMED + "-was")
    fits()                                                 # (the battery went low, or the charger came, while it was dim)


# ------------------------------------------------------------------ the power mode and the brightness
def chosen():
    """{state: {"mode": …, "bright": …}}: only what you chose."""
    d = _json(CHOSEN).get("power")
    out = {s: {k: v for k, v in d[s].items() if v} for s in STATES if isinstance(d.get(s), dict)} if isinstance(d, dict) else {}
    return {s: v for s, v in out.items() if v}


def _modes_at():
    for svc, path in MODES:
        got = _run("busctl", "--system", "--json=short", "get-property", svc, path, svc, "ActiveProfile")
        if got:
            return svc, path, got
    return None


def mode(new=None):
    """The power mode in use; or changes it."""
    at = _modes_at()
    if not at:
        return None
    if new is None:
        return json.loads(at[2]).get("data")
    _run("busctl", "--system", "set-property", at[0], at[1], at[0], "ActiveProfile", "s", new)


def modes():
    """The ones this computer has."""
    at = _modes_at()
    got = _run("busctl", "--system", "--json=short", "get-property", at[0], at[1], at[0], "Profiles") if at else None
    try:
        names = [p.get("Profile", {}).get("data") for p in json.loads(got)["data"]] if got else []
    except (ValueError, KeyError, AttributeError, TypeError):
        names = []
    return [n for n in ("power-saver", "balanced", "performance") if n in names]


def bright(new=None):
    """The laptop screen's brightness in percent; or changes it."""
    if not shutil.which("brightnessctl"):
        return None
    if new is None:
        got = (_run("brightnessctl", "-c", "backlight", "-m", "info") or "").split("\n")[0].split(",")
        return round(100 * int(got[2]) / int(got[4])) if len(got) > 4 and got[4] != "0" else None
    _run("brightnessctl", "-q", "-c", "backlight", "set", f"{int(new)}%")


def fits():
    """When it goes from one to another (or you chose something else): what you chose for this one, or, where you left that
    open, what it was before the last change, unless you've changed it yourself since."""
    os.makedirs(STATE, exist_ok=True)
    path = os.path.join(STATE, "power.json")
    with open(os.path.join(STATE, "power.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        was, at, all_ = _json(path), now(), chosen()
        new = dict(was)
        for what, get in (("mode", mode), ("bright", bright)):
            if what == "bright" and (os.path.isdir(DIMMED) or os.path.isdir(DIMMED + "-was")):
                continue                                   # (after it's put back)
            want, before = all_.get(at, {}).get(what), was.get(what) or {}
            if before.get("at") == at and before.get("want") == want:
                continue
            is_ = get() if want or "set" in before else None
            mine = "set" in before and is_ is not None and _near(is_, before["set"])
            new[what] = {"at": at, "want": want}
            if is_ is None:
                continue
            if want:
                more = what == "bright" and before.get("at") in STATES and STATES.index(at) > STATES.index(before["at"]) and is_ < want
                new[what].update(old=before["old"] if mine else is_, set=is_ if more else want)
                if not more and not _near(is_, want):      # (never brighter because there's less power)
                    get(want)
            elif mine and not _near(is_, before["old"]):
                get(before["old"])
        if new != was:
            _put(path, new)
    return bool(all_)


def _near(a, b):
    return a == b if isinstance(a, str) or isinstance(b, str) else abs(a - b) <= 1


def watch():
    """Until there's nothing left to look after."""
    os.makedirs(STATE, exist_ok=True)
    one = open(os.path.join(STATE, "power-watch.lock"), "w")
    try:
        fcntl.flock(one, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                             # (one's enough)
    says = None
    try:
        while fits():
            if says is None and shutil.which("gdbus"):     # (UPower says when the charger comes or goes, and each percent)
                says = subprocess.Popen(["gdbus", "monitor", "--system", "--dest", "org.freedesktop.UPower"], stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if says is None:
                time.sleep(30)
                continue
            if select.select([says.stdout], [], [], 60)[0]:
                if not os.read(says.stdout.fileno(), 65536):
                    says.wait()
                    says = None
                    time.sleep(10)
                    continue
                time.sleep(0.5)                            # (several at once)
                if select.select([says.stdout], [], [], 0)[0]:
                    os.read(says.stdout.fileno(), 65536)
    finally:
        if says is not None:
            says.terminate()


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["now"]:
        print(now())
    elif a[:1] == ["on"] and "for" in a and set(a[1:a.index("for")]) <= set(STATES) and a[-1].isdigit():
        sys.exit(0 if on(a[1:a.index("for")], int(a[-1])) else 1)
    elif a[:1] == ["when"] and "for" in a and set(a[1:a.index("for")]) <= set(STATES):
        n, rest = int(a[a.index("for") + 1]), a[a.index("for") + 2:]
        when(a[1:a.index("for")], n, lambda: dim(rest[1]) if rest[0] == "dim" else subprocess.run(["/bin/sh", "-c", rest[0]]))
    elif a[:1] == ["back"]:
        back()
        if len(a) > 1:
            undim(a[2]) if a[1] == "undim" else subprocess.run(["/bin/sh", "-c", a[1]])
    elif len(a) == 2 and a[0] in ("dim", "undim"):
        (dim if a[0] == "dim" else undim)(a[1])
    elif a == ["fits"]:
        fits()
    elif a == ["watch"]:
        try:
            watch()
        except KeyboardInterrupt:
            pass
    else:
        sys.exit(__doc__)
