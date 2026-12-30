"""Variables Hyprland gives the apps it starts, and which apps may record the screen and the like, for Orb-it's Hyprspace
page. Lines in your Hyprland config: hl.env and hl.permission. hypr_space finds the files, checks the result and writes it.

  VARS.read(texts)    [{"id", "name", "value", "dbus", "place", "can_go", "hidden"}]
  PERMS.read(texts)   [{"id", "app", "what", "mode", "place", "can_go"}]
  each .write(texts, want, was), .why_not(item, every): what's wrong with one, or None

Orb-it writes no keys or passwords into files: a variable that looks like one is shown hidden and can't be changed here."""
import glob
import hashlib
import os
import re
import shutil

import hypr_apps as A
import hypr_lines as HL

VAR_LINE = re.compile(r'^(-- \(off\) )?hl\.env\("(?:\\.|[^"\\])*", "(?:\\.|[^"\\])*"(?:, true)?\)\s*(--.*)?$')
PERM_LINE = re.compile(r'^hl\.permission\("(?:\\.|[^"\\])*", "[a-z-]+", "[a-z]+"\)\s*(--.*)?$')
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSW|PASSPHRASE|API_?KEY|ACCESS_?KEY|PRIVATE|CREDENTIAL|AUTH|_KEY$|COOKIE|SESSION_?ID", re.I)
SECRET_VALUE = re.compile(r"^(sk-|ghp_|gho_|ghs_|github_pat_|glpat-|xox[abp]-|AKIA|AIza|hf_|eyJ)|^[A-Za-z0-9_\-+=]{40,}$")
SESSION = ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "HOME", "USER", "LOGNAME", "SHELL", "DISPLAY",
           "XDG_SESSION_ID", "XDG_SEAT", "XDG_VTNR", "PATH", "PWD")
SUGGEST = [("XCURSOR_SIZE", "24", "Pointer size, in older apps"), ("XCURSOR_THEME", "", "Pointer theme, in older apps"),
           ("HYPRCURSOR_SIZE", "24", "Pointer size, in Hyprland's own pointers"), ("HYPRCURSOR_THEME", "", "Pointer theme, in Hyprland's own pointers"),
           ("ELECTRON_OZONE_PLATFORM_HINT", "auto", "Electron apps (VS Code, Discord…) draw for Wayland themselves"),
           ("QT_QPA_PLATFORM", "wayland;xcb", "Qt apps use Wayland, X11 if they can't"),
           ("QT_QPA_PLATFORMTHEME", "qt6ct", "How Qt apps look: qt6ct, kde or gtk3"), ("QT_AUTO_SCREEN_SCALE_FACTOR", "1", "Qt apps follow the screen's scale"),
           ("GDK_BACKEND", "wayland,x11", "GTK apps use Wayland, X11 if they can't"), ("GDK_SCALE", "2", "GTK apps on X11 drawn this many times bigger"),
           ("MOZ_ENABLE_WAYLAND", "1", "Firefox and Thunderbird use Wayland"), ("SDL_VIDEODRIVER", "wayland,x11", "Games made with SDL use Wayland"),
           ("_JAVA_AWT_WM_NONREPARENTING", "1", "Java apps aren't blank or grey"), ("XDG_CURRENT_DESKTOP", "Hyprland", "The desktop's name, for apps that ask")]
WHAT = [["Record or capture the screen", "screencopy"], ["Know where the pointer is", "cursorpos"], ["Take over the keyboard and mouse", "input-capture"],
        ["Load Hyprland plugins", "plugin"], ["A keyboard plugged in", "keyboard"]]
MODES = [["Allowed", "allow"], ["Asks each time", "ask"], ["Refused", "deny"]]


def _E():
    import hypr_space
    return hypr_space


def _args(text, mask, a, b):
    """[(from, to)] of each argument between the brackets at a and b."""
    out, depth, start = [], 0, a + 1
    for j in range(a + 1, b):
        c = mask[j]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            out.append((start, j))
            start = j + 1
    if text[start:b].strip():
        out.append((start, b))
    return [(x + len(text[x:y]) - len(text[x:y].lstrip()), y - (len(text[x:y]) - len(text[x:y].rstrip()))) for x, y in out]


class Calls:
    """Calls in your config that are given plain values, positionally or as a table."""
    call = line = part = None
    fields = ()

    def _find(self, texts):
        E = _E()
        E._tables(texts, re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*" + self.call + r")\s*([({])|(require)\s*\(?\s*(?=x))"))      # (every file it loads)
        out, seen = [], {}
        start = E.main_file()
        for path in [start] + [p for p in texts if p != start]:
            text = texts[path]
            mask = HL._mask(text)
            depths = E._depths(mask)
            top, end_ = E.block_at(text)
            for m in re.finditer(r"(?<![\w.:])hl\s*\.\s*" + self.call + r"\s*(\(|\{)", mask):
                a = m.start(1)
                try:
                    b = HL._close(mask, a)
                except HL.CantEdit:
                    continue
                spans = _args(text, mask, a, b) if m.group(1) == "(" else []
                table = m.group(1) == "{" or len(spans) == 1 and mask[spans[0][0]] == "{"
                at = {}
                if table:
                    ta = a if m.group(1) == "{" else spans[0][0]
                    tb = HL._close(mask, ta)
                    at = {n: (x, y) for n, x, y in E._items(text, mask, ta + 1, tb, "", E._Any())}
                else:
                    at = {n: s for n, s in zip(self.fields, spans)}
                val = {n: E._value(text[x:y]) for n, (x, y) in at.items()}
                whole = text[m.start():b + 1]
                h = hashlib.sha1(whole.encode("utf-8", "surrogateescape")).hexdigest()[:12]
                seen[h] = seen.get(h, 0) + 1
                span = A._alone(text, m.start(), b + 1)
                block = top is not None and top <= m.start() < end_
                ours = block and span and bool(self.line.match(text[span[0]:span[1]].rstrip("\n")))
                sure = E._inside(depths, m.start()) == 0 and all(v is not None for v in val.values()) and (table or len(spans) >= 2)
                out.append((h + f"-{seen[h]}", val, {"path": path, "at": at, "span": span, "table": table, "open": a, "shut": b},
                            "fixed" if not sure or not self.good(val) else "block" if ours else "file", bool(sure and span)))
        return out

    def write(self, texts, want, was):
        E = _E()
        main = E.main_file()
        old = {i["id"]: i for i in was}
        keep = {i["id"]: i for i in want if i["id"]}
        for o in was:
            i = keep.get(o["id"])
            if i == o or o["place"] in ("block", "fixed"):
                continue
            p = next((p for x, _v, p, _pl, _c in self._find(texts) if x == o["id"]), None)
            if p is None:
                continue
            t = texts[p["path"]]
            if i is None:
                if p["span"]:
                    texts[p["path"]] = t[:p["span"][0]] + t[p["span"][1]:]
                continue
            now, then = self.lua(i), self.lua(o)
            if p["table"]:
                ta = min(x for x, _y in p["at"].values()) - 1
                ta = t.rfind("{", 0, ta + 1)
                texts[p["path"]], _b = A.edit(t, ta, HL._close(HL._mask(t), ta), {k: x for k, x in now.items() if x != then.get(k)},
                                              [k for k in then if k not in now])
                continue
            # positional: the arguments written again, in their order
            texts[p["path"]] = t[:p["open"] + 1] + ", ".join(now[k] for k in self.fields if k in now) + t[p["shut"]:]
        here = {x: (texts[p["path"]][p["span"][0]:p["span"][1]].strip(), p) for x, _v, p, pl, _c in self._find(texts) if pl == "block"}
        lines = [here[i["id"]][0] if i["id"] in here and i == old.get(i["id"]) else self.new_line(i) for i in want if i["id"] in here or not i["id"]]
        if lines != [x[0] for x in here.values()]:
            texts[main] = E.reblock(texts[main], self.part, lines)
        return texts


# ================================================================== variables
class Variables(Calls):
    call, line, part, fields = "env", VAR_LINE, ("start", "Variables"), ("name", "value", "dbus")
    SAID = "What Hyprland tells the apps it starts, such as which way to draw. Apps started after you save get them; everything does after you log in again."

    def good(self, v):
        return isinstance(v.get("name"), str) and isinstance(v.get("value"), (str, int, float)) and not isinstance(v.get("value"), bool) and isinstance(v.get("dbus", False), bool)

    def read(self, texts):
        out = []
        for i, v, _p, place, can in self._find(texts):
            name, value = str(v.get("name") or ""), v.get("value")
            value = "" if value is None else f"{value:g}" if isinstance(value, float) else str(value)
            hidden = secret(name, value)
            out.append({"id": i, "name": name, "value": "" if hidden else value, "dbus": v.get("dbus") is True, "place": place, "can_go": can,
                        "hidden": hidden, "about": next((s[2] for s in SUGGEST if s[0] == name), "")})
        return out

    def lua(self, i):
        out = {"name": HL.quote(i["name"]), "value": HL.quote(i["value"])}
        if i["dbus"]:
            out["dbus"] = "true"
        return out

    def new_line(self, i):
        l = self.lua(i)
        about = next((s[2] for s in SUGGEST if s[0] == i["name"]), "")
        return f"hl.env({', '.join(l.values())})" + (f"  -- {about}" if about else "")

    def why_not(self, i, every):
        n, v = i["name"].strip(), i["value"]
        if i.get("hidden"):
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


# ================================================================== permissions
class Permissions(Calls):
    call, line, part, fields = "permission", PERM_LINE, ("start", "App permissions"), ("binary", "type", "mode")
    SAID = "Which apps may do these, while “Apps need permission first” is on. Any other app asks. These count after you log in again."

    def good(self, v):
        return isinstance(v.get("binary", v.get("target")), str) and v.get("type") in [w[1] for w in WHAT] + ["keeb"] and v.get("mode") in [m[1] for m in MODES]

    def read(self, texts):
        out = []
        for i, v, _p, place, can in self._find(texts):
            out.append({"id": i, "app": str(v.get("binary", v.get("target")) or ""), "what": "keyboard" if v.get("type") == "keeb" else str(v.get("type") or ""),
                        "mode": str(v.get("mode") or ""), "place": place, "can_go": can})
        return out

    def lua(self, i):
        return {"binary": HL.quote(i["app"]), "type": HL.quote(i["what"]), "mode": HL.quote(i["mode"])}

    def new_line(self, i):
        return f"hl.permission({', '.join(self.lua(i).values())})  -- {self.title(i)}: {next(w[0] for w in WHAT if w[1] == i['what']).lower()}"

    def title(self, i):
        p = i["app"]
        plain = re.sub(r"\\(.)", r"\1", p)
        if i["what"] == "keyboard":
            import hypr_each as EACH
            return EACH.DEVICES.title({"of": plain}) if not re.search(r"[\\.*+?\[\](){}|^$]", p.replace("\\.", "")) else f"Keyboards matching {p}"
        known = {"xdg-desktop-portal-hyprland": "Screen sharing", "grim": "Screenshots (grim)", "hyprpicker": "Colour picker", "hyprpm": "Hyprland's plugin manager",
                 "wf-recorder": "Screen recorder (wf-recorder)", "obs": "OBS Studio"}
        m = re.fullmatch(r"(?:/[^\\.*+?\[\](){}|^$]*)?/([\w.+-]+)", plain) or re.fullmatch(r"/usr/\([\w|/]+\)/(?:[\w/]*/)?([\w.+-]+)", p)
        if m:
            return known.get(m.group(1), m.group(1))
        return f"Programs matching {p}"

    def common(self):
        """[[in words, more, rule]] that Hyprland's own programs here would want."""
        out = []
        for name, what, words in (("xdg-desktop-portal-hyprland", "screencopy", "Screen sharing, without asking"), ("grim", "screencopy", "Screenshots, without asking"),
                                  ("hyprpicker", "screencopy", "Colour picker, without asking"), ("hyprpm", "plugin", "Plugins from hyprpm")):
            path = shutil.which(name) or next(iter(glob.glob(f"/usr/lib*/{name}") + glob.glob(f"/usr/libexec/{name}")), None)
            if path:
                out.append([words, "", {"id": "", "app": re.escape(os.path.realpath(path)), "what": what, "mode": "allow", "place": "new", "can_go": True}])
        return out

    def for_app(self, a):
        """(a rule for an app chosen from those installed, by the program it runs, or None; why not)."""
        word = (a.get("cmd") or "").split()
        path = shutil.which(word[0]) if word else None
        if not path:
            return None, "Orb-it couldn't find the program that app runs. Add it by its path instead"
        real = os.path.realpath(path)
        if re.fullmatch(r"flatpak|bwrap|snap|env|sh|bash|dash|zsh|fish|python[\d.]*|java|node|electron\d*|wine\w*|steam|gamescope|appimage\w*", os.path.basename(real)):
            return None, f"{a.get('name') or 'That app'} runs through {os.path.basename(real)}, which other apps share: allowing it would allow them all"
        return {"id": "", "app": re.escape(real), "what": "screencopy", "mode": "allow", "place": "new", "can_go": True}, None

    def why_not(self, i, every):
        if not i["app"].strip():
            return "Which app is it for?"
        try:
            re.compile(i["app"])
        except re.error:
            return "That isn't a pattern Hyprland can read"
        if i["what"] == "keyboard" and i["mode"] != "allow":
            import hypr_each as EACH
            EACH.DEVICES.look()
            boards = [n for n, k in EACH.DEVICES.here.items() if k == "keyboard"]
            stopped = {n for n in boards for r in every if r["what"] == "keyboard" and r["mode"] != "allow" and _hits(r["app"], n)}
            freed = {n for n in boards for r in every if r["what"] == "keyboard" and r["mode"] == "allow" and _hits(r["app"], n)
                     and every.index(r) < min((every.index(x) for x in every if x["what"] == "keyboard" and x["mode"] != "allow" and _hits(x["app"], n)), default=99)}
            if boards and not set(boards) - (stopped - freed):
                return "Then no keyboard plugged in now would work, not even for your password"
        if sum((x["app"], x["what"]) == (i["app"], i["what"]) for x in every) > 1:
            return "This app is here twice for the same thing: the first one decides, so take one out"
        return None


def _hits(pattern, name):
    try:
        return re.fullmatch(pattern, name) is not None
    except re.error:
        return False


VARS, PERMS = Variables(), Permissions()
