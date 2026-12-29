"""Launchpad: the Lines icons and the split dock, in Orb-it.

Lines icons: Icons (every app and its icon: pick a pictogram, your own letters, or an SVG of your own; or leave
the app its own icon), Look (colours, line width), Apps left alone, Upkeep. Split dock: Dock layout (which side
apps go to), Indicators (the marks under running apps), Dock upkeep (reload, repair, back up, restore).
The workings are in launchpad_core."""
import json
import os
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Pango, GLib, Gtk  # noqa: E402

import parts as P  # noqa: E402
from parts import button, card, label, row  # noqa: E402
import launchpad_core as K  # noqa: E402
try:
    import icon_trace as IT  # noqa: E402  (an agent traces an app's own icon)
except Exception:
    IT = None

M = __import__("__main__")
HOW = {"mapped": "Chosen by you", "icon name": "From its icon's name", "kept": "Kept from before",
       "monogram": "Its initials"}
SIDE = (("L", "Left"), ("R", "Right"))


def _scrolled(child, height):
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_size_request(-1, height)
    sc.set_can_focus(False)                  # (the keyboard goes to what's in it; an empty list isn't a stop)
    sc.add(child)
    return sc


def _entry(placeholder, width=None):
    e = Gtk.Entry()
    e.set_placeholder_text(placeholder)
    e.get_style_context().add_class("txt")
    if width:
        e.set_width_chars(width)
    return e


def _pic_file(path, size):
    """A picture file (PNG or SVG) at this size; a blank if it can't be read."""
    try:
        from gi.repository import GdkPixbuf
        return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size))
    except Exception:
        b = Gtk.Box()
        b.set_size_request(size, size)
        return b


def _labels(w, out=None):
    """Every label inside w."""
    out = [] if out is None else out
    if isinstance(w, Gtk.Label):
        out.append(w)
    elif isinstance(w, Gtk.Container):
        for c in w.get_children():
            _labels(c, out)
    return out


def _icon_of(app, size=24):
    """An app's Lines icon as it's drawn now (an app left alone: its own icon; or a blank)."""
    if app.get("how") == "skipped":
        orig = app.get("original") or ""
        img = None
        try:
            if orig.startswith("/") and os.path.exists(orig):
                from gi.repository import GdkPixbuf
                img = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(orig, size, size))
            elif orig:
                img = Gtk.Image.new_from_icon_name(orig, Gtk.IconSize.LARGE_TOOLBAR)
                img.set_pixel_size(size)
        except Exception:
            img = None
        if img is not None:
            return img
    p = app.get("file")
    svg = None
    if p:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                svg = f.read()
        except OSError:
            svg = None
    if svg and "<svg" in svg:
        return P.Picture(svg, size)
    b = Gtk.Box()
    b.set_size_request(size, size)
    return b


def launchpad(win):
    import pages as PG
    pg = PG.page_box()
    pg.pack_start(PG.header("launchpad", "Launchpad", "All your apps ready for takeoff."), False, False, 0)
    strip, strip_show = PG.launchpad_strip(win)
    pg.pack_start(strip, False, False, 0)
    pg.connect("map", lambda *_: strip_show())            # (Trajectory may have moved the dock meanwhile)
    pg.pack_start(label("LINES ICONS", "h"), False, False, 0)
    grid, (left, right) = PG.columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    pg.pack_start(label("DOCK", "h"), False, False, 0)
    grid2, (dleft, dright) = PG.columns(0, 0)
    pg.pack_start(grid2, False, False, 0)

    st = {"apps": None, "skip": [], "query": ""}
    lines_cards = []

    # ------------------------------------------------------------------ Icons: every app and its icon
    ic = card("Icons")
    ic.pack_start(label("Manage your application icons.", "sub", wrap=True),
                  False, False, 0)
    find = _entry("Find an app")
    ic.pack_start(find, False, False, 0)
    app_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    app_scroll = _scrolled(app_list, 340)
    ic.pack_start(app_scroll, False, False, 0)
    ic_note = label("", "sub", wrap=True)
    ic.pack_start(ic_note, False, False, 0)
    left.pack_start(ic, False, False, 0)
    lines_cards.append(ic)

    def fill_apps():
        for c in app_list.get_children():
            app_list.remove(c)
        apps = st["apps"]
        if apps is None:
            app_list.pack_start(label("Looking at your apps…", "sub"), False, False, 6)
            app_list.show_all()
            return
        q = st["query"].lower().strip()
        shown = [a for a in apps if not q or q in a["name"].lower() or q in a["id"].lower()]
        mine = K.user_mapped()
        for a in shown[:200]:
            b = Gtk.Button()
            b.get_style_context().add_class("choice")
            r = Gtk.Box(spacing=12)
            r.pack_start(_icon_of(a, 22), False, False, 0)
            name_l = label(a["name"])
            name_l.set_ellipsize(Pango.EllipsizeMode.END)      # (a long name shortens: the row fits the card)
            name_l.set_hexpand(True)
            r.pack_start(name_l, True, True, 0)
            how = "Drawn by hand" if a.get("own") else HOW.get(a["how"].split(" ")[0], HOW.get(a["how"], ""))
            if a["how"] == "skipped":
                how = "Keeps its own icon"
            elif a["how"].startswith("keyword"):
                how = "Matched from its name"
            elif a["how"] == "mapped" and a["id"] not in mine and a.get("original") not in mine:
                how = "From Lines' own list"
            if a.get("own") and a["how"] != "skipped":
                how = "Drawn by hand"                           # (whatever Lines would have chosen)
            how_l = label(how, "sub", xalign=1.0)
            how_l.set_ellipsize(Pango.EllipsizeMode.END)
            how_l.set_tooltip_text(how)
            r.pack_end(how_l, False, False, 0)
            b.add(r)
            b.connect("clicked", lambda w, a=a: edit_icon(a))
            app_list.pack_start(b, False, False, 0)
        if not shown:
            app_list.pack_start(label("No app by that name", "sub"), False, False, 6)
        alone = sum(1 for a in apps if a["how"] == "skipped")
        ic_note.set_text(f"{len(apps)} apps" + (f" · {alone} keep{'s' if alone == 1 else ''} {'its' if alone == 1 else 'their'} own icon{'' if alone == 1 else 's'}" if alone else "") +
                         (f" · showing the first 200 of {len(shown)}" if len(shown) > 200 else ""))
        app_scroll.set_size_request(-1, max(60, min(340, 46 * len(shown[:200]))))   # (no empty space under a few)
        app_list.show_all()

    find.connect("changed", lambda e: (st.update(query=e.get_text()), fill_apps()))

    def load_apps():
        if not K.lines_installed():
            st["apps"] = []
            fill_apps()
            ic_note.set_text("Lines isn't installed: Upkeep, below, installs it")
            return

        def done(d):
            if isinstance(d, Exception) or not d:
                st["apps"] = []
                fill_apps()
                ic_note.set_text("Couldn't ask lines-icons-update for the apps")
                return
            st["apps"], st["skip"] = d.get("apps") or [], d.get("skip") or []
            fill_apps()
            fill_skip()
        P.in_background(K.lines_apps, done)

    def after(msg, ok_out=None):
        """Redraw, then show the app list again."""
        win.say(msg)

        def work():
            return K.redraw()

        P.in_background(work, lambda r: (load_apps(), offer_reload()))

    def offer_reload():
        # the dock keeps the icons it has drawn (a new one shows only when an icon is drawn afresh, at another
        # size, as when you point at it): a reload shows the new one straight away
        if K.own_dock() or K.dock_version()[0] is not None:
            win.offer("The dock shows the new icon once it reloads", "Reload the dock",
                      lambda: P.in_background(K.reload_dock, lambda res: win.say("Dock reloaded")), secs=10)

    # ------------------------------------------------------------------ the icon editor (a sheet)
    def edit_icon(a):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top = Gtk.Box(spacing=12)
        top.pack_start(_icon_of(a, 40), False, False, 0)
        tt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        now = K.mapping(a["id"])
        alone = a["how"] == "skipped"
        what = ("its own icon (left alone)" if alone else "its own drawing" if a.get("own") else
                f"your letters {a['glyph'][9:]}" if a["glyph"].startswith("monogram:") and now else
                "its initials" if a["glyph"].startswith("monogram:") else a["glyph"].replace("-", " "))
        tt.pack_start(label(a["name"], "rowlabel"), False, False, 0)
        tt.pack_start(label(f"Now: {what}", "sub"), False, False, 0)
        top.pack_start(tt, True, True, 0)
        box.pack_start(top, False, False, 0)

        # a pictogram: search Lucide's
        q = _entry("Search pictograms (calendar, music, rocket…)")
        box.pack_start(q, False, False, 0)
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(8)
        flow.set_min_children_per_line(6)
        flow.set_homogeneous(True)
        flow.set_valign(Gtk.Align.START)                   # (a few: their own size, not stretched to fill)
        box.pack_start(_scrolled(flow, 200), False, False, 0)
        colour = "#e8e8ec"
        try:
            colour = P.RECOLOR("#e8eef3") if P.RECOLOR else colour
        except Exception:
            pass

        def show_glyphs(text):
            for c in flow.get_children():
                flow.remove(c)
            names = K.search_glyphs(text or " ".join(a["name"].split()[:2]), 48)
            if not names:
                names = K.search_glyphs("", 48)
            for n in names:
                g = Gtk.Button()
                g.get_style_context().add_class("choice")
                g.set_tooltip_text(n.replace("-", " "))
                g.add(P.Picture(K.glyph_svg(n, colour, K.stroke()), 26))
                g.connect("clicked", lambda w, n=n: pick(n))
                flow.add(g)
            flow.show_all()
        q.connect("changed", lambda e: show_glyphs(e.get_text()))
        show_glyphs("")

        def unskip_this():
            if alone:
                K.set_skip([x for x in K.skip_patterns() if x != a["id"]])

        def pick(n):
            unskip_this()
            K.set_mapping(a["id"], n)
            if a.get("own"):
                K.forget_own(a["icon"])
            win._close_sheet()
            after(f"{a['name']}: {n.replace('-', ' ')}")

        # a new icon: your own letters
        lr = Gtk.Box(spacing=8)
        letters = _entry("Up to 3 letters", 12)
        letters.set_max_length(3)
        if now and now.startswith("monogram:"):
            letters.set_text(now[9:])
        lr.pack_start(label("New icon from letters", "rowlabel"), True, True, 0)
        lr.pack_start(letters, False, False, 0)

        def use_letters(*_):
            t = "".join(ch for ch in letters.get_text().upper() if ch.isalnum())[:3]
            if not t:
                letters.get_style_context().add_class("bad")
                return
            unskip_this()
            K.set_mapping(a["id"], "monogram:" + t)
            if a.get("own"):
                K.forget_own(a["icon"])
            win._close_sheet()
            after(f"{a['name']}: the letters {t}")
        letters.connect("activate", use_letters)
        lr.pack_start(button("Use", use_letters), False, False, 0)
        box.pack_start(lr, False, False, 0)

        # a new icon: a picture of your own
        fr = Gtk.Box(spacing=8)
        fr.pack_start(label("New icon from an SVG file", "rowlabel"), True, True, 0)

        def from_file():
            dlg = Gtk.FileChooserNative.new("An icon for " + a["name"], win, Gtk.FileChooserAction.OPEN, "Use", "Cancel")
            flt = Gtk.FileFilter()
            flt.set_name("SVG pictures")
            flt.add_pattern("*.svg")
            dlg.add_filter(flt)
            if dlg.run() == Gtk.ResponseType.ACCEPT:
                if alone:
                    win.say("Give it a Lines icon first, then choose its file")
                    return
                try:
                    K.use_file(a["icon"], dlg.get_filename())
                    K.set_mapping(a["id"], None)
                except (OSError, ValueError) as e:
                    win.say(str(e))
                    return
                win._close_sheet()
                after(f"{a['name']}: your own icon")
        fr.pack_start(button("Choose…", from_file), False, False, 0)
        box.pack_start(fr, False, False, 0)

        # a new icon: an agent traces the app's own icon in the Lines style
        if IT is not None:                               # (an AI option: hidden with hideai, live)
            ags = trace_agents()
            tr = Gtk.Box(spacing=8)
            tl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            tl.pack_start(label("Trace its own icon with AI", "rowlabel"), False, False, 0)
            th = K.icon_theme()
            src, svg_src = IT.find_original(a.get("original"), K.previous_theme() if th == "Lines" else th)
            sub = ("Give it a Lines icon first, then trace it" if alone else
                   "Couldn't find its own icon to trace" if not src else
                   "Add an agent on the Inbox page first" if not ags else
                   "It draws it in the Lines style; you see it before it's used")
            tl.pack_start(label(sub, "sub", wrap=True), False, False, 0)
            tr.pack_start(tl, True, True, 0)
            if src:
                tr.pack_start(_pic_file(src, 26), False, False, 0)
            who = Gtk.ComboBoxText()
            for ag in ags:
                who.append(ag, PG.display(ag))
            who.set_active(0)
            if len(ags) > 1:
                tr.pack_start(who, False, False, 0)
            tb = button("Ask " + PG.display(ags[0]) if len(ags) == 1 else "Ask",
                        lambda *_: start_trace(a, who.get_active_id(), src, svg_src))
            tb.set_sensitive(bool(ags and src and not alone))
            tr.pack_start(tb, False, False, 0)
            box.pack_start(P.ai_only(tr), False, False, 0)

        def own_back():
            K.set_mapping(a["id"], None)
            K.back_own(a["icon"])
            win._close_sheet()
            after(f"{a['name']}: your own drawing again")
        if not alone and not a.get("own") and K.kept_own(a["icon"]):
            ob = Gtk.Box(spacing=8)
            ob.pack_start(label("Your own drawing from before", "rowlabel"), True, True, 0)
            ob.pack_start(P.Picture(open(K.kept_own(a["icon"]), encoding="utf-8", errors="replace").read(), 26),
                          False, False, 0)
            ob.pack_start(button("Use it again", own_back), False, False, 0)
            box.pack_start(ob, False, False, 0)

        def automatic():
            unskip_this()
            K.set_mapping(a["id"], None)
            K.forget_own(a["icon"])
            win._close_sheet()
            after(f"{a['name']}: Lines chooses again")

        def leave_alone():
            K.set_skip(K.skip_patterns() + [a["id"]])
            K.set_mapping(a["id"], None)

            def work():
                K.give_back(a["id"], a["icon"])
                K.refresh_icons()
                return K.redraw()
            win._close_sheet()
            win.say(f"{a['name']} keeps its own icon")
            P.in_background(work, lambda r: (load_apps(), offer_reload()))
        win.sheet(f"Icon for {a['name']}", None, box,
                  (button("Give it a Lines icon", automatic, primary=True),) if alone else
                  (button("Let Lines choose", automatic), button("Use the app's own icon", leave_alone)))
        q.grab_focus()

    # ------------------------------------------------------------------ tracing with an agent (sheets)
    def trace_agents():
        """Agents added in the inbox that are installed here (the same ones that write app recipes)."""
        return [x for x in PG.INBOX.get("agents") or []
                if PG.kind_of(x) in PG.AGENT_TYPES and PG.installed(PG.kind_of(x))]

    def start_trace(a, aid, src, svg_src, previous=None, note=None):
        """The agent at work: a spinner, what it's doing and for how long. Cancel stops it."""
        if not aid:
            return
        kind, name, env = PG.kind_of(aid), PG.display(aid), PG.account_env(aid)
        box = Gtk.Box(spacing=12)
        spin = Gtk.Spinner()
        spin.start()
        box.pack_start(spin, False, False, 0)
        status = label(f"Checking {name} is signed in…", "sub", wrap=True)
        box.pack_start(status, True, True, 0)
        win.sheet(f"{name}: tracing {a['name']}", "This usually takes a minute or two. It can only look; "
                  "Cancel stops it.", box)
        sheet = win._sheet
        job = {"j": None, "t0": time.time()}
        win._sheet_cancel.connect("clicked", lambda *_: job["j"] is not None and job["j"].cancel())

        def tick():
            if win._sheet is not sheet:
                return False
            secs = int(time.time() - job["t0"])
            status.set_text(f"{status.get_text().split(' · ')[0]} · {secs // 60}:{secs % 60:02d}")
            return True
        GLib.timeout_add_seconds(1, tick)

        def say(text):
            GLib.idle_add(lambda: (status.set_text(text) if win._sheet is sheet else None, False)[1])

        def done(res):
            GLib.idle_add(lambda: (show_trace(a, aid, src, svg_src, res) if win._sheet is sheet else None,
                                   False)[1])

        def ready():
            signed = PG.signin_state(aid, env or None)
            if signed[0] is False:
                return signed
            work, png = IT.prepare(a["icon"], src, svg_src)
            return signed, work, png

        def go_on(r):
            if win._sheet is not sheet:
                return
            if isinstance(r, Exception):
                show_trace(a, aid, src, svg_src, {"error": f"Couldn't get its icon ready: {r}"})
                return
            if r[0] is False:
                show_trace(a, aid, src, svg_src, {"error": f"{name} isn't signed in: {r[1]}. "
                                                           "Sign in on the Inbox page, then try again."})
                return
            _signed, work, png = r
            examples = [(n, K.glyphs()[0][n]) for n in IT.EXAMPLES if n in K.glyphs()[0]][:4]
            j = IT.Job(a["name"], a["icon"], kind, PG.installed(kind), name, env, work, png, K.stroke(), examples,
                       previous, note)
            job["j"] = j
            j.start(say, done)
        P.in_background(ready, go_on)

    def show_trace(a, aid, src, svg_src, res):
        """The drawing beside the app's own icon: Use it, or ask for a change; or what went wrong."""
        name = PG.display(aid)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        log = res.get("log")
        said = button("What it said", lambda *_: P.in_background(lambda: P.run(["xdg-open", log], timeout=20)))
        again = button("Try again", lambda *_: start_trace(a, aid, src, svg_src))
        body = res.get("body") or ""
        if not body:
            box.pack_start(label(res.get("error") or "No drawing came back", "sub", wrap=True), False, False, 0)
            win.sheet(f"No tracing for {a['name']}", None, box, ([said] if log else []) + [again])
            return
        colour = "#e8e8ec"
        try:
            colour = P.RECOLOR("#e8eef3") if P.RECOLOR else colour
        except Exception:
            pass
        pics = Gtk.Box(spacing=18)
        pics.set_halign(Gtk.Align.CENTER)
        for widget, text in ((_pic_file(src, 64), "Its own icon"),
                             (P.Picture(IT.wrap(body, K.stroke(), colour), 64), "Traced"),
                             (P.Picture(IT.wrap(body, K.stroke(), colour), 24), "Dock size")):
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            widget.set_valign(Gtk.Align.END)
            hold = Gtk.Box()
            hold.set_size_request(64, 64)
            widget.set_halign(Gtk.Align.CENTER)
            widget.set_valign(Gtk.Align.CENTER)
            hold.set_center_widget(widget)
            v.pack_start(hold, False, False, 0)
            v.pack_start(label(text, "sub", xalign=0.5), False, False, 0)
            pics.pack_start(v, False, False, 0)
        box.pack_start(pics, False, False, 0)
        if res.get("problems"):
            box.pack_start(label("Orb-it's check still found problems, even after asking twice:", "sub"),
                           False, False, 0)
            for p_ in res["problems"]:
                box.pack_start(label("•  " + p_, "sub", wrap=True), False, False, 0)
        cr = Gtk.Box(spacing=8)
        change = _entry("Change something (make the wheel rounder…)")
        cr.pack_start(change, True, True, 0)

        def redo(*_):
            t = " ".join(change.get_text().split())[:300]
            if not t:
                change.get_style_context().add_class("bad")
                return
            start_trace(a, aid, src, svg_src, previous=body, note=t)
        change.connect("activate", redo)
        cr.pack_start(button("Draw again", redo), False, False, 0)
        box.pack_start(cr, False, False, 0)

        def use(*_):
            def work():
                K.set_mapping(a["id"], None)
                if a.get("own"):
                    K.forget_own(a["icon"])                # your earlier drawing is set aside, to have back
                tmp = os.path.join(IT.CACHE, (a["icon"] or "app") + ".traced.svg")
                with open(tmp, "w") as f:
                    f.write(IT.wrap(body, K.stroke(), note=f"traced by {name}"))
                K.use_file(a["icon"], tmp)
                return K.redraw()
            win._close_sheet()
            win.say(f"{a['name']}: traced by {name}")
            P.in_background(work, lambda r: (load_apps(), offer_reload()))
        win.sheet(f"{name} traced {a['name']}", None if res.get("ok") else
                  "It isn't quite right yet: use it anyway, or ask for a change.", box,
                  ([said] if log else []) + [button("Use it", use, primary=True)])
        change.grab_focus() if not res.get("ok") else None

    # ------------------------------------------------------------------ Look
    lk = card("Look")
    LC = None
    try:
        import lines_colors as LC
    except Exception:
        LC = None
    mode = Gtk.ComboBoxText()
    for v, text in (LC.MODES if LC is not None else ()):
        mode.append(v, text)
    if LC is not None:
        mode.set_active_id(LC.mode())

    def set_mode(w):
        v = w.get_active_id()
        TH = getattr(M, "TH", None)
        if not v or LC is None or TH is None or v == LC.mode():
            return
        colors = dict(TH.COLORS)
        P.in_background(lambda: LC.apply(colors, v), lambda r: (win.say("Redrawing the Lines icons"), load_apps()))
    mode.connect("changed", set_mode)
    lk.pack_start(row("Colours", "The icons in the style's colours; they change with it", mode), False, False, 0)
    adj = Gtk.Adjustment(value=K.stroke(), lower=1.0, upper=2.5, step_increment=0.25, page_increment=0.25)
    width = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
    width.set_digits(2)
    width.set_size_request(150, -1)
    width.set_value_pos(Gtk.PositionType.RIGHT)
    for v in (1.0, 1.75, 2.5):
        width.add_mark(v, Gtk.PositionType.BOTTOM, None)
    tmr = {"id": 0}

    def set_width(*_):
        if tmr["id"]:
            GLib.source_remove(tmr["id"])

        def go():
            tmr["id"] = 0
            v = round(adj.get_value() * 4) / 4
            if abs(v - K.stroke()) > 0.01:
                K.ini_set("style", "stroke", f"{v:g}")
                after(f"Line width {v:g}")
            return False
        tmr["id"] = GLib.timeout_add(500, go)
    adj.connect("value-changed", set_width)
    lk.pack_start(row("Line width", "How thick the lines are drawn", width), False, False, 0)
    right.pack_start(lk, False, False, 0)
    lines_cards.append(lk)

    # ------------------------------------------------------------------ Apps left alone
    al = card("Apps left alone")
    al.pack_start(label("These keep their own icons (not a Lines one). Give an app its own icon from its icon under Icons.", "sub",
                        wrap=True), False, False, 0)
    skip_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    al.pack_start(skip_box, False, False, 0)
    right.pack_start(al, False, False, 0)
    lines_cards.append(al)

    def name_of(pattern):
        for a in (st.get("all") or []):
            if a["id"] == pattern:
                return a["name"]
        return pattern[:-8] if pattern.endswith(".desktop") else pattern

    def fill_skip():
        for c in skip_box.get_children():
            skip_box.remove(c)
        pats = K.skip_patterns() if K.lines_installed() else []
        if not pats:
            skip_box.pack_start(label("None: every app has a Lines icon", "sub"), False, False, 0)
        for p in pats:
            r = Gtk.Box(spacing=8)
            r.get_style_context().add_class("row")
            many = "*" in p or "?" in p
            r.pack_start(label(p if many else name_of(p), "rowlabel"), True, True, 0)
            x = button("Draw these too" if many else "Give it a Lines icon", lambda p=p: unskip(p))
            r.pack_end(x, False, False, 0)
            skip_box.pack_start(r, False, False, 0)
        skip_box.show_all()

    def unskip(p):
        K.set_skip([x for x in K.skip_patterns() if x != p])
        fill_skip()
        after(f"{name_of(p)} gets a Lines icon")

    # ------------------------------------------------------------------ Upkeep
    up = card("Upkeep")
    lines_state = label("", "sub", wrap=True)
    up.pack_start(lines_state, False, False, 0)
    watch = Gtk.Switch()
    theme_sw = Gtk.Switch()
    busy = {"on": False}
    up.pack_start(row("Draw icons for new apps", "Watches for apps you install", watch),
                  False, False, 0)
    up.pack_start(row("Use Lines as the icon theme", "Off: your apps show as their default icons",
                      theme_sw), False, False, 0)
    ub = Gtk.Box(spacing=8)
    redraw_b = button("Redraw now", lambda: (win.say("Redrawing the Lines icons"),
                                             P.in_background(K.redraw, lambda r: load_apps())))
    inst_b = button("Install Lines", lambda: install(), primary=True)
    for b in (redraw_b, inst_b):
        ub.pack_start(b, False, False, 0)
    up.pack_start(ub, False, False, 0)
    left.pack_start(up, False, False, 0)

    def show_upkeep():
        on = K.lines_installed()
        busy["on"] = True
        lines_state.set_text("Lines is installed." if on else "Lines isn't installed.")
        for w in (watch, theme_sw, redraw_b):
            w.set_sensitive(on)
        inst_b.set_visible(not on)
        if on:
            watch.set_active(K.watcher_on())
            theme_sw.set_active(K.icon_theme() == "Lines")
        busy["on"] = False

    def set_watch(w, _):
        if busy["on"]:
            return
        P.in_background(lambda: K.set_watcher(w.get_active()),
                        lambda r: win.say("Watching for new apps" if w.get_active() else "Not watching for new apps"))
    watch.connect("notify::active", set_watch)

    def set_theme(w, _):
        if busy["on"]:
            return
        name = "Lines" if w.get_active() else K.previous_theme()

        def work():
            K.set_icon_theme(name)
            # then the launchers: Lines' icon names while it's the theme, the apps' own icons back when it isn't
            # (Lines' names mean nothing to another theme: Zen and the WinBoat apps kept blank icons)
            return K.redraw()
        win.say(f"Icon theme: {name}")
        P.in_background(work, lambda r: load_apps())
    theme_sw.connect("notify::active", set_theme)

    def install():
        win.say("Installing Lines…")
        P.in_background(K.install_lines, lambda r: (win.say("Lines installed" if not isinstance(r, Exception)
                                                            and r[0] else "Lines didn't install: " +
                                                            (str(r) if isinstance(r, Exception) else r[1][-200:])),
                                                    show_upkeep(), load_apps()))

    # ------------------------------------------------------------------ Which dock
    dk = card("Dock")
    which = Gtk.ComboBoxText()
    which.append("orbit", "Orb-it's own dock")
    which.append("plasma", "In a Plasma panel (Fancy Tasks NG)")
    dk.pack_start(row("Which dock", "Orb-it's own: Launchpad's orb, where the Trajectory map puts it. Point at it and it opens "
                      "into your apps, either side of the rocket. It needs no panel or widget", which), False, False, 0)
    own_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    dk.pack_start(own_box, False, False, 0)
    run_sw = Gtk.Switch()
    own_box.pack_start(row("Show the dock", "Now, and each time you log in", run_sw), False, False, 0)
    size = Gtk.SpinButton(adjustment=Gtk.Adjustment(value=44, lower=24, upper=96, step_increment=2, page_increment=8),
                          digits=0)
    size.set_numeric(True)
    size.set_width_chars(4)
    size.get_style_context().add_class("num")
    own_box.pack_start(row("Icon size", None, size), False, False, 0)
    own_box.pack_start(label("Drag an app in the dock to move it, past the rocket too. Right-click it to pin it, unpin it or "
                             "put the dock back in its own order. The rocket opens Mission Control (or nwg-drawer's app "
                             "grid, if that's installed).", "sub", wrap=True), False, False, 0)
    dleft.pack_start(dk, False, False, 0)
    pc = card("Pinned")
    pins = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    pc.pack_start(pins, False, False, 0)
    dright.pack_start(pc, False, False, 0)
    dock_st = {"quiet": True, "size_id": 0}
    only = {"orbit": [own_box, pc], "plasma": []}          # (what belongs to one dock only)

    def show_kind():
        own = K.own_dock()
        dock_st["quiet"] = True
        which.set_active_id("orbit" if own else "plasma")
        try:
            run_sw.set_active(K._dock().is_on())
            size.set_value(int(K._dock().settings().get("size") or 44))
        except Exception:
            pass
        dock_st["quiet"] = False
        for k, ws in only.items():
            for w in ws:
                w.set_no_show_all(False)
                w.show_all()
                w.set_visible(k == ("orbit" if own else "plasma"))
                w.set_no_show_all(True)
        fill_pins()

    def fill_pins():
        for c in pins.get_children():
            pins.remove(c)
        try:
            with open(K.PINNED) as f:
                keys = [str(k) for k in json.load(f)]
        except (OSError, ValueError, TypeError):
            keys = []
        names = {a["key"]: a["name"] for a in (st.get("all") or [])}
        if not keys:
            pins.pack_start(label("Nothing pinned yet: right-click an open app in the dock, then Pin.", "sub", wrap=True),
                            False, False, 0)

        def unpin(k):
            K._write(K.PINNED, json.dumps([x for x in keys if x != k], indent=1) + "\n")   # (the dock sees it at once)
            fill_pins()
        for k in keys:
            pins.pack_start(row(names.get(k, k), None, button("Unpin", lambda k=k: unpin(k))), False, False, 0)
        pins.show_all()
    pc.connect("map", lambda *_: fill_pins())

    def after_switch(res):
        show_kind()
        strip_show()
        P.in_background(K.dock_hiding, got_hiding)
        if isinstance(res, Exception):
            win.say(f"The dock didn't change: {res}")

    def to_own():
        win.say("Starting Orb-it's dock…")
        had = K.dock_version()[0] is not None

        def done(res):
            after_switch(res)
            if isinstance(res, Exception):
                return
            win.say("Orb-it's dock is on" + ("" if res[0] else f" · {res[1]}"), 6)
            if had:
                offer_removal()
        P.in_background(K.use_own_dock, done)

    def offer_removal():
        def look():
            return bool((K.plasma(K._dock_panels_js("out.push(p.id);") + " print(out.length);") or "0").strip() not in
                        ("", "0"))

        def ask(there):
            if there is not True:
                return
            win.sheet("Take the old dock's panel away?", "Its Plasma panel is still on screen, beside Orb-it's dock. A "
                      "backup of the dock and your panels is made first, and Dock upkeep's Restore brings it back (choose "
                      "the Plasma dock again to see it). Other panels stay as they are.", None,
                      (button("Back up and remove", lambda: (win._close_sheet(), win.say("Backing up, then removing…"),
                                                             P.in_background(K.remove_plasma_dock, removed)), primary=True),))

        def removed(res):
            if isinstance(res, Exception) or not res[0]:
                win.sheet("The panel is still there", str(res) if isinstance(res, Exception) else res[1][-600:], None)
            else:
                win.say(res[1], 6)
        P.in_background(look, ask)

    def kind_chosen(w):
        if dock_st["quiet"]:
            return
        if w.get_active_id() == "orbit":
            to_own()
            return

        def back(res):
            after_switch(res)
            if res is False:
                win.sheet("No panel with that dock", "Orb-it's dock is off, but no Plasma panel has the split dock in it now. "
                          "Dock upkeep's Restore brings a backed-up one back, or Repair sets it up on Fancy Tasks NG.", None)
        P.in_background(K.use_plasma_dock, back)
    which.connect("changed", kind_chosen)

    def run_chosen(w, _):
        if dock_st["quiet"]:
            return
        on = w.get_active()
        P.in_background(K._dock().setup if on else K._dock().off,
                        lambda res: (after_switch(res), win.say("The dock is on" if on else "The dock is off")))
    run_sw.connect("notify::active", run_chosen)

    def size_chosen(*_):
        if dock_st["quiet"]:
            return
        if dock_st["size_id"]:
            GLib.source_remove(dock_st["size_id"])

        def put():
            dock_st["size_id"] = 0
            K._dock().save(size=int(size.get_value()))
            P.in_background(K._dock().sync, lambda _r: win.say("Saved · dock restarted"))
            return False
        dock_st["size_id"] = GLib.timeout_add(700, put)
    size.connect("value-changed", size_chosen)

    # ------------------------------------------------------------------ Dock layout
    dl = card("Dock layout")
    always = Gtk.Switch()
    always.set_sensitive(False)                         # (until Plasma says how the dock hides)
    always_row = row("Always on screen", "Looking at the dock…", always)
    dl.pack_start(always_row, False, False, 0)
    hide_st = {"quiet": False, "mode": "autohide"}

    def hiding_text(on):
        text = ("On: it never hides. Off: it " if on else "Off: it ") + K.HIDING_NAMES.get(hide_st["mode"], "hides") + \
            (" (and shows at login and with Meta+D)" if hide_st["mode"] == "autohide" and not K.own_dock() else "")
        for w in _labels(always_row):
            if w.get_style_context().has_class("sub"):
                w.set_text(text)
                break

    def got_hiding(h):
        if isinstance(h, Exception) or h is None:
            for w in _labels(always_row):
                if w.get_style_context().has_class("sub"):
                    w.set_text("The dock isn't running, so this can't be changed now")
            return
        hide_st.update(quiet=True, mode=h["mode"])
        always.set_active(h["always"])
        always.set_sensitive(True)
        hide_st["quiet"] = False
        hiding_text(h["always"])

    def flip_hiding(*_):
        if hide_st["quiet"]:
            return
        on = always.get_active()
        always.set_sensitive(False)

        def done(ok):
            always.set_sensitive(True)
            if ok is True:
                hiding_text(on)
                strip_show()
                win.say("The dock stays on screen" if on else "The dock hides again")
            else:
                hide_st["quiet"] = True
                always.set_active(not on)
                hide_st["quiet"] = False
                win.say("Couldn't change the dock" + ("" if K.own_dock() else ": Plasma didn't answer"))
        P.in_background(lambda: K.set_dock_always(on), done)
    always.connect("notify::active", flip_hiding)
    P.in_background(K.dock_hiding, got_hiding)
    r = K.rules()

    def fresh():
        """The rules as they are now: the dock changes them too, when you drag an icon."""
        r.clear()
        r.update(K.rules())
    place = Gtk.ComboBoxText()
    for v, text in (("shorter", "The half with fewer icons"), ("left", "Always the left"),
                    ("right", "Always the right"), ("kind", "By kind of app")):
        place.append(v, text)
    place.set_active_id(r["place"])
    dl.pack_start(row("New apps go to", None, place), False, False, 0)
    kinds_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    dl.pack_start(kinds_box, False, False, 0)
    balance = Gtk.Switch()
    balance.set_active(r["balance"])
    dl.pack_start(row("Keep the halves even", None, balance), False, False, 0)
    order = Gtk.ComboBoxText()
    order.append("edge", "At the outer end")
    order.append("centre", "Next to the middle")
    order.set_active_id(r["order"])
    dl.pack_start(row("In its half, a new app goes", None,
                      order), False, False, 0)
    dl.pack_start(label("Apps with a side of their own", "rowlabel"), False, False, 0)
    sides_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    dl.pack_start(sides_box, False, False, 0)
    add_side = button("+  Give an app a side", lambda: pick_side_app())
    add_side.set_halign(Gtk.Align.START)
    dl.pack_start(add_side, False, False, 0)
    dock_note = label("", "sub", wrap=True)
    dl.pack_start(dock_note, False, False, 0)
    dleft.pack_start(dl, False, False, 0)

    def push(msg=None):
        rr = dict(r)

        def done(ok):
            if isinstance(ok, Exception) or not ok:
                dock_note.set_text("Saved. The dock isn't running, or can't take settings now: Orb-it hands them "
                                   "over next time it's open with the dock running (after Repair, if the dock has "
                                   "no layout rules yet)")
            else:
                dock_note.set_text("")
            if msg:
                win.say(msg)
        K.save_rules(rr)
        P.in_background(lambda: K.push_rules(rr, st.get("all")), done)

    def fill_kinds():
        for c in kinds_box.get_children():
            kinds_box.remove(c)
        if r["place"] != "kind":
            kinds_box.hide()
            return
        for k, name in K.KINDS:
            line = Gtk.Box(spacing=8)
            line.pack_start(label(name), True, True, 0)
            cb = Gtk.ComboBoxText()
            cb.append("", "The half with fewer icons")
            for v, t in SIDE:
                cb.append(v, t)
            cb.set_active_id(r["kind_sides"].get(k, ""))
            cb.connect("changed", lambda w, k=k: set_kind(k, w.get_active_id()))
            line.pack_end(cb, False, False, 0)
            kinds_box.pack_start(line, False, False, 0)
        kinds_box.show_all()

    def set_kind(k, v):
        fresh()
        if v:
            r["kind_sides"][k] = v
        else:
            r["kind_sides"].pop(k, None)
        push()

    def fill_sides():
        for c in sides_box.get_children():
            sides_box.remove(c)
        names = {a["key"]: a["name"] for a in (st.get("all") or [])}
        if not r["sides"]:
            sides_box.pack_start(label("None", "sub"), False, False, 0)
        for did, side in sorted(r["sides"].items(), key=lambda kv: names.get(kv[0], kv[0]).lower()):
            line = Gtk.Box(spacing=8)
            line.pack_start(label(names.get(did, did[:-8] if did.endswith(".desktop") else did)), True, True, 0)
            cb = Gtk.ComboBoxText()
            for v, t in SIDE:
                cb.append(v, t)
            cb.set_active_id(side)
            cb.connect("changed", lambda w, did=did: set_side(did, w.get_active_id()))
            line.pack_start(cb, False, False, 0)
            x = Gtk.Button(label="×")
            x.get_style_context().add_class("chipx")
            x.set_valign(Gtk.Align.CENTER)
            x.set_tooltip_text("Back to the rules above")
            x.connect("clicked", lambda w, did=did: set_side(did, None))
            line.pack_start(x, False, False, 0)
            sides_box.pack_start(line, False, False, 0)
        sides_box.show_all()

    def set_side(did, v):
        fresh()
        if v:
            r["sides"][did] = v
        else:
            r["sides"].pop(did, None)
        fill_sides()
        push()

    def pick_side_app():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        fe = _entry("Find an app")
        box.pack_start(fe, False, False, 0)
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.pack_start(_scrolled(lst, 280), False, False, 0)

        def fill(*_):
            for c in lst.get_children():
                lst.remove(c)
            qq = fe.get_text().lower().strip()
            for a in [a for a in (st.get("all") or []) if not qq or qq in a["name"].lower()][:120]:
                line = Gtk.Box(spacing=8)
                line.pack_start(label(a["name"]), True, True, 0)
                for v, t in SIDE:
                    line.pack_start(button(t, lambda a=a, v=v: (win._close_sheet(), set_side(a["key"], v))),
                                    False, False, 0)
                lst.pack_start(line, False, False, 0)
            lst.show_all()
        fe.connect("changed", fill)
        fill()
        win.sheet("Give an app a side", "It always goes to that half of the dock while it runs.", box)
        fe.grab_focus()

    place.connect("changed", lambda w: (fresh(), r.update(place=w.get_active_id()), fill_kinds(), push()))
    balance.connect("notify::active", lambda w, _: (fresh(), r.update(balance=w.get_active()), push()))
    order.connect("changed", lambda w: (fresh(), r.update(order=w.get_active_id()), push()))

    # ------------------------------------------------------------------ Indicators
    ind = card("Indicators")
    ind.pack_start(label("The marks under running apps, in both halves of the dock.", "sub", wrap=True),
                   False, False, 0)
    ind_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    ind.pack_start(ind_body, False, False, 0)
    dright.pack_start(ind, False, False, 0)
    IND = ("indicatorsEnabled", "indicatorStyle", "indicatorLocation", "indicatorSize", "indicatorLength",
           "indicatorRadius", "indicatorMaxLimit", "indicatorDimInactive", "indicatorDesaturate")

    def fill_indicators(vals):
        for c in ind_body.get_children():
            ind_body.remove(c)
        if not vals:
            ind_body.pack_start(label("The dock isn't running (or Plasma can't be reached)", "sub"), False, False, 0)
            ind_body.show_all()
            return
        quiet = {"on": True}

        def num(k, d):
            try:
                return int(float(vals.get(k) or d))
            except ValueError:
                return d

        def put(k, v):
            if quiet["on"]:
                return
            P.in_background(lambda: K.set_dock_settings({k: v}))
        on = Gtk.Switch()
        on.set_active(num("indicatorsEnabled", 0) == 1)
        on.connect("notify::active", lambda w, _: put("indicatorsEnabled", 1 if w.get_active() else 0))
        ind_body.pack_start(row("Show indicators", None, on), False, False, 0)
        sty = Gtk.ComboBoxText()
        sty.append("0", "A line")
        sty.append("1", "Dashes, one per window")
        sty.set_active_id(str(num("indicatorStyle", 0)))
        sty.connect("changed", lambda w: put("indicatorStyle", int(w.get_active_id())))
        ind_body.pack_start(row("Style", None, sty), False, False, 0)
        loc = Gtk.ComboBoxText()
        for v, t in (("0", "Top"), ("1", "Bottom"), ("2", "Left"), ("3", "Right")):
            loc.append(v, t)
        loc.set_active_id(str(num("indicatorLocation", 0)))
        loc.connect("changed", lambda w: put("indicatorLocation", int(w.get_active_id())))
        ind_body.pack_start(row("Where", "Which side of the icon", loc), False, False, 0)
        for k, name, sub, lo, hi, unit, d in (
                ("indicatorSize", "Thickness", None, 1, 12, "px", 4),
                ("indicatorLength", "Length", "Of each dash", 2, 40, "px", 8),
                ("indicatorRadius", "Roundness", None, 0, 100, "%", 0),
                ("indicatorMaxLimit", "Most dashes", "One per window, up to…", 5, 10, "", 5)):
            box = Gtk.Box(spacing=8)
            sp = Gtk.SpinButton(adjustment=Gtk.Adjustment(value=max(lo, min(hi, num(k, d))), lower=lo, upper=hi,
                                                          step_increment=1, page_increment=5), digits=0)
            sp.set_numeric(True)
            sp.set_width_chars(4)
            sp.get_style_context().add_class("num")
            sp.connect("value-changed", lambda w, k=k: put(k, int(w.get_value())))
            box.pack_start(sp, False, False, 0)
            u = label(unit, "unit")
            u.set_width_chars(3)
            box.pack_start(u, False, False, 0)
            ind_body.pack_start(row(name, sub, box), False, False, 0)
        for k, name, sub in (("indicatorDimInactive", "Dim windows you're not using", None),
                             ("indicatorDesaturate", "Grey out minimised windows", None)):
            sw = Gtk.Switch()
            sw.set_active(str(vals.get(k)).lower() == "true")
            sw.connect("notify::active", lambda w, _, k=k: put(k, w.get_active()))
            ind_body.pack_start(row(name, sub, sw), False, False, 0)
        ind_body.show_all()
        quiet["on"] = False

    # ------------------------------------------------------------------ Dock upkeep
    du = card("Dock upkeep")
    du_state = label("", "sub", wrap=True)
    du.pack_start(du_state, False, False, 0)
    db = Gtk.Box(spacing=8)
    db.pack_start(button("Reload the dock", lambda: run_dock(K.reload_dock, "Reloading the dock", "Dock reloaded")),
                  False, False, 0)
    db.pack_start(button("Repair", lambda: confirm_repair()), False, False, 0)
    du.pack_start(db, False, False, 0)
    db2 = Gtk.Box(spacing=8)
    db2.pack_start(button("Back up now", lambda: run_dock(K.backup_dock, "Backing up the dock", "Dock backed up",
                                                          fill_backups)), False, False, 0)
    db2.pack_start(button("Restore…", lambda: pick_backup()), False, False, 0)
    du.pack_start(db2, False, False, 0)
    backups_note = label("", "sub", wrap=True)
    du.pack_start(backups_note, False, False, 0)
    dright.pack_start(du, False, False, 0)
    only["plasma"] += [ind, du]

    def show_dock_state():
        v, has_rules = K.dock_version()
        if v is None:
            du_state.set_text("Fancy Tasks NG isn't set up as the split dock here. Repair sets it up (Fancy Tasks NG "
                              "2.3.0 needs to be installed from Get New Widgets first).")
        elif not has_rules:
            du_state.set_text(f"Fancy Tasks NG {v}, without the layout rules yet: Repair adds them.")
        else:
            du_state.set_text(f"Fancy Tasks NG {v}, the split dock with its layout rules.")

    def fill_backups():
        bs = K.dock_backups()
        backups_note.set_text(f"{len(bs)} backup{'s' if len(bs) != 1 else ''} in {K.BACKUPS}" +
                              (f", the newest {bs[0][1]}" if bs else ""))

    def run_dock(fn, start, done_msg, then=None):
        win.say(start)

        def done(res):
            if isinstance(res, Exception):
                win.say(str(res))
            elif res[0]:
                win.say(done_msg)
            else:
                win.sheet("That didn't work", (res[1] or "No message")[-600:], None)
            show_dock_state()
            if then:
                then()
            GLib.timeout_add_seconds(6, lambda: (load_indicators(), False)[1])
        P.in_background(fn, done)

    def confirm_repair():
        win.sheet("Repair the split dock?", "Puts the split dock's files back on Fancy Tasks NG (with the layout "
                  "rules) and restarts the panel. Your panels and pinned apps stay as they are.", None,
                  (button("Repair", lambda: (win._close_sheet(),
                                             run_dock(K.repair_dock, "Repairing the dock", "Dock repaired",
                                                      lambda: push())), primary=True),))

    def pick_backup():
        bs = K.dock_backups()
        if not bs:
            win.sheet("No backups yet", "Back up now makes one.", None)
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for p, when in bs[:8]:
            line = Gtk.Box(spacing=8)
            line.pack_start(label(when, "rowlabel"), True, True, 0)
            line.pack_start(button("Dock", lambda p=p: (win._close_sheet(), run_dock(
                lambda: K.restore_dock(p), "Restoring the dock", "Dock restored"))), False, False, 0)
            line.pack_start(button("Dock and panels", lambda p=p: (win._close_sheet(), run_dock(
                lambda: K.restore_dock(p, layout=True), "Restoring the dock and panels", "Dock and panels restored"))),
                False, False, 0)
            box.pack_start(line, False, False, 0)
        win.sheet("Restore the dock", "Dock: its files and settings. Dock and panels: your panel layout and pinned "
                  "apps from then too. What's there now is saved first (in ~/.cache).", box)

    def load_indicators():
        P.in_background(lambda: K.dock_settings(IND), lambda v: fill_indicators(None if isinstance(v, Exception)
                                                                               else v))
        return False

    def load_everything():
        def done(apps):
            st["all"] = apps if not isinstance(apps, Exception) else []
            fill_sides()
            fill_skip()
            fill_pins()
        P.in_background(K.installed_apps, done)
        if os.path.exists(K.RULES):                           # the dock has the rules you set, even if it was
            P.in_background(lambda: K.push_rules(dict(r)))  # repaired or restored since
        load_apps()
        show_upkeep()
        fill_kinds()
        fill_sides()
        load_indicators()
        show_dock_state()
        fill_backups()
        show_kind()
        return False

    fill_apps()
    fill_skip()
    GLib.idle_add(load_everything)
    return pg
