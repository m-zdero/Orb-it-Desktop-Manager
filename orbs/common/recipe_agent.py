"""Ask a coding agent to write an app recipe, then test it before anyone uses it.

The agent only reads: Claude Code gets read and search tools only, Codex a read-only sandbox, OpenCode its plan
agent, Gemini plan mode. It answers with the recipe as text; Orb-it saves that as a draft, checks it (no commands,
nothing outside your home folder or in files that start programs or hold keys), and tests it on copies of the
files it touches: the style in dark, then light, then switched off, which must give every file back exactly.
A recipe only goes into ~/.config/orbs/app-recipes when you say so.

Also run as a script (--sandbox) for that test, with HOME pointing at the copies."""
import configparser
import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import app_themes as A  # noqa: E402

HOME = A.HOME
DRAFTS = os.path.join(A.RECIPES_USER, "drafts")          # (not read as recipes: load_recipes reads *.toml only)
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "orbs", "recipe-agent")
AGENT_TIMEOUT = 12 * 60
EXAMPLES = ("ghostty", "kitty", "vscode", "zen", "obsidian", "bat", "btop", "claude", "discord")

# files a recipe written by an agent may not touch: they start programs, hold keys, or are Orb-it's own
DENY = (".ssh", ".gnupg", ".pki", ".bashrc", ".bash_profile", ".bash_login", ".profile", ".zshrc", ".zprofile",
        ".zshenv", ".xprofile", ".xinitrc", ".xsession", ".pam_environment", ".netrc", ".gitconfig", ".git-credentials",
        ".config/fish", ".config/autostart", ".config/systemd", ".config/environment.d", ".config/hypr",
        ".config/git", ".config/gh", ".config/orbs", ".config/mimeapps.list", ".local/bin",
        ".local/share/applications", ".local/share/keyrings", ".local/share/kwalletd", ".local/share/systemd",
        ".local/share/dbus-1", ".local/state/orbs", ".mozilla/firefox/profiles.ini", ".claude", ".codex", ".gemini",
        ".agy", ".opencode", ".config/opencode", ".local/share/opencode", ".docker", ".kube", ".aws")
ALLOWED_ORBS = os.path.join(".config", "orbs", "apps")   # files of ours that apps include: allowed
SIGNALS = ("HUP", "USR1", "USR2")


def _tilde(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + os.sep) else p


# =============================================================== installed apps
def _app_dirs():
    dirs = [os.path.join(A.DATA_HOME, "applications"), os.path.join(A.DATA_HOME, "flatpak/exports/share/applications"),
            "/var/lib/flatpak/exports/share/applications"]
    for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(os.path.join(d, "applications"))
    out = []
    for d in dirs:
        if d not in out and os.path.isdir(d):
            out.append(d)
    return out


def _desktop(path):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return None
    if not cp.has_section("Desktop Entry"):
        return None
    return dict(cp.items("Desktop Entry"))


def _exec_info(e):
    """(command name, flatpak id) from an Exec line."""
    try:
        words = shlex.split(e.get("Exec", ""))
    except ValueError:
        words = e.get("Exec", "").split()
    words = [w for w in words if not w.startswith("%")]
    while words and (words[0] == "env" or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])):
        words.pop(0)
    fl = e.get("X-Flatpak", "")
    if words and os.path.basename(words[0]) == "flatpak" and "run" in words:
        rest = [w for w in words[words.index("run") + 1:] if not w.startswith("-")]
        fl = fl or (rest[0] if rest else "")
        return "", fl
    return (os.path.basename(words[0]) if words else ""), fl


def installed_apps():
    """Apps in the menu: [{id, name, comment, cmd, flatpak, desktop, terminal}], one per desktop file id."""
    seen, out = set(), []
    for d in _app_dirs():
        for fn in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            did = os.path.basename(fn)[:-8]
            if did in seen:
                continue
            seen.add(did)
            e = _desktop(fn)
            if not e or e.get("Type", "Application") != "Application":
                continue
            if e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
                continue
            cmd, fl = _exec_info(e)
            if cmd in ("orb-it", "orbs") or did.startswith("orb"):
                continue
            out.append({"id": did, "name": e.get("Name", did), "comment": e.get("Comment", ""), "cmd": cmd,
                        "flatpak": fl, "desktop": fn, "terminal": e.get("Terminal", "").lower() == "true"})
    return sorted(out, key=lambda a: a["name"].lower())


def _recipe_for(app, recipes):
    for r in recipes:
        d = r.data.get("detect") or {}
        if app["cmd"] and app["cmd"] in (d.get("commands") or []):
            return r
        if app["flatpak"] and app["flatpak"] in (d.get("flatpaks") or []):
            return r
        if r.id == suggest_id(app):
            return r
    return None


def unstyled_apps():
    """Installed apps no recipe styles: [{..., "cannot": reason or ""}]."""
    recipes = A.load_recipes()[0]
    out = []
    for app in installed_apps():
        r = _recipe_for(app, recipes)
        if r is not None and not r.cannot:
            continue
        out.append(dict(app, cannot=str(r.cannot) if r is not None else ""))
    return out


def suggest_id(app):
    """nautilus for org.gnome.Nautilus; otherwise from the app's name (imagemagick for "ImageMagick (color depth=q16)")."""
    parts = app["id"].split(".")
    base = ""
    if len(parts) >= 3:                                    # reverse-DNS: org.gnome.Nautilus, com.mitchellh.ghostty
        base = parts[-1]
        if base.lower() in ("desktop", "app", "client", "ide", "editor", "browser"):
            base = parts[-2]
    if not base:
        base = app["name"].split("(")[0]
    rid = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    return rid or re.sub(r"[^a-z0-9]+", "-", (app["cmd"] or app["id"]).lower()).strip("-") or "app"


# =============================================================== asking the agent
def _candidates(app):
    """Folders and files on this computer that look like the app's settings: names only."""
    words = {w for w in {app["cmd"], suggest_id(app), app["id"].split(".")[-1], app["name"].split()[0]} if w}
    words = {w.lower() for w in words if len(w) > 2}
    found = []
    for base in (A.CONFIG_HOME, A.DATA_HOME, HOME, os.path.join(HOME, ".local", "state")):
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for n in sorted(names):
            low = n.lower().lstrip(".")
            if any(low.startswith(w) or low.endswith(w + "rc") or w in low.split(".") for w in words):
                found.append(os.path.join(base, n))
    if app["flatpak"]:
        fp = os.path.join(HOME, ".var", "app", app["flatpak"])
        if os.path.isdir(fp):
            found.append(fp)
    found = [p for p in found if not _denied(p)]
    return found[:24]


def _listing(path, depth=2, limit=40):
    out = []
    for root, dirs, files in os.walk(path):
        rel = os.path.relpath(root, path)
        lvl = 0 if rel == "." else rel.count(os.sep) + 1
        if lvl >= depth:
            dirs[:] = []
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in ("cache", "cache2", "gpucache"))
        for f in sorted(files):
            p = os.path.join(root, f)
            try:
                out.append(f"{_tilde(p)} ({os.path.getsize(p)} bytes)")
            except OSError:
                continue
            if len(out) >= limit:
                return out + ["…"]
    return out


def facts(app):
    lines = [f"# {app['name']}", "", f"- Desktop file: {app['desktop']} (id {app['id']})"]
    if app["cmd"]:
        lines.append(f"- Command: `{app['cmd']}` at {shutil.which(app['cmd']) or '(not on PATH)'}")
    if app["flatpak"]:
        lines.append(f"- Flatpak: {app['flatpak']} (its own folders: ~/.var/app/{app['flatpak']})")
    if app["comment"]:
        lines.append(f"- About: {app['comment']}")
    e = _desktop(app["desktop"]) or {}
    lines += ["", "## Desktop entry", "```"] + [f"{k}={v}" for k, v in e.items() if not k.startswith(("Name[", "Comment[", "GenericName[", "Keywords["))] + ["```"]
    cands = _candidates(app)
    lines += ["", "## Settings that may be the app's"]
    if not cands:
        lines.append("None found by name.")
    for c in cands:
        if os.path.isdir(c):
            lines.append(f"- {_tilde(c)}/")
            lines += [f"  - {x}" for x in _listing(c)]
        else:
            try:
                lines.append(f"- {_tilde(c)} ({os.path.getsize(c)} bytes)")
            except OSError:
                pass
    return "\n".join(lines) + "\n", cands


def prompt(app, rid, work, previous=None, problems=None):
    text = f"""You are writing an app recipe for Orb-it, a desktop tool that gives apps the colours of the user's \
desktop style, so that {app['name']} follows that style too. Work read-only: look, don't change anything.

Read {work}/README.md: it is the whole recipe format. Recipes in {work}/examples/ show it in use. {work}/app.md \
has what Orb-it knows about {app['name']} on this computer; read the app's settings files it lists to see how \
{app['name']} picks its colours or theme (a theme file in a folder it reads, a setting naming the theme, a CSS \
file, and so on). You may look up its documentation on the web.

The recipe must:
- use id = "{rid}" and name = "{app['name']}", and a [detect] table that finds it here""" + \
        (f""" (commands = ["{app['cmd']}"])""" if app["cmd"] else "") + \
        (f""" (flatpaks = ["{app['flatpak']}"])""" if app["flatpak"] else "") + f""";
- give it the style with the fewest changes: write a theme of its own (named Orb-it) and select it, rather than \
rewriting the user's settings; keep everything else in their files as it is;
- use only the colour names in the README (never fixed colours), so it works in light and dark;
- use inline `template` text (no template_file), no `run` commands and no `builtin`; reload with a signal only \
if the app reloads on one ({", ".join(SIGNALS)});
- only touch files in the user's home folder ({{config}}, {{data}}, {{home}}, {{state}}, {{orbs}} paths), never \
shell or login files, autostart, keys, or other agents' settings;
- set `when` to when the change shows (live, new, next or restart), and `about` to a short sentence (under 15 \
words) on what it changes;
- add [restart] only if the app keeps the user's work when asked to quit.
If {app['name']} can't take colours from a file (it only has built-in themes), write a recipe with only id, name, \
`cannot = "<why, under 8 words>"` and [detect].

Answer with one or two sentences, then the whole recipe in one ```toml block. Nothing after the block."""
    if previous:
        text += f"""

Your earlier recipe is below. Orb-it tested it on copies of the user's files and found these problems; fix them \
and answer the same way, with the whole recipe:
""" + "\n".join(f"- {p}" for p in problems or []) + f"\n\n```toml\n{previous.strip()}\n```"
    return text


def prepare(app, rid):
    """The agent's folder: README, examples, app.md. Returns (folder, the app's settings folders found)."""
    work = os.path.join(CACHE, rid)
    if os.path.isdir(work):
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "examples"), exist_ok=True)
    shutil.copy(os.path.join(A.RECIPES_BUILTIN, "README.md"), os.path.join(work, "README.md"))
    for ex in EXAMPLES:
        src = os.path.join(A.RECIPES_BUILTIN, ex + ".toml")
        if os.path.exists(src):
            shutil.copy(src, os.path.join(work, "examples", ex + ".toml"))
    text, cands = facts(app)
    n = _copy_settings(cands, os.path.join(work, "home"))
    if n:
        text += (f"\nCopies of these ({n} files, small text files only) are in ./home/, at the same places as in "
                 "the home folder (./home/.config/… is ~/.config/…), so you can read them here.\n")
    with open(os.path.join(work, "app.md"), "w") as f:
        f.write(text)
    return work, [c for c in cands if os.path.isdir(c)]


def _copy_settings(cands, dest, each=256 * 1024, total=5 * 1024 * 1024):
    """Copies of the app's settings files for the agent to read (text files only, not too big)."""
    count, size = 0, 0
    files = []
    for c in cands:
        if os.path.isfile(c):
            files.append(c)
        elif os.path.isdir(c):
            for root, dirs, fs in os.walk(c):
                if os.path.relpath(root, c).count(os.sep) >= 2:
                    dirs[:] = []
                dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("cache", "cache2", "gpucache")]
                files += [os.path.join(root, f) for f in sorted(fs)][:40]
    for f in files:
        if _denied(f) or os.path.islink(f):
            continue
        try:
            sz = os.path.getsize(f)
            if sz > each or size + sz > total:
                continue
            with open(f, "rb") as fh:
                data = fh.read()
            if b"\0" in data[:4096]:
                continue                                   # not text
        except OSError:
            continue
        out = os.path.join(dest, os.path.relpath(os.path.realpath(f), os.path.realpath(HOME)))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(data)
        count, size = count + 1, size + sz
    return count


def agent_command(kind, cmd, text, work, out, dirs):
    """(argv, needs a terminal, flags it can do without) for one headless run that can only read."""
    dirs = [d for d in dirs if os.path.isdir(d)][:10]
    if kind == "claude":
        tools = "Read,Glob,Grep,WebSearch,WebFetch"
        argv = [cmd, "-p", text, "--tools", tools, "--allowedTools", tools, "--disallowedTools",
                "Bash,Edit,Write,NotebookEdit"]
        for d in dirs:
            argv += ["--add-dir", d]
        return argv, False, ["--tools"]
    if kind == "codex":
        return [cmd, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", work,
                "-o", out, text], False, ["--ephemeral"]
    if kind == "gemini":
        if os.path.basename(cmd) == "agy":                # agy prints only to a terminal (its issue #76)
            argv = [cmd, "--mode", "plan"]
            for d in dirs:
                argv += ["--add-dir", d]
            return argv + ["-p", text], True, []
        argv = [cmd, "--approval-mode", "plan"]
        if dirs:
            argv += ["--include-directories", ",".join(dirs)]
        return argv + ["-p", text], False, ["--approval-mode", "--include-directories"]
    if kind == "opencode":
        return [cmd, "run", "--agent", "plan", text], False, []
    raise ValueError(f"no headless run for {kind}")


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")


def extract(text):
    """The recipe in the agent's answer: its last ```toml block (or a ``` block that reads as one)."""
    text = ANSI.sub("", text or "")
    blocks = re.findall(r"```(\w*)[^\n]*\n(.*?)```", text, re.S)
    for lang, body in reversed(blocks):
        if lang.lower() == "toml":
            return body.strip() + "\n"
    for lang, body in reversed(blocks):
        if re.search(r"^\s*id\s*=", body, re.M):
            return body.strip() + "\n"
    return None


def _without(argv, flag):
    if flag not in argv:
        return argv
    i = argv.index(flag)
    takes = i + 1 < len(argv) and not argv[i + 1].startswith("-") and flag not in ("--ephemeral",)
    return argv[:i] + argv[i + (2 if takes else 1):]


class Job:
    """One agent run (and one more if the first recipe fails its test). say(text) reports progress; done(result)
    gets {"ok", "text", "check", "draft", "error", "log"}. Both are called from the job's thread."""

    def __init__(self, app, kind, cmd, agent_name, env=None):
        self.app, self.kind, self.cmd, self.agent = app, kind, cmd, agent_name
        self.env = dict(os.environ, **(env or {}))
        self.rid = suggest_id(app)
        mine = {r.id for r in A.load_recipes()[0] if not r.cannot}
        while self.rid in mine:
            self.rid += "-2"
        self.proc, self.cancelled, self.log = None, False, []

    def start(self, say, done):
        threading.Thread(target=self._run, args=(say, done), daemon=True).start()

    def cancel(self):
        self.cancelled = True
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except OSError:
                pass

    def _ask(self, text, work, dirs):
        out = os.path.join(work, "answer.txt")
        argv, tty, optional = agent_command(self.kind, self.cmd, text, work, out, dirs + [work])
        for attempt in range(len(optional) + 1):
            got, code = self._exec(argv, tty, work)
            low = got.lower()
            bad = next((f for f in optional if f in argv and f in got and ("unknown" in low or "unexpected" in low
                                                                             or "unrecognized" in low)), None)
            if bad is None:
                break
            argv = _without(argv, bad)                     # an older version without that flag: once more without
        if os.path.exists(out):
            try:
                got = open(out, encoding="utf-8", errors="replace").read() + "\n" + got
            except OSError:
                pass
        return got, code

    def _exec(self, argv, tty, work):
        self.log.append("$ " + " ".join(shlex.quote(a if len(a) < 80 else a[:60] + "…") for a in argv))
        try:
            if tty:
                import pty
                master, slave = pty.openpty()
                self.proc = subprocess.Popen(argv, cwd=work, env=self.env, stdin=slave, stdout=slave, stderr=slave,
                                             start_new_session=True)
                os.close(slave)
                chunks = []
                start = time.time()
                while True:
                    import select
                    r, _w, _x = select.select([master], [], [], 0.5)
                    if r:
                        try:
                            data = os.read(master, 65536)
                        except OSError:
                            data = b""
                        if not data:
                            break
                        chunks.append(data)
                    elif self.proc.poll() is not None:
                        break
                    if time.time() - start > AGENT_TIMEOUT:
                        self.cancel()
                os.close(master)
                self.proc.wait(timeout=10)
                got = b"".join(chunks).decode("utf-8", "replace")
            else:
                self.proc = subprocess.Popen(argv, cwd=work, env=self.env, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    got = self.proc.communicate(timeout=AGENT_TIMEOUT)[0].decode("utf-8", "replace")
                except subprocess.TimeoutExpired:
                    self.cancel()
                    got = (self.proc.communicate()[0] or b"").decode("utf-8", "replace") + "\n(stopped: took too long)"
            code = self.proc.returncode
        except OSError as e:
            got, code = str(e), -1
        self.log.append(ANSI.sub("", got))
        return got, code

    def _run(self, say, done):
        res = {"ok": False, "text": "", "check": None, "draft": "", "error": "", "id": self.rid}
        try:
            work, dirs = prepare(self.app, self.rid)
            previous, problems = None, None
            for attempt in (1, 2):
                if self.cancelled:
                    return
                say(f"{self.agent} is reading {self.app['name']}'s settings…" if attempt == 1 else
                    f"The first recipe had problems: {self.agent} is fixing them…")
                got, code = self._ask(prompt(self.app, self.rid, work, previous, problems), work, dirs)
                if self.cancelled:
                    return
                text = extract(got)
                if not text:
                    tail = [ln for ln in ANSI.sub("", got).strip().splitlines() if ln.strip()][-3:]
                    res["error"] = (f"{self.agent} didn't answer with a recipe" +
                                    (f" (it stopped with code {code})" if code else "") +
                                    (": " + " ".join(tail)[:300] if tail else ""))
                    break
                say("Testing the recipe on copies of your files…")
                chk = check(text, self.app, self.rid)
                res.update(text=text, check=chk, error="")
                if chk["ok"]:
                    res["ok"] = True
                    break
                previous, problems = text, chk["problems"]
            if res["text"]:
                res["draft"] = save_draft(self.rid, res["text"], self.agent)
        except Exception as e:                             # anything unexpected: reported, never a crash
            res["error"] = f"{type(e).__name__}: {e}"
        finally:
            os.makedirs(DRAFTS, exist_ok=True)
            try:
                with open(os.path.join(DRAFTS, self.rid + ".log"), "w") as f:
                    f.write("\n".join(self.log)[-200000:])
            except OSError:
                pass
            res["log"] = os.path.join(DRAFTS, self.rid + ".log")
            if not self.cancelled:
                done(res)


# =============================================================== checking a recipe
def _denied(path):
    rp = os.path.realpath(path)
    home = os.path.realpath(HOME)
    if not (rp == home or rp.startswith(home + os.sep)):
        return True
    rel = os.path.relpath(rp, home)
    if rel == ALLOWED_ORBS or rel.startswith(ALLOWED_ORBS + os.sep):
        return False
    return any(rel == d or rel.startswith(d + os.sep) for d in DENY)


def _paths(r, info):
    """Every path the recipe's steps touch here: [(kind, step, target, path)]."""
    out = []
    for target in info["targets"]:
        v = dict(info["vars"], target=target)
        v = {k: A._expand(x, v) if isinstance(x, str) else x for k, x in v.items()}
        for kind, i, st in r._steps():
            p = st.get("path") if kind == "files" else st.get("file")
            if p:
                out.append((kind, st, target, A._expand(p, v)))
    return out


def lint(text):
    """(data or None, [problems]) for things no test is needed to see."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return None, [f"It isn't valid TOML: {e}"]
    probs = []
    if data.get("builtin"):
        probs.append("It uses `builtin`, which only Orb-it's own recipes may")
    for which in ("reload", "restore_run"):
        for r in data.get(which) or []:
            if r.get("run"):
                probs.append(f"It runs a command ({which}): recipes from an agent may only send a signal")
            if r.get("signal") and str(r["signal"]).upper().lstrip("SIG") not in SIGNALS:
                probs.append(f"It sends {r['signal']}: only {', '.join(SIGNALS)} are allowed")
    for kind in A.STEP_KINDS:
        for st in data.get(kind) or []:
            if st.get("template_file"):
                probs.append("It uses template_file: put the template inline")
    for k in data:
        if k not in ("id", "name", "when", "order", "about", "each", "cannot", "detect", "vars", "targets",
                     "restart", "reload", "restore_run", *A.STEP_KINDS):
            probs.append(f"Orb-it doesn't know `{k}`")
    if not data.get("cannot") and not any(data.get(k) for k in A.STEP_KINDS):
        probs.append("It has no steps")
    return data, probs


def plan(r, info):
    """What the recipe will do here, in plain words, for you to check."""
    items = []
    for kind, st, target, path in _paths(r, info):
        where = _tilde(path)
        when = f" (in {st['when']} mode)" if st.get("when") else ""
        if kind == "files":
            items.append(("Writes" if not os.path.exists(path) else "Replaces") + f" {where}{when}")
        elif kind == "lines":
            items.append(f"Sets a line in {where}: {A._expand(st.get('line', ''), dict(info['vars'], target=target))}{when}")
        elif kind == "ini":
            items.append(f"Sets {st.get('key')} in [{st.get('group')}] of {where}{when}")
        elif kind in ("json", "jsonc"):
            items.append(f"Sets “{st.get('key')}” in {where}{when}")
    for which in ("reload", "restore_run"):
        for x in r.data.get(which) or []:
            if x.get("signal"):
                items.append(f"Sends {x.get('process')} the {x['signal']} signal (to reload)")
    rs = r.data.get("restart") or {}
    if rs:
        items.append("Can be restarted after a style change: " + ", ".join((rs.get("processes") or []) +
                                                                           (rs.get("flatpaks") or [])))
    return items


def check(text, app=None, rid=None):
    """{"ok", "problems", "plan", "tested", "cannot", "about", "when", "name"} for a recipe's text."""
    data, probs = lint(text)
    res = {"ok": False, "problems": probs, "plan": [], "tested": "", "cannot": "", "about": "", "when": "",
           "name": app["name"] if app else ""}
    if data is None:
        return res
    if rid and data.get("id") != rid:
        probs.append(f"Its id is {data.get('id')!r}, not {rid!r}")
    r = A.Recipe(data, os.path.join(DRAFTS, (rid or "draft") + ".toml"))
    res.update(cannot=str(r.cannot or ""), about=str(data.get("about") or ""), when=A.WHEN.get(r.when, ""),
               name=r.name)
    info = r.detect(A._flatpaks())
    if info is None:
        probs.append(f"Its [detect] doesn't find {res['name']} on this computer")
    if r.cannot:
        res["ok"] = not probs
        return res
    if info is None:
        return res
    for kind, st, target, path in _paths(r, info):
        if _denied(path):
            probs.append(f"It changes {_tilde(path)}, which recipes from an agent may not touch")
    res["plan"] = plan(r, info)
    if probs:
        return res
    rep = sandbox(text, r, info)
    if rep.get("error"):
        probs.append(f"The test stopped: {rep['error']}")
    else:
        for p in rep.get("outside") or []:
            probs.append(f"In the test it wrote outside your home folder: {p}")
        for name in rep.get("unknown") or []:
            probs.append(f"Its template uses {{{{{name}}}}}, which isn't a colour name Orb-it has")
        for p in rep.get("broken") or []:
            probs.append(f"It left {p} unreadable (it no longer parses)")
        for p in rep.get("not_restored") or []:
            probs.append(f"Switching it off didn't give {p} back exactly")
        if not rep.get("changed"):
            probs.append("In the test it changed nothing")
    if not probs:
        n = len(rep.get("changed") or [])
        res["tested"] = (f"Tested on copies of your files: it changed {n} file{'s' if n != 1 else ''} in dark and "
                         f"in light, and switching it off gave every one back exactly.")
    res["ok"] = not probs
    return res


# ---- the test: in a folder of copies, with HOME pointing there
def _prefetch(r, info, root):
    """Copy what the recipe reads or changes into root, at the same places under it."""
    paths = set()
    for v in info["vars"].values():
        if isinstance(v, str) and v.startswith("/"):
            paths.add(v)
    for p in (r.data.get("detect") or {}).get("paths") or []:
        paths.update(glob.glob(A._expand(p, {})))
    t = r.data.get("targets") or {}
    for d in t.get("profiles_ini") or []:
        for base in glob.glob(A._expand(d, {})):
            paths.add(os.path.join(base, "profiles.ini"))
    for f in (t.get("json_paths") or {}).get("files") or []:
        paths.update(glob.glob(A._expand(f, {})))
    for target in info["targets"]:
        if target:
            paths.add(target)
    for kind, st, target, path in _paths(r, info):
        paths.add(path)
    home = os.path.realpath(HOME)
    for p in sorted(paths):
        rp = os.path.realpath(p)
        if not rp.startswith(home + os.sep) or _denied(rp) and not rp.startswith(os.path.join(home, ALLOWED_ORBS)):
            continue
        dest = os.path.join(root, os.path.relpath(rp, home))
        if os.path.isdir(rp):
            os.makedirs(dest, exist_ok=True)
        elif os.path.isfile(rp) and os.path.getsize(rp) <= 5 * 1024 * 1024:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(rp, dest)


def sandbox(text, r, info):
    root = tempfile.mkdtemp(prefix="orbit-recipe-test-")
    try:
        _prefetch(r, info, root)
        try:
            import theme as TH
            colors = dict(TH.COLORS)
        except Exception:
            colors = {}
        draft = os.path.join(root, ".recipe-under-test.toml")
        with open(draft, "w") as f:
            f.write(text)
        home = os.path.realpath(HOME)
        env = dict(os.environ, HOME=root)
        for var, val in (("XDG_CONFIG_HOME", A.CONFIG_HOME), ("XDG_DATA_HOME", A.DATA_HOME),
                         ("XDG_STATE_HOME", A.STATE_HOME)):
            rv = os.path.realpath(val)
            env[var] = os.path.join(root, os.path.relpath(rv, home)) if rv.startswith(home + os.sep) else \
                os.path.join(root, var.lower())
        env["ORBIT_TEST_COLORS"] = json.dumps(colors)
        try:
            out = subprocess.run([sys.executable, os.path.realpath(__file__), "--sandbox", draft, root], env=env,
                                 capture_output=True, text=True, timeout=120, cwd=root)
        except subprocess.TimeoutExpired:
            return {"error": "it took more than two minutes"}
        line = (out.stdout.strip().splitlines() or [""])[-1]
        try:
            return json.loads(line)
        except ValueError:
            return {"error": (out.stderr.strip().splitlines() or ["no report"])[-1][:200]}
    finally:
        shutil.rmtree(root, ignore_errors=True)


PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_\-]+)(?:\|[^}]*)?\s*\}\}")


def _snapshot(root, skip):
    snap = {}
    for dirpath, dirs, files in os.walk(root):
        if any(dirpath == s or dirpath.startswith(s + os.sep) for s in skip):
            dirs[:] = []
            continue
        for f in files:
            p = os.path.join(dirpath, f)
            if p.endswith(".recipe-under-test.toml") or os.path.islink(p):
                continue
            try:
                with open(p, "rb") as fh:
                    snap[os.path.relpath(p, root)] = fh.read()
            except OSError:
                pass
    return snap


def _parses(rel, data):
    if rel.endswith(".json"):
        try:
            json.loads(data.decode("utf-8"))
        except ValueError:
            return False
    if rel.endswith(".toml"):
        try:
            tomllib.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False
    return True


def _sandbox_main(draft, root):
    """In the test folder (HOME is root): apply dark, apply light, restore; report as one JSON line."""
    root = os.path.realpath(root)
    rep = {"outside": [], "unknown": [], "broken": [], "not_restored": [], "changed": []}

    def inside(p):
        rp = os.path.realpath(p)
        return rp == root or rp.startswith(root + os.sep)

    real_write, real_remove, real_backup = A._write, A._remove, A._backup

    def w(path, text):
        if not inside(path):
            rep["outside"].append(path)
            return
        real_write(path, text)

    def rm(path):
        if inside(path):
            real_remove(path)
        else:
            rep["outside"].append(path)

    def bk(app, path):
        if inside(path):
            real_backup(app, path)
    A._write, A._remove, A._backup = w, rm, bk
    A._run = lambda *a, **k: None                          # nothing runs, nothing is signalled, in a test
    A._signal = lambda *a, **k: None
    try:
        data = tomllib.loads(open(draft).read())
        r = A.Recipe(data, draft)
        info = r.detect(A._flatpaks())
        if info is None:
            rep["error"] = "the recipe didn't find the app in the test"
            print(json.dumps(rep))
            return
        colors = json.loads(os.environ.get("ORBIT_TEST_COLORS") or "{}")
        skip = [os.path.realpath(os.path.join(A.STATE_HOME, "orbs"))]
        before0 = _snapshot(root, skip)
        before = r.apply(A.palette(colors, False), info, None)
        dark = _snapshot(root, skip)
        known = set(A._template_values(A.palette(colors, False)))
        for rel, data_ in dark.items():
            if before0.get(rel) == data_:
                continue
            rep["changed"].append(rel)
            txt = data_.decode("utf-8", "replace")
            for m in PLACEHOLDER.finditer(txt):
                if m.group(1) not in known and m.group(1) != "light" and m.group(1) not in rep["unknown"]:
                    rep["unknown"].append(m.group(1))
            if (rel not in before0 or _parses(rel, before0[rel])) and not _parses(rel, data_):
                rep["broken"].append("~/" + rel)
        before = r.apply(A.palette(colors, True), info, before)
        light = _snapshot(root, skip)
        for rel, data_ in light.items():
            if before0.get(rel) != data_ and rel not in rep["changed"]:
                rep["changed"].append(rel)
        r.restore(info, before)
        after = _snapshot(root, skip)
        for rel in sorted(set(before0) | set(after)):
            if before0.get(rel) != after.get(rel):
                rep["not_restored"].append("~/" + rel)
    except Exception as e:
        rep["error"] = f"{type(e).__name__}: {e}"
    print(json.dumps(rep))


# =============================================================== keeping it
def save_draft(rid, text, agent):
    os.makedirs(DRAFTS, exist_ok=True)
    path = os.path.join(DRAFTS, rid + ".toml")
    head = f"# Written by {agent} for Orb-it on {time.strftime('%Y-%m-%d %H:%M')}.\n"
    with open(path, "w") as f:
        f.write(head + text)
    return path


def install(rid):
    """Move the draft into your recipes (~/.config/orbs/app-recipes/<id>.toml); returns its path."""
    src = os.path.join(DRAFTS, rid + ".toml")
    dest = os.path.join(A.RECIPES_USER, rid + ".toml")
    text = open(src).read()
    if "# You checked it" not in text:
        text = text.replace("\n", f"\n# You checked it and switched it on in Orb-it on {time.strftime('%Y-%m-%d')}.\n", 1)
    with open(dest + ".orbit-tmp", "w") as f:
        f.write(text)
    os.replace(dest + ".orbit-tmp", dest)
    os.remove(src)
    return dest


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--sandbox":
    _sandbox_main(sys.argv[2], sys.argv[3])
