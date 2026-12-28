#!/usr/bin/env python3
"""Windows apps in FlowOS's Windows Engine: the pointer put right when it shows the wrong picture.

A pointer is a picture and a hotspot (the pixel that clicks). When Windows changes its pointer, FlowOS's viewer (an X11
program) often sends the new hotspot with the picture from before: resize arrows with the plain arrow's hotspot, say, and
they stay until Windows changes the pointer again. The mouse itself is fine.

So the hotspot tells which picture belongs there. Each time the pointer changes over a Windows app, this checks that the
two go together; if they don't, the window gets the picture that does (as the viewer sent it before, or the theme's
arrow). The next one the viewer sends replaces it as usual. winengine_menu starts it when a Windows app opens, and it
ends by itself a little after the last one closes. It reads the pointer's picture and place, nothing else."""
import ctypes as C
import fcntl
import os
import select
import sys
import time

CLASS = "flowengine"                    # the viewer's windows: flowengine-simpl-editor …
WAIT_S = 0.05                           # after a change: the viewer can send two in a row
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
    """A pointer's picture, and where its own shape says its hotspot belongs."""

    def __init__(self, i):
        self.w, self.h, self.hx, self.hy, self.serial = i.w, i.h, i.hx, i.hy, i.serial
        self.px = tuple(i.px[k] & 0xffffffff for k in range(i.w * i.h))
        on = {(k % i.w, k // i.w) for k, v in enumerate(self.px) if v >> 24 > 90}
        self.own = None                                                 # (can't tell: a hand, a picture of an app's)
        self.drawn = len(on) > 8
        self.hit = any((i.hx + a, i.hy + b) in on for a in range(-2, 3) for b in range(-2, 3))   # drawn where it clicks
        if not self.drawn:
            return
        x0, x1 = min(x for x, _y in on), max(x for x, _y in on)
        y0, y1 = min(y for _x, y in on), max(y for _x, y in on)
        self.give = max(2.5, max(x1 - x0, y1 - y0) * .13)
        if sum((x0 + x1 - x, y0 + y1 - y) in on for x, y in on) > len(on) * .85:
            self.own = (x0 + x1) / 2, (y0 + y1) / 2                     # the same upside down (resize arrows, a text
        elif any((x0 + k, y0 + j) in on for k in range(2) for j in range(2)) and y1 - y0 > (x1 - x0) * 1.1:
            self.own = x0, y0                                           # pointer, a cross): its middle; an arrow: its tip

    def off(self, hx, hy):
        """How far this hotspot is from where the shape says, in px (None: can't tell)."""
        return None if self.own is None else max(abs(self.own[0] - hx), abs(self.own[1] - hy))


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
        self.wins, self.due, self.shapes, self.look_at, self.tried = set(), 0, {}, 0, None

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

    def inside(self, w):
        r, ch, v, m = Win(), Win(), [C.c_int() for _ in range(4)], C.c_uint()
        if not self.X.XQueryPointer(self.d, w, C.byref(r), C.byref(ch), *[C.byref(x) for x in v], C.byref(m)):
            return False
        g, xy, s = Win(), (C.c_int * 2)(), (C.c_uint * 4)()
        return bool(self.X.XGetGeometry(self.d, w, C.byref(g), C.byref(xy, 0), C.byref(xy, 4), C.byref(s, 0),
                                        C.byref(s, 4), C.byref(s, 8), C.byref(s, 12))) and \
            0 <= v[2].value < s[0] and 0 <= v[3].value < s[1]

    # ---- putting it right
    def check(self):
        """The pointer as it is now: does its picture go with its hotspot?"""
        w = next((w for w in self.wins if self.inside(w)), None)
        p = self.pic() if w else None
        if p is None or not p.drawn or p.serial == self.tried:
            return
        hot, off = (p.hx, p.hy), p.off(p.hx, p.hy)
        # its pictures so far, and how often each came with which hotspot, of those that go together
        _old, seen = self.shapes.pop(p.px, (None, {}))
        if (off < 2 if off is not None else p.hit):
            seen[hot] = seen.get(hot, 0) + 1
        self.shapes[p.px] = p, seen
        while len(self.shapes) > 24:
            self.shapes.pop(next(iter(self.shapes)))
        usual = lambda px: max(self.shapes[px][1], key=self.shapes[px][1].get, default=None)
        exact = [px for px in reversed(self.shapes) if usual(px) == hot]
        if p.px in exact or (not exact and (off <= p.give if off is not None else p.hit)):
            return                                                      # they go together
        self.tried = p.serial                                           # (once for each it sends)
        near = sorted((q.off(*hot), k) for k, (q, _s) in enumerate(self.shapes.values())
                      if q.own is not None and q.off(*hot) <= q.give and q.px != p.px)
        right = self.shapes[exact[0]][0] if exact else list(self.shapes.values())[near[0][1]][0] if near else None
        if right or max(hot) < 4:
            self.show(w, right, *hot)

    def show(self, w, q, hx, hy):
        """This picture for the window's pointer (None: the theme's plain arrow)."""
        cur = 0
        if q:
            buf = (C.c_uint * len(q.px))(*q.px)
            im = XcImg(1, max(q.w, q.h), q.w, q.h, min(hx, q.w - 1), min(hy, q.h - 1), 0, C.cast(buf, C.POINTER(C.c_uint)))
            cur = self.Cu.XcursorImageLoadCursor(self.d, C.byref(im))
        for name in (b"left_ptr", b"default") if not q else ():
            cur = cur or self.Cu.XcursorLibraryLoadCursor(self.d, name)
        cur = cur or (0 if q else self.X.XCreateFontCursor(self.d, 68))  # (X's own left_ptr)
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

    def run(self):
        ev, fd = (C.c_long * 24)(), self.X.XConnectionNumber(self.d)
        here, mine = time.monotonic(), os.path.getmtime(__file__)
        self.find()
        self.due = here
        while True:
            now = time.monotonic()
            if self.wins:
                here = now
            elif now - here > GONE_S:
                return
            if self.due and now >= self.due:
                self.due = 0
                self.check()
            if not self.X.XPending(self.d):
                if not select.select([fd], [], [], max(0, self.due - now) if self.due else 5)[0] and not self.due:
                    self.find()                                         # (a window that got its name late)
                    if os.path.getmtime(__file__) != mine:              # (updated: the new one from here)
                        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
            while self.X.XPending(self.d):
                self.X.XNextEvent(self.d, ev)
                kind = C.cast(ev, C.POINTER(C.c_int))[0]
                if kind == 7 or kind == self.changed and self.changed:  # it came into a window; or its picture changed
                    self.due = time.monotonic() + WAIT_S
                elif kind in (17, 18, 19):                              # a window gone, hidden, shown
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
