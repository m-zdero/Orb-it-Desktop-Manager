# orbs

One command for the five desktop orbs (inbox, system, workspace, time, focus), and a history
of everything in `/customizations`.

## Looking after the orbs
- `orbs status`: for each orb, whether it's running (exactly once), starts at login, and has its
  shortcut (Meta+F8 inbox, F9 system, F10 workspace, F11 time, F12 focus, Meta+Del close all);
  the Claude Code and Codex hooks; the `backup-all` command and when it last ran; unsaved changes.
- Each orb has a watchdog (`common/orb_watchdog.py`): if its main loop stops responding for a
  minute (it won't open, its shortcut does nothing), it writes where it was stuck to
  `~/.local/state/orbs/<orb>-frozen.log` and restarts itself. `orbs status` shows when that
  last happened (for a week), and the inbox's health check mentions it.
- `orbs doctor`: fixes what `status` found that's safe to fix by itself (starts an orb that isn't
  running, rewrites a missing autostart entry, points a launcher or `backup-all` at the right
  file, puts a shortcut back on the right launcher) and says what it did. `--dry-run` only says.
- `orbs start | stop | restart [ORB...]`: all of them, or just the ones named.
- `orbs toggle ORB`: open/close one, like its shortcut.

## Shared code and the look
`common/` holds what every orb uses: `orb_link.py` (the orbs telling each other where they are),
`layout.py` (tall or wide), `theme.py` (colours, sizes, font) and `calendar_source.py` (today's
events from Merkuro and Thunderbird, for the focus orb's plan and the inbox's heads-ups). To change the look of all of
them at once, put the changes in `~/.config/orbs/theme.json`, then `orbs restart`:

    {"colors": {"blue": "#5aa0ff", "heading": "#9fd0ff"}, "margin": 12}

Colour names: background, card, card_hover, text, heading, blue, teal, green, amber, pink, red,
orange, purple, lime, rose, slider, grey. Sizes: orb, margin, gap, moon, moon_gap. Also "font".
Anything left out keeps its default; delete the file to go back to the default look.
Each orb's backup carries a copy of `common/`, so an orb restores on its own too.

## History
`/customizations` is a git repository. Backups (`backups/`), `.bak` copies, caches and archives
stay out of it. Once `orbs github` is set up, a private copy is kept on GitHub (see below).
- `orbs save "what you changed"`: record the current state.
- `orbs changes`: what changed since the last save.
- `orbs history`: the last saves. `git -C /customizations show <id>` shows one in full;
  `git -C /customizations checkout <id> -- path/to/file` brings a file back as it was then.
- `backup-all` and `orbs backup` save the history first, so every backup has a matching point.

### GitHub copy
- `orbs github [NAME]` (once): signs in with GitHub's `gh` command if needed, checks every save
  for passwords, keys and tokens, makes a **private** repository (default name `customizations`)
  and copies the history there.
- After that, `orbs save`, `orbs backup` and `backup-all` copy each new save too. `orbs push` does it
  by hand. Pushing never asks for a password, so a backup can't hang on it; if GitHub can't be
  reached, the next save copies everything that's waiting.
- Every save is checked again before it's copied. If one has a key or token in it, nothing is
  copied and you're shown which file. If you've already taken it out again, `orbs push --combine`
  folds the saves that aren't on GitHub yet into one, so it never leaves this computer.
- `orbs status` shows whether the copy is up to date; the inbox warns if it's been failing for a week.
- To get everything back on another computer: `gh repo clone customizations /customizations`
  (the history's `backups/` folder isn't in it; the bundles in `/customizations/backups` are separate).

## Install
    /customizations/orbs/install.sh

## Files
- `orbs`: the command (linked as `~/.local/bin/orbs`)
- `install.sh`: links it, sets up the history (asks first), adds it to `backup-all`
- `backup-orbs`: snapshot into /customizations/backups (newest 5); `backup-all` includes it
- `gitignore`: what the history leaves out (copied to /customizations/.gitignore)
- `common/`: the code the orbs share (see above)
