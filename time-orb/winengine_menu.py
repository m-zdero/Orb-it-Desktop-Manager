"""FlowOS's Windows Engine in the tray (its launcher, added to "Your apps"): whether it's running, and turning it
on and off, through FlowOS's own command (flow-winengine).

It has no plain "on": Windows starts when a Windows app is opened, and is saved to disk when none are. So turning
it on is opening one of your Windows apps; turning it off is "suspend" (saved, so the next app opens quickly;
"stop" would throw that away). With Windows apps open it asks first, then has them close themselves, save prompts
and all. If one stays open, Windows Engine is left on: nothing is ever forced."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

from gi.repository import Gio, GLib, Gtk, Pango

LAUNCHER = "flowengine-home.desktop"
CLOSE_WAIT_S = 90
BUSY = {"what": None}                  # "Turning off…" while it does


def tool():
    return shutil.which("flow-winengine") or next((p for p in ("/usr/local/bin/flow-winengine",) if os.access(p, os.X_OK)), None)


def is_engine(app):
    return app.get_id() == LAUNCHER and tool() is not None


# FlowOS's launcher asks its own desktop shell to open the page, which isn't there in Hyprland: nothing opens. The
# same page opens straight from FlowOS Settings. FlowOS writes the launcher again now and then (when it looks for new
# Windows apps), so it's watched, and put right each time.
OLD_EXEC = re.compile(r"(?m)^Exec=(?:/usr/local/bin/)?flow-winengine home\b.*$")
SETTINGS = "/usr/local/bin/flow-settings"
WATCH = {"mon": None, "id": 0, "times": []}


def launcher_path():
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(data, "applications", LAUNCHER)


def repair():
    """The launcher opens the page itself. True if it had to be put right."""
    path = launcher_path()
    try:
        if not os.access(SETTINGS, os.X_OK):
            return False
        with open(path) as f:
            text = f.read()
        fixed = OLD_EXEC.sub(f"Exec={SETTINGS} windows", text)
        if fixed == text:
            return False
        tmp = f"{path}.orbit-{os.getpid()}"
        with open(tmp, "w") as f:
            f.write(fixed)
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def _pointer(started=[False]):
    """With a Windows app open: winengine_pointer, for the resize arrows FlowOS's viewer leaves on the pointer. It ends by
    itself after the last one closes."""
    helper = os.path.join(os.path.dirname(os.path.realpath(__file__)), "winengine_pointer.py")

    def start():
        proc = started[0]
        if os.environ.get("DISPLAY") and (not proc or proc.poll() is not None):
            started[0] = subprocess.Popen([sys.executable, helper], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        import orb_desktop
        h = orb_desktop.hypr()
        if h is None:
            return
        h.listen(lambda ev, data: start() if ev == "openwindow" and
                 (data.split(",") + [""] * 3)[2].lower().startswith("flowengine") else None)
        if any(str(c.get("class") or "").lower().startswith("flowengine") for c in h.clients()):
            start()
    except Exception as e:
        print(f"pill: Windows apps' pointer: {e}", file=sys.stderr)


def watch():
    """Puts the launcher right now, and again whenever FlowOS writes it (it stops if the two would only go back and
    forth: more than 10 times in a minute)."""
    if WATCH["mon"] is not None or tool() is None:
        return

    def fix():
        WATCH["id"] = 0
        now = time.monotonic()
        WATCH["times"] = [t for t in WATCH["times"] if now - t < 60]
        if len(WATCH["times"]) < 10 and repair():
            WATCH["times"].append(now)
        return False

    def changed(_m, f, other, _ev):
        if LAUNCHER in {x.get_basename() for x in (f, other) if x} and not WATCH["id"]:
            WATCH["id"] = GLib.timeout_add(300, fix)
    repair()
    _pointer()
    try:
        WATCH["mon"] = Gio.File.new_for_path(os.path.dirname(launcher_path())).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None)
        WATCH["mon"].connect("changed", changed)
    except GLib.Error:
        pass


def _json(*args, timeout=10):
    try:
        r = subprocess.run([tool(), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        d = json.loads(r.stdout)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {}


def words(st):
    if BUSY["what"]:
        return BUSY["what"]
    state = str(st.get("state") or "")
    if not state:
        return "Windows Engine: can't tell"
    if state == "off":
        return "Windows Engine: off"
    n = int(st.get("windows") or 0)
    return (f"Windows Engine: {'on' if state in ('on', 'running', 'ready') else state}"
            + (f" · {n} window{'s' if n != 1 else ''} open" if n else ""))


def windows_apps():
    """Your Windows apps' launchers, as FlowOS makes them."""
    out = []
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    for path in glob.glob(os.path.join(data, "applications", "flowengine-*.desktop")):
        try:
            app = Gio.DesktopAppInfo.new_from_filename(path)
        except TypeError:
            continue
        if re.match(r"(?i)windows driver package\b", app.get_name() or ""):
            continue                                        # (a driver's installer, not an app)
        if app.should_show() and "flow-winengine run" in (app.get_commandline() or ""):
            out.append(app)
    return sorted(out, key=lambda a: a.get_name().lower())


def _tell(text):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Windows Engine", "-i", "computer", "Windows Engine", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _off(ask_apps):
    def work():
        try:
            if ask_apps:
                _json("close-for-exit", "--json", timeout=CLOSE_WAIT_S)
                end = time.time() + CLOSE_WAIT_S
                while True:
                    st = _json("status")
                    if st.get("windows") == 0:
                        break
                    if time.time() > end:
                        _tell("Still on: a Windows app is still open. Save and close it, then turn it off again.")
                        return
                    time.sleep(1)
            _json("suspend", timeout=180)
            st = _json("status")
            _tell("Off. Your next Windows app starts it again." if st.get("state") == "off" else
                  "It didn't turn off: see App support in FlowOS Settings.")
        finally:
            BUSY["what"] = None
    BUSY["what"] = "Windows Engine: turning off…"
    threading.Thread(target=work, daemon=True).start()


def turn_off():
    """Looks again first (an app may have opened since the menu did); asks if any window is open, or if it can't
    tell."""
    def look():
        st = _json("status")
        GLib.idle_add(decide, st)

    def decide(st):
        n = st.get("windows")
        if n == 0:
            _off(False)
            return False
        d = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.NONE,
                              text="Turn off Windows Engine?")
        d.format_secondary_text(
            ((f"{n} window{'s' if n != 1 else ''} of your Windows apps {'are' if n != 1 else 'is'} open. ")
             if n else "Windows apps may be open. ")
            + "Each app will be asked to close, and can ask you to save your work first.")
        d.add_button("Cancel", Gtk.ResponseType.CANCEL)
        d.add_button("Close apps and turn off", Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        d.set_position(Gtk.WindowPosition.CENTER)
        d.connect("response", lambda w, r: (w.destroy(), _off(True) if r == Gtk.ResponseType.OK else None))
        d.show()
        turn_off.dialog = d
        return False
    threading.Thread(target=look, daemon=True).start()


STATUS = {"at": 0.0, "st": {}, "thread": None}


def refresh():
    """Asks for the status in the background (the Time orb does while its panel is open), so the menu knows it as it
    opens: a menu can't grow once it's open, it would only cut its rows off."""
    t = STATUS["thread"]
    if tool() is None or (t is not None and t.is_alive()):
        return

    def look():
        st = _json("status")
        STATUS.update(st=st, at=time.monotonic())
    STATUS["thread"] = threading.Thread(target=look, daemon=True)
    STATUS["thread"].start()


def add_items(menu, style, opened):
    """Its part of the menu, at the top: the state as last heard (asked for now, briefly, if that's old)."""
    if time.monotonic() - STATUS["at"] > 8 or not STATUS["at"]:
        refresh()
        if STATUS["thread"] is not None:
            STATUS["thread"].join(1.5)
    st = STATUS["st"]
    head = Gtk.MenuItem(label=words(st))
    head.set_sensitive(False)
    menu.append(head)
    state, apps = str(st.get("state") or ""), windows_apps()
    if not BUSY["what"] and state == "off" and apps:
        on = Gtk.MenuItem(label="Turn on with")
        sub = style(Gtk.Menu())
        sub.set_reserve_toggle_size(False)
        for app in apps:
            mi = Gtk.MenuItem(label=app.get_name())
            short(mi)
            mi.connect("activate", lambda _m, a=app: opened(a))
            sub.append(mi)
        on.set_submenu(sub)
        menu.append(on)
    elif not BUSY["what"] and state not in ("", "off"):
        off = Gtk.MenuItem(label="Turn off")
        off.connect("activate", lambda *_: turn_off())
        menu.append(off)
    menu.append(Gtk.SeparatorMenuItem())


def short(item, chars=30):
    """A long name ends in "…" instead of widening the whole menu (the whole name: its tooltip)."""
    lb = item.get_child()
    lb.set_ellipsize(Pango.EllipsizeMode.END)
    lb.set_max_width_chars(chars)
    lb.set_width_chars(min(chars, len(lb.get_text())))
    if len(lb.get_text()) > chars:
        item.set_tooltip_text(lb.get_text())
