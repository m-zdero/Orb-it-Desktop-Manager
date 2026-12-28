#!/usr/bin/env python3
import atexit, datetime, glob, json, math, os, signal, sys, time, gi
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orbs", "common"))
try:                                     # shared with the other orbs: orb_link, layout, theme
    import theme as TH  # noqa: E402
    import orb_watchdog  # noqa: E402  (restarts the orb if it ever freezes)
    import placement as SPOT  # noqa: E402
    import flow  # noqa: E402
    try:
        import orb_layout as OL  # noqa: E402  (the layout manager: where every open panel goes)
    except ImportError:
        OL = None
except ImportError:
    sys.exit("This orb needs /customizations/orbs/common: restore the orbs backup (orbs-backup-*.tar.gz).")
from menu_helper import popup_dbusmenu
from controls_helper import build_controls_box, _svg_icon, _open_settings, _render_lucide_glyph
from media_helper import build_media_widgets
from moon_helper import build_moon_box, get_moon, display_fraction as phase_fraction
from cal_helper import build_schedule_box, open_calendar
from month_calendar import MonthCalendar
from weather_helper import Weather, build_weather_box, SKY_NONE, draw_sky, sky_is_light
from sysmenu_helper import popup_battery_menu, _style_menu, MENU_GUARD, is_menu_guarded
try:
    from orb_link import OrbLink
except ImportError:
    OrbLink = None
gi.require_version('Gtk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, GtkLayerShell
import orb_keyboard  # noqa: E402  (orbs/common: the keyboard for an open orb)
import winengine_menu  # noqa: E402  (FlowOS's Windows Engine: on or off, in its tray icon's menu)
import app_icons  # noqa: E402  (orbs/common: word when an icon changes)
import tray_names  # noqa: E402  (orbs/common: what tray icons are called)

CSS = b"""
window { background-color: transparent; }
#container { background-color: #11181c; color: #e6eef3; border-radius: 20px; font-family: "Noto Sans", sans-serif; }
#container.orb { background-color: transparent; }
#top-row { padding: 0px; }
#chevron { font-size: 21px; padding-bottom: 9px; color: #e6eef3; }
#chevron.open { padding-bottom: 0px; padding-top: 11px; }
#clock { font-size: 19px; font-weight: 500; margin: 0px 6px; color: #e6eef3; font-feature-settings: "tnum"; }
#luna { font-size: 21px; }
#bat-pct { font-size: 13px; font-weight: 500; color: #e6eef3; font-feature-settings: "tnum"; }
#controls-box { padding: 4px 12px 6px 12px; }
#ctrl-icon-btn, #ctrl-icon-lbl { font-size: 14px; color: #e6eef3; padding: 0px 4px; min-width: 24px; }
#ctrl-slider trough { background-color: rgba(255,255,255,0.16); border-radius: 6px; min-height: 6px; }
#ctrl-slider highlight { background-color: #6ab0f3; border-radius: 6px; min-height: 6px; }
#ctrl-slider slider { background-color: #e6eef3; border-radius: 50%; min-width: 12px; min-height: 12px; margin: -3px 0; }
#quick-btn { background-color: rgba(255,255,255,0.08); color: #e6eef3; border: none; border-radius: 10px; padding: 5px 0px; font-size: 15px; }
#quick-btn:hover { background-color: rgba(255,255,255,0.18); }
#quick-btn.active { background-color: rgba(106, 176, 243, 0.32); color: #8ec5fc; }
#moon-phase-box { padding: 4px 14px 10px 14px; }
#moon-sep, #cal-sep { background-color: rgba(255,255,255,0.1); min-height: 1px; margin-top: 2px; margin-bottom: 6px; }
#moon-phase-cur { color: #8ec5fc; font-weight: bold; font-size: 13px; }
#moon-phase-item { color: #e6eef3; font-size: 12px; }
#sched-box { padding: 4px 2px 2px 2px; }
#sched-sep { background-color: rgba(255,255,255,0.1); min-height: 1px; margin-top: 2px; margin-bottom: 4px; }
#sched-hdr { color: #8ec5fc; font-weight: bold; font-size: 12px; }
#sched-empty { color: rgba(230,238,243,0.55); font-size: 12px; }
#sched-time { color: #8ec5fc; font-size: 11px; font-weight: 600; }
#sched-title { color: #e6eef3; font-size: 12px; }
#cal-box { padding: 4px 12px 10px 12px; }
calendar { background-color: transparent; color: #e6eef3; border: none; font-size: 13px; }
calendar:selected { background-color: #6ab0f3; color: #11181c; border-radius: 6px; font-weight: bold; }
calendar.header { color: #8ec5fc; font-weight: bold; background-color: transparent; border: none; }
calendar.button { color: #e6eef3; background-color: transparent; border: none; }
calendar.button:hover { color: #8ec5fc; }
calendar:indeterminate { color: rgba(230, 238, 243, 0.35); }
#media-mini { margin: 0px 16px 6px 16px; }
#media-mini-btn { padding: 2px 6px; border-radius: 8px; }
#media-mini-btn:hover { background-color: rgba(255,255,255,0.14); }
#media-box { background-color: rgba(255,255,255,0.06); border-radius: 12px; margin: 2px 12px 6px 12px; padding: 6px 8px; }
#media-title { font-size: 13px; font-weight: 600; color: #e6eef3; }
#media-artist { font-size: 11px; color: rgba(230,238,243,0.7); }
#media-btn { padding: 2px 6px; border-radius: 8px; }
#media-btn:hover { background-color: rgba(255,255,255,0.14); }
#moon-list-menu { background-color: #11181c; color: #e6eef3; border-radius: 12px; padding: 6px 4px; border: 1px solid rgba(255,255,255,0.1); }
#moon-list-menu menuitem { padding: 5px 10px; color: #e6eef3; font-size: 13px; background-color: transparent; }
#moon-list-menu menuitem label { color: #e6eef3; }
#moon-list-menu menuitem.current-phase label { color: #8ec5fc; font-weight: bold; }
#moon-menu { background-color: #11181c; color: #e6eef3; border-radius: 12px; padding: 4px; border: 1px solid rgba(255,255,255,0.1); }
#moon-menu menuitem { padding: 6px 10px; border-radius: 8px; color: #e6eef3; font-size: 13px; }
#moon-menu menuitem:hover { background-color: rgba(255,255,255,0.12); }
#moon-menu menuitem.current-phase { color: #8ec5fc; font-weight: bold; }
#tray-grid { padding: 2px 10px 8px 10px; }
#tray-item { padding: 3px; border-radius: 6px; }
#tray-item:hover { background-color: rgba(255, 255, 255, 0.12); }
#mcal { font-size: 13px; }
#mcal-head { margin-bottom: 4px; }
#mcal-title { color: #8ec5fc; font-size: 13px; }
#mcal-arrow { color: #e6eef3; font-size: 17px; padding: 0px 8px; }
#mcal-arrow:hover { color: #8ec5fc; }
#mcal-grid { margin: 0px 2px; }
#mcal-dayname { color: #e6eef3; font-size: 13px; padding-bottom: 2px; }
#mcal-day { color: #e6eef3; font-size: 13px; min-height: 22px; min-width: 26px; padding: 0px 2px; margin: 1px 1px; }
#mcal-day.other { color: rgba(230, 238, 243, 0.35); }
#mcal-day.today { font-weight: bold; }
#mcal-day.selected { background-color: #6ab0f3; color: #11181c; border-radius: 6px; font-weight: bold; }
#mcal-wk-head { color: rgba(230, 238, 243, 0.5); font-size: 11px; padding: 0px 6px 2px 0px; }
#mcal-wk { color: rgba(230, 238, 243, 0.7); font-size: 12px; padding: 0px 6px 0px 0px; }
#mcal-sep { background-color: rgba(255, 255, 255, 0.12); min-width: 1px; margin: 2px 6px 2px 0px; }
#weather-box { padding: 4px 14px 10px 14px; }
#weather-now { color: #8ec5fc; font-weight: bold; font-size: 13px; }
#weather-sub { color: rgba(230,238,243,0.7); font-size: 11px; }
#weather-day { color: #e6eef3; font-size: 12px; }
"""

SET = TH.settings("time-orb", {
    "seconds": True,               # seconds in the open panel's clock
    "clock_24h": True,             # 24-hour time (off: 12-hour with AM/PM)
    "battery_low": 25,             # below this, and not charging, the battery icon turns red
    "week_numbers": False,         # in the calendar
    "todays_events": False,        # the day's events under the calendar as soon as it opens
    "hidden_tray": ["ulauncher"],  # apps whose tray icons never show
    "pinned_tray": [],             # apps you put in the tray (desktop ids): a click opens them
    "tray_icons": True,            # apps' tray icons in the dropdown (the battery stays either way)
    "quick_controls": True,        # volume, brightness, Wi-Fi, Bluetooth and airplane mode in the dropdown
    "battery_moon": "dynamic",     # beside the orb: "dynamic" (charging or low), "on" or "off"
    "media": "dynamic",            # media controls: "dynamic" (while playing or paused), "on" or "off"
    "calendar_app": "gnome-calendar",     # opened from the calendar (cal_helper.CALENDAR_APPS)
    "orb_shows": "moon",           # behind the time on the orb: "moon", "weather", "alternating" (taking turns) or "nothing"
    "orb_switch_s": 60,            # with "alternating": seconds between the turns
    "panel_moon": True,            # the Sky report in the open panel: the moon phase
    "panel_weather": False,        # and the weather
    "weather_source": "",          # "timezone", "location" (the location service) or "place" (weather_place)
    "weather_place": {},           # {"name", "lat", "lon"}: set in Orb-it
    "weather_units": "c",          # "c" or "f"
}) if hasattr(TH, "settings") else {"seconds": True, "clock_24h": True, "battery_low": 25, "week_numbers": False,
                                    "todays_events": False, "hidden_tray": ["ulauncher"], "pinned_tray": [], "tray_icons": True,
                                    "quick_controls": True, "battery_moon": "dynamic", "media": "dynamic",
                                    "calendar_app": "gnome-calendar", "orb_shows": "moon", "orb_switch_s": 60, "panel_moon": True,
                                    "panel_weather": False, "weather_source": "", "weather_place": {}, "weather_units": "c"}
SKY = SET["panel_moon"] or SET["panel_weather"]          # the panel has a Sky report at all
WEATHER_ON = SET["orb_shows"] in ("weather", "alternating") or SET["panel_weather"]
FADE_S = 1.5                                             # with "alternating": how long one fades into the other
IGNORE_APPS = [str(a) for a in SET["hidden_tray"]]       # (matched by tray_names: also by program and known names)
CLOCK_FMT = ("%H:%M" if SET["clock_24h"] else "%I:%M") + (":%S" if SET["seconds"] else "") + ("" if SET["clock_24h"] else " %p")

# toggle-time-orb.sh (Super+F11) reads this to send SIGUSR1 to the right process.
PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}", "time-orb.pid")
LINES_APPS = os.path.expanduser("~/.local/share/icons/Lines/scalable/apps")
MAP_FILES = [os.path.expanduser("~/.config/lines-icons/map.tsv"),
             os.path.expanduser("~/.local/share/lines-icons/map.tsv"),
             "/customizations/lines-icons/share/map.tsv"]


def write_pidfile():
    try:
        os.makedirs(os.path.dirname(PIDFILE), exist_ok=True)
        with open(PIDFILE, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        return
    def cleanup():
        try:
            if open(PIDFILE).read().strip() == str(os.getpid()):
                os.remove(PIDFILE)
        except OSError:
            pass
    atexit.register(cleanup)

POWER_SUPPLY = "/sys/class/power_supply"
LOW_BATTERY = SET["battery_low"]   # below this, and not charging, the battery icon turns red
BAT_COLOR, BAT_LOW_COLOR = TH.color("text"), TH.color("red")


def get_battery():
    bats = sorted(glob.glob(f"{POWER_SUPPLY}/BAT*"))
    if not bats:
        return None
    b = bats[0]
    try:
        cap = int(open(f"{b}/capacity").read().strip())
        status = open(f"{b}/status").read().strip()
    except Exception:
        return None
    charging = status in ("Charging", "Full")
    lvl = "empty" if cap < 10 else "caution" if cap < 25 else "low" if cap < 50 else "good" if cap < 80 else "full"
    icon = f"battery-{lvl}-charging" if status == "Charging" else ("battery-full-charged" if status == "Full" else f"battery-{lvl}")
    low = cap < LOW_BATTERY and not charging
    # "top": the battery moon beside the orb (and the battery beside the open panel's clock); otherwise the
    # battery is in the dropdown's tray grid. Dynamic: only while charging or low.
    top = {"on": True, "off": False}.get(SET["battery_moon"], charging or cap < LOW_BATTERY)
    return {"cap": cap, "status": status, "charging": charging, "icon": icon, "low": low, "top": top}

def battery_tooltip(bat):
    if not bat:
        return None
    state = {"Charging": "charging", "Full": "fully charged", "Not charging": "plugged in, not charging",
             "Discharging": "on battery"}.get(bat["status"], bat["status"].lower())
    return f"Battery {bat['cap']}% · {state}"


ORB_BG = TH.rgb("background")
if TH.LIGHT:   # the moon in light mode: a soft shade of the background, its lit part bright
    MOON_DARK = tuple(b * 0.86 for b in ORB_BG)
    MOON_LIT, MOON_RIM = (1.0, 1.0, 1.0, 0.92), (*TH.rgb("text"), 0.20)
else:
    MOON_DARK, MOON_LIT, MOON_RIM = (0.12, 0.16, 0.19), (0.90, 0.93, 0.95, 0.34), (0.90, 0.93, 0.95, 0.22)
ORB_R, MOON_R, BAT_ORB, BAT_GAP = TH.ORB // 2, 18, TH.MOON, TH.MOON_GAP   # battery moon: same as the inbox's moon


def draw_moon(cr, cx, cy, r, frac):
    """The moon as it looks tonight: a soft lit part over a dark disc, so text can sit on top."""
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source_rgb(*MOON_DARK)
    cr.fill()
    e = math.cos(2 * math.pi * frac)          # 1 new ... -1 full
    side = 1 if frac < 0.5 else -1            # waxing: lit on the right
    pts = [(cx + side * r * math.cos(-math.pi / 2 + math.pi * k / 40), cy + r * math.sin(-math.pi / 2 + math.pi * k / 40))
           for k in range(41)]
    pts += [(cx + side * e * r * math.cos(math.pi / 2 - math.pi * k / 40), cy + r * math.sin(math.pi / 2 - math.pi * k / 40))
            for k in range(41)]
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path()
    cr.set_source_rgba(*MOON_LIT)
    cr.fill()
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source_rgba(*MOON_RIM)
    cr.set_line_width(1)
    cr.stroke()


def draw_stacked_time(cr, cx, cy, hours, minutes, dark=0.0):
    """dark: 0 light figures with a dark outline (over the moon in dark mode, or the sky), 1 dark figures with a
    light outline (over the moon in light mode); in between while the two cross-fade."""
    ink = tuple(a + (b - a) * dark for a, b in zip((0.97, 0.98, 0.99), TH.rgb("text")))
    edge = tuple(a + (b - a) * dark for a, b in zip((0.04, 0.06, 0.08), ORB_BG)) if TH.LIGHT else ORB_BG
    cr.select_font_face("Noto Sans", 0, 1)
    cr.set_font_size(15)
    for txt, dy in ((hours, -7.5), (minutes, 7.5)):
        ex = cr.text_extents(txt)
        x, y = cx - ex.width / 2 - ex.x_bearing, cy + dy - ex.height / 2 - ex.y_bearing
        cr.move_to(x, y)
        cr.text_path(txt)
        cr.set_source_rgba(*edge, 0.85)       # a thin outline keeps it readable over a full moon
        cr.set_line_width(3)
        cr.set_line_join(1)
        cr.stroke()
        cr.move_to(x, y)
        cr.set_source_rgb(*ink)
        cr.show_text(txt)


def _sni_props(v):
    """An item's properties (a{sv}) as a dict. Icon pixmaps stay bytes, smallest usable first:
    unpacking them the usual way turns every byte into a Python number, which for a big
    icon takes long enough to make the orb stutter."""
    props = {}
    for i in range(v.n_children()):
        entry = v.get_child_value(i)
        key = entry.get_child_value(0).get_string()
        val = entry.get_child_value(1).get_variant()
        if key == "IconPixmap":
            pix = []
            for j in range(val.n_children()):
                t = val.get_child_value(j)
                w, h = t.get_child_value(0).get_int32(), t.get_child_value(1).get_int32()
                data = t.get_child_value(2).get_data_as_bytes().get_data()
                if w > 0 and h > 0 and len(data) >= w * h * 4:
                    pix.append((w, h, data))
            pix.sort(key=lambda p: (p[0] < 20, p[0]))      # the smallest one that's at least 20 px
            props[key] = pix[:1] or None
        elif key in ("ToolTip", "OverlayIconPixmap", "AttentionIconPixmap"):
            continue                                   # not shown; skip the big ones
        else:
            props[key] = val.unpack()
    return props


WATCHER_XML = """<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
<signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
<signal name="StatusNotifierHostRegistered"/>
<signal name="StatusNotifierHostUnregistered"/>
</interface></node>"""


class TrayWatcher:
    """The tray's watcher (the list of apps with a tray icon), for when no bar runs one: the orbs take the place
    of a bar, so the Time orb keeps it. It only takes the name while nothing else has it (a bar you kept, or your
    shell), and steps aside for nothing: apps register with whichever watcher is there. The name is the tray
    standard's own (org.kde.StatusNotifierWatcher, kept by every tray on Linux)."""
    NAME, PATH = "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher"

    def __init__(self, bus):
        self.bus, self.items, self.hosts = bus, [], set()
        try:
            info = Gio.DBusNodeInfo.new_for_xml(WATCHER_XML).interfaces[0]
            self.reg = bus.register_object(self.PATH, info, self._call, self._get, None)
        except GLib.Error:
            return                                    # (another part of this program has it)
        bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                             "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE, self._owner, None)
        Gio.bus_own_name_on_connection(bus, self.NAME, Gio.BusNameOwnerFlags.NONE, None, None)

    def _emit(self, signal, params=None):
        try:
            self.bus.emit_signal(None, self.PATH, self.NAME, signal, params)
        except GLib.Error:
            pass

    def _call(self, conn, sender, path, iface, method, params, invocation):
        arg = params.unpack()[0] if params.n_children() else ""
        if method == "RegisterStatusNotifierItem":
            svc = sender + arg if arg.startswith("/") else (arg if "/" in arg else arg + "/StatusNotifierItem")
            if svc not in self.items:
                self.items.append(svc)
                self._emit("StatusNotifierItemRegistered", GLib.Variant("(s)", (svc,)))
        elif method == "RegisterStatusNotifierHost":
            self.hosts.add(arg if arg and not arg.startswith("/") else sender)
            self._emit("StatusNotifierHostRegistered")
        invocation.return_value(None)

    def _get(self, conn, sender, path, iface, prop):
        if prop == "RegisteredStatusNotifierItems":
            return GLib.Variant("as", list(self.items))
        if prop == "IsStatusNotifierHostRegistered":
            return GLib.Variant("b", True)            # (this orb is a host)
        return GLib.Variant("i", 0)

    def _owner(self, conn, sender, path, iface, sig, params, u):
        name, _old, new = params.unpack()
        if new:
            return
        for svc in [x for x in self.items if x.split("/", 1)[0] == name]:
            self.items.remove(svc)
            self._emit("StatusNotifierItemUnregistered", GLib.Variant("(s)", (svc,)))
        if name in self.hosts:
            self.hosts.discard(name)
            self._emit("StatusNotifierHostUnregistered")


class SNIWatcher:
    """Tracks tray items without blocking the UI (all D-Bus calls are async)."""
    def __init__(self, on_change):
        self.on_change, self.items = on_change, {}
        self._programs = {}                       # an item's bus name → its program
        self._notify_id = 0
        self._stale = set()                       # items with a re-read already scheduled
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.own_watcher = TrayWatcher(self.bus)    # (with no bar, the tray's list is kept here)
        # Be a tray host ourselves. Many apps (Electron ones like WinBoat included) only show
        # a tray icon while some host is registered; if the bar's tray restarts, or there's no bar
        # with a tray, they would otherwise drop their icons and never come back.
        self.host_name = f"org.kde.StatusNotifierHost-{os.getpid()}"
        Gio.bus_own_name_on_connection(self.bus, self.host_name, Gio.BusNameOwnerFlags.NONE,
                                       lambda *_: self._register_host(), None)
        # The watcher itself can restart: re-register and re-read everything when it does.
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", "org.kde.StatusNotifierWatcher",
                                  Gio.DBusSignalFlags.NONE, self._on_watcher_owner, None)
        for sig, cb in [("StatusNotifierItemRegistered", self._on_reg), ("StatusNotifierItemUnregistered", self._on_unreg)]:
            self.bus.signal_subscribe("org.kde.StatusNotifierWatcher", "org.kde.StatusNotifierWatcher", sig, "/StatusNotifierWatcher", None, Gio.DBusSignalFlags.NONE, cb, None)
        # items also change icon/title; refresh that item when it says so
        for sig in ("NewIcon", "NewTitle", "NewStatus"):
            self.bus.signal_subscribe(None, "org.kde.StatusNotifierItem", sig, None, None, Gio.DBusSignalFlags.NONE, self._on_item_signal, None)
        self.refresh_all()

    def _register_host(self):
        self.bus.call("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                      "RegisterStatusNotifierHost", GLib.Variant("(s)", (self.host_name,)), None,
                      Gio.DBusCallFlags.NONE, 2000, None, lambda c, r: self._finish_quietly(c, r))

    @staticmethod
    def _finish_quietly(conn, res):
        try:
            conn.call_finish(res)
        except GLib.Error:
            pass

    def _on_watcher_owner(self, conn, sender, path, iface, sig, params, u):
        _name, _old, new = params.unpack()
        if new:
            # give apps a moment to re-register with the new watcher, then catch up
            GLib.timeout_add(500, lambda: (self._register_host(), self.refresh_all(), False)[2])
            GLib.timeout_add(3000, lambda: (self.refresh_all(), False)[1])
        else:
            self.items.clear()
            self._changed()

    def _changed(self):
        # coalesce bursts of signals into one rebuild
        if not self._notify_id:
            def fire():
                self._notify_id = 0
                self.on_change()
                return False
            self._notify_id = GLib.timeout_add(150, fire)

    def refresh_all(self):
        def done(conn, res):
            try:
                services = conn.call_finish(res).unpack()[0]
            except GLib.Error:
                return
            for gone in [k for k in self.items if k not in services]:
                self.items.pop(gone, None)
            for svc in services:
                self._add_item(svc)
            self._changed()
        self.bus.call("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                      GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")),
                      GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 1000, None, done)

    def _on_reg(self, c, s, p, i, sig, params, u): self._add_item(params.unpack()[0])
    def _on_unreg(self, c, s, p, i, sig, params, u):
        self._programs.pop(self._split(params.unpack()[0])[0], None)
        if self.items.pop(params.unpack()[0], None) is not None:
            self._changed()

    def _on_item_signal(self, conn, sender, path, iface, sig, params, u):
        # An item can change its icon many times a second (a screen recorder's blinking "recording"
        # icon does): re-read each item at most once a second, not once per signal, or the orb
        # spends all its time decoding icons and stops responding.
        for svc, info in list(self.items.items()):
            # Signals come from the app's own connection (":1.42"), while most apps register under a
            # name like org.kde.StatusNotifierItem-1234-1 (the tray standard's names): match its owner.
            if info["path"] == path and sender in (info["bus"], info.get("owner")):
                if svc in self._stale:
                    continue
                self._stale.add(svc)
                GLib.timeout_add(1000, lambda svc=svc: (self._stale.discard(svc), self._add_item(svc), False)[2])

    def _find_owner(self, service, bus_name):
        """Which connection owns this item's name (its signals come from there)."""
        def got(conn, res):
            try:
                owner = conn.call_finish(res).unpack()[0]
            except GLib.Error:
                return
            if service in self.items:
                self.items[service]["owner"] = owner
        self.bus.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner",
                      GLib.Variant("(s)", (bus_name,)), GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 1000,
                      None, got)

    @staticmethod
    def _split(service):
        if "/" in service:
            bus_name, rest = service.split("/", 1)
            return bus_name, "/" + rest
        return service, "/StatusNotifierItem"

    def _add_item(self, service):
        """Reads an item, once it's known which program it belongs to (for "Hidden apps")."""
        bus_name = self._split(service)[0]
        if bus_name in self._programs:
            self._read_item(service)
            return

        def got(conn, res):
            try:
                self._programs[bus_name] = tray_names.program(conn.call_finish(res).unpack()[0])
            except GLib.Error:
                self._programs[bus_name] = ""
            self._read_item(service)
        self.bus.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "GetConnectionUnixProcessID", GLib.Variant("(s)", (bus_name,)), GLib.VariantType("(u)"),
                      Gio.DBusCallFlags.NONE, 1000, None, got)

    def _read_item(self, service):
        bus_name, obj_path = self._split(service)
        def done(conn, res):
            try:
                props = _sni_props(conn.call_finish(res).get_child_value(0))
            except GLib.Error:
                return
            title = str(props.get("Title", props.get("Id", "App")))
            app_id = str(props.get("Id", ""))
            if tray_names.hidden(app_id, title, self._programs.get(bus_name, ""), IGNORE_APPS):
                if self.items.pop(service, None) is not None:
                    self._changed()
                return
            self.items[service] = {"bus": bus_name, "path": obj_path, "title": title, "id": app_id,
                                   "icon_name": props.get("IconName", ""), "icon_theme_path": props.get("IconThemePath", ""),
                                   "icon_pixmap": props.get("IconPixmap", None), "menu": props.get("Menu", ""),
                                   "is_menu": props.get("ItemIsMenu", False),
                                   "owner": bus_name if bus_name.startswith(":") else
                                   (self.items.get(service) or {}).get("owner")}
            if not self.items[service]["owner"]:
                self._find_owner(service, bus_name)
            self._changed()
        self.bus.call(bus_name, obj_path, "org.freedesktop.DBus.Properties", "GetAll",
                      GLib.Variant("(s)", ("org.kde.StatusNotifierItem",)), GLib.VariantType("(a{sv})"),
                      Gio.DBusCallFlags.NONE, 1000, None, done)


class CornerPill(Gtk.Window):
    def __init__(self):
        super().__init__()
        self._icon_cache = {}
        self._tray_sig = None
        self.tray_open = False
        self.cal_open = False
        self.moon_open = False
        self.menu_guard = 0.0
        MENU_GUARD["win"] = self
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("notify::is-active", self._on_active_changed)
        self.connect("size-allocate", lambda w, a: self.link.announce(a.width) if self.link and a.width != self.link.width else None)
        self.connect("size-allocate", self._on_size)
        self.link = None
        self._last_win = None
        self.connect("button-press-event", self.on_pill_press)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (self._shortcut(), True)[1])
        GtkLayerShell.init_for_window(self)
        # "dock": Orb-it's bar detection (orbs/common/hypr_setup.py) never takes an orb for a bar
        GtkLayerShell.set_namespace(self, "dock")
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.place = SPOT.Place(self, "time")     # its spot (Orb-it's Placement map): anchors and margins
        self._place_corner(False)
        from placement import orb_zone            # (-1: on top of panels; Hyprland with a bar of yours: below it)
        GtkLayerShell.set_exclusive_zone(self, orb_zone())
        screen = self.get_screen()
        if screen.get_rgba_visual(): self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        provider = Gtk.CssProvider()
        provider.load_from_data(TH.css(CSS))
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.box.set_name("container")
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        top_row.set_name("top-row")
        top_row.set_size_request(-1, ORB_R * 2 + 2 * TH.ORB_INSET)
        self.chev_lbl = Gtk.Label(label="⌄")
        self.chev_lbl.set_name("chevron")
        chev_btn = Gtk.EventBox()
        chev_btn.set_visible_window(False)
        chev_btn.add(self.chev_lbl)
        chev_btn.connect("button-press-event", self.on_toggle_tray)
        self.clock_lbl, self.luna_lbl = Gtk.Label(), Gtk.Label()
        self.bat_top = Gtk.EventBox()
        self.bat_top.set_name("bat-top")
        self.bat_top.set_visible_window(False)
        self.bat_top.set_valign(Gtk.Align.CENTER)
        self.bat_top.connect("button-press-event", lambda w, ev: (popup_battery_menu(ev, get_battery(), _open_settings), True)[1] if ev.button == 3 else False)
        self.clock_lbl.set_name("clock")
        clock_btn = Gtk.EventBox()
        clock_btn.set_visible_window(False)
        clock_btn.add(self.clock_lbl)
        clock_btn.connect("button-press-event", lambda w, ev: (self.toggle_all(), True)[1] if ev.button == 1 else False)
        clock_btn.orb_keys_skip = True        # opens or closes the orb: not a keyboard stop
        self.luna_lbl.set_name("luna")
        luna_btn = Gtk.EventBox()
        luna_btn.set_visible_window(False)
        luna_btn.add(self.luna_lbl)
        luna_btn.connect("button-press-event", lambda w, ev: (self.toggle_all(), True)[1] if ev.button == 1 else False)
        luna_btn.orb_keys_skip = True        # opens or closes the orb: not a keyboard stop
        # Open, the orb stays exactly where it was (the moon, without the time on it), the time sits
        # in the middle and the battery on the left. Equal-width sides keep the time centred.
        self.open_orb = Gtk.DrawingArea()
        self.open_orb.set_size_request(ORB_R * 2, ORB_R * 2)
        self.open_orb.connect("draw", self._draw_open_orb)
        open_orb_ev = Gtk.EventBox()
        open_orb_ev.set_visible_window(False)
        open_orb_ev.set_above_child(True)
        open_orb_ev.add(self.open_orb)
        open_orb_ev.connect("button-press-event", lambda w, ev: (self.toggle_all(), True)[1] if ev.button == 1 else False)
        open_orb_ev.orb_keys_skip = True        # opens or closes the orb: not a keyboard stop
        open_orb_ev.set_valign(Gtk.Align.START)
        open_orb_ev.set_margin_top(TH.ORB_INSET)
        open_orb_ev.set_margin_end(TH.ORB_INSET)
        left_side, right_side = Gtk.Box(), Gtk.Box()
        sides = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        sides.add_widget(left_side); sides.add_widget(right_side)
        self._sides = sides
        self.bat_top.set_margin_start(2)
        left_side.pack_start(self.bat_top, False, False, 0)
        right_side.pack_end(open_orb_ev, False, False, 0)
        self._left_side, self._right_side, self._open_orb_ev = left_side, right_side, open_orb_ev
        clock_btn.set_halign(Gtk.Align.CENTER)
        clock_btn.set_valign(Gtk.Align.CENTER)
        top_row.pack_start(left_side, False, False, 0)
        top_row.pack_start(clock_btn, True, True, 0)
        top_row.pack_start(right_side, False, False, 0)
        self.top_row = top_row

        # ---- the orb (closed state): moon phase behind the time, battery orb beside it when shown
        self.moon_frac = phase_fraction()
        self.orb_row = Gtk.Box(spacing=BAT_GAP)
        self.orb_row.set_halign(Gtk.Align.END)
        self.bat_orb = Gtk.DrawingArea()
        self.bat_orb.set_size_request(BAT_ORB, BAT_ORB)
        self.bat_orb.connect("draw", self._draw_bat_orb)
        self.bat_orb_ev = Gtk.EventBox()
        self.bat_orb_ev.set_visible_window(False)
        self.bat_orb_ev.set_above_child(True)
        self.bat_orb_ev.set_valign(Gtk.Align.START)
        self.bat_orb_ev.add(self.bat_orb)
        self.bat_orb_ev.connect("button-press-event", lambda w, ev: (popup_battery_menu(ev, get_battery(), _open_settings), True)[1] if ev.button == 3 else ((self.toggle_all(), True)[1] if ev.button == 1 else False))
        self.bat_orb_ev.orb_keys_skip = True        # opens or closes the orb: not a keyboard stop
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(ORB_R * 2, ORB_R * 2)
        self.orb.connect("draw", self._draw_orb)
        orb_ev = Gtk.EventBox()
        orb_ev.set_visible_window(False)
        orb_ev.set_above_child(True)
        orb_ev.add(self.orb)
        orb_ev.connect("button-press-event", lambda w, ev: (self.toggle_all(), True)[1] if ev.button == 1 else False)
        orb_ev.orb_keys_skip = True        # opens or closes the orb: not a keyboard stop
        self.orb_row.pack_start(self.bat_orb_ev, False, False, 0)
        self.orb_row.pack_start(orb_ev, False, False, 0)
        self._bat_orb_pb = None
        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_transition_duration(0)   # opens in one step, like the other orbs
        self.revealer.set_reveal_child(False)
        self.flow = Gtk.FlowBox()
        self.flow.set_name("tray-grid")
        self.flow.set_max_children_per_line(5)
        self.flow.set_min_children_per_line(5)
        self.flow.set_column_spacing(2)
        self.flow.set_row_spacing(4)
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(True)
        self.drop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.media_box, self.media_mini, self.refresh_media = build_media_widgets(SET["media"])
        self.controls_box, self.refresh_controls = build_controls_box()
        if not SET["quick_controls"]:
            self.controls_box.set_no_show_all(True)        # off in Orb-it (Time: Tray)
            self.refresh_controls = lambda *a: None
        self.drop_box.pack_start(self.media_box, False, False, 0)
        self.drop_box.pack_start(self.controls_box, False, False, 0)
        self.drop_box.pack_start(self.flow, False, False, 0)
        self.revealer.add(self.drop_box)
        self.box.pack_start(self.orb_row, False, False, 0)
        self.box.pack_start(top_row, False, False, 0)
        # the small closed-state media bar isn't shown on the orb; the media controls are in the dropdown
        self.cal_revealer = Gtk.Revealer()
        self.cal_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.cal_revealer.set_transition_duration(0)   # opens in one step, like the other orbs
        self.cal_revealer.set_reveal_child(False)
        self.cal_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.cal_wrap.set_name("cal-box")
        self.cal_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        self.cal_sep.set_name("cal-sep")
        self.cal = MonthCalendar(SET["week_numbers"])      # like Gtk.Calendar, with a labelled week column
        self.sched_box, self.show_sched_for_date = build_schedule_box()
        self.cal.connect("day-selected", lambda w: self.show_sched_for_date(*w.get_date()))
        self.cal.connect("day-selected-double-click",
                         lambda w: (open_calendar(SET["calendar_app"]), self.close_all_sections()))
        self.cal_wrap.pack_start(self.cal_sep, False, False, 2)
        self.cal_wrap.pack_start(self.cal, False, False, 0)
        self.cal_wrap.pack_start(self.sched_box, False, False, 0)
        self.cal_revealer.add(self.cal_wrap)

        self.moon_revealer = Gtk.Revealer()
        self.moon_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.moon_revealer.set_transition_duration(0)   # opens in one step, like the other orbs
        self.moon_revealer.set_reveal_child(False)
        self.moon_box, self.refresh_moon_box = build_moon_box()
        self.weather = Weather(SET["weather_place"], SET["weather_units"], SET["weather_source"]) if WEATHER_ON else None
        self.sky_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.weather_box = None
        if self.weather and SET["panel_weather"]:
            self.weather_box, self.refresh_weather_box = build_weather_box(
                self.weather, lambda name, size, colour=None: _render_lucide_glyph(name, colour or TH.color("text"), size))
            self.sky_box.pack_start(self.weather_box, False, False, 0)
        if SET["panel_moon"]:
            self.sky_box.pack_start(self.moon_box, False, False, 0)
        if self.weather:
            self.weather.listeners.append(self._weather_changed)
        self.moon_revealer.add(self.sky_box)

        # the open sections flow into columns to fit the space the layout manager gives (one column preferred);
        # short of room, the moon's phases fold away first, then the weather
        self.sections = flow.Flow(gap=16, divider=True, preferred=1, on_more=lambda: self._arrange(), far_pad=16)
        self.sections.add_block(self.revealer)
        self.sections.add_block(self.cal_revealer)
        self.sections.add_block(self.moon_revealer, fold=self.moon_box if SET["panel_moon"] else None,
                                fold_name="Moon phases", importance=0)
        self.box.pack_start(self.sections, False, False, 0)
        self.panel_flow = self.sections
        self._orient()
        self.add(self.box)
        self.watcher = SNIWatcher(self.rebuild_tray)
        self.update_time(); self.update_moon(); self.update_battery()
        self._tick_clock()
        GLib.timeout_add_seconds(3600, self.update_moon)
        # Alternating: the moon and the weather take turns, fading into each other
        self.turn, self.fade_from, self.fade_t0 = "moon", None, 0.0
        if SET["orb_shows"] == "alternating":
            GLib.timeout_add_seconds(max(5, int(SET.get("orb_switch_s") or 60)), self._next_turn)
        GLib.timeout_add_seconds(3, self._ask_engine)
        app_icons.watch(self._icons_changed)
        winengine_menu.watch()                       # (FlowOS's launcher for it, which only works on its own desktop)
        # media updates itself from D-Bus signals; controls poll (async) only while the tray is open
        GLib.timeout_add(1500, lambda: (self.refresh_controls() if self.tray_open else None, True)[1])
        GLib.timeout_add_seconds(5, self.update_battery)
        self._watch_upower()
        GLib.timeout_add_seconds(30, lambda: (self.watcher.refresh_all(), True)[1])
        self.show_all()
        self.cal_wrap.hide()
        self.sched_box.hide()
        self.sky_box.hide()
        self.flow.set_visible(bool(self.flow.get_children()))     # no tray icons: no empty grid
        self.refresh_media(self.tray_open)
        self._sync_mode(immediate=True)
        if not self.place.placed:
            self.hide()                           # no spot on this screen
        if OrbLink:
            self.link = OrbLink("pill", self.close_all_sections, self._grab_focus, self._any_open, self.is_active)
            GLib.idle_add(lambda: (self.link.announce(self.get_allocated_width()), False)[1])
        self.layouts = OL.Client("pill", self.place, self._apply_layout, getattr(self, "link", None)) if OL else None
        self.connect("key-press-event", lambda w, e: (self.close_all_sections(), True)[1]
                     if e.keyval == Gdk.KEY_Escape and self._any_open() else False)

    EXPLICIT_FILES = {
        "winboat": "winboat.svg",
        "ulauncher": "ulauncher.svg",
        "dnf-app-center": "lines-snap-store_snap-store.svg",
        "dnf_app_center": "lines-snap-store_snap-store.svg",
        "nobara-updater": "lines-snap-store_snap-store.svg",
        "vlc": "org.videolan.VLC.svg",
        "qbittorrent": "org.qbittorrent.qBittorrent.svg",
        "lact": "io.github.ilya_zlobintsev.LACT.svg",
        "moonlight": "com.moonlight_stream.Moonlight.svg",
    }
    KW_GLYPH = [
        ("sunshine", "sun"), ("artcraft", "palette"), ("dnf-app-center", "store"),
        ("dnf_app_center", "store"), ("nobara-updater", "store"), ("app-center", "store"),
        ("ulauncher", "rocket"), ("obs", "video"),
        ("vlc", "traffic-cone"), ("qbittorrent", "magnet"), ("steam", "gamepad-2"),
        ("discord", "message-circle"), ("lact", "fan"), ("moonlight", "moon"),
    ]

    @staticmethod
    def _svg_file_pixbuf(path, size):
        try:
            svg = open(path).read().replace("currentColor", "#e6eef3")
            loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
            loader.set_size(size, size)
            loader.write(svg.encode("utf-8"))
            loader.close()
            return loader.get_pixbuf()
        except Exception:
            return None

    def _load_lines_app_icon(self, info, size=20):
        key_str = " ".join(str(info.get(k, "")).lower() for k in ("icon_name", "id", "title"))
        if os.path.isdir(LINES_APPS):
            # 1. your explicit choices
            for kw, fname in self.EXPLICIT_FILES.items():
                p = os.path.join(LINES_APPS, fname)
                if kw in key_str and os.path.isfile(p):
                    return self._svg_file_pixbuf(p, size)
            # 2. exact Lines icon for the tray item's icon name / id (case-insensitive)
            files = {f.lower(): f for f in os.listdir(LINES_APPS) if f.endswith(".svg")}
            for raw in (info.get("icon_name", ""), info.get("id", "")):
                if not raw:
                    continue
                base = os.path.splitext(os.path.basename(str(raw)))[0].lower()
                for cand in (base, f"lines-{base}"):
                    if f"{cand}.svg" in files:
                        return self._svg_file_pixbuf(os.path.join(LINES_APPS, files[f"{cand}.svg"]), size)
        # 3. keyword -> Lucide glyph
        for kw, glyph in self.KW_GLYPH:
            if kw in key_str:
                pb = _render_lucide_glyph(glyph, "#e6eef3", size)
                if pb is not None:
                    return pb
        # 4. your Lines map (desktop ids / icon names, without ".desktop")
        for map_path in MAP_FILES:
            if not os.path.isfile(map_path):
                continue
            try:
                for line in open(map_path):
                    line = line.strip()
                    if not line or line.startswith("#") or "\t" not in line:
                        continue
                    pat, glyph = line.split("\t", 1)
                    pat = pat.lower().removesuffix(".desktop")
                    if len(pat) >= 3 and pat in key_str.split():
                        pb = _render_lucide_glyph(glyph.strip(), "#e6eef3", size)
                        if pb is not None:
                            return pb
            except OSError:
                pass
        return None

    def _make_icon_widget(self, info):
        pix = info["icon_pixmap"]
        key = (info.get("icon_name"), info.get("id"), info.get("title"), info.get("icon_theme_path"),
               hash(bytes(pix[-1][2])) if pix else None)
        if key not in self._icon_cache:
            self._icon_cache[key] = self._make_icon_pixbuf(info)
        return Gtk.Image.new_from_pixbuf(self._icon_cache[key])

    def _make_icon_pixbuf(self, info):
        lines_pb = self._load_lines_app_icon(info, 20)
        if lines_pb is not None:
            return lines_pb
        theme = Gtk.IconTheme.get_default()
        if info["icon_theme_path"] and os.path.isdir(info["icon_theme_path"]):
            theme = Gtk.IconTheme.new(); theme.append_search_path(info["icon_theme_path"])
        icon_name = info["icon_name"]
        if icon_name and os.path.isfile(icon_name):
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_name, 20, 20, True)
        if icon_name and theme.has_icon(icon_name):
            return theme.load_icon(icon_name, 20, Gtk.IconLookupFlags.FORCE_SIZE)
        if info["icon_pixmap"]:
            w, h, data = info["icon_pixmap"][0]
            data = bytes(data[:w * h * 4])
            rgba = bytearray(len(data))                # ARGB (network order) -> RGBA, without a Python loop
            rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4] = data[1::4], data[2::4], data[3::4], data[0::4]
            pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(rgba)), GdkPixbuf.Colorspace.RGB, True, 8, w, h, w * 4).scale_simple(20, 20, GdkPixbuf.InterpType.BILINEAR)
            return pb
        try:
            return theme.load_icon("application-x-executable", 20, Gtk.IconLookupFlags.FORCE_SIZE)
        except GLib.Error:
            return _render_lucide_glyph("app-window", "#e6eef3", 20)

    def _make_bat_img(self, bat, size=18):
        return _svg_icon([bat["icon"], "battery"], BAT_LOW_COLOR if bat.get("low") else BAT_COLOR, size)

    def _watch_upower(self):
        """Refresh the battery icon as soon as UPower reports a change (plug in/out, level)."""
        try:
            sysbus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return
        def changed(*_):
            GLib.timeout_add(300, lambda: (self.update_battery(), False)[1])   # let sysfs settle
        sysbus.signal_subscribe("org.freedesktop.UPower", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                None, None, Gio.DBusSignalFlags.NONE, changed, None)
        self._sysbus = sysbus

    def _show_bat_pct(self, bat):
        """The battery's percentage beside its icon in the open panel (red when low, as the icon)."""
        text = f"{bat['cap']}%"
        if bat.get("low"):
            self._bat_pct.set_markup(f'<span foreground="{BAT_LOW_COLOR}">{text}</span>')
        else:
            self._bat_pct.set_text(text)

    def update_battery(self):
        bat = get_battery()
        # the percentage changes far more often than the icon, so the tooltip is refreshed every time
        tip = battery_tooltip(bat)
        self.bat_top.set_tooltip_text(tip)
        if bat and getattr(self, "_bat_pct", None) is not None:
            self._show_bat_pct(bat)
        if getattr(self, "_bat_tray_btn", None) is not None:
            self._bat_tray_btn.set_tooltip_text(tip)
        sig = (bat["icon"], bat["top"], bat["low"]) if bat else None
        if sig == getattr(self, "_bat_sig", "unset"):
            return True
        self._bat_sig = sig
        for c in self.bat_top.get_children():
            self.bat_top.remove(c)
        self._bat_orb_on = bool(bat and bat["top"])
        self.bat_orb_ev.set_tooltip_text(tip)
        if self._bat_orb_on:
            self._bat_orb_pb = self._make_bat_img(bat, 17).get_pixbuf()
            self.bat_orb.queue_draw()
        if self.orb_row.get_visible() or not self._any_open():
            self.bat_orb_ev.set_visible(self._bat_orb_on)
            self.resize(1, 1)
        if bat:                     # always in the open panel's header; "top" decides the moon beside the orb
            box = Gtk.Box(spacing=4)
            b_img = self._make_bat_img(bat); b_img.set_margin_start(14); b_img.set_margin_top(2)
            box.pack_start(b_img, False, False, 0)
            self._bat_pct = Gtk.Label()                 # the percentage beside it
            self._bat_pct.set_name("bat-pct")
            self._bat_pct.set_valign(Gtk.Align.CENTER)
            box.pack_start(self._bat_pct, False, False, 0)
            self._show_bat_pct(bat)
            self.bat_top.add(box)
            self.bat_top.show_all()
        else:
            self.bat_top.hide()
        self.rebuild_tray()
        return True

    def _icons_changed(self):
        """An icon was drawn or chosen: the tray's again."""
        self._icon_cache.clear()
        self._tray_sig = None
        self.rebuild_tray()

    def rebuild_tray(self):
        if not hasattr(self, "watcher"): return
        bat = get_battery()
        sig = ((bat["icon"], bat["top"], bat["low"]) if bat else None,
               tuple((k, v["icon_name"], v["title"], hash(bytes(v["icon_pixmap"][-1][2])) if v["icon_pixmap"] else None)
                     for k, v in self.watcher.items.items()))
        if sig == self._tray_sig:
            return
        self._tray_sig = sig
        for c in self.flow.get_children(): self.flow.remove(c)
        widgets = []
        self._bat_tray_btn = None   # the battery is always beside the open panel's clock, never in the tray grid
        running = list(self.watcher.items.values()) if SET["tray_icons"] else []
        yours = self._pinned_apps(running)                        # yours first: they keep their places
        # (rows fill from the right: each five turned round, so yours read left to right in the order you gave)
        for info in [i for n in range(0, len(yours), 5) for i in reversed(yours[n:n + 5])]:
            try:
                img = self._make_icon_widget(info)
            except Exception as e:
                print(f"pill: icon for {info['id']!r} failed: {e}", file=sys.stderr)
                img = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
            btn = Gtk.EventBox(); btn.set_name("tray-item")
            btn.set_tooltip_text(info["title"])
            btn.add(img)
            btn.connect("button-press-event", self._on_pinned_click, info["app"])
            widgets.append(btn)
        for info in running:
            try:
                img = self._make_icon_widget(info)
            except Exception as e:      # one broken icon must not blank the whole tray
                print(f"pill: icon for {info.get('id') or info.get('title')!r} failed: {e}", file=sys.stderr)
                img = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
            btn = Gtk.EventBox(); btn.set_name("tray-item")
            btn.add(img)
            btn.connect("button-press-event", self._on_icon_click, info)
            widgets.append(btn)
        for i in range(0, len(widgets), 5):
            row = list(reversed(widgets[i:i+5]))
            for _ in range(5 - len(row)):
                self.flow.add(Gtk.Box())
            for w in row:
                self.flow.add(w)
        self.flow.show_all()
        self.flow.set_visible(bool(widgets))

    def _pinned_apps(self, running):
        """The apps you put in the tray (Orb-it → Time → Tray), as tray items. One that has a tray icon of its own
        showing is left out while it does, so it isn't there twice."""
        P, out = tray_names.plain, []
        own = {P(n) for i in running for n in (i["id"], i["title"], self.watcher._programs.get(i["bus"], "")) if n}
        for did in SET["pinned_tray"]:
            try:
                app = Gio.DesktopAppInfo.new(str(did))
            except TypeError:                                     # (not installed any more)
                continue
            exe = os.path.basename(app.get_executable() or "")
            if {P(app.get_name()), P(exe), P(app.get_startup_wm_class())} & own:
                continue
            icon = app.get_icon()
            out.append({"icon_name": icon.to_string() if icon else "", "id": str(did).removesuffix(".desktop"),
                        "title": app.get_name(), "icon_theme_path": "", "icon_pixmap": None, "app": app})
        return out

    @staticmethod
    def _pinned_windows(app):
        """(Hyprland, the app's open windows, last used first)."""
        try:
            import orb_desktop
            h, did = orb_desktop.hypr(), (app.get_id() or "").removesuffix(".desktop").lower()
            known = {x for x in (did, did.split(".")[-1], (app.get_startup_wm_class() or "").lower()) if x}
            wins = [c for c in (h.clients() if h else []) if c.get("mapped", True) and
                    {str(c.get("class", "")).lower(), str(c.get("initialClass", "")).lower()} & known]
            return h, sorted(wins, key=lambda c: c.get("focusHistoryID", 99))
        except Exception as e:                                    # (can't tell: as if none were open)
            print(f"pill: finding {app.get_id()}: {e}", file=sys.stderr)
            return None, []

    def _pinned_open(self, app, action=None):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        try:
            app.launch_action(action, ctx) if action else app.launch([], ctx)
        except GLib.Error as e:
            print(f"pill: couldn't open {app.get_id()}: {e.message}", file=sys.stderr)
        self.close_all_sections()

    def _ask_engine(self):
        """While the panel is open: FlowOS's Windows Engine's state, for its icon's menu."""
        if self.tray_open and winengine_menu.LAUNCHER in SET["pinned_tray"]:
            winengine_menu.refresh()
        return True

    def _on_pinned_click(self, w, ev, app):
        """Click: the app's window if it's open, else the app. Middle-click: the app again (a new window).
        Right-click: its menu."""
        if winengine_menu.is_engine(app):
            winengine_menu.repair()
        try:
            app = Gio.DesktopAppInfo.new(app.get_id()) or app     # (its launcher as it is now: it may have changed)
        except TypeError:
            pass
        if ev.button == 3:
            self._app_menu = self._pinned_menu(app)               # (kept while it's open)
            self._app_menu.popup_at_pointer(ev)
        elif ev.button == 2:
            self._pinned_open(app)
        elif ev.button == 1:
            h, wins = self._pinned_windows(app)
            if wins:
                h.focus_window(wins[0]["address"])
                self.close_all_sections()
            else:
                self._pinned_open(app)
        return True

    def _pinned_menu(self, app):
        """Its open windows, opening it, whatever else its launcher offers (a private window…), closing it, and
        taking it out of the tray."""
        menu = _style_menu(Gtk.Menu())
        menu.set_reserve_toggle_size(False)                       # (no empty room for tick marks)

        def add(words, fn):
            mi = Gtk.MenuItem(label=words)
            winengine_menu.short(mi)
            mi.connect("activate", lambda *_: fn())
            menu.append(mi)
        if winengine_menu.is_engine(app):
            winengine_menu.add_items(menu, _style_menu, self._pinned_open)
        h, wins = self._pinned_windows(app)
        for c in wins[:8]:
            add(str(c.get("title") or app.get_name()),
                lambda a=c["address"]: (h.focus_window(a), self.close_all_sections()))
        if wins:
            menu.append(Gtk.SeparatorMenuItem())
        actions = [(a, app.get_action_name(a)) for a in app.list_actions()]
        if not wins:
            add(f"Open {app.get_name()}", lambda: self._pinned_open(app))
        elif not any(tray_names.plain(n) in ("newwindow", "opennewwindow") for a in actions for n in a):
            add("New window", lambda: self._pinned_open(app))
        for a, words in actions:
            add(words, lambda a=a: self._pinned_open(app, a))
        menu.append(Gtk.SeparatorMenuItem())
        if wins:
            def close():
                for c in wins:
                    a = c["address"]
                    h.dispatch(f'hl.dsp.window.close({{ window = "address:{a}" }})', f"closewindow address:{a}")
            add("Close" if len(wins) == 1 else f"Close all {len(wins)} windows", close)
        add("Remove from tray", lambda: self._unpin(app.get_id()))
        menu.show_all()
        return menu

    def _unpin(self, did):
        """Out of the tray: in the settings file (Orb-it's list too), and here at once."""
        path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "time-orb",
                            "settings.json")
        try:
            with open(path) as f:
                d = json.load(f)
            d["pinned_tray"] = [x for x in d.get("pinned_tray") or [] if x != did]
            with open(path + ".tmp", "w") as f:
                json.dump(d, f, indent=1)
            os.replace(path + ".tmp", path)
        except (OSError, ValueError, AttributeError) as e:
            print(f"pill: couldn't save the tray: {e}", file=sys.stderr)
            return
        SET["pinned_tray"] = [x for x in SET["pinned_tray"] if x != did]
        self._tray_sig = None
        self.rebuild_tray()

    def _on_icon_click(self, w, ev, info):
        geo = self.place.monitor()[0].get_geometry()    # the screen it's open on
        sx, sy = int(geo.width - 100), 65
        def open_menu():
            if info.get("menu"):
                try:
                    popup_dbusmenu(self.watcher.bus, info["bus"], info["menu"], ev)
                    return
                except Exception:
                    pass
            try:
                self.watcher.bus.call_sync(info["bus"], info["path"], "org.kde.StatusNotifierItem", "ContextMenu", GLib.Variant("(ii)", (sx, sy)), None, Gio.DBusCallFlags.NONE, 500, None)
            except Exception:
                pass
        if ev.button == 3 or info.get("is_menu"):
            open_menu()
            return
        for method in ("Activate", "SecondaryActivate"):
            try:
                self.watcher.bus.call_sync(info["bus"], info["path"], "org.kde.StatusNotifierItem", method, GLib.Variant("(ii)", (sx, sy)), None, Gio.DBusCallFlags.NONE, 500, None)
                return
            except Exception:
                continue
        open_menu()

    def _todays_events(self):
        """With "Today's events" on, the selected day's events show as soon as the calendar opens."""
        if SET["todays_events"]:
            self.show_sched_for_date(*self.cal.get_date())
            self.sched_box.show_all()
        else:
            self.sched_box.hide()

    def _tick_clock(self):
        """Every second, just after the second changes (so the seconds never skip or lag)."""
        self.update_time()
        GLib.timeout_add(1005 - datetime.datetime.now().microsecond // 1000, self._tick_clock)
        return False

    def update_time(self):
        now = datetime.datetime.now()
        self.clock_lbl.set_text(now.strftime(CLOCK_FMT).lstrip("0") if not SET["clock_24h"] else now.strftime(CLOCK_FMT))
        minute = now.strftime("%H:%M")
        if minute != getattr(self, "_minute", None):
            self._minute = minute
            self.orb.queue_draw()
            self._orb_tooltip()
        return True

    def _place_corner(self, open_):
        """At its spot; closed, the orb sits TH.ORB_INSET further in: right where the open panel shows it."""
        if not open_:
            if getattr(self, "_drop", False) or getattr(self, "_v", self.place.v) != self.place.v \
                    or getattr(self, "_h", self.place.h) != self.place.h:
                self._orient()                            # closed: back to its own way round
            if getattr(self, "standin", None):
                self.standin.hide()
        self.place.apply(open_, v=getattr(self, "_v", None), h=getattr(self, "_h", None),
                         drop=getattr(self, "_drop", False))

    def _orient(self, v=None, h=None, drop=False):
        """Which way the panel opens: right (the orb on the left, the battery on the right) or left, down or up
        (the time row at the bottom, the sections above it). Toward the middle of the screen unless that's crowded
        (see _arrange). drop: past the row of orbs, with the orb left in the row (a stand-in)."""
        v, h = v or self.place.v, h or self.place.h
        right = h == "right"
        for b in (self.top_row, self._left_side, self._right_side, self.orb_row):
            SPOT.mirror_row(b, right)
        self.orb_row.set_halign(Gtk.Align.START if right else Gtk.Align.END)
        self._open_orb_ev.set_margin_start(TH.ORB_INSET if right else 0)
        self._open_orb_ev.set_margin_end(0 if right else TH.ORB_INSET)
        self.bat_top.set_margin_start(0 if right else 2)
        self.bat_top.set_margin_end(2 if right else 0)
        up = v == "up"
        if v != getattr(self, "_cur_v", "down"):          # (built opening down)
            SPOT.flip_column(self.box)
            self._cur_v = v
        for w in (self._open_orb_ev, self.bat_orb_ev):
            w.set_valign(Gtk.Align.END if up else Gtk.Align.START)
        self._open_orb_ev.set_margin_top(0 if up else TH.ORB_INSET)
        self._open_orb_ev.set_margin_bottom(TH.ORB_INSET if up else 0)
        self.cal_wrap.reorder_child(self.cal_sep, len(self.cal_wrap.get_children()) - 1 if up else 0)
        self._open_orb_ev.set_visible(not drop)
        self._v, self._h, self._drop = v, h, drop

    def _arrange(self):
        """Open toward the middle, else toward the other side, else past the row of orbs: whichever covers no
        other orb or open panel (placement.arrange)."""
        up, mirror = getattr(self, "_v", "down") == "up", getattr(self, "_h", "right") == "left"
        sizes, costs = self.sections.sizes(self, up, mirror)     # every way the sections can be arranged
        self._sent_sizes = {str(k): v for k, v in sizes.items()}
        layouts = getattr(self, "layouts", None)
        cur = layouts.want(True, sizes, costs=costs) if layouts else None   # the manager's answer (straight back)
        if cur is None:                                   # no manager: worked out here
            _mon, (W, H) = self.place.monitor()
            order = sorted(sizes, key=lambda k: costs.get(k, 0))
            v, h, drop, shape, rect = SPOT.arrange(self.place.spot or "t5", W, H, {k: sizes[k] for k in order},
                                                   SPOT.peers_on_screen(getattr(self, "link", None)))
            cur = {"v": v, "h": h, "drop": drop, "shape": shape, "rect": rect}
        self._apply_layout(cur)

    def _on_size(self, w, alloc):
        if self._any_open() and getattr(self, "_sent_sizes", None) and not getattr(self, "_resize_id", 0):
            self._resize_id = GLib.idle_add(self._size_changed)

    def _size_changed(self):
        """Its content grew or shrank (the weather came in, a section opened): tell the layout manager, so the
        panels around it make room (or close up) instead of overlapping."""
        self._resize_id = 0
        if not self._any_open():
            return False
        _m, nat = self.get_preferred_size()
        sent = self._sent_sizes.get(str(getattr(self, "_shape", None)))
        if sent is None or abs(nat.width - sent[0]) > 8 or abs(nat.height - sent[1]) > 8:
            self._arrange()
        return False

    def _apply_layout(self, e):
        """Where the layout manager puts the panel: which way it opens, past the row or not, and where."""
        if not self._any_open():
            return
        v, h, drop = e["v"], e["h"], e["drop"]
        rect = tuple(e["rect"]) if e.get("rect") else None
        if (v, h, drop) != (getattr(self, "_v", None), getattr(self, "_h", None), getattr(self, "_drop", False)):
            self._orient(v, h, drop)
        self.sections.apply(e.get("shape"), up=v == "up", mirror=h == "left")   # columns outward from the orb
        self._shape = e.get("shape")
        self._sync_dividers()
        self.resize(1, 1)
        self.place.apply(True, v=v, h=h, drop=drop, rect=rect)
        self._rect = rect
        if drop:
            if not getattr(self, "standin", None):
                self.standin = SPOT.StandIn(self, self._draw_orb, lambda e: self.close_all_sections() if e.button == 1 else None)
            self.standin.show(self.place)
        elif getattr(self, "standin", None):
            self.standin.hide()

    def update_moon(self):
        icon, tip = get_moon()
        self.luna_lbl.set_text(icon)
        self.luna_lbl.set_tooltip_text(tip)
        self._moon_tip = tip
        self.moon_frac = phase_fraction()
        self.orb.queue_draw()
        self.open_orb.queue_draw()
        self._orb_tooltip()
        return True

    def _weather_changed(self):
        self.orb.queue_draw()
        self.open_orb.queue_draw()
        self._orb_tooltip()
        if self.weather_box is not None and self.moon_open:
            self.refresh_weather_box()

    def _orb_weather(self):
        """The weather to draw on the orb, or None (then it's the moon, or nothing)."""
        return self.weather.now() if self.weather and SET["orb_shows"] in ("weather", "alternating") else None

    def _next_turn(self):
        """Alternating: hand over to the other one. With no weather yet, the moon stays."""
        nxt = "weather" if self.turn == "moon" else "moon"
        if nxt == "weather" and not self._orb_weather():
            return True
        self.fade_from, self.turn, self.fade_t0 = self.turn, nxt, time.monotonic()
        GLib.timeout_add(33, self._fade_step)
        self._orb_tooltip()
        return True

    def _fade_step(self):
        self.orb.queue_draw()
        self.open_orb.queue_draw()
        if time.monotonic() - self.fade_t0 >= FADE_S:
            self.fade_from = None
            return False
        return True

    def _draw_one(self, cr, cx, cy, r, which):
        if which == "weather":                             # the sky fills the orb; empty while there's no weather
            w = self._orb_weather()
            draw_sky(cr, cx, cy, r, w["sky"] if w else SKY_NONE, empty=not w)
        elif which == "moon":
            draw_moon(cr, cx, cy, MOON_R, self.moon_frac)

    def _moon_share(self):
        """How much of what's behind the time is the moon (0..1): the figures turn dark over it in light mode."""
        if not TH.LIGHT:
            return 0.0

        def dark_over(which):                              # the moon, no weather, or a pale sky: dark figures
            if which != "weather":
                return 1.0
            w = self._orb_weather()
            return 1.0 if not w or sky_is_light(w["sky"]) else 0.0
        if SET["orb_shows"] != "alternating":
            return dark_over(SET["orb_shows"])
        k = min(1.0, (time.monotonic() - self.fade_t0) / FADE_S) if self.fade_from else 1.0
        k = k * k * (3 - 2 * k)
        if not self.fade_from:
            return dark_over(self.turn)
        return dark_over(self.turn) * k + dark_over(self.fade_from) * (1 - k)

    def _draw_behind_time(self, cr, cx, cy, r):
        if SET["orb_shows"] != "alternating":
            self._draw_one(cr, cx, cy, r, SET["orb_shows"])
            return
        if self.turn == "weather" and not self._orb_weather():   # the weather went away: back to the moon
            self.turn, self.fade_from = "moon", None
        k = min(1.0, (time.monotonic() - self.fade_t0) / FADE_S) if self.fade_from else 1.0
        k = k * k * (3 - 2 * k)                            # eased in and out
        if k < 1.0:
            cr.push_group()
            self._draw_one(cr, cx, cy, r, self.fade_from)
            cr.pop_group_to_source()
            cr.paint_with_alpha(1 - k)
        cr.push_group()
        self._draw_one(cr, cx, cy, r, self.turn)
        cr.pop_group_to_source()
        cr.paint_with_alpha(k)

    def _orb_tooltip(self):
        today = datetime.datetime.now().strftime("%A, %B %-d")
        tip = getattr(self, "_moon_tip", "")
        w = self._orb_weather()
        if w:
            tip = f"{w['temp']}° · {w['words']}" + (f" · {w['place']}" if w["place"] else "")
            if SET["orb_shows"] == "alternating" and getattr(self, "_moon_tip", ""):
                tip = f"{tip}\n{self._moon_tip}"
        elif SET["orb_shows"] == "weather":
            tip = "Weather unavailable: " + ((self.weather.why if self.weather else "") or "no weather yet")
        self.orb.set_tooltip_text(f"{today}\n{tip}" if tip else today)
        self.open_orb.set_tooltip_text(f"{today}\n{tip}" if tip else today)

    # ---------------- the orb (closed state)
    def _draw_orb(self, w, cr):
        a = w.get_allocation()
        cx, cy = a.width / 2, a.height / 2
        cr.arc(cx, cy, ORB_R, 0, 2 * math.pi)
        cr.set_source_rgb(*ORB_BG)
        cr.fill()
        self._draw_behind_time(cr, cx, cy, ORB_R)
        now = datetime.datetime.now()
        draw_stacked_time(cr, cx, cy, now.strftime("%H") if SET["clock_24h"] else str(int(now.strftime("%I"))),
                          now.strftime("%M"), self._moon_share())
        return False

    def _draw_open_orb(self, w, cr):
        # just the moon (or the weather): the panel is behind it (a disc would poke out past the panel's corner)
        a = w.get_allocation()
        cx, cy = a.width / 2, a.height / 2
        if SET["orb_shows"] == "nothing":                  # the orb's spot, marked by its rim
            cr.arc(cx, cy, MOON_R, 0, 2 * math.pi)
            cr.set_source_rgba(*MOON_RIM)
            cr.set_line_width(1)
            cr.stroke()
        else:
            self._draw_behind_time(cr, cx, cy, MOON_R)
        return False

    def _draw_bat_orb(self, w, cr):
        a = w.get_allocation()
        cx, cy = a.width / 2, a.height / 2
        cr.arc(cx, cy, BAT_ORB / 2, 0, 2 * math.pi)
        cr.set_source_rgb(*ORB_BG)
        cr.fill()
        pb = self._bat_orb_pb
        if pb is not None:
            Gdk.cairo_set_source_pixbuf(cr, pb, cx - pb.get_width() / 2, cy - pb.get_height() / 2)
            cr.paint()
        return False

    def _show_sections(self, on):
        for r in (self.revealer, self.cal_revealer, self.moon_revealer):
            if not on:
                # collapse instantly so nothing is left mid-slide for next time
                r.set_transition_type(Gtk.RevealerTransitionType.NONE)
                r.set_reveal_child(False)
                r.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
            r.set_visible(on)

    def _any_open(self):
        return self.tray_open or self.cal_open or self.moon_open

    def _sync_mode(self, immediate=False):
        """Orb when everything is closed, the full panel when anything is open."""
        ctx = self.box.get_style_context()
        if self._any_open():
            self._place_corner(True)
            ctx.remove_class("orb")
            self.orb_row.hide()
            self.top_row.show()
            self._show_sections(True)
            self._arrange()
            return
        def to_orb():
            if self._any_open():
                return False
            if getattr(self, "layouts", None):
                self.layouts.want(False)
            self.sections.reset()
            self._place_corner(False)
            ctx.add_class("orb")
            self.top_row.hide()
            self._show_sections(False)           # collapsed sections still take up width
            self.orb_row.show()
            self.bat_orb_ev.set_visible(bool(getattr(self, "_bat_orb_on", False)))
            self.resize(1, 1)
            if getattr(self, "copies", None):
                self.copies.closed()             # (on another screen: back home, and its copy shows there again)
            return False
        to_orb()        # one step back to the orb, like the system orb (no slide up, then across)

    def _sync_dividers(self):
        """A line between sections, only where one comes under another in the same column."""
        first = self.sections.first_in_column if hasattr(self, "sections") else set()
        if hasattr(self, "cal_sep"):
            self.cal_sep.set_visible(self.tray_open and self.cal_revealer not in first)
        above = (self.tray_open or self.cal_open) and self.moon_revealer not in first
        if self.weather_box is not None:
            self.weather_box._sep.set_visible(above)
            above = True                                  # the moon phase comes under the weather
        if hasattr(self.moon_box, "_sep"):
            self.moon_box._sep.set_visible(above)

    def _sync_kb_mode(self):
        self._sync_dividers()
        self._sync_mode()
        active = self.tray_open or self.cal_open or self.moon_open
        if active and self.link and not self.is_active():
            self.link.opening()                   # the orb losing focus to us stays open
        keys = active and not (self.link and self.link.opened_by_hover())   # opened by the mouse: no keyboard
        orb_keyboard.keys(self, GtkLayerShell, keys)     # (a click elsewhere can still take it: see orb_keyboard)
        if keys:
            self.present()
        if self.link:
            self.link.announce()

    def on_pill_press(self, w, ev):
        if ev.button == 3:
            self.menu_guard = time.monotonic() + 1.0
        return False

    def _on_active_changed(self, w, _):
        if self.link:
            self.link.announce()
        if not w.is_active():
            self.on_focus_out(w, None)

    def _grab_focus(self):
        orb_keyboard.take(self, GtkLayerShell)
        self.present()

    def on_focus_out(self, w, ev):
        if is_menu_guarded() or time.monotonic() < self.menu_guard:
            return False
        if not self._any_open():
            return False
        if self.link:
            self.link.focus_lost()               # closes everything unless focus went to another orb
        else:
            self.close_all_sections()
        return False

    def close_all_sections(self):
        if self.tray_open:
            self.tray_open = False
            self.chev_lbl.set_text("⌄")
            self.chev_lbl.get_style_context().remove_class("open")
            self.revealer.set_reveal_child(False)
            self.refresh_media(False)
        if self.cal_open:
            self.cal_open = False
            self.cal_revealer.set_reveal_child(False)
            GLib.timeout_add(10, lambda: (self.cal_wrap.hide(), self.resize(1, 1), False)[2] if not self.cal_open else False)
        if self.moon_open:
            self.moon_open = False
            self.moon_revealer.set_reveal_child(False)
            GLib.timeout_add(10, lambda: (self.sky_box.hide(), self.resize(1, 1), False)[2] if not self.moon_open else False)
        self._sync_kb_mode()
        return False

    def _shortcut(self):
        """Super+F11: open on the screen the mouse is on (or close it there)."""
        if getattr(self, "copies", None):
            self.copies.shortcut()
        else:
            self.toggle_all()

    def start_copies(self):
        """The orb on every other screen it has a spot on (Orb-it's Placement map): a click on one opens the
        panel on that screen."""
        try:
            self.copies = SPOT.Copies(self, self.place, self._draw_orb, watch=self.orb, is_open=self._any_open,
                                     open_=self.toggle_all, close=self.close_all_sections,
                                     settle=lambda: self._place_corner(self._any_open()), inner=None)
        except Exception as e:                   # never a reason for the orb not to run on its own screen
            print("copies:", e, file=sys.stderr)
        return False

    def toggle_all(self):
        if not self.place.placed:
            return                                # no spot on this screen: nothing to open
        if self._any_open() and self.box.get_style_context().has_class("orb"):
            self.close_all_sections()            # thought a section was open while showing the orb: start clean
        if not self._any_open():
            self._show_sections(True)            # before they open, so they slide in
        self.menu_guard = time.monotonic() + 0.5
        any_open = self.tray_open or self.cal_open or self.moon_open
        target = not any_open
        if target != self.tray_open:
            self.on_toggle_tray(None, None)
        if target != self.cal_open:
            class _Ev: button = 1
            self.on_toggle_cal(None, _Ev())
        if target != self.moon_open and (SKY or self.moon_open):    # no Sky report: nothing to open there
            class _Ev: button = 1
            self.on_toggle_moon(None, _Ev())
        return False

    def on_toggle_moon(self, w, ev):
        if ev.button not in (1, 3):
            return False
        self.moon_open = not self.moon_open
        if self.moon_open:
            self.refresh_moon_box()
            if self.weather_box is not None:
                self.weather.fetch() if self.weather.now() is None else None    # offline before: try again now
                self.refresh_weather_box()
            self.sky_box.show_all(); self._sync_dividers()
            self.moon_revealer.set_reveal_child(True)
        else:
            self.moon_revealer.set_reveal_child(False)
            GLib.timeout_add(10, lambda: (self.sky_box.hide(), self.resize(1, 1), False)[2] if not self.moon_open else False)
        self._sync_kb_mode()
        return True

    def on_toggle_cal(self, w, ev):
        if ev.button != 1:
            return False
        self.cal_open = not self.cal_open
        if self.cal_open:
            now = datetime.datetime.now()
            self.cal.select_month(now.month - 1, now.year)
            self.cal.select_day(now.day)
            self.cal_wrap.show_all(); self._todays_events(); self._sync_dividers()
            self.cal_revealer.set_reveal_child(True)
        else:
            self.cal_revealer.set_reveal_child(False)
            GLib.timeout_add(10, lambda: (self.cal_wrap.hide(), self.resize(1, 1), False)[2] if not self.cal_open else False)
        self._sync_kb_mode()
        return True

    def on_toggle_tray(self, w, ev):
        self.tray_open = not self.tray_open
        ctx = self.chev_lbl.get_style_context()
        if self.tray_open:
            self._ask_engine()
            self.watcher.refresh_all(); self.refresh_controls(); self.refresh_media(True); self.chev_lbl.set_text("⌃"); ctx.add_class("open"); self.revealer.set_reveal_child(True)
        else:
            self.chev_lbl.set_text("⌄"); ctx.remove_class("open"); self.revealer.set_reveal_child(False); self.refresh_media(False)
        self._sync_kb_mode()

write_pidfile()
for _sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, _sig, lambda: (Gtk.main_quit(), False)[1])
_pill = CornerPill(); orb_watchdog.start("time-orb")
GLib.idle_add(_pill.start_copies)
try:                                      # windows kept clear of the orbs (Universe-all)
    import orb_keep_clear  # noqa: E402
    orb_keep_clear.start()
except ImportError:
    pass
Gtk.main()
