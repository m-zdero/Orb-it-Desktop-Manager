"""The Doctor's checks for Trajectory (the layout map), Launchpad (the split dock) and Mission Control (the
launcher). Each adds rows to a Report from the orbs command: rep.add(ok, what, note, fix=(what it does, fn)),
ok True / None (to look at) / False (a problem). Every row's name starts with its part ("Trajectory: …").

Nothing here is changed unless a fix is run (Run doctor), and a fix never deletes: a broken settings file is set
aside beside itself, not removed."""
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (HERE, os.path.join(C, "orbs", "common")):
    if _p not in sys.path:
        sys.path.append(_p)

import placement as PL                                 # noqa: E402

try:
    import launchpad_core as LC
except Exception:
    LC = None
try:
    import mission_core as MC
except Exception:
    MC = None

BASE_DOCK = "2.3.0"                                    # the Fancy Tasks NG the split dock's changes were made for
STATE = os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state")


def set_aside(path):
    """A broken settings file, moved beside itself (name.broken-DATE) so the defaults are used. Never deleted."""
    to = f"{path}.broken-{time.strftime('%Y%m%d-%H%M%S')}"
    os.replace(path, to)
    return to


def _json_ok(path):
    """None if the file isn't there, True if it reads, else the error."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as f:
            json.load(f)
        return True
    except (OSError, ValueError) as e:
        return str(e).split(":")[0]


def _screens():
    if "gi.repository.Gtk" not in sys.modules:
        return []                                      # (from the orbs command: no display to ask; Orb-it asks)
    try:
        return PL.screens()
    except Exception:
        return []


# ================================================================== Trajectory
def check_trajectory(rep):
    W = "Trajectory: "
    ok = _json_ok(PL.PATH)
    if ok is None:
        rep.add(True, W + "layout file", "none yet: the orbs use the default layout")
    elif ok is True:
        rep.add(True, W + "layout file", PL.PATH.replace(HOME, "~"))
    else:
        rep.add(False, W + "layout file", f"isn't readable ({ok}): the orbs are using the default layout",
                fix=("set the broken Trajectory layout file aside (the default layout is used)",
                     lambda: set_aside(PL.PATH)))
        return
    d = PL.load()
    found = _screens()

    # the orbs on the map
    if d["mode"] == "same":
        lays = {"": d["same"]}
    else:
        lays = {s["key"]: PL.layout(d, s["key"]) for s in found} or dict(d["screens"])
    names = {s["key"]: s["name"] for s in found}
    for key, lay in lays.items():
        where = f" ({names.get(key, key)})" if key else ""
        every = PL.PLACEABLE + (PL.DOCK,)               # the five orbs, Mission Control and Launchpad
        missing = [PL.NAMES.get(o, "Launchpad") for o in every if o not in lay.values()]
        if d["mode"] == "each" and not any(o in lay.values() for o in PL.ORBS):
            rep.add(None, W + "placed" + where, "no orbs on this screen's layout, so none show there "
                    "(Trajectory → Layout)")
        elif missing:
            rep.add(True, W + "placed" + where, f"{len(every) - len(missing)} of {len(every)}; not on the map: "
                    + ", ".join(missing))
        else:
            rep.add(True, W + "placed" + where, f"all {len(every)} on the map")

    # the centre spot: any orb or Mission Control, never Launchpad
    for key, lay in lays.items():
        here = lay.get(PL.CENTRE)
        where = f" ({names.get(key, key)})" if key else ""
        if here is None:
            rep.add(True, W + "centre" + where, "empty")
        elif here == PL.DOCK or not PL.centre_ok(here):
            def clear(key=key):
                dd = PL.load()
                PL.save(PL.put(dd, key or PL.main_key(), PL.CENTRE, None))
            rep.add(False, W + "centre" + where,
                    f"{'Launchpad' if here == PL.DOCK else PL.NAMES.get(here, here)} is in the centre, where it "
                    "can't go", fix=("take it out of the centre spot on the Trajectory map", clear))
        else:
            rep.add(True, W + "centre" + where, PL.NAMES.get(here, here))

    # kept layouts, and the ones chosen for when screens change
    fav_ok = _json_ok(PL.FAV_PATH)
    if fav_ok not in (None, True):
        rep.add(False, W + "kept layouts", f"isn't readable ({fav_ok}): only the built-in one shows",
                fix=("set the broken kept-layouts file aside", lambda: set_aside(PL.FAV_PATH)))
    else:
        favs = {e["name"] for e in PL.favourites()}
        gone = [(n, nm) for n, lst in (d.get("setups") or {}).items() for nm in lst if nm and nm not in favs]
        if gone:
            def forget():
                dd = PL.load()
                dd["setups"] = {n: [nm if nm in favs else None for nm in lst] for n, lst in dd["setups"].items()}
                PL.save(dd)
            rep.add(None, W + "when screens change",
                    "; ".join(f"“{nm}” for {n} screen{'s' if n != '1' else ''}" for n, nm in gone)
                    + " is no longer a kept layout, so nothing changes then",
                    fix=("forget the missing layouts under When screens change", forget))
        else:
            rep.add(True, W + "kept layouts", f"{len(favs)} kept")

    if d["mode"] == "each" and found:
        bare = [s["name"] for s in found if s["key"] not in d["screens"]]
        if bare:
            rep.add(None, W + "screens", "no layout of its own yet: " + ", ".join(bare) +
                    " (Trajectory → Layout, or Every screen the same)")


# ================================================================== Launchpad
def check_launchpad_hyprland(rep):
    """On Hyprland the dock is nwg-dock-hyprland, started where the Trajectory map has the dock."""
    import shutil
    import subprocess
    W = "Launchpad: "
    sys.path.insert(0, os.path.join(C, "hyprland"))
    try:
        import dock as D
    except Exception:
        rep.add(None, W + "dock", "Orb-it's Hyprland dock part couldn't be loaded")
        return
    spot, _s = D.spot()
    try:
        on = HS.settings().get("dock", True)
    except Exception:
        on = True
    if not on:
        rep.add(True, W + "dock", "off (Orb-it, Hyprland page)")
    elif not shutil.which("nwg-dock-hyprland"):
        rep.add(None, W + "dock", "nwg-dock-hyprland isn't installed (sudo pacman -S nwg-dock-hyprland)")
    elif not spot:
        rep.add(True, W + "dock", "not on the Trajectory map, so it doesn't run")
    elif D.pids():
        rep.add(True, W + "running", "nwg-dock-hyprland, " + PL.DOCK_NAMES.get(spot, spot))
    else:
        rep.add(False, W + "running", "the dock isn't running",
                fix=("start it", lambda: subprocess.run([sys.executable, os.path.join(C, "hyprland", "dock.py"), "start"],
                                                     capture_output=True, timeout=20)))
    check_bars_hyprland(rep)


def check_bars_hyprland(rep):
    """Another bar on screen along with Orb-it's (they overlap): offered to be turned off."""
    W = "Bars: "
    try:
        st = HS.settings()
        if not st.get("bar", True):
            rep.add(True, W + "Orb-it's bar", "off (the orbs sit below your own bar)")
            return
        found = HS.other_bars()
    except Exception as e:
        rep.add(None, W + "check", f"couldn't ask Hyprland ({e})")
        return
    if not found:
        rep.add(True, W + "Orb-it's bar", "the only bar on screen")
    for b in found:
        if b["can_hide"]:
            rep.add(False, W + b["label"], "on screen along with Orb-it's bar",
                    fix=(f"turn {b['label']} off while Orb-it's bar is on (hidden again at each login)",
                         lambda key=b["key"]: HS.set_hidden(key, True)))
        else:
            rep.add(None, W + b["label"], "on screen along with Orb-it's bar: turn it off in its own settings, "
                    "or Orb-it's bar off (Orb-it, Hyprland page)")


def check_launchpad(rep):
    W = "Launchpad: "
    try:
        import orb_desktop
        if orb_desktop.is_hyprland():
            import hypr_setup
            global HS
            HS = hypr_setup
            return check_launchpad_hyprland(rep)
    except ImportError:
        pass
    if LC is None:
        rep.add(None, W + "checks", "Orb-it's Launchpad part couldn't be loaded")
        return
    v, has_rules = LC.dock_version()
    if v is None:
        rep.add(False, W + "running", "the split dock isn't set up")
        rep.add(None, W + "Fancy Tasks NG", "isn't set up as the split dock (Launchpad → Repair, once Fancy Tasks NG "
                f"{BASE_DOCK} is installed from Get New Widgets)")
        return
    ui = os.path.join(LC.DOCK_DIR, "contents", "ui")

    def has(fname, text):
        try:
            with open(os.path.join(ui, fname), encoding="utf-8") as f:
                return text in f.read()
        except OSError:
            return False
    repair = ("repair the split dock (Plasma's panel restarts; your pinned apps stay)", lambda: _need(LC.repair_dock()))
    if not (v == BASE_DOCK or v.startswith(BASE_DOCK + "-") or v.startswith(BASE_DOCK + "+")):
        rep.add(None, W + "Fancy Tasks NG", f"{v}: the split dock's changes were made for {BASE_DOCK}")
    elif not has_rules or not has("main.qml", "splitPos"):
        rep.add(False, W + "Fancy Tasks NG", f"{v}, without the split dock's changes", fix=repair)
    elif not has("main.qml", "tasks.config.reverseMode") or not has("Task.qml", "function _arrow("):
        rep.add(False, W + "Fancy Tasks NG", f"{v}, with an older copy of the split dock (arrow keys go the wrong "
                "way on a side edge)", fix=repair)
    else:
        rep.add(True, W + "Fancy Tasks NG", f"{v}, the split dock with its layout rules")

    info = PL.dock_panel()
    if info is None:
        rep.add(False, W + "running", "no panel with the split dock found, or Plasma didn't answer")
        rep.add(None, W + "panel", "no panel with the split dock found, or Plasma didn't answer")
        return
    rep.add(True, W + "running")
    rep.add(True, W + "starts at login", "with Plasma: it's a panel")
    try:
        sc = LC.dock_shortcut()
    except Exception:
        sc = None
    if sc and sc.get("shortcut"):
        rep.add(True, W + "shortcut", sc["shortcut"])
    elif sc is not None:
        rep.add(None, W + "shortcut", "none set (click the shortcut at the top of Launchpad)")
    hid = None
    try:
        hid = LC.dock_hiding()
    except Exception:
        pass
    how = "" if hid is None else (" · always on screen" if hid["always"] else
                                  " · " + LC.HIDING_NAMES.get(hid["mode"], "hides"))
    rep.add(True, W + "panel", f"on the {PL.DOCK_NAMES.get(info['spot'], info['spot'] or 'screen')}{how}")

    # the map and the panel agree (moving it in Plasma itself, or Plasma putting it back, can part them)
    d = PL.load()
    found = _screens()
    key = PL.dock_screen(info, found) or PL.main_key()
    lay = PL.layout(d, key)
    on_map = PL.dock_spot(lay)
    if on_map == info["spot"]:
        rep.add(True, W + "on the Trajectory map", PL.DOCK_NAMES.get(on_map, on_map))
        return
    in_way = [PL.NAMES.get(lay[c], lay[c]) for c in PL.dock_cover(info["spot"]) if lay.get(c) in PL.PLACEABLE]

    def follow():
        dd = PL.load()
        PL.save(PL.put(dd, key, info["spot"], PL.DOCK))
    where = PL.DOCK_NAMES.get(info["spot"], info["spot"])
    note = (f"the map has it on the {PL.DOCK_NAMES.get(on_map, on_map)}, the panel is on the {where}" if on_map
            else f"not on the map; the panel is on the {where}")
    rep.add(None, W + "on the Trajectory map",
            note + (f" ({', '.join(in_way)} move to the spots it leaves)" if in_way and on_map else ""),
            fix=(f"show Launchpad on the Trajectory map where the panel is ({where})", follow)
            if (on_map or not in_way) else None)


def _need(res):
    """A fix that reports (ok, message): an error when it didn't work."""
    ok, out = res
    if not ok:
        raise RuntimeError((out or "it didn't work").strip().splitlines()[-1][:200])


# ================================================================== Mission Control
def _ulauncher_version():
    for pat in ("/usr/lib/python3*/site-packages/ulauncher-*-info", "/usr/lib64/python3*/site-packages/ulauncher-*-info",
                "/usr/lib/python3/dist-packages/ulauncher-*-info"):
        for p in glob.glob(pat):
            v = os.path.basename(p)[len("ulauncher-"):].split("-")[0].split(".dist")[0].split(".egg")[0]
            if v:
                return v
    return "" if (shutil.which("ulauncher") or os.path.exists("/usr/bin/ulauncher")) else None


def _layer_shell_ok():
    """True / False: whether the Python the launcher runs on (/usr/bin/python3) has gtk-layer-shell; None: can't
    tell (that Python has no GTK at all, so the launcher couldn't run there either)."""
    code = ("import gi\ntry:\n    gi.require_version(\"GtkLayerShell\", \"0.1\")\n"
            "    from gi.repository import GtkLayerShell\n    print(\"yes\")\nexcept Exception:\n    print(\"no\")\n")
    try:
        r = subprocess.run(["/usr/bin/python3", "-c", code], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return True if out == "yes" else False if out == "no" else None


def check_mission(rep):
    W = "Mission Control: "
    zl = os.path.join(C, "mission-control")
    if not os.path.isfile(os.path.join(zl, "mission-control")):
        rep.add(False, W + "files", f"{zl} is missing (restore a launcher backup)")
        return
    uv = _ulauncher_version()
    if uv is None:
        rep.add(False, W + "Ulauncher", "isn't installed: the launcher window comes from it (sudo dnf install "
                "ulauncher)")
    elif uv and not uv.startswith("5."):
        rep.add(None, W + "Ulauncher", f"{uv}: the launcher's changes were made for Ulauncher 5, so some may not "
                "take")
    else:
        rep.add(True, W + "Ulauncher", uv or "installed")

    bind = os.path.join(HOME, ".local", "bin")
    wrong = []
    for b in ("mission-control", "ulauncher-clean", "open-dashboard", "backup-launcher", "mission_control_math.py"):
        src = os.path.join(zl, b)
        dst = os.path.join(bind, b)
        if os.path.exists(src) and os.path.realpath(dst) != os.path.realpath(src):
            wrong.append(b)

    def relink():
        os.makedirs(bind, exist_ok=True)
        for b in wrong:
            dst = os.path.join(bind, b)
            if os.path.lexists(dst) and not os.path.islink(dst):
                set_aside(dst)                            # (a copy that isn't a link: kept beside, not deleted)
            elif os.path.islink(dst):
                os.remove(dst)                            # (only the link itself)
            os.symlink(os.path.join(zl, b), dst)
    if wrong:
        rep.add(False, W + "commands", "~/.local/bin doesn't point at the launcher's files for: " + ", ".join(wrong),
                fix=("link the launcher's commands in ~/.local/bin to " + zl.replace(HOME, "~"), relink))
    else:
        rep.add(True, W + "commands", "~/.local/bin → " + zl.replace(HOME, "~"))

    run = MC.running() if MC else None
    try:
        off = not PL.mission_on_map()
    except Exception:
        off = False
    if run:
        rep.add(True, W + "running")
    elif off:
        rep.add(True, W + "running", "off · not on the Trajectory map, so it doesn't run (put it there and it starts)")
    elif run is False:
        rep.add(False, W + "running", "the launcher isn't running, so its shortcut does nothing",
                fix=("start the launcher", lambda: _need(MC.restart())))

    auto = [f for f in glob.glob(os.path.join(HOME, ".config", "autostart", "*.desktop"))
            if "ulauncher-clean" in _read(f) and "Hidden=true" not in _read(f)]
    if auto:
        rep.add(True, W + "starts at login")
    else:
        def add_auto():
            os.makedirs(os.path.join(HOME, ".config", "autostart"), exist_ok=True)
            path = os.path.join(HOME, ".config", "autostart", "ulauncher.desktop")
            if os.path.exists(path):
                set_aside(path)
            with open(path, "w") as f:
                f.write("[Desktop Entry]\nName=Ulauncher\nComment=Application launcher for Linux\n"
                        f"Exec={os.path.join(bind, 'ulauncher-clean')} --hide-window\nIcon=ulauncher\n"
                        "Terminal=false\nType=Application\nCategories=Utility;\nX-GNOME-Autostart-enabled=true\n")
        rep.add(False, W + "starts at login", "no autostart entry starts the launcher",
                fix=("add the launcher to autostart", add_auto))

    keys = MC.shortcut() if MC else None
    if keys:
        rep.add(True, W + "shortcut", keys)
    elif keys == "":
        rep.add(None, W + "shortcut", "none set, so only clicking its orb opens it (click the shortcut at the top of "
                "Mission Control)")
    else:
        rep.add(None, W + "shortcut", "KDE couldn't say which keys open it")

    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "mission-control", "config.json")
    ok = _json_ok(cfg)
    if ok not in (None, True):
        rep.add(False, W + "settings", f"isn't readable ({ok}): the launcher uses its defaults",
                fix=("set the broken launcher settings file aside (defaults are used)", lambda: set_aside(cfg)))
    else:
        rep.add(True, W + "settings", "defaults" if ok is None else cfg.replace(HOME, "~"))

    # where it opens: its spot on the map, placed by layer-shell (else an ordinary window)
    spot = None
    try:
        spot = PL.spot_of(PL.MISSION)
    except Exception:
        pass
    where = ("the centre" if spot == PL.CENTRE else f"the {PL.SPOT_NAMES.get(spot, spot)}") if spot else \
        "the top middle (not on the Trajectory map)"
    ls = _layer_shell_ok()
    if ls is False:
        rep.add(None, W + "where it opens", f"{where} is ignored: gtk-layer-shell's Python part isn't there, so it "
                "opens as an ordinary window (sudo dnf install gtk-layer-shell)")
    else:
        last = _last_line(os.path.join(STATE, "mission-control", "place.log"))
        if "failed" in last:
            rep.add(None, W + "where it opens", f"{where}, but placing it last failed ({last.split(' ', 2)[-1]}); "
                    "Restart, at the top of Mission Control")
        else:
            rep.add(True, W + "where it opens", where)

    if MC:
        bs = MC.backups()
        if bs:
            age = (time.time() - os.path.getmtime(bs[0])) / 86400
            rep.add(True if age < 30 else None, W + "backup",
                    ("today" if age < 1 else f"{age:.0f} days ago") + f" ({len(bs)} kept)")
        else:
            rep.add(None, W + "backup", "none yet", fix=("back up the launcher", lambda: _need(MC.backup())))


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _last_line(path):
    lines = _read(path).strip().splitlines()
    return lines[-1] if lines else ""


def check_all(rep):
    for fn in (check_trajectory, check_launchpad, check_mission):
        try:
            fn(rep)
        except Exception as e:
            part = {check_trajectory: "Trajectory", check_launchpad: "Launchpad", check_mission: "Mission Control"}[fn]
            rep.add(None, f"{part}: checks", f"couldn't finish ({type(e).__name__}: {e})")
