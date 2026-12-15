"""The Time orb's month calendar: GTK's own calendar can't label its week-number column or set it apart, so
this draws the month itself, the same way, with "wk" above the week numbers and a divider beside them.

It works like Gtk.Calendar where the orb uses it: get_date() -> (year, month 0-11, day), select_month(month,
year), select_day(day), and the "day-selected" and "day-selected-double-click" signals. Clicking a day of the
month before or after moves to that month; scrolling over it changes the month. Week numbers are ISO weeks (the
week's Thursday decides), and the week starts on the day the system's language and region start it."""
import calendar
import datetime
import subprocess

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import GObject, Gdk, Gtk  # noqa: E402

try:
    import orb_keys                       # (orbs/common: the focus ring on the day that has the keyboard)
except Exception:
    orb_keys = None


def first_weekday():
    """0 for weeks starting on Monday, 6 for Sunday (from the locale; Sunday if it can't be told)."""
    try:
        out = subprocess.run(["locale", "first_weekday", "week-1stday"], capture_output=True, text=True,
                             timeout=2).stdout.split()
        first, day1 = int(out[0]), out[1]
        # week-1stday is a date that was a Sunday (19971130) or a Monday (19971201); first_weekday counts from it
        base = 6 if day1 == "19971130" else 0
        return (base + first - 1) % 7
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 6


class MonthCalendar(Gtk.Box):
    __gsignals__ = {
        "day-selected": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "day-selected-double-click": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, week_numbers=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.set_name("mcal")
        self.week_numbers = week_numbers
        self.first = first_weekday()
        today = datetime.date.today()
        self.year, self.month, self.day = today.year, today.month, today.day     # month 1-12 inside

        head = Gtk.Box(spacing=0)
        head.set_name("mcal-head")
        self.month_lbl, self.year_lbl = Gtk.Label(), Gtk.Label()
        for lbl in (self.month_lbl, self.year_lbl):
            lbl.set_name("mcal-title")
        head.pack_start(self._arrow("‹", lambda: self._shift(months=-1)), False, False, 0)
        head.pack_start(self.month_lbl, False, False, 0)
        head.pack_start(self._arrow("›", lambda: self._shift(months=1)), False, False, 0)
        head.pack_end(self._arrow("›", lambda: self._shift(months=12)), False, False, 0)
        head.pack_end(self.year_lbl, False, False, 0)
        head.pack_end(self._arrow("‹", lambda: self._shift(months=-12)), False, False, 0)
        self.pack_start(head, False, False, 0)

        self.grid = Gtk.Grid()
        self.grid.set_name("mcal-grid")
        self.grid.set_column_homogeneous(False)
        self.pack_start(self.grid, False, False, 0)
        col = 0
        if week_numbers:
            wk = Gtk.Label(label="wk")
            wk.set_name("mcal-wk-head")
            self.grid.attach(wk, 0, 0, 1, 1)
            sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
            sep.set_name("mcal-sep")
            self.grid.attach(sep, 1, 0, 1, 7)
            col = 2
        self.col0 = col
        names = [calendar.day_abbr[(self.first + i) % 7] for i in range(7)]
        for i, n in enumerate(names):
            lbl = Gtk.Label(label=n)
            lbl.set_name("mcal-dayname")
            lbl.set_hexpand(True)
            self.grid.attach(lbl, col + i, 0, 1, 1)
        self.week_lbls = []
        if week_numbers:
            for r in range(6):
                lbl = Gtk.Label()
                lbl.set_name("mcal-wk")
                self.grid.attach(lbl, 0, r + 1, 1, 1)
                self.week_lbls.append(lbl)
        self.cells = []
        for r in range(6):
            for c in range(7):
                ev = Gtk.EventBox()
                ev.set_visible_window(False)
                lbl = Gtk.Label()
                lbl.set_name("mcal-day")
                ev.add(lbl)
                ev.connect("button-press-event", self._pressed, len(self.cells))
                ev.connect("key-press-event", self._key)
                ev.orb_keys_skip = True           # the days are one keyboard stop: arrows move inside (_key)
                ev.get_style_context().add_class("orb-key")
                if orb_keys is not None:
                    orb_keys.ring(ev)
                self.grid.attach(ev, col + c, r + 1, 1, 1)
                self.cells.append((ev, lbl, None))
        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.connect("scroll-event", self._scrolled)
        self._fill()

    # ---------------- Gtk.Calendar's methods the orb uses
    def get_date(self):
        return self.year, self.month - 1, self.day

    def select_month(self, month, year):
        self.year, self.month = year, month + 1
        self.day = min(self.day, calendar.monthrange(self.year, self.month)[1])
        self._fill()
        return True

    def select_day(self, day):
        self.day = max(1, min(day, calendar.monthrange(self.year, self.month)[1]))
        self._fill()
        self.emit("day-selected")

    # ---------------- inside
    def _arrow(self, text, cb):
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        lbl = Gtk.Label(label=text)
        lbl.set_name("mcal-arrow")
        ev.add(lbl)
        ev.connect("button-press-event", lambda *_: (cb(), True)[1])
        return ev

    def _shift(self, months):
        m = self.year * 12 + (self.month - 1) + months
        self.year, self.month = divmod(m, 12)
        self.month += 1
        self.day = min(self.day, calendar.monthrange(self.year, self.month)[1])
        self._fill()
        self.emit("day-selected")

    def _scrolled(self, _w, ev):
        ok, dx, dy = ev.get_scroll_deltas()
        up = ev.direction == Gdk.ScrollDirection.UP or (ok and dy < 0)
        down = ev.direction == Gdk.ScrollDirection.DOWN or (ok and dy > 0)
        if up or down:
            self._shift(-1 if up else 1)
        return True

    def _start(self):
        """The first day shown: the start of the week the 1st falls in."""
        first = datetime.date(self.year, self.month, 1)
        return first - datetime.timedelta(days=(first.weekday() - self.first) % 7)

    def _fill(self):
        self.month_lbl.set_text(datetime.date(self.year, self.month, 1).strftime("%B"))
        self.year_lbl.set_text(str(self.year))
        start = self._start()
        today = datetime.date.today()
        for i, (ev, lbl, _d) in enumerate(self.cells):
            d = start + datetime.timedelta(days=i)
            self.cells[i] = (ev, lbl, d)
            ev.set_can_focus(d.month == self.month and d.day == self.day)     # the selected day: one stop
            lbl.set_text(str(d.day))
            ctx = lbl.get_style_context()
            for cls in ("other", "selected", "today"):
                ctx.remove_class(cls)
            if d.month != self.month:
                ctx.add_class("other")
            elif d.day == self.day:
                ctx.add_class("selected")
            if d == today:
                ctx.add_class("today")
        for r, lbl in enumerate(self.week_lbls):
            row_start = start + datetime.timedelta(days=7 * r)
            thursday = row_start + datetime.timedelta(days=(3 - row_start.weekday()) % 7)
            lbl.set_text(str(thursday.isocalendar()[1]))

    def _key(self, w, ev):
        """The selected day has the keyboard (one stop for Tab): the arrows move a day or a week, Page Up and
        Page Down a month, Home and End to the month's first and last day. Moving selects, as a click does."""
        k = ev.keyval
        d = datetime.date(self.year, self.month, self.day)
        last = calendar.monthrange(self.year, self.month)[1]
        step = {Gdk.KEY_Left: -1, Gdk.KEY_KP_Left: -1, Gdk.KEY_Right: 1, Gdk.KEY_KP_Right: 1,
                Gdk.KEY_Up: -7, Gdk.KEY_KP_Up: -7, Gdk.KEY_Down: 7, Gdk.KEY_KP_Down: 7}.get(k)
        if step is not None:
            d = d + datetime.timedelta(days=step)
        elif k in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            self._shift(-1 if k == Gdk.KEY_Page_Up else 1)
            self._focus_selected()
            return True
        elif k in (Gdk.KEY_Home, Gdk.KEY_KP_Home):
            d = d.replace(day=1)
        elif k in (Gdk.KEY_End, Gdk.KEY_KP_End):
            d = d.replace(day=last)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space):
            self.emit("day-selected")
            return True
        else:
            return False
        self.year, self.month, self.day = d.year, d.month, d.day
        self._fill()
        self.emit("day-selected")
        self._focus_selected()
        return True

    def _focus_selected(self):
        for ev, _lbl, d in self.cells:
            if d is not None and (d.year, d.month, d.day) == (self.year, self.month, self.day):
                ev.grab_focus()
                return

    def _pressed(self, _w, ev, i):
        if ev.button != 1:
            return False
        d = self.cells[i][2]
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.emit("day-selected-double-click")
            return True
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        self.year, self.month, self.day = d.year, d.month, d.day
        self._fill()
        self.emit("day-selected")
        return True
