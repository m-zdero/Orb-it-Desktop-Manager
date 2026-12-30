#!/usr/bin/env python3
"""New settings for the screens have to be confirmed, and Orb-it counts down for that. This is for when it can't: a
separate program that puts the screens back by itself if nobody has said they're fine and Orb-it has gone too.

  start(cmd)     the screens are about to change; cmd (a list) would put them back
  asking(secs)   the question is on screen: this many seconds, and a few more
  done()         they're fine, or back already"""
import json
import os
import subprocess
import sys
import time

FILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/orbs-{os.getuid()}", "orbs-screens.json")
MORE = 4


def _read():
    try:
        with open(FILE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _write(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(FILE + ".tmp", FILE)


def start(cmd, secs=45):
    try:
        _write({"until": time.time() + secs, "cmd": cmd, "id": time.time()})
        subprocess.Popen([sys.executable or "python3", os.path.abspath(__file__), "watch"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def asking(secs):
    d = _read()
    if d:
        try:
            _write({**d, "until": time.time() + secs + MORE})
        except OSError:
            pass


def done():
    try:
        os.remove(FILE)
    except OSError:
        pass


def watch():
    mine = (_read() or {}).get("id")
    while True:
        d = _read()
        if not d or d.get("id") != mine:                  # (answered; or a newer change has its own)
            return
        if time.time() >= d.get("until", 0):
            done()
            subprocess.run(d["cmd"])
            return
        time.sleep(0.5)


if __name__ == "__main__" and sys.argv[1:] == ["watch"]:
    watch()
