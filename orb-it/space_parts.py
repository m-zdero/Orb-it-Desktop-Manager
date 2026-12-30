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


def _tiny(sign, tip, cb):
    b = button(sign, cb, cls="chipx")
    b.set_tooltip_text(tip)
    b.get_accessible().set_name(tip)
    return b


def _even(box):
    """The drop-down lists in here, all as wide as the widest."""
    same = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

    def look(w):
        if isinstance(w, Gtk.ComboBox):
            if not hasattr(w, "alone"):
                same.add_widget(w)
        elif isinstance(w, Gtk.Container):
            for ch in w.get_children():
                look(ch)
    look(box)
    box._same = same                                       # (it lasts as long as the box)
    return box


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


def _point(ctl):
    def read(t):
        m = re.fullmatch(r"(-?\d+)\s*[,x× ]\s*(-?\d+)", t)
        return f"{m.group(1)},{m.group(2)}" if m else None
    return _typed(ctl, 11, "Two numbers: " + ctl.s.get("words", "across, down"), read, lambda v: str(v).replace(",", ", "))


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


# ------------------------------------------------------------------ choosing an app
def choose_app(win, title, text, took, buttons=(), open_too=False):
    """A sheet with the apps you have, to pick one from: took({"id", "name", "path", "class", …}). open_too: those with a
    window open now come first (where they can be asked)."""
    import hypr_apps as M
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    find = Gtk.SearchEntry()
    find.set_placeholder_text("Find an app")
    find.get_style_context().add_class("txt")
    ls = Gtk.ListBox()
    ls.set_selection_mode(Gtk.SelectionMode.NONE)
    ls.get_style_context().add_class("applist")
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_size_request(-1, 300)
    sc.add(ls)
    body.pack_start(find, False, False, 0)
    body.pack_start(sc, True, True, 0)
    win.sheet(title, text, body, list(buttons))
    sheet = win._sheet

    def got(apps):
        if win._sheet is not sheet or not isinstance(apps, list):
            return
        for a in apps:
            r = Gtk.ListBoxRow()
            b = Gtk.Box(spacing=10)
            b.set_border_width(6)
            ic = Gtk.Image()
            if a["icon"].startswith("/"):
                pb = _thumb(a["icon"], 22, 22)
                if pb:
                    ic.set_from_pixbuf(pb)
            else:
                ic.set_from_icon_name(a["icon"] or "application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
                ic.set_pixel_size(22)
            b.pack_start(ic, False, False, 0)
            b.pack_start(label(a["name"], "rowlabel"), True, True, 0)
            if a.get("open"):
                b.pack_end(label("Open now", "sub"), False, False, 0)
            r.add(b)
            r.app = a
            ls.add(r)
        ls.show_all()
    ls.set_filter_func(lambda r: find.get_text().strip().lower() in (r.app["name"] + " " + r.app["id"]).lower())
    find.connect("search-changed", lambda *_: ls.invalidate_filter())

    def chose(_l, r):
        win._close_sheet()
        took(r.app)
    ls.connect("row-activated", chose)

    def enter(*_):
        r = next((r for r in ls.get_children() if r.get_child_visible()), None)
        if r is not None and find.get_text().strip():
            chose(None, r)
    find.connect("activate", enter)
    find.grab_focus()
    P.in_background((lambda: M.installed(True)) if open_too and hasattr(M, "windows") else M.installed, got)


# ------------------------------------------------------------------ rules for apps
HOW = [["Is exactly", 1], ["Contains", 2], ["Matches (regular expression)", 3]]
WHEN = [["Always", 2], ["When it opens", 3], ["As you last left it", 4]]


def _rules(ctl):
    import hypr_apps as M
    s = ctl.s
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    outer.pack_start(label(getattr(M, "SAID", "What an app's windows always do, or do when they open. The first rule that fits decides."), "sub", wrap=True), False, False, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(lines, False, False, 0)
    st = {"v": [], "open": None}
    hyprland = hasattr(M, "SAID")                          # (there the lower rule decides, and some stand in your own files)
    bottom = Gtk.Box(spacing=10)
    outer.pack_start(bottom, False, False, 0)
    bottom.pack_start(button("Add a rule", lambda: add()), False, False, 0)

    def spec(k):
        _k, name, kind, opens, kw = M.RULE[k]
        x = {"key": k, "name": name, "kind": kind, "win": _shell(ctl), "d": None, **kw}
        if kind in ("Desk", "Screen", "Scheme"):
            x["kind"] = "Int" if kind == "Screen" and not hyprland else "String"
            x["options"] = {"Desk": ([] if hyprland else [["Every workspace", ""]]) + s["desks"],
                            "Screen": [[n, n if hyprland else i] for i, n in enumerate(s["screens"])] or [["Screen 1", 0]],
                            "Scheme": s.get("schemes")}[kind]
        return x, opens

    def words(k, v):
        x, _o = spec(k)
        if x["kind"] == "Bool":
            return x["name"] if v else f"{x['name']}: no"
        if x.get("options"):
            v = next((o[0] for o in x["options"] if o[1] == v), v)
        return f"{x['name']}: {str(v).replace(',', ', ')}{x.get('unit', '')}"

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label("No rules yet.", "sub"), False, False, 0)
        for i, r in enumerate(st["v"]):
            lines.pack_start(line(i, r), False, False, 0)
        lines.show_all()

    def line(i, r):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        nm = label(r["name"], "rowlabel")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        left.pack_start(nm, False, False, 0)
        does = saying(r)
        sm = label(does, "sub")
        sm.set_ellipsize(Pango.EllipsizeMode.END)
        sm.set_tooltip_text(does)
        left.pack_start(sm, False, False, 0)
        top.pack_start(left, True, True, 0)
        is_open = st["open"] == i
        place = r.get("place", "")                         # (Hyprland: where it's written)

        def fold():
            st["open"] = None if is_open else i
            fill()
        if s.get("can_off"):
            sw = Gtk.Switch()
            sw.set_active(r["on"])
            sw.set_valign(Gtk.Align.CENTER)
            sw.set_tooltip_text("On or off")
            sw.connect("notify::active", lambda w, _p: (r.__setitem__("on", w.get_active()), tell()))
        if i and (not hyprland or place in ("block", "") and st["v"][i - 1].get("place", "") in ("block", "")):
            top.pack_start(_tiny("↑", getattr(M, "SOONER", "Sooner: it decides before the one above"), lambda: (st["v"].insert(i - 1, st["v"].pop(i)), st.__setitem__("open", None), fill(), tell())), False, False, 0)
        if place == "fixed":                               # (your config works it out: only shown)
            top.pack_start(label("Set in your config", "sub"), False, False, 0)
            box.pack_start(top, False, False, 0)
            return box
        top.pack_start(button("Done" if is_open else "Change", fold), False, False, 0)
        if s.get("can_off"):
            top.pack_start(sw, False, False, 0)

        def gone():
            st["v"].pop(i)
            st["open"] = None
            fill()
            tell()
        if r.get("can_go", True):
            top.pack_start(_tiny("×", "Remove this rule", gone), False, False, 0)
        box.pack_start(top, False, False, 0)
        if is_open:
            box.pack_start(editor(r, nm, sm), False, False, 0)
        return box

    def saying(r):
        does = " · ".join(words(k, v[0]) for k, v in r["set"].items() if k in M.RULE) or ("" if r.get("more") else "Does nothing yet")
        if r.get("more"):
            does += (" · " if does else "") + f"{r['more']} {'more' if does else 'setting' if r['more'] == 1 else 'settings'}, kept as {'it is' if r['more'] == 1 else 'they are'}"
        if r.get("only"):
            does += f" · Only when: {r['only']}"
        if hyprland and r.get("place") != "fixed" and not r["app"] and not r["title"] and not r.get("only"):
            does += " · Needs an app or a title"
        return does

    def editor(r, nm, sm):
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def resay():
            nm.set_text(r["name"])
            sm.set_text(saying(r))
            sm.set_tooltip_text(saying(r))

        def field(name, key, sub=None):
            def put(v):
                r[key] = v
                if key == "app" and v and not r["how"]:
                    r["how"] = 1
                if key == "title" and v and not r["thow"]:
                    r["thow"] = 2
                resay()
                tell()
            c = Control({"key": key, "name": name, "kind": "String", "win": _shell(ctl)}, r[key], put)
            e = c.box.get_children()[0]
            e.set_width_chars(8)
            e.set_max_width_chars(22)
            bx = Gtk.Box(spacing=8)
            how = {"app": "how", "title": "thow"}.get(key)
            if how:
                h = Control({"key": how, "name": how, "kind": "Int", "options": HOW, "win": _shell(ctl)}, r[how] or (1 if key == "app" else 2),
                            lambda v: (r.__setitem__(how, v), tell()))
                bx.pack_start(h.box, False, False, 0)
            bx.pack_start(c.box, False, False, 0)
            ed.pack_start(P.row(name, sub, bx), False, False, 0)
        field("Name", "name")
        field("App", "app")
        field("Title", "title", "Empty: any")
        sep = Gtk.Box()
        sep.get_style_context().add_class("divider")
        ed.pack_start(sep, False, False, 0)
        for k in [k for k in M.RULE if k in r["set"]]:
            x, opens = spec(k)
            bx = Gtk.Box(spacing=8)
            c = Control(x, r["set"][k][0], lambda v, k=k: (r["set"][k].__setitem__(0, v), resay(), tell()))
            if opens:
                h = Control({"key": k, "name": k, "kind": "Int", "options": WHEN, "win": _shell(ctl)}, r["set"][k][1],
                            lambda v, k=k: (r["set"][k].__setitem__(1, v), tell()))
                bx.pack_start(h.box, False, False, 0)
            bx.pack_start(c.box, False, False, 0)
            bx.pack_start(_tiny("×", "Take this out of the rule", lambda k=k: (r["set"].pop(k), fill(), tell())), False, False, 0)
            ed.pack_start(P.row(x["name"], x.get("words"), bx), False, False, 0)
        more = Gtk.ComboBoxText()
        more.append("", "Add something it does…")
        for k in s["sets"]:
            if k not in r["set"]:
                more.append(k, M.RULE[k][1])
        more.set_active_id("")

        def picked(w):
            k = w.get_active_id()
            if k:
                _k, _n, kind, opens, kw = M.RULE[k]
                first = getattr(M, "FIRSTS", {}).get(k, M.FIRST[kind] if not kw.get("options") else kw["options"][0][1])
                if k in ("acceptfocus", "closeable"):
                    first = False
                if kind == "Screen" or kind == "Desk":
                    first = spec(k)[0]["options"][-1 if kind == "Desk" and not hyprland else 0][1]
                if kind == "Point":
                    first = r.get("seen", {}).get(k) or ("0,0" if k in ("position", "move") else "1000,700")
                r["set"][k] = [first, M.APPLY if k in ("position", "size", "desktops", "screen", "maximized") else M.FORCE]
                fill()
                tell()
        more.connect("changed", picked)
        for cell in more.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        bx = Gtk.Box()
        bx.pack_start(more, False, False, 0)
        ed.pack_start(bx, False, False, 0)
        return ed

    def new(name, app, how=1, seen=None):
        at = len(st["v"]) if hyprland else 0               # (where it decides over the others)
        st["v"].insert(at, {"id": "", "name": name, "on": True, "app": app, "how": how, "title": "", "thow": 0, "set": {}, "more": 0, "seen": seen or {}})
        st["open"] = at
        fill()
        tell()

    def add():
        win = _shell(ctl)

        def point():
            win._close_sheet()
            win.say("Click the window the rule is for (Esc to stop)", 8)

            def got(w):
                if isinstance(w, Exception):
                    win.say("KWin didn't answer", 5, error=True)
                elif w:
                    app = w.get("resourceClass") or w.get("desktopFile") or ""
                    new(w.get("desktopFile") and app.split(".")[-1].capitalize() or app or "Rule", app,
                        seen={"position": f"{round(w.get('x', 0))},{round(w.get('y', 0))}", "size": f"{round(w.get('width', 0))},{round(w.get('height', 0))}"})
                win.present()
            P.in_background(M.point_at, got)
        took = lambda a: new(a["name"], a["class"] or a["id"], seen=a.get("seen"))
        if hasattr(M, "point_at"):
            choose_app(win, "A rule for which app?", "Click one of its windows, or choose it here.", took, [button("Click a window", point, primary=True)])
        else:
            choose_app(win, "A rule for which app?", "Those with a window open now come first: then Orb-it knows for sure what the app is called.", took, open_too=True)

    def show(v):
        mine = [{k: x for k, x in r.items() if k != "seen"} for r in st["v"]]
        if mine == [{k: x for k, x in r.items() if k != "seen"} for r in v]:
            return
        st["v"] = copy.deepcopy(v)
        if st["open"] is not None and st["open"] >= len(v):
            st["open"] = None
        fill()
    fill()
    return outer, show


# ------------------------------------------------------------------ programs that start by themselves
def _programs(ctl):
    import hypr_apps as M
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(lines, False, False, 0)
    st = {"v": None}

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label("None yet.", "sub"), False, False, 0)
        for i, p in enumerate(st["v"] or []):
            bx = Gtk.Box(spacing=10)
            sub = p["cmd"] if p.get("cmd") and p["cmd"] != p["name"] else None
            if not p.get("can", True):                     # (your config works it out: only shown)
                bx.pack_start(label("Set in your config", "sub"), False, False, 0)
                lines.pack_start(shown(p["name"], sub, bx), False, False, 0)
                continue
            sw = Gtk.Switch()
            sw.set_active(p["on"])
            sw.set_valign(Gtk.Align.CENTER)
            sw.connect("notify::active", lambda w, _p, p=p: (p.__setitem__("on", w.get_active()), tell()))
            bx.pack_start(sw, False, False, 0)
            bx.pack_start(_tiny("×", f"{p['name']} doesn't start by itself any more", lambda i=i: (st["v"].pop(i), fill(), tell())), False, False, 0)
            lines.pack_start(shown(p["name"], sub, bx), False, False, 0)
        lines.show_all()

    def shown(name, sub, w):
        """A row whose words stay on one line (a command can be long)."""
        r = Gtk.Box(spacing=12)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_valign(Gtk.Align.CENTER)
        for t, cls in ((name, "rowlabel"), (sub, "sub")):
            if t:
                lb = label(t, cls)
                lb.set_ellipsize(Pango.EllipsizeMode.END)
                lb.set_tooltip_text(t)
                left.pack_start(lb, False, False, 0)
        r.pack_start(left, True, True, 0)
        r.pack_end(w, False, False, 0)
        return r

    def took(a):
        p = M.starting(a)
        same = next((x for x in st["v"] if x.get("file", x.get("cmd")) == p.get("file", p.get("cmd"))), None)
        if same:
            _shell(ctl).say(f"{a['name']} already starts by itself" if same["on"] else f"{a['name']} is there, turned off", 4)
            return
        st["v"].append(p)
        fill()
        tell()

    def typed():
        """A command of your own."""
        win = _shell(ctl)
        e = Gtk.Entry()
        e.get_style_context().add_class("txt")
        e.set_placeholder_text("For example: nm-applet --indicator")

        def go(*_):
            c = " ".join(e.get_text().split())
            if c:
                win._close_sheet()
                took({"id": "", "name": c, "path": "", "cmd": c})
        e.connect("activate", go)
        win.sheet("Which command starts by itself?", "It runs each time you log in.", e, [button("Add it", go, primary=True)])
        e.grab_focus()
    bx = Gtk.Box(spacing=10)
    bx.pack_start(button("Add a program", lambda: choose_app(_shell(ctl), "Which one starts by itself?", None, took)), False, False, 0)
    bx.pack_start(button("Add a command", typed), False, False, 0)
    outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            fill()
    return outer, show


# ------------------------------------------------------------------ what the touchpad's gestures do
def _gestures(ctl):
    import hypr_moves as M
    s = ctl.s
    does = s.get("does") or M.DOES
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(label(M.SAID, "sub", wrap=True), False, False, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(lines, False, False, 0)
    st = {"v": [], "open": None}

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def said(g):
        how, what = M.words(g, does)
        two = M.clash(st["v"])
        return how, what if not two or g not in two else what + " · The same movement as another one here: change or remove one"

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label("None yet.", "sub"), False, False, 0)
        for i, g in enumerate(st["v"]):
            lines.pack_start(line(i, g), False, False, 0)
        lines.show_all()

    def line(i, g):
        if g["place"] == "fixed":                          # (only shown)
            r = Gtk.Box(spacing=10)
            r.set_tooltip_text(M.FIXED)
            r.pack_start(label(said(g)[0], "sub", wrap=True), True, True, 0)
            r.pack_end(label(f"{said(g)[1]} ({M.FIXED})" if M.MODS else said(g)[1], "sub"), False, False, 0)
            return r
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for t, cls in zip(said(g), ("rowlabel", "sub")):
            left.pack_start(label(t, cls, wrap=True), False, False, 0)
        top.pack_start(left, True, True, 0)
        box.pack_start(top, False, False, 0)
        is_open = st["open"] == i
        b = button("Done" if is_open else "Change", lambda: (st.__setitem__("open", None if is_open else i), fill()))
        b.set_valign(Gtk.Align.CENTER)
        top.pack_start(b, False, False, 0)
        if g["can_go"]:
            x = _tiny("×", "Remove this gesture", lambda: (st["v"].pop(i), st.__setitem__("open", None), fill(), tell()))
            x.set_valign(Gtk.Align.CENTER)
            top.pack_start(x, False, False, 0)
        if is_open:
            box.pack_start(_even(editor(g)), False, False, 0)
        return box

    def editor(g):
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def pick(name, key, options, kind="String"):
            def put(v):
                g[key] = v
                if key == "act":
                    g["arg"] = "2" if v == "zoom" else ""
                GLib.idle_add(lambda: (fill(), False)[1])
                tell()
            c = Control({"key": key, "name": name, "kind": kind, "options": options, "win": _shell(ctl)}, g[key], put)
            ed.pack_start(P.row(name, None, c.box), False, False, 0)
        pick("Fingers", "fingers", [[str(n), n] for n in range(M.FINGERS[0], M.FINGERS[1] + 1)], "Int")
        pick("Which way", "dir", M.DIRS)
        if M.MODS:
            pick("While holding", "mods", M.MODS)
        pick("What it does", "act", does + ([["Something of your own", "own"]] if g["act"] == "own" else []))
        if g["act"] in M.LEADS:
            def put(v):
                g["arg"] = v
                fill()
                tell()
            c = Control({"key": "arg", "name": "arg", "kind": "String", "win": _shell(ctl)}, g["arg"], put)
            ed.pack_start(P.row(M.LEADS[g["act"]], None, c.box), False, False, 0)
        return ed

    def add():
        st["v"].append(M.fresh(st["v"]))
        st["open"] = len(st["v"]) - 1
        fill()
        tell()
    bx = Gtk.Box()
    bx.pack_start(button("Add a gesture", add), False, False, 0)
    outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            st["open"] = None
            fill()
    fill()
    return outer, show


# ------------------------------------------------------------------ settings that only some have (one workspace, one device)
def _pick(win, title, text, items, took):
    """A sheet with a list to choose from: items [[in words, more about it, value]]."""
    ls = Gtk.ListBox()
    ls.set_selection_mode(Gtk.SelectionMode.NONE)
    ls.get_style_context().add_class("applist")
    for words, sub, v in items:
        r = Gtk.ListBoxRow()
        b = Gtk.Box(spacing=10)
        b.set_border_width(7)
        nm = label(words, "rowlabel")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        b.pack_start(nm, True, True, 0)
        if sub:
            b.pack_end(label(sub, "sub"), False, False, 0)
        r.add(b)
        r.v = v
        ls.add(r)
    ls.connect("row-activated", lambda _l, r: (win._close_sheet(), took(r.v)))
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_size_request(-1, min(320, 38 * max(1, len(items)) + 6))
    sc.add(ls)
    sc.show_all()
    win.sheet(title, text, sc, [])


def _each(ctl):
    E = ctl.s["each"]
    always = getattr(E, "ALWAYS", False)                   # (each has all of its settings, always)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(label(E.SAID, "sub", wrap=True), False, False, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(lines, False, False, 0)
    st = {"v": None, "open": None}

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def words(s, v):
        if s["kind"] == "Bool":
            return f"{s['name']}: {'no' if bool(v) == bool(s.get('invert')) else 'yes'}"
        if s.get("options"):
            v = next((o[0] for o in s["options"] if o[1] == v), v)
        if isinstance(v, (list, tuple)):
            v = ", ".join(f"{x:g}" for x in v)
        return f"{s['name']}: {f'{v:g}' if isinstance(v, float) else v}{s.get('unit', '')}"

    def says(i):
        if i["place"] == "off":
            return "Turned off in your config"
        does = [] if always else [words(s, i["set"][s["key"]]) for s in E.sets(i) if s["key"] in i["set"]]
        if i["more"]:
            does.append(f"{i['more']} {'more' if does else 'setting' if i['more'] == 1 else 'settings'}, kept as {'it is' if i['more'] == 1 else 'they are'}")
        return " · ".join([x for x in [E.about(i)] if x] + does) or ("" if always else "Nothing of its own yet")

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label(E.NONE, "sub"), False, False, 0)
        for n, i in enumerate(st["v"] or []):
            lines.pack_start(line(n, i), False, False, 0)
        lines.show_all()

    def line(n, i):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_valign(Gtk.Align.CENTER)
        nm, sm = label(E.title(i), "rowlabel"), label(says(i), "sub")
        for w in (nm, sm):
            w.set_ellipsize(Pango.EllipsizeMode.END)
        nm.set_tooltip_text(i["of"])
        sm.set_tooltip_text(says(i))
        left.pack_start(nm, False, False, 0)
        if says(i):
            left.pack_start(sm, False, False, 0)
        top.pack_start(left, True, True, 0)
        box.pack_start(top, False, False, 0)
        if i["place"] == "fixed":                          # (your config works it out: only shown)
            top.pack_start(label(E.FIXED, "sub"), False, False, 0)
            return box
        is_open = st["open"] == n
        if i["place"] != "off":
            b = button("Done" if is_open else "Change", lambda: (st.__setitem__("open", None if is_open else n), fill()))
            b.set_valign(Gtk.Align.CENTER)
            top.pack_start(b, False, False, 0)
        if i["can_go"]:
            x = _tiny("×", f"{E.title(i)}: nothing of its own any more", lambda: (st["v"].pop(n), st.__setitem__("open", None), fill(), tell()))
            x.set_valign(Gtk.Align.CENTER)
            top.pack_start(x, False, False, 0)
        if is_open and i["place"] != "off":
            box.pack_start(_even(editor(i, sm)), False, False, 0)
        return box

    def editor(i, sm):
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def put(k, v):
            i["set"][k] = v
            sm.set_text(says(i))
            sm.set_tooltip_text(says(i))
            tell()

        def one(s):
            k = s["key"]

            def go(v):
                no = E.ask(i, k, v, st["v"])
                if no is None:
                    put(k, v)
                    return
                GLib.idle_add(lambda: (c.show(i["set"][k]), False)[1])
                if no[0] == "no":
                    _shell(ctl).say(no[1], 6)
                else:
                    _shell(ctl).confirm(f"Turn off “{E.title(i)}”?", no[1], "Turn it off", lambda: (put(k, v), c.show(v)))
            c = Control({**s, "win": _shell(ctl)}, i["set"][k], go)
            bx = Gtk.Box(spacing=8)
            bx.pack_start(c.box, False, False, 0)
            if not always:
                bx.pack_start(_tiny("×", f"{s['name']}: as everywhere else", lambda: (i["set"].pop(k), fill(), tell())), False, False, 0)
            ed.pack_start(P.row(s["name"], s.get("sub"), bx), False, False, 0)
        mine = E.sets(i)
        for s in mine:
            if s["key"] in i["set"]:
                one(s)
        if always:
            return ed
        more = Gtk.ComboBoxText()
        more.alone = True
        more.append("", "Add a setting…")
        for s in mine:
            if s["key"] not in i["set"]:
                more.append(s["key"], s["name"])
        more.set_active_id("")

        def picked(w):
            k = w.get_active_id()
            if k:
                i["set"][k] = E.first(i, k)
                fill()
                tell()
        more.connect("changed", picked)
        bx = Gtk.Box()
        bx.pack_start(more, False, False, 0)
        ed.pack_start(bx, False, False, 0)
        return ed

    def took(of):
        n = next((n for n, i in enumerate(st["v"]) if i["of"] == of and i["place"] not in ("fixed", "off")), None)
        if n is None:
            st["v"].append(E.new(of))
            n = len(st["v"]) - 1
        st["open"] = n
        fill()
        tell()
    if not always:
        bx = Gtk.Box()
        bx.pack_start(button(E.ADD, lambda: _pick(_shell(ctl), *E.choices(), took)), False, False, 0)
        outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            if st["open"] is not None and st["open"] >= len(v):
                st["open"] = None
            fill()
    return outer, show


# ------------------------------------------------------------------ variables for apps
def _variables(ctl):
    M = ctl.s["vars"]
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(label(M.SAID, "sub", wrap=True), False, False, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(lines, False, False, 0)
    st = {"v": [], "open": None}

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def says(i):
        if i.get("hidden") or M.looks_secret(i):
            return "Hidden: it looks like a key or a password"
        return " · ".join(x for x in (i["value"] if i["value"] else "Empty", i.get("about", "")) if x)

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label("None yet.", "sub"), False, False, 0)
        for n, i in enumerate(st["v"]):
            lines.pack_start(line(n, i), False, False, 0)
        lines.show_all()

    def line(n, i):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_valign(Gtk.Align.CENTER)
        nm, sm = label(i["name"] or "A new variable", "rowlabel"), label(says(i), "sub")
        for w in (nm, sm):
            w.set_ellipsize(Pango.EllipsizeMode.END)
        sm.set_tooltip_text(says(i))
        left.pack_start(nm, False, False, 0)
        left.pack_start(sm, False, False, 0)
        bad = M.why_not(i, st["v"]) if i["place"] != "fixed" else None
        if bad:
            w = label(bad, "sub", wrap=True)
            w.get_style_context().add_class("warn")
            left.pack_start(w, False, False, 0)
        top.pack_start(left, True, True, 0)
        box.pack_start(top, False, False, 0)
        if i["place"] == "fixed":
            top.pack_start(label(getattr(M, "FIXED", "Set in your config"), "sub"), False, False, 0)
            return box
        is_open = st["open"] == n
        if not i.get("hidden"):
            b = button("Done" if is_open else "Change", lambda: (st.__setitem__("open", None if is_open else n), fill()))
            b.set_valign(Gtk.Align.CENTER)
            top.pack_start(b, False, False, 0)
        if i["can_go"]:
            x = _tiny("×", f"Take {i['name'] or 'it'} out", lambda: (st["v"].pop(n), st.__setitem__("open", None), fill(), tell()))
            x.set_valign(Gtk.Align.CENTER)
            top.pack_start(x, False, False, 0)
        if is_open and not i.get("hidden"):
            box.pack_start(editor(i), False, False, 0)
        return box

    def editor(i):
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def text(name, key, sub=None):
            def put(v):
                i[key] = v.strip() if key == "name" else v
                tell()
                GLib.idle_add(lambda: (fill(), False)[1])
            c = Control({"key": key, "name": name, "kind": "String", "win": _shell(ctl)}, i[key], put)
            e = c.box.get_children()[0]
            e.set_width_chars(22)
            if key == "value" and M.looks_secret(i):
                e.set_visibility(False)                    # (not shown on screen either)
            ed.pack_start(P.row(name, sub, c.box), False, False, 0)
        text("Name", "name")
        text("Value", "value")
        if getattr(M, "DBUS", True):
            c = Control({"key": "dbus", "name": "dbus", "kind": "Bool", "win": _shell(ctl)}, i["dbus"], lambda v: (i.__setitem__("dbus", v), tell()))
            ed.pack_start(P.row("Background services get it too", "Such as the portal that shares your screen", c.box), False, False, 0)
        return ed

    def took(name):
        sug = next((s for s in M.suggestions(st["v"]) if s[2] == name), None)
        value = next((x[1] for x in getattr(M, "SUGGEST_VALUES", ()) if x[0] == name), None)
        if value is None:
            import importlib
            value = next((x[1] for x in getattr(importlib.import_module(type(M).__module__), "SUGGEST", ()) if x[0] == name), "")
        st["v"].append({"id": "", "name": name, "value": value, "dbus": False, "place": "new", "can_go": True, "hidden": False,
                        "about": sug[1] if sug else ""})
        st["open"] = len(st["v"]) - 1
        fill()
        tell()
    bx = Gtk.Box()
    bx.pack_start(button("Add a variable", lambda: _pick(_shell(ctl), "Which variable?", "Those apps often look for, or your own.",
                                                         [["Your own…", "", ""]] + M.suggestions(st["v"]), took)), False, False, 0)
    outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            if st["open"] is not None and st["open"] >= len(v):
                st["open"] = None
            fill()
    fill()
    return outer, show


def _elsewhere(ctl):
    """Something set on another page of Orb-it: what it is now, and the way there."""
    box = Gtk.Box(spacing=10)
    words = label("", "rowlabel")
    box.pack_start(words, False, False, 0)
    box.pack_start(button("Change", lambda *_: _shell(ctl).go(ctl.s["page"])), False, False, 0)
    box.connect("map", lambda *_: words.set_text(ctl.s["read"]()))
    return box, lambda v: words.set_text(ctl.s["read"]())


PARTS.update({"Picture": _picture, "Folder": _folder, "Time": _time, "Program": _program, "Do": _do, "Elsewhere": _elsewhere, "Gestures": _gestures, "Each": _each, "Variables": _variables, "Screens": _screens, "Rules": _rules, "Point": _point, "Programs": _programs})
