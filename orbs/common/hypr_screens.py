"""Your screens, for Orb-it's Hyprspace page: resolution, refresh rate, scale, where each one stands, turned, mirrored,
colours. They're hl.monitor({ … }) lines in your config (hypr_space finds and writes them).

  load(rules)              (the setting, {name: {"on", "mode", "scale", "turn", "x", "y", "like", "vrr", "cm", "deep", "sdr"}})
  lines(want, was, …)      what to write for them: [(output, about, {field: Lua text})]
  not_yet(want, names)     the screens that aren't (yet) as they should be

  hypr_screens.py back     puts the config back as it was before the last change (screens_guard calls this)

Hyprland takes the last rule that matches a screen by its name ("DP-1") or by its make and model ("desc:Dell Inc. …"),
or else the one for every screen (output = "")."""
import os
import re
import sys

import orb_desktop as DT

TURN = ["none", "left", "inverted", "right", "flipped", "flipped90", "flipped180", "flipped270"]
VRRS = [["As Smooth rate (VRR)", -1], ["Off", 0], ["On", 1], ["Full screen", 2], ["Games only", 3]]
COLOURS = [["Ordinary (sRGB)", "srgb"], ["Automatic", "auto"], ["Wide (BT2020)", "wide"], ["As the screen says", "edid"], ["DCI P3", "dcip3"],
           ["Display P3", "dp3"], ["Adobe RGB", "adobe"], ["HDR", "hdr"], ["HDR, as the screen says", "hdredid"]]
BUILT_IN = re.compile(r"^(eDP|LVDS|DSI)-", re.I)


# ------------------------------------------------------------------ where they stand (the same as K-space's)
def span(s, scr):
    """A screen's size on the desktop, turned and scaled. s: what's known of it; scr: its settings."""
    m = next((m for m in s["modes"] if m["id"] == scr["mode"]), None) or {"w": 1920, "h": 1080}
    w, h = (m["h"], m["w"]) if scr["turn"] in ("left", "right", "flipped90", "flipped270") else (m["w"], m["h"])
    return round(w / scr["scale"]), round(h / scr["scale"])


def _touch(a, b):
    """Two places (x, y, w, h) side by side, with a stretch in common for the pointer to cross."""
    x = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    y = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return x == 0 and y > 0 or y == 0 and x > 0


def _over(a, b):
    return min(a[0] + a[2], b[0] + b[2]) > max(a[0], b[0]) and min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1])


def settle(at, name, others=None):
    """Where screen name goes, near where it was dropped: beside another one, over none. at: {name: (x, y, w, h)}."""
    x, y, w, h = at[name]
    rest = [at[o] for o in (others or at) if o != name]
    if not rest:
        return 0, 0
    best = None
    for ox, oy, ow, oh in rest:
        ways = []
        for nx in (ox - w, ox + ow):
            lo, hi = oy - h + min(h, oh) // 4 + 1, oy + oh - min(h, oh) // 4 - 1
            ys = {max(lo, min(hi, y))} | {v for v in (oy, oy + oh - h, oy + (oh - h) // 2) if abs(v - y) < 90}
            ways += [(nx, ny, 0 if ny in (oy, oy + oh - h) else 1) for ny in ys]
        for ny in (oy - h, oy + oh):
            lo, hi = ox - w + min(w, ow) // 4 + 1, ox + ow - min(w, ow) // 4 - 1
            xs = {max(lo, min(hi, x))} | {v for v in (ox, ox + ow - w, ox + (ow - w) // 2) if abs(v - x) < 90}
            ways += [(nx, ny, 0 if nx in (ox, ox + ow - w) else 1) for nx in xs]
        for nx, ny, odd in ways:
            if any(_over((nx, ny, w, h), r) for r in rest):
                continue
            far = abs(nx - x) + abs(ny - y) + odd * 90
            if best is None or far < best[0]:
                best = (far, nx, ny)
    return (best[1], best[2]) if best else (max(r[0] + r[2] for r in rest), rest[0][1])


def tidy(at, first=None):
    """Every screen touching the rest and over none, the corner of it all at 0, 0. first: the one that stays put."""
    names = [n for n in ([first] if first in at else []) + [n for n in at if n != first]]
    at, put = dict(at), []
    while len(put) < len(names):
        left = [n for n in names if n not in put]
        n = next((n for n in left if not put or any(_touch(at[n], at[p]) for p in put) and not any(_over(at[n], at[p]) for p in put)), None)
        if n is None:
            n = min(left, key=lambda n: min(abs(at[n][0] - at[p][0]) + abs(at[n][1] - at[p][1]) for p in put))
            at[n] = (*settle({**{p: at[p] for p in put}, n: at[n]}, n), *at[n][2:])
        put.append(n)
    if at:
        dx, dy = min(a[0] for a in at.values()), min(a[1] for a in at.values())
        at = {n: (a[0] - dx, a[1] - dy, a[2], a[3]) for n, a in at.items()}
    return at


def scales(w, h, now=None):
    """The scales Hyprland takes for this resolution as they are: in steps of 1/120, with whole pixels left over."""
    out = [k / 120 for k in range(60, 361) if w * 120 % k == 0 and h * 120 % k == 0 and (k >= 90 or now and abs(k / 120 - now) < 0.004)]
    if now and not any(abs(x - now) < 0.004 for x in out):
        out = sorted(out + [now])
    return out or [1.0]


# ------------------------------------------------------------------ how they are
def _all():
    h = DT.hypr()
    return [m for m in (h.all_monitors() if h is not None else []) if m.get("name")]


def _modes(m):
    out = []
    for t in m.get("availableModes") or []:
        got = re.match(r"(\d+)x(\d+)@([\d.]+)", str(t))
        if got:
            w, h, hz = int(got.group(1)), int(got.group(2)), float(got.group(3))
            one = {"id": f"{w}x{h}@{hz:.2f}", "w": w, "h": h, "hz": hz}
            if one not in out:
                out.append(one)
    return out


def selector(m, everyone):
    """How a rule names it: the built-in one by its socket; others by make and model, which stay the same in another
    socket (unless two are alike)."""
    d = str(m.get("description") or "").strip()
    if BUILT_IN.match(m["name"]) or not d or sum(str(o.get("description") or "").startswith(d) for o in everyone) > 1:
        return m["name"]
    return "desc:" + d


def matches(output, m):
    if output.startswith("desc:"):
        return str(m.get("description") or "").startswith(output[5:].strip()) and bool(output[5:].strip())
    return output == m["name"]


def rule_for(m, rules):
    """The rule Hyprland uses for it: {"output", "fields": {name: Lua text}, "last": its last hl.monitor}, or None.
    rules: hypr_space.monitor_rules, in the order they run (a second one for the same output adds to the first)."""
    kept = {}
    for r in rules:
        if r["output"] is None:
            continue
        old = kept.pop(r["output"], {"fields": {}})
        kept[r["output"]] = {"output": r["output"], "fields": {**old["fields"], **r["texts"]}, "last": r}
    for k in reversed(kept):
        if k and matches(k, m):
            return kept[k]
    return kept.get("")


def load(rules, value):
    """rules: as above; value(Lua text): what it is, or None."""
    outs = _all()
    if not outs:
        return None, {}
    about, v = {}, {}
    byid = {str(m.get("id")): m["name"] for m in outs}
    for m in outs:
        r = rule_for(m, rules)
        f = {k: value(t) for k, t in (r["fields"] if r else {}).items()}
        modes = _modes(m)
        hard = m.get("hardwareDetails") or {}
        w, h, hz = int(m.get("width") or 0), int(m.get("height") or 0), float(m.get("refreshRate") or 0)
        off = bool(m.get("disabled"))
        same = [x for x in modes if (x["w"], x["h"]) == (w, h)]
        here = min(same, key=lambda x: abs(x["hz"] - hz)) if same else None
        if here is None and w and h and not off:           # (one of your own making, not in the screen's list)
            here = {"id": f"{w}x{h}@{hz:.2f}", "w": w, "h": h, "hz": round(hz, 2)}
            modes.insert(0, here)
        if here is None:
            asked = re.match(r"\d+x\d+(@[\d.]+)?", str(f.get("mode") or ""))
            here = next((x for x in modes if asked and x["id"].startswith(asked.group(0).split("@")[0] + "@")), None) or (modes[0] if modes else None)
        inch = (float(m.get("physicalWidth") or 0) ** 2 + float(m.get("physicalHeight") or 0) ** 2) ** 0.5 / 25.4
        scale = float(m.get("scale") or 1)
        if here:
            fit = scales(here["w"], here["h"])
            near = min(fit, key=lambda x: abs(x - scale))
            scale = near if abs(near - scale) < 0.006 or off else scale
        like = str(m.get("mirrorOf") if m.get("mirrorOf") is not None else "none")
        vrr = f.get("vrr")
        cm = str(f.get("cm") or m.get("colorManagementPreset") or "srgb")
        model = " ".join(str(m.get(k) or "").strip() for k in ("make", "model")).strip()
        about[m["name"]] = {"modes": modes, "inches": round(inch), "best": [], "model": "Built in" if BUILT_IN.match(m["name"]) else model,
                            "has": {"vrr": hard.get("vrrCapable", True) is not False, "hdr": bool(hard.get("hdr", True)), "off": True, "main": False}}
        v[m["name"]] = {"on": not off, "mode": here["id"] if here else "", "scale": scale,
                        "turn": TURN[int(m.get("transform") or 0) % 8], "x": int(m.get("x") or 0), "y": int(m.get("y") or 0), "main": False,
                        "like": byid.get(like, "") if like != "none" else "",
                        "vrr": vrr if isinstance(vrr, int) and not isinstance(vrr, bool) and 0 <= vrr <= 3 else -1,
                        "cm": cm if cm in [c[1] for c in COLOURS] else "srgb", "deep": f.get("bitdepth") == 10,
                        "sdr": round(100 * float(f["sdrbrightness"] if isinstance(f.get("sdrbrightness"), (int, float)) else m.get("sdrBrightness") or 1))}
    return {"key": "screens/all", "tab": "screens", "group": "Your screens", "name": "Your screens", "kind": "Screens", "everyday": True, "wide": True,
            "about": about, "sub": "Arrangement, resolution, refresh rate, scale, mirroring, HDR"}, v


# ------------------------------------------------------------------ what to write
def _q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _placed(v):
    return {n: (s["x"], s["y"]) for n, s in v.items() if s["on"] and not s["like"]}


def lines(want, was, rules, all_of=()):
    """[(the screen's name, the rule it has now or None, how a rule of its own names it, a word about it, {field: Lua text})]
    for those that change. all_of: screens to spell out in full (what's there now didn't do it)."""
    outs = {m["name"]: m for m in _all()}
    here, before = _placed(want), _placed(was)
    moved = len(here) > 1 and any(here[n] != before.get(n) for n in here)
    out = []
    for n, s in want.items():
        if n not in outs:
            continue
        o, full = was.get(n) or {}, n in all_of
        f = {}
        if s["on"] != o.get("on") or full:
            f["disabled"] = "false" if s["on"] else "true"
        if s["on"]:
            fresh = full or not o.get("on")
            if s["mode"] and (fresh or s["mode"] != o.get("mode")):
                f["mode"] = _q(s["mode"])
            if n in here and (moved or fresh):
                f["position"] = _q(f"{s['x']}x{s['y']}")
            if fresh or abs(s["scale"] - o.get("scale", 0)) > 0.0005:
                f["scale"] = f"{s['scale']:.6f}".rstrip("0").rstrip(".")
            if s["turn"] != o.get("turn") or full:
                f["transform"] = str(TURN.index(s["turn"]))
            if s["like"] != o.get("like", "") or full:
                f["mirror"] = _q(selector(outs[s["like"]], outs.values()) if s["like"] in outs else "")
            if s["vrr"] != o.get("vrr"):
                f["vrr"] = str(s["vrr"])
            if s["cm"] != o.get("cm"):
                f["cm"] = _q(s["cm"])
            if s["deep"] != o.get("deep"):
                f["bitdepth"] = "10" if s["deep"] else "8"
            if s["sdr"] != o.get("sdr"):
                f["sdrbrightness"] = f"{s['sdr'] / 100:g}"
        if f:
            m = outs[n]
            r = rule_for(m, rules)
            if r and (not r["output"] or sum(matches(r["output"], x) for x in outs.values()) > 1):
                r = {**r, "last": None}                    # (it's for others too: this one gets its own)
            model = " ".join(str(m.get(k) or "").strip() for k in ("make", "model")).strip()
            out.append((n, r, selector(m, outs.values()), "The built-in screen" if BUILT_IN.match(n) else f"{model or 'A screen'} ({n})", f))
    return out


def not_yet(want, names):
    """Those of names that Hyprland has some other way."""
    now = {m["name"]: m for m in _all()}
    out = []
    byid = {str(m.get("id")): m["name"] for m in now.values()}
    for n in names:
        s, m = want[n], now.get(n)
        if m is None:
            continue
        if bool(m.get("disabled")) == s["on"]:
            out.append(n)
            continue
        if not s["on"]:
            continue
        w, _, rest = s["mode"].partition("x")
        h, _, hz = rest.partition("@")
        like = str(m.get("mirrorOf") if m.get("mirrorOf") is not None else "none")
        ok = (not w or (int(w), int(h)) == (m.get("width"), m.get("height")) and abs(float(hz or 0) - float(m.get("refreshRate") or 0)) < 0.6) and \
            abs(float(m.get("scale") or 1) - s["scale"]) < 0.006 and int(m.get("transform") or 0) == TURN.index(s["turn"]) and \
            byid.get(like, "") == s["like"] and (bool(s["like"]) or (m.get("x"), m.get("y")) == (s["x"], s["y"]))
        if not ok:
            out.append(n)
    return out


if __name__ == "__main__" and sys.argv[1:] == ["back"]:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hypr_space
    sys.exit(1 if hypr_space.put_back(None) else 0)
