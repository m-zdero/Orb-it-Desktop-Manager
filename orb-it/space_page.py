"""Orb-it's settings page for the desktop itself (Hyprspace): a list of tabs on the left, each tab's settings in cards by
what they do, and one Save. What a setting is, and trying, saving and undoing it, is the engine's job (E: hypr_space)."""
import math
import re

import gi
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, PangoCairo

import pages as PG
import parts as P
from parts import button, card, label

PARTS = {}                                         # kinds of setting with a control of their own (space_parts fills it)
NARROW = 680                                       # the page narrower than this: the tabs are a drop-down over it
SLIDER = 220                                       # more steps than this is a number box instead


def _quiet(w):
    """The wheel scrolls the page, and never a slider or a list it happens to pass over."""
    w.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)

    def on(_w, ev):
        GLib.idle_add(lambda e: (_w.get_parent() and Gtk.propagate_event(_w.get_parent(), e), False)[1], ev.copy())
        return True
    w.connect("scroll-event", on)
    return w


def _rgba(c):
    r = Gdk.RGBA()
    r.red, r.green, r.blue, r.alpha = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5, 7))
    return r


def _hex(r):
    return "#" + "".join(f"{max(0, min(255, round(x * 255))):02x}" for x in (r.red, r.green, r.blue, r.alpha))


def _step(s):
    lo, hi = s["min"], s["max"]
    if "step" in s:
        return s["step"]
    if s["kind"] != "Float":
        return 1
    span = hi - lo
    return 0.01 if span <= 2 else 0.05 if span <= 6 else 0.1 if span <= 20 else 0.5 if span <= 100 else 1


class Control:
    """The control for one setting. show(value) shows it; put(value) is called when it's changed by hand."""

    def __init__(self, s, value, put):
        self.s, self.put, self.busy = s, put, False
        self.box = Gtk.Box(spacing=8)
        self.box.set_valign(Gtk.Align.CENTER)
        self.shape = None
        self.show(value)

    def _shape(self, v):
        s, k = self.s, self.s["kind"]
        if s.get("locked"):
            return "locked"
        if k in PARTS:
            return "part"
        if s.get("options"):
            return "options"
        if k == "Bool":
            return "switch"
        if k == "Gradient":
            return "colors" + str(len(v["colors"]))
        if k == "Color":
            return "color"
        if k in ("String", "Vec2") or k == "CssGap" and not isinstance(v, (int, float)):
            return "text"
        if s.get("percent"):
            return "slider"
        if "min" not in s:
            return "slider" if k == "CssGap" else "number"
        return "slider" if (s["max"] - s["min"]) / _step(s) <= SLIDER else "number"

    def show(self, v):
        self.value = v
        shape = self._shape(v)
        if shape != self.shape:
            for ch in self.box.get_children():
                self.box.remove(ch)
            self.shape = shape
            self.busy = True
            getattr(self, "_make_" + re.sub(r"\d+$", "", shape))()
            self.busy = False
            self.box.show_all()
        self.busy = True
        self._set(v)
        self.busy = False

    def _changed(self, v):
        if not self.busy:
            self.value = v
            self.put(v)

    # ---- each kind
    def _make_locked(self):
        self.box.pack_start(label("Not offered here", "sub"), False, False, 0)
        self._set = lambda v: None

    def _make_part(self):
        """One of space_parts' own: a picture, a font, the screens."""
        w, self._set = PARTS[self.s["kind"]](self)
        self.box.pack_start(w, True, True, 0)

    def _make_switch(self):
        sw = Gtk.Switch()
        turn = bool(self.s.get("invert"))
        sw.connect("notify::active", lambda w, _: self._changed(w.get_active() != turn))
        self.box.pack_start(sw, False, False, 0)
        self._set = lambda v: sw.set_active(bool(v) != turn)

    def _make_options(self):
        cb = Gtk.ComboBoxText()
        ids = {}

        def fill(extra=None):
            cb.remove_all()
            ids.clear()
            for words, val in self.s["options"] + ([[str(extra) or "Not set", extra]] if extra is not None else []):
                ids[str(val)] = val
                cb.append(str(val), words)
        fill()
        for cell in cb.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width-chars", 15)

        def set_(v):
            v = self.s.get("same", {}).get(v, v)           # (another way to say one of them)
            if str(v) not in ids:
                fill(v)                                   # (one of your own: a Lua layout)
            cb.set_active_id(str(v))
        cb.connect("changed", lambda w: self._changed(ids[w.get_active_id()]) if w.get_active_id() in ids else None)
        self.box.pack_start(_quiet(cb), False, False, 0)
        self._set = set_

    def _make_slider(self):
        s = self.s
        pct = s.get("percent")
        lo, hi, st = (0, 80, 1) if pct else (s.get("min", 0), s.get("max", 80), _step(s) if "min" in s else 1)
        whole = pct or s["kind"] != "Float"
        adj = Gtk.Adjustment(value=lo, lower=lo, upper=hi, step_increment=st, page_increment=st * 5)
        sc = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        sc.set_draw_value(False)
        sc.set_size_request(124, -1)
        sc.set_valign(Gtk.Align.CENTER)
        words = label("", "num", xalign=1.0)
        words.set_width_chars(6)
        unit = "%" if pct else s.get("unit", "")

        def text(v):
            words.set_text((str(int(round(v))) if whole else f"{v:.3g}") + unit)

        def moved(a):
            v = lo + round((a.get_value() - lo) / st) * st
            text(v)
            if not self.busy:
                self._changed(round(1 - v / 100, 4) if pct else int(round(v)) if whole else round(v, 4))

        def set_(v):
            x = (1 - v) * 100 if pct else v
            if x > adj.get_upper():
                adj.set_upper(x)
            adj.set_value(x)
            text(x)
        adj.connect("value-changed", moved)
        self.box.pack_start(_quiet(sc), False, False, 0)
        self.box.pack_start(words, False, False, 0)
        self._set = set_

    def _make_number(self):
        s = self.s
        whole = s["kind"] != "Float"
        st = 1 if whole else 0.1 if s.get("max", 100) <= 100 else 1
        adj = Gtk.Adjustment(value=0, lower=s.get("min", 0), upper=s.get("max", 100000), step_increment=st, page_increment=st * 10)
        sp = Gtk.SpinButton(adjustment=adj, digits=0 if whole else 4 if s.get("min", 0) and s["min"] < 0.01 else 2)
        sp.set_numeric(True)
        sp.set_width_chars(5)
        sp.get_style_context().add_class("num")
        sp.connect("value-changed", lambda w: self._changed(int(round(w.get_value())) if whole else round(w.get_value(), 4)))
        u = label(s.get("unit", ""), "unit")
        self.box.pack_start(_quiet(sp), False, False, 0)
        if s.get("unit"):
            self.box.pack_start(u, False, False, 0)
        self._set = sp.set_value

    def _make_text(self):
        e = Gtk.Entry()
        e.set_width_chars(13)
        e.get_style_context().add_class("txt")
        k = self.s["kind"]
        n = {"Vec2": 2, "CssGap": 4}.get(k)
        if n:
            e.set_placeholder_text("across, down" if n == 2 else "top, right, bottom, left")
            e.set_tooltip_text("Two numbers: 16, 9" if n == 2 else "Four numbers (top, right, bottom, left), or one for all")

        def words(v):
            return str(v) if not n else ", ".join(f"{x:g}" for x in (v if isinstance(v, (list, tuple)) else [v]))

        def done(*_):
            t = e.get_text()
            if t == words(self.value):
                e.get_style_context().remove_class("bad")
                return False
            v = t
            if n:
                try:
                    v = [float(x) for x in re.split(r"[\s,x×]+", t.strip()) if x]
                    v = [int(x) if x == int(x) else x for x in v]
                    if k == "CssGap":
                        v = [int(x) for x in v]
                    if k == "CssGap" and len(v) == 1:
                        v = v[0]
                    elif len(v) != n:
                        raise ValueError
                except ValueError:
                    e.get_style_context().add_class("bad")
                    return False
            e.get_style_context().remove_class("bad")
            self._changed(v)
            return False
        e.connect("activate", done)                        # (when you're done typing, not at each letter: half a
        e.connect("focus-out-event", done)                 # keyboard layout's name isn't one)
        self.box.pack_start(e, False, False, 0)

        def set_(v):
            if e.get_text() != words(v):
                e.set_text(words(v))
        self._set = set_
        self.finish = done

    def _swatch(self, get, put):
        b = Gtk.ColorButton()
        b.set_use_alpha(not self.s.get("opaque"))
        b.set_title(self.s["name"])
        b.connect("color-set", lambda w: put(_hex(w.get_rgba())))
        b.set_valign(Gtk.Align.CENTER)
        self.box.pack_start(b, False, False, 0)
        return lambda v: b.set_rgba(_rgba(get(v)))

    def _make_color(self):
        self._set = self._swatch(lambda v: v, self._changed)

    def _make_colors(self):
        n = len(self.value["colors"])
        sets = []

        def put(i):
            def go(c):
                cs = list(self.value["colors"])
                cs[i] = c
                self._changed({**self.value, "colors": cs})
            return go
        for i in range(min(n, 4)):
            sets.append(self._swatch(lambda v, i=i: v["colors"][i], put(i)))

        def small(sign, tip, new):
            b = button(sign, lambda: (self._changed(new()), self.show(self.value)), cls="chipx")
            b.set_tooltip_text(tip)
            self.box.pack_start(b, False, False, 0)
        if n < 4:
            small("+", "Blend into another colour", lambda: {"colors": self.value["colors"] + [self.value["colors"][-1]],
                                                            "angle": self.value["angle"] or 45})
        if n > 1:
            small("×", "Take the last colour off", lambda: {**self.value, "colors": self.value["colors"][:-1]})
        self._set = lambda v: [f(v) for f in sets]


class LuaEditor(Gtk.Box):
    """The config file itself: line numbers, comments in green, Hyprspace's block shaded."""

    def __init__(self, on_typed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.on_typed, self.busy, self._soon = on_typed, False, 0
        self.view = v = Gtk.TextView()
        v.set_monospace(True)
        v.set_left_margin(12)
        v.set_top_margin(10)
        v.set_bottom_margin(10)
        v.get_style_context().add_class("luaedit")
        v.set_accepts_tab(False)                           # (Tab goes on to the next control, as everywhere)
        self.buf = b = v.get_buffer()
        self.tags = {"com": b.create_tag("com", foreground="#6fbf73"), "str": b.create_tag("str", foreground="#d9a441"),
                     "in": b.create_tag("in", paragraph_background="rgba(63,214,208,0.07)"),
                     "mark": b.create_tag("mark", paragraph_background="rgba(63,214,208,0.22)")}
        sc = self.sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.get_style_context().add_class("luabox")
        sc.add(v)
        self.pack_start(sc, True, True, 0)
        v.set_border_window_size(Gtk.TextWindowType.LEFT, 46)
        v.connect_after("draw", self._numbers)              # (over what GTK paints there)
        b.connect("changed", self._typed)
        self._undo, self._redo = [], []
        v.connect("key-press-event", self._keys)

    def _numbers(self, v, cr):
        w = v.get_window(Gtk.TextWindowType.LEFT)
        if w is None or not Gtk.cairo_should_draw_window(cr, w):
            return False
        Gtk.cairo_transform_to_window(cr, v, w)
        area = v.get_visible_rect()
        it, _top = v.get_line_at_y(area.y)
        lay = v.create_pango_layout("")
        c = v.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_source_rgba(c.red, c.green, c.blue, 0.4)
        while True:
            y, h = v.get_line_yrange(it)
            if y > area.y + area.height:
                break
            lay.set_text(str(it.get_line() + 1), -1)
            _x, wy = v.buffer_to_window_coords(Gtk.TextWindowType.LEFT, 0, y)
            cr.move_to(38 - lay.get_pixel_size()[0], wy)
            PangoCairo.show_layout(cr, lay)
            if not it.forward_line():
                break
        return False

    def text(self):
        return self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), True)

    def load(self, text):
        """Shows text, staying where you were in it."""
        if text == self.text():
            return
        at = self.buf.get_iter_at_mark(self.buf.get_insert()).get_offset()
        y = self.sc.get_vadjustment().get_value()
        self.busy = True
        self.buf.set_text(text)
        self.busy = False
        self._undo, self._redo = [], []
        self.buf.place_cursor(self.buf.get_iter_at_offset(min(at, len(text))))
        self._last = text
        self._paint()
        GLib.idle_add(lambda: (self.sc.get_vadjustment().set_value(y), False)[1])

    _last = ""

    def _typed(self, *_):
        if self.busy:
            return
        t = self.text()
        if not self._undo or len(self._undo[-1]) - len(t) not in range(-12, 13) or t[-1:] == "\n":
            self._undo.append(self._last)
            del self._undo[:-200]
        self._redo = []
        self._last = t
        if self._soon:
            GLib.source_remove(self._soon)
        self._soon = GLib.timeout_add(250, self._after)

    def _after(self):
        self._soon = 0
        self._paint()
        self.on_typed(self.text())
        return False

    def flush(self):
        """What's typed counts now, not in a moment."""
        if self._soon:
            GLib.source_remove(self._soon)
            self._after()

    def _keys(self, _v, ev):
        if not ev.state & Gdk.ModifierType.CONTROL_MASK:
            return False
        kv = Gdk.keyval_to_lower(ev.keyval)
        back = kv == Gdk.KEY_z and not ev.state & Gdk.ModifierType.SHIFT_MASK
        if not back and not (kv == Gdk.KEY_y or kv == Gdk.KEY_z):
            return False
        a, b = (self._undo, self._redo) if back else (self._redo, self._undo)
        if a:
            b.append(self.text())
            t, keep = a.pop(), (self._undo, self._redo)
            self.load(t)
            self._undo, self._redo = keep
            self.on_typed(t)
        return True

    def _paint(self):
        from hypr_lines import TOKENS
        import hypr_space as HY
        b, t = self.buf, self.text()
        b.remove_all_tags(b.get_start_iter(), b.get_end_iter())
        for m in TOKENS.finditer(t):
            b.apply_tag(self.tags["com" if m.group(0).startswith("--") else "str"],
                        b.get_iter_at_offset(m.start()), b.get_iter_at_offset(m.end()))
        x, y = HY.block_at(t)
        if x is not None:
            i, j = b.get_iter_at_offset(x), b.get_iter_at_offset(y)
            b.apply_tag(self.tags["in"], i, j)
            for at in (i, j):
                p, q = at.copy(), at.copy()
                p.set_line_offset(0)
                if not q.ends_line():
                    q.forward_to_line_end()
                b.apply_tag(self.tags["mark"], p, q)

    def line(self, n):
        it = self.buf.get_iter_at_line(max(0, n - 1))
        self.buf.place_cursor(it)
        self.view.scroll_to_iter(it, 0.1, True, 0, 0.3)
        self.view.grab_focus()


import space_parts                                 # noqa: E402,F401  (it needs what's above, and fills PARTS)
import space_moves                                 # noqa: E402,F401  (the same)


def build(win, E, icon, title, blurb, extra=None, file_tab=None, saved_in=""):
    """E: the engine. extra: {tab: (name, page builder)} for tabs that aren't settings (Shortcuts); file_tab: the config
    file's name, for typing in it."""
    pg = PG.page_box()
    st = {"was": {}, "changes": {}, "rows": {}, "built": {}, "tab": None, "adv": False, "typed": None, "seen": None, "specs": [],
          "queue": {}, "running": False, "ready": False}
    undo_b = button("Undo", lambda: undo())
    save_b = button("Save", lambda: save(), primary=True)
    head = PG.header(icon, title, blurb, [undo_b, save_b])
    pg.pack_start(head, False, False, 0)
    words = []

    def find_blurb(w):
        if isinstance(w, Gtk.Label) and w.get_style_context().has_class("blurb"):
            words.append(w)
        elif isinstance(w, Gtk.Container):
            w.forall(find_blurb)
    find_blurb(head)

    tries = getattr(E, "TRIES", True)                      # (a change shows on the desktop before it's saved)
    names = [(t, n) for t, n, _a in E.tabs()]
    order = []
    for t, n in names:
        for x, (after, xn, _b) in (extra or {}).items():
            if after == t:
                order.append((x, xn))
        order.append((t, n))
    if file_tab:
        order.append(("file", file_tab))

    # ---------------- the list on the left: search, Advanced, the tabs
    body = Gtk.Box(spacing=22)
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    side.set_size_request(196, -1)
    find = Gtk.SearchEntry()
    find.set_placeholder_text("Find settings & keys" if extra and "shortcuts" in extra else "Find a setting")
    find.set_tooltip_text("Finds settings, and shortcuts by what they do or their keys (Super+Q)" if extra and "shortcuts" in extra else None)
    find.set_width_chars(14)
    find.get_style_context().add_class("txt")
    adv = Gtk.Switch()
    adv_row = Gtk.Box(spacing=10)
    adv_row.pack_start(label("Advanced", "rowlabel"), True, True, 0)
    adv_row.pack_end(adv, False, False, 0)
    adv.set_valign(Gtk.Align.CENTER)
    adv_row.set_tooltip_text("Show every setting, not only the everyday ones")
    tools = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    tools.set_margin_bottom(10)
    tools.pack_start(find, False, False, 0)
    tools.pack_start(adv_row, False, False, 0)
    adv_row.set_margin_start(12)
    adv_row.set_margin_end(12)
    side.pack_start(tools, False, False, 0)
    btns = {}
    for t, n in order:
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.get_style_context().add_class("navbtn")
        lb = label(n)
        if t == "file":
            lb.get_style_context().add_class("filename")
        b.add(lb)
        b.connect("clicked", lambda _b, t=t: go(t))
        b.into = lambda: outer
        side.pack_start(b, False, False, 0)
        btns[t] = b
    pick = Gtk.ComboBoxText()                              # (instead of the list, in a narrow window)
    for t, n in order:
        pick.append(t, n)
    pick.set_no_show_all(True)

    right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    right.set_margin_end(6)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroll.set_vexpand(True)
    scroll.add(right)
    whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)      # (the file has its own scrolling)
    left = Gtk.ScrolledWindow()                            # (a short window: the list scrolls by itself)
    left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    left.set_propagate_natural_height(True)
    left.add(side)
    body.pack_start(left, False, False, 0)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    outer.pack_start(pick, False, False, 0)
    outer.pack_start(scroll, True, True, 0)
    outer.pack_start(whole, True, True, 0)
    body.pack_start(outer, True, True, 0)
    note = label("", "sub", wrap=True)
    pg.pack_start(note, False, False, 0)
    pg.pack_start(body, True, True, 0)
    whole.set_no_show_all(True)
    note.set_no_show_all(True)

    found = PG.Masonry()
    nothing = label("No setting matches that. Try another word.", "sub")
    right.pack_start(found, False, False, 0)
    right.pack_start(nothing, False, False, 0)
    for w in (found, nothing):
        w.show_all()
        w.set_no_show_all(True)
        w.hide()

    # ---------------- values
    def value(k):
        return st["changes"].get(k, st["was"].get(k))

    def dirty():
        return bool(st["changes"]) or st["typed"] is not None and st["typed"] != st["seen"]

    def bar(say=None):
        n = len(st["changes"])
        d = dirty()
        undo_b.set_sensitive(d)
        save_b.set_sensitive(d)
        for w in words:
            w.set_text(say or (f"{n} change{'' if n == 1 else 's'} {'on trial' if tries and set(st['changes']) - (set(getattr(E, 'WHOLE', ())) - set(getattr(E, 'LIVE', ()))) else 'to save'}" if n else
                               f"{file_tab} is edited. Save to keep it" if d else blurb))
            c = w.get_style_context()
            (c.add_class if d else c.remove_class)("trial")

    def show(k):
        for c in st["rows"].get(k, []):
            c.show(value(k))

    def show_all():
        for k in list(st["rows"]):
            show(k)
        groups_shown()

    def put(s, v):
        k = s["key"]
        if s.get("ask") and v and not value(k):
            def yes():
                take(k, v)
            GLib.idle_add(lambda: (show(k), False)[1])
            win.confirm(f"Turn on “{s['name']}”?", s["ask"], "Turn it on", yes)
            return
        take(k, v)

    def take(k, v):
        if E.same(v, st["was"].get(k)):
            st["changes"].pop(k, None)
        else:
            st["changes"][k] = v
        if st["typed"] is not None:                       # (the file is being typed in too: the change goes into it)
            new, _w = E.plan({k: v}, st["typed"])
            st["typed"] = new.get(E.main_file(), st["typed"])
        show(k)
        groups_shown()
        bar()
        st["queue"][k] = v
        pump()

    def pump():
        """What was changed, tried on the desktop: one after the other, the newest of each."""
        if st["running"] or not st["queue"]:
            return
        now, st["queue"] = st["queue"], {}
        st["running"] = True

        def done(r):
            st["running"] = False
            ok, why = r if not isinstance(r, Exception) else (False, str(r))
            if not ok:
                win.say(why or "That didn't work", 6, error=True)
                for k in now:
                    if k not in st["queue"]:
                        st["changes"].pop(k, None)
                        if st["was"].get(k) is not None:
                            st["queue"][k] = st["was"][k]
                        if st["typed"] is not None:
                            st["typed"] = E.plan({k: st["was"][k]}, st["typed"])[0].get(E.main_file(), st["typed"])
                        show(k)
                bar()
                if set(st["queue"]) == set(now) and all(E.same(v, st["was"].get(k)) for k, v in now.items()):
                    st["queue"] = {}                       # (even what it was isn't taken: leave it)
            GLib.timeout_add(40, lambda: (pump(), False)[1])
        P.in_background(lambda: E.try_out(now), done)

    def undo():
        back = {k: st["was"][k] for k in st["changes"] if k in st["was"]}
        st["changes"], st["typed"] = {}, None
        st["queue"].update(back)
        show_all()
        bar()
        if st["tab"] == "file":
            show_file()
        pump()

    def save(over=False):
        finish_typing()
        if not dirty():
            return
        if any(not c.box.get_sensitive() for cs in st["rows"].values() for c in cs):
            return
        undo_b.set_sensitive(False)
        save_b.set_sensitive(False)
        for w in words:
            w.set_text("Saving…")
        changes, typed = dict(st["changes"]), st["typed"]
        args = (changes, typed, None if over else st["seen"]) if file_tab else (changes,)

        def done(r):
            ok, said = r if not isinstance(r, Exception) else (False, str(r))
            if said == "changed":
                bar()
                win.confirm(f"{file_tab} was changed by something else", "It isn't what it was when you started typing here. "
                            "Saving puts what's on this page in its place; the file as it is now goes in your backups.",
                            "Save mine", lambda: save(True))
                return
            if not ok:
                bar()
                win.say(said, 10, error=True)
                m = re.search(r"line (\d+):|\.lua:(\d+):", said)
                if m and st["tab"] == "file" and st.get("editor"):
                    st["editor"].line(int(m.group(1) or m.group(2)))
                return
            for k, v in changes.items():
                if E.spec(k).get("restart"):
                    said += ". Some of it starts at your next login"
                    break
            win.say(said, 6)
            kept = getattr(E, "KEEP", None)
            if kept in changes and st["was"].get(kept) is not None:
                ask_keep(st["was"][kept])
            st["changes"], st["typed"] = {}, None
            load()
        P.in_background(lambda: E.save(*args), done)

    def ask_keep(was, secs=15):
        """The screens changed: if nobody says they're fine, they go back (the picture may be gone)."""
        left = {"n": secs, "done": False}

        if hasattr(E, "asking"):
            E.asking(secs)

        def keep():
            left["done"] = True
            if hasattr(E, "kept"):
                E.kept()
            win._close_sheet()
        ok = button("Keep them", keep, primary=True)
        words = label("", "sheettext", wrap=True)
        win.sheet("Keep the screens like this?", None, words, [ok], close="Put them back")
        mine = win._sheet

        def back():
            left["done"] = True
            if win.handler_is_connected(gone):
                win.disconnect(gone)

            def went(r):
                win.say(f"The screens didn't go back: {r}" if r else "The screens are as they were", 6, error=bool(r))
                load()
            P.in_background(lambda: E.put_back(was), went)

        def tick():
            if left["done"]:
                if win.handler_is_connected(gone):
                    win.disconnect(gone)
                return False
            if win._sheet is not mine or left["n"] <= 0:
                if win._sheet is mine:
                    win._close_sheet()
                back()
                return False
            n = left["n"]
            words.set_text(f"If you don't answer, they go back to how they were in {n} second{'' if n == 1 else 's'}.")
            left["n"] -= 1
            return True

        def closed(*_):                                    # (Orb-it itself closed: nobody can say they're fine any more)
            if not left["done"]:
                left["done"] = True
                E.put_back(was)
        gone = win.connect("destroy", closed)
        tick()
        GLib.timeout_add(1000, tick)

    def finish_typing():
        if st.get("editor") is not None and st["tab"] == "file":
            st["editor"].flush()
        f = win.get_focus()
        for cs in st["rows"].values():
            for c in cs:
                if hasattr(c, "finish") and f is not None and f.is_ancestor(c.box):
                    c.finish()

    # ---------------- rows and cards
    def line(s, more):
        sub = s.get("sub", "")
        if s.get("restart") and "login" not in sub and "restart" not in sub.lower():
            sub = (sub + ". " if sub else "") + "Starts at your next login"
        if s.get("wide") and find.get_text().strip():       # (found by its name: a way to it, not a second one)
            r = P.row(s["name"], sub or None, button("Go to it", lambda: go(s["tab"])))
            r.adv, r.ctl, r.key = more, None, s["key"]
            return r
        c = Control({**s, "win": win, "again": load}, value(s["key"]), lambda v, s=s: put(s, v))
        st["rows"].setdefault(s["key"], []).append(c)
        if s.get("wide") or s.get("bare"):
            c.box.set_valign(Gtk.Align.FILL)
            c.box.adv, c.box.ctl, c.box.key = more, c, s["key"]
            return c.box
        r = P.row(s["name"], sub or None, c.box)
        r.set_tooltip_text(s["key"])
        r.adv = more
        r.ctl = c
        r.key = s["key"]
        return r

    def fill(tab):
        """A tab's cards, made the first time it's opened."""
        cards = PG.Masonry()
        top = []                                           # (cards as wide as the page, over the others)
        for g in E.groups(tab):
            mine = [s for s in st["specs"] if s["tab"] == tab and s["group"] == g]
            mine.sort(key=lambda s: bool(s.get("bare")))       # (a list goes under the switches beside it)
            if not mine:
                continue
            day = [s for s in mine if s.get("everyday")]
            more = [s for s in mine if not s.get("everyday")]
            box = card(g)
            box.set_spacing(8)
            for s in day:
                box.pack_start(line(s, False), False, False, 0)
            if day and more:
                sep = Gtk.Box()
                sep.get_style_context().add_class("divider")
                sep.adv = True
                box.pack_start(sep, False, False, 0)
            for s in more:
                box.pack_start(line(s, True), False, False, 0)
            box.group, box.only_adv = g, not day
            box.show_all()
            for ch in box.get_children():
                if getattr(ch, "adv", False):
                    ch.set_no_show_all(True)
            if any(s.get("wide") for s in mine):
                top.append(box)
            else:
                cards.add(box)
        cards.show_all()
        if top:
            whole_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
            for box in top:
                whole_tab.pack_start(box, False, False, 0)
            whole_tab.pack_start(cards, False, False, 0)
            whole_tab.show()
            whole_tab.cards = top + cards.get_children()
            cards = whole_tab
        cards.set_no_show_all(True)
        right.pack_start(cards, False, False, 0)
        return cards

    def groups_shown():
        """The advanced ones, or not; and without them, only the layout in use has its settings showing."""
        a = st["adv"]
        idle = getattr(E, "hidden", None)
        for t, w in st["built"].items():
            if t in (extra or {}):
                continue
            for box in getattr(w, "cards", None) or w.get_children():
                n = 0
                for ch in box.get_children():
                    k = getattr(ch, "key", None)
                    if k is None:
                        continue
                    on = (a or not ch.adv) and not (idle and E.spec(k) and idle(E.spec(k), value))
                    ch.set_visible(on)
                    n += on
                for ch in box.get_children():              # (the line between everyday and advanced)
                    if not hasattr(ch, "key") and getattr(ch, "adv", False):
                        ch.set_visible(a)
                box.set_visible(bool(n) and (a or not box.only_adv and E.shown(t, box.group, value)))

    def go(tab):
        if st["tab"] == "file" and tab != "file" and st.get("editor") is not None:
            st["editor"].flush()
        st["tab"] = tab
        if find.get_text():
            st["quiet"] = True
            find.set_text("")
            st["quiet"] = False
        for t, b in btns.items():
            c = b.get_style_context()
            (c.add_class if t == tab else c.remove_class)("on")
        if pick.get_active_id() != tab:
            pick.set_active_id(tab)
        show_tab()

    def show_tab():
        tab = st["tab"]
        searching = bool(find.get_text().strip())
        if tab not in st["built"] and tab != "file" and not searching:
            if tab in (extra or {}):
                build_extra(tab)
            elif st["ready"]:
                st["built"][tab] = fill(tab)
                groups_shown()
        for t, w in st["built"].items():
            w.set_visible(t == tab and not searching)
        found.set_visible(searching)
        nothing.set_visible(searching and not found.get_children())
        is_file = tab == "file" and not searching
        whole.set_visible(is_file)
        scroll.set_visible(not is_file)
        adv_row.set_opacity(1 if not searching and tab not in ("file", *(extra or {})) else 0.4)
        adv_row.set_sensitive(not searching and tab not in ("file", *(extra or {})))
        if is_file:
            show_file()
        GLib.idle_add(lambda: (scroll.get_vadjustment().set_value(0), False)[1])

    def build_extra(tab):
        """A tab that isn't settings (Shortcuts): made once. It can be searched from the box on the left (its found(words)
        gives cards of what fits), and says when what it lists has changed (changed()), so what was found is found again."""
        st["built"][tab] = w = extra[tab][2](win)
        right.pack_start(w, False, False, 0)
        w.show_all()
        w.set_no_show_all(True)
        w.set_visible(False)
        w.changed = lambda: search() if find.get_text().strip() else None
        return w

    def search(*_):
        if st.get("quiet"):
            return
        for box in found.get_children():
            for ch in box.get_children():
                k = getattr(ch, "key", None)
                if k and ch.ctl in st["rows"].get(k, []):
                    st["rows"][k].remove(ch.ctl)
            found.remove(box)
        q = find.get_text().lower().split()
        n = 0
        for t, tn in names if q and st["ready"] else []:
            for g in E.groups(t):
                hits = [s for s in st["specs"] if s["tab"] == t and s["group"] == g and
                        all(x in f"{s['name']} {s.get('sub', '')} {g} {tn} {s['key']}".lower() for x in q) and
                        not (hasattr(E, "hidden") and E.hidden(s, value))]
                if not hits or n > 60:
                    continue
                box = card(f"{tn} · {g}")
                box.set_spacing(8)
                for s in hits[:25]:
                    n += 1
                    box.pack_start(line(s, False), False, False, 0)
                box.show_all()
                found.add(box)
        for t in (extra or {}) if q else ():                  # (what fits on a tab that isn't settings: its shortcuts)
            w = st["built"].get(t) or build_extra(t)
            for box in (w.found(q) if hasattr(w, "found") else []):
                box.show_all()
                found.add(box)
        show_tab()

    # ---------------- the file
    def show_file():
        if st.get("editor") is None:
            whole.pack_start(label(f"Type in the file as usual. What you change on the other tabs shows here, and the other way "
                                   f"round. Save checks it with {E.WHO} first.", "sub", wrap=True), False, False, 0)
            st["editor"] = LuaEditor(typed)
            whole.pack_start(st["editor"], True, True, 0)
            for ch in whole.get_children():
                ch.show_all()
        try:
            if st["seen"] is None or st["typed"] is None and not st["changes"]:
                st["seen"] = E.main_text()
            t = st["typed"]
            if t is None:
                t = E.plan(st["changes"])[0].get(E.main_file(), st["seen"]) if st["changes"] else st["seen"]
        except OSError as e:
            win.say(f"Orb-it can't read {file_tab}: {e.strerror}", 6, error=True)
            return
        st["editor"].load(t)

    def typed(t):
        """The file, as typed: its values show on the other tabs."""
        st["typed"] = t
        try:
            old, new = E.in_main(st["seen"]), E.in_main(t)
        except Exception:                                  # (half typed: the next letter may make sense of it)
            bar()
            return
        for k in {*old, *new}:
            if k in new and k in st["was"] and not (k in old and E.same(old[k], new[k])):
                if E.same(new[k], st["was"][k]):
                    st["changes"].pop(k, None)
                else:
                    st["changes"][k] = new[k]
            elif k in st["changes"]:
                st["changes"].pop(k)
            show(k)
        groups_shown()
        bar()

    # ---------------- reading it all
    def load(first=False):
        def got(r):
            if isinstance(r, Exception):
                win.say(f"{title}: {r}", 6, error=True)
                return
            why, specs, v = r
            note.set_text(why or "")
            note.set_visible(bool(why))
            if why:
                bar()
                return
            again = specs != st["specs"]
            st["specs"], st["was"], st["ready"] = specs, v, True
            if again:
                for t in [t for t in st["built"] if t not in (extra or {})]:
                    right.remove(st["built"].pop(t))
                st["rows"] = {}
            for k in [k for k, x in st["changes"].items() if k not in v or E.same(x, v[k]) and st["typed"] is None]:
                st["changes"].pop(k)
            if st["typed"] is None:
                st["seen"] = None
            show_all()
            bar()
            show_tab()

        def look():
            why = E.why_not()
            return (why, [], {}) if why else (None, *E.settings())
        P.in_background(look, got)

    adv.set_active(bool(E.remembered("advanced")))
    st["adv"] = adv.get_active()

    def adv_now(w, _):
        st["adv"] = w.get_active()
        E.remember("advanced", st["adv"])
        groups_shown()
    adv.connect("notify::active", adv_now)
    find.connect("search-changed", search)
    pick.connect("changed", lambda w: go(w.get_active_id()) if w.get_active_id() and w.get_active_id() != st["tab"] else None)

    def fit(_w, a):
        thin = a.width < NARROW
        if thin == st.get("thin"):
            return
        st["thin"] = thin

        def turn():
            for b in btns.values():
                b.set_visible(not thin)
            pick.set_visible(thin)
            body.set_orientation(Gtk.Orientation.VERTICAL if thin else Gtk.Orientation.HORIZONTAL)
            body.set_spacing(10 if thin else 22)
            left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER if thin else Gtk.PolicyType.AUTOMATIC)
            tools.set_orientation(Gtk.Orientation.HORIZONTAL if thin else Gtk.Orientation.VERTICAL)
            tools.set_margin_bottom(0 if thin else 10)
            tools.child_set_property(find, "expand", thin)
            tools.child_set_property(find, "fill", True)
            return False
        GLib.idle_add(turn)
    pg.connect("size-allocate", fit)

    # it was changed elsewhere (you edited the file, a theme came in): read again, unless you're in the middle of something
    def elsewhere():
        try:
            mon = Gio.File.new_for_path(E.main_file()).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error:
            return
        wait = {"id": 0}

        def soon(*_):
            if wait["id"]:
                GLib.source_remove(wait["id"])

            def now():
                wait["id"] = 0
                if not dirty() and not st["running"] and save_b.get_sensitive() is False:
                    load()
                return False
            wait["id"] = GLib.timeout_add(1200, now)
        mon.connect("changed", soon)
        pg._watch = mon
    if file_tab:
        elsewhere()

    # a screen plugged in or out, or changed by something else: the same
    plug = {"id": 0}

    def screens_changed(*_):
        def now():
            plug["id"] = 0
            if st["ready"] and not dirty() and not st["running"]:
                load()
            return False
        if plug["id"]:
            GLib.source_remove(plug["id"])
        plug["id"] = GLib.timeout_add(1500, now)
    if getattr(E, "KEEP", None):
        scr = win.get_screen()
        hid = scr.connect("monitors-changed", screens_changed)
        win.connect("destroy", lambda *_: scr.disconnect(hid))

    def closing(*_):
        """Orb-it closes with changes still on trial: they weren't saved, so the desktop goes back."""
        back = {k: st["was"][k] for k in st["changes"] if k in st["was"]}
        if back:
            st["changes"] = {}
            E.try_out(back)
    win.connect("destroy", closing)
    pg.space = {"go": go, "st": st, "put": put, "save": save, "undo": undo, "find": find, "adv": adv, "load": load, "typed": typed}
    bar()
    go(order[0][0])
    load(True)
    return pg
