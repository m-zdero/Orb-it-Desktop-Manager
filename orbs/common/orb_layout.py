"""The layout manager: one place that decides where every open orb's panel goes.

Each orb tells it (D-Bus, org.customizations.OrbLayout) when it opens, closes or changes size: its spot and the
shapes its panel can take. The manager lays out all the open panels at once and sends everyone the result; each
orb applies its own part (which shape, which way it opens, whether it opens past the row of orbs, and where).

  - Every orb's spot stays clear (the rows of orbs are never covered). Launchpad's and Mission Control's count only
    while there's something to see there (not when the dock hides, or Mission Control waits for its shortcut).
  - The workspace previews keep to their edge, right past the row of orbs (narrower if need be).
  - The other panels go as close to their own orbs as they can all be at once (the smallest total distance), with
    as little of the middle of the screen covered as can be. Any of them may change shape, open the other way, or
    move past the row (or further out) for that.
  - Each panel's choices, best first: toward the middle of the screen (each shape), toward the other side, then
    past the row of orbs (sliding along it to the nearest clear place).

The manager runs inside whichever orb gets its lock ($XDG_RUNTIME_DIR/orbs-layout.lock); if that orb stops,
another one takes over within a few seconds. An orb that can't reach it works its place out alone
(placement.arrange)."""
import fcntl
import itertools
import json
import os
import time

from gi.repository import Gio, GLib

import placement as PL
import theme as TH

NAME = "org.customizations.OrbLayout"
OBJ = "/org/customizations/OrbLayout"
IFACE = "org.customizations.OrbLayout"
RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{os.getuid()}"
LOCK = os.path.join(RUN, "orbs-layout.lock")
XML = f"""<node><interface name="{IFACE}">
  <method name="Want"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Get"><arg type="s" direction="out"/></method>
  <signal name="Layout"><arg type="s"/></signal>
</interface></node>"""


# ================================================================== the decision (no D-Bus here: testable alone)
def candidates(spot, W, H, sizes, placed, drop_only=False, gap=None):
    """[(rank, v, h, drop, shape, rect)] best first, for one panel, given the rectangles already placed."""
    gap = TH.GAP if gap is None else gap
    gv, gh = PL.growth(spot)
    out, rank = [], 0
    if spot == PL.CENTRE and drop_only:                    # the previews in the middle: a strip just below or above
        ox, oy = PL.orb_xy(spot, W, H)                     # the orb, centred on it (the orb stays in view)
        m = TH.MARGIN
        for v in ("down", "up"):
            for shape, (w, hh) in sizes.items():
                if str(shape).startswith(HEAD):
                    continue
                x = min(max(m, ox + TH.ORB / 2 - w / 2), W - m - w)
                y = oy + TH.ORB + gap if v == "down" else oy - gap - hh
                r = (int(x), int(y), w, hh)
                if PL._on_screen(r, W, H):
                    out.append((rank, v, "right", True, shape, r))
                rank += 1
        return sorted(out, key=lambda c: c[0])
    if spot == PL.CENTRE:                                  # in the middle: the panel opens from any of its corners
        for v, h in (("down", "right"), ("down", "left"), ("up", "right"), ("up", "left")):
            for shape, (w, hh) in sizes.items():
                if str(shape).startswith(HEAD):
                    continue
                r = PL.panel_rect(spot, W, H, w, hh, v=v, hd=h)
                if PL._on_screen(r, W, H):
                    out.append((rank, v, h, False, shape, r))
                rank += 1
        return sorted(out, key=lambda c: c[0])
    if not drop_only:
        other = (("up" if gv == "down" else "down"), gh) if (spot in PL.LEFT or spot in PL.RIGHT) else \
            (gv, "left" if gh == "right" else "right")
        for v, h in ((gv, gh), other):
            for shape, (w, hh) in sizes.items():
                r = PL.panel_rect(spot, W, H, w, hh, v=v, hd=h)
                if PL._on_screen(r, W, H):
                    out.append((rank, v, h, False, shape, r))
                rank += 1
    for shape, (w, hh) in sizes.items():
        if str(shape).startswith(HEAD):
            continue                                       # (the previews with their orb in a header: see _preview_tries)
        r0 = PL.panel_rect(spot, W, H, w, hh, v=gv, hd=gh, drop=True)
        x0, y0 = r0[0], r0[1]
        xs, ys = {x0}, {y0}
        for px, py, pw, ph in placed:
            xs |= {px + pw + gap, px - w - gap}
            ys |= {py + ph + gap, py - hh - gap}
        m = TH.MARGIN
        slides = []
        for x in xs:
            x = min(max(m, x), W - m - w)
            for y in ys:
                y = min(max(m, y), H - m - hh)
                if spot in PL.TOP and y < y0 or spot in PL.BOTTOM and y > y0:
                    continue                                 # never back over the row of orbs
                if spot in PL.LEFT and x < x0 or spot in PL.RIGHT and x > x0:
                    continue
                r = (x, y, w, hh)
                if PL._on_screen(r, W, H):
                    slides.append((abs(x - x0) + abs(y - y0), r))
        for dist, r in sorted(slides)[:12]:
            if drop_only:                                  # keep to the edge: any width there beats moving out
                out_ = abs(r[1] - y0) if spot in PL.TOP or spot in PL.BOTTOM else abs(r[0] - x0)
                out.append((out_ * 100 + rank + dist / 10000.0, gv, gh, True, shape, r))
            else:
                out.append((rank + dist / 10000.0, gv, gh, True, shape, r))
        rank += 1
    return sorted(out, key=lambda c: c[0])


CENTRE_WEIGHT = 400                  # covering the whole middle of the screen costs as much as 400 px of distance
STAY = 120                           # an open panel moving or rearranging: as bad as being 120 px further away
RAGGED_EDGE = 3000                   # an edge with panels both against it and past the row: as good as never
CONTACT_WEIGHT = 0.1                 # each px of a panel's edge flush against the screen's edge or another panel:
                                     # as good as being 0.1 px nearer its orb (packed, not scattered)
NOT_CORNER = 15                      # the orb part way along the header, rather than in its corner: a little worse
IMPROVE_STARTS = 3                   # the best this many first layouts are improved (more while the budget lasts)
HARD_BUDGET = 450                    # and never more than this, even mid-improvement
BUDGET = 180                         # places worked out before the search settles for the best layout so far
BACKTRACK = 4                        # a panel that leaves no room for the next tries this many other places
HOME_WAYS = 60                       # every panel on its own orb: this many ways each, the best first
HOME_LOOKS = 2000                    # and this many looks in all
PAIR_TRIES = 6                       # moving two panels together: the first tries this many of its best places


def _edges_of(spot, drop_only=False):
    """The screen edges an orb's spot is on (a corner: both; the workspace previews: just the one they run along)."""
    e = {spot[0]}
    if not drop_only and spot in ("t1", "b1"):
        e.add("l")
    if not drop_only and spot in ("t5", "b5"):
        e.add("r")
    return e


def _line(spot, rect, W, H):
    """'in': the panel has its orb inside it (in its corner or header); 'past': its orb is left in the row."""
    ox, oy = PL.orb_xy(spot, W, H)
    return "in" if PL._overlaps(rect, (ox, oy, TH.ORB, TH.ORB), 0) else "past"


def _against(edge, r, W, H):
    """Whether a rectangle sits right against that screen edge."""
    m = TH.MARGIN
    x, y, w, h = r
    return {"t": y <= m + 1, "b": y + h >= H - m - 1, "l": x <= m + 1, "r": x + w >= W - m - 1}[edge]


def ragged_edges(entries, W, H):
    """entries: [(spot, rect, drop_only)]. How many edges have some panels with their orbs inside and some with
    their orbs left in the row: a ragged line along that edge."""
    seen = {}
    m = TH.MARGIN
    reach = m + TH.ORB + 2 * TH.ORB_INSET + TH.GAP        # the side row of orbs, and the line just past it
    for spot, rect, drop_only in entries:
        for e in _edges_of(spot, drop_only):
            line = _line(spot, rect, W, H)
            if drop_only and _against(e, rect, W, H):      # the previews right against their own edge
                line = "in"
            seen.setdefault(e, set()).add(line)
        if drop_only and spot[0] in "tb":                 # the previews' ends, along the sides they reach
            x, y, w, h = rect
            for e, d in (("l", x), ("r", W - x - w)):
                if d <= reach + 2:
                    seen.setdefault(e, set()).add("in" if d <= m + 1 + TH.ORB else "past")
    return sum(1 for v in seen.values() if len(v) > 1)


def _contact(r, others, W, H, gap):
    """How much of the panel's edge lies flush against the screen's edge or another panel (at the usual gap):
    panels packed together, with no needless empty space between them, rather than scattered."""
    m = TH.MARGIN
    x, y, w, h = r
    t = 0
    if x <= m + 1:
        t += h
    if x + w >= W - m - 1:
        t += h
    if y <= m + 1:
        t += w
    if y + h >= H - m - 1:
        t += w
    for a, b, c, d in others:
        if abs(x + w + gap - a) <= 2 or abs(a + c + gap - x) <= 2:       # side by side
            t += max(0, min(y + h, b + d) - max(y, b))
        if abs(y + h + gap - b) <= 2 or abs(b + d + gap - y) <= 2:       # one above the other
            t += max(0, min(x + w, a + c) - max(x, a))
    return t


def _cw(o):
    """The cost of covering the middle of the screen, for this orb: none for an orb in the middle itself."""
    return 0 if o.get("spot") == PL.CENTRE else CENTRE_WEIGHT


def _centre(r, W, H):
    """How much of the middle of the screen (the middle 40% each way) the panel covers, 0..1."""
    zx, zy, zw, zh = W * 0.3, H * 0.3, W * 0.4, H * 0.4
    x, y, w, h = r
    ix = max(0, min(x + w, zx + zw) - max(x, zx))
    iy = max(0, min(y + h, zy + zh) - max(y, zy))
    return ix * iy / (zw * zh)


def _row_options(o, W, H):
    """The panel in line with the orbs, the orb part way along its header (over its empty stretch between the
    titles and whatever is at the other end): [(cost, v, h, drop, shape, rect)]."""
    spot = o["spot"]
    if not o.get("block") or not (spot in PL.TOP or spot in PL.BOTTOM):
        return []
    gv, gh = PL.growth(spot)
    ox = PL.orb_xy(spot, W, H)[0]
    pad = 16
    titles, other = o["block"]
    sc = o.get("costs") or {}
    out = []
    for shape, (w, hh) in o["sizes"].items():
        y = PL.panel_rect(spot, W, H, w, hh, v=gv, hd=gh)[1]
        for side in ("left", "right"):                    # "left": the titles at the right end, the orb left of them
            near, far = (other, titles) if side == "left" else (titles, other)
            lo, hi = ox + pad + far + TH.ORB - w, ox - pad - near   # the orb between the two ends
            if lo > hi:
                continue
            for x in {int(lo), int(hi)} | set(range(int(lo), int(hi) + 1, 24)):
                r = (x, y, w, hh)
                if PL._on_screen(r, W, H):
                    out.append((NOT_CORNER + sc.get(str(shape), 0) + CENTRE_WEIGHT * _centre(r, W, H),
                                gv, side, True, shape, r))
    return out


def _attached(o, W, H):
    """Every place with the orb inside the panel: in its corner (toward the middle of the screen, or the other way
    round), or along its header (_row_options). Distance 0: only the middle of the screen it covers counts."""
    out = []
    sc = o.get("costs") or {}
    for _rank, v, h, drop, shape, r in candidates(o["spot"], W, H, o["sizes"], [], bool(o.get("centre_drop"))):
        if not drop or o.get("centre_drop"):
            out.append((sc.get(str(shape), 0) + _cw(o) * _centre(r, W, H), v, h, drop, shape, r))
    out += _row_options(o, W, H)
    out.sort(key=lambda c: c[0])
    return out


def _stops(lo, hi, size, edges, orb_lo, orb_hi, zone, gap):
    """Where a panel of this size can start along one axis (x or y) and be worth trying: against the screen's edge,
    just past or just short of anything in the way, lined up with its orb, or against the middle zone's edge.
    The closest clear place to the orb is always pinned on each axis by one of these."""
    vals = {lo, hi - size, orb_lo - size, orb_hi, (orb_lo + orb_hi) / 2 - size / 2, zone[0] - size, zone[1]}
    for a, b in edges:
        vals.add(b + gap)                                 # just past it
        vals.add(a - gap - size)                          # just short of it
    return [int(v) for v in vals if lo <= v <= hi - size]


def _free(o, W, H, obstacles, gap, shapes=None, bound=float("inf")):
    return list(_free_iter(o, W, H, obstacles, gap, shapes, bound))


def _free_iter(o, W, H, obstacles, gap, shapes=None, bound=float("inf")):
    """Places off the row, with the orb left in it (a stand-in): [(cost, v, h, drop, shape, rect)] best first.
    Cost: how far the panel is from its orb, plus the middle of the screen it covers; between equals, the one
    whose middle is nearer the orb (lined up with it rather than slid to one end)."""
    spot = o["spot"]
    gv, gh = PL.growth(spot)
    ox, oy = PL.orb_xy(spot, W, H)
    ocx, ocy = ox + TH.ORB / 2, oy + TH.ORB / 2
    m = TH.MARGIN
    zx = (W * 0.3, W * 0.7)
    zy = (H * 0.3, H * 0.7)
    xe = [(r[0], r[0] + r[2]) for r in obstacles] + [(ox, ox + TH.ORB)]
    ye = [(r[1], r[1] + r[3]) for r in obstacles] + [(oy, oy + TH.ORB)]
    zw, zh = zx[1] - zx[0], zy[1] - zy[0]
    k = _cw(o) / (zw * zh)
    sc = o.get("costs") or {}
    now = o.get("now")                                    # open already: also where it is now (either corner)
    out = []
    for shape, (w, hh) in o["sizes"].items():
        if shapes is not None and shape not in shapes:
            continue
        s0 = sc.get(str(shape), 0)
        # cost splits by axis: the gap to the orb along x and y, the overlap with the middle zone along x and y
        xs = _stops(m, W - m, w, xe, ox, ox + TH.ORB, zx, gap)
        ys = _stops(m, H - m, hh, ye, oy, oy + TH.ORB, zy, gap)
        if now:
            _s, (px, py, pw, ph) = now
            xs = list(set(xs) | {v for v in (int(px), int(px + pw - w)) if m <= v <= W - m - w})
            ys = list(set(ys) | {v for v in (int(py), int(py + ph - hh)) if m <= v <= H - m - hh})
        cols = [(x, max(x - ocx, 0, ocx - x - w), max(0, min(x + w, zx[1]) - max(x, zx[0])),
                 0.001 * abs(x + w / 2 - ocx), x < ox + TH.ORB + gap and ox < x + w + gap)
                for x in xs]
        rows = [(y, max(y - ocy, 0, ocy - y - hh), max(0, min(y + hh, zy[1]) - max(y, zy[0])),
                 0.001 * abs(y + hh / 2 - ocy), y < oy + TH.ORB + gap and oy < y + hh + gap)
                for y in ys]
        for x, dx, ix, tx, ox_hit in cols:
            if s0 + dx + tx >= bound:                     # (can't beat what's already found)
                continue
            for y, dy, iy, ty, oy_hit in rows:
                if ox_hit and oy_hit:                     # over its own orb
                    continue
                c = (dx * dx + dy * dy) ** 0.5 + k * ix * iy + tx + ty + s0
                if c < bound:
                    out.append((c, x, y, w, hh, shape))
    out.sort(key=lambda t: t[0])                          # (best first; the full entries only as they are used)
    for c, x, y, w, hh, shape in out:
        yield (c, gv, gh, True, shape, (x, y, w, hh))


HEAD = "head:"                       # a size of the previews with a header holding their orb (against their edge)
PREVIEW_HEAD = 30                    # the previews with their orb in a header: a little better than past the row
PREVIEW_FIT = 60                     # the previews pulled in from the corners, off the side rows: a little worse


PREVIEW_OFF = 0.1                    # each px the previews' middle is off their orb's: as bad as 0.1 px further away
QUICK_SHARE = 0.06                   # the quick look at each place for the previews (a share of the budget)
FINALISTS = 3                        # the places for the previews that get a full search


def _preview_tries(o, panels, W, H, gap, ok):
    """[(candidate, extra cost)]: each size the previews offer at their place past the row of orbs, centred on
    their orb and slid against where each other panel on that edge would sit with its orb in its corner (so the
    previews can make room for it), plus pulled in from the corners (wfit, when offered)."""
    spot = o["spot"]
    m = TH.MARGIN
    ox, oy = PL.orb_xy(spot, W, H)
    cx, cy = ox + TH.ORB / 2, oy + TH.ORB / 2
    along = spot[0] in "tb"                               # (a side spot: the previews run down that side)
    gv, gh = PL.growth(spot)
    # where the others would be at their best (each size, orb in its corner), as stops along the edge
    walls = []                                            # [(rect, the panel is before the previews' orb)]
    for p in panels:
        if spot[0] not in _edges_of(p["spot"]):
            continue                                      # (only panels whose orbs are on the previews' edge)
        px, py = PL.orb_xy(p["spot"], W, H)
        before = px < ox if along else py < oy
        for w, hh in p["sizes"].values():
            pv, ph = PL.growth(p["spot"])
            walls.append((PL.panel_rect(p["spot"], W, H, w, hh, v=pv, hd=ph), before))
    out, seen = [], set()
    for shape, (w, hh) in o["sizes"].items():
        if str(shape).startswith(HEAD):
            if not along:
                continue
            # against the edge with the orb in the header: anywhere along it that keeps the orb inside
            lo, hi = ox + TH.ORB + TH.ORB_INSET - w, ox - TH.ORB_INSET
            y = m if spot[0] == "t" else H - m - hh
            starts = {int(cx - w / 2)}
            for (px, _py, pw, _ph), before in walls:
                starts.add(px + pw + gap if before else px - w - gap)
            for x in starts:
                x = min(max(m, lo, x), W - m - w, hi)
                r = (x, y, w, hh)
                if r in seen or x < lo or x > hi or not PL._on_screen(r, W, H) or not ok(r):
                    continue
                seen.add(r)
                extra = PREVIEW_OFF * abs(x + w / 2 - cx) - PREVIEW_HEAD \
                    + float((o.get("costs") or {}).get(shape, 0))
                out.append(((0, gv, gh, True, shape, r), extra))
            continue
        r0 = PL.panel_rect(spot, W, H, w, hh, v=gv, hd=gh, drop=True)
        if along:
            starts = {int(cx - w / 2)} if shape != "wfit" else {(W - w) // 2}
            if shape != "wfit":
                for (px, _py, pw, _ph), before in walls:
                    starts.add(px + pw + gap if before else px - w - gap)
            places = [(min(max(m, x), W - m - w), r0[1]) for x in starts]
        else:
            starts = {int(cy - hh / 2)}
            for (_px, py, _pw, ph), before in walls:
                starts.add(py + ph + gap if before else py - hh - gap)
            places = [(r0[0], min(max(m, y), H - m - hh)) for y in starts]
        for x, y in places:
            r = (x, y, w, hh)
            if r in seen or not PL._on_screen(r, W, H) or not ok(r):
                continue
            seen.add(r)
            mid = (x + w / 2 - cx) if along else (y + hh / 2 - cy)
            extra = PREVIEW_OFF * abs(mid) + (PREVIEW_FIT if shape == "wfit" else 0) \
                + float((o.get("costs") or {}).get(shape, 0))  # (more rows or smaller cards: what the previews say)
            out.append(((0, gv, gh, True, shape, r), extra))
    return out


def solve(orbs, W, H, spots, gap=None, _previews=None, _share=1.0, _quick=False):
    orbs = [dict(o, drop_only=False, centre_drop=True) if o.get("spot") == PL.CENTRE and o.get("drop_only") else o
            for o in orbs]
    return _solve(orbs, W, H, spots, gap, _previews, _share, _quick)


def _solve(orbs, W, H, spots, gap=None, _previews=None, _share=1.0, _quick=False):
    """orbs: [{"name", "spot", "sizes", "opened", "drop_only", "block"}] of the open ones on one screen.
    spots: [(x, y, w, h)] of every orb's place (kept clear).

    The workspace previews go first, against their edge just past the row of orbs. For the other panels the
    manager looks for the layout where, with nothing overlapping and no orb covered, the panels are in total as
    close to their own orbs as they can be (0 with the orb in the panel's corner), covering as little of the
    middle of the screen as it can. A panel can sit with its orb in its corner, with the orb along its header,
    or anywhere off the row (its orb left in the row): there, only the places pinned against something on each
    axis are tried (_stops), since the closest clear place is always one of them.

    How: each order of the panels gives a first layout (each panel in turn taking its best clear place among
    those already placed); then, until nothing improves, each panel moves to its best place given all the
    others, and each pair is taken out and put back both ways round (so two panels can swap sides). The best
    layout found wins. Returns {name: {"v", "h", "drop", "shape", "rect", "row"}} (rect None: its usual place)."""
    gap = TH.GAP if gap is None else gap
    chosen, fixed = {}, []

    def others_spots(o):                                  # every orb's place but this one's own
        x, y = PL.orb_xy(o["spot"], W, H)
        return [s for s in spots if (s[0], s[1]) != (x, y)]

    def clear(r, against):
        ax, ay, aw, ah = r
        x1, y1 = ax + aw + gap, ay + ah + gap
        for bx, by_, bw, bh in against:
            if ax < bx + bw + gap and bx < x1 and ay < by_ + bh + gap and by_ < y1:
                return False
        return True

    previews = [o for o in orbs if o.get("drop_only")]
    if _previews is None and previews and any(not o.get("drop_only") for o in orbs):
        # The previews take their edge first, in whichever size and place along it leaves the best layout for
        # everything else: one row or more, centred on their orb or slid aside to make room for a panel in a
        # corner, or pulled in from the corners so they stop where the side rows of orbs begin (with the panels
        # along a side past their row, previews running on into that row would leave the side ragged).
        o = previews[0]
        tries = _preview_tries(o, [oo for oo in orbs if not oo.get("drop_only")], W, H, gap,
                               lambda r: clear(r, others_spots(o)))
        # Every size, centred on its orb and slid up against where the other panels would sit at their best;
        # a quick look at each, then a full search for the few most promising (one budget in all).
        quick = []
        for c, extra in tries:
            solve(orbs, W, H, spots, gap, _previews=(o["name"], c), _share=QUICK_SHARE, _quick=True)
            quick.append((solve.last_cost + extra, c, extra))
        quick.sort(key=lambda t: t[0])
        best_out, best_cost, best_c = None, None, None
        finalists = quick[:FINALISTS]
        for _q, c, extra in finalists:
            res = solve(orbs, W, H, spots, gap, _previews=(o["name"], c), _share=1.0 / len(finalists))
            total = solve.last_cost + extra
            if best_cost is None or total < best_cost - 0.5:
                best_out, best_cost, best_c = res, total, c
        # Then right against their edge, when nothing in the row is in the way there (no other orb, and clear of
        # its own): the row of orbs is only skipped where there are orbs to skip. Moving them toward the edge only
        # makes room, so the panels stay as they are.
        if best_out is not None:
            ox, oy = PL.orb_xy(o["spot"], W, H)
            own = (ox, oy, TH.ORB, TH.ORB)
            m = TH.MARGIN
            x, y, w, hh = best_c[5]
            edge = o["spot"][0]
            r = (x, H - m - hh, w, hh) if edge == "b" else (x, m, w, hh) if edge == "t" else \
                (m, y, w, hh) if edge == "l" else (W - m - w, y, w, hh)
            def raggedness(prev_rect):
                return ragged_edges([(oo["spot"], tuple(prev_rect if oo["name"] == o["name"] else
                                                        best_out[oo["name"]]["_rect"]), bool(oo.get("drop_only")))
                                     for oo in orbs if oo["name"] in best_out], W, H)
            if not str(best_c[4]).startswith(HEAD) and r != best_c[5] and clear(r, others_spots(o)) \
                    and not PL._overlaps(r, own, gap) \
                    and raggedness(r) <= raggedness(best_c[5]):   # (and it keeps the edges as clean)
                e = dict(best_out[o["name"]])
                e["_rect"] = list(r)
                e["rect"] = list(r)
                best_out = dict(best_out)
                best_out[o["name"]] = e
        if best_out is not None:
            solve.last_cost = best_cost
            return best_out
    for o in previews:                                    # the previews: their edge first
        if _previews is not None and o["name"] == _previews[0]:
            cs = [_previews[1]]
        elif o["spot"][0] in "tb":                           # alone: the best of the same places (no one to make room for)
            tries = _preview_tries(o, [], W, H, gap, lambda r: clear(r, fixed + others_spots(o)))
            cs = [c for c, _e in sorted(tries, key=lambda t: t[1])]
        else:
            cs = [c for c in candidates(o["spot"], W, H, o["sizes"], fixed, True)
                  if clear(c[5], fixed + others_spots(o))]
        if cs:
            chosen[o["name"]] = cs[0][1:]
            fixed.append(cs[0][5])

    # (in a fixed order, by name: which panel opened first never changes the answer)
    rest = sorted([o for o in orbs if not o.get("drop_only")], key=lambda o: o["name"])
    names = [o["name"] for o in rest]
    by = {o["name"]: o for o in rest}
    attached = {o["name"]: _attached(o, W, H) for o in rest}
    base = {o["name"]: fixed + others_spots(o) for o in rest}
    cache = {}
    calls = [0]                                           # places worked out (the search's budget)

    now = {o["name"]: o.get("now") for o in orbs}
    spot_of = {o["name"]: o["spot"] for o in orbs}

    def _kw(name):                                        # packing against others: not for an orb in the middle
        return 0 if name and spot_of.get(name) == PL.CENTRE else CONTACT_WEIGHT
    only = {o["name"]: bool(o.get("drop_only")) for o in orbs}
    owner = {}                                            # rectangle -> the panel it's a place for
    for name, c in chosen.items():                        # (the previews, placed already)
        owner[tuple(c[4])] = name

    def moved(name, c):
        """A panel that's open already: moving it, or changing how it's arranged, costs a little (so small
        changes in what it shows don't send it back and forth between two places that are about as good)."""
        prev = now.get(name)
        if not prev:
            return 0
        shape, (px, py, pw, ph) = prev
        if spot_of[name] != PL.CENTRE and _line(spot_of[name], c[5], W, H) == "in" \
                and _line(spot_of[name], (px, py, pw, ph), W, H) == "past":
            return 0                                      # back to its orb: always welcome
        if str(shape) != str(c[4]):
            return STAY
        x, y, w, h = c[5]
        for (ax, ay), (bx, by_) in (((x, y), (px, py)), ((x + w, y), (px + pw, py)),
                                     ((x, y + h), (px, py + ph)), ((x + w, y + h), (px + pw, py + ph))):
            if abs(ax - bx) <= 6 and abs(ay - by_) <= 6:
                return 0                                  # a corner where it was: it's only grown or shrunk
        return STAY

    def lines_of(touch):
        """For each edge: whether the panels along it (those of orbs on that edge) have their orbs in or out."""
        theirs = {}
        for t in touch:
            n = owner.get(tuple(t))
            if n is None:
                continue
            for e in _edges_of(spot_of[n], only[n]):
                theirs.setdefault(e, set()).add(_line(spot_of[n], t, W, H))
        return theirs

    def score(c, touch, theirs=None, name=None):
        """A place's worth with these neighbours: its own cost, less how snugly it packs against them, plus a
        lot for each edge it would leave ragged (against it where they're past the row, or the other way)."""
        ragged = 0
        if name:
            owner[tuple(c[5])] = name
            line = _line(spot_of[name], c[5], W, H)
            theirs = lines_of(touch) if theirs is None else theirs
            ragged = sum(1 for e in _edges_of(spot_of[name], only[name]) if theirs.get(e, {line}) != {line})
        return (c[0] - _kw(name) * _contact(c[5], touch, W, H, gap) + RAGGED_EDGE * ragged
                + (moved(name, c) if name else 0))

    def best(name, around):
        """This panel's best clear place, with these other panels' rectangles where they are (None: no clear one)."""
        key = (name, tuple(sorted(around)))
        if key in cache:
            return cache[key]
        calls[0] += 1
        against = base[name] + list(around)
        touch = fixed + list(around)
        theirs = lines_of(touch)
        top, top_s = None, float("inf")
        for c in attached[name]:
            if clear(c[5], against):
                sc_ = score(c, touch, theirs, name)
                if sc_ < top_s:
                    top, top_s = c, sc_
        o = by[name]
        sc = o.get("costs") or {}
        for shape in sorted(o["sizes"], key=lambda k: sc.get(str(k), 0)):   # the cheaper arrangements first
            w, hh = o["sizes"][shape]
            most = _kw(name) * 2 * (w + hh)               # the most packing could take off
            if sc.get(str(shape), 0) - most >= top_s:      # (a dearer one can't beat what's found)
                continue
            for c in _free_iter(o, W, H, against, gap, shapes=(shape,), bound=top_s + most):
                if c[0] - most >= top_s:
                    break
                if clear(c[5], against):
                    sc_ = score(c, touch, theirs, name)
                    if sc_ < top_s:
                        top, top_s = c, sc_
        cache[key] = top
        return top

    def options(name, around, k=PAIR_TRIES):
        """This panel's k best clear places, unlike each other (each shape, and places well apart)."""
        key = ("options", name, tuple(sorted(around)))
        if key in cache:
            return cache[key]
        calls[0] += 3                                     # (dearer than one best place)
        against = base[name] + list(around)
        out, seen = [], set()
        touch = fixed + list(around)
        for c in attached[name]:
            if clear(c[5], against):
                out.append(c)
        for c in _free_iter(by[name], W, H, against, gap):
            key = (c[4], c[5][0] // 64, c[5][1] // 64)
            if key in seen or not clear(c[5], against):
                continue
            seen.add(key)
            out.append(c)
            if len(out) >= 6 * k:
                break
        theirs = lines_of(touch)
        out.sort(key=lambda c: score(c, touch, theirs, name))
        cache[key] = out[:k]
        return cache[key]

    def cost(pick):
        """The whole layout: each panel's own cost, less how snugly each packs against the others and the edges,
        plus a lot for each ragged edge (the panels along an edge either all against it, or all past the row)."""
        t = 0.0
        for n, c in pick.items():
            t += (c[0] - _kw(n) * _contact(c[5], fixed + [p[5] for k, p in pick.items() if k != n], W, H, gap)
                  + moved(n, c))
        entries = [(spot_of[n], c[5], only[n]) for n, c in pick.items()]
        entries += [(spot_of[owner[tuple(f)]], f, True) for f in fixed if tuple(f) in owner]
        return t + RAGGED_EDGE * ragged_edges(entries, W, H)

    def fill(pick, order):
        """Put the panels in this order, each at its best clear place among those already there. When one has no
        clear place left, the one before it tries its next best places (a few), so a tight fit is still found."""
        order = list(order)

        def go(pick, i):
            if i == len(order):
                return pick
            n = order[i]
            around = [p[5] for k, p in pick.items() if k != n]
            c = best(n, around)
            if c is None:
                return None
            done = go({**pick, n: c}, i + 1)
            if done is not None or i == len(order) - 1 or calls[0] > BUDGET * _share:
                return done                               # (out of budget: no more backing up)
            for alt in options(n, around, BACKTRACK):     # the next panel didn't fit: this one elsewhere
                if alt is c:
                    continue
                done = go({**pick, n: alt}, i + 1)
                if done is not None:
                    return done
            return None
        return go(dict(pick), 0)

    def at_home():
        """The best layout with every panel on its own orb (in its corner, or along its header), or None: tried one
        by one, since the search below can miss a tight fit, and then every panel leaves its orb for nothing."""
        ways, least = [], []
        for n in sorted(names, key=lambda n: -need(n)):
            here = []
            for c in attached[n]:
                if len(here) < HOME_WAYS and clear(c[5], base[n]):
                    here.append((c[0] + moved(n, c) - _kw(n) * 2 * (c[5][2] + c[5][3]), c))   # (packed all round)
            if not here:
                return None
            ways.append((n, sorted(here, key=lambda h: h[0])))
        for i in range(len(ways) + 1):
            least.append(sum(w[0][0] for _n, w in ways[i:]))
        top, top_cost, left = None, float("inf"), HOME_LOOKS // (4 if _quick else 1)

        def go(i, pick, so_far):
            nonlocal top, top_cost, left
            if i == len(ways):
                k = cost(pick)
                if k < top_cost:
                    top, top_cost = pick, k
                return
            n, here = ways[i]
            for low, c in here:
                left -= 1
                if left < 0 or so_far + low + least[i + 1] >= top_cost:
                    return
                if clear(c[5], [p[5] for p in pick.values()]):
                    go(i + 1, {**pick, n: c}, so_far + low)
        go(0, {}, 0.0)
        return top

    def improve(pick):
        for _ in range(12):
            better = False
            for n in names:                               # one panel at a time, the rest where they are
                rest_ = {k: v for k, v in pick.items() if k != n}
                c = best(n, [p[5] for p in rest_.values()])
                if c is not None and c is not pick[n] and cost({**rest_, n: c}) < cost(pick) - 0.5:
                    pick = {**rest_, n: c}
                    better = True
            for a, b in itertools.combinations(names, 2):  # two at a time, both ways round: the first at
                if calls[0] > HARD_BUDGET * _share or _quick:  # (a quick look: one panel at a time only)
                    break
                rest_ = {k: v for k, v in pick.items() if k not in (a, b)}   # each of its few best places
                around = [p[5] for p in rest_.values()]
                for first, second in ((a, b), (b, a)):
                    for ca in options(first, around):
                        cb = best(second, around + [ca[5]])
                        if cb is not None and cost({**rest_, first: ca, second: cb}) < cost(pick) - 0.5:
                            pick, better = {**rest_, first: ca, second: cb}, True
                            rest_ = {k: v for k, v in pick.items() if k not in (a, b)}
            if not better or calls[0] > HARD_BUDGET * _share:   # (a hard stop, so the answer is always quick)
                break
        return pick

    # a few different starting orders: oldest first, newest first, and the panels that are hardest to fit (the
    # most screen they need) first and last; the moves above then reach most of what the other orders would
    def need(n):
        return max(w * h for w, h in by[n]["sizes"].values())
    orders = [tuple(names), tuple(reversed(names)),
              tuple(sorted(names, key=lambda n: -need(n))), tuple(sorted(names, key=need))]
    orders += list(itertools.permutations(names))     # then the rest, while the budget lasts
    # every order gives a first layout (cheap); the most promising few, all different, are then improved
    starts, seen = [], set()
    home = at_home()
    if home is not None:
        starts.append(home)
        seen.add(tuple(sorted((k, v[5]) for k, v in home.items())))
    for order in itertools.islice(orders, 2 if _quick else 120):   # (a quick look: two orders, one improved)
        start = fill({}, order)
        if start is None:
            continue
        sig = tuple(sorted((k, v[5]) for k, v in start.items()))
        if sig not in seen:
            seen.add(sig)
            starts.append(start)
    starts.sort(key=cost)
    found = None
    for i, start in enumerate(starts):
        if i >= IMPROVE_STARTS and calls[0] > BUDGET * _share or _quick and i >= 1:
            break
        p = improve(start)
        if found is None or cost(p) < cost(found):
            found = p
    if found is None:                                     # nothing clear for all: each the least overlap, newest first
        found, taken = {}, list(fixed)
        for o in rest:
            cs = attached[o["name"]] + _free(o, W, H, [], gap)
            if cs:
                c = min(cs, key=lambda c: (sum(1 for p in taken + base[o["name"]] if PL._overlaps(c[5], p, gap)), c[0]))
                found[o["name"]] = c
                taken.append(c[5])
    solve.last_cost = cost(found) if found and all(n in found for n in names) else float("inf")
    for name, c in found.items():
        chosen[name] = c[1:]

    out = {}
    for o in orbs:
        if o["name"] not in chosen:
            continue
        v, h, drop, shape, r = chosen[o["name"]]
        usual = PL.panel_rect(o["spot"], W, H, r[2], r[3], v=v, hd=h, drop=drop)
        natural_y = PL.panel_rect(o["spot"], W, H, r[2], r[3], v=v, hd=h)[1]
        side_previews = o.get("drop_only") and o["spot"][0] in "lr"
        out[o["name"]] = {"v": v, "h": h, "drop": drop, "shape": shape, "_rect": list(r),
                          "rect": None if tuple(usual[:2]) == tuple(r[:2]) and not side_previews
                          and not str(shape).startswith(HEAD) else list(r),
                          "row": bool(drop and (o["spot"] in PL.TOP or o["spot"] in PL.BOTTOM) and r[1] == natural_y
                                      and r[0] <= PL.orb_xy(o["spot"], W, H)[0] <= r[0] + r[2] - TH.ORB)}
    return out


# ================================================================== the manager
class Manager:
    def __init__(self, bus):
        self.bus = bus
        self.orbs = {}                                    # name -> {"spot", "screen", "open", "sizes", "opened", ...}
        self.last = "{}"
        self.where = {}                                   # name -> (shape, rect): where each open panel is now
        self.open_sets = {}                               # screen -> the names open there at the last layout
        self.offers = {}                                  # name -> the arrangements it offered last time
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        self.reg = bus.register_object(OBJ, node.interfaces[0], self._call, None, None)
        Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE, None, None)

    def _call(self, conn, sender, path, iface, method, params, inv):
        try:
            if method == "Want":
                name, data = params.unpack()
                self.want(name, json.loads(data))
                inv.return_value(GLib.Variant("(s)", (self.last,)))   # the answer straight back, as well
            elif method == "Get":
                inv.return_value(GLib.Variant("(s)", (self.last,)))
            else:
                inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)
        except Exception as e:
            try:
                inv.return_dbus_error("org.freedesktop.DBus.Error.Failed", str(e))
            except Exception:
                pass

    def want(self, name, d):
        cur = self.orbs.get(name, {})
        if d.get("open") and not cur.get("open"):
            d["opened"] = time.monotonic()                 # just opened: the newest
        else:
            d["opened"] = cur.get("opened", 0.0)
        self.orbs[name] = d
        if not d.get("open"):
            self.where.pop(name, None)                    # closed: next time it opens fresh
        self.decide()

    def decide(self):
        try:
            screens = {s["key"]: s for s in PL.screens()}
        except Exception:
            screens = {}
        out = {}
        d = PL.load()
        by_screen = {}
        for name, o in self.orbs.items():
            if o.get("open") and o.get("spot") and o.get("sizes"):
                by_screen.setdefault(o.get("screen") or "", []).append(dict(o, name=name))
        for key, group in by_screen.items():
            s = screens.get(key) or next(iter(screens.values()), {"w": 1920, "h": 1080})
            W, H = s["w"], s["h"]
            spots = [(*PL.orb_xy(sp, W, H), TH.ORB, TH.ORB) for sp in PL.showing(d, key)]
            # where the panels are now counts only while the same ones stay open (one growing or shrinking);
            # a panel opening or closing gets the best layout for what's open, wherever things were
            same = {o["name"] for o in group} == self.open_sets.get(key)
            self.open_sets[key] = {o["name"] for o in group}
            for o in group:
                o["sizes"] = {k: tuple(v) for k, v in o["sizes"].items()}
                # and only while it offers the same arrangements: a part of it coming or going (the virtual
                # machines' column, a section) changes what it can be, so it gets the best of those afresh
                offers = set(o["sizes"])
                kept = offers == self.offers.get(o["name"])
                self.offers[o["name"]] = offers
                o["now"] = self.where.get(o["name"]) if same and kept else None
            res = solve(group, W, H, spots)
            for name, e in res.items():
                self.where[name] = (e.get("shape"), tuple(e.pop("_rect")))
            out.update(res)
        text = json.dumps(out, sort_keys=True)
        self.last = text
        try:
            self.bus.emit_signal(None, OBJ, IFACE, "Layout", GLib.Variant("(s)", (text,)))
        except GLib.Error:
            pass


_manager = {"m": None, "fd": None}


def _try_manage():
    """Become the manager if no orb is (the lock is free)."""
    if _manager["m"] is not None:
        return False
    try:
        os.makedirs(RUN, exist_ok=True)
        fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        try:
            os.close(fd)
        except (OSError, UnboundLocalError):
            pass
        return True                                       # someone else is: look again later
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        _manager["m"], _manager["fd"] = Manager(bus), fd
    except GLib.Error:
        os.close(fd)
    return False


# ================================================================== an orb's side
class Client:
    """In each orb: tell the manager what this orb wants, apply what it decides.
        self.layout = Client(link_name, place, apply)    apply({"v", "h", "drop", "shape", "rect"}) on the main loop
        self.layout.want(open_, sizes, drop_only=False)  on opening, closing, or a change of size while open
    If the manager can't be reached, apply() gets placement.arrange's answer, worked out here."""

    def __init__(self, name, place, apply, link=None):
        self.name, self.place, self.apply_cb, self.link = name, place, apply, link
        self.current = None
        self.bus = None
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.bus.signal_subscribe(None, IFACE, "Layout", OBJ, None, Gio.DBusSignalFlags.NONE, self._layout, None)
        except GLib.Error:
            self.bus = None
        if _try_manage():
            GLib.timeout_add_seconds(5, _try_manage)      # (keeps trying while another orb manages)
        self._last_want = None

    def want(self, open_, sizes=None, drop_only=False, block=None, costs=None):
        """Returns where this orb's panel goes now (or None: closed, or work it out alone), so it can open there
        straight away, with no first guess that then moves."""
        """block: (titles, other end): how wide the titles are, and anything at the header's other end (a button),
        if the orb can sit anywhere between them (the panel then opens with the orb part way along its header)."""
        sizes = {str(k): [int(v[0]), int(v[1])] for k, v in (sizes or {}).items()}
        block = [int(block[0]), int(block[1])] if block else None
        costs = {str(k): float(v) for k, v in (costs or {}).items()}   # what each size costs (today's: nothing)
        if (open_, sizes, drop_only, block, costs) == self._last_want and (self.current is not None or not open_):
            return self.current                           # nothing new to tell it
        d = {"open": bool(open_), "spot": self.place.spot, "screen": self.place.screen_key, "sizes": sizes,
             "drop_only": drop_only, "block": block, "costs": costs}
        self._last_want = (open_, sizes, drop_only, block, costs)
        if not open_:
            self.current = None
        if _manager["m"] is not None:                     # this orb is the manager: ask it directly
            _manager["m"].want(self.name, d)
            return self._take(_manager["m"].last, open_)
        if self.bus is None:
            return self._alone()
        try:
            res = self.bus.call_sync(NAME, OBJ, IFACE, "Want", GLib.Variant("(ss)", (self.name, json.dumps(d))),
                                     GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 500, None)
        except GLib.Error:
            _try_manage()
            return self._alone()                          # no manager: work it out here
        return self._take(res.unpack()[0], open_)

    def _take(self, text, open_):
        if not open_:
            return None
        try:
            mine = json.loads(text).get(self.name)
        except (ValueError, TypeError, AttributeError):
            mine = None
        if mine is None:
            return self._alone()
        if mine.get("shape") == "None":
            mine["shape"] = None
        self.current = mine
        return dict(mine)

    def _alone(self):
        if not self._last_want or not self._last_want[0]:
            return
        _open, sizes, drop_only, _block, _costs = self._last_want
        mon, (W, H) = self.place.monitor()
        peers = PL.peers_on_screen(self.link)
        order = sorted((k for k in sizes if not k.startswith(HEAD)),      # (a header for the orb: only the manager's)
                       key=lambda k: (_costs or {}).get(k, 0))      # the cheapest arrangement first
        sz = {(None if k == "None" else k): tuple(sizes[k]) for k in order}
        v, h, drop, shape, rect = PL.arrange(self.place.spot, W, H, sz, peers)
        self.current = {"v": v, "h": h, "drop": drop, "shape": shape, "rect": rect}
        return dict(self.current)

    def _layout(self, conn, sender, path, iface, signal, params, _data):
        try:
            mine = json.loads(params.unpack()[0]).get(self.name)
        except (ValueError, TypeError):
            return
        if mine and self._last_want and self._last_want[0]:
            if mine.get("shape") == "None":
                mine["shape"] = None
            self._apply(mine)

    def _apply(self, entry):
        if entry == self.current:
            return
        self.current = entry
        GLib.idle_add(lambda: (self.apply_cb(dict(entry)), False)[1])

