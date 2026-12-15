"""Orb-it's part of your Hyprland config: one file of its own, kept up to date from Orb-it's settings.

  ~/.config/hypr/orbit.lua    (Hyprland 0.55+, when your config is hyprland.lua)
  ~/.config/hypr/orbit.conf   (when your config is still hyprland.conf)

It holds the orbs' shortcuts, Mission Control's shortcut, and what starts at login (the orbs, Mission Control,
and if you chose them, the status bar and the dock). Orb-it rewrites the whole file when a setting changes, so
your own lines go in your own config, never in this one.

Your config gets one line that loads it (require("orbit") or source = …orbit.conf). Before that line is added
the config is copied beside itself as hyprland.lua.before-orbit-DATE. Nothing else in your config is touched.

  write()          write the file from the current settings (and reload Hyprland if it changed)
  include()        add the line that loads it to your config, once (True if it is there now)
  remove()         take that line out again and set the file aside (Orb-it's "undo")
  status()         {"kind", "file", "included", "binds": {name: keys}}
  conflicts(keys)  what else in Hyprland is on those keys ["SUPER + F8 → exec firefox", …]
"""

import json
import os
import shutil
import time

import orb_desktop as DT

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
HOME = os.path.expanduser("~")
SHORTCUTS = os.path.join(HOME, ".config", "orbs", "shortcuts.json")
HYPR_SETTINGS = os.path.join(HOME, ".config", "orbs", "hyprland.json")   # bar, dock, title bars: on or off
MARK = "-- Orb-it: loads Orb-it's shortcuts and startup (remove this line to turn them off)"
MARK_CONF = "# Orb-it: loads Orb-it's shortcuts and startup (remove this line to turn them off)"

# what gets a key: (name, label, script under /customizations, default keys)
BINDS = [
    ("inbox", "Inbox orb", "inbox-orb/toggle-inbox-orb.sh", "Meta+F8"),
    ("system", "System orb", "system-orb/toggle-system-orb.sh", "Meta+F9"),
    ("workspace", "Workspace orb", "workspace-orb/toggle-workspace-orb.sh", "Meta+F10"),
    ("time", "Time orb", "time-orb/toggle-time-orb.sh", "Meta+F11"),
    ("focus", "Focus orb", "focus-orb/toggle-focus-orb.sh", "Meta+F12"),
    ("close", "Close all orbs", "inbox-orb/close-all-orbs.sh", "Meta+Del"),
    ("mission", "Mission Control", "hyprland/toggle-mission-control.sh", "Meta"),
]
DEFAULT_SETTINGS = {"bar": True, "dock": True, "titlebars": False}


def settings():
    try:
        with open(HYPR_SETTINGS) as f:
            d = json.load(f)
        return {**DEFAULT_SETTINGS, **(d if isinstance(d, dict) else {})}
    except (OSError, ValueError):
        return dict(DEFAULT_SETTINGS)


def save_settings(**kw):
    d = {**settings(), **kw}
    os.makedirs(os.path.dirname(HYPR_SETTINGS), exist_ok=True)
    tmp = HYPR_SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, HYPR_SETTINGS)
    return d


def keys_for(name):
    default = next(b[3] for b in BINDS if b[0] == name)
    try:
        with open(SHORTCUTS) as f:
            v = json.load(f).get(name)
        return v if isinstance(v, str) else default
    except (OSError, ValueError, AttributeError):
        return default


def save_keys(name, keys):
    """Keep name's keys ("Meta+Space", "" for none) in Orb-it's shortcuts file, then rewrite Orb-it's Hyprland file."""
    try:
        with open(SHORTCUTS) as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    d[name] = keys
    os.makedirs(os.path.dirname(SHORTCUTS), exist_ok=True)
    with open(SHORTCUTS + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(SHORTCUTS + ".tmp", SHORTCUTS)
    write()


def kind():
    return DT.config_kind()


def file_path(k=None):
    k = k or kind()
    return os.path.join(DT.config_dir(), "orbit.lua" if k == "lua" else "orbit.conf")


def main_config(k=None):
    k = k or kind()
    return os.path.join(DT.config_dir(), "hyprland.lua" if k == "lua" else "hyprland.conf")


def _lua_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _sh_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


def _startup(st):
    """Commands to run once when Hyprland starts."""
    cmds = [f"{_sh_quote(os.path.join(C, 'orbs', 'orbs'))} start",
            _sh_quote(os.path.join(C, "mission-control", "ulauncher-clean"))]
    if st.get("bar"):
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "start-bar.sh")))
    if st.get("dock"):
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "start-dock.sh")))
    if st.get("titlebars"):
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "titlebars.sh")) + " load")
    return cmds


def _colors():
    """Orb-it's theme colours as Hyprland numbers (0xAARRGGBB), for the title bars."""
    try:
        import theme as TH
        get = TH.color
    except Exception:
        def get(n):
            return {"background": "#11181c", "text": "#e6eef3", "red": "#ff5a5a", "amber": "#ffc247"}[n]
    def num(hexc, alpha="ff"):
        return "0x" + alpha + hexc.lstrip("#")[:6]
    return {"bar": num(get("background"), "f0"), "text": num(get("text")), "close": num(get("red")),
            "float": num(get("amber"))}


def _titlebars_lua():
    c = _colors()
    return [
        "-- Title bars (the hyprbars plugin), set only when it is loaded: without it Hyprland runs as usual",
        "if hl.plugin and hl.plugin.hyprbars then",
        "    hl.config({ plugin = { hyprbars = {",
        "        bar_height = 26, bar_padding = 10, bar_button_padding = 8, bar_text_size = 10,",
        f'        bar_text_font = "Sans", bar_color = {c["bar"]}, bar_precedence_over_border = true,',
        "        on_double_click = \"hyprctl dispatch 'hl.dsp.window.float({ action = \\\"toggle\\\" })'\",",
        "    } } })",
        "    pcall(function()          -- (right to left) close, float",
        f'        hl.plugin.hyprbars.add_button({{ bg_color = {c["close"]}, size = 12, icon = "",'
        " action = \"hyprctl dispatch 'hl.dsp.window.close()'\" })",
        f'        hl.plugin.hyprbars.add_button({{ bg_color = {c["float"]}, size = 12, icon = "",'
        " action = \"hyprctl dispatch 'hl.dsp.window.float({ action = \\\"toggle\\\" })'\" })",
        "    end)",
        "end",
        "",
    ]


def _titlebars_conf():
    c = _colors()
    return [
        "# Title bars (the hyprbars plugin)",
        "plugin {",
        "    hyprbars {",
        "        bar_height = 26",
        "        bar_padding = 10",
        "        bar_button_padding = 8",
        "        bar_text_size = 10",
        "        bar_text_font = Sans",
        f"        bar_color = {c['bar']}",
        f"        col.text = {c['text']}",
        "        bar_precedence_over_border = true",
        "        on_double_click = hyprctl dispatch togglefloating",
        f"        hyprbars-button = {c['close']}, 12, , hyprctl dispatch killactive",
        f"        hyprbars-button = {c['float']}, 12, , hyprctl dispatch togglefloating",
        "    }",
        "}",
        "",
    ]


def render(k=None):
    k = k or kind()
    st = settings()
    binds = []
    for name, label, script, _d in BINDS:
        keys = keys_for(name)
        if keys:
            binds.append((label, DT.key_to_hypr(keys), _sh_quote(os.path.join(C, script)), keys.lower() == "meta"))
    if k == "lua":
        out = ["-- Orb-it's part of your Hyprland config. Orb-it rewrites this file when its settings change:",
               "-- put your own lines in hyprland.lua, not here.", ""]
        for label, keys, cmd, alone in binds:
            flags = ", { release = true }" if alone else ""
            out.append(f"hl.bind({_lua_str(keys)}, hl.dsp.exec_cmd({_lua_str(cmd)}){flags})   -- {label}")
        if st.get("titlebars"):
            out += [""] + _titlebars_lua()
        out += ["", 'hl.on("hyprland.start", function()']
        out += [f"    hl.exec_cmd({_lua_str(c)})" for c in _startup(st)]
        out += ["end)", ""]
    else:
        out = ["# Orb-it's part of your Hyprland config. Orb-it rewrites this file when its settings change:",
               "# put your own lines in hyprland.conf, not here.", ""]
        for label, keys, cmd, alone in binds:
            parts = [p.strip() for p in keys.split("+")]
            mods, key = " ".join(parts[:-1]), parts[-1]
            out.append(f"{'bindr' if alone else 'bind'} = {mods}, {key}, exec, {cmd}   # {label}")
        out.append("")
        if st.get("titlebars"):
            out += _titlebars_conf()
        out += [f"exec-once = {c}" for c in _startup(st)]
        out.append("")
    return "\n".join(out)


def write(reload=True):
    """Write Orb-it's file from the settings. Returns True if it changed."""
    k = kind()
    p = file_path(k)
    text = render(k)
    try:
        with open(p) as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, p)
    if reload and included():
        h = DT.hypr()
        if h is not None:
            h.ask("reload")
    return True


def _line(k):
    return (f'require("orbit")   {MARK}' if k == "lua"
            else f"source = {file_path(k)}   {MARK_CONF}")


def included(k=None):
    k = k or kind()
    try:
        with open(main_config(k)) as f:
            return any((MARK in l or MARK_CONF in l) for l in f)
    except OSError:
        return False


def include():
    """Add the one line that loads Orb-it's file to your config (a copy of it is kept first). True if there."""
    k = kind()
    m = main_config(k)
    if included(k):
        return True
    if not os.path.isfile(m):
        return False                       # no config of yours yet: Hyprland makes one at first start
    shutil.copy2(m, m + ".before-orbit-" + time.strftime("%Y%m%d-%H%M%S"))
    with open(m) as f:
        body = f.read()
    with open(m, "a") as f:
        f.write(("" if body.endswith("\n") or not body else "\n") + "\n" + _line(k) + "\n")
    return True


def remove():
    """Take the loading line out of your config and set Orb-it's file aside. The config is copied first."""
    k = kind()
    m = main_config(k)
    if included(k):
        shutil.copy2(m, m + ".before-orbit-off-" + time.strftime("%Y%m%d-%H%M%S"))
        with open(m) as f:
            lines = f.readlines()
        with open(m, "w") as f:
            f.writelines(l for l in lines if MARK not in l and MARK_CONF not in l)
    p = file_path(k)
    if os.path.isfile(p):
        os.replace(p, p + ".off-" + time.strftime("%Y%m%d-%H%M%S"))
    h = DT.hypr()
    if h is not None:
        h.ask("reload")


def status():
    k = kind()
    return {"kind": k, "file": file_path(k), "included": included(k), "config": main_config(k),
            "binds": {b[0]: keys_for(b[0]) for b in BINDS}, "settings": settings()}


# Hyprland's modifier bits, as hyprctl binds reports them
_MODBITS = {"SHIFT": 1, "CTRL": 4, "ALT": 8, "SUPER": 64}


def conflicts(keys, mine=None):
    """Other binds in the running Hyprland on the same keys (Orb-it's own are left out)."""
    h = DT.hypr()
    if h is None or not keys:
        return []
    parts = [p.strip() for p in DT.key_to_hypr(keys).split("+")]
    mods = sum(_MODBITS.get(p.upper(), 0) for p in parts[:-1])
    key = parts[-1].lower()
    out = []
    for b in h.json("binds") or []:
        if not isinstance(b, dict) or b.get("submap"):
            continue
        if (b.get("modmask") or 0) & 0xCD != mods or str(b.get("key", "")).lower() != key:
            continue
        arg = str(b.get("arg", ""))
        if C in arg or (mine and mine in arg):
            continue
        out.append(f"{DT.key_to_hypr(keys)} → {b.get('dispatcher', '')} {arg}".strip())
    return out
