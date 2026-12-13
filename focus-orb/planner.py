"""Today's plan: focus sessions and breaks in the free time between your calendar events.
No GTK here, so it can be tested alone. All times are local naive datetimes.

The plan is worked out again from "now" whenever something changes, so it always starts from
where you are: a session that's running, a skip, a meeting that ran over, an event you just added."""
import datetime

FOCUS, SHORT, LONG = "focus", "short", "long"
EVENT, SKIPPED = "event", "skipped"


def parse_hhmm(text, default):
    try:
        h, m = (int(x) for x in str(text).split(":"))
        return datetime.time(h, m)
    except (ValueError, TypeError):
        return default


def merge(busy):
    """Overlapping or touching events become one block: (start, end, "A · B")."""
    out = []
    for s, e, name in sorted(busy):
        if out and s <= out[-1][1]:
            ps, pe, pn = out[-1]
            out[-1] = (ps, max(pe, e), pn if name in pn.split(" · ") else f"{pn} · {name}")
        else:
            out.append((s, e, name))
    return out


def window(now, cfg):
    day = now.date()
    ws = datetime.datetime.combine(day, parse_hhmm(cfg.get("work_start"), datetime.time(9, 0)))
    we = datetime.datetime.combine(day, parse_hhmm(cfg.get("work_end"), datetime.time(17, 0)))
    return ws, we


def next_event_start(t, busy):
    for s, e, _ in busy:
        if s > t:
            return s
    return None


def event_at(t, busy):
    for s, e, name in busy:
        if s <= t < e:
            return s, e, name
    return None


def make_plan(now, busy, cfg, current=None, cycle=0, next_kind=FOCUS, skip_until=None):
    """current: the session in progress, as {"kind", "end"} (end = when it finishes), or None.
    cycle: focus sessions finished since the last long break. next_kind: what comes after
    `current` (or what's next if nothing is running). skip_until: no focus planned before this.
    Returns a list of {"kind", "start", "end", "label"}; the first one is `current` if given."""
    busy = merge(busy)
    ws, we = window(now, cfg)
    F, S, L = cfg["focus_min"] * 60, cfg["short_min"] * 60, cfg["long_min"] * 60
    every, buf = cfg["long_every"], datetime.timedelta(minutes=cfg.get("buffer_min", 5))
    min_focus = datetime.timedelta(minutes=cfg.get("min_focus", 10))
    items = []
    t = now
    if current:
        items.append({"kind": current["kind"], "start": now, "end": current["end"], "label": "now"})
        t = max(now, current["end"])
    kind, c = next_kind, cycle
    t = max(t, ws)
    added_events = set()
    guard = 0
    while t < we and guard < 200:
        guard += 1
        ev = event_at(t, busy)
        if ev:
            if ev not in added_events:
                items.append({"kind": EVENT, "start": ev[0], "end": ev[1], "label": ev[2]})
                added_events.add(ev)
            t = ev[1]
            continue
        nxt = next_event_start(t, busy)
        hard = min(nxt, we) if nxt else we            # the next thing that stops us
        if kind == FOCUS:
            limit = (nxt - buf) if (nxt and nxt - buf < we) else we
            if skip_until and t < skip_until:
                end = min(skip_until, hard)
                items.append({"kind": SKIPPED, "start": t, "end": end, "label": "skipped"})
                t = end
                continue
            if limit - t < min_focus:
                if nxt and nxt < we:
                    t = nxt                           # too short before the event: free time
                    continue
                break                                 # too short before the end of the day
            end = min(t + datetime.timedelta(seconds=F), limit)
            items.append({"kind": FOCUS, "start": t, "end": end, "label": "Focus"})
            t = end
            c += 1
            kind = LONG if c % every == 0 else SHORT
        else:
            length = datetime.timedelta(seconds=L if kind == LONG else S)
            end = min(t + length, hard)
            if end - t >= datetime.timedelta(minutes=1):
                items.append({"kind": kind, "start": t, "end": end,
                              "label": "Long break" if kind == LONG else "Break"})
            if kind == LONG:
                c = 0
            t = end
            kind = FOCUS
    # events later in the working day that the loop stopped short of
    for ev in busy:
        if ev not in added_events and ev[1] > now and ev[0] < we and ev[0] >= t:
            items.append({"kind": EVENT, "start": ev[0], "end": ev[1], "label": ev[2]})
    return items


def fit_limit(now, busy, cfg, kind):
    """When a session of `kind` starting now must end, because of the next event (None: no limit).
    Focus stops `buffer_min` before it; breaks run up to it."""
    busy = merge(busy)
    nxt = next_event_start(now, busy)
    if nxt is None:
        return None
    if kind == FOCUS:
        return nxt - datetime.timedelta(minutes=cfg.get("buffer_min", 5))
    return nxt
