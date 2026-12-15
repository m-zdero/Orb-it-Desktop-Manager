"""The inbox's links to the desktop:
- NotificationListener: sees every notification sent to Plasma (Plasma still shows them as
  usual), by listening on the session bus the way dbus-monitor does.
- raise_window(pids): brings forward the window of one of these processes (an agent's
  terminal), through a tiny one-off KWin script."""
import os
import re
import socket
import subprocess
import tempfile
import threading
import time

from gi.repository import Gio, GLib

NOTIFY_RULE = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
CLOSED_RULE = "type='signal',interface='org.freedesktop.Notifications',member='NotificationClosed'"
TAG_RE = re.compile(r"<[^>]+>")


def plain(text):
    text = TAG_RE.sub("", str(text or ""))
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        text = text.replace(a, b)
    return " ".join(text.split())


def _bus_socket():
    """A raw connection to the session bus (GDBus doesn't hand a monitor the replies that other
    programs get, and we need those: they carry the notification ids)."""
    addr = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path=/run/user/{os.getuid()}/bus"
    for part in addr.split(";"):
        if not part.startswith("unix:"):
            continue
        kv = dict(x.split("=", 1) for x in part[5:].split(",") if "=" in x)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            if "path" in kv:
                s.connect(kv["path"])
            elif "abstract" in kv:
                s.connect("\0" + kv["abstract"])
            else:
                continue
        except OSError:
            s.close()
            continue
        s.sendall(b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n")
        if not s.recv(1024).startswith(b"OK"):
            s.close()
            continue
        s.sendall(b"BEGIN\r\n")
        return s
    return None


class NotificationListener:
    """Calls, on the main loop:
      on_notify(app, summary, body, hints, call_serial, replaces_id) for each notification,
      on_id(call_serial, id) when the notification server answers with its id,
      on_closed(id, reason) when a notification goes away (1 expired, 2 dismissed by you,
                            3 closed by the app that sent it, 4 other).
    Listens like dbus-monitor does, on its own connection (a monitor can only listen)."""

    def __init__(self, on_notify, on_id=None, on_closed=None):
        self.on_notify, self.on_id, self.on_closed = on_notify, on_id, on_closed
        self.ok = False
        self.owner = None
        self.pending = {}                         # (sender, serial) of Notify calls -> call serial we report
        try:
            self.owner = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner",
                GLib.Variant("(s)", ("org.freedesktop.Notifications",)), GLib.VariantType("(s)"),
                Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        except GLib.Error:
            pass
        rules = [NOTIFY_RULE, CLOSED_RULE]
        if self.owner:
            rules.append(f"type='method_return',sender='{self.owner}'")
        try:
            self.sock = _bus_socket()
            if self.sock is None:
                return
            serial = 0
            for member, args in (("Hello", None), ("BecomeMonitor", GLib.Variant("(asu)", (rules, 0)))):
                serial += 1
                m = Gio.DBusMessage.new_method_call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                                    "org.freedesktop.DBus" if member == "Hello"
                                                    else "org.freedesktop.DBus.Monitoring", member)
                if args is not None:
                    m.set_body(args)
                m.set_serial(serial)
                self.sock.sendall(m.to_blob(Gio.DBusCapabilityFlags.NONE))
            self.ok = True
            threading.Thread(target=self._read, daemon=True).start()
        except (OSError, GLib.Error):
            self.ok = False

    def _read(self):
        buf = b""
        while True:
            try:
                chunk = self.sock.recv(65536)
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            while len(buf) >= 16:
                try:
                    need = Gio.DBusMessage.bytes_needed(buf[:16])
                except GLib.Error:
                    return
                if len(buf) < need:
                    break
                blob, buf = buf[:need], buf[need:]
                try:
                    self._handle(Gio.DBusMessage.new_from_blob(blob, Gio.DBusCapabilityFlags.NONE))
                except GLib.Error:
                    pass

    def _handle(self, msg):
        t = msg.get_message_type()
        body = msg.get_body()
        sig = body.get_type_string() if body is not None else ""
        if (t == Gio.DBusMessageType.METHOD_CALL and msg.get_member() == "Notify"
                and msg.get_interface() == "org.freedesktop.Notifications" and sig.startswith("(susss")):
            a = body.unpack()
            hints = a[6] if len(a) > 6 and isinstance(a[6], dict) else {}
            key = (msg.get_sender(), msg.get_serial())
            token = len(self.pending) + 1 + (max(self.pending.values()) if self.pending else 0)
            self.pending[key] = token
            if len(self.pending) > 200:
                self.pending.pop(next(iter(self.pending)))
            GLib.idle_add(self._call, self.on_notify, a[0], plain(a[3]), plain(a[4]), hints, token, int(a[1]))
        elif t == Gio.DBusMessageType.METHOD_RETURN and sig == "(u)" and self.on_id:
            token = self.pending.pop((msg.get_destination(), msg.get_reply_serial()), None)
            if token is not None:
                GLib.idle_add(self._call, self.on_id, token, body.unpack()[0])
        elif (t == Gio.DBusMessageType.SIGNAL and msg.get_member() == "NotificationClosed" and sig == "(uu)"
              and self.on_closed):
            GLib.idle_add(self._call, self.on_closed, *body.unpack())

    @staticmethod
    def _call(fn, *args):
        try:
            fn(*args)
        except Exception:
            pass
        return False


KWIN_JS = """
const pids = %s;
const mark = %s;
let found = null;
if (mark) {                 // a terminal showing tmux: the window whose title carries the agent's marker
    for (const w of workspace.windowList()) {
        if (w.normalWindow && w.caption && w.caption.indexOf(mark) >= 0) { found = w; break; }
    }
}
if (!found) {
    for (const w of workspace.windowList()) {
        if (w.normalWindow && pids.indexOf(w.pid) >= 0) { found = w; break; }
    }
}
if (found) {
    if (found.minimized) found.minimized = false;
    if (found.desktops && found.desktops.length && found.desktops.indexOf(workspace.currentDesktop) < 0)
        workspace.currentDesktop = found.desktops[0];
    workspace.activeWindow = found;
}
"""


def _hypr():
    """Hyprland's sockets (orbs/common/orb_desktop.py) on Hyprland, else None (KDE: KWin scripts)."""
    try:
        import orb_desktop as DT
        return DT.hypr() if DT.is_hyprland() else None
    except Exception:
        return None


def unload_kwin_script(plugin):
    if _hypr() is not None:
        return
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
            GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None)
    except GLib.Error:
        pass


def run_kwin_script(js, plugin, keep=False):
    """Load and run a KWin script. A one-off is unloaded again after 1.5 s; with keep=True it
    stays loaded (until unload_kwin_script(plugin))."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        fd, path = tempfile.mkstemp(prefix=plugin + "-", suffix=".js")
        with os.fdopen(fd, "w") as f:
            f.write(js)
        try:
            bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                          GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None)
        except GLib.Error:
            pass
        sid = bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                            GLib.Variant("(ss)", (path, plugin)), GLib.VariantType("(i)"),
                            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        if sid < 0:
            return False
        for obj in (f"/Scripting/Script{sid}", f"/{sid}"):
            try:
                bus.call_sync("org.kde.KWin", obj, "org.kde.kwin.Script", "run", None, None,
                              Gio.DBusCallFlags.NONE, 2000, None)
                break
            except GLib.Error:
                continue

        def cleanup():
            if not keep:
                unload_kwin_script(plugin)
            try:
                os.remove(path)                       # KWin has read it by now
            except OSError:
                pass
            return False
        GLib.timeout_add(1500, cleanup)
        return True
    except (GLib.Error, OSError):
        return False


def _parent(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _comm(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        return ""


# Processes that are never the terminal itself, though a terminal can be started from them (its
# window shouldn't count as the agent's terminal: e.g. the desktop or the panel being in front)
NOT_A_TERMINAL = {"systemd", "plasmashell", "kwin_wayland", "kwin_x11", "krunner", "startplasma-wayland",
                  "startplasma-way", "plasma_session", "sddm", "sddm-helper", "dbus-daemon", "init"}


def terminal_pids(pids):
    """The processes whose window shows this agent, nearest first. Usually its own ancestors
    (agent <- shell <- Konsole). Inside tmux the chain ends at the tmux server instead, so add
    the tmux clients attached to the agent's session, and their ancestors (the Konsole windows
    showing that session)."""
    pids = [int(p) for p in pids if str(p).isdigit() or isinstance(p, int)]
    out = [p for p in pids if _comm(p) not in NOT_A_TERMINAL]
    if not any(_comm(p).startswith("tmux") for p in pids):
        return out
    try:
        panes = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_pid} #{session_id}"],
                               capture_output=True, text=True, timeout=2).stdout.split("\n")
        sessions = {line.split()[1] for line in panes if line.split() and int(line.split()[0]) in pids}
        clients = subprocess.run(["tmux", "list-clients", "-F", "#{client_pid} #{session_id}"],
                                 capture_output=True, text=True, timeout=2).stdout.split("\n")
    except (OSError, subprocess.SubprocessError, ValueError):
        return out
    for line in clients:
        parts = line.split()
        if len(parts) == 2 and parts[1] in sessions and parts[0].isdigit():
            p, depth = int(parts[0]), 0
            while p > 1 and p not in out and depth < 6 and _comm(p) not in NOT_A_TERMINAL:
                out.append(p)
                p, depth = _parent(p), depth + 1
    return out


def show_pane(pids, pane=None):
    """Inside tmux: switch the agent's session to its own window and pane, so the terminal that comes
    forward shows that agent and not whichever window the session was last on."""
    pane = pane or tmux_pane(pids)
    if not pane:
        return False
    try:
        subprocess.run(["tmux", "select-window", "-t", pane], capture_output=True, timeout=2)
        subprocess.run(["tmux", "select-pane", "-t", pane], capture_output=True, timeout=2)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _tmux(*args):
    try:
        return subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _children():
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            kids.setdefault(_parent(int(d)), []).append(int(d))
    return kids


def _cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def _started(pid):
    """When a process started (seconds since the epoch), or 0."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            ticks = int(f.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/stat") as f:
            boot = next(int(l.split()[1]) for l in f if l.startswith("btime "))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return 0


def codex_windows():
    """{pane: pid} for every tmux pane running a Codex window of its own (not its shared background process)."""
    kids, out = _children(), {}
    for line in _tmux("list-panes", "-a", "-F", "#{pane_id} #{pane_pid}").splitlines():
        try:
            pane, pid = line.split()
            todo, depth = [int(pid)], 0
        except ValueError:
            continue
        while todo and depth < 4 and pane not in out:
            nxt = []
            for p in todo:
                if _comm(p) == "codex" and "app-server" not in _cmdline(p):
                    out[pane] = p
                    break
                nxt += kids.get(p, [])
            todo, depth = nxt, depth + 1
    return out


def _squash(text):
    return re.sub(r"\s+", "", text or "")


def codex_pane(session, prompt):
    """Which Codex window a session belongs to. Codex runs every window's sessions from one background
    process, so the hook can't say. Returns (pane, how) or (None, why not)."""
    wins = codex_windows()
    if not wins:
        return None, "no-codex-window"
    if len(wins) == 1:
        return next(iter(wins)), "only-codex-window"
    want = _squash(prompt)[:60]
    if len(want) >= 6:
        found = {}
        for pane in wins:
            screen = _squash(_tmux("capture-pane", "-p", "-t", pane, "-S", "-400"))
            at = screen.rfind(want)
            if at >= 0:
                found[pane] = len(screen) - at              # how far from the bottom
        if found:
            return min(found, key=found.get), "prompt-on-screen"
    try:                                                    # Codex session ids are UUIDv7: they hold their start time
        born = int(session.replace("-", "")[:12], 16) / 1000
    except (ValueError, AttributeError):
        born = 0
    if born:
        before = {pane: _started(pid) for pane, pid in wins.items()}
        before = {pane: t for pane, t in before.items() if 0 < t <= born + 1}
        if before:
            return max(before, key=before.get), "opened-before-session"
    return None, "not-found"


def showing_sessions(pane):
    """The tmux sessions whose terminal shows this pane's window right now. A window can belong to more than
    one session (grouped or linked sessions: e.g. each terminal opens `tmux new -t main`), so this isn't
    only the pane's own session. Falls back to the pane's own session when none shows it."""
    win = _tmux("display-message", "-p", "-t", pane, "#{window_id}")
    own = _tmux("display-message", "-p", "-t", pane, "#{session_id}")
    rows = [r.split() for r in _tmux("list-windows", "-a", "-F",
                                      "#{session_id} #{window_id} #{window_active} #{session_attached}").splitlines()]
    showing = [r[0] for r in rows if len(r) == 4 and r[1] == win and r[2] == "1" and r[3] != "0"]
    return list(dict.fromkeys(showing)) or ([own] if own else [])


def title_mark(pane, sessions=None):
    """Terminals such as Ghostty run all their windows in one process, so the process can't say which
    window shows the agent. Instead, every tmux session showing the agent's window briefly sets its
    terminal's title to a marker that KWin can look for; a moment later the title goes back to normal."""
    sessions = sessions if sessions is not None else showing_sessions(pane)
    ttys = [t for sess in sessions for t in _tmux("list-clients", "-t", sess, "-F", "#{client_tty}").splitlines() if t]
    if not ttys:
        return None
    mark = f"orb-it-{os.getpid()}-{int(time.time() * 1000) % 100000}"
    for sess in sessions:
        _tmux("set-option", "-t", sess, "set-titles", "on")
        _tmux("set-option", "-t", sess, "set-titles-string", mark)
    for t in ttys:
        _tmux("refresh-client", "-t", t)
    time.sleep(0.3)                                   # the terminal takes the new title

    def restore():
        for sess in sessions:
            _tmux("set-option", "-t", sess, "set-titles-string", "#{pane_title}")
        for t in ttys:
            _tmux("refresh-client", "-t", t)

        def unset():
            for sess in sessions:
                _tmux("set-option", "-u", "-t", sess, "set-titles")
                _tmux("set-option", "-u", "-t", sess, "set-titles-string")
            return False
        GLib.timeout_add(400, unset)
        return False
    GLib.timeout_add(1500, restore)
    return mark


def raise_window(pids, pane=None):
    """Bring forward the window showing the agent: in tmux, its own window and pane, in the terminal window
    showing that session (found by its title); otherwise the first normal window owned by one of `pids`."""
    import json as _json
    mark = None
    pane = pane or tmux_pane(pids)
    if pane:
        show_pane(pids, pane)
        mark = title_mark(pane)
    pids = terminal_pids(pids)
    if not pids and not mark:
        return False
    h = _hypr()
    if h is not None:
        return h.raise_window(pids, mark)
    return run_kwin_script(KWIN_JS % (_json.dumps(pids), _json.dumps(mark)), "inbox-orb-raise")


# ------------------------------------------------------------------ which window is in front
INBOX_BUS = "org.customizations.InboxOrb"
INBOX_PATH = "/InboxOrb"
INBOX_XML = f"""<node><interface name="{INBOX_BUS}">
  <method name="ActiveWindow"><arg name="pid" type="i" direction="in"/></method>
  <method name="ActiveMark"><arg name="yes" type="i" direction="in"/></method>
</interface></node>"""
ACTIVE_JS = f"""
const w = workspace.activeWindow;
callDBus("{INBOX_BUS}", "{INBOX_PATH}", "{INBOX_BUS}", "ActiveWindow", w ? w.pid : 0);
"""
# Is the window in front the one whose title carries this marker (see title_mark)? 1 or 0.
MARK_JS = """
const w = workspace.activeWindow;
callDBus("%s", "%s", "%s", "ActiveMark", (w && w.caption && w.caption.indexOf(%%s) >= 0) ? 1 : 0);
""" % (INBOX_BUS, INBOX_PATH, INBOX_BUS)


# Loaded only while something waits for you in the inbox: KWin tells the inbox each time another
# window comes to the front, instead of the inbox asking every second.
WATCH_PLUGIN = "inbox-orb-watch"


class ActiveWindow:
    """Asks KWin which window is in front; KWin answers by calling ActiveWindow(pid) on the
    inbox's own D-Bus name. ask(callback) calls callback(pid) once (0 if nobody answers).
    A watcher script left loaded by an earlier inbox is unloaded at the start, off the main loop (KWin can be
    slow)."""
    def __init__(self):
        self.waiting = []
        self.ok = False
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            node = Gio.DBusNodeInfo.new_for_xml(INBOX_XML)
            self.bus.register_object(INBOX_PATH, node.interfaces[0], self._call, None, None)
            Gio.bus_own_name_on_connection(self.bus, INBOX_BUS, Gio.BusNameOwnerFlags.REPLACE, None, None)
            self.ok = True
        except GLib.Error:
            pass

        self._tidy = None
        if self.ok and _hypr() is None:              # one left behind by an earlier inbox
            self._tidy = threading.Thread(target=unload_kwin_script, args=(WATCH_PLUGIN,), daemon=True)
            self._tidy.start()

    def _call(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        if method == "ActiveMark":
            yes = bool(int(params.unpack()[0]))
            waiting, self.mark_waiting = getattr(self, "mark_waiting", []), []
            for cb in waiting:
                try:
                    cb(yes)
                except Exception:
                    pass
            return
        if method == "ActiveWindow":
            pid = int(params.unpack()[0])
            self._answer(pid)

    def ask_mark(self, mark, callback):
        """callback(True) if the window in front carries `mark` in its title, else callback(False)."""
        import json as _json
        h = _hypr()
        if h is not None:
            yes = bool(mark) and mark in (h.active_window().get("title") or "")
            GLib.idle_add(lambda: (callback(yes), False)[1])
            return
        if not self.ok:
            callback(False)
            return
        self.mark_waiting = getattr(self, "mark_waiting", []) + [callback]
        if not run_kwin_script(MARK_JS % _json.dumps(mark), "inbox-orb-mark"):
            waiting, self.mark_waiting = self.mark_waiting, []
            for cb in waiting:
                cb(False)

    def _answer(self, pid):
        waiting, self.waiting = self.waiting, []
        for cb in waiting:
            try:
                cb(pid)
            except Exception:
                pass
        return False

    def ask(self, callback):
        h = _hypr()
        if h is not None:
            pid = h.active_window().get("pid") or 0
            GLib.idle_add(lambda: (callback(int(pid)), False)[1])
            return
        if not self.ok:
            callback(0)
            return
        first = not self.waiting
        self.waiting.append(callback)
        if first:
            if not run_kwin_script(ACTIVE_JS, "inbox-orb-active"):
                self._answer(0)
                return
            GLib.timeout_add(1500, lambda: self._answer(0) if self.waiting else False)


# ------------------------------------------------------------------ answering a prompt already on screen (tmux)
PROMPT_RE = re.compile(r"No, and tell (Claude|Codex) what to do differently")


def tmux_pane(pids):
    """The tmux pane an agent runs in ("%3"), or None when it isn't in tmux."""
    pids = {int(p) for p in pids if str(p).isdigit() or isinstance(p, int)}
    if not any(_comm(p).startswith("tmux") for p in pids):
        return None
    try:
        out = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_id} #{pane_pid}"],
                             capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit() and int(parts[1]) in pids:
            return parts[0]
    return None


def _screen(pane):
    try:
        return subprocess.run(["tmux", "capture-pane", "-p", "-t", pane], capture_output=True, text=True,
                              timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def prompt_on_screen(pane):
    """"claude" or "codex" when that agent's permission prompt is showing in the pane, else None."""
    if not pane:
        return None
    m = None
    for m in PROMPT_RE.finditer(_screen(pane)[-4000:]):
        pass
    return m.group(1).lower() if m else None


def answer_on_screen(pane, agent, allow):
    """Answer the permission prompt showing in the pane, as if you'd pressed the key there:
    Codex "y" or Esc; Claude Enter on its highlighted "1. Yes" or Esc. Checks the prompt is
    there first, and afterwards that it's gone. True if it worked."""
    screen = _screen(pane)
    if prompt_on_screen(pane) != agent:
        return False
    if allow:
        if agent == "codex":
            keys = ["y"]
        elif re.search(r"[❯›>]\s*1\.\s*Yes", screen):
            keys = ["Enter"]
        else:
            return False                  # something other than "Yes" is selected: leave it to you
    else:
        keys = ["Escape"]
    try:
        subprocess.run(["tmux", "send-keys", "-t", pane, *keys], timeout=2, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    import time
    time.sleep(0.8)
    return prompt_on_screen(pane) != agent


# ------------------------------------------------------------------ the inbox as the notification service
NOTIFY_NAME = "org.freedesktop.Notifications"
NOTIFY_PATH = "/org/freedesktop/Notifications"
NOTIFY_XML = """<node><interface name="org.freedesktop.Notifications">
  <method name="Notify">
    <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
    <arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/>
  </method>
  <method name="CloseNotification"><arg type="u" direction="in"/></method>
  <method name="GetCapabilities"><arg type="as" direction="out"/></method>
  <method name="GetServerInformation">
    <arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/>
  </method>
  <method name="Inhibit">
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="a{sv}" direction="in"/><arg type="u" direction="out"/>
  </method>
  <method name="UnInhibit"><arg type="u" direction="in"/></method>
  <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
  <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
  <signal name="ActivationToken"><arg type="u"/><arg type="s"/></signal>
</interface></node>"""


class NotificationServer:
    """The desktop's notification service, run by the inbox when nothing else provides one
    (Plasma only does while its Notifications widget is on a panel). Apps get proper answers,
    and every notification goes into the inbox; there are no popups. If Plasma's service starts
    later it takes over (we allow that), and the inbox goes back to listening in.
      on_notify(app, summary, body, hints, actions, id, replaces_id)
      on_close(id)                      the app took it back
      on_quiet(bool)                    an app (e.g. the focus orb) asked for quiet, or stopped"""

    def __init__(self, on_notify, on_close, on_quiet):
        self.on_notify, self.on_close, self.on_quiet = on_notify, on_close, on_quiet
        self.serving = False
        self.next_id = int(time.time()) & 0x7FFFFFFF      # unique across restarts
        self.inhibitors = {}                              # cookie -> sender
        self.watches = {}                                 # sender -> watch id
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            node = Gio.DBusNodeInfo.new_for_xml(NOTIFY_XML)
            self.reg = self.bus.register_object(NOTIFY_PATH, node.interfaces[0], self._call, None, None)
            Gio.bus_own_name_on_connection(self.bus, NOTIFY_NAME, Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT,
                                           self._acquired, self._lost)
        except GLib.Error:
            self.bus = None

    def _acquired(self, *a):
        self.serving = True

    def _lost(self, *a):
        self.serving = False

    def inhibited(self):
        return bool(self.inhibitors)

    def _call(self, conn, sender, path, iface, method, params, inv):
        try:
            if method == "Notify":
                app, replaces, _icon, summary, body, actions, hints, _timeout = params.unpack()
                hints = dict(hints) if isinstance(hints, dict) else {}
                hints["_sender"] = sender                  # who to tell when you press one of its buttons
                nid = replaces or self._new_id()
                acts = [[actions[i], actions[i + 1]] for i in range(0, len(actions) - 1, 2)]
                inv.return_value(GLib.Variant("(u)", (nid,)))
                GLib.idle_add(lambda: (self.on_notify(app, plain(summary), plain(body), hints, acts, nid, replaces),
                                       False)[1])
            elif method == "CloseNotification":
                nid = params.unpack()[0]
                inv.return_value(None)
                self.closed(nid, 3)
                GLib.idle_add(lambda: (self.on_close(nid), False)[1])
            elif method == "GetCapabilities":
                inv.return_value(GLib.Variant("(as)", (["body", "actions", "persistence", "inhibitions"],)))
            elif method == "GetServerInformation":
                inv.return_value(GLib.Variant("(ssss)", ("Inbox orb", "customizations", "1.0", "1.2")))
            elif method == "Inhibit":
                cookie = self._new_id()
                self.inhibitors[cookie] = sender
                if sender not in self.watches:            # the app goes away: its quiet goes too
                    self.watches[sender] = Gio.bus_watch_name_on_connection(
                        self.bus, sender, Gio.BusNameWatcherFlags.NONE, None, self._gone)
                inv.return_value(GLib.Variant("(u)", (cookie,)))
                self.on_quiet(True)
            elif method == "UnInhibit":
                self.inhibitors.pop(params.unpack()[0], None)
                inv.return_value(None)
                self.on_quiet(self.inhibited())
            else:
                inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)
        except Exception as e:                            # never leave a caller hanging
            try:
                inv.return_dbus_error("org.freedesktop.DBus.Error.Failed", str(e))
            except Exception:
                pass

    def _gone(self, conn, name):
        self.inhibitors = {c: s for c, s in self.inhibitors.items() if s != name}
        wid = self.watches.pop(name, None)
        if wid:
            Gio.bus_unwatch_name(wid)
        self.on_quiet(self.inhibited())

    def _new_id(self):
        self.next_id = (self.next_id + 1) & 0xFFFFFFFF or 1
        return self.next_id

    def _emit(self, signal, args):
        if self.bus is None or not self.serving:
            return
        try:
            self.bus.emit_signal(None, NOTIFY_PATH, NOTIFY_NAME, signal, args)
        except GLib.Error:
            pass

    def closed(self, nid, reason):
        """Tell the app its notification is gone (2: you dismissed it, 3: it closed it itself)."""
        if nid:
            self._emit("NotificationClosed", GLib.Variant("(uu)", (int(nid), int(reason))))

    def alive(self, name):
        """The app that sent a notification is still running (its bus name still has an owner)."""
        if self.bus is None or not name:
            return False
        try:
            r = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "NameHasOwner", GLib.Variant("(s)", (name,)), GLib.VariantType("(b)"),
                                   Gio.DBusCallFlags.NONE, 500, None)
            return bool(r.unpack()[0])
        except GLib.Error:
            return False

    def invoke(self, nid, key, token=None):
        """You chose one of the notification's actions in the inbox. On Wayland the app needs an activation
        token to bring its window forward, sent just before the action (as Plasma does)."""
        if nid:
            if token:
                self._emit("ActivationToken", GLib.Variant("(us)", (int(nid), token)))
            self._emit("ActionInvoked", GLib.Variant("(us)", (int(nid), key)))
            self.closed(nid, 2)
