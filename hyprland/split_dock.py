#!/usr/bin/env python3
"""Launchpad's dock: Orb-it's own split dock. Your apps sit either side of a round app-grid button in the
middle:

  [ pinned and open apps ]  ( ⋮⋮⋮ )  [ pinned and open apps ]

Which side an app goes on follows Launchpad's dock rules (Orb-it → Launchpad → Dock layout, kept in
~/.config/orbs/dock-rules.json): an app's own side if you gave it one, else by its kind, else the left,
the right, or whichever side is shorter. The apps you pin are in ~/.config/orbs/dock-pinned.json.

  click          an app that's open: its window (again: the next of its windows); one that isn't: start it
  middle-click   a new window of it
  right-click    its windows, New window, Pin / Unpin, Move to the other side, Close
  the middle     the app grid (nwg-drawer if it's installed, else Mission Control)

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

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell  # noqa: E402

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import orb_desktop as DT  # noqa: E402
import placement as PL  # noqa: E402
import theme as TH  # noqa: E402

HOME = os.path.expanduser("~")
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "orbs")
PINNED = os.path.join(CONF, "dock-pinned.json")
RULES = os.path.join(CONF, "dock-rules.json")
SETTINGS = os.path.join(CONF, "dock.json")
DEFAULT_RULES = {"sides": {}, "place": "shorter", "kind_sides": {}, "balance": True, "order": "edge"}
KIND_CATS = [                                    # (as Launchpad sorts apps into kinds: launchpad_core.py)
    ("games", {"Game", "ArcadeGame", "BoardGame", "CardGame", "LogicGame", "Emulator"}),
    ("code", {"Development", "IDE", "Debugger", "RevisionControl", "WebDevelopment", "TextEditor"}),
    ("graphics", {"Graphics", "2DGraphics", "3DGraphics", "RasterGraphics", "VectorGraphics", "Photography"}),
    ("media", {"AudioVideo", "Audio", "Video", "Music", "Player", "Recorder", "TV"}),
    ("internet", {"Network", "WebBrowser", "Email", "Chat", "InstantMessaging", "Telephony", "VideoConference"}),
    ("office", {"Office", "WordProcessor", "Spreadsheet", "Presentation", "Calendar", "Finance", "Viewer"}),
    ("files", {"FileManager", "FileTools", "Archiving", "Compression", "Filesystem"}),
    ("system", {"System", "Settings", "Monitor", "Security", "PackageManager", "TerminalEmulator"}),
]
GAP = 6                     # between the icons
PAD = 8                     # inside a half's pill
MARGIN = 8                  # from the screen's edge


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


def key_of(did):
    """An app as the dock knows it: org.gnome.Nautilus.desktop -> org.gnome.nautilus."""
    return (did[:-8] if did.endswith(".desktop") else did).lower()


# ------------------------------------------------------------------ the apps
class Apps:
    """Every app a launcher shows, found by its dock key, and by the window class its windows have."""

    def __init__(self):
        self.load()

    def load(self):
        self.by_key, self.by_class = {}, {}
        for info in Gio.AppInfo.get_all():
            if not isinstance(info, Gio.DesktopAppInfo) or not info.should_show():
                continue
            did = info.get_id() or ""
            k = key_of(did)
            if k in self.by_key:
                continue
            cats = set((info.get_categories() or "").split(";"))
            kind = next((kd for kd, names in KIND_CATS if cats & names), "other")
            app = {"key": k, "id": did, "name": info.get_display_name() or k, "info": info,
                   "icon": info.get_icon(), "kind": kind}
            self.by_key[k] = app
            for cls in (info.get_startup_wm_class(), k, k.split(".")[-1],
                        (info.get_executable() or "").split("/")[-1]):
                if cls:
                    self.by_class.setdefault(cls.lower(), app)

    def for_window(self, cls):
        """The app a window belongs to, by its class ("firefox", "org.gnome.Nautilus", "kitty"…)."""
        c = (cls or "").lower()
        if not c:
            return None
        return self.by_class.get(c) or self.by_key.get(c) or self.by_class.get(c.split(".")[-1])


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
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.da = Gtk.DrawingArea()
        self.da.set_size_request(size + 8, size + 12)
        self.da.connect("draw", self.draw)
        self.add(self.da)
        self.hover = False
        self.connect("enter-notify-event", lambda *a: self.set_hover(True))
        self.connect("leave-notify-event", lambda *a: self.set_hover(False))
        self.connect("button-press-event", self.pressed)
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
            cr.paint_with_alpha(1.0 if (self.wins or self.hover) else 0.85)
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
            self.activate()
        elif ev.button == 2:
            self.activate(new=True)
        elif ev.button == 3:
            self.menu(ev)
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
        self.shown = True
        self.hide_id = 0
        self.refresh_id = 0
        self.keys_on = False            # the dock has the keyboard (Meta+Space)
        self.keys_idle = 0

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
        GtkLayerShell.set_margin(self, edge, MARGIN)
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        self.connect("draw", self.draw_bg)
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
        self.box = Gtk.Box(orientation=orient, spacing=10)
        self.left = Gtk.Box(orientation=orient, spacing=GAP)
        self.right = Gtk.Box(orientation=orient, spacing=GAP)
        for b in (self.left, self.right):
            b.set_margin_start(PAD)
            b.set_margin_end(PAD)
            b.set_margin_top(PAD // 2)
            b.set_margin_bottom(PAD // 2)
        self.grid = Gtk.EventBox()
        self.grid.set_visible_window(False)
        self.grid.set_above_child(True)                   # (over its picture, so clicks reach it)
        self.grid.set_can_focus(True)
        gd = Gtk.DrawingArea()
        gd.set_size_request(size + 12, size + 12)
        gd.connect("draw", self.draw_grid)
        self.grid_da = gd
        self.grid.add(gd)
        self.grid.set_tooltip_text("Apps")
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
        self.box.pack_start(self.left, False, False, 0)
        self.box.pack_start(self.grid, False, False, 0)
        self.box.pack_start(self.right, False, False, 0)
        self.outer.add(self.box)
        self.add(self.outer)
        self.connect("key-press-event", self.keys)

        self.build()
        self.show_all()
        self.set_zone()
        h = DT.hypr()
        if h is not None:
            h.listen(self.event)
        self.refresh()
        for path in (PINNED, RULES):                       # Orb-it (or you) changed the pins or the rules
            mon = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", lambda *a: self.later_rebuild())
            setattr(self, "_mon_" + os.path.basename(path), mon)
        theme = Gtk.IconTheme.get_default()               # Lines turned on (or off): the icons again
        theme.connect("changed", lambda *a: self.later_rebuild())
        self.away = 0
        if autohide:
            GLib.timeout_add(1500, lambda: (self.pointer(False), False)[1])

    # ---------------- the look
    def halves(self):
        return [b for b in (self.left, self.right) if b.get_children()]

    def draw_bg(self, w, cr):
        cr.set_operator(0)                                  # clear
        cr.paint()
        cr.set_operator(2)                                  # over
        if not self.shown:
            return False
        r, g, b = TH.rgb("background")
        for half in self.halves():
            a = half.get_allocation()
            xy = half.translate_coordinates(self, 0, 0)
            if not xy:
                continue
            x, y = xy[-2], xy[-1]
            cr.set_source_rgba(r, g, b, 0.94)
            _round(cr, x - PAD, y - PAD // 2, a.width + 2 * PAD, a.height + PAD, 18)
            cr.fill_preserve()
            tr, tg, tb = TH.rgb("text")
            cr.set_source_rgba(tr, tg, tb, 0.10)
            cr.set_line_width(1)
            cr.stroke()
        return False

    def draw_grid(self, w, cr):
        a = w.get_allocation()
        cx, cy, rad = a.width / 2, a.height / 2, min(a.width, a.height) / 2 - 1
        r, g, b = TH.rgb("background")
        cr.set_source_rgba(r, g, b, 0.96)
        cr.arc(cx, cy, rad, 0, 2 * math.pi)
        cr.fill_preserve()
        hr, hg, hb = TH.rgb("blue")
        cr.set_source_rgba(hr, hg, hb, 1.0 if (self.grid_hover or self.grid.has_focus()) else 0.55)
        cr.set_line_width(2 if self.grid.has_focus() else 1.5)
        cr.stroke()
        tr, tg, tb = TH.rgb("text")                          # a 3 x 3 grid of dots, as the app grid
        cr.set_source_rgba(tr, tg, tb, 0.92)
        step = rad * 0.42
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                cr.arc(cx + i * step, cy + j * step, max(1.6, rad * 0.09), 0, 2 * math.pi)
                cr.fill()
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
        r["sides"] = {str(k).lower(): v for k, v in (r.get("sides") or {}).items() if v in ("L", "R")}
        return r

    def wanted(self):
        """[(key, side)] in order: pinned apps, then open ones that aren't pinned."""
        h = DT.hypr()
        clients = h.clients() if h is not None else []
        self.windows = {}
        for c in sorted(clients, key=lambda c: c.get("focusHistoryID", 99)):
            ws = (c.get("workspace") or {}).get("id")
            if not c.get("mapped", True) or (isinstance(ws, int) and ws < 0):
                continue                                    # (hidden on a special workspace: not in the dock)
            app = self.apps.for_window(c.get("class") or c.get("initialClass"))
            k = app["key"] if app else (c.get("class") or "").lower()
            if not k:
                continue
            self.windows.setdefault(k, []).append(c)
        aw = h.active_window().get("address") if h is not None else None
        self.active_key = next((k for k, ws in self.windows.items() for c in ws if c.get("address") == aw), None)
        keys = list(dict.fromkeys(self.pinned + list(self.windows)))
        rules = self.rules()
        given = getattr(self, "given", {})              # (an app keeps the side it got while the dock runs)
        counts, out = {"L": 0, "R": 0}, []
        for k in keys:
            if k in given and k not in rules["sides"]:
                side = given[k]
            else:
                side = side_for(k, self.apps.by_key.get(k), rules, counts)
            counts[side] += 1
            out.append((k, side))
        self.given = {k: s for k, s in out}
        return out, rules

    def build(self):
        want, rules = self.wanted()
        sig = [(k, s) for k, s in want]
        if getattr(self, "_sig", None) == sig:
            self.update_state()
            return
        self._sig = sig
        for b in (self.left, self.right):
            for ch in b.get_children():
                b.remove(ch)
        keep = {}
        for k, side in want:
            it = self.items.get(k) or Item(self, k, self.apps.by_key.get(k) or
                                           {"key": k, "name": k, "icon": None, "info": None, "kind": "other"},
                                           self.size)
            keep[k] = it
            box = self.left if side == "L" else self.right
            box.pack_start(it, False, False, 0)
        # "edge": the newest apps sit at the dock's outer ends; "centre": next to the app grid
        if rules.get("order", "edge") == "edge":
            kids = self.left.get_children()
            for i, ch in enumerate(kids):                   # (left half: read from the middle outwards)
                self.left.reorder_child(ch, len(kids) - 1 - i)
        else:
            kids = self.right.get_children()
            for i, ch in enumerate(kids):
                self.right.reorder_child(ch, len(kids) - 1 - i)
        self.items = keep
        self.update_state()
        self.box.show_all()
        if not self.shown:                                  # (hiding: it stays a strip until the pointer comes)
            self.box.hide()
        self.resize(1, 1)
        self.queue_draw()

    def update_state(self):
        for k, it in self.items.items():
            it.wins = self.windows.get(k, [])
            it.active = k == self.active_key
            it.da.queue_draw()

    def refresh(self):
        self.refresh_id = 0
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
        sides = dict(d.get("sides") or {})
        now = next((s for k, s in (self._sig or []) if k == key), "L")
        sides[key] = "R" if now == "L" else "L"
        d["sides"] = sides
        write_json(RULES, d)                                # (the same rules Launchpad's page shows)
        self._sig = None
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

    # ---------------- the keyboard: Meta+Space (hyprland/focus-dock.sh sends SIGUSR1)
    KEYS_IDLE_MS = 10000

    def take_keys(self):
        """The dock takes the keyboard: shown (even when it hides), the app you're in ready, arrows to move,
        Enter to open, Esc to leave. Meta+Space again, opening an app, or 10 s without a key gives it back."""
        if self.keys_on:
            self.give_keys()
            return
        if not self.shown:
            self.shown = True
            self.outer.get_child().show()
            self.resize(1, 1)
            self.queue_draw()
        self.keys_on = True
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.present()
        order = self.left.get_children() + [self.grid] + self.right.get_children()
        target = next((x for x in order if getattr(x, "active", False)), order[0] if order else None)
        if target is not None:
            target.grab_focus()
        self._keys_later()

    def give_keys(self):
        if not self.keys_on:
            return
        self.keys_on = False
        if self.keys_idle:
            GLib.source_remove(self.keys_idle)
            self.keys_idle = 0
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
        if self.autohide:
            self._watch()                                   # (it hides again once the pointer's away)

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
        cur = next((i for i, x in enumerate(order) if x.has_focus()), None)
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
        """The pointer came onto the dock (show it) or left it (it hides once the pointer has really been away
        for a moment). Hyprland's crossing events can't be trusted alone here: the dock growing under the pointer,
        or a name popping up over an icon, makes GTK see the pointer leave while it's still on the dock. So
        while the dock shows, where the pointer is comes from Hyprland itself (when it can say)."""
        if not self.autohide:
            return
        if inside:
            self.away = 0
            if not self.shown:
                self.shown = True
                self.outer.get_child().show()
                self.resize(1, 1)
                self.queue_draw()
            self._watch()
        elif not self.menu_open:
            self._watch()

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
        if self.keys_on:                                    # (it has the keyboard: it stays)
            self.away = 0
            return True
        here = self._here()
        if here is None:
            here = bool(getattr(self, "hovering", False))   # (no word from Hyprland: GTK's own idea)
        self.away = 0 if here else self.away + 200
        if self.away >= 600:
            self.hide_id = 0
            self._hide()
            return False
        return True

    def menu_closed(self):
        self.menu_open = False
        self.pointer(False)

    def _hide(self):
        self.hide_id = 0
        if self.menu_open:
            return False
        self.shown = False
        self.outer.get_child().hide()                     # (a thin strip stays, to bring it back)
        if self.vertical:
            self.outer.set_size_request(6, 200)
        else:
            self.outer.set_size_request(200, 6)
        self.resize(1, 1)
        self.queue_draw()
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
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (dock.take_keys(), True)[1])   # Meta+Space
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
