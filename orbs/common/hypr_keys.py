"""Every keyboard shortcut in Hyprland, for Orb-it's Shortcuts page: what each does, its keys, and changing them.

Your own config lines are never rewritten. One line at the top of hyprland.lua loads orbit-keys.lua before anything
else. That file stands in front of hl.bind, so as your config (and any file it loads) sets its shortcuts it
  - notes each one, with what it does and where it's written, in $XDG_RUNTIME_DIR/orbit-shortcuts.jsonl
  - gives it other keys, or leaves it off, if you said so on the page
  - adds the shortcuts you made there
Take the line out and everything is as your config says. What you chose is in ~/.config/orbs/hypr-shortcuts.json.

An entry is known by the keys your config gives it, and which one with those keys it is: "SUPER+Q#1"."""
import json
import os
import re
import shutil
import time

import hypr_setup as HS
import orb_desktop as DT

HOME = os.path.expanduser("~")
CHOICES = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "orbs", "hypr-shortcuts.json")
MARK = "-- Orb-it's Shortcuts page (take this line out to turn its changes off)"
MODS = ("SUPER", "CTRL", "ALT", "SHIFT")
MOD_NAMES = {"SUPER": "Super", "CTRL": "Ctrl", "CONTROL": "Ctrl", "ALT": "Alt", "SHIFT": "Shift", "MOD4": "Super",
             "WIN": "Super", "LOGO": "Super", "MOD1": "Alt", "SUPER_L": "Super", "SUPER_R": "Super"}
CANON = {"CONTROL": "CTRL", "MOD4": "SUPER", "WIN": "SUPER", "LOGO": "SUPER", "MOD1": "ALT", "PRIOR": "PAGE_UP",
         "NEXT": "PAGE_DOWN", "ENTER": "RETURN"}

LUA = r'''-- Orb-it's Shortcuts page. Orb-it rewrites this file; your own shortcuts stay in your own config.
-- It stands in front of hl.bind: it notes each shortcut for the page, and gives it the keys you chose there.
local CHANGED = {
@CHANGED@}
local REMOVED = {
@REMOVED@}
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
    return i and i.short_src or "", i and i.currentline or 0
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

local function describe(id, keys, now, d, opts, src, line)
    local w = what[d]
    opts = type(opts) == "table" and opts or {}
    note({ id = id, keys = keys, now = now or keys, on = now ~= false and not REMOVED[id], removed = REMOVED[id] or false, submap = submap, src = src, line = line,
           act = w and w[1] or type(d), args = w and w[2] or {}, desc = opts.description or opts.desc or "",
           mouse = opts.mouse and true or false, release = opts.release and true or false,
           ["repeat"] = opts.repeating and true or false })
end

hl.bind = function(keys, d, ...)
    if type(keys) ~= "string" then return real_bind(keys, d, ...) end
    local k = submap .. (submap ~= "" and "/" or "") .. plain(keys)
    seen[k] = (seen[k] or 0) + 1
    local id = k .. "#" .. seen[k]
    local now = CHANGED[id]
    local b = real_bind(type(now) == "string" and now or keys, d, ...)
    if REMOVED[id] and b then
        pcall(function() b:remove() end)
    elseif now == false and b then
        pcall(function() b:set_enabled(false) end)
    end
    local src, line = from(2)
    pcall(describe, id, keys, now, d, (...), src, line)
    return b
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

-- the ones you added on the page
local function add(id, name, keys, d)
    local b = real_bind(keys, d, { description = name })
    pcall(describe, id, keys, nil, d, { description = name }, "", 0)
    return b
end
@ADDED@'''

# what a shortcut you add can do: (key, words, the Lua for it; %s: what's typed or picked, as a Lua string)
ACTIONS = [
    ("app", "Open an app", None),
    ("cmd", "Run a command", "hl.dsp.exec_cmd(%s)"),
    ("close", "Close the window", "hl.dsp.window.close()"),
    ("fullscreen", "Full screen, on or off", "hl.dsp.window.fullscreen()"),
    ("float", "Float the window, or tile it", 'hl.dsp.window.float({ action = "toggle" })'),
    ("pin", "Pin the window on every workspace", "hl.dsp.window.pin()"),
    ("center", "Centre the window", "hl.dsp.window.center()"),
    ("go", "Go to a workspace", "hl.dsp.focus({ workspace = %s })"),
    ("send", "Move the window to a workspace", "hl.dsp.window.move({ workspace = %s })"),
    ("next", "Next workspace", 'hl.dsp.focus({ workspace = "e+1" })'),
    ("prev", "Previous workspace", 'hl.dsp.focus({ workspace = "e-1" })'),
    ("reload", "Read Hyprland's config again", "hl.dsp.reload_config()"),
]
XF86 = {"XF86AUDIORAISEVOLUME": "Volume up", "XF86AUDIOLOWERVOLUME": "Volume down", "XF86AUDIOMUTE": "Mute",
        "XF86AUDIOMICMUTE": "Mute the microphone", "XF86MONBRIGHTNESSUP": "Brighter screen",
        "XF86MONBRIGHTNESSDOWN": "Dimmer screen", "XF86AUDIONEXT": "Next track", "XF86AUDIOPREV": "Previous track",
        "XF86AUDIOPLAY": "Play or pause", "XF86AUDIOPAUSE": "Pause", "XF86AUDIOSTOP": "Stop playing"}
GROUPS = ["Added here", "Apps and commands", "Windows", "Workspaces", "Media and hardware keys", "Other"]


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
            return any(MARK in l for l in f)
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


def render(ch=None):
    ch = ch or choices()
    changed = "".join(f"    [{HS._lua_str(k)}] = {'false' if v is False else HS._lua_str(v)},\n"
                      for k, v in sorted(ch["changed"].items()))
    added = ""
    for a in ch["added"]:
        lua = action_lua(a)
        if lua and a.get("on", True):
            added += f"add({HS._lua_str('add:' + a['id'])}, {HS._lua_str(a.get('name') or '')}, {HS._lua_str(a['keys'])}, {lua})\n"
    gone = "".join(f"    [{HS._lua_str(k)}] = true,\n" for k in sorted(ch["removed"]) if not k.startswith("own:"))
    return LUA.replace("@REMOVED@", gone).replace("@CHANGED@", changed).replace("@ADDED@", added)


def errors():
    h = DT.hypr()
    out = (h.ask("configerrors") or "") if h is not None else ""
    return {l.strip() for l in out.splitlines() if l.strip() and l.strip().lower() not in ("no errors", "ok")}


def _reload():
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
    h.reload()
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
        _put(lua_path(), render())
        return (True, "Orb-it lists your shortcuts") if _reload() else (False, "Hyprland didn't answer")
    before = errors()
    copy = main + ".before-orbit-keys-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(main, copy)
    with open(main) as f:
        body = f.read()
    _put(lua_path(), render())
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
    with open(real + ".orbit-tmp", "w") as f:
        f.write(text)
    os.chmod(real + ".orbit-tmp", mode)
    os.replace(real + ".orbit-tmp", real)


def turn_off():
    main = HS.main_config("lua")
    if included():
        with open(main) as f:
            lines = f.readlines()
        shutil.copy2(main, main + ".before-orbit-keys-off-" + time.strftime("%Y%m%d-%H%M%S"))
        _write_main(main, "".join(l for l in lines if MARK not in l))
    if os.path.isfile(lua_path()):
        os.replace(lua_path(), lua_path() + ".off-" + time.strftime("%Y%m%d-%H%M%S"))


def apply(ch):
    """Keeps the choices and has Hyprland use them; if it reports a new error, everything goes back. (ok, words)."""
    old, before = choices(), errors()
    _put(CHOICES, json.dumps(ch, indent=1) + "\n")
    _put(lua_path(), render(ch))
    if _reload():
        new = sorted(errors() - before)
        if not new:
            return True, "Saved"
        why = f"Hyprland didn't accept it: {new[0][:160]}"
    else:
        why = "Hyprland didn't answer"
    _put(CHOICES, json.dumps(old, indent=1) + "\n")
    _put(lua_path(), render(old))
    _reload()
    return False, why + ". It's as it was before"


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
        return f"Swap the window with the one {d}" if d else "Swap windows"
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
    if e["id"].startswith("add:"):
        return "Added here"
    if "XF86" in e["keys"].upper():
        return "Media and hardware keys"
    if act.startswith("workspace") or t.get("workspace") is not None:
        return "Workspaces"
    if act.startswith(("window", "group")) or act in ("focus", "layout"):
        return "Windows"
    if act in ("exec_cmd", "exec_raw", "global"):
        return "Apps and commands"
    return "Other"


def entries():
    """[{"id", "name", "group", "keys" (now), "was" (your config's), "on", "changed", "removed", "where", "detail", "clash": [names]}]
    Orb-it's own come from its settings, the rest from what Hyprland noted as it read the config."""
    out, ch = [], choices()
    for name, words, _s, default in HS.BINDS:
        keys = HS.keys_for(name)
        out.append({"id": "own:" + name, "name": words, "group": "Orb-it", "keys": DT.key_to_hypr(keys or default),
                    "was": DT.key_to_hypr(default), "on": bool(keys), "changed": bool(keys) and keys != default,
                    "where": "", "detail": "", "submap": "", "mouse": False,
                    "removed": not keys and "own:" + name in ch["removed"]})
    try:
        with open(list_path()) as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    got = []
    for l in lines:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if "gone" in e:                                   # (your config took these keys away again)
            k = plain(e["gone"])
            got = [] if e["gone"] == "all" else [g for g in got if plain(g["now"]) != k]
        elif e.get("id"):
            got.append(e)
    added = {("add:" + a["id"]): a for a in ch["added"]}
    for e in got:
        src = os.path.basename(str(e.get("src") or ""))
        if src in ("orbit.lua", "orbit"):
            continue
        args = (e.get("args") or {}).get("1")
        out.append({"id": e["id"], "name": _name(e), "group": _group(e), "keys": e["now"], "was": e["keys"],
                    "on": bool(e.get("on", True)), "changed": e["now"] != e["keys"],
                    "where": f"{src}, line {e['line']}" if src and e.get("line") else "",
                    "detail": args if e.get("act") in ("exec_cmd", "exec_raw") and isinstance(args, str) else "",
                    "submap": e.get("submap") or "", "mouse": "MOUSE" in e["keys"].upper(),
                    "removed": bool(e.get("removed"))})
    there = {x["id"] for x in out}
    for i, a in added.items():                            # (yours that are off aren't bound at all)
        if i not in there:
            out.append({"id": i, "name": a.get("name") or "Yours", "group": "Added here", "keys": a["keys"], "was": a["keys"],
                        "on": bool(a.get("on", True)), "changed": False, "where": "", "detail": a.get("arg") or "",
                        "submap": "", "mouse": False, "removed": False})
    by = {}
    for x in out:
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


def _turn(ch, own, e, on):
    if on and e["id"] in ch["removed"]:
        ch["removed"].remove(e["id"])
    if e["id"].startswith("own:"):
        name = e["id"][4:]
        own[name] = (HS.keys_for(name) or next(b[3] for b in HS.BINDS if b[0] == name)) if on else ""
    elif e["id"].startswith("add:"):
        for a in ch["added"]:
            if "add:" + a["id"] == e["id"]:
                a["on"] = on
    elif on:
        ch["changed"].pop(e["id"], None)
    else:
        ch["changed"][e["id"]] = False


def _save(ch, own):
    """The choices, then Orb-it's own keys (in its own file)."""
    before = {n: HS.keys_for(n) for n in own}
    if ch != choices():
        ok, words = apply(ch)
        if not ok:
            return ok, words
    for n, keys in own.items():
        if keys != before[n]:
            HS.save_keys(n, keys)
    return True, "Saved"


def set_keys(id_, text, override=False):
    """New keys for an entry; override: whatever has them now is turned off. (ok, what happened)."""
    ch, own, all_ = choices(), {}, entries()
    me = next((x for x in all_ if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    keys = DT.key_to_hypr(text)
    others = [x for x in all_ if x["id"] != id_ and x["on"] and x["submap"] == me["submap"] and plain(x["keys"]) == plain(keys)]
    if others and not override:
        return False, f"{text} is already used for {others[0]['name']}"
    for x in others:
        _turn(ch, own, x, False)
    if id_.startswith("own:"):
        own[id_[4:]] = text
    elif id_.startswith("add:"):
        for a in ch["added"]:
            if "add:" + a["id"] == id_:
                a.update(keys=keys, on=True)
    elif plain(keys) == plain(me["was"]):
        ch["changed"].pop(id_, None)
    else:
        ch["changed"][id_] = keys
    ch["removed"] = [x for x in ch["removed"] if x != id_]
    ok, words = _save(ch, own)
    return ok, (f"{me['name']}: {text}" + (f" ({others[0]['name']} is off now)" if others else "")) if ok else words


def turn(id_, on):
    ch, own = choices(), {}
    me = next((x for x in entries() if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    _turn(ch, own, me, on)
    ok, words = _save(ch, own)
    return ok, f"{me['name']} is {'on' if on else 'off'}" if ok else words


def reset(id_):
    """The keys your config (or Orb-it) gave it."""
    ch, own = choices(), {}
    if id_.startswith("own:"):
        own[id_[4:]] = next(b[3] for b in HS.BINDS if b[0] == id_[4:])
    else:
        ch["changed"].pop(id_, None)
    ok, words = _save(ch, own)
    return ok, "Back to its own keys" if ok else words


def add(do, arg, name, text, override=False):
    ch, own = choices(), {}
    keys = DT.key_to_hypr(text)
    others = [x for x in entries() if x["on"] and not x["submap"] and plain(x["keys"]) == plain(keys)]
    if others and not override:
        return False, f"{text} is already used for {others[0]['name']}"
    for x in others:
        _turn(ch, own, x, False)
    ch["added"].append({"id": f"{int(time.time() * 1000):x}", "keys": keys, "do": do, "arg": arg, "name": name})
    ok, words = _save(ch, own)
    return ok, f"Added {text}: {name}" if ok else words


def remove(id_):
    """Gone from Hyprland and from the list. One you added is deleted; one of your config's (its line stays there) or
    of Orb-it's can be brought back: restore. (ok, what happened)."""
    if id_.startswith("add:"):
        return delete(id_)
    me = next((x for x in entries() if x["id"] == id_), None)
    if me is None:
        return False, "That shortcut isn't in your config any more"
    ch, own = choices(), {}
    ch["removed"] = sorted({*ch["removed"], id_})
    if id_.startswith("own:"):
        own[id_[4:]] = ""
    ok, words = _save(ch, own)
    return ok, f"Removed: {me['name']}" if ok else words


def restore(id_):
    """A removed one again, with the keys it had (Orb-it's own: the keys Orb-it gives it)."""
    ch, own = choices(), {}
    ch["removed"] = [x for x in ch["removed"] if x != id_]
    if id_.startswith("own:"):
        own[id_[4:]] = next(b[3] for b in HS.BINDS if b[0] == id_[4:])
    ok, words = _save(ch, own)
    return ok, "It's back" if ok else words


def delete(id_):
    ch = choices()
    ch["added"] = [a for a in ch["added"] if "add:" + a["id"] != id_]
    ok, words = apply(ch)
    return ok, "Removed" if ok else words
