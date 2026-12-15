"""Keep apps in sync (Universe-all in Orb-it): your apps take the orbs' style.

Two parts: the appearance settings every GTK app reads (gsettings org.gnome.desktop.interface: light or dark from
color-scheme, and the accent colour nearest the style's), and the apps with colours of their own, from recipes
(app_themes.py: Ghostty, Zen, VS Code…). What the settings were before is kept in ~/.config/orbs/style-sync.json and
put back when it's turned off.

  is_on() / turn_on() / turn_off()  -> (ok, message)
  push(colors, light, title)        -> (ok, message)   (off the main thread: gsettings can take a moment)
  current()                         {"scheme", "accent"} as the settings have them now"""
import colorsys
import json
import os
import subprocess

CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
STATE = os.path.join(CONFIG_HOME, "orbs", "style-sync.json")
SCHEMA = "org.gnome.desktop.interface"
ACCENTS = {"blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800", "orange": "#ed5b00",
           "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396"}


def _gs(*args):
    try:
        r = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout or r.stderr).strip().strip("'")


def current():
    ok_s, scheme = _gs("get", SCHEMA, "color-scheme")
    ok_a, accent = _gs("get", SCHEMA, "accent-color")
    return {"scheme": scheme if ok_s else "", "accent": accent if ok_a else ""}


def nearest_accent(hexc):
    """The accent name GTK knows that's nearest this colour (by hue; a grey one: slate)."""
    r, g, b = (int(hexc.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.15:
        return "slate"
    best, dist = "blue", 9.0
    for name, v in ACCENTS.items():
        if name == "slate":
            continue
        rr, gg, bb = (int(v.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        hh = colorsys.rgb_to_hls(rr, gg, bb)[0]
        d = min(abs(h - hh), 1 - abs(h - hh))
        if d < dist:
            best, dist = name, d
    return best


def state():
    try:
        with open(STATE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def is_on():
    return state().get("on") is True


def turn_on():
    """Remember the settings as they are (to put back later) and mark it on. push() does the rest."""
    d = state()
    if d.get("on") is not True:
        d["before"] = current()
    d["on"] = True
    _save_state(d)


def push(colors, light, title):
    """Light or dark, and the nearest accent, to the appearance settings; (ok, message)."""
    ok, why = _gs("set", SCHEMA, "color-scheme", "prefer-light" if light else "prefer-dark")
    if not ok:
        return False, f"Your apps didn't take the style: {why or 'gsettings isn’t there'}"
    accent = colors.get("teal") or colors.get("blue")
    if accent:
        _gs("set", SCHEMA, "accent-color", nearest_accent(accent))   # (only where GTK has accent colours)
    return True, f"Your apps now use {title}"


def turn_off():
    """Put back the settings from before; (ok, message)."""
    d = state()
    before = d.get("before") or {}
    d["on"] = False
    d.pop("before", None)
    _save_state(d)
    ok = True
    if before.get("scheme"):
        ok, _w = _gs("set", SCHEMA, "color-scheme", before["scheme"])
    if before.get("accent"):
        _gs("set", SCHEMA, "accent-color", before["accent"])
    return (True, "Your apps are back to their own look") if ok else (False, "Couldn't put the settings back")
