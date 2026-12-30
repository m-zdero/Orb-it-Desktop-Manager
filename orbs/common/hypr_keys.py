"""Every keyboard shortcut in Hyprland, for Orb-it's Shortcuts page: what each does, its keys, and changing them.

A change is written into your Hyprland config, on the shortcut's own line (hypr_lines), and a new one is a new line in
hyprland.lua, beside your other shortcuts like it. Hyprland reads it again; if it reports a new error, or the shortcut didn't come out as asked,
the files go back as they were. The first change after Orb-it opens keeps a copy of the file (~/.config/orbs/hypr-backups).
Undoing (undo, restore) is for as long as Orb-it is open.

To know them all, one line at the top of hyprland.lua loads orbit-keys.lua, which only takes notes: as your config (and
any file it loads) sets its shortcuts, it writes what each does and where it is in $XDG_RUNTIME_DIR/orbit-shortcuts.jsonl.

An entry is known by its keys, and which one with those keys it is: "SUPER+Q#1". Orb-it's own (own:NAME) are in its
own file, orbit.lua, written by hypr_setup."""
import json
import os
import re
import shutil
import time

import hypr_lines as HL
import hypr_setup as HS
import orb_desktop as DT

HOME = os.path.expanduser("~")
CHOICES = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "orbs", "hypr-shortcuts.json")
MARK_START = "-- Orb-it's Shortcuts page"
MARK = "-- Orb-it's Shortcuts page (it only takes notes)"
MODS = ("SUPER", "CTRL", "ALT", "SHIFT")
MOD_NAMES = {"SUPER": "Super", "CTRL": "Ctrl", "CONTROL": "Ctrl", "ALT": "Alt", "SHIFT": "Shift", "MOD4": "Super",
             "WIN": "Super", "LOGO": "Super", "MOD1": "Alt", "SUPER_L": "Super", "SUPER_R": "Super"}
CANON = {"CONTROL": "CTRL", "MOD4": "SUPER", "WIN": "SUPER", "LOGO": "SUPER", "MOD1": "ALT", "PRIOR": "PAGE_UP",
         "NEXT": "PAGE_DOWN", "ENTER": "RETURN"}

LUA = r'''-- Orb-it's Shortcuts page. It only takes notes, as your config sets its shortcuts, so the page can
-- list them. Your shortcuts are in your own config, and that's where the page changes them.
local real_bind, real_unbind, real_submap = hl.bind, hl.unbind, hl.define_submap
local what, seen, submap = setmetatable({}, { __mode = "k" }), {}, ""
local out = io.open((os.getenv("XDG_RUNTIME_DIR") or "/tmp") .. "/orbit-shortcuts.jsonl", "w")

local function str(s)
    return '"' .. tostring(s):gsub('[%c"\\\127]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
end
local function json(v, deep)
    local t = type(v)
    if t == "number" or t == "boolean" then return tostring(v) end
    if t == "table" and (deep or 0) < 3 then
        local p = {}
        for k, x in pairs(v) do p[#p + 1] = str(k) .. ":" .. json(x, (deep or 0) + 1) end
        return "{" .. table.concat(p, ",") .. "}"
    end
    return str(v)
end
local function note(rec)
    if not out then return end
    local p = {}
    for k, v in pairs(rec) do p[#p + 1] = str(k) .. ":" .. json(v) end
    out:write("{" .. table.concat(p, ",") .. "}\n")
    out:flush()
end
local function plain(keys) return (keys:gsub("%s+", ""):upper()) end
local function from(level)
    local i = debug and debug.getinfo and debug.getinfo(level + 1, "Sl")
    return i and i.source or "", i and i.currentline or 0
end

-- what each dispatcher does, remembered as it's made
local function watch(t, path)
    for name, f in pairs(t) do
        if type(f) == "function" then
            t[name] = function(...)
                local d = f(...)
                if type(d) == "function" or type(d) == "userdata" then
                    what[d] = { path .. name, { ... } }
                end
                return d
            end
        elseif type(f) == "table" and path == "" then
            watch(f, name .. ".")
        end
    end
end
pcall(watch, hl.dsp, "")

local function describe(id, keys, d, opts, src, line)
    local w = what[d]
    opts = type(opts) == "table" and opts or {}
    note({ id = id, keys = keys, submap = submap, src = src, line = line,
           act = w and w[1] or type(d), args = w and w[2] or {}, desc = opts.description or opts.desc or "",
           mouse = opts.mouse and true or false, release = opts.release and true or false,
           ["repeat"] = opts.repeating and true or false })
end

hl.bind = function(keys, d, ...)
    if type(keys) == "string" then
        local k = submap .. (submap ~= "" and "/" or "") .. plain(keys)
        seen[k] = (seen[k] or 0) + 1
        local src, line = from(2)
        pcall(describe, k .. "#" .. seen[k], keys, d, (...), src, line)
    end
    return real_bind(keys, d, ...)
end
hl.unbind = function(keys, ...)
    pcall(note, { gone = tostring(keys) })
    return real_unbind(keys, ...)
end
hl.define_submap = function(name, ...)
    local before = submap
    submap = tostring(name)
    local r = real_submap(name, ...)
    submap = before
    return r
end

-- while new keys are being pressed on the page: a mode with no shortcuts in it, so they reach Orb-it
real_submap("orbit-capture", function() real_bind("XF86Launch9", function() end) end)
'''

# what a shortcut you add can do: (key, words, the Lua for it; %s: what's typed or picked, as a Lua string)
ACTIONS = [
    ("app", "Open an app", None),
    ("cmd", "Run a command", "hl.dsp.exec_cmd(%s)"),
    ("close", "Close the window", "hl.dsp.window.close()"),
    ("fullscreen", "Full screen, on or off", "hl.dsp.window.fullscreen()"),
    ("float", "Float the window, or tile it", 'hl.dsp.window.float({ action = "toggle" })'),
    ("pin", "Pin the window on every workspace", "hl.dsp.window.pin()"),
    ("center", "Centre the window", "hl.dsp.window.center()"),
    ("move", "Move the window in the layout", "hl.dsp.window.move({ direction = %s })"),
    ("swap", "Swap the window with its neighbour", "hl.dsp.window.swap({ direction = %s })"),
    ("go", "Go to a workspace", "hl.dsp.focus({ workspace = %s })"),
    ("send", "Move the window to a workspace", "hl.dsp.window.move({ workspace = %s })"),
    ("next", "Next workspace", 'hl.dsp.focus({ workspace = "e+1" })'),
    ("prev", "Previous workspace", 'hl.dsp.focus({ workspace = "e-1" })'),
    ("lock", "Lock the screen", 'hl.dsp.exec_cmd("' + os.path.join(HS.C, "hyprland", "session.sh") + ' lock")'),
    ("reload", "Read Hyprland's config again", "hl.dsp.reload_config()"),
]
DIRECTIONS = ["left", "right", "up", "down"]               # (what "move" and "swap" are given)
XF86 = {"XF86AUDIORAISEVOLUME": "Volume up", "XF86AUDIOLOWERVOLUME": "Volume down", "XF86AUDIOMUTE": "Mute",
        "XF86AUDIOMICMUTE": "Mute the microphone", "XF86MONBRIGHTNESSUP": "Brighter screen",
        "XF86MONBRIGHTNESSDOWN": "Dimmer screen", "XF86AUDIONEXT": "Next track", "XF86AUDIOPREV": "Previous track",
        "XF86AUDIOPLAY": "Play or pause", "XF86AUDIOPAUSE": "Pause", "XF86AUDIOSTOP": "Stop playing"}
GROUPS = ["Apps and commands", "Windows", "Workspaces", "Media and hardware keys", "Other"]


# ------------------------------------------------------------------ files
def available():
    """Hyprland's Lua config is what this works with."""
    return HS.kind() == "lua" and os.path.isfile(HS.main_config("lua"))


def lua_path():
    return os.path.join(DT.config_dir(), "orbit-keys.lua")


def list_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "orbit-shortcuts.jsonl")


def included():
    try:
        with open(HS.main_config("lua")) as f:
            return any(MARK_START in l for l in f)
    except OSError:
        return False


def choices():
    try:
        with open(CHOICES) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    ch, ad, rm = d.get("changed"), d.get("added"), d.get("removed")
    return {"changed": {k: v for k, v in (ch if isinstance(ch, dict) else {}).items() if v is False or isinstance(v, str)},
            "removed": [x for x in (rm if isinstance(rm, list) else []) if isinstance(x, str)],
            "added": [a for a in (ad if isinstance(ad, list) else [])
                      if isinstance(a, dict) and a.get("id") and a.get("keys") and a.get("do")]}


def _put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def action_lua(a):
    do, arg = a["do"], str(a.get("arg") or "")
    if do == "app":
        return f"hl.dsp.exec_cmd({HS._lua_str('gtk-launch ' + HS._sh_quote(arg.removesuffix('.desktop')))})"
    form = next((x[2] for x in ACTIONS if x[0] == do), None)
    if form is None:
        return None
    if "%s" not in form:
        return form
    return form % (arg if do in ("go", "send") and re.fullmatch(r"[1-9]\d*", arg) else HS._lua_str(arg))


def errors():
    h = DT.hypr()
    out = (h.ask("configerrors") or "") if h is not None else ""
    return {l.strip() for l in out.splitlines() if l.strip() and l.strip().lower() not in ("no errors", "ok")}


def _reload(keep=True):
    """Hyprland reads its config again. True once it has written the new list."""
    h = DT.hypr()
    if h is None:
        return False
    h.ask('eval hl.dispatch(hl.dsp.submap("reset"))')
    t = time.time()
    try:
        os.remove(list_path())                       # (it's made again as the config is read)
    except OSError:
        pass
    h.reload(keep)
    while time.time() - t < 3:
        if os.path.exists(list_path()):
            time.sleep(0.15)
            return True
        time.sleep(0.05)
    return False


def turn_on():
    """The one line at the top of hyprland.lua (a copy of it is kept). (ok, what happened)."""
    main = HS.main_config("lua")
    if not available():
        return False, "Orb-it found no hyprland.lua"
    if included():
        _put(lua_path(), LUA)
        return (True, "Orb-it lists your shortcuts") if _reload() else (False, "Hyprland didn't answer")
    before = errors()
    copy = main + ".before-orbit-keys-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(main, copy)
    with open(main) as f:
        body = f.read()
    _put(lua_path(), LUA)
    _write_main(main, f'pcall(require, "orbit-keys")   {MARK}\n{body}')
    if _reload() and not (errors() - before):
        return True, "Orb-it lists your shortcuts"
    new = sorted(errors() - before)
    _write_main(main, body)
    _reload()
    return False, "Hyprland didn't accept it, so your config is as it was" + (f": {new[0][:160]}" if new else "")


def _write_main(main, text):
    """hyprland.lua, written in place when it's a link (a dotfiles folder), so the link stays."""
    real = os.path.realpath(main)
    mode = os.stat(real).st_mode
    with open(real + ".orbit-tmp", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
    os.chmod(real + ".orbit-tmp", mode)
    os.replace(real + ".orbit-tmp", real)


def turn_off():
    main = HS.main_config("lua")
    if included():
        with open(main) as f:
            lines = f.readlines()
        shutil.copy2(main, main + ".before-orbit-keys-off-" + time.strftime("%Y%m%d-%H%M%S"))
        _write_main(main, "".join(l for l in lines if MARK_START not in l))
    if os.path.isfile(lua_path()):
        os.replace(lua_path(), lua_path() + ".off-" + time.strftime("%Y%m%d-%H%M%S"))


# ------------------------------------------------------------------ keys
def plain(keys):
    """The same keys the same way, however they're written: "shift + SUPER+q" → "SUPER+SHIFT+Q"."""
    p = [CANON.get(x, x) for x in (x.strip().upper() for x in str(keys).split("+")) if x]
    return "+".join([m for m in MODS if m in p] + sorted(x for x in p if x not in MODS))


def shown(keys):
    """As Orb-it writes keys: "SUPER + SHIFT + Q" → "Super+Shift+Q"."""
    p = [x.strip() for x in str(keys).split("+") if x.strip()]
    if {x.upper() for x in p} <= {"SUPER", "SUPER_L", "SUPER_R"}:
        return "Super"
    names = {"MOUSE:272": "left button", "MOUSE:273": "right button", "MOUSE:274": "middle button",
             "MOUSE_UP": "scroll up", "MOUSE_DOWN": "scroll down", "RETURN": "Return", "SPACE": "Space",
             "DELETE": "Del", "INSERT": "Ins", "PRIOR": "PgUp", "PAGE_UP": "PgUp", "NEXT": "PgDown",
             "PAGE_DOWN": "PgDown", "ESCAPE": "Esc", "LEFT": "Left", "RIGHT": "Right", "UP": "Up", "DOWN": "Down",
             "COMMA": ",", "PERIOD": ".", "SLASH": "/", "BACKSLASH": "\\", "MINUS": "-", "EQUAL": "=",
             "SEMICOLON": ";", "APOSTROPHE": "'", "GRAVE": "`", "BRACKETLEFT": "[", "BRACKETRIGHT": "]"}
    mods = [MOD_NAMES[x.upper()] for x in p if x.upper() in MOD_NAMES]
    rest = [names.get(x.upper()) or (x.upper() if len(x) == 1 else re.sub(r"^XF86", "", x)) for x in p
            if x.upper() not in MOD_NAMES]
    return "+".join([m for m in ("Super", "Ctrl", "Alt", "Shift") if m in mods] + rest)


def pausing(on):
    """While new keys are pressed on a page: Hyprland's shortcuts wait (15 s at most, whatever happens to Orb-it)."""
    h = DT.hypr()
    if h is None or not included():
        return
    if on:
        h.ask('eval hl.dispatch(hl.dsp.submap("orbit-capture")) hl.timer(function() hl.dispatch(hl.dsp.submap("reset")) '
              'end, { timeout = 15000, type = "oneshot" })')
    else:
        h.ask('eval hl.dispatch(hl.dsp.submap("reset"))')


# ------------------------------------------------------------------ the list
def swap_words(d):
    where = {"left": "on its left", "right": "on its right", "up": "above", "down": "below"}
    return f"Swap the window with the one {where.get(d, d)}"


def _name(e):
    """What it does, in words."""
    a, act = e.get("args") or {}, e.get("act") or ""
    first = a.get("1")
    t = first if isinstance(first, dict) else {}
    if e.get("desc"):
        return e["desc"]
    key = plain(e["keys"]).split("+")[-1]
    if key in XF86:
        return XF86[key]
    ws, d = t.get("workspace"), t.get("direction")
    d = {"l": "left", "r": "right", "u": "up", "d": "down"}.get(d, d)
    if isinstance(ws, str) and re.fullmatch(r"[em]?[+-]1", ws):
        ws = "the next workspace" if "+" in ws else "the previous workspace"
    elif isinstance(ws, str) and ws.startswith("special"):
        ws = "the hidden workspace" + (f" {ws[8:]}" if len(ws) > 8 else "")
    elif ws is not None:
        ws = f"workspace {ws}"
    if act in ("exec_cmd", "exec_raw"):
        cmd = str(first or "").strip()
        word = os.path.basename(cmd.split()[0].strip("'\"")) if cmd.split() else ""
        return f"Open {word}" if cmd and len(cmd.split()) == 1 else f"Run {cmd}"
    if act == "focus":
        return f"Go to {ws}" if ws else f"Focus the window {d}" if d in ("left", "right") else \
            f"Focus the window {'above' if d == 'up' else 'below'}" if d else "Focus a window"
    if act == "window.move":
        return f"Move the window to {ws}" if ws else f"Move the window {d}" if d else \
            "Move the window with the mouse" if e.get("mouse") else "Move the window"
    simple = {"window.close": "Close the window", "window.kill": "Force the window to quit",
              "window.float": "Float the window, or tile it", "window.fullscreen": "Full screen, on or off",
              "window.fullscreen_state": "Change the window's full screen", "window.pseudo": "Keep the window's own size in its tile",
              "window.drag": "Move the window with the mouse", "window.center": "Centre the window",
              "window.pin": "Pin the window on every workspace", "window.cycle_next": "Next window",
              "window.bring_to_top": "Bring the window to the front", "group.toggle": "Group windows in tabs",
              "group.next": "Next tab in the group", "group.prev": "Previous tab in the group",
              "exit": "Leave Hyprland (log out)", "reload_config": "Read Hyprland's config again",
              "dpms": "Turn the screen off or on"}
    if act == "window.resize":
        return "Resize the window with the mouse" if e.get("mouse") else "Resize the window"
    if act == "window.swap":
        return swap_words(d) if d else "Swap windows"
    if act in simple:
        return simple[act]
    if act == "workspace.toggle_special":
        return "Show or hide the hidden workspace" + (f" {first}" if first else "")
    if act == "layout":
        return f"Layout: {first}"
    if act == "submap":
        return "Leave this mode" if first == "reset" else f"Mode: {first}"
    if act == "function":
        return "Something your config does itself"
    return act.replace(".", " ").replace("_", " ").capitalize() or "Something"


def _group(e):
    act, a = e.get("act") or "", (e.get("args") or {}).get("1")
    t = a if isinstance(a, dict) else {}
    if "XF86" in e["keys"].upper():
        return "Media and hardware keys"
    if act.startswith("workspace") or t.get("workspace") is not None:
        return "Workspaces"
    if act.startswith(("window", "group")) or act in ("focus", "layout"):
        return "Windows"
    if act in ("exec_cmd", "exec_raw", "global"):
        return "Apps and commands"
    return "Other"


def _command(text):
    """A command, for telling whether two are the same: no %U and the like, and its program without the folder."""
    p = re.sub(r"\s%[a-zA-Z]\b", "", " " + str(text)).split()
    return " ".join([os.path.basename(p[0].strip("'\"")), *p[1:]]) if p else ""


def _does(e):
    """Which of ACTIONS it is, and what with: ("close", ""), ("go", "3"), ("app", "org.x"), ("cmd", "foot"); or None."""
    act, a = e.get("act") or "", (e.get("args") or {}).get("1")
    t = a if isinstance(a, dict) else {}
    ws = t.get("workspace")
    if e.get("submap"):
        return None                                       # (only in that mode)
    if act in ("exec_cmd", "exec_raw") and isinstance(a, str):
        m = re.fullmatch(r"gtk-launch '?([^'\s]+)'?", a.strip())
        return ("app", m.group(1).removesuffix(".desktop")) if m else ("cmd", _command(a))
    if act == "focus" and ws is not None:
        n = re.fullmatch(r"[emr]?([+-])1", str(ws))
        return ("next" if n.group(1) == "+" else "prev", "") if n else ("go", str(ws))
    if act == "window.move" and ws is not None:
        return ("send", str(ws))
    if act in ("window.move", "window.swap") and t.get("direction"):
        d = str(t["direction"]).lower()
        return (act[7:], next((x for x in DIRECTIONS if x[0] == d or x == d), d))
    if act in ("window.float", "window.pin", "window.fullscreen") and t.get("action", "toggle") != "toggle":
        return None
    if act == "window.fullscreen" and t.get("mode") not in (None, "fullscreen", 0):
        return None                                       # (maximizing is another thing)
    fixed = {"window.close": "close", "window.fullscreen": "fullscreen", "window.float": "float", "window.pin": "pin",
             "window.center": "center", "reload_config": "reload"}
    return (fixed[act], "") if act in fixed else None


def taken(all_, do, arg="", exec_=""):
    """The entry that already does this, on or off, or None. One that uses the mouse doesn't count: you may want keys
    for it too. exec_: how an app is started, since your config may start it by its command."""
    want = [(do, str(arg).removesuffix(".desktop") if do == "app" else _command(arg) if do == "cmd" else str(arg))]
    if do == "app" and _command(exec_):
        want.append(("cmd", _command(exec_)))
    return next((x for x in all_ if x.get("does") in want and not x["mouse"]), None)


def _path(src):
    p = str(src or "").removeprefix("@")
    return os.path.normpath(os.path.join(DT.config_dir(), p)) if p else ""


def _read(path):
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def _noted():
    """What Hyprland noted, in order, each with where it's written: "site" (hypr_lines.Site, or None), "nth" on its line,
    "shared" (that hl.bind sets several), "on", and "gone" (hl.unbind takes the keys away again)."""
    try:
        with open(list_path()) as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    got = []
    for l in lines:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if "gone" in e:
            for g in got:
                if e["gone"] == "all" or plain(g["keys"]) == plain(e["gone"]):
                    g["gone"] = True
        elif e.get("id"):
            e.update(path=_path(e.get("src")), gone=False)
            if os.path.basename(e["path"]) != "orbit.lua":           # (Orb-it's own)
                got.append(e)
    at, texts = {}, {}
    for e in got:
        at.setdefault((e["path"], e["line"]), []).append(e)
    for (path, line), es in at.items():
        try:
            if path not in texts:
                texts[path] = _read(path)
            here = HL.sites(texts[path], line)
        except (OSError, HL.CantEdit):
            here = []
        for i, e in enumerate(es):
            fits = here and len(es) % len(here) == 0
            e["nth"] = i % len(here) if fits else 0
            e["site"] = here[e["nth"]] if fits else None
            e["shared"] = bool(fits) and (len(es) > len(here) or e["site"].shared)
            e["on"] = e["site"].is_on(e["keys"]) if fits else True
    return got


def entries():
    """[{"id", "name", "group", "keys", "was" (when Orb-it opened, if you've changed them since), "on", "where", "detail",
    "submap", "mouse", "clash": [names]}]. Orb-it's own come from its settings, the rest from what Hyprland noted."""
    out, hidden = [], choices()["removed"]
    for name, words, _s, default in HS.BINDS:
        keys, id_ = HS.keys_for(name), "own:" + name
        if keys or id_ not in hidden:
            out.append({"id": id_, "name": words, "group": "Orb-it", "keys": DT.key_to_hypr(keys or default),
                        "on": bool(keys), "where": "", "detail": "", "submap": "", "mouse": False, "does": None})
    for e in _noted():
        if e["gone"]:
            continue
        args = (e.get("args") or {}).get("1")
        out.append({"id": e["id"], "name": _name(e), "group": _group(e), "keys": e["keys"], "on": e["on"],
                    "where": f"{os.path.basename(e['path'])}, line {e['line']}" if e["path"] and e.get("line") else "",
                    "detail": args if e.get("act") in ("exec_cmd", "exec_raw") and isinstance(args, str) else "",
                    "submap": e.get("submap") or "", "mouse": "MOUSE" in e["keys"].upper(),
                    "does": _does(e)})
    by = {}
    for x in out:
        was = SESSION["was"].get(x["id"])
        x["was"] = was if was and plain(was) != plain(x["keys"]) else None
        if x["on"]:
            by.setdefault((x["submap"], plain(x["keys"])), []).append(x)
    for x in out:
        x["clash"] = [y["name"] for y in by.get((x["submap"], plain(x["keys"])), []) if y is not x] if x["on"] else []
    return out


def check(id_, text, submap=""):
    """Before using keys ("Super+T") for an entry: (why not, or None; the names of what has them now)."""
    p = [x for x in text.split("+") if x]
    alone = p and p[-1] not in ("Super", "Ctrl", "Alt", "Shift") and not {"Super", "Ctrl", "Alt"} & set(p)
    if alone and not re.fullmatch(r"F\d{1,2}|Print|Pause|XF86\w+", p[-1]):
        return f"{text} on its own would stop that key typing: hold Super, Ctrl or Alt with it", []
    k = plain(DT.key_to_hypr(text))
    return None, [x["name"] for x in entries() if x["id"] != id_ and x["on"] and x["submap"] == submap and plain(x["keys"]) == k]


# ------------------------------------------------------------------ changing them
# for as long as Orb-it is open: the keys each one had, what was removed, and the files copied already
SESSION = {"was": {}, "removed": [], "copied": set()}


def _backup(path):
    if path in SESSION["copied"]:
        return
    d = os.path.join(os.path.dirname(CHOICES), "hypr-backups")
    os.makedirs(d, exist_ok=True)
    shutil.copy2(path, os.path.join(d, os.path.basename(path) + "." + time.strftime("%Y%m%d-%H%M%S")))
    SESSION["copied"].add(path)


def _edit(jobs, new_line=None, put_back=None):
    """Does the jobs in the config. jobs: [(id, "keys", "SUPER + W") | (id, "on", bool) | (id, "remove", None)];
    new_line: one more for the end of hyprland.lua; put_back: something removed (SESSION). (ok, why not)."""
    got = _noted()
    order, want = [e["id"] for e in got], {e["id"]: [plain(e["keys"]), e["on"], e["gone"]] for e in got}
    texts, spots, taken = {}, {}, []
    for id_, do, arg in jobs:
        e = next((x for x in got if x["id"] == id_), None)
        if e is None:
            return False, "That shortcut isn't in your config any more"
        where = f"{os.path.basename(e['path'])}, line {e['line']}"
        if e["site"] is None:
            return False, f"Orb-it can't see how that one is written, so change it in {where}"
        spot = spots.setdefault((e["path"], e["line"], e["nth"]), {"site": e["site"], "cut": False, "ids": []})
        try:
            if do == "keys":
                e["keys"] = e["site"].set_keys(e["keys"], arg, e["shared"],
                                               {x["keys"] for x in got if x is not e and x["site"] is e["site"]})
                want[id_][0] = plain(arg)
            elif do == "on":
                e["site"].turn(e["keys"], arg, e["shared"])
                want[id_][1] = arg
            else:
                orig = e["site"].was(e["keys"])
                if e["shared"]:
                    e["site"].remove(e["keys"])
                else:
                    e["site"].whole()
                    spot["cut"] = True
                spot["ids"].append((id_, orig, e["nth"]))
                want.pop(id_)
        except HL.CantEdit as x:
            return False, f"Orb-it can't change that one ({x}): it's in {where}"
    cuts = {}                                                        # path: [(from, to, new words)]
    for (path, _l, _n), spot in spots.items():
        site = spot["site"]
        a, b = site.whole() if spot["cut"] else (site.start, site.end)
        cuts.setdefault(path, []).append((a, b, "" if spot["cut"] else str(site)))
        for id_, orig, nth in spot["ids"]:
            taken.append({"id": id_, "orig": orig, "nth": nth, "path": path, "at": a, "i": order.index(id_),
                          "text": site.text[a:b], "cut": spot["cut"]})
    main = HS.main_config("lua")
    try:
        for path in {*cuts, *([main] if new_line else []), *([put_back["path"]] if put_back else [])}:
            texts[path] = [_read(path)] * 2
    except OSError as x:
        return False, f"Orb-it can't read {x.filename}"
    marks = [dict(r) for r in SESSION["removed"]]                     # (where removed ones go back, as the text moves)
    for r in marks:
        if r["path"] in texts and r.get("stamp") != texts[r["path"]][0]:
            r["stamp"], r["path"] = None, ""                          # (you edited that file: its place isn't known now)
    if put_back:
        marks = [r for r in marks if r["tag"] != put_back["tag"]]
        path, at = put_back["path"], put_back["at"]
        if put_back["cut"]:
            cuts.setdefault(path, []).append((at, at, put_back["text"]))
        else:                                                         # one of several: its line has it again
            try:
                site = HL.sites(texts[path][0], texts[path][0].count("\n", 0, at) + 1)[put_back["nth"]]
            except (HL.CantEdit, IndexError):
                return False, "Orb-it can't find where it was"
            site.gone.discard(put_back["orig"])
            cuts.setdefault(path, []).append((site.start, site.end, str(site)))
    for path, cs in cuts.items():
        t = texts[path][1]
        for a, b, new in sorted(cs, reverse=True):
            t = t[:a] + new + t[b:]
            for r in marks + taken:
                if r["path"] == path and r["at"] > a:
                    r["at"] += len(new) - (b - a)
        texts[path][1] = t
    skip = None
    if new_line:
        texts[main][1], n = _place(texts[main][1], new_line)
        skip = (os.path.realpath(main), n)
    why = _swap(texts, None if put_back else [want[i] for i in order if i in want], skip)
    if why:
        return False, why
    # the same ones, by the names they go by now
    new = [e for e in _noted() if not _is(e, skip)]
    ids = [i for i in order if i in want]
    if put_back:
        ids.insert(min(put_back["i"], len(ids)), put_back["id"])
        for r in marks:
            r["i"] = r.get("i", 0) + (r.get("i", 0) >= put_back["i"])
    for t in taken:
        for r in marks:
            r["i"] = r.get("i", 0) - (r.get("i", 0) > t["i"])
    if len(new) == len(ids):
        now = dict(zip(ids, (e["id"] for e in new)))
        SESSION["was"] = {now.get(i, i): k for i, k in SESSION["was"].items() if i in now or i.startswith("own:")}
    else:
        now = {}
        SESSION["was"] = {i: k for i, k in SESSION["was"].items() if i.startswith("own:")}
    for r in taken + marks:                                           # (a file you edit meanwhile: hands off)
        if r["path"] and r["path"] in texts:
            r["stamp"] = texts[r["path"]][1]
    SESSION["removed"] = marks + taken
    return True, now


def _is(e, at):
    """It's the one at (path, line): a shortcut just added."""
    return bool(at) and e.get("line") == at[1] and os.path.realpath(e.get("path") or "") == at[0]


def _kind(text):
    """Which group of shortcuts a line of the config is in (as _group, from how it's written)."""
    if "XF86" in text.upper():
        return "Media and hardware keys"
    if re.search(r"workspace", text):
        return "Workspaces"
    if re.search(r"hl\.dsp\.(window|group|layout)\b|hl\.dsp\.focus\(\s*\{\s*direction", text):
        return "Windows"
    if re.search(r"exec_cmd|exec_raw", text):
        return "Apps and commands"
    return "Other"


def _place(text, line):
    """(text, the line it's on) with a new shortcut among the others like it: after the last of its kind in the first run
    of shortcuts that has one; else after your last shortcut; else before Hyprspace's block (else at the end). Only
    shortcuts at the start of a line count: not one in a loop, a function, a comment, or Orb-it's block."""
    mask = HL._mask(text)
    stop = text.find("\n-- >>> ORB-IT HYPRSPACE: START >>>")
    stop = len(text) if stop < 0 else stop + 1
    binds = []                                                       # (start, end of its last line)
    for m in re.finditer(r"(?m)^hl\s*\.\s*bind\s*\(", mask[:stop]):
        try:
            b = HL._close(mask, m.end() - 1)
        except HL.CantEdit:
            continue
        e = text.find("\n", b)
        binds.append((m.start(), len(text) if e < 0 else e + 1))
    kind, at = _kind(line), None
    runs, run = [], []
    for s, e in binds:
        if run and text[run[-1][1]:s].strip():
            runs.append(run)
            run = []
        run.append((s, e))
    if run:
        runs.append(run)
    for run in runs:
        mine = [e for s, e in run if _kind(text[s:e]) == kind]
        if mine:
            at = mine[-1]
            break
    if at is None and binds:
        at = binds[-1][1]
    if at is None:
        at = stop if stop < len(text) else len(text)
    before = text[:at]
    if before and not before.endswith("\n"):
        before += "\n"
    new = before + line + "\n" + text[at:]
    return new, before.count("\n") + 1


def _swap(texts, want, skip):
    """The new files, and Hyprland reading them. Why it didn't work (the files are as they were then), or None.
    skip: (path, line) of a shortcut just added, which isn't in want."""
    before = errors()
    real = {p: os.path.realpath(p) for p in texts}
    if any(not os.access(os.path.dirname(r), os.W_OK) or not os.access(r, os.W_OK) for r in real.values()):
        return "Orb-it isn't allowed to change that file"
    for p in texts:
        _backup(p)
    for p, (_old, new) in texts.items():
        _write_main(p, new)
    why = "Hyprland didn't answer"
    if _reload():
        bad = sorted(errors() - before)
        why = f"Hyprland didn't accept it: {bad[0][:160]}" if bad else None
        for _ in range(4):                                            # (it may be reading them a second time by itself)
            if why:
                break
            now = [[plain(e["keys"]), e["on"], e["gone"]] for e in _noted() if not _is(e, skip)]
            if want is None or now == want:
                return None
            time.sleep(0.4)
        why = why or "Something else in your config decides that one"
    for p, (old, _new) in texts.items():
        _write_main(p, old)
    _reload()
    return why + ". It's as it was before"


def _hide(id_, yes):
    ch = choices()
    ch["removed"] = sorted({*ch["removed"], id_} if yes else {*ch["removed"]} - {id_})
    _put(CHOICES, json.dumps(ch, indent=1) + "\n")


def _own_default(id_):
    return next(b[3] for b in HS.BINDS if "own:" + b[0] == id_)


def _off(others):
    """What has the keys now goes off: (jobs for the config, Orb-it's own)."""
    return [(x["id"], "on", False) for x in others if not x["id"].startswith("own:")], \
           [x["id"] for x in others if x["id"].startswith("own:")]


def _have(all_, id_, submap, keys):
    return [x for x in all_ if x["id"] != id_ and x["on"] and x["submap"] == submap and plain(x["keys"]) == plain(keys)]


def _off_words(others):
    return f" ({others[0]['name']} is off now)" if others else ""


def set_keys(id_, text, override=False, exact=None):
    """New keys for an entry; override: whatever has them now is turned off. (ok, what happened)."""
    all_ = entries()
    me = next((x for x in all_ if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    keys = exact or DT.key_to_hypr(text)
    others = _have(all_, id_, me["submap"], keys)
    if others and not override:
        return False, f"{text} is already used for {others[0]['name']}"
    jobs, own = _off(others)
    SESSION["was"].setdefault(id_, me["keys"])
    if not id_.startswith("own:"):
        jobs += [(id_, "keys", keys), (id_, "on", True)]
    if jobs:
        ok, words = _edit(jobs)
        if not ok:
            if SESSION["was"].get(id_) == me["keys"]:
                SESSION["was"].pop(id_)
            return ok, words
    for x in own:
        HS.save_keys(x[4:], "")
    if id_.startswith("own:"):
        _hide(id_, False)
        HS.save_keys(id_[4:], text)
    return True, f"{me['name']}: {text}" + _off_words(others)


def turn(id_, on):
    me = next((x for x in entries() if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    if id_.startswith("own:"):
        name = id_[4:]
        if not on:
            SESSION.setdefault("own", {})[id_] = HS.keys_for(name)
        HS.save_keys(name, (SESSION.get("own", {}).get(id_) or _own_default(id_)) if on else "")
        ok = True
    else:
        ok, words = _edit([(id_, "on", on)])
    return ok, f"{me['name']} is {'on' if on else 'off'}" if ok else words


def undo(id_):
    """The keys it had when Orb-it opened."""
    was = SESSION["was"].get(id_)
    if not was:
        return False, "There's nothing to undo"
    return set_keys(id_, shown(was), override=True, exact=was)


def add(do, arg, name, text, override=False):
    keys = DT.key_to_hypr(text)
    others = _have(entries(), "", "", keys)
    if others and not override:
        return False, f"{text} is already used for {others[0]['name']}"
    jobs, own = _off(others)
    ok, words = _edit(jobs, _line({"do": do, "arg": arg, "name": name, "keys": keys}))
    if ok:
        for x in own:
            HS.save_keys(x[4:], "")
    return ok, f"Added {text}: {name}" + _off_words(others) if ok else words


def _line(a):
    lua = action_lua(a)
    return lua and f"hl.bind({HL.quote(a['keys'])}, {lua}, {{ description = {HL.quote(a.get('name') or '')} }})" + \
        ("" if a.get("on", True) else ":set_enabled(false)")


def remove(id_):
    """Out of the config (its line goes). It can be put back while Orb-it is open: restore. (ok, what happened)."""
    me = next((x for x in entries() if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    if id_.startswith("own:"):
        SESSION["removed"].append({"id": id_, "keys": HS.keys_for(id_[4:]), "path": "", "at": 0, "name": me["name"], "tag": time.time()})
        _hide(id_, True)
        HS.save_keys(id_[4:], "")
        return True, f"Removed: {me['name']}"
    was = SESSION["was"].pop(id_, None)
    ok, words = _edit([(id_, "remove", None)])
    if ok:
        SESSION["removed"][-1].update(name=me["name"], keys=me["keys"], tag=time.time(), was=was)
    elif was:
        SESSION["was"][id_] = was
    return ok, f"Removed: {me['name']}" if ok else words


def removed():
    """[{"tag", "name", "keys"}]: what you've removed since Orb-it opened."""
    return [{"tag": r["tag"], "name": r["name"], "keys": DT.key_to_hypr(r["keys"]) if r["id"].startswith("own:") else r["keys"]}
            for r in SESSION["removed"]]


def restore(tag):
    r = next((x for x in SESSION["removed"] if x["tag"] == tag), None)
    if r is None:
        return False, "It can't be brought back any more"
    if r["id"].startswith("own:"):
        _hide(r["id"], False)
        HS.save_keys(r["id"][4:], r["keys"] or _own_default(r["id"]))
        SESSION["removed"].remove(r)
        return True, f"It's back: {r['name']}"
    if not r["path"] or _read(r["path"]) != r["stamp"]:
        return False, "Your config was edited since, so Orb-it can't put it back by itself"
    ok, words = _edit([], put_back=r)
    if ok and r.get("was") and words.get(r["id"]):
        SESSION["was"][words[r["id"]]] = r["was"]
    return ok, f"It's back: {r['name']}" if ok else words


def move_in():
    """Changes made before version 54 were kept beside the config (hypr-shortcuts.json): into the config, once."""
    ch = choices()
    if not included():
        return
    try:
        old = open(lua_path()).read() != LUA
    except OSError:
        old = True
    if old:                                                           # (from here on it only takes notes)
        _put(lua_path(), LUA)
        with open(HS.main_config("lua")) as f:
            lines = f.readlines()
        _write_main(HS.main_config("lua"), "".join(
            f'pcall(require, "orbit-keys")   {MARK}\n' if MARK_START in l else l for l in lines))
        _reload()
    gone = {i for i in ch["removed"] if not i.startswith("own:")}
    if not (ch["changed"] or ch["added"] or gone):
        return
    shutil.copy2(CHOICES, CHOICES + ".before-" + time.strftime("%Y%m%d-%H%M%S"))
    there = {e["id"] for e in _noted()}
    jobs = [(i, "remove", None) for i in sorted(gone & there)]
    for i, v in ch["changed"].items():
        if i in there and i not in gone:
            jobs.append((i, "on", False) if v is False else (i, "keys", v))
    lines = "\n".join(x for x in map(_line, ch["added"]) if x)
    left = []
    if jobs:
        ok, _w = _edit(jobs)
        if not ok:                                                    # (one that can't be: the others still go in)
            now = {}
            for i, do, v in jobs:
                ok, w = _edit([(now.get(i, i), do, v)])
                if not ok:
                    left.append(f"{i}: {w}")
                else:
                    was = {**{j: j for j in there}, **now}
                    now = {a: w.get(b, b) for a, b in was.items()}
    for x in lines.splitlines():
        ok, w = _edit([], x)
        if not ok:
            left.append(f"{x}: {w}")
    SESSION["was"], SESSION["removed"] = {}, []
    _put(CHOICES, json.dumps({"removed": [i for i in ch["removed"] if i.startswith("own:")]}, indent=1) + "\n")
    return left
