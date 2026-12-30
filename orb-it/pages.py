"""Orb-it's pages. Each function builds one page."""
import datetime
import time
import json
import math
import os
import subprocess

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import parts as P
import tray_names as TN                          # noqa: E402  (what tray icons are called)
import pkg_hint as PH                           # noqa: E402  (install commands for this computer)
from parts import card, row, label, button, dot

M = __import__("__main__")            # orb-it.py: the orbs module, the settings files, constants
O, C, THEME, INBOX, FOCUS = M.O, M.C, M.THEME, M.INBOX, M.FOCUS
TIME, SYSTEM, WORKSPACE = M.TIME, M.SYSTEM, M.WORKSPACE
HOOKS = os.path.join(C, "inbox-orb", "install_hooks.py")
AGENT_TYPES = {      # the agents the inbox has hooks for
    "claude": {"name": "Claude Code", "cmds": ["claude"], "trust": "", "answers": True,
               "home": "~/.claude", "multi": True,                         # another account: its own folder
               "link_args": ["--statusline"], "status": ["claude", "auth", "status"],
               "signins": [("Claude subscription", "Pro or Max: sign in with your browser",
                            "claude auth login --claudeai"),
                           ("Anthropic Console", "An API account, billed by use: sign in with your browser",
                            "claude auth login --console")]},
    "codex": {"name": "Codex", "cmds": ["codex"], "trust": " · trust with /hooks", "answers": True,
              "home": "~/.codex", "multi": True,
              "link_args": [], "status": ["codex", "login", "status"],
              "signins": [("ChatGPT account", "Sign in with your browser", "codex login"),
                          ("OpenAI API key", "Paste a key: it goes straight to Codex", None)]},
    "gemini": {"name": "Gemini", "cmds": ["agy", "gemini"], "trust": "", "answers": False, "link_args": [],
               "home": "~/.agy", "multi": True, "account_cmd": "agy",      # another account: Antigravity CLI
               "signins": [("Google account", "Antigravity CLI: sign in with your browser", "agy login", "agy"),
                           ("Gemini CLI", "Signs in inside Gemini CLI: it opens in a terminal, then type /auth",
                            "terminal:gemini", "gemini")]},
    "opencode": {"name": "OpenCode", "cmds": ["opencode"], "trust": "", "answers": False, "link_args": [],
                 "home": "~/.opencode", "multi": True,
                 "own_accounts": True,             # OpenCode keeps any number of provider accounts itself
                 "signins": [("Add a provider account", "OpenCode's own sign-in, right here: Anthropic, OpenAI, "
                              "GitHub Copilot, and more. Pick with the arrow buttons",
                              "opencode auth login", "opencode")]},
}
# each agent's own official installer: user-level, into ~/.local/bin, no password needed
INSTALLERS = {
    "claude": ("claude.ai", "curl -fsSL https://claude.ai/install.sh | bash"),
    "codex": ("chatgpt.com", "curl -fsSL https://chatgpt.com/codex/install.sh | sh"),
    "gemini": ("antigravity.google", "curl -fsSL https://antigravity.google/cli/install.sh | bash"),
    "opencode": ("opencode.ai", 'curl -fsSL https://opencode.ai/install | XDG_BIN_DIR="$HOME/.local/bin" bash'),
}
PROJECT_REPO = "m-zdero/Orb-it-Desktop-Manager"   # where "Request another agent" sends its request
REQUEST_TAGS = {"label": "request", "type": "Feature", "field": "Agent Support"}   # how each request is filed


def send_request(title, body, agent):
    """File the request as an issue with gh: its label and issue type, then the agent's name in the
    Agent Support field. (ok, link or what went wrong, notes about anything that didn't take)."""
    import json as _json
    payload = {"title": title, "body": body, "labels": [REQUEST_TAGS["label"]], "type": REQUEST_TAGS["type"]}
    cmd = ["gh", "api", "-X", "POST", f"repos/{PROJECT_REPO}/issues", "--input", "-"]
    ok, out = P.run(cmd, timeout=60, input=_json.dumps(payload))
    notes = []
    if not ok and "type" in out.lower():          # an issue type the repository doesn't have: file it without
        payload.pop("type")
        ok, out = P.run(cmd, timeout=60, input=_json.dumps(payload))
        notes.append("its type")
    if not ok:
        return False, (out.strip().splitlines() or ["no answer"])[-1][:120], notes
    try:
        issue = _json.loads(out)
    except ValueError:
        return True, "", notes
    if [lb.get("name") for lb in issue.get("labels") or []] != [REQUEST_TAGS["label"]]:
        notes.append("its label")
    if "type" in payload and not (issue.get("type") or {}).get("name"):
        notes.append("its type")
    query = ("mutation($id: ID!, $v: String!) { updateIssue(input: {id: $id, issueFieldUpdates: "
             f'[{{fieldName: "{REQUEST_TAGS["field"]}", operation: SET, value: $v}}]}}) {{ issue {{ number }} }} }}')
    fok, fout = P.run(["gh", "api", "graphql", "-H", "GraphQL-Features: issue_fields", "-f", f"query={query}",
                       "-f", f"id={issue.get('node_id', '')}", "-f", f"v={agent}"], timeout=60)
    if not fok or '"errors"' in fout:
        notes.append(f"the {REQUEST_TAGS['field']} field")
    return True, issue.get("html_url", ""), notes


def kind_of(aid):
    return aid.split(":", 1)[0]


def accounts():
    a = INBOX.get("accounts")
    return a if isinstance(a, dict) else {}


def display(aid, acct=None):
    """"Claude Code", or "Claude Code · Work" for another account of it."""
    t = AGENT_TYPES[kind_of(aid)]
    acc = acct or accounts().get(aid) or {}
    return f"{t['name']} · {acc['label']}" if ":" in aid and acc.get("label") else t["name"]


def account_env(aid, acct=None):
    """The variables that point the agent at this account's own folder ({} for the first account).
    Claude Code and Codex each have one. OpenCode keeps sign-ins and sessions in its data and state folders.
    Antigravity has none, so it gets a home of its own (linked to your real one: see gemini_home) and
    keeps its sign-in in a file there instead of the keyring."""
    kind = kind_of(aid)
    acc = acct or accounts().get(aid) or {}
    home = acc.get("home")
    if ":" not in aid or not home:
        return {}
    if kind == "claude":
        return {"CLAUDE_CONFIG_DIR": home}
    if kind == "codex":
        return {"CODEX_HOME": home}
    if kind == "gemini":
        return {"HOME": home, "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "1"}
    if kind == "opencode":
        return {"XDG_DATA_HOME": os.path.join(home, "data"), "XDG_STATE_HOME": os.path.join(home, "state"),
                "ORBIT_AGENT_ID": aid}             # the inbox plugin tells the accounts apart by this
    return {}


def gemini_home(home):
    """An Antigravity account's home: everything in your real home linked in (git, ssh, your shell…),
    except .gemini, which is this account's own."""
    real = os.path.expanduser("~")
    os.makedirs(os.path.join(home, ".gemini"), exist_ok=True)
    for name in os.listdir(real):
        if name == ".gemini" or os.path.join(real, name) == home:
            continue
        link = os.path.join(home, name)
        if not os.path.lexists(link):
            try:
                os.symlink(os.path.join(real, name), link)
            except OSError:
                pass


def hooks_cmd(aid, remove=False, acct=None):
    t = AGENT_TYPES[kind_of(aid)]
    cmd = ["python3", HOOKS] + (["--remove"] if remove else [])
    if ":" in aid:
        acc = acct or accounts().get(aid) or {}
        return cmd + [kind_of(aid), "--id", aid, "--home", acc.get("home", "")] + ([] if remove else t["link_args"])
    return cmd + [aid] + ([] if remove else t["link_args"])


def installed(kind):
    import shutil
    return next((c for c in AGENT_TYPES[kind]["cmds"] if P.which(c)), None)


def signin_state(who, env=None):
    """(signed in: True / False / None for unknown, a short line about it) from the agent's own CLI."""
    import json as _json
    import re as _re
    import shutil
    kind = kind_of(who)
    t = AGENT_TYPES[kind]
    if kind == "gemini":
        if env and "HOME" in env and not P.which("agy"):
            return None, "agy isn't installed on this computer"
        if P.which("agy"):
            ok, out = P.run(["agy", "login", "--status"], timeout=20, env=env)
            low = out.lower()
            if ok:
                return True, "Signed in to Antigravity CLI"
            if "unknown" in low or "not defined" in low or "usage:" in low:
                return None, "This Antigravity CLI can't report its sign-in: update it with agy update"
            return False, "Not signed in to Antigravity CLI"
        if P.which("gemini"):
            if os.path.exists(os.path.expanduser("~/.gemini/oauth_creds.json")) or os.environ.get("GEMINI_API_KEY"):
                return True, "Gemini CLI is signed in"
            return False, "Gemini CLI isn't signed in"
        return None, "Neither agy nor gemini is installed on this computer"
    if kind == "opencode":
        if not P.which("opencode"):
            return None, "opencode isn't installed on this computer"
        ok, out = P.run(["opencode", "auth", "list"], timeout=20, env=env)
        text = Login.CODES.sub("", out) if hasattr(Login, "CODES") else out
        m = _re.search(r"(\d+)\s+(credentials?|accounts?|connections?)", text)
        n = int(m.group(1)) if m else len([ln for ln in text.splitlines() if ln.strip().startswith("●")])
        if n:
            return True, f"{n} provider account{'s' if n != 1 else ''} connected"
        return (False, "No provider accounts yet") if ok else (None, (text.strip().splitlines() or ["Couldn't tell"])[-1][:90])
    if not P.which(t["cmds"][0]):
        return None, f"{t['cmds'][0]} isn't installed on this computer"
    ok, out = P.run(t["status"], timeout=20, env=env)
    text = out.strip()
    try:
        d = _json.loads(text)
        signed = bool(d.get("loggedIn", d.get("logged_in", d.get("authenticated"))))
        who_ = d.get("email") or d.get("account") or d.get("authMethod") or d.get("subscriptionType") or ""
        return signed, ("Signed in" + (f" · {who_}" if who_ else "")) if signed else "Not signed in"
    except (ValueError, AttributeError):
        pass
    first = (text.splitlines() or [""])[0][:90]
    low = text.lower()
    if not ok or "not logged in" in low or "not authenticated" in low or "authenticated: no" in low:
        return False, first or "Not signed in"
    return (True if "logged in" in low or "authenticated" in low else None), first or "Couldn't tell"


Login = P.Login
GREEN, AMBER, RED = M.GREEN, M.AMBER, M.RED


# ------------------------------------------------------------------ shared pieces
def _all_labels(w, out=None):
    out = [] if out is None else out
    if isinstance(w, Gtk.Label):
        out.append(w)
    if isinstance(w, Gtk.Container):
        for c in w.get_children():
            _all_labels(c, out)
    return out


def page_box():
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    b.set_name("page")
    return b


COLUMN_MIN = 400          # a card column is never narrower than this: below two of them, one column


class Masonry(Gtk.Container):
    """Cards in as many columns as fit (each at least COLUMN_MIN wide, and as wide as the widest card needs), each
    card going to the column that's
    shortest so far: no gaps under short columns. Worked out again whenever the width changes or any card
    grows, shrinks, shows or hides (an AI card hidden, a list that gets longer), so the cards always fill the
    space. It asks for only one column's width, so the window can still be made narrow."""
    __gtype_name__ = "OrbitMasonry"
    SPACING = 18
    MAX_COLUMNS = 3

    def __init__(self):
        super().__init__()
        self.set_has_window(False)
        self._cards = []                       # (order key, widget)

    def add_card(self, widget, key):
        self._cards.append((key, widget))
        self._cards.sort(key=lambda kw: kw[0])
        widget.set_parent(self)
        widget.connect("notify::visible", lambda *_: self.queue_resize())
        self.queue_resize()

    # -- Gtk.Container
    def do_add(self, widget):
        self.add_card(widget, (len(self._cards), 0))

    def do_remove(self, widget):
        was = [w for _k, w in self._cards]
        if widget in was:
            self._cards = [(k, w) for k, w in self._cards if w is not widget]
            widget.unparent()
            self.queue_resize()

    def do_forall(self, include_internals, callback, *data):
        for _k, w in list(getattr(self, "_cards", ())):    # (none yet, or any more, while it's made or taken away)
            callback(w, *data)

    def do_child_type(self):
        return Gtk.Widget.__gtype__

    # -- sizes
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def _shown(self):
        return [w for _k, w in self._cards if w.get_visible()]

    def do_get_preferred_width(self):
        mins = [w.get_preferred_width()[0] for w in self._shown()] or [0]
        one = max(max(mins), 0)
        return one, max(one, COLUMN_MIN) * 2 + self.SPACING

    def _layout(self, width):
        """[(widget, x, y, w, h)] and the total height, for this width."""
        sp = self.SPACING
        shown = self._shown()
        # each column as wide as the widest card needs (never less than COLUMN_MIN): a card is never squeezed
        # below what it needs, which would push it past the window's edge
        need = max([COLUMN_MIN] + [w.get_preferred_width()[0] for w in shown])
        n = max(1, min(self.MAX_COLUMNS, int((width + sp) // (need + sp))))
        n = max(1, min(n, len(shown) or 1))
        colw = max(1, int((width - sp * (n - 1)) / n))
        heights = [0] * n
        out = []
        for w in shown:
            i = min(range(n), key=lambda c: heights[c])
            h = max(w.get_preferred_height_for_width(colw)[1], 1)
            y = heights[i] + (sp if heights[i] else 0)
            out.append((w, i * (colw + sp), y, colw, h))
            heights[i] = y + h
        return out, max(heights) if heights else 0

    def do_get_preferred_height_for_width(self, width):
        _out, h = self._layout(width)
        return h, h

    def do_get_preferred_height(self):
        return self.do_get_preferred_height_for_width(self.do_get_preferred_width()[1])

    def do_get_preferred_width_for_height(self, height):
        return self.do_get_preferred_width()

    def do_size_allocate(self, alloc):
        self.set_allocation(alloc)
        out, _h = self._layout(alloc.width)
        for w, x, y, cw, ch in out:
            r = Gdk.Rectangle()
            r.x, r.y, r.width, r.height = alloc.x + x, alloc.y + y, cw, ch
            w.size_allocate(r)


class _Slot:
    """What a page packs its cards into ("left" and "right", as before): the order they go in the masonry."""
    def __init__(self, masonry, col, ncols):
        self.m, self.col, self.ncols, self.n = masonry, col, ncols, 0

    def pack_start(self, widget, *_a):
        self.m.add_card(widget, (self.n, self.col))      # row by row: left's 1st, right's 1st, left's 2nd...
        self.n += 1


def columns(*cols):
    """The page's cards, in a masonry that fits as many columns as there's room for (see Masonry). Pages
    still pack into a left and a right slot: that decides the cards' order (left's first card, right's
    first, left's second...)."""
    m = Masonry()
    m.set_valign(Gtk.Align.START)
    n = len(cols) or 2
    return m, [_Slot(m, i, n) for i in range(n)]


def header(icon, title, blurb, buttons=()):
    """The page's icon, title and blurb, with its buttons on the right; in a narrow window the buttons go
    under the title instead of holding the window wide."""
    h = Gtk.Box(spacing=16)
    fb = Gtk.FlowBox()
    fb.set_selection_mode(Gtk.SelectionMode.NONE)
    fb.set_min_children_per_line(1)
    fb.set_max_children_per_line(2)
    fb.set_column_spacing(16)
    fb.set_row_spacing(10)
    fb.set_can_focus(False)
    fb.set_hexpand(True)
    a = Gtk.Box(spacing=16)
    a.set_hexpand(True)
    a.pack_start(P.orb_icon(icon, 48), False, False, 0)
    t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    t.set_valign(Gtk.Align.CENTER)
    t.pack_start(label(title, "title"), False, False, 0)
    t.pack_start(label(blurb, "blurb", wrap=True), False, False, 0)
    a.pack_start(t, True, True, 0)
    fb.add(a)
    bb = Gtk.Box(spacing=10)
    bb.set_margin_end(44)                     # clear of the close ×
    bb.set_halign(Gtk.Align.END)
    bb.set_valign(Gtk.Align.CENTER)
    for b in buttons:
        bb.pack_start(b, False, False, 0)
    if buttons:
        fb.add(bb)
    for ch in fb.get_children():              # (the flow's own cells aren't things to tab to)
        ch.set_can_focus(False)
    a.get_parent().set_hexpand(True)
    h.pack_start(fb, True, True, 0)
    h._page_header = True                     # (Orb-it keeps it at the top while the page scrolls)
    return h


def orb_header(win, key):
    o = O.orb(key)

    def off_map():
        if key in win.status.off_map:
            win.say(f"The {key} orb isn't on the Trajectory map: put it there and it starts", 6)
            return True
        return False

    def act(cmd, says):
        if cmd != "stop" and off_map():
            return
        win.say(says)
        P.in_background(lambda: P.run(["orbs", cmd, key]),
                        lambda r: (win.say(r[1].splitlines()[-1] if r[1] else "Done"), win.status.tick()))

    def open_():
        if not off_map():
            P.in_background(lambda: P.run([O.paths(o)["toggle"]]))
    return header(key, f"{key.capitalize()} orb", M.BLURB[key],
                  (button("Open", open_), button("Restart", lambda: act("restart", f"Restarting the {key} orb…")),
                   button("Stop", lambda: act("stop", f"Stopping the {key} orb…"))))


def status_strip(win, key):
    """Running · memory · up · shortcut, kept current."""
    o = O.orb(key)
    box = Gtk.FlowBox()
    box.set_selection_mode(Gtk.SelectionMode.NONE)
    box.set_column_spacing(28)
    box.set_row_spacing(8)
    box.set_max_children_per_line(4)
    box.get_style_context().add_class("card")
    run_d = dot(GREEN)
    run_l = label("…")
    r = Gtk.Box(spacing=8)
    r.pack_start(run_d, False, False, 0)
    r.pack_start(run_l, False, False, 0)
    box.add(r)
    mem = label("", markup=True)
    up = label("", markup=True)
    box.add(mem)
    box.add(up)
    sc = Gtk.Box(spacing=10)
    sc.pack_start(label("Shortcut", "sub"), False, False, 0)
    keys, kbd = shortcut_box(win, o[0], o[1])
    sc.pack_start(keys, False, False, 0)
    sc.set_halign(Gtk.Align.END)
    box.add(sc)
    for ch in box.get_children():
        ch.set_can_focus(False)

    def show():
        pids, mb, secs = win.status.procs.get(key, ([], 0, 0))
        off = not pids and key in win.status.off_map
        run_d.set_color(GREEN if pids else ("#93a1ac" if off else RED))
        run_l.set_text("Running" if pids else ("Off · not on the Trajectory map" if off else "Not running"))
        sub = '<span foreground="#93a1ac">{}</span> {}'
        mem.set_markup(sub.format("Memory", f"{mb} MB" if pids else "—"))
        up.set_markup(sub.format("Up", O.age(secs) if pids else "—"))
        ok, note = win.status.row(f"{o[1]}: shortcut")
        keys = M.strip_dim(note).split()[0] if note and ok else None
        busy = kbd.get_style_context().has_class("reading") or kbd.get_style_context().has_class("picked")
        if keys and "+" in keys and not busy:          # not while a new shortcut is being chosen
            kbd.set_text(keys)
    win.status.listeners.append(show)
    show()
    return box


def universe_strip(win):
    """Every orb at once: how many are running · their memory together · how long they've been up on average ·
    the close-all shortcut (click it to change it)."""
    box = Gtk.FlowBox()
    box.set_selection_mode(Gtk.SelectionMode.NONE)
    box.set_column_spacing(28)
    box.set_row_spacing(8)
    box.set_max_children_per_line(4)
    box.get_style_context().add_class("card")
    run_d = dot(GREEN)
    run_l = label("…")
    r = Gtk.Box(spacing=8)
    r.pack_start(run_d, False, False, 0)
    r.pack_start(run_l, False, False, 0)
    box.add(r)
    mem = label("", markup=True)
    up = label("", markup=True)
    box.add(mem)
    box.add(up)
    sc = Gtk.Box(spacing=10)
    sc.pack_start(label("Close all", "sub"), False, False, 0)
    keys, kbd = shortcut_box(win, "close", O.CLOSE_ALL[1])
    sc.pack_start(keys, False, False, 0)
    sc.set_halign(Gtk.Align.END)
    box.add(sc)
    for ch in box.get_children():
        ch.set_can_focus(False)

    dock = {"running": None, "asked": 0.0}               # Launchpad: the dock, asked of Plasma every 30 s at most

    def got_dock(h):
        dock["running"] = not isinstance(h, Exception) and h is not None
        show()

    def show():
        if time.monotonic() - dock["asked"] > 30:
            dock["asked"] = time.monotonic()
            import launchpad_core as LCK
            P.in_background(LCK.dock_hiding, got_dock)
        orbs = [o[0] for o in O.ORBS if o[0] not in win.status.off_map]     # (off the map: not meant to run)
        launcher = win._launcher_set_up()
        if launcher and "mission" not in win.status.off_map:
            orbs.append("mission")                     # Mission Control's launcher
        got = [win.status.procs.get(k, ([], 0, 0)) for k in orbs]
        running = [g for g in got if g[0]]
        n, total = len(running) + (1 if dock["running"] else 0), len(orbs) + 1     # (+ Launchpad)
        off = len(O.ORBS) - len([o for o in orbs if o != "mission"]) + \
            (1 if launcher and "mission" in win.status.off_map else 0)
        run_d.set_color(GREEN if n == total else (AMBER if n else RED))
        run_l.set_text((f"{n} of {total} running" if n != total else f"All {total} running") +
                       (f" · {off} off the map" if off else ""))
        r.set_tooltip_text("The orbs, Mission Control and Launchpad (the dock). Off the Trajectory map, they don't run" +
                           ("" if dock["running"] is not False else " · Launchpad: the dock isn't running"))
        sub = '<span foreground="#93a1ac">{}</span> {}'
        mb = sum(g[1] for g in running)
        mem.set_markup(sub.format("Memory", (f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb} MB") if running
                                  else "—"))
        avg = sum(g[2] for g in running) / len(running) if running else 0
        up.set_markup(sub.format("Up", ("about " + O.age(avg)) if running else "—"))
        ok, note = win.status.row(f"{O.CLOSE_ALL[1]}: shortcut")
        k = M.strip_dim(note).split()[0] if note and ok else ""
        busy = kbd.get_style_context().has_class("reading") or kbd.get_style_context().has_class("picked")
        if "+" in k and not busy:                      # not while a new shortcut is being chosen
            kbd.set_text(k)
    win.status.listeners.append(show)
    show()
    return box


def trajectory(win):
    """Trajectory: where the orbs go. Three cards: Layout (a map of the screen with its 16 spots: click a spot,
    pick the orb, a taken spot swaps the two; more than one screen: a tab for each, and whether they all share
    one layout), Favourites (layouts kept to use again) and Screens (the favourite for each number of screens)."""
    pg = page_box()
    pg.pack_start(header("trajectory", "Trajectory", "Control where orbs are and where they are going."),
                  False, False, 0)
    strip, show = trajectory_strip()
    pg.pack_start(strip, False, False, 0)
    pg.connect("map", lambda *_: show())
    for c in placement_cards(win, changed=show):
        pg.pack_start(c, False, False, 0)
    return pg


def out_of_sight(orb):
    """The orb doesn't show while closed (Universe-all → Visibility; Mission Control: Orb always on screen off)."""
    import placement as SPOT
    if orb == SPOT.MISSION:
        try:
            import mission_core as MCK
            c = MCK.load()
            return not (c.get("orb_always") and c.get("bar_orb", True))
        except Exception:
            return False
    h = THEME.read().get("hidden_orbs")
    return isinstance(h, list) and orb in h


def placement_cards(win, changed=None):
    """[Layout, Favourites, Screens]: the three cards of the Trajectory page (they share what's shown).
    changed(): called after each redraw of the map (Trajectory's line reads it again)."""
    import placement as SPOT
    pl = card("Layout")
    fav_card = card("Favourites")
    scr_card = card("Screens")
    pl.pack_start(label("Drag and drop an orb into place, or click on a space and choose its occupant.", "sub",
                        wrap=True), False, False, 0)
    state = {"d": SPOT.load(), "screens": [], "screen": None, "dock": None, "dock_screen": None}
    try:
        state["screens"] = SPOT.screens()
    except Exception:
        state["screens"] = []
    if not state["screens"]:
        state["screens"] = [{"key": "", "name": "Screen", "w": 1920, "h": 1080, "primary": True}]
    state["screen"] = state["screens"][0]["key"]
    many = len(state["screens"]) > 1

    top = Gtk.Box(spacing=8)
    pl.pack_start(top, False, False, 0)
    found = label("", "sub")
    top.pack_start(found, False, False, 0)
    mode = Gtk.ComboBoxText()
    mode.append("same", "Same on every screen")
    mode.append("each", "Each screen separately")
    mode.set_active_id(state["d"]["mode"])
    if many:
        top.pack_end(mode, False, False, 0)
    tabs = Gtk.Box(spacing=6)
    pl.pack_start(tabs, False, False, 0)
    note = label("", "sub", wrap=True)
    # a Layout asks for no width of its own (a Fixed would ask for the map's), so the window can still get
    # narrower: the map is drawn to the width the card has, and again whenever that changes
    frame = Gtk.Layout()
    frame.get_style_context().add_class("placemap")
    frame.set_hexpand(True)
    wrap = frame
    pl.pack_start(frame, False, False, 0)
    size = {"w": 0, "id": 0}

    def resized(_w, alloc):
        if abs(alloc.width - size["w"]) > 4 and not size["id"]:
            def go():
                size["id"] = 0
                size["w"] = wrap.get_allocated_width()
                render()
                return False
            size["id"] = GLib.idle_add(go)
    wrap.connect("size-allocate", resized)
    pl.pack_start(note, False, False, 0)

    def scr():
        return next((x for x in state["screens"] if x["key"] == state["screen"]), state["screens"][0])

    def started(r):
        if isinstance(r, set):
            state["on_map"] = r
            GLib.timeout_add(1500, lambda: (win.status.tick(), False)[1])

    def render():
        if changed:
            GLib.idle_add(lambda: (changed(), False)[1])
        try:                                             # an orb put back on the map starts (off it, it stops itself)
            keys = [s_["key"] for s_ in state["screens"] if s_.get("key")] or None
            if "on_map" not in state:
                state["on_map"] = SPOT.placed_now(keys)
            else:
                before = set(state["on_map"])
                P.in_background(lambda: SPOT.start_new(before, keys), started)
        except Exception:
            pass
        f_ = win.get_focus()                             # a spot had the keyboard: it keeps it after the redraw
        keep = getattr(pl, "_refocus", None) or (getattr(f_, "_spot", None) if f_ is not None and
                                                  f_.get_parent() is frame else None)
        pl._refocus = None
        for c in frame.get_children():
            frame.remove(c)
        sc = scr()
        W, H = max(1, sc["w"]), max(1, sc["h"])
        avail_w = max(160, size["w"] or 420)
        avail_h = max(200, int(win.get_allocated_height() * 0.7))  # the whole map stays in view
        k = min(avail_w / W, avail_h / H)                    # the screen's shape, as big as fits
        fw, fh = int(W * k), int(H * k)
        x0 = max(0, (avail_w - fw) // 2)                      # centred in the card
        frame.set_size_request(-1, fh)
        frame.set_size(max(fw, avail_w), fh)
        bg = Gtk.Box()
        bg.get_style_context().add_class("placescreen")
        bg.set_size_request(fw, fh)
        frame.put(bg, x0, 0)
        lay = SPOT.layout(state["d"], state["screen"])
        S = max(22, min(52, int(fw / 13)))                   # the spots grow (and shrink) with the map
        pos = {}
        for spot in SPOT.SPOTS:
            x, y = SPOT.orb_xy(spot, W, H)
            cx, cy = (x + TH_ORB() / 2) * k, (y + TH_ORB() / 2) * k
            pos[spot] = (int(max(4, min(fw - S - 4, cx - S / 2))), int(max(4, min(fh - S - 4, cy - S / 2))))
        dspot = SPOT.dock_spot(lay)
        cover = SPOT.dock_cover(dspot) if dspot else ()
        if dspot:                                            # the dock: one pill across its three spots
            xs, ys = [pos[c][0] for c in cover], [pos[c][1] for c in cover]
            db = dock_button(dspot, max(xs) + S - min(xs), max(ys) + S - min(ys), S)
            db._spot, db._dock = dspot, True
            frame.put(db, x0 + min(xs), min(ys))
        for spot in SPOT.SPOTS:
            if spot in cover:
                continue
            bx, by = pos[spot]
            orb = lay.get(spot)
            b = Gtk.Button()
            b.get_style_context().add_class("spot")
            b.set_size_request(S, S)
            if orb:
                ic = P.orb_icon(orb, S - 6)
                b.add(ic)
                b.get_style_context().add_class("taken")
                tip = f"{SPOT.NAMES.get(orb, orb.capitalize())} · {SPOT.SPOT_NAMES[spot]}"
                if out_of_sight(orb):
                    ic.set_opacity(0.4)                 # (Universe-all → Visibility: shows only from its shortcut)
                    tip += " · out of sight until its shortcut"
                b.set_tooltip_text(tip)
            else:
                b.set_tooltip_text(f"Empty · {SPOT.SPOT_NAMES[spot]}")
            b.connect("clicked", lambda w, spot=spot: pick(w, spot))
            draggable(b, spot, bool(orb))
            b._spot, b._dock = spot, False
            frame.put(b, x0 + bx, by)
            if spot == SPOT.CENTRE:
                pl.centre_btn = b
        frame.show_all()
        mbtns = [c for c in frame.get_children() if isinstance(c, Gtk.Button)]
        for c in mbtns:
            c.connect("key-press-event", lambda w, ev, pos=pos, lay=lay: map_key(w, ev, pos, lay))
            c.set_can_focus(False)                       # the map is one Tab stop: the arrows go round it
        again = None
        if keep:
            again = next((c for c in mbtns if getattr(c, "_spot", None) == keep or
                          (getattr(c, "_dock", False) and keep in SPOT.dock_cover(c._spot))), None)
        stop = again or next((c for c in mbtns if getattr(c, "_spot", None) == pl.__dict__.get("_last_spot")), None) \
            or next((c for c in mbtns if getattr(c, "_spot", None) == "t1"), None) or (mbtns[0] if mbtns else None)
        if stop is not None:
            stop.set_can_focus(True)
            stop.connect("focus-in-event", lambda w, e: (setattr(pl, "_last_spot", w._spot), False)[1])
        if again is not None:
            again.grab_focus()
        every = SPOT.PLACEABLE + (SPOT.DOCK,)           # the five orbs, Mission Control and Launchpad
        placed = len({o for o in lay.values() if o in every})
        orbs_out = any(o not in lay.values() for o in SPOT.ORBS)
        if many:
            note.set_text("Each screen has its own layout." if state["d"]["mode"] == "each" else
                          "Every screen shows the orbs in these spots.")
            note.set_text(note.get_text() + " An orb shows on every screen it has a spot on: click it there and "
                                            "it opens there. Its shortcut opens it on the screen your mouse is on.")
        else:
            note.set_text(f"{placed} of {len(every)} placed." + (" An orb without a spot doesn't run."
                                                                 if orbs_out else ""))
        fill_favs()

    # ---- the keyboard on the map: the arrows go from spot to spot (the nearest one that way); Ctrl and an arrow
    #      moves what's there (as a drag would: onto a taken spot, the two swap); Enter opens the spot's menu
    ARROWS = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1),
              Gdk.KEY_KP_Left: (-1, 0), Gdk.KEY_KP_Right: (1, 0), Gdk.KEY_KP_Up: (0, -1), Gdk.KEY_KP_Down: (0, 1)}

    def nearest(x, y, dx, dy, cands):
        """Of cands [(thing, x, y)], the nearest one in direction (dx, dy) from (x, y), or None."""
        best, score = None, None
        for thing, cx, cy in cands:
            along = (cx - x) * dx + (cy - y) * dy
            if along <= 4:
                continue
            across = abs((cx - x) * dy) + abs((cy - y) * dx)
            sc_ = along + 2.2 * across
            if score is None or sc_ < score:
                best, score = thing, sc_
        return best

    def map_key(btn, ev, pos, lay):
        d = ARROWS.get(ev.keyval)
        if d is None:
            return False
        win.keyboard_used()
        dx, dy = d
        if ev.state & Gdk.ModifierType.CONTROL_MASK:   # move what's here
            spot = btn._spot
            if btn._dock:
                cands = [(s_, *pos[s_]) for s_ in SPOT.DOCK_SPOTS if s_ != spot]
                to = nearest(*pos[spot], dx, dy, cands)
                if to is None:
                    return True
                pl._refocus = to
                choose(to, SPOT.DOCK)
                return True
            what = lay.get(spot)
            if not what:
                return True
            cands = [(s_, *pos[s_]) for s_ in SPOT.SPOTS if s_ != spot]
            to = nearest(*pos[spot], dx, dy, cands)
            if to is None:
                return True
            if lay.get(to) == SPOT.DOCK or to in (SPOT.dock_cover(SPOT.dock_spot(lay)) if SPOT.dock_spot(lay) else ()):
                win.say("Launchpad takes that spot: move Launchpad first", error=True)
                return True
            pl._refocus = to
            choose(to, what)                             # (refusals, such as Launchpad in the centre, say why)
            if pl._refocus == to and SPOT.centre_refusal(lay, to, what):
                pl._refocus = None
            return True
        mine = btn.get_allocation()
        x, y = mine.x + mine.width / 2, mine.y + mine.height / 2
        cands = []
        for c in frame.get_children():
            if isinstance(c, Gtk.Button) and c is not btn:
                a = c.get_allocation()
                cands.append((c, a.x + a.width / 2, a.y + a.height / 2))
        to = nearest(x, y, dx, dy, cands)
        if to is not None:
            btn.set_can_focus(False)
            to.set_can_focus(True)
            to.grab_focus()
            pl._last_spot = to._spot
        elif dx < 0 or dy < 0:                           # the map's edge: ← or ↑ back to the sidebar,
            nb = win.nav_buttons.get(win._page_now())
            if nb is not None:
                nb.grab_focus()
        else:                                            # → or ↓ on to what's after the map
            win.child_focus(Gtk.DirectionType.TAB_FORWARD)
        return True                                      # (the map keeps the arrows inside it: Tab leaves it)

    # ---- the dock (the split dock's panel): three spots wide; moving it here moves the panel
    def dock_here():
        """True if the dock's panel is on the screen shown (or the one layout is every screen's)."""
        return state["dock"] is not None and (state["d"]["mode"] == "same" or state["screen"] == state["dock_screen"])

    def dock_elsewhere():
        """The name of the screen the dock is on, when it isn't the one shown."""
        if state["dock"] is None or dock_here():
            return None
        return next((x["name"] for x in state["screens"] if x["key"] == state["dock_screen"]), "another screen")

    def dock_button(dspot, w, h, S):
        b = Gtk.Button()
        ctx = b.get_style_context()
        for c in ("spot", "taken", "dock"):
            ctx.add_class(c)
        b.set_size_request(w, h)
        side = dspot[0] in "lr"
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if side else Gtk.Orientation.HORIZONTAL,
                        spacing=max(3, S // 8))
        inner.set_halign(Gtk.Align.CENTER)
        inner.set_valign(Gtk.Align.CENTER)
        dot_ = max(4, S // 7)
        for _ in range(2):
            inner.pack_start(P.dot("#8fb6d8", dot_), False, False, 0)
        inner.pack_start(P.orb_icon("launchpad", max(14, S - 12)), False, False, 0)   # the launcher in the middle
        for _ in range(2):
            inner.pack_start(P.dot("#8fb6d8", dot_), False, False, 0)
        b.add(inner)
        where = SPOT.DOCK_NAMES.get(dspot, "")
        if state["dock"] is None:
            ctx.add_class("ghost")
            b.set_tooltip_text(f"Launchpad · {where} · no split dock found running, so nothing moves")
        elif not dock_here():
            ctx.add_class("ghost")
            b.set_tooltip_text(f"Launchpad · {where} · it's on {dock_elsewhere()}: this keeps its spots free")
        elif state["dock"].get("hides"):
            b.set_opacity(0.4)                          # (out of sight until you point at its edge, like a hidden orb)
            b.set_tooltip_text(f"Launchpad · {where} · hides until you point at its edge (Launchpad: Always on "
                               "screen is off). Drag it to move it")
        else:
            b.set_tooltip_text(f"Launchpad · {where} · takes three spots. Drag it to move it")
        b.connect("clicked", lambda w: dock_menu(w, dspot))
        draggable(b, dspot, True)
        return b

    def dock_menu(btn, dspot):
        pop = Gtk.Popover.new(btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for m in (box.set_margin_top, box.set_margin_bottom, box.set_margin_start, box.set_margin_end):
            m(6)
        box.pack_start(label("Launchpad · takes three spots", "sub"), False, False, 2)
        for sp in SPOT.DOCK_SPOTS:
            r_ = Gtk.Box(spacing=10)
            r_.pack_start(label(SPOT.DOCK_NAMES[sp].capitalize()), False, False, 0)
            if sp == dspot:
                r_.pack_end(label("here", "sub"), False, False, 0)
            b = Gtk.Button()
            b.get_style_context().add_class("choice")
            b.add(r_)
            b.connect("clicked", lambda w, sp=sp: (pop.popdown(), choose(sp, SPOT.DOCK)))
            box.pack_start(b, False, False, 0)
        if not dock_here():
            b = Gtk.Button(label="Free these spots")
            b.get_style_context().add_class("choice")
            b.connect("clicked", lambda w: (pop.popdown(), choose(dspot, None)))
            box.pack_start(b, False, False, 0)
        box.pack_start(label("Orbs in the way move to the spots it leaves.", "sub", wrap=True), False, False, 4)
        pop.add(box)
        box.show_all()
        pop.popup()
        pl.popover = pop

    def ensure_dock(save=True, follow=True):
        """The layout of the dock's screen shows the dock where its panel really is, when those spots are free
        of orbs (a layout from before the dock was on the map, or, with follow, the panel moved in Plasma
        itself: only when the page opens, never while you move it here)."""
        info, key = state["dock"], state["dock_screen"]
        if not info or not info.get("spot"):
            return False
        lay = SPOT.layout(state["d"], key)
        now = SPOT.dock_spot(lay)
        if now == info["spot"] or (now and not follow) or \
                any(lay.get(c) in SPOT.ORBS for c in SPOT.dock_cover(info["spot"])):
            return False
        if now:
            lay.pop(now)
        lay[info["spot"]] = SPOT.DOCK
        if state["d"]["mode"] == "same":
            state["d"]["same"] = SPOT._clean(lay)
        else:
            state["d"]["screens"][key] = SPOT._clean(lay)
        if save:
            SPOT.save(state["d"])
        return True

    def ensure_mission():
        """Layouts from before Mission Control was on the map: it goes in the middle, when that's free (and only
        where it isn't placed already)."""
        if state["d"].get("mission_known"):
            return
        state["d"]["mission_known"] = True
        changed = True
        lays = [("same", state["d"]["same"])] if state["d"]["mode"] == "same" else \
            [(k, v) for k, v in state["d"]["screens"].items() if v]
        for key, lay in lays:
            if SPOT.MISSION not in lay.values() and SPOT.CENTRE not in lay:
                lay[SPOT.CENTRE] = SPOT.MISSION
        if changed:
            SPOT.save(state["d"])

    def got_dock(info):
        if isinstance(info, Exception) or not info:
            state["dock"] = None
        else:
            state["dock"] = info
            state["dock_screen"] = SPOT.dock_screen(info, state["screens"])
            ensure_dock()
        render()

    # ---- drag and drop: an orb picked up from its spot and let go on another (a taken one: the two swap)
    TARGETS = [Gtk.TargetEntry.new("application/x-orbs-spot", Gtk.TargetFlags.SAME_APP, 0)]

    def draggable(b, spot, taken):
        b.drag_dest_set(Gtk.DestDefaults.ALL, TARGETS, Gdk.DragAction.MOVE)
        b.connect("drag-motion", lambda w, ctx, x, y, t: (w.get_style_context().add_class("drop"), False)[1])
        b.connect("drag-leave", lambda w, ctx, t: w.get_style_context().remove_class("drop"))
        b.connect("drag-data-received", lambda w, ctx, x, y, data, info, t, spot=spot: dropped(data, spot))
        if not taken:
            return
        b.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, TARGETS, Gdk.DragAction.MOVE)
        b.connect("drag-begin", lambda w, ctx: drag_icon(w, ctx))
        b.connect("drag-data-get", lambda w, ctx, data, info, t, spot=spot:
                  data.set(data.get_target(), 8, spot.encode()))

    def drag_icon(w, ctx):
        """The orb itself follows the pointer while it's dragged."""
        import cairo
        a = w.get_allocation()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, a.width), max(1, a.height))
        w.draw(cairo.Context(surf))
        surf.set_device_offset(-a.width / 2, -a.height / 2)
        Gtk.drag_set_icon_surface(ctx, surf)

    def refuse_centre(what):
        """An error: that can't go in the middle of the screen (and the centre spot flashes red)."""
        if what == SPOT.DOCK:
            win.say("Launchpad can't go in the centre. Pick a spot at the top, bottom, or side", 7, error=True)
        else:
            win.say(f"{SPOT.NAMES.get(what, what.capitalize())} can't go in the centre: "
                    "only Mission Control goes there", 7, error=True)
        b = getattr(pl, "centre_btn", None)
        if b is not None:
            ctx = b.get_style_context()
            ctx.add_class("refused")
            GLib.timeout_add(1400, lambda: (ctx.remove_class("refused"), False)[1])

    def dropped(data, spot):
        src = (data.get_data() or b"").decode()
        lay = SPOT.layout(state["d"], state["screen"])
        orb = lay.get(src)
        if orb and src != spot and SPOT.centre_refusal(lay, spot, orb):
            refuse_centre(SPOT.centre_refusal(lay, spot, orb))
            return
        if orb in SPOT.PLACEABLE and lay.get(spot) == SPOT.DOCK:
            win.say("Launchpad takes that spot: move Launchpad first")
            return
        if orb and src != spot:
            GLib.idle_add(lambda: (choose(spot, orb), False)[1])   # (after the drag has finished)

    def pick(btn, spot):
        lay = SPOT.layout(state["d"], state["screen"])
        pop = Gtk.Popover.new(btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_top(6); box.set_margin_bottom(6); box.set_margin_start(6); box.set_margin_end(6)
        box.pack_start(label(SPOT.SPOT_NAMES[spot].capitalize(), "sub"), False, False, 2)
        for orb in SPOT.PLACEABLE:
            where = next((sp for sp, o in lay.items() if o == orb), None)
            row_ = Gtk.Box(spacing=10)
            row_.pack_start(P.orb_icon(orb, 22), False, False, 0)
            row_.pack_start(label(SPOT.NAMES.get(orb, orb.capitalize())), False, False, 0)
            if where == spot:
                row_.pack_end(label("here", "sub"), False, False, 0)
            elif where:
                row_.pack_end(label(SPOT.SPOT_NAMES[where], "sub"), False, False, 0)
            if spot == SPOT.CENTRE and not SPOT.centre_ok(orb) and where != spot:
                row_.get_children()[-1].set_text("not in the centre") if where else \
                    row_.pack_end(label("not in the centre", "sub"), False, False, 0)
            b = Gtk.Button()
            b.get_style_context().add_class("choice")
            b.add(row_)
            b.connect("clicked", lambda w, orb=orb: (pop.popdown(), choose(spot, orb)))
            box.pack_start(b, False, False, 0)
        if state["dock"] is not None:
            row_ = Gtk.Box(spacing=10)
            row_.pack_start(P.orb_icon("launchpad", 22), False, False, 0)
            row_.pack_start(label("Launchpad"), False, False, 0)
            dw = SPOT.dock_spot(lay)
            row_.pack_end(label("not in the centre" if spot == SPOT.CENTRE else
                                f"on {dock_elsewhere()}" if not dock_here() else
                                SPOT.DOCK_NAMES[dw] if dw else "takes three spots", "sub"), False, False, 0)
            b = Gtk.Button()
            b.get_style_context().add_class("choice")
            b.add(row_)
            b.set_sensitive(dock_here() or spot == SPOT.CENTRE)
            b.connect("clicked", lambda w: (pop.popdown(), choose(spot, SPOT.DOCK)))
            box.pack_start(b, False, False, 0)
        if lay.get(spot):
            b = Gtk.Button(label="Remove orb")
            b.get_style_context().add_class("choice")
            b.connect("clicked", lambda w: (pop.popdown(), choose(spot, None)))
            box.pack_start(b, False, False, 0)
        pop.add(box)
        box.show_all()
        pop.popup()
        pl.popover = pop                                # (the open one)

    def choose(spot, orb):
        bad = SPOT.centre_refusal(SPOT.layout(state["d"], state["screen"]), spot, orb)
        if bad:
            refuse_centre(bad)                          # (nothing changes)
            return
        change(lambda: SPOT.put(state["d"], state["screen"], spot, orb))

    def change(do, said="Saved"):
        """Make a change to the layout, save it, and restart the orbs it moved (on any screen)."""
        def spots():                                    # where each orb is on every screen (not just the main one:
            keys = [x["key"] for x in state["screens"]] or [state["screen"]]   # a change on another screen
            return {o: tuple(SPOT.spot_of(o, k, state["d"]) for k in keys) for o in SPOT.ORBS}   # counts too)
        def dock_at():
            return SPOT.dock_spot(SPOT.layout(state["d"], state["dock_screen"])) if state["dock"] else None
        before = spots()
        do()
        ensure_dock(save=False, follow=False)           # (a layout without the dock keeps it where it is)
        SPOT.save(state["d"])
        after = spots()
        moved = [o for o in SPOT.ORBS if before[o] != after[o]]
        render()
        want = dock_at()
        if want and want != state["dock"]["spot"]:     # the panel follows
            def moved_dock(ok):
                if ok is True:
                    state["dock"]["spot"] = want
                    win.say(f"Launchpad moved to the {SPOT.DOCK_NAMES[want]}")
                else:
                    win.say("Couldn't move Launchpad: Plasma didn't answer")
            P.in_background(lambda: SPOT.move_dock(want), moved_dock)
        if moved:
            P.APPLY.changed(moved)                 # restarts the orbs that moved
        elif not (want and want != (state["dock"] or {}).get("spot")):
            win.say(said)

    # ---- favourite layouts: the original one (built in), and any saved here
    favs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    favs_head = Gtk.Box(spacing=8)
    favs_where = label("", "sub")
    favs_head.pack_start(favs_where, False, False, 0)
    favs_box.pack_start(favs_head, False, False, 0)
    favs = WrapBox(spacing=10)
    favs_box.pack_start(favs, False, False, 0)

    def wrapped(into, items, avail, gap):
        """Lay items out left to right, onto as many lines as the width needs. (A FlowBox either asks for the
        width of all of them, so the window can't get narrower, or spreads them out across the line.) The card
        lays them out again whenever its width changes; the narrowest it asks for is the widest one."""
        for c in into.get_children():
            into.remove(c)
        into.narrowest = 0
        line, used = None, 0
        for it in items:
            it.show_all()
            w = it.get_preferred_width()[1]
            into.narrowest = max(into.narrowest, w)
            if line is None or used + gap + w > avail:
                line = Gtk.Box(spacing=gap)
                into.pack_start(line, False, False, 0)
                used = w
            else:
                used += gap + w
            line.pack_start(it, False, False, 0)
        into.show_all()
        into.queue_resize()                                # (what it asks for has changed: the narrowest item)
    fav_card.pack_start(favs_box, False, False, 0)

    # ---- a layout for each number of screens: used when screens are connected or disconnected
    setups_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    sh = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    sh.pack_start(label("Choose your default layout for multiple screen scenarios.", "sub", wrap=True), False, False, 0)
    setups_box.pack_start(sh, False, False, 0)
    setups_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    setups_box.pack_start(setups_rows, False, False, 0)
    scr_card.pack_start(setups_box, False, False, 0)
    ORD = ["Main", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th"]
    MAX_SCREENS = 8

    def fill_setups():
        for c in setups_rows.get_children():
            setups_rows.remove(c)
        names = [e["name"] for e in SPOT.favourites()]
        n_now = len(state["screens"])
        setups = state["d"].setdefault("setups", {})
        saved = [int(k) for k, v in setups.items() if any(v)]
        rows = state["d"].get("setup_rows") or 3            # (how many rows you've kept: 3 to start with)
        state["setup_rows"] = min(MAX_SCREENS, max(1, n_now, rows, *saved))
        # (each line of boxes asks for no more width than one box: the window can always get narrower, and the
        # boxes wrap onto more lines)
        # every box's label ("Main", "2nd" …) as wide as the widest, and the boxes all as wide as the widest, so
        # they line up in columns down the rows
        row_cells_all = []
        ord_group = Gtk.SizeGroup.new(Gtk.SizeGroupMode.HORIZONTAL)
        box_group = Gtk.SizeGroup.new(Gtk.SizeGroupMode.HORIZONTAL)
        for n in range(1, state["setup_rows"] + 1):
            r = Gtk.Box(spacing=10)
            r.get_style_context().add_class("row")
            lb = label(f"{n} screen" + ("s" if n > 1 else "") + (" · now" if n == n_now else ""), "rowlabel")
            lb.set_size_request(110, -1)
            lb.set_valign(Gtk.Align.START)
            lb.set_margin_top(8)
            r.pack_start(lb, False, False, 0)
            cells = WrapBox(spacing=6)
            r.pack_start(cells, True, True, 0)
            row_cells = []
            chosen = list(setups.get(str(n)) or [])
            for i in range(n):
                cell = Gtk.Box(spacing=6)
                o = label(ORD[i] if i < len(ORD) else f"{i + 1}th", "sub", xalign=1.0) if n > 1 else label("")
                ord_group.add_widget(o)                       # (one screen: no label, but the same room)
                cell.pack_start(o, False, False, 0)
                cb = Gtk.ComboBoxText()
                box_group.add_widget(cb)
                cb.append("", "Leave as it is")
                for nm in names:
                    cb.append(nm, nm)
                cur = chosen[i] if i < len(chosen) else None
                cb.set_active_id(cur if cur in names else "")
                cb.connect("changed", lambda w, n=n, i=i: set_setup(n, i, w.get_active_id() or None))
                cell.pack_start(cb, False, False, 0)
                cell.set_halign(Gtk.Align.START)
                row_cells.append(cell)
            row_cells_all.append((cells, row_cells))
            setups_rows.pack_start(r, False, False, 0)
        for cells, row_cells in row_cells_all:
            wrapped(cells, row_cells, max(1, (size["w"] or 600) - 120), 10)
        last = state["setup_rows"]
        btns = Gtk.Box(spacing=8)
        add_row = button("+  Add a screen", lambda: set_rows(last + 1))
        add_row.set_tooltip_text(f"Choose the layouts for when {last + 1} screens are connected")
        add_row.set_sensitive(last < MAX_SCREENS)
        btns.pack_start(add_row, False, False, 0)
        drop_row = button("−  Remove a screen", lambda: set_rows(last - 1))
        if last > max(1, n_now):
            drop_row.set_tooltip_text(f"Forget the layouts for {last} screens")
        else:
            drop_row.set_sensitive(False)                  # (not the row for the screens you have now)
            drop_row.set_tooltip_text("That's how many screens are connected now" if last == n_now and last > 1
                                      else "One screen is always there")
        btns.pack_start(drop_row, False, False, 0)
        setups_rows.pack_start(btns, False, False, 0)
        setups_rows.show_all()

    def set_rows(n):
        """Show rows up to n screens; a row taken away forgets the layouts chosen for it."""
        setups = state["d"].setdefault("setups", {})
        for k in [k for k in setups if int(k) > n]:
            setups.pop(k)
        state["d"]["setup_rows"] = n
        state["setup_rows"] = n
        SPOT.save(state["d"])
        fill_setups()

    def set_setup(n, i, name):
        setups = state["d"].setdefault("setups", {})
        lst = list(setups.get(str(n)) or [])
        lst += [None] * (n - len(lst))
        lst[i] = name
        setups[str(n)] = lst
        SPOT.save(state["d"])
        win.say(f"{n} screen{'s' if n > 1 else ''}: " + ", ".join(x or "as it is" for x in lst))

    def mini(lay, w=112):
        """A small map of a layout: the screen's shape, each orb at its spot."""
        sc = scr()
        W, H = max(1, sc["w"]), max(1, sc["h"])
        h = max(40, int(w * H / W))
        fx = Gtk.Fixed()
        fx.set_size_request(w, h)
        bg = Gtk.Box()
        bg.get_style_context().add_class("placescreen")
        bg.set_size_request(w, h)
        fx.put(bg, 0, 0)
        o, pad = 12, 4
        # the spots on an even 5 × 5 grid (at this size the real places, corners hugging the edge and sides at
        # quarters, bunch up at one end): along the top and bottom five apart, down each side three between
        step_x, step_y = (w - 2 * pad - o) / 4, (h - 2 * pad - o) / 4
        for spot, orb in lay.items():
            if spot == SPOT.CENTRE:
                fx.put(P.orb_icon(orb, o), int(round(pad + 2 * step_x)), int(round(pad + 2 * step_y)))
                continue
            edge, k = spot[0], int(spot[1:])
            col = {"t": k - 1, "b": k - 1, "l": 0, "r": 4}[edge]
            row = {"t": 0, "b": 4, "l": k, "r": k}[edge]
            if orb == SPOT.DOCK:                         # a pill across its three spots
                pill = Gtk.Box()
                pill.get_style_context().add_class("minidock")
                t = max(4, o - 4)
                if edge in "tb":
                    pill.set_size_request(int(2 * step_x + o), t)
                    fx.put(pill, int(round(pad + (col - 1) * step_x)), int(round(pad + row * step_y + (o - t) / 2)))
                else:
                    pill.set_size_request(t, int(2 * step_y + o))
                    fx.put(pill, int(round(pad + col * step_x + (o - t) / 2)), int(round(pad + (row - 1) * step_y)))
                continue
            fx.put(P.orb_icon(orb, o), int(round(pad + col * step_x)), int(round(pad + row * step_y)))
        return fx

    def fill_favs():
        tiles = []
        now = SPOT.layout(state["d"], state["screen"])
        favs_where.set_text("Layouts kept to use again. Click one to use it " +
                            ("on the screen chosen under Layout." if many and state["d"]["mode"] == "each"
                             else "on every screen." if many else "here."))
        for e in SPOT.favourites():
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            tile.pack_start(mini(e["layout"]), False, False, 0)
            nm = Gtk.Box(spacing=4)
            if e["builtin"] and e["name"].endswith(" (Default)"):
                two = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                two.pack_start(label(e["name"][:-len(" (Default)")]), False, False, 0)
                two.pack_start(label("Default", "sub"), False, False, 0)
                nm.pack_start(two, True, True, 0)
            else:
                nm.pack_start(label(e["name"]), True, True, 0)
            tile.pack_start(nm, False, False, 0)
            b = Gtk.Button()
            b.get_style_context().add_class("favtile")
            current = e["layout"] == now
            if current:
                b.get_style_context().add_class("current")
            b.set_tooltip_text(("In use" if current else "Use this layout") +
                               (" · the layout the orbs started with" if e["builtin"] else ""))
            b.add(tile)
            b.connect("clicked", lambda w, e=e: use_fav(e))
            cell = Gtk.Overlay()
            cell.add(b)
            if not e["builtin"]:
                x = Gtk.Button(label="×")
                x.get_style_context().add_class("chipx")
                x.set_halign(Gtk.Align.END)
                x.set_valign(Gtk.Align.END)                # (beside the name, clear of the little map)
                x.set_margin_bottom(6)
                x.set_margin_end(6)
                x.set_tooltip_text(f"Forget {e['name']}")
                x.connect("clicked", lambda w, e=e: forget_fav(e))
                cell.add_overlay(x)
            cell.set_halign(Gtk.Align.START)               # (each tile its own size, not stretched to fill)
            tiles.append(cell)
        add = Gtk.Button()
        add.get_style_context().add_class("favtile")
        add.get_style_context().add_class("favadd")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        plus = label("+", "favplus", xalign=0.5)
        plus.set_vexpand(True)
        inner.pack_start(plus, True, True, 0)
        inner.pack_start(label("Save this layout", xalign=0.5), False, False, 0)
        add.add(inner)
        same = next((e for e in SPOT.favourites() if e["layout"] == now), None)
        add.set_tooltip_text(f"This layout is saved as {same['name']}" if same else "Keep this layout as a favourite")
        add.connect("clicked", lambda w: name_fav(w, now))
        add.set_halign(Gtk.Align.START)
        tiles.append(add)
        fill_setups()
        # side by side from the left, as many to a line as the card has room for
        wrapped(favs, tiles, max(1, size["w"] or 420), 10)

    def use_fav(e):
        lay = dict(e["layout"])
        def do():
            if state["d"]["mode"] == "each":
                state["d"]["screens"][state["screen"]] = lay
            else:
                state["d"]["same"] = lay
        change(do, said=f"Layout: {e['name']}")

    def forget_fav(e):
        SPOT.remove_favourite(e["name"])
        for k, lst in (state["d"].get("setups") or {}).items():   # (no longer chosen for any number of screens)
            state["d"]["setups"][k] = [None if x == e["name"] else x for x in lst]
        SPOT.save(state["d"])
        fill_favs()
        win.say(f"Forgot the layout {e['name']}")

    def name_fav(btn, lay):
        pop = Gtk.Popover.new(btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in (box.set_margin_top, box.set_margin_bottom, box.set_margin_start, box.set_margin_end):
            m(10)
        box.pack_start(label("Name this layout", "rowlabel"), False, False, 0)
        entry = Gtk.Entry()
        entry.set_placeholder_text("e.g. Two screens, focus on the laptop")
        entry.set_width_chars(28)
        box.pack_start(entry, False, False, 0)
        err = label("", "sub", wrap=True)
        box.pack_start(err, False, False, 0)
        names = {e["name"].lower(): e for e in SPOT.favourites()}

        def save(*_):
            nm = entry.get_text().strip()
            if not nm:
                err.set_text("Give it a name")
                return
            if nm.lower() == SPOT.ORIGINAL.lower() or nm.lower() in SPOT.OLD_NAMES:
                err.set_text(f"That's the built-in layout's name ({SPOT.ORIGINAL}): pick another")
                return
            dup = next((e for e in SPOT.favourites() if e["layout"] == SPOT._clean(lay)
                        and e["name"].lower() != nm.lower()), None)
            if dup:
                err.set_text(f"This layout is already saved, as {dup['name']}")
                return
            if nm.lower() in names and not getattr(save, "sure", False):
                err.set_text(f"There's already a layout called {names[nm.lower()]['name']}: Save again to replace it")
                save.sure = True
                return
            SPOT.save_favourite(nm, lay)
            pop.popdown()
            fill_favs()
            win.say(f"Saved the layout {nm}")
        entry.connect("activate", save)
        entry.connect("changed", lambda *_: (setattr(save, "sure", False), err.set_text("")))
        row_ = Gtk.Box(spacing=8)
        row_.pack_end(button("Save", save, primary=True), False, False, 0)
        row_.pack_end(button("Cancel", lambda: pop.popdown()), False, False, 0)
        box.pack_start(row_, False, False, 0)
        pop.add(box)
        box.show_all()
        pop.popup()
        entry.grab_focus()

    def set_mode(*_):
        if watch["quiet"]:
            return
        state["d"]["mode"] = mode.get_active_id()
        if state["d"]["mode"] == "each":
            for x in state["screens"]:                 # each screen starts from the shared layout
                state["d"]["screens"].setdefault(x["key"], dict(state["d"]["same"]))
        SPOT.save(state["d"])
        fill_tabs()
        render()
        P.APPLY.changed(list(SPOT.ORBS))
    mode.connect("changed", set_mode)

    def fill_tabs():
        for c in tabs.get_children():
            tabs.remove(c)
        if not many or state["d"]["mode"] == "same":
            tabs.hide()
            return
        for x in state["screens"]:
            b = Gtk.Button(label=x["name"] + (" (main)" if x.get("primary") else ""))
            b.get_style_context().add_class("btn")
            if x["key"] == state["screen"]:
                b.get_style_context().add_class("pri")
            b.connect("clicked", lambda w, key=x["key"]: (state.update(screen=key), fill_tabs(), render()))
            tabs.pack_start(b, False, False, 0)
        tabs.show_all()

    def outside_change():
        """The orbs put the layout for this many screens in place: show it (and keep it, if you change more)."""
        watch["id"] = 0
        new = SPOT.load()
        if new != state["d"]:
            state["d"] = new
            watch["quiet"] = True                       # (setting the box isn't a change of yours)
            mode.set_active_id(new["mode"])
            watch["quiet"] = False
            fill_tabs()
            render()
        return False
    watch = {"id": 0, "quiet": False}
    try:
        from gi.repository import Gio
        mon = Gio.File.new_for_path(SPOT.PATH).monitor_file(Gio.FileMonitorFlags.NONE, None)
        mon.connect("changed", lambda *_: (watch["id"] and GLib.source_remove(watch["id"]),
                                           watch.update(id=GLib.timeout_add(400, outside_change))))
        pl._placement_monitor = mon                      # (kept as long as the card)
    except Exception:
        pass

    n = len(state["screens"])
    found.set_text(f"{n} screens found" if many else "1 screen found")
    fill_tabs()
    ensure_mission()
    render()
    def dock_info():
        """Where the dock really is, and whether it hides (its own auto-hide, not Always on screen)."""
        info = SPOT.dock_panel()
        if info:
            try:
                import launchpad_core as LCK
                h = LCK.dock_hiding()
                info["hides"] = h is not None and not h["always"]
            except Exception:
                pass
        return info
    P.in_background(dock_info, got_dock)                # (Plasma takes a moment)
    pl.connect("map", lambda *_: P.in_background(dock_info, got_dock))   # (again each time the page shows:
    return [pl, fav_card, scr_card]                     # Always on screen may have changed on Launchpad)


class WrapBox(Gtk.Box):
    """Lines of items (see wrapped in placement_cards) that ask for no more width than the widest item, so the
    window can get narrower; the lines are laid out again for the new width."""

    def __init__(self, spacing=0):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        self.narrowest = 0

    def do_get_preferred_width(self):
        nat = Gtk.Box.do_get_preferred_width(self)[1]
        return self.narrowest, max(self.narrowest, nat)

    def do_get_preferred_width_for_height(self, height):
        return self.do_get_preferred_width()            # (a scrolled page asks this way too)


def TH_ORB():
    try:
        import theme as TH
        return TH.ORB
    except Exception:
        return 44


def check_row(ok, what, note):
    """A doctor line: ✓ / ! / ✗, what, and the note."""
    b = Gtk.Box(spacing=10)
    b.get_style_context().add_class("row")
    name = {True: "check", None: "warn", False: "cross"}[ok]
    b.pack_start(P.Picture(P.icon_svg(name, width=2.6), 16), False, False, 0)
    b.pack_start(label(what, "rowlabel"), False, False, 0)
    n = label(note, "sub", wrap=True, xalign=1.0)
    n.set_max_width_chars(48)
    b.pack_end(n, False, False, 0)
    return b


# ------------------------------------------------------------------ Universe-all
MODIFIER_KEYS = {"Super_L", "Super_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R", "Meta_L",
                 "Meta_R", "ISO_Level3_Shift", "Hyper_L", "Hyper_R", "Caps_Lock", "Num_Lock"}
GDK_TO_KEY = {"Delete": "Del", "Insert": "Ins", "Page_Up": "PgUp", "Page_Down": "PgDown", "space": "Space",
              "Return": "Return", "Tab": "Tab", "BackSpace": "Backspace", "Print": "Print", "Pause": "Pause",
              "Home": "Home", "End": "End", "Left": "Left", "Up": "Up", "Right": "Right", "Down": "Down"}


CAPTURE = {"cancel": None, "acc": None}       # the shortcut being typed (one at a time), and Plasma's paused shortcuts


def _shortcuts_paused(on):
    """Plasma's own shortcuts pause while a new one is typed, so a combination it already uses reaches Orb-it
    (KDE's settings do the same). Always resumed: when typing ends, and if Orb-it closes meanwhile."""
    acc = CAPTURE.get("acc")
    if on and acc is None:
        acc = O.accel()
        if acc is not None and acc.block(True):
            CAPTURE["acc"] = acc
            import atexit
            atexit.register(lambda: CAPTURE["acc"] and CAPTURE["acc"].block(False))
    elif not on and acc is not None:
        acc.block(False)
        CAPTURE["acc"] = None


def key_part(win, ev):
    """One key of a shortcut: ("mod", "Meta"|"Ctrl"|"Alt"|"Shift"), ("key", "T"), or ("bad", its name)."""
    import re as _re
    keyval = ev.keyval
    km = Gdk.Keymap.get_for_display(win.get_display())
    ok, plain, *_ = km.translate_keyboard_state(ev.hardware_keycode, 0, ev.group)   # the key, not what Shift makes it
    if ok:
        keyval = plain
    name = Gdk.keyval_name(keyval) or ""
    mod = {"Super": "Meta", "Meta": "Meta", "Hyper": "Meta", "Control": "Ctrl", "Alt": "Alt",
           "Shift": "Shift", "ISO": "Alt"}.get(name.split("_")[0])
    if name in MODIFIER_KEYS or mod:
        return ("mod", mod) if mod else ("ignore", name)
    key = GDK_TO_KEY.get(name) or (name.upper() if len(name) == 1 and name.isprintable() else
                                   (name if _re.fullmatch(r"F\d{1,2}", name) else None))
    return ("key", key) if key else ("bad", name)


def capture_shortcut(win, which, title, kbd):
    """Click the shortcut, then hold the new keys: the box shows exactly what's held, pulsing. Held for 3 seconds
    unchanged, it asks before using them. Nothing held for 3 seconds (or Esc, or clicking it again): it stays as
    it was."""
    if CAPTURE["cancel"]:
        same = CAPTURE.get("kbd") is kbd
        CAPTURE["cancel"]()
        if same:
            return
    ctx = kbd.get_style_context()
    st = {"old": kbd.get_text(), "mods": set(), "main": None, "combo": None, "hold": 0, "idle": 0}
    order = ("Meta", "Ctrl", "Alt", "Shift")

    def timer(name, ms=None, fn=None):
        if st[name]:
            GLib.source_remove(st[name])
            st[name] = 0
        if ms:
            st[name] = GLib.timeout_add(ms, fn)

    def stop():
        timer("hold")
        timer("idle")
        win._key_capture = win._key_release_capture = None
        CAPTURE.update(cancel=None, kbd=None)
        ctx.remove_class("reading")
        _shortcuts_paused(False)

    def cancel():
        stop()
        ctx.remove_class("picked")
        kbd.set_text(st["old"])

    def gave_up():
        st["idle"] = 0
        cancel()
        win.say(f"No keys held: the shortcut stays {st['old']}")
        return False

    def held_long_enough():
        st["hold"] = 0
        text = st["combo"]
        stop()
        ctx.add_class("picked")
        kbd.set_text(text)
        confirm_shortcut(win, which, title, kbd, text, st["old"])
        return False

    def show():
        mods = [m for m in order if m in st["mods"]]
        if st["main"]:
            combo = "+".join(mods + [st["main"][1]])
            kbd.set_text(combo)
            if combo != st["combo"]:                   # a new combination: hold it 3 s from now
                st["combo"] = combo
                timer("hold", 3000, held_long_enough)
        else:
            kbd.set_text("+".join(mods + ["…"]) if mods else "Hold the new keys…")
            st["combo"] = None
            timer("hold")
        if st["mods"] or st["main"]:
            timer("idle")
        elif not st["idle"]:
            timer("idle", 3000, gave_up)                # nothing held for 3 s: no change

    def from_state(ev):                                 # what's down, as the event sees it (a release can be missed)
        held = {m for m, mask in (("Meta", Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK),
                                  ("Ctrl", Gdk.ModifierType.CONTROL_MASK), ("Alt", Gdk.ModifierType.MOD1_MASK),
                                  ("Shift", Gdk.ModifierType.SHIFT_MASK)) if ev.state & mask}
        return held

    def pressed(ev):
        kind, name = key_part(win, ev)
        st["mods"] = from_state(ev)
        if kind == "mod":
            st["mods"].add(name)
        elif kind == "key":
            st["main"] = (ev.hardware_keycode, name)
        elif kind == "bad":
            win.say(f"{name} can't be part of a shortcut")
        show()
        return True

    def released(ev):
        kind, name = key_part(win, ev)
        st["mods"] = from_state(ev)
        if kind == "mod":
            st["mods"].discard(name)
        elif st["main"] and ev.hardware_keycode == st["main"][0]:
            st["main"] = None
        show()
        return True

    ctx.remove_class("picked")
    ctx.add_class("reading")
    _shortcuts_paused(True)
    win._key_capture, win._key_release_capture = pressed, released
    CAPTURE.update(cancel=cancel, kbd=kbd)
    show()
    win.say(f"{title}: hold the new shortcut for 3 seconds · Esc leaves it as it was")


def confirm_shortcut(win, which, title, kbd, text, old):
    """The keys have settled: ask before using them, saying what else in KDE has them now."""
    ctx = kbd.get_style_context()
    done = {"applied": False}

    def back():
        if not done["applied"]:
            ctx.remove_class("picked")
            kbd.set_text(old)

    def checked(r):
        problem, owners = r if not isinstance(r, Exception) else (None, [])

        def lead(rest):
            """The keys, as a key box, starting the sentence; the rest of it beside."""
            line = Gtk.Box(spacing=8)
            keys = label(text, "kbd")
            keys.set_valign(Gtk.Align.START)
            line.pack_start(keys, False, False, 0)
            words = label(rest, "sheettext", wrap=True)
            words.set_max_width_chars(46)
            line.pack_start(words, True, True, 0)
            return line
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        note = label("", "sub", wrap=True)
        box.connect("destroy", lambda *_: back())
        if problem:
            rest = problem[len(text):].lstrip() if problem.startswith(text) else f"can't be used: {problem}"
            box.pack_start(lead(rest + ("" if rest.endswith(".") else ".")), False, False, 0)
            win.sheet("This shortcut can't be used", None, box, [])
            return
        go = button("Replace" if owners else "Use it", primary=True)

        def apply():
            go.set_sensitive(False)
            note.set_text(f"Setting {text}…")
            note.show()

            def result(r):
                ok, what = r if not isinstance(r, Exception) else (False, str(r))
                if ok:
                    done["applied"] = True
                    kbd.set_text(text)
                    win._close_sheet()
                    GLib.timeout_add(1500, lambda: (ctx.remove_class("picked"), False)[1])
                    win.say(f"Shortcut · {what}")
                    win.status.report()
                else:
                    note.set_text(what + ".")
                    go.set_sensitive(True)
            put = SHORTCUT_WAYS[which][1] if which in SHORTCUT_WAYS else O.set_shortcut
            P.in_background(lambda: put(which, text, override=bool(owners)), result)
        go.connect("clicked", lambda *_: apply())
        if owners:
            box.pack_start(lead(f"is already the shortcut for {owners[0]}. Use it for {title} instead? "
                                f"It comes off {owners[0].split(' (')[0]}."), False, False, 0)
            title_text = "Replace a KDE shortcut?"
        else:
            box.pack_start(lead(f"becomes the shortcut for {title}."), False, False, 0)
            title_text = "Use this shortcut?"
        box.pack_start(note, False, False, 0)
        win.sheet(title_text, None, box, [go])
        note.hide()
    chk = SHORTCUT_WAYS[which][0] if which in SHORTCUT_WAYS else O.shortcut_check
    P.in_background(lambda: chk(which, text), checked)


def dock_shortcut_check(_which, text):
    """Launchpad's shortcut (the split dock's own: it shows the dock and puts the keyboard on its icons), before
    setting it: as O.shortcut_check does for an orb."""
    import launchpad_core as LCK
    if LCK.own_dock():                                 # Orb-it's own dock: a shortcut like the orbs'
        return O.shortcut_check("dock", text)
    try:
        code = O.key_code(text)
    except ValueError as e:
        return str(e), []
    if not code & (O.MODS["meta"] | O.MODS["ctrl"] | O.MODS["alt"]):
        return f"{text} has no Meta, Ctrl or Alt: on its own it would stop that key working everywhere else", []
    for k, other in [(o[0], o[1]) for o in O.ORBS] + [("close", O.CLOSE_ALL[1])]:
        if O.key_code(O.shortcut_for(k)) == code:
            return f"{text} is already the shortcut for {other}", []
    import launchpad_core as LCK
    d = LCK.dock_shortcut()
    if d is None:
        return "The split dock wasn't found (or Plasma didn't answer)", []
    acc = O.accel()
    if acc is None:
        return None, []
    mine = f"activate widget {d['id']}"
    return None, [f"{action} ({comp})" for c, a, comp, action in acc.by_key(code) if a != mine]


def dock_shortcut_set(_which, text, override=False):
    """Give Launchpad (the split dock) this shortcut. (ok, what happened)."""
    import launchpad_core as LCK
    if LCK.own_dock():
        return O.set_shortcut("dock", text, override=override)
    d = LCK.dock_shortcut()
    if d is None:
        return False, "The split dock wasn't found"
    acc = O.accel()
    code = O.key_code(text)
    if acc is not None:
        mine = f"activate widget {d['id']}"
        owners = [o for o in acc.by_key(code) if o[1] != mine]
        if owners and not override:
            return False, f"{text} is already the shortcut for {owners[0][3]} ({owners[0][2]})"
        for c, a, _comp, _action in owners:            # taken over: it comes off what had it
            acc.set(c, [k for k in acc.keys(c, a) if k != code], a)
    got = LCK.set_dock_shortcut(text)
    if got is None:
        return False, "Plasma didn't answer"
    try:
        same = bool(got) and O.key_code(got) == code
    except ValueError:
        same = False
    if not same:
        return False, f"Plasma didn't take {text}: something else in KDE already uses it"
    return True, f"Launchpad: {text}"


SHORTCUT_WAYS = {"dock": (dock_shortcut_check, dock_shortcut_set)}    # (check, set) for what isn't an orb


def strip_card():
    """The line under a page's title, as on the orbs' pages: a card of a few things side by side."""
    box = Gtk.FlowBox()
    box.set_selection_mode(Gtk.SelectionMode.NONE)
    box.set_column_spacing(28)
    box.set_row_spacing(8)
    box.set_max_children_per_line(4)
    box.get_style_context().add_class("card")
    return box


def strip_dot():
    """A dot and its words (Running, 7 of 7 placed): (the box, the dot, the words)."""
    d = dot(GREEN)
    words = label("…")
    r = Gtk.Box(spacing=8)
    r.pack_start(d, False, False, 0)
    r.pack_start(words, False, False, 0)
    return r, d, words


def strip_pair(name, value):
    """Its name quiet, its value after: "Screens 2"."""
    return (f'<span foreground="#93a1ac">{GLib.markup_escape_text(name, -1)}</span> '
            f'{GLib.markup_escape_text(value, -1)}')


def strip_shortcut(change, tip="Click to change: hold the new keys for 3 seconds, then confirm"):
    """Shortcut and its key box at the end of the line; change(kbd) when it's clicked. (the box, the key box)."""
    sc = Gtk.Box(spacing=10)
    sc.pack_start(label("Shortcut", "sub"), False, False, 0)
    ev = Gtk.EventBox()
    ev.set_visible_window(False)
    kbd = label("Looking…", "kbd")
    ev.add(kbd)
    ev.set_tooltip_text(tip)
    ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
    ctx = kbd.get_style_context()
    ctx.add_class("kbdbtn")
    ev.connect("enter-notify-event", lambda *_: ctx.add_class("hover"))
    ev.connect("leave-notify-event", lambda *_: ctx.remove_class("hover"))
    ev.connect("button-press-event", lambda _w, e: (change(kbd), True)[1] if e.button == 1 else False)
    P.keyable(ev, ctx, lambda: change(kbd))          # Enter or Space on it, too
    sc.pack_start(ev, False, False, 0)
    sc.set_halign(Gtk.Align.END)
    return sc, kbd


def trajectory_strip():
    """Trajectory's line: what's placed on the main screen (the five orbs, Mission Control and Launchpad), same or
    separate layouts, screens, the favourite in use. (the card, show(): reads them again)."""
    import placement as SPOT
    box = strip_card()
    r, d, placed_l = strip_dot()
    mode_l, screens_l, fav_l = label(""), label("", markup=True), label("", markup=True)
    fav_l.set_ellipsize(Pango.EllipsizeMode.END)
    fav_l.set_max_width_chars(28)
    for w in (r, mode_l, screens_l, fav_l):
        box.add(w)
    for ch in box.get_children():
        ch.set_can_focus(False)
    st = {"dock": None, "n": 0}                         # the dock found by Plasma (asked in the background)

    def count():
        n, total = st["n"] + (1 if st["dock"] else 0), len(SPOT.PLACEABLE) + 1
        d.set_color(GREEN if n == total else AMBER)
        placed_l.set_text(f"{n} of {total} placed")
        r.set_tooltip_text("The five orbs, Mission Control and Launchpad" +
                           ("" if st["dock"] else " · Launchpad: no split dock found running"))

    def got_dock(info):
        st["dock"] = None if isinstance(info, Exception) else info
        count()

    def show():
        try:
            data = SPOT.load()
            scr = SPOT.screens() or []
            main = next((s for s in scr if s.get("primary")), scr[0] if scr else None)
            lay = SPOT.layout(data, main["key"] if main else "")
            st["n"] = len({o for o in lay.values() if o in SPOT.PLACEABLE})
            fav = next((e["name"] for e in SPOT.favourites() if e["layout"] == lay), None)
        except Exception:
            return
        count()
        P.in_background(SPOT.dock_panel, got_dock)      # (Plasma takes a moment)
        mode_l.set_text("Same on every screen" if data.get("mode") != "each" else "Each screen separately")
        screens_l.set_markup(strip_pair("Screens", str(max(1, len(scr)))))
        fav_l.set_markup(strip_pair("Layout", fav[:-len(" (Default)")] if fav and fav.endswith(" (Default)")
                                    else fav or "not saved"))
    show()
    return box, show


def launchpad_strip(win):
    """Launchpad's line: the dock running, whether it hides, where it is, and Launchpad's shortcut (it shows the
    dock and puts the keyboard on its icons: click it to change it). (the card, show(): asks Plasma again, in the
    background)."""
    import placement as SPOT
    import launchpad_core as LCK
    box = strip_card()
    r, d, run_l = strip_dot()
    hide_l, where_l = label(""), label("", markup=True)
    sc, kbd = strip_shortcut(lambda k: capture_shortcut(win, "dock", "Launchpad", k))
    for w in (r, hide_l, where_l, sc):
        box.add(w)
    for ch in box.get_children():
        ch.set_can_focus(False)

    def ask():
        return LCK.dock_hiding(), SPOT.dock_panel(), LCK.dock_shortcut()

    def got(res):
        if isinstance(res, Exception):
            return
        h, panel, dsc = res
        d.set_color(GREEN if h is not None else RED)
        run_l.set_text("Running" if h is not None else "Not running")
        hide_l.set_text("—" if h is None else "Always on screen" if h["always"] else "Hides until you point at it")
        spot = (panel or {}).get("spot")
        where_l.set_markup(strip_pair("Where", SPOT.DOCK_NAMES.get(spot, "—").capitalize() if spot else "—"))
        if CAPTURE.get("kbd") is not kbd:              # (not while a new one is being held)
            kbd.set_text((dsc or {}).get("shortcut") or ("None" if dsc else "—"))
            kbd.get_parent().set_tooltip_text(
                "Shows the dock and puts the keyboard on its icons. Click to change: hold the new keys for 3 "
                "seconds, then confirm" if dsc else "No split dock found running")

    def show():
        P.in_background(ask, got)
    show()
    return box, show


def shortcut_box(win, which, title):
    """The shortcut as it is: click it to change it."""
    ev = Gtk.EventBox()
    ev.set_visible_window(False)
    kbd = label(O.shortcut_for(which), "kbd")
    ev.add(kbd)
    ev.set_tooltip_text("Click to change: hold the new keys for 3 seconds, then confirm")
    ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
    ctx = kbd.get_style_context()
    ctx.add_class("kbdbtn")
    ev.connect("enter-notify-event", lambda *_: ctx.add_class("hover"))
    ev.connect("leave-notify-event", lambda *_: ctx.remove_class("hover"))
    ev.connect("button-press-event", lambda _w, e: (capture_shortcut(win, which, title, kbd), True)[1]
               if e.button == 1 else False)
    P.keyable(ev, ctx, lambda: capture_shortcut(win, which, title, kbd))     # Enter or Space on it, too
    return ev, kbd


def orbs_on_screen(win):
    """Universe-all, Visibility: a switch for each orb. Off, the orb doesn't show while closed; its shortcut still
    opens it at its spot on the Trajectory map, and it goes again once closed (orb_fade: "hidden_orbs").
    Mission Control's is its "Orb always on screen" (Mission Control → Look)."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_margin_top(6)
    box.pack_start(label("Orb visibility", "rowlabel"), False, False, 0)
    box.pack_start(label("Off: the orb stays out of sight until you press its shortcut, and opens at its spot on the "
                         "Trajectory map. It also shows while it needs you, and goes again once that's over.", "sub",
                         wrap=True), False, False, 0)
    names = {"inbox": "Inbox", "system": "System", "workspace": "Workspace", "time": "Time", "focus": "Focus"}

    def hidden_now():
        h = THEME.read().get("hidden_orbs")
        return [o for o in h if o in names] if isinstance(h, list) else []

    def line(key, title, sw, sub=None):
        r = Gtk.Box(spacing=10)
        r.pack_start(P.orb_icon(key, 22), False, False, 0)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t.pack_start(label(title), False, False, 0)
        if sub is not None:
            t.pack_start(sub, False, False, 0)
        t.set_valign(Gtk.Align.CENTER)
        r.pack_start(t, True, True, 0)
        sw.set_valign(Gtk.Align.CENTER)
        r.pack_end(sw, False, False, 0)
        box.pack_start(r, False, False, 0)

    for key, title in names.items():
        sw = Gtk.Switch()
        sw.set_active(key not in hidden_now())

        def flip(w, _p, key=key, title=title):
            h = [o for o in hidden_now() if o != key] + ([] if w.get_active() else [key])
            THEME.set("hidden_orbs", [o for o in names if o in h])
            win.say(f"{title} shows on screen" if w.get_active() else
                    f"{title} is out of sight until you press its shortcut")
        sw.connect("notify::active", flip)
        line(key, title, sw)

    # Mission Control: the launcher's orb (its "Orb always on screen")
    try:
        import mission_core as MCK
        cfg = MCK.load()
    except Exception:
        MCK, cfg = None, None
    if MCK is not None and cfg is not None:
        sw = Gtk.Switch()
        sw.set_active(bool(cfg.get("orb_always")) and cfg.get("bar_orb", True))
        sub = label("" if cfg.get("bar_orb", True) else "Needs Opens as an orb (Mission Control → Look)", "sub")
        sw.set_sensitive(cfg.get("bar_orb", True))

        def mc_flip(w, _p):
            c = MCK.load()
            c["orb_always"] = w.get_active()
            MCK.save(c)
            win.say("Mission Control's orb shows on screen" if w.get_active() else
                    "Mission Control is out of sight until you press its shortcut")
        sw.connect("notify::active", mc_flip)
        line("mission", "Mission Control", sw, sub if not cfg.get("bar_orb", True) else None)
    return box


def universe(win):
    pg = page_box()
    pg.pack_start(header("all", "Universe-all", "Settings every orb shares. A change here applies to the whole ecosystem."),
                  False, False, 0)
    pg.pack_start(universe_strip(win), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)

    # Style
    st = card("Style")
    try:
        import system_colors as SC          # orbs/common: the orbs' colours from your KDE colour scheme
    except Exception:
        SC = None
    mode = Gtk.ComboBoxText()
    for v, text in (("light", "Light"), ("dark", "Dark"), ("system", "Follow system")):
        mode.append(v, text)
    cur_mode = THEME.read().get("mode")
    mode.set_active_id(cur_mode if cur_mode in ("light", "dark", "system") else "dark")
    mr = row("Light or dark", None, mode)

    def mode_chosen(w):
        v = w.get_active_id()
        if busy[0] or not v or v == (THEME.read().get("mode") or "dark"):
            return
        if v == "system" and sync.get_active():
            st._sync_off(wait=True)                  # following KDE's light or dark: no longer setting it
        THEME.set("mode", v)
        win.say({"light": "Light mode", "dark": "Dark mode", "system": "Light or dark, as KDE is"}[v]
                + " · the orbs restart to show it")
    mode.connect("changed", mode_chosen)
    st.pack_start(mr, False, False, 0)
    follow = Gtk.Switch()
    follow.set_active(bool(THEME.read().get("follow_system")))
    fr = row("Follow system theme", None, follow)
    st.pack_start(fr, False, False, 0)
    try:
        import kde_push as KP               # orbs/common: this style, pushed to KDE as a colour scheme
    except Exception:
        KP = None
    try:
        import app_themes as AT             # orbs/common: and to the apps with colours of their own
    except Exception:
        AT = None
    try:
        import recipe_agent as RA           # orbs/common: an agent writes a recipe for another app
    except Exception:
        RA = None
    try:
        import lines_colors as LC           # orbs/common: Lines icons in the style's colours
    except Exception:
        LC = None
    sync = Gtk.Switch()
    sync.set_active(bool(KP and KP.is_on()))
    syr = row("Keep KDE in sync", "Your apps, panels, and title bars take this style", sync)
    st.pack_start(syr, False, False, 0)
    if KP is None:
        sync.set_sensitive(False)
    flow = Gtk.FlowBox()
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_max_children_per_line(3)
    flow.set_min_children_per_line(3)
    flow.set_column_spacing(8)
    flow.set_row_spacing(8)
    flow.set_homogeneous(True)
    current = tuple(THEME.color(k, d) for k, d in zip(("teal", "blue", "heading", "card"),
                                                       ("#3fd6d0", "#4fb3ff", "#8ec5fc", "#182127")))
    # a radio group always has one chosen: this one is never shown, and is the one chosen while your
    # colours aren't one of the styles (your own, the orbs' defaults, or a style from before)
    group = Gtk.RadioButton()
    group.set_active(True)
    busy = [False]
    preset_dot_rows = []

    def preset_dots(cols, name):
        """A style's dots: its accents, headings and cards; in light mode, the light version of them."""
        TH = getattr(M, "TH", None)                  # orbs/common/theme.py, as Orb-it loaded it
        if TH is not None and getattr(TH, "LIGHT", False):
            lp = TH.light_palette({**TH.DEFAULT_COLORS, **dict(zip(M.PRESET_KEYS, cols))}, TH.LOOK, name)
            return lp["teal"], lp["blue"], lp["heading"], lp["background"]
        return cols[:4]

    def redot():
        for dots, cols, name in preset_dot_rows:
            for d, c in zip(dots.get_children(), preset_dots(cols, name)):
                d.set_color(c)
        return False
    P.THEME_LISTENERS.append(lambda: GLib.idle_add(redot))      # after Orb-it has taken the new mode
    flow_buttons = []                                # every style tile (planets, then yours)

    def customs():
        """Your own themes: [{"name", "colors"}] (theme.json custom_themes)."""
        out = []
        for t in THEME.read().get("custom_themes") or []:
            if isinstance(t, dict) and isinstance(t.get("name"), str) and isinstance(t.get("colors"), dict):
                out.append(t)
        return out

    def tile(name, cols, custom=None):
        rb = Gtk.RadioButton.new_from_widget(group)
        rb.set_mode(False)
        rb.get_style_context().add_class("preset")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        dots = Gtk.Box(spacing=0)
        for c in preset_dots(cols, name):            # the accents, headings and cards, as they look now
            d = dot(c, 14)
            d.set_margin_end(2)
            dots.pack_start(d, False, False, 0)
        preset_dot_rows.append((dots, cols, name))
        inner.pack_start(dots, False, False, 0)
        inner.pack_start(label(name), False, False, 0)
        rb.add(inner)
        rb.cols, rb.style_name, rb.custom = cols, name, custom

        def chosen(w):
            if not w.get_active() or busy[0]:
                return
            if follow.get_active():                  # a style picked: no longer following the system's
                stop_following(keep_colors=True)
            if w.custom is not None:                 # your theme: all its colours
                THEME.set_colors(dict(w.custom["colors"]), w.style_name, replace=True,
                                 workspace=w.custom.get("workspace_colors"))
            else:                                    # a planet: its five, the rest the orbs' own
                five = cols if len(cols) == 5 else (*cols, M._darker(cols[3]))
                THEME.set_colors(dict(zip(M.PRESET_KEYS, five)), w.style_name, replace=True)
            show_mine()
            win.say(f"Style: {w.style_name} · the orbs restart to show it")
        rb.connect("toggled", chosen)
        return rb

    def fill_tiles():
        """The style tiles: the planets, your themes, then New theme. The one you're using is chosen."""
        busy[0] = True
        for ch in flow.get_children():
            flow.remove(ch)
        del flow_buttons[:]
        del preset_dot_rows[:]
        d = THEME.read()
        style = d.get("style") or ""
        cur = tuple((THEME.color(k, dflt) or "").lower() for k, dflt in
                    zip(("teal", "blue", "heading", "card"), ("#3fd6d0", "#4fb3ff", "#8ec5fc", "#182127")))
        group.set_active(True)
        for name, cols in M.PRESETS:
            flow_buttons.append(tile(name, cols))
        for t in customs():
            c = t["colors"]
            cols = tuple(c.get(k) or M.TH.DEFAULT_COLORS.get(k, "#000000") for k in M.PRESET_KEYS)
            flow_buttons.append(tile(t["name"], cols, t))
        mine = [b for b in flow_buttons if b.style_name == style and style]
        match = mine or [b for b in flow_buttons if b.custom is None
                         and tuple(c.lower() for c in b.cols[:4]) == cur]
        if match:
            match[0].set_active(True)
        for b in flow_buttons:
            flow.add(b)
        newt = Gtk.Button(label="New theme")
        newt.get_style_context().add_class("preset")
        newt.set_tooltip_text("A theme of your own, starting from the colours you have now")
        newt.connect("clicked", lambda *_: open_editor(None))
        flow.add(newt)
        flow.show_all()
        busy[0] = False
        return False
    fill_tiles()
    st.pack_start(flow, False, False, 0)

    # your theme, when it's the one in use: edit or delete it
    mine_row = Gtk.Box(spacing=10)
    mine_lbl = label("", "sub")
    mine_row.pack_start(mine_lbl, True, True, 0)
    mine_edit = button("Edit")
    mine_del = button("Delete", cls="danger")
    mine_row.pack_end(mine_del, False, False, 0)
    mine_row.pack_end(mine_edit, False, False, 0)
    mine_row.set_no_show_all(True)
    st.pack_start(mine_row, False, False, 0)

    def current_custom():
        style = THEME.read().get("style") or ""
        return next((t for t in customs() if t["name"] == style), None)

    def show_mine():
        t = current_custom()
        if t is None or editor[0] is not None:
            mine_row.hide()
            mine_row.set_no_show_all(True)
            return
        mine_lbl.set_text(f"{t['name']} is one of your themes")
        mine_row.set_no_show_all(False)
        mine_row.show_all()
    mine_edit.connect("clicked", lambda *_: current_custom() and open_editor(current_custom()))

    def delete_theme(t):
        def go():
            d = THEME.read()
            d["custom_themes"] = [x for x in customs() if x["name"] != t["name"]]
            if d.get("style") == t["name"]:
                d["style"] = ""                      # its colours stay until you pick another style
            THEME._write(d)
            close_editor(keep=True)
            fill_tiles()
            show_mine()
            win.say(f"{t['name']} deleted")
        win.confirm(f"Delete {t['name']}?", "It's gone from your styles. The colours you have now stay until you "
                    "pick another style.", "Delete", go, danger=True)
    mine_del.connect("clicked", lambda *_: current_custom() and delete_theme(current_custom()))

    # ---- the theme editor: every colour the orbs use, starting from the current ones, shown live in Orb-it
    COLOUR_NAMES = [("teal", "Main accent"), ("blue", "Second accent"), ("heading", "Headings"),
                    ("card", "Cards"), ("background", "Background"), ("text", "Text"),
                    ("card_hover", "Cards under the mouse"), ("grey", "Quiet text"),
                    ("slider", "Sliders and today"), ("green", "Green: running, good"),
                    ("amber", "Amber: waiting, warnings"), ("red", "Red: problems"),
                    ("orange", "Orange: temperature"), ("pink", "Pink: focus timer"), ("purple", "Purple"),
                    ("lime", "Lime"), ("rose", "Rose")]
    editor = [None]                                  # the open editor's box
    ed_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    st.pack_start(ed_holder, False, False, 0)

    def close_editor(keep=False):
        if editor[0] is not None:
            ed_holder.remove(editor[0])
            editor[0] = None
        if not keep:
            win.restyle()                            # back to the saved colours
        show_mine()

    def open_editor(existing):
        close_editor(keep=True)
        raw = dict(M.TH.DEFAULT_COLORS)
        raw.update({k: v.lower() for k, v in ((existing or {}).get("colors")
                                              or THEME.read().get("colors") or {}).items()
                    if k in raw and isinstance(v, str) and len(v) == 7})
        work = dict(raw)
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        ed.get_style_context().add_class("inner")
        ed.pack_start(label(f"Editing {existing['name']}" if existing else
                            "New theme · it starts from the colours you have now", "h"), False, False, 0)
        name = Gtk.Entry()
        name.set_placeholder_text("Theme name")
        name.get_style_context().add_class("txt")
        if existing:
            name.set_text(existing["name"])
        ed.pack_start(row("Name", None, name), False, False, 0)
        ed.pack_start(label("Orb-it shows your colours as you pick them; the orbs (and KDE, if you keep it in "
                            "sync) take them when you save. Light mode is worked out from them.", "sub", wrap=True),
                      False, False, 0)
        grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        timer = [0]

        def preview():
            timer[0] = 0
            win.preview_colors(work, name.get_text().strip())
            return False

        def changed(key, value):
            work[key] = value
            if timer[0]:
                GLib.source_remove(timer[0])
            timer[0] = GLib.timeout_add(120, preview)

        def make_picker(value, on_pick, size=22):
            """A round swatch that opens GTK's colour chooser (with a way back from its "+" editor).
            on_pick(hex) when a colour is chosen. (button, swatch, chooser)"""
            sw = Gtk.Button()
            sw.set_relief(Gtk.ReliefStyle.NONE)
            sw.set_tooltip_text("Pick a colour")
            dd = dot(value, size, ring=True)
            sw.add(dd)
            pop = Gtk.Popover.new(sw)
            chooser = Gtk.ColorChooserWidget()
            chooser.set_use_alpha(False)
            rgba = Gdk.RGBA()
            rgba.parse(value)
            chooser.set_rgba(rgba)
            chooser.set_property("show-editor", False)
            pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            for m in (pbox.set_margin_start, pbox.set_margin_end, pbox.set_margin_top, pbox.set_margin_bottom):
                m(8)
            pbox.pack_start(chooser, True, True, 0)
            pbar = Gtk.Box(spacing=8)
            back = button("‹ Swatches", lambda ch=chooser: ch.set_property("show-editor", False))
            back.set_tooltip_text("Back to the ready-made styles")
            pbar.pack_start(back, False, False, 0)
            pbar.pack_end(button("Done", lambda p=pop: p.popdown(), primary=True), False, False, 0)
            pbox.pack_start(pbar, False, False, 0)
            pop.add(pbox)
            pbox.show_all()
            back.set_no_show_all(True)
            back.hide()
            # GTK's chooser has no way back from its "+" editor: this button is it (shown only there)
            chooser.connect("notify::show-editor", lambda ch, _p, b=back: b.set_visible(ch.get_property("show-editor")))
            sw.popover, sw.chooser = pop, chooser
            cur = [value]

            def open_pop(_b):
                chooser.set_property("show-editor", False)    # it always opens on the swatches
                pop.popup()
            sw.connect("clicked", open_pop)

            def picked(ch, _p):
                c = ch.get_rgba()
                v = "#%02x%02x%02x" % (round(c.red * 255), round(c.green * 255), round(c.blue * 255))
                if v != cur[0]:
                    cur[0] = v
                    dd.set_color(v)
                    on_pick(v)
            chooser.connect("notify::rgba", picked)
            chooser.connect("color-activated", lambda ch, _c: (picked(ch, None), pop.popdown()))
            pop.connect("closed", lambda _p: picked(chooser, None))     # what's chosen when it closes

            def set_value(v):
                cur[0] = v
                dd.set_color(v)
                r = Gdk.RGBA()
                r.parse(v)
                chooser.set_rgba(r)
            sw.set_value = set_value
            return sw, dd, chooser

        for i, (key, title) in enumerate(COLOUR_NAMES):
            hexe = Gtk.Entry()
            hexe.set_width_chars(8)
            hexe.set_max_length(7)
            hexe.set_text(work[key])
            hexe.get_style_context().add_class("txt")
            hexe.colour_key = key
            hexe.get_accessible().set_name(title)
            sw, dd, chooser = make_picker(work[key], lambda v, key=key, hexe=hexe: (hexe.set_text(v), changed(key, v)))
            sw.colour_key = key

            def typed(e, key=key, sw=sw):
                v = e.get_text().strip().lower()
                if not v.startswith("#"):
                    v = "#" + v
                if len(v) == 7 and all(ch in "0123456789abcdef" for ch in v[1:]) and v != work[key]:
                    sw.set_value(v)
                    changed(key, v)
                    refresh_ws()                          # workspace colours you haven't set follow these
            hexe.connect("changed", typed)
            grid.attach(sw, 0, i, 1, 1)                     # one list: it fits any column width
            lb = label(title)
            lb.set_hexpand(True)
            grid.attach(lb, 1, i, 1, 1)
            grid.attach(hexe, 2, i, 1, 1)
        ed.pack_start(grid, False, False, 0)

        # one colour per workspace (the Workspace orb's previews and dots), starting from the theme's own
        saved_ws = [c.lower() for c in ((existing or {}).get("workspace_colors") if existing
                                        else THEME.read().get("workspace_colors")) or []
                    if isinstance(c, str) and len(c) == 7]
        n_ws = max(P._workspaces[0], len(saved_ws), 1)
        WS_NAMES = ("blue", "green", "amber", "rose", "purple", "teal", "orange", "lime", "pink")
        ws = [saved_ws[i] if i < len(saved_ws) else work[WS_NAMES[i % len(WS_NAMES)]] for i in range(n_ws)]
        ws_set = [i < len(saved_ws) for i in range(n_ws)]          # set by you (else it follows the colours above)
        ed.pack_start(label("Workspace colours", "rowlabel"), False, False, 0)
        ed.pack_start(label("One per workspace, if left unchanged they will follow the colours above.", "sub",
                            wrap=True), False, False, 0)
        wflow = Gtk.FlowBox()
        wflow.set_selection_mode(Gtk.SelectionMode.NONE)
        wflow.set_max_children_per_line(10)
        wflow.set_min_children_per_line(3)
        wflow.set_column_spacing(6)
        wflow.set_row_spacing(6)
        ws_pickers = []
        for i in range(n_ws):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

            def wpick(v, i=i):
                ws[i], ws_set[i] = v, True
                ws_pickers[i][0].set_tooltip_text(f"Workspace {i + 1}: {v}")
            sw, _dd, _ch = make_picker(ws[i], wpick, size=26)
            sw.set_tooltip_text(f"Workspace {i + 1}: {ws[i]}")
            sw.ws_index = i
            cell.pack_start(sw, False, False, 0)
            nl = label(str(i + 1), "sub", xalign=0.5)
            cell.pack_start(nl, False, False, 0)
            wflow.add(cell)
            ws_pickers.append((sw,))
        ed.pack_start(wflow, False, False, 0)

        def refresh_ws():
            for i in range(n_ws):
                if not ws_set[i]:
                    ws[i] = work[WS_NAMES[i % len(WS_NAMES)]]
                    ws_pickers[i][0].set_value(ws[i])
                    ws_pickers[i][0].set_tooltip_text(f"Workspace {i + 1}: {ws[i]}")
        err = label("", "sub")
        ed.pack_start(err, False, False, 0)

        def save():
            nm = " ".join(name.get_text().split())
            taken = {n.lower() for n, _c in M.PRESETS} | {t["name"].lower() for t in customs()
                                                          if not existing or t["name"] != existing["name"]}
            if not nm:
                err.set_text("Give it a name")
                name.grab_focus()
                return
            if nm.lower() in taken:
                err.set_text(f"There's already a style called {nm}")
                name.grab_focus()
                return
            d = THEME.read()
            entry = {"name": nm, "colors": dict(work)}
            wsl = list(ws) if any(ws_set) else None
            if wsl:
                entry["workspace_colors"] = wsl
            lst = [t for t in customs() if not existing or t["name"] != existing["name"]]
            at = next((i for i, t in enumerate(customs()) if existing and t["name"] == existing["name"]), len(lst))
            lst.insert(min(at, len(lst)), entry)
            d["custom_themes"] = lst
            if follow.get_active():
                stop_following(keep_colors=True)
                d = dict(THEME.read(), custom_themes=lst)
            d["colors"], d["style"] = dict(work), nm
            if wsl:
                d["workspace_colors"] = wsl
            else:
                d.pop("workspace_colors", None)
            THEME._write(d)                          # the orbs restart in it (and KDE takes it, if in sync)
            close_editor(keep=True)
            fill_tiles()
            show_mine()
            win.say(f"Saved {nm} · the orbs restart to show it")

        btns = Gtk.Box(spacing=10)
        if existing:
            btns.pack_start(button("Delete", lambda: delete_theme(existing), cls="danger"), False, False, 0)
        btns.pack_end(button("Save theme", save, primary=True), False, False, 0)
        btns.pack_end(button("Cancel", lambda: close_editor()), False, False, 0)
        ed.pack_start(btns, False, False, 0)
        editor[0] = ed
        ed_holder.pack_start(ed, False, False, 0)
        ed.show_all()
        mine_row.hide()
        mine_row.set_no_show_all(True)
        name.grab_focus()

    # ---- Follow system theme (orbs/common/system_colors.py)
    def show_follow():
        if (SC.scheme() if SC else None) is None:        # no KDE colour scheme found (~/.config/kdeglobals)
            follow.set_sensitive(follow.get_active())

    def start_following():
        d = THEME.read()
        if not d.get("follow_system"):
            d["colors_before_follow"] = {k: v for k, v in (d.get("colors") or {}).items() if k in M.PRESET_KEYS}
        d["follow_system"] = True
        if "style" in d:
            d["style_before_follow"] = d["style"]
        d["style"] = ""                              # KDE's colours: none of the styles
        d["colors"] = {**(d.get("colors") or {}), **SC.palette()}
        THEME._write(d)                              # the orbs restart in these colours; Orb-it restyles now
        busy[0] = True
        group.set_active(True)                       # none of the styles is chosen
        busy[0] = False
        win.say("Following your KDE colours · the orbs restart to show them")

    def stop_following(keep_colors=False):
        d = THEME.read()
        before = d.pop("colors_before_follow", None)
        style_before = d.pop("style_before_follow", "")
        d["follow_system"] = False
        if not keep_colors:                          # back to the style you had
            colors = {k: v for k, v in (d.get("colors") or {}).items() if k not in M.PRESET_KEYS}
            colors.update(before or {})
            d["colors"] = colors
            d["style"] = style_before
        THEME._write(d)
        busy[0] = True
        follow.set_active(False)
        busy[0] = False
        if not keep_colors:
            cur = tuple((THEME.color(k, "") or "").lower() for k in ("teal", "blue", "heading", "card"))
            for rb in flow_buttons:
                if tuple(c.lower() for c in rb.cols[:4]) == cur:
                    busy[0] = True
                    rb.set_active(True)
                    busy[0] = False
            win.say("Back to your style · the orbs restart to show it")
        show_follow()

    def toggled(w, _p):
        if busy[0] or SC is None:
            return
        if w.get_active() and getattr(st, "_sync_off", None) and sync.get_active():
            st._sync_off(wait=True)                  # KDE's colours to the orbs: no longer the other way
        start_following() if w.get_active() else stop_following()
        show_follow()
    follow.connect("notify::active", toggled)
    show_follow()
    show_mine()

    # while Orb-it is open, a change of KDE colours shows here at once (an orb restarts the others)
    def kde_changed(_m, f, _o, _e):
        if f is None or f.get_basename() != "kdeglobals":
            return
        if getattr(st, "_kde_timer", 0):
            GLib.source_remove(st._kde_timer)

        def go():
            st._kde_timer = 0
            if SC and follow.get_active():
                if SC.sync():
                    P.theme_changed()
            if SC and THEME.read().get("mode") == "system":
                P.theme_changed()                    # light or dark, as the scheme now is
            show_follow()
            return False
        st._kde_timer = GLib.timeout_add(1500, go)
    if SC is not None:
        try:
            from gi.repository import Gio
            st._kde_mon = Gio.File.new_for_path(os.path.dirname(SC.KDEGLOBALS)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
            st._kde_mon.connect("changed", kde_changed)
        except GLib.Error:
            pass
    font = Gtk.ComboBoxText()
    fams = sorted({f.get_name() for f in win.get_pango_context().list_families()})
    pick = [f for f in ("Noto Sans", "Inter", "Fira Sans", "Ubuntu", "Cantarell", "Open Sans", "Source Sans 3",
                        "Roboto", "Lato", "IBM Plex Sans", "DejaVu Sans") if f in fams] or ["Noto Sans"]
    cur_font = THEME.get("font")
    if cur_font not in pick:
        pick.insert(0, cur_font)
    for f in pick:
        font.append_text(f)
    font.set_active(pick.index(cur_font))
    font.connect("changed", lambda w: THEME.set("font", w.get_active_text()))
    st.pack_start(row("Font", None, font), False, False, 0)

    # ---- Keep KDE in sync (orbs/common/kde_push.py)
    pushed = [None]                                  # what KDE has from us now (colours, light)

    def in_background(fn, done):
        import threading

        def run():
            try:
                res = fn()
            except Exception as e:                   # never a reason for Orb-it to fall over
                res = (False, f"KDE sync: {e}")
            GLib.idle_add(lambda: (done(res), False)[1])
        threading.Thread(target=run, daemon=True).start()

    def push_now():
        st._push_timer = 0
        TH = getattr(M, "TH", None)
        if KP is None or TH is None or not KP.is_on():
            return False
        sig = (tuple(sorted(TH.COLORS.items())), bool(TH.LIGHT))
        if sig == pushed[0]:
            return False
        pushed[0] = sig
        title = f"Orb-it {TH.STYLE or 'style'} ({'light' if TH.LIGHT else 'dark'})"
        colors, light = dict(TH.COLORS), bool(TH.LIGHT)

        def both():
            ok, msg = KP.push(colors, light, title)
            if LC is not None:
                LC.apply(colors)                     # against KDE's new window colour
            if AT is not None:
                res = AT.push(colors, light)
                done = sum(1 for _n, good, _m in res if good)
                failed = [n for n, good, _m in res if not good]
                if res:
                    msg += f" · {done} app{'s' if done != 1 else ''} too"
                if failed:
                    msg += " (couldn't: " + ", ".join(failed) + ")"
            return ok, msg

        def done_(r):
            win.say(r[1])
            render_apps()
            offer_restart()
        in_background(both, done_)
        return False

    def offer_restart():
        """Open apps that only take the new style when restarted (Zen, Obsidian): offer to restart them."""
        if AT is None or not hasattr(AT, "restart_candidates"):
            return

        def look():
            try:
                return True, AT.restart_candidates()
            except Exception:
                return True, []

        def got(r):
            cands = r[1] or []
            if not cands:
                return
            names = sorted({c["name"] for c in cands})
            text = (" and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1])

            def go():
                win.say(f"Restarting {text}…")
                in_background(lambda: (True, AT.restart(cands)),
                              lambda rr: win.say(" · ".join(f"{n}: {m}" for n, _ok, m in rr[1]) or "Done", 6))
            win.offer(f"Restart {text} to show the new style?", "Restart", go, secs=6)
        in_background(look, got)

    def push_soon():
        if KP is None or not KP.is_on():
            return False
        if getattr(st, "_push_timer", 0):
            GLib.source_remove(st._push_timer)
        st._push_timer = GLib.timeout_add(700, push_now)     # after Orb-it has taken the new style
        return False
    P.THEME_LISTENERS.append(lambda: GLib.idle_add(push_soon))

    def sync_off(wait=False):
        """wait: put KDE's colours back before returning (Follow system theme reads them next)."""
        busy[0] = True
        sync.set_active(False)
        busy[0] = False
        pushed[0] = None
        if KP is not None and KP.is_on():
            def off():
                ok, msg = KP.turn_off()
                if AT is not None:
                    res = AT.restore()
                    if res:
                        msg += f" · {sum(1 for _n, g, _m in res if g)} apps back to their own colours"
                return ok, msg
            if wait:
                try:
                    win.say(off()[1])
                except Exception as e:
                    win.say(f"KDE sync: {e}")
                render_apps()
            else:
                in_background(off, lambda r: (win.say(r[1]), render_apps()))

    def sync_toggled(w, _p):
        if busy[0] or KP is None:
            return
        if not w.get_active():
            sync_off()
            return
        if follow.get_active():                      # the other way round: only one of the two
            stop_following(keep_colors=True)
            show_follow()
        if (THEME.read().get("mode") or "dark") == "system":   # KDE can't set what it follows
            TH = getattr(M, "TH", None)
            now = "light" if TH is not None and TH.LIGHT else "dark"
            busy[0] = True
            mode.set_active_id(now)
            busy[0] = False
            THEME.set("mode", now)
        KP.turn_on()
        pushed[0] = None
        win.say("Keeping KDE in sync with the orbs")
        push_now()
    sync.connect("notify::active", sync_toggled)
    st._sync_off = sync_off

    def sync_from_elsewhere(on):
        """Turned on or off on another page (K-space): on is done here as if by this switch, off is already done."""
        if on:
            sync.set_active(True)
            return
        busy[0] = True
        sync.set_active(False)
        busy[0] = False
        pushed[0] = None
        render_apps()
    P.kde_sync = sync_from_elsewhere

    def reset():
        busy[0] = True
        group.set_active(True)                       # the orbs' own colours: none of the styles
        follow.set_active(False)                     # and not following the system's
        mode.set_active_id("dark")                   # and dark (the reset below writes all three)
        busy[0] = False
        THEME.reset(["colors", "font", "follow_system", "colors_before_follow", "style", "style_before_follow", "mode"])
        show_follow()
        win.say("Style reset to the default · the orbs restart")
    st.pack_start(row("Saved to ~/.config/orbs/theme.json", None, button("Reset to default", reset)), False, False, 0)
    left.pack_start(st, False, False, 0)

    # Apps that follow the style (orbs/common/app_themes.py)
    ap = card("Apps that follow the style")
    ap.pack_start(label("While Keep KDE in sync is on, these apps take the style too. KDE, GTK, and most other apps "
                        "follow the KDE colours by themselves. Switching one off returns the app to its default "
                        "colour scheme.", "sub", wrap=True), False, False, 0)
    # (the Lines icons' colours are chosen on the Launchpad page now; they still follow every style change here)

    def lines_redraw(which=None, say=False):
        TH = getattr(M, "TH", None)
        if LC is None or TH is None or not LC.installed():
            return False
        colors = dict(TH.COLORS)
        in_background(lambda: (True, LC.apply(colors, which)),
                      lambda r: win.say("Redrawing the Lines icons") if say and r[1] else None)
        return False

    P.THEME_LISTENERS.append(lambda: GLib.idle_add(lambda: (GLib.timeout_add(900, lines_redraw), False)[1]))
    apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ap.pack_start(apps_box, False, False, 0)
    ap_scanning = [False]
    apps_all = [False]                                     # the whole list showing (Show more), kept across redraws
    apps_more = [None]                                     # its button, for the keyboard to stay on
    APPS_SHOWN = 3

    def render_apps():
        for ch in apps_box.get_children():
            apps_box.remove(ch)
        if AT is None:
            apps_box.pack_start(label("Not available: orbs/common/app_themes.py is missing", "sub"), False, False, 0)
            apps_box.show_all()
            return False
        d = AT.state()
        found = d.get("found") or {}
        syncing = bool(KP and KP.is_on())
        app_rows = []                                       # (row, needs a look): the first few show, the rest fold
        for app in AT.APPS:
            f = found.get(app.id)
            if not f or (app.id == "claude" and P.ai_hidden()):
                continue
            rec = (d.get("apps") or {}).get(app.id) or {}
            on = AT.app_on(d, app.id)
            sub_ = AT.WHEN.get(app.when, "")
            each = f.get("each") or ""
            if each:                                       # a recipe that styles several places (profiles, vaults)
                n = len((f.get("info") or {}).get("targets") or [])
                sub_ += f" · {n} {each}{'s' if n != 1 else ''}"
            if f.get("about"):
                ab = f["about"].strip()
                sub_ = ab + ("" if ab.endswith((".", "!", "?")) else ".") + " " + sub_
            if f.get("mine"):
                sub_ += " · your recipe"
            if rec.get("note"):
                sub_ += " · " + rec["note"]
            elif on and syncing and rec.get("applied"):
                sub_ += " · has the style"
            elif not syncing:
                sub_ += " · waiting for Keep KDE in sync"
            sw = Gtk.Switch()
            sw.set_active(on)
            sw.set_valign(Gtk.Align.CENTER)

            def flip(w, _p, app_id=app.id, name=app.name):
                want = w.get_active()

                def go():
                    AT.set_app(app_id, want)
                    TH = getattr(M, "TH", None)
                    if want and KP is not None and KP.is_on() and TH is not None:
                        AT.push(dict(TH.COLORS), bool(TH.LIGHT), only=[app_id])
                    return True, (f"{name} follows the style" if want else f"{name} is back to its own colours")
                in_background(go, lambda r: (win.say(r[1]), render_apps()))
            sw.connect("notify::active", flip)
            app_rows.append((row(app.name, sub_, sw), bool(rec.get("note")), app.name))
        folded = [(r, name) for i, (r, look, name) in enumerate(app_rows) if i >= APPS_SHOWN and not look]
        hidden = [r for r, _n in folded]
        for r, _look, _name in app_rows:
            if apps_all[0] or r not in hidden:
                apps_box.pack_start(r, False, False, 0)
        if folded:
            def fold(*_):
                apps_all[0] = not apps_all[0]
                render_apps()
                if apps_more[0] is not None:
                    apps_more[0].grab_focus()
            names = [n for _r, n in folded]
            more = button("Show fewer" if apps_all[0] else "Show all", fold)
            if apps_all[0]:
                apps_box.pack_start(row("All apps", f"Showing all {len(app_rows)}", more), False, False, 0)
            else:
                sub_m = ", ".join(names) if len(names) <= 2 else f"{names[0]}, {names[1]}, and {len(names) - 2} more"
                apps_box.pack_start(row("More apps", sub_m, more), False, False, 0)
            apps_more[0] = more
        nyet = {k: v for k, v in (d.get("not_yet") or {}).items()
                if not (P.ai_hidden() and k in ("codex", "opencode"))}
        if nyet:
            apps_box.pack_start(cant_follow_row(win, list(nyet.values())), False, False, 0)
        if RA is not None and not P.ai_hidden():
            ags = recipe_agents()
            sub_ = ("Pick an app; " + (display(ags[0]) if len(ags) == 1 else "your agent") + " writes a recipe for it "
                    "and Orb-it tests it on copies of your files. You check it before it's used"
                    if ags else "Add an agent on the Inbox page first: it writes the recipe, Orb-it tests it")
            b_ = button("Choose app…", lambda *_: style_another())
            b_.set_sensitive(bool(ags))
            apps_box.pack_start(row("Style another app", sub_, b_), False, False, 0)
        rc = d.get("recipes") or {}
        if rc:
            txt = (f"{rc.get('builtin', 0)} built in" + (f", {rc['mine']} of yours" if rc.get("mine") else "")
                   + f" ({rc.get('styles', 0)} that style an app)"
                   + " · add your own in ~/.config/orbs/app-recipes (the README there shows how)")
            for fn, err in rc.get("bad") or []:
                txt += f"\n{fn} wasn't read: {err}"
            folder = getattr(AT, "RECIPES_USER", os.path.expanduser("~/.config/orbs/app-recipes"))
            apps_box.pack_start(row("App recipes", txt, button(
                "Open folder", lambda *_: P.in_background(lambda: P.run(["xdg-open", folder], timeout=20)))),
                False, False, 0)
        when = d.get("scanned")
        looked = ("Looked for apps at " + datetime.datetime.fromtimestamp(when).strftime("%H:%M")
                  if when else "Not looked yet")
        looked += " · again every 30 minutes, and new apps get the style"
        apps_box.pack_start(row("Looking for apps", "Looking now…" if ap_scanning[0] else looked,
                                button("Look now", lambda *_: look_now())), False, False, 0)
        apps_box.show_all()
        return False

    def recipe_agents():
        """Agents added in the inbox that are installed here and can run without a window."""
        return [a for a in INBOX.get("agents") or [] if kind_of(a) in AGENT_TYPES and installed(kind_of(a))]

    def style_another():
        """Sheet 1: pick an app (and the agent)."""
        ags = recipe_agents()
        if not ags:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        search = Gtk.SearchEntry()
        search.set_placeholder_text("Search apps")
        box.pack_start(search, False, False, 0)
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        lb.get_style_context().add_class("rings")
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 300)
        sc.add(lb)
        box.pack_start(sc, False, False, 0)
        loading = label("Looking at your apps…", "sub")
        lb.add(loading)
        who = Gtk.ComboBoxText()
        for a in ags:
            who.append(a, display(a))
        who.set_active(0)
        if len(ags) > 1:
            box.pack_start(row("Ask", None, who), False, False, 0)
        go = button("Ask " + display(ags[0]), primary=True)
        go.set_sensitive(False)
        who.connect("changed", lambda *_: go.set_label("Ask " + display(who.get_active_id())))

        def fill(apps):
            for c in lb.get_children():
                lb.remove(c)
            if isinstance(apps, Exception) or not apps:
                lb.add(label("Every app here already has a recipe" if not isinstance(apps, Exception)
                             else f"Couldn't list your apps: {apps}", "sub", wrap=True))
                lb.show_all()
                return
            for app in apps:
                r = Gtk.ListBoxRow()
                r.app = app
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                v.set_margin_top(6)
                v.set_margin_bottom(6)
                v.set_margin_start(8)
                v.pack_start(label(app["name"]), False, False, 0)
                bits = [app["flatpak"] or app["cmd"]]
                if app["cannot"]:
                    bits.append("Orb-it thinks it can't: " + app["cannot"])
                elif app["comment"]:
                    bits.append(app["comment"])
                v.pack_start(label(" · ".join(b for b in bits if b), "sub", wrap=True), False, False, 0)
                r.add(v)
                lb.add(r)
            lb.show_all()

        def filt(row_):
            q = search.get_text().strip().lower()
            app = getattr(row_, "app", None)
            return app is None or not q or q in (app["name"] + " " + app["cmd"] + " " + app["flatpak"]).lower()
        lb.set_filter_func(filt)
        search.connect("search-changed", lambda *_: lb.invalidate_filter())
        lb.connect("row-selected", lambda _l, r_: go.set_sensitive(r_ is not None and hasattr(r_, "app")))

        def ask(*_):
            r_ = lb.get_selected_row()
            if r_ is not None and hasattr(r_, "app"):
                start_job(r_.app, who.get_active_id())
        go.connect("clicked", ask)
        lb.connect("row-activated", lambda *_: ask())
        win.sheet("Style another app", "Your agent reads the app's settings (it can't change anything) and writes a "
                  "recipe. Orb-it tests it on copies of your files; you decide whether to use it.", box, [go])
        search.grab_focus()
        in_background(RA.unstyled_apps, fill)

    def start_job(app, aid):
        """Sheet 2: the agent at work."""
        kind = kind_of(aid)
        name = display(aid)
        env = account_env(aid)
        box = Gtk.Box(spacing=12)
        spin = Gtk.Spinner()
        spin.start()
        box.pack_start(spin, False, False, 0)
        status = label(f"Checking {name} is signed in…", "sub", wrap=True)
        box.pack_start(status, True, True, 0)
        win.sheet(f"{name}: a recipe for {app['name']}", "This usually takes a minute or two.", box)
        sheet = win._sheet
        job = {"j": None, "t0": time.time()}

        def stop(*_):
            if job["j"] is not None:
                job["j"].cancel()
        win._sheet_cancel.connect("clicked", stop)

        def tick():
            if win._sheet is not sheet:
                return False
            secs = int(time.time() - job["t0"])
            txt = status.get_text().split(" · ")[0]
            status.set_text(f"{txt} · {secs // 60}:{secs % 60:02d}")
            return True
        GLib.timeout_add_seconds(1, tick)

        def say(text):
            GLib.idle_add(lambda: (status.set_text(text) if win._sheet is sheet else None, False)[1])

        def done(res):
            GLib.idle_add(lambda: (show_result(app, aid, res) if win._sheet is sheet else None, False)[1])

        def signed():
            return signin_state(aid, env or None)

        def go_on(r):
            if win._sheet is not sheet:
                return
            if isinstance(r, Exception) or r[0] is False:
                show_result(app, aid, {"ok": False, "error": f"{name} isn't signed in"
                                       + (f": {r[1]}" if not isinstance(r, Exception) else "")
                                       + ". Sign in on the Inbox page, then try again."})
                return
            j = RA.Job(app, kind, installed(kind), name, env)
            job["j"] = j
            j.start(say, done)
        in_background(signed, go_on)

    def show_result(app, aid, res):
        """Sheet 3: the recipe, what it changes and how its test went; or what went wrong."""
        name = display(aid)
        chk = res.get("check") or {}
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        draft = res.get("draft") or ""
        view = button("View recipe", lambda *_: P.in_background(lambda: P.run(["xdg-open", draft], timeout=20)))
        log = button("What it said", lambda *_: P.in_background(lambda: P.run(["xdg-open", res.get("log", "")],
                                                                              timeout=20)))
        again = button("Try again", lambda *_: start_job(app, aid))
        if res.get("error") and not res.get("text"):
            box.pack_start(label(res["error"], "sub", wrap=True), False, False, 0)
            win.sheet(f"No recipe for {app['name']}", None, box, ([log] if res.get("log") else []) + [again])
            return
        if chk.get("cannot") and res.get("ok"):
            keep = button("Remember", lambda *_: use(app, res), primary=True)
            box.pack_start(label(f"{name} says {app['name']} can't follow the style: {chk['cannot']}.", "sub",
                                 wrap=True), False, False, 0)
            box.pack_start(label("Remember lists it under “Can't follow it”, so it isn't offered again.", "sub",
                                 wrap=True), False, False, 0)
            win.sheet(f"{app['name']} can't follow the style", None, box, [view, keep])
            return
        if chk.get("about"):
            box.pack_start(label(chk["about"] + (f" · {chk['when']}" if chk.get("when") else ""), wrap=True),
                           False, False, 0)
        if chk.get("plan"):
            box.pack_start(label("What it changes", "sub"), False, False, 4)
            for it in chk["plan"]:
                box.pack_start(label("•  " + it, "sub", wrap=True), False, False, 0)
        if res.get("ok"):
            box.pack_start(label(chk.get("tested", ""), "sub", wrap=True), False, False, 6)
            use_b = button("Use it", lambda *_: use(app, res), primary=True)
            win.sheet(f"A recipe for {app['name']}", f"Written by {name}.", box, [view, use_b])
        else:
            box.pack_start(label("Orb-it's test found problems, even after asking twice:", "sub"), False, False, 6)
            for p_ in chk.get("problems") or [res.get("error", "")]:
                box.pack_start(label("•  " + p_, "sub", wrap=True), False, False, 0)
            win.sheet(f"The recipe for {app['name']} doesn't work yet", f"Written by {name}. It isn't used.", box,
                      [view, again])

    def use(app, res):
        def go():
            RA.install(res["id"])
            AT.scan()
            styled = []
            TH = getattr(M, "TH", None)
            if KP is not None and KP.is_on() and TH is not None:
                styled = AT.push(dict(TH.COLORS), bool(TH.LIGHT), only=[res["id"]])
            return styled

        def done_(r):
            win._close_sheet()
            if isinstance(r, Exception):
                win.say(f"Couldn't add the recipe: {r}")
            elif r and r[0][1]:
                win.say(f"{app['name']} follows the style · {r[0][2]}")
            elif r:
                win.say(f"{app['name']}: {r[0][2]}")
            else:
                win.say(f"Added the recipe for {app['name']}")
            render_apps()
        in_background(go, done_)

    def look_now():
        if AT is None or ap_scanning[0]:
            return
        ap_scanning[0] = True
        render_apps()

        def go():
            new = AT.scan()
            if new and KP is not None and KP.is_on():
                TH = getattr(M, "TH", None)
                if TH is not None:
                    AT.push(dict(TH.COLORS), bool(TH.LIGHT), only=new)
            return True, new

        def done_(r):
            ap_scanning[0] = False
            new = r[1] if isinstance(r[1], list) else []
            names = [a.name for a in (AT.APPS if AT else []) if a.id in new]
            win.say(("Found " + ", ".join(names)) if names else "Looked for apps: nothing new")
            render_apps()
        in_background(go, done_)

    render_apps()
    P.AI_LISTENERS.append(render_apps)
    if AT is not None:
        scanned = AT.state().get("scanned") or 0
        if time.time() - scanned > 600:                 # looked a while ago: look again now
            GLib.timeout_add(1500, lambda: (look_now(), False)[1])
        GLib.timeout_add_seconds(1800, lambda: (look_now(), True)[1])
    left.pack_start(ap, False, False, 0)

    # Size and spacing
    sz = card("Size and spacing")
    sz.pack_start(row("Orb size", None, P.number(THEME, "orb", 32, 64, unit="px")), False, False, 0)
    sz.pack_start(row("Distance from the screen edge", None,
                      P.number(THEME, "margin", 0, 40, unit="px")), False, False, 0)
    sz.pack_start(row("Orb inset", "How far inside the panel an orb sits",
                      P.number(THEME, "orb_inset", 0, 16, unit="px")), False, False, 0)
    sz.pack_start(row("Gap between orbs", None, P.number(THEME, "gap", 4, 32, unit="px")), False, False, 0)
    sz.pack_start(row("Moon size", "Notification pop-ups around an orb", P.number(THEME, "moon", 16, 40, unit="px")),
                  False, False, 0)
    left.pack_start(sz, False, False, 0)

    # Keep windows clear of the orbs, edge by edge (orbs/common/orb_keep_clear.py)
    kc = card("Screen margins")
    kc.pack_start(label("On: maximized and tiled windows stop short of the orbs along that edge.", "sub", wrap=True),
                  False, False, 0)
    kc.pack_start(label("Off: windows reach the edge and the orbs float over them.", "sub", wrap=True),
                  False, False, 0)

    def edge_switch(edge):
        sw = Gtk.Switch()
        sw.set_active(bool((THEME.get("keep_clear") or {}).get(edge)))

        def changed(w, _p):
            cur = dict(THEME.get("keep_clear") or {})
            cur[edge] = w.get_active()
            THEME.set("keep_clear", cur)
            win.say(f"{edge.capitalize()} edge: windows {'stop short of' if w.get_active() else 'reach behind'} "
                    "the orbs · the orbs restart")
        sw.connect("notify::active", changed)
        return sw
    for edge in ("top", "bottom", "left", "right"):
        kc.pack_start(row(edge.capitalize(), None, edge_switch(edge)), False, False, 0)
    left.pack_start(kc, False, False, 0)

    # See-through orbs and staying open (orbs/common/orb_fade.py): applied live, no restart
    vi = card("Visibility")
    fade = P.switch(THEME, "fade_closed")
    vi.pack_start(row("Solidify on hover", "Orbs turn solid under the mouse, when they need you, or if open",
                      fade), False, False, 0)
    level = row("Opacity", "How solid an orb looks", P.number(THEME, "closed_opacity", 10, 90, step=5, unit="%"))
    level.set_no_show_all(True)
    for w in level.get_children():
        w.show_all()
    level.set_visible(bool(THEME.get("fade_closed")))
    fade.connect("notify::active", lambda w, _p: level.set_visible(w.get_active()))
    vi.pack_start(level, False, False, 0)
    vi.pack_start(row("Popup persistence", "Open orbs do not close when you click away. Click the orb to close it",
                      P.switch(THEME, "stay_open")), False, False, 0)
    vi.pack_start(row("Open on hover", "Rest the mouse on an orb to open it. It closes when the mouse leaves, "
                      "unless you click in it", P.switch(THEME, "open_on_hover")), False, False, 0)
    vi.pack_start(row("Edge colouring around open orbs", None,
                      choice_combo(THEME, "panel_outline", [("accent", "Style accent"), ("subtle", "Subtle"),
                                                            ("none", "None")])), False, False, 0)
    vi.pack_start(orbs_on_screen(win), False, False, 0)
    left.pack_start(vi, False, False, 0)

    # Behaviour
    be = card("Behaviour")
    be.pack_start(row("Pulse to get attention", "Off: the orb turns yellow and stays that way",
                      P.switch(INBOX, "flash", (FOCUS,))),
                  False, False, 0)
    r = row("Chime when something needs you", "x", P.switch(INBOX, "chime", (FOCUS,)))
    P.ai_text(r.sub_label, "Agents, meetings, and the focus timer alarm",
              "Meetings and the focus timer alarm")
    be.pack_start(r, False, False, 0)
    quiet = Gtk.Switch()
    quiet.set_active(bool(INBOX.get("hold_during_focus")))
    quiet.connect("notify::active", lambda w, _: (INBOX.set("hold_during_focus", w.get_active()),
                                                   FOCUS.set("dnd", w.get_active())))
    r = row("Quiet during focus sessions", "x", quiet)
    P.ai_text(r.sub_label, "Only approvals get through", "")
    be.pack_start(r, False, False, 0)
    be.pack_start(row("Restart an orb frozen for", None,
                      P.number(THEME, "watchdog_s", 10, 600, step=5, unit="s")), False, False, 0)
    right.pack_start(be, False, False, 0)

    # History and backup
    hb = card("History and backup")
    last_save = row("Last save", "…", label("", "sub"))
    hb.pack_start(last_save, False, False, 0)
    gh_btn = Gtk.Button()
    gh_btn.get_style_context().add_class("iconbtn")
    gh_pic = P.Picture(P.icon_svg("unlink"), 20)
    gh_btn.add(gh_pic)
    gh_state = Gtk.Box(spacing=6)
    gh_dot = dot(GREEN, 7)
    gh_txt = label("", "sub")
    gh_state.pack_start(gh_dot, False, False, 0)
    gh_state.pack_start(gh_txt, False, False, 0)
    gh = row("GitHub", "…", gh_state, gh_btn)
    hb.pack_start(gh, False, False, 0)
    full = row("Last full backup", "/customizations/backups", label("", "sub"))
    hb.pack_start(full, False, False, 0)
    hb.pack_start(row("Health check every", "Alerts in the inbox if something's wrong",
                      P.number(INBOX, "health_hours", 0, 48, unit="h")), False, False, 0)
    btns = Gtk.Box(spacing=10)

    def save_now():
        win.say("Saving…")
        P.in_background(lambda: P.run(["orbs", "save", "Saved from Orb-it"]),
                        lambda r: (win.say(r[1].splitlines()[0] if r[1] else "Saved"), refresh_history()))

    def backup_now():
        win.say("Backing up… (this can take a minute)", 60)
        P.in_background(lambda: P.run(["orbs", "backup"], timeout=900),
                        lambda r: (win.say("Backed up" if r[0] else "Backup didn't finish: " + (r[1].splitlines() or ["?"])[-1], 8),
                                   win.status.report()))
    btns.pack_start(button("Save now", save_now), False, False, 0)
    btns.pack_start(button("Back up now", backup_now), False, False, 0)
    btns.pack_start(button("History", lambda: P.in_terminal("orbs history | less -R", "Orb history")), False, False, 0)
    hb.pack_start(btns, False, False, 0)
    right.pack_start(hb, False, False, 0)

    def github_toggle():
        if O.has_remote():
            def disconnect():
                O.git("remote", "remove", O.REMOTE)
                win.say("GitHub disconnected")
                refresh_history()
                win.status.report()
            win.confirm("Stop copying saves to GitHub?",
                        "The repository on GitHub stays as it is; new saves just stay on this computer. "
                        "You can connect again any time.", "Disconnect", disconnect, danger=True)
        else:
            P.in_terminal("orbs github", "Connect GitHub")
            win.say("Finish connecting in the terminal window")

    gh_btn.connect("clicked", lambda *_: github_toggle())

    def refresh_history():
        def get():
            r = O.git("log", "-1", "--format=%s\t%cr")
            return r.stdout.strip() if r.returncode == 0 else ""
        P.in_background(get, lambda out: (
            last_save.sub_label.set_text(out.split("\t")[0] if out else "No history yet"),
            last_save.get_children()[-1].set_text(out.split("\t")[1] if "\t" in out else "")))

    remote = {"sig": None, "connected": False, "url": ""}

    def remote_now():
        """Whether the history has its GitHub copy, and where: asked of git only when its settings file has changed
        (this runs with every status update, every 2 seconds)."""
        try:
            st_ = os.stat(os.path.join(C, ".git", "config"))
            sig = (st_.st_mtime_ns, st_.st_size)
        except OSError:
            sig = None
        if sig is None:
            remote.update(sig=None, connected=False, url="")      # (no history set up: nothing to ask git)
        elif sig != remote["sig"]:
            remote["sig"] = sig
            remote["connected"] = O.has_remote()
            remote["url"] = O.git("remote", "get-url", O.REMOTE).stdout.strip() if remote["connected"] else ""
        return remote["connected"], remote["url"]

    def show():
        connected, url = remote_now()
        m = __import__("re").search(r"github\.com[:/](.+?)(\.git)?$", url)
        gh.sub_label.set_text((m.group(1) + " · private") if m else
                              ("Not connected · saves stay on this computer" if not connected else url))
        ok, note = win.status.row("GitHub copy")
        gh_state.set_visible(connected)
        gh_dot.set_color(GREEN if ok else (AMBER if ok is None else RED))
        gh_txt.set_text(M.strip_dim(note).split("  ")[0].capitalize() if note else "")
        gh_pic.set_svg(P.icon_svg("unlink" if connected else "link"))
        gh_btn.set_tooltip_text("Disconnect GitHub" if connected else "Connect GitHub")
        ok, note = win.status.row("last full backup")
        full.get_children()[-1].set_text(M.strip_dim(note).split("  ")[0].capitalize() if note else "")
    win.status.listeners.append(show)
    refresh_history()
    win._updates_card = updates_card(win)               # (orb-it --page updates scrolls to it)
    right.pack_start(win._updates_card, False, False, 0)
    return pg


def cant_follow_row(win, apps):
    """Apps that can't follow the style: two by name, and Show all for the whole list with why."""
    apps = sorted(apps, key=lambda v: v["name"].lower())
    if len(apps) <= 2:
        return row("Can't follow it", "; ".join(f"{v['name']} ({v['why']})" for v in apps))
    sub_ = f"{apps[0]['name']}, {apps[1]['name']}, and {len(apps) - 2} more"

    def show():
        grid = Gtk.Grid(column_spacing=18, row_spacing=8)
        for i, v in enumerate(apps):
            n = label(v["name"], wrap=True)
            n.set_valign(Gtk.Align.START)
            n.set_xalign(0)
            w = label(v["why"][:1].upper() + v["why"][1:], "sub", wrap=True)
            w.set_max_width_chars(36)
            w.set_xalign(0)
            grid.attach(n, 0, i, 1, 1)
            grid.attach(w, 1, i, 1, 1)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_propagate_natural_height(True)
        sc.set_max_content_height(440)
        sc.add(grid)
        win.sheet("Apps that can't follow the style", "Each one, with what it does instead", sc, close="Close")
    return row("Can't follow it", sub_, button("Show all", lambda *_: show()))


def updates_card(win):
    """New versions of Orb-it from its public copy (orbs/common/orbit_update.py)."""
    import orbit_update as U
    up = card("Updates")
    source = U.is_source()                              # where updates are published from: never updates itself
    store = P.Store(U.CFG, {"mode": "ask"}, ())
    state_box = Gtk.Box(spacing=6)
    st_dot = dot(GREEN, 7)
    st_txt = label("", "sub")
    state_box.pack_start(st_dot, False, False, 0)
    state_box.pack_start(st_txt, False, False, 0)
    ver = row("Version", "…", state_box)
    up.pack_start(ver, False, False, 0)
    up.pack_start(row("When there's a new version", "Checked once a day",
                      choice_combo(store, "mode", [("ask", "Ask first"), ("auto", "Update by itself")])),
                  False, False, 0)
    whats_new = label("", "sub", wrap=True)
    whats_new.set_no_show_all(True)
    up.pack_start(whats_new, False, False, 0)
    btns = Gtk.Box(spacing=10)
    check_btn = button("Check now")
    update_btn = button("Update", primary=True)
    update_btn.set_no_show_all(True)
    btns.pack_start(check_btn, False, False, 0)
    btns.pack_start(update_btn, False, False, 0)
    up.pack_start(btns, False, False, 0)

    if source:
        ver.set_tooltip_text("The version you last published (updates come from this computer)")

    def show(res=None):
        res = res or U.state().get("latest") or {}
        commit, installed = U.installed()
        ver.sub_label.set_text(installed or ("Nothing published yet" if source else
                                             "Installed before updates were noted"))
        kind = res.get("state")
        avail = kind == "available" and res.get("commit") != commit and not source
        if kind == "current" and res.get("commit") != commit and commit:
            kind = None                                  # (published or updated since that check)
        if avail:
            st_dot.set_color(AMBER)
            st_txt.set_text(f"{res.get('version', 'A new version')} is out")
        elif kind == "error":
            st_dot.set_color(RED)
            st_txt.set_text("Couldn't check")
            st_txt.set_tooltip_text(res.get("error", ""))
        elif kind == "current":
            st_dot.set_color(GREEN)
            st_txt.set_text("Up to date")
        elif kind == "elsewhere":
            st_dot.set_color(AMBER)
            st_txt.set_text("GitHub has changes made elsewhere")
        else:
            st_dot.set_color("#93a1ac")
            st_txt.set_text("Not checked yet")
        news = (res.get("news") or []) if avail else []
        whats_new.set_text("What's new: " + "  ·  ".join(n for _v, n in news[:4]) if news else "")
        whats_new.set_visible(bool(news))
        update_btn.set_visible(avail)

    def check_now():
        win.say("Checking for updates…", 30)
        check_btn.set_sensitive(False)

        def done(res):
            check_btn.set_sensitive(True)
            show(res)
            win.say({"available": f"{res.get('version', 'A new version')} is out",
                     "current": "Orb-it is up to date",
                     "elsewhere": "GitHub has a version this computer didn't publish"}.get(
                res.get("state"), "Couldn't check: " + res.get("error", "")))
        P.in_background(lambda: U.check(force=True), done)

    def update_now():
        win.say("Updating… (the orbs restart when it's done)", 120)
        update_btn.set_sensitive(False)
        check_btn.set_sensitive(False)

        def work():
            try:
                return U.apply(), None
            except (RuntimeError, OSError) as e:
                U._update_state(failed={"at": time.time(), "error": str(e)})
                return None, str(e)

        def done(r):
            update_btn.set_sensitive(True)
            check_btn.set_sensitive(True)
            d, err = r
            show()
            if err:
                win.say("Not updated: " + err, 10, error=True)
                return
            lines = U.describe(d)
            win.say(lines[0], 8)
            if any(f.startswith("orb-it/") for f in d.get("written", [])) or len(lines) > 1:
                more = "\n".join(lines[1:])
                own = any(f.startswith("orb-it/") for f in d.get("written", []))
                text = (more + "\n\n" if more else "") + ("Orb-it itself changed: reopen it to use the new version."
                                                         if own else "")
                win.confirm("Orb-it updated", text.strip(), "Reopen Orb-it" if own else "OK",
                            reopen if own else (lambda: None))
        P.in_background(work, done)

    def reopen():
        start = os.path.join(C, "orb-it", "start-orb-it.sh")
        subprocess.Popen(["sh", "-c", 'sleep 1; exec "$0"', start], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        Gtk.main_quit()

    check_btn.connect("clicked", lambda *_: check_now())
    update_btn.connect("clicked", lambda *_: update_now())
    show()
    last = U.state().get("latest") or {}
    if last.get("commit") != U.installed()[0] and last.get("state") != "available":
        P.in_background(U.check, show)                   # (published or updated since the last check: ask once)
    return up


# ------------------------------------------------------------------ Inbox
def inbox(win):
    pg = page_box()
    pg.pack_start(orb_header(win, "inbox"), False, False, 0)
    pg.pack_start(status_strip(win, "inbox"), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)

    ag = card("Agents")
    agents_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ag.pack_start(agents_box, False, False, 0)
    panels = []                               # (who, panel's subtitle row, its Link/Unlink button)
    add_btn = button("Add agent")
    ag.pack_start(add_btn, False, False, 0)

    def linked():
        return [a for a in INBOX.get("agents") if kind_of(a) in AGENT_TYPES]

    def run_hooks(cmd, doing, done_msg, then=None):
        win.say(doing)

        def finish(r):
            win.say(done_msg if r[0] else f"Didn't work: {r[1][-140:]}", 6)
            if r[0] and then:
                then()
            win.status.report()
        P.in_background(lambda: P.run(cmd), finish)

    def launcher_path(acc):
        return os.path.expanduser(f"~/.local/bin/{acc['launcher']}")

    def write_launcher(aid, acc):
        """A command of its own (claude-work, codex-work…) that starts the agent with this account."""
        t = AGENT_TYPES[kind_of(aid)]
        path = launcher_path(acc)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        import shlex
        lines = ["#!/bin/sh", f"# Orb-it: starts {display(aid, acc)} (Unlink in Orb-it takes this away)"]
        if kind_of(aid) == "gemini":              # its own home: link in anything new from your real one first
            gemini_home(acc["home"])
            lines += [f"REAL={shlex.quote(os.path.expanduser('~'))}; ME={shlex.quote(acc['home'])}",
                      'for f in "$REAL"/.[!.]* "$REAL"/..?* "$REAL"/*; do n=${f##*/}; [ -e "$f" ] || continue; '
                      '[ "$n" = .gemini ] && continue; [ "$f" = "$ME" ] && continue; '
                      '[ -e "$ME/$n" ] || [ -L "$ME/$n" ] || ln -s "$f" "$ME/$n"; done']
        lines += [f"export {k}={shlex.quote(v)}" for k, v in account_env(aid, acc).items()]
        lines.append(f"exec {t.get('account_cmd') or t['cmds'][0]} \"$@\"")
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(path, 0o755)

    def remove_launcher(acc):
        path = launcher_path(acc)
        try:
            if "# Orb-it:" in open(path).read(400):
                os.remove(path)
        except OSError:
            pass

    def unlink(who):
        t = AGENT_TYPES[kind_of(who)]
        name = display(who)
        acc = accounts().get(who) or {}
        extra = ""
        if kind_of(who) == "claude":
            extra = " Its status line goes back to how it was."
        if ":" in who:
            extra += (f" The {acc.get('launcher', '')} command goes too. Its sign-in stays in {acc.get('home', '')}: "
                      "delete that folder to remove it completely.")
        win.confirm(f"Unlink {name}?",
                    f"{name} is taken out of the inbox entirely: its sessions, requests, questions, and plan "
                    f"usage stop showing, and its hooks are removed.{extra} Add agent brings it back.", "Unlink",
                    lambda: run_hooks(unlink_cmd(who), f"Unlinking {name}…", f"{name} unlinked",
                                      lambda: forget(who)), danger=True)

    def unlink_cmd(who):
        """OpenCode's accounts share one plugin: it goes only with the last of them."""
        if kind_of(who) == "opencode":
            others = [a for a in linked() if a != who and kind_of(a) == "opencode"]
            return ["true"] if others else ["python3", HOOKS, "--remove", "opencode"]
        return hooks_cmd(who, remove=True)

    def forget(who):
        acc = accounts().get(who)
        INBOX.set("agents", [a for a in linked() if a != who])
        own = INBOX.get("agent_settings") or {}
        if who in own:                             # added again later, it starts from the shared values
            INBOX.set("agent_settings", {k: v for k, v in own.items() if k != who})
        if acc:
            remove_launcher(acc)
            rest = dict(accounts())
            rest.pop(who, None)
            INBOX.set("accounts", rest)
        build()

    def add(who, acct=None):
        name = display(who, acct)

        def done():
            if acct:
                write_launcher(who, acct)
            INBOX.set("agents", linked() + [who])
            build()
        if acct:                                   # named before its hooks go in, so the inbox shows its name
            INBOX.set("accounts", {**accounts(), who: acct})
        run_hooks(hooks_cmd(who, acct=acct), f"Adding {name}…",
                  f"{name} added" + (": start it with " + acct["launcher"] if acct else "")
                  + (" · trust its hooks in Codex with /hooks" if kind_of(who) == "codex" else ""), done)

    def choice(title, sub, cb=None):
        b = Gtk.Button()
        b.get_style_context().add_class("choice")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        inner.pack_start(label(title, "rowlabel"), False, False, 0)
        inner.pack_start(label(sub, "sub", wrap=True), False, False, 0)
        b.add(inner)
        if cb:
            b.connect("clicked", lambda *_: cb())
        return b

    def choose():
        """Step 1: which agent (or another account of one already linked)."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        mine = linked()
        for kind, t in AGENT_TYPES.items():
            found = installed(kind)
            where = "Installed" if found else "Not on this computer yet: Orb-it can install it for you"
            if kind not in mine:
                box.pack_start(choice(t["name"], where, lambda k=kind: sign_in(k)), False, False, 0)
                continue
            if t.get("multi"):
                sub = "Its own sign-in, settings, and history, started with a command of its own"
                if kind == "gemini":
                    sub = "Antigravity CLI with its own sign-in, started with a command of its own"
                box.pack_start(choice(f"{t['name']}: another account", sub, lambda k=kind: name_account(k)),
                               False, False, 0)
            if t.get("own_accounts"):
                box.pack_start(choice(f"{t['name']}: another provider account", "Adds a provider to your OpenCode, "
                                      "which switches between them itself", lambda k=kind: sign_in(k, more=True)),
                               False, False, 0)
        box.pack_start(choice("Request another agent", "Ask for an agent Orb-it doesn't know yet: it goes to the "
                              "project on GitHub", request_agent), False, False, 0)
        win.sheet("Add an agent", "Its sessions, requests, questions, and plan usage show in the inbox.", box)
    add_btn.connect("clicked", lambda *_: choose())

    def name_account(kind):
        """Another account of Claude Code or Codex: a name, its own folder and its own command."""
        import re as _re
        t = AGENT_TYPES[kind]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        ent = Gtk.Entry()
        ent.set_placeholder_text("Work, Personal, Client…")
        ent.get_style_context().add_class("txt")
        box.pack_start(ent, False, False, 0)
        info = label("", "sub", wrap=True)
        box.pack_start(info, False, False, 0)
        nxt = button("Next", primary=True)

        def plan():
            lbl = ent.get_text().strip()[:30]
            slug = _re.sub(r"[^a-z0-9]+", "-", lbl.lower()).strip("-")[:20]
            if not slug:
                return None
            aid = f"{kind}:{slug}"
            if aid in accounts() or aid in linked():
                return {"error": f"There's already a {t['name']} account called {lbl}"}
            home = os.path.expanduser(f"{t['home']}-{slug}")
            base = t.get("account_cmd") or t["cmds"][0]
            cmd = f"{base}-{slug}"
            path = os.path.expanduser(f"~/.local/bin/{cmd}")
            n = 2
            while os.path.exists(path) and "# Orb-it:" not in open(path, errors="replace").read(400):
                cmd = f"{base}-{slug}{n}"
                path = os.path.expanduser(f"~/.local/bin/{cmd}")
                n += 1
            return {"id": aid, "label": lbl, "home": home, "launcher": cmd}

        def update(*_):
            p = plan()
            nxt.set_sensitive(bool(p) and "error" not in p)
            if not p:
                info.set_text("Name it to see where it lives.")
            elif "error" in p:
                info.set_text(p["error"])
            else:
                short = p["home"].replace(os.path.expanduser("~"), "~", 1)
                reuse = " (already there: a sign-in in it is used)" if os.path.isdir(p["home"]) else ""
                info.set_text(f"Its own folder: {short}{reuse}\nStart it with: {p['launcher']}")
        ent.connect("changed", update)

        def go(*_):
            p = plan()
            if p and "error" not in p:
                sign_in(kind, acct=p)
        nxt.connect("clicked", go)
        ent.connect("activate", go)
        update()
        win.sheet(f"Another {t['name']} account", f"Each {t['name']} account keeps its own sign-in, settings, and "
                  "history in a folder of its own, so they can all be signed in at once.", box, [nxt])
        ent.grab_focus()

    def request_agent():
        """Ask for an agent Orb-it doesn't support yet: an issue on the project's GitHub."""
        import shutil
        import urllib.parse
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        name = Gtk.Entry()
        name.set_placeholder_text("e.g. Aider, Kiro, Goose")
        link = Gtk.Entry()
        link.set_placeholder_text("https://…")
        for e, head in ((name, "Which agent?"), (link, "Where to find it (a link, optional)")):
            e.get_style_context().add_class("txt")
            box.pack_start(label(head, "sub"), False, False, 0)
            box.pack_start(e, False, False, 0)
        notes = Gtk.TextView()
        notes.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        notes.get_style_context().add_class("txt")
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 90)
        sc.add(notes)
        box.pack_start(label("Anything else? (what you'd like the inbox to show for it, optional)", "sub", wrap=True),
                       False, False, 0)
        box.pack_start(sc, False, False, 0)
        result = label("", "sub", wrap=True)
        box.pack_start(result, False, False, 0)
        send = button("Send request", primary=True)
        send.set_sensitive(False)
        name.connect("changed", lambda *_: send.set_sensitive(bool(name.get_text().strip())))

        def body():
            b = notes.get_buffer()
            more = b.get_text(b.get_start_iter(), b.get_end_iter(), False).strip()
            return (f"**Agent:** {name.get_text().strip()}\n\n**Where to find it:** {link.get_text().strip() or '-'}"
                    f"\n\n**Anything else:** {more or '-'}\n\n_Sent from Orb-it's Add agent._\n")

        def in_browser(why):
            title = f"Agent support request: {name.get_text().strip()}"
            url = (f"https://github.com/{PROJECT_REPO}/issues/new?" +
                   urllib.parse.urlencode({"title": title, "body": body(), "labels": REQUEST_TAGS["label"],
                                           "type": REQUEST_TAGS["type"]}))
            from gi.repository import Gio
            try:
                Gio.AppInfo.launch_default_for_uri(url, None)
            except GLib.Error:
                P.in_background(lambda: P.run(["xdg-open", url], timeout=20))
            result.set_text(f"{why} Opened it in your browser instead: press Submit new issue there.")

        def sent(r):
            send.set_sensitive(True)
            if isinstance(r, Exception):
                r = (False, P.friendly(r, "gh"), [])
            ok, out, missed = r
            if ok:
                result.set_text("Sent. Thank you!" + (f" (GitHub didn't take {' or '.join(missed)}: you can "
                                                       "set it on the issue)" if missed else ""))
                send.set_label("Send another")
                for e in (name, link):
                    e.set_text("")
                notes.get_buffer().set_text("")
                if not missed:                           # something to read: it stays open
                    win.close_sheet_soon(5)              # unless you click or type: Cancel shows the time left
            else:
                in_browser(f"GitHub didn't take it from here ({out[:90]}).")

        def do_send(*_):
            title = name.get_text().strip()
            if not title:
                return
            if not P.which("gh"):
                in_browser("The GitHub command (gh) isn't installed (" + PH.install_cmd("gh") + ").")
                return
            send.set_sensitive(False)
            result.set_text("Sending…")
            text = body()
            P.in_background(lambda: send_request(f"Agent support request: {title}", text, title), sent)
        send.connect("clicked", do_send)
        win.sheet("Request another agent", f"It goes to the project on GitHub ({PROJECT_REPO}) as an issue, from "
                  "your GitHub account.", box, [send])
        name.grab_focus()

    def sign_in(kind, acct=None, more=False):
        """Step 2: sign in to the agent with its own login, then add it. acct: another account of it, in its
        own folder. more: another provider account for an agent that's linked already (OpenCode)."""
        import shutil
        t = AGENT_TYPES[kind]
        who = acct["id"] if acct else kind
        env = account_env(who, acct) or None
        tname = display(who, acct)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        state = Gtk.Box(spacing=8)
        sd = dot(M.GREY if hasattr(M, "GREY") else "#6b7682", 8)
        sl = label("Checking…", "sub", wrap=True)
        state.pack_start(sd, False, False, 0)
        state.pack_start(sl, True, True, 0)
        again = Gtk.Button(label="Check again")
        again.get_style_context().add_class("btn")
        state.pack_end(again, False, False, 0)
        box.pack_start(state, False, False, 0)

        def signed_in(yes):
            """Add only once the agent's own login says you're signed in."""
            if more:                               # Done is always fine: it adds nothing itself
                yes = True
            go.set_sensitive(yes)
            go.set_tooltip_text(None if yes else "Sign in first")

        def check(after=None):
            sl.set_text("Checking…")

            def shown(r):
                if isinstance(r, Exception):
                    sl.set_text("Couldn't tell")
                    r = (None, "")
                else:
                    sd.set_color(GREEN if r[0] else (AMBER if r[0] is None else M.RED))
                    sl.set_text(r[1])
                signed_in(r[0] is True)
                if after:
                    after(r[0])
            P.in_background(lambda: signin_state(who, env), shown)
        again.connect("clicked", lambda *_: check())

        # the sign-in runs right here: what it says, its link, and a place for a code if the browser gives one
        prog = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        prog.get_style_context().add_class("inner")
        ptop = Gtk.Box(spacing=10)
        spin = Gtk.Spinner()
        ptitle = label("", "rowlabel", wrap=True)
        okdot = dot(GREEN, 10)
        ptop.pack_start(spin, False, False, 0)
        ptop.pack_start(okdot, False, False, 0)
        ptop.pack_start(ptitle, True, True, 0)
        prog.pack_start(ptop, False, False, 0)
        ptext = label("", "sub", wrap=True)
        prog.pack_start(ptext, False, False, 0)
        # something is happening: a moving bar and the time so far, while the agent has nothing to show yet
        bar = Gtk.ProgressBar()
        bar.get_style_context().add_class("busy")
        bar.set_pulse_step(0.08)
        elapsed = label("", "sub")
        elapsed.set_halign(Gtk.Align.START)
        prog.pack_start(bar, False, False, 0)
        prog.pack_start(elapsed, False, False, 0)
        busy = {"id": 0, "t0": 0.0, "what": ""}

        def busy_tick():
            if not spin.get_property("active") or busy["what"] == "":
                bar.hide()
                elapsed.hide()
                busy["id"] = 0
                return False
            bar.pulse()
            secs = int(GLib.get_monotonic_time() / 1e6 - busy["t0"])
            elapsed.set_text(f"{busy['what']} · {secs} s" + (" (the first time can take a while)" if secs >= 10 and
                                                             busy["what"].startswith("Starting") else ""))
            return True

        def busy_on(*_):
            if spin.get_property("active"):
                busy["t0"] = GLib.get_monotonic_time() / 1e6
                busy["what"] = busy["what"] or f"Starting {tname}"
                bar.show()
                elapsed.show()
                if not busy["id"]:
                    busy["id"] = GLib.timeout_add(120, busy_tick)
            else:
                busy["what"] = ""
        spin.connect("notify::active", busy_on)
        links = Gtk.Box(spacing=8)
        opener = button("Open the sign-in page")
        copier = button("Copy link")
        links.pack_start(opener, False, False, 0)
        links.pack_start(copier, False, False, 0)
        prog.pack_start(links, False, False, 0)
        coderow = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        coderow.pack_start(label("Did the browser show you a code instead? Paste it here.", "sub", wrap=True),
                           False, False, 0)
        cline = Gtk.Box(spacing=8)
        code = Gtk.Entry()
        code.set_visibility(False)
        code.set_placeholder_text("Code from the browser")
        code.get_style_context().add_class("txt")
        cline.pack_start(code, True, True, 0)
        sendc = button("Send code")
        cline.pack_start(sendc, False, False, 0)
        coderow.pack_start(cline, False, False, 0)
        prog.pack_start(coderow, False, False, 0)
        # a picker (OpenCode's provider list…): its keys, and a box to type into it
        keyrow = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        kb_line = Gtk.Box(spacing=6)
        for title, k in (("↑", "up"), ("↓", "down"), ("Enter", "enter"), ("Space", "space"), ("Esc", "esc")):
            kbtn = button(title)
            kbtn.set_tooltip_text({"up": "Move up", "down": "Move down", "enter": "Choose",
                                   "space": "Tick or untick", "esc": "Go back or cancel"}[k])
            kbtn.connect("clicked", lambda _b, k=k: cur["login"] and cur["login"].key(k))
            kb_line.pack_start(kbtn, False, False, 0)
        keyrow.pack_start(kb_line, False, False, 0)
        tline = Gtk.Box(spacing=8)
        typed = Gtk.Entry()
        typed.set_placeholder_text("Type here, then Send")
        typed.set_tooltip_text("A key or password you paste here stays hidden")
        typed.get_style_context().add_class("txt")
        tline.pack_start(typed, True, True, 0)
        tsend = button("Send")
        tline.pack_start(tsend, False, False, 0)
        keyrow.pack_start(tline, False, False, 0)

        def send_typed(*_):
            text = typed.get_text()
            typed.set_text("")
            if cur["login"]:
                cur["login"].send(text + "\r")
        tsend.connect("clicked", send_typed)
        typed.connect("activate", send_typed)
        PICKER = __import__("re").compile(r"^[│|┃]?\s*[●○◆◇◻◼■□▲]", __import__("re").M)
        said = Gtk.Expander(label="What it says")
        said.get_style_context().add_class("sub")
        saidl = label("", "mono", wrap=True)
        saidl.set_selectable(True)
        saidl.set_max_width_chars(60)
        saidl.set_valign(Gtk.Align.END)
        said_box = Gtk.ScrolledWindow()            # a fixed height: the card doesn't grow with what it says
        said_box.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        said_box.set_size_request(-1, 130)
        said_box.add(saidl)
        said.add(said_box)

        def to_end():                               # follow the newest line, like a terminal
            adj = said_box.get_vadjustment()
            adj.set_value(adj.get_upper() - adj.get_page_size())
            return False

        def said_set(text):
            if text != saidl.get_text():
                saidl.set_text(text)
                GLib.timeout_add(60, to_end)        # once it has been laid out
        prog.pack_start(said, False, False, 0)
        prog.pack_start(keyrow, False, False, 0)          # the keys under the screen they work
        box.pack_start(prog, False, False, 0)
        cur = {"login": None, "url": None, "name": ""}
        choices = []                                   # the ways to sign in: hidden once one is picked
        other = button("Choose another way")
        other.set_halign(Gtk.Align.START)
        prog.pack_start(other, False, False, 0)

        def show_choices(on):
            for c in choices:
                (c.show_all if on else c.hide)()
            other.set_visible(not on)

        def choose_again():
            stop_login()
            prog.hide()
            show_choices(True)
            check()
        other.connect("clicked", lambda *_: choose_again())

        def stop_login():
            if cur["login"]:
                cur["login"].stop()
                cur["login"] = None
            if cur.get("poll"):
                GLib.source_remove(cur["poll"])
                cur["poll"] = 0
        box.connect("destroy", lambda *_: stop_login())      # the sheet closed: end a sign-in still waiting

        def open_url():
            if cur["url"]:
                from gi.repository import Gio
                try:
                    Gio.AppInfo.launch_default_for_uri(cur["url"], None)
                except GLib.Error:
                    P.in_background(lambda: P.run(["xdg-open", cur["url"]], timeout=20))
        opener.connect("clicked", lambda *_: open_url())

        def copy_url():
            if cur["url"]:
                from gi.repository import Gdk
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(cur["url"], -1)
                copier.set_label("Copied")
                GLib.timeout_add(1800, lambda: (copier.get_realized() and copier.set_label("Copy link"), False)[1])
        copier.connect("clicked", lambda *_: copy_url())

        def send_code(*_):
            c = code.get_text().strip()
            code.set_text("")
            if c and cur["login"]:
                cur["login"].send(c + "\r")
                ptext.set_text("Code sent. Checking it…")
        sendc.connect("clicked", send_code)
        code.connect("activate", send_code)

        def shown_text(text, urls):
            lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
            said_set("\n".join(lines[-40:]))
            if busy["what"].startswith("Starting"):
                busy["what"] = "Working"
            if PICKER.search(text) and not keyrow.get_visible():     # it's asking: show its screen and keys
                busy["what"] = ""                                    # waiting for you, not for it
                said_box.set_size_request(-1, 250)
                keyrow.show_all()
                said.set_label("What it shows")
                said.set_expanded(True)
                ptext.set_text("Choose with the buttons below, as you would with the keys.")
                sl.set_text("Waiting for you to choose")
            if keyrow.get_visible():
                tail = " ".join(lines[-4:]).lower()
                typed.set_visibility(not any(w in tail for w in ("key", "token", "password", "secret")))
            from urllib.parse import urlparse
            sign = [u for u in urls if (urlparse(u).hostname or "") not in ("localhost", "127.0.0.1", "::1")]
            sign.sort(key=lambda u: 0 if ("auth" in u or "login" in u) else 1)
            if sign and cur["url"] != sign[0]:
                cur["url"] = sign[0]
                links.show_all()
                ptext.set_text("Your browser should have opened the sign-in page. Finish signing in there; "
                               "this updates by itself. No page? Open it from here.")
                sl.set_text("Waiting for you to finish in the browser")
            if __import__("re").search(r"(paste|enter)[^\n]{0,40}code", text.lower()) and not coderow.get_visible():
                coderow.show_all()
            low = text.lower()
            if "login successful" in low or "successfully logged in" in low:
                ptitle.set_text("Signed in. Checking…")

        def finished(rc):
            cur["login"] = None
            spin.stop()
            spin.hide()
            other.hide()
            links.hide()
            coderow.hide()
            keyrow.hide()

            def result(signed):
                if more and sl.get_text() == cur.get("before"):
                    show_choices(True)
                    ptitle.set_text("Nothing was added")
                    ptext.set_text("Pick a way to sign in to try again, or press Done.")
                elif signed:
                    okdot.show()
                    ptitle.set_text("Account added" if more else f"Signed in to {tname}")
                    ptext.set_text("Press Done." if more else f"Press Add {tname} to finish.")
                    go.grab_focus()
                else:
                    show_choices(True)
                    ptitle.set_text("Sign-in didn't finish")
                    lines = [ln.strip() for ln in saidl.get_text().splitlines() if ln.strip()]
                    ptext.set_text((lines[-1][:160] + "\n" if lines and rc else "") + "Pick a way to sign in to try again.")
                    if rc and saidl.get_text():
                        said.show_all()
                        said.set_expanded(True)
            check(result)

        def in_terminal(cmd, name):
            """A sign-in that needs a real terminal (arrow-key menus): it opens in one, and this card
            watches the agent's own status until it changes."""
            stop_login()
            prog.show()
            ptop.show_all()
            okdot.hide()
            ptext.show()
            links.hide()
            coderow.hide()
            said.hide()
            show_choices(False)
            argv0 = cmd.split()[0]
            if not P.which(argv0):
                ptitle.set_text(f"{argv0} isn't installed on this computer")
                ptext.set_text("Install it, then pick a way to sign in again.")
                spin.stop()
                spin.hide()
                return
            import tempfile
            run_dir = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
            done = os.path.join(run_dir, f"orb-it-signin-{os.getpid()}-{int(GLib.get_monotonic_time())}")
            cur["before"] = sl.get_text()
            P.in_terminal(cmd, f"Sign in to {tname}", env=env, done_file=done)
            ptitle.set_text(f"Signing in: {name}")
            ptext.set_text("Finish in the terminal window that opened; this updates by itself when you're done.")
            spin.start()

            def wait():                          # nothing touches the agent until its sign-in has ended
                if not os.path.exists(done):
                    return True
                cur["poll"] = 0
                try:
                    rc = int(open(done).read().strip() or 1)
                    os.remove(done)
                except (OSError, ValueError):
                    rc = 1
                finished(rc)
                return False
            cur["poll"] = GLib.timeout_add(700, wait)

        def start(cmd, name):
            import shlex
            if cmd.startswith("terminal:"):
                return in_terminal(cmd[len("terminal:"):], name)
            stop_login()
            argv = shlex.split(cmd)
            prog.show()
            ptop.show_all()
            okdot.hide()
            ptext.show()
            said.show_all()
            said.set_expanded(False)
            links.hide()
            coderow.hide()
            keyrow.hide()
            said.set_label("What it says")
            said_box.set_size_request(-1, 130)
            show_choices(False)
            saidl.set_text("")
            cur["before"] = sl.get_text()
            cur["url"] = None
            if not P.which(argv[0]):
                ptitle.set_text(f"{argv[0]} isn't installed on this computer")
                ptext.set_text("Install it, then pick a way to sign in again.")
                spin.stop()
                spin.hide()
                return
            ptitle.set_text(f"Signing in: {name}")
            ptext.set_text("Getting the sign-in ready…")
            sd.set_color(AMBER)
            sl.set_text(f"Waiting for {t['name']} to start its sign-in")
            spin.start()
            try:
                cur["login"] = P.Login(argv, shown_text, finished, env=env)
            except OSError as e:
                spin.stop()
                spin.hide()
                other.hide()
                show_choices(True)
                ptitle.set_text("Couldn't start the sign-in")
                ptext.set_text(P.friendly(e, argv)[:160])
                check()                                   # the status line says how things really stand

        # not installed: the agent's own installer, run right here, before any way to sign in
        host, install_cmd = INSTALLERS[kind]
        inst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        inst.get_style_context().add_class("inner")
        inst.pack_start(label(f"{t['name']} isn't on this computer yet", "rowlabel"), False, False, 0)
        inst.pack_start(label(f"Orb-it can install it for you with its official installer from {host}. It goes in "
                              "your home folder, so no password is needed. It runs:", "sub", wrap=True), False, False, 0)
        icmd = label(install_cmd, "mono", wrap=True)
        icmd.set_selectable(True)
        inst.pack_start(icmd, False, False, 0)
        ibtn = button(f"Install {t['name']}", primary=True)
        ibtn.set_halign(Gtk.Align.START)
        inst.pack_start(ibtn, False, False, 0)
        box.pack_start(inst, False, False, 0)

        def install_text(text, _urls):
            busy["what"] = "Installing"
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            said_set("\n".join(lines[-40:]))
            if lines:
                ptext.set_text(lines[-1][:160])

        def install_done(rc):
            cur["login"] = None
            spin.stop()
            spin.hide()
            if installed(kind):
                okdot.show()
                ptitle.set_text(f"{t['name']} is installed")
                ptext.set_text("Now pick a way to sign in.")
                said.set_expanded(False)
                show_choices(True)
                for c in choices:                 # a way that needs a program installed just now
                    c.show_all()
                check()
            else:
                ptitle.set_text("The install didn't finish")
                lines = [ln.strip() for ln in saidl.get_text().splitlines() if ln.strip()]
                ptext.set_text((lines[-1][:160] if lines else "It stopped without saying why") +
                               "\nYou can try again, or run the command yourself in a terminal.")
                said.show_all()
                said.set_expanded(True)
                inst.show_all()

        def install():
            stop_login()
            inst.hide()
            prog.show()
            ptop.show_all()
            okdot.hide()
            ptext.show()
            links.hide()
            coderow.hide()
            said.show_all()
            said.set_expanded(True)
            other.hide()
            saidl.set_text("")
            ptitle.set_text(f"Installing {t['name']}…")
            ptext.set_text("Downloading…")
            spin.start()
            try:
                cur["login"] = P.Login(["bash", "-c", install_cmd], install_text, install_done)
            except OSError as e:
                install_done(1)
                ptext.set_text(P.friendly(e, "bash")[:160])
        ibtn.connect("clicked", lambda *_: install())

        ways = [w for w in t["signins"] if len(w) < 4 or P.which(w[3])] or [t["signins"][0]]
        if acct and kind == "gemini":              # another Gemini account is an Antigravity one
            ways = [w for w in t["signins"] if len(w) > 3 and w[3] == "agy"]
        for way in ways:
            name, sub, cmd = way[:3]
            if cmd:
                b = Gtk.Button()
                b.get_style_context().add_class("choice")
                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                inner.pack_start(label(name, "rowlabel"), False, False, 0)
                inner.pack_start(label(sub, "sub", wrap=True), False, False, 0)
                b.add(inner)
                b.connect("clicked", lambda _b, c=cmd, n=name: start(c, n))
                box.pack_start(b, False, False, 0)
                choices.append(b)
            else:                                     # a key: typed here, handed to the agent's login on stdin
                kb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                kb.get_style_context().add_class("inner")
                kb.pack_start(label(name, "rowlabel"), False, False, 0)
                kb.pack_start(label(sub + "; Orb-it doesn't keep it.", "sub", wrap=True), False, False, 0)
                line = Gtk.Box(spacing=8)
                key = Gtk.Entry()
                key.set_visibility(False)
                key.set_placeholder_text("sk-…")
                key.get_style_context().add_class("txt")
                use = button("Use key")

                def use_key(_w=None, key=key, name=name):
                    k = key.get_text().strip()
                    key.set_text("")
                    if not k:
                        return
                    stop_login()
                    prog.show()
                    ptop.show_all()
                    okdot.hide()
                    ptext.show()
                    links.hide()
                    coderow.hide()
                    said.hide()
                    show_choices(False)
                    other.hide()
                    ptitle.set_text(f"Signing in: {name}")
                    ptext.set_text("Handing the key to Codex…")
                    spin.start()

                    def keyed(r):
                        if isinstance(r, Exception):
                            r = (False, P.friendly(r, "codex"))
                        said_set("\n".join(r[1].splitlines()[-40:]))
                        finished(0 if r[0] else 1)
                    P.in_background(lambda: P.run(["codex", "login", "--with-api-key"], timeout=60, input=k + "\n",
                                                  env=env), keyed)
                use.connect("clicked", use_key)
                key.connect("activate", use_key)
                line.pack_start(key, True, True, 0)
                line.pack_start(use, False, False, 0)
                kb.pack_start(line, False, False, 0)
                box.pack_start(kb, False, False, 0)
                choices.append(kb)
        if more:
            go = button("Done", lambda: (win._close_sheet(), win.status.report()), primary=True)
            intro = (f"{t['name']} signs in with its own login; your password or key goes to it, not to Orb-it. "
                     "Each provider account you add shows up in OpenCode.")
        else:
            go = button(f"Add {tname}", lambda: (win._close_sheet(), add(who, acct)), primary=True)
            intro = (f"{tname} signs in with its own login; your password or key goes to it, not to Orb-it. "
                     f"Add {tname} unlocks once you're signed in.")
        win.sheet(f"Sign in to {tname}", intro, box, [go])
        signed_in(False)
        prog.hide()
        keyrow.hide()
        bar.hide()
        elapsed.hide()
        if installed(kind):
            inst.hide()
        else:
            show_choices(False)
        check()

    def inbox_running():
        run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        try:
            pid = int(open(os.path.join(run, "inbox-orb.pid")).read().strip())
            return b"inbox-orb.py" in open(f"/proc/{pid}/cmdline", "rb").read()
        except (OSError, ValueError):
            return False

    def test_request(who):
        """Send a harmless permission request the way the agent's own hook does, and say what came back."""
        import json as _json
        name, mine = display(who), P.AgentStore(INBOX, who)
        if not inbox_running():
            win.sheet("The inbox orb isn't running", f"Start it with Open at the top of this page, then test "
                      f"{name} again.", None, [])
            return
        gemini = kind_of(who) == "gemini"
        if not mine.get("approve_from_inbox"):
            what = "Answer commands here" if gemini else "Answer requests here"
            win.sheet(f"{what} is off for {name}", f"With it off, {name}'s requests ask only in its "
                      "terminal. Turn it on, then test again.", None, [])
            return
        if gemini and not mine.get("gemini_ask_commands"):
            win.sheet(f"Ask before it runs a command is off for {name}", f"With it off, {name}'s commands never "
                      "wait for you in the inbox, so there's nothing to test. Turn it on, then test again.", None, [])
            return
        wait = int(mine.get("approval_wait") or 60)
        hook = os.path.join(C, "inbox-orb", "agent-event")
        sid = "orbit-test"
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}   # not "in" Orb-it's terminal
        ev = {"session_id": sid, "hook_event_name": "PermissionRequest", "tool_name": "Bash",
              "tool_input": {"command": 'echo "Test request from Orb-it"',
                             "description": "A test from Orb-it: approve or deny it. Nothing runs either way."},
              "cwd": "/Orb-it test", "_orbit_test": True}
        if gemini:              # Antigravity's own format: a command it's about to run (asks when that's on)
            ev = {"hookEventName": "PreToolUse", "conversationId": sid, "cwd": "/Orb-it test", "_orbit_test": True,
                  "toolCall": {"name": "run_command",
                               "args": {"CommandLine": 'echo "Test request from Orb-it"'}}}
        state = {"open": True, "tick": 0, "start": GLib.get_monotonic_time() / 1e6}

        def send(event, timeout):
            r = subprocess.run(["python3", hook, who], input=_json.dumps(event), capture_output=True, text=True,
                               timeout=timeout, env=env)
            return r.stdout

        def end():                                  # the test session goes from the inbox (and its hook stops)
            P.in_background(lambda: send({"session_id": sid, "hook_event_name": "SessionEnd"}, 15))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        line = Gtk.Box(spacing=10)
        spin = Gtk.Spinner()
        spin.start()
        line.pack_start(spin, False, False, 0)
        left = label("", "sub", wrap=True)
        line.pack_start(left, False, False, 0)
        box.pack_start(line, False, False, 0)
        result = label("", "sheettext", wrap=True)
        result.set_max_width_chars(52)
        box.pack_start(result, False, False, 0)

        def closed(*_):
            if state["tick"]:
                GLib.source_remove(state["tick"])
                state["tick"] = 0
            if state["open"]:                       # closed before an answer: take the request back
                state["open"] = False
                end()
        box.connect("destroy", closed)

        def count():
            gone = GLib.get_monotonic_time() / 1e6 - state["start"]
            left.set_text(f"Waiting for your answer in the inbox · {max(0, int(wait - gone))} s left")
            return True

        def answered(out):
            if not state["open"]:
                return
            state["open"] = False
            if state["tick"]:
                GLib.source_remove(state["tick"])
                state["tick"] = 0
            end()
            try:
                reply = _json.loads(out) if isinstance(out, str) and out.strip() else {}
                if gemini:          # Antigravity: auto_approve, deny, or allow (no answer: its own rules decide)
                    got = {"auto_approve": "allow", "deny": "deny"}.get(reply.get("decision"))
                else:
                    got = reply.get("hookSpecificOutput", {}).get("decision", {}).get("behavior")
            except (ValueError, AttributeError):
                got = None
            spin.hide()
            if got in ("allow", "deny"):
                left.set_text(("✓ Approved" if got == "allow" else "✘ Denied") + " in the inbox")
                result.set_text(f"{name}'s requests reach the inbox, and your answer gets back to it. "
                                "Nothing was run.")
            elif isinstance(out, Exception):
                left.set_text("The test couldn't run")
                result.set_text(P.friendly(out, "python3"))
            else:
                left.set_text(f"No answer within {wait} s")
                then = (f"A real command would now go to {name}'s own rules" if gemini else
                        f"A real request would now ask in {name}'s terminal instead")
                result.set_text(f"{then}. If the request didn't show up in the inbox, try Reinstall hooks, then "
                                "test again.")
            result.show()
            if getattr(win, "_sheet_cancel", None):
                win._sheet_cancel.set_label("Close")

        win.sheet(f"Testing {name}", f"Orb-it sends the inbox a test request from {name}, the way its hook "
                  "would. Approve or deny it in the inbox (the orb in the corner): nothing runs either way.", box, [])
        result.hide()
        count()
        state["tick"] = GLib.timeout_add_seconds(1, count)
        P.in_background(lambda: send(ev, wait + 20), answered)

    def build():
        for ch in agents_box.get_children():
            ch.destroy()
        panels.clear()
        whos = linked()
        if not whos:
            agents_box.pack_start(label("No agents linked. Add one to see its sessions, requests, and plan usage "
                                        "in the inbox.", "sub", wrap=True), False, False, 0)
        for who in whos:
            t = AGENT_TYPES[kind_of(who)]
            acc = accounts().get(who) or {}
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            box.get_style_context().add_class("inner")
            btn = Gtk.Button()                   # the same broken-link icon as GitHub's Unlink
            btn.get_style_context().add_class("iconbtn")
            btn.add(P.Picture(P.icon_svg("unlink"), 20))
            btn.set_tooltip_text(f"Unlink {display(who)}")
            btn.set_valign(Gtk.Align.CENTER)
            btn.connect("clicked", lambda _b, w=who: unlink(w))
            top = row(display(who), "…", btn)
            top.get_children()[0].get_children()[0].get_style_context().add_class("big")
            box.pack_start(top, False, False, 0)
            if ":" in who and acc:
                cmd = label(acc.get("launcher", ""), "mono")
                cmd.set_selectable(True)
                box.pack_start(row("Start it with", acc.get("home", "").replace(os.path.expanduser("~"), "~", 1), cmd),
                               False, False, 0)
            mine = P.AgentStore(INBOX, who)               # this agent's own settings
            if t["answers"]:
                box.pack_start(row("Answer requests here", "Approve, deny, or answer questions from the inbox",
                                   P.switch(mine, "approve_from_inbox")), False, False, 0)
                box.pack_start(row("Permission requests wait", "Then they ask in the terminal instead",
                                   P.number(mine, "approval_wait", 10, 600, unit="s")), False, False, 0)
                box.pack_start(row("Questions wait", None, P.number(mine, "question_wait", 10, 900, unit="s")),
                               False, False, 0)
                box.pack_start(row("Plan usage alerts", "When this much is left, once at each step",
                                   P.int_list(mine, "usage_warn_pct")), False, False, 0)
            elif kind_of(who) == "gemini":            # its questions here; its commands only if you want
                box.pack_start(label("Its questions show in the inbox as waiting for you; you answer them in its "
                                     "terminal.", "sub", wrap=True), False, False, 0)
                box.pack_start(row("Answer commands here", "Only when Ask before it runs a command is on",
                                   P.switch(mine, "approve_from_inbox")), False, False, 0)
                box.pack_start(row("Ask before it runs a command", "Antigravity can't say when it would ask, so "
                                   "every command waits for you here", P.switch(mine, "gemini_ask_commands")),
                               False, False, 0)
                box.pack_start(row("Commands wait", "Then its own rules decide",
                                   P.number(mine, "approval_wait", 10, 600, unit="s")), False, False, 0)
                box.pack_start(row("Plan usage alerts", "When this much is left, once at each step",
                                   P.int_list(mine, "usage_warn_pct")), False, False, 0)
            else:
                box.pack_start(label(f"The inbox shows what {t['name']} is doing and when it wants your permission; "
                                     "you answer it in its own terminal.", "sub", wrap=True), False, False, 0)
            box.pack_start(row("Hide sessions quiet for", "Not heard from in this long",
                               P.number(mine, "stale_hours", 1, 72, unit="h")), False, False, 0)
            bb = Gtk.Box(spacing=10)
            bb.pack_start(button("Reinstall hooks", lambda w=who: run_hooks(
                hooks_cmd(w), f"Reinstalling {display(w)}'s hooks…", f"{display(w)}: hooks reinstalled")),
                False, False, 0)
            if t["answers"] or kind_of(who) == "gemini":
                bb.pack_start(button("Test a request", lambda w=who: test_request(w)), False, False, 0)
            box.pack_start(bb, False, False, 0)
            agents_box.pack_start(box, False, False, 0)
            panels.append((who, top))
        add_btn.set_sensitive(True)
        add_btn.set_tooltip_text(None)
        agents_box.show_all()
        M.line_up(ag)
        show_agents()

    def show_agents():
        for who, top in panels:
            t = AGENT_TYPES[kind_of(who)]
            ok, note = win.status.row(f"{display(who)} hooks")
            n = __import__("re").search(r"(\d+) inbox hooks?", M.strip_dim(note))
            top.sub_label.set_text(f"Linked · {n.group(1)} hooks installed{t['trust']}" if n and ok
                                   else "Linked · its hooks are missing: Reinstall hooks")
    win.status.listeners.append(show_agents)
    build()
    left.pack_start(P.ai_only(ag), False, False, 0)
    for lb in [w for w in _all_labels(pg) if w.get_text() == M.BLURB.get("inbox")]:
        P.ai_text(lb, M.BLURB["inbox"], "Alerts and notifications.")

    al = card("Alerts")
    al.pack_start(row("Inbox's own alerts", None, P.switch(INBOX, "alerts")), False, False, 0)
    al.pack_start(row("Low disk space", "Less free than this", P.number(INBOX, "disk_free_pct", 1, 50, unit="%")),
                  False, False, 0)
    al.pack_start(row("CPU overheating", "At the System orb's hot limit for a minute", P.switch(INBOX, "cpu_alert")),
                  False, False, 0)
    al.pack_start(row("Virtual machine stopping", None, P.switch(INBOX, "winboat_alerts")), False, False, 0)
    al.pack_start(row("Meetings heads-up", "Minutes before a calendar event starts",
                      P.number(INBOX, "meeting_heads_up_min", 0, 60, unit="min")), False, False, 0)
    right.pack_start(al, False, False, 0)

    no = card("Notifications")
    no.pack_start(row("This is your notification service", "Apps' notifications land here instead of pop-ups"),
                  False, False, 0)
    no.pack_start(row("Keep the newest", None, P.number(INBOX, "keep", 5, 500)), False, False, 0)
    no.pack_start(row("Tidy away after", None, P.number(INBOX, "note_hours", 1, 168, unit="h")), False, False, 0)
    r = row("Chime for every new one", "x", P.switch(INBOX, "chime_all"))
    P.ai_text(r.sub_label, "Off: only when an agent needs you or a meeting is near", "Off: only when a meeting is near")
    no.pack_start(r, False, False, 0)
    no.pack_start(row("Don't collect from", "Apps to ignore"), False, False, 0)
    no.pack_start(P.chips(INBOX, "ignore_apps"), False, False, 0)
    right.pack_start(no, False, False, 0)
    return pg


# ------------------------------------------------------------------ System
# The System orb's rings, outer to inner: (id, name, line under it, theme colour, its default)
RING_INFO = (("cpu", "CPU", "Use across all cores", "blue", "#4fb3ff"),
             ("mem", "Memory", None, "green", "#5fdc8f"),
             ("gpu", "GPU", "Use of the graphics card", "amber", "#ffc247"),
             ("disk", "Disk", None, "text", "#e6eef3"))
RING_TARGET = "ORBIT_RING"
MAX_RINGS = 6                  # the orb's limit: past this they're too thin to read
# disk rings take these colours in turn (theme colour, its default)
DISK_COLOURS = (("text", "#e6eef3"), ("purple", "#b58cff"), ("pink", "#f27fe0"), ("lime", "#a3e05a"),
                ("rose", "#ff5a6e"), ("teal", "#3fd6d0"))


def is_disk(ring):
    """"disk" (the fullest drive) or "disk:/mount/point" (that drive)."""
    return ring == "disk" or ring.startswith("disk:/")


def saved_rings():
    """[[ring, on, colour]] outer to inner: the saved order, then any ring the file doesn't mention yet, off.
    Every drive found gets a ring of its own ("disk:/mount/point"), each in its own colour; a drive that isn't
    plugged in keeps its ring (and where you put it) until you forget it. colour is None for the other rings.
    The old "fullest drive" ring is gone: if it was on, the drive that's fullest now has its ring on instead."""
    fixed = [r[0] for r in RING_INFO if r[0] != "disk"]
    out, fullest_on = [], False
    for item in SYSTEM.get("rings") or []:
        if not (isinstance(item, list) and len(item) in (2, 3) and isinstance(item[0], str)):
            continue
        ring = item[0]
        if ring == "disk":
            fullest_on = item[1] is True
            continue
        if is_disk(ring) and ("/boot" in ring or "/efi" in ring):
            continue                              # boot partitions: never listed or given a ring
        if (ring in fixed or is_disk(ring)) and ring not in [o[0] for o in out]:
            out.append([ring, item[1] is True, item[2] if len(item) == 3 and isinstance(item[2], str) else None])
    if not out:
        out = [["cpu", True, None], ["mem", True, None], ["gpu", True, None]]
    out += [[i, False, None] for i in fixed if i not in [o[0] for o in out]]
    try:
        SS = _stats()
        found = SS.drives()
        fullest = SS.fullest_disk(max_age=0) if fullest_on else None
    except Exception:
        found, fullest = [], None
    new = [["disk:" + d["path"], bool(fullest and fullest["path"] == d["path"]), None] for d in found
           if "disk:" + d["path"] not in [o[0] for o in out]]
    if fullest:
        for o in out:
            if o[0] == "disk:" + fullest["path"]:
                o[1] = True
    if new:                                   # after the last disk ring, else at the end
        last = max((k for k, o in enumerate(out) if is_disk(o[0])), default=None)
        at = last + 1 if last is not None else len(out)
        out[at:at] = new
    used = [o[2] for o in out if is_disk(o[0]) and o[2]]
    for k, o in enumerate(out):              # disk rings without a colour get the next one
        if is_disk(o[0]) and not o[2]:
            free = [c for c, _d in DISK_COLOURS if c not in used]
            o[2] = free[0] if free else DISK_COLOURS[k % len(DISK_COLOURS)][0]
            used.append(o[2])
    return out


def _stats():
    import sys as _sys
    d = os.path.join(C, "system-orb")
    if d not in _sys.path:
        _sys.path.append(d)
    import stats as SS
    return SS


def visible_rings():
    """How many rings the System orb is showing: the ones that are on (up to 6), less any it has nothing to
    show for (GPU without a card that reports use, Temperature without a sensor, a drive that isn't mounted)."""
    on = [o[0] for o in saved_rings() if o[1]][:MAX_RINGS]
    try:
        SS = _stats()
        if "gpu" in on and not SS.Gpu().present:
            on.remove("gpu")
        for ring in [r for r in on if is_disk(r)]:
            if not (SS.fullest_disk() if ring == "disk" else SS.drive_at(ring[5:])):
                on.remove(ring)
    except Exception:
        pass
    return len(on)


def vms_mod():
    """The System orb's vms.py (finding and controlling virtual machines), shared with Orb-it."""
    import sys as _sys
    d = os.path.join(C, "system-orb")
    if d not in _sys.path:
        _sys.path.append(d)
    try:
        import vms as V
        return V
    except Exception:
        return None


VM_DOTS = {"running": "#5fdc8f", "paused": "#ffc247", "missing": "#ff5a5a", "unreachable": "#ff5a5a"}
VM_HINTS = (("permission denied", "add yourself to the libvirt group (sudo usermod -aG libvirt $USER), then log out and in"),
            ("authentication", "add yourself to the libvirt group (sudo usermod -aG libvirt $USER), then log out and in"),
            ("token was refused", "check the token ID and secret, and that the token has permission to see VMs"),
            ("certificate has changed", "remove the server and add it again if you changed its certificate"))


def vm_card(win):
    """Orb-it's side of the System orb's virtual machines: which are in the panel (in order), which were
    found and not added, which you said no to, and Proxmox servers. Saved to ~/.config/system-orb/vms.json,
    which the orb reads as it changes."""
    V = vms_mod()
    vm = card("Virtual machines")
    if V is None:
        vm.pack_start(label("The System orb's vms.py is missing: reinstall the System orb.", "sub", wrap=True),
                      False, False, 0)
        return vm
    finder = V.Finder()
    look = {"found": {}, "problems": {}, "busy": False, "when": None}
    st = V.load()

    def live_switch(key):
        sw = Gtk.Switch()
        sw.set_active(bool(V.load()[key]))
        sw.connect("notify::active", lambda w, _p: (V.change(lambda d: d.__setitem__(key, w.get_active())),
                                                    win.say("Saved")))
        return sw
    vm.pack_start(row("Show VM stats", "Each machine's state, its use, and a quick way in", live_switch("show")), False,
                  False, 0)
    vm.pack_start(row("Ask about new machines", "Detects new VMs and asks to add them to your system monitor",
                      live_switch("ask")), False, False, 0)

    lists = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    vm.pack_start(lists, False, False, 0)
    status = label("", "sub", wrap=True)
    foot = Gtk.Box(spacing=10)
    again = button("Find my VMs", lambda: refresh(manual=True))
    foot.pack_start(again, False, False, 0)
    foot.pack_start(button("Add manually", lambda: add_manually()), False, False, 0)
    vm.pack_start(foot, False, False, 0)
    vm.pack_start(status, False, False, 0)
    targets = [Gtk.TargetEntry.new("ORBIT_VM", Gtk.TargetFlags.SAME_APP, 0)]

    def state_of(x):
        m = look["found"].get(x["id"])
        if m:
            return m, m["state"]
        if look["when"] is None:
            return None, None
        kind_problem = any(k.split(":")[0] == x["kind"] for k in look["problems"])
        return None, "unreachable" if kind_problem else "missing"

    def sub_for(x, m, state):
        where = (m or {}).get("where") or V.KIND_NAMES.get(x["kind"], x["kind"])
        return f"{where} · {V.STATE_NAMES.get(state, state)}" if state else where

    def heading(text):
        h = label(text, "rowlabel")
        h.set_margin_top(4)
        return h

    def machine_line(x, m, state, control, handle=None):
        line = Gtk.Box(spacing=8)
        if handle is not None:
            line.pack_start(handle, False, False, 0)
        line.pack_start(dot(VM_DOTS.get(state, "#6b7682"), 9), False, False, 0)
        r = row(x["name"], sub_for(x, m, state), control)
        line.pack_start(r, True, True, 0)
        return line

    def rebuild(force=False):
        s = V.load()
        sig = json.dumps([s, sorted((m["id"], m["state"]) for m in look["found"].values()), look["problems"],
                          look["busy"], look["when"] is None], sort_keys=True, default=str)
        if not force and sig == getattr(lists, "sig", None):
            show_status()
            return
        lists.sig = sig
        keep = P.remember_focus(win, lists)               # (it looks again every so often: the keyboard stays)
        for c in lists.get_children():
            lists.remove(c)
        added_ids = {x["id"] for x in s["added"]}
        ignored_ids = {x["id"] for x in s["ignored"]}
        # in the panel, in order (drag to move)
        lists.pack_start(heading("In the panel" if s["added"] else "In the panel: none yet"), False, False, 0)
        if s["added"]:
            lb = Gtk.ListBox()
            lb.set_selection_mode(Gtk.SelectionMode.NONE)
            lb.get_style_context().add_class("rings")

            def moved(target, ctx, x_, y, data, _info, t):
                src_id = data.get_data().decode() if data.get_data() else ""
                src = next((r for r in lb.get_children() if r.vm_id == src_id), None)
                lb.drag_unhighlight_row()
                if src is None or src is target:
                    Gtk.drag_finish(ctx, False, False, t)
                    return
                idx = target.get_index() + (1 if y > target.get_allocated_height() / 2 else 0)
                if src.get_index() < idx:
                    idx -= 1
                lb.remove(src)
                lb.insert(src, idx)
                Gtk.drag_finish(ctx, True, False, t)
                V.reorder([r.vm_id for r in lb.get_children()])
                win.say("Saved · the panel shows them in this order")
            for x in s["added"]:
                m, state = state_of(x)
                r = Gtk.ListBoxRow()
                r.vm_id = x["id"]
                r.set_activatable(False)
                handle = Gtk.EventBox()
                handle.set_tooltip_text("Drag to move")
                grip = label("⠿", "sub")
                grip.set_margin_start(6)
                grip.set_margin_end(6)
                handle.add(grip)
                handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.MOVE)
                handle.connect("drag-data-get", lambda w, ctx, data, i, t, vid=x["id"]:
                               data.set(data.get_target(), 8, vid.encode()))
                handle.connect("realize", lambda w: w.get_window().set_cursor(
                    Gdk.Cursor.new_from_name(w.get_display(), "grab")))
                rm = button("Remove", lambda x=x: remove(x))
                line = machine_line(x, m, state, rm, handle)
                line.set_margin_top(6)
                line.set_margin_bottom(6)
                line.set_margin_end(4)                    # (room for the focus ring: the list cuts off past it)
                r.add(line)
                r.handle = handle
                r.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, targets, Gdk.DragAction.MOVE)
                r.connect("drag-motion", lambda w, ctx, x_, y, t: (lb.drag_highlight_row(w), False)[1])
                r.connect("drag-leave", lambda *_: lb.drag_unhighlight_row())
                r.connect("drag-data-received", moved)
                lb.add(r)
            lists.pack_start(lb, False, False, 0)
            lists.vm_list = lb
        # found, not added
        new = [m for m in look["found"].values() if m["id"] not in added_ids and m["id"] not in ignored_ids]
        if new:
            lists.pack_start(heading("Found, not added"), False, False, 0)
            for m in new:
                ctl = Gtk.Box(spacing=8)
                ctl.pack_start(button("Ignore", lambda m=m: ignore(m)), False, False, 0)
                ctl.pack_start(button("Add", lambda m=m: add(m), primary=True), False, False, 0)
                lists.pack_start(machine_line(m, m, m["state"], ctl), False, False, 0)
        # said no to
        if s["ignored"]:
            ex = Gtk.Expander(label=f"Ignored ({len(s['ignored'])}): never asked about")
            ex.get_style_context().add_class("sub")
            ib = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            ib.set_margin_top(8)
            for x in s["ignored"]:
                m, state = state_of(x)
                ib.pack_start(machine_line(x, m, state if m else None, button("Add", lambda x=x: add(x))),
                              False, False, 0)
            ex.add(ib)
            ex.set_expanded(getattr(lists, "ignored_open", False))
            ex.connect("notify::expanded", lambda w, _p: setattr(lists, "ignored_open", w.get_expanded()))
            lists.pack_start(ex, False, False, 0)
        # Proxmox servers
        if s["proxmox"]:
            lists.pack_start(heading("Proxmox servers"), False, False, 0)
            for sv in s["proxmox"]:
                why = look["problems"].get(f"proxmox:{sv['id']}")
                n = sum(1 for m in look["found"].values() if m.get("server") == sv["id"])
                sub = (f"{sv['host']}:{sv.get('port', 8006)} · " +
                       (f"can't reach it: {why}" if why else (f"{n} machine{'s' if n != 1 else ''}"
                                                              if look["when"] else "…")))
                lists.pack_start(row(sv.get("name") or sv["host"], sub,
                                     button("Remove", lambda sv=sv: remove_server(sv))), False, False, 0)
        show_status()
        lists.show_all()
        GLib.idle_add(lambda: (keep(), False)[1])

    def show_status():
        """When it last looked, what it looked in, and what couldn't be asked (with what to do about it)."""
        bits = []
        yes, no = look.get("searched") or ([], [])
        if look["when"]:
            bits.append(f"Searched: {', '.join(yes)}" if yes else "Searched: no virtual machine software found")
            if no:
                bits.append(f"Not installed, or no machines: {', '.join(no)}")
        for k, why in look["problems"].items():
            if k.startswith("proxmox:"):
                continue
            hint = next((h for key, h in VM_HINTS if key in why.lower()), "")
            name = V.KIND_NAMES.get(k.split(":")[0], k) + (f" on {V.Libvirt(k.split(':', 1)[1]).host()}" if
                                                             k.startswith("libvirt:") else "")
            bits.append(f"{name}: {why}" + (f" ({hint})" if hint else ""))
        when = look["when"]
        status.set_text(("Looking…" if look["busy"] and not when else
                         (f"Looked at {when}" if when else "")) + ("\n" + "\n".join(bits) if bits else ""))

    def refresh(manual=False):
        if look["busy"]:
            if manual:                                # already looking: say what it found when it's done
                look["manual"] = True
                again.set_label("Searching…")
                again.set_sensitive(False)
            return
        look["busy"] = True
        look["manual"] = manual
        again.set_sensitive(False)
        if manual:
            again.set_label("Searching…")
        rebuild()

        def done(res):
            look["busy"] = False
            again.set_sensitive(True)
            again.set_label("Find my VMs")
            if not isinstance(res, Exception):
                look["found"], look["problems"], look["searched"] = res
            look["when"] = datetime.datetime.now().strftime("%H:%M:%S")
            manual_ = look.pop("manual", False)
            rebuild(manual_)
            if manual_:
                s = V.load()
                known = {x["id"] for x in s["added"]} | {x["id"] for x in s["ignored"]}
                new = [m for m in look["found"].values() if m["id"] not in known]
                if new:
                    win.say(f"Found {len(new)} new virtual machine{'s' if len(new) != 1 else ''}: "
                            "they're under Found, not added", 6)
                else:
                    n = len(look["found"])
                    win.say("Search finished: no new virtual machines" +
                            (f" ({n} already in the panel or ignored)" if n else ""), 6)
        P.in_background(lambda: (finder.find(), dict(finder.problems), finder.looked_at()), done)

    def add(m):
        V.add(m)
        win.say(f"{m['name']} is in the System orb's panel now")
        rebuild(True)

    def ignore(m):
        V.ignore(m)
        win.say(f"{m['name']}: ignored · it won't be asked about again")
        rebuild(True)

    def remove(x):
        V.ignore(x)
        win.say(f"{x['name']} left the panel · it's under Ignored if you want it back")
        rebuild(True)

    def remove_server(sv):
        def go():
            V.secret_clear(sv["id"])
            pre = f"proxmox:{sv['id']}:"
            V.change(lambda d: (d.__setitem__("proxmox", [x for x in d["proxmox"] if x["id"] != sv["id"]]),
                                d.__setitem__("added", [x for x in d["added"] if not x["id"].startswith(pre)]),
                                d.__setitem__("ignored", [x for x in d["ignored"] if not x["id"].startswith(pre)])))
            win.say(f"{sv.get('name') or sv['host']} removed · its token is gone from your keyring")
            refresh()
        win.confirm(f"Remove {sv.get('name') or sv['host']}?",
                    "Its machines leave the System orb's panel, and its API token's secret is deleted from your "
                    "keyring. The token itself stays in Proxmox until you delete it there.", "Remove", go, danger=True)

    def add_proxmox():
        if not V.keyring_ready():
            win.confirm("Proxmox needs your keyring", "The API token's secret is kept in your keyring (KDE Wallet), "
                        "never in a file, through secret-tool. Install it first: " + PH.install_cmd("libsecret"),
                        "OK", lambda: None)
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        ents = {}
        for key, head, hint in (("host", "Address", "pve.lan, 192.168.1.20, or pve.lan:8006"),
                                ("token_id", "API token ID", "user@pve!orbs"),
                                ("secret", "Secret", "shown once in Proxmox when you made the token"),
                                ("name", "Name (optional)", "what the panel calls it")):
            e = Gtk.Entry()
            e.set_placeholder_text(hint)
            e.get_style_context().add_class("txt")
            if key == "secret":
                e.set_visibility(False)
                e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            box.pack_start(label(head, "sub"), False, False, 0)
            box.pack_start(e, False, False, 0)
            ents[key] = e
        result = label("", "sub", wrap=True)
        box.pack_start(result, False, False, 0)
        nxt = button("Connect", primary=True)
        nxt.set_sensitive(False)

        def ready(*_):
            nxt.set_sensitive(all(ents[k].get_text().strip() for k in ("host", "token_id", "secret")))
        for e in ents.values():
            e.connect("changed", ready)

        def server():
            host = ents["host"].get_text().strip().replace("https://", "").rstrip("/")
            port = 8006
            if ":" in host and host.rsplit(":", 1)[1].isdigit():
                host, port = host.rsplit(":", 1)[0], int(host.rsplit(":", 1)[1])
            import re as _re
            sid = _re.sub(r"[^a-z0-9]+", "-", f"{host}-{port}".lower()).strip("-")
            return {"id": sid, "name": ents["name"].get_text().strip() or host, "host": host, "port": port,
                    "token_id": ents["token_id"].get_text().strip(), "fingerprint": ""}

        def connect():
            sv = server()
            nxt.set_sensitive(False)
            result.set_text(f"Asking {sv['host']}:{sv['port']}…")

            def probed(res):
                ready()
                if isinstance(res, Exception):
                    result.set_text(f"Couldn't reach it: {res}")
                    return
                trust(sv, res[1])
            P.in_background(lambda: V.proxmox_call(sv, "GET", "/", probe=True), probed)

        def trust(sv, fp):
            secret = ents["secret"].get_text()
            ents["secret"].set_text("")
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            fpl = label(fp, "mono", wrap=True)
            fpl.set_selectable(True)
            tb.pack_start(fpl, False, False, 0)
            res_l = label("", "sub", wrap=True)
            tb.pack_start(res_l, False, False, 0)
            ok = button("Trust and add", primary=True)

            def go():
                ok.set_sensitive(False)
                res_l.set_text("Saving the secret to your keyring and checking the token…")
                srv = dict(sv, fingerprint=fp)

                def work():
                    stored, why = V.secret_store(srv["id"], secret)
                    if not stored:
                        raise RuntimeError(f"your keyring didn't take it: {why or 'no answer'}")
                    try:
                        V.proxmox_call(srv, "GET", "/cluster/resources?type=vm")     # what the panel will ask
                    except Exception:
                        V.secret_clear(srv["id"])
                        raise
                    return srv

                def done(r):
                    if isinstance(r, Exception):
                        ok.set_sensitive(True)
                        res_l.set_text(f"Not added: {r}")
                        return
                    V.change(lambda d: d.__setitem__("proxmox", [x for x in d["proxmox"] if x["id"] != r["id"]] + [r]))
                    win._close_sheet()
                    win.say(f"{r['name']} added · its machines show under Found, not added")
                    refresh()
                P.in_background(work, done)
            ok.connect("clicked", lambda *_: go())
            win.sheet("Trust this certificate?",
                      f"Proxmox at {sv['host']} uses its own certificate. Check that this SHA-256 fingerprint matches "
                      "the one in Proxmox (the node, then System, then Certificates). The panel only talks to the "
                      "server with this certificate.", tb, [ok])
        nxt.connect("clicked", lambda *_: connect())
        for e in ents.values():
            e.connect("activate", lambda *_: connect() if nxt.get_sensitive() else None)
        win.sheet("Add a Proxmox server",
                  "Make an API token in Proxmox (Datacenter, then Permissions, then API Tokens) with permission to "
                  "see and power your VMs. Its secret goes to your keyring (KDE Wallet), never to a file.", box,
                  [back_button(), nxt])
        ents["host"].grab_focus()

    # ---------------- Add manually: pick the kind, then that kind's own sheet
    def choice(title, sub, cb):
        b = Gtk.Button()
        b.get_style_context().add_class("choice")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        inner.pack_start(label(title, "rowlabel"), False, False, 0)
        inner.pack_start(label(sub, "sub", wrap=True), False, False, 0)
        b.add(inner)
        b.connect("clicked", lambda *_: cb())
        b.connect("enter-notify-event", lambda w, *_: (w.grab_focus(), False)[1])
        return b

    def add_manually():
        refresh()                                     # so each kind's sheet shows what's there now
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        missing = set((look.get("searched") or ([], []))[1])
        for title, sub, cb, kind in (
                ("Proxmox VE server", "Its address and an API token: every VM and container on it", add_proxmox, None),
                ("virt-manager", "Machines on this PC, or another computer's (a connection over ssh)", add_libvirt,
                 None),
                ("VMware", "From its library, or a .vmx file that isn't in it", add_vmware, "VMware"),
                ("VirtualBox", "Registered machines, or a .vbox file that isn't registered yet", add_vbox, "VirtualBox"),
                ("GNOME Boxes", "Its machines, from Fedora's Boxes or Flathub's", add_boxes, "GNOME Boxes"),
                ("WinBoat", "Windows in a container", add_winboat, "WinBoat")):
            if kind in missing:
                sub += " · not installed here, or no machines yet"
            box.pack_start(choice(title, sub, cb), False, False, 0)
        win.sheet("Add a virtual machine", "Which kind?", box, [])

    def back_button():
        return button("Back", lambda: add_manually())

    def found_rows(kinds, empty, only=None):
        """The machines found of these kinds, each with Add (or where it is already)."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        s = V.load()
        added = {x["id"] for x in s["added"]}
        ms = [m for m in look["found"].values() if m["kind"] in kinds and (only is None or only(m))]
        if not ms:
            box.pack_start(label(empty, "sub", wrap=True), False, False, 0)
            return box
        for m in ms:
            if m["id"] in added:
                ctl = label("In the panel", "sub")
            else:
                ctl = button("Add", primary=True)
                ctl.connect("clicked", lambda b, m=m: (V.add(m), b.set_label("Added"), b.set_sensitive(False),
                                                       win.say(f"{m['name']} is in the System orb's panel now"),
                                                       rebuild(True)))
            box.pack_start(machine_line(m, m, m["state"], ctl), False, False, 0)
        return box

    def machines_sheet(title, text, kinds, empty, extra=None, buttons=()):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        if look["busy"] and look["when"] is None:
            box.pack_start(label("Searching…", "sub"), False, False, 0)
        box.pack_start(found_rows(kinds, empty, lambda m: not (m.get("uri") and V.Libvirt(m["uri"]).remote)),
                       False, False, 0)
        if extra is not None:
            box.pack_start(extra, False, False, 0)
        win.sheet(title, text, box, [back_button(), *buttons])

    def add_winboat():
        machines_sheet("WinBoat", "WinBoat keeps Windows in a Docker or Podman container. It's found from its own "
                       "settings (~/.local/share/winboat-app).", ("winboat",),
                       "WinBoat wasn't found. Install WinBoat and set up Windows in it, then Find my VMs.")

    def add_boxes():
        machines_sheet("GNOME Boxes", "Boxes' machines are found where it keeps them: ~/.config/libvirt/qemu for "
                       "Fedora's Boxes, ~/.var/app/org.gnome.Boxes for Flathub's.", ("session", "boxes"),
                       "No GNOME Boxes machines were found. Make one in Boxes, then Find my VMs.")

    def pick_file(title, pattern, what):
        dlg = Gtk.FileChooserNative.new(title, win, Gtk.FileChooserAction.OPEN, "Choose", "Cancel")
        f = Gtk.FileFilter()
        f.set_name(what)
        f.add_pattern(pattern)
        dlg.add_filter(f)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        dlg.destroy()
        return path

    def add_vmware():
        import shutil
        result = label("", "sub", wrap=True)
        extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        extra.pack_start(label("A machine that isn't in VMware's library: choose its .vmx file.", "sub", wrap=True),
                         False, False, 0)
        extra.pack_start(result, False, False, 0)
        choose = button("Choose a .vmx file…", primary=True)
        if not shutil.which("vmrun"):
            choose.set_sensitive(False)
            result.set_text("VMware Workstation or Player isn't installed (vmrun wasn't found).")

        def go():
            path = pick_file("A VMware machine", "*.vmx", "VMware machines (.vmx)")
            if not path:
                return
            m = {"id": f"vmware:{path}", "name": V.vmx_name(path), "kind": "vmware"}
            V.change(lambda d: d.__setitem__("vmware_files", sorted(set(d.get("vmware_files", [])) | {path})))
            V.add(m)
            win._close_sheet()
            win.say(f"{m['name']} is in the System orb's panel now")
            refresh()
        choose.connect("clicked", lambda *_: go())
        machines_sheet("VMware", "Machines in VMware's library are found by Find my VMs.", ("vmware",),
                       "None found in VMware's library.", extra, [choose])

    def add_vbox():
        import shutil
        result = label("", "sub", wrap=True)
        extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        extra.pack_start(label("A machine VirtualBox doesn't know yet: choose its .vbox file. It's registered with "
                               "VirtualBox, as its Add does.", "sub", wrap=True), False, False, 0)
        extra.pack_start(result, False, False, 0)
        choose = button("Choose a .vbox file…", primary=True)
        if not shutil.which("VBoxManage"):
            choose.set_sensitive(False)
            result.set_text("VirtualBox isn't installed (VBoxManage wasn't found).")

        def go():
            path = pick_file("A VirtualBox machine", "*.vbox", "VirtualBox machines (.vbox)")
            if not path:
                return
            result.set_text("Registering it with VirtualBox…")
            choose.set_sensitive(False)

            def done(r):
                choose.set_sensitive(True)
                m, why = r if not isinstance(r, Exception) else (None, str(r))
                if not m:
                    result.set_text(f"Not added: {why}")
                    return
                V.add(m)
                win._close_sheet()
                win.say(f"{m['name']} is in the System orb's panel now")
                refresh()
            P.in_background(lambda: V.vbox_register(path), done)
        choose.connect("clicked", lambda *_: go())
        machines_sheet("VirtualBox", "Machines registered with VirtualBox are found by Find my VMs.", ("vbox",),
                       "None registered with VirtualBox.", extra, [choose])

    def add_libvirt():
        result = label("", "sub", wrap=True)
        remote_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        extra.pack_start(label("Another computer", "rowlabel"), False, False, 0)
        e = Gtk.Entry()
        e.set_placeholder_text("qemu+ssh://you@server/system")
        e.get_style_context().add_class("txt")
        extra.pack_start(label("Its connection, as virt-manager would use it. ssh has to get in with a key "
                               "(ssh-copy-id you@server), never a password.", "sub", wrap=True), False, False, 0)
        extra.pack_start(e, False, False, 0)
        extra.pack_start(result, False, False, 0)
        extra.pack_start(remote_list, False, False, 0)
        connect = button("Connect", primary=True)
        connect.set_sensitive(False)
        e.connect("changed", lambda *_: connect.set_sensitive("://" in e.get_text()))

        def go():
            uri = e.get_text().strip()
            connect.set_sensitive(False)
            result.set_text(f"Asking {uri}…")
            for c in remote_list.get_children():
                remote_list.remove(c)

            def done(r):
                connect.set_sensitive(True)
                if isinstance(r, Exception):
                    why = str(r)
                    hint = " (ssh needs a key: ssh-copy-id you@server)" if "permission denied" in why.lower() or \
                        "authentic" in why.lower() else ""
                    result.set_text(f"Couldn't connect: {why}{hint}")
                    return
                V.change(lambda d: d.__setitem__("libvirt_hosts", sorted(set(d.get("libvirt_hosts", [])) | {uri})))
                for m in r:
                    look["found"][m["id"]] = m
                result.set_text(f"{len(r)} machine{'s' if len(r) != 1 else ''} there. Find my VMs keeps looking "
                                f"there from now on.")
                remote_list.pack_start(found_rows(("libvirt",), "None there.", lambda m: m.get("uri") == uri),
                                       False, False, 0)
                for c in remote_list.get_children():
                    c.show_all()
                rebuild(True)
            P.in_background(lambda: V.Libvirt(uri).machines(), done)
        connect.connect("clicked", lambda *_: go())
        e.connect("activate", lambda *_: go() if connect.get_sensitive() else None)
        machines_sheet("virt-manager", "Machines on this PC are found by Find my VMs.", ("libvirt",),
                       "None found on this PC (virt-manager isn't installed, or it has no machines).", extra,
                       [connect])
        e.grab_focus()

    def tick():
        if not vm.get_mapped():
            return True
        if win.stack.get_visible_child_name() == "system":
            refresh()
        return True
    rebuild()
    refresh()
    GLib.timeout_add_seconds(8, tick)
    vm.refresh = refresh
    vm.lists = lists
    return vm


def rings_card():
    """Which rings the System orb shows, and their order: drag a row to move it. Every drive found has a disk
    ring of its own, off until you turn it on, each in its own colour."""
    ri = card("Rings on the orb")
    ri.pack_start(label("Outer to inner. Drag to reorder. Colours come from Universe-all's Style. Up to 6 at once; "
                        "with none, the orb shows just the temperature dot.",
                        "sub", wrap=True), False, False, 0)
    lb = Gtk.ListBox()
    lb.set_selection_mode(Gtk.SelectionMode.NONE)
    lb.get_style_context().add_class("rings")
    none_on = label("Only showing system temperature", "sub")     # (shown while every ring is off)
    none_on.set_no_show_all(True)
    info = {r[0]: r for r in RING_INFO}
    disk_hex = dict(DISK_COLOURS)
    targets = [Gtk.TargetEntry.new(RING_TARGET, Gtk.TargetFlags.SAME_APP, 0)]

    def rows():
        return lb.get_children()

    def drives():
        try:
            return _stats().drives()
        except Exception:
            return []

    def save():
        SYSTEM.set("rings", [[r.ring_id, r.switch.get_active()] + ([r.colour] if is_disk(r.ring_id) else [])
                             for r in rows()])
        guard()
        P.set_system_rings(visible_rings())          # Orb-it's System icon shows as many

    def guard():
        """No more than 6 rings can be on (with none, the orb shows just the temperature dot)."""
        on = [r for r in rows() if r.switch.get_active()]
        none_on.set_visible(not on)
        for r in rows():
            full = len(on) >= MAX_RINGS and r not in on
            r.switch.set_sensitive(not full)
            r.switch.set_tooltip_text("Up to 6 rings at once: turn one off first" if full else None)

    def render():
        for r in rows():
            lb.remove(r)
        for ring, on, colour in saved_rings():
            lb.add(make(ring, on, colour))
        lb.show_all()
        guard()

    def forget(r):
        """A drive that isn't plugged in: its ring goes (it comes back, off, if the drive is found again)."""
        lb.remove(r)
        save()
        render()

    def moved(target, ctx, x, y, data, _info, t):
        src_id = data.get_data().decode() if data.get_data() else ""
        src = next((r for r in rows() if r.ring_id == src_id), None)
        lb.drag_unhighlight_row()
        if src is None or src is target:
            Gtk.drag_finish(ctx, False, False, t)
            return
        idx = target.get_index() + (1 if y > target.get_allocated_height() / 2 else 0)
        if src.get_index() < idx:
            idx -= 1
        lb.remove(src)
        lb.insert(src, idx)
        Gtk.drag_finish(ctx, True, False, t)
        save()

    def drag_icon(w, ctx, r):
        import cairo
        a = r.get_allocation()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, a.width), max(1, a.height))
        cr = cairo.Context(surf)
        h = THEME.color("card", "#182127")
        cr.set_source_rgba(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)), 0.95)
        cr.paint()
        r.draw(cr)
        Gtk.drag_set_icon_surface(ctx, surf)

    def make(ring_id, on, colour):
        disk = is_disk(ring_id)
        drive = next((d for d in drives() if d["path"] == ring_id[5:]), None) if disk else None
        if disk:
            hexc = THEME.color(colour, disk_hex.get(colour, "#e6eef3"))
            if drive:
                name = f"Disk: {drive.get('label') or drive['path']}"
                sub = (f"{drive['path']} · " if drive.get("label") else "") + \
                    f"{drive['pct']:.0f}% of {fmt_size(drive['total'])}"
            else:
                name, sub = f"Disk: {ring_id[5:]}", "Not plugged in: its ring shows again when it is"
        else:
            _id, name, sub, c, default = info[ring_id]
            hexc = THEME.color(c, default)
        r = Gtk.ListBoxRow()
        r.ring_id, r.colour = ring_id, colour
        r.set_activatable(False)
        line = Gtk.Box(spacing=6)
        line.set_margin_top(6)            # 12 between rows, as in the other cards: a line under a setting
        line.set_margin_bottom(6)         # sits closer to it than to the next one
        # the handle: the grip with a little room either side; only it starts a drag
        handle = Gtk.EventBox()
        handle.set_tooltip_text("Drag to move")
        grip = label("⠿", "sub")
        grip.set_margin_start(6)
        grip.set_margin_end(6)
        handle.add(grip)
        line.pack_start(handle, False, False, 0)
        line.pack_start(dot(hexc, 10), False, False, 0)
        sw = Gtk.Switch()
        sw.set_active(on)
        sw.connect("notify::active", lambda *_: save())
        r.switch = sw
        rw = row(name, sub, sw)
        if disk and not drive:            # unplugged: keep it for when it's back, or forget it
            fg = button("Forget", lambda: forget(r))
            fg.set_tooltip_text("Remove this drive's ring (it comes back, off, if the drive is found again)")
            fg.set_valign(Gtk.Align.CENTER)
            rw.pack_end(fg, False, False, 0)
        line.pack_start(rw, True, True, 0)
        line.get_children()[-1].set_margin_start(4)
        r.add(line)
        r.handle = handle
        handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.MOVE)
        handle.connect("drag-begin", drag_icon, r)
        handle.connect("drag-data-get", lambda w, ctx, data, i, t: data.set(data.get_target(), 8, r.ring_id.encode()))
        handle.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "grab")))
        r.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, targets, Gdk.DragAction.MOVE)
        r.connect("drag-motion", lambda w, ctx, x, y, t: (lb.drag_highlight_row(w), False)[1])
        r.connect("drag-leave", lambda *_: lb.drag_unhighlight_row())
        r.connect("drag-data-received", moved)
        return r

    if any(isinstance(x, list) and x and x[0] == "disk" for x in SYSTEM.get("rings") or []):
        # the old "fullest drive" ring: saved as its replacement now, so the orb shows the same as here
        SYSTEM.set("rings", [[ring, on] + ([colour] if is_disk(ring) else []) for ring, on, colour in saved_rings()])
    render()
    P.THEME_LISTENERS.append(lambda: GLib.idle_add(lambda: (render(), False)[1]))   # the dots in the new style's colours
    ri.pack_start(lb, False, False, 0)
    ri.pack_start(none_on, False, False, 0)
    ri.rings, ri.save, ri.render = lb, save, render
    return ri


def fmt_size(n):
    for unit, size in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if n >= size:
            return f"{n / size:.0f} {unit}" if n / size >= 10 else f"{n / size:.1f} {unit}"
    return f"{int(n)} B"


def system(win):
    pg = page_box()
    pg.pack_start(orb_header(win, "system"), False, False, 0)
    pg.pack_start(status_strip(win, "system"), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    left.pack_start(rings_card(), False, False, 0)
    pa = card("Panel")
    hot = P.number(SYSTEM, "hot_c", 50, 110, unit="°C")
    hot.spin.connect("value-changed", lambda w: INBOX.set("cpu_hot_c", int(w.get_value())))   # the inbox's warning too
    pa.pack_start(row("Overheating notification", "The temperature turns red, and the inbox warns after a minute", hot),
                  False, False, 0)
    pa.pack_start(row("Temperature on orb",
                      "A dot in the orb's centre: blue when cool, then green, yellow, orange, and "
                                         "red. Flashes when overheating setting is reached",
                      P.switch(SYSTEM, "temp_dot")), False, False, 0)
    pa.pack_start(row("Refresh while open", None, P.number(SYSTEM, "refresh_open_s", 1, 10, unit="s")), False, False, 0)
    pa.pack_start(row("Refresh while closed", None, P.number(SYSTEM, "refresh_closed_s", 1, 30, unit="s")),
                  False, False, 0)
    import shutil
    apps = [a for a in ("plasma-systemmonitor", "gnome-system-monitor", "missioncenter", "resources", "htop")
            if shutil.which(a)]
    cur = SYSTEM.get("monitor_app")
    if cur not in apps:
        apps.insert(0, cur)
    cb = Gtk.ComboBoxText()
    for a in apps:
        cb.append_text(a)
    cb.set_active(apps.index(cur))
    cb.connect("changed", lambda w: SYSTEM.set("monitor_app", apps[w.get_active()]))
    pa.pack_start(row("System monitor app", "Opened from the panel's header", cb), False, False, 0)
    left.pack_start(pa, False, False, 0)
    right.pack_start(vm_card(win), False, False, 0)
    return pg


# ------------------------------------------------------------------ Workspace
VDM = ("org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager")


def vdm_desktops():
    """KWin's virtual desktops in order: [(position, id, name)] (None if KWin can't be asked)."""
    from gi.repository import Gio
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    try:
        v = bus.call_sync(VDM[0], VDM[1], "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (VDM[2], "desktops")), GLib.VariantType("(v)"),
                          Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
    except GLib.Error:
        return None
    return sorted((tuple(d) for d in v), key=lambda d: d[0])


def set_desktop_count(n):
    """Add desktops at the end, or remove the last ones, until there are n. True when KWin has n."""
    from gi.repository import Gio
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    desks = vdm_desktops()
    if desks is None or n < 1:
        return False
    try:
        for i in range(len(desks), n):
            bus.call_sync(VDM[0], VDM[1], VDM[2], "createDesktop", GLib.Variant("(us)", (i, "")), None,
                          Gio.DBusCallFlags.NONE, 3000, None)
        for d in reversed(desks[n:]):
            bus.call_sync(VDM[0], VDM[1], VDM[2], "removeDesktop", GLib.Variant("(s)", (d[1],)), None,
                          Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        return False
    return len(vdm_desktops() or []) == n


def workspace(win):
    pg = page_box()
    pg.pack_start(orb_header(win, "workspace"), False, False, 0)
    pg.pack_start(status_strip(win, "workspace"), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    pv = card("Previews")
    pv.pack_start(row("Preview width", None,
                      P.number(WORKSPACE, "preview_w", 120, 400, step=10, unit="px")), False, False, 0)
    pv.pack_start(row("Minimised windows strip", "Along the bottom of each preview", P.switch(WORKSPACE, "min_strip")),
                  False, False, 0)
    pv.pack_start(row("App icons from Lines", "Off: show app default icons", P.switch(WORKSPACE, "lines_icons")),
                  False, False, 0)
    left.pack_start(pv, False, False, 0)
    ws = card("Workspaces")
    adj = Gtk.Adjustment(value=1, lower=1, upper=20, step_increment=1, page_increment=1)
    count = Gtk.SpinButton(adjustment=adj, digits=0)
    count.set_numeric(True)
    count.set_width_chars(4)
    count.get_style_context().add_class("num")
    ws.pack_start(row("Number of workspaces", "Orb is hidden if only 1 workspace exists", count), False, False, 0)
    busy = {"set": False, "timer": 0}

    def read_count():
        def got(r):
            if isinstance(r, Exception) or r is None:
                count.set_sensitive(False)
                count.set_tooltip_text("Can't reach KWin's desktops")
                return
            busy["set"] = True
            count.set_value(len(r))
            busy["set"] = False
            count.set_sensitive(True)
            count.set_tooltip_text(None)
        P.in_background(vdm_desktops, got)

    def apply_count():
        busy["timer"] = 0
        want = int(count.get_value())
        P.in_background(lambda: set_desktop_count(want),
                        lambda r: (win.say(f"Workspaces: {want}" if not isinstance(r, Exception) and r
                                           else "KWin didn't change the workspaces"), read_count()))
        return False

    def changed(*_):
        if busy["set"]:
            return
        if busy["timer"]:
            GLib.source_remove(busy["timer"])
        busy["timer"] = GLib.timeout_add(700, apply_count)    # once the number stops changing
    count.connect("value-changed", changed)
    read_count()
    helper_state = Gtk.Box(spacing=6)
    hd = dot(GREEN, 7)
    hl = label("…", "sub")
    helper_state.pack_start(hd, False, False, 0)
    helper_state.pack_start(hl, False, False, 0)
    ws.pack_start(row("KWin helper script", None, helper_state), False, False, 0)
    bb = Gtk.Box(spacing=10)
    bb.pack_start(button("Desktop settings", lambda: P.in_background(
        lambda: subprocess.Popen(["systemsettings", "kcm_kwin_virtualdesktops"], start_new_session=True))), False, False, 0)

    def reload():
        win.say("Reloading the helper (restarting the workspace orb)…")
        P.in_background(lambda: P.run(["orbs", "restart", "workspace"]),
                        lambda r: (win.say("Workspace orb restarted"), check()))
    bb.pack_start(button("Reload helper", reload), False, False, 0)
    ws.pack_start(bb, False, False, 0)
    right.pack_start(ws, False, False, 0)

    def check():
        def get():
            from gi.repository import Gio
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            out = {}
            try:
                out["loaded"] = bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded",
                                              GLib.Variant("(s)", ("workspace-orb",)), GLib.VariantType("(b)"),
                                              Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
            except GLib.Error:
                out["loaded"] = None
            try:
                v = bus.call_sync("org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", ("org.kde.KWin.VirtualDesktopManager", "count")),
                                  GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
                out["count"] = int(v)
            except (GLib.Error, TypeError, ValueError):
                out["count"] = None
            return out

        def done(r):
            if isinstance(r, Exception):
                return
            hd.set_color(GREEN if r["loaded"] else (AMBER if r["loaded"] is None else RED))
            hl.set_text("Loaded" if r["loaded"] else ("Unknown (KWin didn't answer)" if r["loaded"] is None else "Not loaded"))
            if r["count"] and not busy["timer"]:           # KWin's count (changed elsewhere too), not a change here
                busy["set"] = True
                count.set_value(r["count"])
                busy["set"] = False
        P.in_background(get, done)
        return True
    check()
    GLib.timeout_add_seconds(20, check)
    return pg


# ------------------------------------------------------------------ Time (all still to build)
CALENDAR_APPS = [  # the same list as the Time orb's cal_helper: key, name, commands, launcher id
    ("merkuro", "Merkuro", ["merkuro-calendar", "merkuro"], "org.kde.merkuro.calendar"),
    ("korganizer", "KOrganizer", ["korganizer"], "org.kde.korganizer"),
    ("thunderbird", "Thunderbird", ["thunderbird"], "org.mozilla.Thunderbird"),
    ("gnome-calendar", "GNOME Calendar", ["gnome-calendar"], "org.gnome.Calendar"),
    ("evolution", "Evolution", ["evolution"], "org.gnome.Evolution"),
]
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"


def calendar_installed(cmds, did):
    dirs = [os.path.expanduser("~/.local/share/applications"), "/usr/share/applications",
            os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
            "/var/lib/flatpak/exports/share/applications"]
    return any(P.which(c) for c in cmds) or any(os.path.exists(os.path.join(d, did + ".desktop")) for d in dirs)


def choice_combo(store, key, options):
    """A drop-down for a setting with a few fixed values: options = [(value, label)]."""
    c = Gtk.ComboBoxText()
    for v, text in options:
        c.append(v, text)
    cur = store.get(key)
    c.set_active_id(cur if any(v == cur for v, _t in options) else options[0][0])
    c.connect("changed", lambda w: store.set(key, w.get_active_id()) if w.get_active_id() else None)
    return c


def find_places(name):
    """Places called name, from Open-Meteo's geocoding: [{"name", "lat", "lon", "where"}] (or an Exception)."""
    import json as _json
    import urllib.parse
    import urllib.request
    url = GEOCODE + "?" + urllib.parse.urlencode({"name": name, "count": 6, "language": "en", "format": "json"})
    with urllib.request.urlopen(url, timeout=12) as r:
        data = _json.loads(r.read().decode("utf-8"))
    out = []
    for p in data.get("results") or []:
        where = ", ".join(x for x in (p.get("admin1"), p.get("country")) if x)
        out.append({"name": p.get("name", ""), "lat": round(float(p["latitude"]), 4),
                    "lon": round(float(p["longitude"]), 4), "where": where})
    return out


def weather_helper():
    """The Time orb's weather module (its time-zone place and the location service), shared with Orb-it."""
    import sys as _sys
    d = os.path.join(C, "time-orb")
    if d not in _sys.path:
        _sys.path.append(d)
    import weather_helper as W
    return W


def tz_place():
    """The weather's place when none is picked: the system time zone's main city (as the Time orb works it out)."""
    try:
        return weather_helper().place_from_timezone()
    except Exception:
        return None


def time_(win):
    pg = page_box()
    pg.pack_start(orb_header(win, "time"), False, False, 0)
    pg.pack_start(status_strip(win, "time"), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    modes = [("dynamic", "Dynamic"), ("on", "On"), ("off", "Off")]

    ck = card("Clock")
    ck.pack_start(row("Show seconds", "In the open panel's header", P.switch(TIME, "seconds")), False, False, 0)
    ck.pack_start(row("24-hour time", "Off: 12-hour time", P.switch(TIME, "clock_24h")), False, False, 0)
    shows = choice_combo(TIME, "orb_shows", [("moon", "Moon"), ("weather", "Weather"),
                                             ("alternating", "Alternating"), ("nothing", "Nothing")])
    ck.pack_start(row("Show on the orb", "Moon: fills with the current moon phase. Weather: fills with the sky's "
                                         "colours. Alternating: fades between Moon and Weather", shows),
                  False, False, 0)
    every = row("Switch every", "How long each mode shows before fading to the other",
                P.number(TIME, "orb_switch_s", 5, 3600, step=5, unit="sec"))
    every.set_no_show_all(True)
    for w in every.get_children():
        w.show_all()
    every.set_visible(TIME.get("orb_shows") == "alternating")
    shows.connect("changed", lambda w: every.set_visible(w.get_active_id() == "alternating"))
    ck.pack_start(every, False, False, 0)
    left.pack_start(ck, False, False, 0)

    bt = card("Battery")
    bt.pack_start(row("Battery moon", "Dynamic: only while charging or low. The open panel always "
                      "shows the battery",
                      choice_combo(TIME, "battery_moon", modes)), False, False, 0)
    low = P.number(TIME, "battery_low", 5, 50, unit="%")
    was = [TIME.get("battery_low")]

    def low_changed(*_):
        """KDE's own "battery low" goes along, once K-space's times for it have been saved."""
        old, was[0] = was[0], TIME.get("battery_low")

        def go():
            import kde_more
            kde_more.low_follows(old)
        if old != was[0]:
            try:
                go()
            except Exception as e:
                win.say(f"KDE didn't take the new level ({e})", 5, error=True)
    low.spin.connect_after("value-changed", low_changed)
    bt.pack_start(row("Battery low @", None, low),
                  False, False, 0)
    left.pack_start(bt, False, False, 0)

    sk = card("Sky report")
    sk.pack_start(row("Moon phase in the panel", None, P.switch(TIME, "panel_moon")),
                  False, False, 0)
    sk.pack_start(row("Weather in the panel", None, P.switch(TIME, "panel_weather")),
                  False, False, 0)
    place_lbl = label("", "sub")

    def source():
        """Where the weather's place comes from: "timezone", "location" or "place" (older settings: a picked
        place if there is one)."""
        src = TIME.get("weather_source")
        return src or ("place" if (TIME.get("weather_place") or {}).get("name") else "timezone")

    def show_place():
        pl, src = TIME.get("weather_place") or {}, source()
        if src == "place" and pl.get("name"):
            place_lbl.set_text(pl["name"] + (f", {pl['where']}" if pl.get("where") else ""))
        elif src == "location":
            place_lbl.set_text("Your location, from the location service")
        else:
            tz = tz_place()
            place_lbl.set_text(f"{tz['name']}, from your time zone" if tz else "Not set: the weather needs a place")
    show_place()
    pr = row("Weather for", None, button("Change", lambda: pick_place()))
    pr.get_children()[0].pack_start(place_lbl, False, False, 0)
    sk.pack_start(pr, False, False, 0)
    sk.pack_start(row("Temperature", None, choice_combo(TIME, "weather_units", [("c", "°C"), ("f", "°F")])),
                  False, False, 0)
    sk.pack_start(label("Weather comes from Open-Meteo: only the place's coordinates go to it.", "sub", wrap=True),
                  False, False, 0)
    left.pack_start(sk, False, False, 0)

    def set_source(src, place=None, said=""):
        TIME.set("weather_source", src)
        if place is not None:
            TIME.set("weather_place", place)
        show_place()
        win._close_sheet()
        win.say(f"Weather for {said} · the Time orb restarts to show it")

    def option(title, sub, cb, current=False):
        b = Gtk.Button()
        b.get_style_context().add_class("choice")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        inner.pack_start(label(title + ("  ·  now" if current else ""), "rowlabel"), False, False, 0)
        inner.pack_start(label(sub, "sub", wrap=True), False, False, 0)
        b.add(inner)
        b.connect("clicked", lambda *_: cb())
        return b

    def pick_place():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        src = source()
        tz = tz_place()
        box.pack_start(option(f"{tz['name']}, from your time zone" if tz else "Your time zone",
                              "Follows the system's time zone; no network needed to know where",
                              lambda: set_source("timezone", said=f"{tz['name'] if tz else 'your time zone'}, "
                                                                  "from your time zone"),
                              src == "timezone"), False, False, 0)
        loc_note = label("", "sub", wrap=True)
        loc_btns = Gtk.Box(spacing=8)

        def use_location():
            loc_note.set_text("Asking the location service where this computer is…")
            loc_note.show()
            for c in loc_btns.get_children():
                c.destroy()

            def done(place, why):
                if place:
                    acc = f" (within about {place['accuracy']} m)" if place.get("accuracy") else ""
                    set_source("location", said=f"your location: {place['lat']}, {place['lon']}{acc}")
                    return
                kind, words = why or ("error", "The location service didn't answer")
                loc_note.set_text(words + ".")
                if kind == "denied":
                    loc_note.set_text(words + ". Allow it once: a small setting tells the location service the "
                                      "orbs may ask (your system password, once).")
                    loc_btns.pack_start(button("Allow", lambda: allow(), primary=True), False, False, 0)
                elif kind == "missing":
                    loc_note.set_text(words + ". Install it with:  " + PH.install_cmd("geoclue2"))
                    loc_btns.pack_start(button("Try again", use_location), False, False, 0)
                else:
                    loc_btns.pack_start(button("Try again", use_location), False, False, 0)
                loc_btns.show_all()
            try:
                weather_helper().Locator(done)
            except Exception as e:
                done(None, ("error", f"The location service couldn't be asked ({e})"))

        def allow():
            W = weather_helper()
            loc_note.set_text("Waiting for your password…")
            for c in loc_btns.get_children():
                c.destroy()
            cmd = ["pkexec", "sh", "-c", f"mkdir -p /etc/geoclue/conf.d && cat > {W.GEOCLUE_CONF} && "
                   "(systemctl try-restart geoclue.service || true)"]
            P.in_background(lambda: P.run(cmd, timeout=120, input=W.GEOCLUE_CONF_TEXT),
                            lambda r: (use_location() if not isinstance(r, Exception) and r[0] else
                                       (loc_note.set_text("Not allowed: the password prompt was closed, or it "
                                                          "didn't take. Try again, or pick a place instead."),
                                        loc_btns.pack_start(button("Allow", lambda: allow(), primary=True),
                                                            False, False, 0), loc_btns.show_all())))
        box.pack_start(option("My location", "From the system's location service (GeoClue), which finds this "
                              "computer from nearby Wi-Fi; checked again every 30 minutes",
                              use_location, src == "location"), False, False, 0)
        box.pack_start(loc_note, False, False, 0)
        box.pack_start(loc_btns, False, False, 0)
        box.pack_start(label("Or a place you pick:", "sub"), False, False, 0)
        line = Gtk.Box(spacing=8)
        e = Gtk.Entry()
        e.set_placeholder_text("A town or city, e.g. Toronto")
        e.get_style_context().add_class("txt")
        find = button("Find", primary=True)
        line.pack_start(e, True, True, 0)
        line.pack_start(find, False, False, 0)
        box.pack_start(line, False, False, 0)
        note = label("", "sub", wrap=True)
        box.pack_start(note, False, False, 0)
        found = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(found, False, False, 0)

        def got(res):
            for c in found.get_children():
                c.destroy()
            find.set_sensitive(True)
            if isinstance(res, Exception):
                note.set_text("Couldn't reach the place search. Check the network and try again.")
                return
            if not res:
                note.set_text("No places by that name. Try another spelling, or a bigger town nearby.")
                return
            note.set_text("Pick yours:")
            for p in res:
                found.pack_start(option(p["name"], p["where"] or f"{p['lat']}, {p['lon']}",
                                        lambda p=p: set_source("place", p, p["name"])), False, False, 0)
            found.show_all()

        def go(*_):
            name = e.get_text().strip()
            if not name:
                return
            find.set_sensitive(False)
            note.set_text("Looking…")
            P.in_background(lambda: find_places(name), got)
        find.connect("clicked", go)
        e.connect("activate", go)
        win.sheet("Weather for…", "Where the weather is for. Only that place's coordinates go to the weather "
                  "service.", box)
        loc_note.hide()

    me = card("Media")
    me.pack_start(row("Media controls", "Play, pause, and skip. Dynamic: only while something's playing or paused",
                      choice_combo(TIME, "media", modes)), False, False, 0)
    right.pack_start(me, False, False, 0)

    ca = card("Calendar")
    apps = [(k, n) for k, n, cmds, did in CALENDAR_APPS if calendar_installed(cmds, did)]
    cur = TIME.get("calendar_app")
    if cur not in [k for k, _n in apps]:
        apps.insert(0, next(((k, n + (" (not found)" if k == cur else "")) for k, n, _c, _d in CALENDAR_APPS
                             if k == cur), ("merkuro", "Merkuro")))
    ca.pack_start(row("Calendar app", "Opens with a double-click on a day", choice_combo(TIME, "calendar_app", apps)),
                  False, False, 0)
    ca.pack_start(row("Today's events under the calendar", "As soon as it opens; off: click a day to see them",
                      P.switch(TIME, "todays_events")), False, False, 0)
    ca.pack_start(row("Week numbers", None, P.switch(TIME, "week_numbers")), False, False, 0)
    right.pack_start(ca, False, False, 0)

    tr = card("Tray")
    tr.pack_start(row("Show app tray icons", "In the dropdown",
                      P.switch(TIME, "tray_icons")), False, False, 0)

    def app_name(did):
        try:
            return Gio.DesktopAppInfo.new(did).get_name()
        except TypeError:
            return did.removesuffix(".desktop") + " (not installed)"

    def pick_app(add):
        import launchpad_core as LCK
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        fe = Gtk.Entry()
        fe.set_placeholder_text("Find an app")
        fe.get_style_context().add_class("txt")
        box.pack_start(fe, False, False, 0)
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 280)
        sc.add(lst)
        box.pack_start(sc, False, False, 0)
        found = {"apps": []}

        def fill(*_):
            for c in lst.get_children():
                lst.remove(c)
            q, have = fe.get_text().lower().strip(), TIME.get("pinned_tray") or []
            for a in [a for a in found["apps"] if a["id"] not in have and q in a["name"].lower()][:120]:
                line = Gtk.Box(spacing=8)
                line.pack_start(label(a["name"]), True, True, 0)
                line.pack_start(button("Add", lambda a=a: (win._close_sheet(), add(a["id"]))), False, False, 0)
                lst.pack_start(line, False, False, 0)
            lst.show_all()
        fe.connect("changed", fill)
        P.in_background(LCK.installed_apps, lambda r: (found.update(apps=[] if isinstance(r, Exception) else r), fill()))
        win.sheet("Add an app to the tray", "Its icon sits in the Time orb's tray; a click opens it.", box)
        fe.grab_focus()
    tr.pack_start(row("Your apps", "Always in the tray, in this order: drag them, or use the arrows"), False, False, 0)
    tr.pack_start(P.chips(TIME, "pinned_tray", names=app_name, picker=pick_app, order=True), False, False, 0)
    tr.pack_start(row("Hidden apps", "Their tray icons never show"), False, False, 0)
    tr.pack_start(P.chips(TIME, "hidden_tray", offer=TN.in_tray, offer_title="In your tray now:"), False, False, 0)
    tr.pack_start(row("Quick controls visible", "Volume, brightness, Wi-Fi, Bluetooth, airplane mode",
                      P.switch(TIME, "quick_controls")), False, False, 0)
    right.pack_start(tr, False, False, 0)
    return pg


# ------------------------------------------------------------------ Focus
def focus(win):
    pg = page_box()
    pg.pack_start(orb_header(win, "focus"), False, False, 0)
    pg.pack_start(status_strip(win, "focus"), False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    ti = card("Timer")
    ti.pack_start(row("Focus", None, P.number(FOCUS, "focus_min", 5, 120, unit="min")), False, False, 0)
    ti.pack_start(row("Short break", None, P.number(FOCUS, "short_min", 1, 30, unit="min")), False, False, 0)
    ti.pack_start(row("Long break", None, P.number(FOCUS, "long_min", 5, 60, unit="min")), False, False, 0)
    ti.pack_start(row("A long break after every", None, P.number(FOCUS, "long_every", 2, 8, unit="sessions")),
                  False, False, 0)
    left.pack_start(ti, False, False, 0)
    pl = card("Plan the day")
    pl.pack_start(row("Plan around your calendar", "Focus blocks fill the gaps between events and start on time",
                      P.switch(FOCUS, "calendar")), False, False, 0)
    pl.pack_start(row("Workday starts", None, P.clock_entry(FOCUS, "work_start")), False, False, 0)
    pl.pack_start(row("Workday ends", None, P.clock_entry(FOCUS, "work_end")), False, False, 0)
    pl.pack_start(row("End a session before an event", None, P.number(FOCUS, "buffer_min", 0, 30, unit="min")),
                  False, False, 0)
    pl.pack_start(row("Shortest session to plan", None, P.number(FOCUS, "min_focus", 5, 60, unit="min")),
                  False, False, 0)
    right.pack_start(pl, False, False, 0)
    return pg


# ------------------------------------------------------------------ Doctor
FIXLOG = os.path.join(P.STATE, "orb-it-fixes.log")


def doctor(win):
    pg = page_box()

    def run_doctor():
        fixes = list(win.status.fixes)
        if not fixes:
            win.say("Checking…")
            win.status.report(lambda: win.say("Nothing to fix" if not win.status.fixes else
                                              f"{len(win.status.fixes)} thing(s) to fix: press Run doctor again"))
            return
        win.say(f"Fixing {len(fixes)} thing{'s' if len(fixes) != 1 else ''}…")

        def work():
            done = []
            for what, fn in fixes:
                try:
                    fn()
                    done.append((True, what, ""))
                except Exception as e:
                    done.append((False, what, P.friendly(e)))
            os.makedirs(P.STATE, exist_ok=True)
            with open(FIXLOG, "a") as f:
                for ok, what, err in done:
                    f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M}\t{'fixed' if ok else 'failed'}\t{what}\t{err}\n")
            return done
        P.in_background(work, lambda d: (win.say(f"Fixed {sum(1 for x in d if x[0])} of {len(d)}"),
                                         win.status.report(), show_fixes()))

    def restart_all():
        win.say("Restarting all orbs…")
        P.in_background(lambda: P.run(["orbs", "restart"]), lambda r: (win.say("All orbs restarted"), win.status.tick()))
    pg.pack_start(header("doctor", "Doctor", "Checks every orb and fixes what it can.",
                         (button("Run doctor", run_doctor), button("Restart all", restart_all, primary=True))),
                  False, False, 0)

    sm = Gtk.Box(spacing=18)
    sm.get_style_context().add_class("card")
    big = P.Picture(P.icon_svg("check", width=2.4), 26)
    sm.pack_start(big, False, False, 0)
    st = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    head = label("Checking…", "big")
    when = label("", "sub", wrap=True)
    st.pack_start(head, False, False, 0)
    st.pack_start(when, False, False, 0)
    sm.pack_start(st, True, True, 0)
    count = label("", xalign=1.0)
    count.set_line_wrap(True)                          # ("21 of 34 checks passed" on two lines when narrow)
    count.set_max_width_chars(24)
    count.set_width_chars(10)
    count.set_justify(Gtk.Justification.RIGHT)
    sm.pack_end(count, False, False, 0)
    pg.pack_start(sm, False, False, 0)

    orbs_card = card("Orbs")
    orb_lines = {}
    EXTRA_LINES = {"launchpad": "Launchpad", "mission": "Mission Control"}   # (their running, login, shortcut)
    # one grid: an orb's icon and name, then its checks (running, starts at login, shortcut, stalls, then anything
    # else) in a flow of pills of one width, so they line up in columns where there's room and wrap where there
    # isn't (a small screen never holds the window wider than it)
    orbs_grid = Gtk.Grid()
    orbs_grid.set_column_spacing(8)
    orbs_grid.set_row_spacing(10)
    orbs_card.pack_start(orbs_grid, False, False, 0)
    for i, key in enumerate(list(M.ORBS) + list(EXTRA_LINES)):
        icon = P.orb_icon(key, 28)
        icon.set_margin_end(4)
        orbs_grid.attach(icon, 0, i, 1, 1)
        nm = label(EXTRA_LINES.get(key, key.capitalize()), "rowlabel", wrap=True)
        nm.set_width_chars(10)
        nm.set_max_width_chars(15)
        orbs_grid.attach(nm, 1, i, 1, 1)
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(5)
        flow.set_column_spacing(8)
        flow.set_row_spacing(6)
        flow.set_hexpand(True)
        flow.set_valign(Gtk.Align.CENTER)
        flow.set_can_focus(False)
        orbs_grid.attach(flow, 2, i, 1, 1)
        orb_lines[key] = {"row": i, "pills": [], "flow": flow}
    pg.pack_start(orbs_card, False, False, 0)
    grid, (left, right) = columns(0, 0)
    pg.pack_start(grid, False, False, 0)
    groups = {}
    PARTS = ("Trajectory", "Launchpad", "Mission Control")      # (their rows start "Trajectory: " …)
    for title, col in (("Shared", left), ("Trajectory", left), ("Launchpad", left), ("Agents", left),
                       ("Mission Control", right), ("History and backup", right)):
        c = card(title)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c.pack_start(body, False, False, 0)
        col.pack_start(P.ai_only(c) if title == "Agents" else c, False, False, 0)
        groups[title] = body
        if title == "Launchpad":                       # (its running line is with the orbs: shown when it has more)
            c.set_no_show_all(True)
            lp_card = c
    lf = card("Last fixes")
    fix_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    lf.pack_start(fix_body, False, False, 0)
    right.pack_start(lf, False, False, 0)

    def pill(ok, text, fit=False):
        """fit: one width for every pill on the orb lines (about 20 characters; longer text wraps)."""
        b = Gtk.Box(spacing=6)
        b.get_style_context().add_class("pill")
        b.pack_start(P.Picture(P.icon_svg({True: "check", None: "warn", False: "cross"}[ok], width=2.6), 14),
                     False, False, 0)
        t = label(text)
        t.set_line_wrap(True)                          # a long finding wraps, rather than holding the window wide
        t.set_max_width_chars(22 if fit else 48)
        t.set_width_chars(20 if fit else min(len(text), 18))
        t.set_xalign(0.0)
        b.pack_start(t, False, False, 0)
        return b

    def group_of(what):
        part = what.partition(": ")[0]
        if part in PARTS:
            return part
        w = what.lower()
        if any(s in w for s in ("claude", "codex", "gemini", "opencode", "hooks", "usage")):
            return "Agents"
        if any(s in w for s in ("backup", "history", "github", "git")):
            return "History and backup"
        return "Shared"

    drawn = {"sig": None}

    def show():
        rows = win.status.rows
        if not win.status.when:
            return
        # (called with every status update, every 2 seconds: only rebuilt when what it shows has changed)
        sig = (tuple(rows), win.status.when, tuple(w for w, _f in win.status.fixes), P.icon_svg("check"))
        if sig == drawn["sig"]:
            return
        drawn["sig"] = sig
        bad, warn = win.status.problems(), win.status.warnings()
        total = len(rows)
        head.set_text("All good" if not bad and not warn else
                      (f"{bad} problem{'s' if bad != 1 else ''}" if bad else f"{warn} thing{'s' if warn != 1 else ''} to look at"))
        big.set_svg(P.icon_svg("check" if not bad and not warn else ("cross" if bad else "warn"), width=2.4))
        fixable = len(win.status.fixes)
        when.set_text(f"Checked {win.status.when:%-I:%M %p}" +
                      (f" · Run doctor can fix {fixable}" if fixable else " · nothing to fix"))
        count.set_text(f"{total - bad - warn} of {total} checks passed")
        labels = {o[1]: k for k, o in M.ORBS.items()}
        per = {k: [] for k in orb_lines}
        line_rows = ("running", "starts at login", "shortcut")
        for k, name in EXTRA_LINES.items():
            labels[name] = k
        other = {k: [] for k in groups}
        for ok, what, note in rows:
            note = M.strip_dim(note)
            head_, _, rest = what.partition(": ")
            if head_ in labels and rest and (head_ not in EXTRA_LINES.values() or rest in line_rows):
                k = labels[head_]
                col = {"running": 0, "starts at login": 1, "shortcut": 2, "stalled": 3}.get(rest, 4)
                if rest == "running":
                    m = __import__("re").search(r"(\d+ MB), up (.+)$", note)
                    text = f"Running · {m.group(1)}, up {m.group(2)}" if (ok and m) else ("Running" if ok else note.capitalize())
                elif rest == "shortcut":
                    text = (note.split()[0] if note else "Shortcut") if ok else f"Shortcut: {note}"
                elif rest == "starts at login":
                    text = "Starts at login" if ok else "Doesn't start at login"
                elif rest == "stalled":
                    text = __import__("re").sub(r"^(\d+)x \(3 s or more\)",
                                                lambda m: f"{m.group(1)} stall{'' if m.group(1) == '1' else 's'}",
                                                note.split(";")[0])
                elif rest == "froze":
                    text = "Froze " + note.split(",")[0]
                else:
                    text = f"{rest.capitalize()}: {note}" if note else rest.capitalize()
                per[k].append((col, ok, text))
            else:
                g = group_of(what)
                if g in PARTS:
                    what = what.partition(": ")[2] or what
                other[g].append((ok, what[:1].upper() + what[1:], note))
        for k, line in orb_lines.items():
            for ch in line["pills"]:
                ch.destroy()
            line["pills"] = []
            items = per[k]
            if k not in EXTRA_LINES and not any(c == 3 for c, _o, _t in items):
                items.append((3, True, "No stalls today"))
            for c, ok, text in sorted(items, key=lambda x: x[0]):
                p_ = pill(ok, text, fit=True)
                p_.set_valign(Gtk.Align.CENTER)
                line["flow"].add(p_)
                kid = p_.get_parent()                  # (the flow's own cell: not a thing to tab to)
                if kid is not None:
                    kid.set_can_focus(False)
                kid.show_all()
                line["pills"].append(kid or p_)
        for g, body in groups.items():
            for ch in body.get_children():
                body.remove(ch)
            for ok, what, note in other[g] or [(True, "Nothing to check", "")]:
                body.pack_start(check_row(ok, what, note), False, False, 0)
            body.show_all()
            if g == "Launchpad":
                lp_card.set_visible(bool(other[g]))

    def show_fixes():
        for ch in fix_body.get_children():
            fix_body.remove(ch)
        try:
            lines = open(FIXLOG).read().strip().splitlines()[-4:]
        except OSError:
            lines = []
        if not lines:
            fix_body.pack_start(label("None yet. Fixes made with Run doctor are listed here.", "sub", wrap=True),
                                False, False, 0)
        for ln in reversed(lines):
            parts = ln.split("\t")
            if len(parts) < 3:
                continue
            ts, res, what = parts[:3]
            try:
                t = datetime.datetime.strptime(ts, "%Y-%m-%d %H:%M").strftime("%a %-I:%M %p")
            except ValueError:
                t = ts
            fix_body.pack_start(row(what[:1].upper() + what[1:], f"{'Fixed' if res == 'fixed' else 'Failed'} · {t}"),
                                False, False, 0)
        fix_body.show_all()
    win.status.listeners.append(show)
    show_fixes()
    return pg
