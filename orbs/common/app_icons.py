"""Which app a window belongs to, and word when icons change: the same for the dock, the Workspace orb and the tray, so
an app looks the same in all of them.

  Apps().for_window("filezilla")   the app, whatever its launcher is called (org.filezillaproject.Filezilla.desktop)
  icon_names(app)                  the names its launcher gives its icon
  watch(cb)                        cb() a moment after an app is added or removed, or an icon is drawn or chosen"""
import os

from gi.repository import Gio, GLib, Gtk

LINES_APPS = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                          "icons", "Lines", "scalable", "apps")
KIND_CATS = [                                    # (as Launchpad sorts apps into kinds: launchpad_core.py)
    ("games", {"Game", "ArcadeGame", "BoardGame", "CardGame", "LogicGame", "Emulator"}),
    ("code", {"Development", "IDE", "Debugger", "RevisionControl", "WebDevelopment", "TextEditor"}),
    ("graphics", {"Graphics", "2DGraphics", "3DGraphics", "RasterGraphics", "VectorGraphics", "Photography"}),
    ("media", {"AudioVideo", "Audio", "Video", "Music", "Player", "Recorder", "TV"}),
    ("internet", {"Network", "WebBrowser", "Email", "Chat", "InstantMessaging", "Telephony", "VideoConference"}),
    ("office", {"Office", "WordProcessor", "Spreadsheet", "Presentation", "Calendar", "Finance", "Viewer"}),
    ("files", {"FileManager", "FileTools", "Archiving", "Compression", "Filesystem"}),
    ("system", {"System", "Settings", "Monitor", "Security", "PackageManager", "TerminalEmulator"}),
]


def key_of(did):
    """An app as the dock knows it: org.gnome.Nautilus.desktop -> org.gnome.nautilus."""
    return (did[:-8] if did.endswith(".desktop") else did).lower()


class Apps:
    """Every app a launcher shows, found by its dock key, and by the window class its windows have."""

    def __init__(self):
        self.load()

    def load(self):
        self.by_key, self.by_class = {}, {}
        for info in Gio.AppInfo.get_all():
            if not isinstance(info, Gio.DesktopAppInfo) or not info.should_show():
                continue
            did = info.get_id() or ""
            k = key_of(did)
            if k in self.by_key:
                continue
            cats = set((info.get_categories() or "").split(";"))
            kind = next((kd for kd, names in KIND_CATS if cats & names), "other")
            app = {"key": k, "id": did, "name": info.get_display_name() or k, "info": info,
                   "icon": info.get_icon(), "kind": kind}
            self.by_key[k] = app
            for cls in (info.get_startup_wm_class(), k, k.split(".")[-1],
                        (info.get_executable() or "").split("/")[-1]):
                if cls:
                    self.by_class.setdefault(cls.lower(), app)

    def for_window(self, cls):
        """The app a window belongs to, by its class ("firefox", "org.gnome.Nautilus", "kitty"…)."""
        c = (cls or "").lower()
        if not c:
            return None
        return self.by_class.get(c) or self.by_key.get(c) or self.by_class.get(c.split(".")[-1])


def icon_names(app):
    i = app["icon"] if app else None
    if isinstance(i, Gio.ThemedIcon):
        return list(i.get_names())
    if isinstance(i, Gio.FileIcon) and i.get_file().get_path():
        return [i.get_file().get_path()]
    return []


_KEEP = []                                      # (monitors stop when nothing holds them)


def watch(cb):
    wait = {"id": 0}

    def now():
        wait["id"] = 0
        cb()
        return False

    def soon(*_):
        if wait["id"]:
            GLib.source_remove(wait["id"])
        wait["id"] = GLib.timeout_add(700, now)              # (Lines draws many at once: after the last)
    theme, apps = Gtk.IconTheme.get_default(), Gio.AppInfoMonitor.get()
    theme.connect("changed", soon)
    apps.connect("changed", soon)
    _KEEP.extend((theme, apps))
    try:
        mon = Gio.File.new_for_path(LINES_APPS).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        mon.connect("changed", soon)
        _KEEP.append(mon)
    except GLib.Error:
        pass
