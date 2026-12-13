#!/usr/bin/env python3
"""Change global shortcuts in the running Plasma session (so Plasma saves them itself at
logout; editing kglobalshortcutsrc alone gets overwritten then). Same approach as the
workspace orb's set_shortcuts.py, plus taking a key away from another action.

  shortcuts.py free COMPONENT ACTION KEYS     e.g. free kwin Expose Meta+F9
  shortcuts.py bind DESKTOP-FILE KEYS         e.g. bind inbox-orb-toggle.desktop Meta+F8

Prints "ok", "pending" (not registered with Plasma yet) or "failed"."""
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
    named = {"del": 0x01000007, "delete": 0x01000007, "backspace": 0x01000003, "esc": 0x01000000,
             "escape": 0x01000000, "home": 0x01000010, "end": 0x01000011, "ins": 0x01000006, "insert": 0x01000006,
             "pause": 0x01000008, "print": 0x01000009, "space": 0x20}
    if k.lower() in named:
        code |= named[k.lower()]
    elif k.upper().startswith("F") and k[1:].isdigit():
        code |= 0x01000030 + int(k[1:]) - 1
    elif len(k) == 1:
        code |= ord(k.upper())
    else:
        raise ValueError(f"unsupported key {k!r}")
    return code


class Accel:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        xml = self.bus.call_sync(SVC, PATH, "org.freedesktop.DBus.Introspectable", "Introspect", None,
                                 GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        self.sigs = {m.get("name"): [a.get("type") for a in m.iter("arg") if a.get("direction", "in") == "in"]
                     for m in ET.fromstring(xml).iter("method")}

    def call(self, method, sig, args, reply=None):
        r = self.bus.call_sync(SVC, PATH, IFACE, method, GLib.Variant(sig, args),
                               GLib.VariantType(reply) if reply else None, Gio.DBusCallFlags.NONE, 3000, None)
        return r.unpack() if r is not None else None

    def keys(self, action):
        if "shortcutKeys" in self.sigs:
            got = self.call("shortcutKeys", "(as)", (action,))[0]
            return [list(k[0]) if isinstance(k, (tuple, list)) and isinstance(k[0], (tuple, list)) else [k]
                    for k in got]
        got = self.call("shortcut", "(as)", (action,))[0]
        return [[c] for c in got]

    def set(self, action, seqs):
        """seqs: list of key sequences, each a list of up to 4 key codes."""
        if self.sigs.get("setForeignShortcutKeys") == ["as", "a(ai)"]:
            self.call("setForeignShortcutKeys", "(asa(ai))", (action, [(s + [0] * (4 - len(s)),) for s in seqs]))
        elif self.sigs.get("setForeignShortcut") == ["as", "ai"]:
            self.call("setForeignShortcut", "(asai)", (action, [s[0] for s in seqs]))
        else:
            raise RuntimeError("this Plasma has no method for it")


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("free", "bind"):
        print(__doc__)
        return 2
    try:
        acc = Accel()
    except GLib.Error as e:
        print(f"failed: can't reach the shortcut service ({e.message})")
        return 1
    try:
        if sys.argv[1] == "free":
            comp, action_name, keys = sys.argv[2], sys.argv[3], sys.argv[4]
            action = [comp, action_name, "", ""]
            code = key_code(keys)
            current = acc.keys(action)
            left = [s for s in current if s and s[0] != code]
            if len(left) == len(current):
                print(f"ok       {keys} wasn't on {comp}/{action_name}")
                return 0
            acc.set(action, left)
            print(f"ok       {keys} taken off {comp}/{action_name}")
        else:
            comp, keys = sys.argv[2], sys.argv[3]
            action = [comp, "_launch", "", ""]
            try:
                acc.call("getComponent", "(s)", (comp,))
            except GLib.Error:
                print(f"pending  {comp}: not registered with Plasma yet; it picks it up at next login")
                return 0
            acc.set(action, [[key_code(keys)]])
            print(f"ok       {comp}: {keys}")
        return 0
    except (GLib.Error, RuntimeError, ValueError) as e:
        print(f"failed   {getattr(e, 'message', e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
