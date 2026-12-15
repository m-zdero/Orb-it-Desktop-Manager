"""The keyboard in an orb's open panel: everything you can click, you can reach and use with keys.

Each orb gets one (OrbLink makes it): Keys(window).
  Tab, Shift+Tab, the arrows   move between the things you can click (GTK's own focus moving); on a
                               slider, Left and Right move it, Up and Down go on to the next thing
  A box you type in, or a dropdown, reached with the keys: the arrows go on past it; Enter (or just typing)
  to type in it, Enter again when done.
  Enter or Space               uses it: a button's click; on a clickable area (an EventBox: a calendar day,
                               an agent's row, Open System Monitor), the same as a left click there
  Menu or Shift+F10            its right-click menu, where it has one (battery, volume, a tray icon)
  Escape                       the orb's own (closes it)
Focus rings show only while you use the keyboard (the window gets the "kbd" style class); a click puts them
away again, as in Orb-it. The panel scrolls to keep what has the keyboard in view.

A clickable area is anything shown with a button-press handler that GTK can't already reach and use: it's made
focusable, here, each time a key is pressed (panels rebuild their rows, so the set changes). An orb leaves out
its own parts with skip(widget), or widget.orb_keys_skip = True (the orb itself: Escape closes it), or turns this off (enabled = False) where it
moves through its panel its own way (Workspaces).
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GObject, Gtk  # noqa: E402

RING = "rgba(142,197,252,0.85)"
RING_RGBA = (142 / 255, 197 / 255, 252 / 255, 0.85)
CSS = f"""
window.kbd button:focus, window.kbd switch:focus, window.kbd .orb-key:focus,
window.kbd checkbutton:focus, window.kbd radiobutton:focus {{ box-shadow: 0 0 0 2px {RING}; outline-style: none; }}
window.kbd .orb-key:focus {{ border-radius: 6px; }}
window.kbd switch:focus, window.kbd switch:focus slider {{ box-shadow: none; outline-style: none; }}
window.kbd scale:focus trough {{ box-shadow: 0 0 0 2px {RING}; }}
window.kbd entry:focus {{ box-shadow: 0 0 0 2px {RING}; }}
"""

ACTIVATE = {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space, Gdk.KEY_KP_Space}
MOVE = {Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab, Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right,
        Gdk.KEY_KP_Up, Gdk.KEY_KP_Down, Gdk.KEY_KP_Left, Gdk.KEY_KP_Right, Gdk.KEY_Home, Gdk.KEY_End,
        Gdk.KEY_Page_Up, Gdk.KEY_Page_Down}

_PRESS, _RELEASE, _CLICKED = ("button-press-event", Gtk.Widget), ("button-release-event", Gtk.Widget), \
    ("clicked", Gtk.Button)
_ids = {}
_css_done = []


def _has(widget, sig):
    """It has a handler for this signal (looked up once its class is set up: a lookup before gives 0)."""
    sid = _ids.get(sig[0])
    if not sid:
        sid = _ids[sig[0]] = GObject.signal_lookup(sig[0], sig[1].__gtype__)
    if not sid:
        return False
    try:
        return GObject.signal_has_handler_pending(widget, sid, 0, False)
    except Exception:
        return False


def _shown(widget):
    w = widget
    while w is not None:
        if not w.get_visible() or not w.get_child_visible():
            return False
        w = w.get_parent()
    return widget.get_mapped()


def _content(sw):
    """What a scrolled window scrolls, for measuring in: the page itself (a Viewport's own coordinates are the
    part in view, which moves as it scrolls)."""
    c = sw.get_child()
    return c.get_child() if isinstance(c, Gtk.Viewport) and c.get_child() is not None else c


def _draw_ring(widget, cr):
    """The focus ring on a clickable area (GTK draws none for an EventBox): while it has the keyboard and
    the keyboard is in use."""
    if not widget.has_focus():
        return False
    top = widget.get_toplevel()
    if top is None or not top.get_style_context().has_class("kbd"):
        return False
    a = widget.get_allocation()
    w, h, r = a.width - 2, a.height - 2, min(6, a.height / 2 - 1, a.width / 2 - 1)
    if w <= 2 or h <= 2:
        return False
    import math
    cr.new_sub_path()
    cr.arc(1 + w - r, 1 + r, r, -math.pi / 2, 0)
    cr.arc(1 + w - r, 1 + h - r, r, 0, math.pi / 2)
    cr.arc(1 + r, 1 + h - r, r, math.pi / 2, math.pi)
    cr.arc(1 + r, 1 + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.set_source_rgba(*RING_RGBA)
    cr.set_line_width(2)
    cr.stroke()
    return False


def _draw_switch_ring(w, cr):
    """A switch's ring, on the switch itself (one outside it gets cut off; in the ring's colour it would vanish
    against a switch that's on): a light line with a dark gap inside it when it's on, the ring's colour when off."""
    if not w.has_focus():
        return False
    top = w.get_toplevel()
    if top is None or not top.get_style_context().has_class("kbd"):
        return False
    a = w.get_allocation()
    sc = w.get_style_context()
    m = sc.get_margin(sc.get_state())               # the switch itself, inside any margin the GTK theme gives it
    x, y, wd, ht = m.left, m.top, a.width - m.left - m.right, a.height - m.top - m.bottom
    if wd < 8 or ht < 8:
        return False
    import math

    def pill(inset):
        r = (ht - 2 * inset) / 2
        cr.new_sub_path()
        cr.arc(x + wd - inset - r, y + ht / 2, r, -math.pi / 2, math.pi / 2)
        cr.arc(x + inset + r, y + ht / 2, r, math.pi / 2, 3 * math.pi / 2)
        cr.close_path()
    cr.set_line_width(2)                            # (each line wholly inside the switch: none of it cut off)
    if w.get_active():
        pill(3)
        cr.set_source_rgba(0.04, 0.06, 0.08, 0.9)
        cr.stroke()
        pill(1)
        cr.set_source_rgba(0.95, 0.97, 1.0, 1.0)
    else:
        pill(1)
        cr.set_source_rgba(*RING_RGBA)
    cr.stroke()
    return False


def ring(widget):
    """Draw the focus ring on this one (a clickable area GTK draws no ring for). Once per widget."""
    if not getattr(widget, "_orb_ring", False):
        widget._orb_ring = True
        widget.connect_after("draw", _draw_ring)
        widget.connect("focus-in-event", lambda w, e: (w.queue_draw(), False)[1])
        widget.connect("focus-out-event", lambda w, e: (w.queue_draw(), False)[1])


def click(widget, button=1):
    """A left (or right) click in the middle of the widget, as the mouse would make it: its own
    button-press and -release handlers run, menus open at it."""
    gw = widget.get_window()
    if gw is None:
        return False
    a = widget.get_allocation()
    if widget.get_has_window():
        x, y = a.width / 2, a.height / 2
    else:
        x, y = a.x + a.width / 2, a.y + a.height / 2
    seat = widget.get_display().get_default_seat()
    done = False
    for typ in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
        e = Gdk.Event.new(typ)
        e.button.window = gw
        e.button.send_event = 1
        e.button.button = button
        e.button.x, e.button.y = x, y
        e.button.time = Gtk.get_current_event_time()
        if seat is not None and seat.get_pointer() is not None:
            e.set_device(seat.get_pointer())
        try:
            done = widget.event(e) or done
        except Exception:
            pass
        if not widget.get_realized():               # (the click closed or rebuilt it)
            break
    return done


class Keys:
    def __init__(self, window, is_open=None):
        self.window = window
        self.is_open = is_open or (lambda: True)
        self.enabled = True
        self._skip = set()
        self._made = set()                          # the areas made focusable here
        if not _css_done:
            prov = Gtk.CssProvider()
            prov.load_from_data(CSS.encode())
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
            _css_done.append(prov)
            plain = Gtk.CssProvider()            # a switch's ring is drawn on it: no theme outline round it too
            plain.load_from_data(b"switch, switch:focus, switch:checked, switch:checked:focus, switch slider, switch:focus slider { outline-style: none; outline-width: 0; } switch:focus, switch:checked:focus { box-shadow: none; }")
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), plain,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
            _css_done.append(plain)
        window.connect("key-press-event", self._key)
        window.connect("set-focus", self._focused)
        self._press = Gtk.GestureMultiPress.new(window)       # a click anywhere puts the rings away
        self._press.set_button(0)
        self._press.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._press.connect("pressed", lambda *a: (self.used(False), self._clicked_box()))

    def skip(self, *widgets):
        """Leave these out (the orb itself, a part with its own keys)."""
        for w in widgets:
            if w is not None:
                self._skip.add(w)

    def used(self, on=True):
        """The keyboard is in use (focus rings show) or not."""
        ctx = self.window.get_style_context()
        if on and not ctx.has_class("kbd"):
            ctx.add_class("kbd")
        elif not on and ctx.has_class("kbd"):
            ctx.remove_class("kbd")
        else:
            return
        f = self.window.get_focus()
        if f is not None:
            f.queue_draw()

    # ---------------- finding the clickable areas
    def _keyable(self, w):
        if w in self._skip or w is self.window or getattr(w, "orb_keys_skip", False):
            return False
        if isinstance(w, (Gtk.Scale, Gtk.Entry, Gtk.Switch, Gtk.SpinButton, Gtk.ComboBox)):
            return False
        a = w.get_allocation()
        if a.width < 8 or a.height < 8:             # nothing to see there (an empty spot)
            return False
        if isinstance(w, Gtk.Button):              # a button only made to take presses (no "clicked")
            return _has(w, _PRESS) and not _has(w, _CLICKED)
        return _has(w, _PRESS) or _has(w, _RELEASE)

    def refresh(self):
        """Make each clickable area shown now reachable (and its rows, rebuilt since, too)."""
        self._made = {w for w in self._made if w.get_realized() or w.get_parent() is not None}

        def walk(w):
            if w in self._skip or not w.get_visible():
                return
            if isinstance(w, Gtk.FlowBoxChild) and w.get_can_focus():
                p = w.get_parent()             # a grid that's only for laying out (nothing to select): the
                if isinstance(p, Gtk.FlowBox) and p.get_selection_mode() == Gtk.SelectionMode.NONE:
                    w.set_can_focus(False)     # keyboard goes to what's in each cell, not the empty cells
            if isinstance(w, Gtk.Switch) and not getattr(w, "_orb_ring", False):
                w._orb_ring = True                   # (its ring drawn on it: _draw_switch_ring)
                w.connect_after("draw", _draw_switch_ring)
            if w not in self._made and self._keyable(w) and _shown(w):
                w.set_can_focus(True)
                if isinstance(w, Gtk.Button):
                    w.set_focus_on_click(False)
                w.get_style_context().add_class("orb-key")
                if not isinstance(w, Gtk.Button):
                    ring(w)
                self._made.add(w)
            if isinstance(w, Gtk.Container):
                w.forall(walk)
        child = self.window.get_child()
        if child is not None:
            walk(child)

    # ---------------- keys
    def _key(self, w, ev):
        if not self.enabled:
            return False
        k = ev.keyval
        f = self.window.get_focus()
        took = self._box(f, ev)
        if took is not None:
            return took
        from gi.repository import GLib
        if isinstance(f, Gtk.Scale) and f.get_orientation() == Gtk.Orientation.HORIZONTAL and \
                k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up, Gdk.KEY_KP_Down):
            # a slider: Left and Right move it; Up and Down go on to what's above or below
            self.refresh()
            self.used(True)
            up = k in (Gdk.KEY_Up, Gdk.KEY_KP_Up)
            if not self.window.child_focus(Gtk.DirectionType.UP if up else Gtk.DirectionType.DOWN) or \
                    self.window.get_focus() is f:
                self.window.child_focus(Gtk.DirectionType.TAB_BACKWARD if up else Gtk.DirectionType.TAB_FORWARD)
            return True
        if k in MOVE:
            self._by_key = True
            GLib.idle_add(lambda: setattr(self, "_by_key", False))
            self.refresh()
            self.used(True)
            return False                            # GTK moves the focus
        f = self.window.get_focus()
        if f is None:
            return False
        if k in ACTIVATE and not isinstance(f, (Gtk.Entry, Gtk.Scale)):
            self.used(True)
            nxt = self._next_after(f)               # where the keyboard goes if this one goes away (Dismiss)
            if f not in self._made:
                self._keep(f, nxt)
                return False                        # GTK's own: a button's click, a switch flips
            if not click(f, 1):
                click(f, 3)                         # an area that only has a right-click menu: that
            self._keep(f, nxt)
            return True
        if f not in self._made:
            return False
        if k == Gdk.KEY_Menu or (k == Gdk.KEY_F10 and ev.state & Gdk.ModifierType.SHIFT_MASK):
            click(f, 3)
            return True
        return False

    def _open(self):
        try:
            return bool(self.is_open())
        except Exception:
            return False

    def _note_place(self):
        f = self.window.get_focus()
        if f is not None and not getattr(self, "_probing", False):
            stops = self._stops(f)
            self._place = stops.index(f) if f in stops else None
        return False

    def _back_to(self, place):
        if self.window.get_focus() is None and self.window.get_visible() and self._open() and \
                self.window.get_style_context().has_class("kbd"):
            self.refresh()
            stops = self._stops(None)
            if stops:
                stops[min(place, len(stops) - 1)].grab_focus()
        return False

    def _stops(self, keep):
        """Every stop, in Tab's order, without moving there (the keyboard goes back to keep)."""
        out = []
        self._probing = True
        try:
            self.window.set_focus(None)
            for _i in range(400):
                if not self.window.child_focus(Gtk.DirectionType.TAB_FORWARD):
                    break
                w = self.window.get_focus()
                if w is None or w in out:
                    break
                out.append(w)
            if keep is not None and keep.get_toplevel() is self.window:
                keep.grab_focus()
        finally:
            self._probing = False
        return out

    def _next_after(self, f):
        """Where f is among the stops (its place in Tab's order)."""
        stops = self._stops(f)
        return stops.index(f) if f in stops else None

    # ---------------- boxes you type in, and dropdowns: arrows go on; Enter (or typing) to type
    ARROWS_BACK = {Gdk.KEY_Up, Gdk.KEY_KP_Up, Gdk.KEY_Left, Gdk.KEY_KP_Left}
    ARROWS = ARROWS_BACK | {Gdk.KEY_Down, Gdk.KEY_KP_Down, Gdk.KEY_Right, Gdk.KEY_KP_Right}

    def _box(self, f, ev):
        if f is None or ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            return None
        k = ev.keyval
        def on():
            from gi.repository import GLib
            self._by_key = True                     # (a box it lands on waits for Enter)
            GLib.idle_add(lambda: setattr(self, "_by_key", False))
            self.window.child_focus(Gtk.DirectionType.TAB_BACKWARD if k in self.ARROWS_BACK
                                    else Gtk.DirectionType.TAB_FORWARD)
        if isinstance(f, Gtk.ToggleButton) and f.get_ancestor(Gtk.ComboBox) is not None and k in self.ARROWS:
            self.used(True)
            on()
            return True
        if not isinstance(f, Gtk.Entry):
            return None
        if getattr(self, "_editing", None) is f:
            if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
                self._typing(f, False)
            return None
        if not getattr(f, "_nav_locked", False):
            return None
        if k in self.ARROWS:
            self.used(True)
            on()
            return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space):
            self._typing(f, True)
            return True
        ch = ev.string or ""
        if len(ch) == 1 and ch.isprintable():
            self._typing(f, True)                   # typing straight away: the key goes in
            return False
        return None

    def _clicked_box(self):
        f = self.window.get_focus()
        if isinstance(f, Gtk.Entry) and getattr(f, "_nav_locked", False):
            self._typing(f, True)                   # clicked into a waiting box: type straight away

    def _typing(self, f, on):
        if on:
            f._nav_locked = False
            f.set_editable(True)
            self._editing = f
            f.set_position(-1)
        else:
            self._editing = None
            if f.has_focus():
                f._nav_locked = True
                f.set_editable(False)

    def _keep(self, f, place=None):
        """After a click by key, the keyboard stays where it was, even if the panel rearranged itself; if
        that one went away (a dismissed notification), it goes to whatever is in its place now."""
        from gi.repository import GLib

        def back():
            cur = self.window.get_focus()
            if cur is not None and _shown(cur):
                return False
            if f.get_toplevel() is self.window and _shown(f) and f.get_can_focus():
                f.grab_focus()
                return False
            if not self.window.get_visible():
                return False
            self.refresh()
            stops = self._stops(None)
            if stops:
                stops[min(place or 0, len(stops) - 1)].grab_focus()
            return False
        GLib.idle_add(back)
        GLib.timeout_add(120, back)

    def _focused(self, win, widget):
        """Keep what has the keyboard in view: the scrolled list it's in scrolls to it. And when it goes away
        by itself (the panel refreshed its rows or buttons), the keyboard goes to whatever is in its place.
        A box reached with the keys waits for Enter; leaving it, it's an ordinary box again."""
        if getattr(self, "_probing", False):
            return
        from gi.repository import GLib
        old = self.window.get_focus()
        if isinstance(old, Gtk.Entry) and old is not widget:
            if getattr(self, "_editing", None) is old:
                self._editing = None
            if getattr(old, "_nav_locked", False):
                old._nav_locked = False
                old.set_editable(True)
        if isinstance(widget, Gtk.Entry) and widget.get_editable() and getattr(self, "_by_key", False):
            widget._nav_locked = True
            widget.set_editable(False)
        if not self.window.get_style_context().has_class("kbd"):
            return
        if widget is None:
            place = getattr(self, "_place", None)
            if not self._open():
                self._place = None
                self.used(False)                    # closed: the next time it opens, no rings until a key
                return
            if place is not None and self.window.get_visible():
                GLib.timeout_add(60, self._back_to, place)
            return
        GLib.idle_add(self._note_place)
        p = widget.get_parent()
        while p is not None and not isinstance(p, Gtk.ScrolledWindow):
            p = p.get_parent()
        if p is None or p.get_child() is None:
            return
        xy = widget.translate_coordinates(_content(p), 0, 0)
        if xy is None:
            return
        adj = p.get_vadjustment()
        h = widget.get_allocated_height()
        top, bottom = adj.get_value(), adj.get_value() + adj.get_page_size()
        if xy[1] < top:
            adj.set_value(max(adj.get_lower(), xy[1] - 8))
        elif xy[1] + h > bottom:
            adj.set_value(min(adj.get_upper() - adj.get_page_size(), xy[1] + h - adj.get_page_size() + 8))
