#!/usr/bin/env python3
"""Updates from the public copy of Orb-it (github.com/m-zdero/Orb-it-Desktop-Manager), for installs made from it.

Checks at most once a day (the inbox orb asks; Orb-it and `orbs update` can ask any time). How an update arrives
is a setting in Orb-it (Universe-all: Updates): ask first (the default: an inbox alert, then Update in Orb-it or
`orbs update`) or automatic.

An update is Orb-it's own files only: fixes, new features, new orbs. It never touches your settings (they live in
~/.config, and Orb-it's state in ~/.local/state, which an update doesn't write to), and it writes only inside
/customizations, never through a link that leads out of it. Within /customizations, it changes only files that
came from the public copy and that you haven't changed yourself:
  - a file you changed: yours stays; the new one goes beside it as NAME.update-new, and you're told
  - a file the new version no longer has: set aside in ~/.cache/orbit-update/removed-DATE, not deleted
  - your own files, settings and backups: never touched
Before and after, the history is saved (orbs save) when it's set up. Then the orbs whose files changed restart.

Off on the computer the public copy is published from (it has /customizations/publishing): updates come from it.
Needs git; no GitHub account (the public copy can be read by anyone).

    orbit_update.py record [SRC]   remember what was just installed (install.sh does this)
    orbit_update.py check          is there a newer version? (asks GitHub now)
    orbit_update.py status         what's installed, and the last check
(`orbs update` is the usual way in.)"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
CFG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "orbs", "update.json")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state"), "orbs",
                     "update-state.json")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "orbit-update")
PUBLISHED = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "orbit-publish", "public")
DEFAULT_REPO = "https://github.com/m-zdero/Orb-it-Desktop-Manager.git"
BRANCH = "hyprland"            # the Hyprland edition's branch of the public repo
DAY = 20 * 3600                 # "once a day", with room for a computer that's on at slightly different times
ORB_DIRS = {"inbox-orb": "inbox", "system-orb": "system", "workspace-orb": "workspace", "time-orb": "time",
            "focus-orb": "focus"}
PART_NOTES = {                  # parts whose new files take effect only after their own step
    "lines-icons": "Lines icons changed: bash /customizations/lines-icons/install.sh --no-apply applies them",
}
GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="true", LC_ALL="C")


# ------------------------------------------------------------------ settings and state
def is_source():
    """True on the computer the public copy is published from."""
    return os.path.isdir(os.path.join(C, "publishing"))


def _read(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, path)


def mode():
    """'ask' (the default) or 'auto'."""
    m = _read(CFG).get("mode")
    return m if m in ("ask", "auto") else "ask"


def state():
    return _read(STATE)


def installed():
    """(version id, version name) this computer has. Where updates are published from: the last version
    published (publishing/publish keeps it in ~/.cache/orbit-publish/public)."""
    if is_source():
        commit = git("rev-parse", "HEAD", cwd=PUBLISHED).stdout.strip() \
            if os.path.isdir(os.path.join(PUBLISHED, ".git")) else ""
        try:
            with open(os.path.join(PUBLISHED, "CHANGES.md")) as f:
                version = top_version(f.read())
        except OSError:
            version = ""
        return commit, version
    st = state()
    return st.get("commit", ""), st.get("version", "")


def _published_repo():
    url = git("config", "--get", "remote.origin.url", cwd=PUBLISHED).stdout.strip() \
        if os.path.isdir(os.path.join(PUBLISHED, ".git")) else ""
    return url if url.startswith("https://github.com/") else DEFAULT_REPO


def _update_state(**kw):
    d = state()
    d.update(kw)
    _write(STATE, d)
    return d


# ------------------------------------------------------------------ git
def git(*args, cwd=None, timeout=60, input=None):
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=GIT_ENV,
                              timeout=timeout, input=input)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "git isn't installed")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "no answer in time")


def _ours(rel):
    """Paths an update may touch: not dot files (the history's own .gitignore, say) and not backups."""
    parts = rel.split("/")
    return not any(p.startswith(".") for p in parts) and parts[0] != "backups" and parts[0] != "publishing"


def blobs(rels, root=C):
    """{rel: git blob id} of the files as they are now (rels that aren't there: left out)."""
    there = [r for r in rels if os.path.isfile(os.path.join(root, r)) and not os.path.islink(os.path.join(root, r))]
    if not there:
        return {}
    r = git("hash-object", "--no-filters", "--stdin-paths", cwd=root, input="\n".join(there) + "\n", timeout=120)
    ids = r.stdout.split() if r.returncode == 0 else []
    return dict(zip(there, ids)) if len(ids) == len(there) else {}


def _repo_dir():
    d = os.path.join(CACHE, "repo.git")
    if not os.path.isdir(os.path.join(d, "objects")):
        os.makedirs(d, exist_ok=True)
        git("init", "-q", "--bare", d)
    return d


def remote_head(repo):
    """The newest version's id on GitHub, or raises with why not."""
    r = git("ls-remote", repo, f"refs/heads/{BRANCH}", timeout=40)
    if r.returncode != 0:
        why = (r.stderr or "").strip().splitlines()
        raise RuntimeError(_why(why[-1] if why else "couldn't reach GitHub"))
    m = re.match(r"([0-9a-f]{40})\s", r.stdout)
    if not m:
        raise RuntimeError("the public copy has no versions yet")
    return m.group(1)


def _why(text):
    if re.search(r"Could not resolve|unable to access|timed out|Network|no answer", text, re.I):
        return "couldn't reach GitHub (offline?)"
    if "isn't installed" in text:
        import pkg_hint
        return f"git isn't installed ({pkg_hint.install_cmd('git')})"
    return text[:160]


def fetch(repo, sha):
    d = _repo_dir()
    if git("cat-file", "-e", f"{sha}^{{commit}}", cwd=d).returncode == 0:
        return d
    r = git("fetch", "-q", "--depth=1", repo, BRANCH, cwd=d, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(_why((r.stderr or "").strip().splitlines()[-1] if r.stderr.strip() else "fetch failed"))
    if git("cat-file", "-e", f"{sha}^{{commit}}", cwd=d).returncode != 0:
        got = git("rev-parse", "FETCH_HEAD", cwd=d).stdout.strip()
        if not got:
            raise RuntimeError("GitHub sent something unexpected")
    return d


def tree(d, sha):
    """{rel: (mode, blob)} of the files in that version."""
    r = git("ls-tree", "-r", "-z", sha, cwd=d, timeout=60)
    out = {}
    for item in r.stdout.split("\0"):
        if not item:
            continue
        meta, rel = item.split("\t", 1)
        m, kind, blob = meta.split()
        if kind == "blob" and _ours(rel):
            out[rel] = (m, blob)
    return out


def changes_text(d, sha):
    r = git("show", f"{sha}:CHANGES.md", cwd=d)
    return r.stdout if r.returncode == 0 else ""


def releases(text):
    """[(version, notes)] newest first, from CHANGES.md ("## VERSION" then its lines)."""
    out, cur = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = [line[3:].strip(), []]
            out.append(cur)
        elif cur is not None and line.strip():
            cur[1].append(line.strip().lstrip("-• ").strip())
    return [(v, " · ".join(n)) for v, n in out]


def news(text, installed):
    """What's new since the installed version: [(version, notes)], newest first."""
    rel = releases(text)
    if not rel:
        return []
    for i, (v, _n) in enumerate(rel):
        if v == installed:
            return rel[:i]
    return rel[:1]


def top_version(text):
    rel = releases(text)
    return rel[0][0] if rel else ""


# ------------------------------------------------------------------ record what was installed
def record(src=None):
    """After install.sh: what the public copy put in /customizations, so an update can tell which files you've
    changed since. src: the folder it was installed from (a clone of the public copy, usually)."""
    st = {"repo": DEFAULT_REPO, "commit": "", "version": "", "files": {}}
    rels = []
    if src and os.path.isdir(os.path.join(src, ".git")):
        url = git("config", "--get", "remote.origin.url", cwd=src).stdout.strip()
        if url.startswith("https://github.com/") or url.startswith("git@github.com:"):
            st["repo"] = url
        st["commit"] = git("rev-parse", "HEAD", cwd=src).stdout.strip()
        rels = [r for r in git("ls-files", "-z", cwd=src).stdout.split("\0") if r and _ours(r)]
    elif src and os.path.isdir(src):
        for d, dirs, names in os.walk(src):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x != "__pycache__"]
            rels += [os.path.relpath(os.path.join(d, n), src) for n in names]
        rels = [r for r in rels if _ours(r)]
    st["files"] = blobs(rels)
    try:
        with open(os.path.join(C, "CHANGES.md")) as f:
            st["version"] = top_version(f.read())
    except OSError:
        pass
    old = state()
    st["last_check"] = old.get("last_check", 0)
    _write(STATE, st)
    return st


# ------------------------------------------------------------------ check
def check(force=False):
    """{"state": "current" | "available" | "elsewhere" | "error", "version", "news", "error", "checked"}
    and remembers it. Without force, asks GitHub at most once a day (otherwise: the last answer). Where updates
    are published from, never "available": "elsewhere" if GitHub has a version this computer didn't publish."""
    st = state()
    now = time.time()
    if not force and now - float(st.get("last_check") or 0) < DAY and st.get("latest"):
        return st["latest"]
    source = is_source()
    repo = _published_repo() if source else (st.get("repo") or DEFAULT_REPO)
    commit, version = installed()
    try:
        sha = remote_head(repo)
        if sha == commit:
            res = {"state": "current", "version": version, "commit": sha, "news": []}
        elif source:
            res = {"state": "elsewhere", "version": version, "commit": sha, "news": []}
        else:
            d = fetch(repo, sha)
            text = changes_text(d, sha)
            res = {"state": "available", "version": top_version(text) or sha[:7], "commit": sha,
                   "news": news(text, version)}
    except RuntimeError as e:
        res = {"state": "error", "error": str(e), "version": version, "news": []}
    res["checked"] = now
    _update_state(last_check=now if res["state"] != "error" else st.get("last_check", 0), latest=res)
    return res


# ------------------------------------------------------------------ apply
def plan(new, base, local):
    """What to do with each file. new: {rel: (mode, blob)} of the new version; base: {rel: blob} as installed;
    local: {rel: blob} as it is now. Returns lists of rels: write, keep (yours changed and so did ours),
    remove (gone from the new version, unchanged by you), left (gone, but you changed it)."""
    write, keep, remove, left = [], [], [], []
    for rel, (_m, blob) in sorted(new.items()):
        cur = local.get(rel)
        if cur == blob:
            continue
        b = base.get(rel)
        if cur is None:
            write.append(rel)                         # new, or not here
        elif b is None:
            keep.append(rel)                          # here already, but not from us: yours stays
        elif cur == b:
            write.append(rel)                         # unchanged by you: take the new one
        elif blob != b:
            keep.append(rel)                          # both changed it
        # (you changed it, we didn't: nothing to do)
    for rel, b in sorted(base.items()):
        if rel in new:
            continue
        cur = local.get(rel)
        if cur is None:
            continue
        (remove if cur == b else left).append(rel)
    return write, keep, remove, left


def _orbs(*args, timeout=300):
    exe = shutil.which("orbs") or os.path.join(HOME, ".local", "bin", "orbs")
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def apply(restart=True, by="you"):
    """Install the newest version. Returns {"version", "written", "kept", "removed", "left", "todo", "restarted"}
    or raises RuntimeError with why not. One at a time (a lock in ~/.cache/orbit-update)."""
    if is_source():
        raise RuntimeError("this computer is where updates come from (publishing/publish)")
    import fcntl
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, "update.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("another update is running")
        return _apply(restart, by)


def _apply(restart, by="you"):
    st = state()
    repo = st.get("repo") or DEFAULT_REPO
    sha = remote_head(repo)
    if sha == st.get("commit"):
        return {"version": st.get("version", ""), "written": [], "kept": [], "removed": [], "left": [],
                "todo": [], "restarted": [], "already": True}
    d = fetch(repo, sha)
    new = tree(d, sha)
    text = changes_text(d, sha)
    version = top_version(text) or sha[:7]
    base = dict(st.get("files") or {})
    local = blobs(sorted(set(new) | set(base)))
    if not base:                                       # installed before updates existed: what's here counts
        base = {r: b for r, b in local.items() if r in new}
    write, keep, remove, left = plan(new, base, local)

    if os.path.isdir(os.path.join(C, ".git")):
        _orbs("save", f"Before the Orb-it update {version}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    aside = os.path.join(CACHE, f"removed-{stamp}")
    root = os.path.realpath(C)
    outside = [r for r in write + keep + remove
               if not os.path.realpath(os.path.dirname(os.path.join(C, r))).startswith(root + os.sep)
               and os.path.realpath(os.path.dirname(os.path.join(C, r))) != root]
    if outside:                                         # a folder that's a link to somewhere else: left alone
        write = [r for r in write if r not in outside]
        keep = [r for r in keep if r not in outside]
        remove = [r for r in remove if r not in outside]
    for rel in write + keep:
        m, blob = new[rel]
        r = subprocess.run(["git", "cat-file", "blob", blob], cwd=d, capture_output=True, env=GIT_ENV)
        if r.returncode != 0:
            raise RuntimeError(f"couldn't read {rel} from the new version")
        content = r.stdout
        dst = os.path.join(C, rel) + (".update-new" if rel in keep else "")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = f"{dst}.tmp{os.getpid()}"
        with open(tmp, "wb") as f:
            f.write(content)
        os.chmod(tmp, 0o755 if m == "100755" else 0o644)
        os.replace(tmp, dst)
    for rel in remove:
        src = os.path.join(C, rel)
        os.makedirs(os.path.dirname(os.path.join(aside, rel)), exist_ok=True)
        shutil.move(src, os.path.join(aside, rel))
    files = {r: b for r, (_m, b) in new.items()}
    _update_state(commit=sha, version=version, files=files, repo=repo, last_check=time.time(),
                  latest={"state": "current", "version": version, "commit": sha, "news": [], "checked": time.time()})

    touched = write + remove
    code = [r for r in touched if not r.lower().endswith((".md", ".txt")) and r != "LICENSE"]
    tops = {r.split("/")[0] for r in code}             # (notes and READMEs don't need a restart)
    todo = sorted({PART_NOTES[t] for t in tops if t in PART_NOTES})
    restarted = []
    if restart and code:
        if "orbs" in tops:                              # shared code: every orb
            ok, _o = _orbs("restart")
            restarted = ["all orbs"] if ok else []
        else:
            names = [ORB_DIRS[t] for t in sorted(tops) if t in ORB_DIRS]
            if names:
                _orbs("restart", *names)
                restarted = names
        if "hyprland" in tops:                          # the dock, and Orb-it's file in your Hyprland config
            try:
                import hypr_setup as _HS
                if _HS.included():
                    _HS.write()
            except Exception:
                pass
            dock = os.path.join(C, "hyprland", "dock.py")
            up = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", "split_dock.py|nwg-dock-hyprland"],
                                capture_output=True).returncode == 0
            if os.path.exists(dock) and up:                 # (only a dock that's running: one you turned off stays off)
                r = subprocess.run([sys.executable, dock, "restart"], capture_output=True, timeout=30)
                if r.returncode == 0:
                    restarted.append("the dock")
        if tops & {"orb-it", "orbs"}:                   # Orb-it open (and this isn't Orb-it updating itself):
            try:                                        # reopened, so what it shows comes from the new version
                pids = [int(p) for p in subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", r"orb-it/orb-it\.py"],
                                                       capture_output=True, text=True).stdout.split()]
            except (OSError, ValueError):
                pids = []
            start = os.path.join(C, "orb-it", "start-orb-it.sh")
            if pids and os.getpid() not in pids and os.path.exists(start):
                for p in pids:
                    try:
                        os.kill(p, 15)
                    except OSError:
                        pass
                time.sleep(1)
                subprocess.Popen(["setsid", "-f", start], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                restarted.append("Orb-it")
        mc_shared = {"orbs/common/orb_keyboard.py", "orbs/common/placement.py"}   # (Mission Control uses these too)
        if ("mission-control" in tops or mc_shared & set(code)) and shutil.which("pkill"):
            subprocess.run(["pkill", "-u", str(os.getuid()), "-f", r"ulauncher\.main"], capture_output=True)
            clean = os.path.join(HOME, ".local", "bin", "ulauncher-clean")
            if not os.path.exists(clean):
                clean = os.path.join(C, "mission-control", "ulauncher-clean")   # (Hyprland starts this one)
            if os.path.exists(clean):
                subprocess.Popen(["setsid", "-f", clean, "--hide-window"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                restarted.append("Mission Control")
    if os.path.isdir(os.path.join(C, ".git")):
        _orbs("save", f"Orb-it update {version}")
    done = {"version": version, "at": time.time(), "news": news(text, st.get("version", "")), "by": by,
            "written": write, "kept": keep, "removed": remove, "left": left, "outside": outside, "todo": todo,
            "restarted": restarted,
            "aside": aside if remove else ""}
    _update_state(done=done)
    return done


def describe(done):
    """A few lines about an update that just happened."""
    lines = [f"Updated to {done['version']}: {len(done['written'])} file{'s' if len(done['written']) != 1 else ''}"
             + (f", {len(done['removed'])} set aside" if done["removed"] else "")]
    if done.get("restarted"):
        lines.append("Restarted: " + ", ".join(done["restarted"]))
    if done["kept"]:
        lines.append("You'd changed these, so yours stayed; the new ones are beside them as .update-new: "
                     + ", ".join(done["kept"]))
    if done.get("outside"):
        lines.append("Left alone, in a folder that's a link to outside /customizations: " + ", ".join(done["outside"]))
    if done["left"]:
        lines.append("Not in the new version, but you'd changed them, so they stayed: " + ", ".join(done["left"]))
    if done.get("aside"):
        lines.append("Set aside (no longer used): " + done["aside"].replace(HOME, "~"))
    lines += done.get("todo", [])
    return lines


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "record":
        st = record(argv[1] if len(argv) > 1 else None)
        print(f"Updates: {len(st['files'])} files remembered" + (f" ({st['version']})" if st["version"] else ""))
        return 0
    if cmd == "check":
        r = check(force=True)
        print(json.dumps(r, indent=1))
        return 0 if r["state"] != "error" else 1
    if cmd == "status":
        print(json.dumps({k: v for k, v in state().items() if k != "files"}, indent=1))
        return 0
    print(f"don't know {cmd!r}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
