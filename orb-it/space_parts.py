"""Controls for the settings that are more than a switch or a number (space_page puts them in place): a picture chosen from
small ones, a folder, a time, the program that does a job, something to do now, the screens laid out to drag. Each is made by a function that takes the
Control and gives (widget, show): show(value) when the value was changed elsewhere; the Control's _changed(value) when it's
changed here."""
import copy
import os
import re
import shutil
import subprocess
import tempfile

import gi
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

import parts as P
from parts import button, label
from space_page import PARTS, Control

gi.require_version("PangoCairo", "1.0")
from gi.repository import PangoCairo                       # noqa: E402

THUMB = (120, 68)


def _thumb(path, w, h):
    """The picture, filling w × h (None if it can't be read). Not on the main thread: big ones take a moment."""
    try:
        _f, pw, ph = GdkPixbuf.Pixbuf.get_file_info(path)
        k = max(w / pw, h / ph) if pw > 0 and ph > 0 else 1
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, max(w, round(pw * k)), max(h, round(ph * k)), True)
        x, y = (pb.get_width() - w) // 2, (pb.get_height() - h) // 2
        return pb.new_subpixbuf(max(0, x), max(0, y), min(w, pb.get_width()), min(h, pb.get_height()))
    except (GLib.Error, TypeError, ZeroDivisionError):
        return None


def _shell(ctl):
    """Orb-it's window."""
    return ctl.s["win"]


# ------------------------------------------------------------------ a picture, a folder, a time
def _picture(ctl):
    import pictures as PIC
    box = Gtk.Box(spacing=10)
    img = Gtk.Image()
    words = label("", "sub")
    words.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    words.set_max_width_chars(16)
    b = Gtk.Button()
    b.get_style_context().add_class("btn")
    b.get_style_context().add_class("picbtn")
    inside = Gtk.Box(spacing=8)
    inside.pack_start(img, False, False, 0)
    inside.pack_start(words, True, True, 0)
    b.add(inside)
    b.set_tooltip_text("Choose a picture")
    box.pack_start(b, False, False, 0)
    st = {"now": None}

    def show(v):
        if v == st["now"]:
            return
        st["now"] = v
        words.set_text(os.path.basename((v or "").rstrip("/")) or "Choose…")
        img.hide()
        pic = PIC.shown(v.rstrip("/")) if v else ""
        if pic:
            P.in_background(lambda: _thumb(pic, 56, 34), lambda pb: (img.set_from_pixbuf(pb), img.show())
                            if isinstance(pb, GdkPixbuf.Pixbuf) and st["now"] == v else None)

    def chose(p):
        _shell(ctl)._close_sheet()
        show(p)
        ctl._changed(p)

    def other():
        dlg = Gtk.FileChooserNative.new("A picture", _shell(ctl), Gtk.FileChooserAction.OPEN, "Use", "Cancel")
        f = Gtk.FileFilter()
        f.set_name("Pictures")
        for x in ctl.s.get("kinds") or PIC.IMAGES:
            f.add_pattern("*" + x)
            f.add_pattern("*" + x.upper())
        dlg.add_filter(f)
        near = st["now"] or ""
        if os.path.isfile(near):
            dlg.set_current_folder(os.path.dirname(near))
        p = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        dlg.destroy()
        if p:
            chose(p)

    def choose():
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_max_children_per_line(3)
        grid.set_min_children_per_line(2)
        grid.set_homogeneous(True)
        grid.set_valign(Gtk.Align.START)
        grid.set_row_spacing(8)
        grid.set_column_spacing(8)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 330)
        sc.add(grid)
        none = label("Looking…", "sub")
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        body.pack_start(none, False, False, 0)
        body.pack_start(sc, True, True, 0)
        _shell(ctl).sheet(ctl.s["name"], None, body, [button("Another file…", other)])
        sheet = _shell(ctl)._sheet

        def got(ps):
            if _shell(ctl)._sheet is not sheet:
                return
            ps = ps if isinstance(ps, list) else []
            none.set_visible(not ps)
            none.set_text("None are installed. Another file… opens one of yours.")
            left = []
            for name, pic, value in ps:
                t = Gtk.Button()
                t.get_style_context().add_class("btn")
                t.get_style_context().add_class("picbtn")
                if (st["now"] or "").rstrip("/") == value.rstrip("/"):
                    t.get_style_context().add_class("pri")
                bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                im = Gtk.Image()
                im.set_size_request(*THUMB)
                n = label(name, "sub", xalign=0.5)
                n.set_ellipsize(Pango.EllipsizeMode.END)
                n.set_max_width_chars(12)
                bx.pack_start(im, False, False, 0)
                bx.pack_start(n, False, False, 0)
                t.add(bx)
                t.set_tooltip_text(name)
                t.connect("clicked", lambda _b, v=value: chose(v))
                grid.add(t)
                left.append((im, pic))
            grid.show_all()

            def nxt():                                     # (one after the other, so the page stays quick)
                if left and _shell(ctl)._sheet is sheet:
                    im, pic = left.pop(0)
                    P.in_background(lambda: _thumb(pic, *THUMB), lambda pb: (im.set_from_pixbuf(pb) if isinstance(pb, GdkPixbuf.Pixbuf) else None, nxt()))
            nxt()
        P.in_background(lambda: PIC.there_are(st["now"] or "", ctl.s.get("kinds") or PIC.IMAGES), got)
    b.connect("clicked", lambda *_: choose())
    return box, show


def _folder(ctl):
    b = button("Choose…")
    lb = b.get_child()
    lb.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    lb.set_max_width_chars(18)

    def show(v):
        home = os.path.expanduser("~")
        b.set_label((("~" + v[len(home):]) if v.startswith(home) else v) if v else "Choose…")
        b.get_child().set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        b.get_child().set_max_width_chars(18)

    def choose(*_):
        dlg = Gtk.FileChooserNative.new("A folder of pictures", _shell(ctl), Gtk.FileChooserAction.SELECT_FOLDER, "Use", "Cancel")
        if ctl.value and os.path.isdir(ctl.value):
            dlg.set_current_folder(ctl.value)
        p = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        dlg.destroy()
        if p:
            show(p)
            ctl._changed(p)
    b.connect("clicked", choose)
    return b, show


def _typed(ctl, width, tip, read, words):
    """A box to type in, taken when you're done: read(text) gives the value, or None if it isn't one."""
    e = Gtk.Entry()
    e.set_width_chars(width)
    e.get_style_context().add_class("txt")
    e.set_tooltip_text(tip)

    def done(*_):
        t = e.get_text()
        v = ctl.value if t == words(ctl.value) else read(t.strip())
        (e.get_style_context().add_class if v is None else e.get_style_context().remove_class)("bad")
        if v is not None and v != ctl.value:
            ctl._changed(v)
        return False
    e.connect("activate", done)
    e.connect("focus-out-event", done)
    ctl.finish = done
    return e, lambda v: e.set_text(words(v)) if e.get_text() != words(v) else None


def _time(ctl):
    def read(t):
        m = re.fullmatch(r"(\d{1,2})[:.h ]?(\d\d)?\s*([ap]m?)?", t.lower())
        if not m:
            return None
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if m.group(3):
            h = h % 12 + (12 if m.group(3)[0] == "p" else 0)
        return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None
    return _typed(ctl, 6, "Such as 21:30 or 9:30 pm", read, str)


# ------------------------------------------------------------------ the program that does it, and something to do now
def _program(ctl):
    """Its name; or, when nothing does the job yet, a button that adds one (in a terminal, where your package manager asks
    for your password itself)."""
    import pkg_hint
    box = Gtk.Box(spacing=8)
    words = label("", "rowlabel")
    box.pack_start(words, False, False, 0)
    add = ctl.s.get("add") or []

    def go():
        cmd = " && ".join(pkg_hint.install_cmd(p) for p in add) if pkg_hint.manager() != "pacman" else "sudo pacman -S --needed " + " ".join(add)
        names = " and ".join(add)

        def yes():
            done = os.path.join(tempfile.mkdtemp(prefix="orbit-add-"), "done")
            if not P.in_terminal(cmd, "Add " + names, done_file=done):
                _shell(ctl).say("Orb-it found no terminal to open. Run it yourself: " + cmd, 10, error=True)
                return
            left = {"n": 900}

            def look():
                left["n"] -= 1
                if os.path.exists(done) or left["n"] <= 0:
                    shutil.rmtree(os.path.dirname(done), ignore_errors=True)
                    there = all(shutil.which(p) for p in add)
                    _shell(ctl).say(f"{names[0].upper() + names[1:]} {'are' if len(add) > 1 else 'is'} here. Choose how you want it" if there else f"{names} wasn't added", 6)
                    if ctl.s.get("again"):
                        ctl.s["again"]()
                    return False
                return True
            GLib.timeout_add(1000, look)
        _shell(ctl).confirm(f"Add {names}?", f"It's one of Hyprland's own programs. A terminal opens and runs this, which asks for your password:\n\n{cmd}", "Add it", yes)
    if add:
        box.pack_start(button("Add " + " and ".join(add), go, primary=True), False, False, 0)

    def show(v):
        words.set_text(v or "")
        words.set_visible(bool(v))
    return box, show


def _do(ctl):
    def go():
        try:
            subprocess.Popen(ctl.s["run"], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            _shell(ctl).say(str(e), 5, error=True)
    return button(ctl.s["do"], go), lambda v: None


# ------------------------------------------------------------------ the screens
TURNS = [["Upright", "none"], ["Left", "left"], ["Right", "right"], ["Upside down", "inverted"], ["Mirrored", "flipped"], ["Mirrored, left", "flipped90"],
         ["Mirrored, upside down", "flipped180"], ["Mirrored, right", "flipped270"]]


def _screens(ctl):
    import hypr_screens as M
    about = ctl.s["about"]
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    area = Gtk.DrawingArea()
    area.set_size_request(260, 230)
    area.set_can_focus(True)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
    area.set_tooltip_text("Drag a screen to where it stands. With the keyboard: arrows move the one chosen, Page Up and Page Down choose")
    outer.pack_start(area, False, False, 0)
    if hasattr(M, "scales"):                               # (the other settings there show as you change them)
        outer.pack_start(label("The screens change when you save, and go back by themselves unless you confirm.", "sub", xalign=0.5), False, False, 0)
    away = Gtk.Box(spacing=8)                              # (the ones that aren't on the map: a button each)
    outer.pack_start(away, False, False, 0)
    rows = Gtk.FlowBox()
    rows.set_selection_mode(Gtk.SelectionMode.NONE)
    rows.set_min_children_per_line(1)
    rows.set_max_children_per_line(2)
    rows.set_column_spacing(36)
    rows.set_row_spacing(6)
    rows.set_homogeneous(True)
    outer.pack_start(rows, False, False, 0)
    st = {"v": {}, "pick": None, "drag": None, "wait": 0}

    def places(only_on=True):
        return {n: (s["x"], s["y"], *M.span(about[n], s)) for n, s in st["v"].items() if s["on"] and not s["like"]}

    def put_places(at):
        for n, a in at.items():
            st["v"][n]["x"], st["v"][n]["y"] = a[0], a[1]

    def scale_of():
        at = places()
        if not at:
            return 1, 0, 0, at
        x1, y1 = max(a[0] + a[2] for a in at.values()), max(a[1] + a[3] for a in at.values())
        x0, y0 = min(a[0] for a in at.values()), min(a[1] for a in at.values())
        w, h = area.get_allocated_width(), area.get_allocated_height()
        k = min((w - 60) / max(1, x1 - x0), (h - 40) / max(1, y1 - y0), 0.16)
        return k, (w - (x1 - x0) * k) / 2 - x0 * k, (h - (y1 - y0) * k) / 2 - y0 * k, at

    def boxes():
        if st["drag"]:
            k, ox, oy = st["drag"]["frame"]
            at = places()
        else:
            k, ox, oy, at = scale_of()
        return {n: (a[0] * k + ox, a[1] * k + oy, a[2] * k, a[3] * k) for n, a in at.items()}

    def draw(_w, cr):
        ctx = area.get_style_context()
        ok, teal = ctx.lookup_color("teal")
        if not ok:
            teal = Gdk.RGBA(0.25, 0.84, 0.82, 1)
        fg = ctx.get_color(Gtk.StateFlags.NORMAL)
        bs = boxes()
        for n in sorted(bs, key=lambda n: n == st["pick"]):
            x, y, w, h = bs[n]
            x, y, w, h = x + 2, y + 2, w - 4, h - 4
            on = n == st["pick"]
            r = 6
            cr.new_sub_path()
            for cx, cy, a in ((x + w - r, y + r, -1), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2)):
                cr.arc(cx, cy, r, a * 1.5708, (a + 1) * 1.5708)
            cr.close_path()
            cr.set_source_rgba(teal.red, teal.green, teal.blue, 0.24 if on else 0.08)
            cr.fill_preserve()
            cr.set_source_rgba(*(teal.red, teal.green, teal.blue, 1) if on else (fg.red, fg.green, fg.blue, 0.35))
            cr.set_line_width(2 if on else 1)
            cr.stroke()
            s = st["v"][n]
            lay = area.create_pango_layout(n + ("\nMain" if s["main"] else ""))
            lay.set_alignment(Pango.Alignment.CENTER)
            lay.set_width(int(w * Pango.SCALE))
            lay.set_ellipsize(Pango.EllipsizeMode.END)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.95)
            cr.move_to(x, y + (h - lay.get_pixel_size()[1]) / 2)
            PangoCairo.show_layout(cr, lay)
        if area.has_focus():
            Gtk.render_focus(ctx, cr, 2, 2, area.get_allocated_width() - 4, area.get_allocated_height() - 4)
        return False
    area.connect("draw", draw)

    def at_point(x, y):
        bs = boxes()
        return next((n for n in sorted(bs, key=lambda n: n != st["pick"]) if bs[n][0] <= x <= bs[n][0] + bs[n][2] and bs[n][1] <= y <= bs[n][1] + bs[n][3]), None)

    def press(_w, ev):
        area.grab_focus()
        n = at_point(ev.x, ev.y)
        if n and ev.button == 1:
            choose(n)
            k, ox, oy, _at = scale_of()
            s = st["v"][n]
            st["drag"] = {"n": n, "x": ev.x, "y": ev.y, "from": (s["x"], s["y"]), "frame": (k, ox, oy), "moved": False}
        return True

    def move(_w, ev):
        d = st["drag"]
        if not d:
            return False
        dx, dy = (ev.x - d["x"]) / d["frame"][0], (ev.y - d["y"]) / d["frame"][0]
        if not d["moved"] and abs(ev.x - d["x"]) + abs(ev.y - d["y"]) < 4:
            return True
        d["moved"] = True
        s = st["v"][d["n"]]
        s["x"], s["y"] = round(d["from"][0] + dx), round(d["from"][1] + dy)
        area.queue_draw()
        return True

    def drop(n, was):
        at = places()
        at[n] = (*M.settle(at, n), *at[n][2:])
        put_places(M.tidy(at, n))
        area.queue_draw()
        if was != {m: (s["x"], s["y"]) for m, s in st["v"].items()}:
            tell()

    def release(_w, _ev):
        d, st["drag"] = st["drag"], None
        if d and d["moved"]:
            was = {m: (s["x"], s["y"]) for m, s in st["v"].items()}
            was[d["n"]] = d["from"]
            drop(d["n"], was)
        return True
    area.connect("button-press-event", press)
    area.connect("motion-notify-event", move)
    area.connect("button-release-event", release)

    def keys(_w, ev):
        way = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}.get(ev.keyval)
        names = list(st["v"])
        if ev.keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down) and names:
            i = names.index(st["pick"]) if st["pick"] in names else 0
            choose(names[(i + (1 if ev.keyval == Gdk.KEY_Page_Down else -1)) % len(names)])
            return True
        at = places()
        if not way or st["pick"] not in at or len(at) < 2:
            return False
        was = {m: (s["x"], s["y"]) for m, s in st["v"].items()}
        a, rest = at[st["pick"]], [r for n, r in at.items() if n != st["pick"]]
        s = st["v"][st["pick"]]                            # (to that side of all the others, in line with the first)
        s["x"] = min(r[0] for r in rest) - a[2] if way[0] < 0 else max(r[0] + r[2] for r in rest) if way[0] > 0 else rest[0][0]
        s["y"] = min(r[1] for r in rest) - a[3] if way[1] < 0 else max(r[1] + r[3] for r in rest) if way[1] > 0 else rest[0][1]
        drop(st["pick"], was)
        return True
    area.connect("key-press-event", keys)

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def grown(change, again=True):
        """A screen's size on the desktop changes: those to its right and below move along."""
        old = places()
        change()
        new = places()
        n = st["pick"]
        if n in old and n in new:
            dw, dh = new[n][2] - old[n][2], new[n][3] - old[n][3]
            for m, a in old.items():
                if m != n and m in new:
                    new[m] = (a[0] + (dw if a[0] >= old[n][0] + old[n][2] else 0), a[1] + (dh if a[1] >= old[n][1] + old[n][3] else 0), *new[m][2:])
        elif n in new:                                     # (one just switched on: to the right of the rest)
            rest = [a for m, a in new.items() if m != n]
            if rest:
                new[n] = (max(a[0] + a[2] for a in rest), rest[0][1], *new[n][2:])
        put_places(M.tidy(new, next((m for m in new if st["v"][m]["main"]), None)))
        area.queue_draw()
        if again:
            fill()
        tell()

    def scaled(v):
        """The map follows once the slider rests, and the slider isn't taken from under your hand."""
        if st["wait"]:
            GLib.source_remove(st["wait"])
        n = st["pick"]

        def now():
            st["wait"] = 0
            if st["pick"] == n:
                grown(lambda: st["v"][n].update(scale=v / 100), again=False)
            return False
        st["wait"] = GLib.timeout_add(150, now)

    def choose(n):
        if st["pick"] != n:
            st["pick"] = n
            fill()
        area.queue_draw()

    def fill():
        for bx in (rows, away):
            for ch in bx.get_children():
                bx.remove(ch)
        for m, x in st["v"].items():
            if not x["on"] or x["like"]:
                away.pack_start(button(m + (f" (same as {x['like']})" if x["on"] else " (off)"), lambda m=m: choose(m)), False, False, 0)
        away.show_all()
        n = st["pick"]
        if n not in st["v"]:
            return
        s, has, modes = st["v"][n], about[n]["has"], about[n]["modes"]
        here = next((m for m in modes if m["id"] == s["mode"]), modes[0] if modes else None)
        ons = [m for m, x in st["v"].items() if x["on"]]

        def add(name, kind, value, put, sub=None, **kw):
            c = Control({"key": name, "name": name, "kind": kind, "win": _shell(ctl), **kw}, value, put)
            r = P.row(name, sub, c.box)
            r.set_name(name)
            rows.add(r)

        def simple(k):
            def go(v):
                s[k] = v
                area.queue_draw()
                tell()
            return go

        def main(v):
            if not v:
                GLib.idle_add(lambda: (fill(), False)[1])  # (another one is made the main one, rather than none)
                return
            for x in st["v"].values():
                x["main"] = False
            s["main"] = True
            area.queue_draw()
            tell()

        def on(v):
            if not v and len(ons) < 2:
                _shell(ctl).say("One screen has to stay on", 4)
                GLib.idle_add(lambda: (fill(), False)[1])
                return

            def go():
                s["on"] = v
                if not v:
                    s["like"] = ""
                    for x in st["v"].values():
                        if x["like"] == n:
                            x["like"] = ""
                    if s["main"]:
                        s["main"] = False
                        next(x for x in st["v"].values() if x["on"])["main"] = True
            grown(go)
        head = label(" · ".join(x for x in (n, about[n].get("model"), f"{about[n]['inches']}″" if about[n]["inches"] else "") if x), "rowlabel")
        head.set_ellipsize(Pango.EllipsizeMode.END)
        rows.add(_wide(head))
        if len(st["v"]) > 1:
            if has["off"]:
                add("Switched on", "Bool", s["on"], on)
            if s["on"] and has.get("main", True):
                add("The main one", "Bool", s["main"], main, "New windows and the panel go there")
        if s["on"] and here:
            sizes = list(dict.fromkeys((m["w"], m["h"]) for m in sorted(modes, key=lambda m: (-m["w"] * m["h"], -m["w"]))))

            def size(v):
                w, h = map(int, v.split("x"))
                same = [m for m in modes if (m["w"], m["h"]) == (w, h)]
                best = min(same, key=lambda m: (abs(m["hz"] - here["hz"]) > 0.6, -m["hz"]))
                fits = M.scales(w, h) if hasattr(M, "scales") else [s["scale"]]
                grown(lambda: s.update(mode=best["id"], scale=min(fits, key=lambda x: abs(x - s["scale"]))))
            add("Resolution", "String", f"{here['w']}x{here['h']}", size, options=[[f"{w} × {h}", f"{w}x{h}"] for w, h in sizes])
            rates = sorted((m for m in modes if (m["w"], m["h"]) == (here["w"], here["h"])), key=lambda m: -m["hz"])
            add("Refresh rate", "String", s["mode"], simple("mode"), options=[[f"{m['hz']:g} Hz", m["id"]] for m in rates])
            if hasattr(M, "scales"):                       # (only those that divide the screen into whole pixels)
                fits = M.scales(here["w"], here["h"], s["scale"])
                add("Scale", "Float", min(fits, key=lambda x: abs(x - s["scale"])), lambda v: grown(lambda: s.update(scale=v)),
                    options=[[f"{x * 100:.0f}%", x] for x in fits])
            else:
                add("Scale", "Int", round(s["scale"] * 100), scaled, min=50, max=300, step=5, unit="%")
            add("Turned", "String", s["turn"], lambda v: grown(lambda: s.update(turn=v)), options=TURNS)
            if len(ons) > 1:
                add("Shows the same as", "String", s["like"], lambda v: grown(lambda: s.update(like=v)),
                    options=[["Itself", ""]] + [[m, m] for m in ons if m != n and not st["v"][m]["like"]])
            if has["vrr"]:
                add("Variable refresh", "String", s["vrr"], simple("vrr"), options=getattr(M, "VRRS", None) or
                    [["In full screen", "automatic"], ["Always", "always"], ["Never", "never"]])
            if "cm" in s:                                  # (Hyprland: HDR is one of the kinds of colour)
                def colours(v):
                    s["cm"] = v
                    if v.startswith("hdr"):
                        s["deep"] = True
                    fill()
                    tell()
                add("Colours", "String", s["cm"], colours, options=[c for c in M.COLOURS if has["hdr"] or not c[1].startswith("hdr") or c[1] == s["cm"]])
                add("10-bit colour", "Bool", s["deep"], simple("deep"), "Smoother shades, if the screen can")
                if s["cm"].startswith("hdr"):
                    add("Brightness of ordinary colours", "Int", s["sdr"], simple("sdr"), "While HDR is on", min=50, max=200, step=5, unit="%")
            elif has["hdr"]:
                add("HDR", "Bool", s["hdr"], simple("hdr"))
                add("Brightness of ordinary colours", "Int", s["sdr"], simple("sdr"), "While HDR is on", min=50, max=600, step=10, unit=" nits")
            if has.get("wide"):
                add("Wide colours", "Bool", s["wide"], simple("wide"))
            if has.get("range"):
                add("Colour range", "String", s["range"], simple("range"), options=[["By itself", "automatic"], ["Full", "full"], ["Limited", "limited"]])
        rows.show_all()

    def show(v):
        if v == st["v"]:
            return
        st["v"] = copy.deepcopy(v)
        if st["pick"] not in v:
            st["pick"] = next((n for n, s in v.items() if s["main"]), next(iter(v), None))
        fill()
        area.queue_draw()
    return outer, show


def _wide(w):
    w.set_margin_top(4)
    w.set_margin_bottom(4)
    return w


def _elsewhere(ctl):
    """Something set on another page of Orb-it: what it is now, and the way there."""
    box = Gtk.Box(spacing=10)
    words = label("", "rowlabel")
    box.pack_start(words, False, False, 0)
    box.pack_start(button("Change", lambda *_: _shell(ctl).go(ctl.s["page"])), False, False, 0)
    box.connect("map", lambda *_: words.set_text(ctl.s["read"]()))
    return box, lambda v: words.set_text(ctl.s["read"]())


PARTS.update({"Picture": _picture, "Folder": _folder, "Time": _time, "Program": _program, "Do": _do, "Elsewhere": _elsewhere, "Screens": _screens})
