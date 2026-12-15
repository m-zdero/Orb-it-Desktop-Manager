#!/usr/bin/env python3
"""Add (or with --remove, take out) the inbox's hooks in Claude Code, Codex and Gemini.
With --statusline, also put claude-statusline-tap in front of Claude Code's status line, so the
inbox can show how much of your Claude plan is left (your own status line keeps working: the
tap runs it and passes its output on). --remove puts your status line back as it was.

  Claude Code: ~/.claude/settings.json   (the "hooks" object)
  Codex:       ~/.codex/hooks.json
  Another account of an agent: --id claude:work --home ~/.claude-work (its own folder; Antigravity's hooks
                go in that folder's .gemini, OpenCode's accounts share the one plugin)
  OpenCode:    ~/.config/opencode/plugins/inbox-orb.js (a plugin that hands its events to agent-event)
  Gemini:      ~/.gemini/config/hooks.json (Antigravity CLI, `agy`: an "inbox-orb" entry of its own)
               ~/.gemini/settings.json     (Gemini CLI, when it's installed or set up: the "hooks" object)

Each hook runs `<this folder>/agent-event claude|codex|gemini`, which records what the agent is
doing for the inbox and prints nothing. Your other settings and hooks are left as they are;
each file is saved next to itself as <name>.bak-<date> before it's changed, and a file that
isn't valid JSON is left alone. Running it again changes nothing."""
import datetime
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
MARK = "/inbox-orb/agent-event"
CLAUDE_FILE = os.path.expanduser("~/.claude/settings.json")
CODEX_FILE = os.path.join(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"), "hooks.json")
AGY_FILE = os.path.expanduser("~/.gemini/config/hooks.json")
GEMINI_FILE = os.path.expanduser("~/.gemini/settings.json")
AGY_NAME = "inbox-orb"          # Antigravity's hooks.json maps a name to its events: ours is this one

# event -> extra fields for our handler / matcher
CLAUDE_EVENTS = {
    "SessionStart": {}, "UserPromptSubmit": {}, "Notification": {"matcher": ""},
    "PermissionRequest": {"matcher": "*", "timeout": 120}, "PostToolUse": {"matcher": "*", "async": True},
    "PreToolUse": {"matcher": "AskUserQuestion", "timeout": 180},          # its questions, answered in the inbox
    "Stop": {}, "SessionEnd": {},
}
CODEX_EVENTS = {
    "SessionStart": {}, "UserPromptSubmit": {}, "PermissionRequest": {"matcher": "*", "timeout": 120},
    "PreToolUse": {"matchers": ["request_user_input", "request_user_input_async"], "timeout": 180},  # its questions
    "PostToolUse": {"matcher": "*"}, "Stop": {}, "SessionEnd": {"timeout": 3},   # Codex caps SessionEnd at 3 s
}
# Gemini CLI: its own event names, and timeouts in milliseconds
GEMINI_EVENTS = {
    "SessionStart": {"timeout": 5000}, "BeforeAgent": {"timeout": 5000}, "AfterAgent": {"timeout": 5000},
    "BeforeTool": {"matcher": "*", "timeout": 5000}, "AfterTool": {"matcher": "*", "timeout": 5000},
    "Notification": {"timeout": 5000}, "SessionEnd": {"timeout": 5000},
}
# Antigravity CLI: tool events take matcher groups, the rest a plain list; timeouts in seconds
AGY_EVENTS = {"SessionStart": None, "PreInvocation": None, "PreToolUse": "*", "PostToolUse": "*", "Stop": None}


def ours(group, matcher=None):
    return (any(MARK in str(h.get("command", "")) for h in group.get("hooks", []) if isinstance(h, dict))
            and (matcher is None or group.get("matcher") == matcher))


def update(path, agent, events, remove=False):
    data = {}
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
        except ValueError:
            return f"left alone: {path} isn't valid JSON"
        if not isinstance(data, dict):
            return f"left alone: {path} isn't a JSON object"
    hooks = data.get("hooks")
    if hooks is None:
        hooks = {}
    if not isinstance(hooks, dict):
        return f"left alone: \"hooks\" in {path} isn't an object"
    changed = []
    cmd = f"{os.path.join(HERE, 'agent-event')} {agent}"
    for event, extra in events.items():
        groups = hooks.get(event) or []
        if not isinstance(groups, list):
            continue
        if remove:
            kept = [g for g in groups if not (isinstance(g, dict) and ours(g))]
            if len(kept) != len(groups):
                changed.append(event)
                if kept:
                    hooks[event] = kept
                else:
                    hooks.pop(event, None)
            continue
        want_timeout = extra.get("timeout", 5)       # a permission request can wait for your answer
        matchers = extra.get("matchers") or ([extra["matcher"]] if "matcher" in extra else [None])
        for m in matchers:
            mine = [g for g in groups if isinstance(g, dict) and ours(g, m if "matchers" in extra else None)]
            if mine:
                for g in mine:
                    for h in g.get("hooks", []):
                        if isinstance(h, dict) and MARK in str(h.get("command", "")) and h.get("timeout") != want_timeout:
                            h["timeout"] = want_timeout
                            changed.append(event)
                continue
            handler = {"type": "command", "command": cmd, "timeout": want_timeout}
            if extra.get("async"):
                handler["async"] = True
            group = {"hooks": [handler]}
            if m is not None:
                group = {"matcher": m, **group}
            groups.append(group)
            hooks[event] = groups
            changed.append(event)
    if not changed:
        return f"{path}: nothing to change"
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, f"{path}.bak-{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return f"{path}: {'removed' if remove else 'added or updated'} {', '.join(dict.fromkeys(changed))}"


STATUSLINE_SAVE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                               "inbox-orb", "claude-statusline.json")
TAP = os.path.join(HERE, "claude-statusline-tap")


def statusline_save(aid="claude"):
    if ":" not in aid:
        return STATUSLINE_SAVE
    return os.path.join(os.path.dirname(STATUSLINE_SAVE), f"claude-statusline-{aid.split(':', 1)[1]}.json")


def statusline(path, remove=False, aid="claude"):
    data = {}
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
        except ValueError:
            return f"left alone: {path} isn't valid JSON"
        if not isinstance(data, dict):
            return f"left alone: {path} isn't a JSON object"
    cur = data.get("statusLine")
    is_ours = isinstance(cur, dict) and "claude-statusline-tap" in str(cur.get("command", ""))
    if remove:
        if not is_ours:
            return f"{path}: status line isn't the inbox's, nothing to change"
        try:
            with open(statusline_save(aid)) as f:
                orig = json.load(f)
        except (OSError, ValueError):
            orig = None
        if isinstance(orig, dict) and orig.get("command"):
            data["statusLine"] = orig
            msg = "status line put back as it was"
        else:
            data.pop("statusLine", None)
            msg = "status line removed (you had none before)"
    else:
        if is_ours:
            return f"{path}: status line already passes usage to the inbox"
        if cur is not None and not (isinstance(cur, dict) and cur.get("type", "command") == "command"):
            return f"left alone: the status line in {path} isn't a command"
        os.makedirs(os.path.dirname(STATUSLINE_SAVE), exist_ok=True)
        with open(statusline_save(aid), "w") as f:
            json.dump(cur or {}, f, indent=2)
        new = dict(cur or {"type": "command"})
        new["type"] = "command"
        new["command"] = TAP if ":" not in aid else f"{TAP} {aid}"
        data["statusLine"] = new
        msg = ("status line now passes usage to the inbox, then runs yours" if cur
               else "status line now passes usage to the inbox (it shows nothing itself)")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, f"{path}.bak-{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return f"{path}: {msg}"


def antigravity(path, remove=False, aid="gemini"):
    """Antigravity CLI's hooks.json: {hook name: {event: handlers}}. Ours is the "inbox-orb" entry."""
    data = {}
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
        except ValueError:
            return f"left alone: {path} isn't valid JSON"
        if not isinstance(data, dict):
            return f"left alone: {path} isn't a JSON object"
    cmd = f"{os.path.join(HERE, 'agent-event')} {aid}"

    def handler(ev):          # before a tool it may wait for your answer in the inbox (a question, a command)
        return {"type": "command", "command": cmd, "timeout": 180 if ev == "PreToolUse" else 5}
    want = {ev: ([{"matcher": m, "hooks": [handler(ev)]}] if m else [handler(ev)]) for ev, m in AGY_EVENTS.items()}
    if remove:
        if AGY_NAME not in data:
            return f"{path}: nothing to change"
        data.pop(AGY_NAME)
    else:
        if data.get(AGY_NAME) == want:
            return f"{path}: nothing to change"
        data[AGY_NAME] = want
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, f"{path}.bak-{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return f"{path}: {'removed' if remove else 'added or updated'} {', '.join(AGY_EVENTS)}"


OPENCODE_PLUGIN = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "opencode",
                               "plugins", "inbox-orb.js")
OPENCODE_JS = """// Put here by the inbox orb (Orb-it's Add agent; Unlink takes it away). It tells the inbox what
// OpenCode is doing, by handing each event to agent-event, and changes nothing in OpenCode itself.
import { spawn } from "node:child_process"

const EVENT = %(event)s

function send(ev) {
  try {
    // another OpenCode account (Orb-it's own command for it) says which one it is
    const p = spawn(EVENT, [process.env.ORBIT_AGENT_ID || "opencode"], { stdio: ["pipe", "ignore", "ignore"] })
    p.on("error", () => {})
    p.stdin.on("error", () => {})
    p.stdin.end(JSON.stringify(ev))
  } catch (e) {}
}

export const InboxOrb = async ({ directory }) => {
  const tell = (sessionID, name, extra) => {
    if (sessionID) send({ hook_event_name: name, session_id: sessionID, cwd: directory, ...extra })
  }
  return {
    "chat.message": async (input, output) => {
      try {
        const parts = (output && output.parts) || []
        const text = parts.filter((p) => p && p.type === "text" && !p.synthetic).map((p) => p.text).join(" ")
        tell(input && input.sessionID, "UserPromptSubmit", { prompt: text })
      } catch (e) {}
    },
    "tool.execute.before": async (input, output) => {
      try { tell(input && input.sessionID, "PreToolUse", { tool_name: input.tool, tool_input: (output && output.args) || {} }) } catch (e) {}
    },
    "tool.execute.after": async (input) => {
      try { tell(input && input.sessionID, "PostToolUse", { tool_name: input.tool }) } catch (e) {}
    },
    event: async ({ event }) => {
      try {
        const t = event && event.type
        const pr = (event && event.properties) || {}
        const sid = pr.sessionID || (pr.info && (pr.info.sessionID || pr.info.id))
        if (t === "session.created") tell(sid, "SessionStart", {})
        else if (t === "session.idle") tell(sid, "Stop", {})
        else if (t === "session.deleted") tell(sid, "SessionEnd", {})
        else if (t === "session.error") tell(sid, "Stop", { last_assistant_message: "Stopped: " + ((pr.error && pr.error.name) || "an error") })
        else if (t === "permission.asked" || t === "permission.updated")
          tell(sid, "Notification", { notification_type: "permission_prompt", message: pr.title || pr.permission || pr.type || "Wants your permission" })
        else if (t === "permission.replied") tell(sid, "PostToolUse", {})
      } catch (e) {}
    },
  }
}
"""


def opencode(path, remove=False):
    """OpenCode reads plugins from its plugins folder: ours is inbox-orb.js."""
    if remove:
        if not os.path.exists(path):
            return f"{path}: nothing to change"
        os.remove(path)
        return f"{path}: removed"
    js = OPENCODE_JS % {"event": json.dumps(os.path.join(HERE, "agent-event"))}
    try:
        if open(path).read() == js:
            return f"{path}: nothing to change"
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(js)
    os.replace(tmp, path)
    return f"{path}: added or updated"


def arg(name):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def refresh(kinds):
    """Put the current hooks back for every linked account of these agents (after an update changes them)."""
    import subprocess
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "inbox-orb",
                       "settings.json")
    try:
        with open(cfg) as f:
            s = json.load(f)
    except (OSError, ValueError):
        return
    accounts = s.get("accounts") or {}
    for aid in s.get("agents") or []:
        kind = aid.split(":", 1)[0]
        if kind not in kinds:
            continue
        args = [kind] if ":" not in aid else [kind, "--id", aid, "--home", (accounts.get(aid) or {}).get("home", "")]
        subprocess.run([sys.executable, os.path.abspath(__file__)] + args)


def main():
    if "-h" in sys.argv or "--help" in sys.argv:          # (only says what it does: changes nothing)
        print((__doc__ or "install_hooks.py: add the inbox's hooks to Claude Code and Codex").strip())
        print("\n  install_hooks.py               add the hooks (claude, codex; or name the agents)"
              "\n  install_hooks.py --statusline  also put the usage tap in front of Claude Code's status line"
              "\n  install_hooks.py --remove      take them out again")
        return 0
    remove = "--remove" in sys.argv
    if "--refresh" in sys.argv:
        refresh([a for a in sys.argv[1:] if not a.startswith("--")] or ["gemini", "opencode"])
        return
    home, aid = arg("--home"), arg("--id")
    skip = {home, aid}
    which = [a for a in sys.argv[1:] if not a.startswith("--") and a not in skip] or ["claude", "codex"]
    if aid and ":" in aid:                  # another account of one agent, in its own folder
        kind = aid.split(":", 1)[0]
        if not home or kind not in ("claude", "codex", "gemini", "opencode"):
            sys.exit("--id needs --home, for Claude Code, Codex, Gemini or OpenCode")
        home = os.path.abspath(os.path.expanduser(home))
        if kind == "gemini":                 # Antigravity, run with this folder as its home
            print(f"Antigravity ({aid})  " + antigravity(os.path.join(home, ".gemini", "config", "hooks.json"),
                                                          remove, aid))
            return
        if kind == "opencode":               # one plugin for every OpenCode account; it tells them apart
            if remove:
                print(f"OpenCode ({aid})  the plugin is shared with your other OpenCode accounts: left in place")
            else:
                print(f"OpenCode ({aid})  " + opencode(OPENCODE_PLUGIN))
            return
        if kind == "claude":
            path = os.path.join(home, "settings.json")
            if "--statusline" in sys.argv or (remove and "--keep-statusline" not in sys.argv):
                print(f"Claude Code ({aid})  " + statusline(path, remove, aid))
            print(f"Claude Code ({aid})  " + update(path, aid, CLAUDE_EVENTS, remove))
        else:
            print(f"Codex ({aid})  " + update(os.path.join(home, "hooks.json"), aid, CODEX_EVENTS, remove))
        return
    if "claude" in which and ("--statusline" in sys.argv or (remove and "--keep-statusline" not in sys.argv)):
        print("Claude Code  " + statusline(CLAUDE_FILE, remove))
    if "--statusline" in sys.argv and "--hooks" not in sys.argv and len(sys.argv) == 2:
        return
    if "claude" in which:
        print("Claude Code  " + update(CLAUDE_FILE, "claude", CLAUDE_EVENTS, remove))
    if "codex" in which:
        print("Codex        " + update(CODEX_FILE, "codex", CODEX_EVENTS, remove))
    if "gemini" in which:
        print("Antigravity  " + antigravity(AGY_FILE, remove))
        if remove or shutil.which("gemini") or os.path.exists(GEMINI_FILE):
            print("Gemini CLI   " + update(GEMINI_FILE, "gemini", GEMINI_EVENTS, remove))
        else:
            print("Gemini CLI   not installed: its hooks go in when you add Gemini again after installing it")
    if "opencode" in which:
        print("OpenCode     " + opencode(OPENCODE_PLUGIN, remove))


if __name__ == "__main__":
    main()
