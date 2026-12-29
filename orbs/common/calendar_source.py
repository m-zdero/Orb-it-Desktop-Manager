"""Today's busy time from your Merkuro and Thunderbird calendars. No GTK here, so it can be tested alone.

Reads the calendar the same way the time orb's agenda does (cal_helper.py): straight from
Akonadi's database, which is where Merkuro keeps its events, plus any .ics files under
~/.local/share/{korganizer,merkuro,calendars}. Only timed events count as busy: all-day
entries, events marked Free (TRANSP:TRANSPARENT) and cancelled ones are left out.
Repeating events need python3-dateutil; without it only their first occurrence is seen."""
import datetime
import glob
import os
import re
import shutil
import subprocess

try:
    import thunderbird_calendar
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
ICS_DIRS = [os.path.expanduser(p) for p in ("~/.local/share/korganizer", "~/.local/share/merkuro",
                                              "~/.local/share/calendars")]


# ------------------------------------------------------------------ reading (as cal_helper.py)
def _akonadi_external(name):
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
    try:                                             # older schema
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


def read_blobs():
    blobs = _read_akonadi()
    if thunderbird_calendar is not None:
        try:
            blobs += thunderbird_calendar.blobs()
        except Exception:
            pass
    for r in ICS_DIRS:
        if os.path.isdir(r):
            for dp, _, files in os.walk(r):
                for f in files:
                    if f.endswith(".ics"):
                        try:
                            blobs.append(open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read())
                        except OSError:
                            pass
    return blobs


# ------------------------------------------------------------------ parsing (as cal_helper.py)
def _unescape(text):
    return (text.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",")
                .replace("\\;", ";").replace("\\\\", "\\"))


def _split_prop(line):
    m = re.match(r'^([A-Za-z0-9-]+)((?:;[^:;]+=(?:"[^"]*"|[^:;]*))*):(.*)$', line)
    if not m:
        return None, {}, ""
    params = {}
    for p in re.findall(r';([^=;]+)=("[^"]*"|[^:;]*)', m.group(2)):
        params[p[0].upper()] = p[1].strip('"')
    return m.group(1).upper(), params, m.group(3)


def _parse_dt(val, params):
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
            tz = None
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


def parse_events(blobs):
    events, seen = [], set()
    for raw in blobs:
        raw = re.sub(r"\r?\n[ \t]", "", raw)
        for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", raw, flags=re.S):
            if block in seen:
                continue
            seen.add(block)
            ev = {"summary": "", "start": None, "end": None, "all_day": False, "rrule": None, "exdates": set(),
                  "uid": "", "rid": None, "duration": None, "cancelled": False, "free": False}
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
                elif name == "TRANSP" and value.strip().upper() == "TRANSPARENT":
                    ev["free"] = True
            if not ev["start"]:
                continue
            if ev["end"] is None:
                if ev["duration"] is not None:
                    ev["end"] = ev["start"] + ev["duration"]
                elif ev["all_day"]:
                    ev["end"] = ev["start"] + datetime.timedelta(days=1)
                else:
                    ev["end"] = ev["start"]
            events.append(ev)
    return events


def busy_on(day, events):
    """[(start, end, summary)] of the timed events that take up time on `day`, sorted,
    as local naive datetimes."""
    day_start = datetime.datetime.combine(day, datetime.time.min)
    day_end = day_start + datetime.timedelta(days=1)
    overridden = {(e["uid"], e["rid"]) for e in events if e["rid"] is not None}
    found = set()

    def add(ev, start):
        s = _as_dt(start)
        e = s + (_as_dt(ev["end"]) - _as_dt(ev["start"]))
        if e > s and s < day_end and e > day_start:
            found.add((s, e, ev["summary"] or "Busy"))

    for ev in events:
        if ev["cancelled"] or ev["free"] or ev["all_day"]:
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
                add(ev, occ)
        except Exception:
            add(ev, ev["start"])
    return sorted(found)


def busy_today(now=None):
    now = now or datetime.datetime.now()
    return busy_on(now.date(), parse_events(read_blobs()))
