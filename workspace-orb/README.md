# Workspace orb

A circle at the top centre of the screen showing which Hyprland workspace you're on, as your
dot icons (1–9), each workspace in its own colour.

- **Click** the orb, or press **Super+F10** (`toggle-workspace-orb.sh`), to open previews of every
  workspace along the top of the screen. Click one to switch to it.
- While the previews are open: **←/→** choose, **Enter** switch, **1–9** jump, **Esc** close.
- **Scroll** on the orb to step through workspaces.
- Previews show each workspace's windows with their app icons, and minimised windows as a row of small icons.
- The workspaces shown are 1 to the highest one in use, plus an empty one after it to start something new.
  With only one, the orb stays out of sight.

## Files
- `workspace-orb.py`: the orb (GTK, layer shell, with the same look as the system orb). The workspaces and windows
  come from Hyprland's sockets (`orbs/common/orb_desktop.py`), read only; its event socket says when to look again.
- `start-workspace-orb.sh`: (re)starts it.
- `toggle-workspace-orb.sh`: open/close from a shortcut.
- `backup-workspace-orb`: snapshot into /customizations/backups (newest 5); `backup-all` includes it.

## Install
`bash install.sh` checks for missing packages and offers to install them, then starts the orb. Orb-it's Hyprland
file starts it at login and binds **Super+F10** (Orb-it → Universe-all → Hyprland; change the keys on Orb-it's Workspace page).

## Colours
1 blue · 2 green · 3 amber · 4 red · 5 violet · 6 teal · 7 orange · 8 lime · 9 pink
(edit `COLORS` at the top of `workspace-orb.py`). Past 9 workspaces, the orb shows the number.
