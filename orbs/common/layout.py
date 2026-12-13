"""Decides whether the open panel is tall or wide, from where the other orbs are on screen.
No GTK here, so it can be tested alone."""

import theme as TH

MARGIN = TH.MARGIN   # the orbs' distance from the screen edges
GAP = TH.GAP         # keep at least this much space between this panel and another orb


def corner_rect(mon_w, mon_h, w, h, corner="bottom-right", margin=MARGIN):
    x = margin if "left" in corner else mon_w - margin - w
    y = margin if "top" in corner else mon_h - margin - h
    return (x, y, w, h)


def overlaps(a, b, gap=GAP):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw + gap and bx < ax + aw + gap and ay < by + bh + gap and by < ay + ah + gap


def choose(mon_w, mon_h, tall_size, wide_size, peer_rects, unknown_open=(), corner="bottom-right", spot=None):
    """tall_size / wide_size: (w, h) the panel would have in each shape.
    peer_rects: {name: (x, y, w, h)} of the other orbs (open or closed) that sent one.
    unknown_open: names of other orbs that are open but haven't sent a rectangle (older
    orb_link): treated as being in the way of the tall shape, to be safe.
    Returns ("tall" | "wide", name of the orb that's in the way or None)."""
    if spot:                                     # an orb placed anywhere (placement.py): its panel from there
        import placement as PL
        tall = PL.panel_rect(spot, mon_w, mon_h, *tall_size)
        corner = PL.corner(spot)
    else:
        tall = corner_rect(mon_w, mon_h, *tall_size, corner=corner)
    for name, r in peer_rects.items():
        if overlaps(tall, r):
            return "wide", name
    same_side = "pill" if "right" in corner else "system"
    if same_side in unknown_open:
        return "wide", same_side
    return "tall", None
