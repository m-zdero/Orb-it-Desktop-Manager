"""Weather for the Time orb: what's on the orb (if you pick weather) and the panel's Sky report.

From Open-Meteo (no account or key): the place you set in Orb-it (its name and coordinates, in the Time
orb's settings) goes to it, nothing else. Fetched every 30 minutes, in the background, and kept in
~/.cache/time-orb/weather.json, so a short loss of network changes nothing; weather older than 3 hours
counts as unavailable, and the orb shows an empty, muted sky until it's back. With no place picked, the
place is the system time zone's main city (from the system's own time-zone table, no network)."""
import datetime
import json
import os
import threading
import time
import urllib.parse
import urllib.request

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "time-orb", "weather.json")
EVERY = 30 * 60            # seconds between fetches
FRESH = 3 * 3600           # older than this: unavailable
API = "https://api.open-meteo.com/v1/forecast"

# WMO weather codes: (words, Lucide glyph by day, by night)
CODES = {
    0: ("Clear", "sun", "moon"), 1: ("Mainly clear", "sun", "moon"),
    2: ("Partly cloudy", "cloud-sun", "cloud-moon"), 3: ("Cloudy", "cloud", "cloud"),
    45: ("Fog", "cloud-fog", "cloud-fog"), 48: ("Freezing fog", "cloud-fog", "cloud-fog"),
    51: ("Light drizzle", "cloud-drizzle", "cloud-drizzle"), 53: ("Drizzle", "cloud-drizzle", "cloud-drizzle"),
    55: ("Heavy drizzle", "cloud-drizzle", "cloud-drizzle"), 56: ("Freezing drizzle", "cloud-drizzle", "cloud-drizzle"),
    57: ("Freezing drizzle", "cloud-drizzle", "cloud-drizzle"),
    61: ("Light rain", "cloud-rain", "cloud-rain"), 63: ("Rain", "cloud-rain", "cloud-rain"),
    65: ("Heavy rain", "cloud-rain", "cloud-rain"), 66: ("Freezing rain", "cloud-rain", "cloud-rain"),
    67: ("Freezing rain", "cloud-rain", "cloud-rain"),
    71: ("Light snow", "cloud-snow", "cloud-snow"), 73: ("Snow", "cloud-snow", "cloud-snow"),
    75: ("Heavy snow", "snowflake", "snowflake"), 77: ("Snow grains", "cloud-snow", "cloud-snow"),
    80: ("Showers", "cloud-sun-rain", "cloud-moon-rain"), 81: ("Showers", "cloud-rain", "cloud-rain"),
    82: ("Heavy showers", "cloud-rain", "cloud-rain"),
    85: ("Snow showers", "cloud-snow", "cloud-snow"), 86: ("Heavy snow showers", "snowflake", "snowflake"),
    95: ("Thunderstorm", "cloud-lightning", "cloud-lightning"), 96: ("Thunderstorm, hail", "cloud-lightning", "cloud-lightning"),
    99: ("Thunderstorm, hail", "cloud-lightning", "cloud-lightning"),
}


# The sky each kind of weather fills the orb with: (top, bottom) by day, then by night.
SKIES = {
    "clear": (("#4fa8e8", "#f5c96a"), ("#0b1636", "#2d4178")),
    "partly": (("#5b9fd6", "#c3cdd8"), ("#13203c", "#4b5872")),
    "cloudy": (("#6c7884", "#a8b2bc"), ("#2a3139", "#555f69")),
    "fog": (("#8d99a5", "#cfd6dc"), ("#3a434c", "#68727c")),
    "rain": (("#2e4d6c", "#5e8db0"), ("#16263a", "#36597a")),
    "snow": (("#9fc3e2", "#edf4fa"), ("#46607a", "#a9bfd3")),
    "storm": (("#2a2350", "#c9a24c"), ("#1a1533", "#6b5596")),
}
SKY_NONE = ("#2b3238", "#3a434b")                   # no weather to show: a muted, empty sky
try:
    import theme as _TH
    if _TH.LIGHT:
        SKY_NONE = ("#dde2e6", "#c9d0d6")                # light mode: a pale one
except Exception:
    _TH = None


def sky_kind(code):
    c = int(code) if code is not None else -1
    if c in (0, 1):
        return "clear"
    if c == 2:
        return "partly"
    if c == 3:
        return "cloudy"
    if c in (45, 48):
        return "fog"
    if c in (71, 73, 75, 77, 85, 86):
        return "snow"
    if c in (95, 96, 99):
        return "storm"
    if 51 <= c <= 67 or 80 <= c <= 82:
        return "rain"
    return "cloudy"


def sky_colours(kind, day=True):
    pair = SKIES.get(kind)
    return pair[0 if day else 1] if pair else SKY_NONE


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def sky_is_light(sky):
    """Whether a sky is pale enough that a dark icon reads better on it than a light one."""
    r, g, b = (a / 2 + b / 2 for a, b in zip(_rgb(sky[0]), _rgb(sky[1])))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55


def draw_sky(cr, cx, cy, r, sky, empty=False):
    """The weather as the colours of the sky filling a circle, top to bottom (SKIES). empty: no weather to
    show (no network, or no place yet): a muted sky with a dashed rim. The orb and the panel both use it."""
    import math
    import cairo
    top, bottom = sky
    g = cairo.LinearGradient(cx, cy - r, cx, cy + r)
    g.add_color_stop_rgb(0, *_rgb(top))
    g.add_color_stop_rgb(1, *_rgb(bottom))
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()
    sheen = cairo.RadialGradient(cx - r * 0.35, cy - r * 0.45, 0, cx - r * 0.35, cy - r * 0.45, r * 1.1)
    sheen.add_color_stop_rgba(0, 1, 1, 1, 0.16)    # a soft light from the top left, like the orbs' glass
    sheen.add_color_stop_rgba(1, 1, 1, 1, 0)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source(sheen)
    cr.fill()
    cr.arc(cx, cy, r - 0.5, 0, 2 * math.pi)
    rim = (0.1, 0.12, 0.14) if (_TH and _TH.LIGHT) else (0.90, 0.93, 0.95)
    cr.set_source_rgba(*rim, 0.35 if empty else 0.22)
    cr.set_line_width(1)
    if empty:
        cr.set_dash([2.5, 2.5])
    cr.stroke()
    cr.set_dash([])


ZONE_TABLES = ("/usr/share/zoneinfo/zone1970.tab", "/usr/share/zoneinfo/zone.tab")


def system_timezone():
    """The system's time zone, e.g. "America/Toronto" (or "")."""
    tz = os.environ.get("TZ", "").lstrip(":")
    if "/" in tz and not tz.startswith("/"):
        return tz
    try:
        link = os.path.realpath("/etc/localtime")
        if "zoneinfo/" in link:
            return link.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    try:
        return open("/etc/timezone").read().strip()
    except OSError:
        return ""


def _coord(text, deg_digits):
    sign = -1 if text[0] == "-" else 1
    t = text[1:]
    d, m, sec = int(t[:deg_digits]), int(t[deg_digits:deg_digits + 2]), int(t[deg_digits + 2:deg_digits + 4] or 0)
    return sign * (d + m / 60 + sec / 3600)


def place_from_timezone(tz=None):
    """A place for the weather from the system's time zone (no network): the zone's main city and the
    coordinates the system's own time-zone table gives it. {"name", "lat", "lon", "where", "from_tz"} or None."""
    tz = tz or system_timezone()
    if not tz:
        return None
    for table in ZONE_TABLES:
        try:
            lines = open(table, encoding="utf-8").read().splitlines()
        except OSError:
            continue
        for line in lines:
            if line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 3 and parts[2] == tz:
                c = parts[1]
                cut = max(c.rfind("+"), c.rfind("-"))
                try:
                    lat = _coord(c[:cut], 2)
                    lon = _coord(c[cut:], 3)
                except (ValueError, IndexError):
                    return None
                return {"name": tz.rsplit("/", 1)[-1].replace("_", " "), "lat": round(lat, 4), "lon": round(lon, 4),
                        "where": "from your time zone", "from_tz": True}
    return None


# ------------------------------------------------------------------ the computer's location (GeoClue)
GEOCLUE = "org.freedesktop.GeoClue2"
DESKTOP_ID = "org.customizations.TimeOrb"     # the orbs' name to the location service (its permission is for this)
LOCATION_CACHE = os.path.join(os.path.dirname(CACHE), "location.json")
GEOCLUE_CONF = "/etc/geoclue/conf.d/90-orbs-time-orb.conf"
GEOCLUE_CONF_TEXT = f"[{DESKTOP_ID}]\nallowed=true\nsystem=true\nusers=\n"


AGENTS = ("/usr/lib/geoclue-2.0/demos/agent", "/usr/libexec/geoclue-2.0/demos/agent")


def ensure_agent():
    """GeoClue answers nobody until a location agent runs in your session. GNOME and KDE have their own; Hyprland
    has none, so the one that comes with GeoClue is started (once; it stays until you log out).
    True if one is running or was started."""
    import subprocess
    try:
        if subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", r"geoclue-2\.0/demos/agent"],
                          capture_output=True, timeout=5).returncode == 0:
            return True
        path = next((a for a in AGENTS if os.access(a, os.X_OK)), None)
        if path is None:
            return False
        return subprocess.run(["setsid", "-f", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Locator:
    """Asks the system's location service (GeoClue) where this computer is, once, at city accuracy (enough for
    the weather). done(place, why): place {"name", "lat", "lon", "where", "accuracy"} or None, and why not:
    ("missing" | "denied" | "none" | "error", words to show)."""
    def __init__(self, done, timeout=30):
        from gi.repository import Gio
        self.Gio, self.done_cb, self.client, self.sub, self.finished, self.timer = Gio, done, None, 0, False, 0
        kind = Gio.BusType.SESSION if os.environ.get("ORBS_GEOCLUE_BUS") == "session" else Gio.BusType.SYSTEM
        try:
            self.bus = Gio.bus_get_sync(kind, None)
        except GLib.Error as e:
            msg = f"No system bus: {e.message}"
            GLib.idle_add(lambda: (self._end(None, ("error", msg)), False)[1])
            return
        self.agent = ensure_agent()
        self.timer = GLib.timeout_add_seconds(timeout, self._timeout)
        self.bus.call(GEOCLUE, "/org/freedesktop/GeoClue2/Manager", GEOCLUE + ".Manager", "CreateClient", None,
                      GLib.VariantType("(o)"), Gio.DBusCallFlags.NONE, 8000, None, self._client)

    @staticmethod
    def _why(err):
        m = getattr(err, "message", str(err))
        if "ServiceUnknown" in m or "not provided by any" in m:
            return ("missing", "The location service (GeoClue) isn't installed")
        low = m.lower()
        if "accessdenied" in low or "denied" in low or "not allowed" in low or "disabled" in low:
            return ("denied", "The location service hasn't allowed the orbs yet")
        return ("error", "The location service didn't answer: " + m.split(":")[-1].strip())

    def _client(self, bus, res):
        try:
            self.client = bus.call_finish(res).unpack()[0]
        except GLib.Error as e:
            why = self._why(e)
            if why[0] == "error" and not self.agent:
                why = ("error", "The location service needs its location agent, which isn't on this computer")
            self._end(None, why)
            return
        for name, value in (("DesktopId", GLib.Variant("s", DESKTOP_ID)),
                            ("RequestedAccuracyLevel", GLib.Variant("u", 4))):      # 4: city
            try:
                bus.call_sync(GEOCLUE, self.client, "org.freedesktop.DBus.Properties", "Set",
                              GLib.Variant("(ssv)", (GEOCLUE + ".Client", name, value)), None,
                              self.Gio.DBusCallFlags.NONE, 5000, None)
            except GLib.Error as e:
                self._end(None, self._why(e))
                return
        self.sub = bus.signal_subscribe(GEOCLUE, GEOCLUE + ".Client", "LocationUpdated", self.client, None,
                                        self.Gio.DBusSignalFlags.NONE, self._updated, None)
        bus.call(GEOCLUE, self.client, GEOCLUE + ".Client", "Start", None, None, self.Gio.DBusCallFlags.NONE,
                 15000, None, self._started)

    def _started(self, bus, res):
        try:
            bus.call_finish(res)
        except GLib.Error as e:
            why = self._why(e)
            if why[0] == "error" and "timeout" in e.message.lower() and not os.path.exists(GEOCLUE_CONF):
                why = ("denied", "The location service hasn't allowed the orbs yet")   # (the agent asked; no answer)
            self._end(None, why)

    def _updated(self, bus, sender, path, iface, signal, params, *_):
        new = params.unpack()[1]
        try:
            v = bus.call_sync(GEOCLUE, new, "org.freedesktop.DBus.Properties", "GetAll",
                              GLib.Variant("(s)", (GEOCLUE + ".Location",)), GLib.VariantType("(a{sv})"),
                              self.Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
            place = {"name": "Your location", "lat": round(float(v["Latitude"]), 4),
                     "lon": round(float(v["Longitude"]), 4), "accuracy": round(float(v.get("Accuracy", 0))),
                     "where": "from the location service"}
        except (GLib.Error, KeyError, TypeError, ValueError) as e:
            self._end(None, ("error", f"The location service sent something unexpected ({e})"))
            return
        self._end(place, None)

    def _timeout(self):
        self.timer = 0
        self._end(None, ("none", "The location service couldn't find this computer (is Wi-Fi on?)"))
        return False

    def _end(self, place, why):
        if self.finished:
            return
        self.finished = True
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.sub:
            self.bus.signal_unsubscribe(self.sub)
        if self.client:
            self.bus.call(GEOCLUE, self.client, GEOCLUE + ".Client", "Stop", None, None,
                          self.Gio.DBusCallFlags.NONE, 3000, None, None)
        if place:
            try:
                os.makedirs(os.path.dirname(LOCATION_CACHE), exist_ok=True)
                with open(LOCATION_CACHE, "w") as f:
                    json.dump({"at": time.time(), "place": place}, f)
            except OSError:
                pass
        self.done_cb(place, why)


def cached_location():
    """The last place the location service gave (or None)."""
    try:
        with open(LOCATION_CACHE) as f:
            p = json.load(f).get("place")
        return p if isinstance(p, dict) and "lat" in p and "lon" in p else None
    except (OSError, ValueError, AttributeError):
        return None


def describe(code, day=True):
    words, gd, gn = CODES.get(int(code) if code is not None else -1, ("Weather", "cloud", "cloud"))
    return words, (gd if day else gn)


class Weather:
    """now() -> the current weather, or None while there's none to show (see why). Listeners are called on
    the main loop whenever it changes."""
    def __init__(self, place, units="c", source=""):
        """source: "timezone", "location" (the location service) or "place" (the one picked); "" (settings from
        before there was a choice): the picked place if there is one, else the time zone."""
        picked = place if isinstance(place, dict) and "lat" in place and "lon" in place else None
        self.source = source or ("place" if picked else "timezone")
        self.units = "f" if units == "f" else "c"
        self.data, self.at, self.why, self.where_why = None, 0.0, "", ""
        self.listeners = []
        self._busy = False
        if self.source == "place" and picked:
            self.place = picked
        elif self.source == "location":
            self.place = cached_location() or place_from_timezone()      # until the location service answers
        else:
            self.place = place_from_timezone()
        self._load_cache()
        if self.source == "location":
            self.locate()
        elif self.place:
            self.fetch()
        if not self.place:
            self.why = "Pick a place for the weather in Orb-it (Time, Sky report)"
        GLib.timeout_add_seconds(EVERY, lambda: (self.locate() if self.source == "location" else self.fetch(), True)[1])

    def locate(self):
        """Ask the location service where we are, then fetch the weather there (or where we last were)."""
        def done(place, why):
            if place:
                self.place, self.where_why = place, ""
                self._load_cache()
            else:
                self.where_why = why[1] if why else ""
            if self.place:
                self.fetch()
            else:
                self.why = self.where_why or "No place for the weather"
                self._got(None, self.why)
        try:
            Locator(done)
        except Exception as e:
            done(None, ("error", str(e)))

    def _key(self):
        return [round(float(self.place["lat"]), 3), round(float(self.place["lon"]), 3), self.units] if self.place else None

    def _load_cache(self):
        try:
            with open(CACHE) as f:
                c = json.load(f)
            if c.get("key") == self._key():
                self.data, self.at = c.get("data"), float(c.get("at", 0))
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def fetch(self):
        if self._busy or not self.place:
            return
        self._busy = True
        q = {"latitude": self.place["lat"], "longitude": self.place["lon"], "timezone": "auto", "forecast_days": 3,
             "current": "temperature_2m,weather_code,is_day",
             "daily": "weather_code,temperature_2m_max,temperature_2m_min",
             "temperature_unit": "fahrenheit" if self.units == "f" else "celsius"}
        url = API + "?" + urllib.parse.urlencode(q)

        def work():
            data, why = None, ""
            try:
                with urllib.request.urlopen(url, timeout=12) as r:
                    data = json.loads(r.read().decode("utf-8"))
                if not isinstance(data, dict) or "current" not in data:
                    data, why = None, "The weather service sent something unexpected"
            except Exception:
                why = "No network: the weather will come back when it does"
            GLib.idle_add(lambda: (self._got(data, why), False)[1])
        threading.Thread(target=work, daemon=True).start()

    def _got(self, data, why):
        self._busy = False
        if data:
            self.data, self.at, self.why = data, time.time(), ""
            try:
                os.makedirs(os.path.dirname(CACHE), exist_ok=True)
                tmp = CACHE + ".tmp"
                with open(tmp, "w") as f:
                    json.dump({"key": self._key(), "at": self.at, "data": data}, f)
                os.replace(tmp, CACHE)
            except OSError:
                pass
        else:
            self.why = why
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:
                pass

    def now(self):
        """{"temp", "words", "glyph", "high", "low", "days": [(name, glyph, high, low)], "place", "age"} or None."""
        if not self.data or time.time() - self.at > FRESH:
            if self.data and not self.why:
                self.why = "No network: the weather will come back when it does"
            return None
        try:
            cur, daily = self.data["current"], self.data.get("daily") or {}
            day = bool(cur.get("is_day", 1))
            words, glyph = describe(cur.get("weather_code"), day)
            days = []
            for i, d in enumerate(daily.get("time") or []):
                if i == 0:
                    continue
                name = "Tomorrow" if i == 1 else datetime.date.fromisoformat(d).strftime("%A")
                code = daily["weather_code"][i]
                days.append((name, describe(code)[1], round(daily["temperature_2m_max"][i]),
                             round(daily["temperature_2m_min"][i]), sky_colours(sky_kind(code), True)))
            return {"temp": round(cur["temperature_2m"]), "words": words, "glyph": glyph, "day": day,
                    "sky": sky_colours(sky_kind(cur.get("weather_code")), day),
                    "high": round(daily["temperature_2m_max"][0]) if daily.get("temperature_2m_max") else None,
                    "low": round(daily["temperature_2m_min"][0]) if daily.get("temperature_2m_min") else None,
                    "days": days[:2], "place": (self.place or {}).get("name", ""), "age": time.time() - self.at,
                    "note": self.where_why}
        except (KeyError, TypeError, ValueError, IndexError):
            return None


def build_weather_box(weather, glyph_pixbuf):
    """The Sky report's weather: now, today's high and low, and the next two days, each icon on its sky.
    glyph_pixbuf(name, size, colour)."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_name("weather-box")
    sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    sep.set_name("moon-sep")
    box.pack_start(sep, False, False, 2)
    box._sep = sep
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.pack_start(body, False, False, 0)

    def img(name, size):
        pb = glyph_pixbuf(name, size)
        return Gtk.Image.new_from_pixbuf(pb) if pb is not None else Gtk.Image()

    def sky_icon(name, sky, d, empty=False):
        """The weather's icon on a disc of its sky, the same colours the orb fills with."""
        import gi as _gi
        _gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        light = sky_is_light(sky)
        pb = glyph_pixbuf(name, int(d * 0.62), "#1b2430" if light else "#ffffff")
        area = Gtk.DrawingArea()
        area.set_size_request(d, d)
        area.set_valign(Gtk.Align.CENTER)

        def draw(_w, cr):
            draw_sky(cr, d / 2, d / 2, d / 2 - 0.5, sky, empty)
            if pb is not None:
                Gdk.cairo_set_source_pixbuf(cr, pb, (d - pb.get_width()) / 2, (d - pb.get_height()) / 2)
                cr.paint()
            return False
        area.connect("draw", draw)
        return area

    def lbl(text, name, xalign=0.0):
        l = Gtk.Label(label=text)
        l.set_name(name)
        l.set_xalign(xalign)
        return l

    def refresh():
        for c in body.get_children():
            body.remove(c)
        w = weather.now()
        unit = "°"
        if not w:
            line = Gtk.Box(spacing=10)
            line.pack_start(sky_icon("cloud-off", SKY_NONE, 34, empty=True), False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            words.pack_start(lbl("Weather unavailable", "weather-now"), False, False, 0)
            why = lbl(weather.why or "No weather yet", "weather-sub")
            why.set_line_wrap(True)
            why.set_max_width_chars(30)
            words.pack_start(why, False, False, 0)
            line.pack_start(words, False, False, 0)
            body.pack_start(line, False, False, 0)
        else:
            line = Gtk.Box(spacing=10)
            line.pack_start(sky_icon(w["glyph"], w["sky"], 34), False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            words.pack_start(lbl(f"{w['temp']}{unit}  {w['words']}", "weather-now"), False, False, 0)
            hl = f"High {w['high']}{unit} · Low {w['low']}{unit}" if w["high"] is not None else ""
            words.pack_start(lbl(" · ".join(x for x in (hl, w["place"]) if x), "weather-sub"), False, False, 0)
            if w.get("note"):                       # the location service didn't answer: where it is instead
                n = lbl(f"{w['note']}; showing {w['place']}", "weather-sub")
                n.set_line_wrap(True)
                n.set_max_width_chars(30)
                words.pack_start(n, False, False, 0)
            line.pack_start(words, False, False, 0)
            body.pack_start(line, False, False, 0)
            for name, glyph, hi, lo, sky in w["days"]:
                r = Gtk.Box(spacing=8)
                r.pack_start(lbl(name, "weather-day"), True, True, 0)
                r.pack_start(sky_icon(glyph, sky, 20), False, False, 0)
                r.pack_start(lbl(f"{hi}{unit} / {lo}{unit}", "weather-day", 1.0), False, False, 0)
                body.pack_start(r, False, False, 0)
        body.show_all()

    refresh()
    return box, refresh
