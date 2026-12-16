"""The keyboard for an open orb (or Mission Control's bar), the way Hyprland needs it.

An open orb takes the keyboard so its arrow keys work. If it kept it "exclusively", Hyprland would never let a
click elsewhere move the keyboard away, so the orb would never hear that you clicked off it and never close. So it
takes the keyboard exclusively for a moment (that's how a panel gets it at all), then holds it "on demand": it keeps
it, and a click on anything else takes it away, which closes the orb (unless Popup persistence is on)."""
from gi.repository import GLib

SETTLE_MS = 300


def take(win, LS):
    """win takes the keyboard now, and lets a click elsewhere take it away again."""
    try:
        LS.set_keyboard_mode(win, LS.KeyboardMode.EXCLUSIVE)
    except Exception:
        return
    gen = getattr(win, "_orb_kb_gen", 0) + 1
    win._orb_kb_gen = gen

    def soften():
        if getattr(win, "_orb_kb_gen", 0) != gen:
            return False                                  # (let go of, or taken again, since)
        try:
            if LS.get_keyboard_mode(win) == LS.KeyboardMode.EXCLUSIVE:
                LS.set_keyboard_mode(win, LS.KeyboardMode.ON_DEMAND)
        except Exception:
            pass
        return False
    GLib.timeout_add(SETTLE_MS, soften)


def hold(win, LS):
    """win takes the keyboard and keeps it until it lets go (no softening after). For Mission Control's bar
    when Hyprland moved the keyboard off it as it softened: typing has to reach the bar."""
    win._orb_kb_gen = getattr(win, "_orb_kb_gen", 0) + 1
    try:
        LS.set_keyboard_mode(win, LS.KeyboardMode.EXCLUSIVE)
    except Exception:
        pass


def release(win, LS):
    """win lets go of the keyboard."""
    win._orb_kb_gen = getattr(win, "_orb_kb_gen", 0) + 1
    try:
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
    except Exception:
        pass


def keys(win, LS, on):
    (take if on else release)(win, LS)
