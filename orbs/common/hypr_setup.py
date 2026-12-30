"""Orb-it's part of your Hyprland config: one file of its own, kept up to date from Orb-it's settings.

  ~/.config/hypr/orbit.lua    (Hyprland 0.55+, when your config is hyprland.lua)
  ~/.config/hypr/orbit.conf   (when your config is still hyprland.conf)

It holds the orbs' shortcuts, Mission Control's shortcut, and what starts at login (the orbs, Mission Control,
and the dock). Orb-it rewrites the whole file when a setting changes, so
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
import re
import shutil
import time

import orb_desktop as DT
import power

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
HOME = os.path.expanduser("~")
SHORTCUTS = os.path.join(HOME, ".config", "orbs", "shortcuts.json")
HYPR_SETTINGS = os.path.join(HOME, ".config", "orbs", "hyprland.json")   # bar, dock, title bars: on or off
MARK = "-- Orb-it: loads Orb-it's shortcuts and startup (remove this line to turn them off)"
MARK_CONF = "# Orb-it: loads Orb-it's shortcuts and startup (remove this line to turn them off)"

# what gets a key: (name, label, script under /customizations, default keys)
BINDS = [
    ("inbox", "Inbox orb", "inbox-orb/toggle-inbox-orb.sh", "Super+F8"),
    ("system", "System orb", "system-orb/toggle-system-orb.sh", "Super+F9"),
    ("workspace", "Workspace orb", "workspace-orb/toggle-workspace-orb.sh", "Super+F10"),
    ("time", "Time orb", "time-orb/toggle-time-orb.sh", "Super+F11"),
    ("focus", "Focus orb", "focus-orb/toggle-focus-orb.sh", "Super+F12"),
    ("close", "Close all orbs", "inbox-orb/close-all-orbs.sh", "Super+Del"),
    ("mission", "Mission Control", "hyprland/toggle-mission-control.sh", "Super"),
    ("dock", "Focus the dock", "hyprland/focus-dock.sh", "Super+Space"),
    ("minimize", "Minimize the window", "hyprland/minimize.py", "Super+N"),
    ("restore", "Open all minimized windows", "hyprland/restore-windows.sh", "Super+Shift+N"),
]
NEWER = ("minimize", "restore")             # came after Orb-it was first installed: off if you use their keys already
MISSION_EVENT = "orbit-mission-control"     # what Hyprland sends when Mission Control's shortcut is pressed
DEFAULT_SETTINGS = {"dock": True, "titlebars": False, "hide_bars": [], "orbs_below_bar": False, "programs": []}
# bar: Orb-it's own Waybar pills (off: the orbs take the place of a bar). hide_bars: other bars Orb-it hides at each
# login. programs: what Hyprspace turned on that nothing else starts (hypridle, hyprsunset…). orbs_below_bar: a bar of yours is kept, and the orbs sit below it instead of over it.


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
        return re.sub(r"(?i)\bmeta\b", "Super", v) if isinstance(v, str) else default   # (kept as Meta by older ones)
    except (OSError, ValueError, AttributeError):
        return default


def save_keys(name, keys):
    """Keep name's keys ("Super+Space", "" for none) in Orb-it's shortcuts file, then rewrite Orb-it's Hyprland file."""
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
            _sh_quote(os.path.join(C, "mission-control", "ulauncher-clean")) + " --hide-window"]
    cmds.append(_sh_quote(os.path.join(C, "hyprland", "hide-bars.sh")))   # (the bars you turned off, again)
    if st.get("programs") or power.chosen():
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "start-tools.sh")))   # (the wallpaper, timers and night light)
    if st.get("dock"):
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "start-dock.sh")))
    if st.get("titlebars"):
        cmds.append(_sh_quote(os.path.join(C, "hyprland", "titlebars.sh")) + " load")
    cmds.append(_sh_quote(os.path.join(C, "hyprland", "restore-orb-it.sh")))   # (open again if it was open)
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
            binds.append((label, DT.key_to_hypr(keys), _sh_quote(os.path.join(C, script)), keys.lower() in ("super", "meta")))
    mission = next(b[1] for b in BINDS if b[0] == "mission")
    if k == "lua":
        out = ["-- Orb-it's part of your Hyprland config. Orb-it rewrites this file when its settings change:",
               "-- put your own lines in hyprland.lua, not here.", ""]
        for label, keys, cmd, alone in binds:
            flags = ", { release = true }" if alone else ""
            if label == mission:                          # Hyprland tells the launcher itself (at once), then the
                if alone:                                 # with another key pressed meanwhile, it wasn't on its own
                    out += ["-- Super counts as pressed on its own only if no other key was pressed while it was held",
                            "local last_down, last_up",
                            'pcall(hl.on, "input.keyboard.key", function(code, _, state)',
                            "    if state == 0 then last_up = code else last_down = code end",
                            "end)"]
                out += [f"hl.bind({_lua_str(keys)}, function()   -- {label}",           # script makes sure it's running
                        *(["    if last_down and last_down ~= last_up then return end"] if alone else []),
                        "    local try = pcall or function(f) f() return true end",
                        f'    local sent = try(function() hl.dispatch(hl.dsp.event("{MISSION_EVENT}")) end)',
                        f'    hl.dispatch(hl.dsp.exec_cmd({_lua_str(cmd)} .. (sent and " --sent" or "")))',
                        f"end{flags})"]
                continue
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
            how = "bindr" if alone else "bind"
            if label == mission:
                out.append(f"{how} = {mods}, {key}, event, {MISSION_EVENT}   # {label}")
                cmd += " --sent"
            out.append(f"{how} = {mods}, {key}, exec, {cmd}   # {label}")
        out.append("")
        if st.get("titlebars"):
            out += _titlebars_conf()
        out += [f"exec-once = {c}" for c in _startup(st)]
        out.append("")
    return "\n".join(out)


def _settle_newer():
    """The keys of what came later, decided once: its own, or none if something of yours has them."""
    try:
        with open(SHORTCUTS) as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    new = [n for n in NEWER if n not in d]
    if not new or DT.hypr() is None:
        return
    for n in new:
        d[n] = "" if conflicts(keys_for(n)) else keys_for(n)
    os.makedirs(os.path.dirname(SHORTCUTS), exist_ok=True)
    with open(SHORTCUTS + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(SHORTCUTS + ".tmp", SHORTCUTS)


def write(reload=True):
    """Write Orb-it's file from the settings. Returns True if it changed."""
    _settle_newer()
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
            h.reload()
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
    if k == "lua":
        import hypr_keys
        hypr_keys.turn_off()                            # (the Shortcuts page's line too)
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
        h.reload()


def status():
    k = kind()
    return {"kind": k, "file": file_path(k), "included": included(k), "config": main_config(k),
            "binds": {b[0]: keys_for(b[0]) for b in BINDS}, "settings": settings()}


def _own_pid(pid):
    """A process of Orb-it's own (the dock, an orb)."""
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            cmd = f.read().replace(b"\0", b" ").decode(errors="replace")
    except (OSError, ValueError, TypeError):
        return False
    return C in cmd or "nwg-dock-hyprland" in cmd


def _layers():
    """[(namespace, x, y, w, h, pid)] of every layer surface, from Hyprland's JSON reply, else its text one."""
    h = DT.hypr()
    out = []
    data = h.json("layers") if h is not None else None
    try:
        for info in (data or {}).values():
            levels = (info or {}).get("levels") or {}
            for level in (levels.values() if isinstance(levels, dict) else levels):
                for ly in level or []:
                    out.append((str(ly.get("namespace") or ""), ly.get("x") or 0, ly.get("y") or 0,
                                ly.get("w") or 0, ly.get("h") or 0, ly.get("pid")))
    except (AttributeError, TypeError):
        out = []
    if out or h is None:
        return out
    import re
    for m in re.finditer(r"xywh: (-?\d+) (-?\d+) (\d+) (\d+),.*?namespace: ([^,\n]*)(?:, pid: (\d+))?",
                         h.ask("layers") or ""):
        out.append((m.group(5).strip(), int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)),
                    int(m.group(6)) if m.group(6) else None))
    return out


# Bars other setups bring, and how Orb-it can hide one for the session (and again at each login, while you have it
# on Orb-it's list) without touching that bar's own settings. The first command that works is used.
OTHER_BARS = [
    ("noctalia", "Noctalia's bar", ("noctalia-bar",),
     [["noctalia", "msg", "bar-hide"], ["noctalia-shell", "ipc", "call", "bar", "hideBar"],
      ["qs", "-c", "noctalia-shell", "ipc", "call", "bar", "hideBar"]],
     [["noctalia", "msg", "bar-show"], ["noctalia-shell", "ipc", "call", "bar", "showBar"],
      ["qs", "-c", "noctalia-shell", "ipc", "call", "bar", "showBar"]]),
    ("waybar", "Waybar", ("waybar",), "stop", [["waybar"]]),
]


def _bar_layers():
    """[(namespace, pid)] of the layers that look like a bar (most of a screen's width, along its top or bottom
    edge) and aren't Orb-it's own."""
    h = DT.hypr()
    if h is None:
        return []
    mons = h.monitors()
    found = []
    for ns, x, y, w, hh, pid in _layers():
        if ns in ("dock", "orbs-keep-clear", "mission-control", "nwg-dock", "orbit-dock") or (pid and _own_pid(pid)):
            continue                                      # (the orbs, Mission Control and the dock)
        if not 0 < hh <= 120:
            continue                                      # (a wallpaper or a full-screen layer isn't a bar)
        for m in mons:
            sc = m.get("scale") or 1
            mw, mh = (m.get("width") or 0) / sc, (m.get("height") or 0) / sc
            if (m.get("transform") or 0) % 2:
                mw, mh = mh, mw
            mx, my = m.get("x") or 0, m.get("y") or 0
            inside = mx - 4 <= x <= mx + mw and my - 4 <= y <= my + mh
            at_edge = y <= my + 40 or y + hh >= my + mh - 40
            if inside and at_edge and mw and w >= mw * 0.5:
                found.append((ns or "a bar", pid))
                break
    return found


def _known(ns):
    for key, label, prefixes, hide, show in OTHER_BARS:
        if any(ns.startswith(p) for p in prefixes):
            return key, label, hide, show
    return None


def other_bars():
    """The bars on screen that aren't Orb-it's: [{"key", "label", "can_hide"}], one entry per kind of bar."""
    import shutil
    out, seen = [], set()
    for ns, _pid in _bar_layers():
        k = _known(ns)
        key, label = (k[0], k[1]) if k else (ns, ns)
        if key in seen:
            continue
        seen.add(key)
        if k is None:
            can = False
        elif k[2] == "stop":
            can = True
        else:
            can = any(shutil.which(c[0]) for c in k[2])
        out.append({"key": key, "label": label, "can_hide": can})
    return out


def foreign_bar():
    """The first bar on screen that isn't Orb-it's (its namespace), or None."""
    found = _bar_layers()
    return found[0][0] if found else None


def _run_first(cmds):
    import shutil
    import subprocess
    for c in cmds:
        if shutil.which(c[0]):
            try:
                if subprocess.run(c, capture_output=True, timeout=5).returncode == 0:
                    return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def _foreign_waybar_pids():
    import subprocess
    try:
        out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "waybar"], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [int(p) for p in out.split() if not _own_pid(p)]


def hide_bar(key):
    """Hide another bar now (Waybar: stop it). True if it worked."""
    for k, _label, _pre, hide, _show in OTHER_BARS:
        if k != key:
            continue
        if hide == "stop":
            import signal
            pids = _foreign_waybar_pids()
            for p in pids:
                try:
                    os.kill(p, signal.SIGTERM)
                except OSError:
                    pass
            return True
        return _run_first(hide)
    return False


def show_bar(key):
    """Bring another bar back now (Waybar: start it as your setup would)."""
    import subprocess
    for k, _label, _pre, _hide, show in OTHER_BARS:
        if k != key:
            continue
        if k == "waybar":
            if _foreign_waybar_pids():
                return True
            try:
                subprocess.Popen(["waybar"], start_new_session=True, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
            except OSError:
                return False
        return _run_first(show)
    return False


def hidden_bars():
    return [k for k in settings().get("hide_bars") or [] if isinstance(k, str)]


def set_hidden(key, hidden):
    """Keep key on (or off) Orb-it's list of bars it hides while its own bar is on, and hide or show it now."""
    lst = [k for k in hidden_bars() if k != key] + ([key] if hidden else [])
    save_settings(hide_bars=lst, orbs_below_bar=not hidden)   # (a bar kept: the orbs sit below it)
    return hide_bar(key) if hidden else show_bar(key)


def hide_chosen():
    """At login: hide the bars on Orb-it's list (the orbs take their place)."""
    for k in hidden_bars():
        hide_bar(k)


def show_chosen():
    """When Orb-it is taken out: the bars it was hiding come back."""
    for k in hidden_bars():
        show_bar(k)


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
    try:                                                  # with Orb-it's list of them: by name, and only those that are on
        import hypr_keys as K
        if K.included() and os.path.exists(K.list_path()):
            k = K.plain(DT.key_to_hypr(keys))
            return [f"{DT.key_to_hypr(keys)} → {e['name']}" for e in K.entries()
                    if e["on"] and not e["id"].startswith("own:") and not e["submap"] and K.plain(e["keys"]) == k]
    except Exception:
        pass
    # Mission Control's own bind is a Lua function: Hyprland lists it without saying what it runs
    ours = 1 if keys.lower() == (keys_for("mission") or "").lower() and included() else 0
    for b in h.json("binds") or []:
        if not isinstance(b, dict) or b.get("submap"):
            continue
        if (b.get("modmask") or 0) & 0xCD != mods or str(b.get("key", "")).lower() != key:
            continue
        arg = str(b.get("arg", ""))
        if C in arg or (mine and mine in arg):
            continue
        if arg.strip() == MISSION_EVENT:
            continue
        if ours and "lua" in str(b.get("dispatcher", "")).lower():
            ours -= 1
            continue
        out.append(f"{DT.key_to_hypr(keys)} → {b.get('dispatcher', '')} {arg}".strip())
    return out


if __name__ == "__main__":                              # python3 hypr_setup.py write | include | status
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "status"
    if what == "write":
        write()
    elif what == "include":
        write(reload=False)
        sys.exit(0 if include() else 1)
    else:
        print(json.dumps(status(), indent=1))
