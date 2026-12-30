"""One mouse's, touchpad's, touchscreen's or drawing tablet's own settings, for Orb-it's K-space page. KWin has them, by
device, and keeps them itself. The value is [{"id", "of", "set": {property: value}, "more", "place", "can_go"}], every device
with all it can do."""
import kde_space as K

KIND = {"touchpad": "Touchpad", "mouse": "Mouse", "touch": "Touchscreen", "tabletTool": "Drawing tablet"}


class Devices:
    ALWAYS = True
    SAID = "The mouse and touchpad settings on this page are for all of them at once. Here each has its own."
    NONE, FIXED = "None plugged in.", ""

    def __init__(self):
        self.here, self.screens = {}, []                   # {sysname: (kind, its name, its settings)}

    def read(self, screens):
        self.here, self.screens = {}, [["Any", ""]] + [[n, n] for n in screens]
        try:
            names = K._call(K.DEV, "org.freedesktop.DBus.Properties", "Get", "(ss)", (K.DEVI + "Manager", "devicesSysNames"), "(v)")[0]
        except Exception:
            return []
        out = []
        for n in names:
            try:
                p = K._props(f"{K.DEV}/{n}", K.DEVI)
            except Exception:
                continue
            kind = "touchpad" if p.get("touchpad") else "tabletTool" if p.get("tabletTool") else "touch" if p.get("touch") else \
                "mouse" if p.get("mouse") or p.get("pointer") and not p.get("keyboard") else None
            if kind is None:
                continue
            mine = []
            if p.get("supportsDisableEvents") and "enabled" in p:
                mine.append({"key": "enabled", "name": "Use it", "kind": "Bool"})
            if kind in ("touch", "tabletTool") and "outputName" in p:
                mine.append({"key": "outputName", "name": "Belongs to screen", "kind": "String", "options": self.screens})
            if kind == "tabletTool" and K._supports(p, "leftHanded"):
                mine.append({"key": "leftHanded", "name": "Left-handed", "kind": "Bool"})
            mine += [{**{k: x for k, x in s.items() if k not in ("tab", "group", "everyday", "dev", "prop")}, "key": s["prop"]}
                     for s in K.ALL if s.get("dev") == kind and K._supports(p, s["prop"])]
            if not mine:
                continue
            self.here[n] = (kind, str(p.get("name") or KIND[kind]), mine)
            out.append({"id": n, "of": n, "set": {s["key"]: p[s["key"]] for s in mine}, "more": 0, "place": "", "can_go": False})
        ks = list(KIND)
        return sorted(out, key=lambda i: (ks.index(self.here[i["of"]][0]), self.here[i["of"]][1].lower(), i["of"]))

    def sets(self, item):
        return self.here[item["of"]][2] if item["of"] in self.here else []

    def title(self, item):
        return self.here[item["of"]][1] if item["of"] in self.here else item["of"]

    def about(self, item):
        kind = KIND[self.here[item["of"]][0]] if item["of"] in self.here else ""
        return kind + ("" if item["set"].get("enabled", True) else " · Turned off")

    def ask(self, item, key, value, every):
        """Turning one off: ("no", why it can't be), ("sure", what it means), or None."""
        if key != "enabled" or value:
            return None
        points = ("mouse", "touchpad")
        if self.here[item["of"]][0] in points and not [i for i in every if i["of"] != item["of"] and self.here[i["of"]][0] in points and i["set"].get("enabled", True)]:
            return "no", "Nothing else moves the pointer, so it stays on"
        return "sure", "It stops working once you save, until you turn it on here again."

    def save(self, want, was):
        """The names of those KWin didn't take something for."""
        old, bad = {i["of"]: i["set"] for i in was}, []
        for i in want:
            for k, v in i["set"].items():
                if v == old.get(i["of"], {}).get(k) or i["of"] not in self.here:
                    continue
                path = f"{K.DEV}/{i['of']}"
                try:
                    K._set_prop(path, K.DEVI, k, "b" if isinstance(v, bool) else "s" if isinstance(v, str) else "d", v if isinstance(v, (bool, str)) else float(v))
                    if k == "pointerAccelerationProfileFlat" and not v:
                        K._set_prop(path, K.DEVI, "pointerAccelerationProfileAdaptive", "b", True)
                except Exception:
                    bad.append(self.title(i))
        return list(dict.fromkeys(bad))


DEVICES = Devices()
