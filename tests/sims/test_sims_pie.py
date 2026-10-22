"""Klik na predmet i kruzni meni rukama (R2.2), strana bota: pamcenje, smirena slika, nisanjenje, put kroz meni.

Lazni ekran, lazne ruke, lazan svet i lazan mod: nista ne pomera pravi mis, ne slika pravi
ekran i ne zove pravi API.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_pie.py
"""

import json
import logging
import math
import random
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from simsbot.hands import pie, screen  # noqa: E402
from simsbot.hands.input import KEYS, Hands  # noqa: E402
from hands_fakes import CHAR, GAME, Clock, FakeBackend, FakeEyes, line  # noqa: E402


class Records(logging.Handler):
    """Hvata poruke iz loga da test ne ispisuje upozorenja o pokvarenim fajlovima."""

    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelno, record.getMessage()))


RECORDS = Records()
logging.getLogger("simsbot").addHandler(RECORDS)
logging.getLogger("simsbot").propagate = False
logging.getLogger("simsbot").setLevel(logging.INFO)

ok = True
TMP = Path(tempfile.mkdtemp(prefix="pie-test-"))


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


# ---------------------------------------------------------------- pamcenje
print("\n== pamcenje ==")
memory = pie.ClickMemory(TMP / "a.json")
check("prazno: podrazumevani pomaci", memory.candidates("object_fridge"), list(pie.DEFAULT_DY))
memory.ok("object_fridge", -0.05)
check("frizider pocinje sa -0.05, bez duplikata", memory.candidates("object_fridge"), [-0.05, 0.0, -0.10, 0.05, -0.15, -0.20])
check("nepoznat tip takodje dobija -0.05 pre podrazumevanih", memory.candidates("object_bed")[:2], [-0.05, 0.0])
check("sim isto", memory.candidates("sim")[0], -0.05)

ranked = pie.ClickMemory(TMP / "b.json")
ranked.ok("object_tv", 0.0)
ranked.miss("object_tv", 0.0)
ranked.ok("object_tv", -0.10)
ranked.ok("object_tv", 0.05)
ranked.miss("object_tv", 0.05)
ranked.miss("object_tv", -0.20)
check("po udelu uspeha, pa po |dy|, bez promasenih", ranked.candidates("object_tv")[:3], [-0.10, 0.0, 0.05])
check("promasaj bez uspeha ne ulazi u spisak ispred podrazumevanih", ranked.candidates("object_tv")[3:], [-0.05, -0.15, -0.20])
other = pie.ClickMemory(TMP / "c.json")
other.ok("object_tv", -0.10)
other.ok("object_bed", -0.10)
other.ok("object_bed", 0.05)
other.miss("object_bed", 0.05)
check("zbirno iz svih tipova za nepoznat tip", other.candidates("object_toilet")[:2], [-0.10, 0.05])
check("tip ima prednost nad zbirnim", other.candidates("object_tv")[:2], [-0.10, 0.05])

again = pie.ClickMemory(TMP / "a.json")
check("upis je trajan: novi objekat cita isto", again.candidates("object_fridge"), memory.candidates("object_fridge"))
check("nema privremenog fajla", sorted(p.name for p in TMP.glob("a.json*")), ["a.json"])
check("verzija u fajlu", json.loads((TMP / "a.json").read_text(encoding="utf-8"))["version"], 1)

(TMP / "broken.json").write_text("{nije json", encoding="utf-8")
check("pokvaren fajl: prazno, bez izuzetka", pie.ClickMemory(TMP / "broken.json").candidates("x"), list(pie.DEFAULT_DY))
(TMP / "shape.json").write_text(json.dumps({"version": 1, "offsets": 5}), encoding="utf-8")
check("pogresan oblik: prazno", pie.ClickMemory(TMP / "shape.json").candidates("x"), list(pie.DEFAULT_DY))
(TMP / "old.json").write_text(json.dumps({"version": 7}), encoding="utf-8")
check("druga verzija: prazno", pie.ClickMemory(TMP / "old.json").candidates("x"), list(pie.DEFAULT_DY))
check("nepostojeci fajl: prazno", pie.ClickMemory(TMP / "nema" / "d.json").candidates("x"), list(pie.DEFAULT_DY))
fresh = pie.ClickMemory(TMP / "nema" / "d.json")
fresh.ok("x", 0.0)
check("upis pravi i fasciklu", (TMP / "nema" / "d.json").exists(), True)
check("tri pokvarena fajla su u logu kao upozorenja", sum(1 for level, text in RECORDS.lines if level == logging.WARNING and "pokvareno" in text), 3)

hover = pie.ClickMemory(TMP / "h.json")
check("hover jos nije poznat", hover.hover_works(), None)
hover.hover_seen(False)
hover.hover_seen(False)
check("dva posla bez hovera: jos nije poznato", hover.hover_works(), None)
hover.hover_seen(False)
check("tri posla zaredom bez hovera: ne radi", hover.hover_works(), False)
check("i posle ponovnog ucitavanja", pie.ClickMemory(TMP / "h.json").hover_works(), False)
works = pie.ClickMemory(TMP / "h2.json")
works.hover_seen(False)
works.hover_seen(True)
check("jedan viden hover: radi", works.hover_works(), True)
for _ in range(4):
    works.hover_seen(False)
check("jednom viden hover se ne gubi", works.hover_works(), True)
interrupted = pie.ClickMemory(TMP / "h3.json")
interrupted.hover_seen(False)
interrupted.hover_seen(False)
interrupted.hover_seen(True)
interrupted.hover_seen(False)
check("niz prekinut hoverom ne racuna se kao tri zaredom", pie.ClickMemory(TMP / "h3.json").hover_works(), True)

esc = pie.ClickMemory(TMP / "e.json")
check("Esc podrazumevano zatvara meni", esc.esc_opens_menu, False)
esc.set_esc_opens_menu(True)
check("Esc otvara meni igre - pamti se", pie.ClickMemory(TMP / "e.json").esc_opens_menu, True)

settle = pie.ClickMemory(TMP / "s.json")
settle.settled(0.8)
settle.settled(1.4)
settle.settled(0.5)
check("smirivanje: broj i najduze", json.loads((TMP / "s.json").read_text(encoding="utf-8"))["settle"], {"count": 3, "max": 1.4})

layout = pie.ClickMemory(TMP / "l.json")
layout.remember_label(5, 2, 123.0, 0.21)
check("jedan uzorak nije dovoljan", layout.guess(5, 2), None)
layout.remember_label(5, 2, 125.0, 0.23)
layout.remember_label(5, 2, 300.0, 0.50)
guessed = layout.guess(5, 2)
check("medijana ugla i poluprecnika", (round(guessed[0], 1), round(guessed[1], 2)), (125.0, 0.23))
check("drugo mesto nema uzorke", (layout.guess(5, 3), layout.guess(6, 2)), (None, None))
for step in range(8):
    layout.remember_label(4, 0, 10.0 + step, 0.2)
check("najvise 5 uzoraka po mestu", len(json.loads((TMP / "l.json").read_text(encoding="utf-8"))["layout"]["4"]["0"]), 5)
wrap = pie.ClickMemory(TMP / "w.json")
wrap.remember_label(3, 0, 179.0, 0.2)
wrap.remember_label(3, 0, -179.0, 0.2)
check("ugao oko 180 stepeni se ne raspadne", abs(abs(wrap.guess(3, 0)[0]) - 180.0) < 2.0, True)

# ---------------------------------------------------------------- smirena slika
print("\n== wait_still ==")


def frames(clock, value_at):
    """grab koji vraca sliku jednobojnu po vrednosti value_at(vreme, redni broj slike)."""
    count = [0]

    def grab(region):
        count[0] += 1
        return np.full((20, 20, 4), value_at(clock.now, count[0]), dtype=np.uint8)

    return grab


clock = Clock()
backend = FakeBackend(clock)
took = pie.wait_still(frames(clock, lambda t, n: 80 * (n % 2) if t < 0.6 else 10), None, backend.sleep, clock)
check("0.6 s velikih razlika pa mirno: 0.6-0.8 s", 0.6 <= took <= 0.8, True)
clock = Clock()
backend = FakeBackend(clock)
took = pie.wait_still(frames(clock, lambda t, n: 80 * (n % 2) if t < 0.2 else 10 + 3 * (n % 2)), None, backend.sleep, clock)
check("sitno mrdanje (Simovi) ispod 25% vrha: smireno brzo", 0.3 <= took <= 0.6, True)
clock = Clock()
backend = FakeBackend(clock)
took = pie.wait_still(frames(clock, lambda t, n: 80 * (n % 2)), None, backend.sleep, clock)
check("nikad mirno: SETTLE_MAX_SECONDS", pie.SETTLE_MAX_SECONDS <= took <= pie.SETTLE_MAX_SECONDS + 0.1, True)
clock = Clock()
backend = FakeBackend(clock)
took = pie.wait_still(frames(clock, lambda t, n: 10), None, backend.sleep, clock)
check("odmah mirno: ipak bar SETTLE_MIN_SECONDS", pie.SETTLE_MIN_SECONDS <= took <= pie.SETTLE_MIN_SECONDS + 0.1, True)

# ---------------------------------------------------------------- lazni svet
T_KEYS = {}


def key(text):
    """Kljuc teksta kakav mod salje; tekst je u laznom STBL-u."""
    code = T_KEYS.setdefault(text, 0x100 + len(T_KEYS))
    return {"key": "0x%X" % code}


class Strings:
    @property
    def strings(self):
        return {int(k, 16) if isinstance(k, str) else k: t for t, k in ((t, c) for t, c in T_KEYS.items())} if False else \
            {code: text for text, code in T_KEYS.items()}


STRINGS = Strings()
CATS = [7000]


def item(text, item_id):
    return {"kind": "item", "text": text, "id": item_id}


def category(text, children, special=None):
    CATS[0] += 1
    return {"kind": "cat", "text": text, "children": children, "special": special, "key": str(CATS[0])}


class Events:
    def __init__(self):
        self.items = []

    def add(self, event):
        self.items.append(dict(event, n=len(self.items) + 1))

    def last_n(self):
        return len(self.items)

    def since(self, n, what):
        return [e for e in self.items if e["n"] > n and e["what"] == what]


class World:
    """Predmeti na ekranu i kruzni meni od natpisa. Klik na predmet daje 'menu' dogadjaj, kao mod."""
    RING = 140

    def __init__(self, objects):
        self.objects = objects
        self.events = Events()
        self.menu = None            # {"entries", "stack": [entries...], "center", "page"}
        self.game_menu = False
        self.esc_opens_game_menu = False
        self.hover_enabled = True
        self.hidden = set()         # natpisi koje citanje nikad ne vidi
        self.crop_only = set()      # natpisi koje vidi samo uvecano citanje isecka
        self.garble = {}            # natpis -> kako ga citanje pogresno cita
        self.selected = []
        self.region = None
        self.wall = (100, 100, 300, 400)

    # ---- predmeti
    def _object_at(self, x, y):
        for obj in self.objects:
            x0, y0, x1, y1 = obj["rect"]
            if x0 <= x <= x1 and y0 <= y <= y1:
                return obj
        return None

    def hover(self, x, y):
        if not self.hover_enabled:
            return
        obj = self._object_at(x, y)
        self.events.add({"what": "hover", "target_id": obj["id"] if obj else None,
                         "target": obj["name"] if obj else None, "interactable": bool(obj),
                         "pick": {"type": "PICK_OBJECT", "level": obj["level"]} if obj else {"type": "PICK_FLOOR", "level": 0}})

    # ---- meni
    def _event(self, obj):
        items, cats = [], {}

        def walk(entries, parent):
            for entry in entries:
                if entry["kind"] == "item":
                    items.append({"id": entry["id"], "name": key(entry["text"]), "cat": parent, "safe": True})
                else:
                    cats[entry["key"]] = {"name": key(entry["text"]), "parent": parent, "special": entry["special"]}
                    walk(entry["children"], entry["key"])

        walk(obj["entries"], None)
        event = {"what": "menu", "target_id": obj["id"], "target": obj["name"], "count": len(items), "items": items,
                 "categories": cats, "pick": {"type": "PICK_OBJECT", "level": obj["level"]}}
        if obj.get("want"):
            event["want"] = {"item_id": 1, "how": "aop", "more": False, "path": [key(t) for t in obj["want"]]}
        return event

    def _visible_entries(self):
        """Natpisi koje meni trenutno crta (u posebnoj kategoriji 'More' su stavke tek posle klika na nju)."""
        out = []
        for entry in self.menu["stack"][-1]:
            out.append(entry)
            if entry["kind"] == "cat" and entry["special"] == "MORE_CATEGORY" and self.menu["page"] >= 1:
                out.extend(entry["children"])
        return [e for e in out if not (e["kind"] == "cat" and e["special"] == "MORE_CATEGORY" and e in self._moved())] \
            if False else out

    def _moved(self):
        return []

    def _slots(self):
        """[(entry, levo, gore, sirina)] - natpisi rasporedjeni u krug oko tacke klika."""
        entries = self._visible_entries()
        cx, cy = self.menu["center"]
        slots = []
        for i, entry in enumerate(entries):
            angle = math.radians(-90 + 360.0 * i / len(entries))
            width = sum(len(w) for w in entry["text"].split()) * CHAR + CHAR * (len(entry["text"].split()) - 1)
            x = cx + self.RING * math.cos(angle)
            y = cy + self.RING * math.sin(angle)
            slots.append((entry, x - width / 2, y - 7, width))
        return slots

    def slot_center(self, text):
        for entry, left, top, width in self._slots():
            if entry["text"] == text:
                return left + width / 2, top + 7
        raise KeyError(text)

    def lines(self, crop=False):
        found = []
        if self.menu:
            for entry, left, top, width in self._slots():
                text = entry["text"]
                if text in self.hidden or (text in self.crop_only and not crop):
                    continue
                found.append(line(self.garble.get(text, text), left, top))
        if self.game_menu:
            found += [line("Resume Game", 800, 400), line("Options", 800, 450), line("Save Game", 800, 500)]
        return found

    # ---- ulazi
    def click(self, x, y):
        if self.menu:
            for entry, left, top, width in self._slots():
                if left <= x <= left + width and top <= y <= top + 14:
                    self._choose(entry)
                    return
            self.menu = None          # klik u prazno zatvara meni
            return
        obj = self._object_at(x, y)
        if obj is not None:
            self.menu = {"stack": [obj["entries"]], "center": (x, y), "page": 0}
            self.events.add(self._event(obj))
        elif self.wall[0] <= x <= self.wall[2] and self.wall[1] <= y <= self.wall[3]:
            self.menu = {"stack": [[item("Build Mode", 99)]], "center": (x, y), "page": 0}
            self.events.add({"what": "menu", "target_id": None, "target": None, "count": 1, "categories": {},
                             "items": [{"id": 99, "name": key("Build Mode"), "cat": None, "safe": True}],
                             "pick": {"type": "PICK_WALL", "level": 0}})

    def _choose(self, entry):
        if entry["kind"] == "item":
            self.selected.append(entry["id"])
            self.events.add({"what": "select", "choice_id": entry["id"], "ok": True})
            self.menu = None
        elif entry["special"] == "MORE_CATEGORY":
            self.menu["page"] += 1
        else:
            self.menu["stack"].append(entry["children"])

    def key(self, scan):
        if scan != KEYS["esc"][0]:
            return
        if self.game_menu:
            self.game_menu = False
        elif self.menu and self.esc_opens_game_menu:
            self.game_menu = True
        else:
            self.menu = None

    def wheel(self, pos, notches):
        pass

    def char(self, ch):
        pass

    def image(self):
        return None

    # ---- slika i citanje isecka
    def grab(self, region):
        self.region = region
        return np.zeros((8, 8, 4), dtype=np.uint8)

    def read_crop(self, image, scale):
        region, shifted = self.region, []
        for found in self.lines(crop=True):
            left, top, width, height = found.box
            if region.x <= left and left + width <= region.x + region.w and region.y <= top and top + height <= region.y + region.h:
                words = [screen.Word(w.text, w.x - region.x, w.y - region.y, w.w, w.h) for w in found.words]
                shifted.append(screen.Line(found.text, words))
        return shifted


class WorldBackend(FakeBackend):
    def move(self, x, y):
        super().move(x, y)
        self.ui.hover(x, y)


BACKENDS = []


def fridge_entries():
    return [item("Have a Quick Meal", 11), item("Grab a Snack", 12), item("Cook", 13), item("Clean", 14),
            category("More Choices", [item("Cook Dinner", 15)], special="MORE_CATEGORY")]


def objects():
    return [{"id": 101, "name": "Fridge", "type": "object_fridge", "level": 0, "rect": (900, 490, 1020, 580),
             "entries": fridge_entries(), "want": ["Have a Quick Meal"]},
            {"id": 102, "name": "Stove", "type": "object_stove", "level": 0, "rect": (1100, 490, 1220, 580),
             "entries": [item("Cook", 21), item("Clean", 22)]},
            {"id": 103, "name": "Plant", "type": "object_plant", "level": 1, "rect": (1300, 490, 1400, 580),
             "entries": [item("Water", 31)]},
            {"id": 104, "name": "Mia", "type": "sim", "level": 0, "rect": (500, 700, 560, 800),
             "entries": [category("Friendly", [item("Chat", 41), item("Tell Joke", 42)]), item("Hug", 43)]}]


def make(name, objs=None):
    clock = Clock()
    world = World(objs or objects())
    backend = WorldBackend(clock, world)
    BACKENDS.append(backend)
    hands = Hands(backend, random.Random(3))
    sleeps = []

    def sleep(seconds):
        sleeps.append((seconds, backend.pos))
        backend.sleep(seconds)

    memory = pie.ClickMemory(TMP / ("%s.json" % name))
    hands_view = PieHandsHolder(hands, FakeEyes(world), world, memory, sleep, clock)
    return SimpleNamespace(clock=clock, world=world, backend=backend, hands=hands, memory=memory, sleeps=sleeps,
                           pie=hands_view.pie, eyes=hands_view.eyes)


class PieHandsHolder:
    def __init__(self, hands, eyes, world, memory, sleep, clock):
        self.eyes = eyes
        self.pie = pie.PieHands(hands, eyes, world.grab, world.read_crop, world.events, memory, sleep, clock, strings=STRINGS)


FRIDGE = SimpleNamespace(target={"id": 101, "type": "object_fridge", "name": "Fridge", "level": 0})
STOVE = SimpleNamespace(target={"id": 102, "type": "object_stove", "name": "Stove", "level": 0})
SIM = SimpleNamespace(target={"id": 104, "type": "sim", "name": "Mia", "level": 0})


def presses(backend):
    return [e for e in backend.events if e[0] == "key"]


def glances(env):
    return [(s, pos) for s, pos in env.sleeps[env.mark:] if pie.GLANCE_SECONDS[0] <= s <= pie.GLANCE_SECONDS[1]]


# ---------------------------------------------------------------- nisanjenje
print("\n== aim ==")
env = make("aim1")
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 1)
check("hover: meta pogodjena na drugoj tacki (-0.05) - ta tacka", (x, y, dy, how), (960, 540, -0.05, "hover"))
check("bez klika", env.backend.clicks(), [])
check("memorija je videla hover", env.memory.hover_works(), True)
check("hands.bounds je prozor igre", env.hands.bounds, GAME)

env = make("aim2")
env.memory.ok("object_fridge", -0.05)
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 1)
check("naucen pomak ide prvi: jedno pomeranje, hover", (y, dy, how, env.backend.moves > 0), (540, -0.05, "hover", True))

env = make("aim3")
env.world.hover_enabled = False
outcomes = []
for job in range(3):
    outcomes.append(env.pie.aim(FRIDGE, GAME, 1)[3])
check("bez hovera: tri posla daju 'guess' (prva tacka)", (outcomes, env.memory.hover_works()), (["guess"] * 3, False))
moves_before = env.backend.moves
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 2)
check("hover ne radi: drugi pokusaj uzima drugu tacku bez pomeranja", (y, dy, how, env.backend.moves - moves_before), (540, -0.05, "guess", 0))
check("prvi pokusaj bez hovera uzima prvu tacku", env.pie.aim(FRIDGE, GAME, 1)[:3], (960, 600, 0.0))

env = make("aim4")
nothing = SimpleNamespace(target={"id": 999, "type": "object_fridge", "name": "Nista", "level": 0})
x, y, dy, how = env.pie.aim(nothing, GAME, 1)
check("meta nije pogodjena ni na jednoj tacki: 'guess', prva tacka", (how, dy), ("guess", 0.0))
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 2)
check("drugi pokusaj sa hoverom preskace prvu tacku", (dy, how), (-0.05, "hover"))

env = make("aim5")
small = screen.Rect(100, 50, 300, 200)
env.world.hover_enabled = False
env.memory.hover_seen(False)
env.memory.hover_seen(False)
env.memory.hover_seen(False)
points = [env.pie.aim(FRIDGE, small, a)[:2] for a in (1, 2, 6)]
check("sve tacke unutar prozora uvucenog 60 px", all(small.x + 60 <= px <= small.x + small.w - 61 and small.y + 60 <= py <= small.y + small.h - 61
                                                    for px, py in points), True)

# ---------------------------------------------------------------- open
print("\n== open ==")
env = make("open1")
menu = env.pie.open(FRIDGE, 960, 540)
check("pogodjen predmet: meni mete", (isinstance(menu, dict), menu["target_id"]), (True, 101))
check("meni je ostao otvoren", env.world.menu is not None, True)
check("nema Esc-a", presses(env.backend), [])

env = make("open2")
failure = env.pie.open(FRIDGE, 960, 900)
check("klik u prazno: nije otvorio meni", (failure.why, failure.retry, failure.missed_target), ("klik nije otvorio meni", True, True))
check("nista nije bilo na ekranu - nema Esc-a", presses(env.backend), [])

env = make("open3")
env.pie.aim(FRIDGE, GAME, 1)
failure = env.pie.open(FRIDGE, 1160, 540)
check("pogresan predmet: razlog sa imenom", (failure.why, failure.retry, failure.missed_target), ("pogodjen Stove", True, True))
check("jedan Esc, meni zatvoren", (len(presses(env.backend)), env.world.menu), (1, None))

env = make("open4")
env.pie.aim(FRIDGE, GAME, 1)
failure = env.pie.open(FRIDGE, 200, 200)
check("zid", (failure.why, failure.missed_target), ("pogodjen zid", True))
check("zid: Esc zatvorio meni", (len(presses(env.backend)), env.world.menu), (1, None))

env = make("open5")
env.pie.aim(FRIDGE, GAME, 1)
failure = env.pie.open(FRIDGE, 1350, 540)
check("drugi sprat: retry False", (failure.why, failure.retry, failure.missed_target), ("drugi sprat", False, False))
check("drugi sprat: meni zatvoren", env.world.menu, None)

# ---------------------------------------------------------------- find_label
print("\n== find_label ==")
expected = ["Have a Quick Meal", "Grab a Snack", "Cook", "Clean"]
view = SimpleNamespace(lines=[line("Have a Quick Meal", 700, 300), line("Grab a Snack", 900, 300)])
found = pie.find_label(view, "Have a Quick Meal", expected)
check("tacno citanje", (found.text, round(found.score, 2)), ("Have a Quick Meal", 1.0))
garbled = SimpleNamespace(lines=[line("Hv a Qk Mea", 700, 300), line("Gr a Snk", 900, 300), line("Coak", 500, 100)])
check("(a) ne nalazi lose procitan natpis", screen.find_text(garbled.lines, "Have a Quick Meal"), [])
found = pie.find_label(garbled, "Have a Quick Meal", expected)
check("(b) nalazi ga preko spiska", found.text if found else None, "Hv a Qk Mea")
check("(b) drugi natpis ne preuzima prvi", pie.find_label(garbled, "Grab a Snack", expected).text, "Gr a Snk")
check("nijedan red ne lici", pie.find_label(SimpleNamespace(lines=[line("Zzzzz Qqqq", 10, 10)]), "Have a Quick Meal", expected), None)
check("red koji je blizi drugom natpisu iz spiska nije moj", pie.find_label(SimpleNamespace(lines=[line("Grab a Snack", 9, 9)]), "Cook", expected), None)
check("natpis koji nije u spisku se ipak trazi", pie.find_label(SimpleNamespace(lines=[line("Cok Dinner", 9, 9)]), "Cook Dinner", expected).text, "Cok Dinner")
alt = pie.find_label(SimpleNamespace(lines=[line("Eat Cereal", 9, 9)]), "Have a Quick Meal", expected, strings_fallback="Eat Cereal")
check("drugi nacin pisanja iz strings_fallback", alt.text if alt else None, "Eat Cereal")

# ---------------------------------------------------------------- choose
print("\n== choose ==")


def opened(env, job=FRIDGE):
    env.pie.aim(job, GAME, 1)
    point = {101: (960, 540), 102: (1160, 540), 104: (530, 750)}[job.target["id"]]
    menu = env.pie.open(job, *point)
    assert isinstance(menu, dict), menu
    env.mark = len(env.sleeps)      # glance se broji tek od klika na meni (hover u aim ima svoju pauzu)
    return menu


env = make("ch1")
menu = opened(env)
check("put iz want.path kroz tekstove igre", env.pie.path_texts(menu), ["Have a Quick Meal"])
clicks_before = len(env.backend.clicks())
spot = env.world.slot_center("Have a Quick Meal")
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("tacan natpis: izabrana stavka", (result, env.world.selected), (True, [11]))
check("jedan klik", len(env.backend.clicks()) - clicks_before, 1)
check("pogled ~1 s pred klikom", len(glances(env)), 1)
glance_at = glances(env)[0][1]
check("pogled: kursor je 30-90 px desno od natpisa i na +-6 px visine", (30 <= glance_at[0] - spot[0] <= 90 + 2, abs(glance_at[1] - spot[1]) <= 8), (True, True))
check("natpis je zapamcen", sorted(json.loads((TMP / "ch1.json").read_text(encoding="utf-8"))["layout"]), ["5"])

env = make("ch2")
menu = opened(env)
env.world.garble["Have a Quick Meal"] = "Hv a Qk Mea"
env.world.garble["Grab a Snack"] = "Gr a Snk"
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("lose procitan natpis nadjen preko spiska", (result, env.world.selected), (True, [11]))

env = make("ch3")
menu = opened(env)
env.world.crop_only.add("Have a Quick Meal")
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("natpis koji vidi samo isecak oko klika (uvecano)", (result, env.world.selected), (True, [11]))

env = make("ch4")
menu = opened(env)
clicks_before = len(env.backend.clicks())
result = env.pie.choose(menu, ["Cook Dinner"])
check("natpis u 'More Choices': klik na More pa na natpis", (result, env.world.selected, len(env.backend.clicks()) - clicks_before), (True, [15], 2))
check("pogled samo pred klikom na natpis", len(glances(env)), 1)

env = make("ch5")
menu = opened(env)
clicks_before = len(env.backend.clicks())
result = env.pie.choose(menu, ["More Choices", "Cook Dinner"])
check("'More Choices' u putu je obicna kategorija", (result, env.world.selected, len(env.backend.clicks()) - clicks_before), (True, [15], 2))

env = make("ch6")
menu = opened(env, SIM)
clicks_before = len(env.backend.clicks())
result = env.pie.choose(menu, ["Friendly", "Chat"])
check("kroz 'Friendly': dva klika, izabrana stavka", (result, env.world.selected, len(env.backend.clicks()) - clicks_before), (True, [41], 2))
check("pogled samo pred poslednjim klikom", len(glances(env)), 1)

env = make("ch7")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
cx, cy = env.world.menu["center"]
fx, fy = env.world.slot_center("Cook")
angle, radius = math.degrees(math.atan2(fy - cy, fx - cx)), math.hypot(fx - cx, fy - cy) / GAME.h
env.memory.remember_label(2, 0, angle, radius)
env.memory.remember_label(2, 0, angle + 1, radius)
result = env.pie.choose(menu, ["Cook"])
check("natpis nigde, ali pamcenje ima mesto: klik na pretpostavljeno mesto", (result, env.world.selected), (True, [21]))

env = make("ch8")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
result = env.pie.choose(menu, ["Cook"])
check("bez svega: razlog", (isinstance(result, pie.Failure), result.why, result.retry), (True, "natpis nije nadjen: Cook", True))
check("jedan Esc, meni zatvoren, nista izabrano", (len(presses(env.backend)), env.world.menu, env.world.selected), (1, None, []))

env = make("ch9")
menu = opened(env)
result = env.pie.choose(menu, [])
check("prazan put: neuspeh i meni zatvoren", (isinstance(result, pie.Failure), env.world.menu), (True, None))

# ---------------------------------------------------------------- close / Esc koji otvara meni igre
print("\n== close ==")
env = make("close1")
env.world.esc_opens_game_menu = True
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
result = env.pie.choose(menu, ["Cook"])
check("Esc otvorio meni igre: drugi Esc", (len(presses(env.backend)), env.world.game_menu), (2, False))
check("zapamceno da Esc otvara meni", (env.memory.esc_opens_menu, pie.ClickMemory(TMP / "close1.json").esc_opens_menu), (True, True))
check("meni mete je ipak zatvoren (klik u prazno)", env.world.menu, None)
check("neuspeh je i dalje prijavljen", isinstance(result, pie.Failure), True)

keys_before = len(presses(env.backend))
clicks_before = len(env.backend.clicks())
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
env.pie.choose(menu, ["Cook"])
new_clicks = env.backend.clicks()[clicks_before:]
check("sledece zatvaranje: bez tastera", len(presses(env.backend)) - keys_before, 0)
check("sledece zatvaranje: klik u prazno (sredina, sredina + 0.30 h)", new_clicks[-1], (960, 600 + int(0.30 * GAME.h)))
check("meni zatvoren", env.world.menu, None)

env = make("close2")
check("close bez otvorenog menija: nista", (env.pie.close(), presses(env.backend)), (True, []))
menu = opened(env)
env.world.menu = None     # meni je nestao sam
check("close kad meni vise nije na ekranu: bez Esc-a", (env.pie.close(), presses(env.backend)), (True, []))

# ---------------------------------------------------------------- ulazi
print("\n== ulazi ==")
kinds = {e[0] for backend in BACKENDS for e in backend.events}
check("samo tasteri 'esc', nema char/wheel", ({e[1] for backend in BACKENDS for e in backend.events if e[0] == "key"}, "char" in kinds, "wheel" in kinds),
      ({KEYS["esc"][0]}, False, False))
check("svi klikovi u prozoru igre", all(GAME.contains(x, y) for backend in BACKENDS for x, y in backend.clicks()), True)
check("bilo je klikova", sum(len(backend.clicks()) for backend in BACKENDS) > 10, True)

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
