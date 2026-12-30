"""What the touchpad's swipes and pinches do, for Orb-it's K-space page. KDE's own can't be changed, so they're only shown;
the others are done by a small KWin script Orb-it brings (orb-it/kwin-gestures), which presses one of KDE's global
shortcuts for each. They're in kwinrc: [Script-orbit-gestures] Gestures, as FINGERS:DIRECTION:COMPONENT:SHORTCUT|…

  gestures(cache)      [{"id", "fingers", "dir", "act", "arg", "mods", "place", "can_go"}]; act is "COMPONENT:SHORTCUT"
  save(want)           what didn't work, or None
  clash(gs), words(g), fresh(gs), does()"""
import os
import shutil

import kde_space as K

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
FROM = os.path.join(C, "orb-it", "kwin-gestures")
NAME = "orbit-gestures"
SECT = "Script-" + NAME
DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(K.HOME, ".local", "share")
FINGERS = (3, 5)
MODS, LEADS, FIXED = [], {}, "KDE's own"
SAID = "Swipes and pinches on the touchpad. KDE's own stay as they are, and come first here. Add others beside them."
DIRS = [["Left", "left"], ["Right", "right"], ["Up", "up"], ["Down", "down"], ["Pinch together", "pinchin"], ["Spread apart", "pinchout"]]
WAYS = DIRS + [["Sideways", "horizontal"], ["Up and down", "vertical"], ["Pinch, in or out", "pinch"]]
DOES = [["Maximize the window", "kwin:Window Maximize"], ["Full screen", "kwin:Window Fullscreen"], ["Minimize the window", "kwin:Window Minimize"],
        ["Close the window", "kwin:Window Close"], ["Show it on every workspace", "kwin:Window On All Desktops"], ["Show the desktop", "kwin:Show Desktop"],
        ["Show every window", "kwin:ExposeAll"], ["Overview", "kwin:Overview"], ["Grid of workspaces", "kwin:Grid View"],
        ["Next workspace", "kwin:Switch to Next Desktop"], ["Previous workspace", "kwin:Switch to Previous Desktop"], ["Edit the tiles", "kwin:Edit Tiles"],
        ["Lock the screen", "ksmserver:Lock Session"]]
KDES = [(3, "horizontal", "Change workspace"), (3, "vertical", "Change workspace"), (4, "horizontal", "Change workspace"), (4, "up", "Overview"),
        (4, "down", "Grid of workspaces"), (3, "pinch", "Zoom (newer Plasma)")]


def does():
    """What a gesture can do: KWin's own, and everything with a global shortcut of its own (the orbs, Mission Control, your commands)."""
    from kde_more import DATAS, _desktop
    out = []
    for g in K._parse(os.path.join(K.CONF, "kglobalshortcutsrc")):
        p = g.split("][")
        if len(p) != 2 or p[0] != "services" or not p[1].endswith(".desktop") or ":" in p[1] or "|" in p[1]:
            continue
        f = next((x for x in (os.path.join(d, "applications", p[1]) for d in DATAS) if os.path.isfile(x)), None)
        d = _desktop(f) if f else {}
        name = d.get("Name") or ""
        if name:
            out.append([{"ulauncher": "Mission Control"}.get(name, name), f"{p[1]}:_launch"])
    return DOES + sorted((x for x in out if x[1] not in [o[1] for o in DOES]), key=lambda x: x[0].lower())


def gestures(cache=None):
    raw = K._raw({} if cache is None else cache, "kwinrc", SECT, "Gestures") or ""
    out = [{"id": f"kde-{i}", "fingers": f, "dir": d, "act": "own", "arg": what, "mods": "", "place": "fixed", "can_go": False}
           for i, (f, d, what) in enumerate(KDES)]
    for i, g in enumerate(raw.split("|")):
        p = g.split(":")
        if len(p) == 4 and p[0].isdigit() and p[1] in [d[1] for d in DIRS]:
            out.append({"id": f"{i}-{g}", "fingers": int(p[0]), "dir": p[1], "act": f"{p[2]}:{p[3]}", "arg": "", "mods": "", "place": "block", "can_go": True})
    return out


def clash(gs):
    """Two that are the same movement, or None."""
    ways = {"horizontal": ("left", "right"), "vertical": ("up", "down"), "pinch": ("pinchin", "pinchout")}
    for i, b in enumerate(gs):
        for a in gs[:i]:
            if a["fingers"] == b["fingers"] and set(ways.get(a["dir"], (a["dir"],))) & set(ways.get(b["dir"], (b["dir"],))):
                return a, b
    return None


def words(g, does=()):
    d = next(x[0] for x in WAYS if x[1] == g["dir"])
    return f"{g['fingers']} fingers, {d[0].lower() + d[1:]}", g["arg"] if g["act"] == "own" else \
        next((x[0] for x in [*does, *DOES] if x[1] == g["act"]), g["act"].partition(":")[2])


def fresh(gs):
    """A new one: a way that's still free."""
    for f, d, act in ((4, "pinchin", "kwin:Window Minimize"), (4, "pinchout", "kwin:Window Maximize"), (5, "up", "kwin:ExposeAll"), (5, "down", "kwin:Show Desktop"),
                      (5, "left", "kwin:Switch to Next Desktop"), (5, "right", "kwin:Switch to Previous Desktop"), (5, "pinchin", "kwin:Window Close"),
                      (5, "pinchout", "kwin:Window Fullscreen")):
        g = {"id": "", "fingers": f, "dir": d, "act": act, "arg": "", "mods": "", "place": "new", "can_go": True}
        if not clash([*gs, g]):
            return g
    return {"id": "", "fingers": 5, "dir": "up", "act": "kwin:Overview", "arg": "", "mods": "", "place": "new", "can_go": True}


def _script(method, *a):
    return K._call("/Scripting", "org.kde.kwin.Scripting", method, "(s)" if a else None, a, "(b)" if a else None)


def save(want):
    mine = [g for g in want if g["place"] != "fixed"]
    two = clash(want)
    if two:
        return f"the gestures: two are the same movement ({words(two[1])[0]})"
    to = os.path.join(DATA, "kwin", "scripts", NAME)
    if mine:
        tmp = to + ".new"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(FROM, tmp)
        shutil.rmtree(to, ignore_errors=True)
        os.rename(tmp, to)
    line = "|".join(f"{g['fingers']}:{g['dir']}:{g['act']}" for g in mine)
    for sect, key, text in ((SECT, "Gestures", line or None), ("Plugins", NAME + "Enabled", "true" if mine else "false")):
        ok, why = K._write({"file": "kwinrc", "sect": sect, "k": key}, text)
        if not ok:
            return f"the gestures ({why or 'no reason given'})"
    try:
        _script("unloadScript", NAME)                      # (so it reads them again)
        _script("start")
        if mine and not _script("isScriptLoaded", NAME)[0]:
            return "the gestures: KWin didn't start them. They may work after you log in again"
    except Exception:
        return "the gestures yet: they start at your next login, since KWin didn't answer"
    return None
