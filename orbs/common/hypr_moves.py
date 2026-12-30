"""Each animation, and the touchpad's gestures, for Orb-it's Hyprspace page. Lines in your Hyprland config: hl.curve,
hl.animation and hl.gesture. hypr_space finds the files, checks the result and writes it.

  animations(texts)                  ({name: {"own", "on", "ms", "curve", "style"}}, {curve: how it moves})
  with_animations(texts, want, was)  the files with them as wanted
  tries(want)                        the same as Lua to run now, to see them before saving
  gestures(texts)                    [{"id", "fingers", "dir", "act", "arg", "mods", "place", "can_go"}]
  with_gestures(texts, want, was)
  clash(want)                        two that can't both be

An animation that isn't its own ("own": False) goes as the one it belongs to does. A curve is {"type": "bezier",
"points": [x1, y1, x2, y2]} or {"type": "spring", "mass", "stiffness", "damping"} (a spring takes as long as it takes)."""
import copy
import hashlib
import os
import re

import hypr_apps as A
import hypr_lines as HL
import hypr_setup as HS
import orb_desktop as DT

# name, in words, the one it goes by, for every day, the styles it can have
WIN = [["Grow", "popin"], ["Slide in", "slide"], ["Slide in from the left", "slide left"], ["Slide in from the right", "slide right"],
       ["Slide in from the top", "slide top"], ["Slide in from the bottom", "slide bottom"], ["GNOME's way", "gnomed"]]
SPACE = [["Slide", "slide"], ["Slide up and down", "slidevert"], ["Fade", "fade"], ["Slide a little and fade", "slidefade"],
         ["Up and down a little, and fade", "slidefadevert"]]
LAYER = [["Fade", "fade"], ["Slide", "slide"], ["Grow", "popin"]]
ANGLE = [["Once", "once"], ["Round and round", "loop"]]
TREE = [
    ("global", "Everything", None, True, []),
    ("windows", "Windows", "global", True, WIN), ("windowsIn", "Opening", "windows", True, WIN), ("windowsOut", "Closing", "windows", True, WIN),
    ("windowsMove", "Moving and resizing", "windows", True, WIN),
    ("workspaces", "Changing workspace", "global", True, SPACE), ("workspacesIn", "The one that comes", "workspaces", False, SPACE),
    ("workspacesOut", "The one that goes", "workspaces", False, SPACE),
    ("specialWorkspace", "The special workspace", "workspaces", True, SPACE), ("specialWorkspaceIn", "Coming", "specialWorkspace", False, SPACE),
    ("specialWorkspaceOut", "Going", "specialWorkspace", False, SPACE),
    ("layers", "Panels, menus and the launcher", "global", True, LAYER), ("layersIn", "Opening", "layers", False, LAYER),
    ("layersOut", "Closing", "layers", False, LAYER),
    ("fade", "Fading", "global", True, []), ("fadeIn", "Windows opening", "fade", False, []), ("fadeOut", "Windows closing", "fade", False, []),
    ("fadeSwitch", "Changing which window is in use", "fade", False, []), ("fadeShadow", "Shadows", "fade", False, []), ("fadeGlow", "Glows", "fade", False, []),
    ("fadeDim", "Dimming", "fade", False, []), ("fadeLayers", "Panels and menus", "fade", False, []), ("fadeLayersIn", "Opening", "fadeLayers", False, []),
    ("fadeLayersOut", "Closing", "fadeLayers", False, []), ("fadePopups", "Pop-ups", "fade", False, []), ("fadePopupsIn", "Opening", "fadePopups", False, []),
    ("fadePopupsOut", "Closing", "fadePopups", False, []), ("fadeDpms", "The screen turning on and off", "fade", False, []),
    ("border", "Border colours", "global", True, []), ("borderangle", "Borders turning round", "global", False, ANGLE),
    ("shadowangle", "Shadows turning round", "global", False, ANGLE), ("glowangle", "Glows turning round", "global", False, ANGLE),
    ("zoomFactor", "Zooming", "global", False, []), ("monitorAdded", "A screen plugged in", "global", False, []),
]
NODE = {t[0]: t for t in TREE}
ALONE = ("global", "borderangle", "shadowangle", "glowangle")      # (nothing above them counts: off unless they're turned on)
B = lambda *p: {"type": "bezier", "points": list(p)}
CURVES = [("orbit-soft", "Soft landing", B(0.23, 1, 0.32, 1)), ("orbit-even", "Even", B(0, 0, 1, 1)), ("orbit-ease", "Slow, fast, slow", B(0.65, 0.05, 0.36, 1)),
          ("orbit-quick", "Quick start", B(0.15, 0, 0.1, 1)), ("orbit-over", "A little too far, and back", B(0.05, 0.9, 0.1, 1.08)),
          ("orbit-springy", "Springy", {"type": "spring", "mass": 1, "stiffness": 238, "damping": 24}),
          ("orbit-bouncy", "Bouncy", {"type": "spring", "mass": 1, "stiffness": 260, "damping": 14})]
KNOWN = {n: c for n, _w, c in CURVES}
OWN = "orbit-own-"                                         # (one shaped by hand: orbit-own-windows)
USUAL = {"default": B(0, 0.75, 0.15, 1), "linear": B(0, 0, 1, 1)}      # (Hyprland's own)
MOTION, GESTURES = ("motion", "Each animation"), ("input", "What gestures do")      # (their headings in the block)
_tried = set()                                             # those Hyprland was told of without the config saying so
ANIM_LINE = re.compile(r"^hl\.(?:animation\(\{ .* \}\)|curve\(\"(?:\\.|[^\"\\])*\", \{ .* \}\))\s*(--.*)?$")
GEST_LINE = re.compile(r"^hl\.gesture\(\{ .* \}\)\s*(--.*)?$")
ANIMATION = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*animation)\s*([({])|(require)\s*\(?\s*(?=x))")
GESTURE = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*gesture)\s*([({])|(require)\s*\(?\s*(?=x))")
CURVE = re.compile(r"(?<![\w.:])hl\s*\.\s*curve\s*(\()\s*(x+)\s*,\s*(\{)")


def _E():
    return A._E()


# ================================================================== animations
def _style(name, style):
    """(which of its styles, the percent with it or None); a style that isn't one of those stays as it is."""
    m = re.fullmatch(r"(.*?)\s*(\d+)%", style or "")
    s, pc = (m.group(1).strip(), int(m.group(2))) if m else (style or "", None)
    s = {"slidefadevert": "slidefadevert", "gnome": "gnomed", "slide vert": "slidevert"}.get(s, s)
    return s, pc


def curves(texts):
    """{name: how it moves}: those Hyprland has, and those your config gives plainly."""
    out = dict(USUAL)
    h = DT.hypr()
    got = h.json("animations") if h is not None else None
    if isinstance(got, list) and len(got) > 1:
        for c in got[1]:
            if c.get("name") and all(k in c for k in ("X0", "Y0", "X1", "Y1")):
                out[c["name"]] = B(*(round(float(c[k]), 3) for k in ("X0", "Y0", "X1", "Y1")))
    E = _E()
    E._tables(texts, ANIMATION)                            # (reads every file the config loads)
    for path in list(texts):
        text = texts[path]
        mask = HL._mask(text)
        for m in CURVE.finditer(mask):
            name = E._value(text[m.start(2):m.end(2)])
            try:
                v = E._value(text[m.start(3):HL._close(mask, m.start(3)) + 1])
            except HL.CantEdit:
                continue
            if not isinstance(name, str) or not isinstance(v, dict):
                continue
            p = v.get("points")
            if v.get("type") == "spring" and all(isinstance(v.get(k), (int, float)) for k in ("mass", "stiffness")):
                out[name] = {"type": "spring", "mass": v["mass"], "stiffness": v["stiffness"], "damping": v.get("damping", v.get("dampening", 10))}
            elif isinstance(p, dict) and all(isinstance(p.get(i), dict) and all(isinstance(p[i].get(j), (int, float)) for j in "12") for i in "12"):
                out[name] = B(p["1"]["1"], p["1"]["2"], p["2"]["1"], p["2"]["2"])
    return out


def animations(texts):
    h = DT.hypr()
    got = h.json("animations") if h is not None else None
    if not isinstance(got, list) or not got or not isinstance(got[0], list):
        return None, {}
    v, said = {}, _sites(texts)
    for a in got[0]:
        if a.get("name") not in NODE:
            continue
        curve = str(a.get("bezier") or "default")
        n = a["name"]
        v[n] = {"own": n in ALONE or (n in said if n in _tried else bool(a.get("overridden"))), "on": bool(a.get("enabled")),
                        "ms": max(10, round(float(a.get("speed") or 1) * 100)), "curve": curve.removeprefix("spring:"), "spring": curve.startswith("spring:"),
                        "style": str(a.get("style") or "")}
    known = curves(texts)
    for n, a in v.items():                                 # (to the thousandth, as it's written: Hyprland says hundredths)
        a["style"] = a["style"] if NODE[n][4] else ""
    settle(v)                                              # (of one that goes as another, Hyprland only says that it does)
    return {**{n: v[n] for n in NODE if n in v}, "curves": {n: c for n, c in known.items() if n.startswith(OWN)}}, known


def stuck(texts):
    """Those your config sets in a way Orb-it can't take out."""
    return [n for n, sites in _sites(texts).items() if any(not s["block"] and (not s["plain"] or not s["span"]) for s in sites)]


def _alike(a, b):
    """Two curves nobody could tell apart."""
    if a["type"] != b["type"]:
        return False
    if a["type"] == "spring":
        return all(abs(a[k] - b[k]) <= 0.03 * b[k] for k in ("mass", "stiffness", "damping"))
    return all(abs(x - y) < 0.011 for x, y in zip(a["points"], b["points"]))


def choices(known):
    """The curves to choose from: [[in words, name, springs?]]. One of yours that moves as one of Orb-it's stands for it."""
    out, taken = [], set()
    for n, words, c in CURVES:
        same = n if n in known else next((k for k, x in known.items() if _alike(x, c) and k not in taken), n)
        taken.add(same)
        out.append([words, same, c["type"] == "spring"])
    plain = lambda n: re.sub(r"(?<=[a-z])(?=[A-Z])|[_-]", " ", n).capitalize()
    return out + [[plain(n) if n != "default" else "Hyprland's own", n, c["type"] == "spring"] for n, c in known.items()
                  if n not in taken and not n.startswith(("orbit-", OWN)) and not any(_alike(c, k) for k in KNOWN.values())]


def under(v, name):
    """Those below it that go their own way, whatever it does."""
    out = []
    for n in NODE:
        up = NODE[n][2]
        while up not in (None, name):
            up = NODE[up][2]
        if up == name and n in v and v[n]["own"] and n not in ALONE:
            out.append(n)
    return out


def looks(name):
    """The ways it can look: [[in words, the style]]. What goes away shrinks."""
    return [["Shrink", s] if s == "popin" and name.endswith("Out") else [w, s] for w, s in NODE[name][4]]


def turned_on(v, name):
    """How it goes once it's turned on (off, Hyprland only knows that it's off)."""
    if name.endswith("angle"):
        return {**v[name], "on": True, "ms": 5000, "curve": "linear", "spring": False, "style": "loop"}
    up = NODE[name][2]
    a = goes_as(v, up) if up else {"ms": 800, "curve": "default", "spring": False, "style": ""}
    if not a["on"]:
        a = {"ms": 400, "curve": "default", "spring": False, "style": ""}
    return {**v[name], "own": True, "on": True, "ms": a["ms"], "curve": a["curve"], "spring": a["spring"], "style": a["style"] if NODE[name][4] else ""}


def goes_as(v, name):
    """How it goes in the end: its own, or that of the one it belongs to."""
    while name in v and not v[name]["own"] and NODE[name][2] in v:
        name = NODE[name][2]
    return v[name]


def settle(v):
    """Those that go as another, as that one goes now."""
    for n in NODE:
        if n in v and not v[n]["own"]:
            v[n].update({k: x for k, x in goes_as(v, n).items() if k != "own"}, style=goes_as(v, n)["style"] if NODE[n][4] else "")
    return v


def _fields(a):
    if not a["on"]:
        return {"enabled": "false"}
    f = {"enabled": "true", "speed": f"{a['ms'] / 100:g}", "spring" if a["spring"] else "bezier": HL.quote(a["curve"])}
    if a["style"]:
        f["style"] = HL.quote(a["style"])
    return f


def _curve(name, c):
    g = lambda x: f"{x:g}"
    if c["type"] == "spring":
        return f"hl.curve({HL.quote(name)}, {{ type = \"spring\", mass = {g(c['mass'])}, stiffness = {g(c['stiffness'])}, damping = {g(c['damping'])} }})"
    p = c["points"]
    return f"hl.curve({HL.quote(name)}, {{ type = \"bezier\", points = {{ {{ {g(p[0])}, {g(p[1])} }}, {{ {g(p[2])}, {g(p[3])} }} }} }})"


def _anim(name, a):
    return "hl.animation({ " + ", ".join([f"leaf = {HL.quote(name)}"] + [f"{k} = {x}" for k, x in _fields(a).items()]) + " })"


def _whole(name):
    n, up = NODE[name][1], NODE[name][2]
    return n if up in (None, "global") else f"{_whole(up)}: {n[0].lower() + n[1:]}"


def _sites(texts):
    """{animation: where it's written, in order}. One before something your config works out isn't "plain": that may decide."""
    E = _E()
    out = {}
    for path, text, mask, m, a, b, sure, block in E._tables(texts, ANIMATION):
        at = {n: (x, y) for n, x, y in E._items(text, mask, a + 1, b, "", E._Any())}
        leaf = E._value(text[slice(*at["leaf"])]) if "leaf" in at else None
        end = b + 1
        if m.group(2) == "(":
            try:
                end = HL._close(mask, m.start(2)) + 1
            except HL.CantEdit:
                continue
        if not isinstance(leaf, str) or not sure:
            for s in [x for k, l in out.items() if leaf is None or k == leaf for x in l]:
                s["last"] = s["block"]
        if isinstance(leaf, str):
            out.setdefault(leaf, []).append({"path": path, "open": a, "shut": b, "plain": sure and all(E._value(text[x:y]) is not None for x, y in at.values()),
                                             "block": block, "span": A._alone(text, m.start(), end), "at": at, "last": True})
    return out


def _made_before(texts, s, name):
    """Whether that curve is there by the time the line at s is read."""
    if name in USUAL:
        return True
    text = texts[s["path"]]
    mask = HL._mask(text)
    return any(m.start() < s["open"] and _E()._value(text[m.start(2):m.end(2)]) == name for m in CURVE.finditer(mask))


def with_animations(texts, want, was, known):
    """known: the curves there are; want may hold new ones under "curves"."""
    E = _E()
    main = E.main_file()
    mine = {**KNOWN, **known, **(want.get("curves") or {})}
    lines = E.lines_in(texts[main], MOTION)
    leaf_of = lambda l: (re.search(r'^hl\.animation\(\{ leaf = "([^"]*)"', l) or [None, None])[1]
    for n, a in want.items():
        if n == "curves" or n not in NODE or a == was.get(n):
            continue
        sites = _sites(texts).get(n, [])
        s = sites[-1] if sites else None
        if not a["own"]:                                   # (as the one above it: its lines go)
            for s in reversed(sites):
                if not s["block"] and s["plain"] and s["span"]:
                    x, y = s["span"]
                    texts[s["path"]] = texts[s["path"]][:x] + texts[s["path"]][y:]
            texts[main] = E.reblock(texts[main], MOTION, [l for l in E.lines_in(texts[main], MOTION) if leaf_of(l) != n])
            continue
        new = _fields(a)
        if s and s["plain"] and s["last"] and not s["block"] and (not a["on"] or _made_before(texts, s, a["curve"])):
            drops = [k for k in ("bezier", "spring", "style") if k not in new] if a["on"] else []      # (off: what it was stays there)
            t = texts[s["path"]]
            texts[s["path"]], _b = A.edit(t, s["open"], s["shut"], {k: x for k, x in new.items()
                                          if k not in s["at"] or not _same(E._value(t[slice(*s["at"][k])]), E._value(x))}, drops)
            continue
        line = _anim(n, a) + f"  -- {_whole(n)}"
        lines = [l for l in E.lines_in(texts[main], MOTION) if leaf_of(l) != n] + [line]
        texts[main] = E.reblock(texts[main], MOTION, lines)
    lines = E.lines_in(texts[main], MOTION)
    anims = sorted((l for l in lines if leaf_of(l)), key=lambda l: list(NODE).index(leaf_of(l)) if leaf_of(l) in NODE else 99)
    used = {m for l in anims for m in re.findall(r'(?:bezier|spring) = "([^"]*)"', l)}
    have = {m.group(1): l for l in lines for m in [re.match(r'^hl\.curve\("([^"]*)"', l)] if m}
    out = [l for n, l in have.items() if not n.startswith("orbit-")]      # (the curves they need, before them; yours stay)
    for n in sorted(x for x in used if x.startswith("orbit-")):
        given = (want.get("curves") or {}).get(n)
        out.append(_curve(n, given or mine[n]) if given and (n not in have or given != known.get(n)) or n not in have and n in mine else have.get(n) or "")
    new = [l for l in out if l] + anims
    if new != lines:
        texts[main] = E.reblock(texts[main], MOTION, new)
    return texts


def _same(a, b):
    return abs(a - b) < 1e-6 if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool) else a == b


def tries(want):
    """Lua that makes them so for now."""
    v = {n: a for n, a in want.items() if n != "curves"}
    _tried.update(v)
    need = {goes_as(v, n)["curve"] for n in v}
    out = [_curve(c, {**KNOWN, **(want.get("curves") or {})}[c]) for c in sorted(need) if c in KNOWN or c in (want.get("curves") or {})]
    for n in v:
        a = goes_as(v, n)
        st = a["style"] if NODE[n][4] else ""
        out.append(_anim(n, {**a, "style": st}))           # (all of them: one that goes as another has to be told too)
    return out


# ================================================================== gestures
DIRS = [["Sideways", "horizontal"], ["Up and down", "vertical"], ["Any way", "swipe"], ["Left", "left"], ["Right", "right"], ["Up", "up"], ["Down", "down"],
        ["Pinch, in or out", "pinch"], ["Pinch together", "pinchin"], ["Spread apart", "pinchout"]]
SAME = {"l": "left", "r": "right", "u": "up", "top": "up", "t": "up", "d": "down", "bottom": "down", "b": "down", "horiz": "horizontal", "vert": "vertical",
        "zoomin": "pinchin", "zoomout": "pinchout"}
OURS = ("inbox", "system", "workspace", "time", "focus", "close", "mission")      # (Orb-it's own)
DOES = [["Change workspace", "workspace"], ["Show the special workspace", "special"], ["Full screen", "fullscreen"], ["Maximize", "maximize"],
        ["Float the window, or tile it", "float"], ["Move the window", "move"], ["Resize the window", "resize"], ["Close the window", "close"],
        ["Zoom the screen", "zoom"], ["Zoom as you pinch", "zoomlive"], ["Scroll the columns", "scroll_move"],
        *([{"mission": "Open Mission Control", "close": "Close all orbs"}.get(b[0], f"Open the {b[1]}"), "own:" + b[0]] for b in HS.BINDS if b[0] in OURS),
        ["Run a command", "cmd"]]
MODS = [["No key", ""], ["Super", "SUPER"], ["Ctrl", "CTRL"], ["Alt", "ALT"], ["Shift", "SHIFT"]]
FINGERS, FIXED = (3, 5), "Set in your config"
SAID = "What swipes and pinches on the touchpad do. How far and how fast a swipe has to be is in “Gestures and swipes”, with Advanced on."
LEADS = {"special": "Which (empty: the usual one)", "zoom": "How much (2 is twice as big)", "cmd": "The command"}
RUN = re.compile(r'^function ?\( ?\) ?hl\.exec_cmd\( ?("(?:\\.|[^"\\])*") ?\) ?end$')
FIELDS = ("fingers", "direction", "action", "mods", "mode", "zoom_level", "workspace_name")


def _own_cmd(act):
    return next(os.path.join(HS.C, b[2]) for b in HS.BINDS if b[0] == act[4:])


def _g_lua(g):
    f = {"fingers": str(int(g["fingers"])), "direction": HL.quote(g["dir"])}
    if g["mods"]:
        f["mods"] = HL.quote(g["mods"])
    act, arg = g["act"], g["arg"]
    if act == "cmd" or act.startswith("own:"):
        f["action"] = f"function() hl.exec_cmd({HL.quote(arg if act == 'cmd' else _own_cmd(act))}) end"
    elif act == "own":
        pass                                               # (what it does is yours)
    elif act in ("fullscreen", "maximize"):
        f["action"] = '"fullscreen"'
        if act == "maximize":
            f["mode"] = '"maximize"'
    elif act == "zoom":
        f.update(action='"cursor_zoom"', zoom_level=HL.quote(arg or "2"))
    elif act == "zoomlive":
        f.update(action='"cursor_zoom"', mode='"live"')
    elif act == "special":
        f["action"] = '"special"'
        if arg:
            f["workspace_name"] = HL.quote(arg)
    else:
        f["action"] = HL.quote(act)
    return f


def _g_read(text, at):
    """(what it does, with what), or None when it's something of your own."""
    E = _E()
    if "action" not in at:
        return None
    raw = re.sub(r"\s+", " ", text[slice(*at["action"])]).strip()
    get = lambda k: E._value(text[slice(*at[k])]) if k in at else ""
    m = RUN.match(raw)
    if m:
        c = E._value(m.group(1))
        return next((("own:" + a, "") for a in OURS if c == _own_cmd("own:" + a)), ("cmd", c))
    act, mode = E._value(raw), get("mode")
    if act in ("workspace", "resize", "move", "close", "scroll_move"):
        return act, ""
    if act == "special":
        n = get("workspace_name")
        return ("special", n) if isinstance(n, str) else None
    if act == "float" and mode in ("", "toggle"):
        return "float", ""
    if act == "fullscreen":
        return ("maximize" if str(mode).lower().startswith("maximize") else "fullscreen"), ""
    if act in ("cursor_zoom", "cursorZoom"):
        z = get("zoom_level")
        return ("zoomlive", "") if mode == "live" else ("zoom", str(z or "2")) if mode in ("", None) else None
    return None


def _gestures(texts):
    E = _E()
    out, seen = [], {}
    for path, text, mask, m, a, b, sure, block in E._tables(texts, GESTURE):
        end = b + 1
        if m.group(2) == "(":
            try:
                end = HL._close(mask, m.start(2)) + 1
            except HL.CantEdit:
                continue
        whole = text[m.start():end]
        k = hashlib.sha1(whole.encode("utf-8", "surrogateescape")).hexdigest()[:12]
        seen[k] = seen.get(k, 0) + 1
        at = {n: (x, y) for n, x, y in E._items(text, mask, a + 1, b, "", E._Any())}
        val = lambda n: E._value(text[slice(*at[n])]) if n in at else None
        f, d, mods = val("fingers"), val("direction"), val("mods") or ""
        d = SAME.get(str(d).lower(), str(d).lower())
        span = A._alone(text, m.start(), end)
        ours = block and span and bool(GEST_LINE.match(text[span[0]:span[1]].rstrip("\n")))
        does = _g_read(text, at)
        fixed = not sure or not isinstance(f, int) or d not in [x[1] for x in DIRS] or not isinstance(mods, str)
        out.append(({"id": f"{k}-{seen[k]}", "fingers": f if isinstance(f, int) else 0, "dir": d if d in [x[1] for x in DIRS] else "swipe",
                     "act": does[0] if does else "own", "arg": does[1] if does else "", "mods": " ".join(re.findall(r"\w+", mods)).upper(),
                     "place": "fixed" if fixed else "block" if ours else "file", "can_go": bool(sure and (ours or span))},
                    {"path": path, "open": a, "shut": b, "span": span,
                     "more": [f"{n} = {re.sub(chr(10), ' ', E._plain_text(text[x:y])).strip()}" for n, (x, y) in at.items() if n not in (FIELDS if does else FIELDS[:2] + ("mods",))]}))
    return out


def gestures(texts):
    return [g for g, _at in _gestures(texts)]


def _order(gs):
    """As they're read: those in your files, then the block's, the more exact ones first (so they aren't hidden by the wider)."""
    wide = lambda g: 2 if g["dir"] == "swipe" else 1 if g["dir"] in ("horizontal", "vertical", "pinch") else 0
    return [g for g in gs if g["place"] in ("file", "fixed")] + sorted((g for g in gs if g["place"] not in ("file", "fixed")), key=wide)


def clash(gs):
    """Two that can't both be, as Hyprland sees it: (the first, the second), or None. The first one there is keeps the way."""
    ways = lambda d: {"up": "v", "down": "v", "vertical": "v", "left": "h", "right": "h", "horizontal": "h", "swipe": "s"}.get(d, "p")
    whole = {"v": "vertical", "h": "horizontal", "s": "swipe", "p": "pinch"}
    gs = [g for g in _order(gs) if g["fingers"]]           # (0: your config works it out)
    for i, b in enumerate(gs):
        for a in gs[:i]:
            if (a["fingers"], a["mods"]) == (b["fingers"], b["mods"]) and \
                    (a["dir"] in (b["dir"], whole[ways(b["dir"])]) or a["dir"] == "swipe" and ways(b["dir"]) in "vhs"):
                return a, b
    return None


def words(g, _does=()):
    d = next(x[0] for x in DIRS if x[1] == g["dir"])
    act = next((x[0] for x in DOES if x[1] == g["act"]), "Something of your own")
    keys = " + ".join(next((x[0] for x in MODS if x[1] == m), m.capitalize()) for m in g["mods"].split()) + " + " if g["mods"] else ""
    return f"{keys}{g['fingers'] or 'Some'} fingers, {d[0].lower() + d[1:]}", act + (f": {g['arg']}" if g["arg"] else "")


def _g_line(g, more=()):
    how, what = words(g)
    return "hl.gesture({ " + ", ".join([f"{k} = {x}" for k, x in _g_lua(g).items()] + list(more)) + f" }})  -- {how}: {what}".replace("\n", " ")


def with_gestures(texts, want, was):
    E = _E()
    old = {g["id"]: g for g in was}
    main = E.main_file()
    keep = {g["id"]: g for g in want if g["id"]}
    for o in was:
        g = keep.get(o["id"])
        if g == o or o["place"] in ("block", "fixed") and g is not None:
            continue
        at = next((p for x, p in _gestures(texts) if x["id"] == o["id"]), None)
        if at is None or o["place"] == "block":
            continue
        t = texts[at["path"]]
        if g is None:
            if at["span"]:
                texts[at["path"]] = t[:at["span"][0]] + t[at["span"][1]:]
            continue
        now, then = _g_lua(g), _g_lua(o)
        gone = [k for k in then if k not in now] + ([] if g["act"] == "own" else [k for k in ("mode", "zoom_level", "workspace_name") if k not in now])
        texts[at["path"]], _b = A.edit(t, at["open"], at["shut"], {k: x for k, x in now.items() if x != then.get(k)}, gone)
    here = {x["id"]: (texts[p["path"]][p["span"][0]:p["span"][1]].strip(), p["more"], x) for x, p in _gestures(texts) if x["place"] == "block"}
    lines = [here[g["id"]][0] if g["id"] in here and g == old.get(g["id"]) else _g_line(g, here[g["id"]][1] if g["id"] in here else ())
             for g in _order(want) if g["id"] in here or not g["id"]]
    if lines != [x[0] for x in here.values()]:
        texts[main] = E.reblock(texts[main], GESTURES, lines)
    return texts


def fresh(gs):
    """A new one: a way that's still free."""
    for f, d, act in ((3, "horizontal", "workspace"), (3, "vertical", "special"), (4, "horizontal", "workspace"), (4, "up", "own:mission"), (4, "down", "own:close"),
                      (3, "pinch", "fullscreen"), (4, "pinch", "float"), (5, "horizontal", "workspace"), (5, "up", "own:mission")):
        g = {"id": "", "fingers": f, "dir": d, "act": act, "arg": "", "mods": "", "place": "new", "can_go": True}
        if not clash([*copy.deepcopy(gs), g]):
            return g
    return {"id": "", "fingers": 3, "dir": "swipe", "act": "move", "arg": "", "mods": "SUPER", "place": "new", "can_go": True}
