"""Thunderbird's calendars, as iCalendar text for cal_helper.py (time orb) and calendar_source.py (focus and inbox
orbs). No GTK here, so it can be tested alone.

Thunderbird keeps events in its own databases, not in .ics files: calendar-data/local.sqlite in its profile for
calendars on this computer, and calendar-data/cache.sqlite for online ones. They're only ever read. If Thunderbird
has one locked, a private copy is read instead and removed straight away. Only what Thunderbird itself shows is
used: calendars turned off or unticked in its list are left out, and so are leftovers of removed ones.

    python3 thunderbird_calendar.py     how many calendars and events are found (never their names)"""
import datetime
import glob
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile

try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

HOME = os.path.expanduser("~")
ROOTS = [os.path.join(HOME, p) for p in (
    ".thunderbird", ".config/thunderbird", "snap/thunderbird/common/.thunderbird",
    ".var/app/org.mozilla.Thunderbird/.thunderbird", ".var/app/org.mozilla.thunderbird/.thunderbird",
    ".var/app/org.mozilla.Thunderbird/config/thunderbird", ".var/app/eu.betterbird.Betterbird/.thunderbird")]
ALL_DAY, RECURRENCE_ID_ALL_DAY = 8, 512              # cal_events.flags
DELETED_OFFLINE = 4                                  # cal_events.offline_journal: deleted here, not yet on the server
EPOCH = datetime.datetime(1970, 1, 1)
_KEPT = {}                                           # database path -> (what the files looked like, its text)


def profile():
    """The profile in use: the one with calendars whose settings were saved last."""
    found = []
    for root in ROOTS:
        for prefs in glob.glob(os.path.join(glob.escape(root), "*", "prefs.js")) + \
                glob.glob(os.path.join(glob.escape(root), "Profiles", "*", "prefs.js")):
            d = os.path.dirname(prefs)
            if os.path.isdir(os.path.join(d, "calendar-data")):
                try:
                    found.append((os.path.getmtime(prefs), d))
                except OSError:
                    pass
    return max(found)[1] if found else None


def shown_calendars(prof):
    """{id: settings} of the calendars Thunderbird shows."""
    cals = {}
    pref = re.compile(r'^user_pref\("calendar\.registry\.([^."]+)\.([^"]+)",\s*(.*)\);\s*$')
    with open(os.path.join(prof, "prefs.js"), encoding="utf-8", errors="replace") as f:
        for line in f:
            m = pref.match(line)
            if m:
                try:
                    cals.setdefault(m.group(1), {})[m.group(2)] = json.loads(m.group(3))
                except ValueError:
                    pass
    on = {i: c for i, c in cals.items() if c.get("type") and c.get("disabled") is not True}
    ticked = {i: c for i, c in on.items() if c.get("calendar-main-in-composite") is True}
    return ticked or on                              # (unticking removes that setting, so it's missing, not false)


def _date(prop, native, tz, all_day):
    """One iCalendar date line from Thunderbird's microseconds and time zone name."""
    t = EPOCH + datetime.timedelta(microseconds=native)
    if all_day:
        if tz not in (None, "", "floating", "UTC"):
            t = _in_zone(t, tz)[0]
        return f"{prop};VALUE=DATE:{t:%Y%m%d}"
    if tz in (None, "", "floating"):
        return f"{prop}:{t:%Y%m%dT%H%M%S}"
    t, zone = _in_zone(t, tz)
    return f"{prop};TZID={zone}:{t:%Y%m%dT%H%M%S}" if zone else f"{prop}:{t:%Y%m%dT%H%M%S}Z"


def _in_zone(t, tz):
    """UTC time -> (time there, zone name), or unchanged with None for a zone that isn't known here."""
    if tz.startswith("BEGIN:VTIMEZONE"):
        m = re.search(r"^TZID[^:\r\n]*:(.+?)\s*$", tz, re.M)
        tz = m.group(1) if m else ""
    if tz != "UTC" and ZoneInfo is not None:
        try:
            return t.replace(tzinfo=datetime.timezone.utc).astimezone(ZoneInfo(tz)).replace(tzinfo=None), tz
        except Exception:
            pass
    return t, None


def _text(s):
    return re.sub(r"\r\n|\r|\n", r"\\n", str(s).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;"))


def _events(con, cals):
    rules, free = {}, set()
    for cal, item, ical in con.execute("SELECT cal_id, item_id, icalString FROM cal_recurrence"):
        if ical:
            lines = re.sub(r"\r?\n[ \t]", "", ical).splitlines()
            rules.setdefault((cal, item), []).extend(x.strip() for x in lines if x.strip())
    for cal, item, rid in con.execute("SELECT cal_id, item_id, recurrence_id FROM cal_properties "
                                      "WHERE key = 'TRANSP' AND upper(CAST(value AS TEXT)) = 'TRANSPARENT'"):
        free.add((cal, item, rid))
    out = []
    for (cal, uid, title, status, flags, start, start_tz, end, end_tz, rid, rid_tz, offline) in con.execute(
            "SELECT cal_id, id, title, ical_status, flags, event_start, event_start_tz, event_end, event_end_tz, "
            "recurrence_id, recurrence_id_tz, offline_journal FROM cal_events"):
        if cal not in cals or start is None or offline == DELETED_OFFLINE:
            continue
        try:
            all_day = bool((flags or 0) & ALL_DAY)
            ev = ["BEGIN:VEVENT", f"UID:{cal}/{_text(uid)}", f"SUMMARY:{_text(title or '')}",
                  _date("DTSTART", start, start_tz, all_day)]
            if end is not None:
                ev.append(_date("DTEND", end, end_tz, all_day))
            if rid is not None:
                ev.append(_date("RECURRENCE-ID", rid, rid_tz, bool((flags or 0) & RECURRENCE_ID_ALL_DAY)))
            else:
                ev += rules.get((cal, uid), [])
            if status:
                ev.append(f"STATUS:{_text(status)}")
            if (cal, uid, rid) in free:
                ev.append("TRANSP:TRANSPARENT")
            out.append("\n".join(ev + ["END:VEVENT"]))
        except (OverflowError, ValueError, TypeError):
            continue                                 # one odd event never hides the others
    return "\n".join(out)


def _open_and_read(path, cals):
    con = sqlite3.connect("file:" + path.replace("%", "%25").replace("?", "%3f").replace("#", "%23") + "?mode=ro",
                          uri=True, timeout=1)
    try:
        con.text_factory = lambda b: b.decode("utf-8", "replace")
        return _events(con, cals)
    finally:
        con.close()


def _read(path, cals):
    try:
        return _open_and_read(path, cals)
    except sqlite3.Error:                            # locked: read a copy (the folder is only yours to open)
        with tempfile.TemporaryDirectory(prefix="orb-calendar-") as d:
            copy = os.path.join(d, "calendar.sqlite")
            shutil.copyfile(path, copy)
            for end in ("-wal", "-journal"):
                if os.path.exists(path + end):
                    shutil.copyfile(path + end, copy + end)
            con = sqlite3.connect(copy)              # settles what the copied -wal or -journal holds
            con.execute("SELECT count(*) FROM cal_events").fetchone()
            con.close()
            return _open_and_read(copy, cals)


def _looks(path):
    out = []
    for p in (path, path + "-wal"):
        try:
            s = os.stat(p)
            out.append((s.st_mtime_ns, s.st_size))
        except OSError:
            out.append(None)
    return out


def blobs():
    """The events of the calendars Thunderbird shows, as iCalendar text: [] when there are none."""
    try:
        prof = profile()
        cals = set(shown_calendars(prof)) if prof else set()
    except OSError:
        return []
    out = []
    for name in ("local.sqlite", "cache.sqlite") if cals else ():
        path = os.path.join(prof, "calendar-data", name)
        if not os.path.isfile(path):
            continue
        looks = (_looks(path), frozenset(cals))
        kept = _KEPT.get(path)
        if kept is None or kept[0] != looks:
            try:
                kept = _KEPT[path] = (looks, _read(path, cals))
            except (sqlite3.Error, OSError) as e:
                print(f"Thunderbird's {name} can't be read just now: {e}", file=sys.stderr)
        if kept and kept[1]:                         # (what was read last, when it can't be read now)
            out.append(kept[1])
    return out


def not_saved():
    """Names of the online calendars Thunderbird shows but keeps only in memory (Offline Support is off), so their
    events can't be read from here."""
    try:
        prof = profile()
        cals = shown_calendars(prof) if prof else {}
    except OSError:
        return []
    off = {i: c for i, c in cals.items() if c["type"] not in ("storage", "memory") and c.get("cache.enabled") is not True}
    text = "\n".join(blobs()) if off else ""          # (some kinds are always saved, whatever the setting says)
    return sorted(str(c.get("name") or "a calendar") for i, c in off.items() if f"\nUID:{i}/" not in text)


if __name__ == "__main__":
    p = profile()
    if not p:
        print("Thunderbird: no profile with calendars found")
    else:
        text = "\n".join(blobs())
        print(f"Thunderbird: {len(shown_calendars(p))} calendars shown, {text.count('BEGIN:VEVENT')} events"
              f" ({text.count('RRULE:')} repeating)")
        if not_saved():
            print(f"{len(not_saved())} can't be read: right-click each one in Thunderbird, choose Properties and tick "
                  "Offline Support")
    try:
        import dateutil                              # noqa: F401
    except ImportError:
        print("python-dateutil is missing: repeating events only show on their first day")
