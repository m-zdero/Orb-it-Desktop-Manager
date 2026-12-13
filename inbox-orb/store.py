"""What the inbox holds: desktop notifications it has collected, and the agents' sessions.
No GTK here, so it can be tested alone."""
import json
import os
import re
import time

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "inbox-orb")
AGENTS_DIR = os.path.join(STATE, "agents")
ITEMS_FILE = os.path.join(STATE, "items.json")
ANSWERS = os.path.join(STATE, "answers")         # your answers to permission requests (agent-event reads them)
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "inbox-orb", "settings.json")

DEFAULTS = {
    "hold_during_focus": True,      # while a focus session runs, only approvals pulse
    "ignore_apps": [],              # app names whose notifications aren't collected
    "keep": 50,                     # most notifications kept
    "flash": True,                  # pulse (False: steady rings)
    "stale_hours": 12,              # agent sessions not heard from for this long are hidden
    "note_hours": 24,               # notifications older than this are tidied away
    "alerts": True,                 # the inbox's own alerts (alerts.py):
    "disk_free_pct": 10,            #   a disk with less free than this (%)
    "cpu_alert": True,              #   CPU overheating (its own switch)
    "cpu_hot_c": 90,                #   the CPU at or above this (°C) for a minute
    "winboat_alerts": True,         #   WinBoat's Windows stopping
    "usage_warn_pct": [20, 5],      #   Claude / Codex plan usage left (%), once at each step
    "agents": ["claude", "codex"],  # the agents linked to the inbox (Orb-it's Add agent / Unlink)
    "accounts": {},                 #   other accounts of them, e.g. "claude:work": {"label", "home"}
    "health_hours": 6,              #   orbs status, this often: alert on what's wrong (0: off)
    "meeting_heads_up_min": 5,      #   calendar events, this long before they start (0: off)
    "chime": True,                  # a sound when an agent needs you or a meeting is near
    "chime_all": False,             #   ... and for every new item
    "approve_from_inbox": True,     # answer Claude's / Codex's permission requests here
    "approval_wait": 60,            #   how long they wait for that answer before asking in the terminal (s)
    "question_wait": 120,           #   the same for their questions (s)
    "gemini_ask_commands": False,   # ask in the inbox before Antigravity runs a command
    "agent_settings": {},           # each agent's own values of the above and stale_hours, by agent id (Orb-it)
}
AGENT_NAMES = {"claude": "Claude", "codex": "Codex", "gemini": "Gemini", "opencode": "OpenCode"}


def agent_name(aid, settings):
    """"Claude", or "Claude · Work" for another account of it (Orb-it's Add agent names it)."""
    kind = (aid or "agent").split(":", 1)[0]
    name = AGENT_NAMES.get(kind, kind.title())
    acc = (settings.get("accounts") or {}).get(aid) or {}
    return f"{name} · {acc['label']}" if ":" in (aid or "") and acc.get("label") else name


def _read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


class Settings(dict):
    def __init__(self, path=CONFIG):
        super().__init__(DEFAULTS)
        self.path = path
        d = _read_json(path, {})
        if isinstance(d, dict):
            for k, v in d.items():
                if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                    self[k] = v

    def set(self, key, value):
        self[key] = value
        _write_json(self.path, dict(self))


class Items:
    """Collected notifications, newest first: {"id", "app", "summary", "body", "time", "seen", "kind"}.
    kind: "note" (a desktop notification) or "agent" (an agent finished or wants input)."""

    def __init__(self, settings, path=ITEMS_FILE):
        self.s, self.path = settings, path
        d = _read_json(path, [])
        self.items = d if isinstance(d, list) else []
        self._next = max([i.get("id", 0) for i in self.items] + [0]) + 1

    def save(self):
        _write_json(self.path, self.items[: self.s["keep"]])

    def add(self, app, summary, body="", kind="note", replaces_key=None, now=None, nid=None):
        if app in self.s["ignore_apps"]:
            return None
        item = {"id": self._next, "app": app or "", "summary": summary or "", "body": body or "",
                "time": time.time() if now is None else now, "seen": False, "kind": kind}
        if replaces_key:
            item["key"] = replaces_key
            self.items = [i for i in self.items if i.get("key") != replaces_key]
        if nid:
            item["nid"] = nid
            self.items = [i for i in self.items if i.get("nid") != nid]
        self._next += 1
        self.items.insert(0, item)
        del self.items[self.s["keep"]:]
        self.save()
        return item

    def remove(self, item_id):
        self.items = [i for i in self.items if i.get("id") != item_id]
        self.save()

    def remove_where(self, pred):
        before = len(self.items)
        self.items = [i for i in self.items if not pred(i)]
        if len(self.items) != before:
            self.save()
            return True
        return False

    def set_field(self, item_id, key, value):
        for i in self.items:
            if i.get("id") == item_id:
                i[key] = value
                self.save()
                return

    def prune(self, now=None):
        """Tidy away notifications older than note_hours."""
        now = time.time() if now is None else now
        limit = self.s["note_hours"] * 3600
        return self.remove_where(lambda i: now - float(i.get("time", now)) > limit)

    def clear(self):
        self.items = []
        self.save()

    def mark_seen(self):
        changed = False
        for i in self.items:
            if not i.get("seen"):
                i["seen"] = True
                changed = True
        if changed:
            self.save()

    def unseen(self, before=None):
        """Unseen items (that arrived before `before`, if given)."""
        return [i for i in self.items if not i.get("seen") and (before is None or i["time"] <= before)]


TAG_RE = re.compile(r"<[^>]+>")
CODE_FENCE_RE = re.compile(r"```[\w+-]*")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
SPECIAL = {"task-notification": "Handling a background task's result",
           "system-reminder": "Following up", "command-name": "Running a command"}


def clean(text, n=160):
    """Readable one-line text: markup tags taken out; text the agent sends itself (wrapped in
    e.g. <task-notification>) replaced by a short description."""
    text = str(text or "").strip()
    m = re.match(r"<([a-zA-Z][\w-]*)", text)
    if m and m.group(1) in SPECIAL:
        return SPECIAL[m.group(1)]
    text = TAG_RE.sub(" ", text)
    text = CODE_FENCE_RE.sub(" ", text).replace("`", "")       # markdown code: keep the text, drop the marks
    text = BOLD_RE.sub(r"\1", text)
    text = " ".join(text.split())
    return text[:n - 1] + "…" if len(text) > n else text


def pid_alive(pid):
    try:
        return pid > 0 and os.path.exists(f"/proc/{int(pid)}")
    except (TypeError, ValueError):
        return False


def load_agents(settings, path=AGENTS_DIR, now=None, check_pid=True):
    """The agents' sessions, most recently active first. Sessions whose process has exited or
    that haven't been heard from in a long time are left out (and their files tidied up)."""
    now = time.time() if now is None else now
    out = []
    try:
        names = os.listdir(path)
    except OSError:
        return out
    for fn in names:
        if not fn.endswith(".json"):
            continue
        full = os.path.join(path, fn)
        st = _read_json(full, None)
        if not isinstance(st, dict):
            continue
        if st.get("agent") not in settings["agents"]:      # unlinked: it isn't shown at all
            try:
                os.remove(full)
            except OSError:
                pass
            continue
        dead = check_pid and st.get("pid") and not pid_alive(st["pid"])
        own = (settings.get("agent_settings") or {}).get(st.get("agent"))     # its own, else the shared one
        hours = own.get("stale_hours") if isinstance(own, dict) and isinstance(own.get("stale_hours"), (int, float)) \
            else settings["stale_hours"]
        stale = now - float(st.get("updated", 0)) > float(hours) * 3600
        if dead or stale:
            try:
                os.remove(full)
            except OSError:
                pass
            continue
        st["key"] = fn[:-5]
        st["task"] = clean(st.get("task"), 140)
        st["detail"] = clean(st.get("detail"), 200)
        st["name"] = agent_name(st.get("agent"), settings)
        st["project"] = os.path.basename(str(st.get("cwd") or "").rstrip("/")) or ""
        out.append(st)
    out.sort(key=lambda s: -float(s.get("updated", 0)))
    return out


def transitions(before, after):
    """What changed between two agent snapshots ({key: session}): [(session, old_state, new_state)]."""
    out = []
    for key, s in after.items():
        old = before.get(key, {}).get("state") if key in before else None
        if old != s.get("state") or (key in before and before[key].get("since") != s.get("since")):
            out.append((s, old, s.get("state")))
    return out


def answer(ask_id, behavior, answers=None):
    """Answer a pending request: "allow", "deny", "terminal" (ask there instead), or "answer"
    with answers {question: chosen label(s)} for a question."""
    d = {"behavior": behavior, "time": time.time()}
    if answers is not None:
        d["answers"] = answers
    _write_json(os.path.join(ANSWERS, f"{ask_id}.json"), d)


def pending_ask(s, now=None):
    """The permission request this session is waiting on an answer for, or None."""
    now = time.time() if now is None else now
    a = s.get("ask")
    if isinstance(a, dict) and s.get("state") == a.get("state", "approval") and float(a.get("until", 0)) > now \
            and a.get("id") and _hook_alive(a.get("hook_pid")):
        return a
    return None


def _hook_alive(pid):
    """Is the hook still there to take the answer? (An agent can stop a hook early: an older
    session still has the old 5-second limit, for one.) Unknown pid: assume yes."""
    if not pid:
        return True
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            return b"agent-event" in f.read()
    except (OSError, ValueError):
        return False


def needs_you(s, now=None):
    """Waiting on you: a permission request, a question you can answer from the inbox, or one waiting in
    the agent's own terminal (Gemini's)."""
    return s.get("state") == "approval" or (s.get("state") == "input" and (
        pending_ask(s, now) is not None or bool(s.get("question_in_terminal"))))


def focus_dnd(now=None):
    """True while the focus orb holds Do Not Disturb (a focus session running, its "dnd" setting on)."""
    cfg = _read_json(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                                  "focus-orb", "settings.json"), {})
    return focus_hold(now) and (cfg.get("dnd", True) if isinstance(cfg, dict) else True)


def focus_hold(now=None):
    """True while the focus orb is running a focus session and its owner wants the inbox held."""
    st = _read_json(os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                                 "focus-orb", "state.json"), {})
    now = time.time() if now is None else now
    return (isinstance(st, dict) and st.get("phase") == "focus" and st.get("status") == "running"
            and float(st.get("end_at", 0)) > now)
