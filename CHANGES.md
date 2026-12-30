# What's new in Orb-it (Hyprland edition)

## 2026-12-30 13:56
Shortcuts you add go in their section of hyprland.lua, not at the end.

## 2026-12-30 13:15
Hyprspace: one search box finds settings and shortcuts.

## 2026-12-30 11:42
The pop-up shows the keyboard's light too, on keyboards that change it by themselves.

## 2026-12-30 11:26
A pop-up in the orbs' style for volume, brightness, mute and music.

## 2026-12-30 11:13
Hyprspace: variables for your apps, and which apps may record the screen.

## 2026-12-30 10:59
Hyprspace: give one workspace, or one mouse, touchpad or keyboard, settings of its own.

## 2026-12-30 10:48
Hyprspace: no more empty choice in the list for two and three finger taps.

## 2026-12-30 10:40
Hyprspace: the animations list lines up, and each name says what it belongs to.

## 2026-12-30 10:38
Hyprspace: animation boxes and lists are all one size, and each says what it really does.

## 2026-12-30 10:33
Hyprspace: set each animation your way, and choose what touchpad gestures do.

## 2026-12-30 09:58
Hyprspace: rules for apps, and choose which programs start by themselves.

## 2026-12-30 09:18
Hyprspace: arrange your screens and set their resolution, scale, refresh rate, mirroring and HDR, with a 15-second safety check.

## 2026-12-30 08:47
Panels stay on their orbs whenever they fit, and Focus's switches always take the first click.

## 2026-12-30 07:42
sleep settings for low battery, following the Time orb's level. Plus power mode and brightness to hyprspace.

## 2026-12-30 00:01
fixed focus orb jumping

## 2026-12-29 23:45
added wallpaper, night light, lock screen, and sleep timer controls.

## 2026-12-29 23:23
updated hyprspace icon

## 2026-12-29 23:04
added desktop environment controls straight in orb-it

## 2026-12-29 17:53
Fixes: Give an app a side in Orb-it had no effect. Unpinning an app while it was open made it vanish from the dock. The dock kept its old colours after you changed style.

## 2026-12-29 17:27
improved calendar integration.

## 2026-12-29 17:17
fixed calendar to work with thunderbird

## 2026-12-28 12:02
added icon re-organizing for the dock

## 2026-12-28 11:03
improved mouse detection in windows apps

## 2026-12-28 10:45
fixed mouse icon getting stuck in windows apps

## 2026-12-28 09:53
fixed an issue where orb-it was not finding icons for newly installed programs

## 2026-12-28 08:56
fixed problem with apps losing newly created lines icons

## 2026-12-28 08:50
fixed issue with flatpack apps using the line icons

## 2026-12-28 08:37
added ability to minimize windows

## 2026-12-28 08:30
added more shortcut options

## 2026-12-28 08:20
updated shortcut creation

## 2026-12-28 08:11
fixed orb-it app to redraw when tiling manager changes it's size to prevent stretching

## 2026-12-27 23:52
fixed shortcut syncing

## 2026-12-27 23:37
added option to remove shortcuts

## 2026-12-27 23:32
added system-wide shortcut manager

## 2026-12-27 23:00
fixed timing for typing into mission control

## 2026-12-27 22:40
fix flowOS windows engine launcher

## 2026-12-27 22:32
fixed button stretching in orb-it

## 2026-12-27 22:28
added ability to re-organize apps in system tray

## 2026-12-27 22:25
Meta+Space defaults to the app launcher on the task bar

## 2026-12-27 22:18
fixed the dropdown for windows engine

## 2026-12-27 22:12
added support for flowOS windows engine in system tray

## 2026-12-27 21:27
fixed an issue with tray icons not having right click menues

## 2026-12-27 21:15
added ability to pin apps to system tray

## 2026-12-27 21:06
fixed app exlusion in system tray

## 2026-12-27 20:39
fixed location information for weather

## 2026-12-27 20:17
fixed github backup link when backing up multiple systems to the same github account.

## 2026-12-27 20:14
fixed keeping the dock sides even

## 2026-12-27 19:39
finnessed launchpad expand animation

## 2026-12-27 19:34
updated launchpad look and animation.

## 2026-12-27 18:43
added 'Super+Space' shortcut to focus on the dock.

## 2026-12-27 18:34
fixed size fluctiautions in system orb

## 2026-12-17 12:59
fixed apps opening in the wrong workspace

## 2026-12-17 12:34
fixed codex usage display

## 2026-12-15 22:38
fixed issue with incorrect command promts for system showing.

## 2026-12-15 22:34
fixed issue with mission control focus

## 2026-12-15 22:19
fixed inbox notifications not clearing properly

## 2026-12-15 22:13
fix orbit being removed from hyprland.lua

## 2026-12-15 22:09
troublshooting autostart on login

## 2026-12-15 22:02
fixed resolution issues.

## 2026-12-15 21:59
fixed launch on boot.

## 2026-12-15
The first Hyprland edition: Orb-it made for Hyprland only.
The orbs take the place of a bar. Bars your setup already has (Waybar, Noctalia's…) can be turned off as you install.
Orb-it keeps one file of its own in your Hyprland config: the shortcuts, and what starts at login.
Launchpad's dock is Orb-it's own split dock: your apps either side of the app grid.
Lines becomes the icon theme for GTK apps, and Qt apps that use qt6ct.
Mission Control's words open Hyprland's tools: the screenshot, clipboard history, sound, network, Bluetooth and display settings.
Packages are offered with pacman, paru or yay (or dnf).
Mission Control no longer flashes through the deity icons as it opens: a new deity comes once each time you open or close it.
Orb-it has no bar of its own any more: the orbs hold everything a bar would.
The Time orb keeps the tray's list of apps itself when no bar does, so tray icons show with no bar running.
The Time orb's Bluetooth button only shows when the computer has Bluetooth.
Orb-it's Hyprland tab is now one Hyprland card on the Universe-all page: your config, other bars and title bars.
The dock that hides until the pointer reaches it no longer slips away under the pointer: it asks Hyprland where the pointer is before hiding.
The Doctor page fits smaller screens: each orb's checks wrap onto a second line instead of running off the side.
Orb-it fits a smaller or tiled window: cards stay in one column until two really fit, page buttons go under the title, drop-down lists shorten, and anything still too wide scrolls sideways instead of being cut off.
Mission Control on Hyprland: the bar no longer closes by itself as it opens, and its log says why it opened or closed each time.
Mission Control's shortcut opens or closes it once per press: it no longer flickers open and shut. The Doctor no longer counts a bar you turned off as a problem.
Mission Control: no text cursor in the empty bar until you start typing; a new install gives the bar the orbs' style, dark or light as they are.
Launchpad's dock takes clicks: its apps and the app grid button open again, and they light up under the pointer.
Updates restart the dock when its files change (before, the dock kept running the old version until the next login).
Updates from the terminal reopen Orb-it when it's open, so its pages and the Doctor show the new version straight away.
On Hyprland an open orb (and Mission Control's bar) closes when you click off it, as it does on KDE, unless Popup persistence is on.
The Focus orb no longer opens with an empty plan column when nothing more is planned today: a line under Follow my calendar says so instead.
