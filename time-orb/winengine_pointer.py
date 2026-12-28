#!/usr/bin/env python3
"""Windows apps in FlowOS's Windows Engine: the pointer put right when it's stuck as resize arrows.

Moving into a Windows app, the pointer crosses the edge of its window, where Windows shows resize arrows. FlowOS's
viewer (an X11 program) doesn't always pass on that Windows went back to the plain arrow, so the picture stays until
something in Windows changes it (a text box, a link). Only the picture is wrong: the mouse itself is fine.

This watches the pointer as it comes in over an edge. If it's still resize arrows once it's well inside and has stayed
the same for a moment, the window gets the plain arrow back; the next picture Windows sends replaces it as usual. Resize
arrows that start inside the window (between two panes) are left alone. winengine_menu starts it when a Windows app
opens, and it ends by itself a little after the last one closes. It reads the pointer's picture and place, nothing
else."""
import ctypes as C
import fcntl
import os
import select
import sys
import time

CLASS = "flowengine"                    # the viewer's windows: flowengine-simpl-editor …
EDGE = 18                               # px from the window's edge where Windows' resize arrows belong
SETTLE_S = 0.3                          # the same arrows this long, well inside: stuck
ARRIVE_S = 1.2                          # arrows that come this soon after crossing the edge belong to the edge
GONE_S = 20                             # no Windows apps for this long: done

Win = C.c_ulong


class Img(C.Structure):
    _fields_ = [("x", C.c_short), ("y", C.c_short), ("w", C.c_ushort), ("h", C.c_ushort), ("hx", C.c_ushort),
                ("hy", C.c_ushort), ("serial", C.c_ulong), ("px", C.POINTER(C.c_ulong)), ("atom", C.c_ulong),
                ("name", C.c_char_p)]


class Hint(C.Structure):
    _fields_ = [("name", C.c_void_p), ("cls", C.c_void_p)]


class XcImg(C.Structure):
    _fields_ = [("version", C.c_uint), ("size", C.c_uint), ("w", C.c_uint), ("h", C.c_uint), ("hx", C.c_uint),
                ("hy", C.c_uint), ("delay", C.c_uint), ("px", C.POINTER(C.c_uint))]


class Pic:
    """The pointer's picture: its size, its middle, and whether it's resize arrows or a plain arrow."""

    def __init__(self, i):
        self.w, self.h, self.hx, self.hy, self.serial = i.w, i.h, i.hx, i.hy, i.serial
        self.px = [i.px[k] & 0xffffffff for k in range(i.w * i.h)]
        on = [(k % i.w, k // i.w) for k, v in enumerate(self.px) if v >> 24 > 90]
        xs, ys = [p[0] for p in on] or [0], [p[1] for p in on] or [0]
        self.bw, self.bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        self.any = len(on) > 8
        size = max(self.bw, self.bh)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        self.centred = self.any and abs(cx - i.hx) < size * .22 and abs(cy - i.hy) < size * .22
        self.arrow = self.any and i.hx - min(xs) < size * .2 and i.hy - min(ys) < size * .2 and self.bh > self.bw * 1.1

    def resize(self, side):
        """Resize arrows, for the edge crossed: sideways ones at the left and right, up-down ones (or a corner's) at the
        top and bottom. (A text pointer is tall and has its middle in the middle too: not at the left and right.)"""
        return self.centred and (self.bw > self.bh * 1.3 if side == "x" else True)


class Fixer:
    def __init__(self):
        self.X, self.F, self.Cu = C.CDLL("libX11.so.6"), C.CDLL("libXfixes.so.3"), C.CDLL("libXcursor.so.1")
        X, F, Cu = self.X, self.F, self.Cu
        P, I = C.c_void_p, C.c_int
        X.XOpenDisplay.restype = P
        for f, args in ((X.XDefaultRootWindow, [P]), (X.XFree, [P]), (X.XPending, [P]), (X.XNextEvent, [P, P]),
                        (X.XSync, [P, I]), (X.XSelectInput, [P, Win, C.c_long]), (X.XConnectionNumber, [P]),
                        (X.XDefineCursor, [P, Win, Win]), (X.XFreeCursor, [P, Win]), (X.XFlush, [P]),
                        (X.XGetClassHint, [P, Win, C.POINTER(Hint)]),
                        (X.XQueryTree, [P, Win, P, P, P, P]), (X.XQueryPointer, [P, Win] + [P] * 7),
                        (X.XGetGeometry, [P, Win] + [P] * 7), (F.XFixesGetCursorImage, [P]),
                        (F.XFixesSelectCursorInput, [P, Win, C.c_ulong]), (F.XFixesQueryExtension, [P, P, P]),
                        (Cu.XcursorImageLoadCursor, [P, P]), (Cu.XcursorLibraryLoadCursor, [P, C.c_char_p])):
            f.argtypes = args
        X.XCreateFontCursor.argtypes = [P, C.c_uint]
        X.XDefaultRootWindow.restype = X.XCreateFontCursor.restype = Win
        F.XFixesGetCursorImage.restype = C.POINTER(Img)
        Cu.XcursorImageLoadCursor.restype = Cu.XcursorLibraryLoadCursor.restype = Win
        self.d = X.XOpenDisplay(None)
        if not self.d:
            sys.exit(0)
        self.Xi, self.mouse = None, C.c_int()
        try:
            xi = C.CDLL("libXi.so.6")
            xi.XIGetClientPointer.argtypes = [P, Win, P]
            xi.XIDefineCursor.argtypes = [P, I, Win, Win]
            xi.XIUndefineCursor.argtypes = [P, I, Win]
            op, a, b = C.c_int(), C.c_int(), C.c_int()
            X.XQueryExtension.argtypes = [P, C.c_char_p, P, P, P]
            two, none = C.c_int(2), C.c_int(0)
            xi.XIQueryVersion.argtypes = [P, P, P]
            if X.XQueryExtension(self.d, b"XInputExtension", C.byref(op), C.byref(a), C.byref(b)) and \
                    xi.XIQueryVersion(self.d, C.byref(two), C.byref(none)) == 0:
                if not xi.XIGetClientPointer(self.d, 0, C.byref(self.mouse)):
                    self.mouse.value = 2                                # (X's own main pointer always has this number)
                self.Xi = xi
        except (OSError, AttributeError):
            pass
        self._quiet = C.CFUNCTYPE(I, P, P)(lambda _d, _e: 0)            # (a window that closed meanwhile: no matter)
        X.XSetErrorHandler(self._quiet)
        self.root = X.XDefaultRootWindow(self.d)
        X.XSelectInput(self.d, self.root, 1 << 19)                      # windows coming and going
        base, err = C.c_int(), C.c_int()
        F.XFixesQueryExtension(self.d, C.byref(base), C.byref(err))
        self.changed = base.value + 1                                   # (the event for: the picture changed)
        F.XFixesSelectCursorInput(self.d, self.root, 1)
        self.wins, self.watch, self.plain, self.look_at = set(), None, None, 0

    # ---- asking
    def pic(self):
        p = self.F.XFixesGetCursorImage(self.d)
        if not p:
            return None
        try:
            return Pic(p.contents)
        finally:
            self.X.XFree(p)

    def is_app(self, w):
        h = Hint()
        if not self.X.XGetClassHint(self.d, w, C.byref(h)):
            return False
        try:
            return any((C.string_at(v) if v else b"").lower().startswith(CLASS.encode()) for v in (h.name, h.cls))
        finally:
            for v in (h.name, h.cls):
                if v:
                    self.X.XFree(v)

    def find(self):
        """The Windows apps' windows (told when the pointer comes into one)."""
        r, p, kids, n = Win(), Win(), C.POINTER(Win)(), C.c_uint()
        if not self.X.XQueryTree(self.d, self.root, C.byref(r), C.byref(p), C.byref(kids), C.byref(n)):
            return
        now = {kids[i] for i in range(n.value) if kids[i] in self.wins or self.is_app(kids[i])}
        if kids:
            self.X.XFree(kids)
        for w in now - self.wins:
            self.X.XSelectInput(self.d, w, 1 << 4)                      # EnterWindowMask
        self.wins = now

    def where(self, w):
        """(how far the pointer is inside w, the nearest side), or None when it isn't in it."""
        r, ch, v = Win(), Win(), [C.c_int() for _ in range(4)]
        m = C.c_uint()
        if not self.X.XQueryPointer(self.d, w, C.byref(r), C.byref(ch), *[C.byref(x) for x in v], C.byref(m)):
            return None
        g, xy, s = Win(), (C.c_int * 2)(), (C.c_uint * 4)()
        if not self.X.XGetGeometry(self.d, w, C.byref(g), C.byref(xy, 0), C.byref(xy, 4), C.byref(s, 0), C.byref(s, 4),
                                   C.byref(s, 8), C.byref(s, 12)):
            return None
        x, y = v[2].value, v[3].value
        if not (0 <= x < s[0] and 0 <= y < s[1]):
            return None
        dx, dy = min(x, s[0] - 1 - x), min(y, s[1] - 1 - y)
        return min(dx, dy), "x" if dx <= dy else "y"

    # ---- putting it right
    def arrow(self, w):
        """The plain arrow as Windows last sent it, else the theme's."""
        cur = 0
        if self.plain:
            p = self.plain
            buf = (C.c_uint * len(p.px))(*p.px)
            im = XcImg(1, max(p.w, p.h), p.w, p.h, p.hx, p.hy, 0, C.cast(buf, C.POINTER(C.c_uint)))
            cur = self.Cu.XcursorImageLoadCursor(self.d, C.byref(im))
        for name in (b"left_ptr", b"default"):
            cur = cur or self.Cu.XcursorLibraryLoadCursor(self.d, name)
        cur = cur or self.X.XCreateFontCursor(self.d, 68)                # (X's own left_ptr)
        if not cur:
            return
        # a program sets its pointer for the window, or (GTK does) for the window and the mouse, which goes before the
        # other. The same way it did: anything else would hide the pictures it sends next
        before = self.pic()
        self.X.XDefineCursor(self.d, w, cur)
        self.X.XSync(self.d, 0)
        after = self.pic()
        if self.Xi and before and after and after.serial == before.serial:
            self.Xi.XIDefineCursor(self.d, self.mouse, w, cur)
            self.X.XSync(self.d, 0)
            after = self.pic()
            if after and after.serial == before.serial:                 # (neither shows: as it was)
                self.Xi.XIUndefineCursor(self.d, self.mouse, w)
        self.X.XFreeCursor(self.d, cur)                                 # (the window keeps it)
        self.X.XFlush(self.d)

    def entered(self, w):
        at = self.where(w)
        if at:
            self.watch = {"w": w, "side": at[1], "t": time.monotonic(), "serial": None, "since": 0}

    def at_edge(self):
        """The picture changed: to resize arrows, at the edge, from inside? Watched as if it came in there."""
        for w in self.wins:
            at = self.where(w)
            if at and at[0] < EDGE * 2:
                p = self.pic()
                if p and p.resize(at[1]):
                    self.entered(w)
                return

    def tick(self):
        """While a crossing is watched: True to go on."""
        s, now = self.watch, time.monotonic()
        at, p = self.where(s["w"]), self.pic()
        if at is None or p is None:
            return False
        if at[0] < EDGE:                                                # still at the edge: that's where they belong
            s.update(t=now, side=at[1], serial=None)
            return True
        if p.arrow:
            self.plain = p
        if not p.resize(s["side"]):
            return now - s["t"] < ARRIVE_S                              # (they can come late)
        if p.serial != s["serial"]:
            s.update(serial=p.serial, since=now)
        elif now - s["since"] >= SETTLE_S:
            self.arrow(s["w"])
            return False
        return True

    def run(self):
        ev, fd = (C.c_long * 24)(), self.X.XConnectionNumber(self.d)
        here = time.monotonic()
        self.find()
        while True:
            if self.wins:
                here = time.monotonic()
            elif time.monotonic() - here > GONE_S:
                return
            if not self.X.XPending(self.d):
                if self.watch:
                    select.select([fd], [], [], .08)
                    if not self.X.XPending(self.d) and not self.tick():
                        self.watch = None
                        p = self.pic()                                  # (what the plain arrow looks like, for later)
                        if p and p.arrow and self.wins:
                            self.plain = p
                    if not self.X.XPending(self.d):
                        continue
                elif not select.select([fd], [], [], 5)[0] and not self.X.XPending(self.d):
                    self.find()                                         # (a window that got its name late)
                    continue
            while self.X.XPending(self.d):
                self.X.XNextEvent(self.d, ev)
                kind = C.cast(ev, C.POINTER(C.c_int))[0]
                if kind == 7:                                           # EnterNotify (the window: 5th long)
                    self.entered(ev[4])
                elif kind == self.changed and self.changed and not self.watch:
                    self.at_edge()
                elif kind in (17, 18, 19):                              # gone, hidden, shown
                    self.look_at = 1
            if self.look_at:
                self.look_at = 0
                self.find()


def main():
    lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "orbit-winengine-pointer.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)                # one at a time
    except OSError:
        return
    try:
        Fixer().run()
    except (OSError, AttributeError) as e:                              # (a library that isn't here)
        print(f"winengine pointer: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
