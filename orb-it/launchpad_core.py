"""Launchpad's workings (no GTK): the Lines icons and the split dock (Fancy Tasks NG).

Lines icons
  lines-icons-update (~/.local/bin) draws the icons; Orb-it changes what it reads:
  ~/.config/lines-icons/map.tsv     an app's glyph: a Lucide name, "monogram" or "monogram:ABC"
  ~/.config/lines-icons/config.ini  [style] stroke, [skip] patterns (apps that keep their own icon)
  an icon drawn by hand: an SVG in the Lines theme without the lines-icons mark (the updater keeps it)

Split dock
  Its layout rules live in ~/.config/orbs/dock-rules.json (what Launchpad shows) and are handed to both halves
  of the dock as their splitRules setting (tools.js reads them). Indicator settings are the docks' own.
  Settings reach the running dock through plasmashell's scripting (no restart)."""
import configparser
import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
import sys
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

DOCK = "io.github.daydve.fancytasksng"
DOCK_DIR = os.path.join(DATA, "plasma", "plasmoids", DOCK)
RULES = os.path.join(CONF, "orbs", "dock-rules.json")
PINNED = os.path.join(CONF, "orbs", "dock-pinned.json")       # Orb-it's own dock's pinned apps
BACKUPS = os.path.join(C, "backups")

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
    """[{"id", "name", "kind", "key"}] of the apps a launcher shows (first launcher of each id wins).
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
                            "key": app_key(did)})
    out.sort(key=lambda a: a["name"].lower())
    return out


def app_key(did):
    """An app as the dock knows it: org.kde.Kate.desktop -> org.kde.kate."""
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
    """Tell KDE the icons changed (what lines-icons-update does after a change)."""
    cache = os.path.join(HOME, ".cache", "icon-cache.kcache")
    try:
        os.utime(os.path.dirname(THEME_APPS), None)
        os.utime(THEME_APPS, None)
    except OSError:
        pass
    if os.path.exists(cache):
        try:
            os.remove(cache)
        except OSError:
            pass
    for cmd in (["kbuildsycoca6"], ["update-desktop-database", USER_APPS]):
        if shutil.which(cmd[0]):
            _run(cmd, timeout=120)
    if shutil.which("dbus-send"):
        _run(["dbus-send", "--session", "--type=signal", "/KIconLoader", "org.kde.KIconLoader.iconChanged",
              "int32:0"], timeout=10)


def redraw():
    return _run([lines_tool()], timeout=300)


def watcher_on():
    ok, out = _run(["systemctl", "--user", "is-enabled", "lines-icons.path"], timeout=10)
    return out.strip() == "enabled"


def set_watcher(on):
    act = ["enable", "--now"] if on else ["disable", "--now"]
    return _run(["systemctl", "--user", *act, "lines-icons.path", "lines-icons.timer"], timeout=30)


def icon_theme():
    for k in ("kreadconfig6", "kreadconfig5"):
        if shutil.which(k):
            ok, out = _run([k, "--file", "kdeglobals", "--group", "Icons", "--key", "Theme"], timeout=10)
            return out.strip() or "breeze"
    return ""


def set_icon_theme(name):
    for p in ("/usr/libexec/plasma-changeicons", "/usr/lib64/libexec/plasma-changeicons",
              "/usr/lib/libexec/plasma-changeicons", shutil.which("plasma-changeicons") or ""):
        if p and os.access(p, os.X_OK):
            return _run([p, name], timeout=30)
    return _run(["kwriteconfig6", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme", name], timeout=10)


def previous_theme():
    return ini_get("theme", "previous", "") or "breeze"


def install_lines():
    return _run(["bash", os.path.join(C, "lines-icons", "install.sh")], timeout=900)


# ================================================================== the split dock
def _qdbus():
    return next((shutil.which(q) for q in ("qdbus6", "qdbus-qt6", "qdbus") if shutil.which(q)), None)


def plasma(script, timeout=20):
    """Run a script inside plasmashell; what it printed, or None (Plasma or qdbus not there)."""
    q = _qdbus()
    if not q:
        return None
    try:
        r = subprocess.run([q, "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _docks_js(body):
    return ("var out=[]; var ps=panels(); for (var i=0;i<ps.length;i++){ var ws=ps[i].widgets();"
            f" for (var j=0;j<ws.length;j++){{ var w=ws[j]; if (w.type!=='{DOCK}') continue;"
            " w.currentConfigGroup=['General']; " + body + " } }")


def dock_settings(keys):
    """{key: value as text} from the first half of the dock, or None (no dock running)."""
    js = _docks_js("var o={n: 1}; " + "".join(f"o[{json.dumps(k)}]=String(w.readConfig({json.dumps(k)}, ''));"
                                               for k in keys) + " out.push(JSON.stringify(o));") + \
        " print(out.length ? out[0] : 'none');"
    got = plasma(js)
    if not got or got.strip() == "none":
        return None
    try:
        d = json.loads(got.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None
    d.pop("n", None)
    return d


def set_dock_settings(values):
    """Each value to both halves of the dock, live. True if a dock took them."""
    sets = "".join(f"w.writeConfig({json.dumps(k)}, {json.dumps(v)});" for k, v in values.items())
    got = plasma(_docks_js(sets + " w.reloadConfig(); out.push(w.id);") + " print(out.length);")
    try:
        return bool(got) and int((got.strip().splitlines() or ["0"])[0]) > 0
    except ValueError:
        return False


# ------------------------------------------------------------------ hiding: always on screen, or its own auto-hide
HIDING_NAMES = {"autohide": "hides until you point at its edge", "dodgewindows": "hides when a window covers it",
                "windowsgobelow": "stays, and windows can cover it"}


def _dock_panels_js(body):
    return ("var out=[]; var ps=panels(); for (var i=0;i<ps.length;i++){ var p=ps[i]; var ws=p.widgets(); "
            f"var has=false; for (var j=0;j<ws.length;j++) if (ws[j].type=='{DOCK}') has=true; "
            "if (!has) continue; " + body + " }")


def _dock():
    """launchpad-dock/dock.py: Orb-it's own dock, and which of the two is used."""
    here = os.path.join(C, "launchpad-dock")
    if here not in sys.path:
        sys.path.append(here)
    import dock
    return dock


def own_dock():
    """Orb-it's own dock is the one used (else the split dock in a Plasma panel)."""
    try:
        return _dock().kind() == "orbit"
    except Exception:
        return False


def use_own_dock():
    """Switch to Orb-it's dock: your pinned apps, hiding and shortcut come over from the Plasma one the first time;
    its panel stays until you take it away. (ok, what to know)."""
    D = _dock()
    if D.kind() != "orbit":
        got = dock_settings(["launchers"]) or {}
        pins = [app_key(re.sub(r"^(?:applications:|preferred://)", "", x.strip()).split("/")[-1].split("?")[0])
                for x in (got.get("launchers") or "").split(",") if ".desktop" in x]
        try:
            with open(PINNED) as f:
                have = bool(json.load(f))
        except (OSError, ValueError):
            have = False
        if pins and not have:
            _write(PINNED, json.dumps(list(dict.fromkeys(pins)), indent=1) + "\n")
        hid = dock_hiding()
        if hid is not None and "autohide" not in _dock_json():
            D.save(autohide=not hid["always"])
        sc = dock_shortcut()
        if sc and sc.get("shortcut"):
            set_dock_shortcut("")                          # (ours takes it over)
    return D.setup()


def use_plasma_dock():
    """Back to the split dock in a Plasma panel (its panel has to be there: Restore brings one back)."""
    D = _dock()
    D.off()
    D.save(kind="plasma")
    return dock_shortcut() is not None


def remove_plasma_dock():
    """The Plasma panel with the split dock in it taken away, once a backup of the dock and the panels is made.
    (ok, what happened)."""
    ok, out = backup_dock()
    if not ok:
        return False, "The backup didn't work, so the panel is still there.\n" + (out or "")
    got = plasma("var ids=[]; " + _dock_panels_js("ids.push(p.id);") + " for (var k=0;k<ids.length;k++) "
                 "panelById(ids[k]).remove(); print('gone:' + ids.length);")
    if not got or not got.strip().startswith("gone:") or got.strip() == "gone:0":
        return False, "Plasma didn't take the panel away: right-click it, then Enter Edit Mode, then Remove Panel"
    return True, "The old dock's panel is gone (Launchpad → Restore brings it back)"


def _dock_json():
    try:
        with open(os.path.join(CONF, "orbs", "dock.json")) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def dock_hiding():
    """{"always": bool, "mode": the auto-hide it uses when not always on screen}, or None (no dock running).
    While the dock peek holds it up (login, Meta+D) its own mode is the one the peek saved."""
    if own_dock():
        D = _dock()
        return {"always": not D.settings().get("autohide"), "mode": "autohide"} if D.pids() else None
    js = _dock_panels_js(
        'p.currentConfigGroup=["SplitDockPeek"]; var peek=String(p.readConfig("savedHiding","")); '
        'p.currentConfigGroup=["OrbIt"]; var mine=String(p.readConfig("autoHiding","")); '
        "out.push(JSON.stringify({hiding: String(p.hiding), peek: peek, mine: mine}));") + \
        " print(out.length ? out[0] : 'none');"
    got = plasma(js)
    if not got or got.strip().startswith("none"):
        return None
    try:
        d = json.loads(got.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None
    real = d["peek"] if d.get("hiding") == "none" and d.get("peek") else d.get("hiding")
    always = real == "none"
    mode = (d.get("mine") if always else real) or "autohide"
    return {"always": always, "mode": mode if mode in HIDING_NAMES else "autohide"}


LAUNCHERS = ("org.kde.plasma.kickoff", "org.kde.plasma.kicker", "org.kde.plasma.kickerdash")
# the split dock's halves in the panel's order (AppletOrder): the first one carries Launchpad's shortcut, as
# setup-fancy-split-dock.sh gives it (it shows the dock and puts the keyboard on its icons: main.qml's keyboard mode)
_HALVES_JS = ("var ws = p.widgets('" + DOCK + "'); p.currentConfigGroup = ['General']; "
              "var order = String(p.readConfig('AppletOrder', '')).split(';'); "
              "ws.sort(function (a, b) { var ia = order.indexOf(String(a.id)), ib = order.indexOf(String(b.id)); "
              "return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib); }); ")


def dock_shortcut():
    """{"id": the widget id of the dock's first half, "shortcut": "Meta+Space" or ""}: Launchpad's shortcut, which
    shows the dock and puts the keyboard on its icons. None: no split dock, or Plasma can't be asked."""
    if own_dock():
        try:
            return {"id": None, "shortcut": _dock().orbs().shortcut_for("dock")}
        except Exception:
            return None
    got = plasma(_dock_panels_js(_HALVES_JS + "if (ws.length) out.push(JSON.stringify({id: ws[0].id, "
                                 "shortcut: String(ws[0].globalShortcut || '')}));") +
                 " print(out.length ? out[0] : 'none');")
    if not got or got.strip().startswith("none"):
        return None
    try:
        return json.loads(got.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def set_dock_shortcut(text):
    """Launchpad's shortcut ("" for none): on the dock's first half, off the other. What Plasma has on it
    afterwards, or None."""
    if not re.fullmatch(r"[A-Za-z0-9+]*", text):
        return None
    got = plasma(_dock_panels_js(_HALVES_JS + "for (var j = 0; j < ws.length; j++) ws[j].globalShortcut = "
                                 f"(j === 0) ? '{text}' : ''; if (ws.length) "
                                 "out.push(String(ws[0].globalShortcut || ''));") +
                 " print(out.length ? 'set:' + out[0] : 'none');")
    if not got or not got.strip().startswith("set:"):
        return None
    return got.strip().splitlines()[0][4:]


def dock_launcher():
    """{"id", "shortcut"} for the app launcher in the middle of the dock, or None."""
    types = json.dumps(list(LAUNCHERS))
    got = plasma(_dock_panels_js(
        f"var all = p.widgets(); for (var j=0;j<all.length;j++){{ var w=all[j]; if ({types}.indexOf(w.type)<0) "
        "continue; out.push(JSON.stringify({id: w.id, shortcut: String(w.globalShortcut || '')})); }") +
        " print(out.length ? out[0] : 'none');")
    if not got or got.strip().startswith("none"):
        return None
    try:
        return json.loads(got.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def set_dock_always(on):
    """Always on screen (on), or back to the auto-hide it had (kept in the panel's settings). True if it took."""
    if own_dock():
        D = _dock()
        D.save(autohide=not on)
        D.stop()
        return D.start() == "started"
    if on:
        body = ('p.currentConfigGroup=["SplitDockPeek"]; var peek=String(p.readConfig("savedHiding","")); '
                'var real = (String(p.hiding)=="none" && peek) ? peek : String(p.hiding); '
                'p.writeConfig("savedHiding", ""); '           # (a peek holding it now won't hide it again after)
                'p.currentConfigGroup=["OrbIt"]; if (real!="none") p.writeConfig("autoHiding", real); '
                'p.hiding="none"; out.push(p.id);')
    else:
        body = ('p.currentConfigGroup=["OrbIt"]; var m=String(p.readConfig("autoHiding","")) || "autohide"; '
                'p.hiding=m; out.push(p.id);')
    got = plasma(_dock_panels_js(body) + " print(out.length);")
    try:
        return bool(got) and int(got.strip().splitlines()[0]) > 0
    except (ValueError, IndexError):
        return False


def dock_version():
    """(version, has layout rules): the Fancy Tasks NG Plasma uses, and whether it has the split dock's rules."""
    try:
        with open(os.path.join(DOCK_DIR, "metadata.json")) as f:
            v = json.load(f)["KPlugin"]["Version"]
    except (OSError, ValueError, KeyError):
        v = None
    try:
        with open(os.path.join(DOCK_DIR, "contents", "config", "main.xml"), encoding="utf-8") as f:
            rules = "splitRules" in f.read()
    except OSError:
        rules = False
    return v, rules


DEFAULT_RULES = {"sides": {}, "place": "shorter", "kind_sides": {}, "balance": True, "order": "edge",
                 "arranged": {}}                       # (the order you dragged them into, kept by Orb-it's own dock)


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


def rules_for_dock(r, apps=None):
    """What the dock reads (splitRules): the apps' sides by their dock key; with "by kind", every installed
    app's side from its kind."""
    out = {"sides": {app_key(k): v for k, v in r["sides"].items()}, "place": r["place"],
           "balance": r["balance"], "order": r["order"]}
    if r["place"] == "kind":
        apps = apps if apps is not None else installed_apps()
        ks = r.get("kind_sides") or {}
        out["kinds"] = {a["key"]: ks[a["kind"]] for a in apps if ks.get(a["kind"]) in ("L", "R")}
    return out


def push_rules(r=None, apps=None):
    """The rules to both halves of the running dock (Orb-it's own reads them from the file as they change)."""
    if own_dock():
        return True
    r = r or rules()
    return set_dock_settings({"splitRules": json.dumps(rules_for_dock(r, apps), separators=(",", ":"))})


def reload_dock():
    if own_dock():
        D = _dock()
        D.stop()
        return D.start() == "started", "The dock is off the Trajectory map"
    return _run(["bash", os.path.join(C, "fancytasksng-custom-backup", "reload-split-dock")], timeout=120)


def repair_dock():
    return _run(["bash", os.path.join(C, "setup-fancy-split-dock.sh")], timeout=600)


def backup_dock():
    return _run(["bash", os.path.join(C, "fancytasksng-custom-backup", "backup-split-dock")], timeout=300)


def dock_backups():
    """[(path, when)] newest first."""
    out = []
    for p in sorted(glob.glob(os.path.join(BACKUPS, "split-dock-backup-*.tar.gz")), reverse=True):
        m = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})", os.path.basename(p))
        out.append((p, f"{m.group(1)} {m.group(2)}:{m.group(3)}" if m else os.path.basename(p)))
    return out


def restore_dock(path, layout=False):
    import tempfile
    d = tempfile.mkdtemp(prefix="split-dock-restore-")
    ok, out = _run(["tar", "-xzf", path, "-C", d], timeout=120)
    if not ok:
        return ok, out
    return _run(["bash", os.path.join(d, "restore.sh")] + (["--layout"] if layout else []), timeout=900)
