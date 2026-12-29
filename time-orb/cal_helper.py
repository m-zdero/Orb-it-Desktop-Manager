import datetime, glob, os, re, shutil, subprocess, textwrap, threading, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib, Pango

try:
    import thunderbird_calendar                      # shared: /customizations/orbs/common
except Exception:
    thunderbird_calendar = None
try:
    from dateutil.rrule import rrulestr
except Exception:
    rrulestr = None
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

AKONADI_FILES = os.path.expanduser("~/.local/share/akonadi/file_db_data")
_CACHE = {"at": 0.0, "events": None, "unread": []}   # unread: calendars that can't be read
CACHE_SECONDS = 60


# The calendar apps the Time orb can open (Orb-it lists the installed ones): key, name, commands to try
# (the first found runs, with these arguments), and its launcher id for gtk-launch (Flatpak installs).
CALENDAR_APPS = [
    ("merkuro", "Merkuro", [["merkuro-calendar"], ["merkuro"]], "org.kde.merkuro.calendar"),
    ("korganizer", "KOrganizer", [["korganizer"]], "org.kde.korganizer"),
    ("thunderbird", "Thunderbird", [["thunderbird", "-calendar"]], "org.mozilla.Thunderbird"),
    ("gnome-calendar", "GNOME Calendar", [["gnome-calendar"]], "org.gnome.Calendar"),
    ("evolution", "Evolution", [["evolution", "-c", "calendar"]], "org.gnome.Evolution"),
]
LAUNCHER_DIRS = [os.path.expanduser("~/.local/share/applications"), "/usr/share/applications",
                 os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
                 "/var/lib/flatpak/exports/share/applications"]


def calendar_installed(key):
    for k, _name, cmds, did in CALENDAR_APPS:
        if k == key:
            return any(shutil.which(c[0]) for c in cmds) or any(
                os.path.exists(os.path.join(d, did + ".desktop")) for d in LAUNCHER_DIRS)
    return False


def open_calendar(key="merkuro"):
    """Open the calendar app chosen in Orb-it (Merkuro if that one isn't there)."""
    for k, _name, cmds, did in CALENDAR_APPS:
        if k != key:
            continue
        for c in cmds:
            if shutil.which(c[0]):
                subprocess.Popen(c, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        if any(os.path.exists(os.path.join(d, did + ".desktop")) for d in LAUNCHER_DIRS):
            subprocess.Popen(["gtk-launch", did], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    if key != "merkuro":
        open_calendar("merkuro")
        return
    subprocess.Popen(["gtk-launch", "org.kde.merkuro.calendar"], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ------------------------------------------------------------------ reading
def _akonadi_external(name):
    """Akonadi keeps big items as files in file_db_data (sometimes in a sub-folder)."""
    name = os.path.basename(name)
    for p in [os.path.join(AKONADI_FILES, name)] + glob.glob(os.path.join(AKONADI_FILES, "*", name)):
        if os.path.isfile(p):
            try:
                return open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                pass
    return None


def _read_akonadi():
    sock = f"/run/user/{os.getuid()}/akonadi/mysql.socket"
    cli = shutil.which("mariadb") or shutil.which("mysql")
    if not (cli and os.path.exists(sock)):
        return []
    base = [cli, f"--socket={sock}", "-D", "akonadi", "-N", "-B", "-e"]
    # Only calendar items (not mail), including ones stored as external files.
    sql = ("SELECT HEX(p.data), p.storage FROM parttable p "
           "JOIN pimitemtable i ON p.pimItemId = i.id "
           "JOIN mimetypetable m ON i.mimeTypeId = m.id "
           "WHERE m.name LIKE 'application/x-vnd.akonadi.calendar.%';")
    blobs = []
    try:
        out = subprocess.check_output(base + [sql], text=True, stderr=subprocess.DEVNULL, timeout=5)
        for line in out.splitlines():
            cols = line.split("\t")
            if not cols or cols[0] in ("", "NULL"):
                continue
            try:
                data = bytes.fromhex(cols[0]).decode("utf-8", errors="ignore")
            except ValueError:
                continue
            storage = cols[1].strip() if len(cols) > 1 else "0"
            if storage == "0":
                blobs.append(data)
            else:                                    # 1 = external file, 2 = foreign path
                ext = _akonadi_external(data.strip()) if storage == "1" else (
                    open(data.strip(), encoding="utf-8", errors="ignore").read() if os.path.isfile(data.strip()) else None)
                if ext:
                    blobs.append(ext)
        return blobs
    except Exception:
        pass
    # Older schema fallback
    try:
        sql = "SELECT HEX(data) FROM parttable WHERE data LIKE '%BEGIN:VEVENT%';"
        out = subprocess.check_output(base + [sql], text=True, stderr=subprocess.DEVNULL, timeout=5)
        for line in out.splitlines():
            line = line.strip()
            if line and line != "NULL":
                try:
                    blobs.append(bytes.fromhex(line).decode("utf-8", errors="ignore"))
                except ValueError:
                    pass
    except Exception:
        pass
    return blobs


def _read_all_vcal_blobs():
    blobs = _read_akonadi()
    if thunderbird_calendar is not None:
        try:
            blobs += thunderbird_calendar.blobs()
        except Exception:
            pass
    for r in (os.path.expanduser("~/.local/share/korganizer"),
              os.path.expanduser("~/.local/share/merkuro"),
              os.path.expanduser("~/.local/share/calendars")):
        if os.path.isdir(r):
            for dp, _, files in os.walk(r):
                for f in files:
                    if f.endswith(".ics"):
                        try:
                            blobs.append(open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read())
                        except OSError:
                            pass
    return blobs


# ------------------------------------------------------------------ parsing
def _unescape(text):
    return (text.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",")
                .replace("\\;", ";").replace("\\\\", "\\"))


def _split_prop(line):
    """'DTSTART;TZID=America/Toronto:20261209T090000' -> ('DTSTART', {'TZID': ...}, value)."""
    m = re.match(r'^([A-Za-z0-9-]+)((?:;[^:;]+=(?:"[^"]*"|[^:;]*))*):(.*)$', line)
    if not m:
        return None, {}, ""
    params = {}
    for p in re.findall(r';([^=;]+)=("[^"]*"|[^:;]*)', m.group(2)):
        params[p[0].upper()] = p[1].strip('"')
    return m.group(1).upper(), params, m.group(3)


def _parse_dt(val, params):
    """-> (local naive datetime or date, is_all_day). None if unreadable."""
    val = val.strip()
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})(Z)?)?$", val)
    if not m:
        return None, False
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if m.group(4) is None or params.get("VALUE") == "DATE":
        return datetime.date(y, mo, d), True
    dt = datetime.datetime(y, mo, d, int(m.group(4)), int(m.group(5)), int(m.group(6)))
    tz = None
    if m.group(7) == "Z":
        tz = datetime.timezone.utc
    elif params.get("TZID") and ZoneInfo is not None:
        try:
            tz = ZoneInfo(params["TZID"])
        except Exception:
            tz = None                       # unknown zone name: treat as local time
    if tz is not None:
        dt = dt.replace(tzinfo=tz).astimezone().replace(tzinfo=None)
    return dt, False


def _parse_duration(val):
    m = re.match(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", val.strip())
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return sign * datetime.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def _as_dt(v):
    return v if isinstance(v, datetime.datetime) else datetime.datetime.combine(v, datetime.time.min)


def _load_events():
    """All VEVENTs as dicts, cached for a minute."""
    if _CACHE["events"] is not None and time.monotonic() - _CACHE["at"] < CACHE_SECONDS:
        return _CACHE["events"]
    events, seen_blocks = [], set()
    for raw in _read_all_vcal_blobs():
        raw = re.sub(r"\r?\n[ \t]", "", raw)
        for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", raw, flags=re.S):
            if block in seen_blocks:
                continue
            seen_blocks.add(block)
            ev = {"summary": "", "start": None, "end": None, "all_day": False, "rrule": None,
                  "exdates": set(), "uid": "", "rid": None, "duration": None, "cancelled": False}
            for line in block.splitlines():
                name, params, value = _split_prop(line.strip())
                if name == "SUMMARY":
                    ev["summary"] = _unescape(value.strip())
                elif name == "DTSTART":
                    ev["start"], ev["all_day"] = _parse_dt(value, params)
                elif name == "DTEND":
                    ev["end"], _ = _parse_dt(value, params)
                elif name == "DURATION":
                    ev["duration"] = _parse_duration(value)
                elif name == "RRULE":
                    ev["rrule"] = value.strip()
                elif name == "EXDATE":
                    for v in value.split(","):
                        d, _ = _parse_dt(v, params)
                        if d is not None:
                            ev["exdates"].add(_as_dt(d))
                elif name == "UID":
                    ev["uid"] = value.strip()
                elif name == "RECURRENCE-ID":
                    d, _ = _parse_dt(value, params)
                    ev["rid"] = _as_dt(d) if d is not None else None
                elif name == "STATUS" and value.strip().upper() == "CANCELLED":
                    ev["cancelled"] = True
            if not ev["start"] or not ev["summary"]:
                continue
            if ev["end"] is None:
                if ev["duration"] is not None:
                    ev["end"] = ev["start"] + ev["duration"]
                elif ev["all_day"]:
                    ev["end"] = ev["start"] + datetime.timedelta(days=1)
                else:
                    ev["end"] = ev["start"]
            events.append(ev)
    unread = []
    if thunderbird_calendar is not None:
        try:
            unread = thunderbird_calendar.not_saved()
        except Exception:
            pass
    _CACHE.update(at=time.monotonic(), events=events, unread=unread)
    return events


def get_events_for_date(target_date):
    day_start = datetime.datetime.combine(target_date, datetime.time.min)
    day_end = day_start + datetime.timedelta(days=1)
    events = _load_events()
    # moved/edited occurrences of repeating events replace the original slot
    overridden = {(e["uid"], e["rid"]) for e in events if e["rid"] is not None}

    found, seen = [], set()

    def add(ev, start):
        length = _as_dt(ev["end"]) - _as_dt(ev["start"])
        s = _as_dt(start)
        e = s + length
        overlaps = (s < day_end and e > day_start) if e > s else (day_start <= s < day_end)
        if not overlaps:
            return
        if ev["all_day"]:
            t_str, sort_m = "All day", -1
        elif s < day_start:                       # started on an earlier day
            t_str, sort_m = "Ongoing", 0
        else:
            t_str, sort_m = s.strftime("%I:%M %p").lstrip("0"), s.hour * 60 + s.minute
        key = (t_str, ev["summary"])
        if key not in seen:
            seen.add(key)
            found.append((sort_m, t_str, ev["summary"]))

    for ev in events:
        if ev["cancelled"]:
            continue
        if not ev["rrule"] or ev["rid"] is not None or rrulestr is None:
            add(ev, ev["start"])
            continue
        try:
            base = _as_dt(ev["start"])
            rule = rrulestr(ev["rrule"], dtstart=base, ignoretz=True)
            length = _as_dt(ev["end"]) - base
            for occ in rule.between(day_start - max(length, datetime.timedelta(0)) - datetime.timedelta(seconds=1),
                                    day_end, inc=True):
                if occ in ev["exdates"] or (ev["uid"], occ) in overridden:
                    continue
                add(ev, occ if not ev["all_day"] else occ.date())
        except Exception:
            add(ev, ev["start"])

    found.sort(key=lambda x: x[0])
    return [(t, s) for _, t, s in found]


# ------------------------------------------------------------------ widget
def _names(names):
    """['A', 'B', 'C'] -> 'A, B and C'."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def build_schedule_box():
    state = {"shown": None}
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_name("sched-box")

    def show_for_date(y, m_zero_based, d):
        target = datetime.date(y, m_zero_based + 1, d)
        for c in box.get_children():
            box.remove(c)
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_name("sched-sep")
        box.pack_start(sep, False, False, 2)

        hdr = Gtk.Label(label=target.strftime("%A, %b %-d"))
        hdr.set_halign(Gtk.Align.START)
        hdr.set_name("sched-hdr")
        box.pack_start(hdr, False, False, 0)

        fresh = _CACHE["events"] is not None and time.monotonic() - _CACHE["at"] < CACHE_SECONDS
        if not fresh:
            # reading Akonadi's database can take a while: never on the main loop (it froze the orb)
            wait = Gtk.Label(label="Loading…")
            wait.set_halign(Gtk.Align.START)
            wait.set_name("sched-empty")
            box.pack_start(wait, False, False, 0)
            box.show_all()
            state["shown"] = target

            def work(target=target):
                try:
                    _load_events()
                except Exception:
                    pass
                # fill in the events only if the schedule is still showing (it may have been hidden)
                GLib.idle_add(lambda: (show_for_date(y, m_zero_based, d) if state["shown"] == target
                                       and _CACHE["events"] is not None and box.get_visible() else None, False)[1])
            threading.Thread(target=work, daemon=True).start()
            return
        state["shown"] = target
        evs = get_events_for_date(target)
        unread = _CACHE["unread"]
        if not evs and not unread:
            empty = Gtk.Label(label="No events scheduled")
            empty.set_halign(Gtk.Align.START)
            empty.set_name("sched-empty")
            box.pack_start(empty, False, False, 0)
        else:
            for t_str, summary in evs[:8]:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                tl = Gtk.Label(label=t_str)
                tl.set_name("sched-time")
                sl = Gtk.Label(label=summary)
                sl.set_name("sched-title")
                sl.set_ellipsize(Pango.EllipsizeMode.END)
                sl.set_max_width_chars(22)
                row.pack_start(tl, False, False, 0)
                row.pack_start(sl, True, True, 0)
                box.pack_start(row, False, False, 0)
        if unread:                                    # rather than looking like a free day
            # (its own line breaks: GTK counted a line too few for a wrapped one, and cut the last off)
            note = Gtk.Label(label=textwrap.fill(
                f"Can't show {_names(unread)}: in Thunderbird, right-click "
                f"{'it' if len(unread) == 1 else 'each one'}, choose Properties and tick Offline Support.", 32, break_on_hyphens=False))
            note.set_name("sched-empty")
            note.set_xalign(0)
            box.pack_start(note, False, False, 2)

        box.show_all()
        top = box.get_toplevel()
        if top:
            top.resize(1, 1)

    def invalidate():
        _CACHE["events"] = None

    box.invalidate = invalidate
    return box, show_for_date
