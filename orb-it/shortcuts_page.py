"""Orb-it's Shortcuts page: every keyboard shortcut in Hyprland, Orb-it's own and your config's, by what they're for.
Click one's keys to change them, switch it off, or add your own (orbs/common/hypr_keys.py does the work)."""
import os
import sys

from gi.repository import Gio, GLib, Gtk, Pango

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import hypr_keys as K                                  # noqa: E402
import pages as PG                                     # noqa: E402
import parts as P                                      # noqa: E402
from pages import AMBER                            # noqa: E402
from parts import button, card, label, row         # noqa: E402

BLURB = "Every shortcut in Hyprland, in one place."
WAY = "hypr-key"                                       # (pages.SHORTCUT_WAYS: how keys pressed here are checked and set)


def _entry(words):
    e = Gtk.Entry()
    e.set_placeholder_text(words)
    e.get_style_context().add_class("txt")
    return e


def shortcuts(win, inside=False):
    """inside: as a tab of the Hyprspace page, without a title of its own."""
    pg = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18) if inside else PG.page_box()
    st = {"all": [], "gone": []}
    add_btn = button("Add shortcut", lambda: add_sheet(), primary=True)
    if not inside:
        pg.pack_start(PG.header("shortcuts", "Shortcuts", BLURB, [add_btn]), False, False, 0)

    # ---------------- before the one line is in
    setup = card("Your Hyprland config")
    note = label("", "sub", wrap=True)
    setup.pack_start(label("To list and change your shortcuts, Orb-it needs one line at the top of hyprland.lua, to see "
                           "what your config sets. What you change here is written into your config, and a copy of it is "
                           "kept first.",
                           "sub", wrap=True), False, False, 0)
    go = button("Add the line", lambda: switch_on(), primary=True)
    go.set_halign(Gtk.Align.START)
    setup.pack_start(go, False, False, 0)
    setup.pack_start(note, False, False, 0)
    pg.pack_start(setup, False, False, 0)

    # ---------------- the list
    whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    top = Gtk.Box(spacing=12)
    find = _entry("Find a shortcut (what it does, or its keys: Super+Q)")
    count = label("", "sub")
    if inside:                                             # (Hyprspace's own search box finds them)
        top.pack_start(count, True, True, 0)
        count.set_xalign(0)
        top.pack_start(add_btn, False, False, 0)
    else:
        top.pack_start(find, True, True, 0)
        top.pack_start(count, False, False, 0)
    whole.pack_start(top, False, False, 0)
    cards = PG.Masonry()
    whole.pack_start(cards, False, False, 0)
    pg.pack_start(whole, False, False, 0)

    def say(r, then=None):
        ok, words = r if not isinstance(r, Exception) else (False, str(r))
        win.say(words)
        load()
        if ok and then:
            then()

    def do(fn, *a):
        P.in_background(lambda: fn(*a), say)

    def switch_on():
        go.set_sensitive(False)
        note.set_text("Asking Hyprland to read its config again…")

        def done(r):
            ok, words = r if not isinstance(r, Exception) else (False, str(r))
            go.set_sensitive(True)
            note.set_text("" if ok else words + ".")
            win.say(words)
            load()
        P.in_background(K.turn_on, done)

    def change(e, kbd):
        """Hold the new keys (as for the orbs' shortcuts); then it asks, saying what has them now."""
        PG.SHORTCUT_WAYS[WAY] = (lambda _w, text: K.check(e["id"], text, e["submap"]),
                                 lambda _w, text, override=False: K.set_keys(e["id"], text, override),
                                 "is used for “{owner}” now. Use it for “{title}” instead? The other one is switched off.")
        PG.capture_shortcut(win, WAY, e["name"], kbd, after=load)

    def line(e):
        r = Gtk.Box(spacing=10)
        r.get_style_context().add_class("row")
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_valign(Gtk.Align.CENTER)
        nm = label(e["name"], "rowlabel")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        left.pack_start(nm, False, False, 0)
        tip = "\n".join(x for x in (e["name"], e["detail"], e["where"]) if x)
        left.set_tooltip_text(tip)
        bits = []
        if e["submap"]:
            bits.append(f"In the mode “{e['submap']}”")
        if bits:
            left.pack_start(label(" · ".join(bits), "sub", wrap=True), False, False, 0)
        if e["clash"]:
            w = label(f"Also: {', '.join(e['clash'][:2])}. Both run", "sub", wrap=True, markup=False)
            w.set_markup(f'<span foreground="{AMBER}">{GLib.markup_escape_text(w.get_text(), -1)}</span>')
            left.pack_start(w, False, False, 0)
        r.pack_start(left, True, True, 0)

        def small(sign, words, cb):
            b = button(sign, cb, cls="chipx")
            b.set_tooltip_text(words)
            b.set_valign(Gtk.Align.CENTER)
            r.pack_start(b, False, False, 0)
        if e["was"]:                                           # (changed since Orb-it opened)
            small("↺", f"Undo: back to {K.shown(e['was'])}", lambda: do(K.undo, e["id"]))
        kbd = label(K.shown(e["keys"]), "kbd")
        kbd.set_valign(Gtk.Align.CENTER)
        if e["mouse"]:
            kbd.set_tooltip_text("Uses the mouse: change it in your config")
            r.pack_start(kbd, False, False, 0)
        else:
            ev = Gtk.EventBox()
            ev.set_visible_window(False)
            ev.set_valign(Gtk.Align.CENTER)
            ev.add(kbd)
            ev.set_tooltip_text("Click to change: hold the new keys for 3 seconds, then confirm")
            ctx = kbd.get_style_context()
            ctx.add_class("kbdbtn")
            ev.connect("enter-notify-event", lambda *_: ctx.add_class("hover"))
            ev.connect("leave-notify-event", lambda *_: ctx.remove_class("hover"))
            ev.connect("button-press-event", lambda _w, x: (change(e, kbd), True)[1] if x.button == 1 else False)
            P.keyable(ev, ctx, lambda: change(e, kbd))
            r.pack_start(ev, False, False, 0)
        sw = Gtk.Switch()
        sw.set_active(e["on"])
        sw.set_valign(Gtk.Align.CENTER)
        sw.set_tooltip_text("On or off")
        sw.connect("notify::active", lambda w, _: do(K.turn, e["id"], w.get_active()))
        r.pack_start(sw, False, False, 0)
        small("×", "Remove it" if e["id"].startswith("own:") else "Remove it from your Hyprland config",
              lambda: do(K.remove, e["id"]))
        if not e["on"]:
            left.set_opacity(0.55)
            kbd.set_opacity(0.55)
        return r

    def gone_line(e):
        r = Gtk.Box(spacing=10)
        r.get_style_context().add_class("row")
        nm = label(e["name"], "rowlabel")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        r.pack_start(nm, True, True, 0)
        r.pack_start(label(K.shown(e["keys"]), "sub"), False, False, 0)
        r.pack_start(button("Restore", lambda: do(K.restore, e["tag"])), False, False, 0)
        return r

    def fits(e, q):
        words = f"{e['name']} {e['detail']} {K.shown(e['keys'])} {e['submap']}".lower()
        return all(w in words or w in K.shown(e["keys"]).lower().replace("+", " ").split() for w in q.lower().split())

    def fill(*_):
        sw = pg.get_ancestor(Gtk.ScrolledWindow)               # (the list is made again: stay where you were in it)
        adj = sw.get_vadjustment() if sw is not None else None
        at = adj.get_value() if adj is not None else 0
        for ch in cards.get_children():
            cards.remove(ch)
        q = find.get_text().strip()
        here, gone = st["all"], st["gone"] if not q else []
        hits = [e for e in here if fits(e, q)]
        for g in ["Orb-it"] + K.GROUPS:
            mine = [e for e in hits if e["group"] == g]
            if not mine:
                continue
            box = card(g)
            box.set_spacing(6)
            for e in mine:
                box.pack_start(line(e), False, False, 0)
            box.show_all()
            cards.add(box)
        if gone:
            box = card("Removed")
            box.set_spacing(6)
            box.pack_start(label("They can be brought back until you close Orb-it.", "sub", wrap=True), False, False, 0)
            for e in gone:
                box.pack_start(gone_line(e), False, False, 0)
            cards.add(box)
        on, clash = sum(e["on"] for e in here), sum(1 for e in here if e["clash"])
        count.set_text((f"{len(hits)} found" if q else f"{on} on") +
                       (f" · {len(here) - on} off" if not q and on < len(here) else "") +
                       (f" · {clash} share keys" if clash else ""))
        cards.show_all()
        if adj is not None and at:
            for ms in (30, 150):
                GLib.timeout_add(ms, lambda: (adj.set_value(at), False)[1])

    def load(*_):
        def look():
            ready = K.available() and K.included()
            if ready:
                K.move_in()                                    # (changes an older Orb-it kept beside your config)
            return ready, K.entries() if ready else [], K.removed()

        def got(r):
            if isinstance(r, Exception):
                win.say(f"Shortcuts: {r}")
                return
            ready, st["all"], st["gone"] = r
            setup.set_visible(not ready)
            whole.set_visible(ready)
            add_btn.set_sensitive(ready)
            if ready:
                fill()
            if getattr(pg, "changed", None):
                pg.changed()
        P.in_background(look, got)
    find.connect("changed", fill)

    def found(q):
        """Cards of the shortcuts that fit these words, for Hyprspace's search."""
        hits = [e for e in st["all"] if fits(e, " ".join(q) if isinstance(q, list) else q)]
        out = []
        for g in ["Orb-it"] + K.GROUPS:
            mine = [e for e in hits if e["group"] == g]
            if mine:
                box = card(f"Shortcuts · {g}")
                box.set_spacing(6)
                for e in mine[:25]:
                    box.pack_start(line(e), False, False, 0)
                out.append(box)
        return out
    pg.found = found

    # ---------------- a new one
    def add_sheet():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        pick = {"app": None, "keys": None, "apps": []}
        do_ = Gtk.ComboBoxText()
        ways = {k: [d for d in K.DIRECTIONS if K.taken(st["all"], k, d) is None] for k in ("move", "swap")}
        for k, words, _lua in K.ACTIONS:                  # (not what has a shortcut already: its row is on the page)
            if ways[k] if k in ways else k in ("app", "cmd", "go", "send") or K.taken(st["all"], k) is None:
                do_.append(k, words)
        do_.set_active_id("app")
        box.pack_start(row("It should", None, do_), False, False, 0)
        fe = _entry("Find an app")
        box.pack_start(fe, False, False, 0)
        lst = Gtk.ListBox()
        lst.set_selection_mode(Gtk.SelectionMode.SINGLE)
        lst.get_style_context().add_class("picklist")
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 170)
        sc.add(lst)
        box.pack_start(sc, False, False, 0)
        arg = _entry("")
        box.pack_start(arg, False, False, 0)
        way = Gtk.ComboBoxText()
        way_row = row("Which way", None, way)
        box.pack_start(way_row, False, False, 0)
        had = label("", "sub", wrap=True)
        box.pack_start(had, False, False, 0)
        keys = label("Click, then hold the keys", "kbd")
        keys.get_style_context().add_class("kbdbtn")
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.add(keys)
        box.pack_start(row("Keys", None, ev), False, False, 0)
        why = label("", "sub", wrap=True)
        box.pack_start(why, False, False, 0)
        ok = button("Add", lambda: save(), primary=True)

        def fill_apps(*_):
            for ch in lst.get_children():
                lst.remove(ch)
            q = fe.get_text().lower().strip()
            for a in [a for a in pick["apps"] if q in a["name"].lower()][:80]:
                r_ = Gtk.ListBoxRow()
                lb = label(a["name"])
                lb.set_margin_top(5); lb.set_margin_bottom(5); lb.set_margin_start(10)
                r_.add(lb)
                r_.app = a
                lst.add(r_)
                if a is pick["app"]:
                    lst.select_row(r_)
            lst.show_all()

        def chosen(_l, r_):
            if r_ is not None:
                pick["app"] = r_.app
                ready()

        def shape(*_):
            k = do_.get_active_id()
            for w in (fe, sc):
                w.set_visible(k == "app")
            arg.set_visible(k in ("cmd", "go", "send"))
            way_row.set_visible(k in ways)
            if k in ways:
                way.remove_all()
                for d in ways[k]:
                    way.append(d, d.capitalize())
                way.set_active(0)
            arg.set_placeholder_text("The command" if k == "cmd" else "Its number, or name:…")
            ready()

        def words():
            k, a = do_.get_active_id(), arg.get_text().strip()
            if k == "app":
                return f"Open {pick['app']['name']}" if pick["app"] else ""
            if k == "cmd":
                return f"Run {a}" if a else ""
            if k in ways:
                d = way.get_active_id()
                return "" if not d else f"Move the window {d}" if k == "move" else K.swap_words(d)
            if k in ("go", "send"):
                return (f"Go to workspace {a}" if k == "go" else f"Move the window to workspace {a}") if a else ""
            return do_.get_active_text()

        def has():
            """What already does the command or workspace typed, or None."""
            k, a = do_.get_active_id(), arg.get_text().strip()
            return K.taken(st["all"], k, a) if a and k in ("cmd", "go", "send") else None

        def ready(*_):
            x = has()
            had.set_text(f"That has a shortcut already: {K.shown(x['keys'])}{'' if x['on'] else ' (switched off)'}." if x else "")
            had.set_visible(x is not None)
            ok.set_sensitive(bool(words() and pick["keys"] and x is None))

        def held(text):
            pick["keys"] = text

            def told(r):
                problem, owners = r if not isinstance(r, Exception) else (None, [])
                if problem:
                    pick["keys"] = None
                pick["owners"] = owners
                why.set_text(problem + "." if problem else
                             f"{text} is used for {owners[0]} now: adding this switches that off." if owners else "")
                ready()
            P.in_background(lambda: K.check("", text), told)

        def save():
            k = do_.get_active_id()
            what = pick["app"]["id"] if k == "app" else way.get_active_id() if k in ways else arg.get_text().strip()
            args = (k, what, words(), pick["keys"], bool(pick.get("owners")))
            ok.set_sensitive(False)
            why.set_text("Adding it…")

            def done(r):
                good, said = r if not isinstance(r, Exception) else (False, str(r))
                if good:
                    win._close_sheet()
                    say(r)
                else:
                    why.set_text(said + ".")
                    ok.set_sensitive(True)
            P.in_background(lambda: K.add(*args), done)
        do_.connect("changed", shape)
        way.connect("changed", lambda *_: ready())
        fe.connect("changed", fill_apps)
        arg.connect("changed", ready)
        lst.connect("row-selected", chosen)
        ev.connect("button-press-event", lambda *_: (PG.capture_shortcut(win, WAY, "The new shortcut", keys, then=held), True)[1])
        P.keyable(ev, keys.get_style_context(),
                  lambda: PG.capture_shortcut(win, WAY, "The new shortcut", keys, then=held))
        win.sheet("Add a shortcut", None, box, [ok])
        shape()
        import launchpad_core as LCK
        P.in_background(LCK.installed_apps, lambda r: (pick.update(apps=[] if isinstance(r, Exception) else [
            a for a in r if K.taken(st["all"], "app", a["id"], a["exec"]) is None]), fill_apps()))

    # Hyprland read its config again (you edited it): the list again
    def watch():
        try:
            mon = Gio.File.new_for_path(K.list_path()).monitor_file(Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            return
        wait = {"id": 0}

        def soon(*_):
            if wait["id"]:
                GLib.source_remove(wait["id"])

            def now():
                wait["id"] = 0
                if not PG.CAPTURE["cancel"]:
                    load()
                return False
            wait["id"] = GLib.timeout_add(700, now)
        mon.connect("changed", soon)
        pg._keys_watch = mon
    watch()
    for w in (setup, whole):
        w.show_all()
        w.set_no_show_all(True)
        w.hide()
    load()
    return pg
