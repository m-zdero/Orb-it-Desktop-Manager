"""The keyboard's own light, on keyboards that keep it to themselves: the Framework 16's keyboard modules (and other QMK
keyboards that answer VIA) change their backlight in their firmware, with Fn+Space, and Linux isn't told. They answer
when asked, on their settings connection (raw HID, usage page 0xFF60) — not the one your typing comes through.

That connection is root's only, until a rule lets the person at the computer use it (RULE, put in place by Orb-it after
you approve it in a password prompt). It reads and sets the keyboard's settings, like its light; it can't see what's typed.

  find()        [(path, readable)] of the settings connections there are
  level(path)   the light now, 0 to 100, or None
"""
import glob
import os
import select

RULE_PATH = "/etc/udev/rules.d/70-orbit-keyboard-light.rules"
# Framework's keyboard modules (ANSI, ISO, JIS): the settings connection only, interface 01. uaccess: the person logged
# in at the computer, and nobody else.
RULE = """# Orb-it: lets the person at this computer ask the keyboard module for its light (its settings connection only).
SUBSYSTEM=="hidraw", IMPORT{builtin}="usb_id"
SUBSYSTEM=="hidraw", ENV{ID_VENDOR_ID}=="32ac", ENV{ID_MODEL_ID}=="0012|0018|0019", ENV{ID_USB_INTERFACE_NUM}=="01", TAG+="uaccess"
"""
CHANNELS = (5, 1, 3, 2)      # VIA's LED matrix, backlight, RGB matrix, RGB light: each with brightness as its value 1
_channel = {}


def _settings_connection(h):
    try:
        with open(os.path.join(h, "device", "report_descriptor"), "rb") as f:
            d = f.read(16)
    except OSError:
        return False
    return d.startswith(b"\x06\x60\xff\x09\x61")      # (usage page 0xFF60, usage 0x61: QMK's raw HID)


def find():
    out = []
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        if _settings_connection(h):
            dev = "/dev/" + os.path.basename(h)
            out.append((dev, os.access(dev, os.R_OK | os.W_OK)))
    return out


def _ask(fd, *payload):
    os.write(fd, bytes([0, *payload]) + bytes(32 - len(payload)))
    for _ in range(4):                                  # (an answer to something else is passed over)
        r, _w, _x = select.select([fd], [], [], 0.15)
        if not r:
            return None
        got = os.read(fd, 32)
        if got[:1] == bytes([0xFF]) or got[:len(payload)] == bytes(payload):
            return got
    return None


def level(dev):
    try:
        fd = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        for ch in ([_channel[dev]] if dev in _channel else CHANNELS):
            got = _ask(fd, 0x08, ch, 1)                 # (VIA: get a value, that channel, its brightness)
            if got and got[0] == 0x08:
                _channel[dev] = ch
                return round(100 * got[3] / 255)
        return None
    except OSError:
        return None
    finally:
        os.close(fd)
