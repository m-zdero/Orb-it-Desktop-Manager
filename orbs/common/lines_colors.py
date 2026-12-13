"""Lines icons in the style's colours (Universe-all in Orb-it).

Three looks, kept in ~/.config/lines-icons/colors.json ("mode"):
  kind    one colour per kind of app: files amber, internet blue, system green, graphics pink, office
          orange, code purple, games red, media cyan; anything else the style's accent
  accent  every icon in the style's accent
  plain   the text colour (Plasma may recolour these to its own text colour)

The colours are worked out against the KDE window colour the icons sit on (panels, menus), so they read
whether KDE has the orbs' colours or its own, light or dark. lines-icons-update draws the icons in them
and tells Plasma to reload icons. Orb-it calls apply() on every style change; the orb that watches KDE's
colours calls it when the KDE scheme changes; Lines' own watcher keeps using colors.json for new apps."""
import colorsys
import configparser
import json
import os
import shutil
import subprocess

HOME = os.path.expanduser("~")
CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
COLORS_JSON = os.path.join(CONFIG_HOME, "lines-icons", "colors.json")
KDEGLOBALS = os.path.join(CONFIG_HOME, "kdeglobals")
MODES = (("kind", "One colour per kind of app"), ("accent", "The style's accent"), ("plain", "Plain (text colour)"))
KIND_HUES = {"files": "amber", "internet": "blue", "system": "green", "graphics": "pink", "office": "orange",
             "code": "purple", "games": "red", "media": "teal"}


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(t):
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, x)) * 255) for x in t)


def _lum(c):
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _rgb(c)]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _readable(c, bg, want=3.2):
    """c, darkened on a light bg or lightened on a dark one, until it reads (contrast want)."""
    step = -0.02 if _lum(bg) > 0.3 else 0.02
    for _ in range(45):
        if _contrast(c, bg) >= want:
            break
        h, l, s = colorsys.rgb_to_hls(*_rgb(c))
        c = _hex(colorsys.hls_to_rgb(h, max(0.0, min(1.0, l + step)), s))
    return c


def installed():
    return bool(shutil.which("lines-icons-update") or os.path.exists(os.path.join(HOME, ".local", "bin",
                                                                                   "lines-icons-update")))


def _tool():
    return shutil.which("lines-icons-update") or os.path.join(HOME, ".local", "bin", "lines-icons-update")


def settings():
    try:
        with open(COLORS_JSON) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def mode():
    m = settings().get("mode")
    return m if m in dict(MODES) else "kind"


def _kde_window():
    """(background, text) of KDE's windows and panels now."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(KDEGLOBALS, encoding="utf-8")
    except configparser.Error:
        pass

    def get(key, default):
        v = cp.get("Colors:Window", key, fallback="")
        try:
            r, g, b = (int(x) for x in v.split(",")[:3])
            return "#%02x%02x%02x" % (r, g, b)
        except ValueError:
            return default
    return get("BackgroundNormal", "#202326"), get("ForegroundNormal", "#fcfcfc")


def compute(colors, which=None):
    """colors.json's contents for the orbs' colours (theme.COLORS) and a mode."""
    which = which or mode()
    bg, fg = _kde_window()
    light = _lum(bg) > 0.3
    try:
        import theme as TH
        hues = dict(TH.DEFAULT_COLORS)                    # the plain hues, so files stay amber in every style
        if light:
            hues.update(TH.light_palette(hues, "white", ""))
    except Exception:
        hues = dict(colors)
    accent = _readable(colors.get("teal") or "#3fd6d0", bg)
    kinds = {k: _readable(hues.get(h) or accent, bg) for k, h in KIND_HUES.items()}
    kinds["other"] = accent
    return {"mode": which, "plain": fg, "accent": accent, "kinds": kinds, "light": light,
            "about": "Written by Orb-it (Universe-all → Lines icons). lines-icons-update draws the icons in these."}


def apply(colors=None, which=None, wait=False):
    """Write colors.json (if it changed) and redraw the icons; True if a redraw was started."""
    if not installed():
        return False
    if colors is None:
        import theme as TH
        colors = dict(TH.COLORS)                           # as the orbs draw them now
    new = compute(colors, which)
    if settings() == new:
        return False
    os.makedirs(os.path.dirname(COLORS_JSON), exist_ok=True)
    tmp = COLORS_JSON + ".tmp"
    with open(tmp, "w") as f:
        json.dump(new, f, indent=1)
    os.replace(tmp, COLORS_JSON)
    try:
        p = subprocess.Popen([_tool()], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        if wait:
            p.wait(timeout=180)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
