"""FlowOS's Windows Engine in the tray (its launcher, added to "Your apps"): whether it's running, and turning it
on and off, through FlowOS's own command (flow-winengine).

It has no plain "on": Windows starts when a Windows app is opened, and is saved to disk when none are. So turning
it on is opening one of your Windows apps; turning it off is "suspend" (saved, so the next app opens quickly;
"stop" would throw that away). With Windows apps open it asks first, then has them close themselves, save prompts
and all. If one stays open, Windows Engine is left on: nothing is ever forced."""
import glob
import json
import os
import shutil
import subprocess
import threading
import time

from gi.repository import Gio, GLib, Gtk

LAUNCHER = "flowengine-home.desktop"
CLOSE_WAIT_S = 90
BUSY = {"what": None}                  # "Turning off…" while it does


def tool():
    return shutil.which("flow-winengine") or next((p for p in ("/usr/local/bin/flow-winengine",) if os.access(p, os.X_OK)), None)


def is_engine(app):
    return app.get_id() == LAUNCHER and tool() is not None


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


def add_items(menu, style, opened):
    """Its part of the menu, at the top. The status is asked for in the background: the menu opens at once."""
    head = Gtk.MenuItem(label=BUSY["what"] or "Windows Engine: checking…")
    head.set_sensitive(False)
    on = Gtk.MenuItem(label="Turn on with")
    off = Gtk.MenuItem(label="Turn off")
    off.connect("activate", lambda *_: turn_off())
    sub, apps = style(Gtk.Menu()), windows_apps()
    for app in apps:
        mi = Gtk.MenuItem(label=app.get_name())
        mi.connect("activate", lambda _m, a=app: opened(a))
        sub.append(mi)
    on.set_submenu(sub)
    sub.show_all()
    for w in (head, on, off, Gtk.SeparatorMenuItem()):
        menu.append(w)
        w.show()
    for w in (on, off):
        w.set_no_show_all(True)
        w.hide()

    def look():
        st = _json("status")

        def show():
            head.set_label(words(st))
            if not BUSY["what"]:
                state = str(st.get("state") or "")
                on.set_visible(state == "off" and bool(apps))
                off.set_visible(state not in ("", "off"))
            menu.reposition()
            return False
        GLib.idle_add(show)
    threading.Thread(target=look, daemon=True).start()
