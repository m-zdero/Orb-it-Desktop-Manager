"""Wallpaper, lock screen, sleep timers and night light, for Orb-it's Hyprspace page. Hyprland leaves these to small
programs, and there are several for each. Orb-it looks at which one does the job here and changes that one's own settings:

  using(job)   {"name", "how": "running" | "starts" | "installed" | None, "can"}   can: Orb-it can change its settings

  wallpaper  hyprpaper (~/.config/hypr/hyprpaper.conf), awww or swww (they keep it themselves)
  idle       hypridle (~/.config/hypr/hypridle.conf), with times of its own for plugged in, on battery and battery low; the
             power mode and brightness for each are power.py's
  lock       hyprlock (~/.config/hypr/hyprlock.conf)
  night      hyprsunset (~/.config/hypr/hyprsunset.conf)

Others (Noctalia's, swaybg, swayidle, swaylock, gammastep…) are named on the page and left alone. A program Orb-it adds
starts at login from its own Hyprland file (hypr_setup), unless your config already starts it.

  PARTS[name].load(ctx)              (its settings, {key: what it is now})
  PARTS[name].save(changes, now)     what didn't work, in words
  PARTS[name].try_out(changes, now)  shown now, not kept
  python3 hypr_tools.py start | sun | lock-file     what the login start (hyprland/start-tools.sh) and the lock use"""
import datetime
import glob
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

import hypr_setup as HS
import orb_desktop as DT
import pictures as PIC
import power as P
from hypr_lang import Conf, yes

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
SEEN = os.path.join(CONF, "orbs", "hyprspace.json")
MADE = os.path.join(CONF, "orbs", "wallpapers")          # (pictures of one colour, for programs that only take pictures)

JOBS = {"wallpaper": (["hyprpaper", "awww", "swww"], ["swaybg", "mpvpaper", "wpaperd", "linux-wallpaperengine", "noctalia"]),
        "idle": (["hypridle"], ["swayidle", "noctalia"]),
        "lock": (["hyprlock"], ["swaylock", "gtklock", "noctalia"]),
        "night": (["hyprsunset"], ["gammastep", "wlsunset", "redshift", "noctalia"])}
RUNS_AS = {"awww": "awww-daemon", "swww": "swww-daemon", "linux-wallpaperengine": "linux-wallpaper", "noctalia": "noctalia"}
SAYS = {"noctalia": "Noctalia"}


# ------------------------------------------------------------------ what's here
def running():
    """{name: [pids]} of your own programs."""
    out, me = {}, os.getuid()
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            if os.stat("/proc/" + p).st_uid != me:
                continue
            with open(f"/proc/{p}/stat") as f:
                name, rest = f.read().split("(", 1)[1].rsplit(")", 1)
            if rest.split()[0] != "Z":                     # (one that has ended, but nobody noticed yet)
                out.setdefault(name, []).append(int(p))
        except (OSError, IndexError, ValueError):
            continue
    return out


def started_by():
    """What your Hyprland config and Orb-it start at login, as text to look for names in."""
    words = []
    for k in ("lua", "conf"):
        for p in glob.glob(os.path.join(DT.config_dir(), "**", "*." + k), recursive=True):
            if os.path.basename(p) in ("orbit.lua", "orbit-keys.lua", "orbit.conf"):
                continue
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    t = f.read()
            except OSError:
                continue
            t = re.sub(r"--\[\[.*?\]\]|--[^\n]*" if k == "lua" else r"#[^\n]*", "", t, flags=re.S)
            words += [l for l in t.split("\n") if re.search(r"exec", l) and "bind" not in l]
    return "\n".join(words)


def starts(name, words=None):
    """Does it start at login already?"""
    if name in (HS.settings().get("programs") or []):
        return True
    n = RUNS_AS.get(name, name)
    if re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", started_by() if words is None else words):
        return True
    return _run(["systemctl", "--user", "is-enabled", n + ".service"], 3)[1].strip() == "enabled"


def using(job, ctx=None):
    ctx = {} if ctx is None else ctx
    if "running" not in ctx:
        ctx["running"], ctx["starts"] = running(), started_by()
    can, others = JOBS[job]
    every = can + others
    if job == "lock":                                      # (it only runs while the screen's locked: what the idle timer calls says it)
        idle = _text(os.path.join(DT.config_dir(), "hypridle.conf"))
        for n in every:
            if re.search(rf"(?<![\w-]){n}(?![\w-])", idle) and shutil.which(n):
                return {"name": n, "how": "starts", "can": n in can}
    for n in every:
        if RUNS_AS.get(n, n) in ctx["running"] and not (n == "noctalia" and any(shutil.which(x) for x in can)):
            return {"name": n, "how": "running", "can": n in can}
    for n in every:
        if shutil.which(RUNS_AS.get(n, n)) and starts(n, ctx["starts"]):
            return {"name": n, "how": "starts", "can": n in can}
    for n in can:
        if shutil.which(RUNS_AS.get(n, n)):
            return {"name": n, "how": "installed", "can": True}
    return {"name": None, "how": None, "can": False}


def _run(cmd, timeout=5):
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _put(path, text):
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".orbit-tmp", "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        shutil.copymode(path, path + ".orbit-tmp")
    os.replace(path + ".orbit-tmp", path)


def _here(name):
    return os.path.join(DT.config_dir(), name)


def start(name):
    """Now, the way your session starts things."""
    if RUNS_AS.get(name, name) in running():
        return True
    h = DT.hypr()
    if h is not None and h.dispatch(f"hl.dsp.exec_cmd({HS._lua_str(name)})", "exec " + name):
        return True
    try:
        subprocess.Popen([name], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def again(name):
    """Stopped and started, so it reads its settings again."""
    if _run(["systemctl", "--user", "is-active", name + ".service"], 3)[1].strip() == "active":
        return _run(["systemctl", "--user", "restart", name + ".service"], 10)[0]
    for p in running().get(name, []):
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass
    for _ in range(30):
        if name not in running():
            break
        time.sleep(0.1)
    return start(name)


def at_login(name):
    """It starts at login from now on (Orb-it's own Hyprland file does it, if nothing else does)."""
    if starts(name):
        return
    HS.save_settings(programs=[*(HS.settings().get("programs") or []), name])
    HS.write()


def remembered(name, d=None):
    try:
        v = json.loads(_text(SEEN)).get(name)
        return d if v is None else v
    except (ValueError, AttributeError):
        return d


def remember(name, value):
    try:
        d = json.loads(_text(SEEN))
        d = d if isinstance(d, dict) else {}
    except ValueError:
        d = {}
    _put(SEEN, json.dumps({**d, name: value}, indent=1) + "\n")


def _s(key, tab, group, name, kind, everyday=True, **kw):
    return {"key": key, "tab": tab, "group": group, "name": name, "kind": kind, **({"everyday": True} if everyday else {}), **kw}


def program(job, tab, group, ctx, wants):
    """The card's first line: which program does it, or a button to add one. wants: what to add."""
    u = using(job, ctx)
    name = SAYS.get(u["name"], u["name"])
    missing = [] if u["name"] else [w for w in wants if not shutil.which(w)]
    sub = {"running": "It's running", "starts": "It starts when it's needed" if job == "lock" else "It starts at login, but isn't running now",
           "installed": "Installed" if job == "lock" else "Installed, not running yet", None: "Nothing on this computer does this yet"}[u["how"]]
    if job == "idle" and not u["name"]:
        sub += ". It also locks the screen after a while"
    if u["name"] and not u["can"]:
        sub = f"Orb-it can't change {name}'s settings. Change them in {name} itself"
    return u, _s("program/" + job, tab, group, "Program", "Program", True, sub=sub, add=missing), name or ""


def _hexa(v):
    return v[1:7].lower()


def after(d):
    """The choices for a timer, with d seconds among them."""
    ms = sorted({1, 2, 5, 10, 15, 20, 30, 45, 60, 120, 180} | ({d // 60} if d and d % 60 == 0 else set()))
    out = [["Never", 0]] + [[f"{m} minute" + ("s" if m > 1 else "") if m < 60 or m % 60 else f"{m // 60} hour" + ("s" if m > 60 else ""), m * 60] for m in ms]
    return sorted(out + ([[f"{d} seconds", d]] if d and d % 60 else []), key=lambda x: x[1])


# ================================================================== wallpaper
FITS = [["Fill, cut to fit", "cover"], ["Whole picture", "contain"], ["Stretch", "fill"], ["Tiled", "tile"]]
ORDERS = [["As they come", "default"], ["Any order", "random"], ["By name", "ascending"], ["By name, backwards", "descending"],
          ["Newest first", "newest"], ["Oldest first", "oldest"]]


def colour_picture(h):
    """A small picture that's all one colour."""
    p = os.path.join(MADE, f"colour-{h}.png")
    if not os.path.exists(p):
        from gi.repository import GdkPixbuf
        os.makedirs(MADE, exist_ok=True)
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 64)
        pb.fill(int(h + "ff", 16))
        pb.savev(p, "png", [], [])
    return p


class Wallpaper:
    FIELDS = ("kind", "picture", "fit", "folder", "every", "order", "inside", "colour")

    def __init__(self):
        self.who = None

    # ---- how each program keeps it: read(screens) gives {screen: its values}, write(want) keeps them, show(want) only shows them
    def _paper_files(self):
        """hyprpaper.conf, and any it reads."""
        main = _here("hyprpaper.conf")
        out = {main: Conf(_text(main))}
        for p in out[main].sources:
            p = os.path.expanduser(p)
            for f in sorted(glob.glob(p if os.path.isabs(p) else os.path.join(os.path.dirname(main), p))):
                out.setdefault(f, Conf(_text(f)))
        return out

    @staticmethod
    def _mine(b, m):
        n = b.get("monitor", "")
        return n == m["name"] or n.startswith("desc:") and m.get("description", "").startswith(n[5:].strip())

    def _paper_read(self, screens):
        bs = [b for c in self._paper_files().values() for b in c.blocks("wallpaper")]
        out = {}
        for m in screens:
            b = next((b for b in reversed(bs) if self._mine(b, m)), None) or next((b for b in reversed(bs) if not b.get("monitor")), None)
            e = {"kind": "picture", "picture": "", "fit": "cover", "folder": "", "every": 300, "order": "default", "inside": False, "colour": "#000000ff"}
            if b is not None:
                p = os.path.expanduser(b.get("path", ""))
                e["fit"] = b.get("fit_mode", "cover") or "cover"
                e["order"], e["inside"] = b.get("order", "default") or "default", yes(b.get("recursive", "0"))
                m2 = re.fullmatch(re.escape(MADE) + r"/colour-([0-9a-f]{6})\.png", p)
                if m2:
                    e.update(kind="colour", colour="#" + m2.group(1) + "ff")
                elif os.path.isdir(p):
                    e.update(kind="slides", folder=p.rstrip("/"), every=int(float(b.get("timeout") or 30)) or 30)
                else:
                    e["picture"] = p
            out[m["name"]] = e
        return out

    def _path(self, e):
        return colour_picture(_hexa(e["colour"])) if e["kind"] == "colour" else e["folder"] if e["kind"] == "slides" else e["picture"]

    def _paper_write(self, want, everywhere):
        files = self._paper_files()
        main = next(iter(files))
        for c in files.values():                           # (how older versions had it, which newer ones refuse)
            c.off("wallpaper"), c.off("preload")

        def fill(c, b, e):
            b = c.put(b, "path", self._path(e))
            b = c.put(b, "fit_mode", e["fit"])
            if e["kind"] == "slides":
                for k, v in (("timeout", e["every"]), ("order", e["order"]), ("recursive", "true" if e["inside"] else "false")):
                    b = c.put(b, k, v)
            return b
        if everywhere:
            e = next(iter(want.values()))
            for c in files.values():
                for i in range(len(c.blocks("wallpaper"))):
                    fill(c, c.blocks("wallpaper")[i], e)
            c = files[main]
            if not any(not b.get("monitor") for c2 in files.values() for b in c2.blocks("wallpaper")) and \
                    not all(any(self._mine(b, {"name": n}) for c2 in files.values() for b in c2.blocks("wallpaper")) for n in want):
                fill(c, c.add("wallpaper", [("monitor", "")], "every screen without its own"), e)
        else:
            for n, e in want.items():
                hit = next(((c, b) for c in reversed(list(files.values())) for b in reversed(c.blocks("wallpaper")) if b.get("monitor") == n), None)
                c, b = hit or (files[main], files[main].add("wallpaper", [("monitor", n)], f"the wallpaper on {n}"))
                fill(c, b, e)
        for p, c in files.items():
            if c.text() != _text(p):
                _put(p, c.text())

    def _paper_show(self, want):
        ok = True
        for n, e in want.items():
            p = self._path(e)
            if e["kind"] == "slides":
                p = next((x for x in sorted(glob.glob(os.path.join(glob.escape(p), "*"))) if x.lower().endswith(PIC.IMAGES)), "")
            if not p or "," in p:
                ok = False
                continue
            fit = {"fill": "stretch"}.get(e["fit"], e["fit"])
            good, said = _run(["hyprctl", "hyprpaper", "wallpaper", f"{n},{p},{fit}"], 8)
            ok = ok and good and not re.search(r"(?i)error|can't|failed|bad path|invalid", said)
        return ok

    def _awww_read(self, screens):
        said, out = _run([self.who, "query"])[1], {}
        fits = remembered("wallpaper_fit", {})
        for m in screens:
            l = next((l for l in said.split("\n") if re.match(rf"\s*:?\s*{re.escape(m['name'])}:", l)), "")
            pic = re.search(r"displaying: image: (.+?)\s*$", l)
            col = re.search(r"displaying: color: (?:0x|#)?([0-9a-fA-F]{6})", l)
            out[m["name"]] = {"kind": "colour" if col else "picture", "picture": pic.group(1) if pic else "", "fit": fits.get(m["name"], "cover"),
                              "folder": "", "every": 300, "order": "default", "inside": False, "colour": "#" + (col.group(1).lower() if col else "000000") + "ff"}
        return out

    def _awww_show(self, want):
        ok = True
        for n, e in want.items():
            if e["kind"] == "colour":
                cmd = [self.who, "clear", "-o", n, _hexa(e["colour"])]
            else:
                cmd = [self.who, "img", "-o", n, "--resize", {"cover": "crop", "contain": "fit", "fill": "stretch"}.get(e["fit"], "crop"),
                       "--fill-color", _hexa(e["colour"]), e["picture"]]
            ok = _run(cmd, 15)[0] and ok
        return ok

    # ---- the page
    def _screens(self):
        h = DT.hypr()
        got = h.json("monitors") if h is not None else None
        return [m for m in got or [] if isinstance(m, dict) and m.get("name") and not m.get("disabled")]

    def load(self, ctx):
        u, prog, name = program("wallpaper", "look", "Wallpaper", ctx, ["hyprpaper"])
        self.who = u["name"] if u["can"] else None
        specs, v = [prog], {prog["key"]: name}
        screens = self._screens()
        if self.who == "hyprpaper":
            old = re.search(r"v?(\d+)\.(\d+)", _run(["hyprpaper", "--version"], 3)[1])
            if not old or (int(old.group(1)), int(old.group(2))) < (0, 8):
                prog["sub"] = "This hyprpaper is older than 0.8. Update it to change the wallpaper here"
                self.who = None
        if not self.who or not screens:
            return specs, v
        each = self._paper_read(screens) if self.who == "hyprpaper" else self._awww_read(screens)
        first = each[screens[0]["name"]]
        many = len(screens) > 1
        if many:
            specs.append(_s("wallpaper/same", "look", "Wallpaper", "Same on every screen", "Bool"))
            v["wallpaper/same"] = all(e == first for e in each.values()) and remembered("wallpaper_apart") is not True
        paper = self.who == "hyprpaper"
        kinds = [["A picture", "picture"]] + ([["A slideshow", "slides"]] if paper else []) + [["One colour", "colour"]]
        for at, group, e in [("all", "Wallpaper", first)] + ([(n, "Wallpaper on " + n, e) for n, e in each.items()] if many else []):
            for f, label, kind, kw in (
                    ("kind", "Show", "String", {"options": kinds}), ("picture", "Picture", "Picture", {}),
                    ("folder", "Pictures from", "Folder", {}), ("every", "Change every", "Int", {"options": after(e["every"])[1:]}),
                    ("order", "Order", "String", {"options": ORDERS}), ("inside", "Folders inside it too", "Bool", {"everyday": False}),
                    ("fit", "Fit", "String", {"options": FITS if paper else FITS[:3]}), ("colour", "Colour", "Color", {"opaque": True})):
                if not paper and f in ("folder", "every", "order", "inside"):
                    continue
                day = kw.pop("everyday", True)
                specs.append(_s(f"wallpaper/{at}/{f}", "look", group, label, kind, day, **kw))
                v[f"wallpaper/{at}/{f}"] = e[f]
        return specs, v

    def hidden(self, key, value):
        p = key.split("/")
        if len(p) < 3:
            return False
        if (value("wallpaper/same") in (True, None)) != (p[1] == "all"):
            return True
        kind = value(f"wallpaper/{p[1]}/kind")
        return not {"kind": True, "picture": kind == "picture", "fit": kind in ("picture", "slides"), "colour": kind == "colour"}.get(p[2], kind == "slides")

    def _want(self, changes, now):
        """({screen: its values} for the screens that change, whether it's every screen)."""
        def value(k):
            return changes.get(k, now.get(k))
        same = value("wallpaper/same") is not False
        names = [m["name"] for m in self._screens()]
        ats = names if same else [n for n in names if any(k.startswith(f"wallpaper/{n}/") for k in changes)]
        out = {}
        for n in ats:
            e = {f: value(f"wallpaper/{'all' if same else n}/{f}") for f in self.FIELDS}
            e = {f: x if x is not None else {"every": 300, "order": "default", "folder": "", "inside": False}.get(f) for f, x in e.items()}
            if e["kind"] == "slides" and not e["folder"] or e["kind"] == "picture" and not e["picture"]:
                continue                                   # (not chosen yet)
            out[n] = e
        return out, same

    def files(self, changes):
        return list(self._paper_files()) if self.who == "hyprpaper" else []

    def try_out(self, changes, now):
        want, _same = self._want(changes, now)
        if want and self.who:
            (self._paper_show if self.who == "hyprpaper" else self._awww_show)(want)

    def save(self, changes, now):
        if "wallpaper/same" in changes:
            remember("wallpaper_apart", not changes["wallpaper/same"])
        want, same = self._want(changes, now)
        if not want:
            return []
        for e in want.values():
            p = self._path(e)
            if not os.path.exists(p):
                return [f"the wallpaper ({os.path.basename(p)} isn't there any more)"]
        if self.who == "hyprpaper":
            slides = any(e["kind"] == "slides" for e in want.values()) or any(k.endswith("/kind") and x == "slides" for k, x in now.items())
            self._paper_write(want, same)
            if slides or not self._paper_show(want):
                if not again("hyprpaper"):
                    return ["the wallpaper (hyprpaper didn't start)"]
        else:
            if RUNS_AS[self.who] not in running():
                start(RUNS_AS[self.who])
                time.sleep(0.6)
            if not self._awww_show(want):
                return [f"the wallpaper ({self.who} didn't take it)"]
            remember("wallpaper_fit", {**remembered("wallpaper_fit", {}), **{n: e["fit"] for n, e in want.items()}})
        at_login(RUNS_AS.get(self.who, self.who))
        PARTS["lock"].follow()
        return []

    def current(self):
        """The picture on the first screen, for a lock screen that shows the wallpaper too."""
        screens = self._screens()
        who = using("wallpaper")
        if not screens or not who["can"]:
            return ""
        self.who = who["name"]
        e = (self._paper_read(screens) if self.who == "hyprpaper" else self._awww_read(screens))[screens[0]["name"]]
        return self._path(e) if e["kind"] != "slides" else ""


# ================================================================== the lock screen
WALL = "Orb-it: your wallpaper"                            # (a picture that follows the wallpaper is marked with this)
LOCKABLE = (".png", ".jpg", ".jpeg", ".webp")              # what hyprlock can show


def _theme(name, d):
    try:
        import theme as TH
        return TH.color(name).lstrip("#")[:6]
    except Exception:
        return d


class Lock:
    def path(self):
        return _here("hyprlock.conf")

    def files(self, changes):
        return [self.path()]

    USUAL = {"lock/shows": "wallpaper", "lock/picture": "", "lock/colour": "#11181cff", "lock/blur": 2, "lock/clock": True, "lock/hours": "24",
             "lock/date": True, "lock/finger": False}

    def values(self):
        v = dict(self.USUAL)
        if not os.path.isfile(self.path()):
            return v
        c = Conf(_text(self.path()))
        bg = next(iter(c.blocks("background")), None)
        if bg is not None:
            p = os.path.expanduser(bg.get("path", "") or "")
            v["lock/shows"] = "wallpaper" if bg.note("path") == WALL else "screen" if p == "screenshot" else "picture" if p else "colour"
            v["lock/picture"] = p if p and p != "screenshot" else ""
            v["lock/blur"] = int(float(bg.get("blur_passes", 0) or 0))
            m = re.search(r"([0-9a-fA-F]{6})", bg.get("color", "") or "")
            if m:
                v["lock/colour"] = "#" + m.group(1).lower() + "ff"
        else:
            v.update({"lock/shows": "colour", "lock/blur": 0})
        ls = c.blocks("label")
        clock = next((b for b in ls if "$TIME" in b.get("text", "")), None)
        v["lock/clock"], v["lock/date"] = clock is not None, any(re.search(r"\bdate\b", b.get("text", "")) for b in ls)
        v["lock/hours"] = "12" if clock is not None and "$TIME12" in clock.get("text", "") else "24"
        v["lock/finger"] = yes(c.get("auth:fingerprint:enabled", "false"))
        return v

    def load(self, ctx):
        G = "Lock screen"
        u, prog, name = program("lock", "start", G, ctx, ["hyprlock"])
        ctx["lock"] = u
        if not u["can"]:
            return [prog], {prog["key"]: name}
        specs = [prog,
                 _s("lock/shows", "start", G, "Behind it", "String", options=[["Your wallpaper", "wallpaper"], ["A picture", "picture"], ["What was on screen", "screen"], ["One colour", "colour"]]),
                 _s("lock/picture", "start", G, "Picture", "Picture", kinds=LOCKABLE), _s("lock/colour", "start", G, "Colour", "Color", opaque=True),
                 _s("lock/blur", "start", G, "Blur", "Int", min=0, max=5),
                 _s("lock/clock", "start", G, "Show the time", "Bool"), _s("lock/hours", "start", G, "Clock", "String", options=[["24 hours", "24"], ["12 hours", "12"]]),
                 _s("lock/date", "start", G, "Show the date", "Bool")]
        v = self.values()
        if shutil.which("fprintd-verify") or v["lock/finger"]:
            specs.append(_s("lock/finger", "start", G, "Unlock with your fingerprint", "Bool", sub="Your password works too"))
        specs.append(_s("lock/now", "start", G, "Try it", "Do", do="Lock now", run=[os.path.join(C, "hyprland", "session.sh"), "lock"],
                        sub="Your password unlocks it. Save first to see your changes"))
        v["lock/now"] = None
        return specs, {prog["key"]: name, **{s["key"]: v[s["key"]] for s in specs[1:]}}

    def hidden(self, key, value):
        return key == "lock/picture" and value("lock/shows") != "picture" or key == "lock/colour" and value("lock/shows") != "colour" or \
            key == "lock/blur" and value("lock/shows") == "colour" or key == "lock/hours" and not value("lock/clock")

    def _behind(self, v):
        """(path, its note, colour) for the background."""
        k, note = v["lock/shows"], ""
        p = {"screen": "screenshot", "picture": v["lock/picture"], "wallpaper": PARTS["wallpaper"].current()}.get(k, "")
        if k == "wallpaper":
            note = WALL
        if k in ("wallpaper", "picture") and not (p.lower().endswith(LOCKABLE) and os.path.isfile(p)):
            p = "screenshot"                               # (none, or a kind hyprlock can't show)
        return p, note, f"rgba({_hexa(v['lock/colour'])}ff)"

    def _labels(self):
        font = [("font_family", "Noto Sans"), ("halign", "center"), ("valign", "center")]
        text = f"rgba({_theme('text', 'e6eef3')}ff)"
        return {"clock": ("the time", [("monitor", ""), ("text", "$TIME"), ("color", text), ("font_size", 90), *font, ("position", "0, 220")]),
                "date": ("the date", [("monitor", ""), ("text", 'cmd[update:60000] date +"%A, %-d %B"'), ("color", text), ("font_size", 24), *font, ("position", "0, 120")])}

    def fresh(self, v):
        teal, red = _theme("teal", "3fd6d0"), _theme("red", "ff5a6e")
        c = Conf("# Orb-it wrote this lock screen (Hyprspace, Startup). Change it there, or here.\n")
        c.add("general", [("hide_cursor", "true"), ("ignore_empty_input", "true")])
        c.add("animations", [("enabled", "true"), ("bezier", "linear, 1, 1, 0, 0"), ("animation", "fadeIn, 1, 3, linear")])
        p, note, col = self._behind(v)
        c.add("background", [("monitor", ""), ("path", p, *([note] if note else [])), ("color", col), ("blur_passes", v["lock/blur"]), ("blur_size", 7)], "what's behind")
        c.add("input-field", [("monitor", ""), ("size", "300, 54"), ("outline_thickness", 2), ("dots_size", 0.25), ("dots_spacing", 0.3),
                              ("outer_color", f"rgba({teal}ff)"), ("inner_color", f"rgba({_theme('background', '11181c')}e6)"), ("font_color", f"rgba({_theme('text', 'e6eef3')}ff)"),
                              ("check_color", f"rgba({_theme('amber', 'ffc247')}ff)"), ("fail_color", f"rgba({red}ff)"), ("font_family", "Noto Sans"),
                              ("fade_on_empty", "false"), ("placeholder_text", "Password"), ("fail_text", "$FAIL ($ATTEMPTS)"), ("rounding", 27),
                              ("position", "0, -60"), ("halign", "center"), ("valign", "center")], "where you type your password")
        return c

    def ready(self):
        """Without its file hyprlock doesn't lock at all: there has to be one."""
        if shutil.which("hyprlock") and not os.path.isfile(self.path()) and not os.path.isfile("/etc/xdg/hypr/hyprlock.conf"):
            self._write(dict(self.USUAL), dict(self.USUAL), fresh=True)

    def _write(self, v, changes, fresh=False):
        c = self.fresh(v) if fresh else Conf(_text(self.path()))
        if not fresh:
            if {"lock/shows", "lock/picture", "lock/colour", "lock/blur"} & set(changes):
                p, note, col = self._behind(v)
                if not c.blocks("background"):
                    c.add("background", [("monitor", "")], "what's behind")
                for i in range(len(c.blocks("background"))):
                    b = c.blocks("background")[i]
                    if {"lock/shows", "lock/picture", "lock/colour"} & set(changes):
                        b = c.put(b, "path", p, note)
                        if v["lock/shows"] == "colour" or "lock/colour" in changes:
                            b = c.put(b, "color", col)
                    if "lock/blur" in changes:
                        c.put(b, "blur_passes", v["lock/blur"])
            if "lock/finger" in changes:
                c.set("auth:fingerprint:enabled", "true" if v["lock/finger"] else "false")
        elif v["lock/finger"]:
            c.set("auth:fingerprint:enabled", "true")
        for k, is_it in (("clock", lambda t: "$TIME" in t), ("date", lambda t: "$TIME" not in t and re.search(r"\bdate\b", t))):
            if fresh or "lock/" + k in changes:
                have = [b for b in c.blocks("label") if is_it(b.get("text", ""))]
                if v["lock/" + k] and not have:
                    about, keys = self._labels()[k]
                    c.add("label", keys, about)
                while not v["lock/" + k] and any(is_it(b.get("text", "")) for b in c.blocks("label")):
                    c.drop(next(b for b in c.blocks("label") if is_it(b.get("text", ""))))
        if fresh or {"lock/hours", "lock/clock"} & set(changes):
            for i, b in enumerate(c.blocks("label")):
                if "$TIME" in b.get("text", ""):
                    c.put(b, "text", re.sub(r"\$TIME(12)?", "$TIME12" if v["lock/hours"] == "12" else "$TIME", b.keys["text"][1]), raw=True)
        _put(self.path(), c.text())

    def save(self, changes, now):
        changes = {k: v for k, v in changes.items() if k != "lock/now"}
        if changes:
            self._write({**self.USUAL, **{k: v for k, v in now.items() if k in self.USUAL}, **changes}, changes, fresh=not os.path.isfile(self.path()))
        return []

    def follow(self):
        """The wallpaper changed: a lock screen that shows it changes too."""
        if os.path.isfile(self.path()):
            v = self.values()
            if v["lock/shows"] == "wallpaper":
                self._write(v, {"lock/shows": "wallpaper"})


# ================================================================== the timers
OFF = """hyprctl dispatch 'hl.dsp.dpms({ action = "disable" })'"""
ON = """hyprctl dispatch 'hl.dsp.dpms({ action = "enable" })'"""
OLD_BATTERY = "systemd-ac-power || "                       # (how "only on battery" was written before there was power.py)
POWER = os.path.join(C, "orbs", "common", "power.py")
ASK = "python3 -S " + POWER
STATE_WORDS = {"ac": "plugged in", "battery": "on battery", "low": "battery low"}
MODE_WORDS = {"power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance"}


class Idle:
    WHAT = {"dim": ("dim the screen", "brightnessctl -s set 10%", "brightnessctl -r"), "lock": ("lock the screen", "loginctl lock-session", ""),
            "dark": ("turn the screen off", OFF, ON), "sleep": ("go to sleep", "systemctl suspend", "")}
    ASKS = re.compile(r"python3 -S \S*/power\.py on ([a-z ]+) for \d+")
    WAITS = re.compile(r"python3 -S \S*/power\.py when ([a-z ]+) for \d+ ")

    def path(self):
        return _here("hypridle.conf")

    def files(self, changes):
        return [self.path()]

    @staticmethod
    def _which(cmd):
        if re.search(r"suspend|hibernate", cmd):
            return "sleep"
        if "dpms" in cmd:
            return "dark"
        if re.search(r"lock-session|hyprlock|swaylock|gtklock|session\.sh lock", cmd):
            return "lock"
        if "brightnessctl" in cmd and not re.search(r"kbd|-\w*d\w* ", cmd):
            return "dim"
        return None

    def _read(self, b):
        """(what it does, when: all three unless it asks, its own command, what puts it back), or None."""
        cmd, back, when = b.get("on-timeout", ""), b.get("on-resume", ""), P.STATES
        asks = b.get("condition_cmd", "")
        if asks:
            m = self.ASKS.fullmatch(asks.strip())
            if not m:
                return None                                # (a condition of your own: left alone)
            when = tuple(m.group(1).split())
        elif cmd.startswith(OLD_BATTERY):
            cmd, when = cmd[len(OLD_BATTERY):], ("battery", "low")
        else:
            m = self.WAITS.match(cmd)
            if m:
                cmd, when = self._bare(cmd), tuple(m.group(1).split())
        cmd, back = self._bare(cmd), self._bare(back)
        w = self._which(cmd)
        return (w, when, cmd, back) if w else None

    @staticmethod
    def _bare(cmd):
        """What power.py was given to run."""
        m = re.fullmatch(r"python3 -S \S*/power\.py (?:when [a-z ]+ for \d+(?: dim)?|dim|undim|back(?: undim)?)( .+)?", cmd)
        try:
            return (shlex.split(m.group(1) or "") or [""])[0] if m else cmd
        except ValueError:
            return cmd

    def _found(self, c):
        """{what: [(its listener, when, its command, what puts it back)]}"""
        out = {}
        for b in c.blocks("listener"):
            got = self._read(b)
            if got:
                out.setdefault(got[0], []).append((b, *got[1:]))
        return out

    def _times(self, found, w):
        """{state: (after how many seconds, its command)}: the first that's for it."""
        out = {}
        for b, when, cmd, _back in found.get(w, []):
            for s in when:
                out.setdefault(s, (int(float(b.get("timeout", 0) or 0)), cmd))
        return out

    def load(self, ctx):
        locks = ctx["lock"]["can"]
        states = P.STATES if P.batteries() else ("ac",)
        u, prog, name = program("idle", "start", "Sleep", ctx, ["hypridle"])
        specs, v = [prog], {prog["key"]: name}
        c = Conf(_text(self.path()))
        if u["can"]:
            found = self._found(c)
            times = {w: self._times(found, w) for w in self.WHAT}
            sleeps = self._can_hibernate()
        chosen, modes, bright = P.chosen(), P.modes() if len(states) > 1 else [], P.bright() if len(states) > 1 else None
        for s in states:
            G = f"Sleep, {STATE_WORDS[s]}" if len(states) > 1 else "Sleep"
            if s == "low" and (u["can"] or modes or bright is not None):
                specs.append(_s("idle/low/at", "start", G, "Starts below", "Elsewhere", sub="The Time orb's Battery low", page="time",
                                read=lambda: f"{P.low_at()}%"))
                v["idle/low/at"] = P.low_at()

            def add(what, name, kind, value, everyday=True, s=s, G=G, **kw):
                specs.append(_s(f"idle/{s}/{what}", "start", G, name, kind, everyday, **kw))
                v[f"idle/{s}/{what}"] = value
            if u["can"]:
                n = {w: times[w].get(s, (0, ""))[0] for w in self.WHAT}
                if shutil.which("brightnessctl") or n["dim"]:
                    add("dim", "Dim the screen after", "Int", n["dim"], options=after(n["dim"]))
                if locks:
                    add("lock", "Lock after", "Int", n["lock"], options=after(n["lock"]), **({} if len(states) > 1 else {"G": "Lock screen"}))
                add("dark", "Turn the screen off after", "Int", n["dark"], options=after(n["dark"]))
                add("sleep", "Sleep after", "Int", n["sleep"], options=after(n["sleep"]))
                if s == "low" and sleeps:
                    deep = "hibernate" in times["sleep"].get(s, (0, ""))[1]
                    add("deep", "Hibernate instead of sleeping", "Bool", deep, sub="Uses no power. It takes longer to come back")
            mine = chosen.get(s, {})
            if modes:
                add("mode", "Power mode", "String", mine.get("mode", ""), s == "low", options=[["Leave it", ""]] + [[MODE_WORDS[m], m] for m in modes],
                    sub="Yours comes back afterwards")
            if bright is not None:
                b = int(mine.get("bright") or 0)
                add("bright", "Screen brightness", "Int", b, s == "low", options=[["Leave it", 0]] + [[f"{x}%", x] for x in sorted({10, 20, 30, 40, 50, 60, 70, 80, 90, 100} | ({b} if b else set()))],
                    sub="Yours comes back afterwards")
        if u["can"] and locks:
            L = "Lock screen"
            m = re.search(r"--grace[ =](\d+)", c.get("general:lock_cmd", ""))
            specs += [_s("idle/wake", "start", L, "Lock when it sleeps", "Bool"),
                      _s("idle/grace", "start", L, "No password for the first", "Int", False, min=0, max=60, unit="s", sub="After it locks by itself")]
            v["idle/wake"], v["idle/grace"] = "lock" in c.get("general:before_sleep_cmd", ""), int(m.group(1)) if m else 0
        return specs, v

    @staticmethod
    def _can_hibernate():
        ok, said = _run(["busctl", "--system", "call", "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "CanHibernate"], 3)
        return ok and '"yes"' in said

    def hidden(self, key, value):
        if key == "idle/grace":
            return not any(value(f"idle/{s}/lock") for s in P.STATES)
        return key == "idle/low/deep" and not value("idle/low/sleep")

    def save(self, changes, now):
        bad = []
        fits = {k: x for k, x in changes.items() if k.split("/")[-1] in ("mode", "bright")}
        if fits:
            d = P.chosen()
            for k, x in fits.items():
                _i, s, what = k.split("/")
                d.setdefault(s, {})[what] = x
            remember("power", {s: {k: x for k, x in m.items() if x} for s, m in d.items()})
            self.look_after()
        dims = any(x.get("bright") for x in P.chosen().values())
        asks = dims and any(now.get(f"idle/{s}/dim") for s in P.STATES)
        if len(fits) < len(changes) or asks and any(k.endswith("/bright") for k in fits):
            bad += self._timers({**changes}, {**now, **changes}, dims)
        return bad

    @staticmethod
    def look_after():
        """The power mode and brightness, now and from now on."""
        _run(["python3", "-S", POWER, "fits"], 10)
        try:
            subprocess.Popen(["python3", "-S", POWER, "watch"], start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        HS.write()

    @staticmethod
    def _asks_itself():
        """hypridle 0.1.8 asks before it does something, and again every so often while you're away."""
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", _run(["hypridle", "--version"], 3)[1])
        return bool(m) and tuple(map(int, m.groups())) >= (0, 1, 8)

    def _timers(self, changes, v, dims):
        """dims: the brightness changes by itself too, so what dims the screen has to know."""
        new = not os.path.isfile(self.path())
        c = Conf(_text(self.path()) or "# Orb-it wrote this (Hyprspace, Startup): what happens when you're away. Change it there, or here.\n")
        states = [s for s in P.STATES if f"idle/{s}/sleep" in v]
        if new:
            c.add("general", [("after_sleep_cmd", ON, "the screen comes back on without a second key")])
        if v.get("idle/wake") or any(v.get(f"idle/{s}/lock") for s in states):   # (what locking is, for the timers, for sleeping, and for anything that asks)
            grace = int(v.get("idle/grace") or 0)
            had = c.get("general:lock_cmd", "")
            if not had or "idle/grace" in changes and "hyprlock" in had:
                c.set("general:lock_cmd", "pidof hyprlock || hyprlock" + (f" --grace {grace}" if grace else ""))
            PARTS["lock"].ready()
        if "idle/wake" in changes:
            c.set("general:before_sleep_cmd", "loginctl lock-session" if changes["idle/wake"] else "")
        for w in self.WHAT:
            if any(k.split("/")[-1] == w or w == "sleep" and k.endswith("/deep") for k in changes) or w == "dim" and dims:
                self._lay(c, w, states, changes, v, dims and w == "dim")
        _put(self.path(), c.text())
        at_login("hypridle")
        try:
            os.rmdir(P.DIMMED)
        except OSError:
            pass
        return [] if again("hypridle") else ["the timers (hypridle didn't start)"]

    def _lay(self, c, w, states, changes, v, wrap):
        """One listener for each different time (one in all when they're the same), in the place of the ones that were there."""
        about, usual, usual_back = self.WHAT[w]
        found, times = self._found(c).get(w, []), self._times(self._found(c), w)
        own = {s: x[1] for s, x in times.items()}
        cmd0, back = (found[0][2], found[0][3]) if found else (usual, usual_back)
        want = {}
        for s in states:
            n = int(v.get(f"idle/{s}/{w}") or 0)
            cmd = own.get(s, cmd0)
            if w == "sleep":
                if s != "low" and "hibernate" in cmd and s not in own:
                    cmd = usual
                if f"idle/{s}/deep" in v and v[f"idle/{s}/deep"] != ("hibernate" in cmd):
                    cmd = "systemctl hibernate" if v[f"idle/{s}/deep"] else usual
            if n:
                want.setdefault((n, cmd), []).append(s)
        plain = len(want) == 1 and len(next(iter(want.values()))) == len(states)
        first = found[0][0] if found else None
        if plain and found and found[0][1] == P.STATES and not wrap and first.get("on-timeout") == next(iter(want))[1]:
            c.put(first, "timeout", next(iter(want))[0])   # (as you wrote it, with another time)
            return
        itself = self._asks_itself()
        left = len(found)
        for (n, cmd), when in sorted(want.items()):
            ask = "" if plain else f"{ASK} on {' '.join(when)} for {n}"
            back_, dim = back, w == "dim" and bool(back) and (wrap or not plain)
            if ask and not itself:
                cmd = f"{ASK} when {' '.join(when)} for {n} {'dim ' if dim else ''}{shlex.quote(cmd)}"
                back_ = f"{ASK} back" + (f" {'undim ' if dim else ''}{shlex.quote(back)}" if back else "")
            elif dim:
                cmd, back_ = f"{ASK} dim {shlex.quote(cmd)}", f"{ASK} undim {shlex.quote(back)}"
            keys = [("timeout", n)] + ([("condition_cmd", ask), ("condition_retry", 30)] if ask and itself else []) + \
                [("on-timeout", cmd)] + ([("on-resume", back_)] if back_ else [])
            says = about if plain else f"{about}, {' or '.join(STATE_WORDS[s] for s in when)}"
            extra = [(k, x) for k, x in ((k, first.get(k)) for k in ("ignore_inhibit",)) if x is not None] if first is not None else []
            c.add("listener", keys + extra, says)
        for _ in range(left):                              # (the ones that were there come first)
            c.drop(self._found(c)[w][0][0])


# ================================================================== night light
def place():
    """(latitude, longitude): the Time orb's place for the weather, or the main city of your time zone. None if neither."""
    try:
        d = json.loads(_text(os.path.join(CONF, "time-orb", "settings.json")) or "{}")
        p = d.get("weather_place") or {}
        if "lat" in p and "lon" in p:
            return float(p["lat"]), float(p["lon"])
    except (ValueError, TypeError, AttributeError):
        pass
    tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
    for t in ("/usr/share/zoneinfo/zone1970.tab", "/usr/share/zoneinfo/zone.tab"):
        for l in _text(t).split("\n"):
            p = l.split("\t")
            if len(p) > 2 and p[2] == tz:
                m = re.fullmatch(r"([+-])(\d\d)(\d\d)(\d\d)?([+-])(\d\d\d)(\d\d)(\d\d)?", p[1])
                if m:
                    a = int(m[2]) + int(m[3]) / 60 + int(m[4] or 0) / 3600
                    b = int(m[6]) + int(m[7]) / 60 + int(m[8] or 0) / 3600
                    return (a if m[1] == "+" else -a), (b if m[5] == "+" else -b)
    return None


def sun(day=None, at=None, tz=None):
    """("HH:MM" sunset, "HH:MM" sunrise) there today, or None (no place, or the sun doesn't rise or set)."""
    at = at or place()
    if at is None:
        return None
    day = day or datetime.date.today()
    g = 2 * math.pi / 365 * (day.timetuple().tm_yday - 1 + 0.5)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    d = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    la = math.radians(at[0])
    x = math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(d)) - math.tan(la) * math.tan(d)
    if not -1 < x < 1:
        return None
    ha = math.degrees(math.acos(x))
    noon = datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.timezone.utc) + datetime.timedelta(minutes=720 - 4 * at[1] - eq)
    return tuple((noon + datetime.timedelta(minutes=m)).astimezone(tz).strftime("%H:%M") for m in (4 * ha, -4 * ha))


class Night:
    USUAL = {"night/on": False, "night/when": "times", "night/from": "20:00", "night/to": "07:00", "night/warm": 4000, "night/day": 6500}

    def path(self):
        return _here("hyprsunset.conf")

    def files(self, changes):
        return [self.path()]

    @staticmethod
    def _parts(c):
        """(the evening's profile, the day's), either None."""
        ps = [b for b in c.blocks("profile")]
        warm = [b for b in ps if not yes(b.get("identity", "false"))]
        night = min(warm, key=lambda b: int(float(b.get("temperature", 6000)))) if warm else None
        if night is not None and int(float(night.get("temperature", 6000))) >= 6500:
            night = None
        rest = [b for b in ps if b is not night]
        return night, next((b for b in rest if yes(b.get("identity", "false"))), None) or (max(rest, key=lambda b: int(float(b.get("temperature", 6000)))) if rest else None)

    @staticmethod
    def _clock(t, d):
        m = re.fullmatch(r"\s*(\d{1,2}):(\d{1,2})\s*", t or "")
        return f"{int(m[1]):02d}:{int(m[2]):02d}" if m else d

    def values(self):
        kept = remembered("night", {})
        v = {**self.USUAL, **{k: x for k, x in kept.items() if k in self.USUAL}}
        if not kept and sun():
            v["night/when"] = "sun"
        night, day = self._parts(Conf(_text(self.path())))
        v["night/on"] = night is not None
        if night is not None:
            v["night/warm"] = int(float(night.get("temperature", 6000)))
            if day is None:
                v["night/when"] = "always"
            else:
                v["night/from"], v["night/to"] = self._clock(night.get("time"), v["night/from"]), self._clock(day.get("time"), v["night/to"])
                v["night/day"] = 6500 if yes(day.get("identity", "false")) else int(float(day.get("temperature", 6500)))
                if kept.get("night/when") != "sun":
                    v["night/when"] = "times"
        return v

    def load(self, ctx):
        G = "Night light"
        u, prog, name = program("night", "screens", G, ctx, ["hyprsunset"])
        if not u["can"]:
            return [prog], {prog["key"]: name}
        whens = ([["Sunset to sunrise", "sun"]] if sun() else []) + [["Set times", "times"], ["Always", "always"]]
        return [prog, _s("night/on", "screens", G, "Night light", "Bool", sub="Warmer colours in the evening"),
                _s("night/when", "screens", G, "When", "String", options=whens),
                _s("night/from", "screens", G, "From", "Time"), _s("night/to", "screens", G, "To", "Time"),
                _s("night/warm", "screens", G, "Colour at night", "Int", min=1000, max=6400, step=100, unit="K", sub="Lower is warmer"),
                _s("night/day", "screens", G, "Colour in the day", "Int", False, min=3000, max=6500, step=100, unit="K")], {prog["key"]: name, **self.values()}

    def hidden(self, key, value):
        return key in ("night/from", "night/to") and value("night/when") != "times" or key == "night/day" and value("night/when") == "always"

    def try_out(self, changes, now):
        """The colour, as it would look at night."""
        if "hyprsunset" not in running():
            return
        v = {**now, **changes}
        new = v["night/on"] and any(changes.get(k, now.get(k)) != now.get(k) for k in ("night/on", "night/warm"))
        _run(["hyprctl", "hyprsunset", *(["temperature", str(int(v["night/warm"]))] if new else ["reset"])], 3)

    def _write(self, v):
        c = Conf(_text(self.path()) or "# Orb-it wrote this (Hyprspace, Screens): the night light. Change it there, or here.\n")
        a, z = (sun() or (v["night/from"], v["night/to"])) if v["night/when"] == "sun" else (v["night/from"], v["night/to"])
        when, on = v["night/when"], v["night/on"]
        at = {n: next((i for i, b in enumerate(c.blocks("profile")) if x is not None and b.a == x.a), None) for n, x in zip(("night", "day"), self._parts(c))}

        def one(n, keys, gone):
            """The night's profile, or the day's, with these (made if there's none)."""
            if at[n] is None:
                c.add("profile", keys, n)
                at[n] = len(c.blocks("profile")) - 1
            b = c.blocks("profile")[at[n]]
            for k in gone:
                b = c.take(b, k)
            for k, x in keys:
                b = c.put(b, k, x)
        if on:
            one("night", [("time", "0:00" if when == "always" else a), ("temperature", int(v["night/warm"]))], ["identity"])
        if not on or when != "always":
            plain = not on or v["night/day"] >= 6500
            one("day", [("time", z if on else "0:00"), ("identity", "true") if plain else ("temperature", int(v["night/day"]))], ["temperature" if plain else "identity"])
        extra = "day" if on and when == "always" else "night" if not on else None
        if extra and at[extra] is not None:
            c.drop(c.blocks("profile")[at[extra]])
        t = c.text()
        if t != _text(self.path()):
            _put(self.path(), t)
            return True
        return False

    def save(self, changes, now):
        v = {**self.USUAL, **{k: x for k, x in now.items() if k in self.USUAL}, **changes}
        remember("night", {k: v[k] for k in self.USUAL if k != "night/on"})
        self._write(v)
        if v["night/on"]:
            at_login("hyprsunset")
        elif "hyprsunset" not in running():
            return []
        return [] if again("hyprsunset") else ["the night light (hyprsunset didn't start)"]

    def today(self):
        """Sunset moves a little every day: today's times, when that's what it goes by. True if they changed by much."""
        v = self.values()
        if not v["night/on"] or v["night/when"] != "sun":
            return False
        s = sun()
        if s is None or all(abs(_min(x) - _min(y)) < 4 for x, y in zip(s, (v["night/from"], v["night/to"]))):
            return False
        return self._write(v)


def _min(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


PARTS = {"wallpaper": Wallpaper(), "night": Night(), "lock": Lock(), "idle": Idle()}
ORDER = ("wallpaper", "night", "lock", "idle")             # (the timers offer to lock, so after the lock)


def part(key):
    p = key.split("/")
    p = p[1] if p[0] == "program" and len(p) > 1 else p[0]
    return p if "/" in key and p in PARTS else None


def load():
    """(every setting of these, {key: value})."""
    ctx, specs, v = {}, [], {}
    for n in ORDER:
        try:
            s, x = PARTS[n].load(ctx)
        except Exception as e:                             # (one that can't be read doesn't take the page with it)
            print(f"Hyprspace: {n}: {e!r}", file=sys.stderr)
            ctx.setdefault("lock", {"can": False})
            continue
        specs += s
        v.update(x)
    specs.sort(key=lambda s: s["key"] == "lock/now")       # (trying it comes last in its card)
    return specs, v


def _sorted(changes):
    out = {}
    for k, v in changes.items():
        if part(k) and not k.startswith("program/"):
            out.setdefault(part(k), {})[k] = v
    return out


def files(changes):
    return [f for n, c in _sorted(changes).items() for f in PARTS[n].files(c) if os.path.isfile(f)]


def try_out(changes, now):
    for n, c in _sorted(changes).items():
        if hasattr(PARTS[n], "try_out"):
            PARTS[n].try_out(c, now)


def save(changes, now):
    bad = []
    mine = _sorted(changes)
    for n in ORDER:
        if n in mine:
            try:
                bad += PARTS[n].save(mine[n], now)
            except Exception as e:
                bad.append(f"{ {'wallpaper': 'the wallpaper', 'night': 'the night light', 'lock': 'the lock screen', 'idle': 'the timers'}[n]} ({str(e)[:120]})")
    return bad


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "start":                                    # (at login: what Orb-it was asked to start)
        PARTS["night"].today()
        print("\n".join(p for p in HS.settings().get("programs") or [] if re.fullmatch(r"[\w-]+", p)))
    elif what == "sun":
        if PARTS["night"].today() and "hyprsunset" in running():
            again("hyprsunset")
    elif what == "lock-file":
        PARTS["lock"].ready()
    else:
        sys.exit(__doc__)
