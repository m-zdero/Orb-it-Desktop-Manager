from sysmenu_helper import register_menu
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio, GLib

def popup_dbusmenu(bus, bus_name, menu_path, event):
    try:
        bus.call_sync(
            bus_name, menu_path, "com.canonical.dbusmenu", "AboutToShow",
            GLib.Variant("(i)", (0,)), GLib.VariantType("(b)"),
            Gio.DBusCallFlags.NONE, 300, None
        )
    except Exception:
        pass
    res = bus.call_sync(
        bus_name, menu_path, "com.canonical.dbusmenu", "GetLayout",
        GLib.Variant("(iias)", (0, -1, [])), GLib.VariantType("(u(ia{sv}av))"),
        Gio.DBusCallFlags.NONE, 500, None
    ).unpack()
    root = res[1]
    menu = _build_menu(bus, bus_name, menu_path, root[2])
    menu.show_all()
    menu.popup_at_pointer(event)

def _build_menu(bus, bus_name, menu_path, children):
    menu = register_menu(Gtk.Menu())
    for item_var in children:
        item_id, props, sub = item_var
        if not props.get("visible", True):
            continue
        if props.get("type", "") == "separator":
            menu.append(Gtk.SeparatorMenuItem())
            continue
        label = props.get("label", "").replace("_", "")
        mi = Gtk.MenuItem(label=label)
        mi.set_sensitive(props.get("enabled", True))
        if sub:
            mi.set_submenu(_build_menu(bus, bus_name, menu_path, sub))
        else:
            mi.connect("activate", lambda _, iid=item_id: _send_event(bus, bus_name, menu_path, iid))
        menu.append(mi)
    return menu

def _send_event(bus, bus_name, menu_path, item_id):
    try:
        bus.call_sync(
            bus_name, menu_path, "com.canonical.dbusmenu", "Event",
            GLib.Variant("(isvu)", (item_id, "clicked", GLib.Variant("s", ""), 0)),
            None, Gio.DBusCallFlags.NONE, 300, None
        )
    except Exception:
        pass
