"""Controls for the settings that are more than a switch or a number (space_page puts them in place): a picture chosen from
small ones, a folder, a time, the program that does a job, something to do now. Each is made by a function that takes the
Control and gives (widget, show): show(value) when the value was changed elsewhere; the Control's _changed(value) when it's
changed here."""
import os
import re
import shutil
import subprocess
import tempfile

from gi.repository import GdkPixbuf, GLib, Gtk, Pango

import parts as P
from parts import button, label
from space_page import PARTS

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


def _elsewhere(ctl):
    """Something set on another page of Orb-it: what it is now, and the way there."""
    box = Gtk.Box(spacing=10)
    words = label("", "rowlabel")
    box.pack_start(words, False, False, 0)
    box.pack_start(button("Change", lambda *_: _shell(ctl).go(ctl.s["page"])), False, False, 0)
    box.connect("map", lambda *_: words.set_text(ctl.s["read"]()))
    return box, lambda v: words.set_text(ctl.s["read"]())


PARTS.update({"Picture": _picture, "Folder": _folder, "Time": _time, "Program": _program, "Do": _do, "Elsewhere": _elsewhere})
