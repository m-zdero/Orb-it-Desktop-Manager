# Orb-it user guide

Updated 13 December 2026 · [Orb-it: Desktop Manager](https://github.com/m-zdero/Orb-it-Desktop-Manager)

## Getting started

Orb-it is the settings app for the orbs: five small round helpers that sit at the edges of your KDE Plasma desktop, plus the dock (Launchpad) and the launcher bar (Mission Control). Everything lives in `/customizations`, and Orb-it is where you change it all.

### What's in the suite

| Part | What it is | Where you set it up |
| --- | --- | --- |
| Inbox orb | Notifications, alerts and your coding agents' requests | Inbox page |
| System orb | Rings for CPU, memory, disk and more; temperature; virtual machines | System page |
| Workspace orb | Previews of your virtual desktops and their windows | Workspace page |
| Time orb | Clock, weather, moon, calendar, media, battery and tray | Time page |
| Focus orb | A focus timer and a planner for the day | Focus page |
| Launchpad | The split dock at a screen edge, and the Lines icons | Launchpad page |
| Mission Control | The launcher bar that opens as an orb | Mission Control page |
| Trajectory | Where every orb, the dock and the launcher sit | Trajectory page |
| Universe-all | The style, sizes and behaviour shared by everything | Universe-all page |
| Doctor | Checks everything and fixes what it can | Doctor page |

### Finding your way around Orb-it

The side bar lists the pages. Universe-all, Trajectory, Launchpad and Mission Control come first, then one page per orb, with Doctor at the bottom. A red dot beside an orb means it isn't running (an orb taken off the Trajectory map shows no dot); a dot beside Doctor means it found something to look at. Short messages appear at the bottom right after each change, and turn red when something couldn't be done.

### Using the keyboard

Everything in Orb-it works from the keyboard. Press F1 (or ? when you're not typing) to see these keys in Orb-it. Focus rings show while you use the keyboard and go away when you click.

| Keys | What they do |
| --- | --- |
| Tab / Shift+Tab | Next / previous control; the page scrolls to keep it in view |
| ↑ ↓ in the sidebar | Go from page to page (→ goes into the page) |
| Ctrl+Page Down / Ctrl+Page Up | Next / previous page (Ctrl+Tab and Ctrl+Shift+Tab too) |
| Alt+1 … Alt+0 | Universe-all … Doctor, in sidebar order |
| F6 | Between the sidebar and the page |
| Enter or Space | Press the button, flip the switch, open the list |
| Arrows on the Trajectory map | From spot to spot; Enter opens the spot's menu |
| Ctrl+arrows on the Trajectory map | Move the orb, or Launchpad, that way (onto a taken spot, the two swap) |
| Esc | Close the open menu or question, then Orb-it |
| F1 or ? | Show these keys |

### Installing updates

Orb-it checks for a new version once a day and, by default, asks first: an alert in the Inbox, then **Update** on the Updates card (Universe-all). It can update by itself instead. An update never touches your settings; see Installing and updating.

## The orbs

Each orb is a small circle at its spot on the screen. Click it, or press its shortcut, and it opens into a panel that grows toward the middle of the screen. Click it again, press the shortcut again, or click elsewhere to close it. Any orb can also stay out of sight until you need it (see Orbs on screen, under Universe-all).

| Orb | Shortcut | Opens to show |
| --- | --- | --- |
| Inbox | Meta+F8 | Notifications, alerts, and your agents' sessions and requests |
| System | Meta+F9 | Usage rings, temperature, and virtual machines |
| Workspace | Meta+F10 | Previews of each virtual desktop |
| Time | Meta+F11 | Clock, calendar, weather, moon, media, battery and tray |
| Focus | Meta+F12 | The focus timer and the day's plan |
| Mission Control | Meta | The launcher bar |
| Launchpad | Meta+Space | Shows the dock and puts the keyboard on its icons |
| Close all orbs | Meta+Del | Closes every open orb |

Each orb's page in Orb-it shows whether it's running, lets you change its shortcut, and holds its own settings.

### Inbox

The Inbox is your notification service: apps' notifications land in it instead of popping up.

- **Notifications:** how many to keep, when to tidy them away, a chime for each new one, and apps to ignore.
- **Alerts:** the Inbox's own warnings, such as low disk space, an overheating CPU, a virtual machine stopping, and a heads-up before meetings.
- **Agents:** link a coding agent to see its sessions, answer its permission requests and questions from the Inbox, and get plan usage alerts (see AI options and agents).

### System

The System orb shows rings for what you choose (up to six, outer to inner; drag to reorder). Its panel shows the temperature, with a coloured dot from blue when cool to red when hot, and how often it refreshes. With no rings chosen, the orb shows only the temperature dot.

- **Hot at:** the temperature that turns red; the Inbox warns after a minute there.
- **Virtual machines:** an optional column with each machine's state and use, for VMware, VirtualBox and virt-manager machines.

### Workspace

The Workspace orb previews each virtual desktop. You set the preview width, a strip of minimised windows, whether app icons come from Lines, and the number of workspaces. With only one workspace, the orb hides itself.

### Time

- **Clock:** seconds, 24-hour time, and what shows on the orb (the time, or the weather filling it with the sky's colours).
- **Battery:** a moon beside the orb while charging or low, and the low level.
- **Sky report:** moon phase and weather (from Open-Meteo; only the place's coordinates are sent).
- **Media, Calendar and Tray:** play controls while something plays, today's events (from Merkuro, and from Thunderbird: its online calendars need Offline Support ticked in their Properties), week numbers, app tray icons (pick any to hide, and add apps of your own that open with a click, in the order you like), and quick controls for volume, brightness, Wi-Fi, Bluetooth and airplane mode.

### Focus

The Focus orb runs a focus timer with short and long breaks. **Plan the day** fills the gaps between your calendar events with focus sessions, inside the workday hours you set. The orbs can stay quiet during a focus session (Universe-all → Behaviour).

## Trajectory

Trajectory decides where everything sits: each orb, the Launchpad dock and Mission Control's launcher, on every screen. Changes take effect as soon as you make them, and the orbs that moved restart on their own. The line under the page title shows how many of the seven are placed (the five orbs, Launchpad and Mission Control), the screens, and the layout in use.

### The layout map

The map is a picture of your screen with 17 spots:

| Where | Spots |
| --- | --- |
| Top edge | 5: left corner, left of centre, centre, right of centre, right corner |
| Bottom edge | 5, the same as the top |
| Left and right sides | 3 each, between the corners |
| Middle of the screen | 1: the centre spot |

- **Moving an orb:** drag it to another spot, or click a spot and pick what goes there. Dropping onto a taken spot swaps the two.
- **Removing an orb:** click its spot and choose **Remove orb**. An orb that isn't on the map doesn't run: it stops when you remove it and starts again when you put it back. Until then, its Open and Restart buttons say it's off the map. An orb switched off under Orbs on screen shows dimmed on the map.
- **Opening direction:** an orb's panel opens toward the middle of the screen. From the centre spot, a panel opens attached to the orb, or just below it if it's too tall.

### The centre spot and Mission Control

- Any orb or Mission Control can go in the centre. Mission Control is placed there to start with.
- Mission Control's spot is where the launcher bar opens: it appears as an orb there and grows into a pill toward the middle. Take it off the map and the launcher opens at the top middle of the screen, as it always used to.
- Launchpad can't go in the centre. Trying shows a red message and the centre spot flashes red; nothing changes.

### Launchpad on the map

The dock takes three spots in a row. It can sit at the top or bottom (left, centre or right) or in the middle of either side. Drag it, or click it and pick a place; the real dock moves with it, and any orbs in the way move to the spots it leaves. It shows dimmed on the map while it auto-hides (Launchpad → Always on screen off), as hidden orbs do.

### Kept layouts and screens

- **Favourites:** save the current layout under a name to use again later. The built-in layout is called **Encompass (Default)**.
- **Screens:** choose **Same on every screen** or **Each screen separately**.
- **When screens change:** pick which kept layout each screen gets when that many screens are connected. The orbs switch to it on their own as screens come and go.

## Launchpad

Launchpad looks after your app icons and the dock. The dock is Orb-it's own, with no Plasma panel or widget behind it. At rest it is just Launchpad's orb, the rocket; rest the pointer on it and it opens out into a pill, your pinned and open apps in two halves either side of the rocket. Move away and it folds back into the orb. If the dock hides, the orb sinks into the screen's edge, and rises out of it when the pointer comes to that edge. Clicking the rocket opens Mission Control (or nwg-drawer's app grid, if it's installed). Where it sits is set on the Trajectory map. The line under the page title shows whether the dock is running and hiding, where it is, and its shortcut, which shows the dock and puts the keyboard on its icons.

### Lines icons

Lines is the suite's own icon set: simple line drawings in the style's colours.

- **Icons:** pick an app to change its icon. You can choose a Lines icon, let Lines choose, use the app's own icon, or pick a file.
- **Tracing with AI:** ask your agent to trace the app's own icon in the Lines style, or to draw one from a few words. You see the result before it's used, and can try again.
- **Look:** the icons take the style's colours and change with it; set how thick the lines are.
- **Apps left alone:** apps that keep their own icons, with **Draw these too** to give them Lines icons.
- **Upkeep:** draw icons for new apps as they're installed (checked every 6 hours too), use Lines as the icon theme, **Redraw now**, or **Install Lines**.

### The dock

- **Which dock:** Orb-it's own, or the split dock in a Plasma panel (Fancy Tasks NG 2.3.0 with Orb-it's changes). If you set that one up before, it stays until you switch. Switching brings your pinned apps, hiding and shortcut across, then offers to take the old panel away, after a backup.
- **Show the dock** and **Icon size:** Orb-it's own dock on or off, now and at login, and how big its icons are.
- **Using it:** click an app to go to its window, or to start it. Middle-click opens a new window. Right-click lists its windows, and pins, unpins, moves or closes it. Drag an icon to move it, past the rocket too, or use Shift and an arrow with the keyboard on it; the order is kept. **Arrange the dock automatically**, in the right-click menu, forgets it.
- **Pinned:** the apps pinned to the dock, each with **Unpin**.
- **Always on screen:** on, the dock always shows. Off, it hides and appears when you point at its edge.
- **New apps go to:** the shorter half, the left, the right, or a side chosen by the kind of app. **Give an app a side** pins one app to a half.
- **Keep the halves even:** keeps the halves within one icon of each other by moving the newest app across.
- **Indicators** (the Plasma dock only): the marks under running apps: on or off, their style, and which side of the icon.
- **Keyboard:** the arrow keys move through the dock on every edge, the sides included.

### Dock upkeep (the Plasma dock only)

- **Reload the dock** restarts the panel.
- **Repair** puts the split dock's files back on Fancy Tasks NG and restarts the panel; your panels and pinned apps stay.
- **Back up now** and **Restore…** keep copies of the dock, or the dock and all your panels, in `/customizations/backups`.

## Mission Control

Mission Control is the launcher: one box where you type what you want, press Enter, and it does the first thing that fits. It's built on Ulauncher 5.

### Using the launcher

1. Press Meta, or click its orb if it stays on screen. The shortcut is at the top of the Mission Control page, beside Open, Restart and Stop.
2. The orb at Mission Control's spot, showing a knowledge deity's symbol, grows to the bar's height and then stretches into a pill that reads "Ask *deity*."
3. Type and press Enter. Press Esc, or click elsewhere, to close it; it shrinks back into the orb.

### Steps, in the order it tries them

| Step | Example |
| --- | --- |
| $ commands | "$ uname -a" runs in a terminal |
| Calculator | "24 \* 17=" works it out and copies the answer (Enter again copies it again) |
| Settings and your words | "bluetooth", "lock", "about my computer", and words of your own |
| Folders | "\~/Downloads", "documents", or a folder's name with a typo |
| Apps | an app by its name, typos allowed |
| Files by name | the file or folder whose name fits best |
| Text in files | a file with those words in it |
| Web | a link, or a web search |

Turn a step off to skip it, or drag it by its handle (⠿) to move it earlier or later (Ctrl+↑ and Ctrl+↓ from the keyboard). **Try a query** shows what it would do with some words, without opening or running anything.

### Your words and searching

- **Your own words:** a word or phrase that opens an app, a website or a folder, or runs a command.
- **Web search:** the search engine (Google, DuckDuckGo, Bing, Brave Search, Startpage, Ecosia, Kagi, or your own) and the browser it opens in.
- **Where it looks:** the folders searched for files.

### The search bar and its orb

- **Words in the bar:** a new knowledge deity each time (all of them in a random order before any repeats, never two from the same tradition in a row), always the same deity, or your own words.
- **Text size:** Normal, Large or Larger.
- **Icon in the orb:** none, a deity's symbol, letters, your own SVG, or one AI draws from your words or a picture.

### Look

- **Theme:** **Orb-it (the orbs' style)** matches the orbs and keeps up with style changes while Keep KDE in sync is on. If Keep KDE in sync is off, the launcher keeps the colours it had when the theme was applied, until you choose Orb-it again or turn sync back on. Any other Ulauncher theme can be picked instead.
- **Opens on:** the screen your mouse is on, or your main screen.
- **Opens as an orb:** on, it grows from an orb into a pill; off, it opens straight away.
- **Orb always on screen:** on, the orb stays at its spot, the same size as the other orbs, and opens when clicked; off, it shows only when you press the shortcut. Like the other orbs, it's see-through until you point at it when Universe-all → Visibility → See-through until hovered is on.

### Upkeep

**Back up now** saves the launcher's files and settings to `/customizations/backups` (the latest 5 are kept), and **Restore…** puts a backup back. Open, Restart and Stop are at the top of the page.

## K-space

KDE's own settings in one place: how it looks and moves, windows, rules for apps, workspaces, screens, keyboard and mouse, sleep, what starts by itself, and every KDE shortcut. You don't need KDE's System Settings open for any of them. Workspaces are what KDE calls virtual desktops.

The list on the left has a search box, the **Advanced** switch and the tabs. Without Advanced you see the everyday settings. With it, you see all of them. Search finds any setting, everyday or not, and every KDE shortcut too, by what it does or its keys. Rest the pointer on a setting to see where KDE keeps it.

- **Change:** nothing happens until you save. The page says how many changes are waiting, and **Undo** takes them back. So does closing Orb-it.
- **Save** writes them to KDE's own settings and asks KDE to use them. Some need you to log out and in, and say so. The old files are copied to `~/.config/orbs/kde-backups` first. If KDE doesn't take something, the page says what.
- Settings your computer has no use for, such as a touchpad's without a touchpad, aren't shown.

**Look**

- **Wallpaper:** a picture, a slideshow from a folder, or one colour. With several screens, turn off **Same on every screen** to give each its own.
- **Colours:** the colour scheme, and an accent from the scheme, from the wallpaper, or your own. **Take the orbs' style** is the same switch as Keep KDE in sync on Universe-all. While it's on, the orbs' style decides the colours.
- **Fonts:** one for each kind of text. Advanced has how letters are smoothed, which starts at your next login.

**Motion**

Which effects KDE uses when windows open, close, minimize and maximize and when the workspace changes. Advanced has how long some of them take, and how far windows grow and shrink. **Length** makes all of them quicker or slower.

**Each device**

On **Keyboard & mouse**: every mouse, touchpad, touchscreen and drawing tablet with its own settings. The other mouse and touchpad settings change all of them at once. **Use it** turns one off, but not the only thing that moves the pointer.

**Touchpad gestures**

On **Keyboard & mouse**, under **What gestures do**, if there's a touchpad. KDE's own gestures come first. They can't be changed, but you can add others: four fingers pinching, or five swiping, for example.

- Each does one thing with a window or a workspace, or opens an orb, Mission Control or any command that has a shortcut in KDE.
- They work once you save. A small KWin script (Orb-it's touchpad gestures) does them. It's removed from use when you take the last one out.

**App rules**

What an app's windows always do, or do when they open: stay on top, open on a certain workspace or screen, at a size and place, without a title bar, see-through and more.

- **Add a rule**, then click one of the app's windows, or choose the app from the list. **Add something it does…** adds a setting to the rule.
- **Always** keeps it that way, **When it opens** only starts it that way, and **As you last left it** remembers.
- The first rule that fits decides. ↑ moves one up. Its switch turns it off without removing it (Plasma 6.3 and newer).
- Your rules from KDE's settings are here too. What Orb-it has no control for is kept as it is.

**Screens**

- Drag a screen to where it stands beside the others. With the keyboard, Page Up and Page Down choose one and the arrows move it.
- The settings under the map are for the one chosen: resolution, refresh rate, scale, turning, mirroring, variable refresh, HDR and colour.
- After saving, press **Keep them** within 15 seconds. If you don't, the screens go back to how they were, in case the picture is gone. That works even if Orb-it stops meanwhile.
- **Night light**, and what happens when you push the pointer into a corner, are below.

**Startup** has the programs that start by themselves, the lock screen, and when the computer dims, sleeps and turns the screen off.

- **Programs:** **Add a program** picks an app, and **Add a command** takes anything you'd type in a terminal.
- **Variables for apps:** what your apps are told when they start, such as which way they draw. **Add a variable** lists the ones apps often look for. Orb-it keeps them in `~/.config/plasma-workspace/env/orbit-variables.sh`, and they count after you log in again. Orb-it doesn't write keys or passwords into files: one that looks like that is refused.
- **Sleep and power:** a laptop has three sets of times: plugged in, on battery, and battery low. Battery low starts where the Time orb's **Battery low** does, once you save a change in that card. The lock screen has one time for all three, because KDE has only one.
- **Power mode and brightness:** each of the three can also set these (for plugged in and on battery, turn on Advanced). KDE doesn't put yours back afterwards, so if you set one for battery low, set one for plugged in too.

### Shortcuts

Every shortcut KDE knows, grouped by app. Those with keys are listed, and search finds the rest, so you can give them some. Changes here are saved straight away.

- **Change one:** click its keys, hold the new ones for 3 seconds, and confirm. If something else has them, it says what.
- **Undo a change** with ↺, which goes back to KDE's own keys for it.
- **Take its keys away** with ×.

## Universe-all

Universe-all holds the settings every orb shares; a change here applies to the whole suite. The style is saved in `~/.config/orbs/theme.json`.

### Style

- **Styles:** pick a saved style, or edit one: its colour swatches, its name and the font. **Reset to default** brings back the original look.
- **Light or dark:** light, dark, or follow the system (light while your KDE colour scheme is light). Every style works in both.
- **Follow system theme:** takes the colours from your KDE colour scheme instead.
- **Keep KDE in sync:** your apps, panels and title bars take the orbs' style too, light or dark.

### Apps that follow the style

While Keep KDE in sync is on, apps with a recipe take the style as well, such as terminals, editors, Obsidian, and the Mission Control launcher. Each app has a switch: off gives it its own colours back. Orb-it looks for newly installed apps every 30 minutes, or when you press **Look now**. **Style another app** asks your agent to write a recipe for an app, which Orb-it tests on copies of its files before you approve it.

### Size, margins and visibility

- **Size and spacing:** orb size, distance from the screen edge, orb inset, gap between orbs, and moon size.
- **Screen margins:** per edge, whether maximised and tiled windows stop short of the orbs or reach behind them.
- **Visibility:** see-through until hovered, how solid a closed orb looks, whether open orbs stay open when you click elsewhere, and the edge around open orbs (accent, subtle or none).

### Orbs on screen

Universe-all → Visibility has a switch for each orb and for Mission Control. Changes take effect at once.

- **On:** the orb shows at its spot as usual.
- **Off:** the orb stays out of sight, and clicks at its spot go through to what's underneath. Its shortcut still opens it at its spot on the Trajectory map, and it goes again once closed.
- **When it needs you:** a hidden orb shows until the need has passed. The Inbox shows while an agent waits for approval, the System orb while the CPU is overheating, and the Focus orb when the timer is up.
- **Mission Control:** its switch is the same setting as Orb always on screen (Mission Control → Look).

Hidden orbs show dimmed on the Trajectory map.

### Keep KDE in sync and the launcher

The launcher's Orb-it theme only keeps up with style changes while Keep KDE in sync is on. With it off, the launcher keeps the colours it had when the theme was applied; choose Orb-it again in Mission Control → Look to refresh them.

### Behaviour

- **Pulse to get attention**, or a steady ring instead.
- **Chime** when something needs you, and **quiet during focus sessions**.
- **Restart an orb frozen for** a set time: the watchdog restarts an orb that stops responding and keeps a log of where it was stuck.

### Updates

The Updates card shows the version of Orb-it you have and whether it's up to date.

- **Version:** the version installed.
- **Status:** Up to date, a new version is out, or Couldn't check.
- **When there's a new version:** Ask first (the default) or Update by itself. Orb-it checks once a day.
- **Check now** asks GitHub straight away. **Update** appears when a new version is out, with what's new above it.

## Doctor

Doctor checks every part of the suite and fixes what it safely can. Open it whenever something seems off; a dot beside it in the side bar means it has already found something.

- **The summary** says "All good", or how many problems (red) and things to look at (amber) it found, and how many it can fix.
- **Run doctor** checks again; pressed when there's something to fix, it makes the fixes and lists them under **Last fixes**.
- **Restart all** restarts every orb.

| Card | What it checks |
| --- | --- |
| Orbs | Each orb is running (and its memory use), starts at login, has its shortcut, and hasn't frozen or stalled; the same for Launchpad and Mission Control (running, starts at login, shortcut). An orb off the Trajectory map is fine not running |
| Shared | The shared orb code and theme, and the Close all orbs shortcut |
| Trajectory | The layout file, which orbs are placed, what's in the centre, kept layouts, and screens without a layout |
| Launchpad | Orb-it's dock is running where the Trajectory map has it. With the Plasma dock: Fancy Tasks NG and the split dock's changes, the dock panel, and that the map matches where the panel is |
| Mission Control | Ulauncher, the launcher's commands, running, starting at login, shortcut, settings, where it opens, and its backup |
| Agents | Each linked agent's hooks and plan usage |
| History and backup | The backup command, the last full backup, the history, and the GitHub copy |

Doctor never deletes anything: a settings file it can't read is moved aside next to itself (with `.broken-` and the date added) so the defaults are used. Some fixes, such as repairing the dock, restart the part they fix.

## AI options and agents

The suite works with coding agents you already use, such as Claude Code, Codex, Gemini, OpenCode and Antigravity. Link one on the Inbox page under **Agents**.

### Signing in

You sign in with the agent's own login. Orb-it never stores a password or key: an API key, if you use one, goes straight to the agent's own sign-in. If the browser shows you a code instead, paste it in the box Orb-it shows.

### What agents can do here

| Where | What the agent does |
| --- | --- |
| Inbox | Shows its sessions; you approve, deny or answer its requests from the Inbox, with plan usage alerts |
| Launchpad | Traces an app's own icon in the Lines style, or draws one from your words |
| Mission Control | Draws the icon in the launcher's orb from your words or a picture |
| Universe-all | Writes a recipe so another app can follow the style |

For these drawing and writing jobs, agents run read-only: they can't run commands or change your files. Orb-it checks what comes back (an icon's shapes, a recipe tested on copies of your files) and shows it to you before anything is used.

### Hiding the AI options

Type **hideai** anywhere in Orb-it (not in a text box) to hide every AI option, along with the agents' checks in Doctor. Type **showai** to bring them back.

## History, backups and the orbs command

Every change to `/customizations` can be saved in its history (a git repository), copied to a private GitHub repository of your own (`orbs github` sets it up), and backed up in full to `/customizations/backups`. Universe-all → **History and backup** shows the last save, the GitHub copy and the last full backup, and how often a health check runs (it alerts you in the Inbox if something's wrong).

Before anything goes to GitHub, the files are scanned for secrets, and a push is blocked if any are found.

### The orbs command

The same tools are available in a terminal:

| Command | What it does |
| --- | --- |
| `orbs status` | Is everything in order: running, autostart, shortcuts, the dock, the launcher, backups, changes |
| `orbs doctor [--dry-run]` | Fixes what status finds that can be fixed safely (`--dry-run` only says what it would do) |
| `orbs start\|stop\|restart [ORB…]` | All orbs, or the ones named: inbox, system, workspace, time, focus |
| `orbs toggle ORB` | Opens or closes one orb, like its shortcut |
| `orbs shortcuts` | Each orb's shortcut, and anything else using the same keys |
| `orbs shortcut ORB KEYS [--override]` | Gives an orb (or `close`, for Close all orbs) a new shortcut, e.g. `orbs shortcut time Meta+T` |
| `orbs vms` | Virtual machine software found, each machine, and what's in the System orb's panel |
| `orbs save [MESSAGE]` | Records the current state in the history |
| `orbs changes` | What changed since the last save |
| `orbs history [N]` | The last N saves (15 by default) |
| `orbs backup` | Saves, then makes a full backup |
| `orbs github [NAME]` | Copies the history to a private GitHub repository (Orb-it-Desktop-Manager-private unless you give a NAME) |
| `orbs push` | Copies the latest saves to GitHub now |
| `orbs update [--yes]` | Installs a new version from the public copy, keeping files you've changed (--yes: without asking) |

Launchpad and Mission Control each also keep their own backups, made and restored from their pages.

## Installing and updating

### Installing

```bash
git clone https://github.com/m-zdero/Orb-it-Desktop-Manager
cd Orb-it-Desktop-Manager && ./install.sh
```

The installer needs KDE Plasma 6 on Wayland. It makes `/customizations` (asking for the password once), then runs each part's own installer, which checks what it needs and offers to install it with dnf. It asks before switching the icons to Lines and before setting up Launchpad, and ends with `orbs doctor`. Options: `--yes` takes every suggested answer, `--keep-icons` keeps the current icons, `--no-dock` skips Launchpad.

### How updates work

- The inbox checks the public repository once a day; no GitHub account is needed.
- **Ask first:** an inbox alert says "Orb-it … is out", then **Update** on the Updates card (or `orbs update` in a terminal) installs it. **Update by itself:** it installs, then the inbox says "Updated to …".
- An update changes only Orb-it's own files in `/customizations`. Settings, Orb-it's state and backups are never touched.
- A file you changed stays as yours, and the new one goes beside it as `NAME.update-new`. Files a new version no longer has are moved to `~/.cache/orbit-update`, not deleted.
- The history is saved before and after, and only the orbs whose code changed restart.
- An install from the first public copy (13 December 2026) has no updater yet: `git pull && ./install.sh` in the folder you installed from adds it.

## Troubleshooting

Start with Doctor: it finds most problems and fixes many of them. For anything else:

| What you see | What to try |
| --- | --- |
| An orb is missing | Check it's on the Trajectory map, then its page for a red "not running" dot; Run doctor starts it |
| An orb froze | The watchdog restarts it; the log of where it was stuck is in `~/.local/state/orbs/` |
| The launcher doesn't open | Doctor → Mission Control: is it running, and does it have a shortcut? Then Restart at the top of the Mission Control page |
| The launcher opens as an ordinary window, not at its spot | gtk-layer-shell is missing (Doctor says so); `sudo dnf install gtk-layer-shell`, then Restart |
| The dock's arrow keys go the wrong way on a side | Launchpad → Dock upkeep → Repair |
| The Trajectory map and the dock disagree | Doctor → Launchpad → Run doctor puts the dock on the map where the panel is |
| An app ignores the style | Keep KDE in sync must be on, and the app's switch on under Apps that follow the style; press Look now for a new app |
| An app shows its old icon | Launchpad → Upkeep → Redraw now |
| An orb won't open or restart | It's off the Trajectory map, so it isn't running: put it back on a spot and it starts |
| The Updates card says Couldn't check | GitHub couldn't be reached (offline?). Point at the status for the reason, then press Check now |

### Files worth knowing

| File or folder | What's in it |
| --- | --- |
| `/customizations` | Every part of the suite, with its history |
| `/customizations/backups` | Full, dock and launcher backups |
| `~/.config/orbs/theme.json` | The style |
| `~/.config/orbs/placement.json` | The Trajectory layouts |
| `~/.config/mission-control/config.json` | Mission Control's settings |
| `~/.local/state/mission-control/place.log` | Where the launcher placed itself (positions only) |
| `~/.config/orbs/update.json` | The Updates setting: ask first, or update by itself |
