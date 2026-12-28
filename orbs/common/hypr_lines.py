"""Finds an hl.bind(...) in a Hyprland Lua config by its line, and rewrites it where it stands: other keys, off, gone.

    hl.bind(mainMod .. " + Q", hl.dsp.window.close())                       as you wrote it
    hl.bind(mainMod .. " + W", hl.dsp.window.close())                       other keys
    hl.bind(mainMod .. " + Q", hl.dsp.window.close()):set_enabled(false)    off

One line that sets several (a loop over the workspaces) gets a small table naming just the one that differs:
    hl.bind(({ ["SUPER + 3"] = "SUPER + F3" })[KEYS] or KEYS, …)            other keys
    hl.bind(KEYS, …):set_enabled(not ({ ["SUPER + 3"] = true })[KEYS])      off
    if not ({ ["SUPER + 3"] = true })[KEYS] then hl.bind(KEYS, …) end       gone"""
import re

TOKENS = re.compile(r'''--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*\'''', re.S)
CALL = re.compile(r"(?<![\w.:])[\w.]*\bbind\s*(\()")
PAIR = re.compile(r'\["((?:\\.|[^"\\])*)"\] = (?:"((?:\\.|[^"\\])*)"|true)')
TABLE = r'\(\{ ((?:\["(?:\\.|[^"\\])*"\] = (?:"(?:\\.|[^"\\])*"|true)(?:, )?)*) \}\)'


class CantEdit(Exception):
    """This line isn't one Orb-it can change by itself; the words say why."""


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _bare(s):
    return re.sub(r"\\(.)", r"\1", s)


def _mask(text):
    """The text with comments blanked and strings crossed out, every character still in its place."""
    def cover(m):
        t = m.group(0)
        c = " " if t.startswith("--") else "x"
        body = re.sub(r"[^\n]", c, t)
        return body
    return TOKENS.sub(cover, text)


def _close(mask, i):
    """Where the bracket opened at i is closed."""
    depth = 0
    for j in range(i, len(mask)):
        if mask[j] in "([{":
            depth += 1
        elif mask[j] in ")]}":
            depth -= 1
            if not depth:
                return j
    raise CantEdit("its brackets don't match")


class Site:
    """One hl.bind(...) in a file: start..end is all of it, with what Orb-it put around it."""

    def __init__(self, text, mask, m):
        self.text = text
        self.open = m.group(1) and m.start(1)
        self.call = m.start()
        self.shut = _close(mask, self.open)
        j, depth = self.open + 1, 0
        while j < self.shut and not (mask[j] == "," and depth == 0):
            depth += (mask[j] in "([{") - (mask[j] in ")]}")
            j += 1
        raw = text[self.open + 1:j]
        self.keys = raw.strip()
        self.head = text[self.call:self.open + 1] + raw[:len(raw) - len(raw.lstrip())]
        self.rest = raw[len(raw.rstrip()):] + text[j:self.shut + 1]
        self.moved, self.off, self.gone = {}, set(), set()
        self.start, self.end = self.call, self.shut + 1
        t = re.fullmatch(TABLE + r"\[(.*)\] or (.*)", self.keys, re.S)
        if t and t.group(2) == t.group(3):
            self.moved = {_bare(a): _bare(b) for a, b in PAIR.findall(t.group(1))}
            self.keys = t.group(2)
        # what it's given to: local x = hl.bind(...)
        a = re.search(r"(?:\blocal\s+)?([A-Za-z_][\w.]*)[ \t]*=[ \t]*$", mask[:self.call])
        self.name = a.group(1) if a else None
        self.lead = text[a.start():self.call] if a else ""
        if a:
            self.start = a.start()
        self.shared = bool(self.moved)
        tail = text[self.end:]
        o = re.match(r":set_enabled\(false\)", tail) or \
            (re.match(r"; " + re.escape(self.name) + r":set_enabled\(false\)", tail) if self.name else None)
        if o:
            self.off = None                                              # (off, whichever keys)
            self.end += o.end()
        else:
            who = (r"; " + re.escape(self.name)) if self.name else ""
            o = re.match(who + r":set_enabled\(not " + TABLE + r"\[" + re.escape(self.keys) + r"\]\)", tail)
            if o:
                self.off = {_bare(a) for a, _ in PAIR.findall(o.group(1))}
                self.shared = True
                self.end += o.end()
        g = re.search(r"if not " + TABLE + r"\[" + re.escape(self.keys) + r"\] then $", text[:self.start])
        if g and text[self.end:self.end + 4] == " end":
            self.gone = {_bare(a) for a, _ in PAIR.findall(g.group(1))}
            self.shared = True
            self.start, self.end = g.start(), self.end + 4
        # is it a statement of its own (so more can be put after it)?
        before = mask[:self.start].rstrip()
        self.alone = not re.search(r"([,(=\[{+*/<>~.-]|\b(return|and|or|not|in))$", before) and \
            not re.match(r"\s*[:.,\[]", mask[self.end:])

    # ---- which of the keys here
    def was(self, now):
        """The keys as written here, for those it ends up with."""
        return next((a for a, b in self.moved.items() if b == now), now)

    def is_on(self, now):
        return self.off is not None and self.was(now) not in self.off

    # ---- changing it
    def set_keys(self, now, new, shared, others=()):
        """others: the keys the other shortcuts from this line have. One with the same keys is spelled another way
        ("SUPER+F3"), so it's still known which is which."""
        if shared or self.shared:
            k = self.was(now)
            p = [x.strip() for x in new.split("+")]
            new = next((x for x in (j.join(p) for j in (" + ", "+", " +", "+ ", "  +  ", "  + ")) if x not in others), new)
            self.moved.pop(k, None)
            if k != new:
                self.moved[k] = new
            return new
        # mainMod .. " + Q" stays that way when the new keys start with it too
        v = re.fullmatch(r"([A-Za-z_][\w.]*)\s*\.\.\s*([\"'])(.*)\2", self.keys)
        if v and now.endswith(v.group(3)) and re.match(r"\s*\+", v.group(3)):
            first = [x.strip().upper() for x in now[:-len(v.group(3))].split("+") if x.strip()]
            parts = [x.strip() for x in new.split("+")]
            if first and all(x in [p.upper() for p in parts[:-1]] for x in first):
                self.keys = f'{v.group(1)} .. {quote("".join(" + " + p for p in parts if p.upper() not in first))}'
                return new
        self.keys = quote(new)
        return new

    def turn(self, now, on, shared):
        if on == self.is_on(now):
            return
        if not self.alone:
            raise CantEdit("it's in the middle of something else there")
        if self.off is None:
            self.off = set()
        elif shared or self.shared:
            (self.off.discard if on else self.off.add)(self.was(now))
        else:
            self.off = None

    def remove(self, now):
        """(for one of several)"""
        if not self.alone or self.lead:
            raise CantEdit("it's in the middle of something else there")
        self.gone.add(self.was(now))

    def __str__(self):
        table = lambda items: "({ " + ", ".join(items) + " })"
        yes = lambda ks: table(f"[{quote(k)}] = true" for k in sorted(ks))
        keys = self.keys
        if self.moved:
            keys = table(f"[{quote(a)}] = {quote(b)}" for a, b in sorted(self.moved.items())) + f"[{self.keys}] or {self.keys}"
        s = self.lead + self.head + keys + self.rest
        who = f"; {self.name}" if self.name else ""
        if self.off is None:
            s += who + ":set_enabled(false)"
        elif self.off:
            s += who + f":set_enabled(not {yes(self.off)}[{self.keys}])"
        if self.gone:
            s = f"if not {yes(self.gone)}[{self.keys}] then {s} end"
        return s

    def whole(self):
        """(from, to) to take out for it to be gone: the line too, if there's nothing else on it."""
        if not self.alone:
            raise CantEdit("it's in the middle of something else there")
        a, b = self.start, self.end
        if self.text[b:b + 1] == ";":
            b += 1
        la = self.text.rfind("\n", 0, a) + 1
        lb = self.text.find("\n", b)
        lb = len(self.text) if lb < 0 else lb + 1
        rest = self.text[b:lb].strip()
        if not self.text[la:a].strip() and (not rest or (rest.startswith("--") and not rest.startswith("--["))):
            return la, lb
        return a, b


def sites(text, line):
    """The hl.bind(...)s that open on this line, in order."""
    mask, out = _mask(text), []
    a = 0
    for _ in range(line - 1):
        a = mask.find("\n", a) + 1
        if not a:
            return []
    b = mask.find("\n", a)
    b = len(mask) if b < 0 else b
    for m in CALL.finditer(mask, max(0, mask.rfind("\n", 0, a - 1) if a else 0), b):
        if a <= m.start(1) < b and not re.search(r"\bfunction\s*$", mask[:m.start()]):
            out.append(Site(text, mask, m))
    return out
