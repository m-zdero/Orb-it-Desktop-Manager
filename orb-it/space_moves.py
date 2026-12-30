"""Each animation, for Orb-it's Hyprspace page: how long it takes, how it moves (with a picture of it, to shape by hand) and
how it looks. The same idea as space_parts' controls."""
import copy
import math
import re
import time

from gi.repository import Gdk, GLib, Gtk, Pango

import parts as P
from parts import button, label
from space_page import PARTS, Control
from space_parts import _even

SIZE = (210, 170)


def _at(c, t):
    """Where a curve is at t (0 to 1)."""
    if c["type"] == "spring":                              # (its first second)
        m, k, d = c["mass"], c["stiffness"], c["damping"]
        w0, z = math.sqrt(k / m), d / (2 * math.sqrt(k * m))
        if z < 0.999:
            wd = w0 * math.sqrt(1 - z * z)
            return 1 - math.exp(-z * w0 * t) * (math.cos(wd * t) + z * w0 / wd * math.sin(wd * t))
        return 1 - math.exp(-w0 * t) * (1 + w0 * t)
    x1, y1, x2, y2 = c["points"]
    a, b = 0.0, 1.0
    for _ in range(24):
        u = (a + b) / 2
        x = 3 * (1 - u) ** 2 * u * x1 + 3 * (1 - u) * u * u * x2 + u ** 3
        a, b = (u, b) if x < t else (a, u)
    return 3 * (1 - u) ** 2 * u * y1 + 3 * (1 - u) * u * u * y2 + u ** 3


def _picture(curve, ms, shaped):
    """The curve drawn, a dot that moves as it says, and its two handles to drag (shaped(points) when let go)."""
    area = Gtk.DrawingArea()
    area.set_size_request(*SIZE)
    area.set_can_focus(False)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
    spring = curve["type"] == "spring"
    area.set_tooltip_text("How it moves, from start (bottom left) to end" + ("" if spring else ". Drag the two round handles to shape it"))
    st = {"c": copy.deepcopy(curve), "ms": 1000 if spring else ms, "drag": None, "from": time.monotonic()}
    left, right, top, bottom = 14, SIZE[0] - 40, 34, SIZE[1] - 30

    def px(x, y):
        return left + x * (right - left), bottom - y * (bottom - top)

    def draw(w, cr):
        c = w.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        faint = lambda a: cr.set_source_rgba(c.red, c.green, c.blue, a)
        ok, teal = w.get_style_context().lookup_color("teal")
        cr.set_line_width(1)
        faint(0.18)
        for y in (0, 1):
            cr.move_to(*px(0, y))
            cr.line_to(*px(1, y))
        cr.stroke()
        cr.set_source_rgba(teal.red, teal.green, teal.blue, 1) if ok else faint(1)
        cr.set_line_width(2)
        for i in range(61):
            cr.line_to(*px(i / 60, _at(st["c"], i / 60)))
        cr.stroke()
        gone = (time.monotonic() - st["from"]) * 1000 % (st["ms"] + 900)
        x, y = px(1, _at(st["c"], min(1, gone / st["ms"])))
        cr.arc(x + 20, y, 6, 0, 7)
        cr.fill()
        if not spring:
            p = st["c"]["points"]
            for (a, b), (x, y) in (((0, 0), p[:2]), ((1, 1), p[2:])):
                faint(0.45)
                cr.set_line_width(1)
                cr.move_to(*px(a, b))
                cr.line_to(*px(x, y))
                cr.stroke()
                faint(0.9)
                cr.arc(*px(x, y), 5, 0, 7)
                cr.fill()
        return False

    def press(_w, ev):
        if spring or ev.button != 1:
            return False
        p = st["c"]["points"]
        near = [math.dist(px(*p[i:i + 2]), (ev.x, ev.y)) for i in (0, 2)]
        if min(near) < 22:
            st["drag"] = near.index(min(near)) * 2
        return True

    def move(_w, ev):
        if st["drag"] is not None:
            x, y = (ev.x - left) / (right - left), (bottom - ev.y) / (bottom - top)
            st["c"]["points"][st["drag"]:st["drag"] + 2] = [round(min(1, max(0, x)), 2), round(min(1.2, max(-0.17, y)), 2)]
            area.queue_draw()
        return False

    def release(_w, _ev):
        if st["drag"] is not None:
            st["drag"] = None
            if st["c"] != curve:
                shaped(list(st["c"]["points"]))
        return False
    area.connect("draw", draw)
    area.connect("button-press-event", press)
    area.connect("motion-notify-event", move)
    area.connect("button-release-event", release)
    area.add_tick_callback(lambda w, _c: (w.queue_draw(), True)[1])

    def set_(c, ms_):
        st.update(c=copy.deepcopy(c), ms=1000 if spring else ms_)
    area.set_ = set_
    return area


def _animations(ctl):
    import hypr_moves as M
    s = ctl.s
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    head = Gtk.Box(spacing=8)
    head.pack_start(label("Each change is tried on the desktop as you make it. Open a window or change workspace to see it.", "sub", wrap=True), True, True, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(head, False, False, 0)
    outer.pack_start(lines, False, False, 0)
    st = {"v": {}, "open": None, "all": False, "says": {}, "before": {}}

    def curve(name):
        return st["v"]["curves"].get(name) or s["known"].get(name) or M.KNOWN.get(name) or M.USUAL["default"]

    def curves(a):
        out = M.choices(s["known"])
        if a["curve"].startswith(M.OWN):
            out.append(["Shaped by hand", a["curve"], False])
        elif a["curve"] not in [o[1] for o in out]:
            out.append([a["curve"], a["curve"], a["spring"]])
        return out

    def tell():
        M.settle(st["v"])
        for n, f in st["says"].items():
            f(says(n))
        ctl._changed(copy.deepcopy(st["v"]))

    def says(n):
        a = st["v"][n]
        up = M.NODE[n][2]
        as_ = "" if a["own"] else f"As “{M.NODE[up][1]}” · "
        if not a["on"]:
            return as_ + "Off"
        words = next((o[0] for o in curves(a) if o[1] == a["curve"]), a["curve"])
        style, pc = M._style(n, a["style"])
        look = next((o[0] for o in M.looks(n) if o[1] == style), style)
        return as_ + " · ".join(x for x in ("" if a["spring"] else f"{round(a['ms'] / 1000, 2):g} s", words, look + ("" if pc is None else f" {'to' if n.endswith('Out') else 'from'} {pc}%" if style == "popin" else f" {pc}%")) if x)

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        st["says"] = {}
        for n, _w, _up, day, _st in M.TREE:
            # (one that goes its own way shows, or changing the one above it would seem to do nothing)
            if n in st["v"] and (day or st["all"] or st["open"] == n or st["v"][n]["own"] and _up in ("workspaces", "specialWorkspace", "layers")):
                lines.pack_start(line(n), False, False, 0)
        lines.show_all()

    def line(n):
        a = st["v"][n]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        nm = label(M._whole(n), "rowlabel")                # (with what it belongs to: "Windows: opening")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        words.pack_start(nm, False, False, 0)
        sm = label(says(n), "sub")
        sm.set_ellipsize(Pango.EllipsizeMode.END)
        st["says"][n] = sm.set_text
        words.pack_start(sm, False, False, 0)
        top.pack_start(words, True, True, 0)
        is_open = st["open"] == n
        b = button("Done" if is_open else "Change", lambda: (st.__setitem__("open", None if is_open else n), fill()))
        b.set_valign(Gtk.Align.CENTER)
        b.get_accessible().set_name(f"{b.get_label()}: {M._whole(n)}")
        top.pack_start(b, False, False, 0)
        sw = Gtk.Switch()
        sw.set_active(a["on"])
        sw.set_valign(Gtk.Align.CENTER)
        sw.set_tooltip_text(f"{M._whole(n)}: on or off")

        def turn(w, _p):
            st["v"][n] = M.turned_on(st["v"], n) if w.get_active() else {**st["v"][n], "own": True, "on": False, "ms": 100, "curve": "default", "spring": False, "style": ""}
            was = st["before"].get(n)
            if w.get_active() and was:                     # (off and on again: as it was)
                st["v"][n] = was
            elif not w.get_active():
                st["before"][n] = a
            tell()
            fill()
        sw.connect("notify::active", turn)
        top.pack_start(sw, False, False, 0)
        box.pack_start(top, False, False, 0)
        if is_open:
            box.pack_start(_even(editor(n)), False, False, 0)
        return box

    def editor(n):
        a = st["v"][n]
        ed = Gtk.Box(spacing=26)
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ed.pack_start(rows, True, True, 0)

        def put(name, spec, value, took, again=False):
            def go(v):
                took(v)
                tell()
                if again:
                    fill()
            c = Control({"key": name, "name": name, "win": s["win"], **spec}, value, go)
            rows.pack_start(P.row(name, spec.get("sub"), c.box), False, False, 0)
        up = M.NODE[n][2]
        if n not in M.ALONE and n not in s["stuck"]:
            put("It goes", {"kind": "Bool", "options": [[f"As “{M.NODE[up][1]}” does", False], ["Its own way", True]]}, a["own"],
                lambda v: a.__setitem__("own", v), True)
        free = [x for x in M.under(st["v"], n) if x not in s["stuck"]]
        if free:
            def follow():
                for x in free:
                    st["v"][x]["own"] = False
                tell()
                fill()
            says_ = f"{len(free)} below go their own way" if len(free) > 1 else f"“{M.NODE[free[0]][1]}” goes its own way"
            rows.pack_start(P.row(says_, "So this doesn't change them.", button("Make them follow" if len(free) > 1 else "Make it follow", follow)), False, False, 0)
        if not a["own"] or not a["on"]:
            if not a["on"] and a["own"]:
                rows.pack_start(label("It's off: it happens at once.", "sub"), False, False, 0)
            return ed
        pic = _picture(curve(a["curve"]), a["ms"], lambda p: shaped(p))

        def shaped(p):
            name = M.OWN + n
            st["v"]["curves"][name] = {"type": "bezier", "points": p}
            a.update(curve=name, spring=False)
            tell()
            fill()

        def moves(v):
            a.update(curve=v, spring=next(o[2] for o in curves(a) if o[1] == v))
        put("How it moves", {"kind": "String", "options": [o[:2] for o in curves(a)]}, a["curve"], moves, True)
        if a["spring"]:
            rows.pack_start(label("A spring takes the time it needs.", "sub"), False, False, 0)
        else:
            put("How long it takes", {"kind": "Float", "min": 0.05, "max": 10 if n.endswith("angle") else 2, "unit": " s"}, a["ms"] / 1000,
                lambda v: (a.__setitem__("ms", max(10, round(v * 1000))), pic.set_(curve(a["curve"]), a["ms"])))
        looks = M.looks(n)
        if looks:
            style, pc = M._style(n, a["style"])
            has = lambda x: x in ("popin", "slidefade", "slidefadevert")

            def look(x, p):
                a["style"] = x + (f" {p}%" if p is not None else "")
            usual = [] if n.endswith("angle") and style else [["Its usual way", ""]]
            opts = usual + looks + ([[style, style]] if style and style not in [o[1] for o in looks] else [])
            put("How it looks", {"kind": "String", "options": opts}, style, lambda v: look(v, {"popin": 80, "slidefade": 20, "slidefadevert": 20}.get(v)), True)
            if has(style) or pc is not None:
                put(("Ends at this size" if n.endswith("Out") else "Starts at this size") if style == "popin" else "How far", {"kind": "Int", "min": 0, "max": 100, "unit": "%"},
                    pc if pc is not None else 0 if style == "popin" else 100, lambda v: look(style, v))
        pic.set_valign(Gtk.Align.START)
        ed.pack_end(pic, False, False, 0)
        return ed

    def pace(k):
        for n, a in st["v"].items():
            if n != "curves" and a["own"] and a["on"] and not a["spring"] and not n.endswith("angle"):
                a["ms"] = min(10000, max(10, round(a["ms"] * k)))
        tell()
        fill()
    for t, k, tip in (("Quicker", 0.8, "Every animation takes a fifth less time"), ("Slower", 1.25, "Every animation takes a quarter more time")):
        b = button(t, lambda k=k: pace(k))
        b.set_tooltip_text(tip)
        b.set_valign(Gtk.Align.CENTER)
        head.pack_start(b, False, False, 0)
    more = button("Show them all", lambda: (st.__setitem__("all", not st["all"]), more.set_label("Show fewer" if st["all"] else "Show them all"), fill()))
    bx = Gtk.Box()
    bx.pack_start(more, False, False, 0)
    outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            st["before"] = {}
            fill()
    return outer, show


PARTS["Animations"] = _animations


def _permissions(ctl):
    import hypr_vars as V
    from space_parts import _pick, _tiny, _shell, choose_app
    M = ctl.s["perms"]
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(label(M.SAID, "sub", wrap=True), False, False, 0)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    outer.pack_start(lines, False, False, 0)
    st = {"v": [], "open": None}

    def tell():
        ctl._changed(copy.deepcopy(st["v"]))

    def says(i):
        what = next((w[0] for w in V.WHAT if w[1] == i["what"]), i["what"])
        mode = next((m[0] for m in V.MODES if m[1] == i["mode"]), i["mode"])
        return f"{what} · {mode}"

    def fill():
        for ch in lines.get_children():
            lines.remove(ch)
        if not st["v"]:
            lines.pack_start(label("None yet: every app asks.", "sub"), False, False, 0)
        for n, i in enumerate(st["v"]):
            lines.pack_start(line(n, i), False, False, 0)
        lines.show_all()

    def line(n, i):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("rulebox")
        top = Gtk.Box(spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_valign(Gtk.Align.CENTER)
        nm, sm = label(M.title(i), "rowlabel"), label(says(i), "sub")
        for w in (nm, sm):
            w.set_ellipsize(Pango.EllipsizeMode.END)
        nm.set_tooltip_text(i["app"])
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
            top.pack_start(label("Set in your config", "sub"), False, False, 0)
            return box
        is_open = st["open"] == n
        b = button("Done" if is_open else "Change", lambda: (st.__setitem__("open", None if is_open else n), fill()))
        b.set_valign(Gtk.Align.CENTER)
        top.pack_start(b, False, False, 0)
        if i["can_go"]:
            x = _tiny("×", f"{M.title(i)}: asks again", lambda: (st["v"].pop(n), st.__setitem__("open", None), fill(), tell()))
            x.set_valign(Gtk.Align.CENTER)
            top.pack_start(x, False, False, 0)
        if is_open:
            box.pack_start(_even(editor(i)), False, False, 0)
        return box

    def editor(i):
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def one(name, key, spec, sub=None):
            def put(v):
                i[key] = v
                tell()
                GLib.idle_add(lambda: (fill(), False)[1])
            c = Control({"key": key, "name": name, "win": _shell(ctl), **spec}, i[key], put)
            ed.pack_start(P.row(name, sub, c.box), False, False, 0)
        if i["what"] != "keyboard":
            one("May it", "what", {"kind": "String", "options": [w for w in V.WHAT if w[1] != "keyboard"]})
        one("Then it's", "mode", {"kind": "String", "options": V.MODES})
        one("Program", "app", {"kind": "String"}, "Its full path. Patterns work too")
        return ed

    def add(rule, why=None):
        if rule is None:
            _shell(ctl).say(why, 8, error=True)
            return
        st["v"].append(rule)
        st["open"] = len(st["v"]) - 1
        fill()
        tell()

    def took(x):
        if x == "app":
            choose_app(_shell(ctl), "Which app?", None, lambda a: add(*M.for_app(a)))
        elif x == "keyboard":
            import hypr_each as EACH
            EACH.DEVICES.look()
            boards = [[EACH.DEVICES.title({"of": n}), "", n] for n, k in EACH.DEVICES.here.items() if k == "keyboard"]
            _pick(_shell(ctl), "Which keyboard?", "Those plugged in now.", boards,
                  lambda n: add({"id": "", "app": re.escape(n), "what": "keyboard", "mode": "allow", "place": "new", "can_go": True}))
        elif x == "path":
            add({"id": "", "app": "", "what": "screencopy", "mode": "allow", "place": "new", "can_go": True})
        else:
            add(copy.deepcopy(x))
    bx = Gtk.Box()
    bx.pack_start(button("Add an app", lambda: _pick(_shell(ctl), "Which app?", None,
                                                     M.common() + [["Another app…", "", "app"], ["A program, by its path…", "", "path"], ["A keyboard…", "", "keyboard"]], took)),
                  False, False, 0)
    outer.pack_start(bx, False, False, 0)

    def show(v):
        if v != st["v"]:
            st["v"] = copy.deepcopy(v)
            if st["open"] is not None and st["open"] >= len(v):
                st["open"] = None
            fill()
    fill()
    return outer, show


PARTS["Permissions"] = _permissions
