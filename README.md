# Orb-it: Desktop Manager

> **Hyprland edition (work in progress):** this is the `hyprland` branch. It runs on KDE Plasma just like `main`, and under Hyprland 0.55+ it uses Hyprland's own sockets, binds, Waybar, nwg-dock-hyprland and hyprbars. See [PORTING-HYPRLAND.md](PORTING-HYPRLAND.md) for what's done and what isn't yet.

Small round panels ("orbs") that sit at the edges of a KDE Plasma desktop, plus Orb-it, one settings app for all of them.

- **Inbox orb:** your notifications, and your coding agents (Claude Code and Codex): what they're doing, and when one is waiting for you. Meta+F8.
- **System orb:** rings for CPU, memory, GPU and disk, the temperature, and your virtual machines. Meta+F9.
- **Workspace orb:** which virtual desktop you're on, with previews of every desktop. Meta+F10.
- **Time orb:** the clock, with a calendar, weather, the moon and what's playing. Meta+F11.
- **Focus orb:** a focus timer with breaks. Meta+F12.
- **Orb-it:** where the orbs go on each screen (the Trajectory map), their colours, rings and shortcuts, and the Doctor, which checks everything and fixes what it safely can.
- **Mission Control:** one box for everything (apps, files, folders, settings, sums and `$` commands), built on Ulauncher.
- **Launchpad:** a dock split around an app grid, built on Fancy Tasks NG.
- **Lines:** a line icon theme that draws a matching icon for every app you install.

## What it needs

- KDE Plasma 6 on Wayland. Made and tested on Fedora (Nobara); other distributions with Plasma 6 should work if you install the packages yourself.
- Python 3 with GTK 3 (PyGObject), cairo and gtk-layer-shell. The installer checks for these and offers to install anything missing with dnf.
- For Mission Control: Ulauncher 5. For Launchpad: the Fancy Tasks NG 2.3.0 widget (Get New Widgets in Plasma).

## Install

```bash
git clone https://github.com/m-zdero/Orb-it-Desktop-Manager
cd Orb-it-Desktop-Manager && ./install.sh
```

Everything goes in `/customizations` (the installer asks for your password once to make that folder, which then belongs to you). Each part has its own installer, which the main one runs for you; it asks before changing anything that isn't its own, and keeps a copy of anything it replaces. Then open **Orb-it** from your app launcher. The [user guide](USER-GUIDE.md) walks through every page, orb and setting.

Options: `./install.sh --yes` takes the suggested answer to every question, `--keep-icons` keeps your current icon theme, and `--no-dock` skips Launchpad.

## Update

Orb-it checks for a new version once a day. By default it asks first: an alert in the inbox, then **Update** in Orb-it (Universe-all → Updates) or `orbs update` in a terminal. You can set it to update by itself instead.

An update replaces only files you haven't changed. If you changed a file that the update changes too, yours stays and the new one is put beside it as `NAME.update-new`. Your settings are never touched.

## Something not right?

Open Orb-it's Doctor, or run `orbs doctor` in a terminal. `orbs status` shows what's running, what starts at login, and the shortcuts. Each folder has its own README with the details.

## Licence

Orb-it: Desktop Manager is free software under the GNU General Public License, version 3 or (at your option) any later version. See [LICENSE](LICENSE).

It includes work by others, under their own licences:

- the dock files in `fancytasksng-custom-backup` are changed copies of [Fancy Tasks NG](https://github.com/DayDve/FancyTasksNG), GPL-2.0-or-later, by its authors as credited in each file;
- the Lines icons are drawn from [Lucide](https://lucide.dev) shapes, ISC licence (`lines-icons/share/LICENSE-lucide`).
