"""K-space's Shortcuts tab: every shortcut in KDE, by the app or part of KDE it belongs to. Click one's keys to change them,
or take them off. KDE's shortcut service (kglobalaccel) does the work, and keeps them."""
import re

from gi.repository import GLib, Gtk, Pango

import pages as PG
import parts as P
from parts import button, card, label

O = PG.O                                               # (orbs: the shortcut service, and keys as KDE numbers them)
WAY = "kde-key"
KEYS = {0x01000070: "Volume down", 0x01000071: "Mute", 0x01000072: "Volume up", 0x01000080: "Play", 0x01000081: "Stop", 0x01000082: "Previous",
        0x01000083: "Next", 0x01000085: "Pause", 0x01000086: "Play or pause", 0x010000b2: "Brighter", 0x010000b3: "Dimmer",
        0x010000b4: "Keyboard light", 0x010000b5: "Keyboard dimmer", 0x010000b6: "Keyboard brighter", 0x010000b7: "Power",
        0x010000cb: "Calculator", 0x01000110: "Touchpad", 0x01000111: "Touchpad on", 0x01000112: "Touchpad off", 0x01000113: "Mute microphone",
        0x01000000: "Esc", 0x01000002: "Tab", 0x01000005: "Enter", 0x01000022: "Meta", 0x01000055: "Menu"}
COMP = "org.kde.kglobalaccel.Component"


def key_name(c):
    k = c & 0x01FFFFFF
    if k not in KEYS:
        words = O.key_name(c)
        return re.sub(r"0x[0-9a-f]+$", "Special key", words)
    return O.key_name((c & ~0x01FFFFFF) | ord("A"))[:-1] + KEYS[k]


def _codes(keys):
    """Each shortcut's first key (KDE versions give a list of numbers, or a list of lists)."""
    out = []
    for k in keys or []:
        while isinstance(k, (tuple, list)):
            k = k[0] if k else 0
        if k:
            out.append(int(k))
    return out


def entries():
    """[{"comp", "action", "name", "group", "keys": [numbers], "was": KDE's own keys for it}], or None if KDE can't be asked."""
    acc = O.accel()
    if acc is None:
        return None
    out = []
    for path in acc.call("allComponents", "()", (), "(ao)")[0]:
        try:
            r = acc.bus.call_sync(acc.SVC, path, COMP, "allShortcutInfos", None, None, acc.Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
        except acc.GLib.Error:
            continue
        for action, name, comp, group, _c, _cn, keys, usual in r:
            name = (name or action).replace("&", "")
            out.append({"comp": comp, "action": action, "name": group if name in ("Launch", "_launch") else name, "group": group or comp,
                        "keys": _codes(keys), "was": _codes(usual)})
    return out


def _check(e, text):
    try:
        code = O.key_code(text)
    except ValueError as x:
        return str(x), []
    if not code & (O.MODS["meta"] | O.MODS["ctrl"] | O.MODS["alt"]) and not 0x01000030 <= code & 0x01FFFFFF <= 0x01000052:
        return f"{text} has no Meta, Ctrl or Alt: on its own it would stop that key working everywhere else", []
    acc = O.accel()
    if acc is None:
        return "KDE's shortcut service doesn't answer", []
    return None, [f"{name} ({comp})" for c, a, comp, name in acc.by_key(code) if (c, a) != (e["comp"], e["action"])]


def _set(e, codes, override=False):
    """(ok, what happened)."""
    acc = O.accel()
    if acc is None:
        return False, "KDE's shortcut service doesn't answer"
    for code in codes:
        for c, a, _comp, name in acc.by_key(code):
            if (c, a) == (e["comp"], e["action"]):
                continue
            if not override:
                return False, f"{key_name(code)} is already the shortcut for {name}"
            acc.set(c, [k for k in acc.keys(c, a) if k != code], a)
    acc.set(e["comp"], codes, e["action"])
    if [k for k in codes if k not in acc.keys(e["comp"], e["action"])]:
        return False, f"KDE didn't take {key_name(codes[0])}: something else already uses it"
    return True, f"{e['name']}: {key_name(codes[0])}" if codes else f"{e['name']} has no shortcut now"


def shortcuts(win):
    pg = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    st = {"all": []}
    find = Gtk.Entry()                                     # (not shown: K-space's own search box finds them)
    count = label("", "sub")
    count.set_xalign(0)
    pg.pack_start(count, False, False, 0)
    note = label("Those with keys are listed. The search on the left finds the rest too, so you can give them some. Changes here are "
                 "saved straight away.", "sub", wrap=True)
    pg.pack_start(note, False, False, 0)
    cards = PG.Masonry()
    pg.pack_start(cards, False, False, 0)

    def said(r):
        win.say(r[1] if not isinstance(r, Exception) else P.friendly(r), 5)
        load()

    def change(e, kbd):
        PG.SHORTCUT_WAYS[WAY] = (lambda _w, t: _check(e, t),
                                 lambda _w, t, override=False: _set(e, [O.key_code(t)] + e["keys"][1:], override))
        PG.capture_shortcut(win, WAY, e["name"], kbd)
        watch(kbd)

    def watch(kbd):
        """Once the new keys are in (or not), the list again."""
        old = kbd.get_text()

        def look():
            if PG.CAPTURE["cancel"] or win._sheet is not None:
                return True
            if kbd.get_parent() is not None and kbd.get_text() != old:
                load()
            return False
        GLib.timeout_add(700, look)

    def line(e):
        r = Gtk.Box(spacing=10)
        r.get_style_context().add_class("row")
        nm = label(e["name"], "rowlabel")
        nm.set_ellipsize(Pango.EllipsizeMode.END)
        r.set_tooltip_text(e["name"])
        r.pack_start(nm, True, True, 0)

        def small(sign, tip, cb):
            b = button(sign, cb, cls="chipx")
            b.set_tooltip_text(tip)
            r.pack_start(b, False, False, 0)
        if e["was"] and e["was"] != e["keys"]:
            small("↺", "KDE's own keys for it: " + ", ".join(map(key_name, e["was"])),
                  lambda: P.in_background(lambda: _set(e, e["was"], False), said))
        kbd = label(", ".join(map(key_name, e["keys"][:2])) or "None", "kbd")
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
        if e["keys"]:
            small("×", "No shortcut for it", lambda: P.in_background(lambda: _set(e, []), said))
        return r

    def fill(*_):
        for ch in cards.get_children():
            cards.remove(ch)
        q = find.get_text().lower().split()
        hits = [e for e in st["all"] if (e["keys"] if not q else all(
            w in f"{e['name']} {e['group']} {' '.join(map(key_name, e['keys']))}".lower() for w in q))]
        groups = {}
        for e in hits[:150]:
            groups.setdefault(e["group"], []).append(e)
        for g in sorted(groups, key=lambda x: (x != "KWin", -len(groups[x]), x)):
            box = card(g)
            box.set_spacing(6)
            for e in sorted(groups[g], key=lambda e: e["name"].lower()):
                box.pack_start(line(e), False, False, 0)
            box.show_all()
            cards.add(box)
        cards.show_all()
        count.set_text(f"{len(hits)} found" if q else f"{len(hits)} with keys")

    def load(*_):
        def got(r):
            if isinstance(r, Exception) or r is None:
                note.set_text("KDE's shortcut service doesn't answer, so there's nothing to list.")
                return
            st["all"] = r
            fill()
            if getattr(pg, "changed", None):
                pg.changed()
        P.in_background(entries, got)
    find.connect("changed", fill)

    def found(q):
        """Cards of the shortcuts that fit these words (those without keys too), for K-space's search."""
        q = q if isinstance(q, list) else q.lower().split()
        hits = [e for e in st["all"] if all(w in f"{e['name']} {e['group']} {' '.join(map(key_name, e['keys']))}".lower() for w in q)]
        groups = {}
        for e in hits[:80]:
            groups.setdefault(e["group"], []).append(e)
        out = []
        for g in sorted(groups, key=lambda x: (x != "KWin", -len(groups[x]), x)):
            box = card(f"Shortcuts · {g}")
            box.set_spacing(6)
            for e in sorted(groups[g], key=lambda e: e["name"].lower())[:25]:
                box.pack_start(line(e), False, False, 0)
            out.append(box)
        return out
    pg.found = found
    load()
    return pg
