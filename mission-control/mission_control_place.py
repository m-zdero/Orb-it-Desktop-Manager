"""Where the Mission Control bar opens: at Mission Control's spot on the Trajectory layout map (Orb-it), as an orb that
grows into the pill toward the middle of the screen. On a Wayland session the bar is a layer-shell surface (in
front of every window, placed exactly); anywhere that can't work it stays the ordinary window it always was.

Used by ulauncher-clean:
  P = Place(win, settings)   after Ulauncher builds its window (before it is first shown)
  P.on                       the bar is placed here (else: everything as before)
  P.open_at(then)            before opening: find the screen, put the bar at its spot there, then then()
  P.halign()                 how the bar lines up in its window while it is an orb (it grows from there)
  P.keyboard(open_)          take the keyboard while open; leave it alone as an orb
  P.always()                 "Orb always on screen" (Mission Control: Look) is on
  P.hover_open()             Universe-all "Open on hover": resting the mouse on the orb that stays opens the bar
  P.watch(cb)                cb() when the layout or the screens change (to move the orb that stays)
  P.stop_if_off_map()        Mission Control has no spot on the Trajectory map now: the launcher stops (as an orb does)
"""
import json
import os
import sys

import gi
from gi.repository import Gdk, Gio, GLib, Gtk

HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(HERE, "..", "orbs", "common"),
           os.path.join(os.environ.get("CUSTOMIZATIONS", "/customizations"), "orbs", "common")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)
try:
    import placement as PL
except Exception:
    PL = None

LEFTISH = ("t1", "b1", "l1", "l2", "l3")
RIGHTISH = ("t5", "b5", "r1", "r2", "r3")
LOG = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "mission-control", "place.log")


def _log(*parts):
    """Positions and sizes only (never anything typed)."""
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > 200000:
            os.replace(LOG, LOG + ".old")
        with open(LOG, "a") as f:
            f.write(GLib.DateTime.new_now_local().format("%F %T") + " " + " ".join(str(p) for p in parts) + "\n")
    except OSError:
        pass


def layer_shell():
    """GtkLayerShell, or None where it can't be used (not Wayland, not installed, switched off)."""
    if os.environ.get("MISSION_CONTROL_NO_LAYER"):
        return None
    try:
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell
        return GtkLayerShell if GtkLayerShell.is_supported() else None
    except Exception:
        return None


class Place:
    def __init__(self, win, settings):
        self.win, self.settings = win, settings
        self.LS = None
        self.on = False
        self.align = Gtk.Align.CENTER
        self.screen_key = None                 # the screen the bar last opened on
        self.monitors = []
        self.mini = None                       # (x, y, size): the orb that stays, as big as the others, in the window
        self.fixed_input = None                # a rect the pointer is held to (the small orb), else the bar
        b = win.window_body
        self.base = (b.get_margin_start(), b.get_margin_end(), b.get_margin_top(), b.get_margin_bottom())
        if PL is None or win.get_realized():
            return
        LS = layer_shell()
        if LS is None:
            return
        try:
            LS.init_for_window(win)
            LS.set_namespace(win, "mission-control")
            LS.set_layer(win, LS.Layer.OVERLAY)                # in front of every window and the orbs
            LS.set_exclusive_zone(win, PL.orb_zone() if hasattr(PL, "orb_zone") else -1)   # (as the orbs are)
            LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        except Exception as e:
            _log("layer-shell failed:", type(e).__name__)
            return
        self.LS, self.on = LS, True
        win.window_body.connect("size-allocate", self._input_region)
        _log("placed bar on")
        try:
            self.place_again()                                 # (somewhere sensible even before it first opens)
        except Exception:
            pass

    # ------------------------------------------------------------ where
    def always(self):
        cfg = self.settings()
        return bool(self.on and cfg is not None and cfg.get("orb_always") and cfg.get("bar_orb", True))

    def _screens(self):
        try:
            return PL.screens()
        except Exception:
            return []

    def _ul_setting(self, key, default=None):
        try:
            with open(os.path.expanduser("~/.config/ulauncher/settings.json")) as f:
                return json.load(f).get(key, default)
        except (OSError, ValueError):
            return default

    def open_at(self, then):
        """Pick the screen (the mouse's, or the main one: Mission Control's "Opens on"), place the bar, then()."""
        found = self._screens()
        if not found:
            then()
            return

        def go(key):
            s = next((s_ for s_ in found if s_["key"] == key), found[0])
            self.place(s)
            then()
        if len(found) == 1 or self._ul_setting("render-on-screen") == "default-monitor":
            go(found[0]["key"])
            return
        try:
            PL.mouse_screen(go)
        except Exception:
            go(found[0]["key"])

    def place_again(self):
        """The orb that stays: put it back at its spot (the layout or the screens changed)."""
        found = self._screens()
        if found:
            self.place(next((s for s in found if s["key"] == self.screen_key), found[0]))

    def spot(self, key):
        try:
            lay = PL.layout(PL.load(), key)
        except Exception:
            return None
        return next((s for s, o in lay.items() if o == PL.MISSION), None)

    def place(self, s):
        """Anchor the bar's window so its orb sits on Mission Control's spot on screen s (not on the map:
        top middle, a fifth of the way down, where it always opened) and the pill has room toward the middle."""
        win, LS = self.win, self.LS
        body = win.window_body
        self.screen_key = s["key"]
        W, H = s["w"], s["h"]
        try:
            PL.TH._load()                                                   # (the orbs' size as set now)
        except Exception:
            pass
        ml, mr, mt, mb = self.base                                          # (the clear space for the shadow)
        h = body.get_preferred_height()[1] - body.get_margin_top() - body.get_margin_bottom()   # the orb's size
        ww = max(win.get_size_request()[0], h + ml + mr)
        spot = self.spot(s["key"])
        if spot is None:
            cx, cy = W / 2, H / 5 + mt + h / 2
            hm, vm = "centre", "start"
            x = y = size = 0
        else:
            size = PL.TH.ORB
            x, y = PL.orb_xy(spot, W, H, size)
            cx, cy = x + size / 2, y + size / 2
            hm = "start" if spot in LEFTISH else "end" if spot in RIGHTISH else "centre"
            vm = "start" if spot in PL.TOP else "end" if spot in PL.BOTTOM else "centre"
        if hm == "centre" and cx - ww / 2 < 0:
            hm = "start"                                               # (no room to grow both ways: grow one way)
        elif hm == "centre" and cx + ww / 2 > W:
            hm = "end"
        # On an edge the orb lines up with the row of orbs there (its outside edge where theirs is: the bar's orb
        # can be bigger); on the shadow side next to the screen edge there is only as much clear space as fits.
        anchors = {}
        if hm == "start":
            edge = x if spot else cx - h / 2
            ml = max(0, min(ml, int(edge)))
            anchors["LEFT"] = edge - ml
            self.align = Gtk.Align.START
        elif hm == "end":
            edge = W - (x + size) if spot else W - (cx + h / 2)
            mr = max(0, min(mr, int(edge)))
            anchors["RIGHT"] = edge - mr
            self.align = Gtk.Align.END
        else:
            anchors["LEFT"] = cx - ww / 2
            self.align = Gtk.Align.CENTER
        if vm == "start":
            edge = y if spot else cy - h / 2
            mt = max(0, min(mt, int(edge)))
            anchors["TOP"] = edge - mt
        elif vm == "end":
            edge = H - (y + size)
            mb = max(0, min(mb, int(edge)))
            anchors["BOTTOM"] = edge - mb
        else:
            anchors["TOP"] = cy - (h + mt + mb) / 2
        body.set_margin_start(ml)
        body.set_margin_end(mr)
        body.set_margin_top(mt)
        body.set_margin_bottom(mb)
        wh = h + mt + mb
        # the orb that stays: exactly where (and as big as) an orb at this spot is, in the window's coordinates
        size_ = PL.TH.ORB
        if spot is None:
            ox, oy = cx - size_ / 2, cy - size_ / 2
        else:
            ox, oy = x, y
        wx = max(0, round(anchors["LEFT"])) if "LEFT" in anchors else W - max(0, round(anchors["RIGHT"])) - ww
        wy = max(0, round(anchors["TOP"])) if "TOP" in anchors else H - max(0, round(anchors["BOTTOM"])) - wh
        self.mini = (ox - wx, oy - wy, size_)
        try:
            if s.get("monitor") is not None:
                LS.set_monitor(win, s["monitor"])
            for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
                e = getattr(LS.Edge, edge)
                LS.set_anchor(win, e, edge in anchors)
                LS.set_margin(win, e, max(0, int(round(anchors.get(edge, 0)))))
        except Exception as e:
            _log("place failed:", type(e).__name__)
        if body.get_halign() != Gtk.Align.FILL:
            body.set_halign(self.align)
        _log("place", s["key"], "%dx%d" % (W, H), spot or "-", hm, vm,
             " ".join("%s=%d" % (k, max(0, round(v))) for k, v in sorted(anchors.items())), "bar %dx%d" % (ww, wh))

    def fade_settings(self):
        """(see-through on, how solid 0.1..1): Universe-all, Visibility, as the other closed orbs follow it."""
        try:
            m = os.path.getmtime(PL.TH.CONFIG)
        except OSError:
            m = None
        if getattr(self, "_fade_m", "x") != m:
            self._fade_m = m
            try:
                with open(PL.TH.CONFIG) as f:
                    t = json.load(f)
            except (OSError, ValueError):
                t = {}
            t = t if isinstance(t, dict) else {}
            op = t.get("closed_opacity")
            op = max(10, min(100, op)) if isinstance(op, int) and not isinstance(op, bool) else 50
            self._fade = (t.get("fade_closed") is True, op / 100.0)
            self._hover = t.get("open_on_hover") is True
        return self._fade

    def hover_open(self):
        """Universe-all, Visibility, "Open on hover" (the orbs follow it too)."""
        self.fade_settings()
        return bool(self.on and getattr(self, "_hover", False))

    def halign(self):
        return self.align if self.on else Gtk.Align.CENTER

    # ------------------------------------------------------------ keyboard and pointer
    def keyboard(self, open_):
        if not self.on:
            return
        LS = self.LS
        try:                                    # (orbs/common/orb_keyboard: it takes the keyboard, and a click
            import orb_keyboard                 #  elsewhere can still take it away, which closes the bar)
            orb_keyboard.keys(self.win, LS, open_)
        except Exception:
            pass

    def hold_keyboard(self):
        """Take the keyboard back and keep it while the bar is open (Hyprland moved it away as the bar opened)."""
        if not self.on:
            return
        try:
            import orb_keyboard
            orb_keyboard.hold(self.win, self.LS)
        except Exception:
            pass

    def input_rect(self, rect):
        """Hold the pointer to rect (x, y, size: the small orb), or None: to the bar again."""
        self.fixed_input = rect
        if rect is None:
            self._input_region(self.win.window_body, self.win.window_body.get_allocation())
            return
        try:
            import cairo
            x, y, d = rect
            r = cairo.RectangleInt(int(x), int(y), int(round(d)), int(round(d)))
            self.win.input_shape_combine_region(cairo.Region(r))
        except Exception:
            pass

    def _input_region(self, body, alloc):
        """Only the orb or the pill takes the pointer: the clear space around it lets clicks through."""
        if self.fixed_input is not None:
            return
        try:
            import cairo
            r = cairo.RectangleInt(alloc.x, alloc.y, alloc.width, alloc.height)
            self.win.input_shape_combine_region(cairo.Region(r))
        except Exception:
            pass

    def stop_if_off_map(self):
        """No spot for Mission Control on any screen there is now: the launcher stops, as an orb off the map does
        (Orb-it, or an orb, starts it again once it's back on the map)."""
        try:
            keys = [s["key"] for s in PL.screens()]
            if keys and not PL.mission_on_map(keys):
                import signal
                _log("off the Trajectory map: stopping")
                os.kill(os.getpid(), signal.SIGTERM)
        except Exception:
            pass
        return False

    # ------------------------------------------------------------ watching
    def watch(self, cb, also=()):
        """cb() soon after the layout (or another file in also: the Mission Control settings) or the screens change."""
        if not self.on:
            return
        self._watch_cb = cb
        self._mons = []
        for path in (PL.PATH, PL.TH.CONFIG) + tuple(also):
            try:
                d = os.path.dirname(path)
                os.makedirs(d, exist_ok=True)
                mon = Gio.File.new_for_path(d).monitor_directory(Gio.FileMonitorFlags.NONE, None)
                name = os.path.basename(path)
                mon.connect("changed", lambda m, a, b, ev, name=name: self._soon() if a.get_basename() == name else None)
                self._mons.append(mon)
            except Exception:
                pass
        disp = Gdk.Display.get_default()
        for sig in ("monitor-added", "monitor-removed"):
            try:
                disp.connect(sig, lambda *_: self._soon())
            except Exception:
                pass
        self._soon_id = 0

    def _soon(self):
        if getattr(self, "_soon_id", 0):
            GLib.source_remove(self._soon_id)

        def run():
            self._soon_id = 0
            self._watch_cb()
            return False
        self._soon_id = GLib.timeout_add(400, run)
