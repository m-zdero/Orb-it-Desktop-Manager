import json, os, re, shutil, subprocess
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import time

DISPLAY_MODE_FILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "time-orb-display-mode")

MENU_GUARD = {"count": 0, "until": 0.0, "win": None}

def register_menu(menu):
    def on_show(_):
        MENU_GUARD["count"] += 1
    def on_done(_):
        MENU_GUARD["count"] = max(0, MENU_GUARD["count"] - 1)
        MENU_GUARD["until"] = time.monotonic() + 0.4
        if MENU_GUARD["win"] is not None:
            MENU_GUARD["win"].present()
    menu.connect("show", on_show)
    menu.connect("deactivate", on_done)
    menu.connect("hide", on_done)
    return menu

def is_menu_guarded():
    return MENU_GUARD["count"] > 0 or time.monotonic() < MENU_GUARD["until"]

def _style_menu(menu):
    menu.set_name("moon-menu")
    return register_menu(menu)


def popup_volume_menu(event, toggle_mute_cb, refresh_cb, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    # List PipeWire/PulseAudio output sinks
    try:
        default_sink = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=3).strip()
        sinks_out = subprocess.check_output(["pactl", "list", "sinks"], text=True, timeout=3)
        blocks = sinks_out.split("Sink #")[1:]
        if blocks:
            hdr = Gtk.MenuItem(label="Playback Devices")
            hdr.set_sensitive(False)
            menu.append(hdr)
            for b in blocks:
                name_m = re.search(r"Name:\s*(.+)", b)
                desc_m = re.search(r"Description:\s*(.+)", b)
                if name_m and desc_m:
                    s_name = name_m.group(1).strip()
                    s_desc = desc_m.group(1).strip()
                    prefix = "●  " if s_name == default_sink else "    "
                    mi = Gtk.MenuItem(label=f"{prefix}{s_desc}")
                    if s_name == default_sink:
                        mi.get_style_context().add_class("current-phase")
                    mi.connect("activate", lambda _, sn=s_name: (subprocess.run(["pactl", "set-default-sink", sn]), refresh_cb()))
                    menu.append(mi)
            menu.append(Gtk.SeparatorMenuItem())
    except Exception:
        pass

    mute_mi = Gtk.MenuItem(label="Toggle Mute")
    mute_mi.connect("activate", lambda _: (toggle_mute_cb(), refresh_cb()))
    menu.append(mute_mi)

    cfg_mi = Gtk.MenuItem(label="Configure Audio Devices...")
    cfg_mi.connect("activate", lambda _: open_settings_cb("sound"))
    menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)

def popup_brightness_menu(event, set_bri_cb, set_kbd_cb, refresh_cb, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    hdr = Gtk.MenuItem(label="Screen Brightness")
    hdr.set_sensitive(False)
    menu.append(hdr)
    for pct in (25, 50, 75, 100):
        mi = Gtk.MenuItem(label=f"    {pct}%")
        mi.connect("activate", lambda _, p=pct: (set_bri_cb(p), refresh_cb()))
        menu.append(mi)

    menu.append(Gtk.SeparatorMenuItem())
    khdr = Gtk.MenuItem(label="Keyboard Backlight")
    khdr.set_sensitive(False)
    menu.append(khdr)
    for pct in (0, 33, 66, 100):
        mi = Gtk.MenuItem(label=f"    {pct}%")
        mi.connect("activate", lambda _, p=pct: set_kbd_cb(p))
        menu.append(mi)

    menu.append(Gtk.SeparatorMenuItem())
    cfg_mi = Gtk.MenuItem(label="Configure Power Saving...")
    cfg_mi.connect("activate", lambda _: open_settings_cb("power"))
    menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)

def popup_battery_menu(event, bat_info, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    if bat_info:
        stat = Gtk.MenuItem(label=f"Battery: {bat_info['cap']}% ({bat_info['status']})")
        stat.set_sensitive(False)
        menu.append(stat)
        menu.append(Gtk.SeparatorMenuItem())

    if shutil.which("powerprofilesctl"):
        try:
            cur = subprocess.check_output(["powerprofilesctl", "get"], text=True, timeout=3).strip()
            hdr = Gtk.MenuItem(label="Power Profile")
            hdr.set_sensitive(False)
            menu.append(hdr)
            for prof, label in (("power-saver", "Power Save"), ("balanced", "Balanced"), ("performance", "Performance")):
                prefix = "●  " if prof == cur else "    "
                mi = Gtk.MenuItem(label=f"{prefix}{label}")
                if prof == cur:
                    mi.get_style_context().add_class("current-phase")
                mi.connect("activate", lambda _, pr=prof: subprocess.Popen(["powerprofilesctl", "set", pr]))
                menu.append(mi)
            menu.append(Gtk.SeparatorMenuItem())
        except Exception:
            pass

    try:
        import orb_desktop
        has_power = orb_desktop.settings_cmd("power") is not None
    except Exception:
        has_power = False
    if has_power:                                     # (only when a power settings app is installed)
        cfg_mi = Gtk.MenuItem(label="Configure Energy Saving...")
        cfg_mi.connect("activate", lambda _: open_settings_cb("power"))
        menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)

def popup_display_menu(event, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    hdr = Gtk.MenuItem(label="Screen Layout")
    hdr.set_sensitive(False)
    menu.append(hdr)
    layouts = [
        (0, "Switch to External Screen"),
        (1, "Switch to Laptop Screen"),
        (2, "Unify Outputs (Mirror)"),
        (3, "Extend to Right"),
        (4, "Extend to Left"),
    ]
    for mode, label in layouts:
        mi = Gtk.MenuItem(label=f"    {label}")
        mi.connect("activate", lambda _, m=mode: apply_display_mode(m, open_settings_cb))
        menu.append(mi)

    menu.append(Gtk.SeparatorMenuItem())
    cfg_mi = Gtk.MenuItem(label="Configure Display Settings...")
    cfg_mi.connect("activate", lambda _: open_settings_cb("displays"))
    menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)

def apply_display_mode(mode, open_settings_cb):
    """0 external only, 1 laptop only, 2 mirror, 3 extend right, 4 extend left (Hyprland, for this session).
    Used by both the quick button and the right-click menu."""
    try:
        import orb_desktop
        h = orb_desktop.hypr()
    except ImportError:
        h = None
    if h is None:
        open_settings_cb("displays")
        return
    try:
        outs = [m for m in h.all_monitors() if m.get("name")]
        if len(outs) < 2:
            return
        internal = next((m for m in outs if "eDP" in m["name"] or "LVDS" in m["name"]), outs[0])
        external = next((m for m in outs if m["name"] != internal["name"]), outs[1])
        i_name, e_name = internal["name"], external["name"]
        with open(DISPLAY_MODE_FILE, "w") as f:
            f.write(str(mode))
        steps = [
            [(e_name, dict(position="0x0")), (i_name, dict(disabled=True))],
            [(i_name, dict(position="0x0")), (e_name, dict(disabled=True))],
            [(i_name, dict(position="0x0")), (e_name, dict(position="auto", mirror=i_name))],
            [(i_name, dict(position="0x0")), (e_name, dict(position="auto-right"))],
            [(e_name, dict(position="0x0")), (i_name, dict(position="auto-right"))],
        ][mode]
        ok = all(h.monitor(name, **kw) for name, kw in steps)
        if not ok:
            open_settings_cb("displays")
    except Exception:
        open_settings_cb("displays")


def _split_nmcli(line):
    """Split an `nmcli -t` line on unescaped ':' and unescape '\\:' / '\\\\'."""
    parts, cur, i = [], "", 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i + 1]; i += 2; continue
        if c == ":":
            parts.append(cur); cur = ""
        else:
            cur += c
        i += 1
    parts.append(cur)
    return parts


def popup_bluetooth_menu(event, toggle_bt_cb, refresh_cb, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    try:
        powered = "Powered: yes" in subprocess.check_output(["bluetoothctl", "show"], text=True, timeout=3)
        pwr_mi = Gtk.MenuItem(label="Turn Bluetooth Off" if powered else "Turn Bluetooth On")
        pwr_mi.connect("activate", lambda _: (toggle_bt_cb(), refresh_cb()))
        menu.append(pwr_mi)

        if powered:
            devs = subprocess.check_output(["bluetoothctl", "devices", "Paired"], text=True, timeout=3).strip().splitlines()
            if devs:
                menu.append(Gtk.SeparatorMenuItem())
                hdr = Gtk.MenuItem(label="Paired Devices")
                hdr.set_sensitive(False)
                menu.append(hdr)
                for line in devs:
                    parts = line.split(" ", 2)
                    if len(parts) == 3:
                        mac, name = parts[1], parts[2]
                        info = subprocess.check_output(["bluetoothctl", "info", mac], text=True, timeout=3)
                        conn = "Connected: yes" in info
                        prefix = "●  " if conn else "    "
                        mi = Gtk.MenuItem(label=f"{prefix}{name}")
                        if conn:
                            mi.get_style_context().add_class("current-phase")
                        action = "disconnect" if conn else "connect"
                        mi.connect("activate", lambda _, m=mac, a=action: subprocess.Popen(["bluetoothctl", a, m], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                        menu.append(mi)
    except Exception:
        pass

    menu.append(Gtk.SeparatorMenuItem())
    cfg_mi = Gtk.MenuItem(label="Configure Bluetooth...")
    cfg_mi.connect("activate", lambda _: open_settings_cb("bluetooth"))
    menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)

def popup_wifi_menu(event, toggle_wifi_cb, refresh_cb, open_settings_cb):
    menu = _style_menu(Gtk.Menu())
    try:
        enabled = subprocess.check_output(["nmcli", "radio", "wifi"], text=True, timeout=3).strip() == "enabled"
        pwr_mi = Gtk.MenuItem(label="Turn Wi-Fi Off" if enabled else "Turn Wi-Fi On")
        pwr_mi.connect("activate", lambda _: (toggle_wifi_cb(), refresh_cb()))
        menu.append(pwr_mi)

        if enabled:
            nets = subprocess.check_output(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi", "list", "--rescan", "no"], text=True, timeout=3).strip().splitlines()
            seen = set()
            items = []
            for line in nets:
                parts = _split_nmcli(line)
                if len(parts) >= 3 and parts[1] and parts[1] not in seen:
                    seen.add(parts[1])
                    items.append((parts[0] == "yes", parts[1], parts[2]))
            if items:
                menu.append(Gtk.SeparatorMenuItem())
                hdr = Gtk.MenuItem(label="Available Networks")
                hdr.set_sensitive(False)
                menu.append(hdr)
                for active, ssid, sig in items[:8]:
                    prefix = "●  " if active else "    "
                    mi = Gtk.MenuItem(label=f"{prefix}{ssid} ({sig}%)")
                    if active:
                        mi.get_style_context().add_class("current-phase")
                    mi.connect("activate", lambda _, s=ssid: subprocess.Popen(["nmcli", "dev", "wifi", "connect", s], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                    menu.append(mi)
    except Exception:
        pass

    menu.append(Gtk.SeparatorMenuItem())
    cfg_mi = Gtk.MenuItem(label="Configure Network Connections...")
    cfg_mi.connect("activate", lambda _: open_settings_cb("network"))
    menu.append(cfg_mi)

    menu.show_all()
    menu.popup_at_pointer(event)
