"""The parts of K-space that are more than one line in a settings file (kde_space asks these): wallpaper, colours, fonts,
rules for apps, screens, night light, screen corners, the names of workspaces, the lock and sleep timers, and the
programs that start by themselves. Each is done the way KDE's own settings do it, without opening them.

  PARTS[name].load(ctx)              ([its settings, as in kde_space.ALL], {key: what it is now})
  PARTS[name].save(changes, now)     [what didn't work, in words]; changes and now are {key: value}
  PARTS[name].files(changes)         the files it changes, for the copies kept in your backups"""
import configparser
import copy
import glob
import json
import os
import re
import shutil
import subprocess
import uuid
import zlib
import xml.etree.ElementTree as ET

import kde_space as K
import screens_guard as GUARD

HOME, CONF = K.HOME, K.CONF
DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
DATAS = [DATA] + [d for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
SHELL = "org.kde.plasmashell"


def _s(key, tab, group, name, kind, everyday=False, **kw):
    return {"key": key, "tab": tab, "group": group, "name": name, "kind": kind, "d": None,
            **({"everyday": True} if everyday else {}), **kw}


def _run(cmd, timeout=20):
    """(ok, what it said)."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


_version = []


def version():
    """Plasma's version: (6, 4)."""
    if not _version:
        m = re.search(r"(\d+)\.(\d+)", _run(["kwin_wayland", "--version"], 5)[1]) if shutil.which("kwin_wayland") else None
        _version.append((int(m.group(1)), int(m.group(2))) if m else (6, 0))
    return _version[0]


def _get(cache, file, sect, key, d=None):
    v = K._raw(cache, file, sect, key)
    return d if v is None else v


def _put(file, sect, key, text):
    ok, why = K._write({"file": file, "sect": sect, "k": key}, text)
    if not ok:
        raise OSError(why or "KDE didn't take it")


def _yes(v):
    return str(v).strip().lower() in ("true", "on", "yes", "1")


def _swap(path, text):
    """The whole file, in one go."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    path = os.path.realpath(path)
    tmp = path + ".orbit-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def _hex(rgb, d="#000000ff"):
    """KDE's "r,g,b" (or "#rrggbb") as #rrggbbaa."""
    t = str(rgb).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", t):
        return t.lower() + "ff"
    if re.fullmatch(r"#[0-9a-fA-F]{8}", t):                # (Qt's own order: #aarrggbb)
        return ("#" + t[3:] + t[1:3]).lower()
    p = [x for x in re.split(r"[,\s]+", t) if x]
    try:
        p = [max(0, min(255, int(float(x)))) for x in p]
    except ValueError:
        return d
    if len(p) not in (3, 4):
        return d
    return "#" + "".join(f"{x:02x}" for x in (p + [255])[:4])


def _rgb(h):
    return ",".join(str(int(h[i:i + 2], 16)) for i in (1, 3, 5))


def _file(url):
    """A file:// address as a path (a path stays one)."""
    from gi.repository import GLib
    url = (url or "").split("#")[0] if str(url).startswith("file:") else url or ""
    if url.startswith("file:"):
        try:
            return GLib.filename_from_uri(url)[0]
        except GLib.Error:
            return re.sub(r"^file://", "", url)
    return url


def _url(path):
    from gi.repository import GLib
    return GLib.filename_to_uri(path, None) if path.startswith("/") else path


# ================================================================== wallpaper
PLUGINS = {"picture": "org.kde.image", "slides": "org.kde.slideshow", "colour": "org.kde.color"}
KINDS = {v: k for k, v in PLUGINS.items()}
WALL_READ = """
const o = [];
for (const d of desktops()) {
    if (d.screen < 0) continue;
    const e = {screen: d.screen, plugin: String(d.wallpaperPlugin)};
    const at = screenGeometry(d.screen);
    e.x = at.x; e.y = at.y;
    const get = (p, k, x) => { d.currentConfigGroup = ["Wallpaper", p, "General"]; const v = d.readConfig(k, x); return v === undefined ? x : v; };
    e.Image = String(get("org.kde.image", "Image", ""));
    e.FillMode = String(get(e.plugin === "org.kde.slideshow" ? e.plugin : "org.kde.image", "FillMode", "2"));
    e.SlidePaths = get("org.kde.slideshow", "SlidePaths", []);
    e.SlideInterval = String(get("org.kde.slideshow", "SlideInterval", "900"));
    e.SlideshowMode = String(get("org.kde.slideshow", "SlideshowMode", "0"));
    e.Color = String(get(e.plugin === "org.kde.color" ? e.plugin : "org.kde.image", "Color", ""));
    o.push(e);
}
print(JSON.stringify(o));
"""
WALL_WRITE = """
const want = %s;
for (const d of desktops()) {
    const w = want[String(d.screen)] || want["all"];
    if (!w) continue;
    if (w.plugin && String(d.wallpaperPlugin) !== w.plugin) d.wallpaperPlugin = w.plugin;
    for (const p in w.write) {
        d.currentConfigGroup = ["Wallpaper", p, "General"];
        for (const k in w.write[p]) d.writeConfig(k, w.write[p][k]);
    }
    if (d.reloadConfig) d.reloadConfig();
}
print("done");
"""


def _script(js):
    return K._call("/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "(s)", (js,), "(s)", SHELL)[0]


class Wallpaper:
    FIELDS = ("kind", "picture", "fit", "folder", "every", "order", "colour")

    def files(self, changes):
        return ["plasma-org.kde.plasma.desktop-appletsrc"]

    def load(self, ctx):
        try:
            got = json.loads(_script(WALL_READ))
        except Exception:
            return [], {}
        got = [w for i, w in enumerate(got) if w["screen"] not in [x["screen"] for x in got[:i]]]
        if not got:
            return [], {}
        got.sort(key=lambda w: w["screen"])

        def values(w):
            paths = w.get("SlidePaths")
            paths = paths if isinstance(paths, list) else [p for p in str(paths or "").split(",") if p]
            kind = KINDS.get(w["plugin"], w["plugin"])
            return {"kind": kind, "picture": _file(w.get("Image")), "fit": int(float(w.get("FillMode") or 2)),
                    "folder": next((_file(p) for p in paths if not p.startswith("preferred:")), ""),
                    "every": max(1, round(int(float(w.get("SlideInterval") or 900)) / 60)), "order": int(float(w.get("SlideshowMode") or 0)),
                    "colour": _hex(w.get("Color") or ("#1d99f3" if kind == "colour" else "#000000"))}
        each = [values(w) for w in got]
        outs = {(o["pos"]["x"], o["pos"]["y"]): o["name"] for o in ctx.get("screens") or [] if o.get("enabled")}
        specs, v = [], {}
        many = len(got) > 1
        if many:
            specs.append(_s("wallpaper/same", "look", "Wallpaper", "Same on every screen", "Bool", True))
            v["wallpaper/same"] = all(e == each[0] for e in each) and K.remembered("wallpaper_apart") is not True
        for at, group, e in [("all", "Wallpaper", each[0])] + ([(str(w["screen"]), "Wallpaper on " + outs.get((w["x"], w["y"]), f"screen {w['screen'] + 1}"), e)
                                                                for w, e in zip(got, each)] if many else []):
            kinds = [["A picture", "picture"], ["A slideshow", "slides"], ["One colour", "colour"]]
            if e["kind"] not in PLUGINS:
                kinds.append([e["kind"].split(".")[-1].capitalize(), e["kind"]])        # (one you installed: it's left as it is)
            for f, name, kind, kw in (
                    ("kind", "Show", "String", {"options": kinds}), ("picture", "Picture", "Picture", {}),
                    ("folder", "Pictures from", "Folder", {}), ("every", "Change every", "Int", {"min": 1, "max": 1440, "unit": "min"}),
                    ("order", "Order", "Int", {"options": [["Any order", 0], ["By name", 1], ["By name, backwards", 2], ["Oldest first", 3], ["Newest first", 4]]}),
                    ("fit", "Fit", "Int", {"options": [["Fill, cut to fit", 2], ["Whole picture", 1], ["Stretch", 0], ["Centred", 6], ["Tiled", 3]]}),
                    ("colour", "Colour", "Color", {"opaque": True})):
                specs.append(_s(f"wallpaper/{at}/{f}", "look", group, name, kind, True, **kw))
                v[f"wallpaper/{at}/{f}"] = e[f]
        return specs, v

    def hidden(self, key, value):
        p = key.split("/")
        if len(p) < 3:
            return False
        if bool(value("wallpaper/same") in (True, None)) != (p[1] == "all"):
            return True
        kind = value(f"wallpaper/{p[1]}/kind")
        on = {"kind": True, "picture": kind == "picture", "folder": kind == "slides", "every": kind == "slides", "order": kind == "slides",
              "fit": kind in ("picture", "slides"),
              "colour": kind == "colour" or kind in ("picture", "slides") and value(f"wallpaper/{p[1]}/fit") in (1, 6)}
        return not on[p[2]]

    def save(self, changes, now):
        def value(k):
            return changes.get(k, now.get(k))
        same = value("wallpaper/same") is not False
        if "wallpaper/same" in changes:
            K.remember("wallpaper_apart", not same)
        ats = {"all"} if same else {k.split("/")[1] for k in changes if k.count("/") == 2} - {"all"}
        want = {}
        for at in ats:
            e = {f: value(f"wallpaper/{at}/{f}") for f in self.FIELDS}
            new = {f for f in self.FIELDS if f"wallpaper/{at}/{f}" in changes} | (set(self.FIELDS) if changes.get("wallpaper/same") else set())
            if not new:
                continue
            w, kind = {}, e["kind"]
            if kind == "picture":
                if {"picture", "kind"} & new and e["picture"]:
                    if e["picture"].startswith("/") and not os.path.exists(e["picture"]):
                        return [f"the wallpaper ({os.path.basename(e['picture'])} isn't there any more)"]
                    w["Image"] = _url(e["picture"])
            elif kind == "slides":
                if e["folder"]:
                    w["SlidePaths"] = [e["folder"]]
                w["SlideInterval"], w["SlideshowMode"] = int(e["every"]) * 60, e["order"]
            if kind in ("picture", "slides"):
                w["FillMode"] = e["fit"]
            if kind == "colour" or kind in PLUGINS and "colour" in new:
                w["Color"] = _rgb(e["colour"])
            want[at] = {"plugin": PLUGINS.get(kind, kind), "write": {PLUGINS[kind]: w} if kind in PLUGINS else {}}
        if not want:
            return []
        try:
            _script(WALL_WRITE % json.dumps(want))
        except Exception as e:
            return ["the wallpaper (" + (re.sub(r"^.*?: ", "", str(e)) or "Plasma didn't answer")[:120] + ")"]
        return []


def pictures(near=""):
    """[(name, picture to show, what to set)]: the wallpapers installed, and the pictures beside the one in use."""
    out = []
    for d in DATAS:
        for p in sorted(glob.glob(os.path.join(d, "wallpapers", "*"))):
            if os.path.isdir(p):
                pic = package_picture(p)
                if pic:
                    out.append((os.path.basename(p), pic, p.rstrip("/") + "/"))
            elif p.lower().endswith(IMAGES):
                out.append((os.path.splitext(os.path.basename(p))[0], p, p))
    folder = os.path.dirname(near) if near and os.path.isfile(near) else os.path.join(HOME, "Pictures", "Wallpapers")
    mine = [p for p in sorted(glob.glob(os.path.join(glob.escape(folder), "*"))) if p.lower().endswith(IMAGES)]
    seen = {os.path.realpath(o[1]) for o in out}
    return [(os.path.splitext(os.path.basename(p))[0], p, p) for p in mine[:60] if os.path.realpath(p) not in seen] + out[:60]


IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".bmp", ".svg")


def package_picture(p):
    """What a wallpaper package looks like: its small picture, or the first of its own."""
    if not os.path.isdir(p):
        return p if os.path.isfile(p) else ""
    for g in ("contents/screenshot.*", "contents/images/1920x1080.*", "contents/images/*", "contents/images_dark/*"):
        got = sorted(x for x in glob.glob(os.path.join(glob.escape(p), g)) if x.lower().endswith(IMAGES))
        if got:
            return got[0]
    return ""


# ================================================================== colours
def schemes():
    """[[name, id]] of the colour schemes installed."""
    out = {}
    for d in DATAS:
        for p in glob.glob(os.path.join(d, "color-schemes", "*.colors")):
            i = os.path.basename(p)[:-7]
            if i not in out:
                out[i] = K._parse(p).get("General", {}).get("Name") or i
    return sorted(([n, i] for i, n in out.items()), key=lambda x: x[0].lower())


class Colours:
    """after_sync: called (in the page's own time) once Keep KDE in sync was turned on or off here."""
    after_sync = None

    def files(self, changes):
        return ["kdeglobals"]

    def load(self, ctx):
        if not shutil.which("plasma-apply-colorscheme"):
            return [], {}
        import kde_push as KP
        g = lambda k, d="": _get(ctx["cache"], "kdeglobals", "General", k, d)
        have = [s for s in schemes() if s[1] not in KP.NAMES]
        accent = g("AccentColor")
        wall = _yes(g("accentColorFromWallpaper") or g("AccentColorFromWallpaper"))
        specs = [_s("colours/sync", "look", "Colours", "Take the orbs' style", "Bool", True, sub="The same as Keep KDE in sync, on Universe-all"),
                 _s("colours/scheme", "look", "Colours", "Colour scheme", "String", True, options=have),
                 _s("colours/accent", "look", "Colours", "Accent", "String", True,
                    options=[["The scheme's own", "scheme"], ["From the wallpaper", "wallpaper"], ["My own", "own"]]),
                 _s("colours/own", "look", "Colours", "Accent colour", "Color", True, opaque=True)]
        now = g("ColorScheme", "BreezeLight")
        on = KP.is_on()
        if on:                                            # (what it was before the orbs' style, to go back to)
            now = (KP.state().get("before") or {}).get("scheme") or "BreezeDark"
        return specs, {"colours/sync": on, "colours/scheme": now, "colours/accent": "wallpaper" if wall and not on else "own" if accent and not on else "scheme",
                       "colours/own": _hex(accent, "#3daee9ff") if accent else _hex(g("LastUsedCustomAccentColor"), "#3daee9ff")}

    def hidden(self, key, value):
        if key == "colours/sync":
            return False
        return bool(value("colours/sync")) or key == "colours/own" and value("colours/accent") != "own"

    def save(self, changes, now):
        import kde_push as KP

        def value(k):
            return changes.get(k, now.get(k))
        bad = []
        if changes.get("colours/sync") is False and KP.is_on():
            ok, why = KP.turn_off()
            try:
                import app_themes
                app_themes.restore()
            except Exception:
                pass
            if not ok:
                bad.append(why)
            self._synced(False)
        elif changes.get("colours/sync"):
            self._synced(True)
            return bad
        if value("colours/sync") or not {"colours/scheme", "colours/accent", "colours/own"} & set(changes):
            return bad
        cur = K._parse(os.path.join(CONF, "kdeglobals")).get("General", {}).get("ColorScheme")
        scheme, accent = changes.get("colours/scheme") or cur or "BreezeLight", value("colours/accent")
        try:
            if accent == "scheme":
                _put("kdeglobals", "General", "AccentColor", None)
                _put("kdeglobals", "General", "accentColorFromWallpaper", "false")
            if cur == scheme or cur is None and scheme == "BreezeLight":        # (KDE won't put on the one it has: it forgets it first)
                _put("kdeglobals", "General", "ColorScheme", "OrbitNone")
            ok, why = _run(["plasma-apply-colorscheme", scheme], 30)
            if not ok:
                _put("kdeglobals", "General", "ColorScheme", cur)
                return bad + [f"the colour scheme ({why.splitlines()[-1][:120] if why else 'no reason given'})"]
            colour = value("colours/own")
            if accent == "wallpaper":
                c = K._call("/PlasmaShell", "org.kde.PlasmaShell", "color", None, (), "(u)", SHELL)[0]
                colour = f"#{c & 0xffffff:06x}"
            if accent != "scheme":
                ok, why = _run(["plasma-apply-colorscheme", "--accent-color", colour[:7]], 30)
                if not ok:
                    bad.append("the accent colour")
                if accent == "wallpaper":
                    _put("kdeglobals", "General", "accentColorFromWallpaper", "true")
        except Exception as e:
            bad.append(f"the colours ({str(e)[:120]})")
        return bad

    def _synced(self, on):
        if self.after_sync:
            from gi.repository import GLib
            GLib.idle_add(lambda: (self.after_sync(on), False)[1])


# ================================================================== fonts
FONTS = [("font", "Most text", "General", "Noto Sans", 10), ("fixed", "Fixed width", "General", "Hack", 10),
         ("smallestReadableFont", "Small", "General", "Noto Sans", 8), ("toolBarFont", "Toolbars", "General", "Noto Sans", 10),
         ("menuFont", "Menus", "General", "Noto Sans", 10), ("activeFont", "Window titles", "WM", "Noto Sans", 10)]


def font_parts(t):
    """KDE's (Qt's) words for a font: (family, size, weight 100–900, italic)."""
    p = t.split(",")
    try:
        w = int(p[4])
        if len(p) < 16:                                    # (Qt 5 counted 0–99)
            w = {0: 100, 12: 200, 25: 300, 50: 400, 57: 500, 63: 600, 75: 700, 81: 800, 87: 900}.get(w, 400)
        return p[0], float(p[1]), max(100, min(900, w)), p[5] not in ("0", "")
    except (IndexError, ValueError):
        return p[0] or "Noto Sans", 10.0, 400, False


def font_text(family, size, weight=400, italic=False):
    return f"{family},{size:g},-1,5,{weight},{int(italic)},0,0,0,0,0,0,0,0,0,1"


FC = os.path.join(CONF, "fontconfig", "fonts.conf")
HINTS = [["None", "hintnone"], ["Slight", "hintslight"], ["Medium", "hintmedium"], ["Full", "hintfull"]]
SUBPIXEL = [["Off", "none"], ["RGB", "rgb"], ["BGR", "bgr"], ["Upright RGB", "vrgb"], ["Upright BGR", "vbgr"]]


class Fonts:
    def files(self, changes):
        return ["kdeglobals"] + (["fontconfig/fonts.conf"] if any(k.startswith("fonts/aa") for k in changes) else [])

    def load(self, ctx):
        specs, v = [], {}
        for k, name, sect, fam, size in FONTS:
            specs.append(_s(f"fonts/{k}", "look", "Fonts", name, "Font", True, **({"fixed": True} if k == "fixed" else {})))
            v[f"fonts/{k}"] = _get(ctx["cache"], "kdeglobals", sect, k) or font_text(fam, size)
        g = lambda k, d: _get(ctx["cache"], "kdeglobals", "General", k, d) or d
        specs += [_s("fonts/aa/smooth", "look", "Fonts", "Smooth edges", "Bool", restart=True),
                  _s("fonts/aa/hint", "look", "Fonts", "Sharpen to the pixels", "String", options=HINTS, restart=True),
                  _s("fonts/aa/sub", "look", "Fonts", "Use the screen's colour stripes", "String", options=SUBPIXEL, restart=True)]
        v.update({"fonts/aa/smooth": _yes(g("XftAntialias", "true")), "fonts/aa/hint": g("XftHintStyle", "hintslight"), "fonts/aa/sub": g("XftSubPixel", "rgb")})
        return specs, v

    def save(self, changes, now):
        try:
            for k, _name, sect, _f, _z in FONTS:
                if f"fonts/{k}" in changes:
                    _put("kdeglobals", sect, k, changes[f"fonts/{k}"])
            aa = {k: v for k, v in changes.items() if k.startswith("fonts/aa/")}
            if aa:
                self._smoothing(aa)
        except Exception as e:
            return [f"the fonts ({str(e)[:120]})"]
        from gi.repository import GLib
        for path, iface, sig, args in (("/KDEPlatformTheme", "org.kde.KDEPlatformTheme", "refreshFonts", None),
                                       ("/KGlobalSettings", "org.kde.KGlobalSettings", "notifyChange", GLib.Variant("(ii)", (1, 0)))):
            try:
                K._bus().emit_signal(None, path, iface, sig, args)
            except Exception:
                pass
        return []

    def _smoothing(self, aa):
        """Both in KDE's settings and in fontconfig, which is what apps draw their letters by."""
        sets = {}
        if "fonts/aa/smooth" in aa:
            on = bool(aa["fonts/aa/smooth"])
            _put("kdeglobals", "General", "XftAntialias", "true" if on else "false")
            sets["antialias"] = ("bool", "true" if on else "false")
        if "fonts/aa/hint" in aa:
            h = aa["fonts/aa/hint"]
            _put("kdeglobals", "General", "XftHintStyle", h)
            sets["hintstyle"] = ("const", h)
            sets["hinting"] = ("bool", "false" if h == "hintnone" else "true")
        if "fonts/aa/sub" in aa:
            _put("kdeglobals", "General", "XftSubPixel", aa["fonts/aa/sub"])
            sets["rgba"] = ("const", aa["fonts/aa/sub"])
        root = ET.Element("fontconfig")
        if os.path.exists(FC):
            root = ET.parse(FC, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))).getroot()
        for name, (tag, val) in sets.items():
            found = None
            for m in root.iter("match"):
                if m.get("target") == "font" and not m.findall("test"):
                    found = next((e for e in m.findall("edit") if e.get("name") == name), None)
                    if found is not None:
                        break
            if found is None:
                m = ET.SubElement(root, "match", {"target": "font"})
                found = ET.SubElement(m, "edit", {"mode": "assign", "name": name})
            for ch in list(found):
                found.remove(ch)
            ET.SubElement(found, tag).text = val
        if hasattr(ET, "indent"):
            ET.indent(root, " ")
        _swap(FC, '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n' + ET.tostring(root, encoding="unicode") + "\n")


# ================================================================== rules for apps
RULES = os.path.join(CONF, "kwinrulesrc")
# what KWin calls it, its name, its kind, whether it can also be only when the window opens, more
RULE_SETS = [
    ("above", "Stay on top", "Bool", True, {}), ("below", "Stay underneath", "Bool", True, {}),
    ("desktops", "Workspace", "Desk", True, {}), ("screen", "Screen", "Screen", True, {}),
    ("position", "Position", "Point", True, {"words": "across, down"}), ("size", "Size", "Point", True, {"words": "wide, high"}),
    ("maximized", "Maximized", "Bool", True, {}), ("fullscreen", "Full screen", "Bool", True, {}), ("minimize", "Minimized", "Bool", True, {}),
    ("noborder", "No title bar", "Bool", True, {}),
    ("opacityactive", "Solid while in use", "Int", False, {"min": 10, "max": 100, "unit": "%"}),
    ("opacityinactive", "Solid when not in use", "Int", False, {"min": 10, "max": 100, "unit": "%"}),
    ("skiptaskbar", "Left out of the taskbar", "Bool", True, {}), ("skipswitcher", "Left out of Alt+Tab", "Bool", True, {}),
    ("skippager", "Left out of the pager", "Bool", True, {}),
    ("fsplevel", "Keep it from taking focus", "Int", False, {"options": [["Never", 0], ["A little", 1], ["Usually", 2], ["Mostly", 3], ["Always", 4]]}),
    ("fpplevel", "Keep others from taking its focus", "Int", False, {"options": [["Never", 0], ["A little", 1], ["Usually", 2], ["Mostly", 3], ["Always", 4]]}),
    ("acceptfocus", "Can have the keyboard", "Bool", False, {}), ("closeable", "Can be closed", "Bool", False, {}),
    ("minsize", "Smallest size", "Point", False, {"words": "wide, high"}), ("maxsize", "Largest size", "Point", False, {"words": "wide, high"}),
    ("ignoregeometry", "Ignore the place it asks for", "Bool", True, {}),
    ("disableglobalshortcuts", "Gets every shortcut itself", "Bool", False, {}),
    ("adaptivesync", "Variable refresh", "Bool", False, {}), ("tearing", "Allow tearing", "Bool", False, {}),
    ("excludefromcapture", "Left out of screenshots and recordings", "Bool", True, {}),
    ("decocolor", "Title bar colours", "Scheme", False, {}),
]
RULE = {r[0]: r for r in RULE_SETS}
SINCE = {"excludefromcapture": (6, 7)}
FORCE, APPLY, REMEMBER = 2, 3, 4                          # KWin's: always; when it opens; as you last left it
FIRST = {"Bool": True, "Int": 80, "Point": "0,0", "Desk": "", "Screen": 0, "Scheme": "BreezeDark"}


def _esc(t):
    t = str(t).replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
    return "\\s" + t[1:] if t[:1] == " " else t


def _unesc(t):
    return re.sub(r"\\(.)", lambda m: {"s": " ", "n": "\n", "t": "\t", "\\": "\\"}.get(m.group(1), m.group(0)), t)


class Rules:
    """Your rules, in order. One is {"id", "name", "on", "app", "how", "title", "thow", "set": {what: [value, when]}}; what
    it holds that isn't shown here is kept as it was."""

    def files(self, changes):
        return ["kwinrulesrc"]

    def load(self, ctx):
        d = K._parse(RULES)
        gen = d.pop("General", {})
        order = [x for x in (gen.get("rules") or gen.get("Order") or "").split(",") if x]
        ids = [g for g in d if not g.startswith("$")]
        # (an order in "rules" is the older way, where a group that isn't in it doesn't count)
        order = [x for x in order if x in ids] + ([] if gen.get("rules") else [x for x in ids if x not in order])
        ctx["rules"] = d
        v = [self._read(i, d[i]) for i in order]
        return [_s("rules/all", "rules", "Rules for apps", "Rules for apps", "Rules", True, wide=True, desks=ctx.get("desks") or [],
                   screens=[o["name"] for o in ctx.get("screens") or []], schemes=schemes(), can_off=version() >= (6, 3),
                   sets=[r[0] for r in RULE_SETS if version() >= SINCE.get(r[0], (0, 0))])], {"rules/all": v}

    def _read(self, i, g):
        num = lambda k, d=0: int(float(g.get(k) or d)) if re.fullmatch(r"-?[\d.]+", g.get(k) or str(d)) else d
        got = {}
        for k, _n, kind, _open, _kw in RULE_SETS:
            if k == "maximized":
                when = num("maximizevertrule")
                if when and when == num("maximizehorizrule"):
                    got[k] = [_yes(g.get("maximizevert", "")) and _yes(g.get("maximizehoriz", "")), when]
                continue
            when = num(k + "rule")
            raw = g.get(k)
            if k == "noborder" and num("decorationpolicyrule"):
                if g.get("decorationpolicy") not in ("none", "server"):
                    continue                               # (kept as it is)
                when, raw = num("decorationpolicyrule"), str(g.get("decorationpolicy") == "none")
            if not when:
                continue
            if kind == "Bool":
                got[k] = [_yes(raw or "") if raw is not None else k in ("adaptivesync", "tearing"), when]
            elif kind in ("Int", "Screen"):
                got[k] = [num(k, 100 if k.startswith("opacity") else 0), when]
            else:
                got[k] = [_unesc(raw or ""), when]
        return {"id": i, "name": _unesc(g.get("Description") or g.get("description") or g.get("wmclass") or "Rule"),
                "on": _yes(g.get("Enabled", "true")), "app": _unesc(g.get("wmclass", "")), "how": num("wmclassmatch"),
                "title": _unesc(g.get("title", "")), "thow": num("titlematch"), "set": got, "more": self._more(g)}

    def _more(self, g):
        """How many settings it holds that aren't shown here."""
        n = 0
        for k, v in g.items():
            b = k[:-4]
            if k.endswith("rule") and v not in ("0", "") and b not in RULE and b not in ("maximizevert", "maximizehoriz") and \
                    not (b == "decorationpolicy" and g.get("decorationpolicy") in ("none", "server")):
                n += 1
        return n

    def _write(self, r, g):
        """The rule's own lines: g is what they were."""
        g = dict(g)
        for k in ("description", "Description"):
            g.pop(k, None)
        g["Description"] = _esc(r["name"] or r["app"] or "Rule")
        g.pop("Enabled", None)
        if not r["on"]:
            g["Enabled"] = "false"
        for val, how, k in ((r["app"], r["how"], "wmclass"), (r["title"], r["thow"], "title")):
            g[k], g[k + "match"] = _esc(val), str(how if val else 0)
            if not val:
                g.pop(k), g.pop(k + "match")
        if r["app"] and g.get("wmclasscomplete") == "true" and " " not in r["app"]:
            g.pop("wmclasscomplete")
        was = self._read("", g)["set"]
        for k, _n, kind, _open, _kw in RULE_SETS:
            if k in r["set"] and r["set"][k] == was.get(k):
                continue
            keys = ("maximizevert", "maximizehoriz") if k == "maximized" else (k,)
            if k == "noborder" and k in was:
                g.pop("decorationpolicy", None), g.pop("decorationpolicyrule", None)
            if k not in r["set"]:
                if k in was:
                    for x in keys:
                        g.pop(x, None), g.pop(x + "rule", None)
                continue
            v, when = r["set"][k]
            for x in keys:
                g[x], g[x + "rule"] = ("true" if v else "false") if kind == "Bool" else _esc(v), str(when)
        return g

    def save(self, changes, now):
        want = changes["rules/all"]
        d = K._parse(RULES)
        gen = d.get("General", {})
        out, ids = [], []
        for r in want:
            i = r["id"] or str(uuid.uuid4())
            ids.append(i)
            out += [f"[{i}]"] + [f"{k}={v}" for k, v in self._write(r, d.get(i, {})).items()] + [""]
        gen = {k: v for k, v in gen.items() if k not in ("count", "rules", "Order")}
        if ids:                                            # (rules and count: older KWins; newer ones take them over as Order)
            gen.update({"Order": ",".join(ids), "count": str(len(ids)), "rules": ",".join(ids)})
        meta = [x for g, kv in d.items() if g.startswith("$") for x in [f"[{g}]"] + [f"{k}={v}" for k, v in kv.items()] + [""]]
        text = "\n".join(meta + (["[General]"] + [f"{k}={v}" for k, v in gen.items()] + [""] if gen else []) + out)
        try:
            _swap(RULES, text)
        except OSError as e:
            return [f"the rules for apps ({e.strerror})"]
        try:
            K._call("/KWin", "org.kde.KWin", "reconfigure")
        except Exception:
            return ["the rules for apps right away (KWin didn't answer: they start at your next login)"]
        return []


def point_at():
    """Waits for you to click a window: what KWin says of it, or None if you pressed Esc."""
    from gi.repository import Gio, GLib
    try:
        r = K._bus().call_sync(K.KWIN, "/KWin", "org.kde.KWin", "queryWindowInfo", None, GLib.VariantType("(a{sv})"),
                               Gio.DBusCallFlags.NONE, 90000, None)
        return r.unpack()[0]
    except GLib.Error as e:
        if "cancel" in str(e).lower():
            return None
        raise


# ================================================================== screens
ROT = {1: "none", 2: "left", 4: "inverted", 8: "right", 16: "flipped", 32: "flipped90", 64: "flipped180", 128: "flipped270"}
VRR = {0: "never", 1: "always", 2: "automatic"}
RANGE = {0: "automatic", 1: "full", 2: "limited"}


def doctor():
    """The screens, as KDE's own tool lists them; None if it can't."""
    if not shutil.which("kscreen-doctor"):
        return None
    ok, out = _run(["kscreen-doctor", "-j"], 10)
    try:
        return [o for o in json.loads(out[out.index("{"):])["outputs"] if o.get("connected", True)]
    except (ValueError, KeyError, TypeError):
        return None


def span(s, scr):
    """A screen's size on the desktop, turned and scaled."""
    m = next((m for m in s["modes"] if m["id"] == scr["mode"]), None) or {"w": 1920, "h": 1080}
    w, h = (m["h"], m["w"]) if scr["turn"] in ("left", "right", "flipped90", "flipped270") else (m["w"], m["h"])
    return round(w / scr["scale"]), round(h / scr["scale"])


def _touch(a, b):
    """Two places (x, y, w, h) side by side, with a stretch in common for the pointer to cross."""
    x = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    y = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return x == 0 and y > 0 or y == 0 and x > 0


def _over(a, b):
    return min(a[0] + a[2], b[0] + b[2]) > max(a[0], b[0]) and min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1])


def settle(at, name, others=None):
    """Where screen name goes, near where it was dropped: beside another one, over none. at: {name: (x, y, w, h)}."""
    x, y, w, h = at[name]
    rest = [at[o] for o in (others or at) if o != name]
    if not rest:
        return 0, 0
    best = None
    for ox, oy, ow, oh in rest:
        ways = []
        for nx in (ox - w, ox + ow):
            lo, hi = oy - h + min(h, oh) // 4 + 1, oy + oh - min(h, oh) // 4 - 1
            ys = {max(lo, min(hi, y))} | {v for v in (oy, oy + oh - h, oy + (oh - h) // 2) if abs(v - y) < 90}
            ways += [(nx, ny, 0 if ny in (oy, oy + oh - h) else 1) for ny in ys]
        for ny in (oy - h, oy + oh):
            lo, hi = ox - w + min(w, ow) // 4 + 1, ox + ow - min(w, ow) // 4 - 1
            xs = {max(lo, min(hi, x))} | {v for v in (ox, ox + ow - w, ox + (ow - w) // 2) if abs(v - x) < 90}
            ways += [(nx, ny, 0 if nx in (ox, ox + ow - w) else 1) for nx in xs]
        for nx, ny, odd in ways:
            if any(_over((nx, ny, w, h), r) for r in rest):
                continue
            far = abs(nx - x) + abs(ny - y) + odd * 90
            if best is None or far < best[0]:
                best = (far, nx, ny)
    return (best[1], best[2]) if best else (max(r[0] + r[2] for r in rest), rest[0][1])


def tidy(at, first=None):
    """Every screen touching the rest and over none, the corner of it all at 0, 0. first: the one that stays put."""
    names = [n for n in ([first] if first in at else []) + [n for n in at if n != first]]
    at, put = dict(at), []
    while len(put) < len(names):
        left = [n for n in names if n not in put]
        n = next((n for n in left if not put or any(_touch(at[n], at[p]) for p in put) and not any(_over(at[n], at[p]) for p in put)), None)
        if n is None:
            n = min(left, key=lambda n: min(abs(at[n][0] - at[p][0]) + abs(at[n][1] - at[p][1]) for p in put))
            at[n] = (*settle({**{p: at[p] for p in put}, n: at[n]}, n), *at[n][2:])
        put.append(n)
    if at:
        dx, dy = min(a[0] for a in at.values()), min(a[1] for a in at.values())
        at = {n: (a[0] - dx, a[1] - dy, a[2], a[3]) for n, a in at.items()}
    return at


class Screens:
    def files(self, changes):
        return ["kwinoutputconfig.json"]

    def load(self, ctx):
        outs = ctx.get("screens")
        if not outs:
            return [], {}
        about, v = {}, {}
        byid = {o["id"]: o["name"] for o in outs}
        for o in outs:
            modes = [{"id": str(m["id"]), "w": m["size"]["width"], "h": m["size"]["height"], "hz": round(float(m["refreshRate"]), 2)} for m in o["modes"]]
            has = {"vrr": "vrrPolicy" in o, "hdr": "hdr" in o, "wide": "wcg" in o, "range": "rgbRange" in o, "off": "enabled" in o}
            mm = o.get("sizeMM") or {}
            inch = (mm.get("width", 0) ** 2 + mm.get("height", 0) ** 2) ** 0.5 / 25.4
            about[o["name"]] = {"modes": modes, "has": has, "inches": round(inch), "best": [str(x) for x in o.get("preferredModes") or []]}
            v[o["name"]] = {"on": o.get("enabled", True), "mode": str(o.get("currentModeId") or (modes[0]["id"] if modes else "")),
                            "scale": round(float(o.get("scale") or 1), 4), "turn": ROT.get(o.get("rotation"), "none"),
                            "x": o["pos"]["x"], "y": o["pos"]["y"], "main": o.get("priority") == 1, "like": byid.get(o.get("replicationSource") or -1, ""),
                            **({"vrr": VRR.get(o["vrrPolicy"], "automatic")} if has["vrr"] else {}), **({"hdr": bool(o["hdr"]), "sdr": int(o.get("sdr-brightness") or 200)} if has["hdr"] else {}),
                            **({"wide": bool(o["wcg"])} if has["wide"] else {}), **({"range": RANGE.get(o["rgbRange"], "automatic")} if has["range"] else {})}
        return [_s("screens/all", "screens", "Your screens", "Your screens", "Screens", True, wide=True, about=about,
                   sub="Arrangement, resolution, refresh rate, scale, HDR")], {"screens/all": v}

    def save(self, changes, now):
        want, was = changes["screens/all"], now["screens/all"]
        GUARD.start(["kscreen-doctor", *self._args(was, want)])    # (if Orb-it goes before anyone says they're fine)
        why = self.apply(want, was)
        if why:
            GUARD.done()
        return [f"the screens ({why})"] if why else []

    def apply(self, want, was):
        """None, or why KDE didn't take it."""
        if not any(s["on"] for s in want.values()):
            return "one has to stay on"
        ok, out = _run(["kscreen-doctor", *self._args(want, was)], 20)
        if not ok or "failed" in out.lower() or "unable to parse" in out.lower() or "not found" in out.lower():
            return (out.splitlines()[-1][:160] if out else "no reason given")
        return None

    def _args(self, want, was):
        """What kscreen-doctor is told."""
        args, off = [], []
        prio = sorted((n for n in want if want[n]["on"]), key=lambda n: (not want[n]["main"], n))
        for n, s in want.items():
            o, a = was.get(n) or {}, f"output.{n}."
            if not s["on"]:
                if o.get("on", True):
                    off.append(a + "disable")
                continue
            fresh = not o.get("on")
            if fresh:
                args.append(a + "enable")
            for k, words in (("mode", "mode"), ("scale", "scale"), ("turn", "rotation"), ("vrr", "vrrpolicy"), ("range", "rgbrange"), ("sdr", "sdr-brightness")):
                if k in s and (fresh or s[k] != o.get(k)):
                    args.append(f"{a}{words}.{s[k]:g}" if k == "scale" else f"{a}{words}.{s[k]}")
            for k, words in (("hdr", "hdr"), ("wide", "wcg")):
                if k in s and s[k] != o.get(k):
                    args.append(f"{a}{words}." + ("enable" if s[k] else "disable"))
            if s["like"] != o.get("like", ""):
                args.append(a + "mirror." + (s["like"] or "none"))
            args += [f"{a}position.{s['x']},{s['y']}", f"{a}priority.{prio.index(n) + 1}"]
        return args + off


# ================================================================== night light
class Night:
    """Plasma 6.5 and newer keep the times in knighttimerc, for the whole desktop; older ones in kwinrc, with night light."""

    def files(self, changes):
        return ["kwinrc", "knighttimerc"]

    def _new(self):
        return version() >= (6, 5)

    def load(self, ctx):
        c = ctx["cache"]
        n = lambda k, d: _get(c, "kwinrc", "NightColor", k, d)
        mode = n("Mode", "DarkLight" if self._new() else "Automatic")
        if self._new():
            t = lambda k, d: _get(c, "knighttimerc", "Times", k, d)[:5]
            when = "always" if mode == "Constant" else "times" if _get(c, "knighttimerc", "General", "Source", "Location") == "Times" else "sun"
            a, b = t("SunsetStart", "18:00:00"), t("SunriseStart", "06:00:00")
        else:
            t = lambda k, d: re.sub(r"^(\d\d)(\d\d)$", r"\1:\2", n(k, d))
            when = {"Constant": "always", "Times": "times"}.get(mode, "sun")
            a, b = t("EveningBeginFixed", "1800"), t("MorningBeginFixed", "0600")
        g = "Night light"
        whole = lambda k, d: int(float(n(k, d)))
        return [_s("night/on", "screens", g, "Night light", "Bool", True, sub="Warmer colours in the evening"),
                _s("night/when", "screens", g, "When", "String", True, options=[["Sunset to sunrise", "sun"], ["Set times", "times"], ["Always", "always"]]),
                _s("night/from", "screens", g, "From", "Time", True), _s("night/to", "screens", g, "To", "Time", True),
                _s("night/warm", "screens", g, "Colour at night", "Int", True, min=1000, max=6500, step=100, unit="K", sub="Lower is warmer"),
                _s("night/day", "screens", g, "Colour in the day", "Int", min=1000, max=6500, step=100, unit="K")], \
            {"night/on": _yes(n("Active", "false")), "night/when": when, "night/from": a, "night/to": b,
             "night/warm": whole("NightTemperature", "4500"), "night/day": whole("DayTemperature", "6500")}

    def hidden(self, key, value):
        return key in ("night/from", "night/to") and value("night/when") != "times"

    def save(self, changes, now):
        def value(k):
            return changes.get(k, now.get(k))
        try:
            if "night/on" in changes:
                _put("kwinrc", "NightColor", "Active", "true" if changes["night/on"] else "false")
            for k, to in (("night/warm", "NightTemperature"), ("night/day", "DayTemperature")):
                if k in changes:
                    _put("kwinrc", "NightColor", to, str(changes[k]))
            when = value("night/when")
            if self._new():
                if "night/when" in changes:
                    _put("kwinrc", "NightColor", "Mode", "Constant" if when == "always" else "DarkLight")
                    if when != "always":
                        _put("knighttimerc", "General", "Source", "Times" if when == "times" else "Location")
                if when == "times" and {"night/when", "night/from", "night/to"} & set(changes):
                    _put("knighttimerc", "Times", "SunsetStart", value("night/from") + ":00")
                    _put("knighttimerc", "Times", "SunriseStart", value("night/to") + ":00")
            else:
                if "night/when" in changes:
                    _put("kwinrc", "NightColor", "Mode", {"always": "Constant", "times": "Times"}.get(when, "Automatic"))
                if when == "times" and {"night/when", "night/from", "night/to"} & set(changes):
                    _put("kwinrc", "NightColor", "EveningBeginFixed", value("night/from").replace(":", ""))
                    _put("kwinrc", "NightColor", "MorningBeginFixed", value("night/to").replace(":", ""))
        except Exception as e:
            return [f"night light ({str(e)[:120]})"]
        try:
            K._call("/KWin", "org.kde.KWin", "reconfigure")
        except Exception:
            pass
        return []


# ================================================================== corners and edges
EDGES = [("TopLeft", "Top left", 7, True), ("TopRight", "Top right", 1, True), ("BottomLeft", "Bottom left", 5, True), ("BottomRight", "Bottom right", 3, True),
         ("Top", "Top edge", 0, False), ("Left", "Left edge", 6, False), ("Right", "Right edge", 2, False), ("Bottom", "Bottom edge", 4, False)]
DOES = [["Nothing", "none"], ["Overview", "overview"], ["Every workspace", "grid"], ["This workspace's windows", "here"], ["Every window", "every"],
        ["This app's windows", "app"], ["Show the desktop", "ShowDesktop"], ["Lock the screen", "LockScreen"], ["Search", "KRunner"],
        ["App launcher", "ApplicationLauncher"], ["Window switcher", "switch"]]
LISTS = {"overview": ("Effect-overview", "BorderActivate"), "grid": ("Effect-overview", "GridBorderActivate"), "here": ("Effect-windowview", "BorderActivate"),
         "every": ("Effect-windowview", "BorderActivateAll"), "app": ("Effect-windowview", "BorderActivateClass"), "switch": ("TabBox", "BorderActivate")}


class Edges:
    def files(self, changes):
        return ["kwinrc"]

    def _lists(self, cache):
        out = {}
        for what, (sect, key) in LISTS.items():
            raw = _get(cache, "kwinrc", sect, key, "7" if what == "overview" else "")
            out[what] = [int(x) for x in raw.split(",") if x.strip().isdigit() and int(x) < 8]
        return out

    def load(self, ctx):
        lists = self._lists(ctx["cache"])
        specs, v = [], {}
        for k, name, n, day in EDGES:
            does = {o[1].lower(): o[1] for o in DOES}.get(_get(ctx["cache"], "kwinrc", "ElectricBorders", k, "None").lower(), None)
            if does in (None, "none"):
                does = next((w for w, ns in lists.items() if n in ns), "none")
            specs.append(_s("edge/" + k, "screens", "Pushing into a corner", name, "String", day, options=DOES))
            v["edge/" + k] = does
        return specs, v

    def save(self, changes, now):
        lists = self._lists({})
        old = {w: list(ns) for w, ns in lists.items()}
        try:
            for k, _name, n, _day in EDGES:
                if "edge/" + k not in changes:
                    continue
                does = changes["edge/" + k]
                for ns in lists.values():
                    while n in ns:
                        ns.remove(n)
                if does in lists:
                    lists[does].append(n)
                _put("kwinrc", "ElectricBorders", k, "None" if does in lists or does == "none" else does)
            for w, ns in lists.items():
                if ns != old[w]:
                    _put("kwinrc", *LISTS[w], ",".join(map(str, ns)) or "9")     # (9: KWin's own "none")
            K._call("/KWin", "org.kde.KWin", "reconfigure")
            for e in ("overview", "windowview"):
                K._call("/Effects", "org.kde.kwin.Effects", "reconfigureEffect", "(s)", (e,))
        except Exception as e:
            return [f"the screen corners ({str(e)[:120]})"]
        return []


# ================================================================== workspaces' names
class Names:
    def files(self, changes):
        return ["kwinrc"]

    def load(self, ctx):
        specs, v = [], {}
        for i, (_pos, did, name) in enumerate(sorted(ctx.get("vdm", {}).get("desktops") or [])):
            specs.append(_s("desktops/name/" + did, "spaces", "Names", f"Workspace {i + 1}", "String", True))
            v["desktops/name/" + did] = name
        ctx["desks"] = [[name, did] for _p, did, name in sorted(ctx.get("vdm", {}).get("desktops") or [])]
        return specs, v

    def save(self, changes, now):
        try:
            here = {d[1] for d in K._props(K.VDM, K.VDMI)["desktops"]}
            for k, v in changes.items():
                did = k.split("/", 2)[2]
                if did in here:
                    K._call(K.VDM, K.VDMI, "setDesktopName", "(ss)", (did, v))
        except Exception:
            return ["the names of the workspaces"]
        return []


# ================================================================== lock screen, sleep
def _after(d):
    return [["Never", 0]] + [[f"{m} minute" + ("s" if m > 1 else "") if m < 60 else f"{m // 60} hour" + ("s" if m > 60 else ""), m * 60]
                             for m in sorted({1, 2, 5, 10, 15, 20, 30, 45, 60, 120, 180} | ({d // 60} if d and d % 60 == 0 else set()))] + \
        ([[f"{d} seconds", d]] if d and d % 60 else [])


def _battery():
    for p in glob.glob("/sys/class/power_supply/*/type"):
        try:
            with open(p) as f:
                if f.read().strip() == "Battery" and not os.path.exists(os.path.join(os.path.dirname(p), "scope")):
                    return True
        except OSError:
            pass
    return False


class Lock:
    def files(self, changes):
        return ["kscreenlockerrc"]

    def load(self, ctx):
        g = lambda k, d: _get(ctx["cache"], "kscreenlockerrc", "Daemon", k, d)
        after = round(float(g("Timeout", "5")) * 60) if _yes(g("Autolock", "true")) else 0
        grace = int(float(g("LockGrace", "5")))
        pic = _get(ctx["cache"], "kscreenlockerrc", "Greeter][Wallpaper][org.kde.image][General", "Image", "")
        G = "Lock screen"
        return [_s("lock/after", "start", G, "Lock after", "Int", True, options=_after(after), sub="With no key or mouse used"),
                _s("lock/wake", "start", G, "Lock when it sleeps", "Bool", True),
                _s("lock/picture", "start", G, "Picture", "Picture", True),
                _s("lock/grace", "start", G, "No password for the first", "Int", min=0, max=300, unit="s", sub="After it locks by itself")], \
            {"lock/after": after, "lock/wake": _yes(g("LockOnResume", "true")), "lock/picture": _file(pic), "lock/grace": grace}

    def save(self, changes, now):
        try:
            f = "kscreenlockerrc"
            if "lock/after" in changes:
                n = int(changes["lock/after"])
                _put(f, "Daemon", "Autolock", "true" if n else "false")
                if n:
                    _put(f, "Daemon", "Timeout", f"{n / 60:g}")
            if "lock/wake" in changes:
                _put(f, "Daemon", "LockOnResume", "true" if changes["lock/wake"] else "false")
            if "lock/grace" in changes:
                _put(f, "Daemon", "LockGrace", str(int(changes["lock/grace"])))
            if changes.get("lock/picture"):
                _put(f, "Greeter", "WallpaperPlugin", "org.kde.image")
                _put(f, "Greeter][Wallpaper][org.kde.image][General", "Image", _url(changes["lock/picture"]))
        except Exception as e:
            return [f"the lock screen ({str(e)[:120]})"]
        try:
            K._call("/ScreenSaver", "org.kde.screensaver", "configure", svc="org.kde.screensaver")
        except Exception:
            return ["the lock screen right away (it starts at your next login)"]
        return []


PRESS = [["Do nothing", 0], ["Sleep", 1], ["Hibernate", 2], ["Shut down", 8], ["Ask what to do", 16], ["Lock the screen", 32], ["Turn the screen off", 64]]


class Sleep:
    WAIT = {"dim": ("DimDisplayWhenIdle", "DimDisplayIdleTimeoutSec", {"AC": 300, "Battery": 120, "LowBattery": 60}),
            "dark": ("TurnOffDisplayWhenIdle", "TurnOffDisplayIdleTimeoutSec", {"AC": 600, "Battery": 300, "LowBattery": 120})}
    MODES = [["Power saver", "power-saver"], ["Balanced", "balanced"], ["Performance", "performance"]]
    PM = ("/org/kde/Solid/PowerManagement", "org.kde.Solid.PowerManagement")

    def files(self, changes):
        return ["powerdevilrc"]

    def load(self, ctx):
        try:
            if not K._call("/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner", "(s)", (self.PM[1],), "(b)", "org.freedesktop.DBus")[0]:
                return [], {}
        except Exception:
            return [], {}
        specs, v = [], {}
        bat = _battery()
        modes, bright = (self._modes(), self._has_brightness()) if bat else ([], False)
        for prof, group in [("AC", "Sleep and power" + (", plugged in" if bat else ""))] + \
                ([("Battery", "Sleep and power, on battery"), ("LowBattery", "Sleep and power, battery low")] if bat else []):
            d = lambda k, x: _get(ctx["cache"], "powerdevilrc", prof + "][Display", k, x)
            s = lambda k, x: _get(ctx["cache"], "powerdevilrc", prof + "][SuspendAndShutdown", k, x)
            p, low = f"sleep/{prof}/", prof == "LowBattery"
            if low:
                specs.append(_s(p + "at", "start", group, "Starts below", "Elsewhere", True, sub=low_words(), page="time", read=lambda: f"{low_at()}%"))
                v[p + "at"] = low_at()
            for f, name in (("dim", "Dim the screen after"), ("dark", "Turn the screen off after")):
                on, secs, usual = self.WAIT[f]
                n = int(float(d(secs, usual[prof]))) if _yes(d(on, "true")) else 0
                specs.append(_s(p + f, "start", group, name, "Int", True, options=_after(n)))
                v[p + f] = n
            n = int(float(s("AutoSuspendIdleTimeoutSec", {"AC": 900, "Battery": 600, "LowBattery": 300}[prof]))) if int(float(s("AutoSuspendAction", 1))) else 0
            specs.append(_s(p + "sleep", "start", group, "Sleep after", "Int", True, options=_after(n)))
            v[p + "sleep"] = n
            if low and self._can_hibernate():
                specs.append(_s(p + "deep", "start", group, "Hibernate instead of sleeping", "Bool", True, sub="Uses no power. It takes longer to come back"))
                v[p + "deep"] = int(float(s("AutoSuspendAction", 1))) == 2
            keeps = "KDE leaves it there afterwards, unless you choose one for plugged in (Advanced)"
            if modes:
                m = _get(ctx["cache"], "powerdevilrc", prof + "][Performance", "PowerProfile", "")
                specs.append(_s(p + "mode", "start", group, "Power mode", "String", low, options=[["Leave it", ""]] + [x for x in self.MODES if x[1] in modes or x[1] == m],
                                **({"sub": keeps} if low else {})))
                v[p + "mode"] = m
            if bright:
                b = int(float(d("DisplayBrightness", 30 if low else 70))) if _yes(d("UseProfileSpecificDisplayBrightness", "true" if low else "false")) else 0
                specs.append(_s(p + "bright", "start", group, "Screen brightness", "Int", low,
                                options=[["Leave it", 0]] + [[f"{x}%", x] for x in sorted({10, 20, 30, 40, 50, 60, 70, 80, 90, 100} | ({b} if b else set()))],
                                **({"sub": keeps} if low else {})))
                v[p + "bright"] = b
            if bat:
                specs.append(_s(p + "lid", "start", group, "Closing the lid", "Int", True, options=PRESS))
                v[p + "lid"] = int(float(s("LidAction", 1)))
                specs.append(_s(p + "lidmore", "start", group, "Not with another screen plugged in", "Bool"))
                v[p + "lidmore"] = _yes(s("InhibitLidActionWhenExternalMonitorPresent", "true"))
            specs.append(_s(p + "button", "start", group, "The power button", "Int", True, options=PRESS))
            v[p + "button"] = int(float(s("PowerButtonAction", 16)))
        return specs, v

    def _modes(self):
        try:
            return list(K._call(self.PM[0] + "/Actions/PowerProfile", self.PM[1] + ".Actions.PowerProfile", "profileChoices", None, None, "(as)", self.PM[1])[0])
        except Exception:
            return []

    def _has_brightness(self):
        try:
            return K._call(self.PM[0] + "/Actions/BrightnessControl", self.PM[1] + ".Actions.BrightnessControl", "brightnessMax", None, None, "(i)", self.PM[1])[0] > 0
        except Exception:
            return False

    def _can_hibernate(self):
        try:
            return bool(K._call("/org/freedesktop/PowerManagement", "org.freedesktop.PowerManagement", "CanHibernate", None, None, "(b)", "org.freedesktop.PowerManagement")[0])
        except Exception:
            return False

    def hidden(self, key, value):
        return key.endswith("/deep") and not value(key[:-4] + "sleep")

    def save(self, changes, now):
        v_ = {**now, **changes}
        try:
            if any(k.startswith("sleep/LowBattery/") for k in changes):
                low_follows()
            for k, v in changes.items():
                _x, prof, f = k.split("/")
                one = lambda key, text, sect="SuspendAndShutdown": _put("powerdevilrc", f"{prof}][{sect}", key, text)
                if f in self.WAIT:
                    on, secs, _u = self.WAIT[f]
                    one(on, "true" if v else "false", "Display")
                    if v:
                        one(secs, str(int(v)), "Display")
                elif f == "sleep":
                    if not v or not now.get(k):
                        one("AutoSuspendAction", ("2" if v_.get(f"sleep/{prof}/deep") else "1") if v else "0")
                    if v:
                        one("AutoSuspendIdleTimeoutSec", str(int(v)))
                elif f == "deep":
                    if v_.get(f"sleep/{prof}/sleep"):
                        one("AutoSuspendAction", "2" if v else "1")
                elif f == "mode":
                    one("PowerProfile", v, "Performance")
                elif f == "bright":
                    one("UseProfileSpecificDisplayBrightness", "true" if v else "false", "Display")
                    if v:
                        one("DisplayBrightness", str(int(v)), "Display")
                elif f == "lidmore":
                    one("InhibitLidActionWhenExternalMonitorPresent", "true" if v else "false")
                else:
                    one("LidAction" if f == "lid" else "PowerButtonAction", str(int(v)))
        except Exception as e:
            return [f"sleep and power ({str(e)[:120]})"]
        return [] if self.again() else ["sleep and power right away (it starts at your next login)"]

    def again(self):
        """KDE reads them again."""
        try:
            K._call(self.PM[0], self.PM[1], "refreshStatus", svc=self.PM[1])
            return True
        except Exception:
            return False


def low_at():
    """The Time orb's "Battery low", in percent."""
    try:
        with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "time-orb", "settings.json"), encoding="utf-8") as f:
            n = json.load(f).get("battery_low")
    except (OSError, ValueError, AttributeError):
        n = None
    return n if isinstance(n, int) and not isinstance(n, bool) else 25


def _level(at):
    """KDE counts a level as low itself; the orb only what's below it."""
    return max(int(float(_get({}, "powerdevilrc", "BatteryManagement", "BatteryCriticalLevel", 5))), at - 1)


def _kde_low():
    return int(float(_get({}, "powerdevilrc", "BatteryManagement", "BatteryLowLevel", 10)))


def low_words():
    """Where that comes from, for the page, and whether KDE goes by it yet."""
    return "The Time orb's Battery low" + ("" if _kde_low() == _level(low_at()) else f". KDE's is {_kde_low()}% until you save a change in this card")


def low_follows(was=None):
    """KDE's "battery low" starts where the Time orb's does. was: the orb's until now: only if KDE's went by it."""
    if was is not None and _kde_low() != _level(was):
        return
    if _kde_low() != _level(low_at()):
        _put("powerdevilrc", "BatteryManagement", "BatteryLowLevel", str(_level(low_at())))
        if was is not None:
            PARTS["sleep"].again()


# ================================================================== programs that start by themselves
AUTO = os.path.join(CONF, "autostart")


def _desktop(path):
    cp = configparser.RawConfigParser(strict=False, delimiters=("=",), comment_prefixes=("#",))
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            cp.read_string(f.read())
        return dict(cp["Desktop Entry"])
    except (OSError, configparser.Error, KeyError):
        return {}


class Programs:
    """What's in ~/.config/autostart. The value is [{"file", "name", "on"}], and "from" for one just added."""

    def files(self, changes):
        return ["autostart/" + p["file"] for p in changes.get("start/programs", [])] + \
            ["autostart/" + os.path.basename(p) for p in glob.glob(os.path.join(AUTO, "*.desktop"))]

    def load(self, ctx):
        v = []
        for p in sorted(glob.glob(os.path.join(AUTO, "*.desktop"))):
            d = _desktop(p)
            only, never = d.get("OnlyShowIn", ""), d.get("NotShowIn", "")
            if not d or "KDE" in never.split(";") or only and "KDE" not in only.split(";"):
                continue
            v.append({"file": os.path.basename(p), "name": d.get("Name") or os.path.basename(p)[:-8], "on": not _yes(d.get("Hidden", ""))})
        v.sort(key=lambda p: p["name"].lower())
        return [_s("start/programs", "start", "Programs that start by themselves", "Programs that start by themselves", "Programs", True, bare=True)], {"start/programs": v}

    def save(self, changes, now):
        want, was = changes["start/programs"], {p["file"]: p for p in now["start/programs"]}
        try:
            os.makedirs(AUTO, exist_ok=True)
            for p in want:
                path = os.path.join(AUTO, p["file"])
                if p.get("from"):
                    shutil.copyfile(p["from"], path)
                elif p.get("new"):
                    run = p["cmd"].replace("%", "%%")      # (through a shell, as it was typed: Exec has no pipes of its own)
                    run = 'sh -c "' + re.sub(r'(["`$\\])', lambda m: "\\\\" + ("\\\\" if m.group(1) == "\\" else m.group(1)), run) + '"'
                    _swap(path, f"[Desktop Entry]\nType=Application\nName={_esc(p['name'])}\nExec={run}\nX-KDE-autostart-after=panel\n")
                if p.get("from") or p.get("new") or was.get(p["file"], {}).get("on") != p["on"]:
                    self._hide(path, not p["on"])
            for f in set(was) - {p["file"] for p in want}:
                os.remove(os.path.join(AUTO, f))           # (its copy is in your backups)
        except OSError as e:
            return [f"what starts by itself ({e.strerror})"]
        return []

    def _hide(self, path, off):
        with open(path, encoding="utf-8", errors="replace") as f:
            ls = f.read().split("\n")
        i = next((i for i, l in enumerate(ls) if l.strip() == "[Desktop Entry]"), None)
        if i is None:
            return
        j = next((j for j in range(i + 1, len(ls)) if ls[j].startswith("[")), len(ls))
        body = [l for l in ls[i + 1:j] if not re.match(r"Hidden\s*=", l)]
        _swap(path, "\n".join(ls[:i + 1] + (["Hidden=true"] if off else []) + body + ls[j:]))


def starting(a):
    """One to add: an app of installed(), or {"name", "cmd"} (it gets a launcher of its own there)."""
    if a.get("path"):
        return {"file": os.path.basename(a["path"]), "name": a["name"], "on": True, "from": a["path"]}
    word = re.sub(r"[^\w.-]+", "-", os.path.basename(a["cmd"].split()[0])).strip("-") or "command"
    return {"file": f"orb-it-{word}-{zlib.crc32(a['cmd'].encode()):08x}.desktop", "name": a["name"], "on": True, "cmd": a["cmd"], "new": True}


def installed():
    """[{"id", "name", "path", "icon", "class"}]: the apps with a launcher, by name."""
    out = {}
    for base in [os.path.join(d, "applications") for d in DATAS] + ["/var/lib/flatpak/exports/share/applications"]:
        for root, _d, fs in os.walk(base, followlinks=True):
            for f in fs:
                if not f.endswith(".desktop"):
                    continue
                p = os.path.join(root, f)
                i = os.path.relpath(p, base).replace(os.sep, "-")
                if i in out:
                    continue
                d = _desktop(p)
                if d.get("Type", "Application") != "Application" or _yes(d.get("NoDisplay", "")) or _yes(d.get("Hidden", "")):
                    continue
                out[i] = {"id": i[:-8], "name": d.get("Name") or i[:-8], "path": p, "icon": d.get("Icon", ""), "class": d.get("StartupWMClass", "")}
    return sorted(out.values(), key=lambda a: a["name"].lower())


class Gestures:
    """What swipes and pinches do (kde_moves), on a computer with a touchpad."""

    def files(self, changes):
        return ["kwinrc"]

    def load(self, ctx):
        import kde_moves as MV
        if not K._devices()["touchpad"]:
            return [], {}
        return [_s("gestures/all", "input", "What gestures do", "What gestures do", "Gestures", True, bare=True, does=MV.does())], \
            {"gestures/all": MV.gestures(ctx["cache"])}

    def save(self, changes, now):
        import kde_moves as MV
        bad = MV.save(changes["gestures/all"])
        return [bad] if bad else []


class EachDevice:
    """Each mouse, touchpad, touchscreen and tablet by itself (kde_each)."""

    def files(self, changes):
        return ["kcminputrc"]                              # (KWin writes it, not Orb-it: a copy all the same)

    def load(self, ctx):
        import kde_each as EACH
        v = EACH.DEVICES.read([o["name"] for o in ctx.get("screens") or [] if o.get("name")])
        if not v:
            return [], {}
        return [_s("eachdevice/all", "input", "Each device", "Each device", "Each", True, bare=True, each=EACH.DEVICES)], {"eachdevice/all": v}

    def save(self, changes, now):
        import kde_each as EACH
        return EACH.DEVICES.save(changes["eachdevice/all"], now["eachdevice/all"])


class Variables:
    """Variables for the apps you start (kde_vars)."""

    def files(self, changes):
        return ["plasma-workspace/env/orbit-variables.sh"]

    def load(self, ctx):
        import kde_vars as V
        return [_s("variables/all", "start", "Variables for apps", "Variables for apps", "Variables", True, bare=True, vars=V.VARS)], {"variables/all": V.VARS.read()}

    def save(self, changes, now):
        import kde_vars as V
        bad = V.VARS.save(changes["variables/all"], now["variables/all"])
        return [bad] if bad else []

    def check(self, changes):
        import kde_vars as V
        want = changes["variables/all"]
        return next((w for i in want for w in [V.VARS.why_not(i, want)] if w), None)


PARTS = {"names": Names(), "wallpaper": Wallpaper(), "colours": Colours(), "fonts": Fonts(), "rules": Rules(), "screens": Screens(),
         "night": Night(), "edge": Edges(), "lock": Lock(), "sleep": Sleep(), "start": Programs(), "gestures": Gestures(), "eachdevice": EachDevice(), "variables": Variables()}


def part(key):
    """Which of these a setting belongs to, or None."""
    if key.startswith("desktops/name/"):
        return "names"
    p = key.split("/")[0]
    return p if p in PARTS and p != "names" else None


def clone(v):
    return copy.deepcopy(v)
