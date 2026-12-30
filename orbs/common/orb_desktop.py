"""Hyprland's side of things: its two sockets, one to ask and one that tells.

  is_hyprland()             this is a Hyprland session (its own variables say so)
  hypr()                    the Hypr below, or None when Hyprland can't be reached
  Hypr.ask(cmd)             a reply's text ("j/clients", "version" …); None if Hyprland can't be reached
  Hypr.json(cmd)            the same, read as JSON ("clients" → hyprctl -j clients)
  Hypr.dispatch(lua, old)   run a dispatcher: lua is the 0.55+ form ('hl.dsp.focus({ workspace = 3 })'),
                            old the hyprlang one ("workspace 3"); the first that Hyprland takes is kept
  Hypr.listen(cb)           cb(event, data) for each event ("workspacev2", "openwindow" …), in the GTK main loop
  workspaces(), clients(), monitors(), active_workspace(), active_window()

Lua or hyprlang: Hyprland 0.55 moved its config to ~/.config/hypr/hyprland.lua (the old hyprland.conf still loads
when there's no .lua, for a release or two). config_kind() says which this session reads.

  terminal(argv), system_monitor(preferred), settings_cmd(page): the apps to open for those jobs, whichever are
  installed.

Nothing here changes anything unless asked (dispatch); asking never blocks for long (a short timeout).
"""

import json
import os
import socket

def is_hyprland():
    cur = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("XDG_SESSION_DESKTOP", "")).lower()
    return bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")) or "hyprland" in cur


def config_dir():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "hypr")


def config_kind():
    """'lua' when Hyprland reads hyprland.lua (0.55 and later prefer it), 'conf' for the old hyprland.conf."""
    d = config_dir()
    if os.path.isfile(os.path.join(d, "hyprland.lua")):
        return "lua"
    if os.path.isfile(os.path.join(d, "hyprland.conf")):
        return "conf"
    v = _version_tuple()
    return "lua" if v is None or v >= (0, 55) else "conf"


def _version_tuple():
    h = hypr()
    if h is None:
        return None
    try:
        tag = (h.json("version") or {}).get("tag", "") or (h.json("version") or {}).get("version", "")
        parts = tag.lstrip("v").split("-")[0].split(".")
        return int(parts[0]), int(parts[1])
    except Exception:
        return None


MINIMIZED = "special:minimized"
MIN_TAG = "orbit-min-"


class Hypr:
    def __init__(self, sig):
        rt = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        base = os.path.join(rt, "hypr", sig)
        if not os.path.exists(os.path.join(base, ".socket.sock")):
            base = os.path.join("/tmp", "hypr", sig)               # (before Hyprland 0.40)
        self.cmd_path = os.path.join(base, ".socket.sock")
        self.event_path = os.path.join(base, ".socket2.sock")
        self.dispatch_form = None                                  # "lua" or "old", once one has worked
        self._listen = None

    # ---------------- asking
    def ask(self, cmd, timeout=1.0):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(self.cmd_path)
            s.sendall(cmd.encode())
            chunks = []
            while True:
                b = s.recv(65536)
                if not b:
                    break
                chunks.append(b)
            return b"".join(chunks).decode(errors="replace")
        except OSError:
            return None
        finally:
            s.close()

    def json(self, what):
        out = self.ask("j/" + what)
        if out is None:
            return None
        try:
            return json.loads(out)
        except ValueError:
            return None

    def ok(self):
        return self.ask("version") is not None

    # ---------------- doing
    def dispatch(self, lua, old):
        """Hyprland 0.55+ with a Lua config takes a Lua expression; earlier ones, or a hyprland.conf, the old
        'name args' form. Tries the one that worked last first."""
        order = ["lua", "old"] if self.dispatch_form != "old" else ["old", "lua"]
        for form in order:
            arg = lua if form == "lua" else old
            if not arg:
                continue
            out = self.ask("dispatch " + arg)
            if out is not None and out.strip().lower().startswith("ok"):
                self.dispatch_form = form
                return True
        return False

    def focus_workspace(self, ws_id):
        return self.dispatch(f'hl.dsp.focus({{ workspace = "{int(ws_id)}" }})', f"workspace {int(ws_id)}")

    def focus_window(self, address):
        a = str(address)
        c = next((c for c in self.minimized() if c.get("address") == a), None)
        if c is not None:                                              # (it comes back where it was)
            return self.restore([c])
        return self.dispatch(f'hl.dsp.focus({{ window = "address:{a}" }})', f"focuswindow address:{a}")

    # Hyprland has no minimizing: a minimized window waits on a hidden workspace, with a tag saying where it was
    def _to_workspace(self, address, ws):
        return self.dispatch(f'hl.dsp.window.move({{ workspace = {json.dumps(ws)}, follow = false, window = "address:{address}" }})',
                             f"movetoworkspacesilent {ws},address:{address}")

    def _tag(self, address, tag):
        return self.dispatch(f'hl.dsp.window.tag({{ tag = {json.dumps(tag)}, window = "address:{address}" }})',
                             f"tagwindow {tag} address:{address}")

    def minimized(self):
        """The minimized windows, last one first; each with "was" (its workspace: "3", "name:mail")."""
        out = []
        for c in self.clients():
            if (c.get("workspace") or {}).get("name") == MINIMIZED:
                t = next((t for t in c.get("tags") or [] if str(t).startswith(MIN_TAG)), "")
                when, _, was = str(t)[len(MIN_TAG):].partition(":")
                out.append((int(when) if when.isdigit() else 0, {**c, "was": was}))
        return [c for _t, c in sorted(out, key=lambda x: -x[0])]

    def minimize(self):
        """The window in use, out of the way. True if there was one."""
        import time
        c = self.active_window()
        ws = c.get("workspace") or {}
        if not c.get("address") or ws.get("name") == MINIMIZED:
            return False
        for t in c.get("tags") or []:
            if str(t).startswith(MIN_TAG):
                self._tag(c["address"], "-" + str(t))
        n, name = ws.get("id"), str(ws.get("name") or "")
        was = str(n) if isinstance(n, int) and n > 0 else name if name.startswith("special") else f"name:{name}"
        self._tag(c["address"], f"+{MIN_TAG}{int(time.time() * 1000)}:{was}")
        return self._to_workspace(c["address"], MINIMIZED)

    def restore(self, windows=None):
        """Minimized windows (all of them, or these) back on the workspaces they were on, and the keyboard to the last
        one minimized here, else the last one anywhere. True if there were any."""
        cs = self.minimized() if windows is None else list(windows)
        here = str(self.active_workspace().get("id") or "")
        for c in reversed(cs):
            self._to_workspace(c["address"], c["was"] or here or "1")
            for t in c.get("tags") or []:
                if str(t).startswith(MIN_TAG):
                    self._tag(c["address"], "-" + str(t))
        if not cs:
            return False
        a = next((c for c in cs if c["was"] in (here, "")), cs[0])["address"]
        return self.dispatch(f'hl.dsp.focus({{ window = "address:{a}" }})', f"focuswindow address:{a}")

    def raise_window(self, pids=(), mark=None):
        """Bring forward a window: the one whose title carries mark, else the first owned by one of pids. Its
        workspace comes with it (focusing a window on another workspace goes there). True if one was found."""
        pids = {int(p) for p in pids or ()}
        cs = [c for c in self.clients() if c.get("mapped", True)]
        hit = next((c for c in cs if mark and mark in (c.get("title") or "")), None) or \
            next((c for c in cs if c.get("pid") in pids), None)
        if hit is None:
            return False
        if (hit.get("workspace") or {}).get("id", 1) < 0:              # on a special (scratchpad) workspace
            name = (hit["workspace"].get("name") or "").replace("special:", "")
            if hit["workspace"].get("name") == MINIMIZED:
                return self.focus_window(hit["address"])
            self.dispatch(f'hl.dsp.workspace.toggle_special("{name}")', f"togglespecialworkspace {name}")
        return self.focus_window(hit["address"])

    def monitor(self, output, mode="preferred", position="auto", disabled=False, mirror=None):
        """Set one screen now (not saved in your config): on, where, mirrored, or off. True if Hyprland took it."""
        if disabled:
            lua = f'hl.monitor({{ output = "{output}", disabled = true }})'
            old = f"monitor {output},disable"
        else:
            extra = f', mirror = "{mirror}"' if mirror else ""
            lua = f'hl.monitor({{ output = "{output}", mode = "{mode}", position = "{position}", scale = "auto"{extra} }})'
            old = f"monitor {output},{mode},{position},auto" + (f",mirror,{mirror}" if mirror else "")
        for cmd in ("eval " + lua, "keyword " + old):
            out = self.ask(cmd)
            if out is not None and out.strip().lower().startswith("ok"):
                return True
        return False

    def all_monitors(self):
        """Every screen, the ones turned off too."""
        return [m for m in (self.json("monitors all") or []) if isinstance(m, dict)] or self.monitors()

    # ---------------- reading
    def workspaces(self):
        return [w for w in (self.json("workspaces") or []) if isinstance(w, dict)]

    def clients(self):
        return [c for c in (self.json("clients") or []) if isinstance(c, dict)]

    def monitors(self):
        return [m for m in (self.json("monitors") or []) if isinstance(m, dict)]

    def reload(self, keep=True):
        """Hyprland reads its config again (Orb-it's file changed), and every screen keeps the resolution,
        place and scale it had: one set by hand, or by a display app, isn't in the config, and a reload would
        otherwise put the screen back to its default (a VM's small one, say). keep=False: the config decides (the
        screens themselves were just changed in it)."""
        import time
        before = {m.get("name"): m for m in self.monitors() if m.get("name")} if keep else {}
        out = self.ask("reload")
        time.sleep(0.4)
        after = {m.get("name"): m for m in self.monitors() if m.get("name")}
        for name, b in before.items():
            a = after.get(name)
            if a is None:
                continue
            same = all(a.get(k) == b.get(k) for k in ("width", "height", "x", "y", "scale")) and \
                abs((a.get("refreshRate") or 0) - (b.get("refreshRate") or 0)) < 0.5
            if same:
                continue
            mode = f"{b.get('width')}x{b.get('height')}@{(b.get('refreshRate') or 60):.2f}"
            pos = f"{b.get('x', 0)}x{b.get('y', 0)}"
            sc = b.get("scale") or 1
            lua = (f'hl.monitor({{ output = "{name}", mode = "{mode}", position = "{pos}", scale = {sc:g} }})')
            old = f"monitor {name},{mode},{pos},{sc:g}"
            for cmd in ("eval " + lua, "keyword " + old):
                r = self.ask(cmd)
                if r is not None and r.strip().lower().startswith("ok"):
                    break
        return out

    def active_workspace(self):
        return self.json("activeworkspace") or {}

    def active_window(self):
        return self.json("activewindow") or {}

    # ---------------- being told
    def listen(self, cb):
        """cb(event, data) for each line Hyprland sends ('workspacev2', '3,3'). Reconnects if Hyprland restarts.
        Runs in the GTK main loop (GLib), no thread."""
        from gi.repository import GLib
        state = {"sock": None, "buf": b"", "watch": 0}

        def connect():
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                s.connect(self.event_path)
            except OSError:
                s.close()
                GLib.timeout_add_seconds(3, lambda: (connect(), False)[1])
                return
            s.setblocking(False)
            state["sock"], state["buf"] = s, b""
            state["watch"] = GLib.io_add_watch(s.fileno(), GLib.PRIORITY_DEFAULT,
                                               GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, readable)

        def readable(_fd, cond):
            s = state["sock"]
            try:
                data = s.recv(65536) if cond & GLib.IO_IN else b""
            except BlockingIOError:
                return True
            except OSError:
                data = b""
            if not data:                                       # Hyprland went away: try again in a while
                s.close()
                state["sock"] = None
                GLib.timeout_add_seconds(3, lambda: (connect(), False)[1])
                return False
            state["buf"] += data
            *lines, state["buf"] = state["buf"].split(b"\n")
            for line in lines:
                ev, _, rest = line.decode(errors="replace").partition(">>")
                if ev:
                    try:
                        cb(ev, rest)
                    except Exception as e:
                        import sys
                        print(f"desktop: {ev} handler: {e}", file=sys.stderr)
            return True
        connect()
        self._listen = state
        return state


_HYPR = []


def hypr():
    """The Hypr for this session (None when this isn't Hyprland)."""
    if not _HYPR:
        sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
        _HYPR.append(Hypr(sig) if sig else None)
    return _HYPR[0]


def key_to_hypr(text):
    """'Super+F8' (how Orb-it writes a shortcut) → 'SUPER + F8' (Hyprland's). '' stays ''."""
    if not text:
        return ""
    names = {"meta": "SUPER", "super": "SUPER", "ctrl": "CTRL", "control": "CTRL", "alt": "ALT", "shift": "SHIFT",
             "del": "Delete", "delete": "Delete", "esc": "Escape", "space": "space", "ins": "Insert",
             "pgup": "Prior", "pgdown": "Next", "print": "Print", "return": "Return", "enter": "Return",
             "backspace": "BackSpace"}
    parts = [p.strip() for p in text.split("+") if p.strip()]
    out = [names.get(p.lower(), p if len(p) > 1 else p.upper()) for p in parts]
    if out == ["SUPER"]:
        return "SUPER + SUPER_L"                      # (the key alone: Hyprland binds it as itself, on release)
    return " + ".join(out)


# ------------------------------------------------------------------ apps for jobs, whichever are installed
def _which(name):
    import shutil
    return shutil.which(name)


TERMINALS = (("kitty", []), ("foot", []), ("alacritty", ["-e"]), ("ghostty", ["-e"]),
             ("wezterm", ["start", "--"]), ("gnome-terminal", ["--"]), ("xterm", ["-e"]))


def terminal(argv=None):
    """A command that opens a terminal (running argv, if given), or None: kitty, foot, Alacritty, Ghostty, WezTerm…,
    whichever is installed."""
    for name, run in TERMINALS:
        if _which(name):
            return [name] + (run + list(argv) if argv else [])
    return None


def system_monitor(preferred=None):
    """The system monitor to open: preferred (a command line) if it's installed, else the first that is."""
    if preferred:
        p = preferred.split() if isinstance(preferred, str) else list(preferred)
        if p and p[0] in ("htop", "btop", "top"):
            if _which(p[0]):
                return terminal(p)
        elif p and _which(p[0]):
            return p
    for app in ("missioncenter", "resources", "gnome-system-monitor"):
        if _which(app):
            return [app]
    for tui in ("btop", "htop", "top"):
        if _which(tui):
            return terminal([tui])
    return None


# settings jobs, and the apps that do them (the first one installed)
SETTINGS = {
    "sound": ["pavucontrol", "pwvucontrol"],
    "network": ["nm-connection-editor", "nmtui"],
    "bluetooth": ["blueman-manager", "overskride", "blueberry"],
    "displays": ["nwg-displays", "wdisplays"],
    "night light": ["hyprsunset"],
    "power": ["xfce4-power-manager-settings", "gnome-power-statistics"],
    "workspaces": [],
}
TUI = {"nmtui"}


def settings_cmd(page):
    """A command for a settings job ("sound", "network", "bluetooth", "displays", "workspaces"…): the app that does
    it, if one is installed. None when there's nothing to open."""
    if page == "displays" and config_kind() == "lua":      # (Hyprspace, Screens: those apps write the old kind of config)
        start = os.path.join(os.environ.get("CUSTOMIZATIONS") or "/customizations", "orb-it", "start-orb-it.sh")
        if os.path.isfile(start):
            return [start, "--page", "screens"]
    for app in SETTINGS.get(page, []):
        if _which(app):
            return terminal([app]) if app in TUI else [app]
    if page == "workspaces":
        here = os.environ.get("CUSTOMIZATIONS") or "/customizations"
        return [os.path.join(here, "hyprland", "session.sh"), "config"]
    return None
