"""The settings files of Hyprland's own small programs (hyprpaper, hypridle, hyprlock, hyprsunset), read and changed line
by line, so everything else in them stays as you wrote it.

  c = Conf(text)
  c.blocks("listener")            the listener { … } blocks, in order; b.get("timeout"), with your $variables filled in
  c.put(b, "timeout", "300")      changed on its own line, or added to the block
  c.add("listener", [("timeout", "300")], "what it's for")    c.drop(b)
  c.get("general:lock_cmd")       c.set("general:lock_cmd", "…")
  c.text()"""
import re

OPEN = re.compile(r"^\s*([\w.-]+)(?:\[[^\]]*\])?\s*\{\s*$")
LINE = re.compile(r"^(\s*)([$\w.:-]+)(\s*=\s*)(.*)$")


def plain(line):
    """The line without its comment (## is a # of its own)."""
    i = 0
    while i < len(line):
        if line[i] == "#":
            if line[i + 1:i + 2] == "#":
                i += 2
                continue
            return line[:i]
        i += 1
    return line


def note(line):
    """Its comment."""
    return line[len(plain(line)):].lstrip("# ").rstrip()


class Block:
    def __init__(self, conf, name, a):
        self.conf, self.name, self.a, self.b, self.keys = conf, name, a, None, {}

    def get(self, key, d=None):
        if key not in self.keys:
            return d
        return self.conf.fill(self.keys[key][1])

    def note(self, key):
        return note(self.conf.lines[self.keys[key][0]]) if key in self.keys else ""


class Conf:
    def __init__(self, text=""):
        self.lines = text.split("\n")
        self._read()

    def text(self):
        t = "\n".join(self.lines)
        return t if not t or t.endswith("\n") else t + "\n"

    def _read(self):
        self.all, self.top, self.vars, self.sources = [], {}, {}, []
        open_ = []
        for i, l in enumerate(self.lines):
            p = plain(l)
            if not p.strip():
                continue
            m = OPEN.match(p)
            if m:
                b = Block(self, ":".join([x.name.split(":")[-1] for x in open_] + [m.group(1)]), i)
                open_.append(b)
                self.all.append(b)
                continue
            if p.strip() == "}":
                if open_:
                    open_.pop().b = i
                continue
            m = LINE.match(p)
            if not m:
                continue
            key, v = m.group(2), m.group(4).strip()
            if key.startswith("$"):
                self.vars[key] = v
            elif key == "source":
                self.sources.append(self.fill(v))
            elif open_:
                open_[-1].keys[key] = (i, v)
                self.top[open_[-1].name + ":" + key] = (i, v)
            else:
                self.top[key] = (i, v)
        self.all = [b for b in self.all if b.b is not None]

    def fill(self, v):
        for _ in range(5):
            w = v
            for k in sorted(self.vars, key=len, reverse=True):
                v = v.replace(k, self.vars[k])
            if v == w:
                break
        return v.replace("##", "#")

    def blocks(self, name):
        return [b for b in self.all if b.name == name]

    def _line(self, i, value, said=None, raw=False):
        """Line i with another value; its comment stays, unless there's a new one (said)."""
        l = self.lines[i]
        p = plain(l)
        m = LINE.match(p)
        tail = l[len(p.rstrip()):] if said is None else f"  # {said}" if said else ""
        self.lines[i] = m.group(1) + m.group(2) + m.group(3) + (str(value) if raw else esc(value)) + tail

    def put(self, b, key, value, said=None, raw=False):
        """raw: value is as it stands in the file (its # already doubled, its $variables not filled in)."""
        k = self.all.index(b)
        if key in b.keys:
            if said is None and (b.keys[key][1] if raw else b.get(key)) == str(value):
                return b
            self._line(b.keys[key][0], value, said, raw)
        else:
            i = (max(x[0] for x in b.keys.values()) if b.keys else b.a) + 1
            pad = re.match(r"\s*", self.lines[i - 1]).group(0) if b.keys else re.match(r"\s*", self.lines[b.a]).group(0) + "    "
            self.lines.insert(i, f"{pad}{key} = {esc(value)}" + (f"  # {said}" if said else ""))
        self._read()
        return self.all[k]

    def take(self, b, key):
        k = self.all.index(b)
        if key in b.keys:
            del self.lines[b.keys[key][0]]
            self._read()
        return self.all[k]

    def drop(self, b):
        """The whole block, and Orb-it's own words over it."""
        a, z = b.a, b.b + 1
        while a and self.lines[a - 1].lstrip().startswith("# Orb-it: "):
            a -= 1
        if (a == 0 or not self.lines[a - 1].strip()) and z < len(self.lines) and not self.lines[z].strip():
            z += 1
        del self.lines[a:z]
        self._read()

    def add(self, name, keys, about="", parent=None):
        """A new block at the end. parent: inside that one (auth { fingerprint { … } })."""
        ls = [f"# Orb-it: {about}"] if about else []
        ls += [name + " {"] + [f"    {k} = {esc(v)}" + (f"  # {n[0]}" if n else "") for k, v, *n in keys] + ["}"]
        if parent is not None:
            i = parent.b
            self.lines[i:i] = ["    " + x for x in ls]
        else:
            while self.lines and not self.lines[-1].strip():
                self.lines.pop()
            self.lines += ([""] if self.lines else []) + ls + [""]
        self._read()
        return next(b for b in reversed(self.all) if b.name.split(":")[-1] == name)

    def get(self, key, d=None):
        return self.fill(self.top[key][1]) if key in self.top else d

    def set(self, key, value):
        """A setting that's given once: splash, or general:lock_cmd."""
        if key in self.top:
            self._line(self.top[key][0], value)
            self._read()
            return
        *cats, k = key.split(":")
        if not cats:
            i = next((i for i, l in enumerate(self.lines) if OPEN.match(plain(l))), len(self.lines))
            while i and self.lines[i - 1].lstrip().startswith("#"):
                i -= 1
            self.lines.insert(i, f"{k} = {esc(value)}")
            self._read()
            return
        here = None
        for n in range(1, len(cats) + 1):
            b = next(iter(self.blocks(":".join(cats[:n]))), None)
            here = b if b is not None else self.add(cats[n - 1], [], parent=here)
        self.put(here, k, value)

    def off(self, key):
        """Lines giving key outside any block are kept, as comments."""
        n = 0
        for i, l in enumerate(self.lines):
            m = LINE.match(plain(l))
            if m and m.group(2) == key and not any(b.a < i < b.b for b in self.all):
                self.lines[i] = "# " + l
                n += 1
        if n:
            self._read()
        return n


def esc(v):
    return str(v).replace("#", "##")


def yes(v):
    return str(v).strip().lower() in ("true", "on", "yes", "1")
