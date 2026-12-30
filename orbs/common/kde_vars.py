"""Variables for the apps you start, for Orb-it's K-space page. KDE reads them from the scripts in
~/.config/plasma-workspace/env when you log in; Orb-it's are in its own one there, orbit-variables.sh. Those in other
scripts there are shown, and left as they are.

  VARS.read()               [{"id", "name", "value", "dbus", "place", "can_go", "hidden"}]
  VARS.save(want)           what didn't work, or None
  VARS.why_not(item, every) what's wrong with one, or None

Orb-it writes no keys or passwords into files: a variable that looks like one is shown hidden and can't be changed here."""
import glob
import os
import re
import shlex

import kde_space as K

DIR = os.path.join(K.CONF, "plasma-workspace", "env")
MINE = os.path.join(DIR, "orbit-variables.sh")
HEAD = "# Orb-it's variables for your apps (K-space, Startup). KDE reads them when you log in.\n"
LINE = re.compile(r"""^\s*export\s+([A-Za-z_][A-Za-z0-9_]*)=('(?:[^']|'\\'')*'|"(?:[^"\\$`]|\\.)*"|[^\s'"$`;|&<>()]*)\s*(?:#.*)?$""")
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSW|PASSPHRASE|API_?KEY|ACCESS_?KEY|PRIVATE|CREDENTIAL|AUTH|_KEY$|COOKIE|SESSION_?ID", re.I)
SECRET_VALUE = re.compile(r"^(sk-|ghp_|gho_|ghs_|github_pat_|glpat-|xox[abp]-|AKIA|AIza|hf_|eyJ)|^[A-Za-z0-9_\-+=]{40,}$")
SESSION = ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "HOME", "USER", "LOGNAME", "SHELL", "DISPLAY",
           "XDG_SESSION_ID", "XDG_SEAT", "XDG_VTNR", "PATH", "PWD")
SUGGEST = [("XCURSOR_SIZE", "24", "Pointer size, in older apps"), ("XCURSOR_THEME", "", "Pointer theme, in older apps"),
           ("ELECTRON_OZONE_PLATFORM_HINT", "auto", "Electron apps (VS Code, Discord…) draw for Wayland themselves"),
           ("QT_QPA_PLATFORM", "wayland;xcb", "Qt apps use Wayland, X11 if they can't"),
           ("QT_QPA_PLATFORMTHEME", "qt6ct", "How Qt apps look: qt6ct, kde or gtk3"), ("QT_AUTO_SCREEN_SCALE_FACTOR", "1", "Qt apps follow the screen's scale"),
           ("GDK_BACKEND", "wayland,x11", "GTK apps use Wayland, X11 if they can't"), ("GDK_SCALE", "2", "GTK apps on X11 drawn this many times bigger"),
           ("MOZ_ENABLE_WAYLAND", "1", "Firefox and Thunderbird use Wayland"), ("SDL_VIDEODRIVER", "wayland,x11", "Games made with SDL use Wayland"),
           ("_JAVA_AWT_WM_NONREPARENTING", "1", "Java apps aren't blank or grey")]


class Variables:
    SAID = "What your apps are told when they start, such as which way to draw. They count after you log in again."
    DBUS = False
    FIXED = "In another script there"

    def read(self):
        out = []
        for path in sorted(glob.glob(os.path.join(DIR, "*.sh")), key=lambda p: p != MINE):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
            except OSError:
                continue
            for n, l in enumerate(lines):
                m = LINE.match(l)
                if not m:
                    continue
                try:
                    value = shlex.split(m.group(2))[0] if m.group(2) else ""
                except ValueError:
                    continue
                hidden = secret(m.group(1), value)
                out.append({"id": f"{os.path.basename(path)}:{n}", "name": m.group(1), "value": "" if hidden else value, "dbus": False,
                            "place": "block" if path == MINE else "fixed", "can_go": path == MINE, "hidden": hidden,
                            "about": next((s[2] for s in SUGGEST if s[0] == m.group(1)), "")})
        return out

    def save(self, want, was):
        old = {i["id"]: i for i in was}
        try:
            with open(MINE, encoding="utf-8", errors="replace") as f:
                had = f.read().splitlines()
        except OSError:
            had = []
        lines = []
        for i in want:
            if i["place"] == "fixed":
                continue
            o = old.get(i["id"])
            if o is not None and o == i and i["id"].startswith("orbit-variables.sh:"):
                n = int(i["id"].split(":")[1])
                if n < len(had):
                    lines.append(had[n])                   # (as it was: a hidden one keeps its value)
                    continue
            if i.get("hidden"):
                continue
            about = next((s[2] for s in SUGGEST if s[0] == i["name"]), "")
            lines.append(f"export {i['name']}={shlex.quote(i['value'])}" + (f"  # {about}" if about else ""))
        try:
            if lines:
                os.makedirs(DIR, exist_ok=True)
                tmp = MINE + ".new"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(HEAD + "\n".join(lines) + "\n")
                os.chmod(tmp, 0o644)
                os.replace(tmp, MINE)
            elif os.path.exists(MINE):
                os.remove(MINE)
        except OSError as e:
            return f"the variables ({e.strerror})"
        return None

    def why_not(self, i, every):
        n, v = i["name"].strip(), i["value"]
        if i.get("hidden") or i["place"] == "fixed":
            return None
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n):
            return "A variable's name is letters, numbers and _, and doesn't start with a number"
        if n in SESSION:
            return f"{n} is set by your session: changing it can stop apps from starting" + (". Add folders to it in ~/.profile instead" if n == "PATH" else "")
        if secret(n, v):
            return "That looks like a key or a password. Orb-it doesn't write those into files: keep it in your keyring or a password manager"
        if "\n" in v or "\r" in v:
            return "The value has to be on one line"
        if sum(x["name"] == n for x in every) > 1:
            return f"{n} is here twice: the lower one decides, so take one out"
        return None

    def looks_secret(self, i):
        return not i.get("hidden") and secret(i["name"], i["value"])

    def suggestions(self, every):
        have = {i["name"] for i in every}
        return [[s[0], s[2], s[0]] for s in SUGGEST if s[0] not in have]


def secret(name, value):
    v = str(value or "")
    return bool(SECRET_NAME.search(name or "") and not v.startswith(("/", "~", "$")) or SECRET_VALUE.search(v))



VARS = Variables()
