import glob, json, os, re, shutil, subprocess, threading
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GdkPixbuf, Gio, GLib
from sysmenu_helper import (popup_volume_menu, popup_brightness_menu, popup_display_menu,
                            popup_bluetooth_menu, popup_wifi_menu, apply_display_mode,
                            QDBUS, DISPLAY_MODE_FILE)

GLYPH_FILES = [
    os.path.expanduser("~/.local/share/lines-icons/glyphs.json"),   # installed by lines-icons
    "/customizations/lines-icons/share/glyphs.json",
]
_GLYPHS = None
_PIXBUF_CACHE = {}
_LUCIDE_MAP = {
    "audio-volume-muted": "volume-x",
    "audio-volume-medium": "volume-1",
    "audio-volume-high": "volume-2",
    "brightness-high": "sun",
    "display-brightness": "sun",
    "weather-clear": "sun",
    "video-display": "monitor",
    "computer": "monitor",
    "network-bluetooth": "bluetooth",
    "bluetooth-active": "bluetooth",
    "network-wireless-signal-excellent": "wifi",
    "network-wireless": "wifi",
    "network-wireless-disconnected": "wifi-off",
    "network-wireless-off": "wifi-off",
    "media-skip-backward": "skip-back",
    "media-skip-forward": "skip-forward",
    "media-playback-start": "play",
    "media-playback-pause": "pause",
    "battery-empty": "battery-warning",
    "battery-caution": "battery-low",
    "battery-low": "battery-low",          # 25-49 %: one bar
    "battery-good": "battery-medium",      # 50-79 %: two bars
    "battery-full": "battery-full",
    "battery-full-charged": "battery-charging",
}

PM = "org.kde.Solid.PowerManagement"
BRI_PATH = "/org/kde/Solid/PowerManagement/Actions/BrightnessControl"
KBD_PATH = "/org/kde/Solid/PowerManagement/Actions/KeyboardBrightnessControl"


def _load_glyphs():
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS = {}
        for p in GLYPH_FILES:
            try:
                _GLYPHS = json.load(open(p))
                break
            except Exception:
                continue
    return _GLYPHS


def _ink(c):
    try:
        import theme as TH
        return TH.ink(c)
    except Exception:
        return c


def _light():
    try:
        import theme as TH
        return TH.LIGHT
    except Exception:
        return False


def _render_lucide_glyph(glyph_name, color="#e6eef3", size=16):
    color = _ink(color)                                  # the theme's colour (and light mode's)
    key = (glyph_name, color, size)
    if key in _PIXBUF_CACHE:
        return _PIXBUF_CACHE[key]
    body = _load_glyphs().get(glyph_name)
    if not body:
        return None
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    try:
        loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
        loader.set_size(size, size)
        loader.write(svg.encode("utf-8"))
        loader.close()
        pb = loader.get_pixbuf()
    except Exception:
        pb = None
    _PIXBUF_CACHE[key] = pb
    return pb


_BREEZE = None


def _svg_icon(names, color="#e6eef3", size=16):
    global _BREEZE
    if isinstance(names, str):
        names = [names]
    for base in names:
        gname = "battery-charging" if (base.startswith("battery-") and base.endswith("-charging")) else _LUCIDE_MAP.get(base, base)
        pb = _render_lucide_glyph(gname, color, size)
        if pb is not None:
            return Gtk.Image.new_from_pixbuf(pb)
    if _BREEZE is None:
        _BREEZE = Gtk.IconTheme.new()
        _BREEZE.set_custom_theme("breeze" if _light() else "breeze-dark")
    for th in (_BREEZE, Gtk.IconTheme.get_default()):
        for base in names:
            for name in (base, f"{base}-symbolic"):
                if th.has_icon(name):
                    try:
                        return Gtk.Image.new_from_pixbuf(th.load_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE))
                    except Exception:
                        pass
    return Gtk.Label(label=names[0][:2])


# ------------------------------------------------------------------ async helpers
def run_async(argv, callback):
    """Run argv without blocking the UI; callback(stdout_text or None)."""
    if not argv or not shutil.which(argv[0]):
        callback(None)
        return
    try:
        proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        callback(None)
        return

    def done(p, res):
        try:
            ok, out, _ = p.communicate_utf8_finish(res)
            callback(out if ok and p.get_successful() else None)
        except GLib.Error:
            callback(None)
    proc.communicate_utf8_async(None, None, done)


def spawn(argv):
    """Fire and forget."""
    if argv and shutil.which(argv[0]):
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _parse_vol(out):
    if not out:
        return None, None
    m = re.search(r"([0-9]+[.,][0-9]+|[0-9]+)", out)
    if not m:
        return None, None
    return min(100, max(0, int(round(float(m.group(1).replace(",", ".")) * 100)))), ("MUTED" in out.upper())


def _pactl_to_wpctl(out):
    m = re.search(r"(\d+)%", out or "")
    return f"Volume: {int(m.group(1)) / 100}" if m else None


# ------------------------------------------------------------------ actions (used by menus too)


def _set_vol(val):
    v = max(0, min(100, int(round(val))))
    if shutil.which("wpctl"):
        spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v}%"])
    else:
        spawn(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{v}%"])


def _toggle_mute():
    # Plasma's own mute shortcut first, so the on-screen display still appears
    if QDBUS:
        try:
            subprocess.run([QDBUS, "org.kde.kglobalaccel", "/component/kmix", "invokeShortcut", "mute"],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
            return
        except Exception:
            pass
    if shutil.which("wpctl"):
        subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
    elif shutil.which("pactl"):
        subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)


_BRI_MAX = {"screen": None, "kbd": None}
# Outside Plasma (Hyprland) there's no PowerDevil to ask: brightnessctl does it instead, when it's installed
BCTL = shutil.which("brightnessctl") if (os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
                                         or not os.environ.get("KDE_FULL_SESSION")) else None
KBD_DEV = "*::kbd_backlight"


def _bctl(dev=None):
    """(current, max) from brightnessctl, or None."""
    try:
        out = subprocess.check_output([BCTL, "-m"] + (["-d", dev] if dev else []) + ["info"], text=True,
                                      timeout=1, stderr=subprocess.DEVNULL).strip().splitlines()[0].split(",")
        return int(out[2]), int(out[4])
    except Exception:
        return None


def _qdbus_int(path, method):
    if BCTL and not _solid():
        got = _bctl(KBD_DEV if path == KBD_PATH else None)
        if not got:
            return None
        return got[1] if method.endswith("Max") else got[0]
    if not QDBUS:
        return None
    try:
        return int(subprocess.check_output([QDBUS, PM, path, method], text=True, timeout=1).strip())
    except Exception:
        return None


_SOLID = []


def _solid():
    """Plasma's power service answers (it does under KDE, not under Hyprland)."""
    if not _SOLID:
        ok = False
        if QDBUS:
            try:
                ok = subprocess.run([QDBUS, PM, BRI_PATH, "brightnessMax"], capture_output=True,
                                    timeout=1).returncode == 0
            except Exception:
                ok = False
        _SOLID.append(ok)
    return _SOLID[0]


def _set_bri(val):
    v = max(5, min(100, int(round(val))))
    if BCTL and not _solid():
        spawn([BCTL, "-q", "set", f"{v}%"])
        return
    if _BRI_MAX["screen"] is None:
        _BRI_MAX["screen"] = _qdbus_int(BRI_PATH, "brightnessMax")
    mx = _BRI_MAX["screen"]
    if mx:
        spawn([QDBUS, PM, BRI_PATH, "setBrightness", str(int(round(mx * v / 100)))])


def _set_kbd_pct(pct):
    if BCTL and not _solid():
        spawn([BCTL, "-q", "-d", KBD_DEV, "set", f"{int(pct)}%"])
        return
    if _BRI_MAX["kbd"] is None:
        _BRI_MAX["kbd"] = _qdbus_int(KBD_PATH, "keyboardBrightnessMax")
    mx = _BRI_MAX["kbd"]
    if mx:
        spawn([QDBUS, PM, KBD_PATH, "setKeyboardBrightness", str(int(round(mx * pct / 100)))])


def _cycle_kbd_bri():
    levels = [0, 33, 66, 100]
    cur = _qdbus_int(KBD_PATH, "keyboardBrightness")
    if _BRI_MAX["kbd"] is None:
        _BRI_MAX["kbd"] = _qdbus_int(KBD_PATH, "keyboardBrightnessMax")
    mx = _BRI_MAX["kbd"]
    if cur is None or not mx:
        return
    pct = int(round(cur / mx * 100))
    _set_kbd_pct(next((l for l in levels if l > pct + 5), 0))


def _open_kcm(mod):
    try:                                          # outside KDE: the app that does the same job (pavucontrol…)
        import orb_desktop
        argv = orb_desktop.settings_cmd(mod)
    except ImportError:
        argv = None
    if argv is None:
        cmd = "kcmshell6" if shutil.which("kcmshell6") else "systemsettings"
        if not shutil.which(cmd):
            if shutil.which("notify-send"):
                subprocess.Popen(["notify-send", "-a", "Time orb", "No settings app for this here",
                                  "Install pavucontrol, nm-connection-editor, blueman or nwg-displays"])
            return
        argv = [cmd, mod] if "kcmshell" in cmd else [cmd]
    subprocess.Popen(argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _bt_on():
    try:
        return "Powered: yes" in subprocess.check_output(["bluetoothctl", "show"], text=True, timeout=2)
    except Exception:
        return False


def _toggle_bt():
    subprocess.run(["bluetoothctl", "power", "off" if _bt_on() else "on"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


def _wifi_on():
    try:
        return subprocess.check_output(["nmcli", "radio", "wifi"], text=True, timeout=2).strip() == "enabled"
    except Exception:
        return False


def _toggle_wifi():
    subprocess.run(["nmcli", "radio", "wifi", "off" if _wifi_on() else "on"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)


# ------------------------------------------------------------------ airplane mode
AIRPLANE_SAVE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                             "time-orb-airplane.json")


def _airplane_on():
    """On when every wireless radio (Wi-Fi, Bluetooth, mobile) is switched off in software."""
    states = []
    for d in glob.glob("/sys/class/rfkill/rfkill*"):
        try:
            states.append(open(os.path.join(d, "soft")).read().strip() == "1")
        except OSError:
            pass
    return bool(states) and all(states)


def _quiet(argv, timeout=4):
    try:
        subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
    except Exception:
        pass


def _toggle_airplane(done=None):
    """Turn every radio off, or back on to how Wi-Fi and Bluetooth were before.
    Runs in the background so the pill doesn't freeze; calls done() on the GTK thread after."""
    def work():
        if not _airplane_on():
            try:
                with open(AIRPLANE_SAVE, "w") as f:
                    json.dump({"wifi": _wifi_on(), "bt": _bt_on()}, f)
            except OSError:
                pass
            if shutil.which("rfkill"):
                _quiet(["rfkill", "block", "all"])
            else:
                _quiet(["nmcli", "radio", "all", "off"])
                _quiet(["bluetoothctl", "power", "off"])
        else:
            try:
                saved = json.load(open(AIRPLANE_SAVE))
            except Exception:
                saved = {"wifi": True, "bt": True}
            if shutil.which("rfkill"):
                _quiet(["rfkill", "unblock", "all"])
            _quiet(["nmcli", "radio", "wifi", "on" if saved.get("wifi", True) else "off"])
            _quiet(["nmcli", "radio", "wwan", "on"])
            # Bluetooth needs a moment after being unblocked before it can be powered on
            for _ in range(10):
                if subprocess.run(["bluetoothctl", "show"], capture_output=True, text=True,
                                  timeout=2).returncode == 0:
                    break
                threading.Event().wait(0.3)
            _quiet(["bluetoothctl", "power", "on" if saved.get("bt", True) else "off"])
        if done:
            GLib.idle_add(lambda: (done(), False)[1])
    threading.Thread(target=work, daemon=True).start()


def _cycle_display():
    try:
        mode = (int(open(DISPLAY_MODE_FILE).read().strip()) + 1) % 5
    except Exception:
        mode = 0
    apply_display_mode(mode, _open_kcm)


# ------------------------------------------------------------------ widget
def build_controls_box():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_name("controls-box")
    state = {"busy": set(), "refresh_pending": 0}

    def attach_slider(scale, setter, name):
        """While the user is touching the slider, refreshes don't fight it.
        Scroll/keyboard use releases the guard 0.8 s after the last change."""
        timers = {"release": 0, "send": 0}
        latest = {"v": None}

        def release_later():
            if timers["release"]:
                GLib.source_remove(timers["release"])
            def _rel():
                timers["release"] = 0
                state["busy"].discard(name)
                return False
            timers["release"] = GLib.timeout_add(800, _rel)

        def send_soon(v):          # at most one setter call every 80 ms while dragging
            latest["v"] = v
            if not timers["send"]:
                def _send():
                    timers["send"] = 0
                    setter(latest["v"])
                    return False
                timers["send"] = GLib.timeout_add(80, _send)

        def on_press(*_):
            state["busy"].add(name)
            return False

        def on_release(*_):
            setter(scale.get_value())
            release_later()
            return False

        def on_other(*_):
            state["busy"].add(name)
            release_later()
            return False

        scale.connect("button-press-event", on_press)
        scale.connect("button-release-event", on_release)
        scale.connect("scroll-event", on_other)
        scale.connect("key-press-event", on_other)
        scale.connect("value-changed", lambda w: send_soon(w.get_value()) if name in state["busy"] else None)

    v_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    v_btn = Gtk.Button(); v_btn.set_always_show_image(True); v_btn.set_name("ctrl-icon-btn"); v_btn.set_relief(Gtk.ReliefStyle.NONE)
    v_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
    v_scale.set_draw_value(False); v_scale.set_hexpand(True); v_scale.set_name("ctrl-slider")
    attach_slider(v_scale, _set_vol, "vol")
    v_btn.connect("button-press-event", lambda w, ev: (popup_volume_menu(ev, _toggle_mute, refresh, _open_kcm), True)[1] if ev.button == 3 else ((_toggle_mute(), refresh(), True)[2] if ev.button == 1 else False))
    v_row.pack_start(v_btn, False, False, 0); v_row.pack_start(v_scale, True, True, 0)

    b_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    b_lbl = Gtk.Button(); b_lbl.set_always_show_image(True); b_lbl.set_name("ctrl-icon-btn"); b_lbl.set_relief(Gtk.ReliefStyle.NONE)
    b_lbl.set_image(_svg_icon(["brightness-high", "display-brightness", "weather-clear"], "#e6eef3", 18))
    b_lbl.connect("button-press-event", lambda w, ev: (popup_brightness_menu(ev, _set_bri, _set_kbd_pct, refresh, _open_kcm), True)[1] if ev.button == 3 else ((_cycle_kbd_bri(), True)[1] if ev.button == 1 else False))
    b_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 2)
    b_scale.set_draw_value(False); b_scale.set_hexpand(True); b_scale.set_name("ctrl-slider")
    attach_slider(b_scale, _set_bri, "bri")
    b_row.pack_start(b_lbl, False, False, 0); b_row.pack_start(b_scale, True, True, 0)

    q_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6); q_row.set_homogeneous(True)

    def make_qbtn(on_left, on_right):
        btn = Gtk.Button(); btn.set_always_show_image(True); btn.set_name("quick-btn"); btn.set_focus_on_click(False)
        btn.connect("button-press-event", lambda w, ev: (on_right(ev), True)[1] if ev.button == 3 else ((on_left(), refresh(), True)[2] if ev.button == 1 else False))
        q_row.pack_start(btn, True, True, 0)
        return btn

    disp_btn = make_qbtn(_cycle_display, lambda ev: popup_display_menu(ev, _open_kcm))
    disp_btn.set_image(_svg_icon(["video-display", "computer"], "#e6eef3", 16))
    bt_btn = make_qbtn(_toggle_bt, lambda ev: popup_bluetooth_menu(ev, _toggle_bt, refresh, _open_kcm))
    wifi_btn = make_qbtn(_toggle_wifi, lambda ev: popup_wifi_menu(ev, _toggle_wifi, refresh, _open_kcm))
    # airplane mode: all radios off / back on. Right-click opens the network settings.
    plane_btn = make_qbtn(lambda: _toggle_airplane(lambda: (refresh(), GLib.timeout_add(1500, lambda: (refresh(), False)[1]))),
                          lambda ev: _open_kcm("kcm_networkmanagement"))
    plane_btn.set_tooltip_text("Airplane mode")
    for r in (v_row, b_row, q_row):
        box.pack_start(r, False, False, 0)

    last = {}

    def set_if_changed(key, value, apply):
        if last.get(key) != value:
            last[key] = value
            apply(value)

    def on_vol(out):
        state["refresh_pending"] -= 1
        vol, muted = _parse_vol(out)
        if vol is None or "vol" in state["busy"]:
            return
        icon = "audio-volume-muted" if (muted or vol == 0) else ("audio-volume-medium" if vol < 50 else "audio-volume-high")
        set_if_changed("vol_icon", icon, lambda i: v_btn.set_image(_svg_icon([i, "audio-volume-high"], "#e6eef3", 16)))
        v_scale.set_value(vol)

    def on_bri(out):
        state["refresh_pending"] -= 1
        if not out or "bri" in state["busy"]:
            return
        try:
            cur = int(out.strip())
        except ValueError:
            return
        if _BRI_MAX["screen"] is None:
            _BRI_MAX["screen"] = _qdbus_int(BRI_PATH, "brightnessMax")
        if _BRI_MAX["screen"]:
            b_scale.set_value(round(cur / _BRI_MAX["screen"] * 100))

    def on_bt(out):
        state["refresh_pending"] -= 1
        on = bool(out) and "Powered: yes" in out
        def apply(v):
            bt_btn.set_image(_svg_icon(["network-bluetooth", "bluetooth-active"], "#8ec5fc" if v else "#e6eef3", 16))
            (bt_btn.get_style_context().add_class if v else bt_btn.get_style_context().remove_class)("active")
        set_if_changed("bt", on, apply)

    def on_wifi(out):
        state["refresh_pending"] -= 1
        on = bool(out) and out.strip() == "enabled"
        def apply(v):
            names = ["network-wireless-signal-excellent", "network-wireless"] if v else ["network-wireless-disconnected", "network-wireless-off"]
            wifi_btn.set_image(_svg_icon(names, "#8ec5fc" if v else "#e6eef3", 16))
            (wifi_btn.get_style_context().add_class if v else wifi_btn.get_style_context().remove_class)("active")
        set_if_changed("wifi", on, apply)

    def refresh():
        if state["refresh_pending"] > 0:      # previous round still running
            return
        state["refresh_pending"] = 4
        if shutil.which("wpctl"):
            run_async(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], on_vol)
        else:
            run_async(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], lambda o: on_vol(_pactl_to_wpctl(o)))
        if BCTL and not _solid():
            run_async([BCTL, "-m", "info"], lambda o: on_bri((o or "").split(",")[2] if (o or "").count(",") >= 4 else ""))
        else:
            run_async([QDBUS, PM, BRI_PATH, "brightness"] if QDBUS else [], on_bri)
        run_async(["bluetoothctl", "show"], on_bt)
        run_async(["nmcli", "radio", "wifi"], on_wifi)
        plane = _airplane_on()

        def apply_plane(v):
            plane_btn.set_image(_svg_icon(["plane"], "#8ec5fc" if v else "#e6eef3", 16))
            (plane_btn.get_style_context().add_class if v else plane_btn.get_style_context().remove_class)("active")
        set_if_changed("plane", plane, apply_plane)

    refresh()
    return box, refresh
