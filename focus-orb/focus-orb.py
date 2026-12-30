#!/usr/bin/env python3
"""Focus orb: a circle in the bottom-right corner with a ring that empties as the
current focus session or break runs down, and the minutes left in the middle.
Click it for the full timer: big ring, start / pause, skip, reset, session lengths,
Do Not Disturb and chime switches, and today's count.

When time is up the orb pulses until you click it, plays a chime and sends a notification.
Clicking it then (or Super+F12) starts what comes next: the break after focus, focus after a break.
The panel opens tall, or wide and short if the tall shape would run into another orb
(it reads their positions over orb_link).

Left click: open/close  ·  right click: start/pause without opening  ·  Esc: close
Space (while open): start/pause
toggle-focus-orb.sh (e.g. Super+F12) opens/closes it from the keyboard;
toggle-focus-orb.sh --start-pause starts or pauses it."""
import atexit, datetime, json, math, os, shutil, signal, subprocess, sys, threading, time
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
import timer as T  # noqa: E402
import layout as L  # noqa: E402
import placement as SPOT  # noqa: E402
import flow  # noqa: E402
try:
    import orb_layout as OL  # noqa: E402  (the layout manager: where every open panel goes)
except ImportError:
    OL = None
import planner as PL  # noqa: E402
import calendar_source as CAL  # noqa: E402
try:
    from orb_link import OrbLink  # noqa: E402
except ImportError:
    OrbLink = None

# ------------------------------------------------------------------ look (same as the other orbs)
BG = TH.color("background")
CARD_BG = TH.color("card")
FG = TH.rgb("text")
FOCUS_C, SHORT_C, LONG_C = TH.color("pink"), TH.color("teal"), TH.color("blue")
PHASE_C = {T.FOCUS: FOCUS_C, T.SHORT: SHORT_C, T.LONG: LONG_C}
HEADER_H = TH.HEADER_H
ORB = 36

CSS = f"""
window {{ background-color: transparent; }}
#container {{ background-color: {BG}; color: #e6eef3; border-radius: 22px; font-family: "Noto Sans", sans-serif;
              padding: 4px; }}
#container.open {{ border-radius: 20px; padding: 12px {TH.ORB_INSET + 4}px {TH.ORB_INSET}px 16px; }}
#title {{ font-size: 15px; font-weight: 500; }}
#sub {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#row-name {{ font-size: 13px; }}
#row-hint {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#small {{ font-size: 12px; color: rgba(230,238,243,0.8); }}
#section {{ font-size: 12px; color: #8ec5fc; font-weight: 500; }}
#sep {{ background-color: rgba(255,255,255,0.1); min-height: 1px; min-width: 1px; }}
#tile {{ background-color: {CARD_BG}; border-radius: 10px; padding: 6px 4px 4px 4px; border: 1px solid transparent; }}
#tile.current {{ border-color: rgba(242,127,224,0.55); }}
#tile-name {{ font-size: 11px; color: rgba(230,238,243,0.6); }}
#tile-val {{ font-size: 15px; font-weight: 600; font-feature-settings: "tnum"; }}
button {{ background-image: none; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }}
#primary {{ background-color: {FOCUS_C}; color: #1d0716; border: none; border-radius: 10px; font-weight: 600;
            font-size: 14px; padding: 8px 12px; min-height: 22px; }}
#primary:hover {{ background-color: #f7a3ea; }}
#primary.break {{ background-color: {SHORT_C}; color: #062421; }}
#primary.break:hover {{ background-color: #7fe6e1; }}
#icon-btn {{ background-color: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px;
             padding: 6px; min-width: 24px; min-height: 22px; }}
#icon-btn:hover {{ background-color: rgba(255,255,255,0.12); }}
#step {{ background-color: transparent; border: none; border-radius: 6px; padding: 0 4px; min-height: 18px; min-width: 14px;
         color: rgba(230,238,243,0.7); font-size: 13px; }}
#plan-time {{ font-size: 12px; color: rgba(230,238,243,0.6); }}
#plan-name {{ font-size: 13px; }}
#plan-name.now {{ font-weight: 600; }}
#plan-name.event {{ color: #8ec5fc; }}
#plan-name.dim {{ color: rgba(230,238,243,0.45); }}
#plan-note {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#step:hover {{ background-color: rgba(255,255,255,0.1); color: #e6eef3; }}
switch {{ background-image: none; background-color: rgba(255,255,255,0.14); border: none; border-radius: 12px;
          min-width: 40px; min-height: 22px; padding: 0; font-size: 0; color: transparent; }}
switch image {{ color: transparent; -gtk-icon-transform: scale(0); }}
switch:checked {{ background-color: {TH.color("teal")}; }}
switch slider {{ background-image: none; background-color: #e6eef3; border: none; border-radius: 9px; box-shadow: none;
                 min-width: 16px; min-height: 16px; margin: 3px; }}
switch:checked slider {{ background-color: #0b1013; }}
""".encode()

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}", "focus-orb.pid")
GLYPH_FILES = [os.path.expanduser("~/.local/share/lines-icons/glyphs.json"),
               "/customizations/lines-icons/share/glyphs.json"]
# fallbacks if the Lines glyphs aren't installed (same shapes, drawn on the 24 grid)
FALLBACK = {
    "timer": '<line x1="10" x2="14" y1="2" y2="2"/><line x1="12" x2="15" y1="14" y2="11"/><circle cx="12" cy="14" r="8"/>',
    "coffee": '<path d="M10 2v2"/><path d="M14 2v2"/><path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1"/><path d="M6 2v2"/>',
    "skip-forward": '<polygon points="5 4 15 12 5 20 5 4"/><line x1="19" x2="19" y1="5" y2="19"/>',
    "rotate-ccw": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
    "bell": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>',
    "bell-off": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M17 17H4a1 1 0 0 1-.74-1.673C4.59 13.956 6 12.499 6 8a6 6 0 0 1 .258-1.742"/><path d="m2 2 20 20"/><path d="M8.668 3.01A6 6 0 0 1 18 8c0 2.687.77 4.653 1.707 6.05"/>',
}
CHIMES = ["/usr/share/sounds/freedesktop/stereo/complete.oga",
          "/usr/share/sounds/ocean/stereo/completion-success.oga",
          "/usr/share/sounds/oxygen/stereo/notify-default.ogg"]


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


_GLYPHS = None


def glyph_pixbuf(name, size=16, color="#e6eef3"):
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
    body = _GLYPHS.get(name) or FALLBACK.get(name)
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


def icon(name, size=16, color="#e6eef3"):
    pb = glyph_pixbuf(name, size, color)
    return Gtk.Image.new_from_pixbuf(pb) if pb else Gtk.Box()


def label(text="", name=None, xalign=0.0, ellipsize=False):
    l = Gtk.Label(label=text)
    l.set_xalign(xalign)
    if name:
        l.set_name(name)
    if ellipsize:
        l.set_ellipsize(Pango.EllipsizeMode.END)
    return l


def sep():
    s = Gtk.Box()
    s.set_name("sep")
    s.set_margin_top(8); s.set_margin_bottom(8)
    return s


def mix(a, b, k):
    """Hex colour k of the way from a to b."""
    ca, cb = rgb(a), rgb(b)
    return "#" + "".join(f"{round((x * (1 - k) + y * k) * 255):02x}" for x, y in zip(ca, cb))


def fmt_clock(secs):
    secs = int(math.ceil(secs))
    return f"{secs // 60}:{secs % 60:02d}"


def fmt_duration(secs):
    m = int(secs) // 60
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


# ------------------------------------------------------------------ drawing
def ring(cr, cx, cy, r, lw, frac, color, track_alpha=0.16, dashed=False):
    fr, fg, fb = FG
    cr.set_line_cap(1)
    cr.set_line_width(lw)
    if dashed:
        cr.set_dash([2.2, 3.2])
        cr.set_source_rgba(fr, fg, fb, 0.45)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        cr.set_dash([])
        return
    cr.set_source_rgba(*rgb(color), track_alpha)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.stroke()
    if frac > 0.002:
        cr.set_source_rgb(*rgb(color))
        cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(frac, 1.0))
        cr.stroke()


def centred_text(cr, cx, cy, txt, size, bold=True, alpha=1.0, color=None):
    cr.select_font_face("Noto Sans", 0, 1 if bold else 0)
    cr.set_font_size(size)
    ex = cr.text_extents(txt)
    cr.move_to(cx - ex.width / 2 - ex.x_bearing, cy - ex.height / 2 - ex.y_bearing)
    if color is None:
        cr.set_source_rgba(*FG, alpha)
    else:
        cr.set_source_rgba(*color, alpha)
    cr.show_text(txt)


def paint_pixbuf(cr, pb, cx, cy):
    if pb is not None:
        Gdk.cairo_set_source_pixbuf(cr, pb, cx - pb.get_width() / 2, cy - pb.get_height() / 2)
        cr.paint()


def hover_focus(b):
    """A button takes keyboard focus when the mouse is on it, so Enter presses the highlighted one."""
    b.connect("enter-notify-event", lambda w, *_: (w.grab_focus() if w.get_sensitive() else None, False)[1])
    return b


# ------------------------------------------------------------------ the window
class Pomodoro(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.open = False
        self.opened_at = 0.0
        self.shape = "tall"
        self.shape_reason = None
        self.settings = T.Settings()
        self.timer = T.Timer(self.settings)
        self.wave = 0.0                   # 0 → 1 → 0 once a second while time's up and not seen
        self._flash_id = 0
        self._flash_t0 = 0.0
        self._flash_key = None
        self.flash_css = Gtk.CssProvider()
        self._dnd_cookie = None
        self._dnd_pending = False
        self._note_id = 0
        self._reshape_id = 0
        self.busy = []                    # today's timed events from the calendar: [(start, end, name)]
        self.cal_found = None             # None: not read yet · False: no calendar found · True: read
        self._cal_loading = False
        self._plan_sig = None
        self._quitting = False
        self._prev_tick = time.time()     # blocks only start by themselves at a moment that happens
        self._kick = False                # while we're running (see _auto_start), never at startup
        self.bus = None
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.bus.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications", None,
                                      "/org/freedesktop/Notifications", None, Gio.DBusSignalFlags.NONE,
                                      self._on_notification_signal, None)
        except GLib.Error:
            self.bus = None

        GtkLayerShell.init_for_window(self)
        # "dock": Orb-it's bar detection (orbs/common/hypr_setup.py) never takes an orb for a bar
        GtkLayerShell.set_namespace(self, "dock")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.place = SPOT.Place(self, "focus")      # its spot (Orb-it's Placement map): anchors and margins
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
        Gtk.StyleContext.add_provider_for_screen(screen, self.flash_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.set_name("container")
        self.add(self.box)

        # ---------------- body (only while open). It sits above the header: the orb is in the
        # bottom-right corner, so the panel grows up and to the left out of it.
        # body: the ring, the controls and today's plan, flowing into columns to fit the space the layout manager
        # gives. Today's arrangement is preferred: the ring above the controls, the plan in a column beside them.
        self.body = flow.Flow(gap=22, divider=False, on_more=lambda: self._choose_shape(), outward=False, block_gap=14,
                              preferred=lambda: [2, 1] if self.plan_col.get_visible() else [2],
                              measured=self._fit_plan)
        self.panel_flow = self.body
        self.body.set_margin_end(12 - TH.ORB_INSET)          # the panel's right padding is small for the orb
        self.box.pack_start(self.body, False, False, 0)

        self.ring_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.ring_col.set_halign(Gtk.Align.CENTER)
        self.ring_col.set_valign(Gtk.Align.CENTER)
        self.big = Gtk.DrawingArea()
        self.big.set_size_request(196, 196)
        self.big.connect("draw", self._draw_big)
        self.ring_col.pack_start(self.big, False, False, 0)
        self.dots = Gtk.DrawingArea()
        self.dots.set_size_request(-1, 12)
        self.dots.connect("draw", self._draw_dots)
        self.ring_col.pack_start(self.dots, False, False, 0)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        ctrl.set_size_request(268, -1)

        row = Gtk.Box(spacing=8)
        self.primary = Gtk.Button(label="Start")
        self.primary.set_name("primary")
        self.primary.connect("clicked", lambda *a: self.do_primary())
        hover_focus(self.primary)
        row.pack_start(self.primary, True, True, 0)
        self.skip_btn = self._icon_button("skip-forward", "Skip to what comes next", self.do_skip)
        self.reset_btn = self._icon_button("rotate-ccw", "Reset to a fresh focus session", self.do_reset)
        row.pack_start(self.skip_btn, False, False, 0)
        row.pack_start(self.reset_btn, False, False, 0)
        ctrl.pack_start(row, False, False, 0)

        tiles = Gtk.Box(spacing=8, homogeneous=True)
        tiles.set_margin_top(10)
        self.tiles = {}
        for phase, key, step in ((T.FOCUS, "focus_min", 5), (T.SHORT, "short_min", 1), (T.LONG, "long_min", 5)):
            tiles.pack_start(self._tile(phase, key, step), True, True, 0)
        ctrl.pack_start(tiles, False, False, 0)

        ctrl.pack_start(sep(), False, False, 0)
        self.sw_dnd = self._switch_row(ctrl, "Do Not Disturb while focusing", "Turns back off when the session ends",
                                       "dnd")
        self.sw_chime = self._switch_row(ctrl, "Chime when time's up", "A notification comes either way", "chime")
        self.sw_cal = self._switch_row(ctrl, "Follow my calendar",
                                       f"Plans {self.settings['work_start']}–{self.settings['work_end']} around your events",
                                       "calendar")
        self.plan_hint = label("", "plan-note")             # (nothing planned: said here, with no empty column)
        # (its lines are broken by hand: a label that wraps by itself is measured at one width and drawn at another, and
        # the line it doesn't need in the end made the whole panel jump up and down at every tick)
        self.plan_hint.set_no_show_all(True)
        ctrl.pack_start(self.plan_hint, False, False, 0)
        self._plan_has = True                               # today's plan has rows to show
        ctrl.pack_start(sep(), False, False, 0)
        self.today_lbl = label("", "small")
        self.today_lbl.set_margin_bottom(4)
        ctrl.pack_start(self.today_lbl, False, False, 0)

        # today's plan (only with "Follow my calendar" on)
        self.plan_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.plan_col.set_size_request(250, -1)
        head = Gtk.Box(spacing=8)
        head.pack_start(label("Today's plan", "section"), False, False, 0)
        self.plan_count = label("", "plan-note", 1.0)
        head.pack_end(self.plan_count, False, False, 0)
        self.plan_col.pack_start(head, False, False, 0)
        self.plan_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.plan_rows.set_margin_top(6)
        self.plan_col.pack_start(self.plan_rows, False, False, 0)
        self.plan_note = label("", "plan-note")
        self.plan_note.set_margin_top(4)
        self.plan_col.pack_start(self.plan_note, False, False, 0)
        self.body.add_block(self.ring_col)
        self.body.add_block(ctrl)
        self.body.add_block(self.plan_col)

        self.body_sep = sep()
        self.body_sep.set_margin_bottom(4)
        self.body_sep.set_margin_end(12 - TH.ORB_INSET)
        self.box.pack_start(self.body_sep, False, False, 0)

        # ---------------- header: titles, then the orb in the corner
        self.header = Gtk.Box(spacing=10 + 12 - TH.ORB_INSET)   # titles stay in line with the rows
        self.header.set_size_request(-1, ORB)
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(ORB, ORB)
        self.orb.connect("draw", self._draw_orb)
        orb_ev = Gtk.EventBox()
        orb_ev.set_visible_window(False)
        orb_ev.set_above_child(True)      # the drawing area has its own window; keep clicks on top of it
        orb_ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        orb_ev.add(self.orb)
        orb_ev.connect("button-press-event", self._on_orb_click)
        orb_ev.orb_keys_skip = True               # the orb itself: not a stop for the keyboard (Escape closes it)
        orb_ev.set_valign(Gtk.Align.CENTER)
        self.header.pack_end(orb_ev, False, False, 0)
        self.orb_holder = orb_ev
        self.titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.titles.set_valign(Gtk.Align.CENTER)
        self.title_lbl = label("Focus", "title", 1.0)
        self.sub_lbl = label("", "sub", 1.0)
        self.titles.pack_start(self.title_lbl, False, False, 0)
        self.titles.pack_start(self.sub_lbl, False, False, 0)
        self.header.pack_end(self.titles, True, True, 0)
        self.box.pack_start(self.header, False, False, 0)
        self._orient()

        # ---------------- behaviour
        self.connect("key-press-event", self._on_key)
        self.connect("notify::is-active", self._on_active)
        self.connect("size-allocate", self._on_size)
        self.link = OrbLink("pomodoro", lambda: self.set_open(False), self._grab_focus,
                            lambda: self.open, self.is_active, self._peers_changed) if OrbLink else None
        self.layouts = OL.Client("pomodoro", self.place, self._apply_layout, self.link) if OL else None
        _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (self._shortcut(), True)[1])
        _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, lambda: (self.do_primary(), True)[1])
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            _signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (self._quit(), False)[1])

        self.show_all()
        if not self.place.placed:
            self.hide()                           # no spot on this screen: the timer still runs, unseen
        self._apply_open_state()
        self.timer.tick()                 # catch a session that ended while we weren't running
        if self.timer.status in (T.RUNNING, T.PAUSED) or time.time() - self.timer.done_at > 30 * 60:
            self.timer.ack()              # a session that's simply running, or an old alert: no pulse at startup
        self._load_calendar()
        GLib.timeout_add_seconds(60, self._load_calendar)
        self.refresh()
        self._sync_dnd()
        self._sync_alert()
        GLib.timeout_add(1000, self._tick)

    # ---------------- small builders
    def _icon_button(self, glyph, tip, cb):
        b = Gtk.Button()
        b.set_name("icon-btn")
        b.add(icon(glyph, 18))
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *a: cb())
        return hover_focus(b)

    def _tile(self, phase, key, step):
        ev = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        ev.set_name("tile")
        ev.pack_start(label(T.NAMES[phase], "tile-name", 0.5), False, False, 0)
        line = Gtk.Box(spacing=0)
        minus, plus = Gtk.Button(label="−"), Gtk.Button(label="+")
        for b in (minus, plus):
            b.set_name("step")
            b.set_relief(Gtk.ReliefStyle.NONE)
        val = label("", "tile-val", 0.5)
        val.set_width_chars(7)                    # room for the longest ("120 min"): the panel keeps its width
        minus.set_tooltip_text(f"{T.NAMES[phase]}: {step} min shorter")
        plus.set_tooltip_text(f"{T.NAMES[phase]}: {step} min longer")
        minus.connect("clicked", lambda *a: self._bump(key, -step))
        plus.connect("clicked", lambda *a: self._bump(key, step))
        hover_focus(minus)
        hover_focus(plus)
        line.pack_start(minus, False, False, 0)
        line.pack_start(val, True, True, 0)
        line.pack_start(plus, False, False, 0)
        ev.pack_start(line, False, False, 0)
        self.tiles[phase] = (ev, val, key)
        return ev

    def _switch_row(self, parent, text, hint, key):
        r = Gtk.Box(spacing=10)
        r.set_margin_top(4); r.set_margin_bottom(4)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t.pack_start(label(text, "row-name"), False, False, 0)
        t.pack_start(label(hint, "row-hint"), False, False, 0)
        r.pack_start(t, True, True, 0)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.set_active(bool(self.settings[key]))
        sw.connect("notify::active", lambda w, _p: self._set(key, w.get_active()))
        r.pack_start(sw, False, False, 0)
        parent.pack_start(r, False, False, 0)
        return sw

    # ---------------- open / close
    def start_copies(self):
        """The orb on every other screen it has a spot on (Orb-it's Placement map): a click on one opens the
        panel on that screen."""
        try:
            self.copies = SPOT.Copies(self, self.place, self._draw_orb, watch=self.orb, is_open=lambda: self.open,
                                     open_=lambda: self.set_open(True), close=lambda: self.set_open(False),
                                     settle=self._place_corner, inner=ORB)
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
        """Which way the panel opens: down (the header on top) or up, left or right (the orb on the left of the
        header). Toward the middle of the screen unless that's crowded (see _choose_shape). drop: it opens past
        the row of orbs, and the orb stays in the row (a stand-in), not in the header."""
        v, h = v or self.place.v, h or self.place.h
        if v != getattr(self, "_cur_v", "up"):            # (built with the header at the bottom)
            SPOT.flip_column(self.box)
            self._cur_v = v
        self.body_sep.set_margin_bottom(0 if v == "down" else 4)
        self.body_sep.set_margin_top(4 if v == "down" else 0)
        SPOT.panel_padding(self, v, h, 12 if drop and not row else TH.ORB_INSET, 16 if drop else TH.ORB_INSET + 4, 12, 16)
        SPOT.mirror_row(self.header, h == "right")       # (built with the orb on the right)
        for w in (self.title_lbl, self.sub_lbl):
            w.set_xalign(0.0 if h == "right" else 1.0)    # next to the orb
        for w in (self.body, self.body_sep):
            w.set_margin_start(12 - TH.ORB_INSET if h == "right" else 0)
            w.set_margin_end(0 if h == "right" else 12 - TH.ORB_INSET)
        self.orb_holder.set_visible(not drop)
        self._v, self._h, self._drop = v, h, drop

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
            if self.timer.status == T.DONE:       # time's up: opening it (click or Super+F12) starts what's next
                self.timer.primary()
                self._close_notification()
                self._sync_dnd()
            self.timer.ack()
            self._sync_alert()
            self.refresh()
        elif self.layouts:
            self.layouts.want(False)
        self._apply_open_state()
        if not value and getattr(self, "copies", None):
            self.copies.closed()                  # (on another screen: back home, and its copy shows there again)

    def _apply_open_state(self):
        ctx = self.box.get_style_context()
        (ctx.add_class if self.open else ctx.remove_class)("open")
        self.header.set_size_request(-1, HEADER_H if self.open else ORB)
        for w in (self.body, self.body_sep, self.titles):
            w.set_visible(self.open)
        self._show_plan_col()
        if self.open:
            self._choose_shape()
        if self.open and self.link:
            self.link.opening()                   # the orb losing focus to us stays open
        keys = self.open and not (self.link and self.link.opened_by_hover())   # opened by the mouse: no keyboard
        orb_keyboard.keys(self, GtkLayerShell, keys)     # (a click elsewhere can still take it: see orb_keyboard)
        if keys:
            self.present()
            self.set_focus(None)                  # nothing focused: Enter is Start / Pause until you point at a button
        self.resize(1, 1)
        if self.link:
            self.link.announce()

    # ---------------- tall or wide
    def _set_shape(self, shape):
        self.shape = shape
        self.body.apply(shape, up=getattr(self, "_v", "up") == "up", mirror=getattr(self, "_h", "left") == "left")

    def _fit_plan(self):
        """The plan's rows fill its column to the height of the tallest other one (or a few, sharing a column)."""
        if self.settings["calendar"] and self.plan_col.get_visible():
            self._refresh_plan(time.time())

    def _monitor_size(self):
        return self.place.monitor_size()

    def _choose_shape(self):
        up, mirror = getattr(self, "_v", "up") == "up", getattr(self, "_h", "left") == "left"
        sizes, costs = self.body.sizes(self, up, mirror)     # every way the body can be arranged
        self._sent_sizes = sizes
        cur = None
        if self.layouts:                                  # the layout manager's answer (straight back)
            titles = self.titles.get_preferred_width()[1] + 16
            cur = self.layouts.want(True, sizes, block=(titles, 0), costs=costs)   # orb can sit along the header
        if cur is None:                                   # no manager: worked out here
            W, H = self._monitor_size()
            order = sorted(sizes, key=lambda k: costs.get(k, 0))
            v, h, drop, shape, rect = SPOT.arrange(self.place.spot or "b5", W, H, {k: sizes[k] for k in order},
                                                   SPOT.peers_on_screen(self.link))
            cur = {"v": v, "h": h, "drop": drop, "shape": shape, "rect": rect}
        self._apply_layout(cur, settle=False)

    def _apply_layout(self, e, settle=True):
        """Where the layout manager puts the panel: its shape, which way it opens, past the row or not, where."""
        if not self.open:
            return
        self.shape_reason = None
        self._orient(e["v"], e["h"], e["drop"], e.get("row", False))
        self._set_shape(e.get("shape"))
        rect = tuple(e["rect"]) if e.get("rect") else None
        self.place.apply(True, v=e["v"], h=e["h"], drop=e["drop"], rect=rect)
        self._rect = rect
        if e["drop"]:
            if not getattr(self, "standin", None):
                self.standin = SPOT.StandIn(self, self._draw_orb, lambda ev: self.set_open(False) if ev.button == 1 else None,
                                            inner=ORB)
            self.standin.show(self.place)
        elif getattr(self, "standin", None):
            self.standin.hide()
        if self.settings["calendar"]:
            self._refresh_plan(time.time())       # the full list for this shape, before it's shown
        if settle:
            self.resize(1, 1)

    def _peers_changed(self):
        if self.open and not self._reshape_id:
            self._reshape_id = GLib.idle_add(self._reshape)

    def _reshape(self):
        self._reshape_id = 0
        if self.open:
            before = self.shape
            self._choose_shape()
            if self.shape != before:
                self.resize(1, 1)
        return False

    # ---------------- focus handling (same as the other orbs)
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
        if self.link and alloc.width != self.link.width:
            self.link.announce(alloc.width)
        if self.open and getattr(self, "_sent_sizes", None) and not getattr(self, "_resize_id", 0):
            self._resize_id = GLib.idle_add(self._size_changed)

    def _size_changed(self):
        """Its content grew or shrank (an approval card went, a list got longer): the layout manager may put the
        panel somewhere better for its new size (and the others with it)."""
        self._resize_id = 0
        if not self.open:
            return False
        _m, nat = self.get_preferred_size()
        sent = self._sent_sizes.get(self.shape)
        if sent and (abs(nat.width - sent[0]) > 8 or abs(nat.height - sent[1]) > 8):
            self._choose_shape()
            self.resize(1, 1)
        return False

    def _on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.set_open(False)
            return True
        if (e.keyval in (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.open
                and self.get_focus() is None):          # (something has the keyboard: Enter is that one's)
            self.do_primary()                     # Start / Pause, the highlighted button (one under the mouse: that one)
            return True
        return False

    def _on_orb_click(self, w, ev):
        if ev.button == 1:
            self.toggle()
        elif ev.button == 3:
            if self.timer.alerting() and self.timer.status == T.RUNNING:
                self.timer.ack()                  # the plan started it: right-click just says "seen"
                self._after_change()
            else:
                self.do_primary()
        return True

    # ---------------- actions
    def do_primary(self):
        self.timer.ack()
        self.timer.primary()
        if self.timer.status == T.RUNNING:
            self._fit_to_calendar()
        self._after_change()

    def do_skip(self):
        """Skip what's running or next. With the calendar plan on, skipping focus means 'not this
        block': nothing starts by itself until the block would have ended (its break included)."""
        t = self.timer
        t.ack()
        if self.settings["calendar"] and t.upcoming() == T.FOCUS:
            if t.status in (T.RUNNING, T.PAUSED):
                until = time.time() + t.remaining()
            else:
                nxt = next((i for i in self._plan() if i["kind"] == PL.FOCUS), None)
                until = nxt["end"].timestamp() if nxt else time.time()
            t.phase, t.status, t.acked = T.FOCUS, T.IDLE, True
            t.total = self.settings.minutes(T.FOCUS) * 60
            t.skip_until = until + self.settings["short_min"] * 60     # and the break after it
            t.save()
        else:
            t.skip()
            self._kick = True                     # skipped a break: go on with the plan now
        self._after_change()

    def undo_skip(self):
        self.timer.skip_until = 0.0
        self.timer.save()
        self._kick = True                         # plan this time again: start it now
        self._after_change()

    def do_reset(self):
        self.timer.ack()
        self.timer.reset()
        self._after_change()

    def _bump(self, key, delta):
        self.settings.bump(key, delta)
        self.timer.settings_changed()
        self.refresh()

    def _set(self, key, value):
        if self.settings[key] == bool(value):
            return
        self.settings.set(key, bool(value))
        self._sync_dnd()
        if key == "calendar":
            if value:
                self._load_calendar()
            self._show_plan_col()
            self._plan_sig = None
            self.refresh()
            if self.open:                         # the panel changed size: its new arrangement and place now, before
                self._choose_shape()              # it's drawn (it would show for a moment in the old one, too tall)
                self.resize(1, 1)

    def _after_change(self):
        self._close_notification()
        self._sync_dnd()
        self._sync_alert()
        self.refresh()

    # ---------------- the clock
    def _tick(self):
        finished = self.timer.tick()
        auto = self._auto_start(finished)
        self._prev_tick = time.time()
        if finished and not auto and finished != T.FOCUS and self._in_event():
            self.timer.ack()                      # a break that ran up to a meeting: nothing to announce
            self._sync_dnd()
        elif finished:
            self._finished(finished, auto)
        elif auto:
            self._announce(auto)
        self._fit_to_calendar(quiet=True)
        self.refresh()
        return True

    def _finished(self, phase, auto=None):
        self._sync_dnd()                          # lift Do Not Disturb before we notify
        if self.open:
            self.timer.ack()                      # you're looking at it already
        self._sync_alert()
        if self.settings["chime"]:
            self._chime()
        if auto:                                  # the plan went straight on to what's next
            until = auto["end"].strftime("%H:%M")
            if phase == T.FOCUS:
                self._notify("Focus session done", f"Your break has started; it runs until {until}.", "Skip break", "skip")
            else:
                self._notify("Break's over", f"Focus until {until} has started.{self._event_note(auto)}", "Skip", "skip")
            self._sync_dnd()
            return
        nxt = T.NAMES[self.timer.next_phase].lower()
        if phase == T.FOCUS:
            summary, body = "Focus session done", f"Time for a {self.settings.minutes(self.timer.next_phase)} min {nxt}."
        else:
            summary, body = "Break's over", "Ready for the next focus session?"
        self._notify(summary, body, f"Start {nxt}")

    def _announce(self, item):
        """The plan started a block by itself (not straight after another one)."""
        if self.open:
            self.timer.ack()
        self._sync_alert()
        self._sync_dnd()
        if self.settings["chime"]:
            self._chime()
        # Nothing ended here, the plan just began a block: pulse for a few seconds to say so, then stop.
        started_at = self.timer.end_at
        GLib.timeout_add_seconds(10, self._end_start_pulse, started_at)
        what = "Focus" if item["kind"] == PL.FOCUS else ("Long break" if item["kind"] == PL.LONG else "Break")
        self._notify(f"{what} block started", f"Until {item['end'].strftime('%H:%M')}.{self._event_note(item)}",
                     "Skip", "skip")

    def _end_start_pulse(self, end_at):
        t = self.timer
        if t.status == T.RUNNING and t.end_at == end_at and t.alerting():
            t.ack()
            self._sync_alert()
        return False

    def _in_event(self):
        if not self.settings["calendar"]:
            return False
        return PL.event_at(datetime.datetime.now(), PL.merge(self.busy)) is not None

    def _event_note(self, item):
        ev = next(((s, e, n) for s, e, n in PL.merge(self.busy) if s >= item["end"]), None)
        if ev and (ev[0] - item["end"]).total_seconds() <= 30 * 60:
            return f" {ev[2]} at {ev[0].strftime('%H:%M')}."
        return ""

    # ---------------- the calendar plan
    def _load_calendar(self):
        """Read today's events in the background (the database query can take a moment)."""
        if self._cal_loading or not self.settings["calendar"]:
            return True
        self._cal_loading = True

        def work():
            try:
                blobs = CAL.read_blobs()
                busy = CAL.busy_on(datetime.date.today(), CAL.parse_events(blobs))
                found = bool(blobs)
            except Exception:
                busy, found = [], False
            GLib.idle_add(self._calendar_loaded, busy, found)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _calendar_loaded(self, busy, found):
        self._cal_loading = False
        self.busy, self.cal_found = busy, found
        self._fit_to_calendar(quiet=True)
        self.refresh()
        return False

    def _plan(self, now=None):
        t = self.timer
        now_ts = time.time() if now is None else now
        now_dt = datetime.datetime.fromtimestamp(now_ts).replace(microsecond=0)
        every = self.settings["long_every"]
        current, cycle, nxt = None, t.cycle, t.upcoming()
        if t.status in (T.RUNNING, T.PAUSED):
            current = {"kind": t.phase, "end": now_dt + datetime.timedelta(seconds=round(t.remaining(now_ts)))}
            if t.phase == T.FOCUS:
                cycle = t.cycle + 1
                nxt = T.LONG if cycle % every == 0 else T.SHORT
            else:
                cycle = 0 if t.phase == T.LONG else t.cycle
                nxt = T.FOCUS
        skip = datetime.datetime.fromtimestamp(t.skip_until) if t.skip_until > now_ts else None
        return PL.make_plan(now_dt, self.busy, dict(self.settings), current, cycle, nxt, skip)

    def _auto_start(self, finished=None):
        """With the plan on, start the planned block when nothing is running and one of these
        has just happened: a session ended, an event ended, the work day began, a skip ran out,
        or you skipped a break / undid a skip. Not at startup or when you switch the plan on:
        then it waits for you (or for the next of those moments)."""
        t = self.timer
        if not self.settings["calendar"] or t.status not in (T.IDLE, T.DONE) or self.cal_found is not True:
            return None                           # no calendar found: nothing starts by itself
        now = time.time()
        if now < t.skip_until:
            return None
        prev, kick = self._prev_tick, self._kick
        self._kick = False
        ws, _we = PL.window(datetime.datetime.fromtimestamp(now), dict(self.settings))
        moments = [ws.timestamp(), t.skip_until] + [e.timestamp() for _s, e, _n in PL.merge(self.busy)]
        if not (finished or kick or any(prev < m <= now for m in moments)):
            return None
        if now - t.done_at > 30 * 60:             # nothing finished lately (e.g. a new day): start fresh
            if t.upcoming() != T.FOCUS:
                t.reset()
            elif now - t.done_at > 4 * 3600 and t.cycle:
                t.cycle = 0
                t.save()
        plan = self._plan(now)
        first = plan[0] if plan else None
        if not first or first["kind"] not in (PL.FOCUS, PL.SHORT, PL.LONG):
            return None
        if first["start"].timestamp() > now + 30:
            return None
        length = first["end"].timestamp() - now
        if length < 60:
            return None
        t.start({PL.FOCUS: T.FOCUS, PL.SHORT: T.SHORT, PL.LONG: T.LONG}[first["kind"]], length, attention=True, now=now)
        return first

    def _fit_to_calendar(self, quiet=False):
        """Keep the session in progress from running into your next event."""
        t = self.timer
        if not self.settings["calendar"] or t.status not in (T.RUNNING, T.PAUSED) or not self.busy:
            return
        now = time.time()
        limit = PL.fit_limit(datetime.datetime.fromtimestamp(now), self.busy, dict(self.settings), t.phase)
        if limit is None:
            return
        lim = limit.timestamp()
        if lim - now < 60:
            return                                # you started it this close to the event: your call
        if t.fit(lim, now) and not quiet:
            self.refresh()

    # ---------------- pulsing when time is up
    # The whole orb fades to the phase colour and back once a second. Drawn by the orb itself
    # (not with CSS animations), so it works whatever the desktop's animation setting is.
    # "flash": false in settings.json shows a thick steady ring instead.
    def orb_needs_you(self):
        """Time's up, or the plan started a session (orb_fade: a see-through orb turns solid)."""
        return self.timer.alerting()

    def _sync_alert(self):
        on = self.timer.alerting() and not self.open
        if on and not self._flash_id:
            if self.settings["flash"]:
                self._flash_t0 = time.monotonic()
                self._flash_id = GLib.timeout_add(40, self._flash)
            else:
                self._flash_id = -1
        elif not on and self._flash_id:
            if self._flash_id > 0:
                GLib.source_remove(self._flash_id)
            self._flash_id = 0
            self.wave = 0.0
            self._set_flash_bg(None)
        self.orb.queue_draw()

    def _flash(self):
        ph = (time.monotonic() - self._flash_t0) % 1.0
        self.wave = (1 - math.cos(2 * math.pi * ph)) / 2
        self._set_flash_bg(mix(BG, PHASE_C[self.timer.phase], self.wave))
        self.orb.queue_draw()
        return True

    def _set_flash_bg(self, color):
        if color == self._flash_key:
            return
        self._flash_key = color
        css = f"#container {{ background-color: {color}; }}" if color else ""
        self.flash_css.load_from_data(css.encode())

    # ---------------- Do Not Disturb (the notification service's inhibition)
    def _sync_dnd(self):
        want = (self.settings["dnd"] and self.timer.phase == T.FOCUS and self.timer.status == T.RUNNING)
        if self.bus is None:
            return
        if want and self._dnd_cookie is None and not self._dnd_pending:
            self._dnd_pending = True

            def done(bus, res):
                self._dnd_pending = False
                try:
                    self._dnd_cookie = bus.call_finish(res).unpack()[0]
                except GLib.Error:
                    self._dnd_cookie = None
                    return
                if not (self.settings["dnd"] and self.timer.phase == T.FOCUS and self.timer.status == T.RUNNING):
                    self._sync_dnd()              # changed while we were asking
            self.bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                          "org.freedesktop.Notifications", "Inhibit",
                          GLib.Variant("(ssa{sv})", ("focus-orb", "Focus session", {})),
                          GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None, done)
        elif not want and self._dnd_cookie is not None:
            cookie, self._dnd_cookie = self._dnd_cookie, None
            args = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                    "org.freedesktop.Notifications", "UnInhibit", GLib.Variant("(u)", (cookie,)),
                    None, Gio.DBusCallFlags.NONE, 2000, None)
            if self._quitting:                    # on the way out: make sure it's gone before we exit
                try:
                    self.bus.call_sync(*args)
                except GLib.Error:
                    pass
            else:                                 # sent in order, so it still lands before a notification
                self.bus.call(*args, None)

    # ---------------- chime and notification
    def _chime(self):
        sound = next((p for p in CHIMES if os.path.exists(p)), None)
        for argv in (["canberra-gtk-play", "-i", "complete", "-d", "Focus orb"],
                     ["pw-play", sound] if sound else None, ["paplay", sound] if sound else None):
            if argv and shutil.which(argv[0]):
                subprocess.Popen(argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return

    def _notify(self, summary, body, action_label, action="start"):
        if self.bus is None:
            return
        hints = {"urgency": GLib.Variant("y", 1), "category": GLib.Variant("s", "presence")}

        def done(bus, res):
            try:
                self._note_id = bus.call_finish(res).unpack()[0]
            except GLib.Error:
                self._note_id = 0
        self.bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                      "org.freedesktop.Notifications", "Notify",
                      GLib.Variant("(susssasa{sv}i)", ("Focus orb", self._note_id, "alarm-clock", summary, body,
                                                       [action, action_label], hints, -1)),
                      GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None, done)

    def _close_notification(self):
        if self.bus is None or not self._note_id:
            return
        nid, self._note_id = self._note_id, 0
        self.bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                      "org.freedesktop.Notifications", "CloseNotification", GLib.Variant("(u)", (nid,)),
                      None, Gio.DBusCallFlags.NONE, 2000, None, None)

    def _on_notification_signal(self, conn, sender, path, iface, signal_name, params, u):
        args = params.unpack()
        if not self._note_id or args[0] != self._note_id:
            return
        if signal_name == "ActionInvoked" and args[1] == "start":
            self._note_id = 0
            self.timer.ack()
            if self.timer.status == T.DONE:
                self.do_primary()
        elif signal_name == "ActionInvoked" and args[1] == "skip":
            self._note_id = 0
            self.do_skip()
        elif signal_name == "NotificationClosed":
            self._note_id = 0

    # ---------------- updating the labels
    def refresh(self):
        t, now = self.timer, time.time()
        rem = t.remaining(now)
        phase = t.upcoming() if t.status == T.DONE else t.phase
        name = T.NAMES[t.phase]
        n, every = t.position_in_cycle(), self.settings["long_every"]
        if t.status == T.RUNNING:
            ends = time.strftime("%H:%M", time.localtime(t.end_at)).lstrip("0") or "0"
            tip, state = f"{name} · {fmt_clock(rem)} left (ends at {ends})", f"ends at {ends}"
        elif t.status == T.PAUSED:
            tip, state = f"{name} · paused with {fmt_clock(rem)} left", "paused"
        elif t.status == T.DONE:
            tip, state = f"{name} done · {T.NAMES[t.next_phase]} next", "time's up"
        else:
            tip, state = f"{name} · ready to start", "ready"
        self.orb.set_tooltip_text(tip + "\nLeft click: open · right click: start/pause")
        self.orb.queue_draw()
        if not self.open:
            return
        self.big.queue_draw()
        self.dots.queue_draw()
        if t.status == T.DONE:
            self.title_lbl.set_text("Time's up")
            self.sub_lbl.set_text(f"{T.NAMES[t.next_phase]} next · session {n} of {every}")
        else:
            self.title_lbl.set_text(name)
            self.sub_lbl.set_text(f"Session {n} of {every} · {state}")
        label_ = {T.RUNNING: "Pause", T.PAUSED: "Resume"}.get(t.status)
        if t.status == T.DONE:
            label_ = f"Start {T.NAMES[t.next_phase].lower()}"
        elif t.status == T.IDLE:
            label_ = f"Start {name.lower()}"
        self.primary.set_label(label_)
        pctx = self.primary.get_style_context()
        (pctx.add_class if phase != T.FOCUS else pctx.remove_class)("break")
        for ph, (tile, val, key) in self.tiles.items():
            val.set_text(f"{self.settings[key]} min")
            tctx = tile.get_style_context()
            (tctx.add_class if ph == phase else tctx.remove_class)("current")
        sessions, secs = t.stats(now)
        self.today_lbl.set_text(f"Today · {sessions} session{'s' if sessions != 1 else ''} · {fmt_duration(secs)} focused"
                                if sessions else "Today · no sessions yet")
        for sw, key in ((self.sw_dnd, "dnd"), (self.sw_chime, "chime"), (self.sw_cal, "calendar")):
            if sw.get_active() != bool(self.settings[key]):   # (setting it, even to what it is, stops a click that's
                sw.set_active(bool(self.settings[key]))       # still sliding it over: the click was lost)
        if self.settings["calendar"]:
            self._refresh_plan(now)

    def _show_plan_col(self):
        """Today's plan has its column only while there's something in it; True if that changed."""
        want = bool(self.open and self.settings["calendar"] and self._plan_has)
        hint = bool(self.open and self.settings["calendar"] and not self._plan_has and self.plan_hint.get_text())
        self.plan_hint.set_visible(hint)
        if self.plan_col.get_visible() == want:
            return False
        self.plan_col.set_visible(want)
        return True

    def _refresh_plan(self, now):
        plan = self._plan(now)
        has = bool(plan)
        if not has:                                       # nothing to list: a line under "Follow my calendar"
            hint = ("No calendar found: the plan uses your work hours.\n" if self.cal_found is False else "") + \
                f"Nothing more planned today (work hours {self.settings['work_start']}–{self.settings['work_end']})."
            if hint != self.plan_hint.get_text():
                self.plan_hint.set_text(hint)
        if has != self._plan_has:
            self._plan_has = has
            if self._show_plan_col() and self.open:
                # (before it's next drawn: otherwise it shows for a moment in its old arrangement, too tall)
                GLib.idle_add(lambda: (self._choose_shape(), self.resize(1, 1), False)[2] if self.open else False,
                              priority=GLib.PRIORITY_HIGH_IDLE)
        else:
            self._show_plan_col()
        upcoming_focus = sum(1 for i in plan if i["kind"] == PL.FOCUS and i.get("label") != "now")
        self.plan_count.set_text(f"{upcoming_focus} focus session{'s' if upcoming_focus != 1 else ''} to go"
                                 if upcoming_focus else "")
        if self.cal_found is False:
            note = "No calendar found, so the\nplan only uses your work hours."
        elif not plan:
            note = f"Nothing more planned today\n(work hours {self.settings['work_start']}–{self.settings['work_end']})."
        else:
            note = ""
        if note != self.plan_note.get_text():
            self.plan_note.set_text(note)
        self.plan_note.set_visible(bool(note))
        full, with_more = self._plan_capacity()
        if len(plan) <= full:
            rows, more = plan, 0
        else:
            rows, more = plan[:with_more], len(plan) - with_more
        first_focus = next((i for i in plan if i["kind"] == PL.FOCUS and i.get("label") != "now"), None)
        sig = tuple((i["kind"], i["start"].strftime("%H:%M"), i["end"].strftime("%H:%M"), i["label"]) for i in rows) + (more, full)
        if sig == self._plan_sig:
            return
        self._plan_sig = sig
        for ch in self.plan_rows.get_children():
            self.plan_rows.remove(ch)
        for item in rows:
            self.plan_rows.pack_start(self._plan_row(item, item is first_focus), False, False, 0)
        if more:
            more_lbl = label(f"and {more} more", "plan-note")
            more_lbl.set_size_request(-1, self.PLAN_MORE_H)
            self.plan_rows.pack_start(more_lbl, False, False, 0)
        self.plan_rows.show_all()
        self.resize(1, 1)

    PLAN_ROW_H = 28        # each row: 24 px plus 2 px above and below
    PLAN_MORE_H = 18       # the "and N more" line
    PLAN_SHARED = 5        # rows when the plan shares a column with the timer

    def _plan_capacity(self):
        """How many plan rows fit beside the timer, so the list fills the panel's height:
        (rows if everything fits, rows when an "and N more" line is needed too)."""
        if any(self.plan_col in g and len(g) > 1 for g in self.body.groups):
            main_h = self.PLAN_ROW_H * self.PLAN_SHARED + 40   # sharing a column: a few rows
        else:                                             # its own column: as tall as the tallest other one
            main_h = max([sum(w.get_preferred_height()[1] for w in g)
                          for g in self.body.groups if self.plan_col not in g] or [0])
        head_h = self.plan_col.get_children()[0].get_preferred_height()[1]
        avail = main_h - head_h - self.plan_rows.get_margin_top()
        if self.plan_note.get_visible():
            avail -= self.plan_note.get_preferred_height()[1] + self.plan_note.get_margin_top()
        full = max(1, avail // self.PLAN_ROW_H)
        with_more = max(1, (avail - self.PLAN_MORE_H) // self.PLAN_ROW_H)
        return full, with_more

    def _plan_row(self, item, skippable):
        r = Gtk.Box(spacing=8)
        r.set_margin_top(2); r.set_margin_bottom(2)
        r.set_size_request(-1, 24)
        tm = label(item["start"].strftime("%H:%M"), "plan-time")
        tm.set_size_request(40, -1)
        r.pack_start(tm, False, False, 0)
        dot = Gtk.DrawingArea()
        dot.set_size_request(10, 10)
        dot.set_valign(Gtk.Align.CENTER)
        col = {PL.FOCUS: FOCUS_C, PL.SHORT: SHORT_C, PL.LONG: LONG_C, PL.EVENT: "#8ec5fc"}.get(item["kind"])

        def draw(w, cr, col=col, hollow=item["kind"] in (PL.EVENT, PL.SKIPPED)):
            cr.arc(5, 5, 3.5, 0, 2 * math.pi)
            if col is None:
                cr.set_source_rgba(*FG, 0.3)
            else:
                cr.set_source_rgb(*rgb(col))
            if hollow:
                cr.set_line_width(1.4)
                cr.stroke()
            else:
                cr.fill()
        dot.connect("draw", draw)
        r.pack_start(dot, False, False, 0)
        mins = int(round((item["end"] - item["start"]).total_seconds() / 60))
        if item["kind"] == PL.EVENT:
            text, cls = item["label"], "event"
        elif item["kind"] == PL.SKIPPED:
            text, cls = f"Skipped until {item['end'].strftime('%H:%M')}", "dim"
        else:
            text = {PL.FOCUS: "Focus", PL.SHORT: "Break", PL.LONG: "Long break"}[item["kind"]] + f" · {mins} min"
            cls = "now" if item.get("label") == "now" else None
            if cls:
                text = "Now: " + text.split(" · ")[0] + f" until {item['end'].strftime('%H:%M')}"
        name = label(text, "plan-name", ellipsize=True)
        if cls:
            name.get_style_context().add_class(cls)
        r.pack_start(name, True, True, 0)
        btn = None
        if item["kind"] == PL.SKIPPED:
            btn = Gtk.Button(label="Undo")
            btn.set_tooltip_text("Plan this time again")
            btn.connect("clicked", lambda *a: self.undo_skip())
        elif skippable:
            btn = Gtk.Button(label="Skip")
            btn.set_tooltip_text("Don't start this block (or the break after it)")
            btn.connect("clicked", lambda *a: self.do_skip())
        if btn is not None:
            hover_focus(btn)
            btn.set_name("step")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            r.pack_end(btn, False, False, 0)
        return r

    # ---------------- drawing
    def _draw_orb(self, w, cr):
        t = self.timer
        W = w.get_allocated_width()
        c = W / 2
        color = PHASE_C[t.phase]
        dark = rgb("#1d0716" if t.phase == T.FOCUS else "#062421")
        lw, r = W * 0.075, W * 0.42
        rem = t.remaining()
        if t.alerting():
            if self._flash_id == -1 or not self.settings["flash"]:   # pulsing off: a steady, thicker ring
                ring(cr, c, c, r, lw * 1.6, 1.0, color)
                centred_text(cr, c, c, "0:00" if t.status == T.DONE else str(int(math.ceil(rem / 60))), 11)
            else:
                cr.set_source_rgb(*rgb(mix(BG, color, self.wave)))
                cr.arc(c, c, W / 2, 0, 2 * math.pi)
                cr.fill()
                frac = t.fraction_left() if t.status in (T.RUNNING, T.PAUSED) else 1.0
                ring(cr, c, c, r, lw, frac, color if self.wave < 0.5 else BG)
                txt = "0:00" if t.status == T.DONE else (
                    str(int(math.ceil(rem / 60))) if rem >= 60 else fmt_clock(rem))
                centred_text(cr, c, c, txt, 11 if t.status == T.DONE or rem < 60 else 13,
                             color=dark if self.wave > 0.5 else None)
            return False
        if t.status == T.IDLE:
            ring(cr, c, c, r, lw, 0, color, track_alpha=0.22)
            paint_pixbuf(cr, glyph_pixbuf("timer" if t.phase == T.FOCUS else "coffee", 18), c, c)
        elif t.status == T.DONE:                  # seen, waiting for you to start what's next
            nxt = t.next_phase
            ring(cr, c, c, r, lw, 0, PHASE_C[nxt], track_alpha=0.3)
            paint_pixbuf(cr, glyph_pixbuf("coffee" if nxt != T.FOCUS else "timer", 18), c, c)
        else:
            paused = t.status == T.PAUSED
            if paused:
                ring(cr, c, c, r, lw, 0, color, dashed=True)
            else:
                ring(cr, c, c, r, lw, t.fraction_left(), color)
            txt = str(int(math.ceil(rem / 60))) if rem >= 60 else fmt_clock(rem)
            centred_text(cr, c, c, txt, 13 if rem >= 60 else 10, alpha=0.6 if paused else 1.0)
        return False

    def _draw_big(self, w, cr):
        t = self.timer
        Wd, Ht = w.get_allocated_width(), w.get_allocated_height()
        cx, cy = Wd / 2, Ht / 2
        r = min(Wd, Ht) / 2 - 8
        phase = t.phase
        if t.status == T.PAUSED:
            ring(cr, cx, cy, r, 10, t.fraction_left(), PHASE_C[phase], track_alpha=0.14)
        else:
            ring(cr, cx, cy, r, 10, t.fraction_left() if t.status != T.DONE else 0,
                 PHASE_C[t.next_phase if t.status == T.DONE else phase], track_alpha=0.14)
        rem = t.remaining()
        if t.status == T.DONE:
            centred_text(cr, cx, cy - 8, "0:00", 38)
            centred_text(cr, cx, cy + 26, f"{T.NAMES[t.next_phase]} next", 12, bold=False, alpha=0.55)
        else:
            centred_text(cr, cx, cy - 8, fmt_clock(rem), 38, alpha=0.6 if t.status == T.PAUSED else 1.0)
            sub = {T.RUNNING: "ends at " + time.strftime("%H:%M", time.localtime(t.end_at)),
                   T.PAUSED: "paused", T.IDLE: f"{self.settings.minutes(phase)} min {T.NAMES[phase].lower()}"}[t.status]
            centred_text(cr, cx, cy + 26, sub, 12, bold=False, alpha=0.55)
        return False

    def _draw_dots(self, w, cr):
        t = self.timer
        every = self.settings["long_every"]
        Wd, Ht = w.get_allocated_width(), w.get_allocated_height()
        gap, rad = 16, 4.5
        x0 = Wd / 2 - gap * (every - 1) / 2
        done = min(t.cycle, every)
        cur = t.position_in_cycle() - 1 if (t.phase == T.FOCUS and t.status in (T.RUNNING, T.PAUSED)) else -1
        for i in range(every):
            x = x0 + i * gap
            if i < done:
                cr.set_source_rgb(*rgb(FOCUS_C))
            else:
                cr.set_source_rgba(*FG, 0.16)
            cr.arc(x, Ht / 2, rad, 0, 2 * math.pi)
            cr.fill()
            if i == cur:
                cr.set_source_rgb(*rgb(FOCUS_C))
                cr.set_line_width(1.6)
                cr.arc(x, Ht / 2, rad + 0.5, 0, 2 * math.pi)
                cr.stroke()
        return False

    # ---------------- leaving
    def _quit(self):
        self._quitting = True
        self.timer.save()
        if self._dnd_cookie is not None:
            self.settings["dnd"] = False          # in memory only: lift the inhibition on the way out
            self._sync_dnd()
        Gtk.main_quit()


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
    _orb = Pomodoro()
    GLib.idle_add(_orb.start_copies)
    orb_watchdog.start("focus-orb")
    try:                                  # windows kept clear of the orbs (Universe-all)
        import orb_keep_clear  # noqa: E402
        orb_keep_clear.start()
    except ImportError:
        pass
    Gtk.main()
