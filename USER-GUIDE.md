# Orb-it user guide

Updated 15 December 2026 · [Orb-it: Desktop Manager](https://github.com/m-zdero/Orb-it-Desktop-Manager), Hyprland edition (the `hyprland` branch)

## Getting started

Orb-it is the settings app for the orbs: five small round helpers that sit at the edges of your Hyprland desktop and take the place of a status bar, plus the dock (Launchpad) and the launcher bar (Mission Control). Everything lives in `/customizations`, and Orb-it is where you change it all.

### What's in the suite

| Part | What it is | Where you set it up |
| --- | --- | --- |
| Inbox orb | Notifications, alerts and your coding agents' requests | Inbox page |
| System orb | Rings for CPU, memory, disk and more; temperature; virtual machines | System page |
| Workspace orb | Previews of your workspaces and their windows | Workspace page |
| Time orb | Clock, weather, moon, calendar, media, battery and tray | Time page |
| Focus orb | A focus timer and a planner for the day | Focus page |
| Launchpad | The split dock at a screen edge, and the Lines icons | Launchpad page |
| Mission Control | The launcher bar that opens as an orb | Mission Control page |
| Trajectory | Where every orb, the dock and the launcher sit | Trajectory page |
| Universe-all | The style, sizes and behaviour shared by everything, and your Hyprland setup | Universe-all page |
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
| Inbox | Super+F8 | Notifications, alerts, and your agents' sessions and requests |
| System | Super+F9 | Usage rings, temperature, and virtual machines |
| Workspace | Super+F10 | Previews of each workspace |
| Time | Super+F11 | Clock, calendar, weather, moon, media, battery and tray |
| Focus | Super+F12 | The focus timer and the day's plan |
| Mission Control | Super | The launcher bar |
| Close all orbs | Super+Del | Closes every open orb |

Each orb's page in Orb-it shows whether it's running, lets you change its shortcut, and holds its own settings. The shortcuts are binds in Orb-it's own Hyprland file (see Hyprland), so a change works at once.

### Inbox

The Inbox collects your notifications. With no other notification service running (mako, dunst, your shell's own), it is the service: apps' notifications land in it instead of popping up.

- **Notifications:** how many to keep, when to tidy them away, a chime for each new one, and apps to ignore.
- **Alerts:** the Inbox's own warnings, such as low disk space, an overheating CPU, a virtual machine stopping, and a heads-up before meetings.
- **Agents:** link a coding agent to see its sessions, answer its permission requests and questions from the Inbox, and get plan usage alerts (see AI options and agents).

### System

The System orb shows rings for what you choose (up to six, outer to inner; drag to reorder). Its panel shows the temperature, with a coloured dot from blue when cool to red when hot, and how often it refreshes. With no rings chosen, the orb shows only the temperature dot.

- **Hot at:** the temperature that turns red; the Inbox warns after a minute there.
- **Virtual machines:** an optional column with each machine's state and use, for VMware, VirtualBox and virt-manager machines.

### Workspace

The Workspace orb previews each workspace from 1 to the highest one in use, plus an empty one after it to start something new. You set the preview width and whether app icons come from Lines; the page shows the workspaces in use now. With only one workspace, the orb hides itself.

### Time

- **Clock:** seconds, 24-hour time, and what shows on the orb (the time, or the weather filling it with the sky's colours).
- **Battery:** a moon beside the orb while charging or low, and the low level.
- **Sky report:** moon phase and weather (from Open-Meteo; only the place's coordinates are sent).
- **Media, Calendar and Tray:** play controls while something plays, today's events (from Thunderbird's calendars (online ones need Offline Support ticked in their Properties), or .ics ones: GNOME Calendar and Evolution), week numbers, app tray icons (pick any to hide, and add apps of your own that open with a click), and quick controls for volume, brightness (brightnessctl), Wi-Fi, Bluetooth and airplane mode. Their settings buttons open pavucontrol, nm-connection-editor, Blueman and nwg-displays.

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

The dock takes three spots in a row. It can sit at the top or bottom (left, centre or right) or in the middle of either side. Drag it, or click it and pick a place; the real dock moves with it, and any orbs in the way move to the spots it leaves. It shows dimmed on the map while it hides until the pointer reaches it, as hidden orbs do.

### Kept layouts and screens

- **Favourites:** save the current layout under a name to use again later. The built-in layout is called **Encompass (Default)**.
- **Screens:** choose **Same on every screen** or **Each screen separately**.
- **When screens change:** pick which kept layout each screen gets when that many screens are connected. The orbs switch to it on their own as screens come and go.

## Launchpad

Launchpad looks after your app icons and the dock. The dock is Orb-it's split dock. At rest it is just Launchpad's orb, the rocket; rest the pointer on it and it opens out into a pill, your pinned and open apps in two halves either side of the rocket. Move away and it folds back into the orb. If the dock hides, the orb sinks into the screen's edge, and rises out of it (then opens) when the pointer comes to that edge. Clicking the rocket opens the app grid (nwg-drawer, or Mission Control without it); drag an app's icon to move it, past the rocket too, and it keeps that place (right-click → Arrange the dock automatically undoes it); Super+Space opens the dock with the keyboard, where Shift and an arrow move an icon (it starts on the rocket: Enter for the app grid, arrows for your apps, Esc to leave). Where it sits is set on the Trajectory map. The line under the page title shows whether the dock is running and hiding, and where it is.

## Hyprspace

Hyprland's settings, your shortcuts and `hyprland.lua` itself, on one page. It needs Hyprland's Lua config (Hyprland 0.55 and newer).

The list on the left has a search box, the **Advanced** switch and the tabs. Without Advanced you see the everyday settings, and only the tiling layout you use shows its own. With it, you see all of them. Search finds any setting, everyday or not, and your shortcuts too, by what they do or their keys (Super+Q). Rest the pointer on a setting to see Hyprland's name for it.

- **Try:** a change shows on your desktop as you make it, and nothing is written yet. **Undo** takes back everything you haven't saved, and so does closing Orb-it.
- **Save** writes the changes to your config. The old file is copied to `~/.config/orbs/hypr-backups` first. If Hyprland doesn't accept the new one, your old file goes back and the page says why.
- **Where they go:** a setting your config already has is changed on its own line, also in a file that `hyprland.lua` loads. Any other goes in the Hyprspace block at the end of `hyprland.lua`, between two marker lines, with a heading for each tab and group. The block comes last, so it also decides for settings your config works out some other way, such as a colour from a theme file.
- **Colours:** click one to change it. **+** blends into another colour, and **×** takes the last one off.
- **hyprland.lua:** type in the file as you would in any editor (Ctrl+Z undoes). Values you change there show on the other tabs, and changes there show in the file. Save checks how it's written first, and goes to the line if something's wrong. If something else changed the file meanwhile, it asks before replacing it.
- **After an update:** settings that a newer Hyprland adds show under Advanced, in Hyprland's words, until Orb-it has a plain name for them.

### Each animation

On **Motion**: how windows open, close and move, how workspaces change, and how panels and menus come and go. Each has a switch, and **Change** has the rest. **Show them all** lists the smaller ones too, such as shadows and dimming.

- **Try:** each change shows on the desktop straight away. Undo takes it back, and Save keeps it.
- **As another, or its own way:** opening goes as Windows does until you change it, for example. If some below go their own way, a change above doesn't reach them, and the page says so: **Make them follow** puts them back in line.
- **How it moves:** choose one, or drag the two round handles in the picture to shape your own. The dot beside it moves the same way. A spring takes the time it needs, so it has no length to set.
- **Quicker** and **Slower** change the length of every animation at once.

### Each workspace

On **Workspaces**: settings that only some workspaces have, such as the screen it stays on, its name, its layout, its gaps, or being there even when it's empty. **Choose a workspace**, then add what it should have. **×** beside a setting makes it like everywhere else again.

- Besides one workspace, you can choose every workspace on a screen, or any with a single tiled window. Give the last one gaps of 0 for no gaps when there's only one window.
- Where two say something different, the lower one decides.

### Each device

On **Keyboard & mouse**: settings for one mouse, touchpad, keyboard, touchscreen or drawing tablet. Anything you don't add goes by the settings on the rest of the page. **Use it** turns a device off, but not the only keyboard or the only thing that moves the pointer.

Both count when you save. Those already in your config are listed and changed where they stand.

### Touchpad gestures

On **Keyboard & mouse**, under **What gestures do**: what a swipe or a pinch with three to five fingers does. It can change workspace, show the special workspace, move, resize or close a window, make it full screen, zoom, open an orb or Mission Control, or run a command. You can ask for a key to be held too.

- **Two the same:** a wide movement (sideways) and an exact one (left) with the same fingers can both be there: the exact one goes first. Two that are the same can't, and the page says which.
- **When it counts:** when you save.
- **Your own:** gestures already in your config are listed, and changed where they stand. One that runs Lua of yours keeps it.

### App rules

What an app's windows do: the workspace or screen they open on, floating, their size and place, how solid they are, keeping the screen awake and more.

- **Add a rule:** choose the app. Those with a window open now come first, because then Orb-it knows for sure what the app is called. Then add what it does.
- **Which rule decides:** every rule that fits an app counts. Where two say something different, the lower one decides. The arrow moves one of Orb-it's own rules up.
- **When it counts:** looks change straight away. Where and how a window opens counts from the next time it opens.
- **Rules already in your config** are listed too, and changed where they stand. What a rule holds that Orb-it doesn't show is kept. A rule your config works out by itself (in a loop, say) is only shown.

### Programs that start by themselves

On **Startup**: what your config starts when Hyprland does, each with a switch. Turning one off keeps its line in the config, marked `(off)`. **Add a program** picks an app, and **Add a command** takes anything you'd type in a terminal. If your session also starts what's in `~/.config/autostart`, those are listed too. Changes count from your next login.

### Variables for apps

On **Startup**: what Hyprland tells the apps it starts, such as which way Electron, Qt or GTK apps draw, or the pointer's size. **Add a variable** lists the ones apps often look for, or add your own. Apps started after you save get them; everything does after you log in again.

- **Background services get it too** also tells services such as the portal that shares your screen.
- **Keys and passwords:** Orb-it doesn't write them into files. A variable that looks like one is shown hidden and can't be changed here, only taken out; a new one is refused.
- What your session itself sets (such as `PATH`, `HOME` or `WAYLAND_DISPLAY`) can't be added, because changing it can stop apps from starting.

### App permissions

On **Startup**, under **Permissions**: **Apps need permission first** makes apps ask before they record the screen, read where the pointer is, take over the keyboard and mouse, or load plugins. Below it, choose which apps are always allowed, always asked or always refused. **Add an app** offers screen sharing and screenshots first, then any app, a program by its path, or a keyboard.

- These count after you log in again.
- An app that runs through something others share, such as Flatpak or Python, can't be allowed on its own, because that would allow them all.
- A rule that would leave no keyboard working isn't saved.

### Screens

The map shows where your screens stand. Drag one to where it stands beside the others. With the keyboard, Page Up and Page Down choose one and the arrows move it. The settings under the map are for the one chosen: resolution, refresh rate, scale, turning, mirroring, variable refresh, colours and HDR.

- **Saving:** these change when you press Save, not before. Press **Keep them** within 15 seconds, or the screens go back to how they were, in case the picture is gone. That works even if Orb-it stops meanwhile.
- **Scale:** the list has only the scales that fit your resolution. Hyprland changes any other to the nearest of these.
- **In your config:** a screen that has its own `hl.monitor` line is changed there. Any other gets a line in the Hyprspace block, under "Your screens". Outside screens go by make and model, so they keep their settings in another socket.
- **Another program:** if kanshi or a similar program sets your screens, it has the last word, and Orb-it says so.
- **From the Time orb:** Configure Display Settings, in the screen button's menu, opens this tab.

### Wallpaper, lock screen, sleep and night light

Hyprland leaves these to separate programs. Orb-it looks at which one does each job on your computer (it's running, your config starts it, or it's installed), says so on the card's first line, and changes that program's own settings.

| Job | Where | Orb-it can change |
|---|---|---|
| Wallpaper | Look | hyprpaper (0.8 and newer), awww, swww |
| Night light | Screens | hyprsunset |
| Lock screen | Startup | hyprlock |
| Sleep, and locking after a while | Startup | hypridle |

- **None yet:** the card has a button that adds Hyprland's own. It shows the command first, then runs it in a terminal, where you type your password.
- **Another program** (Noctalia, swaybg, swayidle, swaylock, gammastep and others) is named and left alone.
- **Try:** a wallpaper and the night light's colour show as you choose them. Undo puts them back. The lock screen and the timers change when you save, and **Lock now** shows the lock screen.
- **Save** keeps a copy of the program's file in `~/.config/orbs/hypr-backups` first, and changes only the lines it needs to. If nothing starts the program at login yet, Orb-it's own Hyprland file does from then on.
- **Wallpaper:** a picture, a slideshow from a folder (hyprpaper), or one colour. With several screens, turn off **Same on every screen** to give each its own.
- **Lock screen:** what's behind it, how blurred, the time and the date. **Your wallpaper** follows the wallpaper when you change it.
- **Night light:** by the sun, at set times, or always. Sunset and sunrise are worked out from the place in the Time orb's weather, or your time zone's main city.
- **Sleep:** on a laptop, dimming, locking, turning the screen off and sleeping each have their own time for plugged in, on battery, and battery low. Battery low starts where the Time orb's **Battery low** does. If the charger comes or goes after a time was already up, that time starts over, so unplugging it doesn't put it to sleep at once.
- **Power mode and brightness:** each of the three can also set these (for plugged in and on battery, turn on Advanced). Yours come back afterwards, unless you changed them yourself in the meantime.
- **A key to lock:** Shortcuts, Add shortcut, Lock the screen.

### Shortcuts

A tab of Hyprspace: every keyboard shortcut in Hyprland, Orb-it's own and your config's, grouped by what they're for. The first time, it asks to add one line at the top of `hyprland.lua`, which only lets Orb-it see what your config sets. Changes here are saved straight away.

What you change here is written into your Hyprland config, on the shortcut's own line. A new one goes beside your shortcuts like it (an app beside your other apps, a window shortcut beside the window ones), not at the end of the file. The first change after opening Orb-it keeps a copy of the file in `~/.config/orbs/hypr-backups`. Orb-it's own shortcuts are in `orbit.lua`, beside it.

- **Change one:** click its keys, hold the new ones for 3 seconds, and confirm. If something else has them, it says what, and switches that off if you go ahead. While you hold them, Hyprland's own shortcuts wait.
- **Undo a change** with ↺, until you close Orb-it.
- **Switch one off** with its switch. Its line stays, with `:set_enabled(false)` after it.
- **Remove one** with its ×: its line is taken out of your config. Until you close Orb-it, it waits under Removed, where Restore puts it back.
- **Add shortcut:** open an app, run a command, or do something with windows or workspaces, such as moving a window through the tiles or swapping it with its neighbour. It's a new line at the end of `hyprland.lua`. Actions and apps that already have a shortcut aren't offered: change theirs on the page. (Ones that use the mouse are, so you can add keys too.)
- Shortcuts that share keys are marked, since both run. Ones that use the mouse can be switched off here, but their buttons are changed in your config.
- **Minimize:** Super+N puts the window in use out of the way, and Super+Shift+N brings all of them back to the workspaces they were on. Clicking an app in the dock brings back just that window, and the Workspace orb shows minimized ones along the bottom of each preview. (If your config used those keys before, these start switched off.)
- If Hyprland doesn't accept a change, it's undone at once and the page says why.

## Lines icons

Lines is the suite's own icon set: simple line drawings in the style's colours.

- **Icons:** pick an app to change its icon. You can choose a Lines icon, let Lines choose, use the app's own icon, or pick a file.
- **Tracing with AI:** ask your agent to trace the app's own icon in the Lines style, or to draw one from a few words. You see the result before it's used, and can try again.
- **Look:** the icons take the style's colours and change with it; set how thick the lines are.
- **Apps left alone:** apps that keep their own icons, with **Draw these too** to give them Lines icons.
- **Upkeep:** draw icons for new apps as they're installed (checked every 6 hours too), use Lines as the icon theme, **Redraw now**, or **Install Lines**.

### The dock

- **Dock:** on or off. **Which dock:** Orb-it's split dock, or nwg-dock-hyprland (one row with the app grid at its end).
- **Icon size** and **Hide until the pointer reaches it**.
- **Pinned:** the apps pinned to the dock, each with **Unpin**. Right-click an app in the dock to pin it, unpin it, or move it to the other half.
- **Dock layout:** which half new apps go to (the shorter half, the left, the right, or a side chosen by the kind of app), **Keep the halves even**, and **Give an app a side** to keep one app in a half. The dock follows changes at once.
- **Keyboard:** the arrow keys move through the dock on every edge, the sides included.

## Mission Control

Mission Control is the launcher: one box where you type what you want, press Enter, and it does the first thing that fits. It's built on Ulauncher 5.

### Using the launcher

1. Press Super, or click its orb if it stays on screen. The shortcut is at the top of the Mission Control page, beside Open, Restart and Stop.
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

- **Theme:** **Orb-it (the orbs' style)** matches the orbs and keeps up with style changes while Keep apps in sync is on. If Keep apps in sync is off, the launcher keeps the colours it had when the theme was applied, until you choose Orb-it again or turn sync back on. Any other Ulauncher theme can be picked instead.
- **Opens on:** the screen your mouse is on, or your main screen.
- **Opens as an orb:** on, it grows from an orb into a pill; off, it opens straight away.
- **Orb always on screen:** on, the orb stays at its spot, the same size as the other orbs, and opens when clicked; off, it shows only when you press the shortcut. Like the other orbs, it's see-through until you point at it when Universe-all → Visibility → See-through until hovered is on.

### Upkeep

**Back up now** saves the launcher's files and settings to `/customizations/backups` (the latest 5 are kept), and **Restore…** puts a backup back. Open, Restart and Stop are at the top of the page.

## Universe-all

Universe-all holds the settings every orb shares; a change here applies to the whole suite. The style is saved in `~/.config/orbs/theme.json`.

### Style

- **Styles:** pick a saved style, or edit one: its colour swatches, its name and the font. **Reset to default** brings back the original look.
- **Light or dark:** light, dark, or follow the system (light while your appearance settings prefer light). Every style works in both.
- **Follow system theme:** takes the colours from your appearance settings (the accent colour GTK apps use) instead.
- **Keep apps in sync:** your apps follow the orbs: light or dark, and the nearest accent colour, for GTK apps (and Qt apps through qt6ct).

### Apps that follow the style

While Keep apps in sync is on, apps with a recipe take the style as well, such as terminals, editors, Obsidian, and the Mission Control launcher. Each app has a switch: off gives it its own colours back. Orb-it looks for newly installed apps every 30 minutes, or when you press **Look now**. **Style another app** asks your agent to write a recipe for an app, which Orb-it tests on copies of its files before you approve it.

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

### Keep apps in sync and the launcher

The launcher's Orb-it theme only keeps up with style changes while Keep apps in sync is on. With it off, the launcher keeps the colours it had when the theme was applied; choose Orb-it again in Mission Control → Look to refresh them.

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

### Hyprland

The Hyprland card looks after Orb-it's part of your Hyprland setup.

- **Your config:** Orb-it keeps one file of its own (`~/.config/hypr/orbit.lua`, or `orbit.conf` for a `hyprland.conf` setup) with the orbs' and Mission Control's shortcuts and what starts at login. **Add Orb-it** adds the one line that loads it to your config (a copy of your config is kept beside it first); **Write it again** rewrites the file from Orb-it's settings; **Take Orb-it out** removes the line and sets the file aside. Your own lines always go in your own config.
- **Other bars:** the orbs take the place of a bar, and Orb-it has none of its own. Other bars on screen (Waybar, Noctalia's…) each get a switch: off, Orb-it hides it at each login and the orbs take its place; on, the orbs sit below it.
- **Title bars on windows:** Hyprland's hyprbars plugin, with a close button, in the orbs' colours. **Install hyprbars** builds it for your Hyprland once.

### Pop-ups for levels

A small pill in the orbs' style shows the volume, the screen's and keyboard's brightness, the microphone being muted, and a player starting, pausing or skipping, then fades. It watches the levels themselves, so it works whatever keys or app changed them. **Where** puts it at the bottom, the top or the middle of the screen in use, **Stays for** sets how long, and **Show one** shows how it looks. A song that changes by itself only shows if you turn that on.

The Framework 16's keyboard module changes its light by itself (Fn+Space) without telling Linux. To show it, the card has **Allow** under **The keyboard's light**: after your password, one rule lets you (the person at the computer) ask the keyboard for its light on its settings connection, which can't see what you type. The rule is `/etc/udev/rules.d/70-orbit-keyboard-light.rules`; removing it takes this away again.

## Doctor

Doctor checks every part of the suite and fixes what it safely can. Open it whenever something seems off; a dot beside it in the side bar means it has already found something.

- **The summary** says "All good", or how many problems (red) and things to look at (amber) it found, and how many it can fix.
- **Run doctor** checks again; pressed when there's something to fix, it makes the fixes and lists them under **Last fixes**.
- **Restart all** restarts every orb.

| Card | What it checks |
| --- | --- |
| Orbs | Each orb is running (and its memory use), starts at login and has its shortcut (Orb-it's file is in your Hyprland config), and hasn't frozen or stalled; the same for Mission Control. An orb off the Trajectory map is fine not running |
| Shared | The shared orb code and theme, and the Close all orbs shortcut |
| Trajectory | The layout file, which orbs are placed, what's in the centre, kept layouts, and screens without a layout |
| Launchpad | The dock is running where the Trajectory map has it |
| Bars | Bars you chose to turn off are off, and whether the orbs sit over or below a bar you kept |
| Mission Control | Ulauncher, the launcher's commands, running, starting at login, shortcut, settings, where it opens, and its backup |
| Agents | Each linked agent's hooks and plan usage |
| History and backup | The backup command, the last full backup, the history, and the GitHub copy |

Doctor never deletes anything: a settings file it can't read is moved aside next to itself (with `.broken-` and the date added) so the defaults are used. Some fixes, such as starting the dock, restart the part they fix.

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
| `orbs status` | Is everything in order: running, starting at login, shortcuts, the dock, the launcher, backups, changes |
| `orbs doctor [--dry-run]` | Fixes what status finds that can be fixed safely (`--dry-run` only says what it would do) |
| `orbs start\|stop\|restart [ORB…]` | All orbs, or the ones named: inbox, system, workspace, time, focus |
| `orbs toggle ORB` | Opens or closes one orb, like its shortcut |
| `orbs shortcuts` | Each orb's shortcut, and anything else in Hyprland on the same keys |
| `orbs shortcut ORB KEYS [--override]` | Gives an orb (or `close`, for Close all orbs) a new shortcut, e.g. `orbs shortcut time Super+T` |
| `orbs vms` | Virtual machine software found, each machine, and what's in the System orb's panel |
| `orbs save [MESSAGE]` | Records the current state in the history |
| `orbs changes` | What changed since the last save |
| `orbs history [N]` | The last N saves (15 by default) |
| `orbs backup` | Saves, then makes a full backup |
| `orbs github [NAME]` | Copies the history to a private GitHub repository (Orb-it-Desktop-Manager-private unless you give a NAME) |
| `orbs push` | Copies the latest saves to GitHub now |
| `orbs update [--yes]` | Installs a new version from the public copy, keeping files you've changed (--yes: without asking) |

Mission Control also keeps its own backups, made and restored from its page.

## Installing and updating

### Installing

```bash
git clone -b hyprland https://github.com/m-zdero/Orb-it-Desktop-Manager
cd Orb-it-Desktop-Manager && ./install.sh
```

Run it from a Hyprland session. It makes `/customizations` (asking for the password once), then runs each part's own installer, which checks what it needs and offers to install it (pacman, paru or yay, or dnf). It asks before switching the icons to Lines, asks about each bar your setup already has, adds Orb-it's line to your Hyprland config (keeping a copy first) and offers the title bars, then starts the orbs, Mission Control and the dock and ends with `orbs doctor`. Options: `--yes` takes every suggested answer, `--keep-icons` keeps the current icons.

### How updates work

- The inbox checks the public repository's `hyprland` branch once a day; no GitHub account is needed.
- **Ask first:** an inbox alert says "Orb-it … is out", then **Update** on the Updates card (or `orbs update` in a terminal) installs it. **Update by itself:** it installs, then the inbox says "Updated to …".
- An update changes only Orb-it's own files in `/customizations`. Settings, Orb-it's state and backups are never touched.
- A file you changed stays as yours, and the new one goes beside it as `NAME.update-new`. Files a new version no longer has are moved to `~/.cache/orbit-update`, not deleted.
- The history is saved before and after, and only the orbs whose code changed restart.

## Troubleshooting

Start with Doctor: it finds most problems and fixes many of them. For anything else:

| What you see | What to try |
| --- | --- |
| An orb is missing | Check it's on the Trajectory map, then its page for a red "not running" dot; Run doctor starts it |
| An orb froze | The watchdog restarts it; the log of where it was stuck is in `~/.local/state/orbs/` |
| The launcher doesn't open | Doctor → Mission Control: is it running, and does it have a shortcut? Then Restart at the top of the Mission Control page |
| The launcher opens as an ordinary window, not at its spot | gtk-layer-shell is missing (Doctor says so); `sudo pacman -S gtk-layer-shell`, then Restart |
| A shortcut does nothing | Orb-it → Universe-all → Hyprland: is Orb-it's file in your config? **Add Orb-it**, or **Write it again**; `orbs shortcuts` shows anything else on those keys |
| Another bar is back over the orbs | Orb-it → Universe-all → Hyprland: turn it off there (it's hidden again at each login) |
| The dock isn't there | Launchpad → Dock: is it on, and on the Trajectory map? Run doctor starts it |
| An app ignores the style | Keep apps in sync must be on, and the app's switch on under Apps that follow the style; press Look now for a new app |
| An app shows its old icon | Launchpad → Upkeep → Redraw now |
| An orb won't open or restart | It's off the Trajectory map, so it isn't running: put it back on a spot and it starts |
| The Updates card says Couldn't check | GitHub couldn't be reached (offline?). Point at the status for the reason, then press Check now |

### Files worth knowing

| File or folder | What's in it |
| --- | --- |
| `/customizations` | Every part of the suite, with its history |
| `/customizations/backups` | Full and launcher backups |
| `~/.config/hypr/orbit.lua` (or `orbit.conf`) | Orb-it's part of your Hyprland config, written from its settings |
| `~/.config/orbs/hyprland.json`, `dock.json`, `dock-pinned.json`, `dock-rules.json` | Bars and title bars; the dock, its pinned apps and its layout |
| `~/.config/orbs/theme.json` | The style |
| `~/.config/orbs/placement.json` | The Trajectory layouts |
| `~/.config/mission-control/config.json` | Mission Control's settings |
| `~/.local/state/mission-control/place.log` | Where the launcher placed itself (positions only) |
| `~/.config/orbs/update.json` | The Updates setting: ask first, or update by itself |
