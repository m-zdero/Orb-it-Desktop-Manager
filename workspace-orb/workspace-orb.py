#!/usr/bin/env python3
"""Workspace orb: a circle at the top centre showing the current virtual desktop as a
pattern of dots (1-9), each desktop in its own colour.

Click it (or Meta+F10 via toggle-workspace-orb.sh) to open a row of previews of every desktop
along the top of the screen. Click a preview to switch to that desktop.

Open:   arrows choose  ·  Enter switch  ·  1-9 jump  ·  Esc close
Closed: scroll on the orb to step through desktops

The previews are drawn from the window layout that the "workspace-orb" KWin script sends
over D-Bus; without it the orb still works, the previews just show no windows.

On Hyprland the workspaces and windows come from Hyprland's own sockets instead (orbs/common/orb_desktop.py):
workspaces 1 to the highest one in use, plus one empty one after it to start something new."""
import atexit, json, math, os, signal, sys, time
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, GtkLayerShell, Pango
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "orbs", "common"))
try:                                     # shared with the other orbs: orb_link, layout, theme
    import theme as TH  # noqa: E402
    import orb_watchdog  # noqa: E402  (restarts the orb if it ever freezes)
    import placement as SPOT  # noqa: E402
    try:
        import orb_layout as OL  # noqa: E402  (the layout manager: where every open panel goes)
    except ImportError:
        OL = None
except ImportError:
    sys.exit("This orb needs /customizations/orbs/common: restore the orbs backup (orbs-backup-*.tar.gz).")
try:
    from orb_link import OrbLink
except ImportError:
    OrbLink = None
try:                                     # KDE or Hyprland (orb_desktop.py: Hyprland's sockets)
    import orb_desktop as DT  # noqa: E402
except ImportError:
    DT = None
try:                                     # newer PyGObject moved unix signals to GLibUnix
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import GLibUnix
    _signal_add = GLibUnix.signal_add
except (ValueError, ImportError, AttributeError):
    _signal_add = GLib.unix_signal_add

# ------------------------------------------------------------------ look
BG = TH.color("background")
CARD_BG = TH.color("card")
FG = TH.color("text")
# one colour per desktop, picked to be easy to tell apart on a dark background
COLORS = (TH.workspace_colors() if hasattr(TH, "workspace_colors")     # your theme's, else the theme's hues
          else [TH.color(n) for n in ("blue", "green", "amber", "rose", "purple", "teal", "orange", "lime", "pink")])
# your workspace icons, on their 32 x 32 grid (dot radius 2)
DOTS = {
    1: [(16, 16)],
    2: [(16, 11), (16, 21)],
    3: [(16, 11), (11, 20), (21, 20)],
    4: [(8, 12), (16, 12), (24, 12), (16, 22)],
    5: [(4, 18), (10, 12), (16, 16), (22, 20), (28, 14)],
    6: [(13, 9), (19, 9), (9.5, 16), (22.5, 16), (6, 23), (26, 23)],
    7: [(8, 6), (24, 6), (11.5, 11.5), (20.5, 11.5), (16, 16), (16, 22), (16, 28)],
    8: [(16, 5.5), (23.5, 8.5), (8.5, 8.5), (26.5, 16), (5.5, 16), (23.5, 23.5), (8.5, 23.5), (16, 26.5)],
    9: [(16, 4), (10, 10), (22, 10), (4, 16), (16, 16), (28, 16), (10, 22), (22, 22), (16, 28)],
    10: [(16, 3.5), (27.89, 12.14), (23.35, 26.11), (8.65, 26.11), (4.11, 12.14), (19.64, 10.98), (21.9, 17.92), (16, 22.2), (10.1, 17.92), (12.36, 10.98)],   # a star
    11: [(16, 4), (10.5, 9.5), (21.5, 9.5), (5, 15), (27, 15), (16, 10), (16, 16), (16, 22), (16, 28), (10.5, 28), (21.5, 28)],   # an arrow
    12: [(5, 5), (12.3, 5), (19.7, 5), (27, 5), (5, 12.3), (27, 12.3), (5, 19.7), (27, 19.7), (5, 27), (12.3, 27), (19.7, 27), (27, 27)],   # a frame
    13: [(16, 16), (20, 20), (24, 24), (28, 28), (12, 20), (8, 24), (4, 28), (20, 12), (24, 8), (28, 4), (12, 12), (8, 8), (4, 4)],   # a cross
    14: [(26.05, 25.55), (19.13, 29.24), (11.33, 28.47), (5.28, 23.5), (3, 16), (5.28, 8.5), (11.33, 3.53), (19.13, 2.76), (26.05, 6.45), (15.69, 25.01), (12.24, 21.08), (11, 16), (12.24, 10.92), (15.69, 6.99)],   # a crescent moon
    15: [(16, 4.8), (13, 10.4), (19, 10.4), (10, 16), (16, 16), (22, 16), (7, 21.6), (13, 21.6), (19, 21.6), (25, 21.6), (4, 27.2), (10, 27.2), (16, 27.2), (22, 27.2), (28, 27.2)],   # a rack of billiard balls
    16: [(6.4, 6.4), (11.6, 6.4), (6.4, 11.6), (11.6, 11.6), (6.4, 20.4), (11.6, 20.4), (6.4, 25.6), (11.6, 25.6), (20.4, 6.4), (25.6, 6.4), (20.4, 11.6), (25.6, 11.6), (20.4, 20.4), (25.6, 20.4), (20.4, 25.6), (25.6, 25.6)],   # four leaves
    17: [(16, 16), (16, 9), (20.95, 11.05), (23, 16), (20.95, 20.95), (16, 23), (11.05, 20.95), (9, 16), (11.05, 11.05), (16, 2.5), (25.55, 6.45), (29.5, 16), (25.55, 25.55), (16, 29.5), (6.45, 25.55), (2.5, 16), (6.45, 6.45)],   # a sunburst
    18: [(16, 1.5), (20.19, 3.92), (24.37, 6.33), (28.56, 8.75), (28.56, 13.58), (28.56, 18.42), (28.56, 23.25), (24.37, 25.67), (20.19, 28.08), (16, 30.5), (11.81, 28.08), (7.63, 25.67), (3.44, 23.25), (3.44, 18.42), (3.44, 13.58), (3.44, 8.75), (7.63, 6.33), (11.81, 3.92)],   # a hexagon
    19: [(7.75, 2.2), (13.25, 2.2), (18.75, 2.2), (24.25, 2.2), (10.5, 6.8), (16, 6.8), (21.5, 6.8), (13.25, 11.4), (18.75, 11.4), (16, 16), (13.25, 20.6), (18.75, 20.6), (10.5, 25.2), (16, 25.2), (21.5, 25.2), (7.75, 29.8), (13.25, 29.8), (18.75, 29.8), (24.25, 29.8)],   # an hourglass
    20: [(18.33, 16), (13.02, 18.73), (16.46, 10.8), (19.76, 20.9), (9.11, 14.78), (22.53, 11.85), (13.82, 24.12), (11.83, 7.98), (25.04, 19.3), (6.6, 19.88), (20.53, 6.31), (19.35, 26.68), (5.91, 10.15), (27.84, 13.4), (8.77, 26.28), (14.33, 3.12), (26.25, 24.64), (2.21, 16.57), (26.06, 5.99), (15.33, 30.56)],   # a sunflower
}


def dot_radius(number):
    """Dot size in the 32-unit box: a little smaller from 10 up, so the dots never run together."""
    return 2.3 if number <= 9 else (2.0 if number <= 13 else 1.75 if number <= 19 else 1.6)
SET = TH.settings("workspace-orb", {
    "preview_w": 220,              # preview width; past one row they wrap to two, and only shrink if two rows don't fit
    "min_strip": True,             # the strip of minimised windows along the bottom of each preview
    "lines_icons": True,           # app icons from your Lines set first (off: each app's own icon)
}) if hasattr(TH, "settings") else {"preview_w": 220, "min_strip": True, "lines_icons": True}
CARD_W = max(120, min(400, SET["preview_w"]))
PAD_X = 32              # left + right padding of the open panel
ROW_GAP = 10
ROW_COST = 60           # the layout manager: each row of previews more than the whole width needs (as bad as 60 px
                        # further from the orb)
CARD_COST = 1           # and each px the cards are narrower
HEAD = "head:"          # a size with a header holding the orb (the panel against the edge, the orb in it)
HEAD_GAP = 10           # between the header and the previews
HEAD_EXTRA = 4 + TH.ORB + HEAD_GAP - 14   # how much taller the panel is with its header (padding as in the CSS)
TASKBAR_H = 20 if SET["min_strip"] else 0   # strip along the bottom of each preview for minimised windows
GAP = TH.GAP

CSS = f"""
window {{ background-color: transparent; }}
#container {{ background-color: {BG}; color: {FG}; border-radius: 22px; font-family: "Noto Sans", sans-serif; padding: 4px; }}
#container.open {{ border-radius: 20px; padding: 14px 16px 12px 16px; }}
#container.open.headed {{ padding: 4px 4px 12px 4px; }}
#container.open.headed-up {{ padding: 12px 4px 4px 4px; }}
#title {{ font-size: 15px; font-weight: 500; }}
#sub {{ font-size: 11px; color: rgba(230,238,243,0.55); }}
#ws-name {{ font-size: 12px; color: rgba(230,238,243,0.85); }}
#ws-count {{ font-size: 11px; color: rgba(230,238,243,0.45); }}
""".encode()

SERVICE = "org.customizations.WorkspaceOrb"
OBJ_PATH = "/WorkspaceOrb"
IFACE_XML = f"""<node><interface name="{SERVICE}">
  <method name="Update"><arg type="s" name="json" direction="in"/></method>
  <method name="Toggle"/>
</interface></node>"""
SCRIPT_NAME = "workspace-orb"
SCRIPT_JS = os.path.expanduser(f"~/.local/share/kwin/scripts/{SCRIPT_NAME}/contents/code/main.js")
VDM = ("org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager")

PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}", "workspace-orb.pid")
LINES_APPS = os.path.expanduser("~/.local/share/icons/Lines/scalable/apps")
GLYPH_FILES = [os.path.expanduser("~/.local/share/lines-icons/glyphs.json"),
               "/customizations/lines-icons/share/glyphs.json"]
APP_DIRS = [os.path.expanduser("~/.local/share/applications"), "/usr/local/share/applications",
            "/usr/share/applications", os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
            "/var/lib/flatpak/exports/share/applications"]
APP_WINDOW = ('<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M14 4v4"/>'
              '<path d="M18 4v4"/><path d="M2 8h20"/>')


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def color_for(index):
    return COLORS[index % len(COLORS)]


def rounded(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw_dots(cr, number, cx, cy, size, color, alpha=1.0):
    """The workspace icon for `number`, centred on (cx, cy), `size` px across."""
    r, g, b = rgb(color)
    cr.set_source_rgba(r, g, b, alpha)
    if number in DOTS:
        s = size / 32
        for x, y in DOTS[number]:
            cr.arc(cx + (x - 16) * s, cy + (y - 16) * s, max(dot_radius(number) * s, 1.5 if number <= 9 else 1.1),
                   0, 2 * math.pi)
            cr.fill()
    else:                                     # past 20: the number itself
        cr.select_font_face("Noto Sans", 0, 1)
        cr.set_font_size(size * 0.5)
        ext = cr.text_extents(str(number))
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy - ext.height / 2 - ext.y_bearing)
        cr.show_text(str(number))


# ------------------------------------------------------------------ app icons for the previews
class Icons:
    def __init__(self):
        self.cache, self.desktop_icons, self.glyphs = {}, {}, None

    def _desktop_icon(self, app_id):
        if app_id in self.desktop_icons:
            return self.desktop_icons[app_id]
        icon = None
        for d in APP_DIRS:
            path = os.path.join(d, app_id + ".desktop")
            if not os.path.isfile(path):
                continue
            try:
                in_main = False
                for line in open(path, encoding="utf-8", errors="replace"):
                    line = line.strip()
                    if line.startswith("["):
                        in_main = line == "[Desktop Entry]"
                    elif in_main and line.startswith("Icon="):
                        icon = line[5:].strip()
                        break
            except OSError:
                pass
            if icon:
                break
        self.desktop_icons[app_id] = icon
        return icon

    @staticmethod
    def _svg(svg_text, size):
        try:
            loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
            loader.set_size(size, size)
            loader.write(svg_text.encode())
            loader.close()
            return loader.get_pixbuf()
        except Exception:
            return None

    def _fallback(self, size):
        if self.glyphs is None:
            self.glyphs = {}
            for p in GLYPH_FILES:
                try:
                    self.glyphs = json.load(open(p))
                    break
                except Exception:
                    pass
        body = self.glyphs.get("app-window", APP_WINDOW)
        return self._svg(f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" '
                         f'fill="none" stroke="{FG}" stroke-width="1.75" stroke-linecap="round" '
                         f'stroke-linejoin="round">{body}</svg>', size)

    def get(self, win, size):
        app, cls = win.get("app") or "", win.get("cls") or ""
        key = (app, cls, size)
        if key in self.cache:
            return self.cache[key]
        names = []
        for cand in (app, cls, cls.lower()):
            if cand:
                ic = self._desktop_icon(cand)
                if ic:
                    names.append(ic)
        names += [n for n in (f"lines-{app}" if app else "", app, cls, cls.lower()) if n]
        pb = None
        for n in (names if SET["lines_icons"] else []):   # your Lines icons first
            p = os.path.join(LINES_APPS, n + ".svg")
            if os.path.isfile(p):
                try:
                    pb = self._svg(open(p).read().replace("currentColor", FG), size)
                except OSError:
                    pb = None
                if pb:
                    break
        if pb is None:
            theme = Gtk.IconTheme.get_default()
            for n in names:
                try:
                    if os.path.isabs(n) and os.path.isfile(n):
                        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(n, size, size, True)
                    elif theme.has_icon(n):
                        pb = theme.load_icon(n, size, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pb = None
                if pb:
                    break
        if pb is None:
            pb = self._fallback(size)
        self.cache[key] = pb
        return pb


# ------------------------------------------------------------------ the window
class WorkspaceOrb(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.open = False
        self.opened_at = 0.0
        self.desks = []          # [{"id", "name"}] in order
        self.cur = None          # current desktop id
        self.wins = []           # windows, bottom to top, from the KWin script
        self.screen_geo = None   # {"x","y","w","h"} of all screens together
        self.hover = -1
        self.sel = -1
        self.last_scroll = 0.0
        self.icons = Icons()
        self.cards = []
        self.layout = None      # (columns, card width, card height)

        GtkLayerShell.init_for_window(self)
        # KWin treats layer surfaces named "dock" as panels, so window borders stay put.
        GtkLayerShell.set_namespace(self, "dock")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.open = False
        self.place = SPOT.Place(self, "workspace")   # its spot (Orb-it's Placement map)
        self.place.apply(False)
        from placement import orb_zone            # (-1: on top of panels; Hyprland with a bar of yours: below it)
        GtkLayerShell.set_exclusive_zone(self, orb_zone())
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        prov = Gtk.CssProvider()
        prov.load_from_data(TH.css(CSS))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.set_name("container")
        self.add(self.box)

        # the orb
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(36, 36)
        self.orb.connect("draw", self._draw_orb)
        self.orb_ev = Gtk.EventBox()
        self.orb_ev.set_visible_window(False)
        self.orb_ev.set_above_child(True)
        self.orb_ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK
                               | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.orb_ev.add(self.orb)
        self.orb_ev.connect("button-press-event", self._on_orb_click)
        self.orb_ev.connect("scroll-event", self._on_scroll)
        self.box.pack_start(self.orb_ev, False, False, 0)

        # the header (when the previews open against their edge with the orb in them, like the other panels):
        # the orb exactly where it sits closed, and the titles beside it
        self.head = Gtk.Fixed()
        self.head.set_size_request(-1, TH.ORB)
        self.head_orb = Gtk.DrawingArea()
        self.head_orb.set_size_request(36, 36)
        self.head_orb.connect("draw", self._draw_orb)
        self.head_orb_ev = Gtk.EventBox()
        self.head_orb_ev.set_visible_window(False)
        self.head_orb_ev.set_above_child(True)
        self.head_orb_ev.set_size_request(TH.ORB, TH.ORB)
        self.head_orb_ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK
                                    | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.head_orb.set_halign(Gtk.Align.CENTER)
        self.head_orb.set_valign(Gtk.Align.CENTER)
        self.head_orb_ev.add(self.head_orb)
        self.head_orb_ev.connect("button-press-event", self._on_orb_click)
        self.head_orb_ev.connect("scroll-event", self._on_scroll)
        self.head_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.head_title = Gtk.Label(label="Workspaces", xalign=0)
        self.head_title.set_name("title")
        self.head_sub = Gtk.Label(label="", xalign=0)
        self.head_sub.set_name("sub")
        self.head_titles.pack_start(self.head_title, False, False, 0)
        self.head_titles.pack_start(self.head_sub, False, False, 0)
        self.head.put(self.head_orb_ev, 0, 0)
        self.head.put(self.head_titles, 0, 0)
        self.headed = False
        self.box.pack_start(self.head, False, False, 0)

        # the previews
        self.strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=ROW_GAP)
        self.box.pack_start(self.strip, False, False, 0)

        self.connect("notify::is-active", self._on_active)
        self.link = OrbLink("workspaces", lambda: self.set_open(False), self._grab_focus,
                            lambda: self.open, self.is_active, self._place) if OrbLink else None
        self.layouts = OL.Client("workspaces", self.place, self._apply_layout, self.link) if OL else None
        self.connect("key-press-event", self._on_key)
        if self.link and getattr(self.link, "keys", None) is not None:
            self.link.keys.enabled = False        # the desktops have their own keys (arrows, Tab, Enter, 1-9)
        _signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: (self._shortcut(), True)[1])
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            _signal_add(GLib.PRIORITY_DEFAULT, s, lambda: (Gtk.main_quit(), False)[1])

        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._export_service()
        self.hy = DT.hypr() if DT and DT.is_hyprland() else None
        self._hy_pending = 0
        if self.hy is not None:
            self.hy.listen(self._hypr_event)
            self._hypr_refresh()
        else:
            self._kde_watch()

        self.show_all()
        self.strip.hide()
        self.head.hide()
        if not self.place.placed:
            self.hide()                           # no spot on this screen
        self.resize(1, 1)

    def _kde_watch(self):
        self.bus.signal_subscribe(VDM[0], VDM[2], None, VDM[1], None, Gio.DBusSignalFlags.NONE,
                                  lambda *a: self._read_vdm(), None)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", "org.kde.KWin", Gio.DBusSignalFlags.NONE,
                                  lambda *a: GLib.timeout_add_seconds(2, lambda: (self._read_vdm(), False)[1]), None)
        self._read_vdm()
        GLib.timeout_add(600, lambda: (self._kick_script(), False)[1])

    # ---------------- Hyprland: data in (its event socket says what changed; its other socket says how things are)
    HY_EVENTS = {"workspace", "workspacev2", "createworkspace", "createworkspacev2", "destroyworkspace",
                 "destroyworkspacev2", "moveworkspace", "moveworkspacev2", "renameworkspace", "focusedmon",
                 "focusedmonv2", "activewindow", "activewindowv2", "openwindow", "closewindow", "movewindow",
                 "movewindowv2", "windowtitle", "windowtitlev2", "changefloatingmode", "fullscreen", "pin",
                 "monitoradded", "monitoraddedv2", "monitorremoved", "monitorremovedv2", "configreloaded"}

    def _hypr_event(self, ev, data):
        if ev == "workspacev2":                   # "3,3": the new current one, at once (the rest follows)
            wid = data.split(",", 1)[0].strip()
            if wid.lstrip("-").isdigit() and int(wid) > 0:
                self._set_current(wid)
        if ev in self.HY_EVENTS and not self._hy_pending:   # bursts (dragging a window): read once they settle
            self._hy_pending = GLib.timeout_add(120, self._hypr_refresh_later)

    def _hypr_refresh_later(self):
        self._hy_pending = 0
        self._hypr_refresh()
        return False

    def _hypr_refresh(self):
        hy = self.hy
        spaces = [w for w in hy.workspaces() if isinstance(w.get("id"), int) and w["id"] > 0]   # (special ones < 0)
        act_ws = hy.active_workspace()
        cur = act_ws.get("id") if isinstance(act_ws.get("id"), int) else None
        if not spaces and cur is None:
            return                                # Hyprland didn't answer: keep what we have
        names = {w["id"]: w.get("name") or "" for w in spaces}
        used = {w["id"] for w in spaces if w.get("windows")}
        top = max([1] + list(used) + ([cur] if cur else []))
        top = min(top + 1, len(DOTS))             # one empty one after the last in use, for something new
        desks = []
        for i in range(1, top + 1):
            n = names.get(i, "")
            desks.append({"id": str(i), "name": "" if n in ("", str(i)) else n})
        aw = hy.active_window().get("address")
        wins = []
        for c in hy.clients():
            ws = (c.get("workspace") or {}).get("id")
            if not c.get("mapped", True) or not isinstance(ws, int) or ws <= 0:
                continue
            at, size = c.get("at") or [0, 0], c.get("size") or [0, 0]
            wins.append({"cap": c.get("title") or "", "cls": c.get("class") or "",
                         "app": c.get("initialClass") or c.get("class") or "", "all": bool(c.get("pinned")),
                         "desks": [str(ws)], "x": at[0], "y": at[1], "w": size[0], "h": size[1],
                         "min": bool(c.get("hidden")), "act": c.get("address") == aw,
                         "_order": (bool(c.get("floating")), -(c.get("focusHistoryID") or 0))})
        wins.sort(key=lambda w: w.pop("_order"))  # bottom to top: tiled under floating, last used on top
        screen = None
        geos = []
        for m in hy.monitors():
            sc = m.get("scale") or 1
            w, h = (m.get("width") or 0) / sc, (m.get("height") or 0) / sc
            if (m.get("transform") or 0) % 2:
                w, h = h, w
            geos.append((m.get("x") or 0, m.get("y") or 0, w, h))
        if geos:
            x0, y0 = min(g[0] for g in geos), min(g[1] for g in geos)
            x1, y1 = max(g[0] + g[2] for g in geos), max(g[1] + g[3] for g in geos)
            screen = {"x": x0, "y": y0, "w": round(x1 - x0), "h": round(y1 - y0)}
        self._apply_snapshot({"desks": desks, "cur": str(cur) if cur else "", "screen": screen, "wins": wins})

    # ---------------- D-Bus: data in
    def _export_service(self):
        node = Gio.DBusNodeInfo.new_for_xml(IFACE_XML)
        self.bus.register_object(OBJ_PATH, node.interfaces[0], self._on_call, None, None)
        Gio.bus_own_name_on_connection(self.bus, SERVICE,
                                       Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT | Gio.BusNameOwnerFlags.REPLACE,
                                       None, None)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        if method == "Update":
            try:
                self._apply_snapshot(json.loads(params.unpack()[0]))
            except Exception as e:
                print(f"workspace-orb: bad update: {e}", file=sys.stderr)
            inv.return_value(None)
        elif method == "Toggle":
            GLib.idle_add(lambda: (self.toggle(), False)[1])
            inv.return_value(None)

    def _apply_snapshot(self, data):
        self.wins = data.get("wins") or []
        self.screen_geo = data.get("screen") or self.screen_geo
        if data.get("desks"):
            self._set_desks([{"id": d["id"], "name": d.get("name") or ""} for d in data["desks"]])
        if data.get("cur"):
            self._set_current(data["cur"])
        self._redraw_cards()

    def _read_vdm(self):
        if getattr(self, "hy", None) is not None:
            self._hypr_refresh()
            return
        def done(conn, res):
            try:
                props = conn.call_finish(res).unpack()[0]
            except GLib.Error:
                return
            desks = sorted(props.get("desktops") or [], key=lambda d: d[0])
            if desks:
                self._set_desks([{"id": d[1], "name": d[2]} for d in desks])
            if props.get("current"):
                self._set_current(props["current"])
        self.bus.call(VDM[0], VDM[1], "org.freedesktop.DBus.Properties", "GetAll",
                      GLib.Variant("(s)", (VDM[2],)), GLib.VariantType("(a{sv})"),
                      Gio.DBusCallFlags.NONE, 1500, None, done)

    def _kick_script(self):
        """Restart the KWin helper so it sends a snapshot right away (it also sends one every 5 s)."""
        if getattr(self, "hy", None) is not None or not os.path.isfile(SCRIPT_JS):
            return
        def call(method, args, then=None):
            def done(conn, res):
                try:
                    conn.call_finish(res)
                except GLib.Error:
                    pass
                if then:
                    then()
            self.bus.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", method, args, None,
                          Gio.DBusCallFlags.NONE, 3000, None, done)
        call("unloadScript", GLib.Variant("(s)", (SCRIPT_NAME,)),
             lambda: call("loadScript", GLib.Variant("(ss)", (SCRIPT_JS, SCRIPT_NAME)),
                          lambda: call("start", None)))

    def _set_desks(self, desks):
        if [d["id"] for d in desks] != [d["id"] for d in self.desks] or \
                [d["name"] for d in desks] != [d["name"] for d in self.desks]:
            self.desks = desks
            self._build_cards()
        self.orb.queue_draw()
        # one workspace: nothing to switch between, so the orb stays out of sight until there are more
        alone = len(self.desks) == 1 and not self.open
        if alone and self.get_visible():
            self.hide()
        elif not alone and not self.get_visible() and self.place.placed:
            self.show()

    def _set_current(self, did):
        if did != self.cur:
            self.cur = did
            self.orb.set_tooltip_text(self._name(self._index(did)))
            self.orb.queue_draw()
            self._redraw_cards()

    def _index(self, did):
        for i, d in enumerate(self.desks):
            if d["id"] == did:
                return i
        return -1

    def _name(self, i):
        if 0 <= i < len(self.desks):
            return self.desks[i]["name"] or (f"Workspace {i + 1}" if getattr(self, "hy", None) else f"Desktop {i + 1}")
        return ""

    # ---------------- D-Bus: switching
    def switch_to(self, i):
        if not (0 <= i < len(self.desks)):
            return
        did = self.desks[i]["id"]
        if self.hy is not None:
            self.hy.focus_workspace(int(did))
            self._set_current(did)
            return
        def done(conn, res):
            try:
                conn.call_finish(res)
            except GLib.Error:      # older KWin: switch by number instead
                self.bus.call("org.kde.KWin", "/KWin", "org.kde.KWin", "setCurrentDesktop",
                              GLib.Variant("(i)", (i + 1,)), None, Gio.DBusCallFlags.NONE, 1500, None, None)
        self.bus.call(VDM[0], VDM[1], "org.freedesktop.DBus.Properties", "Set",
                      GLib.Variant("(ssv)", (VDM[2], "current", GLib.Variant("s", did))), None,
                      Gio.DBusCallFlags.NONE, 1500, None, done)
        self._set_current(did)

    # ---------------- the orb
    def _draw_orb(self, w, cr):
        a = w.get_allocation()
        cx, cy = a.width / 2, a.height / 2
        i = self._index(self.cur)
        col = color_for(i) if i >= 0 else FG
        r, g, b = rgb(col)
        cr.set_line_width(1.5)
        cr.set_source_rgba(r, g, b, 0.35)
        cr.arc(cx, cy, 16.5, 0, 2 * math.pi)
        cr.stroke()
        if i >= 0:
            draw_dots(cr, i + 1, cx, cy, 25, col)
        return False

    def _on_orb_click(self, w, ev):
        if ev.button == 1:
            self.toggle()
        return True

    def _on_scroll(self, w, ev):
        now = time.monotonic()
        if now - self.last_scroll < 0.25 or not self.desks:
            return True
        step = 0
        if ev.direction == Gdk.ScrollDirection.UP:
            step = -1
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            step = 1
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = ev.get_scroll_deltas()
            if ok and abs(dy) >= 0.3:
                step = 1 if dy > 0 else -1
        if step:
            self.last_scroll = now
            i = self._index(self.cur)
            self.switch_to(max(0, min(len(self.desks) - 1, i + step)))
        return True

    # ---------------- the previews
    def _monitor_geo(self):
        try:
            return self.place.monitor()[0].get_geometry()     # the screen it's on (or about to open on)
        except Exception:
            disp = Gdk.Display.get_default()
            mon = disp.get_monitor_at_window(self.get_window()) if self.get_window() is not None else None
            return (mon or disp.get_primary_monitor() or disp.get_monitor(0)).get_geometry()

    def _compute_layout(self, span=None):
        """(columns, card width, card height, left x). The previews stay clear of the other orbs, open or closed,
        and on the screen: one row when the cards fit at a good size, else the fewest rows that keep them a good
        size, shrinking them only as much as the screen needs (wider than it is high: rows before tiny cards)."""
        mg = self._monitor_geo()
        W, H = mg.width, mg.height
        n = max(1, len(self.desks))
        corner = TH.MARGIN + TH.ORB_INSET + TH.ORB + GAP      # a closed orb in a top corner, with room to breathe
        spot = self.place.spot or "t3"
        if spot[0] in "lr":                                    # on a side: one column down that side
            return self._side_layout(W, H, n)
        cx = SPOT.orb_xy(spot, W, H)[0] + TH.ORB / 2         # the orb's centre: the previews open around it
        free_l, free_r = TH.MARGIN, W - TH.MARGIN
        if span is None and getattr(self, "layouts", None) and self.layouts.current:
            span = self._managed_span(W, H)               # where the layout manager put the previews
        if span is not None:
            free_l, free_r = span
            cx = (free_l + free_r) / 2
        for _name, (rx, ry, rw, rh) in ((self.link.peer_rects() if self.link else {}).items() if span is None
                                        else ()):
            # the previews open in a row just past the orbs on this edge, so only an open panel that reaches
            # into that row is in the way (not the closed orbs beside it)
            if spot == SPOT.CENTRE:                            # the previews just below the orb: what reaches there
                oy = SPOT.orb_xy(spot, W, H)[1]
                near = ry < oy + TH.ORB + GAP + 200 and ry + rh > oy
            else:
                near = ry + rh > corner + 20 if spot[0] == "t" else ry < H - corner - 20
            if not near or rh <= TH.ORB + 2 * TH.ORB_INSET:
                continue
            if rx + rw / 2 < cx:
                free_l = max(free_l, rx + rw + GAP)            # an orb (or its open panel) to the left
            else:
                free_r = min(free_r, rx - GAP)                 # and to the right
        left, right = free_l, W - free_r
        avail = max(240, free_r - free_l)
        sg = self.screen_geo
        aspect = (sg["h"] / sg["w"]) if sg and sg.get("w") else (H / max(1, W))
        name_h = 26                                            # the dots and name under each preview
        avail_h = H - 2 * corner - 26                          # between the rows of orbs at the top and bottom
        good = min(CARD_W, 150)                                # smaller than this: another row first

        def card_w(cols):
            return min(CARD_W, int((avail - PAD_X - (cols - 1) * GAP) / cols))

        def height(rows, cw):
            return rows * (int(cw * aspect) + TASKBAR_H + name_h) + (rows - 1) * ROW_GAP

        cols = cw = None
        for rows in range(1, n + 1):
            c = math.ceil(n / rows)
            w = card_w(c)
            if w >= good and height(math.ceil(n / c), w) <= avail_h:
                cols, cw = c, w
                break
        if cols is None:                                       # no good size fits: the biggest cards that do
            best = None
            for rows in range(1, n + 1):
                c = math.ceil(n / rows)
                w = card_w(c)
                while w > 40 and height(math.ceil(n / c), w) > avail_h:
                    w -= 4
                if best is None or w > best[1]:
                    best = (c, w)
            cols, cw = best
        total = PAD_X + cols * cw + (cols - 1) * GAP
        x = int(cx - total / 2)                                # centred on the orb if that's clear of the others
        if x < free_l or x + total > free_r:
            x = free_l + max(0, (avail - total) // 2)
        return cols, cw, int(cw * aspect) + TASKBAR_H, x

    def _size_costs(self, mg):
        """What each size costs against the previews at their best (the whole width): each row more than that,
        and cards made smaller. One row of good-sized cards is how they're meant to look; two is the next best."""
        full = mg.width - 2 * TH.MARGIN
        widths = {f"w{p}": int(full * p / 100) for p in (100, 66, 50, 33)}
        widths["wfit"] = int(mg.width - 2 * (TH.MARGIN + TH.ORB + 2 * TH.ORB_INSET + GAP))
        n = max(1, len(self.desks))
        shape = {}
        for k, w in widths.items():
            cols, cw, _ch, _x = self._compute_layout(span=(0, w))
            shape[k] = (math.ceil(n / cols), cw)
        rows0, cw0 = shape["w100"]
        return {k: ROW_COST * max(0, rows - rows0) + CARD_COST * max(0, cw0 - cw) for k, (rows, cw) in shape.items()}

    def _size_for(self, width):
        """(width, height) of the previews laid out in this much width."""
        cols, cw, ch, _x = self._compute_layout(span=(0, width))
        rows = math.ceil(max(1, len(self.desks)) / cols)
        return PAD_X + cols * cw + (cols - 1) * GAP, rows * (ch + 26) + (rows - 1) * ROW_GAP + 26

    def _managed_span(self, W, H):
        e = self.layouts.current
        if e.get("rect"):
            x, _y, w, _h = e["rect"]
        else:
            w, hh = self._sizes.get(str(e.get("shape")), (W - 2 * TH.MARGIN, 0))
            x = SPOT.panel_rect(self.place.spot, W, H, w, hh, v=e["v"], hd=e["h"], drop=True)[0]
        return x, x + w

    def _want(self):
        """Tell the layout manager the sizes the previews could take: the whole width, two thirds, half, a third
        (on a side of the screen: the one column, so the other panels open beside it, not under it)."""
        if not getattr(self, "layouts", None):
            return
        if (self.place.spot or "t3")[0] in "lr":
            cols, cw, ch, _x = self._compute_layout()
            rows = math.ceil(max(1, len(self.desks)) / cols)
            self._sizes = {None: (PAD_X + cols * cw + (cols - 1) * GAP,
                                  rows * (ch + 26) + (rows - 1) * ROW_GAP + 26)}
            self.layouts.want(True, self._sizes, drop_only=True)
            return
        mg = self._monitor_geo()
        full = mg.width - 2 * TH.MARGIN
        self._sizes = {f"w{p}": self._size_for(int(full * p / 100)) for p in (100, 66, 50, 33)}
        # and between the side rows of orbs (clear of the corners), for a clean line along the sides
        self._sizes["wfit"] = self._size_for(int(mg.width - 2 * (TH.MARGIN + TH.ORB + 2 * TH.ORB_INSET + GAP)))
        costs = self._size_costs(mg)
        for k in list(self._sizes):                       # and each with a header holding the orb, against the edge
            w, hh = self._sizes[k]
            self._sizes[HEAD + k] = (w, hh + HEAD_EXTRA)
            costs[HEAD + k] = costs.get(k, 0)
        self.layouts.want(True, self._sizes, drop_only=True, costs=costs)

    def _apply_layout(self, e):
        if self.open:
            self._place()

    def _side_layout(self, W, H, n):
        """On a side of the screen: the previews in a column (two if one won't fit), centred top to bottom."""
        sg = self.screen_geo
        aspect = (sg["h"] / sg["w"]) if sg and sg.get("w") else (H / max(1, W))
        avail_h = H - 2 * (TH.MARGIN + TH.ORB + GAP)
        for cols in (1, 2, 3):
            rows = math.ceil(n / cols)
            cw = min(CARD_W, 220)
            while cw > 60 and rows * (int(cw * aspect) + TASKBAR_H + 26) + (rows - 1) * ROW_GAP > avail_h:
                cw -= 4
            if cw >= 120 or cols == 3:
                break
        return cols, cw, int(cw * aspect) + TASKBAR_H, None

    def _build_cards(self):
        for c in self.strip.get_children():
            self.strip.remove(c)
        self.cards = []
        cols, cw, ch, _x = self._compute_layout()
        self.layout = (cols, cw, ch)
        for i, _ in enumerate(self.desks):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            da = Gtk.DrawingArea()
            da.set_size_request(cw, ch)
            da.connect("draw", self._draw_card, i)
            col.pack_start(da, False, False, 0)
            row = Gtk.Box(spacing=6)
            dots = Gtk.DrawingArea()
            dots.set_size_request(20, 20)
            dots.connect("draw", lambda w, cr, i=i: draw_dots(cr, i + 1, 10, 10, 20, color_for(i)) or False)
            row.pack_start(dots, False, False, 0)
            name = Gtk.Label(xalign=0)
            name.set_name("ws-name")
            name.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(name, True, True, 0)
            count = Gtk.Label(xalign=1)
            count.set_name("ws-count")
            row.pack_end(count, False, False, 0)
            col.pack_start(row, False, False, 0)
            ev = Gtk.EventBox()
            ev.set_visible_window(False)
            ev.set_above_child(True)
            ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                          | Gdk.EventMask.LEAVE_NOTIFY_MASK)
            ev.add(col)
            ev.connect("button-press-event", self._on_card_click, i)
            ev.connect("enter-notify-event", lambda *a, i=i: self._set_hover(i))
            ev.connect("leave-notify-event", lambda *a, i=i: self._set_hover(-1) if self.hover == i else None)
            r = i // cols
            while len(self.strip.get_children()) <= r:     # one centred row of cards per line
                row_box = Gtk.Box(spacing=GAP)
                row_box.set_halign(Gtk.Align.CENTER)
                self.strip.pack_start(row_box, False, False, 0)
            self.strip.get_children()[r].pack_start(ev, False, False, 0)
            self.cards.append({"da": da, "name": name, "count": count, "ev": ev})
        if self.open:
            self.strip.show_all()
        self._redraw_cards()
        self.resize(1, 1)

    def _windows_on(self, did):
        return [w for w in self.wins if w.get("all") or did in (w.get("desks") or [])]

    def _redraw_cards(self):
        if self.cards and self._compute_layout()[:3] != self.layout:
            GLib.idle_add(lambda: (self._place() if self.open else self._build_cards(), False)[1])   # layout changed
            return
        for i, c in enumerate(self.cards):
            if i >= len(self.desks):
                break
            did = self.desks[i]["id"]
            current = did == self.cur
            name = GLib.markup_escape_text(self._name(i))
            if current:
                name = f'<span foreground="{color_for(i)}" weight="bold">{name}</span>'
            c["name"].set_markup(name)
            n = len(self._windows_on(did))
            c["count"].set_text("" if n == 0 else (f"{n} window" if n == 1 else f"{n} windows"))
            c["da"].queue_draw()
        if self.headed:
            self._sync_head()

    def _set_hover(self, i):
        self.hover = i
        if i >= 0:                       # the card under the mouse is the chosen one: Enter switches to it
            self.sel = i
        for c in self.cards:
            c["da"].queue_draw()

    def _draw_card(self, w, cr, i):
        if i >= len(self.desks):
            return False
        a = w.get_allocation()
        W, H = a.width, a.height
        did = self.desks[i]["id"]
        col = color_for(i)
        r, g, b = rgb(col)
        current = did == self.cur
        lit = i == self.hover or i == self.sel

        # card
        rounded(cr, 1, 1, W - 2, H - 2, 10)
        cr.set_source_rgb(*rgb(CARD_BG))
        cr.fill_preserve()
        cr.save()
        cr.clip()

        sg = self.screen_geo
        wins = self._windows_on(did)
        shown = [x for x in wins if not x.get("min")]
        mins = [x for x in wins if x.get("min")]
        AH = H - TASKBAR_H                                   # area for open windows

        if sg and sg.get("w") and shown:
            pad = 6
            s = min((W - 2 * pad) / sg["w"], (AH - 2 * pad) / sg["h"])
            ox = (W - sg["w"] * s) / 2 - sg["x"] * s
            oy = (AH - sg["h"] * s) / 2 - sg["y"] * s
            cr.save()
            cr.rectangle(0, 0, W, AH)
            cr.clip()
            for x in shown:                                   # bottom to top
                rx, ry, rw, rh = ox + x["x"] * s, oy + x["y"] * s, x["w"] * s, x["h"] * s
                rounded(cr, rx + 0.5, ry + 0.5, rw - 1, rh - 1, 4)
                cr.set_source_rgb(*rgb(BG))
                cr.fill_preserve()
                cr.set_source_rgba(r, g, b, 0.10)
                cr.fill_preserve()
                active = current and x.get("act")
                cr.set_source_rgba(r, g, b, 0.95 if active else 0.6)
                cr.set_line_width(1.6 if active else 1.1)
                cr.stroke()
                size = int(max(0, min(28, min(rw, rh) * 0.45)))
                if size >= 10:
                    pb = self.icons.get(x, size)
                    if pb is not None:
                        Gdk.cairo_set_source_pixbuf(cr, pb, rx + (rw - size) / 2, ry + (rh - size) / 2)
                        cr.paint_with_alpha(0.95)
            cr.restore()
        elif not shown:
            draw_dots(cr, i + 1, W / 2, AH / 2, min(W, AH) * 0.42, col, 0.22)

        # taskbar: its own strip along the bottom, with minimised windows centred in it
        if TASKBAR_H:
            cr.rectangle(0, AH, W, TASKBAR_H)
            cr.set_source_rgba(0, 0, 0, 0.06 if TH.LIGHT else 0.18)
            cr.fill()
            cr.set_source_rgba(*TH.faint(0.08))
            cr.set_line_width(1)
            cr.move_to(6, AH + 0.5)
            cr.line_to(W - 6, AH + 0.5)
            cr.stroke()
            if mins:
                size, step = 12, 17
                fit = mins[: max(1, int((W - 12) / step))]
                xx = (W - (len(fit) * step - (step - size))) / 2
                yy = AH + (TASKBAR_H - size) / 2
                for x in fit:
                    pb = self.icons.get(x, size)
                    if pb is not None:
                        Gdk.cairo_set_source_pixbuf(cr, pb, xx, yy)
                        cr.paint_with_alpha(0.7)
                    xx += step
        cr.restore()

        # border
        rounded(cr, 1, 1, W - 2, H - 2, 10)
        if current:
            cr.set_source_rgba(r, g, b, 1.0); cr.set_line_width(2.0)
        elif lit:
            cr.set_source_rgba(r, g, b, 0.6); cr.set_line_width(1.5)
        else:
            cr.set_source_rgba(*TH.faint(0.10)); cr.set_line_width(1.0)
        cr.stroke()
        return False

    def _on_card_click(self, w, ev, i):
        if ev.button == 1:
            self.switch_to(i)
            self.set_open(False)
        return True

    # ---------------- open / close
    def start_copies(self):
        """The orb on every other screen it has a spot on (Orb-it's Placement map): a click on one opens the
        panel on that screen."""
        try:
            self.copies = SPOT.Copies(self, self.place, self._draw_orb, watch=self.orb, is_open=lambda: self.open,
                                     open_=lambda: self.set_open(True), close=lambda: self.set_open(False),
                                     settle=self._place, inner=36,
                                     can_show=lambda: len(self.desks) != 1)
        except Exception as e:                   # never a reason for the orb not to run on its own screen
            print("copies:", e, file=sys.stderr)
        return False

    def _shortcut(self):
        """Its keyboard shortcut: open on the screen the mouse is on (or close it there)."""
        if getattr(self, "copies", None):
            self.copies.shortcut()
        else:
            self.toggle()

    def toggle(self):
        if not self.place.placed:
            return                                # no spot on this screen: nothing to open
        self.set_open(not self.open)

    def set_open(self, value):
        if value == self.open:
            return
        self.open = value
        ctx = self.box.get_style_context()
        if value:
            self.opened_at = time.monotonic()
            self._read_vdm()
            self.sel = self._index(self.cur)
            self.hover = -1
            ctx.add_class("open")
            self.orb_ev.hide()
            self._want()
            if self.place.placed:                     # the orb stays in its row while the previews are open
                if not getattr(self, "standin", None):
                    self.standin = SPOT.StandIn(self, self._draw_orb,
                                                lambda e: self.set_open(False) if e.button == 1 else None, inner=36)
                self.standin.show(self.place)
            self._place()
            self.strip.show_all()
            self._redraw_cards()
            if self.link:
                self.link.opening()               # the orb losing focus to us stays open
            if not (self.link and self.link.opened_by_hover()):   # opened by the mouse: no keyboard
                GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
                self.present()
        else:
            ctx.remove_class("open")
            self.strip.hide()
            if getattr(self, "layouts", None):
                self.layouts.want(False)
            self.orb_ev.show()
            if getattr(self, "standin", None):
                self.standin.hide()
            self._set_headed(False, None)
            self._place()
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        self.resize(1, 1)
        if self.link:
            self.link.announce()
        if not value and getattr(self, "copies", None):
            self.copies.closed()                  # (on another screen: back home, and its copy shows there again)

    def _screen_wh(self):
        mg = self._monitor_geo()
        return mg.width, mg.height

    def _place(self):
        """Closed: the orb at its spot. Open: the previews along that edge, around the orb and between whatever
        else is there (or down that side, for a spot on a side)."""
        if not self.open:
            self.place.apply(False)
            return
        cols, cw, ch, x = self._compute_layout()
        if (cols, cw, ch) != self.layout:
            self._build_cards()
            self.strip.show_all()
        spot = self.place.spot or "t3"
        e = getattr(self, "layouts", None) and self.layouts.current
        self._set_headed(bool(e and e.get("rect") and spot[0] in "tb" and str(e.get("shape")).startswith(HEAD)),
                         (x, *e["rect"][1:]) if e and e.get("rect") and x is not None else None)
        if e and e.get("rect") and spot[0] in "tb":       # the layout manager slid it further out
            E, LS = GtkLayerShell.Edge, GtkLayerShell
            mg = self._monitor_geo()
            rx, ry, rw, rh = e["rect"]
            for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
                LS.set_anchor(self, getattr(E, edge), False)
            LS.set_anchor(self, E.TOP if spot[0] == "t" else E.BOTTOM, True)
            LS.set_margin(self, E.TOP if spot[0] == "t" else E.BOTTOM,
                          int(ry if spot[0] == "t" else mg.height - ry - rh))
            LS.set_anchor(self, E.LEFT, True)
            LS.set_margin(self, E.LEFT, int(x))
            self.resize(1, 1)
            return
        if spot == SPOT.CENTRE:                           # in the middle: just below (or above) the orb
            E, LS = GtkLayerShell.Edge, GtkLayerShell
            ox, oy = SPOT.orb_xy(spot, *self._screen_wh())
            rx, ry = (e["rect"][0], e["rect"][1]) if e and e.get("rect") else (x, oy + TH.ORB + GAP)
            for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
                LS.set_anchor(self, getattr(E, edge), False)
            LS.set_anchor(self, E.TOP, True)
            LS.set_margin(self, E.TOP, int(ry))
            LS.set_anchor(self, E.LEFT, True)
            LS.set_margin(self, E.LEFT, int(rx if rx is not None else ox))
            self.resize(1, 1)
            return
        if e and e.get("rect") and spot[0] in "lr":       # a column down a side, where the manager put it
            E, LS = GtkLayerShell.Edge, GtkLayerShell
            mg = self._monitor_geo()
            rx, ry, rw, rh = e["rect"]
            for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
                LS.set_anchor(self, getattr(E, edge), False)
            side = E.LEFT if spot[0] == "l" else E.RIGHT
            LS.set_anchor(self, side, True)
            LS.set_margin(self, side, int(rx if spot[0] == "l" else mg.width - rx - rw))
            LS.set_anchor(self, E.TOP, True)
            LS.set_margin(self, E.TOP, int(ry))
            self.resize(1, 1)
            return
        E, LS = GtkLayerShell.Edge, GtkLayerShell
        edges = {"t": "TOP", "b": "BOTTOM", "l": "LEFT", "r": "RIGHT"}
        for e in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            LS.set_anchor(self, getattr(E, e), False)
        side = edges[spot[0]]
        LS.set_anchor(self, getattr(E, side), True)            # the edge it's on (a side: centred top to bottom)
        LS.set_margin(self, getattr(E, side), TH.MARGIN + TH.ORB_INSET + TH.ORB + GAP)   # past the row of orbs
        if x is not None:
            LS.set_anchor(self, E.LEFT, True)
            LS.set_margin(self, E.LEFT, int(x))
        self.resize(1, 1)

    def _set_headed(self, on, rect):
        """With a header (the orb in the panel, at exactly its spot) or without (the orb left in its row, drawn
        there by the stand-in)."""
        ctx = self.box.get_style_context()
        up = (self.place.spot or "t3")[0] == "b"          # (at the bottom: the header along the bottom)
        ctx.remove_class("headed")
        ctx.remove_class("headed-up")
        if on and self.open:
            ctx.add_class("headed-up" if up else "headed")
            self.box.reorder_child(self.head, -1 if up else 0)
            self.strip.set_margin_start(12)
            self.strip.set_margin_end(12)
            self.head.set_margin_top(HEAD_GAP if up else 0)
            self.head.set_margin_bottom(0 if up else HEAD_GAP)
            mg = self._monitor_geo()
            rx, _ry, rw, _rh = rect
            ox = SPOT.orb_xy(self.place.spot, mg.width, mg.height)[0] - rx - 4   # (4: the panel's padding)
            self.head.move(self.head_orb_ev, int(ox), 0)
            self._sync_head()
            tw = max(self.head_titles.get_preferred_width()[1], 1)
            th = self.head_titles.get_preferred_height()[1]
            inner = rw - 8
            if ox + TH.ORB + 10 + tw <= inner - 12:       # the titles beside the orb, on the side with room
                tx = ox + TH.ORB + 10
            else:
                tx = max(12, ox - 10 - tw)
            self.head.move(self.head_titles, int(tx), max(0, (TH.ORB - th) // 2))
            self.head.show_all()
            if getattr(self, "standin", None):
                self.standin.hide()                       # the orb is in the panel
        else:
            self.head.hide()
            self.strip.set_margin_start(0)
            self.strip.set_margin_end(0)
            if self.open and self.place.placed:
                if not getattr(self, "standin", None):
                    self.standin = SPOT.StandIn(self, self._draw_orb,
                                                lambda e: self.set_open(False) if e.button == 1 else None, inner=36)
                self.standin.show(self.place)
        self.headed = bool(on and self.open)

    def _sync_head(self):
        """The header's second line: which desktop you're on and how many windows it has."""
        i = self._index(self.cur) if self.cur is not None else -1
        if 0 <= i < len(self.desks):
            n = len(self._windows_on(self.cur))
            self.head_sub.set_text(f"{self._name(i)} · " + ("no windows" if n == 0 else
                                                             f"{n} window" if n == 1 else f"{n} windows"))
        else:
            self.head_sub.set_text(f"{len(self.desks)} desktops")

    def _grab_focus(self):
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.present()

    def _on_active(self, w, _):
        if self.link:
            self.link.announce()
        if not self.is_active() and self.open and time.monotonic() - self.opened_at > 0.4:
            if self.link:
                self.link.focus_lost()            # closes everything unless focus went to another orb
            else:
                self.set_open(False)

    def _on_key(self, w, ev):
        if not self.open:
            return False
        k = ev.keyval
        n = len(self.desks)
        if k == Gdk.KEY_Escape:
            self.set_open(False)
        elif k in (Gdk.KEY_Left, Gdk.KEY_KP_Left) and n:
            self.sel = (self.sel - 1) % n
            self._set_hover(-1)
        elif k in (Gdk.KEY_Right, Gdk.KEY_KP_Right, Gdk.KEY_Tab) and n:
            self.sel = (self.sel + 1) % n
            self._set_hover(-1)
        elif k == Gdk.KEY_ISO_Left_Tab and n:       # Shift+Tab: back
            self.sel = (self.sel - 1) % n
            self._set_hover(-1)
        elif k in (Gdk.KEY_Home, Gdk.KEY_KP_Home, Gdk.KEY_End, Gdk.KEY_KP_End) and n:
            self.sel = 0 if k in (Gdk.KEY_Home, Gdk.KEY_KP_Home) else n - 1
            self._set_hover(-1)
        elif k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up, Gdk.KEY_KP_Down) and n and self.layout:
            step = self.layout[0] * (-1 if k in (Gdk.KEY_Up, Gdk.KEY_KP_Up) else 1)
            if 0 <= self.sel + step < n:
                self.sel += step
                self._set_hover(-1)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.switch_to(self.sel)
            self.set_open(False)
        elif Gdk.KEY_1 <= k <= Gdk.KEY_9 and k - Gdk.KEY_1 < n:
            self.switch_to(k - Gdk.KEY_1)
            self.set_open(False)
        else:
            return False
        return True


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


if __name__ == "__main__":
    write_pidfile()
    _orb = WorkspaceOrb()
    GLib.idle_add(_orb.start_copies)
    orb_watchdog.start("workspace-orb")
    try:                                  # windows kept clear of the orbs (Universe-all)
        import orb_keep_clear  # noqa: E402
        orb_keep_clear.start()
    except ImportError:
        pass
    Gtk.main()
