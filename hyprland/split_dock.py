#!/usr/bin/env python3
"""Launchpad's dock: Orb-it's own split dock. At rest it is just Launchpad's orb (the rocket); rest the pointer on
it and it opens out into the pill, your apps either side of the rocket (as Mission Control's orb grows into its
bar). When the pointer has been away a moment it folds back into the orb; when the dock hides, the orb then sinks
into the screen's edge, and rises from it (and opens) when the pointer comes to that edge.

  [ pinned and open apps ]  ( 🚀 )  [ pinned and open apps ]

Which side an app goes on follows Launchpad's dock rules (Orb-it → Launchpad → Dock layout, kept in
~/.config/orbs/dock-rules.json): an app's own side if you gave it one, else by its kind, else the left,
the right, or whichever side is shorter. The apps you pin are in ~/.config/orbs/dock-pinned.json.

  click          an app that's open: its window (again: the next of its windows); one that isn't: start it
  middle-click   a new window of it
  right-click    its windows, New window, Pin / Unpin, Move to the other side, Close
  the rocket     the app grid (nwg-drawer if it's installed, else Mission Control)
  drag an icon    moves it, past the rocket too; its place is kept (Shift+arrows with the keyboard)
  Super+Space     the dock opens with the keyboard (hyprland/focus-dock.sh): arrows, Enter, Esc

Where it sits is where the Trajectory map puts the dock (bottom centre unless you moved it); its size and
hiding come from ~/.config/orbs/dock.json (Orb-it → Launchpad). Windows come from Hyprland's own sockets
(orbs/common/orb_desktop.py), so it updates as windows open, close and move.

  split_dock.py [--spot b3] [--size 44] [--autohide 0|1]   (dock.py starts it with the settings filled in)
"""
import json
import math
import os
import signal
import subprocess
import sys
import time

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell  # noqa: E402

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import orb_desktop as DT  # noqa: E402
from app_icons import Apps, key_of  # noqa: E402,F401
import placement as PL  # noqa: E402
import theme as TH  # noqa: E402

HOME = os.path.expanduser("~")
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "orbs")
PINNED = os.path.join(CONF, "dock-pinned.json")
RULES = os.path.join(CONF, "dock-rules.json")
SETTINGS = os.path.join(CONF, "dock.json")
DEFAULT_RULES = {"sides": {}, "place": "shorter", "kind_sides": {}, "balance": True, "order": "edge",
                 "arranged": {}}              # arranged: {"L": [apps], "R": [apps]}, from the rocket outwards, as you dragged them
GAP = 6                     # between the icons
PAD = 8                     # inside a half's pill
MARGIN = TH.MARGIN          # from the screen's edge (as the orbs)
OPEN_MS = 260               # the orb opening out into the pill (and folding back)
ORB_GROW_S = 0.14           # the orb growing from an orb's size to the pill's height first (and back after)
RISE_S = 0.18               # the orb rising from the edge (and sinking back)
HOVER_OPEN_MS = 150         # the pointer resting on the orb this long opens it
DRAG_PX = 7                 # the pointer this far with the button down: the icon is being moved
AWAY_MS = 600               # the pointer away this long folds it back
# Launchpad's own icon (Orb-it → Launchpad): a rocket (Lucide), in its blue ring
ROCKET = ('<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/>'
          '<path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/>'
          '<path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>')


def rocket_pixbuf(px, colour):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.5 -1.5 27 27" width="{px}" height="{px}" fill="none" '
           f'stroke="{colour}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ROCKET}</svg>')
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()


def read_json(path, default):
    try:
        with open(path) as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(value, f, indent=1)
    os.replace(path + ".tmp", path)


# ------------------------------------------------------------------ the apps (app_icons.py finds them)
def side_for(key, app, rules, counts):
    """"L" or "R": the side Launchpad's rules give this app."""
    if rules["sides"].get(key) in ("L", "R"):
        return rules["sides"][key]
    place = rules.get("place", "shorter")
    if place == "kind" and app is not None and rules.get("kind_sides", {}).get(app["kind"]) in ("L", "R"):
        return rules["kind_sides"][app["kind"]]
    if place == "left":
        return "L"
    if place == "right":
        return "R"
    return "L" if counts["L"] <= counts["R"] else "R"


# ------------------------------------------------------------------ one app in the dock
class Item(Gtk.EventBox):
    def __init__(self, dock, key, app, size):
        super().__init__()
        self.dock, self.key, self.app, self.size = dock, key, app, size
        self.wins = []                  # its windows, most recently used first
        self.active = False
        self.set_visible_window(False)
        self.set_above_child(True)              # (over its picture: else the picture's own window takes the
        self.set_can_focus(True)                #  pointer and the click never reaches the app)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.BUTTON1_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.da = Gtk.DrawingArea()
        self.da.set_size_request(size + 8, size + 12)
        self.da.connect("draw", self.draw)
        self.add(self.da)
        self.hover = False
        self.connect("enter-notify-event", lambda *a: self.set_hover(True))
        self.connect("leave-notify-event", lambda *a: self.set_hover(False))
        self.press = None                      # where the button went down: a click when it's let go, or a drag
        self.connect("button-press-event", self.pressed)
        self.connect("motion-notify-event", self.moved)
        self.connect("button-release-event", self.released)
        self.connect("key-press-event", self.key_pressed)
        self.connect("focus-in-event", lambda *a: self.da.queue_draw())
        self.connect("focus-out-event", lambda *a: self.da.queue_draw())
        self.pix = self.load_icon()
        self.set_tooltip_text(app["name"] if app else key)

    def set_hover(self, on):
        self.hover = on
        self.da.queue_draw()
        self.dock.pointer(on)

    def load_icon(self):
        theme = Gtk.IconTheme.get_default()
        scale = self.get_scale_factor() or 1
        names = []
        if self.app and self.app["icon"] is not None:
            gi_ = self.app["icon"]
            if isinstance(gi_, Gio.ThemedIcon):
                names += list(gi_.get_names())
            elif isinstance(gi_, Gio.FileIcon):
                try:
                    from gi.repository import GdkPixbuf
                    return GdkPixbuf.Pixbuf.new_from_file_at_size(gi_.get_file().get_path(), self.size * scale,
                                                                  self.size * scale)
                except GLib.Error:
                    pass
        names += [self.key, self.key.split(".")[-1], "application-x-executable"]
        for n in names:
            try:
                info = theme.lookup_icon_for_scale(n, self.size, scale, Gtk.IconLookupFlags.FORCE_SIZE)
                if info is not None:
                    return info.load_icon()
            except GLib.Error:
                continue
        return None

    def draw(self, w, cr):
        a = w.get_allocation()
        cx = a.width / 2
        if self.hover or self.has_focus():
            r, g, b = TH.rgb("card_hover")
            cr.set_source_rgba(r, g, b, 0.95)
            _round(cr, 1, 1, a.width - 2, self.size + 6, 12)
            cr.fill()
        if self.has_focus():                                    # the keyboard's ring
            r, g, b = TH.rgb("blue")
            cr.set_source_rgb(r, g, b)
            cr.set_line_width(2)
            _round(cr, 2, 2, a.width - 4, self.size + 4, 11)
            cr.stroke()
        if self.pix is not None:
            scale = self.get_scale_factor() or 1
            cr.save()
            cr.translate(cx - self.size / 2, 4)
            cr.scale(1 / scale, 1 / scale)
            Gdk.cairo_set_source_pixbuf(cr, self.pix, 0, 0)
            cr.paint_with_alpha(0.25 if self.dock.drag and self.dock.drag["it"] is self else   # (it's being moved)
                                1.0 if (self.wins or self.hover) else 0.85)
            cr.restore()
        n = min(len(self.wins), 3)                               # a dot for each window (up to three)
        if n:
            r, g, b = TH.rgb("blue" if self.active else "text")
            cr.set_source_rgba(r, g, b, 1.0 if self.active else 0.7)
            y = self.size + 9
            for i in range(n):
                x = cx + (i - (n - 1) / 2) * 7
                if self.active and n == 1:
                    _round(cr, cx - 7, y - 1.5, 14, 3, 1.5)
                else:
                    cr.arc(x, y, 1.8, 0, 2 * math.pi)
                cr.fill()
        return False

    # ---------------- doing
    def activate(self, new=False):
        h = DT.hypr()
        if self.wins and not new and h is not None:
            if self.active and len(self.wins) > 1:
                target = self.wins[-1]                          # already in front: the next of its windows
            else:
                target = self.wins[0]
            h.focus_window(target["address"])
            return
        self.dock.launch(self.app)

    def pressed(self, w, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if ev.button == 1:
            self.press = (ev.x, ev.y)
        elif ev.button == 2:
            self.activate(new=True)
        elif ev.button == 3 and not self.dock.drag:
            self.menu(ev)
        return True

    def moved(self, w, ev):
        """With the button down: a few px on, it's a drag."""
        if self.press is None:
            return False
        if not self.dock.drag and math.hypot(ev.x - self.press[0], ev.y - self.press[1]) >= DRAG_PX:
            self.dock.drag_start(self)
        if self.dock.drag:
            at = self.translate_coordinates(self.dock.outer, int(ev.x), int(ev.y))
            if at:
                self.dock.drag_to(*at)
        return True

    def released(self, w, ev):
        if ev.button != 1 or self.press is None:
            return True
        self.press = None
        if self.dock.drag:
            self.dock.drag_end()
        else:
            self.activate()
        return True

    def key_pressed(self, w, ev):
        k = ev.keyval
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.dock.give_keys()                               # (the app you opened gets the keyboard)
            self.activate()
            return True
        if k == Gdk.KEY_Menu or (k == Gdk.KEY_F10 and ev.state & Gdk.ModifierType.SHIFT_MASK):
            self.menu(None)
            return True
        return False

    def menu(self, ev):
        m = Gtk.Menu()
        m.get_style_context().add_class("orbit-dock-menu")

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(sensitive)
            if cb:
                mi.connect("activate", lambda *_: cb())
            m.append(mi)
        head = Gtk.MenuItem(label=self.app["name"] if self.app else self.key)
        head.set_sensitive(False)
        m.append(head)
        h = DT.hypr()
        for wdw in self.wins[:12]:
            title = (wdw.get("title") or "").strip() or "Window"
            item("   " + (title[:48] + "…" if len(title) > 48 else title),
                 lambda a=wdw["address"]: h and h.focus_window(a))
        m.append(Gtk.SeparatorMenuItem())
        if self.app:
            item("New window", lambda: self.dock.launch(self.app))
        pinned = self.key in self.dock.pinned
        item("Unpin" if pinned else "Pin to the dock", lambda: self.dock.pin(self.key, not pinned))
        item("Move to the other side", lambda: self.dock.move_side(self.key))
        if self.dock.rules()["arranged"]:
            item("Arrange the dock automatically", self.dock.arrange_auto)
        if self.wins:
            m.append(Gtk.SeparatorMenuItem())
            item("Close" if len(self.wins) == 1 else f"Close all {len(self.wins)}",
                 lambda: [self.dock.close_window(x["address"]) for x in list(self.wins)])
        m.show_all()
        m.connect("deactivate", lambda *_: self.dock.menu_closed())
        self.dock.menu_open = True
        if ev is not None:
            m.popup_at_pointer(ev)
        else:
            m.popup_at_widget(self, Gdk.Gravity.NORTH, Gdk.Gravity.SOUTH, None)


def _round(cr, x, y, w, h, r):
    r = min(r, h / 2, w / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# ------------------------------------------------------------------ the dock
class Dock(Gtk.Window):
    def __init__(self, spot, size, autohide):
        super().__init__()
        self.spot, self.size, self.autohide = spot, size, autohide
        self.loc, self.align = PL.DOCK_PLACES.get(spot, ("bottom", "center"))
        self.vertical = self.loc in ("left", "right")
        self.apps = Apps()
        self.pinned = self.load_pinned()
        self.items = {}
        self.menu_open = False
        self.drag = None                # an icon being moved: {"it", "x", "y", "to": (side, place) or None}
        self.shown = True
        self.hide_id = 0
        self.refresh_id = 0
        self.keys_on = False            # the dock has the keyboard (Super+Space)
        self.keys_idle = 0
        self.expanded = False           # the pill (else just the orb)
        self.open_id = 0                # the pointer resting on the orb: opens it
        self.anim_id = 0                # (the window following the pill as it opens or folds)
        self.anim_end = 0
        self.rise = 1.0                 # the orb risen from the edge (1) or sunk into it (0)
        self.rise_id = 0
        self.orb_full = size + 12 + PAD                 # as tall as the pill
        self.orb_small = min(TH.ORB, self.orb_full)     # at rest: the size of the other orbs
        self.orb_px = self.orb_small
        self.orb_id = 0
        self.fold_id = 0

        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "orbit-dock")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
        edge = {"top": GtkLayerShell.Edge.TOP, "bottom": GtkLayerShell.Edge.BOTTOM,
                "left": GtkLayerShell.Edge.LEFT, "right": GtkLayerShell.Edge.RIGHT}[self.loc]
        self.edge = edge
        GtkLayerShell.set_anchor(self, edge, True)
        if self.align in ("left", "right") and not self.vertical:  # (along the edge: towards that end)
            side = GtkLayerShell.Edge.LEFT if self.align == "left" else GtkLayerShell.Edge.RIGHT
            GtkLayerShell.set_anchor(self, side, True)
            GtkLayerShell.set_margin(self, side, int(TH.MARGIN + TH.ORB + 24))   # (clear of the corner orb)
        GtkLayerShell.set_margin(self, edge, 0)          # (the gap to the edge is inside: the orb rises from the edge)
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)                      # (drawn in do_draw: the pills, and the orb rising)
        prov = Gtk.CssProvider()
        prov.load_from_data(TH.css(b"""
            window { background: transparent; }
            menu.orbit-dock-menu { background-color: #11181c; color: #e6eef3; border-radius: 10px; padding: 6px; }
            menu.orbit-dock-menu menuitem { padding: 6px 12px; border-radius: 6px; }
            menu.orbit-dock-menu menuitem:hover { background-color: #1d2830; }
        """))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        orient = Gtk.Orientation.VERTICAL if self.vertical else Gtk.Orientation.HORIZONTAL
        self.outer = Gtk.EventBox()                       # (the pointer anywhere on it: it stays shown)
        self.outer.set_visible_window(False)
        self.outer.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.hovering = False
        self.outer.connect("enter-notify-event", lambda *a: (setattr(self, "hovering", True), self.pointer(True)))
        self.outer.connect("leave-notify-event", lambda w, e: (setattr(self, "hovering", False), self.pointer(False))
                           if e.detail != Gdk.NotifyType.INFERIOR else False)
        self.box = Gtk.Box(orientation=orient, spacing=0)
        self.left = Gtk.Box(orientation=orient, spacing=GAP)
        self.right = Gtk.Box(orientation=orient, spacing=GAP)
        # each half slides out of the orb (and back in); both as wide as the wider, so the rocket stays put
        self.hold_l, self.hold_r = Gtk.Box(orientation=orient), Gtk.Box(orientation=orient)
        self.hold_l.pack_end(self.left, False, False, 0)
        self.hold_r.pack_start(self.right, False, False, 0)
        if self.vertical:
            self.hold_l.set_margin_bottom(10); self.hold_r.set_margin_top(10)
        else:
            self.hold_l.set_margin_end(10); self.hold_r.set_margin_start(10)
        T = Gtk.RevealerTransitionType
        self.rev_l, self.rev_r = Gtk.Revealer(), Gtk.Revealer()
        self.rev_l.set_transition_type(T.SLIDE_UP if self.vertical else T.SLIDE_LEFT)
        self.rev_r.set_transition_type(T.SLIDE_DOWN if self.vertical else T.SLIDE_RIGHT)
        for rv, hold in ((self.rev_l, self.hold_l), (self.rev_r, self.hold_r)):
            rv.set_transition_duration(OPEN_MS)
            rv.set_reveal_child(False)
            rv.add(hold)
        pad = {"bottom": "bottom", "top": "top", "left": "left", "right": "right"}[self.loc]
        getattr(self.box, "set_margin_" + pad)(MARGIN)    # (the gap to the screen's edge)
        for b in (self.left, self.right):
            b.set_margin_start(PAD)
            b.set_margin_end(PAD)
            b.set_margin_top(PAD // 2)
            b.set_margin_bottom(PAD // 2)
        # the outer ends sit inside the pill's round ends
        (self.left.set_margin_top if self.vertical else self.left.set_margin_start)(2 * PAD)
        (self.right.set_margin_bottom if self.vertical else self.right.set_margin_end)(2 * PAD)
        self.grid = Gtk.EventBox()
        self.grid.set_visible_window(False)
        self.grid.set_above_child(True)                   # (over its picture, so clicks reach it)
        self.grid.set_can_focus(True)
        gd = Gtk.DrawingArea()
        gd.set_size_request(self.orb_px, self.orb_px)    # (an orb's size at rest; the pill's height as it opens)
        gd.connect("draw", self.draw_rocket)
        self.grid_da = gd
        self.grid.add(gd)
        self.grid.set_tooltip_text("Launchpad · apps")
        self.grid.set_valign(Gtk.Align.CENTER); self.grid.set_halign(Gtk.Align.CENTER)
        self.grid.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK |
                             Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.grid_hover = False
        self.grid.connect("enter-notify-event", lambda *a: self._grid_hover(True))
        self.grid.connect("leave-notify-event", lambda *a: self._grid_hover(False))
        self.grid.connect("button-press-event", lambda w, e: (self.open_grid(), True)[1] if e.button == 1 else False)
        self.grid.connect("key-press-event", lambda w, e: (self.give_keys(), self.open_grid(), True)[2]
                          if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) else False)
        self.grid.connect("focus-in-event", lambda *a: gd.queue_draw())
        self.grid.connect("focus-out-event", lambda *a: gd.queue_draw())
        self.box.pack_start(self.rev_l, False, False, 0)
        self.box.pack_start(self.grid, False, False, 0)
        self.box.pack_start(self.rev_r, False, False, 0)
        self.outer.add(self.box)
        self.outer.connect_after("draw", self.draw_drag)
        self.add(self.outer)
        self.connect("key-press-event", self.keys)

        self.build()
        self.show_all()
        self._sync_halves()
        self.set_zone()
        self.connect("size-allocate", lambda *a: self._input_later())
        h = DT.hypr()
        if h is not None:
            h.listen(self.event)
        self.refresh()
        for path in (PINNED, RULES):                       # Orb-it (or you) changed the pins or the rules
            mon = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", lambda *a: self.later_rebuild())
            setattr(self, "_mon_" + os.path.basename(path), mon)
        self._mon_style = Gio.File.new_for_path(TH.CONFIG).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self._mon_style.connect("changed", self.style_changed)
        self.style_was, self.style_id = self.style_now(), 0
        theme = Gtk.IconTheme.get_default()               # Lines turned on (or off): the icons again
        theme.connect("changed", lambda *a: self.later_rebuild())
        self.away = 0
        if autohide:                                        # (shown for a moment at the start, then it sinks)
            GLib.timeout_add(1500, lambda: (self.pointer(False), False)[1])

    # ---------------- the look
    @staticmethod
    def style_now():
        try:
            with open(TH.CONFIG, "rb") as f:
                return f.read()
        except OSError:
            return b""

    def style_changed(self, *_):
        """Another style chosen in Orb-it: the dock starts afresh in it (the same process, so nothing else notices)."""
        def now():
            self.style_id = 0
            if self.style_now() != self.style_was and not (self.drag or self.menu_open):
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + sys.argv[1:])
            return False
        if self.style_id:
            GLib.source_remove(self.style_id)
        self.style_id = GLib.timeout_add(900, now)

    def halves(self):
        return [b for b in (self.left, self.right) if b.get_children()]

    def sink_offset(self):
        """How far the content is pushed into the screen's edge (0 when risen): (dx, dy)."""
        d = (1.0 - self.rise) * (self.thickness() + MARGIN)
        return {"bottom": (0, d), "top": (0, -d), "left": (-d, 0), "right": (d, 0)}[self.loc]

    def do_draw(self, cr):
        cr.set_operator(0)                                  # clear
        cr.paint()
        cr.set_operator(2)                                  # over
        if not self.shown:
            return False
        cr.save()
        cr.translate(*self.sink_offset())                   # (the orb rising from the edge, or sinking into it)
        self.draw_bg(cr)
        Gtk.Window.do_draw(self, cr)
        cr.restore()
        return False

    def pill_span(self):
        """Where the pill reaches along the dock, in the window: (start, end). Closed: just the orb. Opening: as far
        as the halves have slid out, never past the last app of a half."""
        horiz = not self.vertical
        oxy = self.grid.translate_coordinates(self, 0, 0)
        if not oxy:
            return None
        oa = self.grid.get_allocation()
        lo = oxy[0] if horiz else oxy[1]
        hi = lo + (oa.width if horiz else oa.height)
        for half, rev, first in ((self.left, self.rev_l, True), (self.right, self.rev_r, False)):
            if not half.get_children() or not (rev.get_reveal_child() or rev.get_child_revealed()):
                continue
            rxy, hxy = rev.translate_coordinates(self, 0, 0), half.translate_coordinates(self, 0, 0)
            if not rxy or not hxy:
                continue
            ra, ha = rev.get_allocation(), half.get_allocation()
            if (ra.width if horiz else ra.height) <= 1:
                continue
            r0 = rxy[0] if horiz else rxy[1]
            r1 = r0 + (ra.width if horiz else ra.height)
            h0 = (hxy[0] - half.get_margin_start()) if horiz else (hxy[1] - half.get_margin_top())
            h1 = (hxy[0] + ha.width + half.get_margin_end()) if horiz else (hxy[1] + ha.height + half.get_margin_bottom())
            if first:
                lo = min(lo, max(r0, h0))
            else:
                hi = max(hi, min(r1, h1))
        return lo, hi

    def draw_bg(self, cr):
        """One pill, round at both ends (as Mission Control's bar), from the first app to the last with the rocket in
        it; while it opens, as far as the apps have slid out of the orb."""
        span = self.pill_span()
        if span is None or not self.expanded and not (self.rev_l.get_child_revealed() or self.rev_r.get_child_revealed()):
            return False
        lo, hi = span
        oxy = self.grid.translate_coordinates(self, 0, 0)
        oa = self.grid.get_allocation()
        if self.vertical:
            x, y, w, h = oxy[0], lo, oa.width, hi - lo
        else:
            x, y, w, h = lo, oxy[1], hi - lo, oa.height
        r, g, b = TH.rgb("background")
        cr.set_source_rgba(r, g, b, 0.94)
        _round(cr, x + 0.5, y + 0.5, w - 1, h - 1, min(w, h) / 2 - 0.5)
        cr.fill_preserve()
        tr, tg, tb = TH.rgb("text")
        cr.set_source_rgba(tr, tg, tb, 0.10)
        cr.set_line_width(1)
        cr.stroke()
        return False

    def draw_rocket(self, w, cr):
        """Launchpad's orb: the rocket in a dark disc with a blue rim (as Orb-it draws it), brighter when pointed at."""
        a = w.get_allocation()
        cx, cy, rad = a.width / 2, a.height / 2, min(a.width, a.height) / 2 - 1
        r, g, b = TH.rgb("background")
        cr.set_source_rgba(r, g, b, 0.96)
        cr.arc(cx, cy, rad, 0, 2 * math.pi)
        cr.fill_preserve()
        hr, hg, hb = TH.rgb("blue")
        lit = self.grid_hover or self.grid.has_focus() or self.expanded
        cr.set_source_rgba(hr, hg, hb, 1.0 if self.grid.has_focus() else 0.75 if lit else 0.4)
        cr.set_line_width(2)
        cr.stroke()
        sf = max(1, w.get_scale_factor())
        px = int(round(rad * 2 * 0.52))
        key = (px * sf, TH.color("blue"))
        if getattr(self, "_rocket_key", None) != key:       # (drawn once per size and colour)
            try:
                self._rocket = rocket_pixbuf(px * sf, TH.color("blue"))
            except GLib.Error:
                self._rocket = None
            self._rocket_key = key
        if self._rocket is not None:
            cr.save()
            cr.translate(cx - px / 2, cy - px / 2)
            cr.scale(1 / sf, 1 / sf)
            Gdk.cairo_set_source_pixbuf(cr, self._rocket, 0, 0)
            cr.paint()
            cr.restore()
        return False

    def _grid_hover(self, on):
        self.grid_hover = on
        self.grid_da.queue_draw()
        self.pointer(on)

    # ---------------- what's in it
    def load_pinned(self):
        v = read_json(PINNED, []) if os.path.exists(PINNED) else None
        if isinstance(v, list):
            return [str(k).lower() for k in v if isinstance(k, str)]
        seed = []                                           # the first time: nwg-dock's pins, else a few you'd want
        nwg = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "nwg-dock-pinned")
        try:
            seed = [l.strip().lower() for l in open(nwg) if l.strip()]
        except OSError:
            pass
        if not seed:
            want = [("TerminalEmulator",), ("WebBrowser",), ("FileManager",)]
            for (cat,) in want:
                for a in self.apps.by_key.values():
                    if cat in (a["info"].get_categories() or "").split(";"):
                        seed.append(a["key"])
                        break
        write_json(PINNED, seed)
        return seed

    def rules(self):
        r = dict(DEFAULT_RULES)
        d = read_json(RULES, {})
        r.update({k: v for k, v in d.items() if k in DEFAULT_RULES})
        r["sides"] = {key_of(str(k)): v for k, v in (r.get("sides") or {}).items() if v in ("L", "R")}
        a = r.get("arranged") if isinstance(r.get("arranged"), dict) else {}
        r["arranged"] = {s: [str(k).lower() for k in a[s]] for s in ("L", "R") if isinstance(a.get(s), list) and a[s]}
        return r

    def wanted(self):
        """[(key, side)] in order: pinned apps, then open ones that aren't pinned."""
        h = DT.hypr()
        clients = h.clients() if h is not None else []
        self.windows = {}
        away = lambda c: (c.get("workspace") or {}).get("name") == DT.MINIMIZED      # (a click brings it back)
        for c in sorted(clients, key=lambda c: (away(c), c.get("focusHistoryID", 99))):
            ws = (c.get("workspace") or {}).get("id")
            if not c.get("mapped", True) or (isinstance(ws, int) and ws < 0 and not away(c)):
                continue                                    # (hidden on a special workspace: not in the dock)
            app = self.apps.for_window(c.get("class") or c.get("initialClass"))
            k = app["key"] if app else (c.get("class") or "").lower()
            if not k:
                continue
            self.windows.setdefault(k, []).append(c)
        aw = h.active_window().get("address") if h is not None else None
        self.active_key = next((k for k, ws in self.windows.items() for c in ws if c.get("address") == aw), None)
        rules = self.rules()
        pinned = list(dict.fromkeys(self.pinned))
        # open apps oldest first (Hyprland lists the most recently used first): the order new ones get placed in
        opened = [k for k in reversed(list(self.windows)) if k not in pinned]
        present = pinned + opened
        side = {k: v for k, v in getattr(self, "given", {}).items() if k in present}   # (an app keeps its side)
        order = [k for k in getattr(self, "placed", []) if k in side and k not in pinned]   # open apps, as placed
        order += [k for k in opened if k in side and k not in order]     # (just unpinned, and still open)

        def put(k, v):
            side[k] = v
            if k not in pinned:
                if k in order:
                    order.remove(k)
                order.append(k)

        def fixed(k):                                   # an app given a side of its own: always there
            return rules["sides"].get(k)
        for k in present:                               # given a side (in Orb-it) while it was already there
            if fixed(k) and side.get(k) != fixed(k):
                put(k, fixed(k))
        for k in present:                               # new: its own side, else where the rules say
            if k in side:
                continue
            counts = {"L": sum(1 for v in side.values() if v == "L"), "R": sum(1 for v in side.values() if v == "R")}
            put(k, side_for(k, self.apps.by_key.get(k), rules, counts))
        # evened out when an app comes or goes (or the rules change), not after you've moved one yourself
        now = set(present), rules.get("balance", True), rules.get("place"), json.dumps(rules.get("kind_sides"))
        news, self._evened = now != getattr(self, "_evened", None), now
        if rules.get("balance", True) and news:         # the halves within one icon of each other: the newest open
            def across(frm, to):                        # app that may move goes across (pinned ones stay put)
                for k in reversed(order):
                    if side[k] == frm and not fixed(k):
                        put(k, to)
                        return True
                return False
            for _ in range(len(present)):
                nl = sum(1 for v in side.values() if v == "L")
                nr = len(side) - nl
                if not ((nl - nr >= 2 and across("L", "R")) or (nr - nl >= 2 and across("R", "L"))):
                    break
        self.given, self.placed = dict(side), list(order)
        # pinned apps first (as pinned), then the open ones in the order they were placed: switching windows
        # never reshuffles the dock
        return [(k, side[k]) for k in pinned + order], rules

    @staticmethod
    def in_order(side, keys, rules):
        """A half's apps from the rocket outwards: as you arranged them, and the others as they came: the newest at the
        outer end ("edge") or next to the rocket ("centre")."""
        edge = rules.get("order", "edge") == "edge"
        keys = keys if edge else keys[::-1]
        yours = rules["arranged"].get(side, [])
        placed = sorted((k for k in keys if k in yours), key=yours.index)
        others = [k for k in keys if k not in yours]
        return placed + others if edge else others + placed

    def build(self):
        want, rules = self.wanted()
        halves = {x: self.in_order(x, [k for k, y in want if y == x], rules) for x in ("L", "R")}
        sig = [(k, x) for x in ("L", "R") for k in halves[x]]
        if getattr(self, "_sig", None) == sig:
            self.update_state()
            return
        self._sig = sig
        focus = next((k for k, it in self.items.items() if it is self.get_focus()), None)
        for b in (self.left, self.right):
            for ch in b.get_children():
                b.remove(ch)
        keep = {}
        for side, box in (("L", self.left), ("R", self.right)):
            for k in (reversed(halves[side]) if side == "L" else halves[side]):
                keep[k] = self.items.get(k) or Item(self, k, self.apps.by_key.get(k) or
                                                    {"key": k, "name": k, "icon": None, "info": None, "kind": "other"},
                                                    self.size)
                box.pack_start(keep[k], False, False, 0)
        self.items = keep
        if focus in keep:                                   # (the keyboard stays on the same app)
            keep[focus].grab_focus()
        self.update_state()
        self.box.show_all()
        self._sync_halves()
        self.even_halves()
        if not self.shown:                                  # (hiding: it stays a strip until the pointer comes)
            self.box.hide()
        self.resize(1, 1)
        self.queue_draw()

    def even_halves(self):
        """Both halves as long as the longer (the shorter one's apps next to the rocket), so the rocket stays put
        as the pill opens."""
        for h in (self.hold_l, self.hold_r):
            h.set_size_request(-1, -1)
        if self.vertical:
            n = max(self.hold_l.get_preferred_height()[1], self.hold_r.get_preferred_height()[1])
            for h in (self.hold_l, self.hold_r):
                h.set_size_request(-1, n)
        else:
            n = max(self.hold_l.get_preferred_width()[1], self.hold_r.get_preferred_width()[1])
            for h in (self.hold_l, self.hold_r):
                h.set_size_request(n, -1)

    def update_state(self):
        for k, it in self.items.items():
            it.wins = self.windows.get(k, [])
            it.active = k == self.active_key
            it.da.queue_draw()

    def refresh(self):
        self.refresh_id = 0
        if self.drag:                                       # (not under an icon you're holding: drag_end does it)
            return False
        try:
            self.build()
        except Exception as e:                              # (never a reason for the dock to go away)
            print("split dock:", e, file=sys.stderr)
        return False

    def later_rebuild(self):
        self._sig = None
        for it in self.items.values():
            it.pix = it.load_icon()
        if not self.refresh_id:
            self.refresh_id = GLib.timeout_add(150, self.refresh)

    def event(self, ev, data):
        if ev in ("openwindow", "closewindow", "movewindow", "movewindowv2", "activewindow", "activewindowv2",
                  "windowtitle", "windowtitlev2", "workspace", "workspacev2", "changefloatingmode",
                  "configreloaded"):
            if not self.refresh_id:
                self.refresh_id = GLib.timeout_add(120, self.refresh)

    # ---------------- doing
    def launch(self, app):
        if not app or not app.get("info"):
            return
        try:
            ctx = Gdk.Display.get_default().get_app_launch_context()
            app["info"].launch([], ctx)
        except GLib.Error as e:
            print("split dock: couldn't start", app["name"], e, file=sys.stderr)

    def pin(self, key, on):
        lst = [k for k in self.pinned if k != key] + ([key] if on else [])
        self.pinned = lst
        write_json(PINNED, lst)
        self._sig = None
        self.refresh()

    def move_side(self, key):
        d = read_json(RULES, {})
        sides = {key_of(str(k)): v for k, v in (d.get("sides") or {}).items()}
        now = next((s for k, s in (self._sig or []) if k == key), "L")
        sides[key] = "R" if now == "L" else "L"
        d["sides"] = sides
        write_json(RULES, d)                                # (the same rules Launchpad's page shows)
        self._sig = None
        self.refresh()

    # ---------------- your own order: drag an icon (or, with the keyboard here, Shift and an arrow)
    def half(self, side):
        """A half's icons from the rocket outwards."""
        kids = (self.left if side == "L" else self.right).get_children()
        return kids[::-1] if side == "L" else kids

    def along(self, w, x=0, y=0):
        """Where a point of a widget is along the dock."""
        at = w.translate_coordinates(self.outer, int(x), int(y)) or (0, 0)
        return at[1] if self.vertical else at[0]

    def middle(self, w):
        a = w.get_allocation()
        return self.along(w, a.width / 2, a.height / 2)

    def drag_start(self, it):
        if it.key not in self.items:
            return
        self.drag = {"it": it, "x": 0, "y": 0, "to": None}
        it.set_has_tooltip(False)
        it.da.queue_draw()

    def drag_to(self, x, y):
        d = self.drag
        d["x"], d["y"] = x, y
        room, across = self.outer.get_allocation(), (x if self.vertical else y)
        thick = room.width if self.vertical else room.height
        if -90 < across < thick + 90:
            p = y if self.vertical else x
            side = "L" if p < self.middle(self.grid) else "R"
            far = (lambda w: self.middle(w) > p) if side == "L" else (lambda w: self.middle(w) < p)
            d["to"] = side, sum(1 for w in self.half(side) if w is not d["it"] and far(w))
        else:
            d["to"] = None                                  # (well off the dock: let go there and it stays put)
        self.outer.queue_draw()

    def drag_end(self):
        d, self.drag = self.drag, None
        d["it"].set_has_tooltip(True)
        self.outer.queue_draw()
        if d["to"]:
            self.place(d["it"].key, *d["to"])
        self.later_rebuild() if not d["to"] else None
        self.pointer(False)                                 # (it folds back once the pointer's away)

    def draw_drag(self, w, cr):
        """The icon under the pointer, and a mark where it will go."""
        d = self.drag
        if not d:
            return False
        if d["to"]:
            side, n = d["to"]
            others = [x for x in self.half(side) if x is not d["it"]]
            out = -1 if side == "L" else 1
            step = (self.size + 8 + GAP) / 2
            if n < len(others):
                p = self.middle(others[n]) - out * step
            elif others:
                p = self.middle(others[-1]) + out * step
            else:
                p = self.middle(self.grid) + out * (self.orb_full / 2 + 10 + PAD + 2)
            mid = self.grid.translate_coordinates(self.outer, self.grid.get_allocated_width() // 2,
                                                  self.grid.get_allocated_height() // 2) or (0, 0)
            r, g, b = TH.rgb("blue")
            cr.set_source_rgb(r, g, b)
            h = self.size * 0.8
            if self.vertical:
                _round(cr, mid[0] - h / 2, p - 1.5, h, 3, 1.5)
            else:
                _round(cr, p - 1.5, mid[1] - h / 2, 3, h, 1.5)
            cr.fill()
        pix = d["it"].pix
        if pix is not None:
            k = self.get_scale_factor() or 1
            cr.save()
            cr.translate(d["x"] - self.size / 2, d["y"] - self.size / 2)
            cr.scale(1 / k, 1 / k)
            Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
            cr.paint_with_alpha(0.9 if d["to"] else 0.4)
            cr.restore()
        return False

    def place(self, key, side, n):
        """This app n-th from the rocket on this side, kept for the next time too. The pinned ones keep the sides they
        have now; apps that aren't open keep their places among the others."""
        now = {x: [w.key for w in self.half(x) if w.key != key] for x in ("L", "R")}
        now[side].insert(n, key)
        if [k for x in ("L", "R") for k in now[x]] == [w.key for x in ("L", "R") for w in self.half(x)] and \
                key in [w.key for w in self.half(side)]:
            return
        d = read_json(RULES, {})
        old = self.rules()["arranged"]
        here = set(now["L"] + now["R"])
        kept = {}
        for x in ("L", "R"):
            lst, last = list(now[x]), None
            for k in old.get(x, []):
                if k not in here:                           # (after the one it came after)
                    lst.insert(lst.index(last) + 1 if last in lst else 0, k)
                last = k
            kept[x] = lst[:80]
        d["arranged"] = kept
        sides = {key_of(str(k)): v for k, v in (d.get("sides") or {}).items()}
        for x in ("L", "R"):
            for k in now[x]:
                if k == key or k in self.pinned:
                    sides[k] = x
        d["sides"] = sides
        write_json(RULES, d)
        self.given[key] = side
        self._sig = None
        self.refresh()

    def step(self, it, by):
        """The icon one place along the dock (past the rocket too)."""
        row = self.left.get_children() + [self.grid] + self.right.get_children()
        i = row.index(it)
        j = i + by
        if not 0 <= j < len(row):
            return
        row.insert(j, row.pop(i))
        mid = row.index(self.grid)
        side = "L" if row.index(it) < mid else "R"
        self.place(it.key, side, (mid - row.index(it) if side == "L" else row.index(it) - mid) - 1)
        if it.key in self.items:
            self.items[it.key].grab_focus()

    def arrange_auto(self):
        """Your own order and sides forgotten: the dock arranges itself again."""
        d = read_json(RULES, {})
        d["arranged"], d["sides"] = {}, {}
        write_json(RULES, d)
        self.given, self.placed, self._evened, self._sig = {}, [], None, None
        self.refresh()

    def close_window(self, address):
        h = DT.hypr()
        if h is not None:
            h.dispatch(f'hl.dsp.window.close({{ window = "address:{address}" }})', f"closewindow address:{address}")

    def open_grid(self):
        import shutil
        if shutil.which("nwg-drawer"):
            subprocess.Popen(["nwg-drawer"], start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([os.path.join(C, "hyprland", "toggle-mission-control.sh")], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---------------- the keyboard: Super+Space (hyprland/focus-dock.sh sends SIGUSR1)
    KEYS_IDLE_MS = 10000

    def take_keys(self):
        """The dock takes the keyboard: shown (even when it hides), the rocket ready, arrows to move,
        Enter to open, Esc to leave. Super+Space again, opening an app, or 10 s without a key gives it back."""
        if self.keys_on:
            self.give_keys()
            return
        self.keys_on = True
        if not self.shown:
            self.rise_up(self.expand)
        else:
            self.expand()
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.present()
        self.grid.grab_focus()
        GLib.timeout_add(int((RISE_S + ORB_GROW_S) * 1000) + 120, self._focus_rocket)   # (still, once the apps are out)
        self._keys_later()

    def _focus_rocket(self):
        if self.keys_on and self.get_focus() not in self.left.get_children() + self.right.get_children():
            self.grid.grab_focus()                          # (unless an arrow already moved on)
        return False

    def give_keys(self):
        if not self.keys_on:
            return
        self.keys_on = False
        if self.keys_idle:
            GLib.source_remove(self.keys_idle)
            self.keys_idle = 0
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
        self._watch()                                       # (it folds back, and hides, once the pointer's away)

    def _keys_later(self):
        if self.keys_idle:
            GLib.source_remove(self.keys_idle)
        self.keys_idle = GLib.timeout_add(self.KEYS_IDLE_MS, lambda: (setattr(self, "keys_idle", 0),
                                                                      self.give_keys(), False)[2])

    def keys(self, w, ev):
        """Arrows move along the dock (Tab too); Esc gives the keyboard back."""
        if self.keys_on:
            self._keys_later()
        if ev.keyval == Gdk.KEY_Escape:
            if self.keys_on:
                self.give_keys()
            else:
                GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
                GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
            return True
        order = self.left.get_children() + [self.grid] + self.right.get_children()
        nxt = {Gdk.KEY_Right: 1, Gdk.KEY_Down: 1, Gdk.KEY_Left: -1, Gdk.KEY_Up: -1}.get(ev.keyval)
        if nxt is None:
            return False
        cur = next((i for i, x in enumerate(order) if x is self.get_focus()), None)
        if ev.state & Gdk.ModifierType.SHIFT_MASK and cur is not None and order[cur] is not self.grid:
            self.step(order[cur], nxt)                      # (Shift: the icon itself moves)
            return True
        i = 0 if cur is None else max(0, min(len(order) - 1, cur + nxt))
        order[i].grab_focus()
        return True

    # ---------------- room and hiding
    def thickness(self):
        return self.size + 12 + PAD

    def set_zone(self):
        """Windows keep clear of the dock while it's always shown; when it hides, they don't."""
        GtkLayerShell.set_exclusive_zone(self, 0 if self.autohide else self.thickness() + MARGIN)

    def pointer(self, inside):
        """The pointer came onto the dock or left it. On the orb: resting there a moment opens the pill (hidden:
        the orb rises from the edge first, then opens). Away a moment: the pill folds back into the orb (and, if
        the dock hides, the orb sinks into the edge). Hyprland's crossing events can't be trusted alone: the dock
        growing under the pointer, or a name popping up over an icon, makes GTK see the pointer leave while it's
        still on the dock. So where the pointer is comes from Hyprland itself (when it can say)."""
        if inside:
            self.away = 0
            if not self.shown:
                self.rise_up(self.expand)
            elif not self.expanded and not self.open_id:
                self.open_id = GLib.timeout_add(HOVER_OPEN_MS, self._open_now)
            self._watch()
        else:
            if self.open_id:
                GLib.source_remove(self.open_id)
                self.open_id = 0
            if not self.menu_open:
                self._watch()

    def _open_now(self):
        self.open_id = 0
        if self.hovering or self._here():
            self.expand()
        return False

    # ---------------- opening out and folding back
    def _follow(self, ms):
        """For ms: the window follows the pill's size each frame (a layer surface only shrinks when asked)."""
        self.anim_end = GLib.get_monotonic_time() + ms * 1000
        self.input_shape_combine_region(None)               # (all of it takes the pointer while it moves)
        if not self.anim_id:
            def tick(w, clock):
                self.resize(1, 1)
                self.queue_draw()
                if GLib.get_monotonic_time() >= self.anim_end:
                    self.anim_id = 0
                    self.resize(1, 1)
                    self._input_later()
                    return False
                return True
            self.anim_id = self.add_tick_callback(tick)

    def _sync_halves(self):
        """The halves take no room while the dock is just the orb (so the orb sits at an orb's distance from the
        edge, as the others do)."""
        for rv in (self.rev_l, self.rev_r):
            rv.set_visible(self.expanded or rv.get_child_revealed() or rv.get_reveal_child())

    def _orb_to(self, goal, then=None):
        """The orb grows or shrinks to goal px (an orb's size, or the pill's height), then then()."""
        if self.orb_id:
            self.remove_tick_callback(self.orb_id)
            self.orb_id = 0
        start, t0 = self.orb_px, GLib.get_monotonic_time() / 1e6
        if abs(goal - start) < 1:
            self.orb_px = goal
            self.grid_da.set_size_request(goal, goal)
            if then:
                then()
            return
        self._follow(int(ORB_GROW_S * 1000) + 40)

        def tick(w, clock):
            k = min(1.0, (GLib.get_monotonic_time() / 1e6 - t0) / ORB_GROW_S)
            e = k * k * (3 - 2 * k)
            self.orb_px = int(round(start + (goal - start) * e))
            self.grid_da.set_size_request(self.orb_px, self.orb_px)
            self.resize(1, 1)
            if k >= 1.0:
                self.orb_id = 0
                if then:
                    then()
                return False
            return True
        self.orb_id = self.add_tick_callback(tick)

    def expand(self):
        """The orb grows to the pill's height, then the apps slide out of it either side."""
        if self.expanded or not self.shown or not self.halves():   # (no apps at all: nothing to open out to)
            return
        self.expanded = True
        if self.fold_id:
            GLib.source_remove(self.fold_id)
            self.fold_id = 0
        self.even_halves()
        self.grid_da.queue_draw()

        def slide_out():
            if not self.expanded:
                return
            for rv in (self.rev_l, self.rev_r):
                rv.set_visible(True)
                rv.set_reveal_child(True)
            self._follow(OPEN_MS + 60)
        self._orb_to(self.orb_full, slide_out)

    def collapse(self, then=None):
        """The apps slide back into the orb, then it shrinks back to an orb's size."""
        if not self.expanded:
            if self.orb_px != self.orb_small and not self.orb_id:
                self._orb_to(self.orb_small, then)
            elif then:
                then()
            return
        self.expanded = False
        if self.orb_id:                                 # (still growing: shrink back from here)
            self.remove_tick_callback(self.orb_id)
            self.orb_id = 0
        for rv in (self.rev_l, self.rev_r):
            rv.set_reveal_child(False)
        self.grid_da.queue_draw()
        self._follow(OPEN_MS + 60)
        folded = any(rv.get_child_revealed() for rv in (self.rev_l, self.rev_r))

        def shrink():
            self.fold_id = 0
            if self.expanded:
                return False
            self._sync_halves()
            self._orb_to(self.orb_small, then)
            return False
        if folded:
            self.fold_id = GLib.timeout_add(OPEN_MS + 30, shrink)
        else:
            shrink()

    # ---------------- rising from the edge and sinking into it
    def _rise_to(self, goal, then=None):
        start, t0 = self.rise, GLib.get_monotonic_time() / 1e6
        if self.rise_id:
            self.remove_tick_callback(self.rise_id)
            self.rise_id = 0

        def tick(w, clock):
            k = min(1.0, (GLib.get_monotonic_time() / 1e6 - t0) / RISE_S)
            e = 1 - (1 - k) ** 3 if goal > start else k * k * k       # (out of the edge fast, back in slowly at first)
            self.rise = start + (goal - start) * e
            self.queue_draw()
            if k >= 1.0:
                self.rise_id = 0
                if then:
                    then()
                return False
            return True
        self.rise_id = self.add_tick_callback(tick)

    def rise_up(self, then=None):
        """Hidden: the orb comes up out of the screen's edge, then then() (the pill opening)."""
        if self.shown and self.rise >= 1.0:
            if then:
                then()
            return
        self.shown = True
        self.rise = 0.0
        self.outer.set_size_request(-1, -1)
        self.outer.get_child().show()
        self.resize(1, 1)
        self._rise_to(1.0, then)

    def _watch(self):
        if not self.hide_id:
            self.away = 0
            self.hide_id = GLib.timeout_add(200, self._check)

    def _here(self):
        """True: the pointer is on the dock (or near it); False: it's away; None: Hyprland can't say."""
        h = DT.hypr()
        if h is None:
            return None
        pos = h.json("cursorpos") or {}
        rect = None
        for mon in (h.json("layers") or {}).values():
            for level in (mon.get("levels") or {}).values():
                for lay in level:
                    if lay.get("pid") == os.getpid() and lay.get("namespace") == "orbit-dock":
                        rect = (lay.get("x", 0), lay.get("y", 0), lay.get("w", 0), lay.get("h", 0))
        if rect is None or "x" not in pos:
            return None
        x, y, w, hh = rect
        m = 6                                               # (a little room around it)
        return x - m <= pos["x"] <= x + w + m and y - m <= pos["y"] <= y + hh + m

    def _check(self):
        if self.menu_open or not self.shown:
            self.hide_id = 0
            return False
        if self.keys_on or self.drag:                       # (it has the keyboard, or an icon is held: it stays)
            self.away = 0
            return True
        here = self._here()
        if here is None:
            here = bool(getattr(self, "hovering", False))   # (no word from Hyprland: GTK's own idea)
        self.away = 0 if here else self.away + 200
        if self.away >= AWAY_MS:
            self.hide_id = 0
            self.collapse(self._sink if self.autohide else None)
            return False
        return True

    def menu_closed(self):
        self.menu_open = False
        self.pointer(False)

    def _sink(self):
        """Folded back, and the dock hides: the orb sinks into the edge (unless the pointer came back)."""
        if self.menu_open or self.keys_on or self.expanded or (self._here() or self.hovering):
            return
        self._rise_to(0.0, self._hide)

    def _hide(self):
        self.hide_id = 0
        if self.menu_open or self.keys_on or self.expanded:
            self.rise = 1.0
            self.queue_draw()
            return False
        self.shown = False
        self.outer.get_child().hide()                     # (a thin strip at the very edge stays, to bring it back)
        if self.vertical:
            self.outer.set_size_request(6, 200)
        else:
            self.outer.set_size_request(200, 6)
        self.resize(1, 1)
        self.input_shape_combine_region(None)
        self.queue_draw()
        return False

    # ---------------- where it takes the pointer: the orb and the pills (and the gap to the edge under them),
    # not the empty room beside a shorter half
    def _input_later(self):
        if not getattr(self, "_input_id", 0):
            self._input_id = GLib.idle_add(self._input_update)

    def _input_update(self):
        self._input_id = 0
        if self.anim_id or self.rise_id or self.orb_id or not self.shown:
            return False
        win = self.get_allocation()
        span = self.pill_span()
        if span is None:
            return False
        lo, hi = int(span[0]), int(math.ceil(span[1]))
        try:                                                # (the pill or orb, and the gap to the edge beside it)
            self.input_shape_combine_region(cairo.Region(
                cairo.RectangleInt(0, lo, win.width, hi - lo) if self.vertical
                else cairo.RectangleInt(lo, 0, hi - lo, win.height)))
        except Exception as e:
            print("split dock: input region:", e, file=sys.stderr)
        return False

def main(argv):
    spot, size, autohide = "b3", 44, False
    st = read_json(SETTINGS, {})
    size = int(st.get("size", size)) if str(st.get("size", "")).isdigit() else size
    autohide = bool(st.get("autohide", False))
    it = iter(argv)
    for a in it:
        if a == "--spot":
            spot = next(it, spot)
        elif a == "--size":
            size = int(next(it, size))
        elif a == "--autohide":
            autohide = next(it, "0") == "1"
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, s, lambda: (Gtk.main_quit(), False)[1])
    dock = Dock(spot, max(24, min(96, size)), autohide)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (dock.take_keys(), True)[1])   # Super+Space
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
