# Workspace orb

A circle at the top centre of the screen showing which virtual desktop you're on, as your
dot icons (1–9), each desktop in its own colour.

- **Click** the orb, or press **Meta+F10** (`toggle-workspace-orb.sh`), to open previews of every
  desktop along the top of the screen. Click one to switch to it.
- While the previews are open: **←/→** choose, **Enter** switch, **1–9** jump, **Esc** close.
- **Scroll** on the orb to step through desktops.
- Previews show each desktop's windows with their app icons, and minimised windows as a row of small icons.

## Files
- `workspace-orb.py`: the orb (GTK, layer shell, with the same look as the system orb).
- `kwin/`: a small KWin script that sends the window layout to the orb over D-Bus (read only).
  Without it the orb still works; the previews just show no windows.
- `start-workspace-orb.sh`: (re)starts it. Runs at login.
- `toggle-workspace-orb.sh`: open/close from a shortcut.
- `set_shortcuts.py`: changes shortcuts in the running session.
- `backup-workspace-orb`: snapshot into /customizations/backups (newest 5); `backup-all` includes it.

## Install
`bash install.sh` checks for missing packages and offers to install them. It also:
- installs the KWin helper;
- starts the orb at login and now;
- moves the system orb to **Meta+F9** and gives **Meta+F10** to the workspace previews.

If a shortcut doesn't take, set it in System Settings → Keyboard → Shortcuts:
- **Toggle Workspace Orb**: Meta+F10
- **Toggle System Orb**: Meta+F9

## Colours
1 blue · 2 green · 3 amber · 4 red · 5 violet · 6 teal · 7 orange · 8 lime · 9 pink
(edit `COLORS` at the top of `workspace-orb.py`). Past 9 desktops, the orb shows the number.
