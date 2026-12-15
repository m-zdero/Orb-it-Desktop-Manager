# Lines: line icon pack + auto-updater

Install:   ./install.sh          (or ./install.sh --no-apply to keep your current theme active)
           Lines becomes the icon theme for GTK apps (gsettings and settings.ini) and Qt apps that use qt6ct.
Remove:    ./uninstall.sh

What it does
- Builds the icon theme "Lines" in ~/.local/share/icons/Lines. It inherits from the theme you
  use now, so only app icons change. Folders, toolbar icons and dialog icons stay the same.
- A systemd user watcher (lines-icons.path) watches every applications folder
  (system, flatpak, snap, ~/.local, including WinBoat launchers). When a new app appears,
  it draws an icon for it. A timer also re-checks at login and every 6 h.
- How a glyph is picked for an app: your map, then the curated map, then a keyword
  match on the app's name, description and categories. If nothing matches, it draws a
  monogram of the app's initials in a rounded square.
- Launchers with an image-path icon or a shared system icon (like a terminal's
  "utilities-terminal") are re-pointed to a unique lines-* icon. The original value is
  saved in X-LineIcons-OriginalIcon, and `lines-icons-update --restore` puts it back.

Colours
- Orb-it (Launchpad → Look) colours the icons from its style: one colour per kind of app
  (from the launcher's categories), the style's accent, or plain. It writes ~/.config/lines-icons/colors.json
  and redraws; the colours follow every style change, light or dark. Without colors.json the
  icons use the colour in config.ini.

New apps
- A new app gets a pictogram from its name and its icon's name (accessories-calculator is a calculator,
  org.gnome.Todo a to-do list); apps that already have their icon keep it. map.tsv still wins.
- An app-launcher icon, "lines-app-launcher" (a ring with a grid of dots, like the dock's app grid button),
  is drawn in the same colours while Lines is your icon theme, for app grids and menus that use it.

Customise
- Orb-it's Launchpad page does all of this: every app and its icon (pick a pictogram, your own letters or an
  SVG of your own, or leave the app its own icon), the line width, apps left alone, redraw and restore.
- ~/.config/lines-icons/map.tsv   app -> Lucide icon name (https://lucide.dev/icons), "monogram" (its initials)
                                  or "monogram:ABC" (up to three letters of your own)
- ~/.config/lines-icons/config.ini  colour, stroke width, launchers to skip
Then run: lines-icons-update     (add --list to see every app and the glyph it got)

To keep a hand-drawn icon, delete the "lines-icons:auto" comment inside its SVG and it
won't be overwritten again.

Icons: Lucide (ISC licence, see share/LICENSE-lucide).
