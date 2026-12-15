# Orb-it on Hyprland (work in progress)

This branch (`hyprland`) is Orb-it for Hyprland 0.55 and later, which uses Lua for its config. It also works with the older `hyprland.conf`. The KDE Plasma version stays on `main`. Every Hyprland change in this branch only runs under Hyprland, so on KDE it behaves just like `main`.

## Installing (in a Hyprland session)

```bash
git clone -b hyprland https://github.com/m-zdero/Orb-it-Desktop-Manager
cd Orb-it-Desktop-Manager && ./install.sh
```

The installer copies everything into `/customizations`, the same as on KDE. It runs each part's installer and then `hyprland/install.sh`. That installer:

- checks for Waybar, nwg-dock-hyprland, brightnessctl and the other tools listed below, and offers to install them with dnf;
- adds one line to the end of your `hyprland.lua` (`require("orbit")`), or to your `hyprland.conf` (`source = …/orbit.conf`). Your config is copied first, as `hyprland.lua.before-orbit-DATE`;
- can build the title-bar plugin, hyprbars, if you ask it to.

## On Arch (CachyOS, EndeavourOS, plain Arch) without KDE

Nothing in this branch needs KDE. The installers use **pacman** when there's no dnf, and translate the package names (python-gobject, python-cairo, librsvg…). They skip anything only Plasma uses (qdbus, kwriteconfig6, kscreen-doctor, the KWin helper, Plasma's shortcut service). Ulauncher is in the AUR: the installer offers it through paru or yay when one is installed (CachyOS has paru).

Outside KDE, the buttons that used to open Plasma's apps open the ones that do the same job, whichever is installed:

- **Terminal:** kitty, foot, Alacritty, Ghostty, WezTerm or xterm.
- **System monitor:** Mission Center, Resources or GNOME System Monitor, else btop or htop in a terminal.
- **Settings pages:**
  - sound: pavucontrol;
  - network: nm-connection-editor;
  - Bluetooth: blueman;
  - displays: nwg-displays.
- **Icon theme (Lines):** gsettings and GTK's `settings.ini`, plus qt6ct and qt5ct if you use them.
- **Your own Waybar:** the Time orb's installer leaves a `~/.config/waybar/scripts` folder of yours alone.

To get everything at once on Arch:

```bash
sudo pacman -S --needed git python-gobject python-cairo python-dateutil gtk3 gtk-layer-shell librsvg waybar nwg-dock-hyprland nwg-drawer brightnessctl grim slurp wl-clipboard cliphist libnotify pavucontrol networkmanager bluez-utils wireplumber
paru -S ulauncher
```

## What's where

| Part | On KDE | On Hyprland |
| --- | --- | --- |
| Shortcuts (Super+F8 to F12, Super+Del, Mission Control on Super) | kglobalaccel | binds in `~/.config/hypr/orbit.lua`, which Orb-it writes |
| Starting at login | `~/.config/autostart` | `hl.on("hyprland.start", …)` in the same file |
| Workspaces orb | KWin script + VirtualDesktopManager | Hyprland's sockets (`orbs/common/orb_desktop.py`) |
| Bringing an agent's window forward (Inbox, System) | one-off KWin script | `hl.dsp.focus({ window = … })` |
| Which screen the pointer is on | KWin script | `hyprctl cursorpos` + monitors |
| Screen names | kscreen-doctor | `hyprctl monitors` |
| Launchpad (dock) | Fancy Tasks NG panel | nwg-dock-hyprland, placed where the Trajectory map puts the dock |
| Status bar | Plasma panel | Waybar (`hyprland/waybar`), pills that line up with the orbs |
| Another bar already there (Noctalia, Waybar…) | n/a | found through Hyprland's layers; the installer, Orb-it (once) and the Doctor offer to turn it off while Orb-it's bar is on (`noctalia msg bar-hide`, or stopping that Waybar), hidden again at each login, its own settings untouched; kept, the orbs sit below it |
| Title bars | KWin decorations | the hyprbars plugin, in Orb-it's colours |
| Brightness slider (Time orb) | PowerDevil | brightnessctl |
| Mission Control words (log out, lock, screenshot, clipboard, apps) | Plasma | `hyprland/session.sh` |
| Tray icons in the Time orb | plasmashell's StatusNotifierWatcher | Waybar's tray, which provides the same watcher |

Orb-it gets a **Hyprland** page with:

- your config (add Orb-it to it, or take it out again);
- the shortcuts, and anything else in Hyprland that uses the same keys;
- the status bar;
- the title bars.

Launchpad's dock section shows the nwg-dock settings and the apps you've pinned.

## Dispatching

Hyprland 0.55 and later with a Lua config only takes Lua expressions: `hyprctl dispatch 'hl.dsp.focus({ workspace = "3" })'`. Older versions, and a `hyprland.conf`, take the old form: `hyprctl dispatch workspace 3`. `orb_desktop.Hypr.dispatch(lua, old)` tries the form that worked last time, and falls back to the other.

## Not done yet

- **Display modes in the Time orb** (laptop only, mirror, extend). These still use kscreen-doctor. On Hyprland they need `hyprctl eval 'hl.monitor({...})'` (Lua) or `hyprctl keyword monitor` (conf).
- **Launchpad's own shortcut**, which shows the dock and puts the keyboard on it. It's still Plasma-only, and the strip shows "None".
- **Lines icons as the icon theme**. The install sets KDE's `kdeglobals`. On Hyprland, GTK apps need `gsettings set org.gnome.desktop.interface icon-theme Lines`, and Qt apps need qt6ct.
- **Colour sync with apps**: the KDE colour scheme push (`kde_push.py`) does nothing here.
- **Needs checking on a real Hyprland**:
  - the Lua window selector `hl.dsp.focus({ window = "address:0x…" })`;
  - the `hl.plugin.hyprbars.add_button` table fields;
  - the Super-alone release bind.

## Testing

This was tested against a stand-in for Hyprland's two sockets (`j/workspaces`, `j/clients`, `j/monitors`, `j/binds`, `dispatch`, events), in both the Lua and the old dispatch styles. The orbs and Orb-it ran on a headless wlroots compositor. The generated `orbit.lua` was run against a stand-in `hl` table in Lua 5.4.

Real Hyprland testing is the next step. Use a VM with virtio-gpu 3D acceleration (virgl), or a spare machine.
