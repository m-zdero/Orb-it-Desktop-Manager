"""The focus orb itself: phases, counting and saving. No GTK here, so it can be tested alone.

Times are wall-clock (time.time()), so a timer keeps going while the program restarts and
finishes correctly after the computer sleeps through the end of a session."""
import datetime
import json
import os
import time

FOCUS, SHORT, LONG = "focus", "short", "long"
IDLE, RUNNING, PAUSED, DONE = "idle", "running", "paused", "done"
NAMES = {FOCUS: "Focus", SHORT: "Short break", LONG: "Long break"}

DEFAULTS = {
    "focus_min": 25, "short_min": 5, "long_min": 15,
    "long_every": 4,            # a long break after every 4th focus session
    "dnd": True,                # Do Not Disturb while a focus session runs
    "chime": True,              # play a sound when time is up
    "flash": True,              # pulse the orb when time is up (False: a steady ring)
    "calendar": True,           # plan the day around your Merkuro calendar and start blocks on time
    "work_start": "09:00", "work_end": "17:00",   # the hours the plan fills
    "buffer_min": 5,            # a focus session ends this long before an event
    "min_focus": 10,            # don't plan a focus session shorter than this
}
LIMITS = {"focus_min": (5, 120), "short_min": (1, 30), "long_min": (5, 60), "long_every": (2, 8),
          "buffer_min": (0, 30), "min_focus": (5, 60)}

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "focus-orb", "settings.json")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "focus-orb", "state.json")


def _today(now):
    return datetime.date.fromtimestamp(now).isoformat()


def _write_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def _read_json(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


class Settings(dict):
    def __init__(self, path=CONFIG):
        super().__init__(DEFAULTS)
        self.path = path
        for k, v in _read_json(path).items():
            if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                self[k] = v
        for k, (lo, hi) in LIMITS.items():
            self[k] = max(lo, min(hi, int(self[k])))

    def bump(self, key, delta):
        lo, hi = LIMITS[key]
        self[key] = max(lo, min(hi, self[key] + delta))
        self.save()

    def set(self, key, value):
        self[key] = value
        self.save()

    def save(self):
        _write_json(self.path, dict(self))

    def minutes(self, phase):
        return self[{FOCUS: "focus_min", SHORT: "short_min", LONG: "long_min"}[phase]]


class Timer:
    """phase: focus / short / long.  status:
         idle     ready to start `phase`, nothing counting
         running  counting down to end_at
         paused   stopped with `left` seconds to go
         done     `phase` just finished; `next_phase` is what comes next. `acked` turns
                  True once you've seen it (the orb stops flashing)."""

    def __init__(self, settings, path=STATE, now=None):
        self.s = settings
        self.path = path
        now = time.time() if now is None else now
        self.phase, self.status = FOCUS, IDLE
        self.end_at = 0.0
        self.left = 0.0
        self.total = self.s.minutes(FOCUS) * 60
        self.next_phase = FOCUS
        self.acked = True
        self.cycle = 0                    # focus sessions finished since the last long break
        self.day, self.sessions, self.focus_secs = _today(now), 0, 0
        self.done_at = 0.0
        self.skip_until = 0.0             # the calendar plan starts nothing before this
        self._load(now)

    # ---------------- saving
    def _load(self, now):
        d = _read_json(self.path)
        if not d:
            return
        try:
            if d.get("phase") in NAMES and d.get("status") in (IDLE, RUNNING, PAUSED, DONE):
                self.phase, self.status = d["phase"], d["status"]
                self.end_at, self.left = float(d.get("end_at", 0)), float(d.get("left", 0))
                self.total = float(d.get("total", self.s.minutes(self.phase) * 60))
                self.next_phase = d.get("next_phase", FOCUS) if d.get("next_phase") in NAMES else FOCUS
                self.acked = bool(d.get("acked", True))
                self.done_at = float(d.get("done_at", 0))
            self.cycle = int(d.get("cycle", 0))
            self.skip_until = float(d.get("skip_until", 0))
            if d.get("day") == _today(now):
                self.sessions, self.focus_secs = int(d.get("sessions", 0)), int(d.get("focus_secs", 0))
        except (TypeError, ValueError):
            self.phase, self.status = FOCUS, IDLE
        if self.status == IDLE:
            self.total = self.s.minutes(self.phase) * 60

    def save(self):
        _write_json(self.path, {
            "phase": self.phase, "status": self.status, "end_at": self.end_at, "left": self.left,
            "total": self.total, "next_phase": self.next_phase, "acked": self.acked, "done_at": self.done_at,
            "cycle": self.cycle, "skip_until": self.skip_until, "day": self.day, "sessions": self.sessions, "focus_secs": self.focus_secs,
        })

    # ---------------- reading
    def remaining(self, now=None):
        now = time.time() if now is None else now
        if self.status == RUNNING:
            return max(0.0, self.end_at - now)
        if self.status == PAUSED:
            return self.left
        if self.status == DONE:
            return 0.0
        return float(self.s.minutes(self.phase) * 60)

    def fraction_left(self, now=None):
        if self.status == IDLE:
            return 1.0
        total = self.total or 1
        return max(0.0, min(1.0, self.remaining(now) / total))

    def alerting(self):
        """Wants your attention: time's up, or the plan just started a session by itself."""
        return not self.acked

    def upcoming(self):
        """The phase the primary button would start."""
        return self.next_phase if self.status == DONE else self.phase

    def position_in_cycle(self):
        """1-based number of the focus session you're on, have just finished, or are resting after."""
        if self.phase == FOCUS and self.status != DONE:
            n = self.cycle + 1
        else:
            n = self.cycle or self.s["long_every"]
        return max(1, min(self.s["long_every"], n))

    def stats(self, now=None):
        self._roll_day(time.time() if now is None else now)
        return self.sessions, self.focus_secs

    # ---------------- actions
    def _roll_day(self, now):
        d = _today(now)
        if d != self.day:
            self.day, self.sessions, self.focus_secs = d, 0, 0

    def _start(self, phase, now, length=None, attention=False):
        self.phase, self.status = phase, RUNNING
        self.total = float(length) if length else self.s.minutes(phase) * 60
        self.end_at = now + self.total
        self.acked = not attention
        self.save()

    def start(self, phase, length=None, attention=False, now=None):
        """Start `phase` now (used by the calendar plan), optionally shorter than usual."""
        self._start(phase, time.time() if now is None else now, length, attention)

    def fit(self, limit, now=None):
        """Make the session in progress end by `limit` (a timestamp), if it would run past it."""
        now = time.time() if now is None else now
        if self.status == RUNNING and self.end_at > limit:
            new_end = max(now, limit)
            self.total = max(60.0, self.total - (self.end_at - new_end))
            self.end_at = new_end
            self.save()
            return True
        if self.status == PAUSED and now + self.left > limit:
            cut = self.left - max(0.0, limit - now)
            self.left -= cut
            self.total = max(60.0, self.total - cut)
            self.save()
            return True
        return False

    def primary(self, now=None):
        """The big button: start / pause / resume / start what comes next."""
        now = time.time() if now is None else now
        if self.status == RUNNING:
            self.left = max(0.0, self.end_at - now)
            self.status = PAUSED
        elif self.status == PAUSED:
            self.status = RUNNING
            self.end_at = now + self.left
        elif self.status == DONE:
            self._start(self.next_phase, now)
            return
        else:
            self._start(self.phase, now)
            return
        self.save()

    def skip(self, now=None):
        """Leave the current phase without finishing it (no credit) and get the next one ready."""
        now = time.time() if now is None else now
        if self.status == DONE:
            nxt = self.next_phase
        elif self.phase == FOCUS:
            nxt = LONG if (self.cycle + 1) % self.s["long_every"] == 0 else SHORT
        else:
            nxt = FOCUS
            if self.phase == LONG:
                self.cycle = 0
        self.phase, self.status, self.acked = nxt, IDLE, True
        self.total = self.s.minutes(nxt) * 60
        self.save()

    def reset(self, now=None):
        """Back to a fresh focus session, start of the cycle."""
        self.phase, self.status, self.acked = FOCUS, IDLE, True
        self.cycle = 0
        self.total = self.s.minutes(FOCUS) * 60
        self.save()

    def ack(self):
        if not self.acked:
            self.acked = True
            self.save()

    def settings_changed(self):
        if self.status == IDLE:
            self.total = self.s.minutes(self.phase) * 60
            self.save()

    def tick(self, now=None):
        """Call often. Returns the phase that just finished, or None."""
        now = time.time() if now is None else now
        self._roll_day(now)
        if self.status != RUNNING or now < self.end_at:
            return None
        finished = self.phase
        self.done_at = self.end_at
        if finished == FOCUS:
            self._roll_day(self.end_at)
            self.sessions += 1
            self.focus_secs += int(self.total)
            self.cycle += 1
            self.next_phase = LONG if self.cycle % self.s["long_every"] == 0 else SHORT
        else:
            if finished == LONG:
                self.cycle = 0
            self.next_phase = FOCUS
        self.status, self.acked = DONE, False
        self.save()
        return finished
