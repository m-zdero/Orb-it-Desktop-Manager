# App recipes

Each file here tells Orb-it how to give one app the orbs' style, in steps it knows how to do and undo.
Orb-it looks for apps every 30 minutes (and when you press Look now in Universe-all); an app with a recipe
gets the style while **Keep KDE in sync** is on, and gets its own colours back when you switch it off.

These are the built-in recipes. To add one, or to change one, put a `.toml` file in
`~/.config/orbs/app-recipes/`: a recipe there with the same `id` replaces the built-in one.
Look at `ghostty.toml` (a theme file and one config line) or `zen.toml` (a step for each profile) to start.

## The parts of a recipe

```toml
id = "myapp"              # unique; the file name if left out
name = "My App"           # shown in Orb-it
when = "live"             # when the style shows: live, new (new windows), next (next start), restart
order = 60                # where it's listed (lower first)
about = ""                # optional: a sentence shown under its name in Orb-it
each = ""                 # optional, with [targets]: what one target is ("profile"), to count them in Orb-it

[detect]                  # the app is here if any of these is
commands = ["myapp"]      # a program on your PATH
flatpaks = ["org.example.MyApp"]
paths = ["{config}/myapp"]          # a file or folder (globs work)

[vars]                    # paths the steps use, as {name}; a list: the first that exists
conf = ["{config}/myapp/config", "{home}/.myapprc"]
# which install it is: { flatpak = "...", else = "..." }
```

Paths can use `{home}`, `{config}` (~/.config), `{data}` (~/.local/share), `{state}`, `{orbs}`
(~/.config/orbs/apps, for files of Orb-it's own that an app includes), any var above, and `{var:dir}` for a
var's folder.

### Steps

```toml
[[files]]                 # write a file from a template (removed again when switched off)
path = "{config}/myapp/themes/orbit.conf"
template = '''
background = {{bg}}
foreground = {{fg}}
'''
# or template_file = "myapp.tmpl" (beside the recipe)

[[lines]]                 # one line in a config file
file = "{conf}"
match = '^\s*theme\s*='   # lines it replaces (kept, and put back when switched off)
line = "theme = orbit"    # left out of match: it's added at the end (where = "start": at the top)
comment = "# Orb-it"      # optional: a line above it, taken out with it
only_if_exists = true     # optional: leave the file alone if it isn't there

[[jsonc]]                 # a top-level key in a JSON file that may have comments (comments are kept)
file = "{config}/myapp/settings.json"
key = "theme"
value = '"Orb-it"'        # JSON: a string needs its quotes

[[json]]                  # a key in a plain JSON file
file = "{home}/.myapp.json"
key = "theme"
value = "{{mode}}"        # a string
create = false            # leave it alone if the file isn't there (the app isn't set up yet)
append = false            # true: add value to the list in key instead

[[ini]]                   # one key in a group of an INI file (KDE's rc files): the rest stays as it is
file = "{config}/myapprc"
group = "General"         # [General]; added if it isn't there
key = "ColorTheme"
value = "Orb-it"          # put back as it was (or taken out) when switched off

[[reload]]                # after the style is set (and again after it's taken out)
process = "myapp"         # send a running app a signal
signal = "USR1"
# or run = ["myapp", "--reload"]

[[restore_run]]           # extra commands when it's switched off
run = ["myapp", "--reload"]
```

A step can say `when = "light"` or `when = "dark"` to happen only in that mode.

### Steps in several places

```toml
[targets]                 # repeat every step in each folder found, as {target}
profiles_ini = ["{config}/myapp"]    # Firefox-style profiles.ini: each profile
# or [targets.json_paths] files = [...], path = "vaults.*.path", require = ".myapp"
```

### Restarting

```toml
[restart]                 # only for apps that close cleanly when asked (they keep their work)
flatpaks = ["org.example.MyApp"]
processes = ["myapp"]     # the name its main process runs as
```

Apps with a `[restart]` table are offered a restart after a style change, when they're open and `when`
is `restart`.

### Apps that can't follow the style

```toml
id = "someapp"
name = "Some App"
cannot = "only offers its own themes"   # listed under "Can't follow it", with this reason
[detect]
commands = ["someapp"]
```

## Colours for templates

`{{name}}` gives a colour as `#rrggbb`; `{{name|rgb}}` as `r,g,b`; `{{name|nohash}}` without the `#`.
`{{light|A|B}}` is A in light mode and B in dark mode.

| name | what it is |
|---|---|
| `bg`, `fg` | background and text |
| `panel`, `sel`, `hover` | side panels, selected rows, rows under the mouse |
| `accent`, `on_accent`, `second` | the style's main accent, text on it, its second accent |
| `muted`, `subtle`, `border` | quiet text, quieter text, lines |
| `selection`, `line_hl` | selected text's background, the current line |
| `edge` | the edge the orbs' open panels have (accent, subtle or none), as `rgba(…)` |
| `red` `green` `yellow` `blue` `magenta` `cyan` `orange` `pink` | plain hues, readable on `bg` |
| `ansi0` … `ansi15` | the 16 terminal colours |
| `base00` … `base0F` (and `base0X-hex`) | the Base16 scheme, for Base16 templates |
| `mode` / `Mode` | `light` or `dark` / `Light` or `Dark` |

Every colour is worked out for the mode you're in, so a template works in light and dark.
