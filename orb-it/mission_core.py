"""Mission Control's workings: its settings (mission_control_config, in /customizations/mission-control), what it
would do with a query (mission-control --explain), and the launcher window: Ulauncher's look, its shortcut, and its
upkeep. No credentials anywhere; Mission Control only ever reads your files."""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
ZL = os.path.join(C, "mission-control")
if ZL not in sys.path:
    sys.path.insert(0, ZL)
try:
    import mission_control_config as Z  # noqa: E402
except Exception:              # Mission Control isn't set up here
    Z = None

CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
UL_SETTINGS = os.path.join(CONF, "ulauncher", "settings.json")
UL_THEMES = (os.path.join(CONF, "ulauncher", "user-themes"), "/usr/share/ulauncher/themes")
BACKUPS = os.path.join(C, "backups")
SCREENS = (("mouse-pointer-monitor", "The screen your mouse is on"), ("default-monitor", "Your main screen"))


def _run(cmd, timeout=30, input=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def available():
    return Z is not None and os.path.exists(os.path.join(ZL, "mission-control"))


# ------------------------------------------------------------------ Mission Control's own settings
def load():
    return Z.load()


def save(cfg):
    Z.save(cfg)


def builtin_words():
    """The words Mission Control knows itself (settings, tools, session actions)."""
    try:
        src = open(os.path.join(ZL, "mission-control"), encoding="utf-8").read()
        block = src[src.index("SYSTEM_ACTIONS = {"):src.index("\n}\n", src.index("SYSTEM_ACTIONS = {"))]
        import re
        return set(re.findall(r'^\s*"([^"]+)":', block, re.M))
    except (OSError, ValueError):
        return set()


def explain(query):
    """{"step", "what"}: what Mission Control would do with the query (it does nothing)."""
    ok, out = _run([sys.executable or "python3", os.path.join(ZL, "mission-control"), "--explain", query], timeout=10)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"step": None, "what": "The launcher couldn't say: " + (out[-200:] or "no answer")}


# ------------------------------------------------------------------ the launcher window (Ulauncher)
def ul_settings():
    try:
        with open(UL_SETTINGS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def set_ul(key, value):
    """One of Ulauncher's settings; the rest are kept as they are. It takes them in when it restarts."""
    d = ul_settings()
    d[key] = value
    os.makedirs(os.path.dirname(UL_SETTINGS), exist_ok=True)
    tmp = UL_SETTINGS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=4)
    os.replace(tmp, UL_SETTINGS)


def themes():
    """[(name, title)] of Ulauncher's themes: yours, then the ones it comes with."""
    out, seen = [], set()
    for base in UL_THEMES:
        for man in sorted(glob.glob(os.path.join(base, "*", "manifest.json"))):
            try:
                with open(man, encoding="utf-8") as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            name = m.get("name") or os.path.basename(os.path.dirname(man))
            if name in seen:
                continue
            seen.add(name)
            out.append((name, m.get("display_name") or name.replace("-", " ").title()))
    return out


# ------------------------------------------------------------------ the Orb-it theme (the orbs' style)
ORBIT_THEME = "orb-it"                                    # written by the app recipe orbs/common/app-recipes/ulauncher
ORBIT_APP = "ulauncher"


def _at():
    import app_themes as AT                               # (orbs/common: on the path from Orb-it)
    return AT


def orbit_state():
    """(follows, syncing): the launcher has the orbs' style from its recipe; Keep apps in sync is on (so it keeps up
    with style changes)."""
    try:
        AT = _at()
        d = AT.state()
        rec = (d.get("apps") or {}).get(ORBIT_APP) or {}
        follows = AT.app_on(d, ORBIT_APP) and bool(rec.get("applied"))
    except Exception:
        follows = False
    try:
        import style_sync as KP
        syncing = KP.is_on()
    except Exception:
        syncing = False
    return follows, syncing


def use_orbit_theme():
    """The orbs' style on the launcher now (its recipe switched on, the theme written, the launcher restarted)."""
    AT = _at()
    import theme as TH
    if ORBIT_APP not in (AT.state().get("found") or {}):
        AT.scan()                                         # (the recipe is new: look for the app first)
    AT.set_app(ORBIT_APP, True)
    res = AT.push(dict(TH.COLORS), bool(TH.LIGHT), only=[ORBIT_APP])
    if not res:
        return False, "Ulauncher wasn't found"
    return (True, "Theme: Orb-it, the orbs' style") if res[0][1] else (False, res[0][2])


def leave_orbit_theme():
    """Before another theme is chosen: the recipe switched off (it puts back the theme it replaced)."""
    try:
        AT = _at()
        rec = (AT.state().get("apps") or {}).get(ORBIT_APP) or {}
        if rec.get("applied") or rec.get("before"):
            AT.set_app(ORBIT_APP, False)
    except Exception:
        pass


def choose_theme(name):
    """Another of Ulauncher's themes (not Orb-it), then the launcher restarted."""
    leave_orbit_theme()
    set_ul("theme-name", name)
    return restart()


def running():
    ok, out = _run(["pgrep", "-f", r"ulauncher\.main|/usr/bin/ulauncher"], timeout=5)
    return ok and bool(out.strip())


def _clean_bin():
    for p in (os.path.join(HOME, ".local", "bin", "ulauncher-clean"), os.path.join(ZL, "ulauncher-clean")):
        if os.path.exists(p):
            return p
    return None


def restart():
    """Mission Control's window, started again (it takes in Ulauncher's settings). (ok, what happened)."""
    exe = _clean_bin()
    if not exe:
        return False, "ulauncher-clean isn't installed"
    for pat in (r"ulauncher\.main", "/usr/bin/ulauncher"):
        _run(["pkill", "-TERM", "-f", pat], timeout=5)
    for _ in range(30):
        if not running():
            break
        time.sleep(0.1)
    try:
        subprocess.Popen([exe, "--hide-window"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return False, str(e)
    for _ in range(40):
        if running():
            return True, "Launcher restarted"
        time.sleep(0.1)
    return False, "The launcher didn't start again"


def stop():
    """The launcher closed (its shortcut does nothing until it starts again). (ok, what happened)."""
    if not running():
        return True, "The launcher wasn't running"
    for pat in (r"ulauncher\.main", "/usr/bin/ulauncher"):
        _run(["pkill", "-TERM", "-f", pat], timeout=5)
    for _ in range(30):
        if not running():
            return True, "Launcher stopped"
        time.sleep(0.1)
    return False, "The launcher didn't stop"


def open_launcher():
    """The launcher's window, as its shortcut opens it, started first if it isn't running. (ok, what happened)."""
    started = False
    if not running():
        ok, said = restart()
        if not ok:
            return False, said
        started = True
    toggle = shutil.which("ulauncher-toggle")
    cmd = [toggle] if toggle else ["gdbus", "call", "--session", "--dest", "net.launchpad.ulauncher", "--object-path",
                                   "/net/launchpad/ulauncher", "--method", "net.launchpad.ulauncher.toggle_window"]
    for _ in range(30 if started else 1):           # (a launcher just started takes a moment to answer)
        ok, out = _run(cmd, timeout=5)
        if ok:
            return True, "Launcher started and opened" if started else "Launcher opened"
        time.sleep(0.2)
    return False, "The launcher didn't open: " + (out.strip().splitlines() or ["no answer"])[-1]


# ------------------------------------------------------------------ the shortcut
def _hs():
    """orbs/common/hypr_setup: Mission Control's shortcut is a bind in Orb-it's Hyprland file."""
    common = os.path.join(C, "orbs", "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    import hypr_setup
    return hypr_setup


def shortcut():
    """The keys that open Mission Control ("Super", "Super+Space"…), "" for none, or None if it can't say."""
    try:
        return _hs().keys_for("mission")
    except Exception:
        return None


def set_shortcut(keys):
    """keys ("Super+Space", or "" for none) open Mission Control: a bind in Orb-it's Hyprland file. (ok, what happened)."""
    try:
        hs = _hs()
    except Exception as e:
        return False, f"Couldn't reach Orb-it's Hyprland file: {e}"
    clash = hs.conflicts(keys) if keys else []
    hs.save_keys("mission", keys)
    if not hs.included():
        return True, "Shortcut saved: it works once Orb-it is in your Hyprland config (Universe-all → Hyprland)"
    return True, "Shortcut saved: it works now" + (f" (also on {clash[0]} in your config)" if clash else "")


# ------------------------------------------------------------------ upkeep: back up, restore
def backups():
    """[path] of Mission Control's backups, newest first."""
    return sorted(glob.glob(os.path.join(BACKUPS, "mission-control-backup-*.tar.gz")), reverse=True)


def backup():
    exe = os.path.join(ZL, "backup-launcher")
    if not os.path.exists(exe):
        return False, "backup-launcher isn't there"
    return _run(["bash", exe], timeout=300, input="")


def restore(archive):
    """Puts a backup back (its own restore keeps a copy of what it replaces, then restarts Mission Control)."""
    tmp = tempfile.mkdtemp(prefix="mission-control-restore-")
    try:
        ok, out = _run(["tar", "-xzf", archive, "-C", tmp], timeout=120)
        if not ok:
            return False, "Couldn't open the backup: " + out[-200:]
        script = os.path.join(tmp, "restore.sh")
        if not os.path.exists(script):
            return False, "That backup has no restore script"
        return _run(["bash", script], timeout=600, input="")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
