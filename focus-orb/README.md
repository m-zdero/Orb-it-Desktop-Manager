# Focus orb

A circle in the bottom-right corner, the same size and style as the other orbs:
- the ring empties as the time runs down: pink for focus, teal for a short break, blue for a long one
- the middle shows the minutes left (the seconds in the last minute)
- a dashed grey ring means paused; a timer icon means ready; a cup means a break is next

When time is up the whole orb **pulses** to the phase colour and back once a second until you
click it, plays a chime (if that's on) and sends a notification with a button to start what
comes next. **Clicking the orb then, or Super+F12, starts what comes next straight away**: the
break after a focus session, the next focus session after a break. Right-click does the same
without opening the panel. The orb draws the pulse itself, so it works whatever your animation
settings are; set `"flash": false` in the settings file for a thick steady ring instead.

- **Click:** opens the timer. The orb stays in the corner and the panel grows up and to
  the left out of it: big ring, Start / Pause / Resume, skip, reset, the three session
  lengths (− and + on each), the Do Not Disturb, chime and calendar switches, today's count,
  and today's plan beside it.
- **Right-click:** starts, pauses or resumes without opening it.
- **Space** (while open): start / pause. **Esc, or clicking elsewhere:** closes it.
- **Super+F12** (`toggle-focus-orb.sh`): opens and closes it from the keyboard.
  `toggle-focus-orb.sh --start-pause` starts or pauses it; bind that to a key too if you like.

## Tall or wide
The panel opens tall. If the tall shape would come within 12 px of another orb (usually
the time orb when its media player or agenda is showing), it opens wide and short
instead, and it switches while open if another orb opens, closes or grows.

It knows where the other orbs are from `orb_link.py` version 2, which sends each orb's
position and size. The other orbs need that version too: `install.sh` offers to copy it
into their folders, or run `update-orb-link.sh` yourself. Until they have it, the timer
opens wide whenever the time orb is open.

## Following your calendar
With **Follow my calendar** on (the default), the timer reads today's events from your .ics calendars
(GNOME Calendar, Evolution or Thunderbird's; the same way the time orb's agenda does) and plans focus sessions and breaks in the free
time between 9:00 and 17:00. The plan is listed in the panel under **Today's plan**.

- **Blocks start by themselves** at these moments, if nothing is running: the work day
  begins, an event ends, a session ends (focus goes straight into its break and the break
  into the next focus session), or a skip runs out. The orb pulses (showing the minutes
  left) and you get a notification with a **Skip** button. Nothing starts by itself when the
  timer starts up or when you switch the plan on; press Start, or it picks up at the next
  of those moments.
  When a session has ended, the orb pulses until you click it, like any time's up. When the
  plan simply begins a block (work day starts, event ends, skip runs out) it pulses for 10
  seconds and then just shows the session running.
- **Sessions fit around events.** A focus session ends 5 minutes before your next event, even
  one you start yourself or one already running when an event is added. A gap too short for
  10 minutes of focus is left free. A break that runs up to a meeting ends quietly.
- **Only timed events block time.** All-day entries, events marked Free and cancelled ones
  don't.
- **Pause** works as always; nothing starts by itself while a session is paused.
- **Skip** (the button, or Skip on the next focus block in the plan, or in the notification):
  skipping a focus block means nothing starts by itself until that block and its break would
  have ended. The plan shows "Skipped until …" with **Undo**. Skipping a break starts the
  next focus session.
- If no calendar can be read, nothing starts by itself and the timer works as before.

The plan is worked out again from now whenever something changes, so a meeting that runs
over, a late start or an event you add just moves the rest of the day along. The calendar is
read again every minute. Turn the switch off to use the timer on its own.

Settings for this (in the settings file): `work_start` / `work_end` (`"09:00"`, `"17:00"`),
`buffer_min` (5), `min_focus` (10).

## The cycle
Focus 25 min, then a 5 min break; every 4th break is 15 min. Change the lengths with − and +
(focus and long break in 5 min steps, short break in 1 min steps); the number of sessions
before a long break is `long_every` in the settings file. Skip moves on without counting
the session. Reset starts over with a fresh focus session at the start of the cycle.

The timer runs on the clock, not on the program: it survives a restart, and if the
computer sleeps through the end of a session it shows time's up when you're back.

**Do Not Disturb while focusing** asks the notification service to hold notifications while a focus
session runs (the inbox's own service does; so do others that take the standard request) and lets them
through again when it ends, before the timer's own notification. Breaks never turn it on.

## Install
    /customizations/focus-orb/install.sh

It checks for missing packages and offers to install them, starts the orb at login and now,
binds Super+F12 if that shortcut is free,
and adds the timer to `backup-all`. The shortcut takes effect after you log out and back in.

## Files
- `focus-orb.py`: the widget
- `timer.py`: the timer itself (phases, counting, saving); no GTK
- `planner.py`: today's plan around those events; no GTK
- `start-focus-orb.sh`: starts or restarts it; it only ever stops the timer itself
- `toggle-focus-orb.sh`: for the keyboard shortcut
- shared with the other orbs, in /customizations/orbs/common: `layout.py` (tall or wide),
  `calendar_source.py` (today's events), `orb_link.py` (where the other orbs are), `theme.py`
- `backup-focus-orb`: snapshots this folder and your settings to `/customizations/backups`
  (keeps the newest 5). To restore, extract a snapshot and run its `restore.sh`.

Settings: `~/.config/focus-orb/settings.json` · timer state and today's count:
`~/.local/state/focus-orb/state.json`
