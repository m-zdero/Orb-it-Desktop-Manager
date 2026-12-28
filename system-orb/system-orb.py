#!/usr/bin/env python3
"""System orb: a circle in the top-left corner with rings for CPU, memory and GPU (or the ones
chosen in Orb-it, in its order: also the fullest disk and the hottest temperature sensor).
Click it for a pill with a CPU gauge, details, top processes and, beside them, your
virtual machines (vms.py): each one's state, the expanded one's use, and its controls.

Left click: open/close  ·  right click: System Monitor  ·  Esc: close
toggle-system-orb.sh (e.g. Super+F9) opens/closes it from the keyboard."""
import atexit, json, math, os, shutil, signal, subprocess, sys, threading, time
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, GtkLayerShell, Pango
try:                                     # newer PyGObject moved unix signals to GLibUnix
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import GLibUnix
    _signal_add = GLibUnix.signal_add
except (ValueError, ImportError, AttributeError):
    _signal_add = GLib.unix_signal_add

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orbs", "common"))
import orb_keyboard  # noqa: E402  (orbs/common: the keyboard for an open orb)
try:                                     # shared with the other orbs: orb_link, layout, theme
    import theme as TH  # noqa: E402
    import orb_watchdog  # noqa: E402  (restarts the orb if it ever freezes)
except ImportError:
    sys.exit("This orb needs /customizations/orbs/common: restore the orbs backup (orbs-backup-*.tar.gz).")
import stats as S  # noqa: E402
import placement as SPOT  # noqa: E402
import flow  # noqa: E402
try:
    import orb_layout as OL  # noqa: E402  (the layout manager: where every open panel goes)
except ImportError:
    OL = None
try:
    import vms as V  # noqa: E402
except Exception:
    V = None
try:
    from orb_link import OrbLink  # noqa: E402
except ImportError:
    OrbLink = None

# ------------------------------------------------------------------ look
BG = TH.color("background")
FG = TH.rgb("text")
CPU_C, MEM_C, GPU_C, DISK_C, HOT_C = (TH.color(n) for n in ("blue", "green", "amber", "text", "red"))
TEMP_C = TH.color("orange")
HOT_AT = 90                    # a usage bar or ring at or above this % turns red
RING_IDS = ("cpu", "mem", "gpu", "disk")       # (the temperature is a dot in the centre: see temp_colour)
MAX_RINGS = 6                  # past this they're too thin to read on the orb
RING_COLOURS = {}              # a disk ring's colour (a theme colour name), from Orb-it


_INBOX_SET = {"at": 0.0, "d": {}}


def _inbox_setting(key, default):
    """A setting of the inbox's (its overheating warning's switch, "Pulse to get attention"), read every 10 s."""
    now = time.monotonic()
    if now - _INBOX_SET["at"] > 10:
        _INBOX_SET["at"] = now
        try:
            path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "inbox-orb",
                                "settings.json")
            with open(path) as f:
                _INBOX_SET["d"] = json.load(f)
        except (OSError, ValueError):
            _INBOX_SET["d"] = {}
    v = _INBOX_SET["d"].get(key, default)
    return default if v is None else v


def is_disk(ring):
    """"disk" (the fullest drive) or "disk:/mount/point" (that drive)."""
    return ring == "disk" or ring.startswith("disk:/")


def ring_order():
    """The rings that are on, outer to inner (Orb-it's System page). An entry is [ring, on] or, for a disk
    ring, [ring, on, colour]. With none on, the orb shows only the temperature dot."""
    out = []
    for item in SET.get("rings") or []:
        if not (isinstance(item, list) and len(item) in (2, 3) and isinstance(item[0], str)):
            continue
        ring = item[0]
        if is_disk(ring) and S.skip_mount(ring[5:]):
            continue                              # boot partitions never get a ring
        if (ring in RING_IDS or is_disk(ring)) and ring not in out and item[1] is True:
            out.append(ring)
            if len(item) == 3 and isinstance(item[2], str):
                RING_COLOURS[ring] = item[2]
    return out[:MAX_RINGS]
SET = TH.settings("system-orb", {
    "hot_c": 90,                   # the temperature row turns red at this (°C), and the inbox warns
    "refresh_open_s": 1,           # how often the readings update with the panel open
    "refresh_closed_s": 2,         # and with it closed (the rings on the orb)
    "monitor_app": "missioncenter",
    "rings": [["cpu", True], ["mem", True], ["gpu", True], ["disk", False]],   # outer to inner
    "temp_dot": True,              # the CPU temperature as a dot in the orb's centre
}) if hasattr(TH, "settings") else {"hot_c": 90, "refresh_open_s": 1, "refresh_closed_s": 2,
                                    "monitor_app": "missioncenter",
                                    "rings": [["cpu", True], ["mem", True], ["gpu", True]]}
RINGS = ring_order()     # outer to inner
HEADER_H = TH.HEADER_H   # both column headers use exactly this height

CSS = f"""
window {{ background-color: transparent; }}
#container {{ background-color: {BG}; color: #e6eef3; border-radius: 22px; font-family: "Noto Sans", sans-serif; padding: 4px; }}
#container.open {{ border-radius: 20px; padding: {TH.ORB_INSET}px 16px 12px {TH.ORB_INSET + 4}px; }}
#title {{ font-size: 15px; font-weight: 500; }}
#sub {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#row-name {{ font-size: 13px; }}
#row-val {{ font-size: 12px; color: rgba(230,238,243,0.7); font-feature-settings: "tnum"; }}
#small {{ font-size: 12px; color: rgba(230,238,243,0.8); font-feature-settings: "tnum"; }}
#section {{ font-size: 12px; color: #8ec5fc; font-weight: 500; }}
#proc-cpu {{ font-size: 12px; color: #8ec5fc; font-feature-settings: "tnum"; }}
#proc-mem {{ font-size: 12px; color: rgba(230,238,243,0.6); font-feature-settings: "tnum"; }}
#sep {{ background-color: rgba(255,255,255,0.1); min-height: 1px; min-width: 1px; }}
#link {{ font-size: 12px; color: rgba(230,238,243,0.7); padding: 4px 8px; border-radius: 8px; }}
#link:hover {{ background-color: rgba(255,255,255,0.1); color: #e6eef3; }}
#vm-head {{ border-radius: 10px; }}
#vm-head.hover {{ background-color: rgba(255,255,255,0.06); }}
#vm-row.expanded #vm-head {{ background-color: rgba(255,255,255,0.05); }}
#vm-btn {{ font-size: 12px; padding: 3px 9px; border-radius: 9px; background-image: none; box-shadow: none; text-shadow: none;
           background-color: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.08); color: #e6eef3; }}
#vm-btn:hover {{ background-color: rgba(255,255,255,0.12); }}
#vm-btn:disabled {{ color: rgba(230,238,243,0.35); }}
#vm-btn.danger {{ background-color: rgba(255,90,90,0.18); border-color: rgba(255,90,90,0.55); }}
#vm-prompt {{ background-color: rgba(255,194,71,0.08); border: 1px solid rgba(255,194,71,0.3); border-radius: 12px;
              padding: 8px 10px; }}
""".encode()

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}", "system-orb.pid")
GLYPH_FILES = [os.path.expanduser("~/.local/share/lines-icons/glyphs.json"),
               "/customizations/lines-icons/share/glyphs.json"]
WINBOAT_ICON = os.path.expanduser("~/.local/share/icons/Lines/scalable/apps/winboat.svg")
SAILBOAT = ('<path d="M7 2v15"/><path d="M9.5 4.2L20 2.8v11.4l-10.5-1.4z"/><path d="M14.75 3.5v10"/>'
            '<path d="M9.5 8.5H20"/><path d="M2.5 17h19l-2.8 4H5.3z"/>')


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


_GLYPHS = None


def glyph_pixbuf(name, size=16, color="#e6eef3", body=None):
    color = TH.ink(color)                                # the theme's colour (and light mode's)
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS = {}
        for p in GLYPH_FILES:
            try:
                _GLYPHS = json.load(open(p))
                break
            except Exception:
                pass
    body = body or _GLYPHS.get(name)
    if not body:
        return None
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    try:
        loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
        loader.set_size(size, size)
        loader.write(svg.encode())
        loader.close()
        return loader.get_pixbuf()
    except Exception:
        return None


def icon(name, size=16, body=None):
    pb = glyph_pixbuf(name, size, body=body)
    return Gtk.Image.new_from_pixbuf(pb) if pb else Gtk.Box()


def label(text="", name=None, xalign=0.0, ellipsize=False):
    l = Gtk.Label(label=text)
    l.set_xalign(xalign)
    if name:
        l.set_name(name)
    if ellipsize:
        l.set_ellipsize(Pango.EllipsizeMode.END)
    return l


def sep(vertical=False):
    s = Gtk.Box()
    s.set_name("sep")
    if vertical:
        s.set_margin_top(12); s.set_margin_bottom(12)
    else:
        s.set_margin_top(8); s.set_margin_bottom(8)
    return s


# ------------------------------------------------------------------ easing for smooth movement
class Eased:
    def __init__(self, widgets_to_redraw):
        self.cur, self.target, self.redraw = {}, {}, widgets_to_redraw
        self.timer = 0

    def set(self, key, value):
        self.target[key] = value
        self.cur.setdefault(key, value)
        if not self.timer:
            self.timer = GLib.timeout_add(16, self._tick)

    def get(self, key, default=0.0):
        return self.cur.get(key, default)

    def _tick(self):
        moving = False
        for k, t in self.target.items():
            c = self.cur.get(k, t)
            if abs(t - c) > 0.05:
                self.cur[k] = c + (t - c) * 0.22
                moving = True
            else:
                self.cur[k] = t
        for w in self.redraw:
            w.queue_draw()
        if not moving:
            self.timer = 0
        return moving


# ------------------------------------------------------------------ drawing
def ring_layout(n):
    """Radii (outer to inner) and line width for n rings, as fractions of the orb's size."""
    if n <= 1:
        return [0.36], 0.09
    if n == 2:
        return [0.39, 0.25], 0.075
    if n == 3:
        return [0.39, 0.28, 0.17], 0.065
    step = (0.40 - 0.13) / (n - 1)
    return [0.40 - i * step for i in range(n)], min(0.065, step * 0.62)


def draw_rings(cr, size, values):
    """values: [(percent, color_hex)] or [(percent, color_hex, hot)] outer -> inner. hot: drawn red
    (default: at HOT_AT % and above)."""
    c = size / 2
    fr, lw = ring_layout(len(values))
    radii = [size * f for f in fr]
    cr.set_line_cap(1)  # round
    cr.set_line_width(size * lw)
    for v, r in zip(values, radii):
        pct, col = v[0], v[1]
        hot = v[2] if len(v) > 2 else pct >= HOT_AT
        r_, g_, b_ = rgb(HOT_C if hot else col)
        cr.set_source_rgba(r_, g_, b_, 0.18)
        cr.arc(c, c, r, 0, 2 * math.pi)
        cr.stroke()
        if pct > 0.5:
            cr.set_source_rgb(r_, g_, b_)
            cr.arc(c, c, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(pct, 100) / 100)
            cr.stroke()


# the temperature dot: blue when cool, then green, yellow, orange, red at "Hot at"
TEMP_STOPS = ((-50, "#4fb3ff"), (-35, "#5fdc8f"), (-20, "#ffd84d"), (-10, "#ff9f5a"), (0, "#ff5a6e"))


def temp_colour(t, hot):
    """(r, g, b) for t °C, with the stops placed below the hot limit (90: 40 blue, 55 green, 70 yellow, 80 orange)."""
    stops = [(hot + d, rgb(c)) for d, c in TEMP_STOPS]
    if t <= stops[0][0]:
        return stops[0][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            k = (t - t0) / max(0.001, t1 - t0)
            return tuple(a + (b - a) * k for a, b in zip(c0, c1))
    return stops[-1][1]


def draw_temp_dot(cr, size, n_rings, t, hot, flash=None):
    """The dot in the orb's centre, inside the innermost ring (larger with no rings: then it's all the orb shows).
    flash: 0..1 while overheating (its brightness)."""
    fr, lw = ring_layout(n_rings)
    rad = size * (0.16 if n_rings == 0 else max(0.045, min(0.085, fr[-1] - lw / 2 - 0.04)))
    c = size / 2
    if flash is not None:
        r_, g_, b_ = rgb("#ff3b4f")
        cr.set_source_rgba(r_, g_, b_, 0.25 * flash)          # a glow around it while it flashes
        cr.arc(c, c, rad * 1.9, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(r_, g_, b_, 0.3 + 0.7 * flash)
    else:
        cr.set_source_rgb(*temp_colour(t, hot))
    cr.arc(c, c, rad, 0, 2 * math.pi)
    cr.fill()


_DIAL = {}                                       # (w, h, scale) -> the gauge's dial: track, ticks and numbers


def _dial(cr, w, h, cx, cy, R):
    """The parts of a gauge that never change (drawn once per size, then copied): the track, the ticks and the
    numbers. None of them overlaps the value arc, so drawing them first looks the same as drawing them between."""
    target = cr.get_target()
    try:
        scale = target.get_device_scale()
    except Exception:
        scale = (1.0, 1.0)
    key = (w, h, scale, FG)
    surf = _DIAL.get(key)
    if surf is None:
        surf = target.create_similar(cairo.CONTENT_COLOR_ALPHA, max(1, int(w)), max(1, int(h)))
        c = cairo.Context(surf)
        fr, fg, fb = FG
        c.set_line_cap(1)
        c.set_line_width(4)
        c.set_source_rgba(fr, fg, fb, 0.14)
        c.arc(cx, cy, R, math.pi, 2 * math.pi)
        c.stroke()
        # ticks every 5, labels every 25
        c.select_font_face("Noto Sans", 0, 0)
        c.set_font_size(11)
        for i in range(0, 101, 5):
            t = math.pi * (1 - i / 100)
            major = i % 10 == 0
            r1 = R - 9
            r2 = R - (18 if i % 50 == 0 else 15 if major else 12)
            c.set_line_width(1.6 if major else 1.1)
            c.set_source_rgba(fr, fg, fb, 0.75 if major else 0.35)
            c.move_to(cx + r1 * math.cos(t), cy - r1 * math.sin(t))
            c.line_to(cx + r2 * math.cos(t), cy - r2 * math.sin(t))
            c.stroke()
            if i % 25 == 0:
                rl = R - 30
                txt = str(i)
                ext = c.text_extents(txt)
                c.set_source_rgba(fr, fg, fb, 0.55)
                c.move_to(cx + rl * math.cos(t) - ext.width / 2 - ext.x_bearing, cy - rl * math.sin(t) + 4)
                c.show_text(txt)
        if len(_DIAL) > 8:
            _DIAL.clear()
        _DIAL[key] = surf
    cr.save()
    cr.set_source_surface(surf, 0, 0)
    cr.paint()
    cr.restore()


def draw_gauge(cr, w, h, pct, big, small):
    cx, cy, R = w / 2, h - 16, min(w / 2 - 30, h - 40)
    fr, fg, fb = FG
    col = rgb(HOT_C if pct >= HOT_AT else CPU_C)
    _dial(cr, w, h, cx, cy, R)
    cr.set_line_cap(1)
    # the value arc
    cr.set_line_width(4)
    if pct > 0.3:
        cr.set_source_rgb(*col)
        cr.arc(cx, cy, R, math.pi, math.pi + math.pi * min(pct, 100) / 100)
        cr.stroke()
    # needle + hub
    a = math.pi * (1 - min(pct, 100) / 100)
    rn = R - 44          # stops inside the number ring, so it never crosses a label
    cr.set_source_rgb(*col)
    cr.set_line_width(2.2)
    cr.move_to(cx, cy)
    cr.line_to(cx + rn * math.cos(a), cy - rn * math.sin(a))
    cr.stroke()
    cr.set_source_rgb(*rgb(BG))
    cr.arc(cx, cy, 4.5, 0, 2 * math.pi)
    cr.fill_preserve()
    cr.set_source_rgb(*col)
    cr.set_line_width(2)
    cr.stroke()
    # value text
    cr.select_font_face("Noto Sans", 0, 1)
    cr.set_font_size(26)
    ext = cr.text_extents(big)
    cr.set_source_rgb(fr, fg, fb)
    cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy - 34)
    cr.show_text(big)
    cr.select_font_face("Noto Sans", 0, 0)
    cr.set_font_size(11)
    ext = cr.text_extents(small)
    cr.set_source_rgba(fr, fg, fb, 0.55)
    cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy - 18)
    cr.show_text(small)


def make_bar(eased, key, color_fn):
    da = Gtk.DrawingArea()
    da.set_size_request(-1, 4)
    da.set_margin_top(5)

    def draw(w, cr):
        W = w.get_allocated_width()
        fr, fg, fb = FG
        cr.set_line_cap(1)
        cr.set_line_width(4)
        cr.set_source_rgba(fr, fg, fb, 0.12)
        cr.move_to(2, 2); cr.line_to(W - 2, 2); cr.stroke()
        v = max(0.0, min(100.0, eased.get(key)))
        if v > 0.5:
            cr.set_source_rgb(*rgb(color_fn(v)))
            cr.move_to(2, 2); cr.line_to(2 + (W - 4) * v / 100, 2); cr.stroke()
    da.connect("draw", draw)
    eased.redraw.append(da)
    return da


class FixedWidth(Gtk.Box):
    """A column exactly `width` wide, whatever it holds: the numbers in it change every second, and a longer one
    (a rate in MB/s, a high load) would otherwise widen the whole orb and shrink it back a moment later."""
    def __init__(self, width, **kw):
        super().__init__(**kw)
        self._width = width

    def do_get_preferred_width(self):
        return self._width, self._width


class Row(Gtk.Box):
    def __init__(self, glyph, name, eased=None, key=None, color=None, body=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_margin_top(6); self.set_margin_bottom(6)
        top = Gtk.Box(spacing=8)
        top.pack_start(icon(glyph, 16, body=body), False, False, 0)
        self.name_lbl = label(name, "row-name")
        top.pack_start(self.name_lbl, True, True, 0)
        self.val = label("", "row-val", 1.0, ellipsize=True)   # (a long value never widens the orb)
        top.pack_start(self.val, False, False, 0)
        self.pack_start(top, False, False, 0)
        if eased is not None:
            fn = color if callable(color) else (lambda v, c=color: HOT_C if v >= HOT_AT else c)
            self.pack_start(make_bar(eased, key, fn), False, False, 0)


# ------------------------------------------------------------------ the window
class Orb(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.open = False
        self.opened_at = 0.0
        self.cpu, self.net, self.procs, self.gpu = S.Cpu(), S.Net(), S.Procs(), S.Gpu()
        self.wb = S.WinBoat()
        self.data = {}
        self.ticks = 0
        self.hot_since, self.overheat, self.flash_t0, self.flash_timer = None, False, 0.0, 0
        self.ease = Eased([])

        GtkLayerShell.init_for_window(self)
        # "dock": Orb-it's bar detection (orbs/common/hypr_setup.py) never takes an orb for a bar
        GtkLayerShell.set_namespace(self, "dock")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.open = False
        self.place = SPOT.Place(self, "system")    # its spot (Orb-it's Placement map): anchors and margins
        self._place_corner()
        from placement import orb_zone            # (-1: on top of panels; Hyprland with a bar of yours: below it)
        GtkLayerShell.set_exclusive_zone(self, orb_zone())
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        prov = Gtk.CssProvider()
        prov.load_from_data(TH.css(CSS))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.set_name("container")
        self.add(self.box)

        # this PC and the virtual machines: side by side (preferred), or one above the other, to fit the space the
        # layout manager gives; short of room, the top processes fold away
        cols = flow.Flow(gap=16, divider=True, preferred=2, on_more=lambda: self._arrange(), fill=True)
        self.box.pack_start(cols, False, False, 0)

        # ---------------- left column: this PC
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.set_size_request(-1, -1)
        self.cols, self.left_col = cols, left
        self.panel_flow = cols
        self.header_l = Gtk.Box(spacing=10 + 12 - TH.ORB_INSET)   # titles stay in line with the rows
        self.header_l.set_size_request(-1, 36)
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(36, 36)
        self.orb.connect("draw", self._draw_orb)
        self.ease.redraw.append(self.orb)
        orb_ev = Gtk.EventBox()
        orb_ev.set_visible_window(False)
        orb_ev.set_above_child(True)      # the drawing area has its own window; keep clicks on top of it
        orb_ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        orb_ev.add(self.orb)
        orb_ev.connect("button-press-event", self._on_orb_click)
        orb_ev.orb_keys_skip = True               # the orb itself: not a stop for the keyboard (Escape closes it)
        orb_ev.set_valign(Gtk.Align.CENTER)
        self.header_l.pack_start(orb_ev, False, False, 0)
        self.orb_holder = orb_ev
        self.titles_l = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.titles_l.set_valign(Gtk.Align.CENTER)
        self.titles_l.pack_start(label("System", "title"), False, False, 0)
        self.uptime_lbl = label("", "sub")
        self.titles_l.pack_start(self.uptime_lbl, False, False, 0)
        self.header_l.pack_start(self.titles_l, False, False, 0)
        left.pack_start(self.header_l, False, False, 0)

        self.body_l = FixedWidth(268, orientation=Gtk.Orientation.VERTICAL)
        self.body_l.set_margin_start(12 - TH.ORB_INSET)     # the panel's left padding is small for the orb
        self.body_l.pack_start(sep(), False, False, 0)
        self.gauge_l = self._gauge("cpu_g", lambda: self.data.get("gauge_l", ("", "")))
        self.body_l.pack_start(self.gauge_l, False, False, 0)
        self.r_cpu = Row("cpu", "CPU", self.ease, "cpu", CPU_C)
        self.r_mem = Row("memory-stick", "Memory", self.ease, "mem", MEM_C)
        self.r_gpu = Row("gpu", "GPU", self.ease, "gpu", GPU_C)
        self.r_disk = Row("hard-drive", "Disk /", self.ease, "disk", DISK_C)
        self.r_temp = Row("thermometer", "CPU temp", self.ease, "temp", lambda v: HOT_C if v >= SET["hot_c"] else TEMP_C)
        for r in (self.r_cpu, self.r_mem, self.r_gpu, self.r_disk, self.r_temp):
            self.body_l.pack_start(r, False, False, 0)
        line = Gtk.Box(spacing=12)
        line.set_margin_top(8); line.set_margin_bottom(4)
        # the numbers change every second: none of them may widen the orb (they shorten with … at the very most),
        # and the two rates keep a fixed slot, so the line doesn't shift as they change
        self.net_down, self.net_up = label("", "small", ellipsize=True), label("", "small", ellipsize=True)
        self.load_lbl = label("", "small", 1.0, ellipsize=True)
        for l in (self.net_down, self.net_up):
            l.set_width_chars(8)
        for g, l in (("arrow-down", self.net_down), ("arrow-up", self.net_up)):
            b = Gtk.Box(spacing=4); b.pack_start(icon(g, 14), False, False, 0); b.pack_start(l, False, False, 0)
            line.pack_start(b, False, False, 0)
        b = Gtk.Box(spacing=4); b.pack_start(icon("activity", 14), False, False, 0); b.pack_start(self.load_lbl, False, False, 0)
        line.pack_end(b, False, False, 0)
        self.body_l.pack_start(line, False, False, 0)
        self.body_l.pack_start(sep(), False, False, 0)
        self.proc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.body_l.pack_start(self.proc_box, False, False, 0)
        self.proc_box.pack_start(label("Top processes", "section"), False, False, 0)
        self.proc_rows = []
        for _ in range(3):
            r = Gtk.Box(spacing=0)
            r.set_margin_top(3); r.set_margin_bottom(3)
            n, c, m = (label("", "row-name", ellipsize=True), label("", "proc-cpu", 1.0, ellipsize=True),
                       label("", "proc-mem", 1.0, ellipsize=True))
            n.set_name("small")
            c.set_size_request(52, -1); m.set_size_request(70, -1)
            r.pack_start(n, True, True, 0); r.pack_start(c, False, False, 0); r.pack_start(m, False, False, 0)
            self.proc_rows.append((n, c, m))
            self.proc_box.pack_start(r, False, False, 0)
        left.pack_start(self.body_l, False, False, 0)

        # ---------------- right column: virtual machines (vms.py). Every machine you've added is a row;
        # one is expanded (its gauge, use and buttons), and clicking another row expands that one instead.
        self.right = FixedWidth(268, orientation=Gtk.Orientation.VERTICAL)
        header_r = Gtk.Box(spacing=10)
        header_r.set_size_request(-1, 36)
        slot = Gtk.Box()
        slot.set_size_request(36, 36)                # same slot as the orb, so both headers line up
        vm_img = icon("boxes", 22)
        vm_img.set_halign(Gtk.Align.CENTER); vm_img.set_valign(Gtk.Align.CENTER)
        slot.pack_start(vm_img, True, True, 0)
        header_r.pack_start(slot, False, False, 0)
        tr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        tr.set_valign(Gtk.Align.CENTER)
        tr.pack_start(label("Virtual machines", "title"), False, False, 0)
        self.vm_sub = label("", "sub")
        tr.pack_start(self.vm_sub, False, False, 0)
        header_r.pack_start(tr, False, False, 0)
        self.right.pack_start(header_r, False, False, 0)
        self.header_r, self.sep_r = header_r, sep()
        self.right.pack_start(self.sep_r, False, False, 0)
        self.vm_prompt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.vm_prompt.set_name("vm-prompt")
        self.vm_prompt.set_margin_bottom(8)
        self.vm_prompt.set_no_show_all(True)
        self.right.pack_start(self.vm_prompt, False, False, 0)
        self.vm_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.right.pack_start(self.vm_list, False, False, 0)
        # the expanded machine's details: one set, moved under whichever row is expanded
        self.vm_detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.vm_detail.set_margin_start(6); self.vm_detail.set_margin_end(2); self.vm_detail.set_margin_bottom(6)
        self.gauge_r = self._gauge("vm_cpu_g", lambda: self.data.get("gauge_r", ("", "")))
        self.gauge_r.set_size_request(248, 128)
        self.gauge_r.set_no_show_all(True)
        self.vm_detail.pack_start(self.gauge_r, False, False, 0)
        self.w_cpu = Row("cpu", "CPU", self.ease, "vm_cpu", CPU_C)
        self.w_mem = Row("memory-stick", "Memory", self.ease, "vm_mem", MEM_C)
        self.w_disk = Row("hard-drive", "Disk", self.ease, "vm_disk", DISK_C)
        self.w_host = Row("server", "On this PC")
        self.w_rdp = Row("monitor-cog", "Remote desktop")
        for r in (self.w_cpu, self.w_mem, self.w_disk, self.w_host, self.w_rdp):
            r.set_no_show_all(True)
            for c in r.get_children():
                c.show_all()
            self.vm_detail.pack_start(r, False, False, 0)
        self.vm_note = label("", "small")
        self.vm_note.set_line_wrap(True)
        self.vm_note.set_max_width_chars(34)
        self.vm_note.set_margin_top(4)
        self.vm_note.set_no_show_all(True)
        self.vm_detail.pack_start(self.vm_note, False, False, 0)
        self.vm_buttons = Gtk.Box(spacing=6)
        self.vm_buttons.set_margin_top(8)
        self.vm_detail.pack_start(self.vm_buttons, False, False, 0)

        # ---------------- footers: one per column, at the bottom of it, so the vertical
        # divider runs unbroken past the buttons and each column has its own short line.
        self.link_mon = self._link("Open System Monitor", self.open_system_monitor)
        self.link_vms = self._link("Manage in Orb-it", self.open_orbit)
        self.footer_l = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.footer_l.set_margin_start(12 - TH.ORB_INSET)
        self.footer_l.pack_start(sep(), False, False, 0)
        self.footer_l.pack_start(self.link_mon, False, False, 0)
        left.pack_end(self.footer_l, False, False, 0)
        footer_r = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        footer_r.pack_start(sep(), False, False, 0)
        footer_r.pack_start(self.link_vms, False, False, 0)
        self.right.pack_end(footer_r, False, False, 0)
        self.footer_r = footer_r
        cols.add_block(left, fold=self.proc_box, fold_name="Top processes")
        cols.add_block(self.right)
        self._vm_init()
        self._orient()

        # ---------------- behaviour
        self.connect("key-press-event", lambda w, e: (self.set_open(False), True)[1] if e.keyval == Gdk.KEY_Escape else False)
        self.connect("notify::is-active", self._on_active)
        self.connect("size-allocate", self._on_size)
        self.link = OrbLink("system", lambda: self.set_open(False), self._grab_focus,
                            lambda: self.open, self.is_active) if OrbLink else None
        self.layouts = OL.Client("system", self.place, self._apply_layout, self.link) if OL else None
        _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (self._shortcut(), True)[1])
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            _signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (Gtk.main_quit(), False)[1])

        self.show_all()
        if not self.place.placed:
            self.hide()                           # no spot on this screen
        self._apply_open_state()
        self.refresh()
        GLib.timeout_add(1000, self._tick)

    # ---------------- small builders
    def _gauge(self, key, texts):
        da = Gtk.DrawingArea()
        da.set_size_request(260, 140)
        da.set_halign(Gtk.Align.CENTER)
        da.connect("draw", lambda w, cr: draw_gauge(cr, w.get_allocated_width(), w.get_allocated_height(),
                                                    self.ease.get(key), *texts()))
        self.ease.redraw.append(da)
        return da

    def _link(self, text, cb):
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        l = label(text, "link", 0.5)
        ev.add(l)
        ev.connect("button-press-event", lambda *a: (cb(), self.set_open(False), True)[2])
        ev.connect("enter-notify-event", lambda *a: l.set_state_flags(Gtk.StateFlags.PRELIGHT, False))
        ev.connect("leave-notify-event", lambda *a: l.unset_state_flags(Gtk.StateFlags.PRELIGHT))
        return ev

    # ---------------- open / close
    def start_copies(self):
        """The orb on every other screen it has a spot on (Orb-it's Placement map): a click on one opens the
        panel on that screen."""
        try:
            self.copies = SPOT.Copies(self, self.place, self._draw_orb, watch=self.orb, is_open=lambda: self.open,
                                     open_=lambda: self.set_open(True), close=lambda: self.set_open(False),
                                     settle=self._place_corner, inner=36)
        except Exception as e:                   # never a reason for the orb not to run on its own screen
            print("copies:", e, file=sys.stderr)
        return False

    def _shortcut(self):
        """Its keyboard shortcut: open on the screen the mouse is on (or close it there)."""
        if getattr(self, "copies", None):
            self.copies.shortcut()
        else:
            self.toggle()

    def toggle(self):
        if not self.place.placed:
            return                                # no spot on this screen: nothing to open
        self.set_open(not self.open)

    def _orient(self, v=None, h=None, drop=False, row=False):
        """Which way the panel opens: down or up (from the bottom: the headers at the bottom of each column, the
        links at the top), right or left (the orb's column on the right). Toward the middle of the screen unless
        that's crowded (see _arrange). drop: past the row of orbs, with the orb left in the row (a stand-in); with row,
        the panel stays in line with the orbs and the orb sits along its header, between the titles and the virtual
        machines."""
        v, h = v or self.place.v, h or self.place.h
        if not hasattr(self, "_built"):                   # how it was built (opening down and to the right)
            self._built = [(col, [(ch, col.child_get_property(ch, "pack-type")) for ch in col.get_children()])
                           for col in (self.left_col, self.right)]
            self._foot_kids = {f: f.get_children() for f in (self.footer_l, self.footer_r)}
            self._body_line = self.body_l.get_children()[0]
        if v != getattr(self, "_cur_v", "down"):
            P = Gtk.PackType
            up = v == "up"
            for (col, kids), head, head_sep, foot in zip(self._built, (self.header_l, self.header_r),
                                                          (None, self.sep_r), (self.footer_l, self.footer_r)):
                if up:
                    col.child_set_property(foot, "pack-type", P.START)
                    col.reorder_child(foot, 0)
                    col.child_set_property(head, "pack-type", P.END)
                    col.reorder_child(head, 1)            # the first packed at the end is the bottom-most
                    if head_sep is not None:
                        col.child_set_property(head_sep, "pack-type", P.END)
                        col.reorder_child(head_sep, 2)
                else:
                    for i, (ch, pt) in enumerate(kids):
                        if ch.get_parent() is col:
                            col.child_set_property(ch, "pack-type", pt)
                            col.reorder_child(ch, i)
                for f, fk in self._foot_kids.items():     # each footer's line on the panel side of its link
                    for i, ch in enumerate(reversed(fk) if up else fk):
                        f.reorder_child(ch, i)
            n = len(self.body_l.get_children())
            self.body_l.reorder_child(self._body_line, n - 1 if up else 0)
            self._cur_v = v
        SPOT.panel_padding(self, v, h, 12 if drop and not row else TH.ORB_INSET, 16 if drop else TH.ORB_INSET + 4,
                           12, 16)
        for row_ in (self.header_l, self.header_r):
            SPOT.mirror_row(row_, h == "left")
        self.cols.arrange(None, up=v == "up", mirror=h == "left")   # columns outward from the orb
        for lbl in self.titles_l.get_children():
            lbl.set_xalign(1.0 if h == "left" else 0.0)
        for w in (self.body_l, self.footer_l):
            w.set_margin_start(0 if h == "left" else 12 - TH.ORB_INSET)
            w.set_margin_end(12 - TH.ORB_INSET if h == "left" else 0)
        self.orb_holder.set_visible(not drop)
        inset = (12 - TH.ORB_INSET) if drop else 0        # no orb beside the titles: in line with the rows below
        self.titles_l.set_margin_start(0 if h == "left" else inset)
        self.titles_l.set_margin_end(inset if h == "left" else 0)
        self._v, self._h, self._drop = v, h, drop

    def _arrange(self):
        """Open toward the middle, else toward the other side, else past the row of orbs: whichever covers no
        other orb or open panel (placement.arrange)."""
        up, mirror = getattr(self, "_v", "down") == "up", getattr(self, "_h", "right") == "left"
        sizes, costs = self.cols.sizes(self, up, mirror)  # every way the two sections can be arranged
        self._offered = {str(k): tuple(v) for k, v in sizes.items()}
        cur = None
        if self.layouts:                                  # the layout manager's answer (straight back)
            titles = self.titles_l.get_preferred_width()[1] - self.titles_l.get_margin_start() \
                - self.titles_l.get_margin_end() + (12 - TH.ORB_INSET) + 16
            other = 0
            if self.right.get_visible():                  # the virtual machines' column, from its divider on
                other = 2 * self.cols.get_spacing() + 1 + self.right.get_preferred_width()[1] + 8
            cur = self.layouts.want(True, sizes, block=(titles, other), costs=costs)   # orb can sit along the header
        if cur is None:                                   # no manager: worked out here
            mon, (W, H) = self.place.monitor()
            order = sorted(sizes, key=lambda k: costs.get(k, 0))
            v, h, drop, shape, rect = SPOT.arrange(self.place.spot or "t1", W, H, {k: sizes[k] for k in order},
                                                   SPOT.peers_on_screen(self.link))
            cur = {"v": v, "h": h, "drop": drop, "shape": shape, "rect": rect}
        self._apply_layout(cur)

    def _size_changed(self):
        self._resize_id = 0
        if self.open:
            _m, nat = self.get_preferred_size()
            sent = getattr(self, "_sent_size", (0, 0))
            if abs(nat.width - sent[0]) > 8 or abs(nat.height - sent[1]) > 8:
                self._arrange()
        return False

    def _apply_layout(self, e):
        """Where the layout manager puts the panel: which way it opens, past the row or not, and where."""
        if not self.open:
            return
        self._orient(e["v"], e["h"], e["drop"], e.get("row", False))
        self.cols.apply(e.get("shape"), up=e["v"] == "up", mirror=e["h"] == "left")
        # the size the manager was given for this arrangement: when the panel's real size drifts from it (the
        # virtual machines' details filling in), it asks again (see _size_changed)
        _m, nat = self.get_preferred_size()
        self._sent_size = getattr(self, "_offered", {}).get(str(e.get("shape")), (nat.width, nat.height))
        self.resize(1, 1)
        rect = tuple(e["rect"]) if e.get("rect") else None
        self.place.apply(True, v=e["v"], h=e["h"], drop=e["drop"], rect=rect)
        self._rect = rect
        if e["drop"]:
            if not getattr(self, "standin", None):
                self.standin = SPOT.StandIn(self, self._draw_orb, lambda ev: self.set_open(False) if ev.button == 1 else None,
                                            inner=36)
                self.ease.redraw.append(self.standin.area)
            self.standin.show(self.place)
        elif getattr(self, "standin", None):
            self.standin.hide()

    def _place_corner(self):
        if not self.open:
            if getattr(self, "_drop", False) or getattr(self, "_v", self.place.v) != self.place.v \
                    or getattr(self, "_h", self.place.h) != self.place.h:
                self._orient()                            # closed: back to its own way round
            if getattr(self, "standin", None):
                self.standin.hide()
        self.place.apply(self.open, v=getattr(self, "_v", None), h=getattr(self, "_h", None),
                         drop=getattr(self, "_drop", False))

    def set_open(self, value):
        if value == self.open:
            return
        self.open = value
        self._place_corner()
        if value:
            self.opened_at = time.monotonic()
            self.refresh()
            self.poll_vms()
        self._apply_open_state()
        if value:
            self._arrange()
        else:
            self.cols.reset()
            if self.layouts:
                self.layouts.want(False)
        if not value and getattr(self, "copies", None):
            self.copies.closed()                  # (on another screen: back home, and its copy shows there again)

    def _apply_open_state(self):
        ctx = self.box.get_style_context()
        (ctx.add_class if self.open else ctx.remove_class)("open")
        self.header_l.set_size_request(-1, HEADER_H if self.open else 36)
        for w in (self.titles_l, self.body_l, self.footer_l):
            w.set_visible(self.open)
        self._sync_vm_visibility()
        if self.open and self.link:
            self.link.opening()                   # the orb losing focus to us stays open
        keys = self.open and not (self.link and self.link.opened_by_hover())   # opened by the mouse: no keyboard
        orb_keyboard.keys(self, GtkLayerShell, keys)     # (a click elsewhere can still take it: see orb_keyboard)
        if keys:
            self.present()
        self.resize(1, 1)
        if self.link:
            self.link.announce()

    def _sync_vm_visibility(self):
        """The column shows while the panel is open, it's turned on in Orb-it, and there's a machine in it
        or one to ask about."""
        st = self.vm_settings
        show = self.open and st["show"] and bool(st["added"] or self._vm_new())
        changed = show != self.right.get_visible()
        self.right.set_visible(show)
        for w in self.right.get_children()[0:1]:
            w.set_size_request(-1, HEADER_H)
        if changed:
            self.resize(1, 1)

    def _on_active(self, w, _):
        if self.link:
            self.link.announce()
        if not self.is_active() and self.open and time.monotonic() - self.opened_at > 0.4:
            if self.link:
                self.link.focus_lost()            # closes everything unless focus went to another orb
            else:
                self.set_open(False)

    def _grab_focus(self):
        orb_keyboard.take(self, GtkLayerShell)
        self.present()

    def _on_size(self, w, alloc):
        if self.open and not getattr(self, "_resize_id", 0):     # its panel grew or shrank (a machine row opened):
            self._resize_id = GLib.idle_add(self._size_changed)  # the layout manager may move things for it
        if self.link and alloc.width != self.link.width:     # open or closed: the previews keep clear of it
            self.link.announce(alloc.width)

    def _on_orb_click(self, w, ev):
        if ev.button == 1:
            self.toggle()
        elif ev.button == 3:
            self.open_system_monitor()
        return True

    # ---------------- actions
    @staticmethod
    def _spawn(argv):
        if argv and shutil.which(argv[0]):
            subprocess.Popen(argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        return False

    def open_system_monitor(self):
        try:                                          # the one you picked, else whichever is installed
            import orb_desktop
            argv = orb_desktop.system_monitor(SET["monitor_app"])
            if argv and self._spawn(argv):
                return
        except ImportError:
            pass
        app = (SET["monitor_app"] or "").split()
        if app and app[0] in ("htop", "btop"):        # a terminal program: in a terminal
            try:
                import orb_desktop
                app = orb_desktop.terminal(app) or app
            except Exception:
                app = ["kitty"] + app
        (app and self._spawn(app)) or self._spawn(["missioncenter"]) or self._spawn(["gnome-system-monitor"])

    def open_winboat(self):
        """Same as clicking WinBoat's tray icon in the pill: ask the tray item to activate.
        Falls back to starting the WinBoat app itself (it brings its window forward if it's
        already running). Runs beside the orb, not in it: if WinBoat is hung, its tray icon
        doesn't answer for a few seconds, and the orb shouldn't freeze while it waits."""
        if getattr(self, "_winboat_busy", False):
            return                                    # already on its way
        self._winboat_busy = True

        def work():
            try:
                if self._activate_tray_item("winboat"):
                    return
                for cmd in (["/usr/lib64/winboat/winboat"], ["/usr/lib/winboat/winboat"],
                            ["/opt/winboat/winboat"], ["winboat"]):
                    if self._spawn(cmd):
                        return
            finally:
                self._winboat_busy = False
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _click_menu_item(bus, name, menu_path):
        """Find an "Open…"/"Show…" entry in a tray icon's menu (dbusmenu) and click it."""
        try:
            try:
                bus.call_sync(name, menu_path, "com.canonical.dbusmenu", "AboutToShow", GLib.Variant("(i)", (0,)),
                              GLib.VariantType("(b)"), Gio.DBusCallFlags.NONE, 300, None)
            except GLib.Error:
                pass
            layout = bus.call_sync(name, menu_path, "com.canonical.dbusmenu", "GetLayout",
                                   GLib.Variant("(iias)", (0, -1, [])), GLib.VariantType("(u(ia{sv}av))"),
                                   Gio.DBusCallFlags.NONE, 500, None).unpack()[1]
        except GLib.Error:
            return False
        import re as _re
        want = _re.compile(r"\b(open|show|restore)\b", _re.I)
        avoid = _re.compile(r"\b(quit|exit|stop|close|hide|settings|log)\b", _re.I)

        def walk(node):
            item_id, props, children = node
            lbl = str(props.get("label", "")).replace("_", "")
            if item_id != 0 and props.get("enabled", True) and props.get("visible", True) \
                    and want.search(lbl) and not avoid.search(lbl) and not children:
                return item_id
            for ch in children:
                found = walk(ch)
                if found is not None:
                    return found
            return None

        item = walk(layout)
        if item is None:
            return False
        try:
            bus.call_sync(name, menu_path, "com.canonical.dbusmenu", "Event",
                          GLib.Variant("(isvu)", (item, "clicked", GLib.Variant("s", ""), int(time.time()))),
                          None, Gio.DBusCallFlags.NONE, 500, None)
            return True
        except GLib.Error:
            return False

    @staticmethod
    def _activate_tray_item(keyword):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            items = bus.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher",
                                  "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")),
                                  GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        except GLib.Error:
            return False
        for svc in items:
            name, path = (svc.split("/", 1)[0], "/" + svc.split("/", 1)[1]) if "/" in svc else (svc, "/StatusNotifierItem")
            try:
                props = bus.call_sync(name, path, "org.freedesktop.DBus.Properties", "GetAll",
                                      GLib.Variant("(s)", ("org.kde.StatusNotifierItem",)), GLib.VariantType("(a{sv})"),
                                      Gio.DBusCallFlags.NONE, 500, None).unpack()[0]
            except GLib.Error:
                continue
            if keyword not in (str(props.get("Id", "")) + " " + str(props.get("Title", ""))).lower():
                continue
            # 1. the tray menu's own "Open"/"Show" item, which is what you'd click in the pill
            menu_path = str(props.get("Menu", "") or "")
            if menu_path and Orb._click_menu_item(bus, name, menu_path):
                return True
            # 2. otherwise activate the icon itself
            for method in ("Activate", "SecondaryActivate"):
                try:
                    bus.call_sync(name, path, "org.kde.StatusNotifierItem", method, GLib.Variant("(ii)", (0, 0)),
                                  None, Gio.DBusCallFlags.NONE, 500, None)
                    return True
                except GLib.Error:
                    continue
        return False

    # ---------------- data
    def _tick(self):
        self.ticks += 1
        every = max(1, SET["refresh_open_s"] if self.open else SET["refresh_closed_s"])
        if self.ticks % every == 0:
            self.refresh()
        if self.open and self.ticks % 4 == 0:
            self.poll_vms()
        if self.open and self.vm_expanded == "winboat" and self.ticks % 2 == 0:
            self.poll_winboat()
        if self.open and self.vm_expanded == "winboat" and self.ticks % 5 == 0:
            self.poll_container()
        return True

    def run_async(self, argv, cb):
        if not argv or not shutil.which(argv[0]):
            return
        try:
            p = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return

        def done(proc, res):
            try:
                ok, out, _ = proc.communicate_utf8_finish(res)
                if ok and proc.get_successful():
                    cb(out)
            except GLib.Error:
                pass
        p.communicate_utf8_async(None, None, done)

    def refresh(self):
        cpu = self.cpu.percent()
        mem = S.memory()
        if self.gpu.nvidia and (self.open or self.ticks % 4 == 0):
            self.run_async(S.Gpu.NVIDIA_CMD, lambda out: setattr(self.gpu, "nv_last", S.Gpu.parse_nvidia(out)))
        gpu = self.gpu.read() if self.gpu.present else None
        self.ease.set("cpu", cpu)
        self.ease.set("mem", mem["pct"])
        if gpu:
            self.ease.set("gpu", gpu["pct"])
        tips = {"cpu": f"CPU {cpu:.0f}%", "mem": f"Memory {mem['pct']:.0f}%"}
        if gpu:
            tips["gpu"] = f"GPU {gpu['pct']:.0f}%"
        for ring in RINGS:                              # each disk ring: the fullest drive, or the one picked
            if not is_disk(ring):
                continue
            fd = S.fullest_disk() if ring == "disk" else S.drive_at(ring[5:])
            self.data["ring:" + ring] = fd
            if fd:
                self.ease.set("ring:" + ring, fd["pct"])
                tips[ring] = f"Disk {fd['pct']:.0f}% ({fd['path']})"
            else:
                tips[ring] = f"Disk {ring[5:]}: not mounted"
        dot = None
        if SET.get("temp_dot", True):
            dot = S.cpu_temp()
            if dot is None:
                dot = S.hottest_temp()[0]
        self._temp_dot(dot)
        parts = [tips[k] for k in RINGS if k in tips]
        if dot is not None:
            parts.append(("" if parts else "Temperature ") + f"{dot:.0f}°C" + ("  ·  overheating" if self.overheat else ""))
        tip = "  ·  ".join(parts) or f"CPU {cpu:.0f}%  ·  Memory {mem['pct']:.0f}%"
        self.orb.set_tooltip_text(tip)
        self.data["gpu_present"] = bool(gpu)
        if not self.open:
            return

        freq, temp = S.cpu_freq_ghz(), S.cpu_temp()
        self.ease.set("cpu_g", cpu)
        sub = " · ".join(x for x in ["CPU", f"{freq:.1f} GHz" if freq else None, f"{temp:.0f}°C" if temp else None] if x)
        self.data["gauge_l"] = (f"{cpu:.0f}%", sub)
        self.uptime_lbl.set_text(S.fmt_uptime(S.uptime_seconds()))
        self.r_cpu.val.set_text(f"{cpu:.0f}% · {S.NCPU} threads")
        self.r_mem.val.set_text(f"{S.fmt_gib(mem['used'])} / {S.fmt_gib(mem['total'])} GB")
        self.r_gpu.set_visible(bool(gpu))
        if gpu:
            bits = [f"{gpu['pct']:.0f}%"]
            if gpu.get("temp"):
                bits.append(f"{gpu['temp']:.0f}°C")
            if gpu.get("vram_total"):
                bits.append(f"{S.fmt_gib(gpu['vram_used'])} GB")
            self.r_gpu.val.set_text(" · ".join(bits))
        d = S.disk("/")
        if d:
            self.ease.set("disk", d["pct"])
            self.r_disk.val.set_text(f"{d['used'] / 1e9:.0f} / {d['total'] / 1e9:.0f} GB")
        if temp is not None:
            self.ease.set("temp", temp)                  # bar scale 0-100 °C
            self.r_temp.val.set_text(f"{temp:.0f}°C")
        else:
            self.ease.set("temp", 0)
            self.r_temp.val.set_text("No sensor")
        down, up = self.net.rates()
        self.net_down.set_text(S.fmt_rate(down))
        self.net_up.set_text(S.fmt_rate(up))
        self.load_lbl.set_text(" ".join(f"{x:.2f}" if x < 10 else f"{x:.1f}" for x in os.getloadavg()))
        for (n, c, m), row in zip(self.proc_rows, self.procs.top(3) + [("", 0, 0)] * 3):
            n.set_text(row[0]); c.set_text(f"{row[1]:.1f}%" if row[0] else ""); m.set_text(S.fmt_bytes(row[2]) if row[0] else "")

    def poll_winboat(self):
        self.wb.poll_async(self._winboat_updated)

    def poll_container(self):
        if self.wb.online:
            self.run_async(self.wb.stats_cmd(), lambda out: (self.wb.parse_stats(out), self._winboat_updated()))

    def _winboat_updated(self):
        """WinBoat's guest API answered (or didn't): its numbers show while WinBoat is expanded."""
        if self.vm_expanded == "winboat" and self.vm_shown.get("winboat"):
            self._fill_detail(self.vm_shown["winboat"])

    # ---------------- virtual machines (vms.py)
    VM_DOT = {"running": TH.color("green"), "paused": TH.color("amber"), "starting": TH.color("heading"), "stopping": TH.color("heading"),
              "pausing": "#8ec5fc", "resuming": "#8ec5fc", "missing": "#ff5a5a", "unreachable": "#ff5a5a"}
    VM_PENDING = {"start": ("starting", ("running",)), "stop": ("stopping", ("off", "saved")),
                  "pause": ("pausing", ("paused",)), "resume": ("resuming", ("running",))}
    VM_VERBS = {"start": "start", "stop": "shut down", "pause": "pause", "resume": "resume"}

    def _vm_init(self):
        self.finder = V.Finder() if V else None
        self.vm_settings = V.load() if V else {"show": False, "ask": False, "added": [], "ignored": [], "proxmox": []}
        self.vm_found = {}            # id -> machine, from the last look
        self.vm_shown = {}            # id -> the machine as its row shows it (with details if expanded)
        self.vm_rows = {}             # id -> its row
        self.vm_order = []
        self.vm_expanded = None
        self.vm_pending = {}          # id -> (passing state, wanted states, give up at)
        self.vm_notes = {}            # id -> a line about the last thing that went wrong
        self.vm_armed = None          # (id, time) after one click on Shut down
        self._vm_busy = False
        self._vm_looked = False

    def _vm_new(self):
        """Machines found that you haven't added or said no to (only if Orb-it is set to ask)."""
        st = self.vm_settings
        if not st["ask"]:
            return []
        known = {x["id"] for x in st["added"]} | {x["id"] for x in st["ignored"]}
        return [m for m in self.vm_found.values() if m["id"] not in known]

    def poll_vms(self):
        if not self.finder:
            return
        if self._vm_busy:
            self._vm_again = True             # look again as soon as this one's done (a row was just expanded)
            return
        self._vm_again = False
        self._vm_busy = True
        exp = self.vm_expanded

        def work():
            st, found, det = V.load(), {}, None
            try:
                found = self.finder.find(st) if st["show"] else {}
                ids = [x["id"] for x in st["added"]]
                for i in ids:                         # paused? (only these kinds need asking one by one)
                    if i in found and i != exp and found[i]["kind"] in ("proxmox", "boxes"):
                        found[i]["state"] = self.finder.exact_state(found[i])
                want = exp if exp in ids else (ids[0] if ids else None)
                if want in found:
                    det = self.finder.detail(found[want])
            except Exception:
                pass
            GLib.idle_add(lambda: (self._vms_updated(st, found, det), False)[1])
        threading.Thread(target=work, daemon=True).start()

    def _vms_updated(self, st, found, det):
        self._vm_busy = False
        if getattr(self, "_vm_again", False) and self.open:
            GLib.idle_add(lambda: (self.poll_vms(), False)[1])
        self._vm_looked = True
        self.vm_settings, self.vm_found = st, found
        now = time.monotonic()
        for mid, (_passing, wanted, until) in list(self.vm_pending.items()):
            m = det if det and det["id"] == mid else found.get(mid)
            if now > until or (m and m["state"] in wanted):
                del self.vm_pending[mid]
        ids = [x["id"] for x in st["added"]]
        if self.vm_expanded not in ids:
            self.vm_expanded = ids[0] if ids else None
        self.vm_shown = {}
        for x in st["added"]:
            m = found.get(x["id"])
            if m is None:
                kind_problem = any(k.split(":")[0] == x["kind"] for k in self.finder.problems)
                m = {"id": x["id"], "kind": x["kind"], "name": x["name"],
                     "where": V.KIND_NAMES.get(x["kind"], x["kind"]),
                     "state": "unreachable" if kind_problem else "missing"}
            if det and det["id"] == x["id"]:
                m = det
            self.vm_shown[x["id"]] = m
        if ids != self.vm_order:
            self._vm_build_rows(ids)
        for mid in ids:
            self._vm_show_row(mid)
        if self.vm_expanded:
            self._fill_detail(self.vm_shown[self.vm_expanded])
        self._vm_prompt_update()
        running = sum(1 for m in self.vm_shown.values() if self._vm_state(m) in ("running", "paused"))
        self.vm_sub.set_text(f"{running} running · {len(ids)} in the panel" if ids else "None added yet")
        self._sync_vm_visibility()
        return False

    def _vm_state(self, m):
        p = self.vm_pending.get(m["id"])
        return p[0] if p else m["state"]

    # the rows
    def _vm_build_rows(self, ids):
        for c in self.vm_list.get_children():
            if self.vm_detail.get_parent() is not None and self.vm_detail.get_parent().get_parent() is c:
                self.vm_detail.get_parent().remove(self.vm_detail)
            self.vm_list.remove(c)
        self.vm_rows = {}
        for mid in ids:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            row.set_name("vm-row")
            head = Gtk.EventBox()
            head.set_name("vm-head")
            line = Gtk.Box(spacing=10)
            line.set_margin_start(6); line.set_margin_end(6); line.set_margin_top(5); line.set_margin_bottom(5)
            dot = Gtk.DrawingArea()
            dot.set_size_request(10, 10)
            dot.set_valign(Gtk.Align.CENTER)
            dot.color = "#6b7682"
            dot.connect("draw", self._draw_vm_dot)
            line.pack_start(dot, False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            name = label("", "row-name", ellipsize=True)
            sub = label("", "sub", ellipsize=True)
            words.pack_start(name, False, False, 0)
            words.pack_start(sub, False, False, 0)
            line.pack_start(words, True, True, 0)
            chev = Gtk.Image()
            line.pack_end(chev, False, False, 0)
            head.add(line)
            head.connect("button-press-event", lambda w, e, i=mid: (self._vm_expand(i), True)[1])
            head.connect("enter-notify-event", lambda w, e: (w.get_style_context().add_class("hover"), False)[1]
                         if len(self.vm_order) > 1 else False)      # (one machine: nothing to pick)
            head.connect("leave-notify-event", lambda w, e: (w.get_style_context().remove_class("hover"), False)[1]
                         if e.detail != Gdk.NotifyType.INFERIOR else False)
            row.pack_start(head, False, False, 0)
            slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            row.pack_start(slot, False, False, 0)
            row.parts = {"dot": dot, "name": name, "sub": sub, "chev": chev, "slot": slot, "head": head}
            self.vm_list.pack_start(row, False, False, 0)
            self.vm_rows[mid] = row
        self.vm_order = list(ids)
        self.vm_list.show_all()

    def _draw_vm_dot(self, w, cr):
        cr.arc(5, 5, 4.5, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb(w.color))
        cr.fill()

    def _vm_show_row(self, mid):
        row, m = self.vm_rows.get(mid), self.vm_shown.get(mid)
        if row is None or m is None:
            return
        state = self._vm_state(m)
        p = row.parts
        p["name"].set_text(m["name"])
        where = (self.wb.version or "Windows") if m["kind"] == "winboat" else m.get("where", "")
        p["sub"].set_text(f"{where} · {V.STATE_NAMES.get(state, state)}")
        p["dot"].color = self.VM_DOT.get(state, "#6b7682")
        p["dot"].queue_draw()
        open_ = mid == self.vm_expanded
        p["chev"].set_from_pixbuf(glyph_pixbuf("chevron-down" if open_ else "chevron-right", 14, "#9aa4ae"))
        many = len(self.vm_order) > 1                 # one machine: always open, so no arrow and nothing to click
        p["chev"].set_visible(many)
        p["head"].orb_keys_skip = not many            # (nor a stop for the keyboard)
        if not many:
            p["head"].get_style_context().remove_class("hover")
        ctx = row.get_style_context()
        (ctx.add_class if open_ else ctx.remove_class)("expanded")
        if open_ and self.vm_detail.get_parent() is not p["slot"]:
            if self.vm_detail.get_parent() is not None:
                self.vm_detail.get_parent().remove(self.vm_detail)
            p["slot"].pack_start(self.vm_detail, False, False, 0)
            self.vm_detail.show()

    def _vm_expand(self, mid):
        if mid == self.vm_expanded:
            return
        self.vm_expanded = mid
        self.vm_armed = None
        for i in self.vm_order:
            self._vm_show_row(i)
        self._fill_detail(self.vm_shown.get(mid, {}), fresh=True)
        self.resize(1, 1)
        self.poll_vms()                               # its use and exact state, now
        if mid == "winboat":
            self.wb.reload_config()
            self.poll_winboat()

    # the expanded one
    def _fill_detail(self, m, fresh=False):
        if not m:
            return
        state = self._vm_state(m)
        live = state in ("running", "paused")
        u = (m.get("usage") or {}) if not fresh else {}
        guest = m["kind"] == "winboat" and self.wb.online and self.wb.metrics
        note = self.vm_notes.get(m["id"], "")
        # the gauge and the bars
        show_use = live and (bool(u) or bool(guest))
        self.gauge_r.set_visible(show_use)
        for r in (self.w_cpu, self.w_mem, self.w_disk, self.w_host, self.w_rdp):
            r.set_visible(False)
        if guest:
            mt = self.wb.metrics
            cpu, ram, dsk = mt.get("cpu") or {}, mt.get("ram") or {}, mt.get("disk") or {}
            if cpu:
                v = float(cpu.get("usage", 0))
                ghz = float(cpu.get("frequency", 0)) / 1000
                self.ease.set("vm_cpu", v); self.ease.set("vm_cpu_g", v)
                self.data["gauge_r"] = (f"{v:.1f}%" if v < 10 else f"{v:.0f}%",
                                        f"Windows CPU · {ghz:.2f} GHz" if ghz else "Windows CPU")
                cores = f" · {self.wb.cores} virtual cores" if self.wb.cores else ""
                self.w_cpu.val.set_text(f"{v:.1f}%{cores}")
                self.w_cpu.set_visible(True)
            if ram:
                self.ease.set("vm_mem", float(ram.get("percentage", 0)))
                self.w_mem.val.set_text(f"{ram.get('used', 0) / 1024:.2f} / {ram.get('total', 0) / 1024:.2f} GB")
                self.w_mem.set_visible(True)
            if dsk:
                self.w_disk.name_lbl.set_text("Disk C:")
                self.ease.set("vm_disk", float(dsk.get("percentage", 0)))
                self.w_disk.val.set_text(f"{dsk.get('used', 0) / 1024:.2f} / {dsk.get('total', 0) / 1024:.2f} GB")
                self.w_disk.set_visible(True)
            c = self.wb.container
            if c:
                self.w_host.val.set_text(f"{c['cpu']:.1f}% CPU · {S.fmt_bytes(c['mem'])}")
                self.w_host.set_visible(True)
            n = S.rdp_windows()
            self.w_rdp.val.set_text(f"{n} app{'s' if n != 1 else ''} open" if n else "No apps open")
            self.w_rdp.set_visible(True)
            note = note or "Numbers from inside Windows (WinBoat's guest API)"
        elif show_use:
            cpu = u.get("cpu")
            if cpu is not None:
                self.ease.set("vm_cpu", cpu); self.ease.set("vm_cpu_g", cpu)
                of = f"of its {u['cpu_of']} cores" if u.get("cpu_of") else "share of this PC"
                self.data["gauge_r"] = (f"{cpu:.1f}%" if cpu < 10 else f"{cpu:.0f}%", f"CPU · {of}")
                self.w_cpu.val.set_text(f"{cpu:.1f}%")
            else:
                self.data["gauge_r"] = ("–", "Measuring…")
                self.w_cpu.val.set_text("–")
            self.w_cpu.set_visible(True)
            if u.get("mem"):
                tot = u.get("mem_total") or 0
                self.ease.set("vm_mem", 100 * u["mem"] / tot if tot else 0)
                self.w_mem.val.set_text(f"{u['mem'] / 1024 ** 3:.2f} / {tot / 1024 ** 3:.1f} GB" if tot
                                        else S.fmt_bytes(u["mem"]))
                self.w_mem.set_visible(True)
            if u.get("disk_total"):
                self.w_disk.name_lbl.set_text("Disk")
                self.ease.set("vm_disk", 100 * u.get("disk", 0) / u["disk_total"])
                self.w_disk.val.set_text(f"{u.get('disk', 0) / 1e9:.0f} / {u['disk_total'] / 1e9:.0f} GB")
                self.w_disk.set_visible(True)
        elif live and not note:
            note = "Its use can't be measured from here" if "usage" in m and not fresh else "Measuring…"
        if not live and not note:
            note = {"off": "Off", "saved": "Saved: it starts where it left off",
                    "missing": "Not found: it may have been deleted or moved",
                    "unreachable": "Can't reach it right now"}.get(state, V.STATE_NAMES.get(state, ""))
        self.vm_note.set_text(note)
        self.vm_note.set_visible(bool(note))
        self._vm_buttons(m, state)

    def _vm_buttons(self, m, state):
        """The machine's buttons. Each look at the machine (every few seconds) leaves them as they are when
        they'd come out the same, so the one you're on keeps the keyboard; when they change, the keyboard
        stays at the same place in the row."""
        self._vm_btn_m = m                            # the buttons act on the latest look at it
        busy = m["id"] in self.vm_pending
        acts = []
        if state in ("running", "paused", "off", "saved", "starting", "stopping", "pausing", "resuming"):
            acts.append(("monitor-play", "Open", lambda: self._vm_open(self._vm_btn_m), True))
        if state == "running":
            acts.append(("pause", "Pause", lambda: self._vm_act(self._vm_btn_m, "pause"), not busy))
        if state == "paused":
            acts.append(("play", "Resume", lambda: self._vm_act(self._vm_btn_m, "resume"), not busy))
        if state in ("running", "paused", "stopping"):
            armed = self.vm_armed and self.vm_armed[0] == m["id"] and time.monotonic() - self.vm_armed[1] < 4
            acts.append(("power", "Shut down?" if armed else "Shut down", lambda: self._vm_stop(self._vm_btn_m),
                         not busy))
        if state in ("off", "saved", "starting"):
            acts.append(("play", "Start", lambda: self._vm_act(self._vm_btn_m, "start"), not busy))
        same = (m["id"], [(g, t, ok) for g, t, _cb, ok in acts])
        if same == getattr(self, "_vm_btn_same", None) and self.vm_buttons.get_children():
            return
        self._vm_btn_same = same
        old = self.vm_buttons.get_children()
        had = next((i for i, c in enumerate(old) if c.has_focus()), None)
        for c in old:
            self.vm_buttons.remove(c)
        for glyph, text, cb, ok in acts:
            b = Gtk.Button()
            b.set_name("vm-btn")
            inner = Gtk.Box(spacing=5)
            inner.pack_start(icon(glyph, 14), False, False, 0)
            inner.pack_start(label(text), False, False, 0)
            b.add(inner)
            b.set_sensitive(ok)
            if text == "Shut down?":
                b.get_style_context().add_class("danger")
            b.connect("clicked", lambda w, cb=cb: cb())
            b.connect("enter-notify-event", lambda w, e: (w.grab_focus() if w.get_sensitive() else None, False)[1])
            self.vm_buttons.pack_start(b, False, False, 0)
        self.vm_buttons.show_all()
        new = [b for b in self.vm_buttons.get_children() if b.get_sensitive()]
        if had is not None and new:
            new[min(had, len(new) - 1)].grab_focus()

    def _vm_stop(self, m):
        """Shut down asks first: the button turns into "Shut down?" for a few seconds."""
        if self.vm_armed and self.vm_armed[0] == m["id"] and time.monotonic() - self.vm_armed[1] < 4:
            self.vm_armed = None
            self._vm_act(m, "stop")
            return
        self.vm_armed = (m["id"], time.monotonic())
        self._vm_buttons(m, self._vm_state(m))
        for b in self.vm_buttons.get_children():
            if b.get_style_context().has_class("danger"):
                b.grab_focus()

        def disarm():
            if self.vm_armed and self.vm_armed[0] == m["id"] and time.monotonic() - self.vm_armed[1] >= 4:
                self.vm_armed = None
                if self.vm_expanded == m["id"]:
                    self._vm_buttons(m, self._vm_state(m))
            return False
        GLib.timeout_add(4100, disarm)

    def _vm_act(self, m, action):
        passing, wanted = self.VM_PENDING[action]
        self.vm_pending[m["id"]] = (passing, wanted, time.monotonic() + (180 if action == "stop" else 60))
        self.vm_notes.pop(m["id"], None)
        self._vm_show_row(m["id"])
        if self.vm_expanded == m["id"]:
            self._fill_detail(m)

        def work():
            ok, msg = self.finder.act(m, action)
            GLib.idle_add(lambda: (self._vm_acted(m, action, ok, msg), False)[1])
        threading.Thread(target=work, daemon=True).start()

    def _vm_acted(self, m, action, ok, msg):
        if not ok:
            self.vm_pending.pop(m["id"], None)
            why = (msg or "it didn't answer").strip().splitlines()[-1][:160]
            self.vm_notes[m["id"]] = f"Couldn't {self.VM_VERBS[action]} it: {why}"
        self._vm_show_row(m["id"])
        if self.vm_expanded == m["id"]:
            self._fill_detail(self.vm_shown.get(m["id"], m))
        GLib.timeout_add(800, lambda: (self.poll_vms(), False)[1])

    def _vm_open(self, m):
        if m["kind"] == "winboat":
            self.open_winboat()
        else:
            threading.Thread(target=lambda: self.finder.open(m), daemon=True).start()
        self.set_open(False)

    # machines found that aren't added yet
    def _vm_prompt_update(self):
        new = self._vm_new()
        for c in self.vm_prompt.get_children():
            self.vm_prompt.remove(c)
        self.vm_prompt.set_visible(bool(new))
        if not new:
            return
        names = [m["name"] for m in new]
        what = names[0] if len(names) == 1 else (", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else ""))
        top = Gtk.Box(spacing=8)
        top.pack_start(icon("circle-alert", 16, body=None), False, False, 0)
        t = label(f"Found {len(new)} new virtual machine{'s' if len(new) != 1 else ''}: {what}", "small")
        t.set_line_wrap(True)
        t.set_max_width_chars(30)
        top.pack_start(t, True, True, 0)
        self.vm_prompt.pack_start(top, False, False, 0)
        bb = Gtk.Box(spacing=6)
        for text, cb in (("Add in Orb-it", self.open_orbit), ("Not these", lambda n=new: self._vm_ignore(n))):
            b = Gtk.Button(label=text)
            b.set_name("vm-btn")
            b.connect("clicked", lambda w, cb=cb: cb())
            b.connect("enter-notify-event", lambda w, e: (w.grab_focus(), False)[1])
            bb.pack_start(b, False, False, 0)
        self.vm_prompt.pack_start(bb, False, False, 0)
        for c in self.vm_prompt.get_children():       # show_all() skips a box set not to show with its parent
            c.show_all()

    def _vm_ignore(self, machines):
        """Not these: remembered, so they're never asked about again (Orb-it can still add them)."""
        for m in machines:
            V.ignore(m)
        self.vm_settings = V.load()
        self._vm_prompt_update()
        self._sync_vm_visibility()
        self.resize(1, 1)

    def open_orbit(self):
        """Orb-it, on its System page (where machines are added)."""
        start = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orb-it", "start-orb-it.sh")
        self._spawn([start, "--page", "system"])
        self.set_open(False)

    def orb_needs_you(self):
        """Overheating (orb_fade: a see-through orb turns solid, a hidden one shows until it's cool again)."""
        return bool(self.overheat)

    # ---------------- the temperature dot
    def _temp_dot(self, t):
        """Its colour follows t; it flashes red once the CPU has been at "Hot at" or above for a minute (when the
        inbox's overheating warning goes out) until it's below again."""
        self.data["dot_temp"] = t
        if t is not None:
            self.ease.set("dot_temp", t)
        hot = SET["hot_c"]
        now = time.monotonic()
        if t is not None and t >= hot:
            self.hot_since = self.hot_since or now
            warn = _inbox_setting("cpu_alert", True)
            if warn and now - self.hot_since >= 60 and not self.overheat:
                self.overheat = True
                self.flash_t0 = now
                if self.flash_timer == 0:
                    self.flash_timer = GLib.timeout_add(50, self._flash_tick)
        else:
            self.hot_since = None
            self.overheat = False
        self.orb.queue_draw()

    def _flash_tick(self):
        if not self.overheat:
            self.flash_timer = 0
            self.orb.queue_draw()
            return False
        self.orb.queue_draw()
        return True

    def _flash_level(self):
        """0..1, the flashing dot's brightness now (steady 1 if "Pulse to get attention" is off)."""
        if not _inbox_setting("flash", True):
            return 1.0
        ph = (time.monotonic() - self.flash_t0) / 0.9
        return 0.5 + 0.5 * math.cos(2 * math.pi * ph)

    # ---------------- orb drawing
    def _draw_orb(self, w, cr):
        vals = []
        for k in RINGS:                                   # outer to inner, as set in Orb-it
            if k == "cpu":
                vals.append((self.ease.get("cpu"), CPU_C))
            elif k == "mem":
                vals.append((self.ease.get("mem"), MEM_C))
            elif k == "gpu" and self.data.get("gpu_present"):
                vals.append((self.ease.get("gpu"), GPU_C))
            elif is_disk(k) and self.data.get("ring:" + k):  # left out while its drive isn't mounted
                vals.append((self.ease.get("ring:" + k), TH.color(RING_COLOURS.get(k, "text"))))
        size = w.get_allocated_width()                    # (no rings on: just the temperature dot)
        draw_rings(cr, size, vals)
        if SET.get("temp_dot", True) and self.data.get("dot_temp") is not None:
            draw_temp_dot(cr, size, len(vals), self.ease.get("dot_temp"), SET["hot_c"],
                          self._flash_level() if self.overheat else None)


def write_pidfile():
    try:
        os.makedirs(os.path.dirname(PIDFILE), exist_ok=True)
        with open(PIDFILE, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        return

    def cleanup():
        try:
            if open(PIDFILE).read().strip() == str(os.getpid()):
                os.remove(PIDFILE)
        except OSError:
            pass
    atexit.register(cleanup)


if __name__ == "__main__":
    write_pidfile()
    _orb = Orb()
    GLib.idle_add(_orb.start_copies)
    orb_watchdog.start("system-orb")
    try:                                  # windows kept clear of the orbs (Universe-all)
        import orb_keep_clear  # noqa: E402
        orb_keep_clear.start()
    except ImportError:
        pass
    Gtk.main()
