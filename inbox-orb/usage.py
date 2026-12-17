"""How much of each agent's plan usage is left, and when it refreshes. No GTK here.

- Claude Code: its status line gets the plan's limits (rate_limits.five_hour / seven_day, each
  with used_percentage and resets_at). claude-statusline-tap saves them here as it passes the
  status line on to your own status line command.
- Codex: every session file in ~/.codex/sessions records the limits with each token count
  (rate_limits.primary = the 5-hour window, .secondary = the weekly one)."""
import datetime
import glob
import json
import os
import shutil
import subprocess
import time

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "inbox-orb")
CLAUDE_FILE = os.path.join(STATE, "claude-usage.json")
CODEX_SESSIONS = os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "sessions")


def _epoch(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v) / (1000 if v > 1e12 else 1)
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _window(name, used, resets, now):
    """{"name", "left" (percent), "resets" (timestamp)} or None. A window whose reset time has
    passed is shown as full again, since the agent hasn't reported since."""
    if used is None:
        return None
    resets = _epoch(resets)
    left = max(0.0, min(100.0, 100.0 - float(used)))
    if resets is not None and resets <= now:
        left, resets = 100.0, None
    return {"name": name, "left": left, "resets": resets}


def claude(now=None, path=CLAUDE_FILE, name="Claude"):
    now = time.time() if now is None else now
    try:
        with open(path) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    rl = d.get("rate_limits") or {}
    out = [w for w in (
        _window("5 hours", (rl.get("five_hour") or {}).get("used_percentage"), (rl.get("five_hour") or {}).get("resets_at"), now),
        _window("week", (rl.get("seven_day") or {}).get("used_percentage"), (rl.get("seven_day") or {}).get("resets_at"), now),
    ) if w]
    return {"agent": name, "windows": out, "updated": d.get("saved", 0)} if out else None


def _tail_lines(path, max_bytes=400_000):
    if path.endswith(".zst"):
        if not shutil.which("zstd"):
            return []
        try:
            out = subprocess.run(["zstd", "-dcq", path], capture_output=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return []
        return out[-max_bytes:].decode("utf-8", "ignore").splitlines()
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []


_CODEX_ALL = {}                       # sessions folder → (when listed, every session file in it)
CODEX_RELIST_S = 600


def _codex_files(sessions, now):
    """Codex's session files, the most recently written first. A session is filed under the day it STARTED
    (YYYY/MM/DD), and one resumed days later keeps writing to that old file, so they are all looked at (the
    full list made every 10 minutes; today's and yesterday's folders every time, for a session just begun)."""
    at, every = _CODEX_ALL.get(sessions, (0.0, []))
    if now - at > CODEX_RELIST_S or now < at:
        every = glob.glob(os.path.join(sessions, "**", "rollout-*.jsonl*"), recursive=True)
        _CODEX_ALL[sessions] = (now, every)
    files = set(every)
    for back in range(2):
        d = datetime.date.fromtimestamp(now) - datetime.timedelta(days=back)
        files.update(glob.glob(os.path.join(sessions, f"{d:%Y}", f"{d:%m}", f"{d:%d}", "rollout-*.jsonl*")))

    def written(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0.0
    return sorted(files, key=written, reverse=True)


def codex(now=None, sessions=CODEX_SESSIONS, name="Codex"):
    now = time.time() if now is None else now
    files = _codex_files(sessions, now)
    for path in files[:5]:
        for line in reversed(_tail_lines(path)):
            if '"rate_limits"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            p = d.get("payload") if isinstance(d.get("payload"), dict) else d
            rl = p.get("rate_limits") or (p.get("info") or {}).get("rate_limits")
            if not isinstance(rl, dict):
                continue
            out = []
            for key in ("primary", "secondary"):
                w = rl.get(key) or {}
                if not isinstance(w, dict) or w.get("used_percent") is None:
                    continue
                mins = w.get("window_minutes") or (300 if key == "primary" else 10080)
                span = "5 hours" if mins <= 600 else ("week" if mins >= 7 * 1440 - 60 else f"{round(mins / 60)} hours")
                resets = w.get("resets_at")
                if resets is None and w.get("resets_in_seconds") is not None:
                    resets = os.path.getmtime(path) + float(w["resets_in_seconds"])
                win = _window(span, w.get("used_percent"), resets, now)
                if win:
                    out.append(win)
            if out:
                return {"agent": name, "windows": out, "updated": os.path.getmtime(path)}
    return None


GEMINI_EVERY = 300                    # agy usage asks Google's servers: at most this often (s)


def _gemini_windows(d, now):
    """Quota buckets from agy usage --json, wherever they sit in it: {bucket: {remaining_fraction or
    remaining_amount, reset_time, reset_in_seconds}} (the same shape its status line gets)."""
    found = []

    def walk(x, key=""):
        if isinstance(x, dict):
            frac = x.get("remaining_fraction")
            pct = x.get("remaining_percent", x.get("remainingPercentage"))
            if frac is not None or pct is not None:
                left = float(frac) * 100 if frac is not None else float(pct)
                resets = _epoch(x.get("reset_time") or x.get("resetTime"))
                if resets is None and x.get("reset_in_seconds") is not None:
                    resets = now + float(x["reset_in_seconds"])
                k = (x.get("label") or x.get("name") or key or "").lower()
                span = ("week" if "week" in k else "5 hours" if ("5h" in k or "five" in k or "hour" in k)
                        else "day" if ("day" in k or "daily" in k) else (k.replace("gemini-", "")[:12] or "quota"))
                if not x.get("disabled"):
                    found.append(_window(span, 100.0 - max(0.0, min(100.0, left)), resets, now))
                return
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
    walk(d)
    seen, out = set(), []
    for w in found:                    # one per window, the lowest left (the one that limits you)
        if w and (w["name"] not in seen):
            seen.add(w["name"])
            out.append(min((v for v in found if v and v["name"] == w["name"]), key=lambda v: v["left"]))
    return out


def gemini(now=None, env=None, name="Gemini", slug=""):
    """Antigravity's quota, from agy usage --json, refreshed in the background every GEMINI_EVERY seconds."""
    now = time.time() if now is None else now
    path = os.path.join(STATE, f"gemini-usage-{slug}.json" if slug else "gemini-usage.json")
    try:
        age = now - os.path.getmtime(path)
    except OSError:
        age = None
    if age is None or age > GEMINI_EVERY:
        agy = shutil.which("agy", path=os.pathsep.join([os.path.expanduser("~/.local/bin"), os.environ.get("PATH", "")]))
        if agy:
            os.makedirs(STATE, exist_ok=True)
            try:                               # touch first, so only one fetch runs at a time
                with open(path, "a"):
                    os.utime(path, None)
                e = dict(os.environ, **(env or {}))
                subprocess.Popen(["sh", "-c", f'"$0" usage --json > "$1.tmp" 2>/dev/null && mv "$1.tmp" "$1"',
                                  agy, path], env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError:
                pass
    try:
        with open(path) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    out = _gemini_windows(d, now)
    return {"agent": name, "windows": out, "updated": os.path.getmtime(path)} if out else None


def for_account(aid, accounts, display, now=None):
    """Plan usage for one linked agent id ("claude", "codex:work", …): None for agents without plans here."""
    kind = aid.split(":", 1)[0]
    home = (accounts.get(aid) or {}).get("home") if ":" in aid else None
    if kind == "claude":
        slug = "".join(c for c in aid.split(":", 1)[1] if c.isalnum() or c in "-_") if ":" in aid else ""
        return claude(now, os.path.join(STATE, f"claude-usage-{slug}.json") if slug else CLAUDE_FILE, display)
    if kind == "codex":
        return codex(now, os.path.join(home, "sessions") if home else CODEX_SESSIONS, display)
    if kind == "gemini":
        slug = "".join(c for c in aid.split(":", 1)[1] if c.isalnum() or c in "-_") if ":" in aid else ""
        env = {"HOME": home, "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "1"} if home else None
        return gemini(now, env, display, slug)
    return None


def when(ts, now=None):
    """'2:40 PM', 'tomorrow 9:15 AM' or 'Mon 9:15 AM'."""
    if ts is None:
        return ""
    now = time.time() if now is None else now
    t = datetime.datetime.fromtimestamp(ts)
    today = datetime.datetime.fromtimestamp(now).date()
    hm = t.strftime("%I:%M %p").lstrip("0")
    if t.date() == today:
        return hm
    if t.date() == today + datetime.timedelta(days=1):
        return f"tomorrow {hm}"
    if (t.date() - today).days < 7:
        return f"{t.strftime('%a')} {hm}"
    return t.strftime("%b %d")


def short_when(ts, now=None):
    """Short form for the agent card: '1:20 PM' today, else 'tomorrow', 'Sun' or 'Dec 14'."""
    if ts is None:
        return ""
    now = time.time() if now is None else now
    t = datetime.datetime.fromtimestamp(ts)
    today = datetime.datetime.fromtimestamp(now).date()
    if t.date() == today:
        return t.strftime("%I:%M %p").lstrip("0")
    if t.date() == today + datetime.timedelta(days=1):
        return "tomorrow"
    if (t.date() - today).days < 7:
        return t.strftime("%a")
    return t.strftime("%b %d")
