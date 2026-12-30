"""Pictures to choose a wallpaper from: those in your picture folders, and the ones that came with the system."""
import glob
import os

HOME = os.path.expanduser("~")
DATAS = [os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")] + \
    [d for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".jxl", ".bmp", ".svg")


def shown(p):
    """The picture that shows what p is: itself, or one from a wallpaper folder (contents/images/…)."""
    if not os.path.isdir(p):
        return p if os.path.isfile(p) else ""
    for g in ("contents/screenshot.*", "contents/images/1920x1080.*", "contents/images/*", "contents/images_dark/*"):
        got = sorted(x for x in glob.glob(os.path.join(glob.escape(p), g)) if x.lower().endswith(IMAGES))
        if got:
            return got[0]
    return ""


def biggest(p):
    """The largest picture of a wallpaper folder, for programs that take one picture."""
    got = [x for x in glob.glob(os.path.join(glob.escape(p), "contents/images/*")) if x.lower().endswith(IMAGES)]
    return max(got, key=os.path.getsize) if got else shown(p)


def there_are(near="", kinds=IMAGES):
    """[(name, picture to show, what to set)]."""
    out, seen = [], set()

    def take(name, pic, value):
        r = os.path.realpath(value)
        if value.lower().endswith(tuple(kinds)) and r not in seen:
            seen.add(r)
            out.append((name, pic, value))
    pics = os.path.join(HOME, "Pictures")
    folders = ([os.path.dirname(near)] if near and os.path.isfile(near) else []) + [os.path.join(pics, x) for x in ("Wallpapers", "wallpapers", "")]
    for f in folders:
        for p in sorted(glob.glob(os.path.join(glob.escape(f), "*")))[:80]:
            if os.path.isfile(p):
                take(os.path.splitext(os.path.basename(p))[0], p, p)
    mine = out[:90]
    for d in DATAS:
        for at in ("wallpapers", "backgrounds", "hypr"):
            for p in sorted(glob.glob(os.path.join(d, at, "*")) + (glob.glob(os.path.join(d, at, "*", "*")) if at == "backgrounds" else [])):
                if os.path.isdir(p) and at == "wallpapers":
                    big = biggest(p)
                    if big:
                        take(os.path.basename(p), shown(p), big)
                elif os.path.isfile(p):
                    take(os.path.splitext(os.path.basename(p))[0], p, p)
    return mine + out[len(mine):][:60]
