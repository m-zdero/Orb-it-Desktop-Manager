"""The orbs' look in one place: colours, sizes and font.

Every orb takes its colours and sizes from here, and runs its stylesheet through css(), so a
change made once (in ~/.config/orbs/theme.json) reaches all of them at their next start:

    {"colors": {"blue": "#5aa0ff", "background": "#0f1418"}, "margin": 12}

Colour names are the keys of COLORS below. Anything not in theme.json keeps its default; with
no theme.json the orbs look exactly as they always have. `orbs restart` applies a change."""
import json
import os
import re

COLORS = {
    "background": "#11181c",    # the orbs and their panels
    "card": "#182127",          # cards inside a panel
    "card_hover": "#1d2830",
    "text": "#e6eef3",
    "heading": "#8ec5fc",       # section titles, highlighted text
    "blue": "#4fb3ff",
    "teal": "#3fd6d0",
    "green": "#5fdc8f",
    "amber": "#ffc247",
    "pink": "#f27fe0",
    "red": "#ff5a5a",
    "orange": "#ff9f5a",
    "purple": "#b58cff",
    "lime": "#a3e05a",
    "rose": "#ff5a6e",
    "slider": "#6ab0f3",        # sliders and the selected calendar day
    "grey": "#6b7682",
}
DEFAULT_COLORS = dict(COLORS)
FONT = "Noto Sans"
ORB = 44            # an orb's size (px)
MARGIN = 11         # its distance from the screen edges
GAP = 12            # space kept between an open panel and another orb
MOON = 26           # the small moons beside an orb (notifications, battery)
MOON_GAP = 6        # and their distance from it
HEADER_H = 44       # panel header height
ORB_INSET = 4       # an orb sits this far inside its open panel's corner (both ways); closed, it
                    # stays in exactly that spot: MARGIN + ORB_INSET from the screen edges
WATCHDOG_S = 60     # an orb that doesn't respond for this long is restarted (orb_watchdog)

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "orbs", "theme.json")


MODE = "dark"       # "dark", "light" or "system" (light while your appearance settings prefer light)
LOOK = "tint"       # light mode's cards: "tint" (a pale tint of the style's hue) or "white"
LIGHT = False       # light mode is on right now (MODE, and for "system" your appearance settings)
STYLE = ""          # the style picked in Orb-it (its name), if any
LOADED = {}         # the colours from theme.json, before light mode changed them
WORKSPACE = []      # one colour per workspace, from your theme (else they follow the colours: WORKSPACE_NAMES)
WORKSPACE_NAMES = ("blue", "green", "amber", "rose", "purple", "teal", "orange", "lime", "pink")
OUTLINE = "accent"  # open panels' edge: "accent", "subtle" or "none" (so they stand out from windows behind)

# light mode: fixed shades in the stylesheets that only suit a dark background, and what they become
LIGHT_SHADES = {"#0b1013": "#ffffff", "#93a1ac": "#5e6872", "#9aa4ae": "#5e6872", "#c9d4db": "#3d454d",
                "#1d2830": "#d3d8dd", "#243039": "#c5ccd2", "#e8e8ec": "#2a2e33",
                "#1f1604": "#ffffff", "#1d0716": "#ffffff", "#062421": "#ffffff"}   # dark text on bright buttons


def _hls(hexc):
    import colorsys
    return colorsys.rgb_to_hls(*(int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)))


def _from_hls(h, l, s):
    import colorsys
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, x)) * 255)
                                  for x in colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s))))


def light_palette(colors, look="tint", style=""):
    """The light version of a style: deeper accents and status colours (they sit on white now), dark text and
    headings, and light cards: a pale tint of the style's hue, or plain white. The Sun stays bright and warm."""
    out = dict(colors)
    h, _l, s = _hls(colors["teal"])
    paper = "#fff4d6" if style == "Sun" else "#ffffff"

    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    def deep(c, want):
        """c only as dark as it needs to be to read on the light cards (want: contrast); saturation at most 62%."""
        ch, cl, cs = _hls(c)
        cs = cs if cs < 0.12 else max(0.40, min(0.62, cs))
        L = 0.52
        while L > 0.18:
            out_c = _from_hls(ch, L, cs)
            if (lum(paper) + 0.05) / (lum(out_c) + 0.05) >= want:
                return out_c
            L -= 0.02
        return _from_hls(ch, L, cs)
    for k in ("teal", "blue", "green", "amber", "pink", "red", "orange", "purple", "lime", "rose", "slider"):
        if k in colors:
            out[k] = deep(colors[k], 4.0 if k in ("teal", "blue") else 3.2)
    out["text"], out["grey"] = "#1d2125", "#68717a"
    out["heading"] = _from_hls(h, 0.30, min(0.60, max(0.25, s)) if s >= 0.12 else s)
    if style == "Sun":                                   # bright: warm gold paper
        out["card"], out["card_hover"], out["background"] = "#fff4d6", "#ffedbf", "#ffe2a1"
    elif look == "white":
        out["card"], out["card_hover"], out["background"] = "#ffffff", "#f3f4f6", "#eceef1"
    else:
        ts = 0.0 if s < 0.12 else min(0.55, max(0.32, s))
        out["card"] = _from_hls(h, 0.955, ts)
        out["card_hover"] = _from_hls(h, 0.925, ts)
        out["background"] = _from_hls(h, 0.895, ts * 0.85)
    return out


def _system_is_light():
    try:
        import system_colors
        sch = system_colors.scheme()
        return bool(sch and sch["light"])
    except Exception:
        return False


def _load():
    global FONT, ORB, MARGIN, GAP, MOON, MOON_GAP, ORB_INSET, WATCHDOG_S, MODE, LOOK, LIGHT, STYLE
    global OUTLINE
    MODE, LOOK, LIGHT, STYLE = "dark", "tint", False, ""         # unless theme.json says otherwise
    OUTLINE = "accent"
    WORKSPACE[:] = []
    LOADED.clear()
    LOADED.update(COLORS)
    try:
        with open(CONFIG) as f:
            t = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(t, dict):
        return
    for k, v in (t.get("colors") or {}).items():
        if k in COLORS and isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            COLORS[k] = v.lower()
    MODE = t.get("mode") if t.get("mode") in ("dark", "light", "system") else "dark"
    LOOK = t.get("light_look") if t.get("light_look") in ("tint", "white") else "tint"
    STYLE = t.get("style") if isinstance(t.get("style"), str) else ""
    OUTLINE = t.get("panel_outline") if t.get("panel_outline") in ("accent", "subtle", "none") else "accent"
    WORKSPACE[:] = [c.lower() for c in (t.get("workspace_colors") or [])
                    if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    if not STYLE and COLORS["teal"] == "#ffc94d" and COLORS["blue"] == "#ff8b47":
        STYLE = "Sun"                                  # picked before Orb-it kept the style's name
    LOADED.clear()
    LOADED.update(COLORS)
    LIGHT = MODE == "light" or (MODE == "system" and _system_is_light())
    if LIGHT:
        COLORS.update(light_palette(COLORS, LOOK, STYLE))
    FONT = t.get("font", FONT) if isinstance(t.get("font"), str) else FONT
    for name in ("orb", "margin", "gap", "moon", "moon_gap", "orb_inset"):
        if isinstance(t.get(name), int):
            globals()[name.upper()] = t[name]
    if isinstance(t.get("watchdog_s"), int) and 10 <= t["watchdog_s"] <= 3600:
        WATCHDOG_S = t["watchdog_s"]


_load()


def settings(orb, defaults):
    """An orb's own settings (~/.config/<orb>/settings.json, which Orb-it edits): the defaults,
    with each value from the file that has the same type as its default (an int may stand in
    for a float). A missing or broken file just means the defaults."""
    out = dict(defaults)
    path = os.path.join(os.path.dirname(os.path.dirname(CONFIG)), orb, "settings.json")
    try:
        with open(path) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return out
    if isinstance(saved, dict):
        for k, d in defaults.items():
            v = saved.get(k)
            if v is None:
                continue
            if type(v) is type(d) or (isinstance(d, float) and type(v) is int):
                out[k] = v
    return out


def color(name):
    """'#rrggbb' for a colour name (or a '#rrggbb' given as is)."""
    return COLORS.get(name, name)


def rgb(name):
    """(r, g, b) in 0..1, for cairo."""
    h = color(name).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _changes():
    return {DEFAULT_COLORS[k].lower(): v for k, v in COLORS.items() if v.lower() != DEFAULT_COLORS[k].lower()}


def recolor(text):
    """The stylesheet with the default colours swapped for the theme's (#hex and rgba(r,g,b,a))
    and the default font for the theme's. Unchanged when there's no theme.json."""
    swap = _changes()
    if swap:
        def hexsub(m):
            return swap.get(m.group(0).lower(), m.group(0))
        text = re.sub(r"#[0-9a-fA-F]{6}\b", hexsub, text)
        trip = {tuple(int(k[i:i + 2], 16) for i in (1, 3, 5)): v for k, v in swap.items()}

        def rgbasub(m):
            key = tuple(int(x) for x in m.group(2, 3, 4))
            if key not in trip:
                return m.group(0)
            r, g, b = (int(trip[key][i:i + 2], 16) for i in (1, 3, 5))
            return f"{m.group(1)}({r},{g},{b}{m.group(5)})"
        text = re.sub(r"(rgba?)\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,[^)]*)?\)",
                      lambda m: rgbasub(m) if m.group(5) is not None or m.group(1) == "rgb" else m.group(0), text)
    if LIGHT:                                            # what only suits a dark background, made light
        text = re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: LIGHT_SHADES.get(m.group(0).lower(), m.group(0)), text)
        text = re.sub(r"rgba\(\s*255\s*,\s*255\s*,\s*255\s*,\s*([0-9.]+)\s*\)",
                      lambda m: f"rgba(0,0,0,{min(1.0, float(m.group(1)) * 0.85):.3f})", text)
    if FONT != "Noto Sans":
        text = text.replace('"Noto Sans"', f'"{FONT}"')
    return text


def ink(c):
    """One '#rrggbb' as the stylesheets would have it: a default colour becomes the theme's, and in light
    mode a shade that only suits a dark background becomes its light one. For colours drawn in code."""
    if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return recolor(c)
    return c


def faint(alpha):
    """(r, g, b, a) for a faint mark over the background: white in dark mode, black in light mode."""
    return (0.0, 0.0, 0.0, min(1.0, alpha * 0.85)) if LIGHT else (1.0, 1.0, 1.0, alpha)


def workspace_colors():
    """One colour per workspace: your theme's (in light mode, deepened to read on light cards like the other
    accents), or the theme's blue, green, amber... in turn."""
    if not WORKSPACE:
        return [color(n) for n in WORKSPACE_NAMES]
    if not LIGHT:
        return list(WORKSPACE)
    return [light_palette(dict(COLORS, amber=c), LOOK, STYLE)["amber"] for c in WORKSPACE]


def outline_css(text):
    """An edge for the open panel, so it stands out from windows in the same colours behind it. Drawn inside
    the panel (an inset shadow): nothing moves. The open panel is #container.open, or (the time orb) a
    #container that isn't .orb."""
    if OUTLINE == "none" or "#container" not in text:
        return ""
    r, g, b = rgb("teal" if OUTLINE == "accent" else "text")
    a = 0.75 if OUTLINE == "accent" else 0.24
    sel = "#container:not(.orb)" if "#container.orb" in text else "#container.open"
    return f"\n{sel} {{ box-shadow: inset 0 0 0 1.5px rgba({round(r * 255)},{round(g * 255)},{round(b * 255)},{a}); }}\n"


def css(data):
    """recolor() for a stylesheet given as str or bytes, plus the open panel's edge; bytes for load_from_data."""
    text = data.decode() if isinstance(data, bytes) else data
    return (recolor(text) + outline_css(text)).encode()
