"""Where each orb sits: 16 spots on each screen, chosen on Orb-it's map (Trajectory → Layout).

  t1 t2 t3 t4 t5        t1, t5, b1, b5 are the corners; t2-t4 and b2-b4 are a quarter, half and three
  l1          r1        quarters of the way along; l1-l3 and r1-r3 a quarter, half and three quarters
  l2          r2        of the way down.
  l3          r3
  b1 b2 b3 b4 b5

~/.config/orbs/placement.json:
  {"mode": "same" | "each",
   "same": {"t1": "system", ...},                  every screen, when mode is "same"
   "screens": {"<screen key>": {"t1": ...}, ...},  each screen, when mode is "each"
   "setups": {"1": ["Encompass (Default)"], "2": [...], ...},   a favourite layout (by name) for each screen,
                                                   main first, used when that many screens are connected
                                                   (null: leave that screen as it is)
   "setup_count": 2}                               how many screens there were when that was last looked at

An orb's panel opens away from its edge, toward the middle of the screen: down from the top row, up from
the bottom row, right from the left half, left from the right half. Its window is anchored on the two edges it
grows away from, so the orb itself never moves when the panel opens. No GTK needed except in screens()."""
import json
import os
import sys
import time

import theme as TH

PATH = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "orbs", "placement.json")
TOP = tuple(f"t{k}" for k in range(1, 6))
BOTTOM = tuple(f"b{k}" for k in range(1, 6))
LEFT = tuple(f"l{k}" for k in range(1, 4))
RIGHT = tuple(f"r{k}" for k in range(1, 4))
CENTRE = "c"                        # the middle of the screen
SPOTS = TOP + BOTTOM + LEFT + RIGHT + (CENTRE,)
ORBS = ("inbox", "system", "workspace", "time", "focus")
MISSION = "mission"                 # Mission Control: where the launcher opens (from an orb), not an orb program
PLACEABLE = ORBS + (MISSION,)
CENTRE_ANY = True                   # any orb may take the centre; False: only Mission Control (the fallback)
DOCK = "dock"                       # the split dock (a Plasma panel): three spots wide, kept at its middle spot
DOCK_SPOTS = ("t2", "t3", "t4", "b2", "b3", "b4", "l2", "r2")
DEFAULT = {"b1": "inbox", "t1": "system", "t3": "workspace", "t5": "time", "b5": "focus",
           "b3": DOCK, CENTRE: MISSION}                                       # as they were
SPOT_NAMES = {"t1": "top left", "t2": "top, left of centre", "t3": "top centre", "t4": "top, right of centre",
              "t5": "top right", "b1": "bottom left", "b2": "bottom, left of centre", "b3": "bottom centre",
              "b4": "bottom, right of centre", "b5": "bottom right", "l1": "left, upper", "l2": "left, middle",
              "l3": "left, lower", "r1": "right, upper", "r2": "right, middle", "r3": "right, lower",
              CENTRE: "centre"}
NAMES = {"inbox": "Inbox", "system": "System", "workspace": "Workspace", "time": "Time", "focus": "Focus",
         MISSION: "Mission Control"}


def centre_ok(item):
    return item == MISSION or CENTRE_ANY


# ================================================================== the file
def dock_cover(spot):
    """The three spots the dock takes when its middle is at spot (along a side: the whole side)."""
    if spot not in DOCK_SPOTS:
        return ()
    edge, k = spot[0], int(spot[1:])
    return tuple(f"{edge}{k + i}" for i in (-1, 0, 1))


def dock_snap(spot):
    """The dock's middle spot nearest spot (a corner moves in by one; along a side, its middle)."""
    edge, k = spot[0], int(spot[1:])
    return f"{edge}{min(4, max(2, k))}" if edge in "tb" else f"{edge}2"


def dock_spot(lay):
    return next((s for s, o in (lay or {}).items() if o == DOCK), None)


def _clean(layout):
    """{spot: orb} with only real spots and orbs, each orb at most once; the dock at most once, at a middle spot,
    with no orb in the spots it takes."""
    out, seen = {}, set()
    if isinstance(layout, dict):
        dock = next((s for s in DOCK_SPOTS if layout.get(s) == DOCK), None)
        cover = dock_cover(dock) if dock else ()
        if dock:
            out[dock] = DOCK
        for spot in SPOTS:
            orb = layout.get(spot)
            if orb in PLACEABLE and orb not in seen and spot not in cover and (spot != CENTRE or centre_ok(orb)):
                out[spot] = orb
                seen.add(orb)
    return out


def load():
    try:
        with open(PATH) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    mode = d.get("mode") if d.get("mode") in ("same", "each") else "same"
    same = _clean(d["same"]) if isinstance(d.get("same"), dict) else dict(DEFAULT)
    screens = {k: _clean(v) for k, v in (d.get("screens") or {}).items() if isinstance(k, str)}
    setups = _clean_setups(d["setups"]) if "setups" in d else dict(DEFAULT_SETUPS)
    count = d.get("setup_count") if isinstance(d.get("setup_count"), int) else None
    rows = d.get("setup_rows") if isinstance(d.get("setup_rows"), int) else None
    return {"mode": mode, "same": same, "screens": screens, "setups": setups, "setup_count": count,
            "setup_rows": rows, "mission_known": bool(d.get("mission_known"))}


DEFAULT_SETUPS = {"1": ["Encompass (Default)"]}    # one screen: the original layout (a favourite, built in)
OLD_NAMES = {"original": "Encompass (Default)"}       # the built-in layout's earlier name (still not free to use)


def _clean_setups(v):
    out = {}
    if isinstance(v, dict):
        for k, names in v.items():
            if str(k).isdigit() and isinstance(names, list):
                out[str(int(k))] = [OLD_NAMES.get(n.strip().lower(), n) if isinstance(n, str) and n.strip() else None
                                    for n in names][:int(k)]
    return out


def save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    out = {"mode": d.get("mode", "same"), "same": _clean(d.get("same")),
           "screens": {k: _clean(v) for k, v in (d.get("screens") or {}).items()},
           "setups": _clean_setups(d.get("setups", DEFAULT_SETUPS))}
    if isinstance(d.get("setup_count"), int):
        out["setup_count"] = d["setup_count"]
    if isinstance(d.get("setup_rows"), int):
        out["setup_rows"] = d["setup_rows"]             # (how many rows Orb-it shows under "When screens change")
    if d.get("mission_known"):
        out["mission_known"] = True                     # (Mission Control was put on the map once: not again)
    tmp = f"{PATH}.{os.getpid()}.tmp"                    # (its own: two writing at once never mix)
    with open(tmp, "w") as f:
        json.dump(out, f, indent=2)
    os.replace(tmp, PATH)


# ================================================================== favourite layouts
FAV_PATH = os.path.join(os.path.dirname(PATH), "placement-favourites.json")
ORIGINAL = "Encompass (Default)"                       # the built-in one: as the orbs first were (DEFAULT)


def favourites():
    """[{"name", "layout", "builtin"}]: the original layout first (always there, can't be removed), then the ones
    saved in Orb-it, oldest first."""
    out = [{"name": ORIGINAL, "layout": dict(DEFAULT), "builtin": True}]
    try:
        with open(FAV_PATH) as f:
            saved = json.load(f).get("favourites") or []
    except (OSError, ValueError, AttributeError):
        saved = []
    seen = {ORIGINAL.lower(), *OLD_NAMES}
    for e in saved:
        if isinstance(e, dict) and isinstance(e.get("name"), str) and e["name"].strip() \
                and e["name"].strip().lower() not in seen:
            seen.add(e["name"].strip().lower())
            out.append({"name": e["name"].strip(), "layout": _clean(e.get("layout")), "builtin": False})
    return out


def _write_favourites(lst):
    os.makedirs(os.path.dirname(FAV_PATH), exist_ok=True)
    tmp = FAV_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"favourites": [{"name": e["name"], "layout": _clean(e["layout"])} for e in lst
                                  if not e.get("builtin")]}, f, indent=2)
    os.replace(tmp, FAV_PATH)


def save_favourite(name, lay):
    """Keep lay ({spot: orb}) as a favourite called name (one already called that is replaced)."""
    name = name.strip()
    lst = [e for e in favourites() if e["name"].lower() != name.lower() or e.get("builtin")]
    lst.append({"name": name, "layout": _clean(lay)})
    _write_favourites(lst)


def remove_favourite(name):
    _write_favourites([e for e in favourites() if e["name"] != name])


# ================================================================== a layout for each number of screens
def with_setup(d, found):
    """d with the layout chosen for this many screens (Orb-it: "When screens change") put in place: each screen,
    main first, gets its favourite (the same one for all: one shared layout). A screen with none chosen keeps its
    layout. None if nothing is chosen for this many screens."""
    names = (d.get("setups") or {}).get(str(len(found)))
    if not names or not any(names):
        return None
    favs = {e["name"]: e["layout"] for e in favourites()}
    keys = [x["key"] for x in found]
    lays = []
    for i, key in enumerate(keys):
        nm = names[i] if i < len(names) else None
        lays.append(dict(favs[nm]) if nm in favs else layout(d, key))
    out = dict(d, screens=dict(d.get("screens") or {}))
    if all(lay == lays[0] for lay in lays):
        out["mode"], out["same"] = "same", lays[0]
    else:
        out["mode"] = "each"
        for key, lay in zip(keys, lays):
            out["screens"][key] = lay
    return out


def apply_setup(found=None):
    """When the number of screens has changed since it was last looked at: put the layout chosen for this many in
    place (and remember the count). The first look only remembers the count, so a layout you've set isn't
    replaced the first time. True if the layout changed."""
    if found is None:
        try:
            found = screens()
        except Exception:
            return False
    if not found:
        return False
    import fcntl
    try:                                                   # every orb looks when a screen comes or goes: one
        os.makedirs(os.path.dirname(PATH), exist_ok=True)  # at a time, so the first puts the layout in place
        lock = open(PATH + ".lock", "a")                   # and the rest find it done
        fcntl.flock(lock, fcntl.LOCK_EX)
    except OSError:
        return False
    try:
        d = load()
        n = len(found)
        if d.get("setup_count") == n:
            return False
        first = d.get("setup_count") is None
        d["setup_count"] = n
        new = None if first else with_setup(d, found)
        try:
            save(new or d)
        except OSError:
            return False
        if new is not None:                                # the dock goes where the new layout puts it
            import threading
            threading.Thread(target=lambda: sync_dock(new, [dict(x, monitor=None) for x in found]),
                             daemon=True).start()
        return new is not None
    finally:
        lock.close()


def layout(d, screen_key):
    """{spot: orb} on this screen."""
    if d["mode"] == "same":
        return dict(d["same"])
    return dict(d["screens"].get(screen_key) or {})      # a screen with no layout of its own yet: empty


def _put_dock(lay, spot):
    """The dock moves to spot (its nearest middle spot). Orbs in the spots it takes move to the ones it left, in the
    same order (an orb at its new middle goes to its old middle), else to the nearest free spot on that edge, else
    to any free spot; with none left, an orb goes unplaced."""
    spot = dock_snap(spot)
    old = dock_spot(lay)
    if old:
        lay.pop(old)
    old_cover, new_cover = (dock_cover(old) if old else ()), dock_cover(spot)
    moving = [(i, s, lay.pop(s)) for i, s in enumerate(new_cover) if s in lay]
    lay[spot] = DOCK
    taken = set(new_cover) | set(lay)
    for i, s, orb in moving:
        if old_cover and old_cover[i] not in taken:
            to = old_cover[i]
        else:
            edge = sorted((x for x in SPOTS if x[0] == s[0] and x not in taken), key=lambda x: abs(int(x[1:]) - int(s[1:])))
            to = next(iter(edge or [x for x in SPOTS if x not in taken and (x != CENTRE or centre_ok(orb))]), None)
        if to:
            lay[to] = orb
            taken.add(to)
    return lay


def centre_refusal(lay, spot, orb):
    """What a move would wrongly put in the centre (Launchpad, or with CENTRE_ANY off an orb other than Mission
    Control), or None: orb going to spot, or what is at spot swapping into the centre when orb leaves it."""
    if spot == CENTRE and orb is not None and (orb == DOCK or not centre_ok(orb)):
        return orb
    here = lay.get(spot)
    if orb is not None and orb != DOCK and here is not None and lay.get(CENTRE) == orb and spot != CENTRE \
            and (here == DOCK or not centre_ok(here)):
        return here
    return None


def put(d, screen_key, spot, orb):
    """Put orb at spot (None: empty it). If the orb was elsewhere on that screen, it swaps with what was at spot.
    The dock (DOCK) takes three spots: see _put_dock. An orb can't go in a spot the dock takes.
    For mode "same" the screen key is ignored."""
    lay = layout(d, screen_key)
    dock = dock_spot(lay)
    if centre_refusal(lay, spot, orb):
        return d                                         # (the dock stays on an edge; see centre_refusal)
    if orb == DOCK:
        lay = _put_dock(lay, spot)
        if d["mode"] == "same":
            d["same"] = _clean(lay)
        else:
            d["screens"][screen_key] = _clean(lay)
        return d
    if orb is not None and spot in (dock_cover(dock) if dock else ()):
        return d                                         # the dock is there
    here = lay.get(spot)
    old = next((s for s, o in lay.items() if o == orb), None) if orb else None
    if orb is None:
        lay.pop(spot, None)
    else:
        lay[spot] = orb
        if old and old != spot:
            if here:
                lay[old] = here                          # the two swap
            else:
                lay.pop(old, None)
    if d["mode"] == "same":
        d["same"] = _clean(lay)
    else:
        d["screens"][screen_key] = _clean(lay)
    return d


# ================================================================== the dock (a Plasma panel)
DOCK_WIDGET = "io.github.daydve.fancytasksng"
DOCK_NAMES = {"t2": "top left", "t3": "top centre", "t4": "top right", "b2": "bottom left", "b3": "bottom centre",
              "b4": "bottom right", "l2": "left side", "r2": "right side"}
DOCK_PLACES = {"t2": ("top", "left"), "t3": ("top", "center"), "t4": ("top", "right"),
               "b2": ("bottom", "left"), "b3": ("bottom", "center"), "b4": ("bottom", "right"),
               "l2": ("left", "center"), "r2": ("right", "center")}


def _plasma(script, timeout=15):
    import shutil
    import subprocess
    q = next((shutil.which(x) for x in ("qdbus6", "qdbus-qt6", "qdbus") if shutil.which(x)), None)
    if not q:
        return None
    try:
        r = subprocess.run([q, "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _dock_panels_js(body):
    return ("var ps=panels(); var out=[]; for (var i=0;i<ps.length;i++){ var p=ps[i]; var ws=p.widgets(); "
            "var has=false; for (var j=0;j<ws.length;j++) if (ws[j].type=='" + DOCK_WIDGET + "') has=true; "
            "if (!has) continue; " + body + " }")


def dock_panel():
    """{"spot", "x", "y", "w", "h"}: where the split dock's panel is (the screen it's on, as x, y, w, h), or None
    (no dock, or Plasma can't be asked)."""
    got = _plasma(_dock_panels_js(
        "var g=screenGeometry(p.screen); out.push(JSON.stringify({location: String(p.location), "
        "alignment: String(p.alignment), x: g.x, y: g.y, w: g.width, h: g.height}));") + " print(out[0] || 'none');")
    if not got or got.strip().startswith("none"):
        return None
    try:
        info = json.loads(got.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None
    loc, al = info.get("location"), info.get("alignment")
    spot = next((s for s, v in DOCK_PLACES.items() if v == (loc, al)), None) or \
        {"top": "t3", "bottom": "b3", "left": "l2", "right": "r2"}.get(loc)
    info["spot"] = spot
    return info


def move_dock(spot):
    """The dock's panel to this spot's edge and end (it stays on its screen). True if Plasma moved it.
    A panel that hides: its hiding is switched off and back on after the move, so Plasma watches the new edge for
    the pointer (otherwise it keeps watching the old one until the pointer has been there once)."""
    if spot not in DOCK_PLACES:
        return False
    loc, al = DOCK_PLACES[spot]
    got = _plasma(_dock_panels_js(
        f"var h=String(p.hiding); p.location='{loc}'; p.alignment='{al}'; "
        "if (h!='none') p.hiding='none'; out.push(p.id+'='+h);") + " print(out.join(' ') || 'none');")
    if not got or got.strip().startswith("none"):
        return False
    hides = {}
    for part in got.split():
        pid, _, h = part.partition("=")
        if pid.isdigit() and h and h != "none":
            hides[pid] = h
    if hides:
        import time
        time.sleep(0.8)                                    # (Plasma settles the panel on its new edge first)
        _plasma("var ps=panels(); var back=" + json.dumps(hides) + "; for (var i=0;i<ps.length;i++){ "
                "var h=back[String(ps[i].id)]; if (h) ps[i].hiding=h; } print('ok');")
    return True


def dock_screen(info, found):
    """The key of the screen the dock is on (of found, from screens())."""
    if not info or not found:
        return None
    hit = next((x for x in found if (x["x"], x["y"]) == (info.get("x"), info.get("y"))), None)
    return (hit or found[0])["key"]


def sync_dock(d, found=None):
    """Move the dock's panel to where the layout of its screen puts it (if that layout has it, and it isn't
    there already). True if it moved."""
    if _hypr() is not None:                # Hyprland: the dock is nwg-dock-hyprland, started where the map says
        return _hypr_sync_dock()
    info = dock_panel()
    if info is None:
        return False
    if found is None:
        found = screens()
    want = dock_spot(layout(d, dock_screen(info, found)))
    return bool(want and want != info["spot"] and move_dock(want))


def _hypr_sync_dock():
    """Restart the Hyprland dock if the map moved it (or took it off, or put it back)."""
    import subprocess
    dock = os.path.join(os.environ.get("CUSTOMIZATIONS") or "/customizations", "hyprland", "dock.py")
    if not os.path.isfile(dock):
        return False
    try:
        want = subprocess.run([sys.executable, dock, "args"], capture_output=True, text=True, timeout=10).stdout.strip()
        now = subprocess.run(["pgrep", "-u", str(os.getuid()), "-a", "-x", "nwg-dock-hyprla"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    have = now.split(" ", 1)[1] if " " in now else ""
    if want.startswith("(off the map)"):
        if now:
            subprocess.run([sys.executable, dock, "stop"], capture_output=True, timeout=10)
            return True
        return False
    if have == want:
        return False
    subprocess.Popen([sys.executable, dock, "restart"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def on_map(orb, keys=None, d=None):
    """The orb has a spot on one of these screens (keys; None: any screen with a layout of its own). An orb that
    hasn't is off the Trajectory map: it doesn't run (it stops, and at login it doesn't start)."""
    d = d or load()
    if d["mode"] == "same":
        return orb in d["same"].values()
    lays = [d["screens"][k] for k in keys if k in d["screens"]] if keys is not None else list(d["screens"].values())
    return any(orb in lay.values() for lay in lays)


def mission_on_map(keys=None, d=None):
    """Mission Control has a spot (as on_map). Off the map it doesn't run either. A layout from before Mission
    Control was on the map (Orb-it hasn't put it there yet: no mission_known) counts as on it."""
    d = d or load()
    return not d.get("mission_known") or on_map(MISSION, keys, d)


def placed(item, keys=None, d=None):
    """on_map for an orb, mission_on_map for Mission Control."""
    return mission_on_map(keys, d) if item == MISSION else on_map(item, keys, d)


def placed_now(keys=None, d=None):
    """Everything on the map that runs: the orbs and Mission Control that have a spot."""
    d = d or load()
    return {o for o in PLACEABLE if placed(o, keys, d)}


LAUNCHER = "ulauncher-clean"                # Mission Control's launcher, started as at login


def _own_session(pid, _me=[]):
    """The process is in this session's PID namespace (not inside a sandbox, such as a test that runs
    stand-ins with the orbs' names)."""
    if not _me:
        try:
            _me.append(os.readlink("/proc/self/ns/pid"))
        except OSError:
            _me.append(None)
    try:
        return _me[0] is None or os.readlink(f"/proc/{pid}/ns/pid") == _me[0]
    except OSError:
        return False


def orb_running(orb):
    """Its program, or its start script, is running (this user's, in this session)."""
    if orb == MISSION:
        return mission_running()
    names = (f"{orb}-orb/{orb}-orb.py", f"start-{orb}-orb.sh")
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != os.getuid():
                continue
            cmd = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if ("python3" in cmd and names[0] in cmd or names[1] in cmd) and _own_session(d):
            return True
    return False


def mission_running():
    """Mission Control's launcher (or its start script) is running (this user's, in this session)."""
    import re
    pat = re.compile(r"ulauncher\.main|^(/usr/bin/)?python3[0-9.]* /usr/bin/ulauncher( |$)|/" + LAUNCHER + r"( |$)")
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != os.getuid():
                continue
            cmd = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            continue
        if pat.search(cmd) and _own_session(d):
            return True
    return False


def _launcher():
    """Mission Control's launcher command, if it's set up here."""
    c = os.environ.get("CUSTOMIZATIONS") or "/customizations"
    for p in (os.path.join(os.path.expanduser("~"), ".local", "bin", LAUNCHER), os.path.join(c, "mission-control", LAUNCHER)):
        if os.access(p, os.X_OK):
            return p
    return None


def start_new(before, keys=None):
    """The orbs (and Mission Control) that have come onto the map (on it now, not in before) start, if they
    aren't running: one place at a time does it (several orbs see the same change). The set on the map now."""
    import fcntl
    import subprocess
    d = load()
    now = placed_now(keys, d)
    new = now - set(before)
    if not new:
        return now
    lock = os.path.join(os.path.dirname(PATH), ".start.lock")
    try:
        f = open(lock, "w")
        fcntl.flock(f, fcntl.LOCK_EX)
    except OSError:
        return now
    try:
        c = os.environ.get("CUSTOMIZATIONS") or "/customizations"
        for o in sorted(new):
            script = _launcher() if o == MISSION else os.path.join(c, f"{o}-orb", f"start-{o}-orb.sh")
            if o == MISSION and script and not orb_running(o):
                subprocess.Popen(["setsid", "-f", script, "--hide-window"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
                time.sleep(0.3)
                continue
            if o != MISSION and script and not orb_running(o) and os.access(script, os.X_OK):
                subprocess.Popen(["setsid", "-f", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL)
                time.sleep(0.3)                            # (so the next look sees its start script running)
    finally:
        f.close()
    return now


def spot_of(orb, screen_key=None, d=None):
    """Where orb is on that screen (or on the main screen's layout), or None if it isn't placed there."""
    d = d or load()
    lay = layout(d, screen_key or main_key())
    return next((s for s, o in lay.items() if o == orb), None)


# ================================================================== geometry
def growth(spot):
    """("down" | "up", "right" | "left"): which way the panel opens from this spot."""
    if spot == CENTRE:
        return "down", "right"                            # (the layout manager tries the other corners too)
    if spot in TOP:
        v = "down"
    elif spot in BOTTOM:
        v = "up"
    else:
        v = "up" if spot.endswith("3") else "down"
    if spot in LEFT:
        h = "right"
    elif spot in RIGHT:
        h = "left"
    else:
        h = "right" if spot[1] in "123" else "left"
    return v, h


def corner(spot):
    """The panel's corner where the orb is, as layout.py names it ("top-left" ...)."""
    v, h = growth(spot)
    return ("top" if v == "down" else "bottom") + "-" + ("left" if h == "right" else "right")


def orb_xy(spot, mon_w, mon_h, size=None, margin=None, inset=None):
    """Where the closed orb's top-left is on the monitor (logical px)."""
    size = TH.ORB if size is None else size
    margin = TH.MARGIN if margin is None else margin
    inset = TH.ORB_INSET if inset is None else inset
    near, far_x, far_y = margin + inset, mon_w - margin - inset - size, mon_h - margin - inset - size
    if spot == CENTRE:
        return round(mon_w / 2 - size / 2), round(mon_h / 2 - size / 2)
    if spot in TOP or spot in BOTTOM:
        k = int(spot[1])
        x = near if k == 1 else far_x if k == 5 else round(mon_w * (k - 1) / 4 - size / 2)
        y = near if spot in TOP else far_y
    else:
        k = int(spot[1])
        x = near if spot in LEFT else far_x
        y = round(mon_h * k / 4 - size / 2)
    return x, y


def margins(spot, mon_w, mon_h, open_, size=None, margin=None, inset=None, v=None, h=None, drop=False):
    """{"TOP"|"BOTTOM": px, "LEFT"|"RIGHT": px}: the two edges the window is anchored to, and how far from them.
    Open, the window is the panel, whose corner is inset px out from the orb (the panel's padding). v / h: open
    some other way than toward the middle (see arrange). drop: the panel opens past the row (or column) of orbs
    on its edge, leaving them all in view: the orb itself stays put (see StandIn)."""
    size = TH.ORB if size is None else size
    inset = TH.ORB_INSET if inset is None else inset
    x, y = orb_xy(spot, mon_w, mon_h, size, margin, inset)
    pad = inset if open_ else 0
    gv, gh = growth(spot)
    v, h = v or gv, h or gh
    if drop and open_ and spot != CENTRE:
        past = size + inset + TH.GAP                     # the orb, then a gap
        if spot in TOP:
            y += past
        elif spot in BOTTOM:
            y -= past
        elif spot in LEFT:
            x += past
        else:
            x -= past
    out = {}
    if v == "down":
        out["TOP"] = y - pad
    else:
        out["BOTTOM"] = mon_h - (y + size) - pad
    if h == "right":
        out["LEFT"] = x - pad
    else:
        out["RIGHT"] = mon_w - (x + size) - pad
    return {k: max(0, int(v_)) for k, v_ in out.items()}


def panel_rect(spot, mon_w, mon_h, w, h, v=None, hd=None, drop=False):
    """The open panel's rectangle (x, y, w, h) on the monitor, for working out what it would cover."""
    m = margins(spot, mon_w, mon_h, True, v=v, h=hd, drop=drop)
    x = m["LEFT"] if "LEFT" in m else mon_w - m["RIGHT"] - w
    y = m["TOP"] if "TOP" in m else mon_h - m["BOTTOM"] - h
    return (x, y, w, h)


# ================================================================== screens
def screens():
    """[{"key", "name", "x", "y", "w", "h", "primary"}] for each monitor, main screen first. Names come from KDE's
    screen settings when it can say (DP-1, HDMI-A-1 …), else the monitor's model."""
    import gi
    try:
        gi.require_version("Gdk", "3.0")                   # (the orbs' GTK; without it, a warning in orbs status)
    except ValueError:
        pass
    from gi.repository import Gdk
    disp = Gdk.Display.get_default()
    if disp is None:
        return []
    prim = disp.get_primary_monitor()
    mons = [disp.get_monitor(i) for i in range(disp.get_n_monitors())]
    geos = [m.get_geometry() for m in mons]
    kde = _kde_outputs(tuple((g.x, g.y, g.width, g.height) for g in geos))
    kde_main = next(((o.get("x"), o.get("y")) for o in kde if o.get("priority") == 1), None)
    out = []
    for i, (m, g) in enumerate(zip(mons, geos)):
        conn = next((o["name"] for o in kde if (o.get("x"), o.get("y")) == (g.x, g.y)), None)
        model = (m.get_model() or "").strip()
        key = conn or f"{model or 'screen'}@{g.x},{g.y}"
        if kde_main is not None:                           # KDE's main screen (on Wayland GTK may not know it)
            primary = (g.x, g.y) == kde_main
        else:
            primary = m == prim or (prim is None and i == 0)
        out.append({"key": key, "name": conn or model or f"Screen {i + 1}", "model": model, "x": g.x, "y": g.y,
                    "w": g.width, "h": g.height, "primary": primary, "monitor": m})
    out.sort(key=lambda s: (not s["primary"], s["x"], s["y"]))
    return out


_kde_cache = {}


def _kde_outputs(geos=None):
    """[{"name", "x", "y", "priority"}] from kscreen-doctor (KDE's own names for the screens), or []. Asked once for
    each arrangement of screens (geos), then again only every minute."""
    import time
    hit = _kde_cache.get(geos)
    if geos is not None and hit and time.monotonic() - hit[0] < 60:
        return hit[1]
    res = _ask_kscreen()
    if geos is not None:
        _kde_cache.clear()
        _kde_cache[geos] = (time.monotonic(), res)
    return res


def orb_zone():
    """The orbs' layer-shell exclusive zone. -1 (the whole screen, panels or not) as on KDE, and on Hyprland with
    Orb-it's own bar, whose pills leave room for them. On Hyprland with a bar of yours instead (Orb-it's Hyprland
    page: Orb-it's bar off), 0: the orbs sit below your bar, not on top of it."""
    if _hypr() is None:
        return -1
    try:
        with open(os.path.join(os.path.expanduser("~"), ".config", "orbs", "hyprland.json")) as f:
            bar = json.load(f).get("bar", True)
    except (OSError, ValueError, AttributeError):
        bar = True
    return -1 if bar else 0


def _hypr():
    """orb_desktop.hypr() on Hyprland, else None."""
    try:
        import orb_desktop
        return orb_desktop.hypr() if orb_desktop.is_hyprland() else None
    except Exception:
        return None


def _ask_kscreen():
    import shutil
    import subprocess
    h = _hypr()
    if h is not None:                      # Hyprland: its monitors (no main screen there: the first one is)
        res = []
        for m in sorted(h.monitors(), key=lambda m: m.get("id", 0)):
            if not m.get("disabled"):
                res.append({"name": m.get("name"), "x": m.get("x"), "y": m.get("y"),
                            "priority": 1 if not res else 2})
        return res
    kd = shutil.which("kscreen-doctor")
    if not kd:
        return []
    try:
        out = subprocess.run([kd, "--json"], capture_output=True, text=True, timeout=5).stdout
        data = json.loads(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    res = []
    for o in data.get("outputs") or []:
        if o.get("enabled") and o.get("connected", True):
            pos = o.get("pos") or {}
            res.append({"name": o.get("name"), "x": pos.get("x"), "y": pos.get("y"), "priority": o.get("priority")})
    return res


def main_key():
    try:
        s = screens()
    except Exception:
        s = []
    return s[0]["key"] if s else ""


def main_monitor():
    """(Gdk.Monitor, geometry) of the main screen."""
    try:
        m = screens()[0]["monitor"]                        # (KDE's main screen, when it can say)
    except Exception:
        from gi.repository import Gdk
        disp = Gdk.Display.get_default()
        m = disp.get_primary_monitor() or disp.get_monitor(0)
    return m, m.get_geometry()


# ================================================================== for an orb's window
class Place:
    """An orb's spot on its screen, applied to its layer-shell window:
        self.place = Place(window, "inbox")
        self.place.apply(open_)        anchors and margins, closed or open
        self.place.v, self.place.h     which way the panel opens ("down"/"up", "right"/"left")
    The spot is read once at start (Orb-it restarts the orbs when you move one). An orb with no spot on this
    screen has spot None: its window stays hidden (with no spot on any screen, it stops: Copies).

    More than one screen: the orb's window lives on its home screen (the main one, if the orb has a spot there)
    and moves to another screen to open its panel there (move_to); Copies shows the orb on the others."""

    def __init__(self, window, orb, screen_key=None):
        self.window, self.orb = window, orb
        try:
            found = screens()
        except Exception:
            found = []
        self.screen_key = screen_key or self.home(found)
        self.spot = spot_of(orb, self.screen_key)
        self.v, self.h = growth(self.spot or DEFAULT_SPOT[orb])
        self.corner = corner(self.spot or DEFAULT_SPOT[orb])
        self._mon = next(((s["monitor"], (s["w"], s["h"])) for s in found if s["key"] == self.screen_key), None)
        try:
            from gi.repository import Gdk
            disp = Gdk.Display.get_default()
            disp.connect("monitor-added", lambda *_: self._forget())
            disp.connect("monitor-removed", lambda *_: self._forget())
        except Exception:
            pass
        self._edges = None                                 # the last anchors and margins, and the screen's size
        try:
            self.pointer = PointerFix(window, self) if PointerFix.needed() else None
        except Exception:
            self.pointer = None

    def _forget(self):
        self._mon = None                                   # screens changed: look again next time

    def where(self, found=None):
        """The keys of the screens the orb has a spot on (main screen first)."""
        if found is None:
            try:
                found = screens()
            except Exception:
                found = []
        d = load()
        return [x["key"] for x in found if spot_of(self.orb, x["key"], d)]

    def home(self, found=None):
        """Where its window lives while closed: the main screen if it has a spot there, else the first that does."""
        if found is None:
            try:
                found = screens()
            except Exception:
                found = []
        keys = self.where(found)
        return keys[0] if keys else (found[0]["key"] if found else "")

    def move_to(self, key):
        """Its window to another screen (to open its panel there, or back home): that screen's spot and monitor."""
        if key == self.screen_key:
            return False
        self.screen_key = key
        self.spot = spot_of(self.orb, key)
        self.v, self.h = growth(self.spot or DEFAULT_SPOT[self.orb])
        self.corner = corner(self.spot or DEFAULT_SPOT[self.orb])
        self._mon = None
        return True

    @property
    def placed(self):
        return self.spot is not None

    def monitor(self):
        """(Gdk.Monitor, (width, height)) of its screen, looked up once (and again when screens change)."""
        if self._mon is None:
            try:
                self._mon = next(((s["monitor"], (s["w"], s["h"])) for s in screens()
                                  if s["key"] == self.screen_key), None)
            except Exception:
                self._mon = None
        if self._mon is None:
            m, g = main_monitor()
            return m, (g.width, g.height)
        m, size = self._mon
        g = m.get_geometry()                               # (its size, as it is now)
        return m, (g.width, g.height)

    def apply(self, open_, size=None, v=None, h=None, drop=False, rect=None):
        """Anchors and margins: closed at its spot; open, the panel's corner there (or opened another way, or past
        the row of orbs: see arrange)."""
        from gi.repository import GtkLayerShell as LS
        w = self.window
        mon, (W, H) = self.monitor()
        try:
            LS.set_monitor(w, mon)
        except Exception:
            pass
        m = margins(self.spot or DEFAULT_SPOT[self.orb], W, H, open_, size=size,
                    v=v if open_ else None, h=h if open_ else None, drop=drop and open_)
        if open_ and rect is not None:                     # slid along to where there's room (arrange)
            x, y, rw, rh = rect
            m = {("TOP" if (v or self.v) == "down" else "BOTTOM"): y if (v or self.v) == "down" else H - y - rh,
                 ("LEFT" if (h or self.h) == "right" else "RIGHT"): x if (h or self.h) == "right" else W - x - rw}
            m = {k: max(0, int(val)) for k, val in m.items()}
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            on = edge in m
            LS.set_anchor(w, getattr(LS.Edge, edge), on)
            LS.set_margin(w, getattr(LS.Edge, edge), m.get(edge, 0))
        self._edges = (dict(m), (W, H))

    def origin(self):
        """Where the window's top-left corner is on its screen, from its anchors, margins and size (None before
        the first apply). On Wayland the window can't ask; this is where it asked to be."""
        if not self._edges:
            return None
        m, (W, H) = self._edges
        w, h = self.window.get_allocated_width(), self.window.get_allocated_height()
        x = m["LEFT"] if "LEFT" in m else (W - m["RIGHT"] - w if "RIGHT" in m else (W - w) // 2)
        y = m["TOP"] if "TOP" in m else (H - m["BOTTOM"] - h if "BOTTOM" in m else (H - h) // 2)
        return x, y

    def monitor_size(self):
        return self.monitor()[1]


DEFAULT_SPOT = {o: s for s, o in DEFAULT.items()}


def mirror_row(box, on=True):
    """Lay a horizontal box out the other way round (its first child on the right), for a panel that opens to
    the left (on=False: back as built). Each child moves to the other end, its side margins swap with it, and
    nothing inside changes."""
    from gi.repository import Gtk
    if bool(getattr(box, "_mirrored", False)) == bool(on):
        return
    box._mirrored = bool(on)
    for ch in box.get_children():
        pt = box.child_get_property(ch, "pack-type")
        box.child_set_property(ch, "pack-type",
                               Gtk.PackType.END if pt == Gtk.PackType.START else Gtk.PackType.START)
        ms, me = ch.get_margin_start(), ch.get_margin_end()
        ch.set_margin_start(me)
        ch.set_margin_end(ms)
    box.queue_resize()


def peers_on_screen(link):
    """[(x, y, w, h)] of the other orbs (closed or open) that told us where they are."""
    if not link:
        return []
    try:
        return list(link.peer_rects().values())
    except Exception:
        return []


def flip_column(box):
    """Put a vertical box's children in the opposite order (the header at the top instead of the bottom)."""
    kids = box.get_children()
    for i, ch in enumerate(reversed(kids)):
        box.reorder_child(ch, i)


def panel_padding(window, v, h, near_v, near_h, far_v, far_h, selector="#container.open"):
    """The open panel's padding for a spot: small on the orb's sides (near_*), larger on the others (far_*), so a
    panel opening down or to the left is the mirror of one opening up or to the right."""
    from gi.repository import Gtk
    top, bottom = (near_v, far_v) if v == "down" else (far_v, near_v)
    left, right = (near_h, far_h) if h == "right" else (far_h, near_h)
    old = getattr(window, "_placement_css", None)
    if old is not None:
        Gtk.StyleContext.remove_provider_for_screen(window.get_screen(), old)
    prov = Gtk.CssProvider()
    prov.load_from_data(f"{selector} {{ padding: {top}px {right}px {bottom}px {left}px; }}".encode())
    Gtk.StyleContext.add_provider_for_screen(window.get_screen(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    window._placement_css = prov                       # (kept alive)


# ================================================================== opening where there's room
def _overlaps(a, b, gap):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw + gap and bx < ax + aw + gap and ay < by + bh + gap and by < ay + ah + gap


def _on_screen(r, W, H):
    x, y, w, h = r
    return x >= 0 and y >= 0 and x + w <= W and y + h <= H


def arrange(spot, W, H, sizes, peers, gap=None):
    """How to open, given what's around: (v, h, drop, shape, rect).
    sizes: {shape: (w, h)} the panel can take (e.g. {"tall": …, "wide": …}, or {None: (w, h)}).
    peers: [(x, y, w, h)] of the other orbs, closed or open, on this screen.
    In order: toward the middle (each shape), toward the other side, then past the row of orbs (each shape). Past
    the row, it slides along (and if need be further out) to the nearest place that covers no open panel: rect is
    then where (None: its usual place). If nothing is clear anywhere: past the row, as close as it gets."""
    gap = TH.GAP if gap is None else gap
    gv, gh = growth(spot)
    other_v, other_h = ("up" if gv == "down" else "down"), ("left" if gh == "right" else "right")
    sideways = spot in LEFT or spot in RIGHT
    for v, h in ((gv, gh), (other_v, gh) if sideways else (gv, other_h)):
        for shape, (w, hh) in sizes.items():
            r = panel_rect(spot, W, H, w, hh, v=v, hd=h)
            if _on_screen(r, W, H) and not any(_overlaps(r, p, gap) for p in peers):
                return v, h, False, shape, None
    best = None
    for shape, (w, hh) in sizes.items():
        r0 = panel_rect(spot, W, H, w, hh, v=gv, hd=gh, drop=True)
        x0, y0 = r0[0], r0[1]
        xs, ys = {x0}, {y0}
        for px, py, pw, ph in peers:                       # just beside, or past, each panel in the way
            xs |= {px + pw + gap, px - w - gap}
            ys |= {py + ph + gap, py - hh - gap}
        m = TH.MARGIN
        for x in xs:
            x = min(max(m, x), W - m - w)
            for y in ys:
                y = min(max(m, y), H - m - hh)
                if spot in TOP and y < y0 or spot in BOTTOM and y > y0:
                    continue                               # never back over the row of orbs
                if spot in LEFT and x < x0 or spot in RIGHT and x > x0:
                    continue
                r = (x, y, w, hh)
                if not _on_screen(r, W, H):
                    continue
                cost = abs(x - x0) + abs(y - y0)
                if any(_overlaps(r, p, gap) for p in peers):
                    cost += 100000                         # (only if nowhere is clear)
                if best is None or cost < best[0]:
                    best = (cost, shape, r)
    if best is not None:
        _c, shape, r = best
        return gv, gh, True, shape, (None if r[:2] == panel_rect(spot, W, H, r[2], r[3], v=gv, hd=gh, drop=True)[:2]
                                     else r)
    return gv, gh, False, next(iter(sizes)), None


class PointerFix:
    """A click lands where it's drawn, even after the window moved with the pointer inside it.

    KWin works out where the pointer is in a window from where the window was when the pointer came in, and keeps
    doing so until the pointer leaves. A panel that opens to the left (or up) moves its window's corner while the
    pointer is still on the orb, so KWin went on reporting the pointer where the orb used to be in the window:
    there, a click on the orb went to the bell (the log showed clicks on the orb arriving at the bell's place). This
    keeps where the window was when the pointer came in; a click after it has moved goes to what's really under
    the pointer.

    Once the pointer moves, KWin works it out afresh (hover lands right again), so a move counts as coming in:
    only a click with the pointer still where it was when the window moved needs putting right. (Without this, a
    panel opened from its orb took the move to Clear all as stale too, and sent the click below it.)"""

    def __init__(self, window, place):
        from gi.repository import Gtk, Gdk
        self.win, self.place = window, place
        self.heard = None                 # the window's corner on the screen when the pointer came into it
        window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                          | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        window.connect("enter-notify-event", self._crossed, True)
        window.connect("leave-notify-event", self._crossed, False)
        window.connect("motion-notify-event", self._moved)
        self.press = Gtk.GestureMultiPress.new(window)
        self.press.set_button(0)
        self.press.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)   # before the widget GTK picked
        self.press.connect("pressed", self._pressed)

    def _crossed(self, w, event, entered):
        from gi.repository import Gdk
        if event.detail != Gdk.NotifyType.INFERIOR:      # into or out of the window itself, not one of its parts
            self.heard = self.place.origin() if entered else None
        return False

    def _moved(self, w, event):
        if self.heard is not None:
            self.heard = self.place.origin()              # the pointer moved: KWin has where the window is now
        return False

    @staticmethod
    def needed():
        """Only where the compositor places the window (Wayland, layer shell)."""
        import os
        if os.environ.get("ORBS_POINTER_FIX") in ("0", "1"):
            return os.environ["ORBS_POINTER_FIX"] == "1"
        try:
            from gi.repository import Gdk, GtkLayerShell as LS
            return "Wayland" in type(Gdk.Display.get_default()).__name__ and LS.is_supported()
        except Exception:
            return False

    def _pressed(self, gesture, n, x, y):
        from gi.repository import Gtk
        now = self.place.origin()
        if not self.heard or not now or self.heard == now:
            gesture.set_state(Gtk.EventSequenceState.DENIED)   # nothing moved: GTK has it right
            return
        dx, dy = self.heard[0] - now[0], self.heard[1] - now[1]
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)      # not to the widget GTK picked
        seq = gesture.get_current_sequence()
        event = gesture.get_last_event(seq)
        self.click_at(x + dx, y + dy, gesture.get_current_button(), event)

    def _deepest(self, x, y):
        from gi.repository import Gtk
        found = self.win
        while isinstance(found, Gtk.Container):
            inside = None
            for ch in reversed(found.get_children()):
                if not ch.get_mapped() or not ch.get_visible():
                    continue
                pos = ch.translate_coordinates(self.win, 0, 0)
                if not pos:
                    continue
                a = ch.get_allocation()
                if pos[0] <= x < pos[0] + a.width and pos[1] <= y < pos[1] + a.height:
                    inside = ch
                    break
            if inside is None:
                break
            found = inside
        return found

    def click_at(self, x, y, button, event):
        """What a click at (x, y) in the window would do: press the button or switch there, or hand the click to
        the nearest clickable box holding that place (the orb's, a notification's)."""
        from gi.repository import Gtk
        w = self._deepest(x, y)
        while w is not None and w is not self.win:
            if button == 1 and isinstance(w, Gtk.Switch):
                if w.get_sensitive():
                    w.set_active(not w.get_active())
                return
            if button == 1 and isinstance(w, Gtk.Button):
                if w.get_sensitive():
                    w.clicked()
                return
            if isinstance(w, Gtk.EventBox) and event is not None:
                ev = event.copy()
                pos = w.translate_coordinates(self.win, 0, 0) or (0, 0)
                ev.button.x, ev.button.y = float(x - pos[0]), float(y - pos[1])
                if w.event(ev):
                    return
            w = w.get_parent()


class StandIn:
    """While a panel opens past the row of orbs, the orb stays where it was: this small window draws it there (with
    the orb's own drawing function) and a click on it does what a click on the orb does."""

    def __init__(self, orb_window, draw, click, size=None, inner=None, layer=None):
        """inner: the orb's drawing is this big, centred on a disc of the orbs' background (as an orb whose
        window draws that disc, like the system and focus orbs); None: it draws all of itself."""
        from gi.repository import Gtk, Gdk, GtkLayerShell as LS
        self.size = size or TH.ORB
        self.inner = inner
        self.win = Gtk.Window()
        LS.init_for_window(self.win)
        LS.set_namespace(self.win, "dock")
        LS.set_layer(self.win, layer if layer is not None else LS.Layer.OVERLAY)   # (default: above the panel,
                                                                                 # with the orb along its header)
        LS.set_exclusive_zone(self.win, orb_zone())
        LS.set_keyboard_mode(self.win, LS.KeyboardMode.NONE)
        scr = self.win.get_screen()
        if scr.get_rgba_visual():
            self.win.set_visual(scr.get_rgba_visual())
        self.win.set_app_paintable(True)
        self.ghost = False
        self.win.connect("draw", self._disc)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(inner or self.size, inner or self.size)
        self.area.set_halign(Gtk.Align.CENTER)
        self.area.set_valign(Gtk.Align.CENTER)
        self.area.connect("draw", draw)
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.set_above_child(True)          # the drawing area has its own window: keep clicks on top of it
        ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        ev.add(self.area)
        ev.connect("button-press-event", lambda w, e: (click(e), True)[1])
        ev.set_size_request(self.size, self.size)
        self.win.add(ev)
        self.orb_window = orb_window

    def _disc(self, w, cr):
        import math
        cr.set_operator(0)                                 # clear: the window is see-through but for the orb
        cr.paint()
        cr.set_operator(2)
        if self.ghost:
            return True                                    # see-through altogether (and nothing inside drawn)
        if self.inner:
            r, g, b = (int(TH.color("background")[i:i + 2], 16) / 255 for i in (1, 3, 5))
            cr.set_source_rgb(r, g, b)
            c = w.get_allocated_width() / 2
            cr.arc(c, w.get_allocated_height() / 2, c, 0, 2 * math.pi)
            cr.fill()
        return False

    def show(self, place):
        from gi.repository import GtkLayerShell as LS
        if getattr(place, "spot", None) is None:
            self.win.hide()
            return
        mon, (W, H) = place.monitor()
        try:
            LS.set_monitor(self.win, mon)
        except Exception:
            pass
        m = margins(place.spot, W, H, False, size=self.size)
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            LS.set_anchor(self.win, getattr(LS.Edge, edge), edge in m)
            LS.set_margin(self.win, getattr(LS.Edge, edge), m.get(edge, 0))
        self.win.show_all()

    def hide(self):
        self.win.hide()

    def set_ghost(self, on, layer_top=None):
        """See-through, above everything (the panel's own orb shows through it), still taking clicks: or back."""
        from gi.repository import GtkLayerShell as LS
        if bool(on) == self.ghost:
            return
        self.ghost = bool(on)
        try:
            LS.set_layer(self.win, LS.Layer.OVERLAY if on else (layer_top or LS.Layer.TOP))
        except Exception:
            pass
        self.win.queue_draw()

    def redraw(self):
        self.area.queue_draw()



# ================================================================== more than one screen
class _SpotOn:
    """An orb's spot on one screen (for a copy of the orb there)."""

    def __init__(self, orb, key):
        self.orb, self.key = orb, key
        self.spot = spot_of(orb, key)

    def monitor(self):
        for x in screens():
            if x["key"] == self.key:
                g = x["monitor"].get_geometry()
                return x["monitor"], (g.width, g.height)
        m, g = main_monitor()
        return m, (g.width, g.height)


def _screen_named(name, x=None, y=None):
    """The key of the screen KDE calls name, or else the one holding the point (x, y) (KWin's coordinates: the
    same layout as the screens'), or None."""
    try:
        found = screens()
    except Exception:
        return None
    for s_ in found:
        if name and (s_["key"] == name or s_.get("name") == name):
            return s_["key"]
    if x is not None and y is not None:
        for s_ in found:
            if s_["x"] <= x < s_["x"] + s_["w"] and s_["y"] <= y < s_["y"] + s_["h"]:
                return s_["key"]
    return None


def _hypr_mouse_screen():
    h = _hypr()
    if h is None:
        return None
    pos = h.json("cursorpos") or {}
    if isinstance(pos.get("x"), (int, float)):
        for m in h.monitors():
            sc = m.get("scale") or 1
            w, hh = (m.get("width") or 0) / sc, (m.get("height") or 0) / sc
            if (m.get("transform") or 0) % 2:
                w, hh = hh, w
            if m.get("x", 0) <= pos["x"] < m.get("x", 0) + w and m.get("y", 0) <= pos["y"] < m.get("y", 0) + hh:
                return _screen_named(m.get("name"))
    focused = next((m for m in h.monitors() if m.get("focused")), None)
    return _screen_named(focused.get("name")) if focused else None


def pointer_screen():
    """KDE's active screen (it follows the mouse only when "Active screen follows mouse" is on), or None."""
    if _hypr() is not None:
        return _hypr_mouse_screen()
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync("org.kde.KWin", "/KWin", "org.kde.KWin", "activeOutputName", None,
                            GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 300, None)
        return _screen_named(res.unpack()[0])
    except Exception:
        return None


_POINTER_JS = """
var p = workspace.cursorPos;
var n = "";
try { var o = workspace.screenAt(p); if (o && o.name) n = String(o.name); } catch (e) {}
callDBus(%s, %s, "org.customizations.OrbPointer", "Here", n, String(Math.round(p.x)), String(Math.round(p.y)));
"""
_POINTER_XML = """<node><interface name="org.customizations.OrbPointer">
  <method name="Here"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
</interface></node>"""
_asks = [0]


def mouse_screen(then):
    """then(key): the screen the mouse is on right now. KWin knows where the pointer is, so a short KWin script
    asks it and calls back (whatever KDE's active-screen setting); if that can't answer within half a second,
    KDE's active screen; then None. Runs then() once, from the main loop."""
    import os
    import tempfile
    from gi.repository import Gio, GLib
    if _hypr() is not None:                # Hyprland says where the pointer is when asked
        key = _hypr_mouse_screen()
        GLib.idle_add(lambda: (then(key), False)[1])
        return
    state = {"done": False, "reg": 0, "path": None}

    def finish(key):
        if state["done"]:
            return
        state["done"] = True
        if state["reg"]:
            try:
                bus.unregister_object(state["reg"])
            except Exception:
                pass
        if state["path"]:
            try:
                os.remove(state["path"])
            except OSError:
                pass
        try:
            bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                     GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None, None)
        except Exception:
            pass
        then(key)

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except Exception:
        GLib.idle_add(lambda: (then(None), False)[1])
        return
    _asks[0] += 1
    plugin = f"orbs-pointer-{os.getpid()}-{_asks[0]}"
    obj = f"/org/customizations/OrbPointer/p{os.getpid()}_{_asks[0]}"

    def called(conn, sender, path, iface, method, params, inv):
        name, x, y = params.unpack()
        inv.return_value(None)
        try:
            x, y = int(float(x)), int(float(y))
        except ValueError:
            x = y = None
        key = _screen_named(name, x, y)
        GLib.idle_add(lambda: (finish(key if key is not None else pointer_screen()), False)[1])

    try:
        info = Gio.DBusNodeInfo.new_for_xml(_POINTER_XML).interfaces[0]
        state["reg"] = bus.register_object(obj, info, called, None, None)
        fd, state["path"] = tempfile.mkstemp(prefix=plugin + "-", suffix=".js")
        with os.fdopen(fd, "w") as f:
            f.write(_POINTER_JS % (json.dumps(bus.get_unique_name()), json.dumps(obj)))

        def loaded(conn, res):
            try:
                sid = conn.call_finish(res).unpack()[0]
            except GLib.Error:
                sid = -1
            if sid < 0:
                finish(pointer_screen())
                return
            def run(paths):
                if not paths:
                    return
                def ran(conn, res):
                    try:
                        conn.call_finish(res)
                    except GLib.Error:
                        run(paths[1:])                     # (Plasma 5 keeps scripts at /<id>)
                bus.call("org.kde.KWin", paths[0], "org.kde.kwin.Script", "run", None, None,
                         Gio.DBusCallFlags.NONE, 1000, None, ran)
            run([f"/Scripting/Script{sid}", f"/{sid}"])
        bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                 GLib.Variant("(ss)", (state["path"], plugin)), GLib.VariantType("(i)"),
                 Gio.DBusCallFlags.NONE, 1000, None, loaded)
    except Exception:
        GLib.idle_add(lambda: (finish(pointer_screen()), False)[1])
        return
    GLib.timeout_add(500, lambda: (None if state["done"] else finish(pointer_screen()), False)[1])


class Copies:
    """The orb on every screen it has a spot on. The orb's own window is on one screen (home, or wherever its
    panel is open); on each other screen a copy draws the orb exactly as it looks (with the orb's own drawing,
    redrawn whenever the orb redraws), and a click on a copy opens the panel on that screen.

        self.copies = Copies(self, self.place, self._draw_orb, watch=self.orb,
                             is_open=lambda: self.open, open_=lambda: self.set_open(True),
                             close=lambda: self.set_open(False), settle=self._place_corner)
    The orb calls self.copies.open_on(key) for a click on a copy (done here), self.copies.shortcut() for its
    keyboard shortcut, and self.copies.closed() once its panel has closed (back home)."""

    def __init__(self, window, place, draw, watch, is_open, open_, close, settle, inner=None, size=None,
                 can_show=None):
        """can_show(): whether the orb shows at all when it has a spot (the workspace orb: not with one desktop)."""
        self.window, self.place, self.draw = window, place, draw
        self.can_show = can_show or (lambda: True)
        self.is_open, self.open_, self.close_, self.settle = is_open, open_, close, settle
        self.inner, self.size = inner, size
        self.copies = {}                                   # screen key -> StandIn
        # The copy that was clicked stays (see-through) while the pointer is still on it: the panel opens right
        # under the pointer there, and KWin doesn't tell a window the pointer is over it until the pointer moves,
        # so a click on the panel's orb went nowhere. The copy takes that click (and closes the panel); once
        # the pointer leaves it, it goes.
        self._ghost_key = None
        self._inside = False                               # the pointer is over the orb's window
        self._pending_home = False                         # closed elsewhere: home once the pointer leaves
        from gi.repository import Gdk
        window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        window.connect("enter-notify-event", self._crossed, True)
        window.connect("leave-notify-event", self._crossed, False)
        self._redraw_id = 0
        from gi.repository import GLib
        GLib.timeout_add_seconds(1, lambda: (self._redraw() if self.copies else None, True)[1])
        for w in (watch if isinstance(watch, (list, tuple)) else [watch]):
            if w is not None:
                w.connect_after("draw", self._orb_drew)
        try:
            from gi.repository import Gdk, GLib
            disp = Gdk.Display.get_default()
            for sig in ("monitor-added", "monitor-removed"):
                disp.connect(sig, lambda *_: GLib.timeout_add(800, lambda: (self._screens_changed(), False)[1]))
        except Exception:
            pass
        # a screen going away closes the windows on it (layer-shell then asks GTK to close the window): keep the
        # orb, and show it again on a screen that's there
        window.connect("delete-event", self._surface_closed)
        # the layout changed (Orb-it, or the layout for this many screens): take it on at once
        self._file_id = 0
        try:
            from gi.repository import Gio
            self._mon_file = Gio.File.new_for_path(PATH).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self._mon_file.connect("changed", lambda *_: self._file_changed())
        except Exception:
            self._mon_file = None
        try:
            import orb_fade                                # an orb hidden while closed has no copies either
            orb_fade.on_change(self.refresh)
        except Exception:
            pass
        self._on_map = None                                # the orbs on the map, as this orb last saw it
        if apply_setup():                                  # screens added or taken away while the orbs were off
            self.reload()
        self.refresh()
        from gi.repository import GLib
        GLib.timeout_add(1500, lambda: (self._check_on_map(), False)[1])   # (off the map at start-up: it stops)

    def _hidden(self):
        """Universe-all: this orb doesn't show while closed (its shortcut still opens it at its spot)."""
        try:
            import orb_fade
            fade = getattr(getattr(self.window, "link", None), "fade", None)
            if fade is not None and fade.needs_you:
                return False                               # (it needs you: it shows, everywhere it has a spot)
            return orb_fade.hidden(self.place.orb)
        except Exception:
            return False

    def _surface_closed(self, *_):
        from gi.repository import GLib
        GLib.timeout_add(300, self._recover)
        return True                                        # (don't destroy the orb's window)

    def _recover(self):
        if self.is_open():
            self.close_()
        self.window.hide()
        self.reload(force=True)
        return False

    def _screens_changed(self):
        """A screen came or went: the layout chosen for this many screens (if any), and the orb where that puts it
        (back home, closed, if the screen its window was on went)."""
        apply_setup()
        self.reload()

    def _file_changed(self):
        from gi.repository import GLib
        if self._file_id:
            GLib.source_remove(self._file_id)
        self._file_id = GLib.timeout_add(300, self._file_settled)  # (a save comes as a few events)

    def _file_settled(self):
        self._file_id = 0
        self.reload()
        return False

    def _check_on_map(self, keys=None):
        """No spot on any screen there is now: the orb stops (SIGTERM, as orbs stop does). Any orb that has come
        onto the map meanwhile starts (Orb-it starts them too)."""
        if keys is None:
            try:
                keys = [x["key"] for x in screens()]
            except Exception:
                keys = []
        if not keys:
            return True
        try:
            before = getattr(self, "_on_map", None)
            before = before if before is not None else placed_now(keys)
            self._on_map = start_new(before, keys)
        except Exception:
            pass
        if not on_map(self.place.orb, keys):
            import signal
            os.kill(os.getpid(), signal.SIGTERM)
            return False
        return True

    def reload(self, force=False):
        """Where the orb is now, from the saved layout and the screens there are: on the screen its window is on
        if it still has a spot there, else at home (closed). No spot on any screen: it stops (it isn't on the
        Trajectory map). Nothing changes for an orb whose spot is the same."""
        try:
            keys = [x["key"] for x in screens()]
        except Exception:
            keys = []
        if not keys:
            return
        if not self._check_on_map(keys):
            return
        where = self.place.where()
        here = self.place.screen_key
        if here in keys and here in where:
            target = here
        else:
            target = where[0] if where else (keys[0])
        spot = spot_of(self.place.orb, target)
        if not force and target == here and spot == self.place.spot and \
                bool(self.window.get_visible()) == bool(spot is not None and self.can_show()):
            self.refresh()
            return
        if self.is_open() and (target != here or spot != self.place.spot):
            self.close_()
        self._pending_home = False
        self.place.screen_key = None                      # (so move_to goes even to the same screen: a new spot)
        self.place.move_to(target)
        self.settle()
        if self.place.placed and self.can_show():
            self.window.show()
        else:
            self.window.hide()                            # no spot on any screen there is now
        self.refresh()

    def _orb_drew(self, *_):
        if self.copies and not self._redraw_id:
            from gi.repository import GLib
            self._redraw_id = GLib.timeout_add(60, self._redraw)   # (at most ~16 times a second)
        return False

    def _redraw(self):
        self._redraw_id = 0
        for c in self.copies.values():
            if c.win.get_visible():
                c.redraw()
        return False

    def refresh(self):
        """A copy on each screen the orb has a spot on, but the one its window is on."""
        from gi.repository import Gdk, GtkLayerShell as LS
        try:
            keys = self.place.where()
        except Exception:
            keys = []
        for key in list(self.copies):
            if key not in keys:
                self.copies.pop(key).win.destroy()
            elif key == self.place.screen_key:
                c = self.copies[key]
                if key == self._ghost_key and c.win.get_visible():
                    c.set_ghost(True)                      # (where it was clicked: see-through, until left)
                else:
                    c.hide()
        if self._hidden():
            for c in self.copies.values():
                if not (c.ghost and c.win.get_visible()):
                    c.hide()
            return
        for key in keys:
            if key == self.place.screen_key:
                continue
            c = self.copies.get(key)
            if c is None:
                c = StandIn(self.window, self.draw, lambda e, key=key: self._clicked(e, key),
                            size=self.size, inner=self.inner, layer=LS.Layer.TOP)
                c.win.connect("delete-event", lambda *_, key=key: self._copy_closed(key))
                c.win.add_events(Gdk.EventMask.LEAVE_NOTIFY_MASK)
                c.win.connect("leave-notify-event", lambda w, e, c=c: self._left(c, e))
                self.copies[key] = c
            c.set_ghost(False)
            c.show(_SpotOn(self.place.orb, key))

    def _left(self, c, event):
        from gi.repository import Gdk
        if c.ghost and event.detail != Gdk.NotifyType.INFERIOR:
            c.hide()                                       # the pointer left it: the panel's own orb from here on
            c.set_ghost(False)
        return False

    def _copy_closed(self, key):
        """Its screen went away: drop that copy (refresh makes it again if the screen comes back)."""
        from gi.repository import GLib
        c = self.copies.pop(key, None)
        if c is not None:
            GLib.idle_add(lambda: (c.win.destroy(), False)[1])
        return True

    def _clicked(self, ev, key):
        if ev.button == 1:
            self._ghost_key = key
            self.open_on(key)

    def open_on(self, key):
        """Open the panel on that screen (already open there: close it)."""
        where = self.place.where()
        if not where:
            return                                         # no spot on any screen: nothing to open
        if self.is_open():
            here = self.place.screen_key == key
            self.close_()
            if here:
                self._ghost_key = None
                return
        if key not in where:
            key = self.place.home()
        self._pending_home = False
        if self.place.move_to(key):
            self.settle()
            self.refresh()
        self._ghost_key = None
        self.open_()

    def shortcut(self):
        """The keyboard shortcut: open on the screen the mouse is on (or close, if it's open there)."""
        mouse_screen(self._shortcut_on)

    def _shortcut_on(self, key):
        if key is None or key not in self.place.where():
            key = self.place.screen_key if self.is_open() else self.place.home()
        self.open_on(key)

    def closed(self):
        """The panel has closed: the window goes back home, and the copies show where it isn't. With the pointer
        still on the orb there, it waits until the pointer leaves: a copy put in its place under a pointer that
        hasn't moved wouldn't get the next click (KWin tells it the pointer is there only once it moves)."""
        if self.is_open():
            return                                         # (opened again meanwhile, maybe on another screen)
        if self._inside and self.place.screen_key != self.place.home() and not self._hidden():
            self._pending_home = True
            return
        self._go_home()

    def _go_home(self):
        self._pending_home = False
        if self.is_open():
            return
        if self.place.move_to(self.place.home()):
            self.settle()
            self.refresh()

    def _crossed(self, w, event, entered):
        from gi.repository import Gdk, GLib
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False                                   # (between its own parts)
        self._inside = entered
        if not entered and self._pending_home:
            GLib.idle_add(lambda: (self._go_home() if self._pending_home else None, False)[1])
        return False
