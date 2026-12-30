"""Settings that only one workspace has, and only one device (a mouse, a touchpad, a keyboard…), for Orb-it's Hyprspace page.
Lines in your Hyprland config: hl.workspace_rule and hl.device. hypr_space finds the files, checks the result and writes it.

SPACES and DEVICES each have:
  read(texts)               [{"id", "of", "set": {setting: value}, "more", "place", "can_go"}]; of: which workspace or device
  write(texts, want, was)   the files with them as wanted
  sets(item)                the settings it can have, as in hyprspace.json
  title(item), about(item), choices(), new(of), first(item, setting), ask(item, setting, value, all)   for the page"""
import hashlib
import re

import hypr_apps as A
import hypr_lines as HL
import orb_desktop as DT
from hypr_moves import SPACE as LOOKS

SPACE_LINE = re.compile(r"^hl\.workspace_rule\(\{ .* \}\)\s*(--.*)?$")
DEVICE_LINE = re.compile(r"^hl\.device\(\{ .* \}\)\s*(--.*)?$")
SIDES = [["Left", "left"], ["Right", "right"], ["Top", "top"], ["Bottom", "bottom"], ["Middle", "center"]]
# buttons and the like, which count as keyboards or mice but aren't ones you'd set up
MINOR = re.compile(r"button|video-bus|consumer-control|system-control|wireless-radio|lid-switch|wmi|hotkey|hot-key|avrcp|webcam|camera|sensor|intel-hid|headset|jack|speaker|virtual|ydotool|wlr")


def _E():
    import hypr_space
    return hypr_space


def _one(text):
    return re.sub(r"\s+", " ", _E()._plain_text(text)).strip()


class Each:
    """What they have in common."""
    call = line = part = field = None

    def _find(self, texts):
        E = _E()
        out, seen = [], {}
        for path, text, mask, m, a, b, sure, block in E._tables(texts, self.call):
            end = b + 1
            if m.group(2) == "(":
                try:
                    end = HL._close(mask, m.start(2)) + 1
                except HL.CantEdit:
                    continue
            h = hashlib.sha1(text[m.start():end].encode("utf-8", "surrogateescape")).hexdigest()[:12]
            seen[h] = seen.get(h, 0) + 1
            at = {n: (x, y) for n, x, y in E._items(text, mask, a + 1, b, "", E._Any())}
            of = E._value(text[slice(*at[self.field])]) if self.field in at else None
            named = isinstance(of, (str, int)) and not isinstance(of, bool)
            off = "enabled" in at and self.field == "workspace" and E._value(text[slice(*at["enabled"])]) is not True
            got, more = {}, []
            for n, (x, y) in at.items():
                if n == self.field:
                    continue
                k, v = self.value(n, text[x:y])
                if k is None:
                    more.append(f"{n} = {_one(text[x:y])}")
                else:
                    got[k] = v
            span = A._alone(text, m.start(), end)
            ours = block and span and bool(self.line.match(text[span[0]:span[1]].rstrip("\n")))
            fixed = not sure or not named or off
            out.append(({"id": f"{h}-{seen[h]}", "of": self.norm(str(of)) if named else "", "set": self.order(got), "more": len(more),
                         "place": "off" if sure and named and off else "fixed" if fixed else "block" if ours else "file", "can_go": bool(sure and (ours or span))},
                        {"path": path, "open": a, "shut": b, "span": span, "more": more}))
        return out

    def read(self, texts):
        return [i for i, _p in self._find(texts)]

    def norm(self, of):
        return of

    def order(self, got):
        return {k: got[k] for k in self.known() if k in got}

    def value(self, name, text):
        """(the setting, its value) of a field, or (None, None) when the page has no control for what it is."""
        s = self.known().get(name)
        v = _E().from_lua(s["kind"], text) if s else None
        if v is None or s.get("options") and v not in [o[1] for o in s["options"]] and name not in ("layout", "monitor", "output", "accel_profile"):
            return None, None
        return name, s.get("same", {}).get(v, v) if isinstance(v, str) else v

    def lua(self, got):
        return {k: _E().to_lua(self.known()[k]["kind"], v) for k, v in got.items()}

    def write(self, texts, want, was):
        E = _E()
        main = E.main_file()
        old = {i["id"]: i for i in was}
        want = [i for i in want if i["set"] or i["more"] or i["place"] in ("fixed", "off")]      # (one with nothing left goes)
        keep = {i["id"]: i for i in want if i["id"]}
        for o in was:
            i = keep.get(o["id"])
            if i == o or o["place"] in ("block", "fixed") or o["place"] == "off" and i is not None:
                continue
            p = next((p for x, p in self._find(texts) if x["id"] == o["id"]), None)
            if p is None:
                continue
            t = texts[p["path"]]
            if i is None:
                if p["span"]:
                    texts[p["path"]] = t[:p["span"][0]] + t[p["span"][1]:]
                    continue
                i = {**o, "set": {}}                       # (something else on its line: only what it sets goes)
            now, then = self.lua(i["set"]), self.lua(o["set"])
            texts[p["path"]], _b = A.edit(t, p["open"], p["shut"], {k: x for k, x in now.items() if x != then.get(k)}, [k for k in then if k not in now])
        here = {x["id"]: (texts[p["path"]][p["span"][0]:p["span"][1]].strip(), p["more"], x) for x, p in self._find(texts) if x["place"] == "block"}
        lines = []
        for i in want:
            if i["id"] in here and i == old.get(i["id"]):
                lines.append(here[i["id"]][0])
            elif i["id"] in here or not i["id"]:
                more = here[i["id"]][1] if i["id"] in here else []
                about = re.sub(r"\s+", " ", self.title(i))
                lines.append("hl." + self.name + "({ " + ", ".join([f"{self.field} = {HL.quote(i['of'])}"] + [f"{k} = {x}" for k, x in self.lua(i["set"]).items()] + more)
                             + f" }})  -- {about}")
        if lines != [x[0] for x in here.values()]:
            texts[main] = E.reblock(texts[main], self.part, lines)
        return texts

    def new(self, of):
        return {"id": "", "of": of, "set": {}, "more": 0, "place": "new", "can_go": True}

    def ask(self, item, key, value, every):
        return None


# ================================================================== workspaces
class Spaces(Each):
    name, field = "workspace_rule", "workspace"
    call = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*workspace_rule)\s*([({])|(require)\s*\(?\s*(?=x))")
    line, part = SPACE_LINE, ("spaces", "Each workspace")
    SAID = "What only some workspaces have. The others go by the settings on the rest of the page. Where two of these say something different, the lower one decides."
    ADD, NONE, FIXED = "Choose a workspace", "None has settings of its own yet.", "Set in your config"
    screens, _known = [], None

    def known(self):
        if self._known is None:
            lay = _E().spec("general:layout") or {}
            s = lambda k, name, kind, **kw: {"key": k, "name": name, "kind": kind, **kw}
            px = {"min": 0, "max": 100, "unit": "px"}
            self._known = {x["key"]: x for x in [
                s("monitor", "Stays on screen", "String", options=[]), s("default", "That screen starts with it", "Bool"),
                s("persistent", "There even when it's empty", "Bool"), s("default_name", "Called", "String"),
                s("layout", "Layout", "String", options=lay.get("options") or []),
                s("layout_opts", "Main window's side", "String", options=SIDES, sub="With the Master layout"),
                s("gaps_in", "Gaps between windows", "CssGap", **px), s("gaps_out", "Gaps at the screen's edge", "CssGap", **px),
                s("float_gaps", "Gaps around floating windows", "CssGap", **px), s("border_size", "Border width", "Int", min=0, max=20, unit="px"),
                s("no_border", "Borders", "Bool", invert=True), s("no_rounding", "Rounded corners", "Bool", invert=True),
                s("no_shadow", "Shadows", "Bool", invert=True), s("decorate", "Borders, corners and shadows", "Bool"),
                s("animation", "How it comes in", "String", options=LOOKS)]}
        self._known["monitor"]["options"] = self.screens
        return self._known

    def value(self, name, text):
        if name == "layout_opts":
            v = _E()._value(text)
            return (name, v["orientation"]) if isinstance(v, dict) and list(v) == ["orientation"] and v["orientation"] in [o[1] for o in SIDES] else (None, None)
        return super().value(name, text)

    def lua(self, got):
        out = super().lua(got)
        if "layout_opts" in out:
            out["layout_opts"] = f"{{ orientation = {out['layout_opts']} }}"
        return out

    def sets(self, item):
        one = not re.search(r"\[", item["of"]) or item["of"].startswith(("name:", "special:"))
        only = ("monitor", "default", "persistent", "default_name")       # (these are for one workspace, not a sort of them)
        skip = only if not one else ("monitor", "default", "persistent", "default_name") if item["of"].startswith("special") else ()
        return [s for k, s in self.known().items() if k not in skip or k in item["set"]]

    def title(self, item):
        of = item["of"]
        if of.isdigit():
            return f"Workspace {of}"
        if of in ("special", "special:special"):
            return "The special workspace"
        if of.startswith("special:"):
            return f"{of[8:].capitalize()} (special)"
        if of.startswith("name:"):
            return f"Workspace “{of[5:]}”"
        m = re.fullmatch(r"m\[(.+)\]", of)
        if m:
            return "Every workspace on " + next((o[0] for o in self.screens if m.group(1) in o[1:]), m.group(1))
        return {"w[tv1]": "Any workspace with one tiled window", "f[1]": "Any workspace with a maximized window", "f[0]": "Any workspace with a full-screen window",
                "": "Some workspaces"}.get(of, f"Workspaces that match {of}")

    def about(self, item):
        return ""

    def choices(self):
        h = DT.hypr()
        named = [str(w.get("name") or "") for w in (h.workspaces() if h is not None else None) or []]
        own = [n if n.startswith("special:") else "name:" + n for n in dict.fromkeys(named) if n and not n.isdigit() and n not in ("special", "special:special")]
        of = [str(n) for n in range(1, 11)] + own + ["special:special"] + ["m[" + (o[0] if "]" in o[1] else o[1]) + "]" for o in self.screens] + ["w[tv1]", "f[1]"]
        return "Which workspace?", None, [[self.title({"of": x}), "Smart gaps: give it gaps of 0" if x == "w[tv1]" else "", x] for x in of]

    def first(self, item, key):
        now = _E().now([k for k in ("general:gaps_in", "general:gaps_out", "general:float_gaps", "general:border_size", "general:layout")]) or {}
        if key == "monitor":
            return self.screens[0][1] if self.screens else ""
        if key in ("gaps_in", "gaps_out", "float_gaps"):
            return 0 if item["of"] in ("w[tv1]", "f[1]") else now.get("general:" + key, 0)
        return {"default": True, "persistent": True, "default_name": "", "layout": now.get("general:layout", "dwindle"), "layout_opts": "top",
                "border_size": now.get("general:border_size", 1), "no_border": True, "no_rounding": True, "no_shadow": True, "decorate": False,
                "animation": "slide"}[key]


# ================================================================== devices
KIND = {"touchpad": "Touchpad", "mouse": "Mouse", "keyboard": "Keyboard", "touch": "Touchscreen", "tablet": "Drawing tablet"}
_IN, _PAD, _TAB = "input:", "input:touchpad:", "input:tablet:"
HAS = {
    "touchpad": [_IN + "sensitivity", _PAD + "natural_scroll", _PAD + "scroll_factor", _PAD + "tap-to-click", _PAD + "disable_while_typing", _IN + "accel_profile",
                 _PAD + "drag_3fg", _PAD + "tap-and-drag", _PAD + "drag_lock", _PAD + "tap_button_map", _PAD + "clickfinger_behavior",
                 _PAD + "middle_button_emulation", _IN + "left_handed", _IN + "scroll_method", _PAD + "flip_x", _PAD + "flip_y"],
    "mouse": [_IN + "sensitivity", _IN + "accel_profile", _IN + "natural_scroll", _IN + "scroll_factor", _IN + "left_handed", _PAD + "middle_button_emulation",
              _IN + "scroll_method", _IN + "scroll_button", _IN + "scroll_button_lock", _IN + "scroll_points", _IN + "rotation"],
    "keyboard": [_IN + x for x in ("kb_layout", "kb_variant", "kb_options", "repeat_rate", "repeat_delay", "numlock_by_default", "resolve_binds_by_sym",
                                   "kb_model", "kb_rules", "kb_file")],
    "touch": ["input:touchdevice:output", "input:touchdevice:transform"],
    "tablet": [_TAB + x for x in ("output", "left_handed", "relative_input", "transform", "active_area_size", "active_area_position", "region_position",
                                  "region_size", "absolute_region_position")]}
FIELD = lambda key: key.rsplit(":", 1)[-1].replace("-", "_")


class Devices(Each):
    name, field = "device", "name"
    call = re.compile(r"(?<![\w.:])(?:(hl\s*\.\s*device)\s*([({])|(require)\s*\(?\s*(?=x))")
    line, part = DEVICE_LINE, ("input", "Each device")
    SAID = "Settings for one mouse, touchpad or keyboard. Anything you don't add here goes by the settings on the rest of the page."
    ADD, NONE, FIXED = "Choose a device", "None has settings of its own yet.", "Set in your config"
    here, _known, _by = {}, None, None

    def look(self):
        """What's plugged in: {name: its kind}, the buttons and the like left out."""
        h = DT.hypr()
        got = h.json("devices") if h is not None else None
        out = {}
        for key, kind in (("mice", "mouse"), ("keyboards", "keyboard"), ("touch", "touch"), ("tablets", "tablet")):
            for d in (got.get(key) if isinstance(got, dict) else None) or []:
                n = d.get("name")
                if n and not MINOR.search(n):
                    out[n] = "touchpad" if kind == "mouse" and re.search(r"touchpad|trackpad|glidepoint", n) else kind
        pads = [re.sub(r"-?(touchpad|trackpad)$", "", n) for n, k in out.items() if k == "touchpad"]
        self.here = {n: k for n, k in out.items() if not (k == "mouse" and re.sub(r"-?mouse$", "", n) in pads)}      # (a touchpad's other half)

    def norm(self, of):
        return of.replace(" ", "-")

    def kind(self, of):
        return self.here.get(of) or ("touchpad" if re.search(r"touchpad|trackpad", of) else "keyboard" if re.search(r"keyboard|kbd", of) else
                                     "tablet" if re.search(r"tablet|pen\b|wacom", of) else "touch" if "touch" in of else "mouse")

    def _specs(self):
        if self._by is None:
            E = _E()
            on = {"key": "enabled", "name": "Use it", "kind": "Bool"}
            self._by = {}
            for kind, keys in HAS.items():
                mine = [{**{k: x for k, x in E.spec(k_).items() if k not in ("tab", "group", "everyday")}, "key": FIELD(k_), "all": k_} for k_ in keys if E.spec(k_)]
                if kind == "keyboard":
                    mine.append({"key": "keybinds", "name": "Shortcuts work on it", "kind": "Bool"})
                self._by[kind] = [on] + mine
        return self._by

    def known(self):
        if self._known is None:
            self._known = {}
            for ss in self._specs().values():
                for s in ss:
                    self._known.setdefault(s["key"], s)
        return self._known

    def sets(self, item):
        mine = self._specs()[self.kind(item["of"])]
        return mine + [s for k, s in self.known().items() if k in item["set"] and k not in [m["key"] for m in mine]]

    def title(self, item):
        of = item["of"]
        kind = KIND[self.kind(of)]
        if of == "at-translated-set-2-keyboard":
            return "The laptop's own keyboard"
        n = re.sub(r"\b[0-9a-z]{4,8}:[0-9a-f]{2}-[0-9a-f]{4}:[0-9a-f]{4}\b", "", of)
        n = re.sub(r"[-\s]+", " ", n).strip()
        if not n or n == kind.lower():
            same = [x for x, k in self.here.items() if k == self.kind(of)]
            return kind if len(same) < 2 else f"{kind} {of.rsplit('-', 1)[0]}"
        return n[0].upper() + n[1:]

    def about(self, item):
        return "" if item["of"] in self.here else "Not plugged in"

    def choices(self):
        self.look()
        ks = list(KIND)
        return "Which device?", "Those plugged in now.", [[self.title({"of": n}), KIND[k] if self.title({"of": n}) != KIND[k] else "", n]
                                                          for n, k in sorted(self.here.items(), key=lambda x: (ks.index(x[1]), x[0]))]

    def first(self, item, key):
        s = next(s for s in self.sets(item) if s["key"] == key)
        if "all" not in s:
            return True
        v = (_E().now([s["all"]]) or {}).get(s["all"])
        return s.get("same", {}).get(v, v) if isinstance(v, str) else v

    def ask(self, item, key, value, every):
        """Turning one off: ("no", why it can't be), ("sure", what it means), or None."""
        if key != "enabled" or value:
            return None
        kind = self.kind(item["of"])
        if kind in ("keyboard", "touchpad", "mouse"):
            off = {i["of"] for i in every if i["set"].get("enabled") is False}
            same = ("keyboard",) if kind == "keyboard" else ("touchpad", "mouse")
            if not [n for n, k in self.here.items() if k in same and n != item["of"] and n not in off]:
                return "no", "It's the only keyboard, so it stays on" if kind == "keyboard" else "Nothing else moves the pointer, so it stays on"
        if kind == "keyboard":
            return "sure", "It stops working once you save, on the lock screen too, until you turn it on here again. You'd need another keyboard to type your password."
        return "sure", "It stops working once you save, until you turn it on here again."


SPACES, DEVICES = Spaces(), Devices()
