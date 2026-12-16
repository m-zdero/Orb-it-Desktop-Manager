"""Alerts the inbox raises by itself, so it's the one place to look:
  - a disk almost full (/ and your home folder)
  - the CPU running hot for a minute or more
  - WinBoat's Windows stopping (its container was running, now it isn't)
  - Claude or Codex running low on plan usage (once at each step, e.g. 20% and 5% left)
  - something orbs status finds wrong (checked every few hours; only what's still wrong a
    minute later, so an orb that's just restarting doesn't count)
  - a calendar event coming up (a few minutes before it starts; this one gets through a focus
    session's hold)
  - a new version of Orb-it (checked once a day; see orbs/common/orbit_update.py), and an update that just
    happened or didn't work. Set to update by itself, it starts the update instead of asking
Each alert is one inbox item that goes away by itself when the problem does. No GTK here.

check() is called every 30 s or so and returns what changed:
  [("raise", key, app, summary, body), ("clear", key), ...]"""
import datetime
import importlib.util
import re
import json
from importlib.machinery import SourceFileLoader
import os
import subprocess
import threading
import time

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "inbox-orb",
                     "alerts.json")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
SYSTEM_STATS = os.path.join(C, "system-orb", "stats.py")
ORBS_CMD = os.path.join(C, "orbs", "orbs")


def _load_stats():
    """The system orb's own sensor readers (CPU temperature, disks, WinBoat), if it's there."""
    try:
        spec = importlib.util.spec_from_file_location("system_orb_stats", SYSTEM_STATS)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def _gb(n):
    return f"{n / 1e9:.1f} GB" if n < 100e9 else f"{n / 1e9:.0f} GB"


class Watch:
    def __init__(self, settings, stats=None, state_path=STATE):
        self.s = settings
        self.S = stats if stats is not None else _load_stats()
        self.path = state_path
        self.active = set()          # alert keys currently shown
        self.muted = set()           # dismissed by you: not shown again until the problem clears
        self.hot = 0                 # checks in a row above the limit
        self.wb_running = None       # WinBoat container: True / False / None (unknown)
        self.wb_prev = None
        self.wb_busy = False
        self.started = time.time()
        self.h_next, self.h_busy, self.h_result = self.started + 120, False, None
        self.cal_at, self.cal_busy, self.events = 0.0, False, []
        self.u_busy, self.u_tried = False, None
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.sent = d.get("usage_sent", {}) if isinstance(d, dict) else {}
            self.active = set(d.get("active", [])) if isinstance(d, dict) else set()
            self.muted = set(d.get("muted", [])) if isinstance(d, dict) else set()
        except (OSError, ValueError):
            self.sent = {}           # "claude/5 hours" -> [resets_at, lowest step already sent]

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w") as f:
                json.dump({"usage_sent": self.sent, "active": sorted(self.active), "muted": sorted(self.muted)}, f)
        except OSError:
            pass

    def mute(self, key):
        """You dismissed this alert: keep it away until the problem goes and comes back."""
        if key in self.active:
            self.muted.add(key)
            self._save()

    def _raise(self, out, key, app, summary, body=""):
        self.active.add(key)
        if key not in self.muted:
            out.append(("raise", key, app, summary, body))

    def _clear(self, out, key):
        self.muted.discard(key)
        if key in self.active:
            out.append(("clear", key))
            self.active.discard(key)

    # ------------------------------------------------------------------
    def check(self, usage=(), now=None):
        now = time.time() if now is None else now
        out = []
        if self.s.get("alerts", True):
            self._disks(out)
            self._temp(out)
            self._winboat(out)
            self._usage(out, usage, now)
            self._health(out, now)
            self.load_calendar(now)
            self._meetings(out, now)
        else:
            for k in list(self.active):
                self._clear(out, k)
        self._updates(out, now, show=self.s.get("alerts", True))
        self._save()
        return out

    def _disks(self, out):
        limit = float(self.s.get("disk_free_pct", 10))
        seen = set()
        for path, name in (("/", "System disk"), (os.path.expanduser("~"), "Home")):
            try:
                st = os.statvfs(path)
                dev = os.stat(path).st_dev
            except OSError:
                continue
            if dev in seen:
                continue
            seen.add(dev)
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            if not total:
                continue
            pct = 100 * free / total
            key = f"disk:{path}"
            if pct < limit:
                self._raise(out, key, "System orb", f"{name} almost full",
                            f"{_gb(free)} free ({pct:.0f}%) on {path}")
            elif pct > limit + 2:
                self._clear(out, key)

    def _temp(self, out):
        if not self.s.get("cpu_alert", True):
            self._clear(out, "cpu-hot")
            return
        limit = float(self.s.get("cpu_hot_c", 90))
        t = self.S.cpu_temp() if self.S and hasattr(self.S, "cpu_temp") else None
        if t is None:
            return
        self.hot = self.hot + 1 if t >= limit else 0
        if self.hot >= 2:
            self._raise(out, "cpu-hot", "System orb", "CPU running hot", f"{t:.0f} °C for a minute or more")
        elif t < limit - 10:
            self._clear(out, "cpu-hot")

    def _winboat(self, out):
        if not self.s.get("winboat_alerts", True) or not self.S or not hasattr(self.S, "WinBoat"):
            return
        # what the last background check found
        if self.wb_running is not None:
            if self.wb_prev is True and self.wb_running is False:
                self._raise(out, "winboat-stopped", "System orb", "WinBoat's Windows stopped",
                            "Its container isn't running any more")
            elif self.wb_running:
                self._clear(out, "winboat-stopped")
            self.wb_prev = self.wb_running
        if self.wb_busy:
            return
        self.wb_busy = True

        def work():
            try:
                wb = self.S.WinBoat()
                if not wb.runtime:
                    self.wb_running = None
                    return
                r = subprocess.run([wb.runtime, "inspect", "-f", "{{.State.Running}}", wb.name],
                                   capture_output=True, text=True, timeout=8)
                self.wb_running = (r.stdout.strip() == "true") if r.returncode == 0 else \
                    (False if "no such" in (r.stderr or "").lower() else None)
            except Exception:
                self.wb_running = None
            finally:
                self.wb_busy = False
        threading.Thread(target=work, daemon=True).start()

    def _steps(self, aid):
        """The usage-left steps to warn at, the agent's own (agent_settings) or the shared ones."""
        own = self.s.get("agent_settings") or {}
        own = own.get(aid) if isinstance(own, dict) and aid else None
        vals = own.get("usage_warn_pct") if isinstance(own, dict) and isinstance(own.get("usage_warn_pct"), list) \
            else self.s.get("usage_warn_pct", [20, 5])
        try:
            return sorted((float(x) for x in vals), reverse=True)
        except (TypeError, ValueError):
            return [20.0, 5.0]

    def _usage(self, out, usage, now):
        for u in usage or ():
            steps = self._steps(u.get("id"))
            if not steps:
                for w in u.get("windows", []):
                    self._clear(out, f"usage:{u['agent']}/{w['name']}")
                continue
            for w in u.get("windows", []):
                k = f"{u['agent']}/{w['name']}"
                key = f"usage:{k}"
                left, resets = float(w["left"]), w.get("resets") or 0
                sent = self.sent.get(k)
                if sent and resets and sent[0] and abs(float(sent[0]) - float(resets)) > 60:
                    sent = None                          # a new window: start over
                if left > steps[0] + 2:
                    self._clear(out, key)
                    self.sent.pop(k, None)
                    continue
                step = min((s for s in steps if left <= s), default=None)
                if step is None or (sent and float(sent[1]) <= step):
                    continue
                self.sent[k] = [resets, step]
                window = {"5 hours": "5-hour", "week": "weekly"}.get(w["name"], w["name"])
                when = ""
                if resets:
                    lt = time.localtime(resets)
                    same_day = time.localtime(now)[:3] == lt[:3]
                    when = time.strftime("%-I:%M %p" if same_day else "%a %-I:%M %p", lt)
                self._raise(out, key, u["agent"], f"{left:.0f}% of the {window} limit left",
                            f"Refreshes {when}" if when else "")

    # ------------------------------------------------------------------ orbs status
    def _health(self, out, now):
        hours = float(self.s.get("health_hours", 6))
        if hours <= 0:
            for k in [k for k in self.active if k.startswith("health:")]:
                self._clear(out, k)
            return
        if self.h_result is not None:
            fails, self.h_result = self.h_result, None
            if len(fails) > 3:                            # many at once: one alert, not a flood
                fails = [(f"orbs status: {len(fails)} problems", "see orbs status")]
            keys = set()
            for what, note in fails:
                k = f"health:{what}"
                keys.add(k)
                self._raise(out, k, "Orbs", what, f"{note} · orbs doctor may fix it" if note else "orbs doctor may fix it")
            for k in [k for k in self.active if k.startswith("health:") and k not in keys]:
                self._clear(out, k)
        if now < self.h_next or self.h_busy:
            return
        self.h_busy, self.h_next = True, now + hours * 3600

        def work():
            try:
                first = self._health_rows()
                if first:                                   # still wrong a minute later?
                    time.sleep(60)
                    again = dict(self._health_rows())
                    first = [(w, again[w]) for w, _n in first if w in again]
                self.h_result = first
            except Exception:
                self.h_result = None
            finally:
                self.h_busy = False
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _health_rows():
        """[(what, note)] for what orbs status marks wrong (and a backup older than a week)."""
        if not os.path.isfile(ORBS_CMD):
            return []
        loader = SourceFileLoader("orbs_cmd", ORBS_CMD)
        spec = importlib.util.spec_from_loader("orbs_cmd", loader)
        O = importlib.util.module_from_spec(spec)
        loader.exec_module(O)
        rep = O.Report()
        acc = O.accel()
        O.check_common(rep)
        for o in O.ORBS:
            O.check_orb(o, acc, rep)
        O.check_shortcut(O.CLOSE_ALL[1], os.path.join(O.C, O.CLOSE_ALL[2]), O.CLOSE_ALL[3], acc, rep,
                         default_id="orbs-close-all.desktop", name="Close All Orbs")
        O.check_inbox_links(rep)
        O.check_backups(rep)
        if hasattr(O, "check_github"):
            O.check_github(rep)
        return [(what, note) for ok, what, note in rep.rows
                if ok is False or (ok is None and what == "last full backup" and "ago" in note)
                or (ok is None and what.endswith(": froze"))]

    # ------------------------------------------------------------------ Orb-it updates
    def _updates(self, out, now, show=True):
        try:
            import orbit_update as U                    # shared: /customizations/orbs/common
        except Exception:
            return
        if U.is_source():                                # where updates are published from
            for k in [k for k in self.active if k.startswith("update:")]:
                self._clear(out, k)
            return
        st, auto = U.state(), U.mode() == "auto"
        latest, done, failed = st.get("latest") or {}, st.get("done") or {}, st.get("failed") or {}
        avail = latest.get("state") == "available" and latest.get("commit") != st.get("commit") and \
            float(latest.get("checked") or 0) >= float(done.get("at") or 0)   # (a check from before the update: stale)
        keys = set()
        if show and avail and not auto:
            first = ((latest.get("news") or [["", ""]])[0][1] or "")[:110]
            keys.add("update:available")
            self._raise(out, "update:available", "Orb-it", f"Orb-it {latest.get('version', '')} is out".strip(),
                        first or "What's new is on Orb-it's Updates card")
        # "Updated to": only for an update that installed itself (Automatically); one you ran, you saw happen
        if show and done and done.get("by") == "auto" and now - float(done.get("at") or 0) < 86400:
            k = f"update:done:{done.get('version')}"
            keys.add(k)
            body = ((done.get("news") or [["", ""]])[0][1] or "")[:110]
            if done.get("kept"):
                body = f"{len(done['kept'])} of your changed files kept: the new ones are beside them (.update-new)"
            self._raise(out, k, "Orb-it", f"Updated to {done.get('version', '')}".strip(), body)
        if show and failed and now - float(failed.get("at") or 0) < 86400 and failed.get("at", 0) > done.get("at", 0):
            keys.add("update:failed")
            self._raise(out, "update:failed", "Orb-it", "Orb-it's update didn't install",
                        f"{failed.get('error', '')[:110]} · orbs update tries again")
        for k in [k for k in self.active if k.startswith("update:") and k not in keys]:
            self._clear(out, k)

        # ask GitHub once a day (not in the first minutes after login); set to automatic: start the update
        if self.u_busy or now - self.started < 300:
            return
        due = now - float(st.get("last_check") or 0) >= U.DAY
        if not due and not (auto and avail and latest.get("commit") != self.u_tried):
            return
        self.u_busy = True

        def work():
            try:
                r = U.check(force=due)
                if U.mode() == "auto" and r.get("state") == "available" and r.get("commit") != self.u_tried:
                    self.u_tried = r.get("commit")
                    subprocess.Popen(["setsid", "-f", ORBS_CMD, "update", "--yes", "--quiet"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            finally:
                self.u_busy = False
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ calendar
    def load_calendar(self, now):
        """Today's timed events (start, end, title) into self.events, refreshed every 5 minutes
        in the background. Used for the heads-ups and to tidy calendar reminders."""
        if now - self.cal_at > 300 and not self.cal_busy:
            self.cal_busy, self.cal_at = True, now

            def work():
                try:
                    import calendar_source as CAL                # shared: /customizations/orbs/common
                    self.events = CAL.busy_today()
                except Exception:
                    pass
                finally:
                    self.cal_busy = False
            threading.Thread(target=work, daemon=True).start()

    def ended_event(self, title, since, now=None):
        """True when today's event called `title` that a reminder sent at `since` is about has
        ended. None when no event of that name is found (so the reminder is left alone)."""
        now = time.time() if now is None else now
        title = (title or "").strip().lower()
        about = sorted((e for e in self.events if e[2].strip().lower() == title and e[1].timestamp() > since),
                       key=lambda e: e[0])
        if not about:
            return None
        return about[0][1].timestamp() <= now

    def missed_reminder(self, title, body, at):
        """True for a calendar reminder about an event already behind you when it arrived: one that says its event
        started on an earlier day (the reminder app sends the ones you missed again when you log in), or one about
        today's event that had already ended."""
        day = _started_on(body)
        if day is not None and day < datetime.date.fromtimestamp(at):
            return True
        title = (title or "").strip().lower()
        about = [e for e in self.events if e[2].strip().lower() == title]
        return bool(about) and all(e[1].timestamp() <= at for e in about)

    def _meetings(self, out, now):
        lead = float(self.s.get("meeting_heads_up_min", 5))
        if lead <= 0:
            for k in [k for k in self.active if k.startswith("meeting:")]:
                self._clear(out, k)
            return
        keys = set()
        for start, end, name in list(self.events):
            st, en = start.timestamp(), end.timestamp()
            if st - lead * 60 <= now <= st + 600 and en > now:
                k = f"meeting:{int(st)}:{name}"
                keys.add(k)
                mins = round((st - now) / 60)
                when = f"{_hm(start)} – {_hm(end)}"
                self._raise(out, k, "Calendar", name, when + (f" · in {mins} min" if mins > 0 else " · now"))
        for k in [k for k in self.active if k.startswith("meeting:") and k not in keys]:
            self._clear(out, k)


def _hm(t):
    return t.strftime("%-I:%M %p")


_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_ON = re.compile(r"\bon\s+(.+?)(?:\s+at\b|$)", re.I)


def _started_on(body):
    """The day a reminder says its event started on ("Event started on 2026-12-09 at 3:30 p.m."), or None."""
    body = body or ""
    if "start" not in body.lower():
        return None
    m = _ISO.search(body)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _ON.search(body)
    if m:
        text = m.group(1).strip().rstrip(".,")
        for fmt in ("%A, %B %d, %Y", "%B %d, %Y", "%A %d %B %Y", "%d %B %Y", "%a, %b %d, %Y", "%b %d, %Y"):
            try:
                return datetime.datetime.strptime(text, fmt).date()
            except ValueError:
                pass
    return None
