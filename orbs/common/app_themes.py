"""Apps that follow the style (Universe-all in Orb-it, with Keep KDE in sync on), from recipes.

KDE, Qt and GTK apps take the style from the KDE colour scheme (kde_push.py). Apps with colours of their own
each have a recipe: a small TOML file saying how to find the app and how to give it the style, in steps
Orb-it knows how to do and undo. Recipes come with Orb-it (orbs/common/app-recipes/) and can be added or
replaced in ~/.config/orbs/app-recipes/ (a file with the same id there wins). app-recipes/README.md has the
format. A recipe can also just say an app can't follow the style, and why.

The steps a recipe can use:
  files    write a file from a template (removed again on undo)
  lines    set a line in a config file (the lines it replaced are kept, and put back on undo)
  jsonc    set a top-level key in a JSON-with-comments file, comments kept (VS Code, Zed)
  json     set a key in a plain JSON file, or add to a list in it (Claude Code, Obsidian)
  reload   send a signal to a running app, or run a command (after the style, and after undo)
  builtin  for the two that need more than that: Konsole's default profile, and Flatpak's permissions
Before the first change to an app, its files are copied to ~/.local/state/orbs/app-backups/<app>/, and what
each step replaced is kept in ~/.config/orbs/app-themes.json; switching the app off (or Keep KDE in sync off)
puts it back. scan() looks for apps (Orb-it while it's open, and one orb every 30 minutes); a newly
installed app with a recipe gets the style at once.

Apps styled by the first version of this (app_themes_legacy.py, each app in Python) are put back by it
first, then styled again from their recipe, so nothing of theirs is lost."""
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
    p["selection"] = _mix(p["bg"], p["accent"], 0.32)
    p["line_hl"] = _mix(p["bg"], p["fg"], 0.05)
    p["hover"] = _mix(p["panel"], p["fg"], 0.05)
    # the edge the orbs' open panels have (Orb-it: Panel edge), for apps drawn like a panel (the launcher bar)
    try:
        import theme as TH
        outline = TH.OUTLINE
    except Exception:
        outline = "accent"
    if outline == "none":
        p["edge"] = "transparent"
    else:
        e = c["teal"] if outline == "accent" else text
        p["edge"] = "rgba(%d,%d,%d,%s)" % (tuple(round(x * 255) for x in _rgb(e)) + ("0.75" if outline == "accent"
                                                                                     else "0.24",))
    p["mode"] = "light" if light else "dark"
    p["Mode"] = "Light" if light else "Dark"
    p["scheme-variant"] = p["mode"]                        # (Base16 templates' name for it)
    for i, c in enumerate(p["ansi"]):
        p[f"ansi{i}"] = c
    for i, c in enumerate(b):
        p[f"base0{i:X}"] = c
        p[f"base0{i:X}-hex"] = c.lstrip("#")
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


# ================================================================== recipes
import tomllib  # noqa: E402

RECIPES_BUILTIN = os.path.join(HERE, "app-recipes")
RECIPES_USER = os.path.join(CONFIG_HOME, "orbs", "app-recipes")
WHEN = {"live": "Changes live", "restart": "Changes when it restarts", "new": "New windows change",
        "next": "Changes the next time it starts"}
STEP_KINDS = ("files", "lines", "jsonc", "json", "ini")


class Recipe:
    """One app's recipe (a TOML file). id, name, when; detect(); apply(); restore()."""

    def __init__(self, data, path):
        self.data, self.path = data, path
        self.id = str(data.get("id") or os.path.splitext(os.path.basename(path))[0])
        self.name = str(data.get("name") or self.id)
        self.when = data.get("when") if data.get("when") in WHEN else "live"
        self.cannot = data.get("cannot")                 # an app that can't follow the style, and why
        self.mine = path.startswith(RECIPES_USER)       # yours (~/.config/orbs/app-recipes), not built in
        self.builtin = data.get("builtin")

    # ---------------- finding the app
    def detect(self, fp):
        """{"vars": {...}, "targets": [...]} if the app is here, else None."""
        d = self.data.get("detect") or {}
        here = any(_which(c) for c in d.get("commands") or []) or any(f in fp for f in d.get("flatpaks") or [])
        if not here:
            here = any(glob.glob(_expand(p, {})) for p in d.get("paths") or [])
        targets = self._targets()
        if targets is not None and targets:
            here = True
        if not here:
            return None
        v = self._vars(fp)
        return {"vars": v, "targets": targets if targets is not None else [""]}

    def _vars(self, fp):
        out = {}
        for k, val in (self.data.get("vars") or {}).items():
            if isinstance(val, dict):                     # {flatpak = "...", else = "..."}: which install it is
                fl = [f for f in (self.data.get("detect") or {}).get("flatpaks") or [] if f in fp]
                native = any(_which(c) for c in (self.data.get("detect") or {}).get("commands") or [])
                val = val.get("flatpak") if fl and not native and val.get("flatpak") else val.get("else", "")
            cands = val if isinstance(val, list) else [val]
            paths = [_expand(c, out) for c in cands]
            out[k] = next((p for p in paths if os.path.exists(p)), paths[0] if paths else "")
        return out

    def _targets(self):
        """Folders the steps repeat in ({target}): Zen's profiles, Obsidian's vaults. None: no targets."""
        t = self.data.get("targets")
        if not t:
            return None
        found = []
        for d in t.get("profiles_ini") or []:          # Firefox-style profiles.ini in each folder
            for base in glob.glob(_expand(d, {})):
                ini = os.path.join(base, "profiles.ini")
                if not os.path.exists(ini):
                    continue
                cp = _ini_read(ini)
                for s in cp.sections():
                    path = cp.get(s, "Path", fallback="")
                    if path:
                        full = os.path.join(base, path) if cp.get(s, "IsRelative", fallback="1") == "1" else path
                        if os.path.isdir(full):
                            found.append(full)
        js = t.get("json_paths")                       # paths listed in a JSON file (Obsidian's vaults)
        if js:
            for f in js.get("files") or []:
                for fn in glob.glob(_expand(f, {})):
                    try:
                        data = json.load(open(fn))
                    except (OSError, ValueError):
                        continue
                    for p in _json_walk(data, js.get("path", "").split(".")):
                        if isinstance(p, str) and os.path.isdir(os.path.join(p, js.get("require", ""))):
                            found.append(p)
        return sorted(set(found))

    # ---------------- steps
    def _steps(self):
        for kind in STEP_KINDS:
            for i, st in enumerate(self.data.get(kind) or []):
                yield kind, i, st

    def apply(self, p, info, before):
        """Give the app the style; returns what to put back later (only the first time for each step)."""
        if self.builtin:
            return BUILTINS[self.builtin][0](p, info, before)
        before = before if (isinstance(before, dict) and before.get("v") == 2) else {"v": 2, "targets": {}}
        values = _template_values(p)
        for target in info["targets"]:
            v = dict(info["vars"], target=target)
            v = {k: _expand(x, v) if isinstance(x, str) else x for k, x in v.items()}
            rec = before["targets"].setdefault(target, {})
            for kind, i, st in self._steps():
                key = f"{kind}:{i}"
                if st.get("when") and st["when"] != values["mode"]:
                    continue
                got = STEPS[kind][0](self, st, v, values, rec.get(key))
                if key not in rec and got is not None:
                    rec[key] = got
        self._reload(info, "reload")
        return before

    def restore(self, info, before):
        if self.builtin:
            return BUILTINS[self.builtin][1](info, before)
        if not (isinstance(before, dict) and before.get("v") == 2):
            return
        for target, rec in before.get("targets", {}).items():
            v = dict(info["vars"], target=target)
            v = {k: _expand(x, v) if isinstance(x, str) else x for k, x in v.items()}
            for kind, i, st in reversed(list(self._steps())):
                key = f"{kind}:{i}"
                STEPS[kind][1](self, st, v, rec.get(key))
        self._reload(info, "restore_run")
        self._reload(info, "reload")

    def _reload(self, info, which):
        for r in self.data.get(which) or []:
            if r.get("signal") and r.get("process"):
                _signal(r["process"], r["signal"])
            if r.get("run"):
                _run([_expand(a, info["vars"]) for a in r["run"]], timeout=20)


def _json_walk(data, parts):
    if not parts or parts == [""]:
        yield data
        return
    head, rest = parts[0], parts[1:]
    if head == "*":
        vals = data.values() if isinstance(data, dict) else data if isinstance(data, list) else []
        for x in vals:
            yield from _json_walk(x, rest)
    elif isinstance(data, dict) and head in data:
        yield from _json_walk(data[head], rest)


def _expand(s, v):
    """{config} {data} {home} {state} {orbs} and the recipe's own vars in a path; ~ too. {var:dir}: its folder."""
    if not isinstance(s, str):
        return s
    base = {"config": CONFIG_HOME, "data": DATA_HOME, "home": HOME, "state": STATE_HOME, "orbs": FILES}
    base.update(v)

    def one(m):
        name, _, mod = m.group(1).partition(":")
        val = base.get(name)
        if val is None:
            return m.group(0)
        return os.path.dirname(val) if mod == "dir" else str(val)
    out = re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*(?::dir)?)\}", one, s)
    return os.path.expanduser(out)


def _template_values(p):
    return {k: v for k, v in p.items() if isinstance(v, (str, bool, int, float))}


def render(text, values):
    """{{name}} -> its colour (or word); {{name|rgb}} "r,g,b"; {{name|nohash}}; {{light|A|B}} A in light mode,
    else B. Names: bg fg panel sel accent on_accent second muted subtle border selection line_hl hover red green
    yellow blue magenta cyan orange pink ansi0..ansi15 base00..base0F (and base0X-hex) mode Mode."""
    def one(m):
        parts = [x.strip() for x in m.group(1).split("|")]
        name = parts[0]
        if name == "light" and len(parts) == 3:
            return parts[1] if values.get("light") else parts[2]
        val = values.get(name)
        if val is None:
            return m.group(0)
        val = str(val)
        for f in parts[1:]:
            if f == "rgb" and val.startswith("#"):
                val = ",".join(str(int(val[i:i + 2], 16)) for i in (1, 3, 5))
            elif f == "nohash":
                val = val.lstrip("#")
            elif f == "upper":
                val = val.upper()
        return val
    return re.sub(r"\{\{\s*([A-Za-z0-9_\-|# ]+?)\s*\}\}", one, text)


def _template(recipe, st, values):
    if st.get("template_file"):
        fn = st["template_file"]
        for d in (os.path.dirname(recipe.path), RECIPES_USER, RECIPES_BUILTIN):
            full = os.path.join(d, fn)
            if os.path.exists(full):
                return render(_read(full) or "", values)
        raise RuntimeError(f"the template {fn} is missing")
    return render(st.get("template", ""), values)


# ---- files: written from a template, removed on undo
def _file_apply(recipe, st, v, values, prev):
    path = _expand(st["path"], v)
    existed = os.path.exists(path)
    _write(path, _template(recipe, st, values))
    return {"existed": existed} if prev is None else None


def _file_restore(recipe, st, v, prev):
    if prev is None:
        return
    path = _expand(st["path"], v)
    if not prev.get("existed"):
        _remove(path)


# ---- lines: one line set in a config file (paths in it from {vars}); the lines it replaced are kept
def _line_apply(recipe, st, v, values, prev):
    path = _expand(st["file"], v)
    text = _read(path)
    if text is None and st.get("only_if_exists"):
        return None
    created = text is None
    ends_nl = not text or text.endswith("\n")
    lines = text.split("\n") if text else []
    if lines and lines[-1] == "":
        lines.pop()                                     # the file's last newline, put back when written
    ours = _expand(st["line"], v)
    comment = st.get("comment")
    rx = re.compile(st["match"]) if st.get("match") else None
    is_theirs = lambda ln: bool(rx and rx.match(ln)) and ln != ours
    if ours in lines and not any(is_theirs(ln) for ln in lines) and (not comment or comment in lines):
        return None if prev is not None else {"old": [], "created": created}
    _backup(recipe.id, path)
    old = [ln for ln in lines if is_theirs(ln)]
    keep = [ln for ln in lines if not is_theirs(ln) and ln != ours and ln != comment]
    new = ([comment] if comment else []) + [ours]
    if old:                                             # in place of the first line it replaces
        at = next(i for i, ln in enumerate(lines) if is_theirs(ln))
        n = sum(1 for ln in lines[:at] if not is_theirs(ln) and ln != ours and ln != comment)
        out = keep[:n] + new + keep[n:]
    elif st.get("where") == "start":
        out = new + keep
    else:
        while keep and keep[-1] == "":
            keep.pop()
        out = keep + new
    _write(path, "\n".join(out) + "\n")
    return {"old": old, "created": created, "nl": ends_nl} if prev is None else None


def _line_restore(recipe, st, v, prev):
    path = _expand(st["file"], v)
    text = _read(path)
    if text is None:
        return
    ours, comment = _expand(st["line"], v), st.get("comment")
    old = (prev or {}).get("old") or []
    out, done = [], False
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for ln in lines:
        if ln == ours:
            if not done:
                out.extend(old)                         # what it replaced, back where it was
                done = True
            continue
        if comment and ln == comment:
            continue
        out.append(ln)
    text = "\n".join(out) + ("\n" if out and (prev or {}).get("nl", True) else "")
    if (prev or {}).get("created") and not text.strip():
        _remove(path)
    else:
        _write(path, text)


# ---- jsonc: a top-level key in a JSON-with-comments file (comments kept)
def _jsonc_apply(recipe, st, v, values, prev):
    path = _expand(st["file"], v)
    text = _read(path)
    created = text is None
    text = text if text and text.strip() else "{\n}\n"
    raw = render(st["value"], values).strip()
    cur = jsonc_get(text, st["key"])
    if cur == raw:
        return None if prev is not None else {"old": cur, "created": created}
    _backup(recipe.id, path)
    _write(path, jsonc_set(text, st["key"], raw))
    return {"old": cur, "created": created} if prev is None else None


def _jsonc_restore(recipe, st, v, prev):
    if prev is None:
        return
    path = _expand(st["file"], v)
    text = _read(path)
    if text is None:
        return
    text = jsonc_set(text, st["key"], prev["old"]) if prev.get("old") else jsonc_remove(text, st["key"])
    _write(path, text)


# ---- json: a key in a plain JSON file, or an item added to a list in it
_MISSING = "\u0000missing"


def _json_apply(recipe, st, v, values, prev):
    path = _expand(st["file"], v)
    try:
        d = json.load(open(path))
    except FileNotFoundError:
        if not st.get("create"):
            return None                                  # not set up yet: next time
        d = {}
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    val = json.loads(render(st["value"], values)) if st.get("json_value") else render(st["value"], values)
    key = st["key"]
    if st.get("append"):
        lst = list(d.get(key) or [])
        if val in lst:
            return None if prev is not None else {"had_key": key in d, "added": False}
        _backup(recipe.id, path)
        had = key in d
        lst.append(val)
        d[key] = lst
        _write(path, json.dumps(d, indent=2))
        return {"had_key": had, "added": True} if prev is None else None
    if d.get(key, _MISSING) == val:
        return None if prev is not None else {"old": _MISSING}
    _backup(recipe.id, path)
    old = d.get(key, _MISSING)
    d[key] = val
    _write(path, json.dumps(d, indent=2))
    return {"old": old} if prev is None else None


def _json_restore(recipe, st, v, prev):
    if prev is None:
        return
    path = _expand(st["file"], v)
    try:
        d = json.load(open(path))
    except (OSError, ValueError):
        return
    key = st["key"]
    if st.get("append"):
        val = st["value"] if "{{" not in st["value"] else None
        lst = [x for x in d.get(key) or [] if x != val] if val is not None else list(d.get(key) or [])
        if lst or prev.get("had_key"):
            d[key] = lst
        else:
            d.pop(key, None)
    else:
        if prev.get("old", _MISSING) == _MISSING:
            d.pop(key, None)
        else:
            d[key] = prev["old"]
    _write(path, json.dumps(d, indent=2))


# ---- ini: one key in a group of an INI file (KDE's rc files, desktop-style configs); the rest kept as it is
def _ini_lines(path):
    text = _read(path)
    lines = text.split("\n") if text else []
    if lines and lines[-1] == "":
        lines.pop()
    return text is not None, lines


def _ini_find(lines, group, key):
    """(index of the group's header or -1, index of the key's line or -1, index to insert a new key at)."""
    head, at, end, inside = -1, -1, len(lines), False
    for i, ln in enumerate(lines):
        t = ln.strip()
        if t.startswith("[") and t.endswith("]"):
            if inside:
                end = i
                break
            inside = t[1:-1] == group
            if inside:
                head = i
            continue
        if inside and at < 0 and "=" in t and not t.startswith(("#", ";")):
            k = t.split("=", 1)[0].strip()
            if k == key:
                at = i
    if head >= 0:
        while end - 1 > head and not lines[end - 1].strip():
            end -= 1                                       # before the blank line that ends the group
    return head, at, end


def _ini_apply(recipe, st, v, values, prev):
    path = _expand(st["file"], v)
    existed, lines = _ini_lines(path)
    if not existed and st.get("only_if_exists"):
        return None
    group, key = st["group"], st["key"]
    ours = f"{key}={render(str(st['value']), values)}"
    head, at, end = _ini_find(lines, group, key)
    rec = None
    if prev is None:
        rec = {"created": not existed, "group_added": head < 0, "old": lines[at] if at >= 0 else None}
    if at >= 0:
        lines[at] = ours
    elif head >= 0:
        lines.insert(end, ours)
    else:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{group}]", ours]
    _write(path, "\n".join(lines) + "\n")
    return rec


def _ini_restore(recipe, st, v, prev):
    if prev is None:
        return
    path = _expand(st["file"], v)
    existed, lines = _ini_lines(path)
    if not existed:
        return
    group, key = st["group"], st["key"]
    head, at, end = _ini_find(lines, group, key)
    if at >= 0:
        if prev.get("old") is not None:
            lines[at] = prev["old"]
        else:
            del lines[at]
    head, at, end = _ini_find(lines, group, key)
    if prev.get("group_added") and head >= 0 and not any(x.strip() for x in lines[head + 1:end]):
        del lines[head:end]                                # the group Orb-it added, now empty
        while lines and not lines[-1].strip():
            lines.pop()
    if prev.get("created") and not any(x.strip() for x in lines):
        _remove(path)
        return
    _write(path, "\n".join(lines) + ("\n" if lines else ""))


STEPS = {"files": (_file_apply, _file_restore), "lines": (_line_apply, _line_restore),
         "jsonc": (_jsonc_apply, _jsonc_restore), "json": (_json_apply, _json_restore),
         "ini": (_ini_apply, _ini_restore)}


# ---------------- builtins: Konsole's default profile, Flatpak's permissions (more than steps can say)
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
    _run([kw, "--file", file, "--group", group, "--key", key] + (["--delete"] if value is None else [value]))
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


def _konsole_apply(p, info, before):
    import app_themes_legacy as L
    return L.Konsole().apply(p, {"dir": info["vars"].get("dir"), "scheme": info["vars"].get("scheme")}, before)


def _konsole_restore(info, before):
    import app_themes_legacy as L
    L.Konsole().restore({"dir": info["vars"].get("dir"), "scheme": info["vars"].get("scheme")}, before)


def _flatpak_apply(p, info, before):
    import app_themes_legacy as L
    return L.Flatpaks().apply(p, info, before)


def _flatpak_restore(info, before):
    import app_themes_legacy as L
    L.Flatpaks().restore(info, before)


BUILTINS = {"konsole": (_konsole_apply, _konsole_restore), "flatpak": (_flatpak_apply, _flatpak_restore)}


# ---------------- loading
def _load_file(path):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f), ""
    except (OSError, tomllib.TOMLDecodeError) as e:
        return None, str(e)


def load_recipes():
    """[Recipe], built-in ones then yours (yours win by id), and [(file, what's wrong)] for ones that didn't load."""
    by_id, bad = {}, []
    for d in (RECIPES_BUILTIN, RECIPES_USER):
        for fn in sorted(glob.glob(os.path.join(d, "*.toml"))):
            data, err = _load_file(fn)
            if data is None:
                bad.append((fn, err))
                continue
            r = Recipe(data, fn)
            by_id[r.id] = r
    order = {k: i for i, k in enumerate(by_id)}
    return sorted(by_id.values(), key=lambda r: (r.data.get("order", 50), order[r.id])), bad


class _Apps:
    """APPS, as before: the recipes that style an app (not the can't-follow ones), loaded when first asked."""
    def __iter__(self):
        return iter([r for r in load_recipes()[0] if not r.cannot])


APPS = _Apps()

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


def _ensure_user_folder():
    """~/.config/orbs/app-recipes, with a note on where the format is, so it's there to add recipes to."""
    try:
        os.makedirs(RECIPES_USER, exist_ok=True)
        note = os.path.join(RECIPES_USER, "README.md")
        if not os.path.exists(note):
            _write(note, "# Your app recipes\n\nPut a recipe here (name.toml) to style an app Orb-it doesn't know, "
                         "or to replace a built-in one (same id).\nThe format, with examples: "
                         f"{os.path.join(RECIPES_BUILTIN, 'README.md')}\nThe built-in recipes: {RECIPES_BUILTIN}\n")
    except OSError:
        pass


def scan():
    """Which apps are here: found (recipes that style them), not_yet (recipes saying they can't), recipe problems.
    Kept in the state file; returns the ids found for the first time (or whose details changed)."""
    _ensure_user_folder()
    fp = _flatpaks()
    recipes, bad = load_recipes()
    d = state()
    had = d.get("found") or {}
    found, nyet = {}, {}
    for r in recipes:
        try:
            info = r.detect(fp)
        except Exception:
            info = None
        if info is None:
            continue
        if r.cannot:
            nyet[r.id] = {"name": r.name, "why": str(r.cannot)}
        else:
            found[r.id] = {"name": r.name, "when": r.when, "info": info, "mine": r.mine,
                           "about": str(r.data.get("about") or ""), "each": str(r.data.get("each") or "")}
    d = state()                                            # (re-read: the scan took a moment)
    d["found"], d["not_yet"], d["scanned"] = found, nyet, time.time()
    d["recipes"] = {"builtin": sum(1 for r in recipes if not r.mine), "mine": sum(1 for r in recipes if r.mine),
                    "styles": sum(1 for r in recipes if not r.cannot),
                    "bad": [[os.path.basename(f), e[:200]] for f, e in bad]}
    _save(d)
    return [a for a in found if a not in had or (had[a] or {}).get("info") != found[a]["info"]]


def _palette_now():
    import theme as TH
    return palette(dict(TH.COLORS), bool(TH.LIGHT))


def _legacy_restore(app_id, before):
    """An app styled by the first version (before recipes): put it back with that version's own code."""
    try:
        import app_themes_legacy as L
        app = next((a for a in L.APPS if a.id == app_id), None)
        if app is None:
            return
        info = app.detect(L._flatpaks())
        if info is not None:
            app.restore(info, before)
    except Exception:
        pass


def _is_legacy(r, before):
    return before is not None and not r.builtin and not (isinstance(before, dict) and before.get("v") == 2)


def push(colors=None, light=None, only=None):
    """Give every found app that's switched on the style; [(name, ok, message)]."""
    p = palette(colors, light) if colors is not None else _palette_now()
    d = state()
    if "found" not in d or not isinstance(next(iter((d.get("found") or {}).values()), {}).get("info", {}), dict) \
            or any("vars" not in (f.get("info") or {}) for f in (d.get("found") or {}).values()):
        scan()                                            # first time, or found by the first version: look again
        d = state()
    recipes = {r.id: r for r in load_recipes()[0]}
    apps = d.setdefault("apps", {})
    out = []
    for app_id, f in (d.get("found") or {}).items():
        r = recipes.get(app_id)
        if r is None or r.cannot or not app_on(d, app_id) or (only and app_id not in only):
            continue
        rec = apps.setdefault(app_id, {})
        try:
            if _is_legacy(r, rec.get("before")):          # styled by the first version: its own undo, then the recipe
                _legacy_restore(app_id, rec.pop("before"))
            before = r.apply(p, f["info"], rec.get("before"))
            if before is not None:
                rec["before"] = before
            rec["applied"], rec["note"] = time.time(), ""
            out.append((r.name, True, WHEN[r.when]))
        except Exception as e:
            rec["note"] = f"couldn't: {e}"
            out.append((r.name, False, str(e)))
        _save(d)
    return out


def restore(only=None):
    """Put each app's own colours back (all, or only these ids); [(name, ok, message)]."""
    d = state()
    recipes = {r.id: r for r in load_recipes()[0]}
    fp = None
    out = []
    for app_id, rec in list((d.get("apps") or {}).items()):
        if "before" not in rec and not rec.get("applied"):
            continue
        if only and app_id not in only:
            continue
        r = recipes.get(app_id)
        name = r.name if r else app_id
        try:
            if r is None or _is_legacy(r, rec.get("before")):
                _legacy_restore(app_id, rec.get("before"))
            else:
                info = ((d.get("found") or {}).get(app_id) or {}).get("info")
                if not info or "vars" not in info:
                    fp = _flatpaks() if fp is None else fp
                    info = r.detect(fp)
                if info is not None:
                    r.restore(info, rec.get("before"))
            rec.pop("before", None)
            rec.pop("applied", None)
            out.append((name, True, "back to its own colours"))
        except Exception as e:
            rec["note"] = f"couldn't put back: {e}"
            out.append((name, False, str(e)))
        d.setdefault("apps", {})[app_id] = rec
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
def _restarts():
    """app id -> (its Flatpak ids, the names its main process runs as), from the recipes' [restart] tables:
    only apps that can be closed and reopened safely have one."""
    out = {}
    for r in load_recipes()[0]:
        rs = r.data.get("restart")
        if isinstance(rs, dict) and not r.cannot:
            out[r.id] = (tuple(rs.get("flatpaks") or ()), tuple(rs.get("processes") or ()))
    return out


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
    restarts = _restarts()
    for app in APPS:
        if app.id not in restarts or app.id not in found or not app_on(d, app.id):
            continue
        fids, names = restarts[app.id]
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
