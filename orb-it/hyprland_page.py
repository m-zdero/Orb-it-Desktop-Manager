"""Orb-it on Hyprland: the Hyprland page (its config, bars, title bars) and Launchpad's dock cards."""
import os
import subprocess
import sys

from gi.repository import GLib, Gtk

import parts as P
from parts import button, card, label, row

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import hypr_setup as HS  # noqa: E402
import orb_desktop as DT  # noqa: E402

HOME = os.path.expanduser("~")
HY = os.path.join(C, "hyprland")


class HyprStore(P.Store):
    """A settings file whose changes are applied by a function (write Orb-it's Hyprland file, restart the dock)
    instead of restarting orbs."""
    def __init__(self, path, defaults, then):
        super().__init__(path, defaults, [])
        self.then = then

    def set(self, key, value):
        d = self.read()
        if d.get(key) == value and key in d:
            return
        d[key] = value
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        import json
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, self.path)
        P.in_background(lambda: self.then(key, value), lambda r: P.APPLY._say(r if isinstance(r, str) else "Saved"))


def pretty(keys):
    """'Meta+F8' as Hyprland users write it: 'Super + F8' ('Super' alone for the key by itself)."""
    k = DT.key_to_hypr(keys)
    if not k:
        return "none"
    if k == "SUPER + SUPER_L":
        return "Super"
    return " + ".join(p.capitalize() if p.isupper() and len(p) > 1 and not p[1:].isdigit() else p
                      for p in k.split(" + "))


def active():
    return DT.is_hyprland()


def _apply_setup(key, value):
    HS.write()
    if key == "bar":
        own = os.path.join(HOME, ".config", "orbs", "waybar", "config.jsonc")
        if value:
            subprocess.Popen([os.path.join(HY, "start-bar.sh")], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "Saved · Orb-it's bar started"
        subprocess.run(["pkill", "-u", str(os.getuid()), "-f", "waybar -c " + own])
        return "Saved · Orb-it's bar is off"
    if key == "dock":
        subprocess.run([sys.executable, os.path.join(HY, "dock.py"), "restart" if value else "stop"],
                       capture_output=True, timeout=15)
        return "Saved · dock " + ("started" if value else "stopped")
    return "Saved · Hyprland re-read its config" if HS.included() else "Saved"


def hyprland(win):
    import pages as PG
    pg = PG.page_box()
    pg.pack_start(PG.header("hyprland", "Hyprland", "Orb-it's place in your Hyprland setup."), False, False, 0)
    grid, (left, right) = PG.columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    store = HyprStore(HS.HYPR_SETTINGS, HS.DEFAULT_SETTINGS, _apply_setup)

    # ---------------- the config
    cc = card("Your config")
    what = label("", "sub", wrap=True)
    cc.pack_start(what, False, False, 0)
    btns = Gtk.Box(spacing=10)
    cc.pack_start(btns, False, False, 0)

    def show():
        st = HS.status()
        name = "hyprland.lua" if st["kind"] == "lua" else "hyprland.conf"
        if st["included"]:
            what.set_text(f"Your {name} loads Orb-it's file ({os.path.basename(st['file'])}): the shortcuts and "
                          "what starts at login come from Orb-it. Your own lines stay yours.")
        elif os.path.isfile(st["config"]):
            what.set_text(f"Orb-it isn't in your {name} yet. Adding it puts one line at the end, after keeping "
                          f"a copy of {name} beside it.")
        else:
            what.set_text("Hyprland hasn't made a config yet: start Hyprland once, then come back here.")
        for b in btns.get_children():
            btns.remove(b)
        if st["included"]:
            btns.pack_start(button("Write it again", lambda: act(lambda: (HS.write(), "Orb-it's file is up to date")[1])),
                            False, False, 0)
            btns.pack_start(button("Take Orb-it out", lambda: act(lambda: (HS.remove(), "Orb-it is out of your config")[1])),
                            False, False, 0)
        elif os.path.isfile(st["config"]):
            btns.pack_start(button("Add Orb-it", lambda: act(add), primary=True), False, False, 0)
        btns.show_all()

    def add():
        HS.write(reload=False)
        HS.include()
        h = DT.hypr()
        if h is not None:
            h.ask("reload")
        return "Added: Hyprland re-read its config"

    def act(fn):
        win.say("Working…")
        P.in_background(fn, lambda r: (win.say(str(r) if not isinstance(r, Exception) else P.friendly(r), 6), show()))
    show()
    left.pack_start(cc, False, False, 0)

    # ---------------- shortcuts
    sc = card("Shortcuts")
    sc.pack_start(label("Set on each orb's page and Mission Control's; here's what Hyprland has for them.", "sub",
                        wrap=True), False, False, 0)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    sc.pack_start(rows, False, False, 0)

    def fill_rows():
        for r in rows.get_children():
            rows.remove(r)
        for name, lab, _script, _d in HS.BINDS:
            keys = HS.keys_for(name)
            clash = HS.conflicts(keys)
            rows.pack_start(row(lab, ("Also on: " + "; ".join(clash)) if clash else None,
                                label(pretty(keys), "sub")), False, False, 0)
        rows.show_all()
    sc.connect("map", lambda *_: fill_rows())
    right.pack_start(sc, False, False, 0)

    # ---------------- status bar
    bc = card("Bars")
    have_bar = bool(P.which("waybar"))
    bc.pack_start(label("The orbs take the place of a bar.", "sub", wrap=True), False, False, 0)
    bc.pack_start(row("Orb-it's bar (optional)", "Waybar pills between the orbs: workspaces, the window's name, "
                      "sound, network and the clock" if have_bar else
                      "Waybar isn't installed (sudo pacman -S waybar, or sudo dnf install waybar)",
                      P.switch(store, "bar")), False, False, 0)
    bb = Gtk.Box(spacing=10)
    bb.pack_start(button("Restart it", lambda: act(lambda: (subprocess.run(["pkill", "-u", str(os.getuid()), "-x", "waybar"]),
                                                            subprocess.Popen([os.path.join(HY, "start-bar.sh")],
                                                                             start_new_session=True),
                                                            "Status bar restarted")[-1])), False, False, 0)
    bb.pack_start(button("Edit its layout", lambda: subprocess.Popen(
        ["xdg-open", os.path.join(HOME, ".config", "orbs", "waybar", "config.jsonc")], start_new_session=True)),
        False, False, 0)
    bc.pack_start(bb, False, False, 0)

    # other bars: found on screen, or on Orb-it's list of those it hides while its own bar is on
    others = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    bc.pack_start(others, False, False, 0)

    def fill_others(*_):
        def ask():
            return HS.other_bars(), HS.hidden_bars()

        def got(res):
            if isinstance(res, Exception):
                return
            found, hidden = res
            for w in others.get_children():
                others.remove(w)
            labels = {k: lab for k, lab, *_r in HS.OTHER_BARS}
            rows = [(b["key"], b["label"], b["can_hide"]) for b in found]
            rows += [(k, labels.get(k, k), True) for k in hidden if k not in {r[0] for r in rows}]
            if not rows:
                return
            others.pack_start(label("OTHER BARS", "h"), False, False, 0)
            for key, lab, can in rows:
                if not can:
                    others.pack_start(row(lab, "On screen. Orb-it can't turn this one off: the orbs sit below it "
                                               "(switch it off in its own settings to have only the orbs)"), False, False, 0)
                    continue
                sw = Gtk.Switch()
                sw.set_active(key in hidden)

                def flip(w, _p, key=key, lab=lab):
                    on = w.get_active()
                    win.say(("Turning " + lab + " off…") if on else ("Bringing " + lab + " back…"))

                    def work():
                        HS.set_hidden(key, on)
                        subprocess.run(["orbs", "restart"], capture_output=True, timeout=60,
                                       env=dict(os.environ, PATH=P.user_path()))   # (over the edge, or below a bar)
                    P.in_background(work, lambda r: win.say(lab + (" is off: the orbs take its place" if on
                                                                   else " is back, with the orbs below it")))
                sw.connect("notify::active", flip)
                others.pack_start(row(lab + " off", "The orbs take its place (it's hidden again at each login; its "
                                                    "own settings aren't changed)", sw), False, False, 0)
            others.show_all()
        P.in_background(ask, got)
    bc.connect("map", fill_others)
    left.pack_start(bc, False, False, 0)

    # ---------------- title bars
    tc = card("Title bars")
    tc.pack_start(row("Title bars on windows", "Hyprland's hyprbars plugin: a bar with the window's name and close "
                      "and float buttons, in Orb-it's colours", P.switch(store, "titlebars")), False, False, 0)
    tb = Gtk.Box(spacing=10)
    tb.pack_start(button("Install hyprbars", lambda: P.in_terminal(f"'{HY}/titlebars.sh' install",
                                                                   title="Install hyprbars")), False, False, 0)
    tc.pack_start(tb, False, False, 0)
    tc.pack_start(label("Installing builds the plugin for your Hyprland once (it needs hyprland-devel, cmake and "
                        "meson, and takes a few minutes).", "sub", wrap=True), False, False, 0)
    right.pack_start(tc, False, False, 0)
    return pg


def dock_cards(win, dleft, dright):
    """Launchpad's dock on Hyprland: Orb-it's split dock (or nwg-dock-hyprland), where the Trajectory map has it."""
    setup = HyprStore(HS.HYPR_SETTINGS, HS.DEFAULT_SETTINGS, _apply_setup)

    def restart_dock(_key, _value):
        subprocess.run([sys.executable, os.path.join(HY, "dock.py"), "restart"], capture_output=True, timeout=15)
        GLib.idle_add(lambda: (fill_pins(), False)[1])
        return "Saved · dock restarted"
    st = HyprStore(os.path.join(HOME, ".config", "orbs", "dock.json"),
                   {"kind": "orbit", "size": 44, "autohide": False, "launcher": True}, restart_dock)
    dc = card("Dock")
    dc.pack_start(row("Dock", "Your pinned and open apps either side of the app grid, where the Trajectory map "
                      "puts the dock", P.switch(setup, "dock")), False, False, 0)
    kind = Gtk.ComboBoxText()
    kind.append("orbit", "Orb-it's split dock")
    kind.append("nwg", "nwg-dock-hyprland")
    kind.set_active_id(st.get("kind") if st.get("kind") in ("orbit", "nwg") else "orbit")
    kind.connect("changed", lambda w: st.set("kind", w.get_active_id()))
    dc.pack_start(row("Which dock", "The split dock: your apps either side of the app grid; nwg-dock-hyprland is one row with the "
                      "app grid at the end", kind), False, False, 0)
    dc.pack_start(row("Icon size", None, P.number(st, "size", 24, 96, 2, "px")), False, False, 0)
    dc.pack_start(row("Hide until the pointer reaches it", None, P.switch(st, "autohide")), False, False, 0)
    dc.pack_start(label("Right-click an app in the dock to pin it, unpin it or move it to the other side. The app "
                        "grid in the middle is nwg-drawer if it's installed, else Mission Control.", "sub", wrap=True),
                  False, False, 0)
    dleft.pack_start(dc, False, False, 0)

    pc = card("Pinned")
    pins = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    pc.pack_start(pins, False, False, 0)

    def fill_pins(*_):
        for w in pins.get_children():
            pins.remove(w)
        own = st.get("kind") != "nwg"
        names = pinned(own)
        if not names:
            pins.pack_start(label("Nothing pinned yet: right-click an open app in the dock, then Pin.", "sub",
                                  wrap=True), False, False, 0)
        for n in names:
            name = app_name(n)
            unpin = button("Unpin", lambda n=n: (unpin_app(n), fill_pins())) if own else None
            pins.pack_start(row(name, n if name != n else None, unpin), False, False, 0)
        pins.show_all()
    pc.connect("map", fill_pins)
    dright.pack_start(pc, False, False, 0)


PINNED = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "nwg-dock-pinned")
OWN_PINNED = os.path.join(HOME, ".config", "orbs", "dock-pinned.json")


def pinned(own=True):
    """The apps pinned to the dock: the split dock's list (dock-pinned.json), or nwg-dock-hyprland's own."""
    import json
    if own:
        try:
            with open(OWN_PINNED) as f:
                v = json.load(f)
            return [str(k) for k in v if isinstance(k, str)] if isinstance(v, list) else []
        except (OSError, ValueError):
            return []
    try:
        with open(PINNED) as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []


def unpin_app(key):
    """Off the split dock's list (the dock sees the change at once)."""
    import json
    lst = [k for k in pinned(True) if k.lower() != key.lower()]
    os.makedirs(os.path.dirname(OWN_PINNED), exist_ok=True)
    with open(OWN_PINNED + ".tmp", "w") as f:
        json.dump(lst, f, indent=1)
    os.replace(OWN_PINNED + ".tmp", OWN_PINNED)


def app_name(app_id):
    from gi.repository import Gio
    for cand in (app_id, app_id.lower()):
        try:
            info = Gio.DesktopAppInfo.new(cand + ".desktop")
        except TypeError:
            info = None
        if info is not None:
            return info.get_name()
    return app_id


def offer_other_bars(win):
    """When Orb-it opens on Hyprland with its bar on: another bar on screen too (Noctalia's, a Waybar…) that it
    can turn off, and hasn't asked about yet: it asks, once for each kind of bar."""
    def ask():
        st = HS.settings()
        if st.get("orbs_below_bar"):
            return None                               # (you kept your bar)
        asked = set(st.get("bars_asked") or [])
        return next((b for b in HS.other_bars() if b["can_hide"] and b["key"] not in asked
                     and b["key"] not in HS.hidden_bars()), None)

    def got(b):
        if not b or isinstance(b, Exception):
            return
        HS.save_settings(bars_asked=sorted(set(HS.settings().get("bars_asked") or []) | {b["key"]}))

        def yes():
            win.say("Turning " + b["label"] + " off…")
            P.in_background(lambda: HS.set_hidden(b["key"], True),
                            lambda r: win.say(b["label"] + " is off: the orbs take its place (Hyprland page to undo)", 6))
        win.offer(b["label"] + " is on screen. The orbs take the place of a bar: turn it off?", "Turn it off", yes,
                  secs=15)
    P.in_background(ask, got)
    return False
