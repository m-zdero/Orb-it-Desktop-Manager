# Inbox orb

A circle in the bottom-left corner, the same size and style as the other orbs, for your
agents (Codex and Claude Code) and your notifications.

**The orb** shows the agents:
- a cyan arc turning while one of them is working
- an amber ring, **pulsing**, while one waits for your approval; it stops pulsing once
  you've opened the inbox, and stays amber until the agent moves on

**The moon** beside it (like the battery moon by the clock) counts notifications you haven't
looked at, and pulses three times when one arrives. It collects every desktop notification
(Plasma still shows its popups as usual), plus "Finished" and "Waiting for you" from the agents.

- **Click** the orb or the moon: opens the inbox. The panel grows up and to the right out of the
  corner: approvals (each with **Go to terminal**, which brings that agent's terminal window
  forward), the agents, and the notifications (× to dismiss one, **Clear all**). Closing it
  marks everything as read.
- **Each agent's card:** the name on the left, its plan usage on the right (per window: what's
  left, when it refreshes, a bar), what it's doing underneath. Click it to bring its terminal
  forward. While one agent is running, the other keeps a one-line card with just its usage;
  when neither is running, the Agents section is hidden.
- **Esc, or clicking elsewhere:** closes it. **Meta+F8** (`toggle-inbox-orb.sh`): opens and closes it.
- **Meta+Del** (`close-all-orbs.sh`): closes every open orb panel at once: system, workspaces,
  time orb, focus orb and inbox.
- The bell button in the panel turns on Do Not Disturb (Plasma holds its popups; the inbox
  still collects them). Click it again to turn it off.

## During a focus session
With **Hold during focus sessions** on (the default), while the focus orb is running a focus
session only approvals pulse. Everything else is still collected but waits: the moon doesn't
count or pulse for it until the session ends, then pulses once for what came in.
When the focus orb has Do Not Disturb on for the session, the footer says "Do Not Disturb (focus)".

## The notification service
Plasma only runs its notification service while its Notifications widget is on a panel. When
nothing else provides one, the inbox does: apps get proper answers, every notification lands
here (no popups), and the moon and chime show what's new. A notification's own buttons (say,
Snooze on a calendar reminder) appear on its row and work as on a popup; dismissing one here
tells the app, and an app taking one back removes it here. If Plasma's service starts later,
it takes over and the inbox goes back to listening in, as before.

The bell is Do Not Disturb: new notifications still arrive, without pulsing the moon or
chiming (critical ones still get through). Apps can ask for the same quiet (the focus orb does
during focus sessions); the footer says "Do Not Disturb" while either is on.

## Chime
"Chime for attention" (in the panel) plays a short sound when an agent needs you (an approval
or a question) or a meeting is about to start. Not while the inbox's Do Not Disturb is on, and
at most once every few seconds. `chime_all: true` in the settings chimes for every new item too
(off by default, since desktop notifications make their own sound).

## Alerts
The inbox raises a few alerts of its own (amber dot), so it's the one place to look. Each goes
away by itself when the problem does; dismiss one and it stays away until the problem clears
and comes back.
- **A disk almost full**: less than 10% free on `/` or your home folder.
- **The CPU running hot**: 90 °C or more for a minute (read the same way the system orb does).
- **WinBoat's Windows stopped**: its container was running and now isn't.
- **Claude or Codex running low**: once at 20% left and once at 5%, for the 5-hour and weekly
  limits, with when it refreshes.
- **Something wrong with the orbs**: every 6 hours (`health_hours`) the inbox runs the same
  checks as `orbs status`, and raises what's still wrong a minute later (an orb not running,
  a shortcut gone, hooks missing, no backup for a week). More than three at once: one alert.
- **Calendar reminders** (Plasma's "Calendar Reminders" notifications) are tidied away once the
  event they're about has ended, matched by title against today's events. One that doesn't match
  any event goes after 24 hours like other notifications.
- **A calendar event coming up**: 5 minutes before it starts (`meeting_heads_up_min`), from
  your Merkuro or Thunderbird calendar. This one gets through a focus session's hold. (The focus orb already
  ends a running focus session a few minutes before an event.)

## The agents
Codex and Claude Code report what they're doing through hooks that run `agent-event`, which
records each session's state in `~/.local/state/inbox-orb/agents/` and otherwise prints
nothing (so it never adds anything to the agent's conversation).

## Approving from the inbox
When Claude or Codex asks permission for something, the approval card shows exactly what it
wants to run, with **Approve**, **Deny** and **Terminal** (answer it there instead). The agent
waits up to a minute (`approval_wait`) for your answer here, then asks in the terminal as
usual. It doesn't wait at all when its terminal is the window in front (you're right there),
when the inbox isn't running, or once you answer in the terminal; and switching to its terminal
while it waits counts as answering there, so it stops waiting and asks there straight away. This also
works when the agent runs inside tmux: the inbox finds the Konsole window showing its tmux
session (and "Go to terminal" brings that window forward).

When the agent is already asking in its terminal (it stopped waiting, or its terminal was in
front) and it runs in tmux, the card still has Approve and Deny: they answer the prompt showing
in its tmux pane, as if you'd pressed the key there (Codex: y or Esc; Claude: Enter on its
highlighted "1. Yes", or Esc). The inbox checks the prompt is on screen first and that it's gone
afterwards; if not, it brings the terminal forward instead. An approval you give in the terminal
yourself shows as "Running what you approved" within a few seconds (the agent itself says
nothing more until that command finishes). Deny tells the agent
"Denied from the inbox." and it carries on. `approve_from_inbox: false` turns this off.

Questions work the same way: when Claude (AskUserQuestion) or Codex (request_user_input_async) asks
you something, a blue card shows each question with its options (pick one, or several where it
allows) and a box to type something else; **Send** hands your answers back, **Terminal**
answers it there instead. It waits up to two minutes (`question_wait`). Claude takes the answers
as the question's own answers; Codex gets them as "the user already answered this in their
inbox", and goes on from there. A Codex question you answer in the terminal instead shows as
"Waiting for you" until you do, and your answer then reads "Answered: …". The last question each agent asked is kept in
`~/.local/state/inbox-orb/samples/` in case answering one ever goes wrong.
`install_hooks.py` adds them (`install.sh` asks first):
- Claude Code, in `~/.claude/settings.json`: SessionStart, UserPromptSubmit, Notification,
  PermissionRequest, PreToolUse (only for AskUserQuestion), PostToolUse (in the background), Stop,
  SessionEnd
- Codex, in `~/.codex/hooks.json`: SessionStart, UserPromptSubmit, PermissionRequest,
  PreToolUse (only for its question tool), PostToolUse, Stop, SessionEnd (3 s, Codex's limit). **Codex asks you to trust new hooks: type `/hooks` in Codex
  and trust the inbox-orb ones.**

Each file is backed up next to itself (`.bak-<date>`) before it's changed, and your other
settings and hooks are left as they are. `install_hooks.py --remove` takes them out again.
Sessions already running pick the hooks up when they next start. A session disappears from
the inbox when it ends, when its process exits, or after 12 hours without news.

## Tidying up
Notifications go away by themselves when they no longer apply:
- when the app that sent one takes it back, or you dismiss it in Plasma (a popup that just
  times out stays in the inbox)
- when an app replaces one with a newer version (only the newest is kept)
- "Waiting for you" once that agent has moved on or ended; "Finished" once it's working again
- anything older than 24 hours (`note_hours`)

## Where the usage comes from
- **Claude:** Claude Code passes the plan's limits (5 hours and week, with their reset times) to
  its status line command. `install_hooks.py --statusline` (the installer asks) puts
  `claude-statusline-tap` in front of your status line: it saves those numbers for the inbox and
  runs your own status line command with the same input, so your status line looks the same.
  `install_hooks.py --remove` puts your status line back as it was. The numbers update whenever
  Claude Code redraws its status line.
- **Codex:** read from its session files in `~/.codex/sessions` (each token count records the
  limits), nothing to set up.

## Install
    /customizations/inbox-orb/install.sh

It checks for missing packages, starts the inbox at login and now, offers to add the agent hooks,
binds Meta+F8, takes Meta+F9 off KWin's "Present Windows (current desktop)" for the system orb
(Ctrl+F9 keeps it), and
adds the inbox to `backup-all`. If Plasma hasn't registered the shortcut yet it works after you
log out and back in.

## Files
- `inbox-orb.py`: the widget
- `store.py`: the notifications and agent sessions; no GTK
- `desktop.py`: listens for notifications; brings a terminal forward (through a one-off KWin script)
- `agent-event`: what the agent hooks run
- `claude-statusline-tap`: passes Claude's usage to the inbox on its way to your status line
- `usage.py`: reads Claude's and Codex's usage; no GTK
- `alerts.py`: the inbox's own alerts (disk, CPU temperature, WinBoat, usage); no GTK
- `install_hooks.py`: adds or removes those hooks (and, with `--statusline`, the tap)
- `shortcuts.py`: changes shortcuts in the running Plasma session
- shared with the other orbs, in /customizations/orbs/common: `layout.py`, `orb_link.py`, `theme.py`,
  `calendar_source.py` (for the meeting heads-ups)
- `start-inbox-orb.sh`, `toggle-inbox-orb.sh`, `backup-inbox-orb`: as for the other orbs
- `close-all-orbs.sh`: for Meta+Del; sends orb_link's close-all, which every orb listens for

Settings: `~/.config/inbox-orb/settings.json` (`hold_during_focus`, `ignore_apps` (app names
not to collect), `keep` (50 notifications), `note_hours`, `flash`, `stale_hours`; for the alerts
`alerts` (on/off), `disk_free_pct` (10), `cpu_hot_c` (90), `winboat_alerts`, `usage_warn_pct` ([20, 5]),
`health_hours` (6), `meeting_heads_up_min` (5); for approvals and questions `approve_from_inbox`,
`approval_wait` (60), `question_wait` (120)). Each agent can have its own values of these, and of `usage_warn_pct`,
`gemini_ask_commands` and `stale_hours`, under `agent_settings` (by agent id, e.g. `"codex:work"`); Orb-it sets them on each
agent's card, and a value an agent hasn't set falls back to the shared one.
