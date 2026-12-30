#!/usr/bin/env python3
"""Orb-it's pop-up for levels, on Hyprland: when the volume, the screen's or keyboard's brightness or the microphone
changes, or a player starts, pauses or skips, a small pill in the orbs' style shows it for a moment, then fades.

It watches the levels themselves (PipeWire or PulseAudio, /sys/class/backlight and /sys/class/leds, players on D-Bus),
so it works whatever keys or commands changed them. Its settings are in ~/.config/orbs/levels.json (Orb-it,
Universe-all, Pop-ups): {"on", "where" (bottom, top or middle), "secs", "songs" (show songs that change by themselves),
"mic"}. One runs at a time; it starts with the orbs, and starts itself again when Orb-it is updated.

  levels.py           run it
  levels.py show WHAT  show one now, to see how it looks (volume, brightness, mute, playing)"""
import fcntl
import glob
import json
import math
import os
import re
import shutil
import sys
import time
from urllib.parse import unquote, urlparse

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell, Pango, PangoCairo  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import theme as TH  # noqa: E402

RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}"
LOCK = os.path.join(RUN, "orbit-levels.lock")
SETTINGS = os.path.join(os.path.dirname(TH.CONFIG), "levels.json")
DEFAULTS = {"on": True, "where": "bottom", "secs": 1.5, "songs": False, "mic": True}
W, H, ROUND = 320, 58, 29
ICONS = {"volume": ["audio-volume-high-symbolic"], "volume-medium": ["audio-volume-medium-symbolic", "audio-volume-high-symbolic"],
         "volume-low": ["audio-volume-low-symbolic", "audio-volume-high-symbolic"], "volume-muted": ["audio-volume-muted-symbolic", "audio-volume-low-symbolic"],
         "mic": ["microphone-sensitivity-high-symbolic", "microphone-sensitivity-muted-symbolic", "audio-input-microphone-symbolic"],
         "screen": ["display-brightness-symbolic", "weather-clear-symbolic"], "keyboard": ["keyboard-brightness-symbolic", "input-keyboard-symbolic"],
         "playing": ["media-playback-start-symbolic"], "paused": ["media-playback-pause-symbolic"], "stopped": ["media-playback-stop-symbolic"],
         "song": ["media-skip-forward-symbolic", "audio-x-generic-symbolic"]}


def settings():
    out = dict(DEFAULTS)
    try:
        with open(SETTINGS) as f:
            d = json.load(f)
        out.update({k: v for k, v in d.items() if k in DEFAULTS and type(v) in (type(DEFAULTS[k]), int)})
    except (OSError, ValueError, AttributeError):
        pass
    return out


# ================================================================== the pill
class Pill:
    def __init__(self):
        self.s = settings()
        self.win = w = Gtk.Window()
        GtkLayerShell.init_for_window(w)
        GtkLayerShell.set_namespace(w, "orbit-levels")
        GtkLayerShell.set_layer(w, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_keyboard_mode(w, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(w, -1)            # (over everything, taking no room)
        screen = w.get_screen()
        if screen.get_rgba_visual():
            w.set_visual(screen.get_rgba_visual())
        w.set_app_paintable(True)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(W, H)
        self.area.connect("draw", self.draw)
        w.add(self.area)
        w.connect("realize", self._no_input)
        self.what, self.until, self.alpha, self.tick = None, 0, 0.0, 0
        self.place()

    def _no_input(self, *_):
        import cairo
        self.win.input_shape_combine_region(cairo.Region())      # (clicks go through it)

    def place(self):
        G = GtkLayerShell.Edge
        where = self.s["where"]
        for e in (G.TOP, G.BOTTOM, G.LEFT, G.RIGHT):
            GtkLayerShell.set_anchor(self.win, e, False)
        if where in ("top", "bottom"):
            GtkLayerShell.set_anchor(self.win, G.TOP if where == "top" else G.BOTTOM, True)
            GtkLayerShell.set_margin(self.win, G.TOP if where == "top" else G.BOTTOM, int(TH.MARGIN + TH.ORB + TH.GAP))

    def show(self, what):
        """what: {"icon", "title", "level" (0 to 100+, or None), "sub", "art" (a picture's path)}."""
        if not self.s["on"]:
            return
        self.what = what
        self.art = None
        if what.get("art"):
            try:
                self.art = GdkPixbuf.Pixbuf.new_from_file_at_scale(what["art"], 40, 40, True)
            except GLib.Error:
                self.art = None
        self.until = time.monotonic() + max(0.5, float(self.s["secs"]))
        if not self.win.get_visible():
            self.alpha = 0.0
            self.win.show_all()
        self.area.queue_draw()
        if not self.tick:
            self.tick = GLib.timeout_add(16, self._step)

    def _step(self):
        now = time.monotonic()
        goal = 1.0 if now < self.until else 0.0
        self.alpha += (goal - self.alpha) * 0.3 if goal else -0.08
        self.alpha = max(0.0, min(1.0, self.alpha))
        self.win.set_opacity(self.alpha)
        if not goal and self.alpha <= 0:
            self.win.hide()
            self.tick = 0
            return False
        return True

    def _icon(self, names, size):
        th = Gtk.IconTheme.get_default()
        for n in names:
            try:
                info = th.lookup_icon(n, size, Gtk.IconLookupFlags.FORCE_SYMBOLIC)
                if info:
                    rgba = self.area.get_style_context().get_color(Gtk.StateFlags.NORMAL)
                    rgba.red, rgba.green, rgba.blue = TH.rgb(TH.ink("#e6eef3"))
                    return info.load_symbolic(rgba, None, None, None)[0]
            except GLib.Error:
                continue
        return None

    def draw(self, _w, cr):
        import cairo
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.what:
            return True
        x, y, w, h, r = 1, 1, W - 2, H - 2, ROUND - 1
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(*TH.rgb("background"), 0.96)
        cr.fill_preserve()
        if TH.OUTLINE != "none":
            cr.set_source_rgba(*TH.rgb("teal" if TH.OUTLINE == "accent" else "text"), 0.75 if TH.OUTLINE == "accent" else 0.24)
            cr.set_line_width(1.5)
            cr.stroke()
        else:
            cr.new_path()
        wt = self.what
        left = 18
        if self.art is not None:
            Gdk.cairo_set_source_pixbuf(cr, self.art, left, (H - self.art.get_height()) / 2)
            cr.paint()
            left += self.art.get_width() + 12
        else:
            pb = self._icon(ICONS.get(wt["icon"], [wt["icon"]]), 22)
            if pb is not None:
                Gdk.cairo_set_source_pixbuf(cr, pb, left, (H - pb.get_height()) / 2)
                cr.paint()
            left += 34
        lay = PangoCairo.create_layout(cr)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        fg = TH.rgb(TH.ink("#e6eef3"))
        if wt.get("level") is not None:
            lv = wt["level"]
            num = f"{round(lv)}%"
            lay.set_font_description(Pango.FontDescription(f"{TH.FONT} Bold 11"))
            lay.set_text(num, -1)
            nw = lay.get_pixel_size()[0]
            bar_x, bar_w = left, W - left - 22 - 44
            cr.set_source_rgba(*TH.faint(0.14))
            self._bar(cr, bar_x, H / 2 - 3, bar_w, 6)
            full = bar_w * (100 / lv if lv > 100 else 1)  # (past full: the bar is longer than 100%, and the rest is amber)
            if lv > 100:
                cr.set_source_rgb(*TH.rgb("amber"))
                self._bar(cr, bar_x, H / 2 - 3, bar_w, 6)
            cr.set_source_rgb(*TH.rgb("teal"))
            self._bar(cr, bar_x, H / 2 - 3, max(6, full * min(100, lv) / 100), 6)
            cr.set_source_rgb(*fg)
            cr.move_to(W - 20 - nw, (H - lay.get_pixel_size()[1]) / 2)
            PangoCairo.show_layout(cr, lay)
            return True
        lay.set_width((W - left - 20) * Pango.SCALE)
        lay.set_font_description(Pango.FontDescription(f"{TH.FONT} Bold 11"))
        lay.set_text(wt.get("title") or "", -1)
        th = lay.get_pixel_size()[1]
        sub = wt.get("sub") or ""
        top = (H - th - (16 if sub else 0)) / 2
        cr.set_source_rgb(*fg)
        cr.move_to(left, top)
        PangoCairo.show_layout(cr, lay)
        if sub:
            lay.set_font_description(Pango.FontDescription(f"{TH.FONT} 9.5"))
            lay.set_text(sub, -1)
            cr.set_source_rgba(*fg, 0.65)
            cr.move_to(left, top + th + 1)
            PangoCairo.show_layout(cr, lay)
        return True

    def _bar(self, cr, x, y, w, h):
        r = h / 2
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
        cr.arc(x + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
        cr.close_path()
        cr.fill()


# ================================================================== what's watched
class Sound:
    """The output's volume and mute, and the microphone's mute."""

    def __init__(self, show):
        self.show, self.last, self.mic, self.soon = show, None, None, 0
        self.wpctl, self.pactl = shutil.which("wpctl"), shutil.which("pactl")
        if not (self.wpctl or self.pactl):
            return
        self.read(quiet=True)
        if self.pactl:
            try:
                p = Gio.Subprocess.new([self.pactl, "subscribe"], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
                self.lines = Gio.DataInputStream.new(p.get_stdout_pipe())
                self.lines.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line)
                return
            except GLib.Error:
                pass
        GLib.timeout_add(400, lambda: (self.read(), True)[1])

    def _line(self, s, res):
        try:
            line, _n = s.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:                                   # (pactl stopped: look now and then instead)
            GLib.timeout_add(400, lambda: (self.read(), True)[1])
            return
        if re.search(r"on (sink|source|server|card)", line) and not self.soon:
            self.soon = GLib.timeout_add(40, self._now)
        s.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line)

    def _now(self):
        self.soon = 0
        self.read()
        return False

    def _ask(self, cmd, done):
        try:
            p = Gio.Subprocess.new(cmd, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return
        p.communicate_utf8_async(None, None, lambda p, r: done(p.communicate_utf8_finish(r)[1] or ""))

    def read(self, quiet=False):
        def out(text):
            m = re.search(r"Volume:\s*([\d.]+)", text)
            if not m:
                return
            now = (round(float(m.group(1)) * 100), "MUTED" in text)
            if now != self.last and self.last is not None and not quiet:
                icon = "volume" if now[0] > 66 else "volume-medium" if now[0] > 33 else "volume-low" if now[0] else "volume-muted"
                self.show({"icon": icon, "level": now[0]} if not now[1] else {"icon": "volume-muted", "title": "Muted", "sub": f"Volume {now[0]}%"})
            self.last = now

        def mic(text):
            now = "MUTED" in text if re.search(r"Volume:", text) else None
            if now is not None and self.mic is not None and now != self.mic and not quiet and settings()["mic"]:
                self.show({"icon": "mic", "title": "Microphone off" if now else "Microphone on"})
            self.mic = now
        if self.wpctl:
            self._ask([self.wpctl, "get-volume", "@DEFAULT_AUDIO_SINK@"], out)
            self._ask([self.wpctl, "get-volume", "@DEFAULT_AUDIO_SOURCE@"], mic)
        else:
            def pa(kind, done):
                vol = {}

                def got_v(t):
                    m = re.search(r"(\d+)%", t)
                    vol["v"] = int(m.group(1)) if m else None

                def got_m(t):
                    if vol.get("v") is not None:
                        done(f"Volume: {vol['v'] / 100}" + (" [MUTED]" if "yes" in t else ""))
                self._ask([self.pactl, f"get-{kind}-volume", f"@DEFAULT_{kind.upper()}@"],
                          lambda t: (got_v(t), self._ask([self.pactl, f"get-{kind}-mute", f"@DEFAULT_{kind.upper()}@"], got_m)))
            pa("sink", out)
            pa("source", mic)


class Light:
    """The screen's brightness, and the keyboard's if it has a light."""

    def __init__(self, show):
        self.show, self.last = show, {}
        self.places = []
        screens = sorted(glob.glob("/sys/class/backlight/*"), key=lambda p: "acpi_video" in p)
        if screens:
            self.places.append(("screen", screens[0]))
        kbd = glob.glob("/sys/class/leds/*kbd_backlight*")
        if kbd:
            self.places.append(("keyboard", kbd[0]))
        for kind, p in self.places:
            self.last[kind] = self._read(p)
        GLib.timeout_add(200, self._look)
        self.qmk, self.asked = None, 0                     # (a keyboard that keeps its light to itself: asked now and then)
        if not kbd:
            GLib.timeout_add(400, self._ask_keyboard)

    def _ask_keyboard(self):
        import keyboard_light as KL
        now = time.monotonic()
        if self.qmk is None and now - self.asked > 10:     # (looked for again: plugged in, or allowed, since)
            self.asked = now
            self.qmk = next((d for d, ok in KL.find() if ok), None)
            if self.qmk:
                self.last["keyboard"] = KL.level(self.qmk)
        if self.qmk:
            got = KL.level(self.qmk)
            if got is None and not os.path.exists(self.qmk):
                self.qmk = None
            elif got is not None and self.last.get("keyboard") is not None and got != self.last["keyboard"]:
                self.show({"icon": "keyboard", "level": got})
            if got is not None:
                self.last["keyboard"] = got
        return True

    def _read(self, p):
        try:
            with open(os.path.join(p, "brightness")) as f:
                b = int(f.read())
            with open(os.path.join(p, "max_brightness")) as f:
                m = int(f.read())
            return round(100 * b / m) if m else None
        except (OSError, ValueError):
            return None

    def _look(self):
        for kind, p in self.places:
            now = self._read(p)
            if now is not None and self.last.get(kind) is not None and now != self.last[kind]:
                self.show({"icon": kind, "level": now})
            self.last[kind] = now
        return True


class Players:
    """Players on D-Bus (MPRIS): started, paused, stopped, or a new song."""

    def __init__(self, show):
        self.show, self.seen = show, {}
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        self.bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged", "/org/mpris/MediaPlayer2",
                                  "org.mpris.MediaPlayer2.Player", Gio.DBusSignalFlags.NONE, self._changed)

    def _changed(self, _c, sender, _path, _iface, _sig, params):
        try:
            iface, changed, _gone = params.unpack()
        except (ValueError, TypeError):
            return
        if iface != "org.mpris.MediaPlayer2.Player":
            return
        me = self.seen.setdefault(sender, {"status": None, "song": None, "length": 0, "played": 0.0, "since": None, "meta": {}})
        now = time.monotonic()
        status, meta = changed.get("PlaybackStatus"), changed.get("Metadata")
        if meta is not None:
            song = (str(meta.get("xesam:title") or ""), ", ".join(meta.get("xesam:artist") or []) if isinstance(meta.get("xesam:artist"), list) else str(meta.get("xesam:artist") or ""))
            if song != me["song"] and song[0]:
                played = me["played"] + (now - me["since"] if me["since"] else 0)
                by_itself = bool(me["length"]) and played >= me["length"] - 4
                if me["song"] is not None and (not by_itself or settings()["songs"]) and status is None:
                    self.show(self._what("song", song, meta))
                me.update(song=song, played=0.0, since=now if me["status"] == "Playing" else None, meta=meta,
                          length=(meta.get("mpris:length") or 0) / 1e6)
        if status is not None and status != me["status"]:
            if me["since"]:
                me["played"] += now - me["since"]
            me["since"] = now if status == "Playing" else None
            if me["status"] is not None or status == "Playing":
                self.show(self._what(status.lower(), me["song"] or ("", ""), me["meta"]))
            me["status"] = status

    def _what(self, kind, song, meta):
        title, artist = song
        art = str(meta.get("mpris:artUrl") or "")
        art = unquote(urlparse(art).path) if art.startswith("file://") else ""
        words = {"playing": "Playing", "paused": "Paused", "stopped": "Stopped", "song": "Next"}[kind]
        return {"icon": kind, "title": title or words, "sub": (f"{words} · {artist}" if artist else words) if title else "",
                "art": art if art and os.path.isfile(art) else None}


# ================================================================== running
def main():
    if len(sys.argv) > 2 and sys.argv[1] == "show":
        p = Pill()
        p.s["on"] = True
        p.show({"volume": {"icon": "volume", "level": 45}, "brightness": {"icon": "screen", "level": 70},
                "mute": {"icon": "volume", "title": "Muted", "sub": "Volume 45%"},
                "playing": {"icon": "playing", "title": "A song", "sub": "Playing · Someone"}}.get(sys.argv[2], {"icon": "volume", "level": 50}))
        GLib.timeout_add(int(p.s["secs"] * 1000) + 900, Gtk.main_quit)
        Gtk.main()
        return 0
    os.makedirs(RUN, exist_ok=True)
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0                                           # (one is running already)
    pill = Pill()
    Sound(pill.show)
    Light(pill.show)
    Players(pill.show)
    me, stamp = os.path.abspath(__file__), [None, None]

    def look():
        try:
            st = os.stat(SETTINGS).st_mtime
        except OSError:
            st = None
        if st != stamp[0]:
            stamp[0] = st
            pill.s = settings()
            pill.place()
        try:
            mine = os.stat(me).st_mtime
        except OSError:
            mine = None
        if stamp[1] is not None and mine is not None and mine != stamp[1]:
            lock.close()                                   # (Orb-it was updated: the new one takes over)
            os.execv(sys.executable, [sys.executable, me])
        stamp[1] = mine
        return True
    look()
    GLib.timeout_add_seconds(2, look)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
