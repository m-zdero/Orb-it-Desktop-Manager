"""What a tray icon is called, for "Hidden apps" (Orb-it → Time → Tray): the Time orb and Orb-it both use this.

An icon only gives its own internal name ("nm-applet", or "chrome_status_icon_1" for every Electron app), so it
also goes by its program's name and, for a few, the name people know it by."""
import os
import re

SNI, WATCHER, BUS = "org.kde.StatusNotifierItem", "org.kde.StatusNotifierWatcher", "org.freedesktop.DBus"
KNOWN = {      # program → (the name to show, other names for it)
    "nm-applet": ("Network connections", ("NetworkManager", "Network Manager Applet", "Wi-Fi", "Wired connection")),
    "blueman-applet": ("Bluetooth (Blueman)", ("Blueman", "Bluetooth Manager")),
    "blueman-tray": ("Bluetooth (Blueman)", ("Blueman", "Bluetooth Manager")),
    "pasystray": ("Sound (PulseAudio)", ("Volume", "PulseAudio")),
}
GENERIC = re.compile(r"^(chrome_status_icon.*|tray[-_ ]?icon.*|electron|python[\d.]*|java|wine.*|)$", re.I)


def plain(text):
    """Lower case, letters and digits only: "Network Manager", "network-manager" and "NetworkManager" are one."""
    return "".join(c for c in str(text or "").lower() if c.isalnum())


def program(pid):
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            first = os.path.basename(f.read().split(b"\0")[0].decode("utf-8", "replace"))
        with open(f"/proc/{int(pid)}/comm") as f:
            comm = f.read().strip()
        return first if first.startswith(comm) else comm     # (comm is cut to 15 letters)
    except (OSError, TypeError, ValueError):
        return ""


def names(app_id, title, prog=""):
    out = [app_id, title, prog]
    for k in (app_id, prog):
        if k in KNOWN:
            out += [KNOWN[k][0], *KNOWN[k][1]]
    return [n for n in out if n]


def hidden(app_id, title, prog, wanted):
    have = [plain(n) for n in names(app_id, title, prog)]
    return any(w and any(w in h for h in have) for w in map(plain, wanted))


def key_and_label(app_id, title, prog=""):
    """(what "Hidden apps" keeps for this icon, what to call it)."""
    key = app_id if not GENERIC.match(app_id or "") else prog if not GENERIC.match(prog or "") else (title or prog or app_id)
    known = KNOWN.get(app_id) or KNOWN.get(prog)
    label = known[0] if known else title if title and not GENERIC.match(title) else key
    return key, label


def in_tray():
    """[(key, label)] of the icons in the tray now. Asks each app: run it in the background."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def ask(name, path, iface, method, args):
        return bus.call_sync(name, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 700, None).unpack()[0]
    try:
        items = ask(WATCHER, "/StatusNotifierWatcher", BUS + ".Properties", "Get",
                    GLib.Variant("(ss)", (WATCHER, "RegisteredStatusNotifierItems")))
    except GLib.Error:
        return []
    out = {}
    for svc in items:
        name, _, rest = svc.partition("/")
        got = {}
        for prop in ("Id", "Title"):
            try:
                got[prop] = str(ask(name, "/" + (rest or "StatusNotifierItem"), BUS + ".Properties", "Get",
                                    GLib.Variant("(ss)", (SNI, prop))))
            except GLib.Error:
                got[prop] = ""
        try:
            prog = program(ask(BUS, "/org/freedesktop/DBus", BUS, "GetConnectionUnixProcessID",
                               GLib.Variant("(s)", (name,))))
        except GLib.Error:
            prog = ""
        key, label = key_and_label(got["Id"], got["Title"], prog)
        if key:
            out[key] = label
    return sorted(out.items(), key=lambda kv: kv[1].lower())
