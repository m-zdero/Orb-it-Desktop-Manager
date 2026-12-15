"""Which desktop the orbs are running on, and Hyprland's side of things.

  kind()                    "hyprland", "kde" or "other" (from the session's own variables)
  is_hyprland(), is_kde()

Hyprland (it has no D-Bus for its workspaces and windows: it has two sockets, one to ask and one that tells):
  hypr()                    the Hypr below, or None when this isn't a Hyprland session
  Hypr.ask(cmd)             a reply's text ("j/clients", "version" …); None if Hyprland can't be reached
  Hypr.json(cmd)            the same, read as JSON ("clients" → hyprctl -j clients)
  Hypr.dispatch(lua, old)   run a dispatcher: lua is the 0.55+ form ('hl.dsp.focus({ workspace = 3 })'),
                            old the hyprlang one ("workspace 3"); the first that Hyprland takes is kept
  Hypr.listen(cb)           cb(event, data) for each event ("workspacev2", "openwindow" …), in the GTK main loop
  workspaces(), clients(), monitors(), active_workspace(), active_window()

Lua or hyprlang: Hyprland 0.55 moved its config to ~/.config/hypr/hyprland.lua (the old hyprland.conf still loads
when there's no .lua, for a release or two). config_kind() says which this session reads.

Nothing here changes anything unless asked (dispatch); asking never blocks for long (a short timeout).
"""

import json
import os
import socket

_KIND = None


def kind():
    global _KIND
    if _KIND is None:
        cur = (os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get("XDG_SESSION_DESKTOP", "") + ":"
               + os.environ.get("DESKTOP_SESSION", "")).lower()
        if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or "hyprland" in cur:
            _KIND = "hyprland"
        elif "kde" in cur or "plasma" in cur or os.environ.get("KDE_FULL_SESSION"):
            _KIND = "kde"
        else:
            _KIND = "other"
    return _KIND


def is_hyprland():
    return kind() == "hyprland"


def is_kde():
    return kind() == "kde"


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
            self.dispatch(f'hl.dsp.workspace.toggle_special("{name}")', f"togglespecialworkspace {name}")
        return self.focus_window(hit["address"])

    # ---------------- reading
    def workspaces(self):
        return [w for w in (self.json("workspaces") or []) if isinstance(w, dict)]

    def clients(self):
        return [c for c in (self.json("clients") or []) if isinstance(c, dict)]

    def monitors(self):
        return [m for m in (self.json("monitors") or []) if isinstance(m, dict)]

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
    """'Meta+F8' (KDE's way of writing a shortcut) → 'SUPER + F8' (Hyprland's). '' stays ''."""
    if not text:
        return ""
    names = {"meta": "SUPER", "super": "SUPER", "ctrl": "CTRL", "control": "CTRL", "alt": "ALT", "shift": "SHIFT",
             "del": "Delete", "delete": "Delete", "esc": "Escape", "space": "space", "ins": "Insert",
             "pgup": "Prior", "pgdown": "Next", "print": "Print", "return": "Return", "enter": "Return"}
    parts = [p.strip() for p in text.split("+") if p.strip()]
    out = [names.get(p.lower(), p if len(p) > 1 else p.upper()) for p in parts]
    if out == ["SUPER"]:
        return "SUPER + SUPER_L"                      # (the key alone: Hyprland binds it as itself, on release)
    return " + ".join(out)


# ------------------------------------------------------------------ apps, wherever Plasma's aren't
def _which(name):
    import shutil
    return shutil.which(name)


TERMINALS = (("konsole", ["-e"]), ("kitty", []), ("foot", []), ("alacritty", ["-e"]), ("ghostty", ["-e"]),
             ("wezterm", ["start", "--"]), ("gnome-terminal", ["--"]), ("xterm", ["-e"]))


def terminal(argv=None):
    """A command that opens a terminal (running argv, if given), or None. Konsole first under KDE; outside it
    whichever of kitty, foot, Alacritty, Ghostty, WezTerm… is installed."""
    order = TERMINALS if is_kde() else TERMINALS[1:] + TERMINALS[:1]
    for name, run in order:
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
    for app in ("plasma-systemmonitor", "missioncenter", "resources", "gnome-system-monitor"):
        if _which(app):
            return [app]
    for tui in ("btop", "htop", "top"):
        if _which(tui):
            return terminal([tui])
    return None


# Plasma's settings pages, and what opens the same thing elsewhere (first one installed)
SETTINGS = {
    "kcm_pulseaudio": ["pavucontrol", "pwvucontrol"],
    "kcm_networkmanagement": ["nm-connection-editor", "nmtui"],
    "kcm_bluetooth": ["blueman-manager", "overskride", "blueberry"],
    "kcm_kscreen": ["nwg-displays", "wdisplays"],
    "kcm_nightlight": ["hyprsunset"],
    "kcm_powerdevilprofilesconfig": [],
    "kcm_kwin_virtualdesktops": [],
}
TUI = {"nmtui"}


def settings_cmd(kcm):
    """A command for one of Plasma's settings pages (kcm_pulseaudio…): Plasma's own under KDE, else the app
    that does the same job, if installed. None when there's nothing to open."""
    if is_kde() or _which("kcmshell6") and not is_hyprland():
        if _which("kcmshell6"):
            return ["kcmshell6", kcm]
        if _which("systemsettings"):
            return ["systemsettings", kcm]
    for app in SETTINGS.get(kcm, []):
        if _which(app):
            return terminal([app]) if app in TUI else [app]
    if kcm == "kcm_kwin_virtualdesktops" and is_hyprland():
        here = os.environ.get("CUSTOMIZATIONS") or "/customizations"
        return [os.path.join(here, "hyprland", "session.sh"), "config"]
    return None
