import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio, GLib, Pango
from controls_helper import _svg_icon

def build_media_widgets(mode="dynamic"):
    """mode (Orb-it, Time: Media): "dynamic" shows the controls only while something is playing or paused,
    "on" always (with "Nothing playing" in between), "off" never."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    state = {"player": None, "dropdown_open": False}

    # 1. Dropdown full media card (Title + Artist + Controls)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_name("media-box")

    title_lbl = Gtk.Label()
    title_lbl.set_name("media-title")
    title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
    title_lbl.set_max_width_chars(20)
    title_lbl.set_halign(Gtk.Align.CENTER)

    artist_lbl = Gtk.Label()
    artist_lbl.set_name("media-artist")
    artist_lbl.set_ellipsize(Pango.EllipsizeMode.END)
    artist_lbl.set_max_width_chars(22)
    artist_lbl.set_halign(Gtk.Align.CENTER)

    btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    btn_row.set_halign(Gtk.Align.CENTER)

    # 2. Top-pill compact controls (visible only when active & dropdown is closed)
    mini_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    mini_box.set_name("media-mini")
    mini_box.set_valign(Gtk.Align.CENTER)

    MPRIS_PATH = "/org/mpris/MediaPlayer2"
    PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"

    def _call(name, iface, method, params=None, reply=None, cb=None):
        """Async D-Bus call; never blocks the pill."""
        def done(conn, res):
            try:
                out = conn.call_finish(res)
                if cb:
                    cb(out.unpack() if out is not None else None)
            except GLib.Error:
                if cb:
                    cb(None)
        bus.call(name, MPRIS_PATH, iface, method, params, reply,
                 Gio.DBusCallFlags.NONE, 500, None, done)

    def send_cmd(method):
        player = state["player"]
        if not player:
            return
        def after(_):
            GLib.timeout_add(150, lambda: (refresh(state["dropdown_open"]), False)[1])
        if method in ("Previous", "Next"):
            prop = "CanGoPrevious" if method == "Previous" else "CanGoNext"
            def got_can(res):
                if res is not None and not res[0]:
                    # no previous/next track: seek 10 s instead
                    _call(player, PLAYER_IFACE, "Seek",
                          GLib.Variant("(x)", (-10000000 if method == "Previous" else 10000000,)), None, after)
                else:
                    _call(player, PLAYER_IFACE, method, None, None, after)
            _call(player, "org.freedesktop.DBus.Properties", "Get",
                  GLib.Variant("(ss)", (PLAYER_IFACE, prop)), GLib.VariantType("(v)"), got_can)
        else:
            _call(player, PLAYER_IFACE, method, None, None, after)

    def make_btn(container, method, css_name):
        btn = Gtk.Button()
        btn.set_always_show_image(True)
        btn.set_name(css_name)
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.connect("button-press-event", lambda w, ev: (send_cmd(method), True)[1] if ev.button == 1 else False)
        container.pack_start(btn, False, False, 0)
        return btn

    prev_btn = make_btn(btn_row, "Previous", "media-btn")
    prev_btn.set_image(_svg_icon(["media-skip-backward"], "#e6eef3", 16))
    play_btn = make_btn(btn_row, "PlayPause", "media-btn")
    next_btn = make_btn(btn_row, "Next", "media-btn")
    next_btn.set_image(_svg_icon(["media-skip-forward"], "#e6eef3", 16))

    m_prev = make_btn(mini_box, "Previous", "media-mini-btn")
    m_prev.set_image(_svg_icon(["media-skip-backward"], "#e6eef3", 16))
    m_play = make_btn(mini_box, "PlayPause", "media-mini-btn")
    m_next = make_btn(mini_box, "Next", "media-mini-btn")
    m_next.set_image(_svg_icon(["media-skip-forward"], "#e6eef3", 16))

    if mode == "off":
        box.set_no_show_all(True)             # the panel's show_all() leaves it hidden
    box.pack_start(btn_row, False, False, 0)
    box.pack_start(title_lbl, False, False, 0)
    box.pack_start(artist_lbl, False, False, 0)

    def buttons(on):
        for b in (prev_btn, play_btn, next_btn):
            b.set_sensitive(on)

    def hide_all():
        state["player"] = None
        was_vis = mini_box.get_visible()
        if mode == "on":                     # always shown: nothing to control right now
            title_lbl.set_text("Nothing playing")
            if state.get("icon") != ("idle",):
                state["icon"] = ("idle",)
                play_btn.set_image(_svg_icon(["media-playback-start"], "#e6eef3", 18))
            buttons(False)
            box.show_all()
            artist_lbl.hide()
        else:
            box.hide()
        mini_box.hide()
        if was_vis and mini_box.get_toplevel():
            mini_box.get_toplevel().resize(1, 1)

    def apply(chosen, props):
        if mode == "off":
            state["player"] = chosen
            box.hide()
            mini_box.hide()
            return
        if not chosen or not props:
            hide_all()
            return
        state["player"] = chosen
        status = props.get("PlaybackStatus", "Stopped")
        meta = props.get("Metadata", {}) or {}
        title = meta.get("xesam:title", "") or chosen.split(".")[-1].capitalize()
        artists = meta.get("xesam:artist", [])
        artist = ", ".join(artists) if isinstance(artists, list) else str(artists)
        if status not in ("Playing", "Paused") and not meta.get("xesam:title"):
            hide_all()
            return
        title_lbl.set_text(str(title))
        artist_lbl.set_text(artist or "")
        icon = "media-playback-pause" if status == "Playing" else "media-playback-start"
        color = "#8ec5fc" if status == "Playing" else "#e6eef3"
        if state.get("icon") != (icon, color):
            state["icon"] = (icon, color)
            play_btn.set_image(_svg_icon([icon], color, 18))
            m_play.set_image(_svg_icon([icon], color, 18))
        buttons(True)
        box.show_all()
        if not artist:
            artist_lbl.hide()
        if state["dropdown_open"]:
            mini_box.hide()
        else:
            mini_box.show_all()

    def refresh(dropdown_open=False):
        state["dropdown_open"] = dropdown_open
        if state.get("busy"):
            state["again"] = True
            return
        state["busy"] = True

        def finish(chosen, props):
            state["busy"] = False
            apply(chosen, props)
            if state.pop("again", False):
                refresh(state["dropdown_open"])

        def got_names(res):
            players = [n for n in (res[0] if res else []) if n.startswith("org.mpris.MediaPlayer2.")]
            if not players:
                finish(None, None)
                return
            results = {}

            def got_props(p, r):
                results[p] = r[0] if r else None
                if len(results) < len(players):
                    return
                chosen = None
                for name in players:            # first playing player wins, else the first one
                    pr = results.get(name)
                    if pr is None:
                        continue
                    if pr.get("PlaybackStatus") == "Playing":
                        chosen = name
                        break
                    if chosen is None:
                        chosen = name
                finish(chosen, results.get(chosen) if chosen else None)

            for p in players:
                bus.call(p, MPRIS_PATH, "org.freedesktop.DBus.Properties", "GetAll",
                         GLib.Variant("(s)", (PLAYER_IFACE,)), GLib.VariantType("(a{sv})"),
                         Gio.DBusCallFlags.NONE, 500, None,
                         lambda c, r, p=p: got_props(p, _finish(c, r)))

        bus.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
                 None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, 500, None,
                 lambda c, r: got_names(_finish(c, r)))

    def _finish(conn, res):
        try:
            v = conn.call_finish(res)
            return v.unpack() if v is not None else None
        except GLib.Error:
            return None

    # Update when a player changes instead of polling every 400 ms.
    pending = {"id": 0}

    def soon(*_):
        if not pending["id"]:
            def go():
                pending["id"] = 0
                refresh(state["dropdown_open"])
                return False
            pending["id"] = GLib.timeout_add(100, go)

    bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                         MPRIS_PATH, None, Gio.DBusSignalFlags.NONE, soon, None)
    bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                         "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE,
                         lambda c, s, p, i, sig, params, u: soon() if params.unpack()[0].startswith("org.mpris.MediaPlayer2.") else None,
                         None)
    GLib.timeout_add_seconds(5, lambda: (refresh(state["dropdown_open"]), True)[1])   # safety net

    refresh(False)
    return box, mini_box, refresh
