# Orb-it

One window for all five orbs: shared settings (Universe-all), a page for each orb, and the Doctor.
Open it from the app launcher ("Orb-it") or with `/customizations/orb-it/start-orb-it.sh`.
It runs once: opening it again brings the open window forward. Esc or the × closes it; drag
the Orb-it name at the top left to move it.

## What it changes
Orb-it edits the orbs' own settings files, so nothing is kept twice:

| Page | File |
|---|---|
| Universe-all: Style, Size and spacing, watchdog limit | `~/.config/orbs/theme.json` |
| Universe-all: Behaviour, Health check; Inbox page | `~/.config/inbox-orb/settings.json` |
| Universe-all: Behaviour; Focus page | `~/.config/focus-orb/settings.json` |
| Time page | `~/.config/time-orb/settings.json` |
| System page | `~/.config/system-orb/settings.json` (Hot at also sets the inbox's CPU warning) |
| Workspace page | `~/.config/workspace-orb/settings.json` |

The orbs read their settings when they start, so a change is saved at once and applied by
restarting the orbs it affects, a moment after you stop changing things (a theme change
restarts all five). Orb-it's own look follows the theme the next time it opens.

History and backup, the Doctor, and the orb buttons (Open, Restart, Stop, Restart all) use the
`orbs` command. Run doctor applies the same fixes as `orbs doctor` and lists them under Last fixes
(`~/.local/state/orbs/orb-it-fixes.log`).

## Not built yet (faded)
Drawn but faded and not clickable until the orbs support them: New theme and Placement.

## Follow system theme
Universe-all's Style can follow your appearance settings (`orbs/common/system_colors.py`): the accent colour
GTK apps use (gsettings `accent-color`) is the orbs' main accent, with cards and background drawn from it, and
light or dark follows `color-scheme`. Turning it off brings back the style you had; picking a style stops
following. One orb watches your settings (`~/.config/dconf/user`) and restarts the orbs when they change.
For now Claude Code and Codex share one set of agent settings.
