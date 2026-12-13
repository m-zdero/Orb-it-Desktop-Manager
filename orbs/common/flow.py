"""Panel content that arranges itself to fit the space it's given (the layout manager picks the space).

A panel's content is a list of blocks in reading order. For a number of columns, the blocks fill the columns
in order, top to bottom, split where the columns come out closest to the same height; a block is never split.
The columns run outward from the panel's header: when the panel opens upward (its header at the bottom), each
column starts at the bottom. A block can have a part that folds away when even the smallest arrangement
doesn't fit (the least important first); a "More" line then shows (what's folded is in its tooltip), and
clicking it unfolds.

Each arrangement has a key ("c2", "c1f1": one column, one part folded) and a cost: today's arrangement (the
panel's preferred number of columns, nothing folded) costs nothing, others a little, folding more. The panel
sends the manager every arrangement's size and cost (sizes()); the manager picks one along with the place.
"""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

COLUMN_COST = 25          # each column more or fewer than preferred: as bad as being this many px further away
FOLD_COST = 120           # each part folded away (a block can say less, for a part that only tightens)
MAX_COLUMNS = 3


class Block:
    def __init__(self, widget, fold=None, fold_name=None, importance=0, cost=None, more=True):
        self.widget = widget
        self.fold = fold                  # the part that folds away (a child of the block), or a function
                                          # fold(True/False) that tightens the block itself (long lines to one)
        self.fold_name = fold_name        # what the "More" line's tooltip calls it
        self.importance = importance      # the lowest folds first
        self.cost = FOLD_COST if cost is None else cost
        self.more = more                  # folding it leaves a "More" line (not for one that only tightens)


class Flow(Gtk.Box):
    def __init__(self, gap=16, divider=True, preferred=1, on_more=None, fill=False, measured=None, outward=True,
                 block_gap=0, rules=False, far_pad=0):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=gap)
        self._margins = [0, 0]            # the orb's own margins (set_margin_start/end), and on top of them
        self._extra = [0, 0]              # the room after the last column (far_pad), from arrange
        self.blocks = []
        self.gap = gap
        self.block_gap = block_gap        # between blocks in a column
        self.rules = rules                # a line between blocks in a column
        self.far_pad = far_pad            # room after the last column (the far side from the orb), when there's
                                          # more than one: the panel's own padding on that side is only for one
        self.divider = divider
        self.preferred = preferred       # columns today, or a function giving today's blocks per column
        self.measured = measured          # called once an arrangement is laid out, before it's measured
        self.outward = outward            # opening up, each column starts at the bottom (next to the header);
                                          # False: the blocks keep reading top to bottom, the columns sit low
        self.on_more = on_more
        self.fill = fill                  # each column's last block stretches to the column's full height
                                          # (a section whose footer should line up with the one beside it)
        self.unfolded = False             # "more" clicked: nothing folds until the panel closes
        self.current = None               # (cols, folded, up, mirror)
        self.columns = []
        self.first_in_column = set()      # the block at the head of each column (no divider line above it)
        self.groups = []                  # the blocks in each column, as laid out now
        self.more = Gtk.Button()
        self.more.set_relief(Gtk.ReliefStyle.NONE)
        self.more.set_name("flow-more")
        self.more.set_no_show_all(True)
        self.more_lbl = Gtk.Label(xalign=0)
        self.more_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.more.set_margin_top(2)
        self.more.set_margin_bottom(2)
        self.more.add(self.more_lbl)
        self.more_lbl.show()
        self.more.connect("clicked", self._more_clicked)

    def do_get_preferred_width(self):
        """As wide as the columns want to be, never less: a window takes its minimum size, and a narrower
        minimum (a label that could shorten) would cut a column off."""
        _mn, nat = Gtk.Box.do_get_preferred_width(self)
        return nat, nat

    # ---------------- blocks
    def add_block(self, widget, fold=None, fold_name=None, importance=0, cost=None, more=True):
        self.blocks.append(Block(widget, fold, fold_name, importance, cost, more))
        widget.connect("notify::visible", self._block_changed)      # a block shown or hidden (the panel opening
        if isinstance(widget, Gtk.Revealer):                         # or closing, a section toggled): laid out
            widget.connect("notify::reveal-child", self._block_changed)   # again at once, so no empty column
                                                                          # or divider is left behind
        col = self._column(0)
        if col.get_parent() is None:
            self.pack_start(col, True, True, 0)           # (so the window's show_all reaches the blocks)
        if widget.get_parent() is None:
            col.pack_start(widget, False, False, 0)
        return widget

    def _block_changed(self, *_):
        """(Later, not here: this can come in the middle of GTK going over the blocks, e.g. showing them all.)"""
        if self.current is not None and not getattr(self, "_recheck_id", 0):
            self._recheck_id = GLib.idle_add(self._recheck)

    def _recheck(self):
        self._recheck_id = 0
        if self.current is None:
            return False
        cols, folded = getattr(self, "requested", self.current[:2])   # what the panel was asked to be
        present = len(self.present())
        if present != sum(len(g) for g in self.groups) or self.current[0] != min(cols, max(1, present)):
            self.arrange(min(cols, max(1, present)), folded, auto=True)   # (a block away for a moment: back
                                                                          # to the columns asked for after)
            top = self.get_toplevel()
            if isinstance(top, Gtk.Window):
                top.resize(1, 1)                          # (shrink to fit, as the panels do)
        return False

    def present(self):
        """The blocks that take up room now (a hidden one, or a closed section, doesn't)."""
        out = []
        for b in self.blocks:
            w = b.widget
            if not w.get_visible():
                continue
            if isinstance(w, Gtk.Revealer) and not w.get_reveal_child():
                continue
            out.append(b)
        return out

    def foldable(self):
        """The parts that can fold, least important first."""
        return sorted([b for b in self.present() if b.fold is not None], key=lambda b: b.importance)

    def arrangements(self):
        """[(cols, folded)]: every number of columns the blocks allow, and every number of parts folded."""
        n = len(self.present())
        folds = 0 if self.unfolded else len(self.foldable())
        return [(c, f) for c in range(1, max(1, min(n, MAX_COLUMNS)) + 1) for f in range(folds + 1)]

    @staticmethod
    def key(cols, folded):
        return f"c{cols}" + (f"f{folded}" if folded else "")

    @staticmethod
    def parse(key):
        """(cols, folded) from a key; None for a key that isn't one of ours."""
        try:
            k = str(key)
            if not k.startswith("c"):
                return None
            if "f" in k:
                c, f = k[1:].split("f")
                return int(c), int(f)
            return int(k[1:]), 0
        except ValueError:
            return None

    def _preferred_groups(self):
        """Today's arrangement: how many blocks in each column (None: just a number of columns)."""
        if callable(self.preferred):
            g = self.preferred()
            if sum(g) == len(self.present()):
                return list(g)
            return None
        return None

    def preferred_columns(self):
        g = self._preferred_groups()
        if g:
            return len(g)
        n = self.preferred if isinstance(self.preferred, int) else 1
        return min(n, max(1, len(self.present())))

    def cost(self, cols, folded):
        return COLUMN_COST * abs(cols - self.preferred_columns()) + sum(b.cost for b in self.foldable()[:folded])

    # ---------------- arranging
    def _column(self, i):
        while len(self.columns) <= i:
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.block_gap)
            col.show()
            self.columns.append(col)
        return self.columns[i]

    def _split(self, blocks, cols):
        """Blocks in order into `cols` groups, the tallest group as short as it can be (ties: fuller first)."""
        hs = [max(0, b.widget.get_preferred_height()[1]) for b in blocks]
        n = len(blocks)
        cols = max(1, min(cols, n))
        best = {}

        def go(i, k):
            if (i, k) in best:
                return best[(i, k)]
            if k == 1:
                r = (sum(hs[i:]), [n])
            else:
                r = None
                acc = 0
                for j in range(i + 1, n - k + 2):
                    acc += hs[j - 1]
                    sub = go(j, k - 1)
                    cand = (max(acc, sub[0]), [j] + sub[1])
                    if r is None or cand[0] < r[0]:
                        r = cand
            best[(i, k)] = r
            return r

        ends = go(0, cols)[1]
        groups, start = [], 0
        for e in ends:
            groups.append(blocks[start:e])
            start = e
        return groups

    def arrange(self, cols=None, folded=0, up=None, mirror=None, auto=False):
        """Lay the blocks out in `cols` columns (None: as now), the `folded` least important parts folded, each
        column starting at the bottom when up, the columns right to left when mirror (None: as now)."""
        if not auto:
            c0 = cols if cols is not None else (self.current or (self.preferred_columns(), 0))[0]
            f0 = folded if cols is not None else (self.current or (0, 0))[1]
            self.requested = (c0, f0)
        self._arranging = True
        try:
            self._arrange(cols, folded, up, mirror)
        finally:
            self._arranging = False

    def _arrange(self, cols, folded, up, mirror):
        cur = self.current or (self.preferred_columns(), 0, False, False)
        if cols is None:
            cols, folded = cur[:2]
        up = cur[2] if up is None else up
        mirror = cur[3] if mirror is None else mirror
        if self.unfolded:
            folded = 0
        fold_parts = self.foldable()[:folded]
        for b in self.blocks:
            if b.fold is None:
                continue
            if callable(b.fold) and not isinstance(b.fold, Gtk.Widget):
                b.fold(b in fold_parts)
            else:
                b.fold.set_visible(b not in fold_parts)
        present = self.present()
        pg = self._preferred_groups()
        if pg and cols == len(pg):                        # today's arrangement, as it's always been
            groups, i = [], 0
            for n in pg:
                groups.append(present[i:i + n])
                i += n
        else:
            groups = self._split(present, cols) if present else [[]]
        others = [b for b in self.blocks if b not in present]
        # take everything out, then put it back
        for w in list(self.get_children()):
            self.remove(w)
        for col in self.columns:
            for w in list(col.get_children()):
                col.remove(w)
        P = Gtk.PackType
        for i, group in enumerate(groups):
            col = self._column(i)
            col.set_valign(Gtk.Align.FILL if self.fill else Gtk.Align.END if up else Gtk.Align.START)
            back = up and self.outward
            for j, b in enumerate(group):
                grow = self.fill and j == len(group) - 1
                if j and self.rules:
                    line = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
                    line.set_margin_top(8)
                    line.set_margin_bottom(8)
                    line.show()
                    (col.pack_end if back else col.pack_start)(line, False, False, 0)
                (col.pack_end if back else col.pack_start)(b.widget, grow, grow, 0)
            if i:
                if self.divider:
                    sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                    sep.show()
                    self.pack_start(sep, False, False, 0)
                    self.child_set_property(sep, "pack-type", P.END if mirror else P.START)
            self.pack_start(col, True, True, 0)
            self.child_set_property(col, "pack-type", P.END if mirror else P.START)
        for b in others:                                  # kept somewhere, for when they come back
            self._column(len(groups) - 1).pack_start(b.widget, False, False, 0)
        last = self._column(len(groups) - 1)
        shown_more = [b for b in fold_parts if b.more]
        for i, group in enumerate(groups):                # the "More" line goes with what's folded
            if shown_more and shown_more[0] in group:
                last = self._column(i)
        if shown_more:
            self.more_lbl.set_text("More")
            self.more.set_tooltip_text(", ".join(b.fold_name or "details" for b in shown_more))
            (last.pack_end if up and self.outward else last.pack_start)(self.more, False, False, 0)
            self.more.show()
        else:
            self.more.hide()
        pad = self.far_pad if len(groups) > 1 else 0
        self._extra = [pad if mirror else 0, 0 if mirror else pad]
        self._apply_margins()
        self.first_in_column = {g[0].widget for g in groups if g}
        self.groups = [[b.widget for b in g] for g in groups]
        self.current = (cols, folded, up, mirror)
        self.queue_resize()

    # The orb sets its own margins as usual; arrange adds its room on top of them instead of replacing them.
    def set_margin_start(self, px):
        self._margins[0] = px
        self._apply_margins()

    def set_margin_end(self, px):
        self._margins[1] = px
        self._apply_margins()

    def _apply_margins(self):
        Gtk.Box.set_margin_start(self, self._margins[0] + self._extra[0])
        Gtk.Box.set_margin_end(self, self._margins[1] + self._extra[1])

    def sizes(self, window, up=False, mirror=False):
        """({key: (w, h)}, {key: cost}) of every arrangement, measured on the window; leaves it as it was."""
        was, asked = self.current, getattr(self, "requested", None)
        sizes, costs = {}, {}
        for cols, folded in self.arrangements():
            self.arrange(cols, folded, up, mirror)
            if self.measured:
                self.measured()
            _m, nat = window.get_preferred_size()
            k = self.key(cols, folded)
            sizes[k] = (nat.width, nat.height)
            costs[k] = self.cost(cols, folded)
        if was:
            self.arrange(*was)
        else:
            self.arrange(self.preferred_columns(), 0, up, mirror)
        if asked is not None:
            self.requested = asked
        if self.measured:
            self.measured()
        return sizes, costs

    def apply(self, key, up=False, mirror=False):
        p = self.parse(key) if key is not None else None
        cols, folded = p if p else (self.preferred_columns(), 0)
        self.arrange(cols, folded, up, mirror)
        if self.measured:
            self.measured()

    def reset(self):
        """The panel closed: folding allowed again next time."""
        self.unfolded = False

    def _more_clicked(self, *_):
        self.unfolded = True
        if self.on_more:
            self.on_more()
