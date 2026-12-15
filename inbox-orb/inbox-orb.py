#!/usr/bin/env python3
"""Inbox orb: a circle in the bottom-left corner for your agents and notifications.

- The orb shows the agents: a turning cyan arc while Codex or Claude is working, an amber ring
  that pulses while one of them waits for your approval (steady once you've seen it).
- The moon beside it counts notifications you haven't looked at (every desktop notification,
  plus "finished" / "waiting for you" from the agents) and pulses three times when one arrives.
- Click either for the panel: approvals (with a button that brings the agent's terminal
  forward), the agents, how much of their usage is left, and the notifications.
- During a focus session (if the focus orb is running one) only approvals get through;
  the rest waits for the break.

Left click: open/close  ·  Esc: close  ·  toggle-inbox-orb.sh (Meta+F8) opens/closes it."""
import atexit, json, math, os, shutil, signal, subprocess, sys, time
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, GtkLayerShell, Pango
try:
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import GLibUnix
    _signal_add = GLibUnix.signal_add
except (ValueError, ImportError, AttributeError):
    _signal_add = GLib.unix_signal_add

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orbs", "common"))
try:                                     # shared with the other orbs: orb_link, layout, theme
    import theme as TH  # noqa: E402
    import orb_watchdog  # noqa: E402  (restarts the orb if it ever freezes)
except ImportError:
    sys.exit("This orb needs /customizations/orbs/common: restore the orbs backup (orbs-backup-*.tar.gz).")
import store as ST  # noqa: E402
import layout as L  # noqa: E402
import placement as PL  # noqa: E402
import flow  # noqa: E402
try:
    import orb_layout as OL  # noqa: E402  (the layout manager: where every open panel goes)
except ImportError:
    OL = None
import alerts as AL  # noqa: E402
import desktop as DT  # noqa: E402
import usage as U  # noqa: E402
try:
    from orb_link import OrbLink  # noqa: E402
except ImportError:
    OrbLink = None

# ------------------------------------------------------------------ look (same as the other orbs)
BG = TH.color("background")
CARD_BG = TH.color("card")
FG = TH.rgb("text")
AMBER, CYAN, GREEN, PINK, BLUE, GREY = (TH.color(n) for n in ("amber", "teal", "green", "pink", "blue", "grey"))
ACCENT = TH.color("teal")      # the style's main accent: the count moon and new notifications
# Orb-it's hidden setting (type hideai there): no agents, approvals or usage here while this file exists
AI_HIDDEN = os.path.exists(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                                        "orbs", "hide-ai"))
STATE_C = {"working": CYAN, "approval": AMBER, "input": BLUE, "done": GREEN, "idle": GREY}
STATE_RANK = {"approval": 0, "input": 1, "working": 2, "done": 3, "idle": 4}     # most urgent first
STATE_TXT = {"working": "working", "approval": "needs your approval", "input": "waiting for you",
             "done": "finished", "idle": "idle"}
ORB, MOON, MOON_GAP = TH.ORB, TH.MOON, TH.MOON_GAP
HEADER_H = TH.HEADER_H
CHIMES = ["/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
          "/usr/share/sounds/ocean/stereo/message-new-instant.oga",
          "/usr/share/sounds/oxygen/stereo/message-new-instant.ogg"]
LIST_TALL, LIST_WIDE = 6, 4          # notifications shown in each shape

CSS = f"""
window {{ background-color: transparent; }}
#container {{ background-color: transparent; color: #e6eef3; font-family: "Noto Sans", sans-serif; padding: 0; }}
#container.open {{ background-color: {BG}; border-radius: 20px; padding: 12px 16px {TH.ORB_INSET}px {TH.ORB_INSET}px; }}
#title {{ font-size: 15px; font-weight: 500; }}
#sub {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#section {{ font-size: 12px; color: #8ec5fc; font-weight: 500; }}
#row-name {{ font-size: 13px; font-weight: 500; }}
#row-dim {{ font-size: 12px; color: rgba(230,238,243,0.55); }}
#use-key {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#use-val {{ font-size: 11px; font-weight: 600; }}
#row-text {{ font-size: 12px; color: rgba(230,238,243,0.8); }}
#cmd {{ font-family: monospace; font-size: 11px; color: #e6eef3; background-color: rgba(0,0,0,0.25);
        border-radius: 6px; padding: 5px 7px; }}
#small {{ font-size: 12px; color: rgba(230,238,243,0.8); }}
#sep {{ background-color: rgba(255,255,255,0.1); min-height: 1px; min-width: 1px; }}
#card {{ background-color: {CARD_BG}; border-radius: 10px; padding: 8px 10px; }}
#card:hover {{ background-color: #1d2830; }}
#approval {{ background-color: rgba(255,194,71,0.10); border: 1px solid rgba(255,194,71,0.45); border-radius: 10px; padding: 10px; }}
#approval-title {{ font-size: 11px; font-weight: 600; color: {AMBER}; }}
#question {{ background-color: rgba(79,179,255,0.10); border: 1px solid rgba(79,179,255,0.45); border-radius: 10px; padding: 10px; }}
#question-title {{ font-size: 11px; font-weight: 600; color: {BLUE}; }}
#opt {{ background-color: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.14); border-radius: 8px;
        color: #e6eef3; font-size: 12px; padding: 4px 9px; }}
#opt:hover {{ background-color: rgba(255,255,255,0.10); }}
#opt:checked {{ background-color: rgba(79,179,255,0.30); border-color: rgba(79,179,255,0.8); }}
#other {{ background-color: rgba(0,0,0,0.25); color: #e6eef3; border: 1px solid rgba(255,255,255,0.12);
          border-radius: 8px; font-size: 12px; padding: 4px 8px; min-height: 26px; }}
#primary-blue {{ background-color: {BLUE}; color: #04182a; border: none; border-radius: 8px; font-weight: 600;
                 font-size: 13px; padding: 5px 10px; }}
#primary-blue:hover {{ background-color: #7cc6ff; }}
#primary-blue:disabled {{ background-color: rgba(79,179,255,0.25); color: rgba(4,24,42,0.6); }}
button {{ background-image: none; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }}
#primary {{ background-color: {AMBER}; color: #1f1604; border: none; border-radius: 8px; font-weight: 600; font-size: 13px; padding: 5px 10px; }}
#primary:hover {{ background-color: #ffd47a; }}
#plain {{ background-color: transparent; border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; color: #e6eef3; font-size: 13px; padding: 5px 10px; }}
#plain:hover {{ background-color: rgba(255,255,255,0.08); }}
#link {{ background-color: transparent; border: none; color: #8ec5fc; font-size: 12px; padding: 0 4px; min-height: 18px; }}
#link:hover {{ color: #cfe7ff; }}
#x {{ background-color: transparent; border: none; border-radius: 6px; padding: 0 2px; min-height: 18px; min-width: 18px; }}
#x:hover {{ background-color: rgba(255,255,255,0.1); }}
#icon-btn {{ background-color: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 6px; }}
#icon-btn:hover {{ background-color: rgba(255,255,255,0.12); }}
#flash {{ font-size: 12px; color: #ff7a85; padding: 2px 0 4px 0; }}
#act {{ background-color: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.14); border-radius: 7px;
        color: #e6eef3; font-size: 11px; padding: 2px 8px; min-height: 0; }}
#act:hover {{ background-color: rgba(255,255,255,0.12); }}
#icon-btn.on {{ background-color: rgba(79,179,255,0.25); border-color: rgba(79,179,255,0.6); }}
switch {{ background-image: none; background-color: rgba(255,255,255,0.14); border: none; border-radius: 12px;
          min-width: 40px; min-height: 22px; padding: 0; font-size: 0; color: transparent; }}
switch image {{ color: transparent; -gtk-icon-transform: scale(0); }}
switch:checked {{ background-color: {TH.color("teal")}; }}
switch slider {{ background-image: none; background-color: #e6eef3; border: none; border-radius: 9px; box-shadow: none;
                 min-width: 16px; min-height: 16px; margin: 3px; }}
switch:checked slider {{ background-color: #0b1013; }}
""".encode()

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}", "inbox-orb.pid")
GLYPH_FILES = [os.path.expanduser("~/.local/share/lines-icons/glyphs.json"),
               "/customizations/lines-icons/share/glyphs.json"]
FALLBACK = {
    "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "bell-off": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M17 17H4a1 1 0 0 1-.74-1.673C4.59 13.956 6 12.499 6 8a6 6 0 0 1 .258-1.742"/><path d="m2 2 20 20"/><path d="M8.668 3.01A6 6 0 0 1 18 8c0 2.687.77 4.653 1.707 6.05"/>',
    "terminal": '<path d="M12 19h8"/><path d="m4 17 6-6-6-6"/>',
}


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mix(a, b, k):
    ca, cb = rgb(a), rgb(b)
    return tuple(x * (1 - k) + y * k for x, y in zip(ca, cb))


_GLYPHS = None
_GLYPH_CACHE = {}


def glyph_pixbuf(name, size=16, color="#e6eef3"):
    """An icon as a picture, drawn once per name/size/colour and then reused (pixbufs are
    never changed after this, so sharing one is safe)."""
    color = TH.ink(color)                                # the theme's colour (and light mode's)
    key = (name, size, color)
    if key not in _GLYPH_CACHE:
        if len(_GLYPH_CACHE) > 400:
            _GLYPH_CACHE.clear()
        _GLYPH_CACHE[key] = _glyph_pixbuf(name, size, color)
    return _GLYPH_CACHE[key]


def _glyph_pixbuf(name, size=16, color="#e6eef3"):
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


def label(text="", name=None, xalign=0.0, ellipsize=False, lines=1):
    l = Gtk.Label(label=text)
    l.set_xalign(xalign)
    if name:
        l.set_name(name)
    if ellipsize:
        l.set_ellipsize(Pango.EllipsizeMode.END)
        l.set_max_width_chars(10)          # with hexpand, ellipsize at the column's width
    if lines > 1:
        l.set_line_wrap(True)
        l.set_lines(lines)
        l.set_ellipsize(Pango.EllipsizeMode.END)
        l.set_max_width_chars(34)          # natural width = the column's, so the height comes out right
    return l


def sep():
    s = Gtk.Box()
    s.set_name("sep")
    s.set_margin_top(8); s.set_margin_bottom(8)
    return s


def ago(t, now=None):
    s = max(0, int((now or time.time()) - t))
    if s < 60:
        return "now"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        return f"{s // 3600} h"
    return time.strftime("%b %d", time.localtime(t))


def clear(box):
    for ch in box.get_children():
        box.remove(ch)


# ------------------------------------------------------------------ the window
class Inbox(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.open = False
        self.opened_at = 0.0
        self.shape, self.shape_reason = None, None
        self.settings = ST.Settings()
        self.items = ST.Items(self.settings)
        self.agents = {}                  # key -> session
        self.approval_unseen = set()      # agent keys waiting for approval that you haven't seen yet
        self.moon_pulse_until = 0.0
        self.hold_since = None            # while a focus session holds the inbox
        self._anim_id = 0
        self._anim_t0 = time.monotonic()
        self._reshape_id = 0
        self._dnd_cookie = None
        self._state = self._load_state()
        self.bus = None
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            pass

        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "dock")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.place = PL.Place(self, "inbox")      # its spot (Orb-it's Placement map): anchors and margins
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
        # the panel hugs the bottom edge, where the orb is: if the window is ever taller than what's in it (it
        # can stay its old height when something leaves the panel), the spare room is above, out of sight, and
        # the window shrinks back, instead of the orb riding up with empty panel under it
        self.box.set_valign(Gtk.Align.END)
        self.box.connect("size-allocate", self._fit_window)
        self.connect("size-allocate", lambda *_: self._keep_orb_down())
        self.box.connect_after("size-allocate", self._keep_orb_down)

        # ---------------- body (only while open), above the header: the panel grows up and
        # to the right out of the orb in the corner.
        # agents, then notifications (with their settings): one column (preferred) or side by side, to fit the
        # space the layout manager gives; short of room, the settings fold away
        self.body = flow.Flow(gap=18, divider=False, preferred=1, outward=False, rules=True,
                              on_more=lambda: self._choose_shape(), measured=self._fill_notes)
        self.panel_flow = self.body
        self.body.set_margin_start(12)
        self.box.pack_start(self.body, False, False, 0)
        self.col_a = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.col_b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for c in (self.col_a, self.col_b):
            c.set_size_request(300, -1)

        self.approvals = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.col_a.pack_start(self.approvals, False, False, 0)
        self.agents_lbl = label("Agents", "section")
        self.col_a.pack_start(self.agents_lbl, False, False, 0)
        self.agents_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.col_a.pack_start(self.agents_box, False, False, 0)
        self.usage = []
        self._usage_at = 0.0

        nh = Gtk.Box(spacing=8)
        nh.pack_start(label("Notifications", "section"), False, False, 0)
        self.clear_btn = Gtk.Button(label="Clear all")
        self.clear_btn.set_name("link")
        self.clear_btn.connect("clicked", lambda *a: self.clear_all())
        nh.pack_end(self.clear_btn, False, False, 0)
        self.col_b.pack_start(nh, False, False, 0)
        self.flash_lbl = label("", "flash")               # a short message: see flash()
        self.flash_lbl.set_line_wrap(True)
        self.flash_rev = Gtk.Revealer()
        self.flash_rev.add(self.flash_lbl)
        self.flash_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.col_b.pack_start(self.flash_rev, False, False, 0)
        self._flash_id = 0
        self.notes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.col_b.pack_start(self.notes_box, False, False, 0)

        hold = Gtk.Box(spacing=10)
        hold.set_margin_top(4)
        ht2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        ht2.pack_start(label("Hold during focus sessions", "small"), False, False, 0)
        ht2.pack_start(label("Only approvals get through" if not AI_HIDDEN else "Only urgent ones get through",
                             "row-dim"), False, False, 0)
        hold.pack_start(ht2, True, True, 0)
        self.sw_hold = Gtk.Switch()
        self.sw_hold.set_valign(Gtk.Align.CENTER)
        self.sw_hold.set_active(self.settings["hold_during_focus"])
        self.sw_hold.connect("notify::active", lambda w, _p: self.settings.set("hold_during_focus", w.get_active()))
        hold.pack_start(self.sw_hold, False, False, 0)
        self.prefs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.col_b.pack_start(self.prefs_box, False, False, 0)
        self.prefs_box.pack_start(hold, False, False, 0)

        ch = Gtk.Box(spacing=10)
        ct = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        ct.pack_start(label("Chime for attention", "small"), False, False, 0)
        ct.pack_start(label("An agent needs you, or a meeting is near" if not AI_HIDDEN else "A meeting is near",
                            "row-dim"), False, False, 0)
        ch.pack_start(ct, True, True, 0)
        self.sw_chime = Gtk.Switch()
        self.sw_chime.set_valign(Gtk.Align.CENTER)
        self.sw_chime.set_active(self.settings["chime"])
        self.sw_chime.connect("notify::active", lambda w, _p: (self.settings.set("chime", w.get_active()),
                                                               w.get_active() and self._chime(force=True)))
        ch.pack_start(self.sw_chime, False, False, 0)
        self.prefs_box.pack_start(ch, False, False, 0)
        self.body.add_block(self.col_a, fold=self._tighten, importance=0, cost=30, more=False)
        self.body.add_block(self.col_b, fold=self.prefs_box, fold_name="Settings", importance=1)

        self.body_sep = sep()
        self.body_sep.set_margin_start(12)
        self.body_sep.set_margin_bottom(0)
        self.box.pack_start(self.body_sep, False, False, 0)

        # ---------------- header: the orb in the corner, the moon beside it (closed), titles (open)
        self.header = Gtk.Box(spacing=0)
        self.header.set_size_request(-1, ORB)
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(ORB, ORB)
        self.orb.connect("draw", self._draw_orb)
        self.orb_holder = self._clickable(self.orb)
        self.header.pack_start(self.orb_holder, False, False, 0)
        self.moon = Gtk.DrawingArea()
        self.moon.set_size_request(MOON_GAP + MOON + 2, ORB)
        self.moon.connect("draw", self._draw_moon)
        self.moon_ev = self._clickable(self.moon)
        self.header.pack_start(self.moon_ev, False, False, 0)
        self.titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.titles.set_valign(Gtk.Align.CENTER)
        self.titles.set_margin_start(10)
        self.title_lbl = label("Inbox", "title")
        self.sub_lbl = label("", "sub")
        self.titles.pack_start(self.title_lbl, False, False, 0)
        self.titles.pack_start(self.sub_lbl, False, False, 0)
        self.header.pack_start(self.titles, True, True, 0)
        self.dnd_btn = Gtk.Button()
        self.dnd_btn.set_name("icon-btn")
        self.dnd_btn.add(icon("bell-off", 18))
        self.dnd_btn.set_valign(Gtk.Align.CENTER)
        self.dnd_btn.set_tooltip_text("Do Not Disturb: no pulse or chime for new notifications (the inbox still collects them)")
        self.dnd_btn.connect("clicked", lambda *a: self.toggle_dnd())
        self.header.pack_end(self.dnd_btn, False, False, 0)
        self.box.pack_start(self.header, False, False, 0)
        self._orient()

        # ---------------- behaviour
        self.connect("key-press-event", self._on_key)
        self.connect("notify::is-active", self._on_active)
        self.connect("size-allocate", self._on_size)
        self.link = OrbLink("inbox", lambda: self.set_open(False), self._grab_focus,
                            lambda: self.open, self.is_active, self._peers_changed) if OrbLink else None
        self.layouts = OL.Client("inbox", self.place, self._apply_layout, self.link) if OL else None
        _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (self._shortcut(), True)[1])
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            _signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (self._quit(), False)[1])

        self._pending = {}                # Notify call serial -> our item id, until the server's id arrives
        self._app_quiet = False           # an app (e.g. the focus orb) asked the service for quiet
        self.server = DT.NotificationServer(self._srv_notify, self._srv_close, self._srv_quiet)
        self.listener = DT.NotificationListener(
            lambda *a: None if self.server.serving else self._on_notification(*a),
            lambda *a: None if self.server.serving else self._on_note_id(*a),
            lambda *a: None if self.server.serving else self._on_note_closed(*a))
        os.makedirs(ST.AGENTS_DIR, exist_ok=True)
        self._monitor = Gio.File.new_for_path(ST.AGENTS_DIR).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self._monitor.connect("changed", lambda *a: self._schedule_agents())
        self._agents_id = 0
        self.watch = AL.Watch(self.settings)
        self.front = DT.ActiveWindow()            # which window is in front (for permission requests)
        self._asks_checked, self._answered = set(), set()
        self._quiet = set()      # (session, since): it asked while its terminal was in front, so it asks there
        self._deciding = set()   # sessions whose request just came in: is their terminal in front? (no amber yet)
        self._q_sel = {}                          # what you've picked so far on a question card
        self._typing = False
        self._sent_keys = set()                   # sessions whose on-screen prompt we've just answered
        self._settled, self._gone = {}, {}        # approvals answered in the terminal (key -> since)
        self.reload_agents(initial=True)

        self.show_all()
        if not self.place.placed:
            self.hide()                           # no spot on this screen: it keeps collecting, unseen
        self._apply_open_state()
        GLib.timeout_add_seconds(3, self._tick)
        GLib.timeout_add_seconds(5, lambda: (self._check_alerts(), False)[1])
        GLib.timeout_add_seconds(30, self._check_alerts)

    def _clickable(self, child):
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.set_above_child(True)
        ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        ev.add(child)
        ev.connect("button-press-event", lambda w, e: (self.toggle(), True)[1] if e.button == 1 else False)
        ev.orb_keys_skip = True                   # the orb itself: not a stop for the keyboard (Escape closes it)
        return ev

    # ---------------- small saved state
    def _load_state(self):
        try:
            with open(os.path.join(ST.STATE, "state.json")) as f:
                d = json.load(f)
                return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self):
        try:
            os.makedirs(ST.STATE, exist_ok=True)
            with open(os.path.join(ST.STATE, "state.json"), "w") as f:
                json.dump(self._state, f)
        except OSError:
            pass

    # ---------------- open / close
    def start_copies(self):
        """The orb on every other screen it has a spot on (Orb-it's Placement map): a click on one opens the
        panel on that screen."""
        try:
            self.copies = PL.Copies(self, self.place, self._draw_orb, watch=self.orb, is_open=lambda: self.open,
                                     open_=lambda: self.set_open(True), close=lambda: self.set_open(False),
                                     settle=self._place_corner, inner=None)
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

    # Closed, the orb sits this much further in from the corner, right where the open panel puts
    # it (the panel's padding), so opening and closing don't make it jump.
    def _orient(self, v=None, h=None, drop=False, row=False):
        """Which way the panel opens: down (the header on top) or up, right or left (the orb on the right of the
        header). Toward the middle of the screen unless that's crowded (see _choose_shape). drop: it opens past
        the row of orbs, and the orb stays in the row (a stand-in), not in the header."""
        v, h = v or self.place.v, h or self.place.h
        if v != getattr(self, "_cur_v", "up"):            # (built with the header at the bottom)
            PL.flip_column(self.box)
            self._cur_v = v
        self.box.set_valign(Gtk.Align.START if v == "down" else Gtk.Align.END)
        PL.panel_padding(self, v, h, 12 if drop and not row else TH.ORB_INSET, 16 if drop else TH.ORB_INSET, 12, 16)
        PL.mirror_row(self.header, h == "left")
        for w in (self.title_lbl, self.sub_lbl):
            w.set_xalign(1.0 if h == "left" else 0.0)     # next to the orb
        for w in (self.body, self.body_sep):
            w.set_margin_start(0 if h == "left" else 12)
            w.set_margin_end(12 if h == "left" else 0)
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
            self._down_tries = 0                  # _keep_orb_down: a few tries per opening
            self.approval_unseen.clear()          # you've seen them now
            self.moon_pulse_until = 0.0
            self._usage_at = 0.0                  # fresh usage numbers each time it opens
            self.refresh_panel()
        else:
            self.items.mark_seen()                # everything you had in front of you is read
            if self.layouts:
                self.layouts.want(False)
        self._apply_open_state()
        self._sync_anim()
        self.orb.queue_draw()                 # its disc shows only while closed
        if not value and getattr(self, "copies", None):
            self.copies.closed()                  # (on another screen: back home, and its copy shows there again)

    def _apply_open_state(self):
        ctx = self.box.get_style_context()
        (ctx.add_class if self.open else ctx.remove_class)("open")
        for w in (self.body, self.body_sep, self.titles, self.dnd_btn):
            w.set_visible(self.open)
        self.moon_ev.set_visible(not self.open and self._moon_count() > 0)
        self.header.set_size_request(-1, HEADER_H if self.open else ORB)
        if self.open:
            self._choose_shape()
            if self.link:
                self.link.opening()
        keys = self.open and not (self.link and self.link.opened_by_hover())   # opened by the mouse: no keyboard
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE if keys
                                        else GtkLayerShell.KeyboardMode.NONE)
        if self.open:
            if keys:
                self.present()
            self.set_focus(None)                  # nothing focused: Enter does nothing until you point at a button
            for b in (self.clear_btn, self.dnd_btn):
                if not getattr(b, "_hover_focus", False):
                    b._hover_focus = True
                    self._hover_focus(b)
        self.resize(1, 1)
        if self.link:
            self.link.announce()

    # ---------------- how the body is arranged (flow: one column or side by side)
    def _tighten(self, on):
        """Short of room: each agent's status on one line (the whole of it in its tooltip)."""
        self._tight = bool(on)
        for line in getattr(self, "_status_lines", []):
            line.set_lines(1 if on else 2)
        self.agents_box.set_spacing(3 if on else 6)       # and the cards a little closer together
        for card in self.agents_box.get_children():
            if isinstance(card, Gtk.Box):
                card.set_spacing(2 if on else 6)

    def _set_shape(self, shape):
        self.shape = shape
        self.body.apply(shape, up=getattr(self, "_v", "up") == "up", mirror=getattr(self, "_h", "right") == "left")

    def _monitor_size(self):
        return self.place.monitor_size()

    def _choose_shape(self):
        """Tall or wide, and which way to open: toward the middle, else toward the other side, else past the row of
        orbs (with the orb left in the row), whichever covers no other orb or open panel (placement.arrange)."""
        up, mirror = getattr(self, "_v", "up") == "up", getattr(self, "_h", "right") == "left"
        sizes, costs = self.body.sizes(self, up, mirror)     # every way the body can be arranged
        self._sent_sizes = sizes
        cur = None
        if self.layouts:                                  # the layout manager's answer (straight back)
            titles = self.titles.get_preferred_width()[1] + 16
            button = self.dnd_btn.get_preferred_width()[1] + 8
            cur = self.layouts.want(True, sizes, block=(titles, button), costs=costs)   # orb can sit along the header
        if cur is None:                                   # no manager: worked out here
            W, H = self._monitor_size()
            order = sorted(sizes, key=lambda k: costs.get(k, 0))
            v, h, drop, shape, rect = PL.arrange(self.place.spot or "b1", W, H, {k: sizes[k] for k in order},
                                                 PL.peers_on_screen(self.link))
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
                self.standin = PL.StandIn(self, self._draw_orb, lambda ev: self.set_open(False) if ev.button == 1 else None)
            self.standin.show(self.place)
        elif getattr(self, "standin", None):
            self.standin.hide()
        self._fill_notes()
        self._panel_sig = None
        if settle:
            self.box.queue_resize()
            self.resize(1, 1)

    def _peers_changed(self):
        if self.open and not self._reshape_id:
            self._reshape_id = GLib.idle_add(self._reshape)

    def _reshape(self):
        self._reshape_id = 0
        if self.open:
            self._choose_shape()
            # measuring both shapes lays the lists out again, and they can come back shorter even when the shape
            # stays the same: fit to them every time (it used to wait for the next refresh, with the orb riding
            # up on the spare room in between)
            self.box.queue_resize()
            self.resize(1, 1)
        return False

    # ---------------- focus handling (same as the other orbs)
    def _on_active(self, w, _):
        if self.link:
            self.link.announce()
        if not self.is_active() and self.open and time.monotonic() - self.opened_at > 0.4:
            if self.link:
                self.link.focus_lost()
            else:
                self.set_open(False)

    def _grab_focus(self):
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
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
        return False

    # ---------------- agents
    def _schedule_agents(self):
        if not self._agents_id:
            self._agents_id = GLib.timeout_add(150, self._agents_now)

    def _agents_now(self):
        self._agents_id = 0
        self.reload_agents()
        return False

    def _linked_usage(self, now):
        """Plan usage, for the linked agents only (an unlinked agent is gone from the inbox)."""
        out = []
        if AI_HIDDEN:
            return out
        for aid in self.settings["agents"]:
            try:
                u = U.for_account(aid, self.settings.get("accounts") or {}, ST.agent_name(aid, self.settings), now)
            except Exception:
                u = None
            if u:
                u["id"] = aid                       # its own usage alerts (agent_settings)
                out.append(u)
        return out

    def reload_agents(self, initial=False):
        new = {} if AI_HIDDEN else {s["key"]: self._settled_view(s) for s in ST.load_agents(self.settings)}
        if not initial:
            for s, old, state in ST.transitions(self.agents, new):
                if ST.needs_you(s):         # "Finished" and "Waiting for you" show on the agent's card only
                    self._arrived(s)
        else:
            self.approval_unseen = {k for k, s in new.items() if ST.needs_you(s)}
        self.approval_unseen &= {k for k, s in new.items() if self._needs(s)}
        self._quiet &= {(k, s.get("since")) for k, s in new.items()}
        # agent notices from before they moved to the agent cards: tidied away
        def stale(i):
            return i.get("kind") == "agent"
        if self.items.remove_where(stale):
            self._update_moon()
        self.agents = new
        self._sent_keys &= {k for k, s in new.items() if s.get("state") == "approval"}
        self._check_asks()
        self._sync_anim()
        self.orb.queue_draw()
        if self.open:
            self.refresh_panel()

    # ---------------- answering permission requests from here
    def _check_asks(self):
        """A new request always waits here for your answer, whichever window is in front: it moves to the
        agent's terminal when you choose "Go to terminal", or when its wait time runs out."""
        for s in self.agents.values():
            a = ST.pending_ask(s)
            if a is not None:
                self._asks_checked.add(a["id"])

    # ---------------- a prompt answered in the terminal
    def _settled_view(self, s):
        """An approval you've already given in the terminal: the agent says nothing until the
        approved command finishes, so show it as working rather than still needing you."""
        if s.get("state") == "approval" and self._settled.get(s["key"]) == s.get("since"):
            return dict(s, state="working", detail="", task="Running what you approved")
        return s

    def _check_settled(self):
        """Approvals still showing in the inbox whose prompt is gone from their tmux pane, twice
        in a row (6 s): answered there. True when that changes something."""
        changed = False
        for s in ST.load_agents(self.settings):
            k = s["key"]
            if s.get("state") != "approval" or ST.pending_ask(s) or self._settled.get(k) == s.get("since"):
                self._gone.pop(k, None)
                continue
            pane = self._pane(s)
            if not pane or DT.prompt_on_screen(pane):
                self._gone.pop(k, None)
                continue
            self._gone[k] = self._gone.get(k, 0) + 1
            if self._gone[k] >= 2:
                self._settled[k] = s.get("since")
                self._gone.pop(k, None)
                changed = True
        return changed

    def answer_ask(self, a, behavior, answers=None):
        if a["id"] in self._answered:
            return
        self._answered.add(a["id"])
        ST.answer(a["id"], behavior, answers)
        self._q_sel.pop(a["id"], None)
        self._typing = False
        if self.open:
            self.refresh_panel()

    def _live_ask(self, s):
        a = ST.pending_ask(s)
        return a if a is not None and a["id"] not in self._answered else None

    # ---------------- asked while its terminal is in front: it asks there instead
    def _needs(self, s):
        return (ST.needs_you(s) and (s["key"], s.get("since")) not in self._quiet
                and s["key"] not in self._deciding)

    def _pane(self, s, why=None):
        """The agent's tmux pane: the one its hook was started in, else found through its processes. Codex runs
        every window's hooks from one background process, so for Codex the pane is found from its windows."""
        if (s.get("agent") or "").split(":")[0] == "codex":
            pane, how = DT.codex_pane(s.get("session") or "", s.get("prompt_text") or "")
            if why is not None:
                why.append(how)
            if pane:
                return pane
        return s.get("tmux_pane") or DT.tmux_pane(s.get("pids") or [])

    def _arrived(self, s):
        """A request or question just came in. If that agent's own terminal is the window in front, you're
        right there: it asks in the terminal and the inbox stays quiet. Otherwise it waits here (and chimes)."""
        done = {"yes": False}
        self._deciding.add(s["key"])
        note = {"how": ""}

        def log(result):
            try:
                d = os.path.join(ST.STATE if hasattr(ST, "STATE") else os.path.expanduser("~/.local/state/inbox-orb"),
                                 "samples")
                os.makedirs(d, exist_ok=True)
                p = os.path.join(d, "inbox-front.log")
                try:
                    lines = open(p).read().splitlines()[-39:]
                except OSError:
                    lines = []
                lines.append(f"{time.strftime('%H:%M:%S')} {s['key']} state={s.get('state')} "
                             f"ask={'yes' if ST.pending_ask(s) else 'no'} {note['how']} -> {result}")
                with open(p, "w") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass

        def here():
            if done["yes"]:
                return
            done["yes"] = True
            self._deciding.discard(s["key"])
            self.orb.queue_draw()
            log("inbox")
            if not self.open:
                self.approval_unseen.add(s["key"])
            self._chime()
            self._panel_sig = None
            GLib.idle_add(lambda: (self.open and self.refresh_panel(), False)[1])
            return False

        def there():
            if done["yes"]:
                return
            done["yes"] = True
            self._deciding.discard(s["key"])
            self.orb.queue_draw()
            log("terminal")
            self._quiet.add((s["key"], s.get("since")))
            a = ST.pending_ask(s)
            if a is not None:
                self.answer_ask(a, "terminal")          # the hook stops waiting: the agent asks there now
            self._panel_sig = None
            GLib.idle_add(lambda: (self.open and self.refresh_panel(), False)[1])
        pids = s.get("pids") or [s.get("pid")]
        if s.get("test"):           # Orb-it's Test a request: it's meant to show here
            note["how"] = "test request from Orb-it"
            here()
            return
        why = []
        pane = self._pane(s, why)
        if pane:                    # tmux: is the window in front the one showing this agent's session?
            sessions = DT.showing_sessions(pane)
            mark = DT.title_mark(pane, sessions)
            note["how"] = f"pane={pane}{'(' + why[0] + ')' if why else ''} sessions={','.join(sessions)} mark={mark}"
            if not mark:                                  # no terminal shows its session
                here()
                return

            def answered(yes):
                note["how"] += f" kwin_says_in_front={yes}"
                (there if yes else here)()
            self.front.ask_mark(mark, answered)
            GLib.timeout_add(3000, here)                  # no answer from KWin: treat it as not in front
            return
        term = set(DT.terminal_pids(pids))

        def front(pid):
            (there if pid and pid in term else here)()
        self.front.ask(front)
        GLib.timeout_add(800, here)                     # no answer from KWin: treat it as not in front

    def raise_agent(self, s):
        DT.raise_window(s.get("pids") or [s.get("pid")], self._pane(s))

    # ---------------- notifications
    def _missed(self, app, summary, body, desktop=None, at=None):
        """A calendar reminder for an event already behind you (the ones you missed come again at login)."""
        rem = "reminder" in (app or "").lower() or (desktop or "").startswith("org.kde.kalendarac")
        return rem and self.watch.missed_reminder(summary, body, time.time() if at is None else at)

    def _on_notification(self, app, summary, body, hints, serial=0, replaces_id=0):
        if not summary and not body:
            return
        if self._missed(app, summary, body, (hints or {}).get("desktop-entry") if isinstance(hints, dict) else None):
            return
        item = self._add_item(app or "Notification", summary or body, body if summary else "", "note",
                              nid=replaces_id or None)
        if item is not None and serial:
            self._pending[serial] = item["id"]
            if len(self._pending) > 200:
                self._pending.pop(next(iter(self._pending)))

    # ---------------- as the notification service (no other one running)
    def _srv_notify(self, app, summary, body, hints, actions, nid, replaces_id):
        hints = hints if isinstance(hints, dict) else {}
        if not summary and not body:
            return
        if hints.get("transient") and not summary:        # e.g. a volume or brightness flash
            return
        desk = hints.get("desktop-entry") if isinstance(hints.get("desktop-entry"), str) else None
        if self._missed(app, summary, body, desk):       # dismissed, so the reminder app doesn't send it again
            GLib.timeout_add(500, lambda: (self.server.closed(nid, 2), False)[1])
            return
        urgent = hints.get("urgency") in (2, b"\x02")    # critical: gets through quiet and focus holds
        item = self._add_item(app or "Notification", summary or body, body if summary else "", "note",
                              nid=nid, urgent=urgent, quiet=self._dnd_on() and not urgent)
        if item is not None and actions:
            acts = [[k, lbl or ("Open" if k == "default" else k)] for k, lbl in actions][:3]
            self.items.set_field(item["id"], "actions", acts)
            # for when the app has quit by the time you press a button (Spectacle does, a few seconds after
            # its screenshot): what Orb-it can still do itself with the files it named
            urls = hints.get("x-kde-urls") or []
            paths = [u[7:] if u.startswith("file://") else u for u in urls if isinstance(u, str)]
            if paths:
                from urllib.parse import unquote
                self.items.set_field(item["id"], "files", [unquote(x) for x in paths][:4])
            if hints.get("_sender"):
                self.items.set_field(item["id"], "sender", hints["_sender"])
            if isinstance(hints.get("desktop-entry"), str):
                self.items.set_field(item["id"], "desktop", hints["desktop-entry"])
            if self.open:
                self.refresh_panel()

    def _srv_close(self, nid):
        if self.items.remove_where(lambda i: i.get("nid") == nid):
            self._changed()

    def _srv_quiet(self, on):
        self._app_quiet = on
        self._show_dnd()

    def _dnd_on(self):
        return self._dnd_cookie is not None or self._app_quiet

    def _show_dnd(self):
        ctx = self.dnd_btn.get_style_context()
        (ctx.add_class if self._dnd_on() else ctx.remove_class)("on")
        self._panel_sig = None
        if self.open:
            self.refresh_panel()

    def act(self, it, key):
        """One of a notification's actions, chosen here: the app gets it as if clicked in a popup. If the app
        has quit since (Spectacle does), Orb-it does what it can itself: open the file, or annotate it."""
        sender = it.get("sender")
        alive = bool(sender) and self.server.alive(sender)
        lbl = dict((k, l) for k, l in it.get("actions") or []).get(key, key)
        if sender and not alive:
            self._act_log(f"{it.get('app')} · {lbl}: the app has quit, so the inbox does it")
            self._act_ourselves(it, key)                   # the notification goes once that worked
            return
        self._act_log(f"{it.get('app')} · {lbl}: passed to the app ({sender or 'sender not known'})")
        self.server.invoke(it.get("nid"), key, self._activation_token())
        self.items.remove(it["id"])
        self._changed()

    # ---------------- where a notification goes
    UPDATERS = ("dnf app center", "discover", "software updates", "software", "packagekit", "dnfdragora",
                "nobara updater", "update manager")

    def _link_for(self, it):
        """(label, target) for a notification's link, or None: Orb-it's update alerts open its Updates card,
        network ones the network settings, update ones the app that has them; another app's notification
        opens that app, when it says which it is."""
        if it.get("kind") == "alert":
            return ("Open Updates", ("orbit", "updates")) if str(it.get("key", "")).startswith("update:") else None
        if it.get("kind") != "note":
            return None                                   # (an agent has its own buttons)
        app = (it.get("app") or "").strip()
        low, desk = app.lower(), (it.get("desktop") or "").strip()
        if low == "network management" or "networkmanagement" in desk.lower() or "network-manager" in desk.lower():
            try:
                import orb_desktop
                net = orb_desktop.settings_cmd("kcm_networkmanagement")
            except ImportError:
                net = ["systemsettings", "kcm_networkmanagement"]
            return ("Network settings", ("cmd", net)) if net else None
        words = f"{it.get('summary', '')} {it.get('body', '')}".lower()
        updates = low in self.UPDATERS or ("update" in words and "available" in words)
        info = self._app_info(desk, app if updates else None)
        if info is None or info.get_id() in ("org.kde.plasmashell.desktop",):
            return None
        if updates:
            if info.get_id().startswith("org.kde.discover"):
                return ("See updates", ("cmd", ["plasma-discover", "--mode", "update"]))
            return ("See updates", ("app", info.get_id()))
        return (f"Open {info.get_display_name()}", ("app", info.get_id()))

    @staticmethod
    def _app_info(desk, name=None):
        """The app a notification came from: by the desktop entry it named, else (name) by its name."""
        for d in ([desk, desk + ".desktop"] if desk else []):
            try:
                info = Gio.DesktopAppInfo.new(d)
            except TypeError:
                info = None
            if info is not None:
                return info
        if name:
            for group in Gio.DesktopAppInfo.search(name) or []:
                for d in group:
                    info = Gio.DesktopAppInfo.new(d)
                    if info is not None and info.get_display_name().lower() == name.lower():
                        return info
        return None

    def follow(self, target):
        """Go where a notification's link points, and close the inbox."""
        how, what = target
        ctx = Gdk.Display.get_default().get_app_launch_context()
        try:
            if how == "orbit":
                start = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orb-it",
                                     "start-orb-it.sh")
                subprocess.Popen([start, "--page", what], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif how == "app":
                Gio.DesktopAppInfo.new(what).launch([], ctx)
            elif shutil.which(what[0]):
                env = dict(os.environ)
                tok = self._activation_token()
                if tok:
                    env["XDG_ACTIVATION_TOKEN"] = tok
                subprocess.Popen(what, start_new_session=True, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                self.flash(f"{what[0]} isn't installed")
                return
        except (OSError, GLib.Error) as e:
            self.flash(f"Couldn't open it: {e}")
            return
        self.set_open(False)

    def flash(self, text, secs=5):
        """A short message under the Notifications heading that goes away by itself."""
        self.flash_lbl.set_text(text)
        self.flash_rev.set_reveal_child(True)
        if self._flash_id:
            GLib.source_remove(self._flash_id)

        def gone():
            self._flash_id = 0
            self.flash_rev.set_reveal_child(False)
            return False
        self._flash_id = GLib.timeout_add_seconds(secs, gone)

    def _act_log(self, line):
        """~/.local/state/inbox-orb/actions.log: what each notification button did (the last 200)."""
        try:
            os.makedirs(ST.STATE, exist_ok=True)
            p = os.path.join(ST.STATE, "actions.log")
            try:
                lines = open(p).read().splitlines()[-199:]
            except OSError:
                lines = []
            lines.append(time.strftime("%Y-%m-%d %H:%M:%S ") + line)
            with open(p, "w") as f:
                f.write("\n".join(lines) + "\n")
        except OSError:
            pass

    def _activation_token(self):
        """A Wayland activation token, so the app may bring its window to the front (None if GTK can't)."""
        try:
            ctx = Gdk.Display.get_default().get_app_launch_context()
            return ctx.get_startup_notify_id(None, []) or None
        except Exception:
            return None

    def _ourselves(self, it, key):
        """What pressing this button does when its app is gone: a command, or None if it can't be done."""
        files = [f for f in it.get("files") or [] if os.path.exists(f)]
        if not files:
            return None
        lbl = dict((k, l) for k, l in it.get("actions") or []).get(key, "").lower()
        who = (it.get("app", "") + " " + it.get("desktop", "")).lower()
        if "annotat" in lbl or ("edit" in lbl and "spectacle" in who):
            if "spectacle" in who and shutil.which("spectacle"):
                return [["spectacle", "--edit-existing", files[0]],
                        ["spectacle", "--new-instance", "--edit-existing", files[0]]]
            return None
        if "folder" in lbl or "directory" in lbl or "location" in lbl:
            return [["xdg-open", os.path.dirname(files[0])]]
        if key == "default" or lbl in ("open", "view", "show", "") or lbl.startswith("open"):
            return [["xdg-open", files[0]], ["kde-open", files[0]], ["gio", "open", files[0]]]
        return None

    def _act_ourselves(self, it, key):
        """Try each way in turn: one that is still running after 3 s, or finished fine, worked. If none do, the
        notification stays and a message says so; what each said is in actions.log."""
        cmds = [c for c in self._ourselves(it, key) or [] if shutil.which(c[0])]
        lbl = dict((k, l) for k, l in it.get("actions") or []).get(key, key)
        what = "Spectacle" if "spectacle" in " ".join(" ".join(c) for c in cmds[:1]) else \
            os.path.basename((it.get("files") or ["it"])[0])
        tok = self._activation_token()

        def failed():
            self._act_log(f"  couldn't {lbl.lower()}: every way failed")
            self.flash(f"Couldn't open {what}")

        def attempt(i):
            if i >= len(cmds):
                failed()
                return
            cmd = cmds[i]
            env = dict(os.environ)
            if tok:
                env["XDG_ACTIVATION_TOKEN"] = tok
            try:
                err = open(os.path.join(ST.STATE, "actions.err"), "w+")
                proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=err, start_new_session=True)
            except OSError as e:
                self._act_log(f"  {' '.join(cmd)}: couldn't start ({e})")
                attempt(i + 1)
                return
            start = time.monotonic()

            def check():
                rc = proc.poll()
                if rc is None and time.monotonic() - start < 3:
                    return True                            # still going: look again
                if rc is None or rc == 0:
                    self._act_log(f"  {' '.join(cmd)}: worked" + (" (still running)" if rc is None else ""))
                    self.items.remove(it["id"])
                    self._changed()
                    return False
                try:
                    err.seek(0)
                    said = " ".join(err.read().split())[-300:]
                except (OSError, ValueError):
                    said = ""
                self._act_log(f"  {' '.join(cmd)}: stopped with code {rc}" + (f": {said}" if said else ""))
                attempt(i + 1)
                return False
            GLib.timeout_add(250, check)
        if not cmds:
            failed()
            return
        os.makedirs(ST.STATE, exist_ok=True)
        attempt(0)

    def _on_note_id(self, serial, nid):
        item_id = self._pending.pop(serial, None)
        if item_id is not None:
            self.items.set_field(item_id, "nid", nid)

    def _on_note_closed(self, nid, reason):
        # 2: you dismissed it in Plasma · 3: the app that sent it took it back. Either way it's
        # no longer something to look at. (1 is just the popup timing out: keep it.)
        if reason in (2, 3) and self.items.remove_where(lambda i: i.get("nid") == nid):
            self._changed()

    def _add_item(self, app, summary, body, kind, key=None, nid=None, urgent=False, quiet=False):
        item = self.items.add(app, summary, body, kind, replaces_key=key, nid=nid)
        if item is None:
            return None
        if urgent:
            self.items.set_field(item["id"], "urgent", True)
            item["urgent"] = True
        if self.open:
            self.refresh_panel()
        elif quiet:
            pass                                          # Do Not Disturb: collected, no pulse
        elif not self._holding() or urgent:
            self.moon_pulse_until = time.monotonic() + 3.0
            if urgent or self.settings["chime_all"]:
                self._chime()
        self._sync_anim()
        self._update_moon()
        return item

    def _chime(self, force=False):
        """A short sound when the inbox wants you: an agent waiting on you, a meeting coming up
        (and every new item, with chime_all). Not while Do Not Disturb is on here; at most once
        every few seconds."""
        if not force and (not self.settings["chime"] or self._dnd_on()):
            return False
        now = time.monotonic()
        if not force and now - getattr(self, "_chimed_at", -99) < 4:
            return False
        self._chimed_at = now
        sound = next((p for p in CHIMES if os.path.exists(p)), None)
        for argv in (["canberra-gtk-play", "-i", "message-new-instant", "-d", "Inbox orb"],
                     ["pw-play", sound] if sound else None, ["paplay", sound] if sound else None):
            if argv and shutil.which(argv[0]):
                subprocess.Popen(argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
        return False

    def _changed(self):
        self._update_moon()
        if self.open:
            self.refresh_panel()

    def clear_all(self):
        for i in self.items.items:
            if i.get("kind") == "alert" and i.get("key"):
                self.watch.mute(i["key"])
        for i in self.items.items:
            if i.get("kind") == "note" and i.get("nid"):
                self.server.closed(i["nid"], 2)
        self.items.clear()
        self.refresh_panel()
        self._update_moon()

    def dismiss(self, item_id):
        it = next((i for i in self.items.items if i.get("id") == item_id), None)
        if it and it.get("kind") == "alert" and it.get("key"):
            self.watch.mute(it["key"])
        if it and it.get("kind") == "note" and it.get("nid"):
            self.server.closed(it["nid"], 2)
        self.items.remove(item_id)
        self.refresh_panel()
        self._update_moon()

    def _holding(self):
        return self.settings["hold_during_focus"] and ST.focus_hold()

    def _moon_count(self):
        if self._holding():
            since = self.hold_since or time.time()
            return len({i["id"] for i in self.items.unseen(before=since)}
                       | {i["id"] for i in self.items.unseen() if i.get("urgent")})
        return len(self.items.unseen())

    def _update_moon(self):
        n = self._moon_count()
        self.moon_ev.set_visible(not self.open and n > 0)
        self.moon.set_tooltip_text(f"{n} new notification{'s' if n != 1 else ''}" if n else None)
        self.moon.queue_draw()
        if not self.open:
            self.resize(1, 1)

    # ---------------- Do Not Disturb (an inhibition held by the inbox, like the focus orb's)
    def toggle_dnd(self):
        if self.server.serving or self._dnd_cookie == -1:     # we're the service: quiet is ours to keep
            self._dnd_cookie = None if self._dnd_cookie is not None else -1
            self._show_dnd()
            return
        if self.bus is None:
            return
        if self._dnd_cookie is None:
            try:
                self._dnd_cookie = self.bus.call_sync(
                    "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                    "Inhibit", GLib.Variant("(ssa{sv})", ("inbox-orb", "Do Not Disturb from the inbox", {})),
                    GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
            except GLib.Error:
                self._dnd_cookie = None
        else:
            cookie, self._dnd_cookie = self._dnd_cookie, None
            try:
                self.bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                   "org.freedesktop.Notifications", "UnInhibit", GLib.Variant("(u)", (cookie,)),
                                   None, Gio.DBusCallFlags.NONE, 2000, None)
            except GLib.Error:
                pass
        self._show_dnd()

    # ---------------- alerts the inbox raises by itself (alerts.py)
    def _check_alerts(self):
        now = time.time()
        if now - self._usage_at > 30:
            self._usage_at = now
            self.usage = self._linked_usage(now)
        changed = False
        for ev in self.watch.check(self.usage, now):
            if ev[0] == "raise":
                _, key, app, summary, body = ev
                old = next((i for i in self.items.items if i.get("key") == key), None)
                if old and old.get("summary") == summary and old.get("body") == body:
                    continue                                  # same alert, already there
                if old and old.get("summary") == summary:     # just new numbers: update quietly
                    old["body"] = body
                    self.items.save()
                    changed = True
                    continue
                self._add_item(app, summary, body, "alert", key=key, urgent=key.startswith("meeting:"))
            else:
                changed |= self.items.remove_where(lambda i, k=ev[1]: i.get("key") == k)
        # calendar reminders ("R - Ninja · Event starts in 30 minutes") once their event is over, and ones that
        # came for an event already behind you (missed ones, sent again at login)
        def over(i):
            if i.get("kind") != "note" or "reminder" not in (i.get("app") or "").lower():
                return False
            at = float(i.get("time", now))
            if self.watch.ended_event(i.get("summary"), at, now) is True:
                return True
            if self._missed(i.get("app"), i.get("summary"), i.get("body"), i.get("desktop"), at):
                if i.get("nid"):
                    self.server.closed(i["nid"], 2)
                return True
            return False
        changed |= self.items.remove_where(over)
        if changed:
            self._changed()
        return True

    # ---------------- the clock
    def _tick(self):
        holding = self._holding()
        if holding and self.hold_since is None:
            self.hold_since = time.time()
        elif not holding and self.hold_since is not None:
            held = [i for i in self.items.unseen() if i["time"] > self.hold_since]
            self.hold_since = None
            if held and not self.open:
                self.moon_pulse_until = time.monotonic() + 3.0      # the break: show what waited
        if any(s.get("pid") and not ST.pid_alive(s["pid"]) for s in self.agents.values()):
            self.reload_agents()
        elif self._check_settled():
            self.reload_agents()
        if self.items.prune():
            self._changed()
        self._update_moon()
        self._sync_anim()
        if self.open:
            self.refresh_panel()
        return True

    # ---------------- animation: approval pulse, working spinner, moon pulse
    def orb_needs_you(self):
        """An agent is waiting for your approval (orb_fade: a see-through orb turns solid)."""
        if self.approval_unseen:
            return True
        return any(s.get("state") == "approval" for s in self.agents.values()
                   if (s["key"], s.get("since")) not in self._quiet and s["key"] not in self._deciding)

    def _fit_window(self, box, alloc):
        """The window is taller than what's in it: shrink it, once for each new height of the panel (so it
        can never keep asking: a desktop that sizes the window a little differently would make that a loop)."""
        win_h = self.get_allocated_height()
        _min, nat = box.get_preferred_height()           # what's in the panel now (it may have just got shorter)
        taller = win_h > alloc.height + 2 or alloc.height > nat + 2
        if taller and (alloc.height, nat) != getattr(self, "_fitted_for", None) and not getattr(self, "_fit_id", 0):
            self._fitted_for = (alloc.height, nat)

            def fit():
                self._fit_id = 0
                self._fits = getattr(self, "_fits", 0) + 1
                self.box.queue_resize()
                self.resize(1, 1)
                return False
            self._fit_id = GLib.idle_add(fit)

    def _keep_orb_down(self, *_):
        """Open, the orb sits on the bottom edge. If it's ever riding up (stale space under it after the panel's
        contents got shorter), measure everything again and fit: straight away, a few times at most per opening."""
        if not self.open or getattr(self, "_down_id", 0) or getattr(self, "_down_tries", 0) >= 4 \
                or getattr(self, "_drop", False):
            return
        try:
            y = self.orb.translate_coordinates(self, 0, 0)
            if getattr(self, "_v", self.place.v) == "down":   # opening down: the header on top, space above it
                gap = y[1] if y else 0
            else:
                gap = self.get_allocated_height() - ((y[1] if y else 0) + self.orb.get_allocated_height())
        except Exception:
            return
        if gap <= 8:
            return

        def fix():
            self._down_id = 0
            self._down_tries = getattr(self, "_down_tries", 0) + 1
            for w in (self.header, self.body, self.box):
                w.queue_resize()
            self.resize(1, 1)
            return False
        self._down_id = GLib.idle_add(fix)

    def _wants_anim(self):
        working = any(s.get("state") == "working" for s in self.agents.values())
        if self.open:
            return working                    # the working ring keeps turning (redrawn only now and then, it jumped)
        return bool(self.approval_unseen) or working or time.monotonic() < self.moon_pulse_until

    def _sync_anim(self):
        if self._wants_anim() and not self._anim_id:
            self._anim_id = GLib.timeout_add(66, self._anim)      # 15 frames a second
        elif not self._wants_anim() and self._anim_id:
            GLib.source_remove(self._anim_id)
            self._anim_id = 0
        self.orb.queue_draw()
        self.moon.queue_draw()

    def _anim(self):
        self.orb.queue_draw()
        if time.monotonic() < self.moon_pulse_until + 0.2:
            self.moon.queue_draw()
        if not self._wants_anim():
            self._anim_id = 0
            return False
        return True

    @staticmethod
    def _wave(period=1.0):
        return (1 - math.cos(2 * math.pi * ((time.monotonic() % period) / period))) / 2

    def _draw_orb(self, w, cr):
        W = w.get_allocated_width()
        c, R = W / 2, W / 2
        states = [s.get("state") for s in self.agents.values()      # not one that's asking in its terminal
                  if (s["key"], s.get("since")) not in self._quiet and s["key"] not in self._deciding]
        waiting = bool(self.approval_unseen) and not self.open
        pulsing = waiting and self.settings["flash"]
        # waiting for you: the orb pulses yellow, or (Pulse to get attention off) turns yellow and stays so
        k = self._wave() if pulsing else (1.0 if waiting else 0.0)
        if not self.open or k > 0:
            # Closed, the orb has its own dark disc. Open, the panel is behind it: a disc there
            # would poke out past the panel's rounded corner and look like the orb had moved.
            cr.set_source_rgb(*mix(BG, AMBER, k))
            cr.arc(c, c, R, 0, 2 * math.pi)
            cr.fill()
        lw, r = W * 0.065, W * 0.42
        cr.set_line_cap(1)
        cr.set_line_width(lw)
        if "approval" in states:
            cr.set_source_rgb(*(rgb(BG) if k > 0.5 else rgb(AMBER)))
            cr.arc(c, c, r, 0, 2 * math.pi)
            cr.stroke()
        elif "working" in states:
            cr.set_source_rgba(*rgb(CYAN), 0.18)
            cr.arc(c, c, r, 0, 2 * math.pi)
            cr.stroke()
            a = (time.monotonic() * 2.2) % (2 * math.pi)
            cr.set_source_rgb(*rgb(CYAN))
            cr.arc(c, c, r, a, a + 1.6)
            cr.stroke()
        pb = glyph_pixbuf("inbox", 20, "#1f1604" if k > 0.5 else "#e6eef3")
        if pb is not None:
            Gdk.cairo_set_source_pixbuf(cr, pb, c - pb.get_width() / 2, c - pb.get_height() / 2)
            cr.paint()
        return False

    def _draw_moon(self, w, cr):
        n = self._moon_count()
        if n <= 0:
            return False
        Hh = w.get_allocated_height()
        cx, cy, r = MOON_GAP + MOON / 2, Hh - MOON / 2, MOON / 2
        k = 0.0
        if time.monotonic() < self.moon_pulse_until and self.settings["flash"]:
            k = self._wave()
        cr.set_source_rgb(*mix(BG, ACCENT, k))
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*rgb(ACCENT))
        cr.set_line_width(2)
        cr.arc(cx, cy, r - 1, 0, 2 * math.pi)
        cr.stroke()
        txt = str(n) if n < 100 else "99+"
        cr.select_font_face("Noto Sans", 0, 1)
        cr.set_font_size(12 if n < 10 else 10)
        ex = cr.text_extents(txt)
        cr.move_to(cx - ex.width / 2 - ex.x_bearing, cy - ex.height / 2 - ex.y_bearing)
        cr.set_source_rgb(*(rgb(TH.ink("#0b1013")) if k > 0.5 else FG))
        cr.show_text(txt)
        return False

    # ---------------- the panel
    def refresh_panel(self):
        if not self.open:
            return
        now = time.time()
        agents = list(self.agents.values())
        waiting = [s for s in agents if self._needs(s)]
        n_new = len(self.items.unseen())
        kinds = len({s["name"] for s in agents})
        bits = [(f"{kinds} agent{'s' if kinds != 1 else ''}"
                 + (f" ({len(agents)} sessions)" if len(agents) > kinds else "")) if agents else "no agents"]
        if AI_HIDDEN:
            bits = []
        if waiting:
            bits.append(f"{len(waiting)} waiting on you")
        bits.append(f"{n_new} new" if n_new else "nothing new")
        if self._dnd_on():
            bits.append("Do Not Disturb")
        elif ST.focus_dnd():
            bits.append("Do Not Disturb (focus)")
        self.sub_lbl.set_text(" · ".join(bits))

        if now - self._usage_at > 30:
            self._usage_at = now
            self.usage = self._linked_usage(now)

        # rebuild the lists only when what they show has changed (no flicker, no needless work)
        sig = (tuple((s["key"], s.get("state"), s.get("detail"), s.get("task"), ago(float(s.get("since", now)), now),
                      (self._live_ask(s) or {}).get("id"),
                      s.get("state") == "approval" and DT.prompt_on_screen(self._pane(s))
                      and s["key"] not in self._sent_keys)
                     for s in agents),
               tuple((u["agent"], tuple((w["name"], round(w["left"]), U.when(w["resets"], now)) for w in u["windows"]))
                     for u in self.usage),
               tuple((i["id"], i.get("seen"), ago(i["time"], now)) for i in self.items.items[:LIST_TALL + 1]),
               len(self.items.items), self.shape, self._dnd_on())
        if sig == getattr(self, "_panel_sig", None) or self._typing:
            return                                   # nothing new, or you're typing an answer: leave it be
        self._panel_sig = sig
        clear(self.approvals)
        for s in waiting:
            a = self._live_ask(s)
            if s.get("question_in_terminal") and not a:
                card = self._terminal_question_card(s)
            else:
                card = self._question_card(s, a) if a and a.get("kind") == "question" else self._approval_card(s)
            self.approvals.pack_start(self._hover_focus(card), False, False, 0)
        clear(self.agents_box)
        self._status_lines = []
        use = {u["agent"]: u for u in self.usage}
        groups = {}                                      # one card per agent, all its sessions inside
        for s in agents:
            groups.setdefault(s["name"], []).append(s)
        for name, sessions in groups.items():
            sessions.sort(key=lambda s: (STATE_RANK.get(s.get("state"), 9), -float(s.get("since", 0))))
            self.agents_box.pack_start(self._agent_card(name, sessions, use.get(name), now), False, False, 0)
        if agents:                                       # the other agent, not running: just its usage
            for u in self.usage:
                if u["agent"] not in groups:
                    self.agents_box.pack_start(self._agent_card(u["agent"], [], u, now), False, False, 0)
        self._fill_notes()
        for w in (self.approvals, self.agents_box, self.notes_box):
            w.show_all()
        self.approvals.set_visible(bool(waiting))
        self.agents_lbl.set_visible(bool(agents))       # no agents running: no Agents section at all
        self.agents_box.set_visible(bool(agents))
        self._a_shown = bool(waiting or agents)          # nothing above the notifications: no divider either
        if self.col_a.get_visible() != self._a_shown:
            self.col_a.set_visible(self._a_shown)
            if self.open:
                self.body.arrange(None)
        self.resize(1, 1)                          # grow or shrink to fit what's there now

    def _fill_notes(self):
        clear(self.notes_box)
        limit = LIST_WIDE if (self.body.current or (1,))[0] > 1 else LIST_TALL   # side by side: shorter
        items = self.items.items
        if not items:
            self.notes_box.pack_start(label("Nothing new", "row-dim"), False, False, 0)
        for it in items[:limit]:
            self.notes_box.pack_start(self._note_row(it), False, False, 0)
        if len(items) > limit:
            self.notes_box.pack_start(label(f"and {len(items) - limit} more", "row-dim"), False, False, 0)
        self.clear_btn.set_visible(bool(items))
        self.notes_box.show_all()

    def _question_card(self, s, a):
        """An agent's question(s), answered here: pick an option (or type one) for each, then Send."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.set_name("question")
        n = len(a["questions"])
        card.pack_start(label("A QUESTION FOR YOU" if n == 1 else f"{n} QUESTIONS FOR YOU", "question-title"),
                        False, False, 0)
        who = s["name"] + (f" · {s['project']}" if s.get("project") else "")
        card.pack_start(label(who, "row-name"), False, False, 0)
        sel = self._q_sel.setdefault(a["id"], {"picked": {}, "other": {}})
        send = Gtk.Button(label="Send")
        send.set_name("primary-blue")

        def answers():
            out = {}
            for i, q in enumerate(a["questions"]):
                typed = sel["other"].get(i, "").strip()
                picked = [o for o in q["options"] if o in sel["picked"].get(i, [])]
                val = typed or ", ".join(picked)
                if not val:
                    return None
                out[q["question"]] = val
            return out

        def sync():
            send.set_sensitive(answers() is not None)

        for i, q in enumerate(a["questions"]):
            if q.get("header") and n > 1:
                card.pack_start(label(q["header"].upper(), "row-dim"), False, False, 0)
            card.pack_start(label(q["question"], "row-text", lines=4), False, False, 0)
            opts = Gtk.FlowBox()
            opts.set_selection_mode(Gtk.SelectionMode.NONE)
            opts.set_max_children_per_line(2)
            opts.set_column_spacing(6)
            opts.set_row_spacing(6)
            opts.set_homogeneous(False)
            buttons = []
            for o in q["options"]:
                b = Gtk.ToggleButton(label=o)
                b.set_name("opt")
                b.get_child().set_line_wrap(True)
                b.get_child().set_max_width_chars(16)
                b.set_active(o in sel["picked"].get(i, []))

                def toggled(btn, i=i, o=o, q=q, buttons=buttons):
                    cur = sel["picked"].setdefault(i, [])
                    if btn.get_active():
                        if not q["multi"]:
                            for other in buttons:
                                if other is not btn and other.get_active():
                                    other.set_active(False)
                            cur[:] = []
                        if o not in cur:
                            cur.append(o)
                    elif o in cur:
                        cur.remove(o)
                    sync()
                b.connect("toggled", toggled)
                # Enter on an answer sends the card (rather than un-picking the answer)
                b.connect("key-press-event", lambda w, ev: (send.clicked() if send.get_sensitive() else None, True)[1]
                          if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter) else False)
                buttons.append(b)
                opts.add(b)
            if q["options"]:
                card.pack_start(opts, False, False, 0)
            e = Gtk.Entry()
            e.set_name("other")
            e.set_placeholder_text("Something else…" if q["options"] else "Your answer")
            e.set_text(sel["other"].get(i, ""))
            e.connect("changed", lambda w, i=i: (sel["other"].__setitem__(i, w.get_text()), sync()))
            e.connect("activate", lambda w: send.clicked() if send.get_sensitive() else None)
            e.connect("focus-in-event", lambda *x: setattr(self, "_typing", True))
            e.connect("focus-out-event", lambda *x: setattr(self, "_typing", False))
            card.pack_start(e, False, False, 0)
        row = Gtk.Box(spacing=8)
        send.connect("clicked", lambda *x: answers() and self.answer_ask(a, "answer", answers()))
        go = Gtk.Button(label="Terminal")
        go.set_name("plain")
        go.set_tooltip_text("Answer it in the terminal instead")
        go.connect("clicked", lambda *x: (self.answer_ask(a, "terminal"), self.raise_agent(s), self.set_open(False)))
        row.pack_start(send, True, True, 0)
        row.pack_start(go, False, False, 0)
        card.pack_start(row, False, False, 0)
        sync()
        return card

    def _terminal_question_card(self, s):
        """A question the agent asks in its own terminal (Gemini): what it asks, and a way there."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.set_name("question")
        qs = s.get("questions") or []
        card.pack_start(label("A QUESTION FOR YOU" if len(qs) <= 1 else f"{len(qs)} QUESTIONS FOR YOU",
                              "question-title"), False, False, 0)
        who = s["name"] + (f" · {s['project']}" if s.get("project") else "")
        card.pack_start(label(who, "row-name"), False, False, 0)
        for q in qs or [{"question": s.get("detail") or "It's waiting for your answer", "options": []}]:
            card.pack_start(label(q.get("question", ""), "row-text", lines=3), False, False, 0)
            if q.get("options"):
                card.pack_start(label("  ·  ".join(q["options"]), "row-dim", lines=2), False, False, 0)
        go = Gtk.Button(label="Answer in the terminal")
        go.set_name("primary-blue")
        go.connect("clicked", lambda *x: (self.raise_agent(s), self.set_open(False)))
        row = Gtk.Box(spacing=8)
        row.pack_start(go, True, True, 0)
        card.pack_start(row, False, False, 0)
        return card

    @staticmethod
    def _hover_focus(widget):
        """Buttons in a card take keyboard focus when the mouse is on them, so Enter presses the highlighted one."""
        stack = [widget]
        while stack:
            w = stack.pop()
            if isinstance(w, Gtk.Button):
                w.connect("enter-notify-event", lambda b, *_: (b.grab_focus() if b.get_sensitive() else None, False)[1])
            elif isinstance(w, Gtk.Container):
                stack.extend(w.get_children())
        return widget

    def _approval_card(self, s):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.set_name("approval")
        card.pack_start(label("NEEDS YOUR APPROVAL", "approval-title"), False, False, 0)
        who = s["name"] + (f" · {s['project']}" if s.get("project") else "")
        card.pack_start(label(who, "row-name"), False, False, 0)
        a = self._live_ask(s)
        if a and a.get("command"):                  # exactly what you'd be approving
            if a.get("tool"):
                card.pack_start(label(a["tool"] + (f" · {s['detail'].split(': ', 1)[-1]}" if s.get("detail") else ""),
                                      "row-text", lines=2), False, False, 0)
            cmd = label(a["command"], "cmd", lines=4)
            cmd.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            cmd.set_tooltip_text(a["command"])        # the whole of it, if it's cut short here
            card.pack_start(cmd, False, False, 0)
        elif s.get("detail"):
            card.pack_start(label(s["detail"], "row-text", lines=2), False, False, 0)
        row = Gtk.Box(spacing=8)
        pane = None if a else self._pane(s)
        on_screen = DT.prompt_on_screen(pane) if pane and s["key"] not in self._sent_keys else None
        if not a and on_screen:                 # the prompt is up in its terminal (tmux): answer it there
            def press(allow):
                ok = DT.answer_on_screen(pane, on_screen, allow)
                if ok:
                    self._sent_keys.add(s["key"])
                else:
                    self.raise_agent(s)
                    self.set_open(False)
                self._panel_sig = None
                if self.open:
                    self.refresh_panel()
            yes = Gtk.Button(label="Approve")
            yes.set_name("primary")
            yes.set_tooltip_text("Answers the prompt in its terminal")
            yes.connect("clicked", lambda *x: press(True))
            no = Gtk.Button(label="Deny")
            no.set_name("plain")
            no.connect("clicked", lambda *x: press(False))
            go = Gtk.Button(label="Terminal")
            go.set_name("plain")
            go.connect("clicked", lambda *x: (self.raise_agent(s), self.set_open(False)))
            row.pack_start(yes, True, True, 0)
            row.pack_start(no, True, True, 0)
            row.pack_start(go, False, False, 0)
        elif a:
            yes = Gtk.Button(label="Approve")
            yes.set_name("primary")
            yes.connect("clicked", lambda *x: self.answer_ask(a, "allow"))
            no = Gtk.Button(label="Deny")
            no.set_name("plain")
            no.connect("clicked", lambda *x: self.answer_ask(a, "deny"))
            go = Gtk.Button(label="Terminal")
            go.set_name("plain")
            go.set_tooltip_text("Answer it in the terminal instead")
            go.connect("clicked", lambda *x: (self.answer_ask(a, "terminal"), self.raise_agent(s), self.set_open(False)))
            row.pack_start(yes, True, True, 0)
            row.pack_start(no, True, True, 0)
            row.pack_start(go, False, False, 0)
        else:
            go = Gtk.Button(label="Go to terminal")
            go.set_name("primary")
            go.connect("clicked", lambda *x: (self.raise_agent(s), self.set_open(False)))
            row.pack_start(go, True, True, 0)
        card.pack_start(row, False, False, 0)
        return card

    def _agent_card(self, name, sessions, u, now):
        """One card per agent (Claude, Codex): dot and name on the left, its plan usage on the right
        (once, however many sessions are running), then one line per session underneath: what it's
        doing. Click a line to bring that session's terminal forward. No sessions: just the usage."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2 if getattr(self, "_tight", False) else 6)
        card.set_name("card")
        top_ev = Gtk.EventBox()
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(spacing=7)
        left.set_valign(Gtk.Align.CENTER)
        col = STATE_C.get(sessions[0].get("state"), GREY) if sessions else GREY    # the most urgent one
        left.pack_start(self._dot(col, 8), False, False, 0)
        left.pack_start(label(name, "row-name"), False, False, 0)
        if len(sessions) > 1:
            left.pack_start(label(f"{len(sessions)} sessions", "row-dim"), False, False, 0)
        top.pack_start(left, True, True, 0)
        if u and u.get("windows"):
            top.pack_end(self._usage_block(u, now), False, False, 0)
        top_ev.add(top)
        if sessions:
            top_ev.set_tooltip_text("Bring its terminal forward")
            top_ev.connect("button-press-event", lambda *a, s=sessions[0]: (self.raise_agent(s), self.set_open(False), True)[2])
        card.pack_start(top_ev, False, False, 0)
        many = len(sessions) > 1
        projects = {s.get("project") for s in sessions}
        for s in sessions:
            state = STATE_TXT.get(s.get("state"), s.get("state") or "")
            text = s.get("detail") if s.get("state") in ("done", "approval", "input") and s.get("detail") else s.get("task", "")
            where = f"{s['project']} · " if many and len(projects) > 1 and s.get("project") else ""
            line = label(f"{where}{state.capitalize()}" + (f" · {text}" if text else ""), "row-text", lines=2)
            if getattr(self, "_tight", False):
                line.set_lines(1)                         # (still wraps at the column's width: just one line)
            line.set_tooltip_text(f"{state.capitalize()}" + (f" · {text}" if text else ""))
            self._status_lines = getattr(self, "_status_lines", []) + [line]
            ev = Gtk.EventBox()
            ev.set_tooltip_text("Bring its terminal forward")
            ev.connect("button-press-event", lambda *a, s=s: (self.raise_agent(s), self.set_open(False), True)[2])
            if many:                                     # a small dot per session, in its own state colour
                row = Gtk.Box(spacing=7)
                d = self._dot(STATE_C.get(s.get("state"), GREY), 6)
                d.set_valign(Gtk.Align.START)
                d.set_margin_top(6)
                row.pack_start(d, False, False, 0)
                line.set_hexpand(True)
                row.pack_start(line, True, True, 0)
                ev.add(row)
            else:
                ev.add(line)
            card.pack_start(ev, False, False, 0)
        return card

    @staticmethod
    def _dot(col, size):
        d = Gtk.DrawingArea()
        d.set_size_request(size, size)
        d.set_valign(Gtk.Align.CENTER)
        r = size / 2
        d.connect("draw", lambda w, cr: (cr.set_source_rgb(*rgb(col)), cr.arc(r, r, r, 0, 2 * math.pi), cr.fill(), False)[3])
        return d

    def _usage_block(self, u, now):
        """Per window: '5h  85%   1:20 PM' (when it refreshes) and a thin bar."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        box.set_size_request(128, -1)
        box.set_valign(Gtk.Align.CENTER)
        tips = []
        for w in u["windows"]:
            short = "5h" if w["name"] == "5 hours" else ("wk" if w["name"] == "week" else w["name"])
            when = U.short_when(w["resets"], now) if w["resets"] else ""
            tips.append(f"{w['name']}: {w['left']:.0f}% left" + (f", refreshes {U.when(w['resets'], now)}" if w["resets"] else ""))
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            line = Gtk.Box(spacing=0)
            k = label(short, "use-key")
            k.set_size_request(22, -1)
            line.pack_start(k, False, False, 0)
            line.pack_start(label(f"{w['left']:.0f}%", "use-val"), False, False, 0)
            line.pack_end(label(when, "use-key", 1.0), False, False, 0)
            cell.pack_start(line, False, False, 0)
            bar = Gtk.DrawingArea()
            bar.set_size_request(-1, 3)
            colr = GREEN if w["left"] > 40 else (AMBER if w["left"] > 15 else "#ff5a5a")

            def draw(wd, cr, left=w["left"], colr=colr):
                W = wd.get_allocated_width()
                cr.set_line_cap(1)
                cr.set_line_width(3)
                cr.set_source_rgba(*FG, 0.12)
                cr.move_to(1.5, 1.5); cr.line_to(W - 1.5, 1.5); cr.stroke()
                if left > 0.5:
                    cr.set_source_rgb(*rgb(colr))
                    cr.move_to(1.5, 1.5); cr.line_to(1.5 + (W - 3) * left / 100, 1.5); cr.stroke()
                return False
            bar.connect("draw", draw)
            cell.pack_start(bar, False, False, 0)
            box.pack_start(cell, False, False, 0)
        box.set_tooltip_text(f"{u['agent']} plan · " + " · ".join(tips))
        return box

    def _note_row(self, it):
        r = Gtk.Box(spacing=8)
        dot = Gtk.DrawingArea()
        dot.set_size_request(8, 8)
        dot.set_valign(Gtk.Align.START)
        dot.set_margin_top(6)
        col = {"agent": BLUE, "alert": AMBER}.get(it.get("kind"), ACCENT) if not it.get("seen") else GREY
        dot.connect("draw", lambda w, cr, col=col: (cr.set_source_rgb(*rgb(col)), cr.arc(4, 4, 3.5, 0, 2 * math.pi), cr.fill(), False)[3])
        r.pack_start(dot, False, False, 0)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        top = Gtk.Box(spacing=6)
        a = label(it.get("app", ""), "row-name", ellipsize=True)
        a.set_hexpand(True)
        top.pack_start(a, True, True, 0)
        top.pack_end(label(ago(it["time"]), "row-dim", 1.0), False, False, 0)
        v.pack_start(top, False, False, 0)
        v.pack_start(label(it.get("summary", ""), "row-text", ellipsize=True), False, False, 0)
        if it.get("body"):
            v.pack_start(label(it["body"], "row-dim", ellipsize=True), False, False, 0)
        link = self._link_for(it)
        acts = it.get("actions") if self.server.serving else None
        if acts and it.get("sender") and not self.server.alive(it["sender"]):
            acts = [a for a in acts if self._ourselves(it, a[0])]   # the app has quit: only what Orb-it can do
        if acts or link:                                  # the app's own buttons, as on a popup, and where it goes
            ab = Gtk.Box(spacing=6)
            ab.set_margin_top(3)
            for key, lbl in acts or []:
                b = Gtk.Button(label=lbl)
                b.set_name("act")
                b.connect("clicked", lambda *x, key=key: self.act(it, key))
                ab.pack_start(b, False, False, 0)
            if link:
                b = Gtk.Button(label=link[0])
                b.set_name("act")
                b.connect("clicked", lambda *x, target=link[1]: self.follow(target))
                ab.pack_start(b, False, False, 0)
            v.pack_start(ab, False, False, 0)
        r.pack_start(v, True, True, 0)
        x = Gtk.Button()
        x.set_name("x")
        x.add(icon("x", 14, "#9aa4ae"))
        x.set_valign(Gtk.Align.START)
        x.set_tooltip_text("Dismiss")
        x.connect("clicked", lambda *a, i=it["id"]: self.dismiss(i))
        r.pack_end(x, False, False, 0)
        return self._hover_focus(r)

    # ---------------- leaving
    def _quit(self):
        if self._dnd_cookie is not None and self._dnd_cookie != -1:
            self.toggle_dnd()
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
    _orb = Inbox()
    GLib.idle_add(_orb.start_copies)
    orb_watchdog.start("inbox-orb")
    try:                                  # windows kept clear of the orbs (Universe-all)
        import orb_keep_clear  # noqa: E402
        orb_keep_clear.start()
    except ImportError:
        pass
    Gtk.main()
