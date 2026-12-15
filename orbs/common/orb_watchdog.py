"""If an orb's main loop stops responding (it can't open, its shortcut does nothing), write down
where it's stuck and restart it, instead of staying frozen until someone notices.

start("time-orb") once, before Gtk.main(). A tick from the main loop every 5 s; a small thread
checks for it. No tick for `limit` seconds: the stack of every thread is appended to
~/.local/state/orbs/<name>-frozen.log, then the orb restarts itself in place (same command, same
pid, so its pid file and shortcut keep working). The log is what to look at to fix the cause;
`orbs status` mentions it. Time asleep (suspend) doesn't count, nor the first WAKE_GRACE seconds after
waking, while the screen and Hyprland come back and nothing can draw yet.

Shorter stalls don't restart anything, but are written down too, in <name>-slow.log: a start-up
that takes more than 3 s, and any moment the orb stops responding for more than 3 s. That log
says exactly which line it was busy on, so a stutter can be fixed instead of guessed at."""
import faulthandler
import os
import sys
import threading
import time

from gi.repository import GLib

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "orbs")


def log_path(name):
    return os.path.join(STATE, f"{name}-frozen.log")


def slow_path(name):
    return os.path.join(STATE, f"{name}-slow.log")


SLOW = 3          # seconds without a response before it's written down
WAKE_GRACE = 30   # seconds after the computer wakes up that don't count


def _asleep_so_far():
    """Seconds the computer has spent asleep since it started: the boot clock runs through sleep, the
    monotonic clock doesn't."""
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
    except (AttributeError, OSError):
        return 0.0
_slow = {}


def _slow_file(name):
    """The orb's slow log, opened for appending (started over once it passes 200 kB)."""
    if name not in _slow:
        os.makedirs(STATE, exist_ok=True)
        p = slow_path(name)
        if os.path.exists(p) and os.path.getsize(p) > 200_000:
            os.replace(p, p + ".old")
        _slow[name] = open(p, "a")
    return _slow[name]


def _guess_name():
    base = os.path.basename(sys.argv[0] if sys.argv else "")
    return base[:-3] if base.endswith(".py") else (base or "orb")


# Watch the start-up from the moment this is imported (orbs import it near the top): if the
# window isn't up and responding within a few seconds, write down where it was busy. The trace
# goes to a scratch file of this run; the slow log is only touched if there really was a stall.
def _scratch(name, pid):
    return os.path.join(STATE, f".{name}-starting.{pid}")


def _alive(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"     # a finished one not yet tidied
    except (OSError, IndexError):
        return False


def _file_startup(name, path, when):
    """Move a start-up trace into the slow log (nothing if it's empty: the start was quick)."""
    try:
        text = open(path, errors="replace").read()
        os.remove(path)
    except OSError:
        return
    if text.strip():
        f = _slow_file(name)
        f.write(f"--- {when}: still starting after {SLOW} s. Where it was:\n{text}\n")
        f.flush()


def _startup_watch():
    name = _guess_name()
    os.makedirs(STATE, exist_ok=True)
    for entry in os.listdir(STATE):                 # left by earlier runs that ended early
        if entry.startswith(f".{name}-starting."):
            pid = entry.rsplit(".", 1)[1]
            if pid.isdigit() and int(pid) != os.getpid() and not _alive(int(pid)):
                full = os.path.join(STATE, entry)
                when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(full)))
                _file_startup(name, full, when)
    path = _scratch(name, os.getpid())
    f = open(path, "w")
    faulthandler.dump_traceback_later(SLOW, repeat=False, file=f)
    return name, path, f, time.strftime("%Y-%m-%d %H:%M:%S")


try:
    _start = _startup_watch()
except OSError:
    _start = None


def _drop_startup_note():
    """The main loop is running: stop the start-up timer, and file its trace if it fired."""
    faulthandler.cancel_dump_traceback_later()
    if _start is not None:
        name, path, f, when = _start
        try:
            f.close()
        except OSError:
            pass
        _file_startup(name, path, when)


def start(name, limit=None):
    if limit is None:                  # Universe-all's "Restart an orb frozen for"
        try:
            import theme
            limit = theme.WATCHDOG_S
        except ImportError:
            limit = 60
    beat = [time.monotonic()]
    first = [True]

    def tick():
        beat[0] = time.monotonic()
        if first[0]:
            first[0] = False
            _drop_startup_note()
        return True
    GLib.timeout_add(1000, tick)

    def note_slow(stuck):
        try:
            f = _slow_file(name)
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}: not responding for {stuck:.0f} s. "
                    f"Where it was:\n")
            f.flush()
            faulthandler.dump_traceback(file=f, all_threads=True)
            f.write("\n")
            f.flush()
        except OSError:
            pass

    def watch():
        noted = None
        slept = _asleep_so_far()
        woke = None                          # (monotonic time it last woke up)
        while True:
            time.sleep(1)
            now = time.monotonic()
            s2 = _asleep_so_far()
            if s2 - slept > 1:               # it was asleep since the last look: just woke up
                woke = now
            slept = s2
            if woke is not None and now - woke < WAKE_GRACE:
                noted = None
                continue
            since = max(beat[0], woke + WAKE_GRACE) if woke is not None else beat[0]
            stuck = now - since
            if stuck < SLOW + 1:
                noted = None
                continue
            if noted is None:
                noted = beat[0]
                note_slow(stuck)
            if stuck < limit:
                continue
            try:
                os.makedirs(STATE, exist_ok=True)
                with open(log_path(name), "a") as f:
                    f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}: {name} stopped responding "
                            f"for {stuck:.0f} s; restarting it. Where each thread was:\n")
                    f.flush()
                    faulthandler.dump_traceback(file=f, all_threads=True)
                    f.write("\n")
            except OSError:
                pass
            try:
                os.execv(sys.executable, [sys.executable] + sys.argv)
            except OSError:
                os._exit(1)                    # its autostart/start script brings it back
    threading.Thread(target=watch, name="orb-watchdog", daemon=True).start()
