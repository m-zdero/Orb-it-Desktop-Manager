"""An agent traces an app's own icon as a Lines icon.

The agent only reads (the same read-only runs as app recipes: recipe_agent.agent_command): it looks at the icon
(a PNG, the SVG source when there is one, and the same picture as a grid of characters for agents that can't see
pictures) and answers with line shapes on a 24×24 grid. Orb-it keeps only plain shapes and their geometry (no
colours, styles, links, scripts or pictures), checks the drawing (something drawn, inside the grid, not too
small, not a filled blob), asks once more if it isn't right, and wraps it in the Lines style itself. Nothing is
saved until you say so (launchpad.py: Use it)."""
import os
import re
import shutil
import threading
import time
import xml.etree.ElementTree as ET

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

import recipe_agent as RA  # noqa: E402  (orbs/common)

HOME = os.path.expanduser("~")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "orbs", "icon-trace")
SVGNS = "http://www.w3.org/2000/svg"
SHAPES = {   # element: the attributes kept (all geometry); everything else is dropped
    "path": ("d",), "circle": ("cx", "cy", "r"), "ellipse": ("cx", "cy", "rx", "ry"),
    "rect": ("x", "y", "width", "height", "rx", "ry"), "line": ("x1", "y1", "x2", "y2"),
    "polyline": ("points",), "polygon": ("points",), "g": (),
}
NUM = re.compile(r"^\s*-?(\d+\.?\d*|\.\d+)(e-?\d+)?\s*$", re.I)
PATHD = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9eE.,+\-\s]*$")
POINTS = re.compile(r"^[0-9eE.,+\-\s]*$")
TRANSFORM = re.compile(r"^(\s*(translate|scale|rotate|matrix|skewX|skewY)\s*\([-0-9eE.,\s]+\)\s*,?)+$")
EXAMPLES = ("gamepad-2", "music", "camera", "message-circle", "folder", "globe")


# ------------------------------------------------------------------ the app's own icon
def _in_folders(name):
    """The icon's file, looked for in your own icon folders (and FlowOS's for its Windows apps): a theme's index can be
    out of date, and some apps only leave a picture there. The largest; an SVG before all."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
    found = []
    for base in (os.path.join(data, "icons", "hicolor"), os.path.join(HOME, ".icons", "hicolor"),
                 os.path.join(data, "flowos", "winengine-icons"), os.path.join(data, "pixmaps")):
        for root, _d, files in os.walk(base):
            for ext in (".svg", ".png", ".xpm"):
                if name + ext in files:
                    p = os.path.join(root, name + ext)
                    found.append((ext == ".svg", os.path.getsize(p), p))
    return max(found)[2] if found else None


def find_original(name, theme):
    """(file of the app's own icon, its SVG source or None), in the icon theme it had before Lines. Call from
    the main thread (Gtk)."""
    if not name:
        return None, None
    if name.startswith("/"):
        return (name, name if name.endswith(".svg") else None) if os.path.exists(name) else (None, None)
    it = Gtk.IconTheme.new()
    if theme:
        it.set_custom_theme(theme)
    best, svg = None, None
    for flags in (Gtk.IconLookupFlags.FORCE_SVG, 0):
        info = it.lookup_icon(name, 256, flags)
        f = info.get_filename() if info is not None else None
        if f and os.path.exists(f):
            best = best or f
            if f.endswith(".svg") and svg is None:
                svg = f
    if best is None and os.path.basename(name) == name:
        best = _in_folders(name)
        svg = best if best and best.endswith(".svg") else None
    return best, svg


def _pixbuf(path, px):
    return GdkPixbuf.Pixbuf.new_from_file_at_size(path, px, px)


def _grid(pb, n=32):
    """The picture as n×n characters: ' ' clear, '.' light, '+' middle, '#' dark."""
    pb = pb.scale_simple(n, n, GdkPixbuf.InterpType.BILINEAR)
    if not pb.get_has_alpha():
        pb = pb.add_alpha(False, 0, 0, 0)
    data, stride = pb.get_pixels(), pb.get_rowstride()
    rows = []
    for y in range(n):
        line = ""
        for x in range(n):
            r, g, b, a = data[y * stride + x * 4: y * stride + x * 4 + 4]
            if a < 100:
                line += " "
            else:
                lum = (r * 299 + g * 587 + b * 114) / 1000
                line += "#" if lum < 85 else "+" if lum < 170 else "."
        rows.append(line.rstrip() or "")
    return "\n".join(rows) + "\n"


def prepare(icon, src, svg_src):
    """A fresh folder for this app's tracing, with the picture in three forms. (folder, png)."""
    work = os.path.join(CACHE, icon or "app")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    pb = _pixbuf(src, 256)
    png = os.path.join(work, "original.png")
    pb.savev(png, "png", [], [])
    with open(os.path.join(work, "outline.txt"), "w") as f:
        f.write(_grid(pb))
    if svg_src:
        try:
            if os.path.getsize(svg_src) <= 400 * 1024:
                shutil.copyfile(svg_src, os.path.join(work, "original.svg"))
        except OSError:
            pass
    return work, png


# ------------------------------------------------------------------ asking
def brief_words(words):
    """For Mission Control: a pictogram drawn from your own words (no picture)."""
    return ("Draw a pictogram for the round orb a launcher's search bar opens from. It stands for these words: "
            f"“{words}”. Pick one clear, simple symbol that fits them: an object or sign, not lettering.\n\n")


def brief_picture(work):
    """For Mission Control: a picture of your own, traced as a pictogram."""
    has_svg = os.path.exists(os.path.join(work, "original.svg"))
    return ("Draw a pictogram for the round orb a launcher's search bar opens from, by tracing a picture: "
            f"original.png in {work}" + (" (original.svg is its source)" if has_svg else "")
            + ". outline.txt is the same picture as a 32×32 grid of characters (' ' clear, '.' light, '+' middle, "
              "'#' dark), in case you can't look at pictures.\n\n")


def prompt(app_name, work, stroke, examples, previous=None, problems=None, note=None, brief=None):
    has_svg = os.path.exists(os.path.join(work, "original.svg"))
    ex = "\n".join(f"  {n}: {body}" for n, body in examples)
    if brief:
        text = brief + "Make it a line pictogram:\n"
    else:
        text = (f"Draw an app icon for the Lines icon theme: thin outline pictograms in the style of Lucide.\n\n"
                f"The app is {app_name}. Its own icon is original.png in {work}"
                + (" (original.svg is its source: the shapes are in it)" if has_svg else "")
                + ". outline.txt is the same picture as a 32×32 grid of characters (' ' clear, '.' light, '+' middle, "
                  "'#' dark), in case you can't look at pictures.\n\n"
                  "Trace it as a Lines icon:\n")
    text += (
            f"- a 24×24 grid (viewBox 0 0 24 24). Keep every line between 2 and 22, and use most of that space\n"
            f"- outlines only: every shape is drawn as one round-ended line {stroke} units wide and nothing is "
            f"filled, so a solid area becomes its outline\n"
            f"- keep what makes it recognisable: the outer silhouette and the one to three most telling inner "
            f"features. Leave out shading, gradients, texture, lettering and any detail under about 2 units\n"
            f"- 2 to 15 elements: path, circle, ellipse, rect, line, polyline, polygon, g. Geometry only: no fill, "
            f"stroke, colour, style, class, text, image, mask, filter, gradient or links (transform is fine)\n"
            f"- some pictograms in this style, to match their weight and simplicity:\n{ex}\n")
    if previous:
        text += f"\nYour last drawing was:\n```svg\n{previous}\n```\n"
        if problems:
            text += "Orb-it found problems with it:\n" + "".join(f"- {p}\n" for p in problems) + "Fix them.\n"
        if note:
            text += f"The person looked at it and asked for this change: {note}\nDraw it again with that change.\n"
    text += "\nAnswer with one ```svg block holding only the elements (no <svg> tag around them), and nothing after it."
    return text


def extract(text):
    """The drawing in the agent's answer: its last ```svg / ```xml block, or a ``` block with shapes in it."""
    text = RA.ANSI.sub("", text or "")
    blocks = re.findall(r"```(\w*)[^\n]*\n(.*?)```", text, re.S)
    for lang, body in reversed(blocks):
        if lang.lower() in ("svg", "xml", "html"):
            return body.strip()
    for _lang, body in reversed(blocks):
        if re.search(r"<(path|circle|rect|line|polyline|polygon|ellipse)\b", body):
            return body.strip()
    return None


def _clean_el(el, problems, count):
    tag = el.tag.split("}")[-1]
    if tag not in SHAPES:                          # (pictures, text, scripts, styles…: left out)
        return ""
    attrs = []
    for k in SHAPES[tag] + ("transform",):
        v = el.get(k)
        if v is None:
            continue
        ok = (TRANSFORM.match(v) if k == "transform" else PATHD.match(v) if k == "d" else
              POINTS.match(v) if k == "points" else NUM.match(v))
        if not ok:
            problems.append(f"<{tag}> has a {k} Orb-it can't use ({v[:40]})")
            return ""
        attrs.append(f'{k}="{" ".join(v.split())}"')
    count[0] += 1
    inner = "".join(_clean_el(c, problems, count) for c in el) if tag == "g" else ""
    if tag == "g":
        return f"<g{''.join(' ' + x for x in attrs)}>{inner}</g>" if inner else ""
    return f"<{tag}{''.join(' ' + x for x in attrs)}/>"


def clean(raw):
    """(the shapes, kept to their geometry; problems). An <svg> around them is fine if its grid is 24×24."""
    problems = []
    if not raw:
        return "", ["there was no drawing in the answer"]
    raw = re.sub(r"<\?xml[^>]*\?>|<!DOCTYPE[^>]*>|<!--.*?-->", "", raw, flags=re.S | re.I).strip()
    if len(raw) > 30000:
        return "", ["the drawing is far too long for a line icon"]
    m = re.search(r"<svg\b([^>]*)>(.*)</svg>", raw, re.S)
    if m:
        vb = re.search(r'viewBox\s*=\s*"([^"]*)"', m.group(1))
        if vb and [float(x) for x in re.findall(r"-?[\d.]+", vb.group(1))] != [0, 0, 24, 24]:
            problems.append(f"it was drawn on a {vb.group(1)} grid, not 0 0 24 24")
        raw = m.group(2)
    try:
        root = ET.fromstring(f'<g xmlns="{SVGNS}">{raw}</g>')
    except ET.ParseError as e:
        return "", [f"the drawing isn't valid SVG ({e})"]
    count = [0]
    body = "".join(_clean_el(c, problems, count) for c in root)
    if not body:
        problems.append("it has no shapes Orb-it can use")
    elif count[0] > 40:
        problems.append(f"it has {count[0]} elements: keep it to about 15")
    return body, problems


def wrap(body, stroke, colour="#e8e8ec", note=""):
    """The shapes as a Lines icon (the theme's colour block: the updater gives it the colours you chose)."""
    return (f'<svg xmlns="{SVGNS}" width="24" height="24" viewBox="0 0 24 24">'
            + (f"<!-- {note} -->" if note else "")
            + f'<style id="current-color-scheme" type="text/css">.ColorScheme-Text{{color:{colour};}}</style>'
              f'<g class="ColorScheme-Text" fill="none" stroke="currentColor" stroke-width="{stroke}" '
              f'stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>\n')


def look(body, stroke):
    """Problems Orb-it can see in the drawing itself: nothing drawn, lines past the edge, too small, filled in."""
    px = 96
    try:
        ld = GdkPixbuf.PixbufLoader.new_with_type("svg")
        ld.set_size(px, px)
        ld.write(wrap(body, stroke, "#000000").encode())
        ld.close()
        pb = ld.get_pixbuf()
    except Exception as e:                         # (glib errors too)
        return [f"it couldn't be drawn ({e})"]
    if pb is None or not pb.get_has_alpha():
        return []
    data, stride, n = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
    edge, ink, out = px // 24 + 1, 0, 0       # the outer unit of the grid should stay clear
    xs, ys = [], []
    for y in range(px):
        for x in range(px):
            if data[y * stride + x * n + 3] > 90:
                ink += 1
                xs.append(x)
                ys.append(y)
                if x < edge or y < edge or x >= px - edge or y >= px - edge:
                    out += 1
    if not ink:
        return ["it draws nothing"]
    problems = []
    if out > 6:
        problems.append("lines run past the edge: keep everything between 2 and 22")
    if max(xs) - min(xs) < px * 10 / 24 and max(ys) - min(ys) < px * 10 / 24:
        problems.append("it's drawn too small: use most of the 24×24 grid")
    if ink > px * px * 0.5:
        problems.append("it's mostly solid: Lines icons are thin outlines")
    return problems


class Job(RA.Job):
    """One tracing (and one more ask if Orb-it finds problems). say(text) reports progress; done(result) gets
    {"ok", "body", "problems", "error", "log"}. Both are called from the job's thread."""

    def __init__(self, app_name, icon, kind, cmd, agent_name, env, work, png, stroke, examples,
                 previous=None, note=None, brief=None):
        self.kind, self.cmd, self.agent = kind, cmd, agent_name
        self.env = dict(os.environ, **(env or {}))
        self.app_name, self.icon, self.work, self.png = app_name, icon, work, png
        self.stroke, self.examples, self.previous, self.note = stroke, examples, previous, note
        self.brief = brief
        self.proc, self.cancelled, self.log = None, False, []

    def start(self, say, done):
        threading.Thread(target=self._run, args=(say, done), daemon=True).start()

    def _ask(self, text, work, dirs):
        out = os.path.join(work, "answer.txt")
        try:
            os.remove(out)
        except OSError:
            pass
        argv, tty, optional = RA.agent_command(self.kind, self.cmd, text, work, out, dirs)
        if self.kind == "codex" and "exec" in argv and self.png and os.path.exists(self.png):   # (attached)
            i = argv.index("exec") + 1
            argv = argv[:i] + ["-i", self.png] + argv[i:]
        for _attempt in range(len(optional) + 1):
            got, code = self._exec(argv, tty, work)
            low = got.lower()
            bad = next((f for f in optional if f in argv and f in got and ("unknown" in low or "unexpected" in low
                                                                             or "unrecognized" in low)), None)
            if bad is None:
                break
            argv = RA._without(argv, bad)
        if os.path.exists(out):
            try:
                got = open(out, encoding="utf-8", errors="replace").read() + "\n" + got
            except OSError:
                pass
        return got, code

    def _run(self, say, done):
        res = {"ok": False, "body": "", "problems": [], "error": ""}
        try:
            previous, problems, note = self.previous, None, self.note
            for attempt in (1, 2):
                if self.cancelled:
                    return
                say((f"{self.agent} is drawing it…" if self.brief else f"{self.agent} is tracing {self.app_name}'s icon…")
                    if attempt == 1 else
                    f"The first drawing had problems: {self.agent} is fixing them…")
                text = prompt(self.app_name, self.work, self.stroke, self.examples, previous, problems, note,
                              self.brief)
                got, code = self._ask(text, self.work, [self.work])
                if self.cancelled:
                    return
                raw = extract(got)
                if raw is None:
                    tail = [ln for ln in RA.ANSI.sub("", got).strip().splitlines() if ln.strip()][-3:]
                    res["error"] = (f"{self.agent} didn't answer with a drawing"
                                    + (f" (it stopped with code {code})" if code else "")
                                    + (": " + " ".join(tail)[:300] if tail else ""))
                    break
                say("Checking the drawing…")
                body, problems = clean(raw)
                if body:
                    problems += look(body, self.stroke)
                res.update(body=body, problems=problems, error="")
                if body and not problems:
                    res["ok"] = True
                    break
                previous, note = body or raw[:4000], None
        except Exception as e:                             # anything unexpected: reported, never a crash
            res["error"] = f"{type(e).__name__}: {e}"
        finally:
            log = os.path.join(self.work, "agent.log")
            try:
                with open(log, "w") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M\n") + "\n".join(self.log)[-200000:])
            except OSError:
                pass
            res["log"] = log
            if not self.cancelled:
                done(res)


def fresh_work(name):
    """An empty folder for one drawing (no picture)."""
    work = os.path.join(CACHE, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    return work
