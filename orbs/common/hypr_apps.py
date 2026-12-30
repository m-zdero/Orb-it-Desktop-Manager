"""Rules for apps, and the programs that start by themselves, for Orb-it's Hyprspace page. Both are lines in your Hyprland
config; hypr_space finds the files, checks the result and writes it.

  rules(texts)                  every hl.window_rule({ … }), as the page shows it
  with_rules(texts, want, was)  the files with the rules as wanted
  programs(texts)               what hl.on("hyprland.start", …) starts, and what's in ~/.config/autostart if that's used
  with_programs(texts, want, was)
  installed()                   the apps to choose from, the ones open now first

A rule is {"id", "name", "on", "app", "how", "title", "thow", "set": {what: [value, when]}, "more", "only", "place"}. How:
1 exactly, 2 contains, 3 a regular expression. place: "block" (a line of Orb-it's), "file" (yours, changed where it
stands), "fixed" (worked out by your config, so it's only shown). What a rule holds that isn't here is kept as it is.
Every rule that fits an app counts; where two say something different, the later one decides."""
import hashlib
import os
import re
import shlex
import subprocess

import hypr_lines as HL
import orb_desktop as DT

RULE_SETS = [                                              # what, in words, its kind, (KWin's "when": not here), more
    ("float", "Floating", "Bool", False, {}), ("workspace", "Workspace", "Desk", False, {}),
    ("silent", "Opens there without taking you along", "Bool", False, {}), ("monitor", "Screen", "Screen", False, {}),
    ("size", "Size", "Point", False, {"words": "wide, high (floating)"}), ("move", "Position", "Point", False, {"words": "across, down (floating)"}),
    ("center", "In the middle", "Bool", False, {"words": "Floating"}), ("persistent_size", "Remember its size", "Bool", False, {"words": "Floating"}),
    ("pin", "On every workspace", "Bool", False, {"words": "Floating"}),
    ("maximize", "Maximized", "Bool", False, {}), ("fullscreen", "Full screen", "Bool", False, {}),
    ("opacity", "Solid while in use", "Int", False, {"min": 10, "max": 100, "unit": "%"}),
    ("opacity_not", "Solid when not in use", "Int", False, {"min": 10, "max": 100, "unit": "%"}),
    ("no_blur", "No blur", "Bool", False, {}), ("no_shadow", "No shadow", "Bool", False, {}), ("no_dim", "Never dimmed", "Bool", False, {}),
    ("dim_around", "Dim everything around it", "Bool", False, {}), ("no_anim", "No animation", "Bool", False, {}),
    ("rounding", "Rounded corners", "Int", False, {"min": 0, "max": 40, "unit": " px"}),
    ("border_size", "Border", "Int", False, {"min": 0, "max": 20, "unit": " px"}),
    ("no_initial_focus", "Opens without taking the keyboard", "Bool", False, {}),
    ("focus_on_activate", "May bring itself to the front", "Bool", False, {}),
    ("stay_focused", "Keeps the keyboard while it's open", "Bool", False, {}),
    ("no_focus", "Never has the keyboard", "Bool", False, {}),
    ("suppress_event", "Ignore it when it asks for", "String", False, {"options": [
        ["Maximizing", "maximize"], ["Full screen", "fullscreen"], ["Either", "fullscreen maximize"], ["Your attention", "activate"],
        ["The keyboard", "activatefocus"]]}),
    ("idle_inhibit", "Keep the screen awake", "String", False, {"options": [
        ["In full screen", "fullscreen"], ["While in use", "focus"], ["Always", "always"], ["Never", "none"]]}),
    ("no_shortcuts_inhibit", "Your shortcuts work in it", "Bool", False, {"words": "Even if it asks for every key"}),
    ("no_screen_share", "Left out of screen sharing", "Bool", False, {}),
    ("group", "Tab group", "String", False, {"options": [["Opens in one", "set"], ["Always in one", "set always"], ["Never in one", "barred"]]}),
    ("pseudo", "Keeps its own size when tiled", "Bool", False, {}), ("keep_aspect_ratio", "Keeps its shape when resized", "Bool", False, {}),
    ("no_max_size", "Ignore its largest size", "Bool", False, {}),
    ("scroll_mouse", "Mouse wheel speed", "Float", False, {"min": 0.1, "max": 10, "step": 0.1, "unit": "×"}),
    ("scroll_touchpad", "Touchpad scrolling speed", "Float", False, {"min": 0.1, "max": 10, "step": 0.1, "unit": "×"}),
    ("content", "What it shows", "String", False, {"options": [["A game", "game"], ["Video", "video"], ["Photos", "photo"]]}),
    ("no_vrr", "No smooth rate (VRR)", "Bool", False, {}), ("immediate", "Allow tearing", "Bool", False, {}),
]
RULE = {r[0]: r for r in RULE_SETS}
FIRST = {"Bool": True, "Int": 80, "Point": "0,0", "Desk": "1", "Screen": "", "String": "", "Float": 1.0}
FIRSTS = {"rounding": 0, "border_size": 0, "size": "1000,700"}
FORCE = APPLY = 2
SAID = "Every rule that fits an app counts, and where two differ the lower one decides. Where and how it opens counts from the next time it opens."
SOONER = "Up: the ones below it decide over it"
RULES, START = ("rules", "Rules for apps"), ("start", "Programs that start by themselves")      # (their headings in the block)
RULE_LINE = re.compile(r"^hl\.window_rule\(\{ .* \}\)\s*(--.*)?$")
START_LINE = re.compile(r'^(-- \(off\) )?hl\.on\("hyprland\.start", function\(\) hl\.exec_cmd\(("(?:\\.|[^"\\])*")\) end\)\s*(?:--\s*(.*))?$')
WINDOW = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*window_rule)\s*([({])|(require)\s*\(?\s*(?=x))")


def _E():
    import hypr_space
    return hypr_space


# ================================================================== the tables they're written in
def edit(text, a, b, sets, drops=()):
    """(text, where the table now closes) with these fields of the table between a and b changed, added or taken out."""
    E = _E()
    mask = HL._mask(text)
    at = {n: (x, y) for n, x, y in E._items(text, mask, a + 1, b, "", E._Any())}
    was = len(text)
    for n, (x, y) in sorted(at.items(), key=lambda i: -i[1][0]):
        if n in sets:
            text = text[:x] + sets[n] + text[y:]
        elif n in drops:
            s = re.search(r"(?:[A-Za-z_]\w*|\[[^\]]*\])\s*=\s*$", text[:x]).start()
            m = re.match(r"[ \t]*[,;]", text[y:])
            e = y + (m.end() if m else 0)
            ls = text.rfind("\n", 0, s) + 1
            le = re.match(r"[ \t]*(?:--[^\n]*)?\n", text[e:])
            if not text[ls:s].strip() and le:              # (alone on its line: the line goes)
                s, e = ls, e + le.end()
            elif not m:                                    # (the last one: the comma before it goes)
                c = re.search(r"[,;]\s*$", text[a + 1:s])
                s = a + 1 + c.start() if c else s
                e = y
            else:
                e += len(text[e:]) - len(text[e:].lstrip(" \t"))
            text = text[:s] + text[e:]
    b += len(text) - was
    add = [f"{n} = {v}" for n, v in sets.items() if n not in at]
    if add:
        was = len(text)
        text = E._add_fields(text, a, b, add)
        b += len(text) - was
    return text, b


def _alone(text, a, b):
    """(from, to) of the lines a statement is on, if nothing else is on them. Else None."""
    ls = text.rfind("\n", 0, a) + 1
    le = text.find("\n", b)
    le = len(text) if le < 0 else le
    rest = text[b:le].strip()
    return (ls, min(len(text), le + 1)) if not text[ls:a].strip() and (not rest or rest == ";" or re.match(r";?\s*--(?!\[)", rest)) else None


# ================================================================== rules
def _plain(p):
    """The words a regular expression stands for, if it's only those."""
    t = re.sub(r"\[([^\w\s\]\\^])\]|\\([^\w\s])", lambda m: "\0" + (m.group(1) or m.group(2)), p)
    if re.search(r"(?<!\0)[\[\](){}*+?|^$\\]", t):
        return None
    return t.replace("\0", "")


def _how(p):
    """(the words, how they match) for a class or a title."""
    if p.startswith("negative:"):
        return p, 3
    q = re.sub(r"^\^|\$$", "", p)
    m = re.fullmatch(r"\((?!\?)([^()|]*)\)", q)
    q = m.group(1) if m else q
    if _plain(q):
        return _plain(q), 1
    m = re.fullmatch(r"\.\*(.+)\.\*", q)
    if m and _plain(m.group(1)):
        return _plain(m.group(1)), 2
    return p, 3


def _regex(words, how):
    if how == 3:
        return words
    t = re.sub(r"([\[(){}*+?|$])", r"[\1]", words.replace("\\", "\\\\").replace("]", "\\]").replace("^", "\\^"))
    return t if how == 1 else f".*{t}.*"


def _point(v):
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(-?\d+)\s*[, ]\s*(-?\d+)\s*", v)
        return f"{m.group(1)},{m.group(2)}" if m else None
    if isinstance(v, dict) and set(v) == {"1", "2"} and all(re.fullmatch(r"-?\d+", str(x)) for x in v.values()):
        return f"{v['1']},{v['2']}"
    return None


def _seen(fields):
    """({what: [value, 2]}, how many it holds besides) of a rule's fields ({name: what it is, or None})."""
    got, more = {}, 0
    for n, v in fields.items():
        x = None
        if n in ("float", "tile") and isinstance(v, bool):
            x = ("float", v == (n == "float"))
        elif n == "workspace" and isinstance(v, (str, int)):
            w, _, rest = str(v).partition(" ")
            if rest in ("", "silent"):
                x = ("workspace", w)
                if rest:
                    got["silent"] = [True, 2]
        elif n == "opacity" and isinstance(v, (str, int, float)):
            p = str(v).split()
            if 1 <= len(p) <= 2 and all(re.fullmatch(r"\d*\.?\d+", q) for q in p):
                x = ("opacity", round(100 * float(p[0])))
                if len(p) == 2:
                    got["opacity_not"] = [round(100 * float(p[1])), 2]
        elif n in ("size", "move"):
            x = (n, _point(v)) if _point(v) else None
        elif n == "group" and v == "set":
            x = (n, v)
        elif n in RULE and n not in ("silent", "opacity_not"):
            kind, kw = RULE[n][2], RULE[n][4]
            ok = {"Bool": isinstance(v, bool), "Int": isinstance(v, int) and not isinstance(v, bool), "Float": isinstance(v, (int, float)) and not isinstance(v, bool),
                  "String": isinstance(v, str) and v in [o[1] for o in kw.get("options", [])], "Screen": isinstance(v, str)}.get(kind)
            x = (n, float(v) if kind == "Float" and ok else v) if ok else None
        if x is None:
            more += 1
        else:
            got[x[0]] = [x[1], 2]
    return {k: got[k] for k in RULE if k in got}, more


def _lua_set(s):
    """{field: Lua text} for what a rule does."""
    out = {}
    for k, (v, _w) in s.items():
        if k == "float":
            out["float" if v else "tile"] = "true"
        elif k == "workspace":
            out[k] = HL.quote(str(v) + (" silent" if s.get("silent", [False])[0] else ""))
        elif k == "opacity":
            out[k] = HL.quote(" ".join(f"{x / 100:g}" for x in [v] + ([s["opacity_not"][0]] if "opacity_not" in s else [])))
        elif k == "opacity_not":
            if "opacity" not in s:
                out["opacity"] = HL.quote(f"1 {v / 100:g}")
        elif k == "silent":
            continue
        elif k in ("size", "move"):
            out[k] = "{ " + ", ".join(x.strip() for x in str(v).split(",")) + " }"
        elif isinstance(v, bool):
            out[k] = "true" if v else "false"
        elif isinstance(v, (int, float)):
            out[k] = f"{v:g}"
        elif v != "":
            out[k] = HL.quote(str(v))
    return out


def _lua_match(r):
    out = {}
    if r["app"]:
        out["class"] = HL.quote(_regex(r["app"], r["how"] or 1))
    if r["title"]:
        out["title"] = HL.quote(_regex(r["title"], r["thow"] or 2))
    return out


def _words(match):
    says = {"float": "floating", "xwayland": "X11", "fullscreen": "full screen", "pin": "pinned", "focus": "in use", "group": "in a tab group", "modal": "a dialog"}
    return ", ".join((says[k] if v else "not " + says[k]) if k in says and isinstance(v, bool) else f"{k.replace('_', ' ')} {v}" for k, v in match.items())


def _rules(texts):
    """[(the rule, where it's written: {"path", "from", "to", "open", "shut", "match": (open, shut) or None})]"""
    E = _E()
    out, seen = [], {}
    for path, text, mask, m, a, b, sure, block in E._tables(texts, WINDOW):
        end = b + 1
        if m.group(2) == "(":
            try:
                end = HL._close(mask, m.start(2)) + 1
            except HL.CantEdit:
                continue
        whole = text[m.start():end]
        h = hashlib.sha1(whole.encode("utf-8", "surrogateescape")).hexdigest()[:12]
        seen[h] = seen.get(h, 0) + 1
        at = {n: (x, y) for n, x, y in E._items(text, mask, a + 1, b, "", E._Any())}
        val = {n: E._value(text[x:y]) for n, (x, y) in at.items()}
        match = val.pop("match", None)
        name, on = val.pop("name", None), val.pop("enabled", True)
        span = _alone(text, m.start(), end)
        line = text[span[0]:span[1]].rstrip("\n") if span else ""
        ours = block and bool(RULE_LINE.match(line))
        fixed = not sure or "match" in at and not isinstance(match, dict) or "enabled" in at and not isinstance(on, bool) or "name" in at and not isinstance(name, str)
        own = re.search(r"([A-Za-z_]\w*)\s*=\s*$", mask[:m.start()])
        if own and re.search(rf"(?<![\w.]){own.group(1)}\s*:\s*set_enabled\b", mask[end:]):
            fixed = True                                   # (your config turns it on and off by itself)
        match = dict(match) if isinstance(match, dict) else {}
        app, how = _how(match.pop("class")) if isinstance(match.get("class"), str) else ("", 0)
        title, thow = _how(match.pop("title")) if isinstance(match.get("title"), str) else ("", 0)
        does, more = _seen(val)
        out.append(({"id": f"{h}-{seen[h]}", "name": name or app or title or "A rule", "on": on is not False, "app": app, "how": how, "title": title, "thow": thow,
                     "set": does, "more": more, "only": _words(match), "place": "fixed" if fixed else "block" if ours else "file", "can_go": ours or bool(span)},
                    {"path": path, "from": m.start(), "to": end, "open": a, "shut": b, "match": at.get("match"), "span": span}))
    return out


def rules(texts):
    return [r for r, _at in _rules(texts)]


def _line(r, named, keep=""):
    """A line for the block."""
    name = r["name"].strip() or r["app"] or "Rule"
    n, i = name, 1
    while n in named:                                      # (two rules by one name are one rule, to Hyprland)
        i += 1
        n = f"{name} {i}"
    f = [f"name = {HL.quote(n)}"] + (["enabled = false"] if not r["on"] else [])
    f += ["match = { " + ", ".join(f"{k} = {v}" for k, v in _lua_match(r).items()) + " }"] + [f"{k} = {v}" for k, v in _lua_set(r["set"]).items()]
    return "hl.window_rule({ " + ", ".join(f) + " })"


BARE = ("only", "place", "can_go", "seen", "more")


def _core(r):
    return {k: v for k, v in r.items() if k not in BARE}


def with_rules(texts, want, was):
    E = _E()
    old = {r["id"]: r for r in was}
    # yours, where they stand
    for r in want:
        o = old.get(r["id"])
        if o is None or o["place"] == "fixed" or _core(o) == _core(r):
            continue
        at = next((p for x, p in _rules(texts) if x["id"] == r["id"]), None)
        if at is None:
            continue                                       # (gone from the file meanwhile)
        t, a, b = texts[at["path"]], at["open"], at["shut"]
        if at["match"] and (r["app"], r["how"], r["title"], r["thow"]) != (o["app"], o["how"], o["title"], o["thow"]):
            now, then = _lua_match(r), _lua_match(o)
            x, y = at["match"]
            t2, _y = edit(t, x, y - 1, {k: v for k, v in now.items() if v != then.get(k)}, [k for k in then if k not in now])
            b += len(t2) - len(t)
            t = t2
        sets, drops = {}, []
        if r["name"] != o["name"] and r["name"].strip():
            sets["name"] = HL.quote(_free_name(texts, r["name"].strip(), o["id"]))
        if r["on"] != o["on"]:
            if r["on"]:
                drops.append("enabled")
            else:
                sets["enabled"] = "false"
        now, then = _lua_set(r["set"]), _lua_set(o["set"])
        sets.update({k: v for k, v in now.items() if v != then.get(k)})
        drops += [k for k in then if k not in now]
        if not at["match"] and _lua_match(r):
            sets["match"] = "{ " + ", ".join(f"{k} = {v}" for k, v in _lua_match(r).items()) + " }"
        texts[at["path"]], _b = edit(t, a, b, sets, drops)
        r["_was"] = r["id"]
        r["id"] = _newest(texts, at)                       # (its text changed, and with it how it's known)
    # the ones that go
    ids = {r["id"] for r in want} | {r.get("_was") for r in want}
    for o in was:
        if o["id"] in ids or not o["can_go"] or o["place"] == "block":
            continue
        at = next((p for x, p in _rules(texts) if x["id"] == o["id"]), None)
        if at and at["span"]:
            t = texts[at["path"]]
            texts[at["path"]] = t[:at["span"][0]] + t[at["span"][1]:]
    # Orb-it's own, in the order wanted
    main = E.main_file()
    here = {x["id"]: (x, p) for x, p in _rules(texts)}
    named = {x["name"] for x, _p in here.values() if x["place"] != "block"}
    lines, had = [], []
    for x, p in here.values():
        if x["place"] == "block":
            had.append(texts[p["path"]][p["span"][0]:p["span"][1]].strip())
    for r in want:
        if r["id"] in here:
            x, p = here[r["id"]]
            if x["place"] == "block":
                lines.append(texts[p["path"]][p["span"][0]:p["span"][1]].strip())
                named.add(x["name"])
        elif not r["id"]:
            l = _line(r, named)
            named.add(E._value(re.search(r'name = ("(?:\\.|[^"\\])*")', l).group(1)))
            lines.append(l)
    for r in want:
        r.pop("_was", None)
    if lines != had:
        texts[main] = E.reblock(texts[main], RULES, lines)
    return texts


def _free_name(texts, name, mine):
    taken = {x["name"] for x in rules(texts) if x["id"] != mine}
    n, i = name, 1
    while n in taken:
        i += 1
        n = f"{name} {i}"
    return n


def _newest(texts, at):
    return next((x["id"] for x, p in _rules(texts) if p["path"] == at["path"] and p["from"] == at["from"]), "")


# ================================================================== the programs
ON = re.compile(r"(?<![\w.:])hl\s*\.\s*on\s*\(\s*(x+)\s*,\s*function\s*\(\s*\)")
EXEC = re.compile(r"(?<![\w.:])hl\s*\.\s*exec_cmd\s*(\()")
OFF_HERE = re.compile(r"""^[ \t]*-- \(off\) hl\s*\.\s*exec_cmd\s*\(\s*("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')\s*\)[^\n]*$""", re.M)
AUTO = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")


def _starts(texts):
    """[(the program, where it's written)] from hl.on("hyprland.start", function() … end)."""
    E = _E()
    out, n, seen = [], {}, set()
    E._tables(texts, WINDOW)                               # (reads every file the config loads)
    for path in list(texts):
        if path in seen or os.path.basename(path) in ("orbit.lua", "orbit-keys.lua"):
            continue
        seen.add(path)
        text = texts[path]
        mask = HL._mask(text)
        top, end = E.block_at(text)

        def add(cmd, on, where, note="", part=None):
            k = f"{cmd}\0{part}"
            n[k] = n.get(k, 0) + 1
            out.append(({"id": hashlib.sha1(k.encode("utf-8", "surrogateescape")).hexdigest()[:12] + f"-{n[k]}", "cmd": cmd if part is None else part, "name": note,
                         "on": on, "place": where[0]}, {"path": path, "how": where, "cmd": cmd, "part": part}))
        got = []
        for m in ON.finditer(mask):
            if text[m.start(1):m.end(1)][1:-1] != "hyprland.start":
                continue
            stop = _end_of(mask, m.end())
            line = _alone(text, m.start(), stop + 3 + len(re.match(r"\s*\)?", mask[stop + 3:]).group(0)))
            mine = START_LINE.match(text[line[0]:line[1]].strip()) if line and top is not None and top <= m.start() < end else None
            if mine:
                got.append((m.start(), E._value(mine.group(2)), True, ("block", line), (mine.group(3) or "").strip(), None))
                continue
            for x in EXEC.finditer(mask, m.end(), stop):
                try:
                    shut = HL._close(mask, x.start(1))
                except HL.CantEdit:
                    continue
                arg = text[x.start(1) + 1:shut]
                cmd = E._value(arg)
                inside = E._inside(E._depths(mask[m.end():stop]), x.start() - m.end())
                span = _alone(text, x.start(), shut + 1)
                note = text[shut + 1:span[1]].strip().lstrip(";").strip().lstrip("-").strip() if span else ""
                if not isinstance(cmd, str) or inside:
                    got.append((x.start(), re.sub(r"\s+", " ", cmd if isinstance(cmd, str) else arg)[:80], True, ("fixed",), note, None))
                    continue
                parts = [p.strip() for p in cmd.split(" & ")]
                if len(parts) > 1 and not re.search(r"""["'`;|<>()\\$]|&&|\|\|""", cmd):
                    for p in parts:
                        p2 = p[:-1].strip() if p.endswith("&") else p
                        if p2:
                            got.append((x.start(), cmd, True, ("part", (x.start(1) + 1, shut)), "", p2))
                else:
                    got.append((x.start(), cmd, True, ("file", span, (x.start(), shut + 1)) if span else ("inline", (x.start(), shut + 1)), note, None))
            for x in OFF_HERE.finditer(text, m.end(), stop):
                got.append((x.start(), E._value(x.group(1)), False, ("file", (x.start(), min(len(text), x.end() + 1)), None), "", None))
        if top is not None:
            at = top
            for l in text[top:end].splitlines(True):
                m = START_LINE.match(l.strip())
                if m and m.group(1):
                    got.append((at, E._value(m.group(2)), False, ("block", (at, at + len(l))), (m.group(3) or "").strip(), None))
                at += len(l)
        for _p, cmd, on, where, note, part in sorted(got, key=lambda g: g[0]):
            if cmd:
                add(cmd, on, where, note, part)
    return out


def starting(a):
    """One to add: an app of installed(), or {"name", "cmd"}."""
    return {"id": "", "cmd": a["cmd"], "name": a["name"], "on": True, "place": "new", "can": True}


def _end_of(mask, i):
    """Where the function whose body starts at i has its "end"."""
    d = 1
    for m in re.finditer(r"(?<![\w.:])(function|if|do|repeat|end|until)(?!\w)", mask[i:]):
        d += -1 if m.group(1) in ("end", "until") else 1
        if not d:
            return i + m.start()
    return len(mask)


def programs(texts, apps=None):
    """[{"id", "cmd", "name", "on", "place"}], and those in ~/.config/autostart ("place": "auto", "file") if the session starts those."""
    apps = _by_command() if apps is None else apps
    out = []
    for p, _at in _starts(texts):
        out.append({**p, "name": p["name"] if p["place"] == "block" and p["name"] else _named(p["cmd"], apps), "can": p["place"] != "fixed"})
    if autostart():
        for f in sorted(os.listdir(AUTO) if os.path.isdir(AUTO) else []):
            d = _desktop(os.path.join(AUTO, f)) if f.endswith(".desktop") else {}
            only, never = [x for x in d.get("OnlyShowIn", "").split(";") if x], d.get("NotShowIn", "").split(";")
            if d and "Hyprland" not in never and (not only or "Hyprland" in only):
                out.append({"id": "auto/" + f, "cmd": d.get("Exec", ""), "name": d.get("Name") or f[:-8], "on": d.get("Hidden", "").lower() != "true",
                            "place": "auto", "can": True})
    return out


def autostart():
    """Does this session start what's in ~/.config/autostart? (Hyprland by itself doesn't; uwsm and a few others see to it.)"""
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "xdg-desktop-autostart.target"], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() == "active"
    except (OSError, subprocess.TimeoutExpired):
        return False


def _start_line(p):
    note = re.sub(r"\s+", " ", p["name"]).strip()
    return ("" if p["on"] else "-- (off) ") + f'hl.on("hyprland.start", function() hl.exec_cmd({HL.quote(p["cmd"])}) end)' + (f"  -- {note}" if note else "")


def with_programs(texts, want, was):
    """(~/.config/autostart is with_auto's.)"""
    E = _E()
    keep = {p["id"]: p for p in want if p["id"]}
    more = [p for p in want if not p["id"]]                # (new ones: a line each)
    for o in was:
        if o["place"] in ("fixed", "auto"):
            continue
        p = keep.get(o["id"])
        if p is not None and (p["on"], p["cmd"]) == (o["on"], o["cmd"]):
            continue
        at = next((w for x, w in _starts(texts) if x["id"] == o["id"]), None)
        if at is None:
            continue
        t, how = texts[at["path"]], at["how"]
        if how[0] == "block":
            a, b = how[1]
            texts[at["path"]] = t[:a] + (_start_line({**o, **p}) + "\n" if p else "") + t[b:]
        elif how[0] in ("part", "inline"):                 # (one of several in one command, or on one line: it leaves the others)
            a, b = how[1]
            if how[0] == "part":
                left = [x.strip() for x in at["cmd"].split(" & ")]
                left.remove(next(x for x in left if x == at["part"] or x[:-1].strip() == at["part"]))
                texts[at["path"]] = t[:a] + HL.quote(" & ".join(left)) + t[b:]
            else:
                m = re.match(r"[ \t]*;?[ \t]*", t[b:])
                texts[at["path"]] = t[:a] + t[b + m.end():]
            if p:
                more.append({**o, **p})
        else:
            a, b = how[1]
            line = t[a:b]
            if p is None:
                line = ""
            else:
                pad = re.match(r"[ \t]*", line).group(0)
                if p["on"]:
                    line = pad + line[len(pad):].replace("-- (off) ", "", 1)
                elif OFF_HERE.match(pad + "-- (off) " + line[len(pad):].rstrip("\n")):
                    line = pad + "-- (off) " + line[len(pad):]
                else:                                      # (written over several lines, say)
                    line = f'{pad}-- (off) hl.exec_cmd({HL.quote(p["cmd"])})' + ("\n" if line.endswith("\n") else "")
            texts[at["path"]] = t[:a] + line + t[b:]
    main = E.main_file()
    lines = E.lines_in(texts[main], START)
    if more or not lines and E.block_at(texts[main])[0] is not None:
        texts[main] = E.reblock(texts[main], START, lines + [_start_line(p) for p in more])
    return texts


def with_auto(want, was):
    """What changed in ~/.config/autostart: [(the file, its new text or None: it goes)]."""
    keep, out = {p["id"]: p for p in want}, []
    for o in was:
        if o["place"] != "auto" or keep.get(o["id"], {}).get("on") == o["on"]:
            continue
        path = os.path.join(AUTO, o["id"][5:])
        if o["id"] not in keep:
            out.append((path, None))
            continue
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            ls = [l for l in f.read().split("\n") if not re.match(r"Hidden\s*=", l)]
        i = next((i for i, l in enumerate(ls) if l.strip() == "[Desktop Entry]"), None)
        if i is not None:
            out.append((path, "\n".join(ls[:i + 1] + ([] if keep[o["id"]]["on"] else ["Hidden=true"]) + ls[i + 1:])))
    return out


# ================================================================== the apps there are
def _desktop(path):
    """The [Desktop Entry] of a launcher, in your language where it has it."""
    out, here = {}, False
    lang = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split(".")[0]
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for l in f:
                l = l.strip()
                if l.startswith("["):
                    here = l == "[Desktop Entry]"
                elif here and "=" in l and not l.startswith("#"):
                    k, _, v = l.partition("=")
                    out[k.strip()] = v.strip()
    except OSError:
        return {}
    for k in ("Name",):
        for x in (lang, lang.split("_")[0]):
            if x and out.get(f"{k}[{x}]"):
                out[k] = out[f"{k}[{x}]"]
                break
    return out


def _launchers():
    home = os.path.expanduser("~")
    bases = [os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    out = {}
    for base in [os.path.join(d, "applications") for d in bases if d] + [os.path.join(home, ".local/share/flatpak/exports/share/applications"),
                                                                       "/var/lib/flatpak/exports/share/applications"]:
        for root, _d, fs in os.walk(base, followlinks=True):
            for f in fs:
                p = os.path.join(root, f)
                i = os.path.relpath(p, base).replace(os.sep, "-")
                if not f.endswith(".desktop") or i in out:
                    continue
                d = _desktop(p)
                if d.get("Type", "Application") != "Application" or d.get("NoDisplay", "").lower() == "true" or d.get("Hidden", "").lower() == "true":
                    continue
                run = re.sub(r"\s*%[a-zA-Z]", "", d.get("Exec", "")).replace("%%", "%").strip()
                if d.get("Terminal", "").lower() == "true" and run:
                    try:
                        run = shlex.join(DT.terminal(shlex.split(run)) or shlex.split(run))
                    except ValueError:
                        pass
                out[i] = {"id": i[:-8], "name": d.get("Name") or i[:-8], "path": p, "icon": d.get("Icon", ""), "class": d.get("StartupWMClass", ""), "cmd": run}
    return sorted(out.values(), key=lambda a: a["name"].lower())


def _bare(cmd):
    """The command without what only starts it another way: "uwsm app -- firefox --new-window" → firefox --new-window."""
    return re.sub(r"^\s*(?:uwsm(?:-app| app)\s+(?:-\S+\s+)*(?:--\s+)?|env\s+(?:\w+=\S*\s+)*|exec\s+|setsid\s+(?:-f\s+)?|(?:\w+=\S*\s+)+|sleep\s+[\d.]+\s*(?:&&|;)\s*)*", "", cmd)


def _word(cmd):
    """The program a command runs."""
    w = _bare(cmd).split()
    return os.path.basename(w[0].strip("\"'")) if w else ""


def _by_command():
    out = {}
    for a in _launchers():
        out.setdefault(_word(a["cmd"]), a["name"])
    return out


def _named(cmd, apps):
    w = _word(cmd)
    return apps.get(w) if len(_bare(cmd).split()) <= 4 and w in apps else cmd


def windows():
    """The apps with a window open now: [{"class", "title", "size", "at"}], each once."""
    h = DT.hypr()
    out = {}
    for c in h.clients() if h is not None else []:
        k = c.get("class") or ""
        if k and k not in out and "OrbIt" not in k:
            out[k] = {"class": k, "title": c.get("title") or "", "size": c.get("size") or [1000, 700], "at": c.get("at") or [0, 0]}
    return list(out.values())


def installed(open_too=False):
    """[{"id", "name", "path", "icon", "class", "cmd"}]: the apps with a launcher; open_too: first those with a window open
    now, which say for sure what they're called ("open": True, "seen": their size and place)."""
    apps = _launchers()
    if not open_too:
        return apps
    first, there = [], set()
    for w in windows():
        k = w["class"].lower()
        a = next((a for a in apps if k in (a["class"].lower(), a["id"].lower())), None) or \
            next((a for a in apps if k and (a["id"].lower().split(".")[-1] == k or _word(a["cmd"]).lower() == k)), None)
        there.add(a["path"] if a else "")
        first.append({"id": w["class"], "name": a["name"] if a else w["class"], "path": "", "icon": a["icon"] if a else "", "class": w["class"], "cmd": "", "open": True,
                      "seen": {"move": f"{w['at'][0]},{w['at'][1]}", "size": f"{w['size'][0]},{w['size'][1]}"}})
    return sorted(first, key=lambda a: a["name"].lower()) + [a for a in apps if a["path"] not in there]
