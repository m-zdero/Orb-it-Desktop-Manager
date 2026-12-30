# Orb-it: Desktop Manager (Hyprland edition)

Small round panels ("orbs") that sit at the edges of a Hyprland desktop, plus Orb-it, one settings app for all of them. The orbs take the place of a status bar.

This is the `hyprland` branch: Orb-it made for Hyprland, built on Hyprland's own sockets and binds.

- **Inbox orb:** your notifications, and your coding agents (Claude Code and Codex): what they're doing, and when one is waiting for you. Super+F8.
- **System orb:** rings for CPU, memory, GPU and disk, the temperature, and your virtual machines. Super+F9.
- **Workspace orb:** which workspace you're on, with previews of every workspace. Super+F10.
- **Time orb:** the clock, with a calendar, weather, the moon, what's playing and the tray. Super+F11.
- **Focus orb:** a focus timer with breaks. Super+F12.
- **Orb-it:** where the orbs go on each screen (the Trajectory map), their colours and rings, and the Doctor, which checks everything and fixes what it safely can.
- **Hyprspace:** a page in Orb-it for Hyprland itself: its settings, each animation, touchpad gestures, your shortcuts, rules for apps, what starts by itself, variables and permissions for apps, your screens, the wallpaper, lock screen, sleep timers and night light, and `hyprland.lua` to type in.
- **Mission Control:** one box for everything (apps, files, folders, settings, sums and `$` commands), built on Ulauncher. Super.
- **Launchpad:** a dock that rests as Launchpad's rocket orb and opens out when you point at it: your apps either side of the rocket (the rocket opens the app grid).
- **Lines:** a line icon theme that draws a matching icon for every app you install.

## What it needs

- Hyprland on Wayland: 0.55 or newer with a `hyprland.lua` config, or an older one with `hyprland.conf`. Made and tested on CachyOS (Arch); other Arch-based systems should work the same, and Fedora with the Hyprland COPR.
- Python 3 with GTK 3 (PyGObject), cairo and gtk-layer-shell. The installer checks for these and offers to install anything missing (pacman, paru or yay for the AUR, or dnf).
- For Mission Control: Ulauncher 5 (from the AUR). For the settings it opens: pavucontrol, nm-connection-editor, Blueman and nwg-displays, which the installer offers too.

## Install

From a Hyprland session:

```bash
git clone -b hyprland https://github.com/m-zdero/Orb-it-Desktop-Manager
cd Orb-it-Desktop-Manager && ./install.sh
```

Everything goes in `/customizations` (the installer asks for your password once to make that folder, which then belongs to you). Each part has its own installer, which the main one runs for you; it asks before changing anything that isn't its own, and keeps a copy of anything it replaces.

Orb-it adds one line to your Hyprland config that loads its own file (`~/.config/hypr/orbit.lua`, or `orbit.conf`): the orbs' shortcuts, and what starts at login. A copy of your config is kept beside it first. If your setup already has a bar (Waybar, Noctalia's…), the installer asks whether to turn it off; keep it and the orbs sit below it. Then open **Orb-it** from your app launcher. The [user guide](USER-GUIDE.md) walks through every page, orb and setting.

Options: `./install.sh --yes` takes the suggested answer to every question, and `--keep-icons` keeps your current icon theme.

## Update

Orb-it checks the `hyprland` branch for a new version once a day. By default it asks first: an alert in the inbox, then **Update** in Orb-it (Universe-all → Updates) or `orbs update` in a terminal. You can set it to update by itself instead.

An update replaces only files you haven't changed. If you changed a file that the update changes too, yours stays and the new one is put beside it as `NAME.update-new`. Your settings are never touched.

## Something not right?

Open Orb-it's Doctor, or run `orbs doctor` in a terminal. `orbs status` shows what's running, whether Orb-it's file is in your Hyprland config, and the shortcuts. Each folder has its own README with the details.

To take Orb-it out of your Hyprland config again: Orb-it → Universe-all → Hyprland → **Take Orb-it out** (its line comes back out of your config, and its file is set aside).

## Licence

Orb-it: Desktop Manager is free software under the GNU General Public License, version 3 or (at your option) any later version. See [LICENSE](LICENSE).

It includes work by others, under their own licences: the Lines icons are drawn from [Lucide](https://lucide.dev) shapes, ISC licence (`lines-icons/share/LICENSE-lucide`).
