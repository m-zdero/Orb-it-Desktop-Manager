"""Lets the orbs (system orb, workspace orb, time orb, focus orb) know about each other.

Each orb is its own program. Over the session bus they tell each other when they open,
close or get keyboard focus, and how wide they are when open, so that:
  - opening one (e.g. from its keyboard shortcut) doesn't close the others,
  - clicking away from them closes them all,
  - the workspace previews can make room for the others,
  - the bottom-corner orbs can see where the top ones are and open tall or wide.

Version 2 also sends each orb's rectangle on screen (a "Geometry" signal) whenever its
window changes size, opened or closed. It needs no changes in the orbs themselves: it finds
the orb's window from the callbacks it is given (e.g. its own _grab_focus method). Orbs still on version 1 simply don't
send it, and ignore it.

Version 3 also carries two Universe-all settings (orb_fade): closed orbs see-through until the mouse
is on them, and open orbs staying open when you click somewhere else. And open on hover (orb_fade.Hover):
an orb the mouse opened doesn't take the keyboard, and the mouse leaving closes it, not a click elsewhere.

The same file is copied into each orb's folder, so each still installs on its own."""
import time

from gi.repository import Gio, GLib

try:
    import orb_keys
except Exception:
    orb_keys = None
try:
    import orb_fade
except Exception:                        # an older orbs/common: the orbs work as before
    orb_fade = None
try:
    import system_colors                 # Follow system theme: one orb watches your appearance settings
except Exception:
    system_colors = None
try:
    import app_themes                    # apps that follow the style: one orb looks for new ones
except Exception:
    app_themes = None

IFACE = "org.customizations.OrbLink"
PATH = "/org/customizations/OrbLink"
FOCUS_GRACE = 0.8        # s: an orb that just announced it's opening may take focus that long
VERSION = 3


class OrbLink:
    def __init__(self, name, close_self, grab_focus, is_open, is_active, on_peers_changed=None):
        """close_self(): close this orb · grab_focus(): take keyboard focus (it's open)
        is_open() / is_active(): this orb's state · on_peers_changed(): another orb opened,
        closed, changed width or moved."""
        self.name = name
        self.close_self, self.grab_focus = close_self, grab_focus
        self.is_open, self.is_active = is_open, is_active
        self.on_peers_changed = on_peers_changed
        self.peers = {}                  # name -> {"open", "active", "w", "rect"}
        self.last_opening = 0.0
        self.width = 0
        self._check_id = 0
        self._geo_id = 0
        self._last_geo = None
        self.window = self._find_window(grab_focus, close_self, is_open, is_active)
        if system_colors is not None:
            system_colors.start()
        if app_themes is not None:
            app_themes.start()
        self.fade = None
        if orb_fade is not None and self.window is not None and hasattr(self.window, "get_child"):
            try:
                self.fade = orb_fade.Fade(self.window, is_open, orb_fade.LINK_NAMES.get(name))
            except Exception:
                self.fade = None
        self.keys = None                 # the keyboard in the open panel (orb_keys): reach and use everything
        if orb_keys is not None and self.window is not None and hasattr(self.window, "get_child"):
            try:
                self.keys = orb_keys.Keys(self.window, is_open)
            except Exception:
                self.keys = None
        self.hover = None                # open on hover (orb_fade.Hover): the orb's own way of opening
        opener = getattr(self.window, "toggle_all", None) or getattr(self.window, "toggle", None)
        if orb_fade is not None and hasattr(orb_fade, "Hover") and self.window is not None and opener is not None:
            fade = self.fade
            try:
                self.hover = orb_fade.Hover(self.window, is_open, opener, close_self, grab_focus,
                                            hidden=lambda: bool(fade and fade.is_hidden()))
            except Exception:
                self.hover = None
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None
            return
        self.bus.signal_subscribe(None, IFACE, None, PATH, None, Gio.DBusSignalFlags.NONE, self._on_signal, None)
        if self.window is not None and hasattr(self.window, "connect"):
            try:
                self.window.connect("size-allocate", lambda *a: self._queue_geometry())
                self.window.connect("map-event", lambda *a: (self._queue_geometry(), False)[1])
            except TypeError:
                self.window = None
        self._emit("Hello", GLib.Variant("(s)", (name,)))     # others answer with their state

    @staticmethod
    def _find_window(*callbacks):
        """The orb's Gtk.Window: the object one of its callbacks (e.g. self._grab_focus) belongs to."""
        for cb in callbacks:
            owner = getattr(cb, "__self__", None)
            if owner is not None and hasattr(owner, "get_allocated_height") and hasattr(owner, "get_window"):
                return owner
        return None

    # ---------------- sending
    def _emit(self, signal, value):
        if self.bus is None:
            return
        try:
            self.bus.emit_signal(None, PATH, IFACE, signal, value)
        except GLib.Error:
            pass

    def announce(self, width=None):
        """Tell the others our current state and width (call after opening, closing or resizing)."""
        if width is not None:
            self.width = int(width)
        self._emit("State", GLib.Variant("(sbbi)", (self.name, bool(self.is_open()), bool(self.is_active()),
                                                    self.width)))
        self._queue_geometry()
        if self.fade is not None:
            self.fade.update()                   # solid while open, see-through again once closed
        if self.hover is not None:
            self.hover.closed()

    def opening(self):
        """Call just before taking focus to open, so the orb losing focus stays open."""
        self._emit("Opening", GLib.Variant("(s)", (self.name,)))

    # ---------------- geometry (version 2)
    def _queue_geometry(self, force=False):
        if force:
            self._last_geo = None
        if not self._geo_id:
            self._geo_id = GLib.idle_add(self._send_geometry)

    def _send_geometry(self):
        self._geo_id = 0
        rect = self.rect()
        if rect is None:
            return False
        geo = (bool(self.is_open()),) + rect
        key = self.screen_key()
        if (geo, key) != self._last_geo:
            self._last_geo = (geo, key)
            self._emit("Screen", GLib.Variant("(ss)", (self.name, key)))     # (before its rectangle: which screen)
            self._emit("Geometry", GLib.Variant("(sbiiii)", (self.name,) + geo))
        return False

    def rect(self):
        """This orb's window as (x, y, w, h) on its monitor, in logical pixels, or None."""
        w = self.window
        if w is None:
            return None
        try:
            from gi.repository import Gdk, GtkLayerShell as gi_ls
            ww, wh = w.get_allocated_width(), w.get_allocated_height()
            gdkw = w.get_window()
            disp = Gdk.Display.get_default()
            place = getattr(w, "place", None)
            if place is not None:
                mon = place.monitor()[0]                 # the screen it's on (layer-shell set it there)
            else:
                mon = disp.get_monitor_at_window(gdkw) if gdkw else disp.get_primary_monitor()
            mon = mon or disp.get_monitor(0)
            g = mon.get_geometry()
            E = gi_ls.Edge
            a = {e: gi_ls.get_anchor(w, e) for e in (E.LEFT, E.RIGHT, E.TOP, E.BOTTOM)}
            m = {e: gi_ls.get_margin(w, e) for e in (E.LEFT, E.RIGHT, E.TOP, E.BOTTOM)}
        except Exception:
            return None
        if a[E.LEFT] and not a[E.RIGHT]:
            x = m[E.LEFT]
        elif a[E.RIGHT] and not a[E.LEFT]:
            x = g.width - m[E.RIGHT] - ww
        else:
            x = (g.width - ww) // 2
        if a[E.TOP] and not a[E.BOTTOM]:
            y = m[E.TOP]
        elif a[E.BOTTOM] and not a[E.TOP]:
            y = g.height - m[E.BOTTOM] - wh
        else:
            y = (g.height - wh) // 2
        return (int(x), int(y), int(ww), int(wh))

    def screen_key(self):
        """Which screen this orb's window is on now (its Place's screen key; "" if it can't say)."""
        place = getattr(self.window, "place", None)
        return str(getattr(place, "screen_key", "") or "")

    # ---------------- receiving
    def _on_signal(self, conn, sender, path, iface, signal, params, u):
        args = params.unpack()
        who = args[0]
        if who == self.name:
            return
        if signal == "State":
            _, is_open, active, width = args
            prev = self.peers.get(who)
            peer = self.peers.setdefault(who, {"rect": None})
            changed = prev is None or prev.get("open") != is_open or prev.get("w") != width
            if prev and prev.get("open") and not is_open:
                # a peer closed: if we're still open, take focus so clicking away still closes us
                GLib.timeout_add(120, self._refocus_if_needed)
            peer.update({"open": is_open, "active": active, "w": width})
            if changed and self.on_peers_changed:
                self.on_peers_changed()
        elif signal == "Geometry":
            _, is_open, x, y, w, h = args
            peer = self.peers.setdefault(who, {"open": is_open, "active": False, "w": w, "rect": None})
            if peer.get("rect") != (x, y, w, h) or peer.get("open") != is_open:
                peer["rect"], peer["open"] = (x, y, w, h), is_open
                if self.on_peers_changed:
                    self.on_peers_changed()
        elif signal == "Screen":
            _, key = args
            peer = self.peers.setdefault(who, {"open": False, "active": False, "w": 0, "rect": None})
            peer["screen"] = key
        elif signal == "Opening":
            self.last_opening = time.monotonic()
        elif signal == "Hello":
            self.announce()
            self._queue_geometry(force=True)
        elif signal == "CloseAll":
            if self.is_open():
                self.close_self()

    @staticmethod
    def stays_open():
        """Universe-all's "stay open": open orbs don't close when you click somewhere else."""
        return orb_fade is not None and orb_fade.stay_open()

    def _let_go_of_keyboard(self):
        """Staying open after a click elsewhere: the keyboard goes where you clicked, and comes
        back to the orb when you click on it."""
        try:
            from gi.repository import GtkLayerShell as gi_ls
            if self.window is not None:
                gi_ls.set_keyboard_mode(self.window, gi_ls.KeyboardMode.ON_DEMAND)
        except Exception:
            pass

    def opened_by_hover(self):
        """Open because the mouse rests on it (open on hover): it hasn't the keyboard, and doesn't want it."""
        return self.hover is not None and self.hover.by_hover

    def _refocus_if_needed(self):
        if self.stays_open() or self.opened_by_hover():   # don't take the keyboard back from what you clicked
            return False
        if self.is_open() and not self.is_active() and not self.peer_has_focus():
            self.grab_focus()
        return False

    # ---------------- questions
    def peer_has_focus(self):
        return (any(p.get("active") for p in self.peers.values())
                or time.monotonic() - self.last_opening < FOCUS_GRACE)

    def peer_rects(self, same_screen=True):
        """{name: (x, y, w, h)} for every other orb that has sent its rectangle (version 2),
        open or closed. same_screen: only those on this orb's screen now (one that hasn't said counts as here)."""
        mine = self.screen_key()
        return {n: p["rect"] for n, p in self.peers.items() if p.get("rect")
                and not (same_screen and mine and p.get("screen") and p["screen"] != mine)}

    # ---------------- focus handling
    def focus_lost(self):
        """Call when this orb, while open, loses keyboard focus. If the focus went to another
        orb it stays open; otherwise (a click elsewhere) every orb closes."""
        if self._check_id:
            GLib.source_remove(self._check_id)

        def check():
            self._check_id = 0
            if not self.is_open() or self.is_active():
                return False
            if self.opened_by_hover():           # it never had the keyboard: the mouse leaving closes it
                return False
            if self.stays_open():
                self._let_go_of_keyboard()
                return False
            if self.peer_has_focus():
                return False
            self.close_self()
            self._emit("CloseAll", GLib.Variant("(s)", (self.name,)))
            return False
        self._check_id = GLib.timeout_add(250, check)
