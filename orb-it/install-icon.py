#!/usr/bin/env python3
"""Give Orb-it its own launcher and icon. In the Lines icon theme: the Orb-it logo drawn in the Lines style
(monochrome lines, in the colour and stroke width set in ~/.config/lines-icons/config.ini). In any other icon
theme (hicolor, which every theme falls back to): the coloured moons around the centre, as Orb-it's header shows
them (Orb-it keeps that one in the current style when it starts). Without the launcher, KDE shows a generic
icon for Orb-it's window. Safe to run again; writes only Orb-it's own files."""
import configparser
import math
import os
import shutil
import subprocess

HOME = os.path.expanduser("~")
DATA = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
HERE = os.path.dirname(os.path.realpath(__file__))
APP_ID = "org.customizations.OrbIt"            # Orb-it's application id: KDE matches its window to this launcher


def icon(color="#e8e8ec", sw=1.75, R=8.75, rm=2.2, rc=3.0, margin=0.7, thin=0.5):
    """Orb-it in the Lines style: the centre and five moons as rings, the orbit as thin dashes between them."""
    angs = (-90, -18, 54, 126, 198)
    tw = sw * thin                                     # the dashes' width
    gap = math.degrees(math.asin((rm + sw / 2 + margin + tw / 2) / R))
    arcs, moons = [], []
    for a in angs:
        moons.append(f'<circle cx="{12 + R * math.cos(math.radians(a)):.2f}" cy="{12 + R * math.sin(math.radians(a)):.2f}" r="{rm}"/>')
        a0, a1 = math.radians(a + gap), math.radians(a + 72 - gap)
        arcs.append(f'<path d="M{12 + R * math.cos(a0):.2f} {12 + R * math.sin(a0):.2f}A{R} {R} 0 0 1 '
                    f'{12 + R * math.cos(a1):.2f} {12 + R * math.sin(a1):.2f}"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            '<!-- Orb-it: hand-drawn in the Lines style (lines-icons leaves it alone) -->'
            f'<style id="current-color-scheme" type="text/css">.ColorScheme-Text{{color:{color};}}</style>'
            f'<g class="ColorScheme-Text" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">'
            f'<g stroke-width="{sw}"><circle cx="12" cy="12" r="{rc}"/>{"".join(moons)}</g>'
            f'<g stroke-width="{tw:.3g}">{"".join(arcs)}</g></g></svg>\n')


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    print("wrote", path.replace(HOME, "~", 1))


def main():
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(CONF, "lines-icons", "config.ini"))
    color = cfg.get("style", "color", fallback="#e8e8ec")
    try:
        stroke = cfg.getfloat("style", "stroke", fallback=1.75)
    except ValueError:
        stroke = 1.75
    svg = icon(color, stroke)
    hicolor = os.path.join(DATA, "icons", "hicolor", "scalable", "apps", "orb-it.svg")
    try:
        with open(os.path.join(HERE, "orb-it.svg"), encoding="utf-8") as f:
            coloured = f.read()                        # the coloured moons (Orb-it restyles it when it starts)
    except OSError:
        coloured = svg
    try:
        with open(hicolor, encoding="utf-8") as f:
            keep = "Lines style" not in f.read()       # already the coloured one, maybe in your style: kept
    except OSError:
        keep = False
    if not keep:
        write(hicolor, coloured)
    lines = os.path.join(DATA, "icons", "Lines")
    if os.path.isdir(lines):                   # hand-drawn (no lines-icons mark): its updater leaves it be
        write(os.path.join(lines, "scalable", "apps", "orb-it.svg"), svg)
    write(os.path.join(DATA, "applications", APP_ID + ".desktop"),
          "[Desktop Entry]\nType=Application\nName=Orb-it\nGenericName=Orb settings\n"
          "Comment=Revolving around you\n"
          f"Exec={os.path.join(HERE, 'start-orb-it.sh')}\nIcon=orb-it\nTerminal=false\n"
          f"Categories=Settings;Utility;\nStartupWMClass={APP_ID}\nStartupNotify=true\n")
    for d in (os.path.join(DATA, "icons", "hicolor"), lines):
        try:
            os.utime(d, None)
        except OSError:
            pass
    # (no icon index here: icons that apps add later wouldn't be found. Orb-it sets an old one aside when it starts)
    for cmd in (["kbuildsycoca6"], ["update-desktop-database", os.path.join(DATA, "applications")]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    others = []
    apps = os.path.join(DATA, "applications")
    for fn in sorted(os.listdir(apps)) if os.path.isdir(apps) else []:
        if fn.endswith(".desktop") and fn != APP_ID + ".desktop":
            try:
                if "start-orb-it.sh" in open(os.path.join(apps, fn), encoding="utf-8", errors="replace").read():
                    others.append(fn)
            except OSError:
                pass
    if others:
        print("note: other launchers also open Orb-it:", ", ".join(others), "(left as they are)")


if __name__ == "__main__":
    main()
