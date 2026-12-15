"""Orb-it on Hyprland: the Hyprland page (its config, status bar, title bars) and Launchpad's dock cards.
Shown only when Orb-it runs under Hyprland; on KDE nothing here is used."""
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
            HS.hide_chosen()                          # the bars you turned off for it
            subprocess.Popen([os.path.join(HY, "start-bar.sh")], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            said = "Saved · Orb-it's bar started"
        else:                                         # Orb-it's off: the bars it was hiding come back
            subprocess.run(["pkill", "-u", str(os.getuid()), "-f", "waybar -c " + own])
            HS.show_chosen()
            said = "Saved · Orb-it's bar is off" + (" · your bar is back" if HS.hidden_bars() else "")
        subprocess.run(["orbs", "restart"], capture_output=True, timeout=60,
                       env=dict(os.environ, PATH=P.user_path()))   # (on top of a bar, or below it)
        return said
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
    bc = card("Status bar")
    have_bar = bool(P.which("waybar"))
    bc.pack_start(row("Orb-it's bar", "Waybar with Orb-it's look, its pills between the orbs. Off: the orbs sit below "
                      "your own bar, and any bar turned off for Orb-it's (below) comes back" if have_bar else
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
                    others.pack_start(row(lab, "On screen too. Orb-it can't turn this one off: switch it off in its "
                                               "own settings, or turn Orb-it's bar off above"), False, False, 0)
                    continue
                sw = Gtk.Switch()
                sw.set_active(key in hidden)

                def flip(w, _p, key=key, lab=lab):
                    on = w.get_active()
                    win.say(("Hiding " if on else "Showing ") + lab + "…")
                    P.in_background(lambda: HS.set_hidden(key, on),
                                    lambda r: win.say(lab + (" is hidden while Orb-it's bar is on" if on else " is back")))
                sw.connect("notify::active", flip)
                others.pack_start(row(lab, "Off while Orb-it's bar is on (hidden again at each login; its own "
                                           "settings aren't changed)", sw), False, False, 0)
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
    """Launchpad's dock on Hyprland: nwg-dock-hyprland, where the Trajectory map has the dock."""
    import json
    setup = HyprStore(HS.HYPR_SETTINGS, HS.DEFAULT_SETTINGS, _apply_setup)

    def restart_dock(_key, _value):
        subprocess.run([sys.executable, os.path.join(HY, "dock.py"), "restart"], capture_output=True, timeout=15)
        return "Saved · dock restarted"
    st = HyprStore(os.path.join(HOME, ".config", "orbs", "dock.json"),
                   {"size": 44, "autohide": False, "launcher": True}, restart_dock)
    dc = card("nwg-dock-hyprland")
    have = bool(P.which("nwg-dock-hyprland"))
    dc.pack_start(row("Dock", "Your pinned and open apps, where the Trajectory map puts the dock" if have else
                      "nwg-dock-hyprland isn't installed (it's in the solopasha/hyprland COPR)",
                      P.switch(setup, "dock")), False, False, 0)
    dc.pack_start(row("Icon size", None, P.number(st, "size", 24, 96, 2, "px")), False, False, 0)
    dc.pack_start(row("Hide until the pointer reaches it", None, P.switch(st, "autohide")), False, False, 0)
    dc.pack_start(row("Apps button", "Opens nwg-drawer if it's installed, else Mission Control",
                      P.switch(st, "launcher")), False, False, 0)
    dc.pack_start(label("Pin an app: right-click it in the dock. The dock keeps its own list.", "sub", wrap=True),
                  False, False, 0)
    dleft.pack_start(dc, False, False, 0)

    pc = card("Pinned")
    pins = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    pc.pack_start(pins, False, False, 0)

    def fill_pins(*_):
        for w in pins.get_children():
            pins.remove(w)
        names = pinned()
        if not names:
            pins.pack_start(label("Nothing pinned yet: right-click an open app in the dock, then Pin.", "sub",
                                  wrap=True), False, False, 0)
        for n in names:
            name = app_name(n)
            pins.pack_start(row(name, n if name != n else None), False, False, 0)
        pins.show_all()
    pc.connect("map", fill_pins)
    dright.pack_start(pc, False, False, 0)
    del json


PINNED = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "nwg-dock-pinned")


def pinned():
    """The apps pinned to nwg-dock-hyprland (its own list: one app id a line)."""
    try:
        with open(PINNED) as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []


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


def dock_state():
    """For Launchpad's line, as the Plasma dock's: (hiding or None when not running, {"spot"}, {"shortcut"})."""
    import json
    sys.path.insert(0, HY)
    import dock as D
    running = bool(D.pids())
    spot, _screen = D.spot()
    try:
        with open(os.path.join(HOME, ".config", "orbs", "dock.json")) as f:
            auto = bool(json.load(f).get("autohide"))
    except (OSError, ValueError, AttributeError):
        auto = False
    return ({"always": not auto} if running else None), ({"spot": spot} if spot else None), {"shortcut": "None"}


def offer_other_bars(win):
    """When Orb-it opens on Hyprland with its bar on: another bar on screen too (Noctalia's, a Waybar…) that it
    can turn off, and hasn't asked about yet: it asks, once for each kind of bar."""
    if not active():
        return False

    def ask():
        st = HS.settings()
        if not st.get("bar", True):
            return None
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
                            lambda r: win.say(b["label"] + " is off while Orb-it's bar is on (Hyprland page to undo)", 6))
        win.offer(b["label"] + " is on screen with Orb-it's bar. Turn it off?", "Turn it off", yes, secs=15)
    P.in_background(ask, got)
    return False
