"""Keep KDE in sync (Universe-all in Orb-it): the orbs' style, pushed to KDE as a colour scheme.

While it's on, every style or light/dark change in Orb-it builds a KDE colour scheme from the orbs'
colours as they are drawn (light or dark), and applies it: apps, panels, menus and title bars. The
scheme's accent is the style's, so a custom KDE accent (or one taken from the wallpaper) is switched
off while it's on. Turning it off puts back the scheme and accent you had before.

It is the other way round from Follow system theme (KDE's colours to the orbs), so only one of the two
is on at a time; and the orbs can't follow KDE's light or dark while they set it.

~/.config/orbs/kde-sync.json: {"on": true, "before": {"scheme", "accent", "from_wallpaper"}}. It is
kept out of theme.json so that turning it on or off doesn't restart the orbs.
Scheme files: ~/.local/share/color-schemes/OrbitStyleA.colors or ...B (two names, used in turn:
KDE won't reload a scheme of the name it already has)."""
import colorsys
import configparser
import json
import os
import shutil
import subprocess

CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
KDEGLOBALS = os.path.join(CONFIG_HOME, "kdeglobals")
STATE = os.path.join(CONFIG_HOME, "orbs", "kde-sync.json")
SCHEMES = os.path.join(DATA_HOME, "color-schemes")
NAMES = ("OrbitStyleA", "OrbitStyleB")


# ------------------------------------------------------------------ colours
def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _kde(c):
    """'#rrggbb' as KDE writes it: 'r,g,b'."""
    return ",".join(str(int(c[i:i + 2], 16)) for i in (1, 3, 5))


def _hex(t):
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, x)) * 255) for x in t)


def _lum(c):
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _rgb(c)]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a, b, k):
    return _hex(tuple(x + (y - x) * k for x, y in zip(_rgb(a), _rgb(b))))


def _shift(c, dl):
    h, l, s = colorsys.rgb_to_hls(*_rgb(c))
    return _hex(colorsys.hls_to_rgb(h, max(0.0, min(1.0, l + dl)), s))


def _readable(c, bg, want):
    """c, darkened (on a light bg) or lightened (on a dark one) just enough to reach contrast want."""
    step = -0.02 if _lum(bg) > 0.3 else 0.02
    for _ in range(40):
        if _contrast(c, bg) >= want:
            break
        c = _shift(c, step)
    return c


def _on(c):
    """Text for on top of c: white or near-black, whichever reads better."""
    return "#ffffff" if _contrast("#ffffff", c) >= _contrast("#16191c", c) else "#16191c"


# ------------------------------------------------------------------ the scheme
def scheme_text(colors, light, name, title):
    """A KDE .colors file from the orbs' colours as drawn (theme.COLORS, light mode already applied)."""
    c = dict(colors)
    bg, card, hover, text = c["background"], c["card"], c.get("card_hover") or card, c["text"]
    accent, grey = c["teal"], c.get("grey") or _mix(text, bg, 0.45)
    link, visited = c.get("blue") or accent, c.get("purple") or accent
    neg, neu, pos = c.get("red") or "#da4453", c.get("amber") or "#f67400", c.get("green") or "#27ae60"
    # light: the panel's tint around white-ish cards; dark: the cards' shade around the darker background
    view = card if light else bg                          # lists and text fields
    window = bg if light else card                        # the window around them
    button = hover if light else _mix(card, text, 0.08)
    header = _mix(window, accent, 0.06)                   # title bars and toolbars, a touch of the accent
    sel_fg = _on(accent)
    # links and dimmed text: readable on the darkest (light) or lightest (dark) of the backgrounds
    worst = min((window, header, button), key=lambda b: _contrast(text, b))
    link, visited = _readable(link, worst, 4.0), _readable(visited, worst, 4.0)
    grey = _readable(grey, worst, 3.6)
    # the complementary set (lock screen, OSDs) is always dark
    comp_bg = bg if not light else "#1b1e22"
    comp_fg = text if not light else "#e6eef3"

    def colors_section(bg_n, bg_a, fg, dec=accent, fg_inactive=grey):
        return {"BackgroundAlternate": _kde(bg_a), "BackgroundNormal": _kde(bg_n),
                "DecorationFocus": _kde(dec), "DecorationHover": _kde(dec),
                "ForegroundActive": _kde(accent if fg != sel_fg else fg), "ForegroundInactive": _kde(fg_inactive),
                "ForegroundLink": _kde(link if fg != sel_fg else fg), "ForegroundNegative": _kde(neg),
                "ForegroundNeutral": _kde(neu), "ForegroundNormal": _kde(fg),
                "ForegroundPositive": _kde(pos), "ForegroundVisited": _kde(visited if fg != sel_fg else fg)}

    sel_inactive = _mix(sel_fg, accent, 0.3)
    sections = {
        "ColorEffects:Disabled": {"Color": "56,56,56", "ColorAmount": "0", "ColorEffect": "0",
                                  "ContrastAmount": "0.65", "ContrastEffect": "1", "IntensityAmount": "0.1",
                                  "IntensityEffect": "2"},
        "ColorEffects:Inactive": {"ChangeSelectionColor": "true", "Color": "112,111,110", "ColorAmount": "0.025",
                                  "ColorEffect": "2", "ContrastAmount": "0.1", "ContrastEffect": "2",
                                  "Enable": "false", "IntensityAmount": "0", "IntensityEffect": "0"},
        "Colors:Button": colors_section(button, _mix(button, text, 0.04), text),
        "Colors:Complementary": colors_section(comp_bg, _shift(comp_bg, 0.04), comp_fg,
                                               fg_inactive=_mix(comp_fg, comp_bg, 0.45)),
        "Colors:Header": colors_section(header, _mix(header, text, 0.04), text),
        "Colors:Header][Inactive": colors_section(window, _mix(window, text, 0.04), text),
        "Colors:Selection": colors_section(accent, _shift(accent, -0.04), sel_fg, fg_inactive=sel_inactive),
        "Colors:Tooltip": colors_section(card, _mix(card, text, 0.04), text),
        "Colors:View": colors_section(view, _mix(view, text, 0.035), text),
        "Colors:Window": colors_section(window, _mix(window, text, 0.04), text),
        "General": {"ColorScheme": name, "Name": title, "shadeSortColumn": "true"},
        "KDE": {"contrast": "4"},
        "WM": {"activeBackground": _kde(header), "activeBlend": _kde(text), "activeForeground": _kde(text),
               "inactiveBackground": _kde(window), "inactiveBlend": _kde(grey), "inactiveForeground": _kde(grey)},
    }
    out = []
    for sec, kv in sections.items():
        out.append(f"[{sec}]")
        out += [f"{k}={v}" for k, v in kv.items()]
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ KDE's settings
def _read_kdeglobals():
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        with open(KDEGLOBALS, encoding="utf-8", errors="replace") as f:
            cp.read_file(f)
    except (OSError, configparser.Error):
        return {}
    return {s: dict(cp.items(s)) for s in cp.sections()}


def current():
    """{"scheme", "accent", "from_wallpaper"}: KDE's colour scheme and accent right now."""
    g = _read_kdeglobals().get("General", {})
    return {"scheme": g.get("ColorScheme") or "", "accent": g.get("AccentColor") or "",
            "from_wallpaper": g.get("accentColorFromWallpaper") or ""}


def _tool(*names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _kwrite(key, value=None):
    kw = _tool("kwriteconfig6", "kwriteconfig5")
    if not kw:
        return
    cmd = [kw, "--file", "kdeglobals", "--group", "General", "--key", key]
    cmd += ["--delete"] if value is None else [value]
    subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)


def _apply(name):
    """plasma-apply-colorscheme name; (ok, why)."""
    tool = _tool("plasma-apply-colorscheme")
    if not tool:
        return False, "plasma-apply-colorscheme isn't installed (it comes with Plasma)"
    try:
        r = subprocess.run([tool, name], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 and "already" not in out.lower():
        return False, out.splitlines()[-1] if out else f"exit {r.returncode}"
    return True, ""


# ------------------------------------------------------------------ on, off, push
def state():
    try:
        with open(STATE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, STATE)


def is_on():
    return state().get("on") is True


def turn_on():
    """Remember KDE's scheme and accent (to put back later) and mark it on. push() does the rest."""
    d = state()
    if d.get("on") is not True:
        before = current()
        if before["scheme"] in NAMES:                   # already ours (from before): nothing to go back to
            before["scheme"] = ""
        d["before"] = before
    d["on"] = True
    _save_state(d)


def push(colors, light, title):
    """Write the scheme and apply it; (ok, message). Call off the main thread: it can take a second."""
    now = current()["scheme"]
    name = NAMES[1] if now == NAMES[0] else NAMES[0]
    os.makedirs(SCHEMES, exist_ok=True)
    path = os.path.join(SCHEMES, name + ".colors")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(scheme_text(colors, light, name, title))
    os.replace(tmp, path)
    _kwrite("AccentColor")                                # the scheme's own accent: the style's
    if (current()["from_wallpaper"] or "").lower() == "true":
        _kwrite("accentColorFromWallpaper", "false")
    ok, why = _apply(name)
    if ok:
        other = os.path.join(SCHEMES, (NAMES[1] if name == NAMES[0] else NAMES[0]) + ".colors")
        try:
            os.remove(other)
        except OSError:
            pass
        return True, f"KDE now uses {title}"
    return False, f"KDE didn't take the colours: {why}"


def turn_off():
    """Put back the scheme and accent from before, and forget ours; (ok, message)."""
    d = state()
    before = d.get("before") or {}
    d["on"] = False
    d.pop("before", None)
    _save_state(d)
    scheme = before.get("scheme") or ""
    if not scheme or not _scheme_exists(scheme):
        scheme = "BreezeDark"
    if before.get("accent"):
        _kwrite("AccentColor", before["accent"])
    if (before.get("from_wallpaper") or "").lower() == "true":
        _kwrite("accentColorFromWallpaper", "true")
    ok, why = _apply(scheme)
    if ok:
        for n in NAMES:
            try:
                os.remove(os.path.join(SCHEMES, n + ".colors"))
            except OSError:
                pass
        return True, f"KDE is back to {scheme}"
    return False, f"Couldn't put back {scheme}: {why}"


def _scheme_exists(name):
    dirs = [SCHEMES] + [os.path.join(d, "color-schemes") for d in
                        (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    return any(os.path.exists(os.path.join(d, name + ".colors")) for d in dirs)
