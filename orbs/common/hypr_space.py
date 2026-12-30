"""Hyprland's settings, for Orb-it's Hyprspace page: what each is now, trying a change, and saving it in your config.

  settings()             [{"key", "tab", "group", "name", …}] (hyprspace.json), those your Hyprland has, and any it has that
                         Orb-it doesn't know yet, in Hyprland's own words
  now()                  {key: value}: what Hyprland uses this moment
  try_out({key: value})  Hyprland uses them from now; nothing is written, so reading the config again takes them back
  plan(changes, text)    what the config files would be with those changes: {path: new text}
  save(changes, text)    writes that (a copy of each file is kept first), and Hyprland reads it

A setting your config already gives as a plain value is changed there. Any other goes in the Hyprspace block at the end
of hyprland.lua, between two marker lines, under a heading for its tab and its group. If Hyprland reports a new error,
the files go back as they were.

The screens are one setting, "screens/all" (hypr_screens): each has an hl.monitor({ … }), changed where it stands or added to
the block. Hyprland keeps them only once they're confirmed: put_back() takes the last change back.

Rules for apps ("rules/all") and the programs that start by themselves ("start/programs") are one setting each too (hypr_apps).

Wallpaper, lock screen, sleep timers and night light belong to other programs, each with its own file: those are
hypr_tools' (their keys have a / in them), and are offered, tried and saved along with the rest.

Values: True/False, a number, text, [x, y], a gap (a number, or [top, right, bottom, left]), a colour "#rrggbbaa", a
gradient {"colors": ["#rrggbbaa", …], "angle": degrees}."""
import copy
import json
import os
import re
import shutil
import sys
import time

import hypr_apps as APPS
import hypr_each as EACH
import hypr_moves as MOVES
import hypr_vars as VARS
import hypr_keys as HK
import hypr_lines as HL
import hypr_screens as SC
import hypr_setup as HS
import hypr_tools as HT
import orb_desktop as DT
import screens_guard as GUARD

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = "-- >>> ORB-IT HYPRSPACE: START >>>"
END = "-- <<< ORB-IT HYPRSPACE: END <<<"
INTRO = ["-- Orb-it saves your Hyprspace settings here. You can edit the values too.",
         "-- Please keep these two marker lines, so Orb-it can find the block."]
BAR = "-- " + "=" * 66
OWN = "-- ---- Your own lines ----"
KEEP = "screens/all"               # (once saved, the page asks if the picture is fine, and puts it back if not)
ANIM, GEST = "motion/animations", "input/gestures"
WSPS, DEVS, ENV, PERM = "spaces/each", "input/each", "start/variables", "start/permissions"
WHOLE = (KEEP, "rules/all", "start/programs", ANIM, GEST, WSPS, DEVS, ENV, PERM)      # (settings that are several lines of the config)
LIVE = (ANIM,)                                             # (those of them that are tried out too)
MONITOR = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*monitor)\s*([({])|(require)\s*\(?\s*(?=x))")
CALL = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*config)\s*([({])|(require)\s*\(?\s*(?=x))")
OPENS, SHUTS = {"function", "if", "do", "repeat"}, {"end", "until"}
_known = {"file": None, "new": [], "tools": [], "was": {}, "screens": {}, "back": None, "rules/all": [], "start/programs": []}


# ------------------------------------------------------------------ what there is
def _file():
    if _known["file"] is None:
        with open(os.path.join(HERE, "hyprspace.json"), encoding="utf-8") as f:
            _known["file"] = json.load(f)
        _known["by"] = {s["key"]: s for s in _known["file"]["settings"]}
    return _known["file"]


def tabs():
    return _file()["tabs"]


def groups(tab):
    mine = list(dict.fromkeys(s["group"] for s in _known["tools"] if s["tab"] == tab and s["key"] not in (GEST, DEVS)))
    rest = [g for g in _groups(tab) if g not in mine]
    if tab == "input":                                     # (beside the settings of the swipes)
        at = rest.index("Gestures and swipes") if "Gestures and swipes" in rest else 0
        rest[at:at] = [g for k, g in ((DEVS, EACH.DEVICES.part[1]), (GEST, MOVES.GESTURES[1])) if spec(k)]
    return mine + rest


def _groups(tab):
    """Those of Hyprland's own settings."""
    return _file()["groups"][tab] + sorted({s["group"] for s in _known["new"] if s["tab"] == tab} - set(_file()["groups"][tab]))


def spec(key):
    _file()
    return _known["by"].get(key) or next((s for s in _known["new"] + _known["tools"] if s["key"] == key), None)


def lua_name(key):
    return key.replace(":", ".").replace("-", "_")


def _all():
    return _file()["settings"] + _known["new"]


NEW_TABS = {"general": "windows", "decoration": "look", "animations": "motion", "input": "input", "gestures": "input", "cursor": "input",
            "input-capture": "input", "group": "windows", "layout": "windows", "dwindle": "windows", "master": "windows",
            "scrolling": "windows", "layers": "windows", "binds": "windows", "render": "screens", "opengl": "screens",
            "xwayland": "screens", "quirks": "screens", "experimental": "screens", "debug": "debug"}


def _newer():
    """Settings this Hyprland has and hyprspace.json doesn't: shown under Advanced, in Hyprland's words."""
    h = DT.hypr()
    got = h.json("descriptions") if h is not None else None
    out = []
    for d in got if isinstance(got, list) else []:
        key, v = d.get("name"), d.get("default")
        if not key or key in _known["by"]:
            continue
        s = {"key": key, "tab": NEW_TABS.get(key.split(":")[0], "start"), "group": "New in your Hyprland",
             "name": str(d.get("description") or key).strip()[:200] or key}
        if isinstance(v, bool):
            s["kind"] = "Bool"
        elif isinstance(v, (int, float)):
            s["kind"] = "Int" if isinstance(d.get("map"), (dict, list)) or isinstance(v, int) and "." not in str(v) else "Float"
            for a, b in (("min", "min"), ("max", "max")):
                if isinstance(d.get(b), (int, float)):
                    s[a] = d[b]
            if isinstance(d.get("map"), dict) and d["map"]:
                s["options"] = [[str(k).replace("_", " ").capitalize(), n] for k, n in sorted(d["map"].items(), key=lambda x: x[1])]
        elif isinstance(v, list):
            s["kind"] = "Vec2"
        else:
            continue                                        # (text, or a colour: Hyprland doesn't say which)
        out.append(s)
    return out


# ------------------------------------------------------------------ for the page (space_page)
WHO = "Hyprland"
LAYOUTS = {"Dwindle layout": "dwindle", "Master layout": "master", "Scrolling layout": "scrolling"}
SEEN = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HK.HOME, ".config"), "orbs", "hyprspace.json")


def shown(tab, group, value):
    """Is this group for everyday, as things are? (A layout's settings, only while it's the one in use.)"""
    return group not in LAYOUTS or value("general:layout") == LAYOUTS[group]


def hidden(s, value):
    """A setting with nothing to do as the others are now: the slideshow's folder with one picture showing."""
    n = HT.part(s["key"])
    return bool(n) and hasattr(HT.PARTS[n], "hidden") and HT.PARTS[n].hidden(s["key"], value)


def _split(changes):
    """(Hyprland's own, the other programs')."""
    return {k: v for k, v in changes.items() if not HT.part(k)}, {k: v for k, v in changes.items() if HT.part(k)}


def why_not():
    if HS.kind() != "lua" or not os.path.isfile(HS.main_config("lua")):
        return "Hyprspace works with Hyprland's Lua config (hyprland.lua, Hyprland 0.55 and newer), and Orb-it found none here."
    return None if DT.hypr() is not None else "Hyprland isn't running, so Orb-it can't ask it for its settings."


def main_file():
    return HS.main_config("lua")


def main_text():
    return HK._read(main_file())


def in_main(text):
    """{key: value}: what hyprland.lua itself says plainly, without the files it loads."""
    main, out = main_file(), {}
    texts = {main: text}
    for s in sites(texts):
        if s["path"] == main:
            out.pop(s["key"], None)
            if s["plain"]:
                out[s["key"]] = from_lua(spec(s["key"])["kind"], text[s["from"]:s["to"]])
    return out


def remembered(name):
    try:
        with open(SEEN) as f:
            return json.load(f).get(name)
    except (OSError, ValueError, AttributeError):
        return None


def remember(name, value):
    try:
        with open(SEEN) as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    HK._put(SEEN, json.dumps({**d, name: value}, indent=1) + "\n")


# ------------------------------------------------------------------ asking Hyprland
def available():
    return HS.kind() == "lua" and os.path.isfile(HS.main_config("lua")) and DT.hypr() is not None


READ = r'''local out, n = io.open(%s, "w"), 0
local function str(s) return '"' .. tostring(s):gsub('[%%c"\\\127]', function(c) return string.format("\\u%%04x", c:byte()) end) .. '"' end
local function j(v)
  local t = type(v)
  if t == "boolean" then return tostring(v) end
  if t == "number" then return v == math.floor(v) and string.format("%%d", v) or string.format("%%.6g", v) end
  if t ~= "table" then return str(v) end
  local p = {}
  for k, x in pairs(v) do p[#p + 1] = str(k) .. ":" .. j(x) end
  return "{" .. table.concat(p, ",") .. "}"
end
local p = {}
for _, k in ipairs({ %s }) do
  local ok, v = pcall(hl.get_config, k)
  if ok and v ~= nil then p[#p + 1] = str(k) .. ":" .. j(v) end
end
out:write("{" .. table.concat(p, ",") .. "}") out:close()'''


def now(keys=None):
    """{key: value}, for the ones Hyprland knows. None if it can't be asked."""
    h = DT.hypr()
    if h is None:
        return None
    all_ = [s["key"] for s in _all()] if keys is None else list(keys)
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", f"orbit-hyprspace-{os.getpid()}.json")
    names = {lua_name(k): k for k in all_}
    h.ask("eval " + READ % (HL.quote(path), ", ".join(HL.quote(n) for n in names)), timeout=3.0)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            got = json.load(f)
    except (OSError, ValueError):
        return None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return {names[n]: _tidy(spec(names[n])["kind"], v) for n, v in got.items()}


def settings():
    """What this Hyprland has, in the page's order, and what each is now. ([], {}) if it can't be asked."""
    _file()
    _known["new"] = []
    try:
        _known["new"] = _newer()
    except (TypeError, ValueError, AttributeError):
        pass
    v = now()
    if v is None:
        return [], {}
    _known["tools"], more = HT.load()
    _known["was"] = dict(more)
    try:
        one, screens = SC.load(monitor_rules({}), _value)
    except Exception as e:                                 # (the rest of the page is still there)
        print(f"Hyprspace: screens: {e!r}")
        one = None
    if one:
        _known["tools"] = [one] + _known["tools"]
        _known["screens"] = screens
        more = {**more, KEEP: screens}
    for key, load in (("start/programs", _load_programs), ("rules/all", lambda: _load_rules(screens if one else {})),
                      (GEST, _load_gestures), (ANIM, _load_animations), (WSPS, lambda: _load_spaces(screens if one else {})), (DEVS, _load_devices),
                      (PERM, _load_perms), (ENV, _load_vars)):
        _known[key] = None
        try:
            one_, v_ = load()
        except Exception as e:
            print(f"Hyprspace: {key}: {e!r}")
            continue
        if v_ is None:                                     # (this Hyprland can't say)
            continue
        _known["tools"] = [one_] + _known["tools"]
        _known[key] = v_
        more = {**more, key: copy.deepcopy(v_)}
    return _known["tools"] + [s for s in _all() if s["key"] in v], {**v, **more}


# ------------------------------------------------------------------ values
def _color(s):
    """"0xAARRGGBB", "rgba(rrggbbaa)", "rgb(rrggbb)", "#rrggbb" → "#rrggbbaa", or None."""
    s = str(s).strip()
    m = re.fullmatch(r"(?i)0x([0-9a-f]{2})([0-9a-f]{6})", s)
    if m:
        return "#" + (m.group(2) + m.group(1)).lower()
    m = re.fullmatch(r"(?i)(?:rgba\(\s*([0-9a-f]{8})\s*\)|rgb\(\s*([0-9a-f]{6})\s*\)|#([0-9a-f]{6}|[0-9a-f]{8}))", s)
    if m:
        x = (m.group(1) or m.group(2) or m.group(3)).lower()
        return "#" + (x if len(x) == 8 else x + "ff")
    m = re.fullmatch(r"(?i)rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)", s)
    if m:
        n = [min(255, int(m.group(i))) for i in (1, 2, 3)] + [round(min(1.0, float(m.group(4) or 1)) * 255)]
        return "#" + "".join(f"{x:02x}" for x in n)
    return None


def _tidy(kind, v):
    """As Hyprland gave it → as the page keeps it."""
    if kind == "Bool":
        return v if isinstance(v, bool) else bool(v)
    if kind == "Vec2" and isinstance(v, dict):
        return [v.get("x", v.get("1", 0)), v.get("y", v.get("2", 0))]
    if kind == "CssGap" and isinstance(v, dict):
        four = [int(v.get(s, 0)) for s in ("top", "right", "bottom", "left")]
        return four[0] if len(set(four)) == 1 else four
    if kind == "Color":
        return _color(v) or "#000000ff"
    if kind == "Gradient":
        if isinstance(v, dict):
            cs = v.get("colors") or {}
            cs = [cs[k] for k in sorted(cs, key=int)] if isinstance(cs, dict) else cs
            return {"colors": [_color(c) or "#000000ff" for c in cs] or ["#000000ff"], "angle": round(float(v.get("angle") or 0))}
        return {"colors": [_color(v) or "#000000ff"], "angle": 0}
    if kind in ("Int", "FontWeight"):
        return int(v) if isinstance(v, (int, float)) else v
    return v


def _num(x):
    return str(int(x)) if float(x) == int(x) else f"{float(x):.6g}"


def to_lua(kind, v):
    if kind == "Bool":
        return "true" if v else "false"
    if kind == "String":
        return HL.quote(str(v)).replace("\n", "\\n").replace("\r", "\\r")
    if kind == "Vec2":
        return f"{{ {_num(v[0])}, {_num(v[1])} }}"
    if kind == "CssGap" and isinstance(v, (list, tuple)):
        return "{ " + ", ".join(f"{s} = {_num(x)}" for s, x in zip(("top", "right", "bottom", "left"), v)) + " }"
    if kind == "Color":
        return f'"rgba({v[1:]})"'
    if kind == "Gradient":
        cs = [f'"rgba({c[1:]})"' for c in v["colors"]]
        return cs[0] if len(cs) == 1 else f"{{ colors = {{ {', '.join(cs)} }}, angle = {_num(v['angle'])} }}"
    return _num(v)


def _load_rules(screens):
    v = APPS.rules({})
    h = DT.hypr()
    named = [w.get("name") for w in (h.workspaces() if h is not None else None) or [] if w.get("name") and not str(w["name"]).isdigit()]
    desks = [[f"Workspace {n}", str(n)] for n in range(1, 11)] + [[n.split(":", 1)[1].capitalize() + " (special)", n] if n.startswith("special:") else
                                                                 [n, "name:" + n] for n in named if n != "special"] + [["The special one", "special"]]
    return {"key": "rules/all", "tab": "rules", "group": APPS.RULES[1], "name": APPS.RULES[1], "kind": "Rules", "everyday": True, "wide": True,
            "desks": desks, "screens": list(screens), "can_off": True, "sets": [r[0] for r in APPS.RULE_SETS]}, v


def _load_programs():
    return {"key": "start/programs", "tab": "start", "group": APPS.START[1], "name": APPS.START[1], "kind": "Programs", "everyday": True, "bare": True}, \
        APPS.programs({})


def _load_animations():
    texts = {}
    v, known = MOVES.animations(texts)
    _known["curves"] = known
    return {"key": ANIM, "tab": "motion", "group": MOVES.MOTION[1], "name": MOVES.MOTION[1], "kind": "Animations", "everyday": True, "wide": True,
            "known": known, "stuck": MOVES.stuck(texts)}, v


def _load_gestures():
    return {"key": GEST, "tab": "input", "group": MOVES.GESTURES[1], "name": MOVES.GESTURES[1], "kind": "Gestures", "everyday": True, "bare": True}, \
        MOVES.gestures({})


def _load_spaces(screens):
    h = DT.hypr()
    all_ = (h.all_monitors() if h is not None else None) or []
    EACH.SPACES.screens = [[m["name"], SC.selector(m, all_)] for m in all_ if m.get("name")]
    return {"key": WSPS, "tab": "spaces", "group": EACH.SPACES.part[1], "name": EACH.SPACES.part[1], "kind": "Each", "everyday": True, "wide": True,
            "each": EACH.SPACES}, EACH.SPACES.read({})


def _load_vars():
    return {"key": ENV, "tab": "start", "group": "Variables for apps", "name": "Variables for apps", "kind": "Variables", "everyday": True, "bare": True,
            "vars": VARS.VARS}, VARS.VARS.read({})


def _load_perms():
    return {"key": PERM, "tab": "start", "group": "Permissions", "name": "App permissions", "kind": "Permissions", "everyday": True, "bare": True,
            "perms": VARS.PERMS}, VARS.PERMS.read({})


def _load_devices():
    EACH.DEVICES.look()
    return {"key": DEVS, "tab": "input", "group": EACH.DEVICES.part[1], "name": EACH.DEVICES.part[1], "kind": "Each", "everyday": True, "bare": True,
            "each": EACH.DEVICES}, EACH.DEVICES.read({})


LIT = re.compile(r'''\s*(?:(?P<num>-?(?:0[xX][0-9a-fA-F]+|\d*\.?\d+(?:[eE][-+]?\d+)?))|(?P<word>true|false)|"(?P<dq>(?:\\.|[^"\\\n])*)"|'(?P<sq>(?:\\.|[^'\\\n])*)')\s*''')


def _literal(t):
    """The Python value of a Lua literal (numbers, text, true/false, tables of those), or raises ValueError."""
    def one(i):
        while i < len(t) and t[i].isspace():
            i += 1
        if t[i:i + 1] == "{":
            out, n, i = {}, 0, i + 1
            while True:
                while i < len(t) and (t[i].isspace() or t[i] in ",;"):
                    i += 1
                if t[i:i + 1] == "}":
                    i += 1
                    while i < len(t) and t[i].isspace():
                        i += 1
                    return out, i
                m = re.compile(r"([A-Za-z_]\w*)\s*=(?!=)\s*").match(t, i)
                if m:
                    out[m.group(1)], i = one(m.end())
                else:
                    n += 1
                    out[str(n)], i = one(i)
        m = LIT.match(t, i)
        if not m:
            raise ValueError(t)
        if m.group("num"):
            s = m.group("num")
            return (int(s, 16) if "x" in s.lower() else float(s) if re.search(r"[.eE]", s) else int(s)), m.end()
        if m.group("word"):
            return m.group("word") == "true", m.end()
        s = m.group("dq") if m.group("dq") is not None else m.group("sq")
        return re.sub(r"\\(.)", lambda x: {"n": "\n", "t": "\t", "r": "\r"}.get(x.group(1), x.group(1)), s), m.end()
    v, i = one(0)
    if t[i:].strip():
        raise ValueError(t)
    return v


def from_lua(kind, text):
    """A value written in the file → as the page keeps it, or None when it isn't one that could be there."""
    try:
        v = _literal(_plain_text(text))
    except (ValueError, RecursionError):
        return None
    if kind in ("Color", "Gradient") and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 0xffffffff:
        v = f"0x{v:08x}"                                    # (0xee1a1a1a, without the quotes)
    ok = {"Bool": isinstance(v, bool), "String": isinstance(v, str), "Vec2": isinstance(v, dict), "Color": isinstance(v, str),
          "CssGap": isinstance(v, (int, float, dict)) and not isinstance(v, bool), "Gradient": isinstance(v, (str, dict)),
          "FontWeight": isinstance(v, int) and not isinstance(v, bool)}.get(kind, isinstance(v, (int, float)) and not isinstance(v, bool))
    if not ok or kind in ("Color", "Gradient") and isinstance(v, str) and _color(v) is None:
        return None
    try:
        return _tidy(kind, v)
    except (TypeError, ValueError, AttributeError):
        return None


def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-4 * max(1, abs(a), abs(b))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict) and "colors" in a and "colors" in b:
        return a["colors"] == b["colors"] and (len(a["colors"]) == 1 or same(a["angle"], b["angle"]))
    return a == b


# ------------------------------------------------------------------ trying
def _call(key, value):
    """hl.config({ decoration = { blur = { size = 8 } } })"""
    p = lua_name(key).split(".")
    return "hl.config({ " + "{ ".join(x + " = " for x in p) + value + " }" * len(p) + ")"


def try_out(changes):
    """(ok, why not). Nothing is written."""
    changes, more = _split(changes)
    if more:
        HT.try_out(more, _known["was"])
        if not changes:
            return True, ""
    moves = changes.get(ANIM)
    changes = {k: v for k, v in changes.items() if k not in WHOLE}     # (those wait for Save)
    h = DT.hypr()
    if h is None:
        return False, "Hyprland didn't answer"
    if not changes and not moves:
        return True, ""
    out = h.ask("eval " + " ".join((MOVES.tries(moves) if moves else []) + [_call(k, to_lua(spec(k)["kind"], v)) for k, v in changes.items()]), timeout=3.0)
    if out is None:
        return False, "Hyprland didn't answer"
    return (True, "") if out.strip().lower().startswith("ok") else (False, _short(out))


def _short(e):
    e = re.sub(r"\s+", " ", str(e)).strip()
    e = re.sub(r"^error:\s*(\d+\s+)?", "", e)
    e = re.sub(r'^(\[string "[^"]*"\]|\[C\]):-?\d+:\s*', "", e)
    return e.replace(DT.config_dir().rstrip("/") + "/", "")[:200]


# ------------------------------------------------------------------ where they are in the config
def _plain_text(text):
    """Without its comments."""
    return HL.TOKENS.sub(lambda m: " " if m.group(0).startswith("--") else m.group(0), text)


def _depths(mask):
    """[(position, how many functions, ifs and loops it's inside)] for telling what always runs."""
    out, d = [(0, 0)], 0
    for m in re.finditer(r"(?<![\w.:])(function|if|do|repeat|end|until)(?!\w)", mask):
        d += 1 if m.group(1) in OPENS else -1
        out.append((m.start(), d))
    return out


def _inside(depths, at):
    d = 0
    for p, n in depths:
        if p > at:
            break
        d = n
    return d


def _items(text, mask, a, b, prefix, leaf):
    """Every setting in the table between a and b: (name, from, to)."""
    i = a
    while i < b:
        depth, j = 0, i
        while j < b and not (depth == 0 and mask[j] in ",;"):
            depth += (mask[j] in "([{") - (mask[j] in ")]}")
            j += 1
        m = re.match(r"\s*(?:([A-Za-z_]\w*)|\[\s*x(\w+)x\s*\])\s*=(?!=)\s*", mask[i:j])
        if m:
            name = m.group(1) or text[i + m.start(2):i + m.end(2)]
            va, vb = i + m.end(), i + len(mask[i:j].rstrip())
            full = prefix + name
            if full in leaf or not (mask[va:va + 1] == "{" and mask[vb - 1:vb] == "}"):
                yield full, va, vb
            else:
                yield from _items(text, mask, va + 1, vb - 1, full + ".", leaf)
        i = j + 1


def _module(name):
    p = os.path.join(DT.config_dir(), *name.split("."))
    return next((os.path.normpath(x) for x in (p + ".lua", os.path.join(p, "init.lua")) if os.path.isfile(x)), None)


def _tables(texts, call):
    """Every table given to a call (CALL, MONITOR), in the order they run: (path, text, mask, the match, where the table
    opens and closes, whether it always runs, whether it's in the block). Fills texts ({path: text}) with the files it reads."""
    out, seen = [], set()

    def read(path, always):
        if path in seen:
            return
        seen.add(path)
        if path not in texts:
            try:
                texts[path] = HK._read(path)
            except OSError:
                return
        text = texts[path]
        mask = HL._mask(text)
        depths = _depths(mask)
        top, end = block_at(text)
        for m in call.finditer(mask):
            sure = always and _inside(depths, m.start()) == 0
            if m.group(3):
                q = re.match(r'"((?:\\.|[^"\\\n])*)"|\'((?:\\.|[^\'\\\n])*)\'', text[m.end():])
                f = _module(q.group(1) or q.group(2) or "") if q else None
                if f and os.path.basename(f) not in ("orbit.lua", "orbit-keys.lua"):
                    read(f, sure)
                continue
            try:
                a = m.start(2)
                b = HL._close(mask, a)
            except HL.CantEdit:
                continue
            if m.group(2) == "(":
                t = re.match(r"\s*\{", mask[a + 1:b])
                if not t:
                    continue
                a = a + t.end()
                try:
                    b = HL._close(mask, a)
                except HL.CantEdit:
                    continue
            out.append((path, text, mask, m, a, b, sure, top is not None and top <= m.start() < end))
    read(HS.main_config("lua"), True)
    return out


def sites(texts):
    """Every setting your config gives, in the order it runs: {"key", "path", "from", "to", "plain" (a value Orb-it can
    change where it stands), "block"}. Fills texts ({path: text}) with the files it reads."""
    leaf = {lua_name(s["key"]): s["key"] for s in _all()}
    out = []
    for path, text, mask, _m, a, b, sure, block in _tables(texts, CALL):
        for name, va, vb in _items(text, mask, a + 1, b, "", leaf):
            if name in leaf:
                key = leaf[name]
                out.append({"key": key, "path": path, "from": va, "to": vb, "block": block,
                            "plain": sure and from_lua(spec(key)["kind"], text[va:vb]) is not None})
    return out


class _Any:
    def __contains__(self, _x):
        return True


def _value(text):
    """What a piece of Lua is, if it's plain: a number, text, true or false, a table of those. Else None."""
    try:
        return _literal(_plain_text(text))
    except (ValueError, RecursionError):
        return None


def monitor_rules(texts):
    """Every hl.monitor({ … }) in your config, in the order they run: {"output" (None: worked out, not written), "texts":
    {field: its Lua}, "at": {field: (from, to)}, "path", "open", "shut", "plain" (always runs, so it can be changed there), "block"}."""
    out = []
    for path, text, mask, _m, a, b, sure, block in _tables(texts, MONITOR):
        at = {name: (va, vb) for name, va, vb in _items(text, mask, a + 1, b, "", _Any())}
        put = {k: text[va:vb] for k, (va, vb) in at.items()}
        name = _value(put.pop("output", "nil"))
        out.append({"output": name if isinstance(name, str) else None, "texts": put, "at": at, "path": path, "open": a, "shut": b,
                    "plain": sure, "block": block})
    return out


def written(text=None):
    """{key: value} for what the config itself says plainly (text: hyprland.lua as it would be)."""
    texts = {HS.main_config("lua"): text} if text is not None else {}
    out = {}
    for s in sites(texts):
        out.pop(s["key"], None)
        if s["plain"]:
            out[s["key"]] = from_lua(spec(s["key"])["kind"], texts[s["path"]][s["from"]:s["to"]])
    return out


# ------------------------------------------------------------------ the block
def block_at(text):
    """(where its first line starts, where its last line ends), or (None, None)."""
    a = re.search("^" + re.escape(TOP) + "[ \t\r]*$", text, re.M)
    b = re.search("^" + re.escape(END) + "[ \t\r]*$", text[a.end():], re.M) if a else None
    return (a.start(), a.end() + b.end()) if b else (None, None)


ONE = re.compile(r"^hl\.config\(\{ .* \}\)\s*(--.*)?$")


SCREENS = ("screens", "Your screens")
PARTS = {SCREENS: re.compile(r"^hl\.monitor\(\{ .* \}\)\s*(--.*)?$"),     # (the tab, the heading: what their lines look like)
         EACH.SPACES.part: EACH.SPACES.line, VARS.VARS.part: VARS.VARS.line, VARS.PERMS.part: VARS.PERMS.line, EACH.DEVICES.part: EACH.DEVICES.line, MOVES.MOTION: MOVES.ANIM_LINE, APPS.RULES: APPS.RULE_LINE, MOVES.GESTURES: MOVES.GEST_LINE, APPS.START: APPS.START_LINE}


def _headings(tab):
    return [p[1] for p in PARTS if p[0] == tab] + _groups(tab)


def _block(values, own, parts=None):
    """The block. values: {key: Lua text}; own: lines of yours that were in it; parts: {one of PARTS: its lines}."""
    out = [TOP, *INTRO]
    for tab, name, about in tabs():
        first = True
        for g in _headings(tab):
            here = [s for s in _all() if s["tab"] == tab and s["group"] == g and s["key"] in values]
            lines = (parts or {}).get((tab, g)) or []
            if not here and not lines:
                continue
            if first:
                out += ["", BAR, f"--  {name.upper()}", f"--  {about}", BAR]
                first = False
            out += ["", f"-- ---- {name}: {g} ----"]
            out += lines + [f"{_call(s['key'], values[s['key']])}  -- {s['name']}" for s in here]
    if own:
        out += ["", OWN, *own]
    return "\n".join([*out, "", END])


def _in_block(text):
    """What the block holds now: ({key: Lua text}, your own lines in it, {one of PARTS: its lines})."""
    a, b = block_at(text)
    parts = {p: [] for p in PARTS}
    if a is None:
        return {}, [], parts
    values, own, names = {}, [], {lua_name(s["key"]): s["key"] for s in _all()}
    made = {TOP, END, BAR, OWN, *INTRO, "--  Refresh rate, colour, HDR, X11 apps, drawing",
            "--  Permissions, notices, lock screen, language"} | {f"--  {n.upper()}" for _t, n, _a in tabs()} | {f"--  {x}" for _t, _n, x in tabs()}
    heads = {f"-- ---- {n}: {g} ----" for t, n, _a in tabs() for g in _headings(t)}
    for line in text[a:b].splitlines():
        l = line.rstrip()
        if not l or l in made or l in heads:
            continue
        mine = next((p for p, looks in PARTS.items() if looks.match(l)), None)
        if mine:
            parts[mine].append(l)
            continue
        key = None
        if ONE.match(l):
            mask = HL._mask(l)
            i = mask.index("{")
            got = list(_items(l, mask, i + 1, HL._close(mask, i), "", set(names)))
            if len(got) == 1 and got[0][0] in names:
                key = names[got[0][0]]
                values.pop(key, None)
                values[key] = l[got[0][1]:got[0][2]]
        if key is None:
            own.append(l)
    return values, own, parts


def lines_in(text, part):
    return _in_block(text)[2][part]


def reblock(text, part, lines):
    """text with these lines for one of PARTS in the block (made if there's none yet; gone when nothing's left in it)."""
    old, own, parts = _in_block(text)
    parts[part] = lines
    a, b = block_at(text)
    if a is not None and not old and not own and not any(parts.values()):
        return text[:a].rstrip("\n") + ("\n" if text[:a].strip() else "") + text[b:].lstrip("\n")
    if a is not None:
        return text[:a] + _block(old, own, parts) + text[b:]
    if not lines:
        return text
    return text + ("" if not text or text.endswith("\n") else "\n") + ("\n" if text.strip() else "") + _block(old, own, parts) + "\n"


def _with_screens(texts, want, was, all_of=()):
    """texts, with the screens as wanted: changed on their own lines, or in the block."""
    main = HS.main_config("lua")
    for n in want:                                         # (one at a time: each change moves what's after it)
        got = next((x for x in SC.lines(want, was, monitor_rules(texts), all_of) if x[0] == n), None)
        if got is None:
            continue
        _n, rule, name, about, new = got
        site = rule and rule["last"]
        if site and site["plain"] and not site["block"] and n not in all_of and \
                all(_value(site["texts"][k]) is not None for k in new if k in site["texts"]):
            t = texts[site["path"]]
            for k in sorted((k for k in new if k in site["at"]), key=lambda k: -site["at"][k][0]):
                a, b = site["at"][k]
                t = t[:a] + new[k] + t[b:]
            grown = len(t) - len(texts[site["path"]])
            add = [f"{k} = {x}" for k, x in new.items() if k not in site["at"] and (k in rule["fields"] or x != OFF.get(k))]
            if add:
                texts[site["path"]] = _add_fields(t, site["open"], site["shut"] + grown, add)
            else:
                texts[site["path"]] = t
            continue
        fields = {"mode": '"preferred"', "position": '"auto"', "scale": '"auto"'}
        fields.update({k: x for k, x in (rule["fields"] if rule else {}).items() if _value(x) is not None})
        fields.update(new)
        if site and site["block"] and rule["output"]:
            name = rule["output"]
        line = "hl.monitor({ " + ", ".join([f"output = {HL.quote(name)}"] + [f"{k} = {re.sub(chr(10), ' ', _plain_text(x)).strip()}" for k, x in fields.items()
                                                                              if k in (rule or {"fields": ()})["fields"] or x != OFF.get(k)]) + " })  -- " + about
        texts[main] = reblock(texts[main], SCREENS, [l for l in lines_in(texts[main], SCREENS) if _output(l) != name] + [line])
    return texts


OFF = {"disabled": "false", "mirror": '""', "transform": "0", "vrr": "-1"}      # (as if it weren't there: not added)


def _output(line):
    m = re.search(r'\boutput = ("(?:\\.|[^"\\])*")', line)
    return _value(m.group(1)) if m else None


def _add_fields(text, a, b, add):
    """More fields in the table between a and b, laid out as the others are."""
    inside = text[a + 1:b]
    code = HL._mask(inside).rstrip()                       # (without a comment at the end)
    end = a + 1 + len(code)
    comma = "" if not code.strip() or code.endswith((",", ";")) else ","
    if "\n" in inside:
        lead = re.search(r"\n([ \t]*)\S", inside)
        pad = lead.group(1) if lead else "    "
        rest = text[end:b]
        note, nl, tail = rest.partition("\n")
        return text[:end] + comma + note + "".join(f"\n{pad}{x}," for x in add) + (nl + tail if nl else "\n") + text[b:]
    return text[:end] + comma + " " + ", ".join(add) + (text[end:b] or " ") + text[b:]


def plan(changes, text=None, force=()):
    """({path: new text}, {path: text it was}) with those changes. text: hyprland.lua as typed, if it was; force: keys for
    the block even though your config gives them itself."""
    changes = _split(changes)[0]
    whole = {k: copy.deepcopy(changes.pop(k)) for k in WHOLE if k in changes}
    main = HS.main_config("lua")
    texts = {}
    disk = HK._read(main)
    texts[main] = disk if text is None else text
    was = dict(texts, **{main: disk})
    if whole:
        read = {main: texts[main]}
        monitor_rules(read)                                # (every file it loads)
        was.update({p: t for p, t in read.items() if p != main})
        texts = read
        if KEEP in whole:
            texts = _with_screens(texts, whole[KEEP], _known["screens"], [k[1] for k in force if isinstance(k, tuple)])
        if "rules/all" in whole:
            texts = APPS.with_rules(texts, whole["rules/all"], _known["rules/all"])
        if "start/programs" in whole:
            texts = APPS.with_programs(texts, whole["start/programs"], _known["start/programs"])
        if ANIM in whole:
            texts = MOVES.with_animations(texts, whole[ANIM], _known[ANIM], _known["curves"])
        if GEST in whole:
            texts = MOVES.with_gestures(texts, whole[GEST], _known[GEST])
        for k, e in ((WSPS, EACH.SPACES), (DEVS, EACH.DEVICES), (ENV, VARS.VARS), (PERM, VARS.PERMS)):
            if k in whole:
                texts = e.write(texts, whole[k], _known[k])
    if changes:
        had = set(texts)
        found, block, cuts = sites(texts), {}, {}
        was.update({p: t for p, t in texts.items() if p not in had})
        for key, v in changes.items():
            lua = to_lua(spec(key)["kind"], v)
            last = next((s for s in reversed(found) if s["key"] == key), None)
            if last is None or last["block"] or not last["plain"] or key in force:
                block[key] = lua
            elif not same(from_lua(spec(key)["kind"], texts[last["path"]][last["from"]:last["to"]]), v):
                cuts.setdefault(last["path"], []).append((last["from"], last["to"], lua))
        for path, cs in cuts.items():
            for a, b, lua in sorted(cs, reverse=True):
                texts[path] = texts[path][:a] + lua + texts[path][b:]
        if block:
            t = texts[main]
            old, own, parts = _in_block(t)
            # (a line of yours in the block with several settings: changed there)
            for key in [k for k in block if k not in old and any(s["key"] == k and s["block"] and s["plain"] for s in found)]:
                s = next(s for s in reversed(sites({**texts})) if s["key"] == key and s["block"])
                t = t[:s["from"]] + block.pop(key) + t[s["to"]:]
                texts[main] = t
                old, own, parts = _in_block(t)
            a, b = block_at(t)
            new = _block({**old, **block}, own, parts)
            if a is None:
                texts[main] = t + ("" if not t or t.endswith("\n") else "\n") + ("\n" if t.strip() else "") + new + "\n"
            else:
                texts[main] = t[:a] + new + t[b:]
    return {p: t for p, t in texts.items() if t != was.get(p)}, was


# ------------------------------------------------------------------ saving
def syntax(text, name="hyprland.lua"):
    """What's wrong with how it's written ("line 12: …"), or None. Hyprland checks it, without running it."""
    h = DT.hypr()
    if h is None:
        return None
    q = "="
    while f"]{q}]" in text or text.endswith("]" + q):
        q += "="
    out = h.ask(f"eval local f, e = load([{q}[\n{text}]{q}], {HL.quote('@' + name)}) if not f then error(e, 0) end", timeout=4.0)
    if out is None or out.strip().lower().startswith("ok"):
        return None
    e = _short(out)
    m = re.search(re.escape(name) + r":(\d+):\s*(.*)", e)
    return f"line {m.group(1)}: {m.group(2)}" if m else e


def _copy(path):
    """A copy of the file before each save."""
    d = os.path.join(os.path.dirname(HK.CHOICES), "hypr-backups")
    os.makedirs(d, exist_ok=True)
    first = to = os.path.join(d, os.path.basename(path) + "." + time.strftime("%Y%m%d-%H%M%S"))
    n = 1
    while os.path.exists(to):
        n += 1
        to = f"{first}-{n}"
    shutil.copy2(path, to)


def _read_again(keep=True):
    """keep: the screens stay as they are now, whatever the config says of them (see orb_desktop's reload)."""
    if HK.included():
        return HK._reload(keep)
    h = DT.hypr()
    if h is None:
        return False
    h.reload(keep)
    time.sleep(0.5)
    return h.ask("version") is not None


def _put(texts, was, keep=True):
    """The new files, and Hyprland reading them. Why it didn't work (they're as they were then), or None."""
    before = HK.errors()
    try:
        for p, t in texts.items():
            HK._write_main(p, t)
        why = None if _read_again(keep) else "Hyprland didn't answer"
        bad = sorted(HK.errors() - before) if why is None else []
        if bad:
            why = "Hyprland didn't accept it: " + _short(bad[0])
    except OSError as e:
        why = f"Orb-it can't write {os.path.basename(e.filename or 'your config')}"
    if why:
        for p in texts:
            try:
                HK._write_main(p, was[p])
            except OSError:
                pass
        _read_again(keep)
    return why


def save(changes, text=None, seen=None):
    """(ok, what happened). text: hyprland.lua as typed; seen: what it was when that was opened, so an edit made elsewhere
    meanwhile isn't lost."""
    changes, more = _split(changes)
    said = "Saved. The old file is in your backups"
    if changes or text is not None:
        ok, said = _save(changes, text, seen)
        if not ok or not more:
            return ok, said
    if not more:
        return True, "Nothing to save"
    try:
        for p in dict.fromkeys(HT.files(more)):
            _copy(p)
    except OSError:
        return False, "Orb-it couldn't keep a copy first, so nothing was saved"
    bad = HT.save(more, _known["was"])
    if bad:
        return True, "Couldn't change " + ", ".join(bad) + (". The rest is saved" if len(changes) + len(more) > 1 else "")
    return True, said if changes else "Saved" + (". The old file is in your backups" if HT.files(more) else "")


def _save(changes, text, seen):
    """Hyprland's own settings: (ok, what happened)."""
    for k, e in ((ENV, VARS.VARS), (PERM, VARS.PERMS)):
        bad = next((w for i in changes.get(k) or [] if i["place"] != "fixed" for w in [e.why_not(i, changes[k])] if w), None)
        if bad:
            return False, bad
    two = MOVES.clash(changes[GEST]) if GEST in changes and not MOVES.clash(_known[GEST] or []) else None
    if two:
        return False, f"Two gestures are the same movement: {MOVES.words(two[0])[0]}, and {MOVES.words(two[1])[0]}. Change or remove one"
    try:
        if text is not None and seen is not None and HK._read(HS.main_config("lua")) != seen:
            return False, "changed"
        new, was = plan(changes, text)
        rest = plan({k: v for k, v in changes.items() if k != KEEP}, text)[0] if KEEP in changes else {}
    except OSError as e:
        return False, f"Orb-it can't read {os.path.basename(e.filename or 'your config')}"
    try:
        auto = APPS.with_auto(changes["start/programs"], _known["start/programs"]) if "start/programs" in changes else []
        for p, t in auto:
            _copy(p)
            if t is None:
                os.remove(p)
            else:
                HK._put(p, t)
    except OSError as e:
        return False, f"Orb-it can't change {os.path.basename(e.filename or 'a program there')}"
    if not new:
        return True, "Saved. The old file is in your backups" if auto else "Nothing to save"
    real = [os.path.realpath(p) for p in new]
    if any(not os.access(r, os.W_OK) or not os.access(os.path.dirname(r), os.W_OK) for r in real):
        return False, "Orb-it isn't allowed to change that file"
    for p, t in new.items():
        bad = syntax(t, os.path.basename(p))
        if bad:
            return False, f"{os.path.basename(p)}, {bad}. Nothing was saved"
    try:
        for p in new:
            _copy(p)
    except OSError:
        return False, "Orb-it couldn't keep a copy first, so nothing was saved"
    if KEEP in changes:                                    # (what each file would be without the screens' part, to go back to)
        _known["back"] = {p: [t, rest.get(p, was[p])] for p, t in new.items()}
        _keep_back()
        GUARD.start([sys.executable or "python3", SC.__file__, "back"])
    why = _put(new, was, keep=KEEP not in changes)
    if why:
        _forget_back()
        return False, why + ". Your config is as it was"
    odd = _settle(changes[KEEP]) if KEEP in changes else []
    # one your config sets again further on, or works out: the block has the last word
    left = _not_yet(changes)
    if left:
        more, had = plan({k: changes[k] for k in left}, force=left)
        if more and not _put(more, had, keep=KEEP not in changes):
            _also_back(more)
            left = _not_yet(changes)
    if left:
        names = ", ".join(spec(k)["name"] for k in left[:3])
        return True, f"Saved, but something else in your config decides: {names}"
    if odd:
        return True, f"Saved, but Hyprland has {' and '.join(odd)} another way: it may not manage that, or another program (such as kanshi) decides"
    return True, "Saved. The old file is in your backups"


# ------------------------------------------------------------------ the screens, and back
BACK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "orbs-screens-back.json")


def _wait_for(want, names, secs=3.0):
    """Hyprland changes the screens a moment after it's told. Those that aren't as they should be by then."""
    end = time.time() + secs
    while True:
        left = SC.not_yet(want, names)
        if not left or time.time() > end:
            return left
        time.sleep(0.2)


def _settle(want):
    """Once saved: a screen that isn't as it should be gets a full rule of its own, last in the config. Those it
    didn't help."""
    left = _wait_for(want, list(want))                     # (all of them: one set by hand isn't in the config yet)
    if left:
        try:
            more, had = plan({KEEP: want}, force=[("screen", n) for n in left])
        except OSError:
            return left
        if more and not _put(more, had, keep=False):
            _also_back(more)
            left = _wait_for(want, left)
    return left


def _keep_back():
    try:
        HK._put(BACK, json.dumps(_known["back"]))
    except OSError:
        pass


def _also_back(more):
    if _known["back"]:
        for p, t in more.items():
            _known["back"][p] = [t, (_known["back"].get(p) or [None, HK._read(p)])[1]]
        _keep_back()


def _forget_back():
    GUARD.done()
    _known["back"] = None
    try:
        os.remove(BACK)
    except OSError:
        pass


def asking(secs):
    """The page asks if the picture is fine, for this long."""
    GUARD.asking(secs)


def kept():
    """It is."""
    _forget_back()


def put_back(was):
    """The screens as they were before the last save: why not, or None. was: how that was (None: only the files are known)."""
    back = _known["back"]
    if back is None:
        try:
            with open(BACK) as f:
                back = json.load(f)
        except (OSError, ValueError):
            back = None
    GUARD.done()
    try:
        new = {p: b for p, (a, b) in (back or {}).items() if HK._read(p) == a and a != b}
        if len(new) == len(back or {}) and new:
            had = {p: HK._read(p) for p in new}
        elif was is None:
            return "your config was changed since"
        else:                                              # (changed meanwhile: only the screens' part goes back)
            settings()
            new, had = plan({KEEP: was})
        why = _put(new, had, keep=False) if new else None
    except OSError as e:
        why = str(e)
    if why is None and was is not None:
        settings()
        left = _wait_for(was, list(was))
        for n in left:                                     # (one that was set by hand, not in the config: by hand again)
            s, h = was[n], DT.hypr()
            if h is not None and s["on"] and not s["like"]:
                h.ask(f"eval hl.monitor({{ output = {HL.quote(n)}, disabled = false, mode = {HL.quote(s['mode'])}, position = \"{s['x']}x{s['y']}\", "
                      f"scale = {s['scale']:.6f}, transform = {SC.TURN.index(s['turn'])} }})")
        why = "Hyprland has " + " and ".join(left) + " another way" if left and _wait_for(was, left) else None
    _forget_back()
    return why


def _not_yet(changes):
    changes = {k: v for k, v in changes.items() if k not in WHOLE}
    v = now(changes) or {}
    return [k for k in changes if k in v and not same(v[k], changes[k])]
