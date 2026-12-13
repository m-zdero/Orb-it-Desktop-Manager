"""The first version of app styling (each app in Python), kept only to undo what it did: an app styled by it is
put back by its own code before the recipes (app_themes.py) take over. Nothing else uses it.

Apps that follow the style (Universe-all in Orb-it, with Keep KDE in sync on).

KDE, Qt and GTK apps take the style from the KDE colour scheme (kde_push.py). The apps here keep colours
of their own, so each gets the style in its own format:

  Ghostty      a theme file, chosen in its config (`theme = Orb-it`); live (Ghostty reloads on SIGUSR2)
  tmux         a file of colours, sourced at the end of ~/.tmux.conf; live
  Kitty        a file of colours, included at the end of kitty.conf; live (SIGUSR1)
  Konsole      a colour scheme, set in your default profile; new windows
  Zed          a theme (Base16 template, MIT, tinted-theming/tinted-zed), chosen in settings.json; live
  VS Code      colour customisations in settings.json (Code, VSCodium, Code - OSS); live
  btop         a theme, chosen in btop.conf; next start
  Zen          userChrome.css in each profile; when Zen restarts
  Obsidian     a CSS snippet in each vault, turned on in its appearance; when Obsidian restarts
  Claude Code  its terminal-colour theme (dark-ansi / light-ansi), so it follows Ghostty; new sessions
  bat          its terminal-colour theme (ansi); next run
  Flatpak apps read access to your GTK and KDE colours (a user override); when each app restarts

Each app can be switched off on its own. Before the first change to an app, its files are copied to
~/.local/state/orbs/app-backups/<app>/, and what was there (a config line, a setting) is kept in
~/.config/orbs/app-themes.json; switching the app off (or Keep KDE in sync off) puts that back.

scan() looks for apps (Orb-it while it's open, and one orb every 30 minutes); a newly installed app
that can follow the style gets it at once. Apps found that keep colours this can't change are listed
too, with why."""
import configparser
import colorsys
import glob
import json
import os
import re
import shutil
import subprocess
import time

HOME = os.path.expanduser("~")
CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
STATE_HOME = os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state")
STATE = os.path.join(CONFIG_HOME, "orbs", "app-themes.json")
BACKUPS = os.path.join(STATE_HOME, "orbs", "app-backups")
FILES = os.path.join(CONFIG_HOME, "orbs", "apps")           # files of ours that apps include
HERE = os.path.dirname(os.path.realpath(__file__))
MARK = "Orb-it"                                            # names and comments we write
SCAN_EVERY = 30 * 60


# ================================================================== colours
def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(t):
    return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, x)) * 255) for x in t)


def _mix(a, b, k):
    return _hex(tuple(x + (y - x) * k for x, y in zip(_rgb(a), _rgb(b))))


def _shift(c, dl):
    h, l, s = colorsys.rgb_to_hls(*_rgb(c))
    return _hex(colorsys.hls_to_rgb(h, max(0.0, min(1.0, l + dl)), s))


def _lum(c):
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _rgb(c)]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _readable(c, bg, want):
    step = -0.02 if _lum(bg) > 0.3 else 0.02
    for _ in range(40):
        if _contrast(c, bg) >= want:
            break
        c = _shift(c, step)
    return c


def _on(c):
    return "#ffffff" if _contrast("#ffffff", c) >= _contrast("#16191c", c) else "#16191c"


def palette(colors, light):
    """Everything the apps need, from the orbs' colours as drawn (theme.COLORS)."""
    c = dict(colors)
    try:
        import theme as TH
        status = dict(TH.DEFAULT_COLORS)                   # the plain hues: red stays red in every style
        if light:
            status.update(TH.light_palette(status, "white", ""))
    except Exception:
        status = dict(c)
    text, accent = c["text"], c["teal"]
    if light:
        bg, panel, sel = c["card"], _mix(c["card"], c["background"], 0.5), c["background"]
    else:
        bg, panel, sel = c["background"], c["card"], c.get("card_hover") or _mix(c["card"], text, 0.08)
    muted = _readable(c.get("grey") or _mix(text, bg, 0.45), bg, 3.4)
    p = {"light": light, "bg": bg, "panel": panel, "sel": sel, "fg": text, "muted": muted,
         "subtle": _mix(muted, text, 0.5), "accent": _readable(accent, bg, 3.0), "on_accent": _on(accent),
         "second": _readable(c.get("blue") or accent, bg, 3.0), "border": _mix(bg, text, 0.16)}
    for k, name in (("red", "red"), ("green", "green"), ("yellow", "amber"), ("blue", "blue"),
                    ("magenta", "purple"), ("cyan", "teal"), ("orange", "orange"), ("pink", "pink")):
        p[k] = _readable(status.get(name) or c.get(name) or accent, bg, 3.0)
    # the 16 terminal colours: plain hues (programs mean red when they ask for red), the style's background
    if light:
        black, white = _mix(text, bg, 0.12), _mix(bg, text, 0.22)
        bright_black, bright_white = muted, _mix(bg, text, 0.10)
    else:
        black, white = _mix(bg, text, 0.16), _mix(text, bg, 0.14)
        bright_black, bright_white = muted, text
    hues = [p[k] for k in ("red", "green", "yellow", "blue", "magenta", "cyan")]
    toward = 0.07
    brights = [_readable(_mix(h, text, toward), bg, 3.0) for h in hues]
    p["ansi"] = [black, *hues, white, bright_black, *brights, bright_white]
    # base16, for apps themed that way: the style's own accents in the UI and the code
    if light:
        b = [bg, panel, sel, muted, p["subtle"], text, _shift(text, -0.04), _shift(text, -0.08)]
    else:
        b = [bg, panel, sel, muted, p["subtle"], text, _mix(text, "#ffffff", 0.3), "#ffffff"]
    b += [p["red"], p["orange"], p["yellow"], p["green"], p["cyan"], p["accent"], p["second"], p["pink"]]
    p["base16"] = b
    return p


# ================================================================== small file helpers
def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".orbit-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        shutil.copymode(path, tmp)
    except OSError:
        pass
    os.replace(tmp, path)


def _backup(app, path):
    """A copy of path as it was before Orb-it first changed it (once per app and file)."""
    if not os.path.exists(path):
        return
    dest = os.path.join(BACKUPS, app, path.lstrip("/").replace("/", "__"))
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(path, dest)


def _remove(path):
    """Delete path; and its folder if that is a themes/ or chrome/ folder left empty (one Orb-it made for it)."""
    try:
        os.remove(path)
    except OSError:
        return
    folder = os.path.dirname(path)
    if os.path.basename(folder) in ("themes", "chrome"):
        try:
            os.rmdir(folder)                               # only if empty
        except OSError:
            pass


def _which(*names):
    return next((shutil.which(n) for n in names if shutil.which(n)), None)


def _flatpaks():
    try:
        out = subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True,
                             timeout=20).stdout
        return set(out.split())
    except (OSError, subprocess.SubprocessError):
        return set()


def _run(cmd, timeout=10):
    try:
        subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        pass


def _signal(name, sig):
    _run(["pkill", f"-{sig}", "-x", name])


def _running(name):
    try:
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ================================================================== JSON with comments (Zed, VS Code)
def _skip(s, i):
    """Past whitespace and comments."""
    n = len(s)
    while i < n:
        if s[i] in " \t\r\n":
            i += 1
        elif s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j + 1
        elif s.startswith("/*", i):
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            break
    return i


def _string_end(s, i):
    i += 1
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s[i] == '"':
            return i + 1
        i += 1
    raise ValueError("unterminated string")


def _value_end(s, i):
    if s[i] == '"':
        return _string_end(s, i)
    if s[i] in "{[":
        depth = 0
        while i < len(s):
            i = _skip(s, i)
            ch = s[i]
            if ch == '"':
                i = _string_end(s, i)
                continue
            if ch in "{[":
                depth += 1
            elif ch in "}]":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        raise ValueError("unterminated object")
    j = i
    while j < len(s) and s[j] not in ",}]\n\r\t /":
        j += 1
    return j


def _members(s):
    """The top-level object's members: [(key, key_start, value_start, value_end)], and where it opens/closes."""
    i = _skip(s, 0)
    if i >= len(s) or s[i] != "{":
        raise ValueError("not an object")
    start, out = i, []
    i += 1
    while True:
        i = _skip(s, i)
        if i >= len(s):
            raise ValueError("unterminated object")
        if s[i] == "}":
            return start, i, out
        if s[i] == ",":
            i += 1
            continue
        ks = i
        ke = _string_end(s, i)
        key = json.loads(s[ks:ke])
        i = _skip(s, ke)
        if s[i] != ":":
            raise ValueError("expected :")
        vs = _skip(s, i + 1)
        ve = _value_end(s, vs)
        out.append((key, ks, vs, ve))
        i = ve


def jsonc_get(text, key):
    for k, _ks, vs, ve in _members(text)[2]:
        if k == key:
            return text[vs:ve]
    return None


def jsonc_set(text, key, raw):
    """text with the top-level key set to raw (JSON text); comments and everything else kept."""
    if not text.strip():
        return "{\n  %s: %s\n}\n" % (json.dumps(key), raw)
    start, end, members = _members(text)
    for k, _ks, vs, ve in members:
        if k == key:
            return text[:vs] + raw + text[ve:]
    ins = "\n  %s: %s%s" % (json.dumps(key), raw, "," if members else "")
    return text[:start + 1] + ins + text[start + 1:]


def jsonc_remove(text, key):
    start, end, members = _members(text)
    for n, (k, ks, vs, ve) in enumerate(members):
        if k != key:
            continue
        j = _skip(text, ve)
        if j < len(text) and text[j] == ",":            # take its comma with it
            cut_to = j + 1
        else:
            cut_to = ve
            if n > 0:                                     # last one: drop the comma before it
                prev_end = members[n - 1][3]
                p = _skip(text, prev_end)
                if text[p] == ",":
                    return text[:p] + text[p + 1:ks].rstrip(" \t") + text[cut_to:].lstrip(" \t")
        # back to the start of its line when it's alone there
        line_start = text.rfind("\n", 0, ks) + 1
        if not text[line_start:ks].strip():
            ks = line_start
            nl = text.find("\n", cut_to)
            if nl >= 0 and not text[cut_to:nl].strip():
                cut_to = nl + 1
        return text[:ks] + text[cut_to:]
    return text


# ================================================================== the apps
class App:
    id = name = ""
    when = "live"                    # live | restart | new | next
    supported = True

    def detect(self, fp):
        """Paths and such if the app is here, else None."""
        return None

    def apply(self, p, info, before):
        """Push the palette; returns what to put back later (only kept the first time)."""
        return before

    def restore(self, info, before):
        pass


WHEN = {"live": "Changes live", "restart": "Changes when it restarts", "new": "New windows change",
        "next": "Changes the next time it starts"}


def _set_line(text, pattern, new_line, where="end"):
    """text with lines matching pattern (not comments) replaced by new_line, or new_line added; and the old
    lines (to put back)."""
    lines = text.split("\n") if text else []
    rx = re.compile(pattern)
    old = [ln for ln in lines if rx.match(ln)]
    if old:
        out, done = [], False
        for ln in lines:
            if rx.match(ln):
                if not done:
                    out.append(new_line)
                    done = True
                continue
            out.append(ln)
        return "\n".join(out), old
    if lines and lines[-1] == "":
        lines.insert(len(lines) - 1, new_line)
    else:
        lines.append(new_line)
    return "\n".join(lines) + ("" if text.endswith("\n") or not text else ""), old


def _put_back_line(text, ours, old):
    """text with our line taken out and the old lines (if any) back in its place."""
    lines = text.split("\n")
    out = []
    for ln in lines:
        if ln == ours:
            out.extend(old)
            continue
        out.append(ln)
    return "\n".join(out)


class Ghostty(App):
    id, name, when = "ghostty", "Ghostty", "live"

    def detect(self, fp):
        if not (_which("ghostty") or "com.mitchellh.ghostty" in fp):
            return None
        d = os.path.join(CONFIG_HOME, "ghostty")
        conf = next((os.path.join(d, n) for n in ("config", "config.ghostty") if os.path.exists(os.path.join(d, n))),
                    os.path.join(d, "config"))
        return {"conf": conf, "theme": os.path.join(d, "themes", MARK)}

    def apply(self, p, info, before):
        a = p["ansi"]
        lines = [f"# {MARK}: the orbs' style (written by Orb-it; switch it off in Universe-all to go back)",
                 f"background = {p['bg']}", f"foreground = {p['fg']}", f"cursor-color = {p['accent']}",
                 f"cursor-text = {p['on_accent']}", f"selection-background = {_mix(p['bg'], p['accent'], 0.32)}",
                 f"selection-foreground = {p['fg']}"] + [f"palette = {i}={c}" for i, c in enumerate(a)]
        _write(info["theme"], "\n".join(lines) + "\n")
        text = _read(info["conf"]) or ""
        ours = f"theme = {MARK}"
        if ours not in text.split("\n"):
            _backup(self.id, info["conf"])
            text, old = _set_line(text, r"^\s*theme\s*=", ours)
            _write(info["conf"], text if text.endswith("\n") else text + "\n")
            if before is None:
                before = {"lines": old}
        _signal("ghostty", "USR2")
        return before

    def restore(self, info, before):
        text = _read(info["conf"])
        if text is not None:
            _write(info["conf"], _put_back_line(text, f"theme = {MARK}", (before or {}).get("lines") or []))
        _remove(info["theme"])
        _signal("ghostty", "USR2")


TMUX_OPTS = ("status-style", "window-status-style", "window-status-current-style", "pane-border-style",
             "pane-active-border-style", "message-style", "message-command-style", "mode-style",
             "status-left-style", "status-right-style", "clock-mode-colour")


class Tmux(App):
    id, name, when = "tmux", "tmux", "live"

    def detect(self, fp):
        if not _which("tmux"):
            return None
        conf = next((c for c in (os.path.join(HOME, ".tmux.conf"), os.path.join(CONFIG_HOME, "tmux", "tmux.conf"))
                     if os.path.exists(c)), os.path.join(HOME, ".tmux.conf"))
        return {"conf": conf, "ours": os.path.join(FILES, "tmux.conf")}

    COMMENT = f"# {MARK}: the orbs' style (switch it off in Orb-it to take these two lines out)"

    def _line(self, info):
        return f'source-file -q "{info["ours"]}"'

    def apply(self, p, info, before):
        on = p["on_accent"]
        body = [f"# {MARK}: the orbs' style for tmux (written by Orb-it)",
                f'set -g status-style "bg={p["panel"]},fg={p["fg"]}"',
                f'set -g status-left-style "fg={p["accent"]},bold"',
                f'set -g status-right-style "fg={p["muted"]}"',
                f'set -g window-status-style "fg={p["muted"]}"',
                f'set -g window-status-current-style "bg={p["accent"]},fg={on},bold"',
                f'set -g pane-border-style "fg={p["border"]}"',
                f'set -g pane-active-border-style "fg={p["accent"]}"',
                f'set -g message-style "bg={p["panel"]},fg={p["accent"]}"',
                f'set -g message-command-style "bg={p["panel"]},fg={p["second"]}"',
                f'set -g mode-style "bg={p["accent"]},fg={on}"',
                f'set -g clock-mode-colour "{p["accent"]}"']
        _write(info["ours"], "\n".join(body) + "\n")
        text = _read(info["conf"]) or ""
        line = self._line(info)
        if line not in text.split("\n"):
            _backup(self.id, info["conf"])
            _write(info["conf"], text + ("" if not text or text.endswith("\n") else "\n") + self.COMMENT + "\n"
                   + line + "\n")
            before = before if before is not None else {}
        _run(["tmux", "source-file", info["ours"]])         # every session now (no server: nothing to do)
        return before

    def restore(self, info, before):
        text = _read(info["conf"])
        line = self._line(info)
        if text is not None and line in text.split("\n"):
            _write(info["conf"], "\n".join(ln for ln in text.split("\n") if ln not in (line, self.COMMENT)))
        _remove(info["ours"])
        for o in TMUX_OPTS:                                  # back to tmux's own, then your config
            _run(["tmux", "set", "-gu", o])
        if os.path.exists(info["conf"]):
            _run(["tmux", "source-file", info["conf"]])


class Kitty(App):
    id, name, when = "kitty", "Kitty", "live"

    def detect(self, fp):
        if not _which("kitty"):
            return None
        d = os.path.join(CONFIG_HOME, "kitty")
        return {"conf": os.path.join(d, "kitty.conf"), "ours": os.path.join(d, "orbit-style.conf")}

    LINE = f"include orbit-style.conf   # {MARK}: the orbs' style"

    def apply(self, p, info, before):
        a = p["ansi"]
        body = [f"# {MARK}: the orbs' style (written by Orb-it)", f"background {p['bg']}", f"foreground {p['fg']}",
                f"cursor {p['accent']}", f"cursor_text_color {p['on_accent']}",
                f"selection_background {_mix(p['bg'], p['accent'], 0.32)}", f"selection_foreground {p['fg']}",
                f"active_tab_background {p['accent']}", f"active_tab_foreground {p['on_accent']}",
                f"inactive_tab_background {p['panel']}", f"inactive_tab_foreground {p['muted']}",
                f"tab_bar_background {p['panel']}", f"active_border_color {p['accent']}",
                f"inactive_border_color {p['border']}"] + [f"color{i} {c}" for i, c in enumerate(a)]
        _write(info["ours"], "\n".join(body) + "\n")
        text = _read(info["conf"]) or ""
        if self.LINE not in text.split("\n"):
            _backup(self.id, info["conf"])
            _write(info["conf"], text + ("" if not text or text.endswith("\n") else "\n") + self.LINE + "\n")
            before = before if before is not None else {}
        _signal("kitty", "USR1")
        return before

    def restore(self, info, before):
        text = _read(info["conf"])
        if text is not None:
            _write(info["conf"], "\n".join(ln for ln in text.split("\n") if ln != self.LINE))
        _remove(info["ours"])
        _signal("kitty", "USR1")


def _ini_read(path):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except configparser.Error:
        pass
    return cp


def _kwrite(file, group, key, value=None):
    kw = _which("kwriteconfig6", "kwriteconfig5")
    if not kw:
        return False
    cmd = [kw, "--file", file, "--group", group, "--key", key] + (["--delete"] if value is None else [value])
    _run(cmd)
    return True


def _kread(file, group, key):
    kr = _which("kreadconfig6", "kreadconfig5")
    if not kr:
        return ""
    try:
        return subprocess.run([kr, "--file", file, "--group", group, "--key", key], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


class Konsole(App):
    id, name, when = "konsole", "Konsole", "new"
    SCHEME, PROFILE = "OrbitStyle", "Orb-it.profile"

    def detect(self, fp):
        if not _which("konsole"):
            return None
        d = os.path.join(DATA_HOME, "konsole")
        return {"dir": d, "scheme": os.path.join(d, self.SCHEME + ".colorscheme")}

    def apply(self, p, info, before):
        def rgb(c):
            return ",".join(str(int(c[i:i + 2], 16)) for i in (1, 3, 5))
        a = p["ansi"]
        out = [f"[General]\nDescription={MARK}\nOpacity=1\nWallpaper=\n",
               f"[Background]\nColor={rgb(p['bg'])}\n", f"[BackgroundIntense]\nColor={rgb(p['panel'])}\n",
               f"[BackgroundFaint]\nColor={rgb(p['bg'])}\n",
               f"[Foreground]\nColor={rgb(p['fg'])}\n", f"[ForegroundIntense]\nColor={rgb(p['fg'])}\nBold=true\n",
               f"[ForegroundFaint]\nColor={rgb(p['muted'])}\n"]
        for i in range(8):
            out.append(f"[Color{i}]\nColor={rgb(a[i])}\n")
            out.append(f"[Color{i}Intense]\nColor={rgb(a[i + 8])}\n")
            out.append(f"[Color{i}Faint]\nColor={rgb(_mix(a[i], p['bg'], 0.3))}\n")
        _write(info["scheme"], "\n".join(out))
        if before is None:
            prof = _kread("konsolerc", "Desktop Entry", "DefaultProfile")
            path = os.path.join(info["dir"], prof) if prof else ""
            if prof and os.path.exists(path):              # your default profile: just its colours
                cp = _ini_read(path)
                old = cp.get("Appearance", "ColorScheme", fallback="")
                _backup(self.id, path)
                cp2 = cp if cp.has_section("Appearance") else (cp.add_section("Appearance") or cp)
                cp2.set("Appearance", "ColorScheme", self.SCHEME)
                with open(path, "w", encoding="utf-8") as f:
                    cp2.write(f, space_around_delimiters=False)
                before = {"profile": prof, "scheme": old}
            else:                                          # Konsole's built-in profile: one of ours, made default
                path = os.path.join(info["dir"], self.PROFILE)
                _write(path, f"[Appearance]\nColorScheme={self.SCHEME}\n\n[General]\nName={MARK}\nParent=FALLBACK/\n")
                _kwrite("konsolerc", "Desktop Entry", "DefaultProfile", self.PROFILE)
                before = {"profile": "", "made": self.PROFILE}
        return before

    def restore(self, info, before):
        before = before or {}
        if before.get("made"):
            _kwrite("konsolerc", "Desktop Entry", "DefaultProfile", None)
            _remove(os.path.join(info["dir"], before["made"]))
        elif before.get("profile"):
            path = os.path.join(info["dir"], before["profile"])
            cp = _ini_read(path)
            if cp.has_section("Appearance"):
                if before.get("scheme"):
                    cp.set("Appearance", "ColorScheme", before["scheme"])
                else:
                    cp.remove_option("Appearance", "ColorScheme")
                with open(path, "w", encoding="utf-8") as f:
                    cp.write(f, space_around_delimiters=False)
        _remove(info["scheme"])


class Zed(App):
    id, name, when = "zed", "Zed", "live"
    THEME = MARK

    def detect(self, fp):
        native = _which("zed", "zeditor", "zedit")
        flat = "dev.zed.Zed" in fp
        if not (native or flat):
            return None
        d = (os.path.join(HOME, ".var", "app", "dev.zed.Zed", "config", "zed") if flat and not native
             else os.path.join(CONFIG_HOME, "zed"))
        return {"settings": os.path.join(d, "settings.json"), "theme": os.path.join(d, "themes", "orb-it.json")}

    def apply(self, p, info, before):
        tpl = _read(os.path.join(HERE, "app-recipes", "zed-base16.mustache"))
        if not tpl:
            raise RuntimeError("the Zed template is missing")
        sub = {f"base0{i:X}-hex": c.lstrip("#") for i, c in enumerate(p["base16"])}
        sub.update({"scheme-name": "", "scheme-author": "Orb-it", "scheme-variant": "light" if p["light"] else "dark"})
        out = re.sub(r"\{\{([a-zA-Z0-9-]+)\}\}", lambda m: sub.get(m.group(1), m.group(0)), tpl)
        d = json.loads(out)
        d["name"] = self.THEME
        d["author"] = "Orb-it (Base16 template: Tinted Theming, MIT)"
        d["themes"][0]["name"] = self.THEME
        _write(info["theme"], json.dumps(d, indent=2) + "\n")
        text = _read(info["settings"]) or "{\n}\n"
        cur = jsonc_get(text, "theme")
        if cur != json.dumps(self.THEME):
            _backup(self.id, info["settings"])
            if before is None:
                before = {"theme": cur}                    # raw JSON (None: wasn't set)
            _write(info["settings"], jsonc_set(text, "theme", json.dumps(self.THEME)))
        return before

    def restore(self, info, before):
        text = _read(info["settings"])
        if text is not None and jsonc_get(text, "theme") == json.dumps(self.THEME):
            old = (before or {}).get("theme")
            _write(info["settings"], jsonc_set(text, "theme", old) if old else jsonc_remove(text, "theme"))
        _remove(info["theme"])


class VSCode(App):
    when = "live"

    def __init__(self, id_, name, binary, folder):
        self.id, self.name, self.binary, self.folder = id_, name, binary, folder

    def detect(self, fp):
        if not _which(self.binary):
            return None
        return {"settings": os.path.join(CONFIG_HOME, self.folder, "User", "settings.json")}

    def apply(self, p, info, before):
        a = p["ansi"]
        names = ("Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White")
        cc = {"editor.background": p["bg"], "editor.foreground": p["fg"], "editorCursor.foreground": p["accent"],
              "editor.selectionBackground": _mix(p["bg"], p["accent"], 0.32),
              "editor.lineHighlightBackground": _mix(p["bg"], p["fg"], 0.05),
              "editorLineNumber.foreground": p["muted"], "editorLineNumber.activeForeground": p["fg"],
              "sideBar.background": p["panel"], "sideBar.foreground": p["fg"], "activityBar.background": p["panel"],
              "activityBar.foreground": p["accent"], "activityBarBadge.background": p["accent"],
              "activityBarBadge.foreground": p["on_accent"], "titleBar.activeBackground": p["panel"],
              "titleBar.activeForeground": p["fg"], "titleBar.inactiveBackground": p["bg"],
              "statusBar.background": p["panel"], "statusBar.foreground": p["fg"], "panel.background": p["bg"],
              "editorGroupHeader.tabsBackground": p["panel"], "tab.activeBackground": p["bg"],
              "tab.inactiveBackground": p["panel"], "tab.activeBorderTop": p["accent"],
              "focusBorder": p["accent"], "button.background": p["accent"], "button.foreground": p["on_accent"],
              "list.activeSelectionBackground": p["sel"], "list.hoverBackground": _mix(p["panel"], p["fg"], 0.05),
              "input.background": p["bg"], "dropdown.background": p["panel"], "textLink.foreground": p["accent"],
              "terminal.background": p["bg"], "terminal.foreground": p["fg"], "terminalCursor.foreground": p["accent"]}
        for i, n in enumerate(names):
            cc[f"terminal.ansi{n}"] = a[i]
            cc[f"terminal.ansiBright{n}"] = a[i + 8]
        base = "Default Light Modern" if p["light"] else "Default Dark Modern"
        text = _read(info["settings"]) or "{\n}\n"
        if before is None:
            _backup(self.id, info["settings"])
            before = {"colors": jsonc_get(text, "workbench.colorCustomizations"),
                      "theme": jsonc_get(text, "workbench.colorTheme")}
        text = jsonc_set(text, "workbench.colorCustomizations", json.dumps(cc, indent=4).replace("\n", "\n  "))
        text = jsonc_set(text, "workbench.colorTheme", json.dumps(base))
        _write(info["settings"], text)
        return before

    def restore(self, info, before):
        text = _read(info["settings"])
        if text is None:
            return
        before = before or {}
        for key, k in (("workbench.colorCustomizations", "colors"), ("workbench.colorTheme", "theme")):
            text = jsonc_set(text, key, before[k]) if before.get(k) else jsonc_remove(text, key)
        _write(info["settings"], text)


class Btop(App):
    id, name, when = "btop", "btop", "next"

    def detect(self, fp):
        if not _which("btop"):
            return None
        d = os.path.join(CONFIG_HOME, "btop")
        return {"conf": os.path.join(d, "btop.conf"), "theme": os.path.join(d, "themes", "orbit.theme")}

    def apply(self, p, info, before):
        t = {"main_bg": p["bg"], "main_fg": p["fg"], "title": p["fg"], "hi_fg": p["accent"],
             "selected_bg": p["sel"], "selected_fg": p["fg"], "inactive_fg": p["muted"], "graph_text": p["subtle"],
             "meter_bg": p["border"], "proc_misc": p["accent"], "cpu_box": p["accent"], "mem_box": p["second"],
             "net_box": p["cyan"], "proc_box": p["accent"], "div_line": p["border"],
             "temp_start": p["green"], "temp_mid": p["yellow"], "temp_end": p["red"],
             "cpu_start": p["accent"], "cpu_mid": p["second"], "cpu_end": p["red"],
             "free_start": p["green"], "free_mid": p["green"], "free_end": p["green"],
             "cached_start": p["cyan"], "cached_mid": p["cyan"], "cached_end": p["cyan"],
             "available_start": p["yellow"], "available_mid": p["yellow"], "available_end": p["yellow"],
             "used_start": p["red"], "used_mid": p["red"], "used_end": p["red"],
             "download_start": p["second"], "download_mid": p["accent"], "download_end": p["accent"],
             "upload_start": p["magenta"], "upload_mid": p["pink"], "upload_end": p["pink"],
             "process_start": p["accent"], "process_mid": p["second"], "process_end": p["red"]}
        _write(info["theme"], f"# {MARK}: the orbs' style\n" + "".join(f'theme[{k}]="{v}"\n' for k, v in t.items()))
        text = _read(info["conf"])
        if text is not None and 'color_theme = "orbit"' not in text:
            _backup(self.id, info["conf"])
            text, old = _set_line(text, r"^\s*color_theme\s*=", 'color_theme = "orbit"')
            _write(info["conf"], text)
            if before is None:
                before = {"lines": old}
        return before

    def restore(self, info, before):
        text = _read(info["conf"])
        if text is not None:
            old = (before or {}).get("lines") or ['color_theme = "Default"']
            _write(info["conf"], _put_back_line(text, 'color_theme = "orbit"', old))
        _remove(info["theme"])


def zen_dirs():
    """Where Zen keeps its profiles: the downloaded build (Twilight too) in ~/.config/zen or ~/.zen, the Flatpak in
    its own folder."""
    dirs = [os.path.join(CONFIG_HOME, "zen"), os.path.join(HOME, ".zen"), os.path.join(DATA_HOME, "zen")]
    for app in glob.glob(os.path.join(HOME, ".var", "app", "*zen*")):
        dirs += [os.path.join(app, ".zen"), os.path.join(app, "config", "zen")]
    return dirs


class Zen(App):
    id, name, when = "zen", "Zen", "restart"
    IMPORT = f'@import "orbit-style.css"; /* {MARK}: the orbs\' style */'
    PREF = 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true); // ' + MARK

    def detect(self, fp):
        profiles = []
        for d in zen_dirs():
            ini = os.path.join(d, "profiles.ini")
            if not os.path.exists(ini):
                continue
            cp = _ini_read(ini)
            for s in cp.sections():
                path = cp.get(s, "Path", fallback="")
                if not path:
                    continue
                full = os.path.join(d, path) if cp.get(s, "IsRelative", fallback="1") == "1" else path
                if os.path.isdir(full):
                    profiles.append(full)
        return {"profiles": sorted(set(profiles))} if profiles else None

    def css(self, p):
        bg, panel, fg, acc = p["bg"], p["panel"], p["fg"], p["accent"]
        return f"""/* {MARK}: the orbs' style for Zen (written by Orb-it). Colour names after Stylix's Zen module (MIT). */
:root {{
  --zen-primary-color: {acc} !important;
  --zen-colors-primary: {p['sel']} !important;
  --zen-colors-secondary: {p['sel']} !important;
  --zen-colors-tertiary: {panel} !important;
  --zen-colors-border: {p['border']} !important;
  --toolbarbutton-icon-fill: {fg} !important;
  --lwt-text-color: {fg} !important;
  --toolbar-field-color: {fg} !important;
  --tab-selected-textcolor: {fg} !important;
  --toolbar-field-focus-color: {fg} !important;
  --toolbar-color: {fg} !important;
  --arrowpanel-color: {fg} !important;
  --arrowpanel-background: {panel} !important;
  --sidebar-text-color: {fg} !important;
  --lwt-sidebar-text-color: {fg} !important;
  --lwt-sidebar-background-color: {bg} !important;
  --toolbar-bgcolor: {panel} !important;
  --newtab-background-color: {bg} !important;
  --newtab-text-primary-color: {fg} !important;
  --zen-themed-toolbar-bg: {bg} !important;
  --zen-themed-toolbar-bg-transparent: {bg} !important;
  --zen-main-browser-background: {bg} !important;
  --toolbox-bgcolor-inactive: {panel} !important;
}}
zen-workspace {{ --toolbox-textcolor: {fg} !important; }}
#zen-browser-background, #zen-toolbar-background {{
  --zen-main-browser-background: {bg} !important;
  --zen-main-browser-background-toolbar: {bg} !important;
}}
.urlbar-background {{ background-color: {p['sel']} !important; }}
.urlbarView-url {{ color: {acc} !important; }}
#urlbar-input::selection {{ background-color: {acc} !important; color: {p['on_accent']} !important; }}
#sidebar-box, .sidebar-placesTree, #commonDialog {{ background-color: {bg} !important; }}
"""

    def apply(self, p, info, before):
        css = self.css(p)
        made = {}
        for prof in info["profiles"]:
            chrome = os.path.join(prof, "chrome")
            _write(os.path.join(chrome, "orbit-style.css"), css)
            uc = os.path.join(chrome, "userChrome.css")
            text = _read(uc)
            if text is None or self.IMPORT not in text:
                _backup(self.id, uc)
                made[prof] = {"userChrome": text is None}
                _write(uc, self.IMPORT + "\n" + (text or ""))  # @import has to come first
            uj = os.path.join(prof, "user.js")
            ut = _read(uj)
            if ut is None or self.PREF not in ut:
                _backup(self.id, uj)
                made.setdefault(prof, {})["user_js"] = ut is None
                _write(uj, (ut or "") + ("" if not ut or ut.endswith("\n") else "\n") + self.PREF + "\n")
        if before is None:
            before = {}
        for prof, m in made.items():
            before.setdefault(prof, m)
        return before

    def restore(self, info, before):
        before = before or {}
        for prof in info["profiles"]:
            chrome = os.path.join(prof, "chrome")
            _remove(os.path.join(chrome, "orbit-style.css"))
            uc = os.path.join(chrome, "userChrome.css")
            text = _read(uc)
            if text is not None:
                text = "\n".join(ln for ln in text.split("\n") if ln != self.IMPORT)
                if (before.get(prof) or {}).get("userChrome") and not text.strip():
                    _remove(uc)
                else:
                    _write(uc, text)
            uj = os.path.join(prof, "user.js")
            ut = _read(uj)
            if ut is not None:
                ut = "\n".join(ln for ln in ut.split("\n") if ln != self.PREF)
                if (before.get(prof) or {}).get("user_js") and not ut.strip():
                    _remove(uj)
                else:
                    _write(uj, ut)


class Obsidian(App):
    id, name, when = "obsidian", "Obsidian", "restart"
    SNIPPET = "orbit-style"

    def detect(self, fp):
        cands = [os.path.join(CONFIG_HOME, "obsidian", "obsidian.json"),
                 os.path.join(HOME, ".var", "app", "md.obsidian.Obsidian", "config", "obsidian", "obsidian.json")]
        vaults = []
        for c in cands:
            try:
                d = json.load(open(c))
            except (OSError, ValueError):
                continue
            for v in (d.get("vaults") or {}).values():
                path = v.get("path") if isinstance(v, dict) else None
                if path and os.path.isdir(os.path.join(path, ".obsidian")):
                    vaults.append(path)
        if not vaults and not (_which("obsidian") or "md.obsidian.Obsidian" in fp):
            return None
        return {"vaults": sorted(set(vaults))}

    def apply(self, p, info, before):
        css = (f"/* {MARK}: the orbs' style (written by Orb-it) */\n"
               f".theme-dark, .theme-light {{\n"
               f"  --background-primary: {p['bg']}; --background-primary-alt: {p['panel']};\n"
               f"  --background-secondary: {p['panel']}; --background-secondary-alt: {p['sel']};\n"
               f"  --background-modifier-border: {p['border']}; --text-normal: {p['fg']};\n"
               f"  --text-muted: {p['muted']}; --text-faint: {p['muted']}; --text-accent: {p['accent']};\n"
               f"  --interactive-accent: {p['accent']}; --text-on-accent: {p['on_accent']};\n"
               f"  --color-accent: {p['accent']}; --titlebar-background: {p['panel']};\n"
               f"  --titlebar-background-focused: {p['panel']}; --ribbon-background: {p['panel']};\n}}\n")
        if before is None:
            before = {}
        for v in info["vaults"]:
            cfg = os.path.join(v, ".obsidian")
            _write(os.path.join(cfg, "snippets", self.SNIPPET + ".css"), css)
            ap = os.path.join(cfg, "appearance.json")
            try:
                d = json.load(open(ap))
            except (OSError, ValueError):
                d = {}
            want_theme = "moonstone" if p["light"] else "obsidian"
            snips = list(d.get("enabledCssSnippets") or [])
            if self.SNIPPET in snips and d.get("theme") == want_theme:
                continue
            if v not in before:
                _backup(self.id, ap)
                before[v] = {"theme": d.get("theme"), "keys": sorted(d.keys())}
            if self.SNIPPET not in snips:
                snips.append(self.SNIPPET)
            d["enabledCssSnippets"] = snips
            d["theme"] = want_theme
            _write(ap, json.dumps(d, indent=2))
        return before

    def restore(self, info, before):
        before = before or {}
        for v in info["vaults"]:
            cfg = os.path.join(v, ".obsidian")
            _remove(os.path.join(cfg, "snippets", self.SNIPPET + ".css"))
            ap = os.path.join(cfg, "appearance.json")
            try:
                d = json.load(open(ap))
            except (OSError, ValueError):
                continue
            snips = [s for s in d.get("enabledCssSnippets") or [] if s != self.SNIPPET]
            if snips or "enabledCssSnippets" in ((before.get(v) or {}).get("keys") or ["enabledCssSnippets"]):
                d["enabledCssSnippets"] = snips
            if not snips and "enabledCssSnippets" not in ((before.get(v) or {}).get("keys") or ["enabledCssSnippets"]):
                d.pop("enabledCssSnippets", None)
            old = (before.get(v) or {}).get("theme")
            if old:
                d["theme"] = old
            else:
                d.pop("theme", None)
            _write(ap, json.dumps(d, indent=2))


class ClaudeCode(App):
    id, name, when = "claude", "Claude Code", "new"

    def detect(self, fp):
        if not (_which("claude") or os.path.exists(os.path.join(HOME, ".claude.json"))):
            return None
        return {"conf": os.path.join(HOME, ".claude.json")}

    def apply(self, p, info, before):
        want = "light-ansi" if p["light"] else "dark-ansi"   # its terminal-colour themes: Ghostty's, so ours
        try:
            d = json.load(open(info["conf"]))
        except (OSError, ValueError):
            return before                                    # not set up yet: next time
        if d.get("theme") == want:
            return before
        if before is None:
            _backup(self.id, info["conf"])
            before = {"theme": d.get("theme")}
        d["theme"] = want
        _write(info["conf"], json.dumps(d, indent=2))
        return before

    def restore(self, info, before):
        try:
            d = json.load(open(info["conf"]))
        except (OSError, ValueError):
            return
        old = (before or {}).get("theme")
        if old:
            d["theme"] = old
        else:
            d.pop("theme", None)
        _write(info["conf"], json.dumps(d, indent=2))


class Bat(App):
    id, name, when = "bat", "bat", "next"
    LINE = '--theme="ansi"'
    COMMENT = f"# {MARK}: your terminal's colours, so the orbs' style (switch it off in Orb-it to go back)"

    def detect(self, fp):
        if not _which("bat", "batcat"):
            return None
        return {"conf": os.path.join(CONFIG_HOME, "bat", "config")}

    def apply(self, p, info, before):
        text = _read(info["conf"]) or ""
        if self.LINE in text.split("\n"):
            return before
        _backup(self.id, info["conf"])
        text, old = _set_line(text, r"^\s*--theme[= ]", self.LINE)
        text = text.replace(self.LINE, self.COMMENT + "\n" + self.LINE, 1)
        _write(info["conf"], text if text.endswith("\n") else text + "\n")
        return before if before is not None else {"lines": old, "made": not os.path.exists(info["conf"])}

    def restore(self, info, before):
        text = _read(info["conf"])
        if text is None:
            return
        text = _put_back_line(text, self.LINE, (before or {}).get("lines") or [])
        text = "\n".join(ln for ln in text.split("\n") if ln != self.COMMENT)
        if not text.strip():
            _remove(info["conf"])
        else:
            _write(info["conf"], text)


FLATPAK_OVERRIDE = os.path.join(DATA_HOME, "flatpak", "overrides", "global")
FLATPAK_PATHS = ("xdg-config/gtk-3.0:ro", "xdg-config/gtk-4.0:ro", "xdg-config/kdeglobals:ro")


class Flatpaks(App):
    id, name, when = "flatpak", "Flatpak apps", "restart"

    def detect(self, fp):
        return {"apps": len(fp)} if fp else None

    def apply(self, p, info, before):
        text = _read(FLATPAK_OVERRIDE)
        have = text or ""
        if all(x.split(":")[0] in have for x in FLATPAK_PATHS):
            return before if before is not None else {"had": text}
        if before is None:
            before = {"had": text}                            # the whole file as it was (None: none)
        _run(["flatpak", "override", "--user"] + [f"--filesystem={x}" for x in FLATPAK_PATHS], timeout=20)
        return before

    def restore(self, info, before):
        had = (before or {}).get("had")
        if had is None:
            _remove(FLATPAK_OVERRIDE)
        else:
            _write(FLATPAK_OVERRIDE, had)


APPS = [Ghostty(), Tmux(), Kitty(), Konsole(), Zed(),
        VSCode("vscode", "VS Code", "code", "Code"), VSCode("vscodium", "VSCodium", "codium", "VSCodium"),
        VSCode("code-oss", "Code - OSS", "code-oss", "Code - OSS"),
        Btop(), Zen(), Obsidian(), ClaudeCode(), Bat(), Flatpaks()]

# apps with colours of their own that this can't change (yet), and why
NOT_YET = [
    ("discord", "Discord", lambda fp: os.path.isdir(os.path.join(CONFIG_HOME, "discord")) or "com.discordapp.Discord" in fp,
     "needs a client mod such as Vencord for themes"),
    ("godot", "Godot", lambda fp: "org.godotengine.Godot" in fp or _which("godot"), "keeps its editor theme in its own settings"),
    ("blender", "Blender", lambda fp: _which("blender") or "org.blender.Blender" in fp, "uses its own theme files"),
    ("gitkraken", "GitKraken", lambda fp: "com.axosoft.GitKraken" in fp, "only offers its own themes"),
    ("postman", "Postman", lambda fp: "com.getpostman.Postman" in fp, "only light or dark"),
    ("arduino", "Arduino IDE", lambda fp: "cc.arduino.IDE2" in fp, "only its own themes"),
    ("onlyoffice", "ONLYOFFICE", lambda fp: "org.onlyoffice.desktopeditors" in fp, "only its own themes"),
    ("steam", "Steam", lambda fp: _which("steam"), "needs a skin"),
    ("micro", "micro", lambda fp: _which("micro"), "colour schemes are fixed files; its \"simple\" one follows the terminal"),
    ("codex", "Codex", lambda fp: _which("codex"), "uses your terminal's colours already"),
    ("opencode", "OpenCode", lambda fp: _which("opencode"), "pick its \"system\" theme once and it follows the terminal"),
    ("alacritty", "Alacritty", lambda fp: _which("alacritty"), "not added yet"),
    ("wezterm", "WezTerm", lambda fp: _which("wezterm"), "not added yet"),
    ("spotify", "Spotify", lambda fp: _which("spotify") or "com.spotify.Client" in fp, "needs Spicetify"),
]


# ================================================================== state
def state():
    try:
        with open(STATE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, STATE)


def app_on(d, app_id):
    """An app follows the style unless you switched it off."""
    return (d.get("apps") or {}).get(app_id, {}).get("on", True) is not False


def scan():
    """Which apps are here: {"found": [{id, name, when}], "not_yet": [{id, name, why}], "scanned"}. Kept in the
    state file; returns the ids found for the first time."""
    fp = _flatpaks()
    d = state()
    had = d.get("found") or {}
    found = {}
    for app in APPS:
        try:
            info = app.detect(fp)
        except Exception:
            info = None
        if info is not None:
            found[app.id] = {"name": app.name, "when": app.when, "info": info}
    nyet = {}
    for aid, name, test, why in NOT_YET:
        try:
            if test(fp):
                nyet[aid] = {"name": name, "why": why}
        except Exception:
            pass
    d = state()                                            # (re-read: the scan took a moment)
    d["found"], d["not_yet"], d["scanned"] = found, nyet, time.time()
    _save(d)
    return [a for a in found if a not in had or (had[a] or {}).get("info") != found[a]["info"]]


def _palette_now():
    import theme as TH
    return palette(dict(TH.COLORS), bool(TH.LIGHT))


def push(colors=None, light=None, only=None):
    """Give every found app that's switched on the style; [(name, ok, message)]."""
    p = palette(colors, light) if colors is not None else _palette_now()
    d = state()
    if "found" not in d:
        scan()
        d = state()
    apps = d.setdefault("apps", {})
    out = []
    for app in APPS:
        f = (d.get("found") or {}).get(app.id)
        if not f or not app_on(d, app.id) or (only and app.id not in only):
            continue
        rec = apps.setdefault(app.id, {})
        try:
            before = app.apply(p, f["info"], rec.get("before"))
            if before is not None and "before" not in rec:
                rec["before"] = before
            rec["applied"], rec["note"] = time.time(), ""
            out.append((app.name, True, WHEN[app.when]))
        except Exception as e:
            rec["note"] = f"couldn't: {e}"
            out.append((app.name, False, str(e)))
        _save(d)
    return out


def restore(only=None):
    """Put each app's own colours back (all, or only these ids); [(name, ok, message)]."""
    d = state()
    out = []
    for app in APPS:
        rec = (d.get("apps") or {}).get(app.id) or {}
        if "before" not in rec and not rec.get("applied"):
            continue
        if only and app.id not in only:
            continue
        info = ((d.get("found") or {}).get(app.id) or {}).get("info")
        if info is None:
            try:
                info = app.detect(_flatpaks())
            except Exception:
                info = None
        try:
            if info is not None:
                app.restore(info, rec.get("before"))
            rec.pop("before", None)
            rec.pop("applied", None)
            out.append((app.name, True, "back to its own colours"))
        except Exception as e:
            rec["note"] = f"couldn't put back: {e}"
            out.append((app.name, False, str(e)))
        d.setdefault("apps", {})[app.id] = rec
        _save(d)
    return out


def set_app(app_id, on):
    """Switch one app on or off (off puts its own colours back; on gives it the style, if syncing)."""
    d = state()
    d.setdefault("apps", {}).setdefault(app_id, {})["on"] = bool(on)
    _save(d)
    if not on:
        return restore(only=[app_id])
    return []


# ================================================================== restarting the apps that need it
RESTARTS = {            # app id -> (its Flatpak ids, the names its main process runs as)
    "zen": (("app.zen_browser.zen", "io.github.zen_browser.zen"), ("zen", "zen-bin")),
    "obsidian": (("md.obsidian.Obsidian",), ("obsidian",)),
}


def _procs():
    """[(pid, argv)] of this user's processes."""
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != os.getuid():
                continue
            with open(f"/proc/{d}/cmdline", "rb") as f:
                argv = [x.decode(errors="replace") for x in f.read().split(b"\0") if x]
        except OSError:
            continue
        if argv:
            out.append((int(d), argv))
    return out


def _flatpak_running():
    """{app id: main pid} of running Flatpak apps."""
    try:
        r = subprocess.run(["flatpak", "ps", "--columns=application,child-pid"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for ln in r.stdout.splitlines():
        parts = ln.split()
        if len(parts) >= 2 and parts[1].isdigit():
            out.setdefault(parts[0], int(parts[1]))
    return out


def restart_candidates():
    """The open apps that only show a new style once restarted (Zen, Obsidian), that follow the style:
    [{"id", "name", "pid", "relaunch": argv}]."""
    d = state()
    found = d.get("found") or {}
    flat = _flatpak_running()
    procs = None
    out = []
    for app in APPS:
        if app.id not in RESTARTS or app.id not in found or not app_on(d, app.id):
            continue
        fids, names = RESTARTS[app.id]
        for fid in fids:
            if fid in flat:
                out.append({"id": app.id, "name": app.name, "pid": flat[fid], "relaunch": ["flatpak", "run", fid]})
        if procs is None:
            procs = _procs()
        for pid, argv in procs:
            base = os.path.basename(argv[0])
            if base in names and not any(a.startswith(("-contentproc", "--type=")) for a in argv[1:]) \
                    and "/app/" not in argv[0]:          # its main process (not a tab's, and not inside a Flatpak)
                out.append({"id": app.id, "name": app.name, "pid": pid, "relaunch": [argv[0]]})
    return out


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return False


def restart(cands, wait=15.0):
    """Ask each app to quit (as closing it does: Zen keeps its session), wait for it, and start it again. An app
    that doesn't quit in time is left as it is. [(name, ok, message)]"""
    import signal
    out = []
    for c in cands:
        try:
            os.kill(c["pid"], signal.SIGTERM)
        except OSError as e:
            out.append((c["name"], False, str(e)))
            continue
        end = time.time() + wait
        while time.time() < end and _alive(c["pid"]):
            time.sleep(0.2)
        if _alive(c["pid"]):
            out.append((c["name"], False, "didn't close: left as it is"))
            continue
        time.sleep(0.5)                                # its lock files gone
        try:
            subprocess.Popen(c["relaunch"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            out.append((c["name"], True, "restarted"))
        except OSError as e:
            out.append((c["name"], False, f"closed, but couldn't start again: {e}"))
    return out


# ================================================================== watching (in the orbs)
_lock = [None]


def _tick():
    """Every SCAN_EVERY: look for apps; a new one gets the style at once (while KDE sync is on). In a thread:
    looking takes a moment, and the orb shouldn't stutter."""
    import threading

    def run():
        try:
            new = scan()
            import kde_push
            if new and kde_push.is_on():
                push(only=new)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()
    return True


def start():
    """Not used: app_themes.py does the watching now."""
    return
    """Each orb calls this (through orb_link); the one holding the lock scans."""
    try:
        import fcntl
        from gi.repository import GLib
        run = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}"

        def try_lock():
            if _lock[0] is not None:
                return False
            fd = None
            try:
                fd = os.open(os.path.join(run, "orbs-app-themes.lock"), os.O_RDWR | os.O_CREAT, 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                if fd is not None:
                    os.close(fd)
                return True                                # another orb scans: try again later
            _lock[0] = fd
            GLib.timeout_add_seconds(90, lambda: (_tick(), False)[1])     # soon after login
            GLib.timeout_add_seconds(SCAN_EVERY, _tick)
            return False
        if try_lock():
            GLib.timeout_add_seconds(60, try_lock)
    except Exception:
        pass
