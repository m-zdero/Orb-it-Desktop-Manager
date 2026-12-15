"""Keep windows clear of the orbs, edge by edge (Universe-all in Orb-it; "keep_clear" in
~/.config/orbs/theme.json, e.g. {"bottom": true}).

For each edge that's on, an invisible strip along that edge tells the compositor to keep maximized and tiled
windows out of the room the orbs use there (screen margin + orb inset + orb size). The orbs themselves
ignore it, so they stay in their corners.

With more than one screen, each screen that has orbs gets its own strips.

Every orb calls start() once. Hyprland adds up the strips on an edge, so exactly one orb holds each edge's
strip (on each screen): the one that gets its lock (in $XDG_RUNTIME_DIR). If that orb stops, its lock goes with it and
another orb takes the edge over within a few seconds. A change of setting restarts the orbs, which
read it again."""
import fcntl
import json
import os

from gi.repository import GLib, Gtk, GtkLayerShell

import theme as TH

EDGES = ("top", "bottom", "left", "right")
RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}"
_held = {}                 # (screen key, edge) -> (lock fd, strip window)


def wanted():
    """The edges turned on in theme.json."""
    try:
        with open(TH.CONFIG) as f:
            kc = json.load(f).get("keep_clear")
    except (OSError, ValueError, AttributeError):
        return []
    return [e for e in EDGES if isinstance(kc, dict) and kc.get(e) is True]


def room():
    """How far in from the edge the orbs reach."""
    return int(TH.MARGIN + TH.ORB_INSET + TH.ORB)


def _strip(edge, monitor=None):
    w = Gtk.Window()
    GtkLayerShell.init_for_window(w)
    if monitor is not None:
        GtkLayerShell.set_monitor(w, monitor)
    GtkLayerShell.set_namespace(w, "orbs-keep-clear")
    GtkLayerShell.set_layer(w, GtkLayerShell.Layer.BOTTOM)
    G = GtkLayerShell.Edge
    side = {"top": G.TOP, "bottom": G.BOTTOM, "left": G.LEFT, "right": G.RIGHT}[edge]
    along = (G.LEFT, G.RIGHT) if edge in ("top", "bottom") else (G.TOP, G.BOTTOM)
    for e in (side, *along):
        GtkLayerShell.set_anchor(w, e, True)
    GtkLayerShell.set_exclusive_zone(w, room())
    GtkLayerShell.set_keyboard_mode(w, GtkLayerShell.KeyboardMode.NONE)
    w.set_size_request(1, 1)               # a hairline along the edge; the reserved room is its exclusive zone
    screen = w.get_screen()
    if screen.get_rgba_visual():
        w.set_visual(screen.get_rgba_visual())
    w.set_app_paintable(True)
    w.connect("draw", lambda _w, cr: (cr.set_source_rgba(0, 0, 0, 0), cr.set_operator(1), cr.paint(), True)[3])

    def no_input(*_):                      # clicks go straight through it
        try:
            import cairo
            w.input_shape_combine_region(cairo.Region())
        except Exception:
            pass
    w.connect("realize", no_input)
    w.show_all()
    return w


def _screens():
    """[(key, Gdk.Monitor)] of the screens that have orbs (just the one, unknown, if it can't say)."""
    try:
        import placement as PL
        d = PL.load()
        found = [(x["key"], x["monitor"]) for x in PL.screens() if PL.layout(d, x["key"])]
        return found or [("", None)]
    except Exception:
        return [("", None)]


def _claim(edges):
    for key, mon in _screens():
        _claim_on(key, mon, edges)
    return True


def _claim_on(key, mon, edges):
    tag = "".join(c if c.isalnum() else "_" for c in key)[:40]
    for e in edges:
        if (key, e) in _held:
            continue
        name = f"orbs-keep-clear-{e}.lock" if not tag else f"orbs-keep-clear-{tag}-{e}.lock"
        try:
            fd = os.open(os.path.join(RUN, name), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)                   # another orb holds this edge
            continue
        try:
            _held[(key, e)] = (fd, _strip(e, mon))
        except Exception:
            os.close(fd)


def start():
    """Hold the strips for the edges that are on (now, or as soon as the orb holding one stops)."""
    try:
        edges = wanted()
        if edges:
            _claim(edges)
            GLib.timeout_add_seconds(5, lambda: _claim(edges))
    except Exception:
        pass                               # never a reason for an orb not to start
