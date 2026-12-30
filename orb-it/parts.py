"""Building blocks for Orb-it: settings files, applying changes, rows and controls, icons."""
import json
import math
import os
import subprocess
import threading
import weakref
import time

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango  # noqa: E402

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "orbs")

# ------------------------------------------------------------------ settings files
LIVE_KEYS = {"fade_closed", "closed_opacity", "stay_open", "hidden_orbs"}     # the orbs pick these up as they change (orb_fade)


class Store:
    """One orb's settings file. Reads the file fresh for every get (an orb may have changed it),
    and changes only the keys it's given (read, change, write back)."""
    def __init__(self, path, defaults, orbs):
        self.path, self.defaults, self.orbs = path, defaults, orbs

    def read(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, key):
        v = self.read().get(key)
        d = self.defaults.get(key)
        if v is None or (d is not None and type(v) is not type(d)):
            return d
        return v

    def set(self, key, value):
        d = self.read()
        if d.get(key) == value and key in d:
            return
        d[key] = value
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, self.path)
        if key in LIVE_KEYS:
            APPLY._say("Saved")
        else:
            APPLY.changed(self.orbs)


class AgentStore(Store):
    """One agent's own settings, kept in an orb's settings file under agent_settings[agent id]. A key the
    agent hasn't set yet shows (and works with) the shared value."""
    def __init__(self, base, who):
        super().__init__(base.path, base.defaults, base.orbs)
        self.base, self.who = base, who
        self.path = f"{base.path}#{who}"             # its controls stay in step with each other, not other agents'

    def read(self):
        d = self.base.read()
        per = d.get("agent_settings")
        own = per.get(self.who) if isinstance(per, dict) else None
        return {**d, **{k: v for k, v in own.items() if v is not None}} if isinstance(own, dict) else d

    def set(self, key, value):
        d = self.base.read()
        per = dict(d["agent_settings"]) if isinstance(d.get("agent_settings"), dict) else {}
        own = dict(per.get(self.who) or {})
        if key in own and own[key] == value:
            return
        own[key] = value
        per[self.who] = own
        self.base.set("agent_settings", per)


THEME_LISTENERS = []      # called after the style changes (Orb-it restyles itself at once)

# ------------------------------------------------------------------ hidden: AI options (type hideai / showai)
HIDE_AI = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "orbs", "hide-ai")
AI_WIDGETS = []                           # shown only while AI options are (held: GTK's Python wrappers go
AI_TEXTS = []                             # away otherwise); (label, text with AI, text without)
AI_LISTENERS = []                         # called when AI options are hidden or shown again


def ai_hidden():
    return os.path.exists(HIDE_AI)


def ai_only(widget):
    """widget is an AI option: hidden while AI options are."""
    AI_WIDGETS.append(widget)
    if ai_hidden():
        widget.set_no_show_all(True)
        widget.hide()
    return widget


def ai_text(lbl, with_ai, without):
    """A label that mentions AI (agents, approvals) only while AI options show."""
    AI_TEXTS.append((lbl, with_ai, without))
    lbl.set_text(without if ai_hidden() else with_ai)
    return lbl


def set_ai_hidden(hidden):
    """Hide (or show again) every AI option in Orb-it; the flag file tells the inbox and agents' hooks too."""
    if hidden:
        os.makedirs(os.path.dirname(HIDE_AI), exist_ok=True)
        with open(HIDE_AI, "w") as f:
            f.write("AI options hidden in Orb-it and the inbox. Type showai in Orb-it (or delete this file) to show them.\n")
    else:
        try:
            os.remove(HIDE_AI)
        except OSError:
            pass
    for w in list(AI_WIDGETS):
        if not isinstance(w, Gtk.Widget):
            continue
        if hidden:
            w.set_no_show_all(True)
            w.hide()
        else:
            w.set_no_show_all(False)
            w.show_all()
    for lbl, a, b in list(AI_TEXTS):
        try:
            lbl.set_text(b if hidden else a)
        except Exception:
            pass
    for fn in list(AI_LISTENERS):
        try:
            fn()
        except Exception:
            pass
RECOLOR = None            # text -> text with the default colours swapped for the style's (theme.recolor)


def theme_changed():
    for fn in list(THEME_LISTENERS):
        try:
            fn()
        except Exception:
            pass
    GLib.idle_add(_redraw_pictures)          # after Orb-it has taken the new style (also queued for idle)


_PICTURES = weakref.WeakSet()             # every orb icon on show, redrawn in a new style


def _redraw_pictures():
    for pic in list(_PICTURES):
        try:
            pic.queue_draw()
        except Exception:
            pass
    return False


class ThemeStore(Store):
    """~/.config/orbs/theme.json: colours are kept under "colors"."""
    def set(self, key, value):
        super().set(key, value)
        theme_changed()

    def color(self, name, default):
        return (self.read().get("colors") or {}).get(name, default)

    def set_colors(self, colors, style=None, replace=False, workspace=None):
        """New colours; style: the name of the style they are (kept for light mode), or "" for none.
        replace: these are all the colours (a style picked): any others go back to the orbs' own, and the
        workspace colours are the style's (workspace), or follow the colours."""
        d = self.read()
        if replace:
            d.pop("workspace_colors", None)
            if workspace:
                d["workspace_colors"] = list(workspace)
        cur = {} if replace else dict(d.get("colors") or {})
        cur.update(colors)
        d["colors"] = cur
        if style is not None:
            d["style"] = style
        self._write(d)

    def reset(self, keys):
        d = self.read()
        for k in keys:
            d.pop(k, None)
        self._write(d)

    def _write(self, d):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, self.path)
        APPLY.changed(self.orbs)
        theme_changed()


# ------------------------------------------------------------------ applying a change
class Apply:
    """The orbs read their settings when they start: a change is applied by restarting the orbs
    it affects, once the changes stop for a moment (so dragging a number restarts it once)."""
    def __init__(self):
        self.pending, self.timer, self.notify = set(), 0, None

    def changed(self, orbs):
        self.pending |= set(orbs)
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(1400, self._go)
        self._say("Saved")

    def _go(self):
        self.timer = 0
        orbs, self.pending = sorted(self.pending), set()
        running = [o for o in orbs if self.O and self.O.procs(self.O.orb(o))]
        if not running:
            self._say("Saved")
            return False
        names = ", ".join(self.O.orb(o)[1].replace(" orb", "") for o in running)
        self._say(f"Saved · restarting {names}…")

        def work():
            for o in running:
                run(["orbs", "restart", o])
            GLib.idle_add(self._say, f"Saved · restarted {names}")
        threading.Thread(target=work, daemon=True).start()
        return False

    def _say(self, text):
        if self.notify:
            self.notify(text)
        return False


APPLY = Apply()
APPLY.O = None


def run(cmd, timeout=120, input=None, env=None):
    """Run a command; (ok, output). Uses the orbs command where it lives. input goes to its stdin
    (and nowhere else: used for a key the agent's own login reads). env: extra variables (an agent
    account's own folder)."""
    extra = env or {}
    env = dict(os.environ)
    env["PATH"] = user_path(env.get("PATH", ""))
    env.update(extra)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, input=input,
                           stdin=None if input is not None else subprocess.DEVNULL)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, friendly(e, cmd)


USER_BINS = ("~/.local/bin", "~/.opencode/bin", "~/bin")     # where user installers put agents


def user_path(path=None):
    """PATH with the folders user installers use in front, which may not be on Orb-it's own PATH when it
    was started from the desktop."""
    return os.pathsep.join([os.path.expanduser(d) for d in USER_BINS] + [path or os.environ.get("PATH", "")])


def which(cmd):
    """Where a command is, looking where user installers put them too."""
    import shutil
    return shutil.which(cmd, path=user_path())


def friendly(err, cmd=None):
    """An error as a sentence for people: no error codes or Python wording."""
    import re as _re
    name = os.path.basename(str(cmd[0] if isinstance(cmd, (list, tuple)) and cmd else cmd or "")) or "it"
    if isinstance(err, FileNotFoundError):
        return f"{name} isn't installed on this computer"
    if isinstance(err, PermissionError):
        return f"{name} isn't allowed to run"
    if isinstance(err, subprocess.TimeoutExpired):
        return f"{name} didn't answer in time"
    text = str(err)
    text = _re.sub(r"\[Errno \d+\]\s*", "", text)
    text = _re.sub(r"^No such file or directory: '([^']+)'$", lambda m: f"{os.path.basename(m.group(1))} "
                   "couldn't be found", text)
    return text[:1].upper() + text[1:] if text else "Something went wrong"


def in_background(fn, done=None):
    """fn() in a thread; done(result) back on the main loop."""
    def work():
        try:
            res = fn()
        except Exception as e:      # shown, never fatal
            res = e
        if done:
            GLib.idle_add(lambda: (done(res), False)[1])
    threading.Thread(target=work, daemon=True).start()


class Screen:
    """Just enough of a terminal to show what an agent's sign-in is showing right now: text, carriage
    returns, cursor moves and erasing (which pickers and progress bars use to redraw themselves). Colours
    and other codes are dropped. render() gives the screen as text."""
    import re as _re
    CSI = _re.compile(r"\x1b\[([0-9;?<>=]*)[ -/]*([@-~])")
    OSC = _re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")

    def __init__(self, keep=400):
        import codecs
        self.lines, self.row, self.col, self.keep, self.pending = [""], 0, 0, keep, ""
        self.dec = codecs.getincrementaldecoder("utf-8")("replace")

    def _line(self):
        while self.row >= len(self.lines):
            self.lines.append("")
        return self.lines[self.row]

    def _put(self, ch):
        line = self._line()
        if len(line) < self.col:
            line += " " * (self.col - len(line))
        self.lines[self.row] = line[:self.col] + ch + line[self.col + 1:]
        self.col += 1

    def _csi(self, params, final):
        nums = [int(x) if x.isdigit() else 0 for x in params.lstrip("?<>=").split(";")] if params else [0]
        n = nums[0] or 1
        if final == "A":
            self.row = max(0, self.row - n)
        elif final == "B":
            self.row += n
        elif final == "C":
            self.col += n
        elif final == "D":
            self.col = max(0, self.col - n)
        elif final == "E":
            self.row, self.col = self.row + n, 0
        elif final == "F":
            self.row, self.col = max(0, self.row - n), 0
        elif final == "G":
            self.col = n - 1
        elif final in "Hf":
            self.row, self.col = max(0, (nums[0] or 1) - 1), max(0, (nums[1] if len(nums) > 1 else 1) - 1)
        elif final == "J":
            mode = nums[0]
            if mode == 0:
                self.lines[self.row] = self._line()[:self.col]
                del self.lines[self.row + 1:]
            elif mode in (2, 3):
                self.lines, self.row, self.col = [""], 0, 0
        elif final == "K":
            mode, line = nums[0], self._line()
            self.lines[self.row] = (line[:self.col] if mode == 0 else
                                    " " * self.col + line[self.col:] if mode == 1 else "")

    def feed(self, data):
        text = self.pending + self.dec.decode(data)
        self.pending = ""
        cut = text.rfind("\x1b")
        if cut != -1 and not (self.CSI.match(text, cut) or self.OSC.match(text, cut)) and len(text) - cut < 64 \
                and not (len(text) - cut >= 2 and text[cut + 1] not in "[]"):
            text, self.pending = text[:cut], text[cut:]           # a code cut in two: wait for the rest
        i = 0
        while i < len(text):
            c = text[i]
            if c == "\x1b":
                m = self.CSI.match(text, i)
                if m:
                    self._csi(m.group(1), m.group(2))
                    i = m.end()
                    continue
                m = self.OSC.match(text, i)
                i = m.end() if m else i + 2
                continue
            if c == "\r":
                self.col = 0
            elif c == "\n":
                self.row += 1
                self._line()
            elif c == "\b":
                self.col = max(0, self.col - 1)
            elif c == "\t":
                self.col = (self.col // 8 + 1) * 8
            elif ord(c) >= 32 and c != "\x7f":
                self._put(c)
            i += 1
        if len(self.lines) > self.keep:                        # forget what scrolled far off
            drop = len(self.lines) - self.keep
            del self.lines[:drop]
            self.row = max(0, self.row - drop)

    def render(self):
        return "\n".join(line.rstrip() for line in self.lines).strip("\n")


class Login:
    """An agent's own sign-in, run inside Orb-it instead of a terminal window. It runs in a pseudo-terminal,
    so it behaves just as it would in a terminal. on_text(text, urls) gets everything it has said so far, cleaned of
    terminal codes, plus the web addresses in it; on_exit(code) when it ends. send() types into it (a code
    pasted from the browser), stop() ends it. Nothing it says is kept anywhere."""
    import re as _re
    CODES = _re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?<>=]*[ -/]*[@-~]|\x1b[@-Z\\-_]"
                        r"|[\x00-\x08\x0b-\x1f\x7f]")
    LINK = _re.compile(r"\x1b\]8;[^;\x07\x1b]*;(https?://[^\x07\x1b]+)")
    URL = _re.compile(r"https?://[^\s\"'<>\x1b]+")

    def __init__(self, cmd, on_text, on_exit, env=None):
        import fcntl
        import pty
        import struct
        import termios
        self.on_text, self.on_exit, self.raw, self.done = on_text, on_exit, b"", False
        self.term = Screen()
        extra = env
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 1000, 0, 0))   # wide: links stay on one line
        env = dict(os.environ)
        env["PATH"] = user_path(env.get("PATH", ""))
        env["TERM"] = "xterm-256color"
        env.update(extra or {})
        try:
            self.proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, env=env,
                                         start_new_session=True, close_fds=True)
        finally:
            os.close(slave)
        os.set_blocking(self.master, False)
        self._read_id = GLib.io_add_watch(self.master, GLib.PRIORITY_DEFAULT, GLib.IO_IN, self._read)
        # it has ended when the process has, not when the terminal closes: a browser it starts can hold that open
        self._poll_id = GLib.timeout_add(250, self._poll)

    def _drain(self):
        got = False
        while True:
            try:
                data = os.read(self.master, 65536)
            except (BlockingIOError, OSError):
                break
            if not data:
                break
            self.raw = (self.raw + data)[-200000:]
            self.term.feed(data)
            got = True
        if got:
            raw = self.raw.decode("utf-8", "replace")
            text = self.term.render()
            urls = []
            for u in self.LINK.findall(raw) + self.URL.findall(text):
                u = u.rstrip(".,)")
                if u not in urls:
                    urls.append(u)
            self.on_text(text, urls)

    @classmethod
    def screen(cls, raw):
        """What a terminal would be showing: a progress bar that redraws one line (with a carriage return)
        stays one line, at its latest, and a line repeated straight after itself shows once."""
        text = cls.CODES.sub("", raw.replace("\r\n", "\n").replace("\r", "\ue000"))
        out = []
        for line in text.split("\n"):
            parts = [p for p in line.split("\ue000") if p.strip()]
            line = (parts[-1] if parts else "")[:300]
            if not out or line != out[-1]:
                out.append(line)
        return "\n".join(out)

    def _read(self, *_):
        self._drain()
        return not self.done

    def _poll(self):
        if self.proc.poll() is None:
            return True
        self._drain()
        self._finish()
        self.on_exit(self.proc.returncode)
        return False

    def _finish(self):
        if self.done:
            return
        self.done = True
        for sid in (self._read_id, self._poll_id):
            try:
                GLib.source_remove(sid)
            except Exception:
                pass
        try:
            os.close(self.master)
        except OSError:
            pass

    KEYS = {"up": "\x1b[A", "down": "\x1b[B", "left": "\x1b[D", "right": "\x1b[C", "enter": "\r",
            "esc": "\x1b", "space": " ", "tab": "\t", "backspace": "\x7f"}

    def key(self, name):
        self.send(self.KEYS[name])

    def send(self, text):
        if not self.done:
            try:
                os.write(self.master, text.encode())
            except OSError:
                pass

    def stop(self):
        """End it (the sheet closed, or another sign-in started)."""
        if self.done:
            return
        try:
            os.killpg(self.proc.pid, 15)
        except OSError:
            pass
        self._finish()


def in_terminal(cmd, title="Orb-it", env=None, done_file=None):
    """Something that asks questions (a sign-in, a yes/no) runs in a terminal window (kitty, foot, Alacritty,
    Ghostty…, whichever is installed). env: variables for it (an agent account's own folder). done_file: gets the
    command's exit code when it ends, so the caller can wait for that instead of poking at the program while
    you're using it."""
    import shlex
    script = 'export PATH="$HOME/.local/bin:$HOME/.opencode/bin:$PATH"; '   # where user installers put agents
    script += "".join(f"export {k}={shlex.quote(str(v))}; " for k, v in (env or {}).items())
    script += cmd
    if done_file:
        script += f"; echo $? > {shlex.quote(done_file)}"
    script += '; echo; read -rp "Press Enter to close this window. "'
    for term in (["kitty", "--title", title, "bash", "-lc", script],
                 ["foot", "-T", title, "bash", "-lc", script],
                 ["alacritty", "-T", title, "-e", "bash", "-lc", script],
                 ["ghostty", f"--title={title}", "-e", "bash", "-lc", script],
                 ["wezterm", "start", "--", "bash", "-lc", script],
                 ["xterm", "-T", title, "-e", "bash", "-lc", script]):
        try:
            subprocess.Popen(term, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        except OSError:
            continue
    return False


# ------------------------------------------------------------------ icons
ICONS = {
    "all": ("#5fdc8f", '<circle cx="9" cy="12" r="5"/><circle cx="16" cy="8" r="3"/><circle cx="17" cy="16" r="3"/>'),
    "inbox": ("#3fd6d0", '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>'),
    "system": ("#4fb3ff", '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="3"/><path d="M12 3a9 9 0 0 1 9 9"/>'),
    "workspace": ("#b58cff", '<path d="M4 9a2 2 0 1 0 4 0a2 2 0 1 0 -4 0zM10 9a2 2 0 1 0 4 0a2 2 0 1 0 -4 0zM16 9a2 2 0 1 0 4 0a2 2 0 1 0 -4 0zM10 16.5a2 2 0 1 0 4 0a2 2 0 1 0 -4 0z" fill="#b58cff" stroke="none"/>'),
    "time": ("#ffc247", '<path d="M12 4.8A7.2 7.2 0 1 0 19.2 12A5.47 5.47 0 1 1 12 4.8z" fill="#ffc247" stroke="none"/><path d="M24.6 12h-1.5M12 24.6v-1.5M-0.6 12h1.5"/><text x="12" y="2.5" text-anchor="middle" font-size="5" font-weight="700" fill="#ffc247" stroke="none" font-family="Noto Sans, sans-serif">12</text>'),
    "focus": ("#f27fe0", '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5"/><path d="M9 2h6"/>'),
    "trajectory": ("#ff9f5a", '<path d="M3.5 19.5C6 11 12 6 20 4.5"/><path d="M16.2 3.2 20 4.5l-1.6 3.6"/><circle cx="7.2" cy="13.6" r="2.4" fill="#ff9f5a" stroke="none"/>'),
    "mission": ("#f5a524", '<path d="M3 11h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zm0 0a9 9 0 1 1 18 0m0 0v5a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2z"/><path d="M21 16v2a4 4 0 0 1-4 4h-5"/>'),
    "shortcuts": ("#8ad36b", '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M6 13h.01M18 13h.01M10 13h4"/>'),
    # sliders flying off into hyperspace: they narrow towards one point, the knobs too
    "hyprspace": ("#8ad36b", '<path d="M10.11 0.34L10.45 0.46L6.41 13.38L5.18 12.95zM2.61 19.54L4.30 20.13L3.17 23.74L1.23 23.06z" fill="#8ad36b" stroke-width="0.35"/><circle cx="4.62" cy="16.50" r="2.43" stroke-width="1.37"/><path d="M11.82 0.40L12.18 0.40L12.40 6.46L11.60 6.46zM11.44 10.90L12.56 10.90L13.02 23.40L10.98 23.40z" fill="#8ad36b" stroke-width="0.35"/><circle cx="12.00" cy="8.68" r="1.53" stroke-width="0.86"/><path d="M13.55 0.46L13.89 0.34L17.92 10.66L16.86 11.03zM18.69 16.89L20.15 16.38L22.77 23.06L20.83 23.74z" fill="#8ad36b" stroke-width="0.35"/><circle cx="18.41" cy="13.74" r="2.11" stroke-width="1.19"/>'),
    "launchpad": ("#4fb3ff", '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>'),
    "hyprland": ("#3fd6d0", '<rect x="3" y="4" width="8" height="16" rx="2"/><rect x="13" y="4" width="8" height="7" rx="2"/><rect x="13" y="13" width="8" height="7" rx="2"/>'),
    "doctor": ("#ff5a6e", '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7"/><path d="M12 10.5v6M9 13.5h6"/>'),
    "close": ("#93a1ac", '<path d="M6 6l12 12M18 6 6 18"/>'),
    "check": ("#5fdc8f", '<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    "warn": ("#ffc247", '<path d="M12 8v5M12 16.5v.5"/>'),
    "cross": ("#ff5a6e", '<path d="M7 7l10 10M17 7 7 17"/>'),
    "link": ("#3fd6d0", '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'),
    "unlink": ("#93a1ac", '<path d="M18.84 12.25l1.72-1.71a5 5 0 0 0-7.07-7.07l-1.72 1.71M5.17 11.75l-1.71 1.71a5 5 0 0 0 7.07 7.07l1.71-1.71M8 2v3M2 8h3M16 22v-3M22 16h-3"/>'),
}


def _five_moons():
    dots = "".join(f'<circle cx="{32 + 19 * math.cos(math.radians(d)):.1f}" cy="{32 + 19 * math.sin(math.radians(d)):.1f}" r="4.6" fill="{c}"/>'
                   for d, c in zip((-90, -18, 54, 126, 198), ("#3fd6d0", "#4fb3ff", "#b58cff", "#ffc247", "#f27fe0")))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="31" fill="#0b1013"/>'
            '<circle cx="32" cy="32" r="30" fill="none" stroke="#1d2830" stroke-width="2"/>'
            '<circle cx="32" cy="32" r="19" fill="none" stroke="#243039" stroke-width="1.6"/>'
            f'<circle cx="32" cy="32" r="8.5" fill="#4fb3ff"/>{dots}</svg>')


LOGO_SVG = _five_moons()


def _shade(hexc, k):
    """hexc with each channel times k (k < 1: darker; k > 1: lighter)."""
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(int(hexc[i:i + 2], 16) * k))) for i in (1, 3, 5))


def disc_colours():
    """(disc, rim, inner ring): the orb icons' dark disc and the logo's rings, in the current style (Follow
    system theme included). A shade darker than its background, as the orbs sit on the screen; with the
    orbs' own colours, the same as they've always been."""
    bg = RECOLOR("#11181c") if RECOLOR else "#11181c"
    card = RECOLOR("#182127") if RECOLOR else "#182127"
    bg = bg if bg.startswith("#") and len(bg) == 7 else "#11181c"
    card = card if card.startswith("#") and len(card) == 7 else "#182127"
    if sum(int(bg[i:i + 2], 16) for i in (1, 3, 5)) > 3 * 150:      # light mode: light discs, darker rings
        return _shade(card, 1.0), _shade(card, 0.88), _shade(card, 0.78)
    return _shade(bg, 0.65), _shade(card, 1.2), _shade(card, 1.5)


def _restyled_svg(svg):
    """The logo's fixed shades swapped for the current style's (see disc_colours)."""
    disc, rim, inner = disc_colours()
    return svg.replace("#0b1013", disc).replace("#1d2830", rim).replace("#243039", inner)
def app_icon_svg():
    """Orb-it's own icon, as its header shows it: the coloured moons around the centre, in the current style."""
    svg = RECOLOR(LOGO_SVG) if RECOLOR else LOGO_SVG
    return _restyled_svg(svg).replace('viewBox="0 0 64 64"', 'width="64" height="64" viewBox="0 0 64 64"', 1)


def drop_icon_index(base):
    """Your own icon folder's index (icon-theme.cache), set aside. Orb-it used to make one, and GTK believes it even
    once apps have added icons since: those aren't found. Without one GTK looks in the folder itself."""
    old = os.path.join(base, "icon-theme.cache")
    if not os.path.exists(old):
        return False
    import shutil
    keep = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"), "orbs")
    try:
        os.makedirs(keep, exist_ok=True)
        shutil.move(old, os.path.join(keep, "hicolor-icon-theme.cache.set-aside"))
        os.utime(base, None)                                   # (apps that are open look again)
    except OSError:
        return False
    return True


def refresh_app_icon():
    """Keep the icon apps show for Orb-it (when the icon theme isn't Lines, which has its own line-drawn one) in
    the current style. Only writes when it has changed."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    base = os.path.join(data, "icons", "hicolor")
    drop_icon_index(base)
    path = os.path.join(base, "scalable", "apps", "orb-it.svg")
    svg = app_icon_svg() + "\n"
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == svg:
                return False
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(svg)
        os.replace(path + ".tmp", path)
        os.utime(base, None)
    except OSError:
        return False
    return True


_PIX = {}


def svg_pixbuf(svg, px):
    key = (svg, px)
    if key not in _PIX:
        loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
        loader.set_size(px, px)
        loader.write(svg.encode())
        loader.close()
        _PIX[key] = loader.get_pixbuf()
    return _PIX[key]


def icon_svg(name, color=None, width=1.8):
    c, inner = ICONS[name]
    c = color or c
    inner = inner.replace(ICONS[name][0], c)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.5 -1.5 27 27" fill="none" stroke="{c}" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>')


class OrbitLogo(Gtk.DrawingArea):
    """Orb-it's logo, live: the five moons turn slowly around the planet (once every 30 seconds), drawn as LOGO_SVG
    is, in the current style. Drawn in step with the screen's refresh (GTK's frame clock), so it moves smoothly;
    still when the desktop has animations off; idle while the window isn't showing."""
    MOONS = (("#3fd6d0", -90), ("#4fb3ff", -18), ("#b58cff", 54), ("#ffc247", 126), ("#f27fe0", 198))
    TURN_S = 30.0          # seconds for one turn

    def __init__(self, size):
        super().__init__()
        self.size = size
        self._tick = 0
        self._t0 = None
        _PICTURES.add(self)
        self.set_size_request(size, size)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._draw)
        self.connect("map", lambda *_: self._run(True))
        self.connect("unmap", lambda *_: self._run(False))

    @staticmethod
    def _moving():
        st = Gtk.Settings.get_default()
        try:
            return bool(st.get_property("gtk-enable-animations")) if st is not None else True
        except TypeError:
            return True

    def _run(self, on):
        if on and not self._tick and self._moving():
            self._tick = self.add_tick_callback(self._step)
        elif not on and self._tick:
            self.remove_tick_callback(self._tick)
            self._tick = 0

    def _step(self, _w, clock):
        if not self._moving():
            self._tick = 0
            self.queue_draw()
            return GLib.SOURCE_REMOVE
        self._now = clock.get_frame_time() / 1e6         # the time this frame will be shown
        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    def _angle(self):
        if not self._moving():
            return 0.0
        now = getattr(self, "_now", None) or GLib.get_monotonic_time() / 1e6
        if self._t0 is None:
            self._t0 = now
        return ((now - self._t0) / self.TURN_S) * 360.0

    def _draw(self, w, cr):
        def rgb(hexc):
            c = RECOLOR(hexc) if RECOLOR else hexc
            c = c if isinstance(c, str) and c.startswith("#") and len(c) == 7 else hexc
            return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        disc, rim, inner = disc_colours()
        cr.save()
        cr.scale(self.size / 64.0, self.size / 64.0)
        cr.arc(32, 32, 31, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb(disc))
        cr.fill()
        cr.arc(32, 32, 30, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb(rim))
        cr.set_line_width(2)
        cr.stroke()
        cr.arc(32, 32, 19, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb(inner))
        cr.set_line_width(1.6)
        cr.stroke()
        cr.arc(32, 32, 8.5, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb("#4fb3ff"))
        cr.fill()
        turn = self._angle()
        for col, deg in self.MOONS:
            a = math.radians(deg + turn)
            cr.arc(32 + 19 * math.cos(a), 32 + 19 * math.sin(a), 4.6, 0, 2 * math.pi)
            cr.set_source_rgb(*rgb(col))
            cr.fill()
        cr.restore()
        return False


class Picture(Gtk.DrawingArea):
    """An SVG drawn sharp at any scale. ring=True puts it inside a dark orb with a coloured rim."""
    def __init__(self, svg, size, ring=None, inner=0.5):
        super().__init__()
        self.svg, self.size, self.ring, self.inner = svg, size, ring, inner
        _PICTURES.add(self)
        self.set_size_request(size, size)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._draw)

    def set_svg(self, svg):
        if svg == self.svg:
            return                                       # (the same picture: nothing to redraw)
        self.svg = svg
        self.queue_draw()

    def _draw(self, w, cr):
        s = self.size
        sf = max(1, w.get_scale_factor())
        svg, ring = (RECOLOR(self.svg), RECOLOR(self.ring) if self.ring else None) if RECOLOR else (self.svg, self.ring)
        svg = _restyled_svg(svg)
        if ring:
            r, g, b = (int(ring[i:i + 2], 16) / 255 for i in (1, 3, 5))
            cr.arc(s / 2, s / 2, s / 2, 0, 2 * math.pi)
            disc = disc_colours()[0]                  # the style's background, a shade darker
            cr.set_source_rgb(*(int(disc[i:i + 2], 16) / 255 for i in (1, 3, 5)))
            cr.fill()
            cr.arc(s / 2, s / 2, s / 2 - 1, 0, 2 * math.pi)
            cr.set_source_rgba(r, g, b, 0.33)
            cr.set_line_width(2)
            cr.stroke()
            px = round(s * self.inner)
        else:
            px = s
        pb = svg_pixbuf(svg, px * sf)
        cr.save()
        cr.translate((s - px) / 2, (s - px) / 2)
        cr.scale(1 / sf, 1 / sf)
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
        cr.paint()
        cr.restore()
        return False


# The Workspace orb's dots, as it draws them (32-unit box): one layout per number of workspaces, up to 20
WORKSPACE_DOTS = {
    1: [(16, 16)],
    2: [(16, 11), (16, 21)],
    3: [(16, 11), (11, 20), (21, 20)],
    4: [(8, 12), (16, 12), (24, 12), (16, 22)],
    5: [(4, 18), (10, 12), (16, 16), (22, 20), (28, 14)],
    6: [(13, 9), (19, 9), (9.5, 16), (22.5, 16), (6, 23), (26, 23)],
    7: [(8, 6), (24, 6), (11.5, 11.5), (20.5, 11.5), (16, 16), (16, 22), (16, 28)],
    8: [(16, 5.5), (23.5, 8.5), (8.5, 8.5), (26.5, 16), (5.5, 16), (23.5, 23.5), (8.5, 23.5), (16, 26.5)],
    9: [(16, 4), (10, 10), (22, 10), (4, 16), (16, 16), (28, 16), (10, 22), (22, 22), (16, 28)],
    10: [(16, 3.5), (27.89, 12.14), (23.35, 26.11), (8.65, 26.11), (4.11, 12.14), (19.64, 10.98), (21.9, 17.92), (16, 22.2), (10.1, 17.92), (12.36, 10.98)],   # a star
    11: [(16, 4), (10.5, 9.5), (21.5, 9.5), (5, 15), (27, 15), (16, 10), (16, 16), (16, 22), (16, 28), (10.5, 28), (21.5, 28)],   # an arrow
    12: [(5, 5), (12.3, 5), (19.7, 5), (27, 5), (5, 12.3), (27, 12.3), (5, 19.7), (27, 19.7), (5, 27), (12.3, 27), (19.7, 27), (27, 27)],   # a frame
    13: [(16, 16), (20, 20), (24, 24), (28, 28), (12, 20), (8, 24), (4, 28), (20, 12), (24, 8), (28, 4), (12, 12), (8, 8), (4, 4)],   # a cross
    14: [(26.05, 25.55), (19.13, 29.24), (11.33, 28.47), (5.28, 23.5), (3, 16), (5.28, 8.5), (11.33, 3.53), (19.13, 2.76), (26.05, 6.45), (15.69, 25.01), (12.24, 21.08), (11, 16), (12.24, 10.92), (15.69, 6.99)],   # a crescent moon
    15: [(16, 4.8), (13, 10.4), (19, 10.4), (10, 16), (16, 16), (22, 16), (7, 21.6), (13, 21.6), (19, 21.6), (25, 21.6), (4, 27.2), (10, 27.2), (16, 27.2), (22, 27.2), (28, 27.2)],   # a rack of billiard balls
    16: [(6.4, 6.4), (11.6, 6.4), (6.4, 11.6), (11.6, 11.6), (6.4, 20.4), (11.6, 20.4), (6.4, 25.6), (11.6, 25.6), (20.4, 6.4), (25.6, 6.4), (20.4, 11.6), (25.6, 11.6), (20.4, 20.4), (25.6, 20.4), (20.4, 25.6), (25.6, 25.6)],   # four leaves
    17: [(16, 16), (16, 9), (20.95, 11.05), (23, 16), (20.95, 20.95), (16, 23), (11.05, 20.95), (9, 16), (11.05, 11.05), (16, 2.5), (25.55, 6.45), (29.5, 16), (25.55, 25.55), (16, 29.5), (6.45, 25.55), (2.5, 16), (6.45, 6.45)],   # a sunburst
    18: [(16, 1.5), (20.19, 3.92), (24.37, 6.33), (28.56, 8.75), (28.56, 13.58), (28.56, 18.42), (28.56, 23.25), (24.37, 25.67), (20.19, 28.08), (16, 30.5), (11.81, 28.08), (7.63, 25.67), (3.44, 23.25), (3.44, 18.42), (3.44, 13.58), (3.44, 8.75), (7.63, 6.33), (11.81, 3.92)],   # a hexagon
    19: [(7.75, 2.2), (13.25, 2.2), (18.75, 2.2), (24.25, 2.2), (10.5, 6.8), (16, 6.8), (21.5, 6.8), (13.25, 11.4), (18.75, 11.4), (16, 16), (13.25, 20.6), (18.75, 20.6), (10.5, 25.2), (16, 25.2), (21.5, 25.2), (7.75, 29.8), (13.25, 29.8), (18.75, 29.8), (24.25, 29.8)],   # an hourglass
    20: [(18.33, 16), (13.02, 18.73), (16.46, 10.8), (19.76, 20.9), (9.11, 14.78), (22.53, 11.85), (13.82, 24.12), (11.83, 7.98), (25.04, 19.3), (6.6, 19.88), (20.53, 6.31), (19.35, 26.68), (5.91, 10.15), (27.84, 13.4), (8.77, 26.28), (14.33, 3.12), (26.25, 24.64), (2.21, 16.57), (26.06, 5.99), (15.33, 30.56)],   # a sunflower
}
WORKSPACE_PICTURES = []        # the Workspace icons on show, redrawn when the number of workspaces changes
_workspaces = [4]


def workspace_inner(n):
    """The Workspace icon's inside for n workspaces: its dots, or past 20 the number."""
    c = ICONS["workspace"][0]
    if n in WORKSPACE_DOTS:
        r = 0.75 * (2.3 if n <= 9 else (2.0 if n <= 13 else 1.75 if n <= 19 else 1.6))    # as the orb sizes them
        return "".join(f'<circle cx="{x * 0.75:.2f}" cy="{y * 0.75:.2f}" r="{r:.2f}" fill="{c}" stroke="none"/>'
                       for x, y in WORKSPACE_DOTS[n])
    return (f'<text x="12" y="16.5" text-anchor="middle" font-size="12" font-weight="700" fill="{c}" stroke="none" '
            f'font-family="Noto Sans, sans-serif">{n}</text>')


def set_workspaces(n):
    """The number of workspaces changed: the Workspace icon shows that many dots."""
    if n < 1 or n == _workspaces[0]:
        return
    _workspaces[0] = n
    ICONS["workspace"] = (ICONS["workspace"][0], workspace_inner(n))
    for pic in list(WORKSPACE_PICTURES):
        try:
            pic.set_svg(icon_svg("workspace"))
        except Exception:
            WORKSPACE_PICTURES.remove(pic)


SYSTEM_PICTURES = []           # the System icons on show, redrawn when the number of rings changes
_system_rings = [3]


def system_inner(n, colour="#ffffff"):
    """The System icon's inside for n rings (1 to 6), spaced like the orb's, with a stretch of the
    outer one picked out as a reading (up to 3 rings). With none: the temperature dot alone."""
    n = max(0, min(6, int(n)))
    if n == 0:
        return f'<circle cx="12" cy="12" r="3.6" fill="{colour}" stroke="none"/>'
    radii, w = {1: ([8.5], 1.8), 2: ([9, 5.5], 1.8), 3: ([9, 6, 3], 1.8), 4: ([9, 6.75, 4.5, 2.25], 1.4),
                5: ([9, 7.25, 5.5, 3.75, 2], 1.1), 6: ([9, 7.5, 6, 4.5, 3, 1.5], 0.95)}[n]
    out = "".join(f'<circle cx="12" cy="12" r="{r}" stroke-width="{w}"/>' for r in radii)
    if n >= 4:                     # packed tight: no room for the picked-out stretch
        return out
    r = radii[0]
    return out + f'<path d="M12 {12 - r}a{r} {r} 0 0 1 {r} {r}" stroke-width="{max(w, 1.8)}"/>'


def set_system_rings(n):
    """The System orb shows n rings now: its icon shows that many."""
    n = max(0, min(6, int(n)))
    if n == _system_rings[0]:
        return
    _system_rings[0] = n
    ICONS["system"] = (ICONS["system"][0], system_inner(n, ICONS["system"][0]))
    for pic in list(SYSTEM_PICTURES):
        try:
            pic.set_svg(icon_svg("system"))
        except Exception:
            SYSTEM_PICTURES.remove(pic)


def orb_icon(name, size):
    # the System icon's rings get more of the orb, so up to five stay apart at small sizes
    pic = Picture(icon_svg(name), size, ring=ICONS[name][0], inner={"system": 0.72, "hyprspace": 0.62}.get(name, 0.5))
    if name == "workspace":
        WORKSPACE_PICTURES.append(pic)
        pic.connect("destroy", lambda p: WORKSPACE_PICTURES.remove(p) if p in WORKSPACE_PICTURES else None)
    elif name == "system":
        SYSTEM_PICTURES.append(pic)
        pic.connect("destroy", lambda p: SYSTEM_PICTURES.remove(p) if p in SYSTEM_PICTURES else None)
    return pic


# ------------------------------------------------------------------ layout pieces
def label(text, cls=None, wrap=False, xalign=0.0, markup=False):
    lb = Gtk.Label()
    (lb.set_markup if markup else lb.set_text)(text)
    lb.set_xalign(xalign)
    if wrap:
        lb.set_line_wrap(True)
        lb.set_max_width_chars(60)
    if cls:
        for c in cls.split():
            lb.get_style_context().add_class(c)
    return lb


def card(title):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.get_style_context().add_class("card")
    if title:
        h = label(title.upper(), "h")
        h.set_ellipsize(Pango.EllipsizeMode.END)          # (or a title of several words is given two lines' height)
        box.pack_start(h, False, False, 0)
    return box


def row(text, sub=None, control=None, extra=None):
    """A setting: its name (and a line under it) on the left, its control on the right."""
    box = Gtk.Box(spacing=16)
    box.get_style_context().add_class("row")
    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    left.set_valign(Gtk.Align.CENTER)
    left.pack_start(label(text, "rowlabel", wrap=True), False, False, 0)
    if sub:
        left.pack_start(label(sub, "sub", wrap=True), False, False, 0)
    box.pack_start(left, True, True, 0)
    if extra is not None:
        box.pack_end(extra, False, False, 0)
    if control is not None:
        control.set_valign(Gtk.Align.CENTER)
        box.pack_end(control, False, False, 0)
    box.sub_label = left.get_children()[1] if sub else None
    return box


def button(text, cb=None, primary=False, cls=None):
    b = Gtk.Button(label=text)
    b.get_style_context().add_class("btn")
    if primary:
        b.get_style_context().add_class("pri")
    if cls:
        b.get_style_context().add_class(cls)
    if cb:
        b.connect("clicked", lambda *_: cb())
    b.set_valign(Gtk.Align.CENTER)
    return b


def dot(color, size=8, ring=False):
    """A round swatch; ring: with a faint edge, so a colour close to the background still shows."""
    d = Gtk.DrawingArea()
    d.set_size_request(size, size)
    d.set_valign(Gtk.Align.CENTER)
    d.color = color

    def draw(w, cr):
        r, g, b = (int(w.color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        cr.arc(size / 2, size / 2, size / 2 - (1 if ring else 0), 0, 2 * math.pi)
        cr.set_source_rgb(r, g, b)
        cr.fill_preserve()
        if ring:
            fg = w.get_style_context().get_color(Gtk.StateFlags.NORMAL)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.35)
            cr.set_line_width(1.2)
            cr.stroke()
        else:
            cr.new_path()
    d.connect("draw", draw)

    def set_color(c):
        if c == d.color:
            return                                       # (the same: nothing to redraw)
        d.color = c
        d.queue_draw()
    d.set_color = set_color
    return d


# ------------------------------------------------------------------ controls bound to settings
BOUND = {}          # (file, key) -> functions that show a new value (two controls, one setting)


def _bind(store, key, show):
    BOUND.setdefault((store.path, key), []).append(show)


def _tell(store, key, value, origin):
    for show in BOUND.get((store.path, key), []):
        if show is not origin:
            show(value)
def switch(store, key, extra_stores=()):
    """A switch for a true/false setting (optionally the same key in other orbs' files too)."""
    sw = Gtk.Switch()
    sw.set_active(bool(store.get(key)))
    busy = [False]

    def show(v):
        busy[0] = True
        sw.set_active(bool(v))
        busy[0] = False

    def changed(w, _):
        if busy[0]:
            return
        for s in (store, *extra_stores):
            s.set(key, w.get_active())
        _tell(store, key, w.get_active(), show)
    sw.connect("notify::active", changed)
    _bind(store, key, show)
    return sw


def number(store, key, lo, hi, step=1, unit="", digits=0):
    """A number box with its unit outside it."""
    box = Gtk.Box(spacing=8)
    adj = Gtk.Adjustment(value=float(store.get(key) or 0), lower=lo, upper=hi, step_increment=step,
                         page_increment=step * 5)
    sp = Gtk.SpinButton(adjustment=adj, digits=digits)
    sp.set_numeric(True)
    sp.set_width_chars(4)
    sp.get_style_context().add_class("num")
    is_float = isinstance(store.defaults.get(key), float)

    busy = [False]

    def show(v):
        busy[0] = True
        sp.set_value(float(v))
        busy[0] = False

    def changed(w):
        if busy[0]:
            return
        v = w.get_value()
        v = float(v) if is_float else int(round(v))
        store.set(key, v)
        _tell(store, key, v, show)
    sp.connect("value-changed", changed)
    _bind(store, key, show)
    box.pack_start(sp, False, False, 0)
    u = label(unit, "unit")
    u.set_width_chars(3)
    box.pack_start(u, False, False, 0)
    box.spin = sp
    return box


def int_list(store, key, unit="%"):
    """A short list of numbers, typed as '20, 5'."""
    box = Gtk.Box(spacing=8)
    e = Gtk.Entry()
    e.set_width_chars(8)
    e.get_style_context().add_class("txt")
    e.set_text(", ".join(str(v) for v in (store.get(key) or [])))

    def commit(*_):
        try:
            vals = sorted({int(x) for x in e.get_text().replace("%", "").split(",") if x.strip()}, reverse=True)
        except ValueError:
            e.get_style_context().add_class("bad")
            return False
        e.get_style_context().remove_class("bad")
        e.set_text(", ".join(str(v) for v in vals))
        store.set(key, vals)
        _tell(store, key, vals, show)
        return False

    def show(v):
        e.set_text(", ".join(str(x) for x in v))
    e.connect("activate", commit)
    e.connect("focus-out-event", commit)
    _bind(store, key, show)
    box.pack_start(e, False, False, 0)
    u = label(unit, "unit")
    u.set_width_chars(3)
    box.pack_start(u, False, False, 0)
    return box


def clock_entry(store, key):
    box = Gtk.Box(spacing=8)
    e = Gtk.Entry()
    e.set_width_chars(6)
    e.get_style_context().add_class("txt")
    e.set_text(store.get(key) or "")

    def commit(*_):
        t = e.get_text().strip()
        try:
            h, m = (int(x) for x in t.split(":"))
            assert 0 <= h < 24 and 0 <= m < 60
        except (ValueError, AssertionError):
            e.get_style_context().add_class("bad")
            return False
        e.get_style_context().remove_class("bad")
        t = f"{h:02d}:{m:02d}"
        e.set_text(t)
        store.set(key, t)
        return False
    e.connect("activate", commit)
    e.connect("focus-out-event", commit)
    box.pack_start(e, False, False, 0)
    u = label("", "unit")                    # an empty unit: the box lines up with the ones above
    u.set_width_chars(3)
    box.pack_start(u, False, False, 0)
    return box


def chips(store, key, what="app", offer=None, offer_title="", names=None, picker=None, order=False):
    """A list of names as removable chips, plus 'Add'. offer() → [(name to keep, words to show)]: ready choices
    above the box for typing a name, looked up in the background each time it opens. names(name kept) → the words to show. picker(add): opens a
    chooser of its own instead of the box; it calls add(name). order: they can be put in order, by dragging or with
    the ‹ › on each."""
    flow = Gtk.FlowBox()
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_max_children_per_line(8)
    flow.set_column_spacing(4)
    flow.set_row_spacing(4)
    flow.get_style_context().add_class("chipflow")      # (its buttons get the ordinary ring: chips' CSS)
    shown = {}                                           # name kept → the words it was picked by

    def move(name, to, focus=None):
        """name to place `to` in the list (as the list is without it)."""
        old = list(store.get(key) or [])
        if name not in old:
            return
        lst = [v for v in old if v != name]
        lst.insert(max(0, min(len(lst), to)), name)
        if lst != old:
            store.set(key, lst)
            fill()
            mine = [(s != focus, b) for n, s, b in arrows if n == name and b.get_sensitive()]
            if focus and mine:                              # (the keyboard stays on the one being moved)
                min(mine, key=lambda m: m[0])[1].grab_focus()
    arrows = []

    def draggable(chip, name):
        """The chip in a box that can be dragged onto another: it goes before it, or after, by the half dropped on."""
        ev = Gtk.EventBox()
        ev.add(chip)
        target = [Gtk.TargetEntry.new(f"orbit-chip-{key}", Gtk.TargetFlags.SAME_APP, 0)]
        ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, target, Gdk.DragAction.MOVE)
        ev.drag_dest_set(Gtk.DestDefaults.ALL, target, Gdk.DragAction.MOVE)
        ev.connect("drag-data-get", lambda _w, _c, data, _i, _t: data.set(data.get_target(), 8, name.encode()))

        def begin(w, ctx):
            a = w.get_allocation()
            pic = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, a.width), max(1, a.height))
            w.draw(cairo.Context(pic))
            Gtk.drag_set_icon_surface(ctx, pic)
        ev.connect("drag-begin", begin)

        def dropped(w, _ctx, x, _y, data, _i, _t):
            moved = (data.get_data() or b"").decode("utf-8", "replace")
            lst = [v for v in store.get(key) or [] if v != moved]
            if moved != name and name in lst:
                to = lst.index(name) + (x > w.get_allocated_width() / 2)
                GLib.idle_add(lambda: (move(moved, to), False)[1])      # (once the drag is over)
        ev.connect("drag-data-received", dropped)
        ev.set_tooltip_text("Drag to change the order")
        return ev

    def fill():
        for c in flow.get_children():
            flow.remove(c)
        arrows.clear()
        now = list(store.get(key) or [])
        for at, name in enumerate(now):
            words = names(name) if names else shown.get(name, name)
            chip = Gtk.Box(spacing=6)
            chip.get_style_context().add_class("chip")

            def arrow(sign, step, tip, name=name, at=at, words=words, chip=chip):
                b = Gtk.Button(label=sign)
                b.get_style_context().add_class("chipx")
                b.set_valign(Gtk.Align.CENTER)              # (round, however tall its row is)
                b.set_tooltip_text(f"Move {words} {tip}")
                b.set_sensitive(0 <= at + step < len(now))
                b.connect("clicked", lambda *_: move(name, at + step, sign))
                arrows.append((name, sign, b))
                chip.pack_start(b, False, False, 0)
            if order and len(now) > 1:
                chip.get_style_context().add_class("ordered")
                arrow("‹", -1, "left")
            chip.pack_start(label(words), False, False, 0)
            if order and len(now) > 1:
                arrow("›", 1, "right")
            x = Gtk.Button(label="×")
            x.get_style_context().add_class("chipx")
            x.set_valign(Gtk.Align.CENTER)
            x.set_tooltip_text(f"Remove {names(name) if names else name}")
            x.connect("clicked", lambda _b, n=name: (store.set(key, [v for v in store.get(key) if v != n]), fill()))
            chip.pack_start(x, False, False, 0)
            flow.add(draggable(chip, name) if order and len(now) > 1 else chip)
        flow.show_all()
        if picker is not None:
            def put(n):
                if n not in (store.get(key) or []):
                    store.set(key, list(store.get(key) or []) + [n])
                fill()
            flow.add(button(f"Add {what}", lambda: picker(put)))
            room()
            return
        add = Gtk.MenuButton(label=f"Add {what}")
        add.get_style_context().add_class("btn")
        pop = Gtk.Popover()
        pbox = Gtk.Box(spacing=8)
        pbox.set_border_width(10)
        e = Gtk.Entry()
        e.set_placeholder_text(f"{what.capitalize()} name")
        ok = button("Add", primary=True)

        def commit(*_):
            n = e.get_text().strip()
            if n and n not in (store.get(key) or []):
                store.set(key, list(store.get(key) or []) + [n])
            pop.popdown()
            GLib.idle_add(lambda: (fill(), False)[1])
        e.connect("activate", commit)
        ok.connect("clicked", commit)
        pbox.pack_start(e, True, True, 0)
        pbox.pack_start(ok, False, False, 0)
        if offer is None:
            pop.add(pbox)
            pbox.show_all()
        else:
            whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            whole.set_border_width(10)
            pbox.set_border_width(0)
            picks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            whole.pack_start(label(offer_title, "sub"), False, False, 0)
            whole.pack_start(picks, False, False, 0)
            whole.pack_start(label("Or type a name:", "sub"), False, False, 0)
            whole.pack_start(pbox, False, False, 0)
            pop.add(whole)

            def pick(n, words):
                shown[n] = words
                e.set_text(n)
                commit()

            def found(rows):
                rows = [] if isinstance(rows, Exception) else [r for r in rows if r[0] not in (store.get(key) or [])]
                for c in picks.get_children():
                    picks.remove(c)
                for n, words in rows:
                    picks.pack_start(button(words, lambda n=n, w=words: pick(n, w)), False, False, 0)
                if not rows:
                    picks.pack_start(label("Nothing else right now", "sub"), False, False, 0)
                picks.show_all()
            pop.connect("show", lambda *_: in_background(offer, found))
            whole.show_all()
        add.set_popover(pop)
        flow.add(add)
        room()

    def room():
        for c in flow.get_children():          # each cell: room round it for the focus ring (a cell cuts off
            c.set_can_focus(False)             # what's past its edge), and not a stop of its own
            c.get_child().set_halign(Gtk.Align.START)      # (as big as what's in it, not as the cell)
            c.get_child().set_valign(Gtk.Align.CENTER)
            c.get_child().set_margin_top(3)
            c.get_child().set_margin_bottom(3)
            c.get_child().set_margin_start(3)
            c.get_child().set_margin_end(3)
        flow.show_all()
    fill()
    return flow


_ACT_KEYS = None


def keyable(ev, ctx, act):
    """A clickable area (an EventBox: a shortcut's key box) the keyboard reaches too: Tab stops on it, its
    look (ctx, the label's style) shows the ring while it has the keyboard, and Enter or Space does what a
    click does, once the key is let go (a shortcut being typed doesn't see that Enter)."""
    global _ACT_KEYS
    if _ACT_KEYS is None:
        _ACT_KEYS = {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space, Gdk.KEY_KP_Space}
    ev.set_can_focus(True)
    ev.add_events(Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.KEY_RELEASE_MASK | Gdk.EventMask.FOCUS_CHANGE_MASK)
    # the ring follows the keyboard exactly (a focus-out that never comes, as when the window loses the
    # keyboard, can't leave it lit): it's lit while this one is the window's focus
    def lit(*_):
        top = ev.get_toplevel()
        (ctx.add_class if top is not None and top.get_focus() is ev else ctx.remove_class)("focus")
        return False
    ev.connect("focus-in-event", lit)
    ev.connect("focus-out-event", lambda *_: (ctx.remove_class("focus"), False)[1])
    ev.connect("realize", lambda *_: ev.get_toplevel().connect("set-focus",
               lambda _w, new: ctx.remove_class("focus") if new is not ev else ctx.add_class("focus")))
    down = {"key": None}

    def press(_w, e):
        if e.keyval in _ACT_KEYS:
            down["key"] = e.keyval
            return True
        return False

    def release(_w, e):
        if down["key"] is not None and e.keyval == down["key"]:
            down["key"] = None
            act()
            return True
        return False
    ev.connect("key-press-event", press)
    ev.connect("key-release-event", release)
    return ev


def remember_focus(win, box):
    """Before a part of a page is rebuilt (a list that refreshes by itself): which of its controls has the
    keyboard. Returns restore(), to call once it's rebuilt: the same control again (the same words, in the same
    machine's or step's row), else whatever is in its place."""
    f = win.get_focus()
    if f is None or not f.is_ancestor(box):
        return lambda: None

    def stops():
        out = []

        def walk(w):
            if not w.get_visible():
                return
            if w.get_can_focus() and w.get_sensitive() and not isinstance(w, Gtk.ListBoxRow):
                out.append(w)
            if isinstance(w, Gtk.Container):
                w.forall(walk)
        walk(box)
        return out

    def words(w):
        got = []

        def walk(x):
            if isinstance(x, Gtk.Label) and x.get_text():
                got.append(x.get_text())
            elif isinstance(x, Gtk.Container):
                x.forall(walk)
        walk(w)
        return " ".join(got)

    def owner(w):
        p = w.get_parent()
        while p is not None and p is not box:
            for a in ("vm_id", "step_id", "ring_id", "app"):
                v = getattr(p, a, None)
                if v is not None:
                    return (a, str(v))
            p = p.get_parent()
        return None

    before = stops()
    place = before.index(f) if f in before else 0
    key = (type(f).__name__, words(f), owner(f))

    def restore():
        if win.get_focus() is not None and win.get_focus().get_mapped():
            return                                       # (it kept it, or went somewhere meanwhile)
        after = stops()
        same = [w for w in after if (type(w).__name__, words(w), owner(w)) == key]
        target = same[0] if same else (after[min(place, len(after) - 1)] if after else None)
        if target is not None:
            target.grab_focus()
    return restore
