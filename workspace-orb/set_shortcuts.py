#!/usr/bin/env python3
"""Change custom-command shortcuts in the running Plasma session, so the change takes
effect now and Plasma saves it itself at logout (editing kglobalshortcutsrc alone gets
overwritten at logout).

Usage: set_shortcuts.py COMPONENT=KEYS ...   e.g. sysmon-orb-toggle.desktop=Meta+F9
Applied in order, so free a key before giving it to something else.
Prints one line per shortcut: "ok", "pending" (not registered yet) or "failed"."""
import sys
import xml.etree.ElementTree as ET
from gi.repository import Gio, GLib

SVC, PATH, IFACE = "org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel"
MODS = {"meta": 0x10000000, "ctrl": 0x04000000, "control": 0x04000000, "alt": 0x08000000, "shift": 0x02000000}


def key_code(text):
    code = 0
    *mods, key = text.split("+")
    for m in mods:
        code |= MODS[m.strip().lower()]
    k = key.strip()
    if k.upper().startswith("F") and k[1:].isdigit():
        code |= 0x01000030 + int(k[1:]) - 1          # Qt::Key_F1 = 0x01000030
    elif len(k) == 1:
        code |= ord(k.upper())
    else:
        raise ValueError(f"unsupported key {k!r}")
    return code


def main():
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        xml = bus.call_sync(SVC, PATH, "org.freedesktop.DBus.Introspectable", "Introspect", None,
                            GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
    except GLib.Error as e:
        print(f"failed: can't reach the shortcut service ({e.message})")
        return 1
    sigs = {}
    for m in ET.fromstring(xml).iter("method"):
        sigs[m.get("name")] = [a.get("type") for a in m.iter("arg") if a.get("direction", "in") == "in"]

    status = 0
    for spec in sys.argv[1:]:
        comp, keys = spec.split("=", 1)
        action = ["%s" % comp, "_launch", "", ""]
        code = key_code(keys)
        try:
            bus.call_sync(SVC, PATH, IFACE, "getComponent", GLib.Variant("(s)", (comp,)), None,
                          Gio.DBusCallFlags.NONE, 3000, None)
        except GLib.Error:
            print(f"pending  {comp}: not registered with Plasma yet; it picks it up at next login")
            continue
        try:
            if sigs.get("setForeignShortcutKeys") == ["as", "a(ai)"]:
                bus.call_sync(SVC, PATH, IFACE, "setForeignShortcutKeys",
                              GLib.Variant("(asa(ai))", (action, [([code, 0, 0, 0],)])), None,
                              Gio.DBusCallFlags.NONE, 3000, None)
            elif sigs.get("setForeignShortcut") == ["as", "ai"]:
                bus.call_sync(SVC, PATH, IFACE, "setForeignShortcut",
                              GLib.Variant("(asai)", (action, [code])), None, Gio.DBusCallFlags.NONE, 3000, None)
            else:
                raise RuntimeError("this Plasma has no method for it")
            # read it back
            got = None
            if "shortcutKeys" in sigs:
                got = bus.call_sync(SVC, PATH, IFACE, "shortcutKeys", GLib.Variant("(as)", (action,)), None,
                                    Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
                # each key sequence is a struct holding up to 4 key codes
                got = [c for k in got for c in (k[0] if isinstance(k, (tuple, list)) else [k])]
            elif "shortcut" in sigs:
                got = bus.call_sync(SVC, PATH, IFACE, "shortcut", GLib.Variant("(as)", (action,)), None,
                                    Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
            if got is not None and code not in got:
                raise RuntimeError("Plasma didn't take it (is the key used by something else?)")
            print(f"ok       {comp}: {keys}")
        except (GLib.Error, RuntimeError) as e:
            print(f"failed   {comp}: {getattr(e, 'message', e)}")
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
