"""Launchpad's workings (no GTK): the Lines icons and the dock's layout rules.

Lines icons
  lines-icons-update (~/.local/bin) draws the icons; Orb-it changes what it reads:
  ~/.config/lines-icons/map.tsv     an app's glyph: a Lucide name, "monogram" or "monogram:ABC"
  ~/.config/lines-icons/config.ini  [style] stroke, [skip] patterns (apps that keep their own icon)
  an icon drawn by hand: an SVG in the Lines theme without the lines-icons mark (the updater keeps it)

The dock (hyprland/split_dock.py)
  Its layout rules live in ~/.config/orbs/dock-rules.json (what Launchpad shows); the dock reads them as they
  change. Whether it hides is ~/.config/orbs/dock.json's "autohide" (hyprland/dock.py restarts it)."""
import configparser
import fnmatch
import json
import os
import re
import shutil
import subprocess
import time

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"

LCFG = os.path.join(CONF, "lines-icons")
INI = os.path.join(LCFG, "config.ini")
MAP = os.path.join(LCFG, "map.tsv")
LSHARE = os.path.join(DATA, "lines-icons")
THEME_APPS = os.path.join(DATA, "icons", "Lines", "scalable", "apps")
USER_APPS = os.path.join(DATA, "applications")
MARK = "lines-icons:auto"

DOCK_SETTINGS = os.path.join(CONF, "orbs", "dock.json")
RULES = os.path.join(CONF, "orbs", "dock-rules.json")

KINDS = [
    ("internet", "Internet"), ("office", "Office"), ("code", "Code"), ("graphics", "Graphics"),
    ("media", "Sound and video"), ("games", "Games"), ("files", "Files"), ("system", "System"),
    ("other", "Everything else"),
]
_KIND_CATS = [
    ("games", {"Game", "ArcadeGame", "BoardGame", "CardGame", "LogicGame", "Emulator"}),
    ("code", {"Development", "IDE", "Debugger", "RevisionControl", "WebDevelopment", "Building", "Profiling",
              "GUIDesigner", "TextEditor", "Translation"}),
    ("graphics", {"Graphics", "2DGraphics", "3DGraphics", "RasterGraphics", "VectorGraphics", "Photography",
                  "Scanning", "ImageProcessing"}),
    ("media", {"AudioVideo", "Audio", "Video", "Music", "Player", "Recorder", "Midi", "Mixer", "TV",
               "AudioVideoEditing"}),
    ("internet", {"Network", "WebBrowser", "Email", "Chat", "InstantMessaging", "IRCClient", "Telephony",
                  "VideoConference", "FileTransfer", "P2P", "RemoteAccess", "News", "Feed"}),
    ("office", {"Office", "WordProcessor", "Spreadsheet", "Presentation", "Calendar", "ContactManagement",
                "Finance", "Dictionary", "Chart", "Database", "ProjectManagement", "Education", "Science",
                "Viewer", "Publishing"}),
    ("files", {"FileManager", "FileTools", "Archiving", "Compression", "Filesystem", "DiscBurning"}),
    ("system", {"System", "Settings", "Monitor", "Security", "PackageManager", "TerminalEmulator",
                "HardwareSettings", "Accessibility", "Utility", "DesktopSettings"}),
]
APP_DIRS = [USER_APPS, os.path.join(DATA, "flatpak", "exports", "share", "applications"),
            "/var/lib/flatpak/exports/share/applications", "/var/lib/snapd/desktop/applications",
            "/usr/local/share/applications", "/usr/share/applications"]


def _run(cmd, timeout=120):
    """(ok, output)"""
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([os.path.join(HOME, ".local", "bin"), env.get("PATH", "")])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


# ================================================================== installed apps (for both halves)
def _desktop(path):
    d, sec = {}, None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for ln in f:
                s = ln.strip()
                if s.startswith("[") and s.endswith("]"):
                    sec = s[1:-1]
                elif sec == "Desktop Entry" and "=" in s and not s.startswith("#"):
                    k, v = s.split("=", 1)
                    d.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    return d


def kind_of(d):
    cats = {c.strip() for c in (d.get("Categories") or "").split(";") if c.strip()}
    for k, names in _KIND_CATS:
        if cats & names:
            return k
    return "other"


def installed_apps():
    """[{"id", "name", "kind", "key", "exec"}] of the apps a launcher shows (first launcher of each id wins).
    key: how the dock knows the app (its id without .desktop, in lower case)."""
    out, seen = [], set()
    for base in APP_DIRS:
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base, followlinks=True):
            for fn in sorted(files):
                if not fn.endswith(".desktop"):
                    continue
                did = os.path.relpath(os.path.join(root, fn), base).replace(os.sep, "-")
                if did in seen:
                    continue
                seen.add(did)
                d = _desktop(os.path.join(root, fn))
                if not d or d.get("Type", "Application") != "Application":
                    continue
                if d.get("NoDisplay", "").lower() == "true" or d.get("Hidden", "").lower() == "true":
                    continue
                if d.get("X-LineIcons-Source"):                # Lines' own copy of a system launcher
                    pass
                out.append({"id": did, "name": d.get("Name") or did[:-8], "kind": kind_of(d),
                            "key": app_key(did), "exec": d.get("Exec") or ""})
    out.sort(key=lambda a: a["name"].lower())
    return out


def app_key(did):
    """An app as the dock knows it: org.gnome.Nautilus.desktop -> org.gnome.nautilus."""
    s = did[:-8] if did.endswith(".desktop") else did
    return s.lower()


# ================================================================== Lines icons
def lines_tool():
    return shutil.which("lines-icons-update") or os.path.join(HOME, ".local", "bin", "lines-icons-update")


def lines_installed():
    return os.path.exists(lines_tool())


def lines_apps():
    """{"apps": [...], "skip": [...]} from lines-icons-update --json (None if it can't say)."""
    ok, out = _run([lines_tool(), "--json"], timeout=120)
    if not ok:
        return None
    try:
        return json.loads(out[out.index("{"):])
    except ValueError:
        return None


_GLYPHS = {}


def glyphs():
    """({name: svg body}, {name: set of words}) of Lucide's pictograms, as Lines has them."""
    if not _GLYPHS:
        try:
            with open(os.path.join(LSHARE, "glyphs.json")) as f:
                _GLYPHS["g"] = json.load(f)
        except (OSError, ValueError):
            _GLYPHS["g"] = {}
        try:
            with open(os.path.join(LSHARE, "tags.json")) as f:
                tags = json.load(f)
        except (OSError, ValueError):
            tags = {}
        _GLYPHS["t"] = {k: {w.lower() for w in v} | set(k.split("-")) for k, v in tags.items()}
    return _GLYPHS["g"], _GLYPHS["t"]


def search_glyphs(query, n=60):
    """The pictograms best matching query (its name first, then words it's tagged with)."""
    g, tags = glyphs()
    words = [w for w in re.split(r"[^a-z0-9]+", (query or "").lower()) if w]
    if not words:
        return sorted(g)[:n]
    scored = []
    for name in g:
        sc = 0
        for w in words:
            if name == w:
                sc += 100
            elif name.startswith(w):
                sc += 40
            elif w in name.split("-"):
                sc += 30
            elif w in name:
                sc += 15
            elif any(t.startswith(w) for t in tags.get(name, ())):
                sc += 8
        if sc:
            scored.append((-sc, len(name), name))
    scored.sort()
    return [s[2] for s in scored[:n]]


def glyph_svg(name, colour="#e8e8ec", stroke=1.75):
    body = glyphs()[0].get(name, "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
            f'stroke="{colour}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def _ini_lines():
    try:
        with open(INI, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def ini_get(section, key, fallback=None):
    cfg = configparser.ConfigParser()
    cfg.read(INI)
    return cfg.get(section, key, fallback=fallback)


def ini_set(section, key, value):
    """Change one setting, keeping the file's comments and everything else as it is."""
    lines, out, sec, done = _ini_lines(), [], None, False
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            if sec == section and not done:
                out.append(f"{key} = {value}")
                done = True
            sec = s[1:-1]
        elif sec == section and re.match(rf"\s*{re.escape(key)}\s*[=:]", ln):
            if not done:
                out.append(f"{key} = {value}")
                done = True
            continue
        out.append(ln)
    if not done:
        if sec != section:
            out += ["", f"[{section}]"]
        out.append(f"{key} = {value}")
    _write(INI, "\n".join(out) + "\n")


def stroke():
    try:
        return float(ini_get("style", "stroke", "1.75"))
    except ValueError:
        return 1.75


def skip_patterns():
    return [s.strip() for s in (ini_get("skip", "patterns", "taskbar-spacer-*") or "").split(",") if s.strip()]


def set_skip(patterns):
    ini_set("skip", "patterns", ", ".join(dict.fromkeys(p for p in patterns if p)))


def skipped(did):
    stem = did[:-8] if did.endswith(".desktop") else did
    return any(fnmatch.fnmatch(did, p) or fnmatch.fnmatch(stem, p) for p in skip_patterns())


def _map_lines():
    try:
        with open(MAP, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return ["# Your overrides: <desktop id or icon name><TAB><lucide icon name | monogram | monogram:ABC>"]


def user_mapped():
    """The apps (ids or icon names) whose pictogram you chose (your map.tsv)."""
    out = set()
    for ln in _map_lines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            parts = re.split(r"\t+|\s{2,}", ln.strip())
            if len(parts) >= 2:
                out.add(parts[0])
    return out


def mapping(did):
    for ln in _map_lines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            parts = re.split(r"\t+|\s{2,}", ln.strip())
            if len(parts) >= 2 and parts[0] == did:
                return parts[1]
    return None


def set_mapping(did, value):
    """value: a glyph name, "monogram:ABC", or None (the app's icon chosen for it again)."""
    out = []
    for ln in _map_lines():
        parts = re.split(r"\t+|\s{2,}", ln.strip()) if ln.strip() and not ln.lstrip().startswith("#") else []
        if len(parts) >= 2 and parts[0] == did:
            continue
        out.append(ln)
    if value:
        out.append(f"{did}\t{value}")
    _write(MAP, "\n".join(out) + "\n")


def drawn_icon(icon):
    """The icon's file in the Lines theme, and whether Lines drew it (False: drawn by hand)."""
    p = os.path.join(THEME_APPS, icon + ".svg")
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return p, MARK in f.read(600)
    except OSError:
        return None, None


def use_file(icon, src):
    """An icon of your own (an SVG) for this app: kept as it is by the updater (a one-colour line drawing
    takes the colours too)."""
    with open(src, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if "<svg" not in text[:4000]:
        raise ValueError("That file isn't an SVG picture")
    text = text.replace(MARK, "")                          # (never overwritten)
    _write(os.path.join(THEME_APPS, icon + ".svg"), text)


OWN_KEPT = os.path.join(LSHARE, "own-icons")             # hand-drawn icons set aside (never deleted)


def forget_own(icon):
    """An icon drawn by hand steps aside (kept in own-icons, to have back), so Lines draws one again."""
    p, auto = drawn_icon(icon)
    if p and auto is False:
        os.makedirs(OWN_KEPT, exist_ok=True)
        dest = os.path.join(OWN_KEPT, icon + ".svg")
        if os.path.exists(dest):                           # one set aside before: kept too, by its date
            os.rename(dest, os.path.join(OWN_KEPT, f"{icon}.{time.strftime('%Y%m%d-%H%M%S')}.svg"))
        shutil.move(p, dest)


def kept_own(icon):
    """A hand-drawn icon set aside for this app, or None."""
    p = os.path.join(OWN_KEPT, (icon or "-") + ".svg")
    return p if icon and os.path.exists(p) else None


def back_own(icon):
    """The hand-drawn icon set aside goes back in place."""
    p = kept_own(icon)
    if p:
        os.makedirs(THEME_APPS, exist_ok=True)
        shutil.move(p, os.path.join(THEME_APPS, icon + ".svg"))


def give_back(did, icon):
    """An app left alone: its launcher's own icon back, and Lines' drawing of it gone."""
    for base in (USER_APPS,):
        p = os.path.join(base, did)
        d = _desktop(p)
        if not d:
            continue
        if d.get("X-LineIcons-Source"):                    # Lines' copy of a system launcher
            os.remove(p)
        elif d.get("X-LineIcons-OriginalIcon"):
            with open(p, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
            out = []
            for ln in lines:
                k = ln.split("=", 1)[0].strip() if "=" in ln else None
                if k == "X-LineIcons-OriginalIcon":
                    continue
                if k == "Icon":
                    ln = "Icon=" + d["X-LineIcons-OriginalIcon"]
                out.append(ln)
            _write(p, "\n".join(out) + "\n")
    p, auto = drawn_icon(icon) if icon else (None, None)
    if p and auto:
        os.remove(p)


def refresh_icons():
    """Tell apps the icons changed (what lines-icons-update does after a change)."""
    try:
        os.utime(os.path.dirname(THEME_APPS), None)
        os.utime(THEME_APPS, None)
    except OSError:
        pass
    theme_dir = os.path.dirname(os.path.dirname(THEME_APPS))
    if shutil.which("gtk-update-icon-cache"):
        _run(["gtk-update-icon-cache", "-f", "-t", theme_dir], timeout=60)
    if shutil.which("update-desktop-database"):
        _run(["update-desktop-database", USER_APPS], timeout=120)


def redraw():
    return _run([lines_tool()], timeout=300)


def watcher_on():
    ok, out = _run(["systemctl", "--user", "is-enabled", "lines-icons.path"], timeout=10)
    return out.strip() == "enabled"


def set_watcher(on):
    act = ["enable", "--now"] if on else ["disable", "--now"]
    return _run(["systemctl", "--user", *act, "lines-icons.path", "lines-icons.timer"], timeout=30)


def icon_theme():
    """The icon theme apps use (GTK's setting), or ""."""
    if not shutil.which("gsettings"):
        return ""
    try:                                            # (stdout only: gsettings can warn on stderr)
        r = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"], capture_output=True,
                           text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = r.stdout.strip().splitlines()
    return lines[0].strip().strip("'") if r.returncode == 0 and lines else ""


def set_icon_theme(name):
    """The icon theme for GTK apps (gsettings and settings.ini) and Qt apps that use qt6ct/qt5ct."""
    ok, out = (_run(["gsettings", "set", "org.gnome.desktop.interface", "icon-theme", name], timeout=10)
               if shutil.which("gsettings") else (False, "gsettings isn't installed"))
    for g in ("gtk-3.0", "gtk-4.0"):
        ini = os.path.join(CONF, g, "settings.ini")
        try:
            text = open(ini).read() if os.path.exists(ini) else ""
        except OSError:
            continue
        if re.search(r"(?m)^gtk-icon-theme-name=", text):
            text = re.sub(r"(?m)^gtk-icon-theme-name=.*$", "gtk-icon-theme-name=" + name, text)
        elif re.search(r"(?m)^\[Settings\]", text):
            text = re.sub(r"(?m)^\[Settings\]\s*$", "[Settings]\ngtk-icon-theme-name=" + name, text, count=1)
        else:
            text = text + ("" if text.endswith("\n") or not text else "\n") + "[Settings]\ngtk-icon-theme-name=" + name + "\n"
        _write(ini, text)
    for q in ("qt6ct", "qt5ct"):
        conf = os.path.join(CONF, q, q + ".conf")
        if os.path.exists(conf):
            try:
                text = open(conf).read()
                _write(conf, re.sub(r"(?m)^icon_theme=.*$", "icon_theme=" + name, text))
            except OSError:
                pass
    return ok, out


def previous_theme():
    return ini_get("theme", "previous", "") or "breeze"


def install_lines():
    return _run(["bash", os.path.join(C, "lines-icons", "install.sh")], timeout=900)


# ================================================================== the dock
def _dock_json():
    try:
        with open(DOCK_SETTINGS) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def dock_running():
    try:
        out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", "split_dock.py|nwg-dock-hyprland"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(out.split())


def dock_hiding():
    """{"always": bool, "mode": "autohide"} while the dock runs, else None."""
    if not dock_running():
        return None
    return {"always": not _dock_json().get("autohide", False), "mode": "autohide"}


def reload_dock():
    """Restart the dock (it draws every icon afresh)."""
    return _run(["python3", os.path.join(C, "hyprland", "dock.py"), "restart"], timeout=30)


def set_dock_always(on):
    """The dock always on screen (or hiding until the pointer reaches it); it restarts. True if it's running."""
    d = _dock_json()
    d["autohide"] = not on
    _write(DOCK_SETTINGS, json.dumps(d, indent=1) + "\n")
    _run(["python3", os.path.join(C, "hyprland", "dock.py"), "restart"], timeout=30)
    return dock_running()


DEFAULT_RULES = {"sides": {}, "place": "shorter", "kind_sides": {}, "balance": True, "order": "edge",
                 "arranged": {}}                       # (the order you dragged them into, kept by the dock)


def rules():
    try:
        with open(RULES) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    out = dict(DEFAULT_RULES)
    if isinstance(d, dict):
        out.update({k: v for k, v in d.items() if k in DEFAULT_RULES})
    out["sides"] = {app_key(k): v for k, v in (out.get("sides") or {}).items() if v in ("L", "R")}
    out["kind_sides"] = {k: v for k, v in (out.get("kind_sides") or {}).items() if v in ("L", "R")}
    if out["place"] not in ("shorter", "left", "right", "kind"):
        out["place"] = "shorter"
    if out["order"] not in ("edge", "centre"):
        out["order"] = "edge"
    out["balance"] = out.get("balance") is not False
    return out


def save_rules(r):
    _write(RULES, json.dumps(r, indent=1) + "\n")


