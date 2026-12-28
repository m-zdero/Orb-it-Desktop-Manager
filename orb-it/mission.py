"""Mission Control: the one box that does the thing.

Like the orbs' pages it opens with Open, Restart and Stop, and a line with whether the launcher is running and its
shortcut (click it to change it). Then how it answers (Steps, Your own words, Web search, Where it looks, the search
bar's words, Try a query) and its window (Look, Upkeep). The workings are in mission_core; its own files are in
/customizations/mission-control."""
import datetime
import os
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import parts as P  # noqa: E402
from parts import button, card, dot, label, row  # noqa: E402
import mission_core as K  # noqa: E402
import mission_control_icons as ZI  # noqa: E402  (/customizations/mission-control, on the path through mission_core)

STEP_NAMES = {}
MODS = (("Super", ("Super_L", "Super_R", "Meta_L", "Meta_R")), ("Ctrl", ("Control_L", "Control_R")),
        ("Alt", ("Alt_L", "Alt_R", "ISO_Level3_Shift")), ("Shift", ("Shift_L", "Shift_R")))
KEY_NAMES = {"space": "Space", "Return": "Return", "Tab": "Tab", "BackSpace": "Backspace", "Delete": "Del",
             "Insert": "Ins", "Home": "Home", "End": "End", "Page_Up": "PgUp", "Page_Down": "PgDown",
             "Left": "Left", "Right": "Right", "Up": "Up", "Down": "Down", "grave": "`", "minus": "-",
             "equal": "=", "period": ".", "comma": ",", "slash": "/", "semicolon": ";", "apostrophe": "'",
             "bracketleft": "[", "bracketright": "]", "backslash": "\\", "Print": "Print", "Menu": "Menu"}


def _entry(placeholder, width=None):
    e = Gtk.Entry()
    e.set_placeholder_text(placeholder)
    e.get_style_context().add_class("txt")
    if width:
        e.set_width_chars(width)
    return e


def _scrolled(child, height):
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_size_request(-1, height)
    sc.set_can_focus(False)                  # (the keyboard goes to what's in it; an empty list isn't a stop)
    sc.add(child)
    return sc


def _small(text, cb, tip=None):
    b = button(text, cb)
    b.get_style_context().add_class("chipx")
    if tip:
        b.set_tooltip_text(tip)
    return b


FOLDER_ROW_H = 40          # a folder in Where it looks: one line or two, every row the same


def _home(p):
    return p.replace(os.path.expanduser("~"), "~", 1) if p.startswith(os.path.expanduser("~")) else p


def key_name(keyval):
    """A key as Orb-it writes it in a shortcut (Space, F12, A…), or None for one it can't use."""
    n = Gdk.keyval_name(keyval) or ""
    if n in KEY_NAMES:
        return KEY_NAMES[n]
    if len(n) == 1:
        return n.upper()
    if n.startswith("F") and n[1:].isdigit():
        return n
    return None


def focus_soon(w):
    """The cursor into w once GTK has placed it: a widget that has only just been shown has no place yet,
    and focusing it then scrolls the page to the top."""
    def place(*_):
        if w.get_mapped():
            w.grab_focus()
        return False
    if w.get_mapped() and w.get_allocated_height() > 1:
        w.grab_focus()
        return
    hid = {"id": 0}

    def once(*_):
        w.disconnect(hid["id"])
        GLib.idle_add(place)
    hid["id"] = w.connect("size-allocate", once)


def launcher_strip(win, change):
    """Running · memory · up · shortcut, as on the orbs' pages, for the launcher. Click the shortcut to change it
    (change() opens Mission Control's own shortcut sheet: Super on its own works there, unlike the orbs')."""
    import pages as PG
    box = Gtk.FlowBox()
    box.set_selection_mode(Gtk.SelectionMode.NONE)
    box.set_column_spacing(28)
    box.set_row_spacing(8)
    box.set_max_children_per_line(4)
    box.get_style_context().add_class("card")
    run_d = dot(PG.GREEN)
    run_l = label("…")
    r = Gtk.Box(spacing=8)
    r.pack_start(run_d, False, False, 0)
    r.pack_start(run_l, False, False, 0)
    box.add(r)
    mem = label("", markup=True)
    up = label("", markup=True)
    box.add(mem)
    box.add(up)
    sc = Gtk.Box(spacing=10)
    sc.pack_start(label("Shortcut", "sub"), False, False, 0)
    ev = Gtk.EventBox()
    ev.set_visible_window(False)
    kbd = label("Looking…", "kbd")
    ev.add(kbd)
    ev.set_tooltip_text("Click to change")
    ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
    ctx = kbd.get_style_context()
    ctx.add_class("kbdbtn")
    ev.connect("enter-notify-event", lambda *_: ctx.add_class("hover"))
    ev.connect("leave-notify-event", lambda *_: ctx.remove_class("hover"))
    ev.connect("button-press-event", lambda _w, e: (change(), True)[1] if e.button == 1 else False)
    P.keyable(ev, ctx, change)                       # Enter or Space on it, too
    sc.pack_start(ev, False, False, 0)
    sc.set_halign(Gtk.Align.END)
    box.add(sc)
    for ch in box.get_children():
        ch.set_can_focus(False)

    def show():
        pids, mb, secs = win.status.procs.get("mission", ([], 0, 0))
        off = not pids and "mission" in win.status.off_map
        run_d.set_color(PG.GREEN if pids else ("#93a1ac" if off else PG.RED))
        run_l.set_text("Running" if pids else ("Off · not on the Trajectory map" if off else "Not running"))
        sub = '<span foreground="#93a1ac">{}</span> {}'
        mem.set_markup(sub.format("Memory", f"{mb} MB" if pids else "—"))
        up.set_markup(sub.format("Up", PG.O.age(secs) if pids else "—"))
    win.status.listeners.append(show)
    show()
    return box, kbd


def mission(win):
    import pages as PG
    pg = PG.page_box()
    blurb = "A search that knows what you need."
    if not K.available():
        pg.pack_start(PG.header("mission", "Mission Control", blurb), False, False, 0)
        pg.pack_start(label(f"The launcher isn't set up here: {K.ZL} is missing.", "sub", wrap=True), False, False, 0)
        return pg

    def act(fn, says):
        if fn is not K.stop and "mission" in win.status.off_map:
            win.say("Mission Control isn't on the Trajectory map: put it there and it starts", 6)
            return
        win.say(says)
        P.in_background(fn, lambda r: (win.say(r[1] if not isinstance(r, Exception) else str(r)), win.status.tick()))
    pg.pack_start(PG.header("mission", "Mission Control", blurb, (
        button("Open", lambda: act(K.open_launcher, "Opening the launcher…")),
        button("Restart", lambda: act(K.restart, "Restarting the launcher…")),
        button("Stop", lambda: act(K.stop, "Stopping the launcher…")))), False, False, 0)
    strip, sh_now = launcher_strip(win, lambda: shortcut_sheet())
    pg.pack_start(strip, False, False, 0)
    for sid, name, about in K.Z.STEPS:
        STEP_NAMES[sid] = name
    st = {"cfg": K.load(), "apps": None}
    builtin = K.builtin_words()

    pg.pack_start(label("HOW IT ANSWERS", "h"), False, False, 0)
    grid, (left, right) = PG.columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    pg.pack_start(label("ITS WINDOW", "h"), False, False, 0)
    grid2, (wleft, wright) = PG.columns(0, 0)
    pg.pack_start(grid2, False, False, 0)

    def save(msg="Saved"):
        K.save(st["cfg"])
        win.say(msg)

    # ------------------------------------------------------------------ Steps
    sc = card("Steps")
    sc.pack_start(label("The launcher tries these in order and does the first that fits. Turn one off to skip it; "
                        "drag one by its handle to change the order.", "sub", wrap=True), False, False, 0)
    steps_box = Gtk.ListBox()                # drag a row by its handle (⠿) to move it, as the System orb's rings
    steps_box.set_selection_mode(Gtk.SelectionMode.NONE)
    steps_box.get_style_context().add_class("rings")
    sc.pack_start(steps_box, False, False, 0)
    left.pack_start(sc, False, False, 0)
    about = {sid: a for sid, _n, a in K.Z.STEPS}
    targets = [Gtk.TargetEntry.new("MISSION_STEP", Gtk.TargetFlags.SAME_APP, 0)]

    def fill_steps(focus_id=None):
        for c in steps_box.get_children():
            steps_box.remove(c)
        steps = st["cfg"]["steps"]
        for i, s in enumerate(steps):
            steps_box.add(step_row(i, s))
        steps_box.show_all()
        if focus_id:                         # (moved from the keyboard: keep the focus on the step that moved)
            r = next((r for r in steps_box.get_children() if r.step_id == focus_id), None)
            if r:
                r.switch.grab_focus()

    def step_row(i, s):
        r = Gtk.ListBoxRow()
        r.step_id = s["id"]
        r.set_activatable(False)
        line = Gtk.Box(spacing=6)
        handle = Gtk.EventBox()              # only the handle starts a drag
        handle.set_tooltip_text("Drag to move (or Ctrl+↑ and Ctrl+↓ from the keyboard)")
        grip = label("⠿", "sub")
        grip.set_margin_start(2)
        grip.set_margin_end(6)
        handle.add(grip)
        line.pack_start(handle, False, False, 0)
        sw = Gtk.Switch()
        sw.set_active(s["on"])
        sw.connect("notify::active", lambda w, _p, sid=s["id"]: set_on(sid, w.get_active()))
        r.switch = sw
        line.pack_start(row(f"{i + 1}.  {STEP_NAMES[s['id']]}", about[s["id"]], sw), True, True, 0)
        r.add(line)
        handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.MOVE)
        handle.connect("drag-begin", drag_icon, r)
        handle.connect("drag-data-get", lambda w, ctx, data, _i, _t: data.set(data.get_target(), 8, r.step_id.encode()))
        handle.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "grab")))
        r.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, targets, Gdk.DragAction.MOVE)
        r.connect("drag-motion", lambda w, ctx, x, y, t: (steps_box.drag_highlight_row(w), False)[1])
        r.connect("drag-leave", lambda *_: steps_box.drag_unhighlight_row())
        r.connect("drag-data-received", dropped)
        return r

    def drag_icon(_w, ctx, r):
        import cairo
        import pages as PG
        a = r.get_allocation()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, a.width), max(1, a.height))
        cr = cairo.Context(surf)
        h = PG.THEME.color("card", "#182127")
        cr.set_source_rgba(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)), 0.95)
        cr.paint()
        r.draw(cr)
        Gtk.drag_set_icon_surface(ctx, surf)

    def dropped(target, ctx, _x, y, data, _info, t):
        src_id = data.get_data().decode() if data.get_data() else ""
        steps_box.drag_unhighlight_row()
        ids = [x["id"] for x in st["cfg"]["steps"]]
        if src_id not in ids or src_id == target.step_id:
            Gtk.drag_finish(ctx, False, False, t)
            return
        to = ids.index(target.step_id) + (1 if y > target.get_allocated_height() / 2 else 0)
        if ids.index(src_id) < to:
            to -= 1
        Gtk.drag_finish(ctx, True, False, t)
        GLib.idle_add(lambda: (move_to(src_id, to), False)[1])    # (not inside the drop: the rows are rebuilt)

    def keys(_w, ev):
        """Ctrl+↑ / Ctrl+↓ on a step (its switch focused) moves it earlier or later."""
        if not ev.state & Gdk.ModifierType.CONTROL_MASK or ev.keyval not in (Gdk.KEY_Up, Gdk.KEY_Down):
            return False
        r = steps_box.get_focus_child()
        if r is None:
            return False
        ids = [x["id"] for x in st["cfg"]["steps"]]
        to = ids.index(r.step_id) + (-1 if ev.keyval == Gdk.KEY_Up else 1)
        if 0 <= to < len(ids):
            move_to(r.step_id, to, keep_focus=True)
        return True
    steps_box.connect("key-press-event", keys)

    def set_on(sid, on):
        for s in st["cfg"]["steps"]:
            if s["id"] == sid:
                s["on"] = on
        save(f"{STEP_NAMES[sid]}: {'on' if on else 'off'}")

    def move_to(sid, to, keep_focus=False):
        steps = st["cfg"]["steps"]
        i = next(n for n, x in enumerate(steps) if x["id"] == sid)
        if i == to:
            return
        steps.insert(to, steps.pop(i))
        save(f"{STEP_NAMES[sid]} is step {to + 1} now")
        fill_steps(sid if keep_focus else None)

    # ------------------------------------------------------------------ Your own words
    wc = card("Quick words")
    wc.pack_start(label("Create your own search criteria to open specific files, folders, or links.", "sub",
                        wrap=True), False, False, 0)
    words_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    wc.pack_start(words_box, False, False, 0)
    add_w = button("+  Add a word", lambda: word_sheet())
    add_w.set_halign(Gtk.Align.START)
    wc.pack_start(add_w, False, False, 0)
    right.pack_start(wc, False, False, 0)

    def app_name(did):
        for a in st["apps"] or []:
            if a["id"] == did or a["id"] == did + ".desktop":
                return a["name"]
        return did[:-8] if did.endswith(".desktop") else did

    def word_text(w):
        k, t = w["kind"], w["target"]
        return {"app": f"Opens {app_name(t)}", "site": f"Opens {t}", "folder": f"Opens {_home(t)}",
                "command": f"Runs {t}"}[k]

    def fill_words():
        for c in words_box.get_children():
            words_box.remove(c)
        if not st["cfg"]["words"]:
            words_box.pack_start(label("None yet", "sub"), False, False, 0)
        for w in st["cfg"]["words"]:
            ctl = Gtk.Box(spacing=4)
            ctl.pack_start(_small("Edit", lambda w=w: word_sheet(w)), False, False, 0)
            ctl.pack_start(_small("×", lambda w=w: forget_word(w), f"Forget “{w['word']}”"), False, False, 0)
            sub = word_text(w) + ("  ·  replaces the launcher's own" if w["word"] in builtin else "")
            words_box.pack_start(row(f"“{w['word']}”", sub, ctl), False, False, 0)
        words_box.show_all()

    def forget_word(w):
        st["cfg"]["words"] = [x for x in st["cfg"]["words"] if x["word"] != w["word"]]
        save(f"Forgot “{w['word']}”")
        fill_words()

    def word_sheet(old=None):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        word = _entry("A word or a few (mail, work notes…)")
        box.pack_start(word, False, False, 0)
        kind = Gtk.ComboBoxText()
        for k, text in K.Z.KINDS:
            kind.append(k, text)
        box.pack_start(kind, False, False, 0)
        stack = Gtk.Stack()
        stack.set_homogeneous(False)
        box.pack_start(stack, False, False, 0)
        warn = label("", "sub", wrap=True)
        box.pack_start(warn, False, False, 0)
        # an app: pick it from the list
        ab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        find = Gtk.SearchEntry()
        find.set_placeholder_text("Find an app")
        ab.pack_start(find, False, False, 0)
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        lb.get_style_context().add_class("rings")
        ab.pack_start(_scrolled(lb, 180), False, False, 0)
        stack.add_named(ab, "app")
        for a in st["apps"] or []:
            r_ = Gtk.ListBoxRow()
            r_.app = a
            lbl = label(a["name"])
            lbl.set_margin_top(4)
            lbl.set_margin_bottom(4)
            lbl.set_margin_start(6)
            r_.add(lbl)
            lb.add(r_)
        lb.set_filter_func(lambda r_: not find.get_text().strip() or
                           find.get_text().strip().lower() in r_.app["name"].lower())
        find.connect("search-changed", lambda *_: lb.invalidate_filter())
        site = _entry("mail.proton.me, https://…")
        stack.add_named(site, "site")
        fb = Gtk.Box(spacing=8)
        folder = _entry("~/Documents/Notes")
        fb.pack_start(folder, True, True, 0)

        def choose_folder():
            dlg = Gtk.FileChooserNative.new("A folder for this word", win, Gtk.FileChooserAction.SELECT_FOLDER,
                                            "Use", "Cancel")
            if dlg.run() == Gtk.ResponseType.ACCEPT:
                folder.set_text(_home(dlg.get_filename()))
        fb.pack_start(button("Choose…", choose_folder), False, False, 0)
        stack.add_named(fb, "folder")
        cb_ = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        command = _entry("~/bin/sync-notes.sh")
        cb_.pack_start(command, False, False, 0)
        cb_.pack_start(label("It runs in the background, with no window. For a terminal, start what you type "
                             "with $ instead.", "sub", wrap=True), False, False, 0)
        stack.add_named(cb_, "command")

        def kind_changed(*_):
            stack.set_visible_child_name(kind.get_active_id() or "app")
        kind.connect("changed", kind_changed)

        def word_changed(*_):
            w = " ".join(word.get_text().lower().split())
            warn.set_text(f"The launcher knows “{w}” itself: yours replaces it." if w in builtin else "")
        word.connect("changed", word_changed)
        if old:
            word.set_text(old["word"])
            kind.set_active_id(old["kind"])
            {"site": site, "folder": folder, "command": command}.get(old["kind"], Gtk.Entry()).set_text(old["target"])
            if old["kind"] == "app":
                for r_ in lb.get_children():
                    if r_.app["id"] in (old["target"], old["target"] + ".desktop"):
                        lb.select_row(r_)
        else:
            kind.set_active_id("app")
        kind_changed()

        def keep(*_):
            w = " ".join(word.get_text().lower().split())
            k = kind.get_active_id()
            if not w:
                warn.set_text("Give it a word")
                return
            if k == "app":
                r_ = lb.get_selected_row()
                target = r_.app["id"] if r_ is not None else ""
            else:
                target = {"site": site, "folder": folder, "command": command}[k].get_text().strip()
            if not target:
                warn.set_text({"app": "Pick an app", "site": "Type the website", "folder": "Choose a folder",
                               "command": "Type the command"}[k])
                return
            others = [x for x in st["cfg"]["words"] if x["word"] not in (w, (old or {}).get("word"))]
            pos = next((i for i, x in enumerate(st["cfg"]["words"]) if old and x["word"] == old["word"]), len(others))
            others.insert(min(pos, len(others)), {"word": w, "kind": k, "target": target})
            st["cfg"]["words"] = others
            win._close_sheet()
            save(f"“{w}”: {word_text(others[min(pos, len(others) - 1)]).lower()}")
            fill_words()
        word.connect("activate", keep)
        win.sheet("Edit a word" if old else "A word of your own", None, box,
                  [button("Save", keep, primary=True)])
        word.grab_focus()

    # ------------------------------------------------------------------ Web search
    web = card("Web search")
    web.pack_start(label("The last step: if nothing else fits it searches the web.", "sub",
                         wrap=True), False, False, 0)
    engine = Gtk.ComboBoxText()
    for k, (name, _url) in K.Z.ENGINES.items():
        engine.append(k, name)
    engine.append("custom", "Custom search engine…")
    web.pack_start(row("Search with", None, engine), False, False, 0)
    custom = _entry("https://example.com/search?q=%s")
    custom_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    custom_row.pack_start(custom, False, False, 0)
    custom_note = label("The link a search goes to, with %s where your search terms go. Enter keeps it.", "sub",
                        wrap=True)
    custom_row.pack_start(custom_note, False, False, 0)
    web.pack_start(custom_row, False, False, 0)
    browser = Gtk.ComboBoxText()
    web.pack_start(row("Open it in", None, browser), False, False, 0)
    left.pack_start(web, False, False, 0)
    web_quiet = {"on": False}

    def fill_web():
        web_quiet["on"] = True
        cfg = st["cfg"]
        engine.set_active_id(cfg["engine"])
        custom.set_text(cfg["engine_url"])
        custom_row.set_visible(cfg["engine"] == "custom")
        browser.remove_all()
        choices = K.Z.browsers()
        for v, name in choices:
            browser.append(v, name)
        if cfg["browser"] not in [v for v, _n in choices]:
            browser.append(cfg["browser"], ("Zen Twilight" if cfg["browser"] == "zen" else cfg["browser"])
                           + " (not installed: links open in your default browser)")
        browser.set_active_id(cfg["browser"])
        web_quiet["on"] = False

    def engine_changed(*_):
        if web_quiet["on"]:
            return
        e = engine.get_active_id()
        custom_row.set_visible(e == "custom")
        custom_row.show_all() if e == "custom" else None
        if e == "custom":
            if "%s" in custom.get_text():
                keep_custom()
            else:
                focus_soon(custom)
            return
        st["cfg"]["engine"] = e
        save(f"Searches go to {K.Z.ENGINES[e][0]}")

    def keep_custom(*_):
        url = custom.get_text().strip()
        if "%s" not in url or not url.startswith(("http://", "https://")):
            custom_note.set_text("It needs to start with https:// and have %s where your search terms go.")
            return
        custom_note.set_text("The link a search goes to, with %s where your search terms go. Enter keeps it.")
        st["cfg"]["engine"], st["cfg"]["engine_url"] = "custom", url
        save("Searches go to your own link")
    engine.connect("changed", engine_changed)
    custom.connect("activate", keep_custom)

    def browser_changed(*_):
        if web_quiet["on"] or not browser.get_active_id():
            return
        st["cfg"]["browser"] = browser.get_active_id()
        save(f"Links open in {browser.get_active_text()}")
    browser.connect("changed", browser_changed)

    # ------------------------------------------------------------------ Where it looks
    wl = card("Where it looks")
    wl.pack_start(label("File names", "rowlabel"), False, False, 0)
    roots_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    wl.pack_start(roots_box, False, False, 0)
    depth_adj = Gtk.Adjustment(value=4, lower=1, upper=8, step_increment=1)
    depth = Gtk.SpinButton(adjustment=depth_adj, digits=0)
    wl.pack_start(row("How deep", "Folders inside folders it goes into", depth), False, False, 0)
    text_in = label("Text in files", "rowlabel")
    text_in.set_margin_top(10)                            # (a heading: more room above it than below)
    wl.pack_start(text_in, False, False, 0)
    content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    wl.pack_start(content_box, False, False, 0)
    right.pack_start(wl, False, False, 0)

    def fill_where():
        for box_, key in ((roots_box, "file_roots"), (content_box, "content_dirs")):
            for c in box_.get_children():
                box_.remove(c)
            for d in st["cfg"][key]:
                there = os.path.isdir(K.Z.expand(d))
                folder = row(_home(K.Z.expand(d)), None if there else "Not there", _small(
                    "×", lambda d=d, key=key: drop_dir(key, d), "Don't look here"))
                folder.set_size_request(-1, FOLDER_ROW_H)       # the same height, with "Not there" under it or not
                box_.pack_start(folder, False, False, 0)
            add = button("+  Add a folder", lambda key=key: add_dir(key))
            add.set_halign(Gtk.Align.START)
            add.set_margin_top(2)
            box_.pack_start(add, False, False, 0)
            box_.show_all()
        depth_adj.set_value(st["cfg"]["file_depth"])

    def drop_dir(key, d):
        st["cfg"][key] = [x for x in st["cfg"][key] if x != d]
        save(f"Not looking in {_home(K.Z.expand(d))}")
        fill_where()

    def add_dir(key):
        dlg = Gtk.FileChooserNative.new("A folder to look in", win, Gtk.FileChooserAction.SELECT_FOLDER, "Add",
                                        "Cancel")
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            d = _home(dlg.get_filename())
            if d not in st["cfg"][key]:
                st["cfg"][key].append(d)
                save(f"Looking in {d} too")
                fill_where()

    def depth_changed(*_):
        n = int(depth_adj.get_value())
        if n != st["cfg"]["file_depth"]:
            st["cfg"]["file_depth"] = n
            save(f"File names: {n} folders deep")
    depth_adj.connect("value-changed", depth_changed)

    # ------------------------------------------------------------------ the search bar's words
    bar = card("Search bar")
    bar.pack_start(label("Search prompt", "sub", wrap=True),
                   False, False, 0)
    bar_mode = Gtk.ComboBoxText()
    for v, text in K.Z.BAR_MODES:
        bar_mode.append(v, text)
    bar.pack_start(bar_mode, False, False, 0)
    deity = Gtk.ComboBoxText()
    by_name = sorted(K.Z.DEITIES, key=lambda d: d[0].lower())
    for name, where, of in by_name:
        deity.append(name, f"{name}  ·  {K.Z.DESCRIPTIONS.get(name) or f'{where}, {of}'}")
    bar.pack_start(deity, False, False, 0)
    own_box = Gtk.Box(spacing=8)
    ph = _entry("Custom prompt")
    own_box.pack_start(ph, True, True, 0)
    own_box.pack_start(button("Save", lambda: keep_ph(), primary=True), False, False, 0)
    bar.pack_start(own_box, False, False, 0)
    # your own icon, for the orb, with your own words
    oi = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    oi_top = Gtk.Box(spacing=10)
    oi_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    oi_text.pack_start(label("Icon in the orb", "rowlabel"), False, False, 0)
    oi_text.pack_start(label("Shown while it opens and closes", "sub"), False, False, 0)
    oi_top.pack_start(oi_text, True, True, 0)
    oi_prev = Gtk.Box()
    oi_top.pack_start(oi_prev, False, False, 0)
    oi_kind = Gtk.ComboBoxText()
    try:
        import icon_trace as IT
    except Exception:
        IT = None
    def fill_kinds():
        """The icon choices; the AI ones only while AI options show (hideai / showai, live)."""
        quiet, bar_st["quiet"] = bar_st["quiet"], True
        cur = st["cfg"]["own_icon_kind"]
        oi_kind.remove_all()
        hidden = IT is None or P.ai_hidden()
        for v, text in K.Z.ICON_KINDS:
            if v.startswith("ai_") and hidden:
                continue
            oi_kind.append(v, text)
        if hidden and cur.startswith("ai_") and st["cfg"]["own_icon_value"]:
            oi_kind.append(cur, "The drawing you kept")          # (it still shows in the orb)
        oi_kind.set_active_id(cur if oi_kind.get_model() and any(r[1] == cur for r in oi_kind.get_model())
                              else "none")
        bar_st["quiet"] = quiet
        show_icon()
    oi_top.pack_start(oi_kind, False, False, 0)
    oi.pack_start(oi_top, False, False, 0)
    oi_deity = Gtk.ComboBoxText()
    for name, where, of in by_name:
        oi_deity.append(name, f"{name}  ·  {ZI.ICONS[name][0]}")
    oi.pack_start(oi_deity, False, False, 0)
    oi_letters = Gtk.Box(spacing=8)
    oi_letters_e = _entry("Up to 3 letters", 12)
    oi_letters_e.set_max_length(3)
    oi_letters.pack_start(oi_letters_e, True, True, 0)
    oi_letters.pack_start(button("Use", lambda: keep_icon("letters", oi_letters_e.get_text().strip())), False,
                          False, 0)
    oi.pack_start(oi_letters, False, False, 0)
    oi_file = Gtk.Box(spacing=8)
    oi_file_note = label("An SVG picture: a one-colour line drawing suits the orb best.", "sub", wrap=True)
    oi_file.pack_start(oi_file_note, True, True, 0)
    oi_file.pack_start(button("Choose…", lambda: choose_icon_file()), False, False, 0)
    oi.pack_start(oi_file, False, False, 0)
    oi_ai = Gtk.Box(spacing=8)
    oi_ai_note = label("", "sub", wrap=True)
    oi_ai.pack_start(oi_ai_note, True, True, 0)
    oi_who = Gtk.ComboBoxText()
    oi_ai.pack_start(oi_who, False, False, 0)
    oi_ask = button("Ask", lambda: ai_go())
    oi_ai.pack_start(oi_ask, False, False, 0)
    oi.pack_start(oi_ai, False, False, 0)
    bar.pack_start(oi, False, False, 0)

    # ---- an agent draws the orb's icon: from your words, or tracing a picture (it can only look)
    def ai_agents():
        return [x for x in PG.INBOX.get("agents") or []
                if PG.kind_of(x) in PG.AGENT_TYPES and PG.installed(PG.kind_of(x))]

    def fill_ai():
        ags = ai_agents()
        oi_who.remove_all()
        for a in ags:
            oi_who.append(a, PG.display(a))
        oi_who.set_active(0)
        oi_who.set_visible(len(ags) > 1)
        k = st["cfg"]["own_icon_kind"]
        if not ags:
            oi_ai_note.set_text("Add an agent on the Inbox page first")
        elif k == "ai_words":
            oi_ai_note.set_text("It draws a pictogram for your words. You see it before it's used")
        else:
            oi_ai_note.set_text("Choose a picture: it traces it as a pictogram. You see it before it's used")
        oi_ask.set_label(("Ask " + PG.display(ags[0]) if len(ags) == 1 else "Ask") if k == "ai_words" else
                         "Choose a picture…")
        oi_ask.set_sensitive(bool(ags))

    def ai_go():
        k = st["cfg"]["own_icon_kind"]
        aid = oi_who.get_active_id()
        if not aid:
            return
        if k == "ai_words":
            words = st["cfg"]["placeholder"].strip() or ph.get_text().strip()
            if not words:
                win.say("Type your words and Save first: it draws from them")
                return
            work = IT.fresh_work("orb-words")
            ai_start(aid, k, work, None, IT.brief_words(words))
            return
        dlg = Gtk.FileChooserNative.new("A picture to trace", win, Gtk.FileChooserAction.OPEN, "Trace", "Cancel")
        flt = Gtk.FileFilter()
        flt.set_name("Pictures")
        for pat in ("*.png", "*.jpg", "*.jpeg", "*.svg", "*.webp", "*.gif", "*.bmp"):
            flt.add_pattern(pat)
        dlg.add_filter(flt)
        if dlg.run() != Gtk.ResponseType.ACCEPT:
            return
        src = dlg.get_filename()

        def ready():
            return IT.prepare("orb-picture", src, src if src.lower().endswith(".svg") else None)

        def go(r):
            if isinstance(r, Exception):
                win.say(f"Couldn't open that picture: {r}")
                return
            work, png = r
            ai_start(aid, k, work, png, IT.brief_picture(work))
        P.in_background(ready, go)

    def ai_start(aid, k, work, png, brief, previous=None, note=None):
        kind, name, env = PG.kind_of(aid), PG.display(aid), PG.account_env(aid)
        box = Gtk.Box(spacing=12)
        spin = Gtk.Spinner()
        spin.start()
        box.pack_start(spin, False, False, 0)
        status = label(f"Checking {name} is signed in…", "sub", wrap=True)
        box.pack_start(status, True, True, 0)
        win.sheet(f"{name}: an icon for the orb", "This usually takes a minute or two. It can only look; Cancel "
                  "stops it.", box)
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
            GLib.idle_add(lambda: (ai_result(aid, k, work, png, brief, res) if win._sheet is sheet else None,
                                   False)[1])

        def signed(r):
            if win._sheet is not sheet:
                return
            if isinstance(r, Exception) or r[0] is False:
                ai_result(aid, k, work, png, brief, {"error": f"{name} isn't signed in. Sign in on the Inbox page, "
                                                              "then try again."})
                return
            ex = [(n, ZI.ICONS[n][1]) for n in ("Athena", "Hermes", "Tenjin", "Odin")]
            j = IT.Job("the orb", None, kind, PG.installed(kind), name, env, work, png, 1.75, ex, previous, note,
                       brief=brief)
            job["j"] = j
            j.start(say, done)
        P.in_background(lambda: PG.signin_state(aid, env or None), signed)

    def ai_result(aid, k, work, png, brief, res):
        name = PG.display(aid)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        log = res.get("log")
        said = button("What it said", lambda *_: P.in_background(lambda: P.run(["xdg-open", log], timeout=20)))
        body = res.get("body") or ""
        if not body:
            box.pack_start(label(res.get("error") or "No drawing came back", "sub", wrap=True), False, False, 0)
            win.sheet("No icon this time", None, box, ([said] if log else []) +
                      [button("Try again", lambda: ai_start(aid, k, work, png, brief))])
            return
        svg = K.Z.orb_icon({"placeholder_mode": "own", "own_icon_kind": "ai_words", "own_icon_value": body}, None,
                           "#e6eef3")
        pics = Gtk.Box(spacing=18)
        pics.set_halign(Gtk.Align.CENTER)
        if png:
            from gi.repository import GdkPixbuf
            try:
                img = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(png, 64, 64))
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                v.pack_start(img, False, False, 0)
                v.pack_start(label("Your picture", "sub", xalign=0.5), False, False, 0)
                pics.pack_start(v, False, False, 0)
            except Exception:
                pass
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        v.pack_start(P.Picture(svg, 64, ring="#8ec5fc", inner=0.6), False, False, 0)
        v.pack_start(label("In the orb", "sub", xalign=0.5), False, False, 0)
        pics.pack_start(v, False, False, 0)
        box.pack_start(pics, False, False, 0)
        for p_ in res.get("problems") or []:
            box.pack_start(label("•  " + p_, "sub", wrap=True), False, False, 0)
        cr_ = Gtk.Box(spacing=8)
        change = _entry("Change something (simpler, rounder…)")
        cr_.pack_start(change, True, True, 0)

        def redo(*_):
            t = " ".join(change.get_text().split())[:300]
            if t:
                ai_start(aid, k, work, png, brief, previous=body, note=t)
        change.connect("activate", redo)
        cr_.pack_start(button("Draw again", redo), False, False, 0)
        box.pack_start(cr_, False, False, 0)

        def use():
            win._close_sheet()
            keep_icon(k, body)
        win.sheet(f"{name} drew an icon for the orb", None if res.get("ok") else
                  "It isn't quite right yet: use it anyway, or ask for a change.", box,
                  ([said] if log else []) + [button("Use it", use, primary=True)])
    prev = Gtk.Box(spacing=10)
    prev_pic = Gtk.Box()
    prev.pack_start(prev_pic, False, False, 0)
    bar_preview = label("", "sub", wrap=True)
    prev.pack_start(bar_preview, True, True, 0)
    another = _small("Another", lambda: show_bar(new=True), "Show another example")
    prev.pack_start(another, False, False, 0)
    bar.pack_start(prev, False, False, 0)
    size = Gtk.ComboBoxText()
    for v, text, _k in K.Z.BAR_SIZES:
        size.append(v, text)
    bar.pack_start(row("Text size", "The words before you type, and what you type", size), False, False, 0)
    left.pack_start(bar, False, False, 0)
    bar_st = {"quiet": True, "example": None}
    for w in (deity, own_box, another, oi, oi_deity, oi_letters, oi_file, oi_ai, oi_who):   # (by mode, not show_all)
        w.set_no_show_all(True)
    for box_ in (own_box, oi, oi_letters, oi_file, oi_ai):
        for w in box_.get_children():
            if w not in (oi_deity, oi_letters, oi_file, oi_ai, oi_who):
                w.show_all()

    def show_icon():
        cfg = st["cfg"]
        kind = cfg["own_icon_kind"]
        oi.set_visible(cfg["placeholder_mode"] == "own")
        oi_deity.set_visible(kind == "deity")
        oi_letters.set_visible(kind == "letters")
        oi_file.set_visible(kind == "file")
        oi_ai.set_visible(kind in ("ai_words", "ai_picture") and IT is not None and not P.ai_hidden())
        if kind in ("ai_words", "ai_picture"):
            fill_ai()
        for c in oi_prev.get_children():
            oi_prev.remove(c)
        svg = K.Z.orb_icon(dict(cfg, placeholder_mode="own"), None, "#e6eef3")
        if svg:
            pic = P.Picture(svg, 40, ring="#8ec5fc", inner=0.62)
            oi_prev.pack_start(pic, False, False, 0)
            pic.show()

    def keep_icon(kind, value):
        if kind == "letters" and not value:
            focus_soon(oi_letters_e)
            return
        st["cfg"]["own_icon_kind"], st["cfg"]["own_icon_value"] = kind, value
        save({"none": "The orb has no icon", "deity": f"The orb shows {value}'s pictogram",
              "letters": f"The orb shows {value}", "file": "The orb shows your picture",
              "ai_words": "The orb shows the drawing", "ai_picture": "The orb shows the drawing"}[kind])
        show_icon()

    def icon_kind_changed(*_):
        if bar_st["quiet"]:
            return
        k = oi_kind.get_active_id()
        cfg = st["cfg"]
        if k == "none":
            keep_icon("none", "")
        elif k == "deity":
            keep_icon("deity", oi_deity.get_active_id() or "Thoth")
        else:                                            # letters, a file or a drawing: asked for first
            cfg["own_icon_kind"] = k
            if k.startswith("ai_"):
                cfg["own_icon_value"] = ""
            show_icon()
            if k == "letters":
                focus_soon(oi_letters_e)
            elif k == "file":
                choose_icon_file()

    def choose_icon_file():
        dlg = Gtk.FileChooserNative.new("A picture for the orb", win, Gtk.FileChooserAction.OPEN, "Use", "Cancel")
        flt = Gtk.FileFilter()
        flt.set_name("SVG pictures")
        flt.add_pattern("*.svg")
        dlg.add_filter(flt)
        if dlg.run() != Gtk.ResponseType.ACCEPT:
            return
        try:
            with open(dlg.get_filename(), encoding="utf-8", errors="replace") as f:
                text = f.read(200001)
        except OSError as e:
            oi_file_note.set_text(f"Couldn't read it: {e}")
            return
        if "<svg" not in text[:4000] or len(text) > 200000:
            oi_file_note.set_text("That isn't an SVG picture (or it's over 200 KB)")
            return
        oi_file_note.set_text(os.path.basename(dlg.get_filename()))
        keep_icon("file", text)

    oi_kind.connect("changed", icon_kind_changed)
    P.AI_LISTENERS.append(lambda: fill_kinds() if oi_kind.get_parent() is not None else None)
    oi_deity.connect("changed", lambda *_: None if bar_st["quiet"] else keep_icon("deity", oi_deity.get_active_id()))
    oi_letters_e.connect("activate", lambda *_: keep_icon("letters", oi_letters_e.get_text().strip()))

    def show_bar(new=False):
        cfg = st["cfg"]
        mode = cfg["placeholder_mode"]
        deity.set_visible(mode == "pick")
        own_box.set_visible(mode == "own")
        another.set_visible(mode == "random")
        show_icon()
        if mode == "random" and (new or bar_st["example"] is None):
            bar_st["example"] = K.Z.random_deity(bar_st["example"])
        for c in prev_pic.get_children():
            prev_pic.remove(c)
        if mode in ("random", "pick"):
            svg = K.Z.orb_icon(cfg, bar_st["example"], "#e6eef3")
            if svg:
                pic = P.Picture(svg, 40, ring="#8ec5fc", inner=0.62)
                prev_pic.pack_start(pic, False, False, 0)
                pic.show()
        if mode == "random":
            ex = bar_st["example"]
            bar_preview.set_text(f"For example: “{K.Z.bar_words(cfg, ex)}” {K.Z.bar_note(cfg, ex)}. A new one each "
                                 "time mission control opens.")
        elif mode == "pick":
            bar_preview.set_text(f"Shows: “{K.Z.bar_words(cfg)}” {K.Z.bar_note(cfg)}")
        else:
            bar_preview.set_text(f"Shows: “{cfg['placeholder']}”" if cfg["placeholder"] else
                                 "Type your words, then Save (saved with nothing typed, the bar stays empty)")

    def fill_bar():
        bar_st["quiet"] = True
        cfg = st["cfg"]
        bar_mode.set_active_id(cfg["placeholder_mode"])
        deity.set_active_id(cfg["placeholder_deity"])
        size.set_active_id(cfg["bar_size"])
        fill_kinds()
        oi_deity.set_active_id(cfg["own_icon_value"] if cfg["own_icon_kind"] == "deity" else "Thoth")
        if cfg["own_icon_kind"] == "letters":
            oi_letters_e.set_text(cfg["own_icon_value"])
        ph.set_text(cfg["placeholder"])
        bar_st["quiet"] = False
        show_bar()

    def mode_changed(*_):
        if bar_st["quiet"]:
            return
        m = bar_mode.get_active_id()
        st["cfg"]["placeholder_mode"] = m
        if m == "own" and not ph.get_text().strip():
            show_bar()
            focus_soon(ph)
            return
        if m == "own":
            st["cfg"]["placeholder"] = ph.get_text()
        save({"random": "Search bar: a new knowledge deity each time",
              "pick": f"Search bar: “{K.Z.bar_words(st['cfg'])}”",
              "own": f"Search bar: “{ph.get_text()}”"}[m])
        show_bar()

    def deity_changed(*_):
        if bar_st["quiet"] or not deity.get_active_id():
            return
        st["cfg"]["placeholder_deity"] = deity.get_active_id()
        save(f"Search bar: “{K.Z.bar_words(st['cfg'])}”")
        show_bar()

    def keep_ph(*_):
        st["cfg"]["placeholder_mode"] = "own"
        st["cfg"]["placeholder"] = ph.get_text()
        save("Search bar: “" + ph.get_text() + "”" if ph.get_text() else "Search bar: no words")
        show_bar()
    def size_changed(*_):
        if bar_st["quiet"] or not size.get_active_id():
            return
        st["cfg"]["bar_size"] = size.get_active_id()
        save(f"Search bar words: {size.get_active_text().lower()}")
    size.connect("changed", size_changed)
    bar_mode.connect("changed", mode_changed)
    deity.connect("changed", deity_changed)
    ph.connect("activate", keep_ph)

    # ------------------------------------------------------------------ Try a query
    tq = card("Try a query")
    tq.pack_start(label("What the launcher would do with it, with the steps and words above. Nothing is opened or run.",
                        "sub", wrap=True), False, False, 0)
    tr = Gtk.Box(spacing=8)
    q = _entry("bluetooth, 24 * 17=, quarterly budget…")
    tr.pack_start(q, True, True, 0)
    tr.pack_start(button("What would it do?", lambda: ask()), False, False, 0)
    tq.pack_start(tr, False, False, 0)
    answer_step = label("", "rowlabel", wrap=True)
    answer = label("", "sub", wrap=True)
    answer.set_selectable(True)
    for w in (answer_step, answer):                       # no room kept for an answer until there is one
        w.set_no_show_all(True)
        w.connect("notify::label", lambda w, _p: w.set_visible(bool(w.get_text())))
    tq.pack_start(answer_step, False, False, 0)
    tq.pack_start(answer, False, False, 0)
    right.pack_start(tq, False, False, 0)

    def ask(*_):
        text = q.get_text().strip()
        if not text:
            return
        answer_step.set_text("Asking the launcher…")
        answer.set_text("")

        def done(r):
            if isinstance(r, Exception):
                answer_step.set_text("The launcher couldn't say")
                answer.set_text(str(r))
                return
            sid = r.get("step")
            pos = next((i + 1 for i, s in enumerate(st["cfg"]["steps"]) if s["id"] == sid), None)
            answer_step.set_text(f"Step {pos}: {STEP_NAMES.get(sid, sid)}" if sid else "No step")
            answer.set_text(r.get("what") or "")
        P.in_background(lambda: K.explain(text), done)
    q.connect("activate", ask)

    # ------------------------------------------------------------------ the shortcut (in the line at the top)
    def show_shortcut():
        P.in_background(K.shortcut, lambda k: sh_now.set_text(
            "Can't tell" if isinstance(k, Exception) or k is None else (k if k and k != "none" else "None")))

    def shortcut_sheet():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.pack_start(label("Press the keys here, or type them (Super+Space, Ctrl+Alt+Z, Super on its own…). "
                             "Your current shortcut may open the launcher instead of reaching this: type it then.", "sub",
                             wrap=True), False, False, 0)
        keys = _entry("Super+Space")
        keys.set_text(sh_now.get_text() if sh_now.get_text() not in ("None", "Can't tell", "Looking…") else "")
        box.pack_start(keys, False, False, 0)
        held = {"mods": set(), "other": False}

        def pressed(_w, ev):
            n = Gdk.keyval_name(ev.keyval) or ""
            mod = next((m for m, names in MODS if n in names), None)
            if mod:
                held["mods"].add(mod)
                return True
            if n == "Escape":
                return False
            k = key_name(ev.keyval)
            if k is None:
                return True
            st_ = ev.state
            mods = [m for m, flag in (("Super", Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK),
                                      ("Ctrl", Gdk.ModifierType.CONTROL_MASK), ("Alt", Gdk.ModifierType.MOD1_MASK),
                                      ("Shift", Gdk.ModifierType.SHIFT_MASK)) if st_ & flag]
            keys.set_text("+".join(mods + [k]))
            held["other"] = True
            return True

        def released(_w, ev):
            n = Gdk.keyval_name(ev.keyval) or ""
            if any(n in names for _m, names in MODS) and not held["other"] and held["mods"]:
                keys.set_text("+".join(m for m, _names in MODS if m in held["mods"]))   # a modifier on its own
            if not any(n in names for _m, names in MODS):
                return True
            held["mods"].clear()
            held["other"] = False
            return True
        catcher = Gtk.EventBox()
        catcher.set_can_focus(True)
        catcher.add(label("Click here, then press the keys", "sub", xalign=0.5))
        catcher.get_style_context().add_class("placescreen")
        catcher.set_size_request(-1, 44)
        catcher.add_events(Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.KEY_RELEASE_MASK |
                           Gdk.EventMask.BUTTON_PRESS_MASK)
        catcher.connect("button-press-event", lambda w, e: (w.grab_focus(), True)[1])
        catcher.connect("key-press-event", pressed)
        catcher.connect("key-release-event", released)
        box.pack_start(catcher, False, False, 0)
        note = label("", "sub", wrap=True)
        box.pack_start(note, False, False, 0)

        def keep(*_):
            k = keys.get_text().strip()
            parts_ = k.split("+") if k else []
            if k and (not all(parts_) or any(" " in x for x in parts_)):
                note.set_text("Write keys joined with + (Super+Space)")
                return
            win._close_sheet()
            P.in_background(lambda: K.set_shortcut(k), lambda r: (
                win.say(r[1] if not isinstance(r, Exception) else str(r)), show_shortcut()))

        def none(*_):
            keys.set_text("")
            keep()
        win.sheet("The launcher's shortcut", None, box, [button("No shortcut", none), button("Save", keep, primary=True)])
        catcher.grab_focus()

    # ------------------------------------------------------------------ Look
    lk = card("Look")
    theme = Gtk.ComboBoxText()
    lk.pack_start(row("Theme", None, theme), False, False, 0)
    theme_note = label("", "sub", wrap=True)
    lk.pack_start(theme_note, False, False, 0)
    screen = Gtk.ComboBoxText()
    for v, text in K.SCREENS:
        screen.append(v, text)
    lk.pack_start(row("Opens on", None, screen), False, False, 0)
    orb_sw = Gtk.Switch()
    orb_sw.set_active(st["cfg"]["bar_orb"])
    lk.pack_start(row("Opens as an orb", "Off: it opens in its default shape",
                      orb_sw), False, False, 0)

    stay_sw = Gtk.Switch()
    stay_sw.set_active(st["cfg"].get("orb_always", False))
    stay_row = row("Orb always on screen", "Off: it only responds to the keyboard shortcut", stay_sw)
    lk.pack_start(stay_row, False, False, 0)
    stay_row.set_sensitive(st["cfg"]["bar_orb"])

    def orb_changed(*_):
        st["cfg"]["bar_orb"] = orb_sw.get_active()
        stay_row.set_sensitive(orb_sw.get_active())
        save("Opens as an orb, then grows into a pill" if orb_sw.get_active() else "Opens straight away")
    orb_sw.connect("notify::active", orb_changed)

    def stay_changed(*_):
        st["cfg"]["orb_always"] = stay_sw.get_active()
        save("The orb stays on screen" if stay_sw.get_active() else "The orb shows when you press the shortcut")
    stay_sw.connect("notify::active", stay_changed)
    wright.pack_start(lk, False, False, 0)
    look_quiet = {"on": True}

    def fill_look():
        look_quiet["on"] = True
        u = K.ul_settings()
        theme.remove_all()
        ths = [(n, t) for n, t in K.themes() if n != K.ORBIT_THEME]
        theme.append(K.ORBIT_THEME, "Orb-it")
        for name, title in ths:
            theme.append(name, title)
        ths = [(K.ORBIT_THEME, "")] + ths
        cur = u.get("theme-name")
        follows, syncing = K.orbit_state()
        theme_note.set_text("Orb-it keeps up with the orbs' style while Keep apps in sync is on (Universe-all)" +
                            ("" if syncing or cur != K.ORBIT_THEME else
                             ". It's off, so this is the style as it was when chosen"))
        if cur and cur not in [n for n, _t in ths]:
            theme.append(cur, cur)
        theme.set_active_id(cur or (ths[0][0] if ths else None))
        screen.set_active_id(u.get("render-on-screen") or "mouse-pointer-monitor")
        look_quiet["on"] = False

    def look_changed(key, combo, said):
        if look_quiet["on"] or not combo.get_active_id():
            return
        if combo is theme:
            want = combo.get_active_id()
            if want == K.ORBIT_THEME:
                win.say("Giving the launcher the orbs' style…")
                fn = K.use_orbit_theme
            else:
                fn = lambda: K.choose_theme(want)
            P.in_background(fn, lambda r: (win.say(said if not isinstance(r, Exception) and r[0] else
                                                   (r[1] if not isinstance(r, Exception) else str(r))),
                                           fill_look(), show_upkeep()))
            return
        K.set_ul(key, combo.get_active_id())
        P.in_background(K.restart, lambda r: (win.say(said if not isinstance(r, Exception) and r[0] else
                                                      (r[1] if not isinstance(r, Exception) else str(r))),
                                              show_upkeep()))
    theme.connect("changed", lambda *_: look_changed("theme-name", theme, f"Theme: {theme.get_active_text()}"))
    screen.connect("changed", lambda *_: look_changed("render-on-screen", screen,
                                                      f"Opens on {screen.get_active_text().lower()}"))

    # ------------------------------------------------------------------ Upkeep
    up = card("Upkeep")
    ub = Gtk.Box(spacing=8)
    ub.pack_start(button("Back up now", lambda: run(K.backup, "Backing up the launcher", "Launcher backed up")), False,
                  False, 0)
    ub.pack_start(button("Restore…", lambda: restore_sheet()), False, False, 0)
    up.pack_start(ub, False, False, 0)
    up_backups = label("", "sub", wrap=True)
    up.pack_start(up_backups, False, False, 0)
    wleft.pack_start(up, False, False, 0)

    def when(path):
        try:
            return datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%b %-d, %-I:%M %p")
        except OSError:
            return "?"

    def show_upkeep():
        win.status.tick()
        b = K.backups()
        up_backups.set_text(f"{len(b)} backup{'s' if len(b) != 1 else ''} (the latest 5 are kept)"
                            + (f" · the newest from {when(b[0])}" if b else ""))

    def run(fn, doing, done_say=None):
        win.say(doing)
        P.in_background(fn, lambda r: (win.say((done_say or r[1]) if not isinstance(r, Exception) and r[0] else
                                               "Didn't work: " + (r[1][-160:] if not isinstance(r, Exception)
                                                                  else str(r))), show_upkeep()))

    def restore_sheet():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b = K.backups()
        if not b:
            box.pack_start(label("No backups yet: Back up now makes one.", "sub"), False, False, 0)
        for path in b:
            line = Gtk.Box(spacing=8)
            line.pack_start(label(when(path)), True, True, 0)
            line.pack_end(button("Restore", lambda path=path: (win._close_sheet(), run(
                lambda: K.restore(path), "Restoring the launcher", "Launcher restored"))), False, False, 0)
            box.pack_start(line, False, False, 0)
        win.sheet("Restore the launcher", "Its scripts, its settings and words, the window's settings and shortcut. "
                  "What's there now is saved first (in ~/.cache).", box)

    def load_rest():
        def got(apps):
            st["apps"] = [] if isinstance(apps, Exception) else apps
            fill_words()
        try:
            import launchpad_core
            P.in_background(launchpad_core.installed_apps, got)
        except Exception:
            got([])
        show_shortcut()
        show_upkeep()
        fill_look()
        return False

    fill_steps()
    fill_words()
    fill_web()
    fill_where()
    GLib.idle_add(lambda: (fill_bar(), False)[1])        # (after show_all, which would show every part)
    GLib.idle_add(load_rest)
    return pg
