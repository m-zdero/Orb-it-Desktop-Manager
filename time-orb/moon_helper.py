"""Moon phases for the pill.

Phase times use Jean Meeus' algorithm (Astronomical Algorithms, ch. 49, main
terms), accurate to a few minutes, instead of an average-month estimate that
could be off by a day or more.
"""
import datetime
import math

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

PHASES = [
    ("🌑", "New Moon"),
    ("🌒", "Waxing Crescent"),
    ("🌓", "First Quarter"),
    ("🌔", "Waxing Gibbous"),
    ("🌕", "Full Moon"),
    ("🌖", "Waning Gibbous"),
    ("🌗", "Last Quarter"),
    ("🌘", "Waning Crescent"),
]
# principal phase -> index in PHASES
PRINCIPAL = {0.0: 0, 0.25: 2, 0.5: 4, 0.75: 6}


def _phase_jde(k):
    """Julian Ephemeris Day of the phase with lunation number k
    (k integer = new moon, +0.25 first quarter, +0.5 full, +0.75 last quarter)."""
    T = k / 1236.85
    jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * T ** 2
           - 0.000000150 * T ** 3 + 0.00000000073 * T ** 4)
    E = 1 - 0.002516 * T - 0.0000074 * T ** 2
    r = math.radians
    M = r(2.5534 + 29.10535670 * k - 0.0000014 * T ** 2 - 0.00000011 * T ** 3)
    Mp = r(201.5643 + 385.81693528 * k + 0.0107582 * T ** 2 + 0.00001238 * T ** 3 - 0.000000058 * T ** 4)
    F = r(160.7108 + 390.67050284 * k - 0.0016118 * T ** 2 - 0.00000227 * T ** 3 + 0.000000011 * T ** 4)
    Om = r(124.7746 - 1.56375588 * k + 0.0020672 * T ** 2 + 0.00000215 * T ** 3)
    s = math.sin
    frac = round(k - math.floor(k), 2)
    if frac in (0.0, 0.5):
        a = (-0.40720, 0.17241, 0.01608, 0.01039, 0.00739, -0.00514, 0.00208) if frac == 0.0 else \
            (-0.40614, 0.17302, 0.01614, 0.01043, 0.00734, -0.00515, 0.00209)
        jde += (a[0] * s(Mp) + a[1] * E * s(M) + a[2] * s(2 * Mp) + a[3] * s(2 * F)
                + a[4] * E * s(Mp - M) + a[5] * E * s(Mp + M) + a[6] * E * E * s(2 * M)
                - 0.00111 * s(Mp - 2 * F) - 0.00057 * s(Mp + 2 * F) + 0.00056 * E * s(2 * Mp + M)
                - 0.00042 * s(3 * Mp) + 0.00042 * E * s(M + 2 * F) + 0.00038 * E * s(M - 2 * F)
                - 0.00024 * E * s(2 * Mp - M) - 0.00017 * s(Om))
    else:
        jde += (-0.62801 * s(Mp) + 0.17172 * E * s(M) - 0.01183 * E * s(Mp + M)
                + 0.00862 * s(2 * Mp) + 0.00804 * s(2 * F) + 0.00454 * E * s(Mp - M)
                + 0.00204 * E * E * s(2 * M) - 0.00180 * s(Mp - 2 * F) - 0.00070 * s(Mp + 2 * F)
                - 0.00040 * s(3 * Mp) - 0.00034 * E * s(2 * Mp - M) + 0.00032 * E * s(M + 2 * F)
                + 0.00032 * E * s(M - 2 * F) - 0.00028 * E * E * s(Mp + 2 * M) - 0.00017 * s(Om))
        c = math.cos
        W = (0.00306 - 0.00038 * E * c(M) + 0.00026 * c(Mp)
             - 0.00002 * c(Mp - M) + 0.00002 * c(Mp + M) + 0.00002 * c(2 * F))
        jde += W if frac == 0.25 else -W
    return jde


def _jde_to_dt(jde):
    return datetime.datetime.fromtimestamp((jde - 2440587.5) * 86400.0, datetime.timezone.utc)


def _k_now(now):
    years = now.year + (now.timetuple().tm_yday - 1) / 365.25
    return math.floor((years - 2000) * 12.3685)


def upcoming_principal(now=None, count=4):
    """Next `count` new/quarter/full moons after `now`: [(index, datetime_utc)]."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    k0 = _k_now(now) - 1
    out = []
    k = k0
    while len(out) < count:
        for q in (0.0, 0.25, 0.5, 0.75):
            t = _jde_to_dt(_phase_jde(k + q))
            if t > now:
                out.append((PRINCIPAL[q], t))
        k += 1
    out.sort(key=lambda x: x[1])
    return out[:count]


def current_phase(now=None):
    """(icon, name, illumination %) for right now."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    k = _k_now(now) + 1
    while _jde_to_dt(_phase_jde(k)) > now:
        k -= 1
    prev_new, next_new = _jde_to_dt(_phase_jde(k)), _jde_to_dt(_phase_jde(k + 1))
    frac = (now - prev_new) / (next_new - prev_new)
    # a principal phase is shown for the 24 h around its exact moment
    for q, idx in PRINCIPAL.items():
        t = _jde_to_dt(_phase_jde(k + q)) if q else prev_new
        if abs((now - t).total_seconds()) < 12 * 3600 or (q == 0.0 and abs((now - next_new).total_seconds()) < 12 * 3600):
            break
    else:
        idx = 1 if frac < 0.25 else 3 if frac < 0.5 else 5 if frac < 0.75 else 7
    illum = round((1 - math.cos(2 * math.pi * frac)) / 2 * 100)
    icon, name = PHASES[idx]
    return icon, name, illum


def phase_fraction(now=None):
    """Where we are in the lunar cycle: 0 = new, 0.25 = first quarter, 0.5 = full, 0.75 = last quarter."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    k = _k_now(now) + 1
    while _jde_to_dt(_phase_jde(k)) > now:
        k -= 1
    prev_new, next_new = _jde_to_dt(_phase_jde(k)), _jde_to_dt(_phase_jde(k + 1))
    return (now - prev_new) / (next_new - prev_new)


# What the orb draws for each named phase. The real shape is used, but held inside the
# range that still looks like its name: on the day after a new moon only ~1% is lit, a
# sliver too thin to see, while the label already says "Waxing Crescent".
DISPLAY_RANGE = {0: (0.0, 0.0), 1: (0.10, 0.20), 2: (0.25, 0.25), 3: (0.31, 0.42),
                 4: (0.5, 0.5), 5: (0.58, 0.69), 6: (0.75, 0.75), 7: (0.80, 0.90)}


def display_fraction(now=None):
    """Phase (0-1) to draw: matches the phase name shown in the dropdown and is always visible."""
    frac = phase_fraction(now)
    icon, name, _ = current_phase(now)
    idx = next(i for i, p in enumerate(PHASES) if p[1] == name)
    lo, hi = DISPLAY_RANGE[idx]
    if idx == 0 and frac > 0.5:          # new moon seen from the end of the previous cycle
        return 0.0
    return min(max(frac, lo), hi)


def get_moon():
    """(icon, tooltip) for the pill's top row."""
    icon, name, illum = current_phase()
    return icon, f"{name} ({illum}% illuminated)"


def get_upcoming_phases():
    icon, name, illum = current_phase()
    lines = [f"{icon}  {name} — now ({illum}%)"]
    for idx, t in upcoming_principal():
        ic, nm = PHASES[idx]
        lines.append(f"{ic}  {nm} — {t.astimezone().strftime('%b %-d, %-I:%M %p')}")
    return lines


def build_moon_box():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_name("moon-phase-box")

    def refresh():
        for c in box.get_children():
            box.remove(c)
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_name("moon-sep")
        box.pack_start(sep, False, False, 2)
        box._sep = sep
        for i, text in enumerate(get_upcoming_phases()):
            lbl = Gtk.Label(label=text)
            lbl.set_halign(Gtk.Align.START)
            lbl.set_name("moon-phase-cur" if i == 0 else "moon-phase-item")
            box.pack_start(lbl, False, False, 0)
        box.show_all()

    refresh()
    return box, refresh
