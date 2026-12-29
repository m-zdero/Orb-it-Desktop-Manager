"""An app's open windows, asked of KWin, and bringing one forward or closing it: for the apps you put in the Time
orb's tray. KWin only answers through a small script of its own, so each question is a one-off script, unloaded again
a moment later. Nothing waits for it: the answer comes to a callback.

  find(["org.kde.dolphin"], cb)    cb([{"id", "title"}]), last used first; [] if none, or if KWin didn't answer
  focus(id)    close([id, …])"""
import itertools
import json
import os
import tempfile
import threading

from gi.repository import Gio, GLib

PATH, IFACE = "/org/customizations/KwinWindows", "org.customizations.KwinWindows"
XML = f"""<node><interface name="{IFACE}"><method name="Found"><arg type="s" direction="in"/>
<arg type="s" direction="in"/></method></interface></node>"""
KWIN, SCRIPTING = "org.kde.KWin", "org.kde.kwin.Scripting"
WAIT_MS = 1200                                       # no answer by then: as if none were open

FIND = """
const want = %(ids)s, out = [];
const all = workspace.stackingOrder || workspace.windowList();
for (let i = all.length - 1; i >= 0; i--) {
    const w = all[i];
    if (!w.normalWindow || w.skipTaskbar) continue;
    const names = [w.desktopFileName, w.resourceClass, w.resourceName].map(n => String(n || "").toLowerCase());
    if (names.some(n => n && want.indexOf(n) >= 0)) out.push({id: String(w.internalId), title: String(w.caption || "")});
}
callDBus(%(bus)s, %(path)s, %(iface)s, "Found", %(ask)s, JSON.stringify(out));
"""
FOCUS = """
for (const w of workspace.windowList()) {
    if (String(w.internalId) !== %(id)s) continue;
    if (w.minimized) w.minimized = false;
    if (w.desktops && w.desktops.length && w.desktops.indexOf(workspace.currentDesktop) < 0)
        workspace.currentDesktop = w.desktops[0];
    workspace.activeWindow = w;
    break;
}
"""
CLOSE = """
const ids = %(ids)s;
for (const w of workspace.windowList().slice()) if (ids.indexOf(String(w.internalId)) >= 0) w.closeWindow();
"""

_waiting, _count = {}, itertools.count(1)
_bus = None


def _session():
    global _bus
    if _bus is None:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], _found, None, None)
        _bus = bus
    return _bus


def _found(_conn, _sender, _path, _iface, _method, params, invocation):
    ask, text = params.unpack()
    invocation.return_value(None)
    try:
        wins = [{"id": str(w["id"]), "title": str(w["title"])} for w in json.loads(text)]
    except (ValueError, KeyError, TypeError):
        wins = []
    _answer(ask, wins)


def _answer(ask, wins):
    cb = _waiting.pop(ask, None)
    if cb is not None:
        cb(wins)
    return False


def _run(js, name, failed=None):
    """The script, off the main loop (KWin can take a moment)."""
    def work():
        path, ok = None, False

        def call(obj, iface, method, args=None, reply=None):
            return bus.call_sync(KWIN, obj, iface, method, args, reply, Gio.DBusCallFlags.NONE, 2000, None)
        try:
            bus = _session()
            fd, path = tempfile.mkstemp(prefix=name + "-", suffix=".js")
            with os.fdopen(fd, "w") as f:
                f.write(js)
            sid = call("/Scripting", SCRIPTING, "loadScript", GLib.Variant("(ss)", (path, name)),
                       GLib.VariantType("(i)")).unpack()[0]
            for obj in (f"/Scripting/Script{sid}", f"/{sid}") if sid >= 0 else ():
                try:
                    call(obj, "org.kde.kwin.Script", "run")
                    ok = True
                    break
                except GLib.Error:                   # (KWin 5 and 6 keep them in different places)
                    continue
        except (GLib.Error, OSError):
            pass
        if not ok and failed is not None:
            GLib.idle_add(failed)

        def tidy():
            try:
                bus.call(KWIN, "/Scripting", SCRIPTING, "unloadScript", GLib.Variant("(s)", (name,)), None,
                         Gio.DBusCallFlags.NONE, 2000, None, None)
            except (NameError, GLib.Error):
                pass
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass
            return False
        GLib.timeout_add(1500, tidy)
    threading.Thread(target=work, daemon=True).start()


def find(ids, cb):
    ids = sorted({str(i).lower() for i in ids if i})
    ask = f"{os.getpid()}-{next(_count)}"
    _waiting[ask] = cb
    try:
        me = _session().get_unique_name()
    except GLib.Error:
        GLib.idle_add(_answer, ask, [])
        return
    js = FIND % {k: json.dumps(v) for k, v in
                 {"ids": ids, "bus": me, "path": PATH, "iface": IFACE, "ask": ask}.items()}
    _run(js, f"orbs-find-{ask}", lambda: _answer(ask, []))
    GLib.timeout_add(WAIT_MS, _answer, ask, [])


def focus(win_id):
    _run(FOCUS % {"id": json.dumps(str(win_id))}, f"orbs-focus-{os.getpid()}-{next(_count)}")


def close(win_ids):
    _run(CLOSE % {"ids": json.dumps([str(i) for i in win_ids])}, f"orbs-close-{os.getpid()}-{next(_count)}")


# ------------------------------------------------------------------ for the dock: told as things change
FEED = """
const PID = %(pid)d;
let used = [], here = null;                          // used: window ids, most recently used first
function list(x) { const out = []; if (x) for (let i = 0; i < x.length; i++) out.push(x[i]); return out; }
function normal(w) { return w && w.normalWindow && !w.skipTaskbar; }
function touch(w) {
    if (!normal(w)) return;
    const id = String(w.internalId);
    used = [id].concat(used.filter(u => u !== id));
}
function push() {
    const act = workspace.activeWindow, out = [];
    for (const w of list(workspace.stackingOrder || workspace.windowList())) {
        if (!normal(w)) continue;
        out.push({id: String(w.internalId), title: String(w.caption || ""), app: String(w.desktopFileName || ""),
                  cls: String(w.resourceClass || ""), min: !!w.minimized, act: w === act});
    }
    const at = w => { const i = used.indexOf(w.id); return i < 0 ? 9999 : i; };
    out.reverse();                                   // (not used since this started: the topmost first)
    out.sort((a, b) => at(a) - at(b));
    callDBus(%(bus)s, %(path)s, %(iface)s, "Windows", JSON.stringify(out));
}
const wait = new QTimer(); wait.singleShot = true; wait.interval = 120; wait.timeout.connect(push);
function later() { wait.start(); }
function watch(w) {
    if (!normal(w)) return;
    ["minimizedChanged", "captionChanged", "desktopFileNameChanged"].forEach(function (s) {
        try { if (w[s]) w[s].connect(later); } catch (e) {}
    });
}
list(workspace.stackingOrder || workspace.windowList()).forEach(w => { watch(w); touch(w); });
touch(workspace.activeWindow);
workspace.windowAdded.connect(w => { watch(w); later(); });
workspace.windowRemoved.connect(w => { if (w) used = used.filter(u => u !== String(w.internalId)); later(); });
workspace.windowActivated.connect(w => { touch(w); later(); });
// whether the pointer is on the dock: looked at five times a second, told only when it changes
const look = new QTimer(); look.interval = 200;
look.timeout.connect(function () {
    const mine = list(workspace.stackingOrder || workspace.windowList()).find(w => w.pid === PID && w.dock);
    let now = null;
    if (mine) {
        const g = mine.frameGeometry, p = workspace.cursorPos;
        now = p.x >= g.x - 6 && p.x <= g.x + g.width + 6 && p.y >= g.y - 6 && p.y <= g.y + g.height + 6;
    }
    if (now === here) return;
    here = now;
    callDBus(%(bus)s, %(path)s, %(iface)s, "Pointer", now === null ? "?" : now ? "on" : "off");
});
look.start();
push();
"""
FEED_PATH, FEED_IFACE = "/org/customizations/DockFeed", "org.customizations.DockFeed"
FEED_XML = f"""<node><interface name="{FEED_IFACE}"><method name="Windows"><arg type="s" direction="in"/></method>
<method name="Pointer"><arg type="s" direction="in"/></method></interface></node>"""
FEED_PLUGIN = "orbs-dock-feed"


class Feed:
    """Every window, kept up to date while this runs: .windows [{"id", "title", "app", "cls", "min", "act"}], most
    recently used first, and .here: the pointer is on this program's dock (True or False; None: can't tell).
    on_change() after the windows change. KWin restarted: asked again."""

    def __init__(self, on_change):
        self.windows, self.here, self.on_change, self.told = [], None, on_change, False
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.bus.register_object(FEED_PATH, Gio.DBusNodeInfo.new_for_xml(FEED_XML).interfaces[0], self._call, None, None)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", KWIN, Gio.DBusSignalFlags.NONE, self._owner, None)
        self.start()
        GLib.timeout_add_seconds(5, self._again)

    def _again(self):
        if not self.told:                            # (nothing heard yet: a login still starting)
            self.start()
        return not self.told

    def _owner(self, _c, _s, _p, _i, _sig, params, _u):
        if params.unpack()[2]:                       # KWin is back
            self.told, self.here = False, None
            GLib.timeout_add_seconds(1, lambda: (self.start(), False)[1])
            GLib.timeout_add_seconds(6, self._again)

    def _call(self, _conn, _sender, _path, _iface, method, params, invocation):
        text = params.unpack()[0]
        invocation.return_value(None)
        if method == "Pointer":
            self.here = {"on": True, "off": False}.get(text)
            return
        try:
            self.windows = [w for w in json.loads(text) if w.get("id")]
        except (ValueError, AttributeError):
            return
        self.told = True
        self.on_change()

    def _do(self, unload_only=False):
        def call(obj, iface, method, args=None, reply=None):
            return self.bus.call_sync(KWIN, obj, iface, method, args, reply, Gio.DBusCallFlags.NONE, 3000, None)
        path = None
        try:
            call("/Scripting", SCRIPTING, "unloadScript", GLib.Variant("(s)", (FEED_PLUGIN,)))   # (an earlier dock's)
            if unload_only:
                return
            js = FEED % {"pid": os.getpid(), "bus": json.dumps(self.bus.get_unique_name()),
                         "path": json.dumps(FEED_PATH), "iface": json.dumps(FEED_IFACE)}
            fd, path = tempfile.mkstemp(prefix=FEED_PLUGIN + "-", suffix=".js")
            with os.fdopen(fd, "w") as f:
                f.write(js)
            sid = call("/Scripting", SCRIPTING, "loadScript", GLib.Variant("(ss)", (path, FEED_PLUGIN)),
                       GLib.VariantType("(i)")).unpack()[0]
            for obj in (f"/Scripting/Script{sid}", f"/{sid}") if sid >= 0 else ():
                try:
                    call(obj, "org.kde.kwin.Script", "run")
                    break
                except GLib.Error:
                    continue
        except (GLib.Error, OSError):
            pass
        finally:
            if path:
                def tidy(p=path):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                    return False
                GLib.timeout_add(3000, tidy)

    def start(self):
        threading.Thread(target=self._do, daemon=True).start()

    def stop(self):
        self._do(unload_only=True)
