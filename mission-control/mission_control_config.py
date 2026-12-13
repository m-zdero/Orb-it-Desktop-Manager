"""Mission Control's settings, shared by mission-control, ulauncher-clean and Orb-it's Mission Control.

Kept in ~/.config/mission-control/config.json. Anything missing or unreadable falls back to how Mission Control
always worked, so a broken file never stops the launcher:
  steps        the order Mission Control tries things in, each on or off
  words        your own words: {"word", "kind": app | site | folder | command, "target"}
  engine       the web search: a name from ENGINES, or "custom" with engine_url (a link with %s for the words)
  browser      "zen" (Zen Twilight), "default" (your default browser) or a browser's command
  file_roots   folders the file-name search looks in, file_depth levels deep
  content_dirs folders the text-in-files search looks in
  placeholder_mode  the words in the search bar when nothing is typed: "random" (a knowledge deity, a new one
               each time the bar opens: "Ask Thoth."), "pick" (always placeholder_deity) or "own"
               (placeholder, your own words)
  bar_size     how big the bar's words are: normal, large or larger
  bar_orb      the bar opens as an orb and grows into a pill
  own_icon_kind / own_icon_value   the picture in the orb with your own words: none, deity (a pictogram's
               name), letters (up to 3), file (an SVG picture's text), or ai_words / ai_picture (the shapes an
               agent drew, kept to plain geometry)
"""
import json
import os
import shutil

HOME = os.path.expanduser("~")
PATH = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "mission-control",
                    "config.json")

# (id, name, what it does) in Mission Control's own order
STEPS = (
    ("shell", "$ commands", "Commands starting with $ will run in the terminal"),
    ("maths", "Calculator", "Arithmetic, right in the search orb"),
    ("words", "Settings and custom matches", "Opens folders, settings, or apps based on your custom quick words"),
    ("folders", "Folders", "Opens folders that match your search"),
    ("apps", "Apps", "Launches an app that matches your search"),
    ("files", "Files by name", "Opens files that match your search"),
    ("content", "Text in files", "Opens a document with text matching your search"),
    ("web", "Web", "Searches the web for you"),
)
STEP_IDS = tuple(s[0] for s in STEPS)
KINDS = (("app", "Opens an app"), ("site", "Opens a website"), ("folder", "Opens a folder or file"),
         ("command", "Runs a command"))
ENGINES = {
    "google": ("Google", "https://www.google.com/search?q=%s"),
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q=%s"),
    "bing": ("Bing", "https://www.bing.com/search?q=%s"),
    "brave": ("Brave Search", "https://search.brave.com/search?q=%s"),
    "startpage": ("Startpage", "https://www.startpage.com/search?q=%s"),
    "ecosia": ("Ecosia", "https://www.ecosia.org/search?q=%s"),
    "kagi": ("Kagi", "https://kagi.com/search?q=%s"),
}
BROWSERS = (("firefox", "Firefox"), ("chromium-browser", "Chromium"), ("chromium", "Chromium"),
            ("google-chrome", "Google Chrome"), ("brave-browser", "Brave"), ("vivaldi", "Vivaldi"),
            ("librewolf", "LibreWolf"), ("microsoft-edge", "Microsoft Edge"), ("falkon", "Falkon"))
ZEN_BIN = os.path.join(HOME, ".local/bin/zen-twilight")
OLD_PLACEHOLDER = "Zhu Li, do the thing!"          # the bar's words before there were choices
PHRASE = "Ask {}."
# Knowledge deities (from Wikipedia's List of knowledge deities): (name, where from, what of)
DEITIES = (
    ("Abena Motianim", "Akan", "wisdom, knowledge and divination"), ("Anansi", "Akan", "stories and wisdom"),
    ("Neith", "Egyptian", "wisdom"), ("Thoth", "Egyptian", "knowledge and wisdom, scribe of the gods"),
    ("Sia", "Egyptian", "wisdom"), ("Isis", "Egyptian", "wisdom and magic"),
    ("Seshat", "Egyptian", "wisdom, knowledge and writing"), ("Quetzalcoatl", "Mesoamerican", "learning"),
    ("Papa Legba", "Haitian Vodou", "speech and understanding"), ("Wenchang Wang", "Chinese", "literature"),
    ("Kui Xing", "Chinese", "examinations"), ("Zhuyu Xingjun", "Chinese", "examination successes"),
    ("Guan Yu", "Chinese", "military exams"), ("Lu Dongbin", "Chinese", "inner alchemy"),
    ("Laozi", "Chinese", "wisdom"), ("Bao Zheng", "Chinese", "literature"), ("Manjushri", "Buddhist", "wisdom"),
    ("Apollo", "Greek", "knowledge and oracles"), ("Athena", "Greek", "wisdom"),
    ("Coeus", "Greek", "the inquisitive mind"), ("Hermes", "Greek", "cunning"), ("Metis", "Greek", "wisdom"),
    ("Mnemosyne", "Greek", "memory"), ("Phoebe", "Greek", "intellect"), ("Nous", "Greek", "knowledge and intellect"),
    ("Saraswati", "Hindu", "knowledge and speech"), ("Ganesha", "Hindu", "wisdom and new beginnings"),
    ("Kartikeya", "Hindu", "knowledge"), ("Brihaspati", "Hindu", "teacher of the devas"),
    ("Shukra", "Hindu", "teacher of the asuras"), ("Dakshinamurti", "Hindu", "teacher of sages"),
    ("Vidya Lakshmi", "Hindu", "knowledge"), ("Hayagriva", "Hindu", "knowledge"), ("Gayatri", "Hindu", "hymns"),
    ("Savitri", "Hindu", "wisdom"), ("Benzaiten", "Japanese", "words and knowledge"),
    ("Fukurokuju", "Japanese", "wisdom"), ("Kuebiko", "Japanese", "wisdom"), ("Omoikane", "Japanese", "wisdom"),
    ("Tenjin", "Japanese", "scholarship"), ("Al-Kutbay", "Nabataean", "knowledge and writing"),
    ("Enki", "Mesopotamian", "intelligence"), ("Nabu", "Mesopotamian", "wisdom and writing"),
    ("Ninimma", "Mesopotamian", "scribes"), ("Nisaba", "Mesopotamian", "writing and learning"),
    ("Geshtu-E", "Mesopotamian", "intelligence"), ("Hnašká", "Lakota", "sacred medicine"),
    ("Hunúŋpa", "Lakota", "knowledge"), ("Iktómi", "Lakota", "knowledge"), ("Kssa", "Lakota", "knowledge"),
    ("Matȟó", "Lakota", "healing"), ("Ptesáŋwiŋ", "Lakota", "prophecy"), ("Wiyóhiyaŋpa", "Lakota", "knowledge"),
    ("Wóhpe", "Lakota", "knowledge and visions"), ("Zuzéča", "Lakota", "hidden knowledge"),
    ("Mimir", "Norse", "wisdom"), ("Gefjon", "Norse", "foreknowledge"), ("Odin", "Norse", "wisdom and runes"),
    ("Frigg", "Norse", "the future"), ("Sága", "Norse", "wisdom"), ("Snotra", "Norse", "wisdom"),
    ("Vör", "Norse", "wisdom"), ("Alviss", "Norse", "all-wise"), ("Heimdallr", "Norse", "knowledge"),
    ("Kvasir", "Norse", "wisdom"), ("Tyr", "Norse", "knowledge"), ("Utgard-Loki", "Norse", "cleverness"),
    ("Vafthrudnir", "Norse", "wisdom"), ("Anahita", "Iranian", "wisdom"), ("Ahura Mazda", "Iranian", "wisdom"),
    ("Chista", "Iranian", "wisdom and knowledge"), ("Egeria", "Roman", "wisdom and prophecy"),
    ("Fabulinus", "Roman", "first words"), ("Minerva", "Roman", "wisdom"), ("Providentia", "Roman", "forethought"),
    ("Neptune", "Roman", "all about water"), ("Gamayun", "Slavic", "knowledge and wisdom"),
    ("Veles", "Slavic", "the secrets of the universe"), ("Văn Xương", "Vietnamese", "exams"),
    ("Ọrunmila", "Yoruba", "wisdom and divination"), ("Ọbatala", "Yoruba", "wisdom"),
    ("Ọsanyin", "Yoruba", "knowledge and herbs"), ("Aaja", "Yoruba", "the secrets of herbs"),
)
DEITY_NAMES = tuple(d[0] for d in DEITIES)
# What each one is: the smaller line under the search bar's words ("(Egyptian god of knowledge, scribe of the gods)")
DESCRIPTIONS = {
    'Abena Motianim': 'Akan goddess of wisdom and divination', 'Anansi': 'Akan spider of stories and wisdom',
    'Neith': 'Egyptian goddess of wisdom', 'Thoth': 'Egyptian god of knowledge, scribe of the gods',
    'Sia': 'Egyptian embodiment of wisdom', 'Isis': 'Egyptian goddess of wisdom and magic',
    'Seshat': 'Egyptian goddess of writing', 'Quetzalcoatl': 'Mesoamerican god of learning',
    'Papa Legba': 'Vodou spirit of speech and the crossroads', 'Wenchang Wang': 'Chinese god of literature',
    'Kui Xing': 'Chinese god of examinations', 'Zhuyu Xingjun': 'Chinese god of exam success',
    'Guan Yu': 'Chinese general, god of military exams', 'Lu Dongbin': 'Daoist immortal of inner alchemy',
    'Laozi': 'Chinese sage of the Tao', 'Bao Zheng': 'Chinese statesman, patron of literature',
    'Manjushri': 'Buddhist bodhisattva of wisdom', 'Apollo': 'Greek god of knowledge and oracles',
    'Athena': 'Greek goddess of wisdom', 'Coeus': 'Greek Titan of the inquisitive mind',
    'Hermes': 'Greek god of cunning', 'Metis': 'Greek Titan of wisdom, mother of Athena',
    'Mnemosyne': 'Greek Titan of memory', 'Phoebe': 'Greek Titan of intellect',
    'Nous': 'Greek embodiment of the mind', 'Saraswati': 'Hindu goddess of knowledge and speech',
    'Ganesha': 'Hindu god of wisdom and new beginnings', 'Kartikeya': 'Hindu god of war and knowledge',
    'Brihaspati': 'Hindu teacher of the gods', 'Shukra': 'Hindu teacher of the asuras',
    'Dakshinamurti': 'Shiva as the teacher of sages', 'Vidya Lakshmi': 'Lakshmi as the giver of knowledge',
    'Hayagriva': 'Vishnu as the god of knowledge', 'Gayatri': 'Hindu goddess of hymns',
    'Savitri': 'Hindu goddess of wisdom', 'Benzaiten': 'Japanese goddess of words and music',
    'Fukurokuju': 'Japanese god of wisdom and long life', 'Kuebiko': 'Japanese scarecrow god of wisdom',
    'Omoikane': 'Shinto god of wisdom', 'Tenjin': 'Shinto god of scholarship',
    'Al-Kutbay': 'Nabataean god of writing', 'Enki': 'Sumerian god of intelligence and crafts',
    'Nabu': 'Babylonian god of wisdom and writing', 'Ninimma': 'Sumerian goddess of scribes',
    'Nisaba': 'Sumerian goddess of writing and learning', 'Geshtu-E': 'Mesopotamian god of intelligence',
    'Hnašká': 'Lakota frog spirit of sacred medicine', 'Hunúŋpa': 'Lakota bear spirit of sacred knowledge',
    'Iktómi': 'Lakota spider spirit of knowledge', 'Kssa': 'Lakota spirit of knowledge',
    'Matȟó': 'Lakota healer spirit', 'Ptesáŋwiŋ': 'Lakota prophetess',
    'Wiyóhiyaŋpa': 'Lakota east wind, of new beginnings', 'Wóhpe': 'Lakota spirit of dreams and visions',
    'Zuzéča': 'Lakota snake spirit of hidden knowledge', 'Mimir': 'Norse god of wisdom',
    'Gefjon': 'Norse goddess of foreknowledge', 'Odin': 'Norse god of wisdom and runes',
    'Frigg': 'Norse goddess who knows the future', 'Sága': 'Norse goddess of wisdom',
    'Snotra': 'Norse goddess of wisdom', 'Vör': 'Norse goddess of wisdom', 'Alviss': 'Norse dwarf, the all-wise',
    'Heimdallr': 'Norse god, the wise watchman', 'Kvasir': 'Norse being of great wisdom',
    'Tyr': 'Norse god of law and justice', 'Utgard-Loki': 'Norse giant, cleverer than the gods',
    'Vafthrudnir': 'Norse giant of wisdom', 'Anahita': 'Iranian goddess of wisdom',
    'Ahura Mazda': 'Zoroastrian god of wisdom', 'Chista': 'Zoroastrian goddess of knowledge',
    'Egeria': 'Roman nymph of wisdom and prophecy', 'Fabulinus': "Roman god of a child's first words",
    'Minerva': 'Roman goddess of wisdom', 'Providentia': 'Roman goddess of forethought',
    'Neptune': 'Roman god of the waters', 'Gamayun': 'Slavic bird of knowledge and wisdom',
    'Veles': "Slavic god of the universe's secrets", 'Văn Xương': 'Vietnamese god of exams',
    'Ọrunmila': 'Yoruba orisha of wisdom and divination', 'Ọbatala': 'Yoruba orisha of wisdom and peace',
    'Ọsanyin': 'Yoruba orisha of herbs and knowledge', 'Aaja': 'Yoruba orisha of wind and herbs',
}
BAR_SIZES = (("normal", "Normal", 1.0), ("large", "Large", 1.3), ("larger", "Larger", 1.6))
BAR_MODES = (("random", "A new knowledge deity each time"), ("pick", "Always the same deity"),
             ("own", "Custom text"))
DEFAULTS = {
    "steps": [{"id": i, "on": True} for i in STEP_IDS],
    "words": [],
    "engine": "google",
    "engine_url": "",
    "browser": "zen",
    "file_roots": ["~"],
    "file_depth": 4,
    "content_dirs": ["~/Documents", "~/Desktop", "~/Notes", "~/Projects"],
    "placeholder": "",
    "placeholder_mode": "random",
    "placeholder_deity": "Thoth",
    "bar_size": "large",
    "bar_orb": True,
    "orb_always": False,
    "own_icon_kind": "none",
    "own_icon_value": "",
}
ICON_KINDS = (("none", "No icon"), ("deity", "A deity's pictogram"), ("letters", "Letters"),
              ("file", "A picture of your own (SVG)"), ("ai_words", "AI draws it from your words"),
              ("ai_picture", "AI traces a picture"))
DRAWN_TAGS = {"path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "g"}


def drawn_ok(body):
    """An AI drawing as Orb-it kept it: plain shapes and their geometry, nothing else."""
    import re
    if not body or len(body) > 30000 or re.search(r"href|url\(|style|script|on[a-z]+=", body, re.I):
        return False
    return set(re.findall(r"<\s*([a-zA-Z]+)", body)) <= DRAWN_TAGS


def _steps(v):
    out, seen = [], set()
    for s in v if isinstance(v, list) else []:
        if isinstance(s, dict) and s.get("id") in STEP_IDS and s["id"] not in seen:
            out.append({"id": s["id"], "on": s.get("on") is not False})
            seen.add(s["id"])
    for i in STEP_IDS:                                   # a step this file doesn't know yet: on, at its usual place
        if i not in seen:
            out.insert(min(STEP_IDS.index(i), len(out)), {"id": i, "on": True})
    return out


def _words(v):
    out, seen = [], set()
    for w in v if isinstance(v, list) else []:
        if not isinstance(w, dict):
            continue
        word = " ".join(str(w.get("word") or "").lower().split())
        kind, target = w.get("kind"), str(w.get("target") or "").strip()
        if word and target and kind in dict(KINDS) and word not in seen:
            out.append({"word": word, "kind": kind, "target": target})
            seen.add(word)
    return out


def _dirs(v, fallback):
    if not isinstance(v, list):
        return list(fallback)
    return [str(x).strip() for x in v if isinstance(x, str) and str(x).strip()][:20]


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    cfg = {
        "steps": _steps(d.get("steps")),
        "words": _words(d.get("words")),
        "engine": d.get("engine") if d.get("engine") in ENGINES or d.get("engine") == "custom" else "google",
        "engine_url": str(d.get("engine_url") or "").strip(),
        "browser": str(d.get("browser") or "zen").strip() or "zen",
        "file_roots": _dirs(d.get("file_roots"), DEFAULTS["file_roots"]),
        "file_depth": d.get("file_depth") if isinstance(d.get("file_depth"), int) and 1 <= d["file_depth"] <= 8
        else 4,
        "content_dirs": _dirs(d.get("content_dirs"), DEFAULTS["content_dirs"]),
        "placeholder": d["placeholder"] if isinstance(d.get("placeholder"), str)
        and d["placeholder"] != OLD_PLACEHOLDER else "",
        "placeholder_deity": d["placeholder_deity"] if d.get("placeholder_deity") in DEITY_NAMES else "Thoth",
    }
    mode = d.get("placeholder_mode")
    if mode == "own" and d.get("placeholder") == OLD_PLACEHOLDER:
        mode = None                                  # (the old words were never your own: a deity instead)
    if mode not in dict(BAR_MODES):                  # (from before there were deities: words of your own stay)
        mode = "own" if cfg["placeholder"] else "random"
    cfg["placeholder_mode"] = mode
    cfg["bar_size"] = d["bar_size"] if d.get("bar_size") in [x[0] for x in BAR_SIZES] else "large"
    cfg["bar_orb"] = d.get("bar_orb") is not False
    cfg["orb_always"] = d.get("orb_always") is True               # the orb stays on screen (else: until the shortcut)
    kind, value = d.get("own_icon_kind"), d.get("own_icon_value")
    value = value if isinstance(value, str) else ""
    if kind == "deity" and value not in DEITY_NAMES or kind == "letters" and not 1 <= len(value.strip()) <= 3 \
            or kind == "file" and ("<svg" not in value[:4000] or len(value) > 200000) \
            or kind in ("ai_words", "ai_picture") and not drawn_ok(value) \
            or kind not in dict(ICON_KINDS):
        kind, value = "none", ""
    cfg["own_icon_kind"], cfg["own_icon_value"] = kind, value.strip() if kind == "letters" else value
    if cfg["engine"] == "custom" and "%s" not in cfg["engine_url"]:
        cfg["engine"] = "google"
    return cfg


def save(cfg):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = f"{PATH}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PATH)


def step_on(cfg, sid):
    return next((s["on"] for s in cfg["steps"] if s["id"] == sid), True)


def expand(p):
    return os.path.expanduser(os.path.expandvars(p))


def search_url(cfg, words):
    import urllib.parse
    url = cfg["engine_url"] if cfg["engine"] == "custom" else ENGINES[cfg["engine"]][1]
    return url.replace("%s", urllib.parse.quote_plus(words))


def browser_cmd(cfg):
    """The command that opens a link: [program] (the link goes after it)."""
    b = cfg.get("browser") or "zen"
    if b == "zen":
        z = ZEN_BIN if os.path.exists(ZEN_BIN) else (shutil.which("zen-twilight") or shutil.which("zen-browser"))
        return [z] if z else ["xdg-open"]
    if b == "default":
        return ["xdg-open"]
    return [b] if shutil.which(b) else ["xdg-open"]


def browsers():
    """[(value, name)] the browser choices installed here."""
    out = []
    if os.path.exists(ZEN_BIN) or shutil.which("zen-twilight") or shutil.which("zen-browser"):
        out.append(("zen", "Zen Twilight"))
    out.append(("default", "Your default browser"))
    seen = set()
    for cmd, name in BROWSERS:
        if shutil.which(cmd) and name not in seen:
            out.append((cmd, name))
            seen.add(name)
    return out


def random_deity(last=None):
    """A knowledge deity's name, not the one shown last time."""
    import random
    names = [n for n in DEITY_NAMES if n != last]
    return random.choice(names)


def bar_deity(cfg, deity=None):
    """The deity the bar names this time, or None with your own words."""
    mode = cfg.get("placeholder_mode", "random")
    if mode == "own":
        return None
    return (cfg.get("placeholder_deity") or "Thoth") if mode == "pick" else (deity or random_deity())


def bar_words(cfg, deity=None):
    """The search bar's words when nothing is typed ("Ask Thoth."). deity: this opening's deity (random mode)."""
    name = bar_deity(cfg, deity)
    return cfg.get("placeholder", "") if name is None else PHRASE.format(name)


def bar_note(cfg, deity=None):
    """The smaller line under them: what the deity is, "(Egyptian god of knowledge, scribe of the gods)"; ""
    with your own words."""
    name = bar_deity(cfg, deity)
    what = DESCRIPTIONS.get(name) if name else None
    return f"({what})" if what else ""


def bar_scale(cfg):
    return next((x[2] for x in BAR_SIZES if x[0] == (cfg or {}).get("bar_size", "large")), 1.3)


STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state"), "mission-control",
                     "deities.json")


def next_deity():
    """The next knowledge deity for the bar: every one in a random order before any comes again, and never two
    from the same tradition one after the other (when there's any other left). Kept in STATE, so a restart
    carries on where it was."""
    import random
    where = {n: w for n, w, _o in DEITIES}
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
        left = [n for n in st.get("left", []) if n in where]
        last = st.get("last") if st.get("last") in where else None
    except (OSError, ValueError, AttributeError):
        left, last = [], None
    if not left:
        left = list(DEITY_NAMES)                              # a new round (the tradition rule keeps the last away)
    others = [n for n in left if where[n] != where.get(last)] or left
    # the traditions with the most still to come are picked more often, so none is left bunched at the end
    count = {}
    for n in left:
        count[where[n]] = count.get(where[n], 0) + 1
    pick = random.choices(others, weights=[count[where[n]] for n in others])[0]
    left.remove(pick)
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = f"{STATE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"left": left, "last": pick}, f, ensure_ascii=False)
        os.replace(tmp, STATE)
    except OSError:
        pass
    return pick


def letters_svg(text, colour):
    """Up to 3 letters, as big as fits (the orb around them is the circle)."""
    from xml.sax.saxutils import escape
    t = text.strip()[:3]
    size = {1: 20, 2: 15, 3: 10.5}.get(len(t), 15)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            f'<text x="12" y="12" text-anchor="middle" dominant-baseline="central" font-family="Noto Sans, sans-serif" '
            f'font-weight="600" font-size="{size}" fill="{colour}">{escape(t)}</text></svg>')


def orb_icon(cfg, deity, colour):
    """The picture for the orb as SVG text ("" for none): this time deity, the one you chose, or your own."""
    mode = cfg.get("placeholder_mode", "random") if cfg else "random"
    if mode == "own":
        kind, value = cfg.get("own_icon_kind", "none"), cfg.get("own_icon_value", "")
        if kind == "letters":
            return letters_svg(value, colour)
        if kind == "file":
            return value
        if kind in ("ai_words", "ai_picture"):
            return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
                    f'stroke="{colour}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{value}</svg>')
        if kind != "deity":
            return ""
        deity = value
    elif mode == "pick":
        deity = cfg.get("placeholder_deity")
    try:
        import mission_control_icons as ZI
    except ImportError:
        return ""
    return ZI.svg(deity, colour) if deity in ZI.ICONS else ""
