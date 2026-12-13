"""Follow system theme (Universe-all in Orb-it): the orbs' colours from your KDE colour scheme.

KDE keeps the scheme and your accent colour in ~/.config/kdeglobals. From it:
  main accent   your accent colour ([General] AccentColor, else the scheme's selection colour)
  card          the lighter of the scheme's window and view backgrounds; background, the darker
  second accent the scheme's link colour, or (when that's your accent again) a neighbour of it
  headings      a pale tint of the accent
These are dark-mode colours: a light scheme gives its accent on a dark background of the same hue, and
light mode (theme.py) makes its light version from them. An accent too dark to read is lifted until it is.

Light / Dark / Follow system (theme.json "mode"): with "system", the orbs are light while the scheme is light.
The watching orb restarts them when the scheme turns from light to dark or back.

theme.json: "follow_system": true while it's on; "colors_before_follow" keeps the style you had, for
turning it off. While it's on, one orb (whichever holds the lock) watches kdeglobals: when the scheme or
accent changes (Plasma's accent-from-wallpaper too), it writes the new colours and restarts the orbs.
Orb-it restyles itself as well."""
import colorsys
import configparser
import fcntl
import json
import os
import subprocess

CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
KDEGLOBALS = os.path.join(CONFIG_HOME, "kdeglobals")
THEME = os.path.join(CONFIG_HOME, "orbs", "theme.json")
KEYS = ("teal", "blue", "heading", "card", "background")
RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}"


# ------------------------------------------------------------------ reading KDE's colours
def _rgb(value):
    """(r, g, b) in 0..1 from "r,g,b[,a]" or "#rrggbb", or None."""
    if not value:
        return None
    v = value.strip()
    try:
        if v.startswith("#") and len(v) >= 7:
            return tuple(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5))
        parts = [int(x) for x in v.split(",")[:3]]
        return tuple(max(0, min(255, x)) / 255 for x in parts) if len(parts) == 3 else None
    except ValueError:
        return None


def _hex(c):
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, x)) * 255) for x in c)


def _lum(c):
    lin = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _hls(c):
    return colorsys.rgb_to_hls(*c)


def _from_hls(h, l, s):
    return colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))


def read_kde(path=KDEGLOBALS):
    """{section: {key: value}} from kdeglobals, or {} if there isn't one."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            cp.read_file(f)
    except (OSError, configparser.Error):
        return {}
    return {s: dict(cp.items(s)) for s in cp.sections()}


def scheme(kde=None):
    """What there is to follow: {"name", "accent", "light"} (None if there's no kdeglobals)."""
    kde = read_kde() if kde is None else kde
    if not kde:
        return None
    pal = palette(kde)
    win = _rgb(kde.get("Colors:Window", {}).get("BackgroundNormal"))
    return {"name": kde.get("General", {}).get("ColorScheme") or "your colour scheme",
            "accent": pal["teal"], "light": bool(win and _lum(win) > 0.35)}


def palette(kde=None):
    """The orbs' colours (teal, blue, heading, card, background) from the KDE scheme."""
    kde = read_kde() if kde is None else kde
    g = lambda sec, key: _rgb(kde.get(sec, {}).get(key))
    accent = (g("General", "AccentColor") or g("Colors:Selection", "BackgroundNormal")
              or g("Colors:View", "DecorationFocus") or _rgb("#3daee9"))
    win = g("Colors:Window", "BackgroundNormal") or _rgb("#202326")
    view = g("Colors:View", "BackgroundNormal") or _rgb("#141618")
    ah, al, a_s = _hls(accent)
    if _lum(win) > 0.35:                       # a light scheme: the orbs stay dark, in the accent's hue
        card = _from_hls(ah, 0.12, min(0.30, a_s))
        bg = _from_hls(ah, 0.08, min(0.30, a_s))
    else:
        card, bg = sorted((win, view), key=_lum, reverse=True)
        if _lum(card) - _lum(bg) < 0.004:      # the same: the background a step darker
            h, l, s = _hls(card)
            bg = _from_hls(h, l * 0.72, s)
    while _contrast(accent, card) < 4.0 and _hls(accent)[1] < 0.92:   # readable on the cards
        h, l, s = _hls(accent)
        accent = _from_hls(h, l + 0.04, s)
    link = g("Colors:View", "ForegroundLink")
    if link and abs(_hls(link)[0] - _hls(accent)[0]) > 0.06 and _contrast(link, card) >= 3.0:
        second = link
    else:                                      # the link is the accent again: its neighbour on the wheel
        h, l, s = _hls(accent)
        second = _from_hls(h + 0.08, min(0.70, max(0.58, l - 0.06)), min(0.70, s))
    h, l, s = _hls(accent)
    heading = _from_hls(h, 0.88, min(0.55, s))
    return {"teal": _hex(accent), "blue": _hex(second), "heading": _hex(heading), "card": _hex(card),
            "background": _hex(bg)}


# ------------------------------------------------------------------ theme.json
def _read_theme():
    try:
        with open(THEME) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_theme(d):
    os.makedirs(os.path.dirname(THEME), exist_ok=True)
    tmp = THEME + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, THEME)


def following():
    return _read_theme().get("follow_system") is True


def sync():
    """While following: put the scheme's colours in theme.json if they've changed. True if it wrote."""
    d = _read_theme()
    if d.get("follow_system") is not True:
        return False
    pal = palette()
    colors = dict(d.get("colors") or {})
    if all((colors.get(k) or "").lower() == v for k, v in pal.items()):
        return False
    colors.update(pal)
    d["colors"] = colors
    _write_theme(d)
    return True


# ------------------------------------------------------------------ watching (in the orbs)
_lock = [None]
_monitor = [None]
_pending = [0]


def _differs_from_loaded():
    """theme.json's colours aren't the ones this orb started with (so the orbs need a restart)."""
    try:
        import theme as TH
    except Exception:
        return False
    colors = _read_theme().get("colors") or {}
    loaded = getattr(TH, "LOADED", None) or TH.COLORS     # as read, before light mode changed them
    for k in KEYS:
        want = (colors.get(k) or TH.DEFAULT_COLORS.get(k) or "").lower()
        if want and want != (loaded.get(k) or "").lower():
            return True
    return False


def _light_flipped():
    """With "Follow system" (light or dark): the scheme turned from light to dark or back since the orbs started."""
    try:
        import theme as TH
    except Exception:
        return False
    if _read_theme().get("mode") != "system":
        return False
    sch = scheme()
    return sch is not None and bool(sch["light"]) != bool(getattr(TH, "LIGHT", False))


def _restart_orbs():
    cli = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orbs")
    try:
        subprocess.Popen(["setsid", "-f", cli, "restart"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        pass


def _check():
    from gi.repository import GLib  # noqa: F401
    _pending[0] = 0
    try:
        sync()
        if (following() and _differs_from_loaded()) or _light_flipped():
            _restart_orbs()
    except Exception:
        pass
    try:                                               # Lines icons: colours that read on KDE's new colours
        import lines_colors
        lines_colors.apply()
    except Exception:
        pass
    return False


def _changed(_mon, f, _other, _event):
    from gi.repository import GLib
    if f is None or f.get_basename() != "kdeglobals":
        return
    if _pending[0]:
        GLib.source_remove(_pending[0])
    _pending[0] = GLib.timeout_add(2000, _check)      # KDE writes it several times when the scheme changes


def _try_lock():
    if _lock[0] is not None:
        return False
    try:
        fd = os.open(os.path.join(RUN, "orbs-system-colors.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        try:
            os.close(fd)
        except Exception:
            pass
        return True                                    # another orb watches: try again later
    _lock[0] = fd
    from gi.repository import Gio, GLib
    try:
        mon = Gio.File.new_for_path(CONFIG_HOME).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        mon.connect("changed", _changed)
        _monitor[0] = mon
    except GLib.Error:
        pass
    GLib.timeout_add_seconds(4, _check)                # the scheme may have changed while the orbs weren't running
    return False


def start():
    """Each orb calls this (through orb_link): one of them watches kdeglobals; if it stops, another takes over."""
    try:
        from gi.repository import GLib
        if _try_lock():
            GLib.timeout_add_seconds(30, _try_lock)
    except Exception:
        pass                                           # never a reason for an orb not to start
