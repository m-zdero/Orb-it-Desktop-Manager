#!/usr/bin/env python3
"""Orb-it: one window for all five orbs. Shared settings (Universe-all), a page for each orb,
and the Doctor. Settings are the orbs' own files (theme.json, inbox-orb and focus-orb
settings.json); a change is saved at once and applied by restarting the orbs it affects.
Anything drawn here that isn't built yet is faded and can't be clicked."""
import datetime
import importlib.machinery
import importlib.util
import math
import os
import re
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, Gio, GLib  # noqa: E402  (Gtk first: it fixes which Gdk loads)

# Drop-downs open their list below themselves, every option showing (GTK otherwise lays the list over the box,
# lined up on the chosen option, and a short list near an edge gets cut off behind scroll arrows).
_combo_init = Gtk.ComboBoxText.__init__


def _combo_below(self, *a, **k):
    _combo_init(self, *a, **k)
    self.set_wrap_width(1)


Gtk.ComboBoxText.__init__ = _combo_below


# With that list layout GTK lays the whole list out again for each item added (a list of 83 took 145 ms to fill):
# while items are being added or taken away, the layout waits, and comes back once they're all in (one idle).
def _batch(name):
    orig = getattr(Gtk.ComboBoxText, name)

    def batched(self, *a, **k):
        if self.get_wrap_width() and not getattr(self, "_wrap_back", 0):
            self.set_wrap_width(0)

            def back():
                self._wrap_back = 0
                self.set_wrap_width(1)
                return False

            def gone(w):                                # (taken away before then: nothing to put back)
                if getattr(w, "_wrap_back", 0):
                    GLib.source_remove(w._wrap_back)
                    w._wrap_back = 0
            self._wrap_back = GLib.idle_add(back)
            if not getattr(self, "_wrap_watch", False):
                self._wrap_watch = True
                self.connect("destroy", gone)
        return orig(self, *a, **k)
    setattr(Gtk.ComboBoxText, name, batched)


for _name in ("append", "append_text", "prepend", "prepend_text", "insert", "insert_text", "remove", "remove_all"):
    _batch(_name)


# Lists laid out in a FlowBox (swatches, icons, pills) aren't for choosing an item: Tab goes to the controls in
# them, not to each item and then its control again (two stops for one thing, and pills that do nothing).
def _flow_add(orig):
    def added(self, widget, *a):
        orig(self, widget, *a)
        child = widget if isinstance(widget, Gtk.FlowBoxChild) else widget.get_parent()
        if isinstance(child, Gtk.FlowBoxChild) and self.get_selection_mode() == Gtk.SelectionMode.NONE:
            child.set_can_focus(False)
    return added


Gtk.FlowBox.add = _flow_add(Gtk.FlowBox.add)
Gtk.FlowBox.insert = _flow_add(Gtk.FlowBox.insert)


# The status updates every 2 seconds set the same words again most of the time; GTK lays the whole window out
# again for each one (and redraws it), which made dragging the window jerky. The same words: nothing to do.
def _unchanged(orig, markup):
    def setter(self, text):
        if self.get_use_markup() == markup and self.get_label() == text:
            return
        orig(self, text)
    return setter


Gtk.Label.set_text = _unchanged(Gtk.Label.set_text, False)
Gtk.Label.set_markup = _unchanged(Gtk.Label.set_markup, True)

# On Wayland GTK 3 names the window after the program ("orb-it.py" otherwise); with its application id the
# taskbar finds Orb-it's launcher (org.customizations.OrbIt.desktop, from install-icon.py) and its icon.
GLib.set_prgname("org.customizations.OrbIt")
Gdk.set_program_class("org.customizations.OrbIt")

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import parts as P  # noqa: E402
from parts import card, row, label, button, dot  # noqa: E402

try:
    import theme as TH
except ImportError:
    TH = None
P.RECOLOR = TH.recolor if TH else None


def load_orbs():
    """The orbs command, as a module: status checks, start/stop, the doctor's fixes."""
    path = os.path.join(C, "orbs", "orbs")
    loader = importlib.machinery.SourceFileLoader("orbs_cmd", path)
    spec = importlib.util.spec_from_loader("orbs_cmd", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


O = load_orbs()
P.APPLY.O = O
CFG = P.CONFIG
THEME = P.ThemeStore(os.path.join(CFG, "orbs", "theme.json"),
                     {"font": "Noto Sans", "orb": 44, "margin": 11, "orb_inset": 4, "gap": 12, "moon": 26,
                      "watchdog_s": 60, "keep_clear": {}, "fade_closed": False, "closed_opacity": 50,
                      "stay_open": False, "follow_system": False, "panel_outline": "accent"},
                     ["inbox", "system", "workspace", "time", "focus"])
INBOX = P.Store(os.path.join(CFG, "inbox-orb", "settings.json"), {
    "hold_during_focus": True, "ignore_apps": [], "keep": 50, "flash": True, "stale_hours": 12, "note_hours": 24,
    "alerts": True, "disk_free_pct": 10, "cpu_alert": True, "cpu_hot_c": 90, "winboat_alerts": True, "usage_warn_pct": [20, 5],
    "health_hours": 6, "meeting_heads_up_min": 5, "chime": True, "chime_all": False, "approve_from_inbox": True,
    "approval_wait": 60, "question_wait": 120, "agents": ["claude", "codex"],
    "accounts": {}, "gemini_ask_commands": False, "agent_settings": {}}, ["inbox"])
FOCUS = P.Store(os.path.join(CFG, "focus-orb", "settings.json"), {
    "focus_min": 25, "short_min": 5, "long_min": 15, "long_every": 4, "dnd": True, "chime": True, "flash": True,
    "calendar": True, "work_start": "09:00", "work_end": "17:00", "buffer_min": 5, "min_focus": 10}, ["focus"])
TIME = P.Store(os.path.join(CFG, "time-orb", "settings.json"), {
    "seconds": True, "clock_24h": True, "battery_low": 25, "week_numbers": False, "todays_events": False,
    "hidden_tray": ["ulauncher"], "pinned_tray": [], "tray_icons": True, "quick_controls": True, "battery_moon": "dynamic",
    "media": "dynamic", "calendar_app": "gnome-calendar", "orb_shows": "moon", "orb_switch_s": 60, "panel_moon": True, "panel_weather": False,
    "weather_source": "", "weather_place": {}, "weather_units": "c"}, ["time"])
SYSTEM = P.Store(os.path.join(CFG, "system-orb", "settings.json"), {
    "hot_c": 90, "refresh_open_s": 1, "refresh_closed_s": 2, "monitor_app": "missioncenter",
    "temp_dot": True}, ["system"])
WORKSPACE = P.Store(os.path.join(CFG, "workspace-orb", "settings.json"), {
    "preview_w": 220, "min_strip": True, "lines_icons": True}, ["workspace"])

ORBS = {o[0]: o for o in O.ORBS}
BLURB = {"inbox": "Notifications and alerts. If you need to know, it's here.",
         "system": "CPU, memory, and temperature at a glance.",
         "workspace": "Your workspaces, a click away.",
         "time": "Clock, battery, calendar, all the quick controls you need.",
         "focus": "A custom focus timer that plans around your day."}
GREEN, AMBER, RED, GREY = "#5fdc8f", "#ffc247", "#ff5a6e", "#6b7682"
PRESETS = [  # name, (teal, blue, heading, card, background): the main accent, a quieter second one, headings,
    # cards and the background behind them.
    # The Sun, the planets in order out from it (the Moon after Earth), then Pluto. Each has a hue of its own
    # around the colour wheel (Mercury is the grey one), light accents on a dark card tinted to match; the Sun
    # is the bright one.
    ("Sun", ("#ffc94d", "#ff8b47", "#ffebb2", "#3a2914", "#332009")),         # bright: gold and flare on warm amber (as picked)
    ("Mercury", ("#c7bdb2", "#bfa188", "#e6e3e0", "#161616", "#0f0d0b")),     # the grey one: stone and tan on graphite (as picked)
    ("Venus", ("#e6e394", "#cfb081", "#f0edd6", "#1f1e0a", "#181600")),       # pale lemon clouds on olive gold (10% darker)
    ("Earth", ("#95dab8", "#73a8de", "#dbebe0", "#0d1d10", "#061506")),       # green land, blue sky, a deep green sea (10% darker)
    ("Moon", ("#b7cde1", "#95a5bb", "#e2e8ee", "#131722", "#0d0f18")),        # silver blue on slate (10% darker)
    ("Mars", ("#ed8982", "#c89c7e", "#f2d7d4", "#220e0c", "#1c0602")),        # red and dust on red-brown (10% darker)
    ("Jupiter", ("#f4ae71", "#d67e71", "#f2e3d4", "#2c1d0f", "#251404")),     # orange bands, the Great Red Spot (as picked)
    ("Saturn", ("#cea4ea", "#d2c189", "#eadff1", "#1d1328", "#160a1d")),      # lavender rings, pale gold (as picked)
    ("Uranus", ("#88d7dd", "#7cafc0", "#d9ebed", "#091e1e", "#031616")),      # cyan on deep teal (20% darker)
    ("Neptune", ("#86a7f3", "#8181da", "#dbe3f5", "#0a0f20", "#060918")),     # blue and indigo on navy (30% darker)
    ("Pluto", ("#e6a2c2", "#b99383", "#f0dbe5", "#251916", "#1f110d")),       # its pink heart on rosy brown (10% darker)
]
PRESET_KEYS = ("teal", "blue", "heading", "card", "background")


def _darker(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (max(0, r - 7), max(0, g - 9), max(0, b - 11))


def col(name, default):
    return TH.color(name) if TH else default


CSS = """
window, .root { background-color: transparent; }
#root { background-color: @bg; border-radius: 20px; }
#nav { background-color: @nav; border-radius: 20px 0 0 20px; padding: 22px 12px; }
#page { padding: 26px 30px; }
#page.headless { padding-top: 4px; }
#pagehead { padding: 26px 30px 14px 30px; border-bottom: 1px solid transparent; }
#pagehead.scrolled { border-bottom: 1px solid @line; }
* { font-family: "Noto Sans"; color: @text; }
.title { font-size: 26px; font-weight: 700; }
.brand { font-size: 18px; font-weight: 700; }
.sub { font-size: 12px; color: #93a1ac; }
.blurb { font-size: 13px; color: #93a1ac; }
.h { font-size: 12px; font-weight: 600; letter-spacing: 1px; color: @heading; }
.card { background-color: @card; border-radius: 18px; padding: 18px 20px; }
.inner { background-color: @bg; border-radius: 14px; padding: 14px 16px; }
.rowlabel { font-size: 14px; }
.row { min-height: 32px; }
.navbtn { border: none; box-shadow: none; background: none; border-radius: 12px; padding: 7px 12px; min-height: 30px; }
.navbtn:hover { background-color: @card; }
.navbtn.on { background-color: @raised; }
.navbtn.on label { font-weight: 600; }
.navbtn label { font-size: 14px; color: #c9d4db; }
window.short #nav { padding-top: 14px; padding-bottom: 12px; }
window.short .navbtn { padding-top: 4px; padding-bottom: 4px; }
window.short .divider { margin-top: 4px; margin-bottom: 4px; }
window.short #pagehead { padding-top: 16px; padding-bottom: 10px; }
window.shorter #nav { padding-top: 8px; padding-bottom: 8px; }
window.shorter .navbtn { padding-top: 1px; padding-bottom: 1px; }
window.shorter #pagehead { padding-top: 10px; padding-bottom: 6px; }
.divider { background-color: @raised; min-height: 1px; margin: 8px 6px; }
.btn { background-image: none; background-color: @control; border: none; box-shadow: none; border-radius: 10px;
       padding: 6px 16px; min-height: 24px; font-size: 14px; }
.btn:hover { background-color: @control_hover; }
.btn.pri { background-color: @teal; }
.btn.pri label { color: #0b1013; font-weight: 600; }
.btn:disabled { background-color: @control_off; }
.btn:disabled label { color: #56636d; }
.btn.pri:disabled { background-color: mix(@card, @teal, 0.16); }
.btn.pri:disabled label { color: mix(@card, @teal, 0.5); font-weight: 600; }
.btn.danger label { color: #ff8a8a; }
.iconbtn { background: none; border: none; box-shadow: none; border-radius: 10px; padding: 6px; }
.iconbtn:hover { background-color: @control; }
spinbutton, entry, combobox button { background-image: none; background-color: @bg; border: 1px solid @line;
       border-radius: 8px; box-shadow: none; }
spinbutton entry { border: none; background: none; }
spinbutton button { border: none; background: none; box-shadow: none; color: #93a1ac; }
spinbutton button:hover { color: @teal; }
entry.bad { border-color: #ff5a6e; }
textview.txt, textview.txt text { background-color: @bg; color: @text; caret-color: @teal; }
textview.txt { border: 1px solid @line; border-radius: 8px; padding: 8px 10px; }
.num { font-size: 14px; }
.blurb.trial { color: #ffc247; }
.filename { font-family: "JetBrains Mono", "Noto Sans Mono", monospace; }
textview.luaedit, textview.luaedit text { background-color: @bg; color: @text; caret-color: @teal; }
textview.luaedit { font-family: "JetBrains Mono", "Noto Sans Mono", monospace; font-size: 13px; }
textview.luaedit border { background-color: @bg; }
.luabox { border: 1px solid @line; border-radius: 12px; background-color: @bg; padding: 6px; }
scale { padding: 6px 4px; }
scale trough { background-image: none; background-color: @line; border: none; border-radius: 3px; min-height: 5px; box-shadow: none; }
scale highlight { background-image: none; background-color: @teal; border: none; border-radius: 3px; min-height: 5px; }
scale slider { background-image: none; background-color: @teal; border: none; border-radius: 50%; box-shadow: none;
               min-width: 14px; min-height: 14px; margin: -5px; }
scale:disabled highlight, scale:disabled slider { background-color: @control; }
button.color { background-image: none; background-color: @bg; border: 1px solid @line; border-radius: 8px; box-shadow: none;
               padding: 3px; min-height: 22px; min-width: 34px; }
button.color:hover { border-color: @teal; }
button.color colorswatch, button.color colorswatch overlay { border-radius: 5px; box-shadow: none; border: none; }
.picbtn { padding: 4px 8px; }
.unit { font-size: 13px; color: #93a1ac; }
switch { background-image: none; background-color: @line; border: none; border-radius: 12px; min-width: 40px;
         min-height: 22px; padding: 0; font-size: 0; color: transparent; }
switch image { color: transparent; -gtk-icon-transform: scale(0); }
switch:checked { background-color: @teal; }
switch slider { background-image: none; background-color: @knob; border: none; border-radius: 9px; box-shadow: none;
                min-width: 16px; min-height: 16px; margin: 3px; }
switch:checked slider { background-color: #0b1013; }
.placescreen { background-color: @bg; border: 1px solid @line; border-radius: 10px; }
.spot { background-image: none; background-color: transparent; border: 1.5px dashed alpha(@text, 0.18);
        border-radius: 50%; box-shadow: none; padding: 0; min-width: 0; min-height: 0; }
.spot:hover { border-color: @teal; background-color: alpha(@teal, 0.12); }
.spot.taken { border: none; }
.spot.taken:hover { background-color: alpha(@teal, 0.18); }
.spot.drop { border: 1.5px solid @teal; background-color: alpha(@teal, 0.22); }
.spot.refused, .spot.refused:hover { border: 2px solid #ff5a6e; background-color: alpha(#ff5a6e, 0.22); }
.toast.error { background-color: mix(@control, #ff5a6e, 0.28); border: 1px solid #ff5a6e; }
.spot.dock { border: 1.5px solid alpha(#4fb3ff, 0.55); background-color: alpha(#4fb3ff, 0.14); border-radius: 999px; }
.spot.dock:hover { background-color: alpha(#4fb3ff, 0.24); }
.spot.dock.ghost { border-style: dashed; background-color: transparent; opacity: 0.6; }
.minidock { background-color: alpha(#4fb3ff, 0.35); border: 1px solid alpha(#4fb3ff, 0.7); border-radius: 999px; }
.favtile { background-image: none; background-color: @bg; border: 1px solid @line; border-radius: 12px;
           padding: 8px 8px 6px 8px; box-shadow: none; min-width: 0; min-height: 0; }
.favtile:hover { border-color: alpha(@teal, 0.6); }
.favtile.current { border-color: @teal; background-color: alpha(@teal, 0.10); }
.favtile .placescreen { border-radius: 6px; }
.favadd { border-style: dashed; }
.favplus { font-size: 22px; color: alpha(@text, 0.5); }
.kbd { font-family: "Noto Sans Mono", monospace; font-size: 12px; background-color: @bg; border: 1px solid @line;
       border-radius: 6px; padding: 3px 8px; }
.kbd.kbdbtn.hover { border-color: @teal; color: @teal; }
@keyframes kbdpulse { 0% { border-color: alpha(@teal, 0.25); background-color: @bg; }
                      50% { border-color: @teal; background-color: alpha(@teal, 0.22); }
                      100% { border-color: alpha(@teal, 0.25); background-color: @bg; } }
.kbd.reading { color: @teal; animation: kbdpulse 1.1s ease-in-out infinite; }
.kbd.picked { background-color: @teal; border-color: @teal; color: #0b1013; }
.chip { background-color: @bg; border: 1px solid @line; border-radius: 999px; padding: 2px 4px 2px 12px; }
.picklist, .picklist row { background-color: @bg; background-image: none; color: inherit; }
.picklist { border: 1px solid @line; border-radius: 8px; }
.picklist row:hover { background-color: alpha(@teal, 0.12); }
.picklist row:selected { background-color: alpha(@teal, 0.30); }
.chip.ordered { padding-left: 4px; }
.rulebox { background-color: @bg; border: 1px solid @line; border-radius: 10px; padding: 10px 14px; }
label.warn { color: #ff8a98; }
.applist, .applist row { background-color: transparent; color: @text; border-radius: 8px; }
.applist row:hover, .applist row:focus { background-color: @control; }
.chipx:disabled { opacity: 0.3; }
.chipx { min-width: 18px; min-height: 18px; padding: 0; border-radius: 9px; background-image: none;
         background-color: @control; border: none; box-shadow: none; }
.pill { background-color: @bg; border-radius: 999px; padding: 4px 10px; font-size: 13px; }
.preset { background-image: none; background-color: @bg; border: none; border-radius: 12px; padding: 10px 12px;
          box-shadow: none; }
.preset:hover { background-color: @raised; }
.preset:checked { box-shadow: inset 0 0 0 2px @teal; }
.toast { background-color: @control; border-radius: 12px; padding: 8px 14px; font-size: 13px; }
.big { font-size: 20px; font-weight: 700; }
scrolledwindow, viewport { background: none; border: none; }
flowbox, flowboxchild { padding: 0; background: none; border: none; outline: none; }
.grip { background-color: transparent; }
.scrim { background-color: rgba(5, 8, 10, 0.55); border-radius: 20px; }
.sheet { padding: 22px 24px 18px; box-shadow: 0 12px 40px rgba(0, 0, 0, 0.5); border: 1px solid @control; }
.sheet.nudge { border-color: @teal; box-shadow: 0 0 0 2px alpha(@teal, 0.45), 0 12px 40px rgba(0, 0, 0, 0.5); }
.sheettext { font-size: 14px; color: #c9d4db; }
.mono { font-family: monospace; font-size: 11px; color: #93a1ac; }
progressbar.busy trough { min-height: 4px; background-color: @raised; border: none; border-radius: 2px; }
progressbar.busy progress { min-height: 4px; background-color: @teal; border: none; border-radius: 2px; }
window.kbd .btn:focus { box-shadow: 0 0 0 2px alpha(@teal, 0.7); }
window.kbd button.pri:focus { box-shadow: 0 0 0 2px @card, 0 0 0 4px @teal; }   /* a gap: ring and button differ */
window.kbd switch:focus { box-shadow: none; outline-style: none; }   /* its ring: _switch_ring */
window.kbd switch:focus slider { outline-style: none; }
window.kbd .kbd.kbdbtn.focus { border-color: @teal; color: @teal; box-shadow: 0 0 0 2px alpha(@teal, 0.85); }
window.kbd scale:focus trough { box-shadow: 0 0 0 2px alpha(@teal, 0.85); }
window.kbd .chipflow flowboxchild button:focus { box-shadow: 0 0 0 2px alpha(@teal, 0.85); }
window.kbd button.iconbtn:focus { box-shadow: inset 0 0 0 2px alpha(@teal, 0.85); }   /* (inside: nothing cuts it off) */
window.kbd button:focus, window.kbd radiobutton:focus, window.kbd checkbutton:focus,
window.kbd .navbtn:focus, window.kbd .favtile:focus { box-shadow: 0 0 0 2px alpha(@teal, 0.85); }
window.kbd entry:focus, window.kbd spinbutton:focus, window.kbd combobox button:focus { border-color: @teal;
    box-shadow: 0 0 0 2px alpha(@teal, 0.85); }
window.kbd entry.editing:focus, window.kbd spinbutton.editing:focus { border-color: @teal; box-shadow: 0 0 0 2px @teal;
    background-color: alpha(@teal, 0.08); }
window.kbd spinbutton entry:focus { box-shadow: none; }
window.kbd .spot:focus { border: 2px solid @teal; box-shadow: 0 0 0 2px alpha(@teal, 0.35); }
window.kbd .spot.dock:focus { border: 2px solid @teal; }
window.kbd row:focus { box-shadow: inset 0 0 0 2px alpha(@teal, 0.7); }
window.kbd flowboxchild button:focus, window.kbd flowboxchild radiobutton:focus, window.kbd .preset:focus {
    box-shadow: inset 0 0 0 2px alpha(@teal, 0.85); }
window.kbd .preset:checked:focus { box-shadow: inset 0 0 0 2px @teal, inset 0 0 0 5px alpha(@teal, 0.3); }
.keys label.key { font-family: monospace; font-size: 12px; color: @teal; }
.btn.picked { box-shadow: 0 0 0 2px alpha(@teal, 0.7); }
.rings, .rings row { background-color: transparent; border: none; padding: 0; }
.rings row:drop(active) { box-shadow: inset 0 0 0 1px alpha(@teal, 0.7); border-radius: 8px; }
.offer { background-color: @raised; border-radius: 14px; padding: 12px 14px 12px 18px; box-shadow: 0 6px 24px rgba(0,0,0,0.35), inset 0 0 0 1.5px alpha(@teal, 0.6); }
.btn.dangerfill { background-color: #ff5a6e; }
.btn.dangerfill label { color: #0b1013; font-weight: 600; }
.btn.dangerfill:hover { background-color: #ff7586; }
.choice { background-image: none; background-color: @bg; border: none; box-shadow: none; border-radius: 12px;
          padding: 10px 14px; }
.choice:hover { background-color: @raised; }
popover { background-color: @card; }
menu, .menu, .context-menu { background-color: @card; border: 1px solid @control; border-radius: 10px; padding: 4px; }
menu menuitem { color: @text; padding: 6px 12px; border-radius: 8px; min-height: 18px; }
menu menuitem label { color: @text; }
menu menuitem:hover { background-color: @control; }
menu menuitem:hover label { color: @text; }
menu menuitem:disabled label { color: alpha(@text, 0.4); }
"""


def capture_cancel():
    """While a shortcut is being typed (pages.capture_shortcut): what leaves it as it was."""
    pg = sys.modules.get("pages")
    return pg.CAPTURE.get("cancel") if pg is not None else None


def reload_theme():
    """Read ~/.config/orbs/theme.json again (a style picked under Universe-all, or a reset)."""
    if TH:
        TH.COLORS.clear()
        TH.COLORS.update(TH.DEFAULT_COLORS)
        TH.FONT = "Noto Sans"
        TH._load()


def styled_css():
    bg, card_, heading, teal, text = (col("background", "#11181c"), col("card", "#182127"), col("heading", "#8ec5fc"),
                                      col("teal", "#3fd6d0"), col("text", "#e6eef3"))
    light = bool(TH and getattr(TH, "LIGHT", False))      # light mode: a light sidebar, white switch knobs
    defs = (f"@define-color bg {bg};\n@define-color card {card_};\n@define-color heading {heading};\n"
            f"@define-color teal {teal};\n@define-color text {text};\n"
            # the in-between shades follow the style: lighter steps of its card colour, a darker step of its background
            f"@define-color nav shade(@bg, {0.96 if light else 0.8});\n@define-color raised mix(@card, @text, 0.04);\n"
            f"@define-color knob {'#ffffff' if light else text};\n"
            "@define-color control_off mix(@card, @text, 0.015);\n@define-color control mix(@card, @text, 0.075);\n"
            "@define-color control_hover mix(@card, @text, 0.115);\n@define-color line mix(@card, @text, 0.14);\n")
    text = defs + CSS
    return TH.css(text) if TH else text.encode()     # any other default colour swapped for the style's, and its font


# ------------------------------------------------------------------ live status
LAUNCHER_PROC = r"ulauncher\.main|^(/usr/bin/)?python3[0-9.]* /usr/bin/ulauncher( |$)"   # Mission Control's launcher


class Status:
    """What the orbs are doing: cheap facts every 2 s, the full doctor report every 30 s."""
    def __init__(self, app):
        self.app, self.rows, self.fixes, self.when, self.listeners = app, [], [], None, []
        self.procs = {}
        self.off_map = set()                             # orbs with no spot on the Trajectory map: they don't run
        self.tick()
        GLib.timeout_add_seconds(2, self.tick)
        self.report()
        GLib.timeout_add_seconds(30, self.report)

    def tick(self):
        try:                                             # (one look through /proc for all of them, and the launcher)
            found = O.procs_all(list(ORBS.values()), extra={"mission": LAUNCHER_PROC})
        except Exception:
            found = {k: O.procs(o) for k, o in ORBS.items()}
        for k, o in list(ORBS.items()) + [("mission", ("mission",))]:
            pids = found.get(o[0], [])
            mb, up = O.memory(pids[0]) if pids else (0, 0)
            self.procs[k] = (pids, mb, up)
        try:
            import placement as SPOT
            keys = [s["key"] for s in SPOT.screens()]
            self.off_map = {k for k in ORBS if not SPOT.on_map(k, keys or None)}
            if hasattr(SPOT, "mission_on_map") and not SPOT.mission_on_map(keys or None):
                self.off_map.add("mission")              # Mission Control off the map: it stops too
        except Exception:
            self.off_map = set()
        self._tell()
        return True

    def report(self, then=None):
        def collect():
            rep = O.Report()
            O.check_common(rep)
            for o in O.ORBS:
                O.check_orb(o, rep)
            O.check_inbox_links(rep)
            try:
                import doctor_extra as DX                # Trajectory, Launchpad and Mission Control
                DX.check_all(rep)
            except Exception as e:
                rep.add(None, "Trajectory, Launchpad, and Mission Control: checks", f"couldn't run ({e})")
            O.check_backups(rep)
            O.check_git(rep)
            O.check_github(rep)
            return rep

        def done(rep):
            if isinstance(rep, Exception):
                self.all_rows, self.all_fixes = [(False, "Doctor", f"couldn't check: {rep}")], []
            else:
                self.all_rows, self.all_fixes = rep.rows, rep.fixes
            self.refilter(tell=False)
            self.when = datetime.datetime.now()
            self._tell()
            if then:
                then()
        P.in_background(collect, done)
        return True

    AI_WORDS = ("claude", "codex", "gemini", "opencode", "agent", "hook", "usage", "statusline", "antigravity")

    def refilter(self, tell=True):
        """With AI options hidden, the agents' checks aren't shown or counted (or fixed) either."""
        rows, fixes = getattr(self, "all_rows", self.rows), getattr(self, "all_fixes", self.fixes)
        if P.ai_hidden():
            is_ai = lambda what: any(w in what.lower() for w in self.AI_WORDS)
            rows = [r for r in rows if not is_ai(r[1])]
            fixes = [f for f in fixes if not is_ai(f[0])]
        self.rows, self.fixes = rows, fixes
        if tell:
            self._tell()

    def row(self, what):
        for ok, w, note in self.rows:
            if w.lower() == what.lower():
                return ok, note
        return None, ""

    def problems(self):
        return sum(1 for ok, _, _ in self.rows if ok is False)

    def warnings(self):
        return sum(1 for ok, _, _ in self.rows if ok is None)

    def _tell(self):
        if getattr(self, "hold", None) is not None and self.hold():
            self._held = True                    # (the window is being dragged: the pages catch up after)
            return
        self._held = False
        for fn in list(self.listeners):
            try:
                fn()
            except Exception as e:      # one page's mistake shouldn't stop the others
                import traceback
                traceback.print_exc()


def strip_dim(note):
    return re.sub(r"\x1b\[[0-9;]*m", "", note or "").strip()


def narrow_combos(widget):
    """Drop-down lists show their choice cut short (…) rather than holding a page wide with their longest
    choice; the list that opens still shows every choice in full."""
    from gi.repository import Pango
    if isinstance(widget, Gtk.ComboBoxText):
        for cell in widget.get_cells():
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("ellipsize", Pango.EllipsizeMode.END)
                cell.set_property("width-chars", 16)
    if isinstance(widget, Gtk.Container):
        for ch in widget.get_children():
            narrow_combos(ch)


def line_up(widget):
    """In each card, give its number boxes one width and its units one width, so the boxes share
    a left edge (as in the mockup)."""
    def walk(w, found):
        ctx = w.get_style_context()
        if ctx.has_class("card") or ctx.has_class("inner"):
            mine = {"box": [], "unit": []}
            for ch in (w.get_children() if isinstance(w, Gtk.Container) else []):
                walk(ch, mine)
            for k, ws in mine.items():
                if len(ws) > 1:
                    g = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
                    for x in ws:
                        g.add_widget(x)
                    w.size_groups = getattr(w, "size_groups", []) + [g]
            return
        if found is not None:
            if ctx.has_class("unit"):
                found["unit"].append(w)
            elif isinstance(w, (Gtk.SpinButton, Gtk.Entry)) and (ctx.has_class("num") or ctx.has_class("txt")):
                found["box"].append(w)
        if isinstance(w, Gtk.Container):
            for ch in w.get_children():
                walk(ch, found)
    walk(widget, None)


# ------------------------------------------------------------------ the window

def _content(sw):
    """What a scrolled window scrolls, for measuring in: the page itself (a Viewport's own coordinates are the
    part in view, which moves as it scrolls)."""
    c = sw.get_child()
    return c.get_child() if isinstance(c, Gtk.Viewport) and c.get_child() is not None else c


class AnySize(Gtk.Bin):
    """Holds the window's content and never says it needs more room than it's given. A tiling desktop decides the
    window's size; one that insists on more is squashed into its tile. What can't fit is cut off at the edge."""
    __gtype_name__ = "OrbitAnySize"

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_get_preferred_width(self):
        return 1, max(1, self.get_child().get_preferred_width()[1])

    def do_get_preferred_height(self):
        return 1, max(1, self.get_child().get_preferred_height()[1])

    def do_size_allocate(self, a):
        self.set_allocation(a)
        ch, r = self.get_child(), Gdk.Rectangle()
        r.x, r.y = a.x, a.y
        r.width = max(a.width, ch.get_preferred_width()[0])
        r.height = max(a.height, ch.get_preferred_height_for_width(r.width)[0])
        ch.size_allocate(r)


class Fitting(Gtk.ScrolledWindow):
    """As tall as what's in it, or as tall as there's room for, scrolling the rest (a card over a short window)."""
    __gtype_name__ = "OrbitFitting"

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_get_preferred_width(self):
        return self.get_child().get_preferred_width()

    def do_get_preferred_height_for_width(self, width):
        return 60, max(60, self.get_child().get_preferred_height_for_width(width)[1])


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Orb-it")
        self.set_decorated(False)
        self.set_default_size(1200, 880)
        self.set_size_request(260, 200)       # (small, so a tile of any size is drawn at its size: see AnySize)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)
        self._css = None
        self.restyle()
        self._count_workspaces()
        GLib.timeout_add_seconds(3, self._count_workspaces)
        P.THEME_LISTENERS.append(lambda: GLib.idle_add(lambda: (self.restyle(), False)[1]))
        self.set_icon_name("orb-it")                  # its icon: line-drawn in the Lines icon theme, else the
        GLib.idle_add(lambda: (P.refresh_app_icon(), False)[1])   # coloured moons (kept in the current style)
        P.THEME_LISTENERS.append(lambda: GLib.timeout_add(500, lambda: (P.refresh_app_icon(), False)[1]))
        self.connect("key-press-event", self._key)
        self.connect("button-press-event", lambda *_: (self.keyboard_used(False), False)[1])
        self._clicks = Gtk.GestureMultiPress.new(self)        # a click anywhere (in a box too): rings away, and
        self._clicks.set_button(0)                            # a box clicked into is for typing straight away
        self._clicks.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._clicks.connect("pressed", lambda *_: (self.keyboard_used(False), self._unlock_entry()))
        self._editing = None
        self.connect("set-focus", self._focus_moving)
        self.connect_after("set-focus", lambda w, widget: self._show_focus(widget))
        self.connect_after("set-focus", lambda w, widget: self._switch_ring(widget))
        self.connect_after("set-focus", lambda w, widget: self._area_ring(widget))
        self.connect("key-release-event", lambda w, ev: getattr(self, "_key_release_capture", None) and
                     self._key_release_capture(ev) or False)    # choosing a shortcut: keys let go

        self.status = Status(app)
        self.status.hold = self._moving
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK)
        self.connect("motion-notify-event", self._moved)
        self.connect("enter-notify-event", self._moved)
        self.connect("destroy", lambda *_: self.status.listeners.clear())   # no updates to a closed window
        overlay = Gtk.Overlay()
        self.add(overlay)
        root = Gtk.Box()
        root.set_name("root")
        anysize = AnySize()
        anysize.add(root)
        overlay.add(anysize)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_hhomogeneous(False)              # only the page showing decides how narrow the window can be
        self.nav_buttons = {}
        root.pack_start(self._nav(), False, False, 0)
        root.pack_start(self.stack, True, True, 0)

        close = self._close_btn = Gtk.Button()
        close.add(P.Picture(P.icon_svg("close", width=2.2), 18))
        close.get_style_context().add_class("iconbtn")
        close.set_tooltip_text("Close Orb-it (Esc)")
        close.set_focus_on_click(False)
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_margin_top(14)
        close.set_margin_end(14)
        close.connect("clicked", lambda *_: self.close())
        overlay.add_overlay(close)

        self._resize_handles(overlay)
        self._sheet = None
        self._overlay = overlay

        self.toast = label("", "toast")
        self.toast_rev = Gtk.Revealer()
        self.toast_rev.add(self.toast)
        self.toast_rev.set_halign(Gtk.Align.END)
        self.toast_rev.set_valign(Gtk.Align.END)
        self.toast_rev.set_margin_end(24)
        self.toast_rev.set_margin_bottom(20)
        self.toast_rev.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        overlay.add_overlay(self.toast_rev)
        overlay.set_overlay_pass_through(self.toast_rev, True)
        self._toast_id = 0
        # an offer (a line and one button) that goes away by itself: see offer()
        ob = Gtk.Box(spacing=14)
        ob.get_style_context().add_class("offer")
        self.offer_lbl = label("", "rowlabel", wrap=True)
        ob.pack_start(self.offer_lbl, True, True, 0)
        self.offer_btn = Gtk.Button()
        self.offer_btn.get_style_context().add_class("btn")
        self.offer_btn.get_style_context().add_class("pri")
        self.offer_btn.connect("clicked", lambda *_: self._offer_taken())
        ob.pack_end(self.offer_btn, False, False, 0)
        self.offer_no = Gtk.Button(label="Not now")
        self.offer_no.get_style_context().add_class("btn")
        self.offer_no.connect("clicked", lambda *_: self._offer_declined())
        ob.pack_end(self.offer_no, False, False, 0)
        self.offer_rev = Gtk.Revealer()
        self.offer_rev.add(ob)
        self.offer_rev.set_halign(Gtk.Align.CENTER)
        self.offer_rev.set_valign(Gtk.Align.END)
        self.offer_rev.set_margin_bottom(64)
        self.offer_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        overlay.add_overlay(self.offer_rev)
        self._offer_id, self._offer_cb, self._offer_secs = 0, None, 6
        self._offer_pick = True                      # the arrow keys move between the two; Enter presses it
        P.APPLY.notify = self.say

        import pages
        GLib.idle_add(lambda: (P.set_system_rings(pages.visible_rings()), False)[1])   # the System icon's rings
        import launchpad
        import mission
        import hyprspace_page
        built = [("all", pages.universe), ("trajectory", pages.trajectory),
                 ("launchpad", launchpad.launchpad), ("mission", mission.mission),
                 ("inbox", pages.inbox), ("system", pages.system),
                 ("workspace", pages.workspace), ("time", pages.time_), ("focus", pages.focus),
                 ("doctor", pages.doctor), ("hyprspace", hyprspace_page.hyprspace)]
        import hyprland_page
        GLib.timeout_add(1500, hyprland_page.offer_other_bars, self)       # (another bar on screen: asks once)
        self.spaces = {}                             # (Hyprspace: its tabs)
        for key, build in built:
            page = build(self)
            if hasattr(page, "space"):
                self.spaces[key] = page
            line_up(page)
            narrow_combos(page)
            sw = Gtk.ScrolledWindow()
            # (sideways too, only as a last resort: a window tiled narrower than a page can go still shows
            # all of it, scrolled, rather than cut off at the edge)
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sw.add(page)
            kids = page.get_children()
            head = kids[0] if kids and getattr(kids[0], "_page_header", False) else None
            if head is None:
                self.stack.add_named(sw, key)
                continue
            # the page's header stays at the top while the rest scrolls under it (a line under it once scrolled)
            page.remove(head)
            page.get_style_context().add_class("headless")
            hb = Gtk.Box()
            hb.set_name("pagehead")
            hb.pack_start(head, True, True, 0)
            holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            holder.pack_start(hb, False, False, 0)
            holder.pack_start(sw, True, True, 0)

            def scrolled(adj, hb=hb):
                ctx = hb.get_style_context()
                (ctx.add_class if adj.get_value() > 0.5 else ctx.remove_class)("scrolled")
            sw.get_vadjustment().connect("value-changed", scrolled)
            self.stack.add_named(holder, key)
        self.show_all()
        self.go("all")
        self._typed = ""
        self.connect("key-press-event", self._on_typed)
        P.AI_LISTENERS.append(lambda: self.status.refilter())

    def _on_typed(self, w, ev):
        """Hidden setting: typing hideai (anywhere but a text box) hides every AI option; showai shows them.
"""
        if isinstance(self.get_focus(), (Gtk.Entry, Gtk.TextView)) or not ev.string or not ev.string.isalpha():
            if ev.string and not ev.string.isalpha():
                self._typed = ""
            return False
        self._typed = (self._typed + ev.string.lower())[-6:]
        for word, hide in (("hideai", True), ("showai", False)):
            if self._typed.endswith(word):
                self._typed = ""
                if hide != P.ai_hidden():
                    P.set_ai_hidden(hide)
                    self.say("AI options hidden" if hide else "AI options are back")
                    P.in_background(lambda: P.run(["orbs", "restart", "inbox"]), lambda r: None)
        return False
    # -- resizing (the window has no frame, so it brings its own edges to grab)
    def _resize_handles(self, overlay):
        E, A = Gdk.WindowEdge, Gtk.Align
        edge, corner = 6, 16
        spots = [  # where, size, which edge it moves, cursor
            (A.FILL, A.START, -1, edge, E.NORTH, "n-resize"), (A.FILL, A.END, -1, edge, E.SOUTH, "s-resize"),
            (A.START, A.FILL, edge, -1, E.WEST, "w-resize"), (A.END, A.FILL, edge, -1, E.EAST, "e-resize"),
            (A.START, A.START, corner, corner, E.NORTH_WEST, "nw-resize"),
            (A.END, A.START, corner, corner, E.NORTH_EAST, "ne-resize"),
            (A.START, A.END, corner, corner, E.SOUTH_WEST, "sw-resize"),
            (A.END, A.END, corner, corner, E.SOUTH_EAST, "se-resize")]
        for h, v, w, ht, which, cursor in spots:
            eb = Gtk.EventBox()
            eb.set_visible_window(True)
            eb.get_style_context().add_class("grip")
            eb.set_halign(h)
            eb.set_valign(v)
            eb.set_size_request(w, ht)
            eb.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

            def press(widget, ev, which=which):
                if ev.button == 1:
                    self.begin_resize_drag(which, ev.button, int(ev.x_root), int(ev.y_root), ev.time)
                return True

            def realize(widget, cursor=cursor):
                try:
                    widget.get_window().set_cursor(Gdk.Cursor.new_from_name(widget.get_display(), cursor))
                except (TypeError, AttributeError):
                    pass
            eb.connect("button-press-event", press)
            eb.connect("realize", realize)
            overlay.add_overlay(eb)

    # -- sidebar
    def _nav(self):
        nav = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        nav.set_name("nav")
        nav.set_size_request(236, -1)
        self.nav, self._nav_words, self._compact = nav, [], False
        brand = Gtk.EventBox()          # drag here to move the window (it has no title bar)
        bb = Gtk.Box(spacing=12)
        bb.set_margin_start(8)
        bb.set_margin_bottom(22)
        bb.pack_start(P.OrbitLogo(38), False, False, 0)     # the moons turn slowly around the planet
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        names.pack_start(label("Orb-it", "brand"), False, False, 0)
        names.pack_start(label("revolving around you", "sub"), False, False, 0)
        bb.pack_start(names, False, False, 0)
        self._nav_words.append(names)
        brand.add(bb)
        brand.connect("button-press-event", self._drag)
        nav.pack_start(brand, False, False, 0)

        def item(key, name, icon):
            b = Gtk.Button()
            b.get_style_context().add_class("navbtn")
            box = Gtk.Box(spacing=12)
            box.pack_start(P.orb_icon(icon, 30), False, False, 0)
            word = label(name)
            box.pack_start(word, False, False, 0)
            self._nav_words.append(word)
            b.name = name
            d = dot(RED)
            d.set_no_show_all(True)                     # shown only when something's wrong: see _nav_dots
            box.pack_end(d, False, False, 0)
            b.add(box)
            b.connect("clicked", lambda *_: self.go(key))
            b.dot = d
            self.nav_buttons[key] = b
            return b

        div = Gtk.Box()                                 # the line, then Universe-all heading the orbs
        div.get_style_context().add_class("divider")
        nav.pack_start(div, False, False, 0)
        pages_ = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)     # these scroll if there's no room for all
        pages_.set_margin_start(2)
        pages_.set_margin_end(2)
        sc = self._nav_scroll = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.EXTERNAL)
        sc.set_propagate_natural_height(True)
        sc.set_min_content_height(1)
        sc.add(pages_)
        nav.pack_start(sc, True, True, 0)
        self._nav_boxes, self._nav_brand, self._short = [nav, pages_], bb, 0
        pages_.pack_start(item("all", "Universe-all", "all"), False, False, 0)
        pages_.pack_start(item("trajectory", "Trajectory", "trajectory"), False, False, 0)
        pages_.pack_start(item("launchpad", "Launchpad", "launchpad"), False, False, 0)
        pages_.pack_start(item("mission", "Mission Control", "mission"), False, False, 0)
        pages_.pack_start(item("hyprspace", "Hyprspace", "hyprspace"), False, False, 0)
        for key in ("inbox", "system", "workspace", "time", "focus"):
            pages_.pack_start(item(key, key.capitalize(), key), False, False, 0)
        doctor = item("doctor", "Doctor", "doctor")
        doctor.set_margin_start(2)
        doctor.set_margin_end(2)
        nav.pack_end(doctor, False, False, 0)
        div2 = Gtk.Box()
        div2.get_style_context().add_class("divider")
        nav.pack_end(div2, False, False, 0)
        self.status.listeners.append(self._nav_dots)
        self.connect("size-allocate", self._fit_nav)
        return nav

    COMPACT_BELOW = 1000                                 # narrower than this: the sidebar shows icons only
    SHORT_BELOW = (700, 580)                             # shorter than these: closer together, then closer still

    def _fit_nav(self, _w, alloc):
        compact = alloc.width < self.COMPACT_BELOW
        short = sum(alloc.height < h for h in self.SHORT_BELOW)
        if (compact, short) == (self._compact, self._short):
            return
        self._compact, self._short = compact, short

        def apply():
            for w in self._nav_words:
                w.set_visible(not compact)
            self.nav.set_size_request(64 if compact else 236, -1)
            for b in self.nav_buttons.values():
                b.set_tooltip_text(b.name if compact else None)
            ctx = self.get_style_context()
            for i, c in enumerate(("short", "shorter")):
                (ctx.add_class if self._short > i else ctx.remove_class)(c)
            for b in self._nav_boxes:
                b.set_spacing((4, 2, 0)[self._short])
            self._nav_brand.set_margin_bottom((22, 8, 2)[self._short])
            GLib.timeout_add(60, self._nav_show_page)
            return False
        GLib.idle_add(apply)                              # (not while GTK is allocating)

    def _nav_show_page(self):
        """The current page's icon, scrolled into view when the sidebar is too short for all of them."""
        b, sc = self.nav_buttons.get(self._page_now()), self._nav_scroll
        if b is not None and b.is_ancestor(sc):
            at = b.translate_coordinates(_content(sc), 0, 0)
            if at:
                sc.get_vadjustment().clamp_page(at[1], at[1] + b.get_allocated_height())
        return False

    def _launcher_set_up(self):
        """Mission Control's launcher is here to run (else no "Not running" dot for it)."""
        if not hasattr(self, "_launcher_here"):
            import shutil
            self._launcher_here = os.path.exists(os.path.join(C, "mission-control", "mission-control")) and bool(
                shutil.which("ulauncher") or os.path.exists("/usr/bin/ulauncher"))
        return self._launcher_here

    def _nav_dots(self):
        """A dot beside an orb only when it isn't running, and beside Doctor only when it found something."""
        for key in list(ORBS) + ["mission"]:
            if key not in self.nav_buttons or (key == "mission" and not self._launcher_set_up()):
                continue
            pids = self.status.procs.get(key, ([],))[0]
            d = self.nav_buttons[key].dot
            if pids or key in self.status.off_map:     # (off the map: it isn't meant to run)
                d.hide()
            else:
                d.set_color(RED)
                d.set_tooltip_text("Not running")
                d.show()
        bad, warn = self.status.problems(), self.status.warnings()
        d = self.nav_buttons["doctor"].dot
        if self.status.when and (bad or warn):
            d.set_color(RED if bad else AMBER)
            d.set_tooltip_text("Problems found" if bad else "Something to look at")
            d.show()
        else:
            d.hide()

    def go(self, key):
        self.stack.set_visible_child_name(key)
        for k, nb in self.nav_buttons.items():          # the sidebar is one Tab stop, its current page: Tab goes
            nb.set_can_focus(k == key)                   # from there straight into the page (↑ ↓ move in it)
        for k, b in self.nav_buttons.items():
            ctx = b.get_style_context()
            (ctx.add_class if k == key else ctx.remove_class)("on")
        self._nav_show_page()

    def offer(self, text, button_label, on_click, secs=6):
        """A line with one button over the bottom of the window; it goes away after secs if not clicked."""
        self.offer_lbl.set_text(text)
        self.offer_btn.set_label(button_label)
        self._offer_cb = on_click
        self._offer_secs = secs
        self._offer_pick_set(True)
        self.offer_rev.set_reveal_child(True)
        if self._offer_id:
            GLib.source_remove(self._offer_id)
        self._offer_id = GLib.timeout_add_seconds(secs, self._offer_gone)

    def _offer_pick_set(self, yes):
        """Ring the offer's button (yes) or Not now; Enter presses the ringed one."""
        self._offer_pick = yes
        for b, on in ((self.offer_btn, yes), (self.offer_no, not yes)):
            (b.get_style_context().add_class if on else b.get_style_context().remove_class)("picked")
        if self._offer_id:                           # choosing: the offer waits its full time again
            GLib.source_remove(self._offer_id)
            self._offer_id = GLib.timeout_add_seconds(self._offer_secs, self._offer_gone)

    def _offer_gone(self):
        self._offer_id = 0
        self._offer_cb = None
        self.offer_rev.set_reveal_child(False)
        return False

    def _offer_declined(self):
        if self._offer_id:
            GLib.source_remove(self._offer_id)
        self._offer_gone()

    def _offer_taken(self):
        cb = self._offer_cb
        if self._offer_id:
            GLib.source_remove(self._offer_id)
        self._offer_gone()
        if cb:
            cb()

    def say(self, text, secs=4, error=False):
        """A short message at the bottom right; error: in red, for something that couldn't be done."""
        ctx = self.toast.get_style_context()
        (ctx.add_class if error else ctx.remove_class)("error")
        self.toast.set_text(text)
        self.toast_rev.set_reveal_child(True)
        if self._toast_id:
            GLib.source_remove(self._toast_id)
        self._toast_id = GLib.timeout_add_seconds(secs, self._hide_toast)
        return False

    def confirm(self, title, text, ok_label, on_ok, danger=False):
        """Ask before doing something, inside the window and in its own style (not a system pop-up).
        Esc, Cancel or a click outside the card leaves things as they are."""
        ok = button(ok_label, lambda: (self._close_sheet(), on_ok()), primary=not danger,
                    cls="dangerfill" if danger else None)
        self.sheet(title, text, None, [ok])

    def _count_workspaces(self):
        """How many workspaces Hyprland has in use, for the Workspace icon's dots (asked every few seconds)."""
        try:
            import orb_desktop
            h = orb_desktop.hypr()
            if h is not None:
                P.set_workspaces(max(1, len([w for w in h.workspaces() if (w.get("id") or 0) > 0])))
        except Exception:
            pass
        return True

    def preview_colors(self, colors, style=""):
        """Orb-it in these colours for now (the theme editor), without saving them: restyle() puts back the saved
        ones. Light mode's version of them when Orb-it is light."""
        if not TH:
            return
        TH.COLORS.clear()
        TH.COLORS.update(TH.DEFAULT_COLORS)
        TH.COLORS.update({k: v for k, v in colors.items() if k in TH.COLORS})
        if getattr(TH, "LIGHT", False):
            TH.COLORS.update(TH.light_palette(TH.COLORS, TH.LOOK, style))
        self.restyle(reload=False)
        P._redraw_pictures()

    def restyle(self, reload=True):
        """Take the style picked under Universe-all: colours, font, and the icons drawn in them."""
        if reload:
            reload_theme()
        screen = self.get_screen()
        prov = Gtk.CssProvider()
        prov.load_from_data(styled_css())
        if self._css is not None:
            Gtk.StyleContext.remove_provider_for_screen(screen, self._css)
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if not getattr(self, "_no_switch_outline", None):
            # a switch's ring is drawn on it (_switch_ring): no other outline or shadow round it, whatever the
            # GTK theme or ~/.config/gtk-3.0/gtk.css says (the theme's dotted focus outline showed as corners)
            self._no_switch_outline = Gtk.CssProvider()
            self._no_switch_outline.load_from_data(b"switch, switch:focus, switch:checked, switch:checked:focus, switch slider, switch:focus slider { outline-style: none; outline-width: 0; } switch:focus, switch:checked:focus { box-shadow: none; }")
            Gtk.StyleContext.add_provider_for_screen(screen, self._no_switch_outline,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self._css = prov
        self.queue_draw()

    def sheet(self, title, text, content=None, buttons=(), close="Cancel"):
        """A card over the dimmed window: title, text, anything else (content), then Cancel and the
        given buttons. Cancel is focused, so a stray Enter does nothing. close: its words, for a sheet
        that's only to read ("Close")."""
        back = self.get_focus() if self._sheet is None else getattr(self, "_sheet_return", None)
        self._close_sheet()
        self._sheet_return = back                    # (the keyboard goes back there once it's closed)
        scrim = Gtk.EventBox()
        scrim.get_style_context().add_class("scrim")
        scrim.connect("button-press-event", lambda *_: (self._nudge_sheet(), True)[1])   # only Cancel closes it
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.get_style_context().add_class("card")
        box.get_style_context().add_class("sheet")
        box.set_size_request(max(200, min(440, self.get_allocated_width() - 24)), -1)
        holder = Gtk.EventBox()                  # clicks on the card don't reach the scrim
        holder.set_visible_window(False)
        holder.connect("button-press-event", lambda *_: True)
        fit = Fitting()                          # (a window shorter than the card: it scrolls)
        fit.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        fit.add(box)
        holder.add(fit)
        holder.set_halign(Gtk.Align.CENTER)
        holder.set_valign(Gtk.Align.CENTER)
        box.pack_start(label(title, "big", wrap=True), False, False, 0)
        if text:
            body = label(text, "sheettext", wrap=True)
            body.set_max_width_chars(52)
            box.pack_start(body, False, False, 0)
        if content is not None:
            box.pack_start(content, False, False, 0)
        btns = Gtk.Box(spacing=10)
        btns.set_halign(Gtk.Align.END)
        btns.set_margin_top(6)
        cancel = button(close, self._close_sheet)
        self._sheet_cancel = cancel                  # a page can count down on it (close_sheet_soon)
        btns.pack_start(cancel, False, False, 0)
        for b in buttons:
            btns.pack_start(b, False, False, 0)
        for b in [cancel, *buttons]:                 # the button under the mouse is the one Enter presses
            b.connect("enter-notify-event", lambda w, *_: (w.grab_focus() if w.get_sensitive() else None, False)[1])
        # Enter answers yes: the confirm button starts focused (ringed), unless it does something that can't
        # be undone (red), where Cancel does
        first = next((b for b in buttons if b.get_style_context().has_class("pri")), None)
        box.pack_start(btns, False, False, 0)
        layer = Gtk.Overlay()
        layer.add(scrim)
        layer.add_overlay(holder)
        self._overlay.add_overlay(layer)
        layer.show_all()
        self._sheet = layer
        self._sheet_card = box
        (first if first is not None and first.get_sensitive() else cancel).grab_focus()

    def _nudge_sheet(self):
        """A click beside the card: it stays open (a sign-in or install may be under way) and its border
        lights up for a moment to show where it is."""
        card = getattr(self, "_sheet_card", None)
        if card is None or self._sheet is None:
            return
        if getattr(self, "_sheet_stop", None):
            self._sheet_stop()
        ctx = card.get_style_context()
        ctx.add_class("nudge")
        if getattr(self, "_nudge_id", 0):
            GLib.source_remove(self._nudge_id)

        def off():
            self._nudge_id = 0
            ctx.remove_class("nudge")
            return False
        self._nudge_id = GLib.timeout_add(450, off)

    def close_sheet_soon(self, secs=5.0):
        """Close the open card after secs unless you click or type in the window first. Cancel fills
        with red from left to right as the time runs out."""
        sheet, cancel = self._sheet, getattr(self, "_sheet_cancel", None)
        if sheet is None or cancel is None:
            return
        css = Gtk.CssProvider()
        cancel.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        start = time.monotonic()
        state = {"tick": 0, "ids": []}

        def paint(frac):
            pct = max(0.0, min(100.0, frac * 100))
            css.load_from_data((".btn { background-image: linear-gradient(to right, rgba(255, 90, 110, 0.75) "
                                f"{pct:.1f}%, transparent {pct:.1f}%); }}").encode())

        def stop(*_):
            if state["tick"]:
                GLib.source_remove(state["tick"])
                state["tick"] = 0
            for sid in state["ids"]:
                try:
                    self.disconnect(sid)
                except TypeError:
                    pass
            state["ids"] = []
            if cancel.get_realized():
                paint(0)
            return False

        def tick():
            if self._sheet is not sheet:              # closed or replaced meanwhile
                state["tick"] = 0
                stop()
                return False
            frac = (time.monotonic() - start) / secs
            paint(frac)
            if frac >= 1:
                state["tick"] = 0
                stop()
                self._close_sheet()
                return False
            return True
        state["ids"] = [self.connect("button-press-event", stop), self.connect("key-press-event", stop)]
        self._sheet_stop = stop                       # a click beside the card stops it too
        paint(0)
        state["tick"] = GLib.timeout_add(40, tick)

    def _close_sheet(self):
        if self._sheet is not None:
            self._sheet.destroy()
            self._sheet = None
            self._sheet_card = None
            self._sheet_stop = None
            back, self._sheet_return = getattr(self, "_sheet_return", None), None
            if back is not None and back.get_mapped() and back.get_toplevel() is self:
                back.grab_focus()

    def _hide_toast(self):
        self._toast_id = 0                    # it has fired: nothing left to remove
        self.toast_rev.set_reveal_child(False)
        return False

    def _drag(self, w, ev):
        if ev.button == 1:
            self._moving_since = GLib.get_monotonic_time()
            self.begin_move_drag(ev.button, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def _moving(self):
        """Being dragged: from the press on the bar until the pointer comes back to the window (the compositor
        has the pointer meanwhile), at most 10 seconds. The status updates wait meanwhile."""
        t = getattr(self, "_moving_since", 0)
        return bool(t) and GLib.get_monotonic_time() - t < 10_000_000

    def _moved(self, *_):
        if getattr(self, "_moving_since", 0):
            self._moving_since = 0
            if getattr(self.status, "_held", False):
                self.status._tell()              # the updates that waited
        return False

    def _key(self, w, ev):
        cap = getattr(self, "_key_capture", None)
        if cap is not None:                      # typing a new shortcut: every key goes to it; Esc leaves it be
            if ev.keyval == Gdk.KEY_Escape and capture_cancel() is not None:
                capture_cancel()()
                return True
            return cap(ev)
        if ev.keyval in self.MOVE_KEYS:
            self._by_key = True                   # a box reached this way waits for Enter (not one a question
            GLib.idle_add(lambda: setattr(self, "_by_key", False))   # puts the keyboard in, to type its answer)
        took = self._box_keys(ev)
        if took is not None:
            return took
        if getattr(self, "_offer_cb", None) is not None and self.offer_rev.get_reveal_child():
            if ev.keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Left,
                             Gdk.KEY_KP_Right, Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
                if ev.keyval in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
                    self._offer_pick_set(False)  # Not now is on the left
                elif ev.keyval in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
                    self._offer_pick_set(True)
                else:
                    self._offer_pick_set(not self._offer_pick)
                return True
            if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space):
                if self._offer_pick:             # an offer showing (restart the apps?): Enter presses the
                    self._offer_taken()          # ringed button: the offer's, unless you moved to Not now
                else:
                    self._offer_declined()
                return True
            if ev.keyval == Gdk.KEY_Escape:
                self._offer_declined()           # and Esc declines it (it doesn't close the window)
                return True
        if ev.keyval == Gdk.KEY_Escape:
            pop = self._focus_popover()
            if pop is not None:
                pop.popdown()                    # a menu open: Esc closes the menu
                return True
            if self._sheet is not None:
                self._close_sheet()              # Esc closes the question first, then the window
            else:
                self.close()
            return True
        if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (Gdk.KEY_q, Gdk.KEY_w):
            self.close()
            return True
        return self._navigate(ev)

    # -- the keyboard
    PAGE_KEYS = ("all", "trajectory", "launchpad", "mission", "hyprspace", "inbox", "system", "workspace", "time", "focus", "doctor")
    MOVE_KEYS = {Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab, Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right,
                 Gdk.KEY_KP_Up, Gdk.KEY_KP_Down, Gdk.KEY_KP_Left, Gdk.KEY_KP_Right, Gdk.KEY_Home, Gdk.KEY_End,
                 Gdk.KEY_Page_Up, Gdk.KEY_Page_Down, Gdk.KEY_F6}

    # -- boxes you type in, and dropdowns: the arrows go on to the next control; Enter (or typing) to type
    ARROWS = {Gdk.KEY_Up: Gtk.DirectionType.UP, Gdk.KEY_KP_Up: Gtk.DirectionType.UP,
              Gdk.KEY_Down: Gtk.DirectionType.DOWN, Gdk.KEY_KP_Down: Gtk.DirectionType.DOWN,
              Gdk.KEY_Left: Gtk.DirectionType.LEFT, Gdk.KEY_KP_Left: Gtk.DirectionType.LEFT,
              Gdk.KEY_Right: Gtk.DirectionType.RIGHT, Gdk.KEY_KP_Right: Gtk.DirectionType.RIGHT}
    ENTER = (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)

    def _move_focus(self, way):
        """On to the previous (↑ ←) or next (↓ →) control, in Tab's order: the same way every time."""
        back = way in (Gtk.DirectionType.UP, Gtk.DirectionType.LEFT)
        tab = Gtk.DirectionType.TAB_BACKWARD if back else Gtk.DirectionType.TAB_FORWARD
        root = self._sheet_card if self._sheet is not None and self._sheet_card is not None else self
        self._by_key = True                       # (the box it lands on waits for Enter)
        if root is self:
            f = self.get_focus()
            if f is None or not self._spatial(f, way):
                if f is None:
                    self._step(not back)
        elif not root.child_focus(tab):
            self.set_focus(None)
            root.child_focus(tab)                 # (a question: round again from the other end)
        self.keyboard_used(True)

    def _spatial(self, f, way):
        """To the nearest control in that direction, by where things sit on the page (as laid out, not as
        scrolled: the header stays above everything in the page). The ones straight that way, within a 45°
        cone, first; off to the side costs three times as much. Nothing in the cone: ↓ ↑ take the nearest that
        way at all; ← from the page goes to this page in the sidebar; → stays. False: nothing that way."""
        def box(w):
            xy = w.translate_coordinates(self, 0, 0)
            if xy is None:
                return None
            x, y = xy
            sws = []
            p = w.get_parent()
            while p is not None:
                if isinstance(p, Gtk.ScrolledWindow):
                    sws.append(p)
                p = p.get_parent()
            if sws:                               # where it is with the page scrolled to the top (a list
                page_sw = sws[-1]                 # scrolled inside the page stays as it shows)
                x += page_sw.get_hadjustment().get_value()
                y += page_sw.get_vadjustment().get_value()
            return_hidden = False
            for inner in sws[:-1]:                # in a list's scrolled part, out of sight there: only from
                ixy = w.translate_coordinates(inner, 0, 0)     # inside the same list (it scrolls to it)
                a_ = w.get_allocation()
                if ixy is None or ixy[1] + a_.height <= 0 or ixy[1] >= inner.get_allocated_height():
                    if f is None or not f.is_ancestor(inner):
                        return_hidden = True
            if return_hidden:
                return None
            a = w.get_allocation()
            return x, y, x + a.width, y + a.height
        me = box(f)
        if me is None:
            return False
        mx, my = (me[0] + me[2]) / 2, (me[1] + me[3]) / 2

        def card_of(w):
            p = w.get_parent()
            while p is not None and not p.get_style_context().has_class("card"):
                p = p.get_parent()
            return p
        mine = card_of(f)
        col = box(mine) if mine is not None else me          # (the column it's in: its card's width)
        cone, column, anywhere = [], [], []
        navs = set(self.nav_buttons.values())
        for w in self._stops():
            if w is f or self._skipped_row(w) or not w.get_mapped() or not w.get_sensitive():
                continue
            if f not in navs and w in navs and way != Gtk.DirectionType.LEFT:
                continue                          # (the sidebar is reached with ←, not ↑ ↓ →)
            b = box(w)
            if b is None or b[2] - b[0] < 2 or b[3] - b[1] < 2:
                continue
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            if way in (Gtk.DirectionType.DOWN, Gtk.DirectionType.UP):
                down = way == Gtk.DirectionType.DOWN
                ahead = (cy - my) if down else (my - cy)
                side = max(0, b[0] - me[2], me[0] - b[2])
                ok = (b[1] >= me[1] + 2 if down else b[3] <= me[3] - 2) and ahead > 1
            else:
                right = way == Gtk.DirectionType.RIGHT
                ahead = (cx - mx) if right else (mx - cx)
                side = max(0, b[1] - me[3], me[1] - b[3])
                ok = (b[0] >= me[0] + 2 if right else b[2] <= me[2] - 2) and ahead > 1
            if not ok:
                continue
            d = ahead + 3 * side
            same_col = col is not None and b[0] < col[2] and b[2] > col[0]
            if way in (Gtk.DirectionType.DOWN, Gtk.DirectionType.UP) and same_col:
                column.append((d, w))             # ↓ ↑ keep to the column (the card's width) while they can
            elif side <= ahead:
                cone.append((d, w))
            else:
                anywhere.append((d, w))
        pick = None
        if way in (Gtk.DirectionType.DOWN, Gtk.DirectionType.UP) and column:
            pick = min(column, key=lambda t: t[0])[1]
        if pick is None and cone:
            pick = min(cone, key=lambda t: t[0])[1]
        if pick is None and way in (Gtk.DirectionType.DOWN, Gtk.DirectionType.UP) and anywhere:
            pick = min(anywhere, key=lambda t: t[0])[1]
        if pick is None and way == Gtk.DirectionType.LEFT and f not in navs:
            pick = self.nav_buttons.get(self._page_now())
        if pick is None:
            return False
        if pick in navs:                          # off the page's left edge: this page in the sidebar
            pick = self.nav_buttons.get(self._page_now(), pick)
        self._by_key = True
        pick.grab_focus()
        self.keyboard_used(True)
        return True

    @staticmethod
    def _skipped_row(w):
        """A list's row that only holds controls (a step and its switch, a machine, a ring): not a stop of its
        own, the keyboard goes to what's in it. (A row you pick, in a list of apps, stays one.)"""
        if not isinstance(w, Gtk.ListBoxRow) or w.get_activatable():
            return False
        found = []

        def look(x):
            if found:
                return
            if x.get_can_focus() and x.get_visible() and x.get_sensitive():
                found.append(x)
            elif isinstance(x, Gtk.Container):
                x.forall(look)
        child = w.get_child()
        if child is not None:
            look(child)
        return bool(found)

    def _stops(self):
        """Every stop in the window, in Tab's order (GTK's), found without moving there for good."""
        f = self.get_focus()
        out = []
        self._probing = True
        try:
            self.set_focus(None)
            for _i in range(600):
                if not self.child_focus(Gtk.DirectionType.TAB_FORWARD):
                    break
                w = self.get_focus()
                if w is None or w in out:
                    break
                out.append(w)
        finally:
            if f is not None and f.get_toplevel() is self:
                f.grab_focus()
            else:
                self.set_focus(None)
            self._probing = False
        return out

    def _step(self, forward):
        """On to the next (or previous) stop, the rows that only hold controls left out."""
        f = self.get_focus()
        stops = [w for w in self._stops() if not self._skipped_row(w)]
        self.keyboard_used(True)
        if not stops:
            return
        here = f
        if here is not None and here not in stops:   # (on a row left out: from what's in it)
            inside = [w for w in stops if w.is_ancestor(here)]
            here = inside[0] if inside else None
            if here is not None and forward:
                here.grab_focus()
                return
        if here is None:
            stops[0 if forward else -1].grab_focus()
            return
        i = stops.index(here)
        stops[(i + (1 if forward else -1)) % len(stops)].grab_focus()

    def _box_keys(self, ev):
        """A box you type in, reached with the keyboard, waits: the arrows go on to the next control, and
        Enter (or Space, or just typing) starts typing in it. Typing: the arrows move in the text; Enter or
        Esc is done (Enter also does what the box does with it). A dropdown: the arrows go on too; Enter or
        Space opens it. None: not for here."""
        f = self.get_focus()
        st = ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
        if f is None or st:
            return None
        kv = ev.keyval
        if isinstance(f, Gtk.ToggleButton) and f.get_ancestor(Gtk.ComboBox) is not None and kv in self.ARROWS:
            self._move_focus(self.ARROWS[kv])
            return True
        if not isinstance(f, Gtk.Entry):
            return None
        if f is self._editing:
            if kv == Gdk.KEY_Escape:
                self._end_edit(f)
                return True
            if kv in self.ENTER:
                self._end_edit(f)
                return False                      # (and the box's own Enter: a search, a value taken)
            return None
        if not getattr(f, "_nav_locked", False):
            return None
        if kv in self.ARROWS:
            self._move_focus(self.ARROWS[kv])
            return True
        if kv in self.ENTER or kv in (Gdk.KEY_space, Gdk.KEY_KP_Space):
            self._start_edit(f)
            return True
        ch = ev.string or ""
        if len(ch) == 1 and ch.isprintable():
            self._start_edit(f)                   # typing straight away: the key goes in
            return False
        return None

    def _lock(self, f):
        if isinstance(f, Gtk.Entry) and f.get_editable() and not getattr(f, "_nav_locked", False):
            f._nav_locked = True
            f.set_editable(False)

    def _unlock(self, f):
        if f is not None and getattr(f, "_nav_locked", False):
            f._nav_locked = False
            f.set_editable(True)

    def _start_edit(self, f):
        self._unlock(f)
        self._editing = f
        f.get_style_context().add_class("editing")
        f.set_position(-1)

    def _end_edit(self, f):
        self._editing = None
        f.get_style_context().remove_class("editing")
        if f.has_focus() and self.get_style_context().has_class("kbd"):
            self._lock(f)

    def _unlock_entry(self):
        """Clicked: a waiting box is for typing straight away."""
        f = self.get_focus()
        if isinstance(f, Gtk.Entry) and getattr(f, "_nav_locked", False):
            self._start_edit(f)

    def _focus_moving(self, _w, new):
        if getattr(self, "_probing", False):
            return
        if not getattr(self, "_redraw_soon", False):  # a ring reaches past its control: the window is redrawn
            self._redraw_soon = True                   # once the keyboard has moved, so none is left behind
            GLib.idle_add(lambda: (setattr(self, "_redraw_soon", False), self.queue_draw(), False)[2])
        old = self.get_focus()                    # (before the move)
        if old is not None and old is not new and isinstance(old, Gtk.Entry):
            if old is self._editing:
                self._editing = None
                old.get_style_context().remove_class("editing")
            self._unlock(old)
        if isinstance(new, Gtk.Entry) and getattr(self, "_by_key", False):
            GLib.idle_add(self._lock_if_keys, new)

    def _lock_if_keys(self, f):
        if f.has_focus() and f is not self._editing and self.get_style_context().has_class("kbd"):
            self._lock(f)
        return False

    def _area_ring(self, widget):
        """A part with nothing to press in it (the Doctor's report) has the keyboard: its ring is drawn over
        what's in it, so the cards scrolling past don't cover it."""
        if not isinstance(widget, Gtk.ScrolledWindow) or getattr(widget, "_ringed", False):
            return
        widget._ringed = True

        def draw(w, cr):
            if not w.has_focus() or not self.get_style_context().has_class("kbd"):
                return False
            ok, teal = self.get_style_context().lookup_color("teal")
            a = w.get_allocation()
            x, y, wd, ht, r = 1, 1, a.width - 2, a.height - 2, 12
            cr.new_sub_path()
            cr.arc(x + wd - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + wd - r, y + ht - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + ht - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
            cr.close_path()
            cr.set_line_width(2)
            Gdk.cairo_set_source_rgba(cr, teal if ok else Gdk.RGBA(0.3, 0.8, 0.8, 1))
            cr.stroke()
            return False
        widget.connect_after("draw", draw)
        widget.connect("focus-out-event", lambda w, e: (w.queue_draw(), False)[1])
        widget.queue_draw()

    def _switch_ring(self, widget):
        """A switch's focus ring, drawn on the switch itself (one outside it gets cut off, and in the style's
        colour it would vanish against a switch that's on): a light line round its edge with a dark gap inside
        it when it's on, the style's colour when it's off."""
        if not isinstance(widget, Gtk.Switch) or getattr(widget, "_ringed", False):
            return
        widget._ringed = True

        def draw(w, cr):
            if not w.has_focus() or not self.get_style_context().has_class("kbd"):
                return False
            ctx = self.get_style_context()
            a = w.get_allocation()
            sc = w.get_style_context()
            m = sc.get_margin(sc.get_state())       # the switch itself, inside any margin the GTK theme gives it
            x, y, wd, ht = m.left, m.top, a.width - m.left - m.right, a.height - m.top - m.bottom
            if wd < 8 or ht < 8:
                return False

            def pill(inset):
                r = (ht - 2 * inset) / 2
                cr.new_sub_path()
                cr.arc(x + wd - inset - r, y + ht / 2, r, -math.pi / 2, math.pi / 2)
                cr.arc(x + inset + r, y + ht / 2, r, math.pi / 2, 3 * math.pi / 2)
                cr.close_path()
            cr.save()
            cr.rectangle(x, y, wd, ht)              # (and nothing outside it)
            cr.clip()
            ok_t, teal = ctx.lookup_color("teal")
            ok_x, text = ctx.lookup_color("text")
            ok_c, card = ctx.lookup_color("card")
            cr.set_line_width(2)                  # (each line wholly inside the switch, on whole pixels, round its own curve: none
            if w.get_active():                     # of it cut off at the edge, at any screen scale)
                if ok_c:
                    pill(3); Gdk.cairo_set_source_rgba(cr, card); cr.stroke()
                pill(1)
                Gdk.cairo_set_source_rgba(cr, text if ok_x else Gdk.RGBA(1, 1, 1, 1))
            else:
                pill(1)
                Gdk.cairo_set_source_rgba(cr, teal if ok_t else Gdk.RGBA(0.3, 0.8, 0.8, 1))
            cr.stroke()
            cr.restore()
            return False
        widget.connect_after("draw", draw)
        widget.queue_draw()

    def keyboard_used(self, on=True):
        """Focus rings show while the keyboard is in use; a click puts them away."""
        ctx = self.get_style_context()
        if on and not ctx.has_class("kbd"):
            ctx.add_class("kbd")
            f = self.get_focus()
            if f is not None:
                f.queue_draw()
                self._show_focus(f)
        elif not on and ctx.has_class("kbd"):
            ctx.remove_class("kbd")

    def _focus_popover(self):
        w = self.get_focus()
        while w is not None:
            if isinstance(w, Gtk.Popover):
                return w
            w = w.get_parent()
        return None

    def start_focus(self):
        """Opening: the keyboard starts on this page in the sidebar (not on the close button, GTK's first pick),
        so the arrows go from there: up and down through the pages, right into the page."""
        nb = self.nav_buttons.get(self._page_now())
        f = self.get_focus()
        if nb is not None and (f is None or f is self._close_btn):
            nb.grab_focus()
        return False

    def _page_now(self):
        return self.stack.get_visible_child_name() or "all"

    def _to_page(self, key, focus_nav=True):
        self.go(key)
        if focus_nav and self.nav_buttons.get(key) is not None:
            self.nav_buttons[key].grab_focus()

    def _into_page(self):
        """The keyboard to the first thing on this page."""
        sw = self.stack.get_visible_child()
        if sw is None:
            return
        self.set_focus(None)
        sw.child_focus(Gtk.DirectionType.TAB_FORWARD)

    def _navigate(self, ev):
        kv, st = ev.keyval, ev.state
        ctrl, alt, shift = (bool(st & Gdk.ModifierType.CONTROL_MASK), bool(st & Gdk.ModifierType.MOD1_MASK),
                            bool(st & Gdk.ModifierType.SHIFT_MASK))
        if kv in self.MOVE_KEYS:
            self.keyboard_used(True)
        f = self.get_focus()
        typing = isinstance(f, (Gtk.Entry, Gtk.TextView))
        updown = kv in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up, Gdk.KEY_KP_Down)
        # a slider: Left and Right move it, Up and Down go on to what's above or below (as in the orbs)
        if isinstance(f, Gtk.Scale) and f.get_orientation() == Gtk.Orientation.HORIZONTAL and updown and not ctrl:
            self._move_focus(self.ARROWS[kv])
            return True
        # in a list's row (a step's switch): ↑ and ↓ go on to the next row's, as Tab does (the list's own
        # ↑ ↓ put the keyboard on the rows themselves)
        if updown and not ctrl and f is not None and f.get_ancestor(Gtk.ListBoxRow) is not None and \
                self._skipped_row(f.get_ancestor(Gtk.ListBoxRow)):
            self._spatial(f, self.ARROWS[kv])
            return True
        # Tab: GTK's order, but a list's row that only holds controls (a step: its switch) isn't a stop itself
        if kv in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not ctrl and not alt and self._sheet is None:
            self._step(not (kv == Gdk.KEY_ISO_Left_Tab or shift))
            return True
        # a part with nothing to press in it (the Doctor's report) has the keyboard: the keys scroll it
        if isinstance(f, Gtk.ScrolledWindow) and not ctrl and kv in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up,
                Gdk.KEY_KP_Down, Gdk.KEY_Page_Up, Gdk.KEY_Page_Down, Gdk.KEY_Home, Gdk.KEY_End):
            adj = f.get_vadjustment()
            step = {Gdk.KEY_Up: -48, Gdk.KEY_KP_Up: -48, Gdk.KEY_Down: 48, Gdk.KEY_KP_Down: 48,
                    Gdk.KEY_Page_Up: -adj.get_page_size() * 0.9, Gdk.KEY_Page_Down: adj.get_page_size() * 0.9}.get(kv)
            top, bottom = adj.get_lower(), adj.get_upper() - adj.get_page_size()
            v = top if kv == Gdk.KEY_Home else bottom if kv == Gdk.KEY_End else adj.get_value() + step
            adj.set_value(max(top, min(bottom, v)))
            return True
        pages = [k for k in self.PAGE_KEYS if k in self.nav_buttons]
        now = self._page_now()
        # a question (sheet) open: Tab goes round its buttons and boxes, not out to the page behind it
        if self._sheet is not None and kv in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not ctrl:
            card = self._sheet_card
            way = Gtk.DirectionType.TAB_BACKWARD if (kv == Gdk.KEY_ISO_Left_Tab or shift) else Gtk.DirectionType.TAB_FORWARD
            if card is not None and not card.child_focus(way):
                self.set_focus(None)
                card.child_focus(way)                    # (round again from the other end)
            return True
        if self._sheet is not None:
            return False
        # pages: Ctrl+Page Down / Up or Ctrl+Tab, Alt+1 … Alt+0
        step = {Gdk.KEY_Page_Down: 1, Gdk.KEY_Page_Up: -1}.get(kv) if ctrl else None
        if ctrl and kv in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            step = -1 if (kv == Gdk.KEY_ISO_Left_Tab or shift) else 1
        if step:
            i = pages.index(now) if now in pages else 0
            self._to_page(pages[(i + step) % len(pages)])
            self.keyboard_used(True)
            return True
        if alt and Gdk.KEY_0 <= kv <= Gdk.KEY_9:
            n = 9 if kv == Gdk.KEY_0 else kv - Gdk.KEY_1
            if n < len(pages):
                self._to_page(pages[n])
                self.keyboard_used(True)
            return True
        # F6: between the sidebar and the page
        if kv == Gdk.KEY_F6:
            nb = self.nav_buttons.get(now)
            if f is not None and f.is_ancestor(self.nav) and nb is not None:
                self._into_page()
            elif nb is not None:
                nb.grab_focus()
            return True
        # the sidebar: up and down go from page to page
        nav_now = next((k for k, b in self.nav_buttons.items() if b is f), None)
        if nav_now is not None and kv in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up, Gdk.KEY_KP_Down,
                                          Gdk.KEY_Home, Gdk.KEY_End):
            i = pages.index(nav_now)
            j = {Gdk.KEY_Up: i - 1, Gdk.KEY_KP_Up: i - 1, Gdk.KEY_Down: i + 1, Gdk.KEY_KP_Down: i + 1,
                 Gdk.KEY_Home: 0, Gdk.KEY_End: len(pages) - 1}[kv]
            self._to_page(pages[max(0, min(len(pages) - 1, j))])
            return True
        if nav_now is not None and kv in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            self._into_page()
            return True
        # the arrows, anywhere else on the page: to the nearest control that way, by where things are on the
        # screen (GTK's own looks only inside the card first, and misses the card beside or below)
        if kv in self.ARROWS and not ctrl and not alt and f is not None and self._sheet is None and \
                not f.get_style_context().has_class("spot") and not isinstance(f, (Gtk.Entry, Gtk.TextView)):
            if kv in (Gdk.KEY_Right, Gdk.KEY_KP_Right) and getattr(f, "into", None) is not None:
                self.set_focus(None)
                f.into().child_focus(Gtk.DirectionType.TAB_FORWARD)      # (a page's own tab: into what it shows)
                return True
            if isinstance(f, Gtk.Scale) and kv in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_KP_Left, Gdk.KEY_KP_Right):
                return False                      # (a slider: left and right move it)
            self._spatial(f, self.ARROWS[kv])
            return True
        # the keys, listed: F1, or ? when not typing
        if kv == Gdk.KEY_F1 or (kv == Gdk.KEY_question and not typing) or (ctrl and kv == Gdk.KEY_slash):
            self.keys_help()
            return True
        return False

    def keys_help(self):
        rows = [("Tab / Shift+Tab", "Next / previous control"),
                ("Arrows", "To the nearest control that way, across cards too (← at the edge: the sidebar)"),
                ("↑ ↓ in the sidebar", "Go from page to page (→ goes into the page)"),
                ("Ctrl+Page Down / Up", "Next / previous page (Ctrl+Tab too)"),
                ("Alt+1 … Alt+0", "Universe-all … Doctor"),
                ("F6", "Between the sidebar and the page"),
                ("Enter or Space", "Press the button, flip the switch, open the list, change a shortcut"),
                ("Enter on a box", "Type in it (or just start typing); Enter or Esc when you're done"),
                ("← → on a slider", "Move it (↑ ↓ go on to the next control)"),
                ("Arrows on the layout map", "From spot to spot (at its edge: back to the sidebar, or on); Enter opens the spot's menu"),
                ("Ctrl+arrows on the layout map", "Move the orb (or Launchpad) that way"),
                ("Esc", "Close the menu or question, then Orb-it"),
                ("F1 or ?", "These keys")]
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        grid.get_style_context().add_class("keys")
        for i, (k, what) in enumerate(rows):
            kl = label(k, "key")
            kl.get_style_context().add_class("key")
            grid.attach(kl, 0, i, 1, 1)
            grid.attach(label(what, wrap=True), 1, i, 1, 1)
        self.sheet("Keyboard", "Everything in Orb-it works from the keyboard.", grid)

    def _show_focus(self, widget):
        """While the keyboard is in use, the page (and any list) scrolls so the focused control is in view."""
        if widget is None or getattr(self, "_probing", False) or not self.get_style_context().has_class("kbd"):
            return
        GLib.idle_add(lambda: (self._scroll_to(widget), False)[1])     # (once it's laid out)

    def _scroll_to_top(self, widget):
        """Scroll the page so this widget starts near the top."""
        w = widget.get_parent()
        while w is not None:
            if isinstance(w, Gtk.ScrolledWindow) and w.get_child() is not None:
                xy = widget.translate_coordinates(_content(w), 0, 0)
                if xy is not None:
                    adj = w.get_vadjustment()
                    adj.set_value(min(max(adj.get_lower(), xy[1] - 12), adj.get_upper() - adj.get_page_size()))
                return
            w = w.get_parent()

    def _scroll_to(self, widget):
        if not widget.get_mapped():
            return
        w = widget.get_parent()
        while w is not None:
            if isinstance(w, Gtk.ScrolledWindow) and w.get_child() is not None:
                inner = w.get_child()
                xy = widget.translate_coordinates(_content(w), 0, 0)
                if xy is not None:
                    adj = w.get_vadjustment()
                    top, h = xy[1], widget.get_allocated_height()
                    m = 28
                    if top - m < adj.get_value():
                        adj.set_value(max(adj.get_lower(), top - m))
                    elif top + h + m > adj.get_value() + adj.get_page_size():
                        adj.set_value(min(adj.get_upper() - adj.get_page_size(), top + h + m - adj.get_page_size()))
            w = w.get_parent()


OPEN_STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "orbs",
                          "orb-it-open")


def remember_open(is_open):
    """Whether Orb-it is open, for the next login (hyprland/restore-orb-it.sh opens it again if it was). Ending the
    session doesn't close it this way, so it stays "open" then."""
    try:
        os.makedirs(os.path.dirname(OPEN_STATE), exist_ok=True)
        with open(OPEN_STATE, "w") as f:
            f.write("1\n" if is_open else "0\n")
    except OSError:
        pass


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.customizations.OrbIt")
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        go = Gio.SimpleAction.new("go", GLib.VariantType.new("s"))      # orb-it --page system (the System orb asks)
        go.connect("activate", lambda a, v: self.show_page(v.get_string()))
        self.add_action(go)

    def show_page(self, page):
        """A page by its name; "updates" is Universe-all, scrolled to its Updates card (the inbox's link)."""
        self.activate()
        if not self.win:
            return
        card = getattr(self.win, "_updates_card", None) if page == "updates" else None
        if card is not None:
            self.win.go("all")
            GLib.timeout_add(150, lambda: (self.win._scroll_to_top(card), False)[1])   # (once it's laid out)
        elif page in ("shortcuts", "screens"):                 # (tabs of Hyprspace)
            self.win.go("hyprspace")
            self.win.spaces["hyprspace"].space["go"](page)
        elif page in getattr(self.win, "nav_buttons", {}):
            self.win.go(page)

    def do_activate(self):
        if not self.win:
            self.win = Window(self)
            self.win.connect("delete-event", lambda *_: (remember_open(False), False)[1])   # closed by you
            remember_open(True)
        self.win.present()
        GLib.idle_add(self.win.start_focus)


if __name__ == "__main__":
    app = App()
    page = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv[:-1] else None
    if page:                                 # to the running Orb-it if there is one, else start on that page
        app.register(None)
        app.activate_action("go", GLib.Variant("s", page))
        if app.get_is_remote():
            sys.exit(0)
    sys.exit(app.run(sys.argv[:1]))
