"""Two Universe-all settings every orb follows, read live from ~/.config/orbs/theme.json (no restart):

  "fade_closed": true      closed orbs are see-through until the mouse is on them
  "closed_opacity": 50     how see-through: 10 (faint) to 100 (solid), in percent
  "stay_open": true        an open orb stays open when you click somewhere else
  "hidden_orbs": ["time"]  these orbs don't show while closed (no orb, no clicks there): their shortcut still
                           opens them at their spot, and they go again once closed
  "open_on_hover": true    a closed orb opens when the mouse rests on it (HOVER_OPEN_S), without taking the
                           keyboard, and closes again when the mouse leaves (HOVER_CLOSE_S) unless you clicked
                           in it (then it's open as if clicked: keyboard and all)

A see-through orb also turns solid while it needs you: an orb's window says so with an
orb_needs_you() method (the inbox: an agent waiting for approval; the focus orb: time's up), checked
once a second while see-through is on.

orb_link.OrbLink sets this up for each orb (it already knows the orb's window and when it opens or
closes), so the orbs themselves need nothing. The fade is the window's content (its only child), since
Wayland has no see-through setting for a whole window."""
import json
import time

from gi.repository import Gdk, Gio, GLib

import theme as TH

LIVE = {"fade_closed": False, "closed_opacity": 50, "stay_open": False, "hidden_orbs": [], "open_on_hover": False}
ORBS = ("inbox", "system", "workspace", "time", "focus")
LINK_NAMES = {"inbox": "inbox", "system": "system", "workspaces": "workspace", "pill": "time", "pomodoro": "focus"}
_listeners = []
_monitor = None
FADE_IN_S, FADE_OUT_S = 0.12, 0.45      # quick to show up under the mouse, gentle going back
HOVER_OPEN_S, HOVER_CLOSE_S = 0.35, 0.6  # resting on a closed orb opens it; away that long closes it again


def _read():
    try:
        with open(TH.CONFIG) as f:
            t = json.load(f)
    except (OSError, ValueError):
        t = {}
    t = t if isinstance(t, dict) else {}
    LIVE["fade_closed"] = t.get("fade_closed") is True
    op = t.get("closed_opacity")
    LIVE["closed_opacity"] = max(10, min(100, op)) if isinstance(op, int) and not isinstance(op, bool) else 50
    LIVE["stay_open"] = t.get("stay_open") is True
    h = t.get("hidden_orbs")
    LIVE["hidden_orbs"] = [o for o in h if o in ORBS] if isinstance(h, list) else []
    LIVE["open_on_hover"] = t.get("open_on_hover") is True


def _changed(*_):
    _read()
    for cb in list(_listeners):
        try:
            cb()
        except Exception:
            pass


def _watch():
    """Read the settings now, and again whenever theme.json changes."""
    global _monitor
    if _monitor is not None:
        return
    _read()
    try:
        _monitor = Gio.File.new_for_path(TH.CONFIG).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        _monitor.connect("changed", lambda *a: GLib.idle_add(lambda: (_changed(), False)[1]))
    except GLib.Error:
        _monitor = False


def stay_open():
    _watch()
    return LIVE["stay_open"]


def hidden(orb):
    """This orb (inbox, system, workspace, time, focus) doesn't show while closed."""
    _watch()
    return orb in LIVE["hidden_orbs"]


def open_on_hover():
    _watch()
    return LIVE["open_on_hover"]


def on_change(cb):
    """cb() whenever these settings change (theme.json)."""
    _watch()
    _listeners.append(cb)


class Fade:
    """Makes `window`'s content see-through while it's closed (is_open() false) and the mouse isn't on it."""
    def __init__(self, window, is_open, orb=None):
        _watch()
        self.window, self.is_open = window, is_open
        self.orb = orb                                 # its name in the layout (for "hidden_orbs")
        self._gone = False                             # hidden: no clicks on it either
        self.hover = False
        self.now = 1.0
        self._anim = 0
        self._poll = 0
        self.needs_you = False
        window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        window.connect("enter-notify-event", self._enter)
        window.connect("leave-notify-event", self._leave)
        window.connect("show", lambda *a: self.update(instant=True))
        _listeners.append(self.update)
        GLib.idle_add(lambda: (self.update(instant=True), False)[1])

    def _enter(self, w, ev):
        self.hover = True
        self.update()
        return False

    def _leave(self, w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:      # into one of its own parts is still on it
            self.hover = False
            self.update()
        return False

    def opened(self):
        try:
            return bool(self.is_open())
        except Exception:
            return True

    def is_hidden(self):
        """Out of sight: switched off in Universe-all, closed, and not needed (an agent waiting, overheating, the
        timer up: then it shows until that's over)."""
        return bool(self.orb and self.orb in LIVE["hidden_orbs"] and not self.opened() and not self.needs_you)

    def _watching(self):
        """Whether the orb is asked once a second if it needs you: while see-through, or while it's hidden."""
        return bool(getattr(self.window, "orb_needs_you", None)) and \
            (LIVE["fade_closed"] or bool(self.orb and self.orb in LIVE["hidden_orbs"]))

    def _clicks(self):
        """A hidden closed orb lets clicks through (an empty input region); otherwise the whole window takes them."""
        gone = self.is_hidden()
        if gone == self._gone:
            return
        self._gone = gone
        try:
            if gone:
                import cairo
                self.window.input_shape_combine_region(cairo.Region())
            else:
                self.window.input_shape_combine_region(None)
        except Exception:
            pass

    def target(self):
        opened = self.opened()
        if self.is_hidden():
            return 0.0
        if opened or self.hover or self.needs_you or not LIVE["fade_closed"]:
            return 1.0
        return LIVE["closed_opacity"] / 100.0

    def _apply(self, value):
        self.now = value
        child = self.window.get_child()
        if child is not None:
            child.set_opacity(value)

    def _check_needs_you(self):
        ask = getattr(self.window, "orb_needs_you", None)
        if not self._watching():
            self._poll = 0
            if self.needs_you:
                self.needs_you = False
                self._tell_copies()
            return False
        try:
            now = bool(ask())
        except Exception:
            now = False
        if now != self.needs_you:
            self.needs_you = now
            self.update()
            self._tell_copies()
        return True

    def _tell_copies(self):
        """The orb's copies on other screens show (or go) with it."""
        c = getattr(self.window, "copies", None)
        if c is not None and hasattr(c, "refresh"):
            try:
                c.refresh()
            except Exception:
                pass

    def update(self, instant=False):
        if self._watching() and not self._poll:
            self._poll = GLib.timeout_add(1000, self._check_needs_you)
            self._check_needs_you()
        if not self._watching():
            self.needs_you = False
        self._clicks()
        goal = self.target()
        if self._anim:
            GLib.source_remove(self._anim)
            self._anim = 0
        if instant or abs(goal - self.now) < 0.01:
            self._apply(goal)
            return
        start, t0 = self.now, time.monotonic()
        span = FADE_IN_S if goal > start else FADE_OUT_S

        def step():
            k = min(1.0, (time.monotonic() - t0) / span)
            k = k * k * (3 - 2 * k)
            self._apply(start + (goal - start) * k)
            if k >= 1.0:
                self._anim = 0
                return False
            return True
        self._anim = GLib.timeout_add(16, step)


class Hover:
    """Open on hover (LIVE["open_on_hover"]): a closed orb opens when the mouse rests on it, without the keyboard;
    by_hover says it's open that way, and then it closes again soon after the mouse leaves. A click in it makes it
    an ordinary open orb (keyboard and all), as if it had been opened with a click.
    open_self(), close_self(), is_open(): the orb's own; take_keyboard(): give it the keyboard (it's open)."""
    def __init__(self, window, is_open, open_self, close_self, take_keyboard, hidden=lambda: False):
        _watch()
        self.window, self.is_open = window, is_open
        self.open_self, self.close_self, self.take_keyboard, self.hidden = open_self, close_self, take_keyboard, hidden
        self.by_hover = False
        self.inside = False
        self._open_t = 0
        self._close_t = 0
        window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                          | Gdk.EventMask.BUTTON_PRESS_MASK)
        window.connect("enter-notify-event", self._enter)
        window.connect("leave-notify-event", self._leave)
        from gi.repository import Gtk                    # (the orb has loaded GTK 3 already)
        self._press = Gtk.GestureMultiPress.new(window)      # sees each click before the orb's own buttons do
        self._press.set_button(0)
        self._press.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._press.connect("pressed", self._clicked)

    def _cancel(self, which):
        t = getattr(self, which)
        if t:
            GLib.source_remove(t)
            setattr(self, which, 0)

    def _opened(self):
        try:
            return bool(self.is_open())
        except Exception:
            return False

    def _enter(self, w, ev):
        self.inside = True
        self._cancel("_close_t")
        if LIVE["open_on_hover"] and not self._opened() and not self._open_t and not self.hidden():
            self._open_t = GLib.timeout_add(int(HOVER_OPEN_S * 1000), self._open_now)
        return False

    def _leave(self, w, ev):
        if ev.detail == Gdk.NotifyType.INFERIOR:      # into one of its own parts: still on it
            return False
        self.inside = False
        self._cancel("_open_t")
        if self.by_hover and self._opened() and not self._close_t:
            self._close_t = GLib.timeout_add(int(HOVER_CLOSE_S * 1000), self._close_now)
        return False

    def _open_now(self):
        self._open_t = 0
        if not self.inside or self._opened() or not LIVE["open_on_hover"]:
            return False
        self.by_hover = True                           # (before it opens: losing the keyboard isn't a click away)
        try:
            self.open_self()
        except Exception:
            self.by_hover = False
            return False
        if not self._opened():
            self.by_hover = False
            return False
        GLib.idle_add(self._no_keyboard)
        return False

    def _no_keyboard(self):
        """Opened by the mouse: what you're typing in keeps the keyboard."""
        if not self.by_hover:
            return False
        try:
            from gi.repository import GtkLayerShell as gi_ls
            gi_ls.set_keyboard_mode(self.window, gi_ls.KeyboardMode.NONE)
        except Exception:
            pass
        return False

    def _close_now(self):
        self._close_t = 0
        if self.by_hover and not self.inside and self._opened():
            self.by_hover = False
            try:
                self.close_self()
            except Exception:
                pass
        elif not self._opened():
            self.by_hover = False
        return False

    def _clicked(self, *_a):
        if self.by_hover:
            self.by_hover = False                      # a click in it: an ordinary open orb from now on
            self._cancel("_close_t")
            if self._opened():
                try:
                    self.take_keyboard()
                except Exception:
                    pass
        return False

    def closed(self):
        """The orb closed (any way): forget it was opened by the mouse."""
        if not self._opened():
            self.by_hover = False
            self._cancel("_close_t")
