"""Faza R: ruke i oci - putanja kursora, nalazenje teksta, resavanje prozora (bez igre).

Lazni ekran i lazne ruke: nista ne pomera pravi mis, ne kuca i ne cita pravi ekran.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_hands.py
"""

import logging
import math
import random
import struct
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hands import screen, windows  # noqa: E402
from simsbot.hands.idle import EDGE_MARGIN_PX, Idler  # noqa: E402
from simsbot.hands.input import KEYS, OVERSHOOT_MIN_DISTANCE, PLAYER_QUIET_SECONDS, Hands, HandsStopped, _ease, mouse_path, travel_seconds  # noqa: E402
from simsbot.hands.windows import Target, Task, Typing, WindowHands  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


GAME = screen.Rect(0, 0, 1920, 1200)
CHAR = 9


def line(text, x, y, height=14):
    """Red teksta kakav vraca citanje ekrana: reci sa svojim mestima."""
    words, at = [], x
    for word in text.split():
        width = len(word) * CHAR
        words.append(screen.Word(word, at, y, width, height))
        at += width + CHAR
    return screen.Line(text, words)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeBackend:
    """Lazne ruke: pamte sta su uradile i javljaju laznom prozoru."""

    def __init__(self, clock, ui=None):
        self.clock, self.ui = clock, ui
        self.pos = (300, 300)
        self.exe = "ts4_x64.exe"
        self.events = []
        self.drift_at = None   # posle ovoliko pomeraja "igrac" pomeri mis
        self.leave_at = None   # posle ovoliko pomeraja igra vise nije u prvom planu
        self.moves = 0

    def sleep(self, seconds):
        self.clock.now += seconds

    def now(self):
        return self.clock.now

    def cursor(self):
        return self.pos

    def foreground_exe(self):
        return self.exe

    def move(self, x, y):
        self.moves += 1
        self.pos = (x, y)
        if self.drift_at is not None and self.moves == self.drift_at:
            self.pos = (x + 80, y + 50)
        if self.leave_at is not None and self.moves == self.leave_at:
            self.exe = "opera.exe"

    def button(self, down):
        self.events.append(("down" if down else "up",) + self.pos)
        if down and self.ui is not None:
            self.ui.click(*self.pos)

    def wheel(self, notches):
        self.events.append(("wheel", notches))
        if self.ui is not None:
            self.ui.wheel(self.pos, notches)

    def key(self, scan, down, extended=False):
        if down:
            self.events.append(("key", scan))
            if self.ui is not None:
                self.ui.key(scan)

    def char(self, ch, down):
        if down:
            self.events.append(("char", ch))
            if self.ui is not None:
                self.ui.char(ch)

    def char_scan(self, ch):
        return None

    def clicks(self):
        return [(x, y) for kind, x, y in (e for e in self.events if e[0] == "down")]


class FakePicker:
    """Spisak kao u igri: vidi se 5 redova; recept sa velicinama se na klik rasiri, obican red se bira klikom."""
    TOP, LEFT, RIGHT, ROW, SUB, SHOWN = 440, 580, 1310, 84, 33, 5

    def __init__(self, rows, sizes=None, disabled=()):
        self.rows, self.sizes, self.disabled = list(rows), dict(sizes or {}), set(disabled)
        self.scroll, self.expanded, self.closed, self.picked = 0, None, False, None

    def items(self):
        y, bottom = self.TOP, self.TOP + self.ROW * self.SHOWN
        for name in self.rows[self.scroll:]:
            if y >= bottom:
                break
            yield "row", name, None, y, self.ROW
            y += self.ROW
            if self.expanded == name:
                for label in self.sizes[name]:
                    yield "size", name, label, y, self.SUB
                    y += self.SUB

    def lines(self):
        found = [line("COOK...", 907, 296, 24), line("Name", 686, 419), line("Price", 1232, 419)]
        for kind, name, label, y, height in self.items():
            found.append(line(name, 667, y + 32) if kind == "row" else line(label, 596, y + 9))
        return found

    def click(self, x, y):
        if self.closed or not self.LEFT <= x <= self.RIGHT:
            return
        for kind, name, label, top, height in list(self.items()):
            if top <= y < top + height:
                if name in self.disabled:
                    return
                if kind == "size":
                    self.picked, self.closed = (name, label), True
                elif name in self.sizes:
                    self.expanded = None if self.expanded == name else name
                else:
                    self.picked, self.closed = (name, None), True
                return

    def wheel(self, pos, notches):
        if self.LEFT <= pos[0] <= self.RIGHT and self.TOP <= pos[1] < self.TOP + self.ROW * self.SHOWN:
            self.scroll = max(0, min(len(self.rows) - self.SHOWN, self.scroll - notches))

    def key(self, scan):
        pass

    def char(self, ch):
        pass

    def image(self):
        return None


def text_window_image():
    """Prozor sa poljem za tekst, sa bojama izmerenim na slici iz igre (logs/hands, 07.10.)."""
    image = np.zeros((1200, 1920, 4), dtype=np.uint8)
    image[:, :, :3] = (42, 31, 20)
    image[464:736, 628:1292, :3] = 255                      # prozor
    for y, value in ((567, 176), (568, 202), (569, 227), (570, 245)):
        image[y, 649:1274, :3] = value                      # gornja ivica polja
    for y, value in ((598, 252), (599, 243), (600, 239)):
        image[y, 649:1274, :3] = value                      # slaba donja ivica
    image[627:736, 628:1292, :3] = 186                      # traka sa dugmicima
    for y in range(639, 676):
        image[y, 744:1176, :3] = 254 - (y - 639)            # dugme OK
    for y in range(687, 724):
        image[y, 744:1176, :3] = 254 - (y - 687)            # dugme Cancel
    image[490:512, 895:1025, :3] = (160, 70, 20)            # naslov (tamna slova)
    return image


class FakeTextWindow:
    """Prozor sa poljem za tekst. Tastatura je isprva u konzoli, kao u probi u igri."""

    def __init__(self, initial=""):
        self.value, self.console, self.focus = initial, "", "console"
        self.closed, self.result = False, None
        self._image = text_window_image()

    def lines(self):
        found = [line("LUMI TEST", 893, 490, 22), line("Type a name for the book.", 643, 533),
                 line("OK", 947, 651), line("Cancel", 933, 699)]
        if self.value:
            found.append(line(self.value, 660, 578))
        if self.console:
            found.append(line(self.console, 8, 10))
        return found

    def click(self, x, y):
        if self.closed:
            return
        if 652 <= x <= 1270 and 571 <= y <= 597:
            self.focus = "field"
        elif 744 <= x <= 1176 and 639 <= y <= 675:
            self.result, self.closed = self.value, True
        elif 744 <= x <= 1176 and 687 <= y <= 723:
            self.result, self.closed = None, True

    def wheel(self, pos, notches):
        pass

    def key(self, scan):
        if scan == KEYS["backspace"][0] and self.focus == "field":
            self.value = self.value[:-1]

    def char(self, ch):
        if self.focus == "field":
            self.value += ch
        else:
            self.console += ch

    def image(self):
        return self._image


class FakeEyes:
    def __init__(self, ui):
        self.ui, self.looks = ui, 0

    def look(self, scale=1):
        self.looks += 1
        return windows.View(GAME, self.ui.image(), self.ui.lines())


def setup(ui, seed=7):
    clock = Clock()
    backend = FakeBackend(clock, ui)
    hands = Hands(backend, random.Random(seed))
    solver = WindowHands(hands, FakeEyes(ui), lambda: ui.closed, clock)
    return clock, backend, solver


RECIPES = ["Garden Salad", "Mac and Cheese", "Grilled Cheese", "Rice Cake", "Classic Vanilla Cupcakes",
           "BLT", "Chips and Salsa", "Pancakes", "Fish Tacos", "Scrambled Eggs", "Fruit Parfait", "Chili Con Carne"]
SIZES = {name: ["Single Serving", "Family Size (4)", "Party Size (8)"] for name in RECIPES}

print("\n== putanja kursora ==")
rng = random.Random(1)
path = mouse_path((100, 100), (900, 600), rng)
check("zavrsava tacno na cilju", path[-1][:2], (900, 600))
check("dovoljno koraka za gladak pokret", len(path) >= 40, True)
total = sum(p[2] for p in path)
check("trajanje kao kod coveka (0.4-1.3 s)", 0.4 < total < 1.3, True)
steps = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
check("krene i stane polako, sredina brza", max(steps[:3] + steps[-3:]) < max(steps) / 2, True)
off = max(abs((y - 100) * 800 - (x - 100) * 500) / math.hypot(800, 500) for x, y, _ in path)
check("nije prava linija", off > 3, True)
check("nikad ne luta daleko", off < 150, True)
check("isti cilj - bez pomeraja", mouse_path((5, 5), (5, 6), rng), [(5, 6, 0.0)])
check("dalji cilj traje duze, ali ne srazmerno", [round(travel_seconds(d, random.Random(3)), 2) for d in (50, 500, 1500)],
      sorted(round(travel_seconds(d, random.Random(3)), 2) for d in (50, 500, 1500)))
check("ne srazmerno", travel_seconds(1500, random.Random(3)) < 3 * travel_seconds(50, random.Random(3)), True)

# bez drhtanja: putanja je tacno osnovna kriva (isti nasumici, bez ikakvog odstupanja)
for seed in range(1, 21):
    (sx, sy), (ex, ey) = (100, 100), (900, 600)
    ref_rng = random.Random(seed)
    dist = math.hypot(ex - sx, ey - sy)
    seconds = travel_seconds(dist, ref_rng)
    count = max(6, int(seconds / 0.008))
    bend = min(dist * 0.18, 90.0)
    b1, b2 = ref_rng.uniform(-bend, bend), ref_rng.uniform(-bend, bend) * 0.6
    nx, ny = -(ey - sy) / dist, (ex - sx) / dist
    c1 = (sx + (ex - sx) * 0.3 + nx * b1, sy + (ey - sy) * 0.3 + ny * b1)
    c2 = (sx + (ex - sx) * 0.7 + nx * b2, sy + (ey - sy) * 0.7 + ny * b2)
    base = []
    for i in range(1, count + 1):
        t = _ease(i / count)
        u = 1.0 - t
        base.append((int(round(u ** 3 * sx + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * ex)),
                     int(round(u ** 3 * sy + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * ey))))
    base[-1] = (ex, ey)
    got = mouse_path((sx, sy), (ex, ey), random.Random(seed))
    check(f"glatka putanja seed {seed}: odstupanje od osnovne krive 0", [p[:2] for p in got] == base, True)
    check(f"glatka putanja seed {seed}: iste pauze, isti broj koraka", [p[2] for p in got] == [seconds / count] * count, True)
fast = sum(p[2] for p in mouse_path((100, 100), (900, 600), random.Random(4), slowness=1.0))
slow = sum(p[2] for p in mouse_path((100, 100), (900, 600), random.Random(4), slowness=2.0))
check("slowness=2.0 traje oko dvaput duze", 1.9 < slow / fast < 2.1, True)
check("slowness ne menja kraj", mouse_path((100, 100), (900, 600), random.Random(4), slowness=2.0)[-1][:2], (900, 600))

print("\n== ruke: klik, kucanje, tasteri ==")
clock = Clock()
backend = FakeBackend(clock)
hands = Hands(backend, random.Random(2))
hands.click(800, 500)
check("klik na cilju: pritisak pa otpustanje", backend.events, [("down", 800, 500), ("up", 800, 500)])
check("klik traje (vreme je proslo)", clock.now > 0.3, True)
backend.events.clear()
before = clock.now
hands.type_text("Moja knjiga")
check("slova redom", "".join(e[1] for e in backend.events if e[0] == "char"), "Moja knjiga")
per_char = (clock.now - before) / len("Moja knjiga")
check("ritam kucanja kao kod coveka (0.08-0.35 s po slovu)", 0.08 < per_char < 0.35, True)
backend.events.clear()
hands.press("enter")
hands.press("backspace", 3)
check("tasteri", [e[1] for e in backend.events], [KEYS["enter"][0]] + [KEYS["backspace"][0]] * 3)
backend.events.clear()
hands.scroll(-3)
check("tockic po jedan zarez", backend.events, [("wheel", -1)] * 3)

print("\n== ruke staju kad igra nije u prvom planu ==")
backend = FakeBackend(Clock())
backend.exe = "opera.exe"
hands = Hands(backend, random.Random(2))
check("razlog", hands.ready(), "igra nije u prvom planu (opera.exe)")
for name, action in (("klik", lambda: hands.click(500, 500)), ("kucanje", lambda: hands.type_text("a")),
                     ("taster", lambda: hands.press("enter")), ("tockic", lambda: hands.scroll(-1))):
    try:
        action()
        stopped = False
    except HandsStopped:
        stopped = True
    check(name + " odbijen", (stopped, backend.events), (True, []))
backend = FakeBackend(Clock())
backend.leave_at = 10
hands = Hands(backend, random.Random(2))
try:
    hands.click(1500, 900)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("prebacivanje usred pokreta: staje, bez klika", (stopped, backend.clicks()), ("igra nije u prvom planu (opera.exe)", []))

print("\n== ruke staju kad igrac pomeri mis ==")
backend = FakeBackend(Clock())
backend.drift_at = 12
hands = Hands(backend, random.Random(2))
try:
    hands.click(1500, 900)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("staje, bez klika", (stopped, backend.clicks()), ("igrac je pomerio mis", []))
hands.release()
try:
    hands.click(700, 700)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("release ne prekida pauzu: klik odmah staje", (stopped, backend.clicks()), ("igrac koristi mis", []))
backend.clock.now += PLAYER_QUIET_SECONDS
hands.click(700, 700)
check("posle 10 s mira radi opet", backend.clicks(), [(700, 700)])

print("\n== pauza igraca: staje, nastavlja posle 10 s mira ==")
clock = Clock()
backend = FakeBackend(clock)
hands = Hands(backend, random.Random(2))
signals = []
hands.on_player = signals.append
check("van pauze: watch nista ne menja", (hands.watch(), hands.ready(), signals), (False, None, []))
backend.drift_at = 12
try:
    hands.move_to(1500, 900)
except HandsStopped:
    pass
check("pauza je pocela, on_player(True)", (hands.watch(), signals), (True, [True]))
check("ready: igrac koristi mis", hands.ready(), "igrac koristi mis")
for beat in range(6):                      # mis se i dalje pomera: pauza se produzava
    clock.now += 4.0
    backend.pos = (backend.pos[0] + 5, backend.pos[1])
    hands.watch()
check("mis se pomera 24 s: pauza traje", (hands.ready(), signals), ("igrac koristi mis", [True]))
clock.now += PLAYER_QUIET_SECONDS - 0.5
check("skoro 10 s mira: jos traje", hands.ready(), "igrac koristi mis")
clock.now += 0.5
check("10 s mira: ready je None", (hands.ready(), signals), (None, [True, False]))
hands.click(700, 700)
check("klik opet radi", backend.clicks(), [(700, 700)])
check("posle pauze watch ne radi nista", (hands.watch(), signals), (False, [True, False]))

backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(2))
signals = []
hands.on_player = signals.append
backend.drift_at = 12
try:
    hands.move_to(1500, 900)
except HandsStopped:
    pass
backend.exe = "opera.exe"
backend.clock.now += PLAYER_QUIET_SECONDS + 5
check("mir ali igra nije u prvom planu: pauza traje", (hands.ready(), signals), ("igrac koristi mis", [True]))
backend.exe = "ts4_x64.exe"
check("igra u prvom planu: pauza se zavrsava", (hands.ready(), signals), (None, [True, False]))

print("\n== ruke ne izlaze iz prozora igre ==")
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(2))
hands.bounds = screen.Rect(100, 100, 800, 600)
try:
    hands.click(1200, 300)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("cilj van prozora odbijen", (stopped, backend.moves), ("cilj (1200, 300) je van prozora igre", 0))

print("\n== prelet pa ispravka ==")


class Recorder(FakeBackend):
    """Lazne ruke koje pamte svaku tacku na koju je kursor otisao."""

    def __init__(self, clock):
        super().__init__(clock)
        self.trail = []

    def move(self, x, y):
        self.trail.append((x, y))
        super().move(x, y)


def overshot(trail, start, target):
    """Najdalje (px) koliko je putanja otisla iza cilja duz pravca pokreta."""
    dx, dy = target[0] - start[0], target[1] - start[1]
    d = math.hypot(dx, dy)
    return max(((x - target[0]) * dx + (y - target[1]) * dy) / d for x, y in trail)


def long_click(seed, target=(1500, 900)):
    backend = Recorder(Clock())
    Hands(backend, random.Random(seed)).click(*target)
    return backend


long_target, long_start = (1500, 900), (300, 300)
runs = [long_click(seed) for seed in range(60)]
passed_over = [overshot(b.trail, long_start, long_target) >= 3 for b in runs]
check("dugi klik: prelet u 20-40 % slucajeva (od 60)", 12 <= sum(passed_over) <= 24, True)
check("dugi klik: svaki klik tacno na cilju", all(b.clicks() == [long_target] for b in runs), True)
check("dugi klik: kursor na cilju i pre klika", all(b.trail[-1] == long_target for b in runs), True)
ex = next(b for b, hit in zip(runs, passed_over) if hit)
check("prelet: prelazi cilj najvise 25 + 8 px", overshot(ex.trail, long_start, long_target) <= 26.0, True)

edge300 = (300 + OVERSHOOT_MIN_DISTANCE, 300)
short = [long_click(seed, target=edge300) for seed in range(60)]
check("pokret od tacno 300 px nikad ne preleti", any(overshot(b.trail, long_start, edge300) >= 1 for b in short), False)
near = [long_click(seed, target=(450, 350)) for seed in range(60)]
check("kratki pokret nikad ne preleti", any(overshot(b.trail, long_start, (450, 350)) >= 1 for b in near), False)
check("kratki pokret: klik tacno na cilju", all(b.clicks() == [(450, 350)] for b in near), True)


def move_only(seed, **kwargs):
    backend = Recorder(Clock())
    Hands(backend, random.Random(seed)).move_to(*long_target, **kwargs)
    return backend


flat = [move_only(seed, overshoot=False) for seed in range(60)]
check("overshoot=False nikad ne preleti", any(overshot(b.trail, long_start, long_target) >= 1 for b in flat), False)
check("overshoot=False: kraj na cilju", all(b.pos == long_target for b in flat), True)
slow = move_only(3, slowness=2.0, overshoot=False)
fast = move_only(3, slowness=1.0, overshoot=False)
check("slowness se prosledjuje putanji", len(slow.trail) > 1.8 * len(fast.trail), True)

# sa prozorom: cilj 15 px od ivice, ni jedan pomeraj van bounds (ni kod preleta, ni kod drhtanja)
box = screen.Rect(100, 100, 1300, 900)  # x 100..1399, y 100..999
edge_moves = [((700, 550), (1385, 600)), ((700, 550), (115, 600)), ((1300, 900), (700, 115)),
              ((200, 200), (700, 985)), ((200, 200), (1385, 985)), ((1300, 900), (115, 115))]
inside = {"ok": True, "over": 0, "end": True}
for ti, (start, tgt) in enumerate(edge_moves):
    for seed in range(40):
        backend = Recorder(Clock())
        backend.pos = start
        hands = Hands(backend, random.Random(seed * 10 + ti))
        hands.bounds = box
        hands.click(*tgt)
        inside["ok"] = inside["ok"] and all(box.contains(x, y) for x, y in backend.trail)
        inside["over"] += overshot(backend.trail, start, tgt) >= 3
        inside["end"] = inside["end"] and backend.clicks() == [tgt]
check("uz ivicu: nijedan pomeraj van bounds", inside["ok"], True)
check("uz ivicu: klik uvek tacno na cilju", inside["end"], True)
check("uz ivicu: prelet se i dalje desava", inside["over"] > 0, True)

# polazak van bounds: kursor se ne hvata na ivicu u jednom koraku
backend = Recorder(Clock())
backend.pos = (1500, 50)
hands = Hands(backend, random.Random(5))
hands.bounds = box
hands.move_to(500, 400, overshoot=False)
trail = [(1500, 50)] + backend.trail
check("polazak van bounds: nema skoka na ivicu", max(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(trail, trail[1:])) < 25.0, True)
check("polazak van bounds: staje tacno na cilju", backend.pos, (500, 400))

# igrac pomeri mis (ili igra izgubi prvi plan) tokom preleta
seed = next(sd for sd in range(200) if overshot(long_click(sd).trail, long_start, long_target) >= 3)
trail = long_click(seed).trail
peak = max(range(len(trail)), key=lambda i: (trail[i][0] - long_target[0]) * 1200 + (trail[i][1] - long_target[1]) * 600)
check("prelet postoji u izabranom seed-u", peak < len(trail) - 1, True)
for what in ("drift_at", "leave_at"):
    backend = Recorder(Clock())
    setattr(backend, what, peak + 1)
    hands = Hands(backend, random.Random(seed))
    try:
        hands.click(*long_target)
        stopped = None
    except HandsStopped as exc:
        stopped = str(exc)
    want = "igrac je pomerio mis" if what == "drift_at" else "igra nije u prvom planu (opera.exe)"
    check("prelet, " + what + ": staje bez klika", (stopped, backend.clicks()), (want, []))
    check("prelet, " + what + ": ne dolazi do cilja", long_target in backend.trail, False)

print("\n== nalazenje teksta ==")
lines = [line("COOK...", 907, 296), line("Garden Salad Tomato (0/1) 1 S3", 667, 472), line("Mac and Cheese", 668, 555),
         line("Scram bled Eggs", 668, 640), line("Classic Vanilla", 667, 798), line("Cupcakes", 667, 815),
         line("Should LUMI press OK or Cancel?", 700, 900), line("0K Cancel", 947, 1000), line("No", 100, 100)]
hit = screen.find_text(lines, "Garden Salad")[0]
check("natpis unutar duzeg reda", (hit.text, hit.score, hit.center), ("Garden Salad", 1.0, (721, 479)))
check("rec procitana u dva dela", screen.find_text(lines, "Scrambled Eggs")[0].text, "Scram bled Eggs")
check("dug natpis prelomljen u dva reda", screen.find_text(lines, "Classic Vanilla Cupcakes")[0].text, "Classic Vanilla")
check("nema ga", screen.find_text(lines, "Lobster Thermidor"), [])
check("slican, ali drugi recept se ne mesa", screen.find_text(lines, "Garden Soup"), [])
oks = screen.find_text(lines, "OK")
check("OK procitan kao 0K, na dva mesta", sorted(h.text for h in oks), ["0K", "OK"])
check("kratka rec mora cela", screen.find_text(lines, "Go"), [])
check("kratka rec cela", [h.text for h in screen.find_text(lines, "No")], ["No"])
view = windows.View(GAME, None, lines)
check("dugme: najnize od jednakih", windows.pick(view, Target("OK", button=True)).y, 1000)
check("obican natpis: najvise gore", windows.pick(view, Target("OK")).y, 900)
below = [line("Garden Salad", 667, 472), line("Single Serving", 596, 524), line("BLT", 667, 600), line("Single Serving", 596, 650)]
view = windows.View(GAME, None, below)
check("velicina ispod svog recepta", windows.pick(view, Target("Single Serving", below="BLT")).y, 650)
check("velicina ispod prvog recepta", windows.pick(view, Target("Single Serving", below="Garden Salad")).y, 524)
check("recept se ne vidi - nema ni velicine", windows.pick(view, Target("Single Serving", below="Pancakes")), None)

print("\n== polje za tekst na slici ==")
image = text_window_image()
lettered = text_window_image()
lettered[650:664, 950:966, :3] = (160, 70, 20)       # slova "OK" bas na mestu odakle se krece
for column in range(900, 1016, 9):                   # naslov tacno iznad polja, slova sa razmacima
    lettered[490:512, column:column + 6, :3] = (160, 70, 20)
wordy = text_window_image()
wordy[560:605, 640:1280, :3] = 255                   # bez polja...
for column in range(880, 1040, 9):                   # ...ali sa dva reda teksta jedan iznad drugog
    wordy[520:534, column:column + 6, :3] = (160, 70, 20)
    wordy[575:589, column:column + 6, :3] = (160, 70, 20)
fields = screen.find_text_fields(image, 958, 657)
check("jedno polje iznad dugmeta OK", [(f.top, f.bottom, f.center) for f in fields], [(571, 597, 584)])
plain = text_window_image()
plain[560:605, 640:1280, :3] = 255
check("prozor bez polja", screen.find_text_fields(plain, 958, 657), [])
check("dugme van slike", screen.find_text_fields(image, 5000, 657), [])
check("pocetak na slovu natpisa dugmeta", [f.center for f in screen.find_text_fields(lettered, 958, 657)], [584])
check("red teksta iznad praznine nije polje", screen.find_text_fields(wordy, 958, 657), [])
two = text_window_image()
for y, value in ((517, 176), (518, 202), (519, 227), (520, 245), (548, 252), (549, 243), (550, 239)):
    two[y, 649:1274, :3] = value
two[490:512, 895:1025, :3] = 255
check("dva polja, od donjeg navise", [f.center for f in screen.find_text_fields(two, 958, 657)], [584, 534])
check("tekst u polju", [l.text for l in screen.lines_in_band([line("Lumi", 660, 578), line("OK", 947, 651)], 566, 601)], ["Lumi"])

print("\n== sta se promenilo na slici ==")
a = np.zeros((200, 300, 4), dtype=np.uint8)
b = a.copy()
b[100:140, 200:260, :3] = 200
spots = screen.changed_spots(a, b)
check("jedno mesto", [(s[0], s[1], s[2], s[3]) for s in spots], [(200, 96, 64, 48)])
check("ignorise ono sto se samo krece", screen.changed_spots(a, b, ignore=screen.moving_mask(a, b)), [])

print("\n== slika za pregled (PNG) ==")
picture = np.zeros((20, 30, 4), dtype=np.uint8)
picture[:, :, 0] = 255
target = Path(tempfile.mkdtemp()) / "a" / "shot.png"
screen.save_png(target, picture, [(15, 10)])
data = target.read_bytes()
check("PNG zaglavlje i velicina", (data[:8], struct.unpack(">II", data[16:24])), (b"\x89PNG\r\n\x1a\n", (30, 20)))
raw = zlib.decompress(data[data.index(b"IDAT") + 4:-16])
check("plava slika, crven krstic na mestu klika", (tuple(raw[1:4]), tuple(raw[10 * 91 + 1 + 15 * 3:10 * 91 + 4 + 15 * 3])),
      ((0, 0, 255), (255, 0, 0)))

print("\n== spisak: jedan klik bira ==")
ui = FakePicker(["Grilled Cheese", "Mac and Cheese", "Scrambled Eggs", "Fruit Salad"])
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Scrambled Eggs")], rows=ui.rows))
check("izabran", (result.ok, ui.picked), (True, ("Scrambled Eggs", None)))
check("jedan klik, na tom redu", (len(backend.clicks()), 440 + 2 * 84 <= backend.clicks()[0][1] < 440 + 3 * 84), (1, True))
check("koraci", result.steps, ["klik \"Scrambled Eggs\" (%d, %d)" % backend.clicks()[0]])

print("\n== recept: klik rasiri, pa se bira velicina ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Garden Salad"), Target("Family Size (4)", below="Garden Salad")], rows=RECIPES))
check("izabrano", (result.ok, ui.picked), (True, ("Garden Salad", "Family Size (4)")))
check("dva klika", len(backend.clicks()), 2)

print("\n== recept nize na spisku: skroluje do njega ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Fish Tacos"), Target("Single Serving", below="Fish Tacos")], rows=RECIPES))
check("izabrano", (result.ok, ui.picked), (True, ("Fish Tacos", "Single Serving")))
wheel = [e[1] for e in backend.events if e[0] == "wheel"]
check("skrolovao nadole", (len(wheel) >= 3, set(wheel)), (True, {-1}))
check("kursor je pre skrola na spisku", backend.events.index(("wheel", -1)) == 0, True)

print("\n== recept iznad vidljivog dela: skroluje nagore ==")
ui = FakePicker(RECIPES, SIZES)
ui.scroll = 7
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Mac and Cheese"), Target("Party Size (8)", below="Mac and Cheese")], rows=RECIPES))
check("izabrano", (result.ok, ui.picked), (True, ("Mac and Cheese", "Party Size (8)")))
check("skrolovao nagore", {e[1] for e in backend.events if e[0] == "wheel"}, {1})

print("\n== nema ga na spisku: neuspeh, bez klika ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Lobster Thermidor")], rows=RECIPES))
check("neuspeh sa razlogom", (result.ok, result.why, result.stopped), (False, "\"Lobster Thermidor\" nije nadjen na ekranu", False))
check("nista nije kliknuto", (backend.clicks(), ui.picked), ([], None))

print("\n== klik ne zatvara prozor (zabranjen red): neuspeh ==")
ui = FakePicker(["Grilled Cheese", "Mac and Cheese"], disabled={"Mac and Cheese"})
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Mac and Cheese")], rows=ui.rows))
check("neuspeh", (result.ok, result.why), (False, "prozor je ostao otvoren"))
check("cekao je da mod javi", clock.now >= windows.CLOSE_WAIT_SECONDS, True)

print("\n== igrac uzme mis usred posla ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
backend.drift_at = 15
result = solver.solve(Task(clicks=[Target("Rice Cake")], rows=RECIPES))
check("ruke stale, nista izabrano", (result.ok, result.stopped, result.why, ui.picked),
      (False, True, "ruke su stale: igrac je pomerio mis", None))

print("\n== citanje spiska dok LUMI odlucuje ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
solver.browse(RECIPES, lambda: True, 6.0, 20.0)
check("traje bar zadato vreme", 6.0 <= clock.now < 8.0, True)
check("ne klikce", (backend.clicks(), ui.closed, ui.expanded), ([], False, None))
check("kursor je bio na spisku", 580 <= backend.pos[0] <= 1310 and 440 <= backend.pos[1] <= 860, True)
check("skrolovao da vidi ostale", ui.scroll > 0, True)
ui = FakePicker(RECIPES[:4])
clock, backend, solver = setup(ui)
solver.browse(RECIPES[:4], lambda: False, 2.0, 5.0)
check("ceka odluku najvise zadato", 5.0 <= clock.now < 6.0, True)
check("kratak spisak se ne skroluje", [e for e in backend.events if e[0] == "wheel"], [])
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
decided = []
solver.browse(RECIPES, lambda: clock.now > 9.0, 3.0, 30.0)
check("staje kad odluka stigne", 9.0 < clock.now < 10.5, True)
result = solver.solve(Task(clicks=[Target("Garden Salad"), Target("Single Serving", below="Garden Salad")], rows=RECIPES))
check("posle citanja nadje i recept sa vrha", (result.ok, ui.picked), (True, ("Garden Salad", "Single Serving")))

print("\n== polje za tekst: klik u polje, pa kucanje ==")
ui = FakeTextWindow()
clock, backend, solver = setup(ui)
task = Task(typing=[Typing("Moja knjiga")], clicks=[Target("OK", button=True)])
result = solver.solve(task)
check("ukucano i potvrdjeno", (result.ok, ui.result), (True, "Moja knjiga"))
check("nista nije otislo u konzolu", ui.console, "")
first_click = backend.events.index(next(e for e in backend.events if e[0] == "down"))
first_char = backend.events.index(next(e for e in backend.events if e[0] == "char"))
check("prvo klik u polje, pa slova", first_click < first_char, True)
check("klik je u polju", 571 <= backend.clicks()[0][1] <= 597 and 652 <= backend.clicks()[0][0] <= 1270, True)
check("koraci", [s.split(" (")[0] for s in result.steps], ["klik u polje", "ukucano \"Moja knjiga\"", "klik \"OK\""])

print("\n== polje vec ima tekst: prvo ga obrise ==")
ui = FakeTextWindow(initial="Staro ime")
clock, backend, solver = setup(ui)
result = solver.solve(Task(typing=[Typing("Novo")], clicks=[Target("OK", button=True)]))
check("samo novi tekst", (result.ok, ui.result), (True, "Novo"))

print("\n== tekst se ne vidi u polju: ne potvrdjuje ==")
ui = FakeTextWindow()
ui.click = lambda x, y: None  # klik ne prebacuje tastaturu u polje
clock, backend, solver = setup(ui)
result = solver.solve(Task(typing=[Typing("Moja knjiga")], clicks=[Target("OK", button=True)]))
check("neuspeh, prozor ostaje modu", (result.ok, ui.closed), (False, False))
check("razlog", result.why.startswith("ukucani tekst se ne vidi u polju"), True)

print("\n== prozor sa dugmicima ==")


class FakeButtons(FakeTextWindow):
    def lines(self):
        return [line("Should LUMI press OK or Cancel?", 700, 560), line("OK", 947, 651), line("Cancel", 933, 699)]


ui = FakeButtons()
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Cancel", button=True)]))
check("kliknuto pravo dugme, ne tekst koji ga pominje", (result.ok, ui.result, 687 <= backend.clicks()[0][1] <= 723), (True, None, True))

print("\n== lutanje dok nema posla ==")
INSET = screen.Rect(GAME.x + EDGE_MARGIN_PX, GAME.y + EDGE_MARGIN_PX, GAME.w - 2 * EDGE_MARGIN_PX, GAME.h - 2 * EDGE_MARGIN_PX)


def make_idler(seed, area=lambda: GAME):
    """Lazne ruke + Idler; calls pamti svaki move_to (odakle, kamo, slowness, overshoot)."""
    clock = Clock()
    backend = Recorder(clock)
    hands = Hands(backend, random.Random(seed))
    calls = []
    original = hands.move_to

    def spy(x, y, slowness=1.0, overshoot=True):
        calls.append((backend.cursor(), (x, y), slowness, overshoot))
        original(x, y, slowness=slowness, overshoot=overshoot)

    hands.move_to = spy
    return clock, backend, hands, Idler(hands, area), calls


def idle_for(clock, backend, idler, seconds):
    end = clock.now + seconds
    waits = []
    while clock.now < end:
        waits.append(idler.step())
        backend.sleep(waits[-1])
    return waits


summary = {"clicks": 0, "outside": 0, "moves": [], "short": [], "slow": [], "waits": [], "moved_between": 0}
for seed in range(12):
    clock, backend, hands, idler, calls = make_idler(seed)
    summary["waits"] += idle_for(clock, backend, idler, 600.0)
    summary["clicks"] += len(backend.events)
    summary["outside"] += sum(not INSET.contains(x, y) for x, y in backend.trail)
    summary["moves"].append(len(calls))
    summary["slow"] += [(c[2], c[3]) for c in calls]
    summary["short"] += [math.hypot(c[1][0] - c[0][0], c[1][1] - c[0][1]) for c in calls]
check("lutanje 600 s: ni klik, ni tockic, ni taster, ni slovo", summary["clicks"], 0)
check("svaki polozaj unutar prozora uvucenog 60 px", summary["outside"], 0)
check("broj pokreta u 600 s je 10-30 (svaki seed)", all(10 <= n <= 30 for n in summary["moves"]), True)
check("pokret sporiji 1.4-2.0 puta, bez preleta", all(1.4 <= sl <= 2.0 and not over for sl, over in summary["slow"]), True)
check("nijedan pomeraj kraci od 20 px (nema sitnog pomeranja)", min(summary["short"]) >= 20.0, True)
check("svaki korak vraca pozitivno cekanje", min(summary["waits"]) > 0, True)

# posle pokreta kursor stoji: izmedju dva pokreta nijedan move, a pokreti su na 20-60 s
for seed in range(6):
    clock, backend, hands, idler, calls = make_idler(seed)
    starts, still = [], []
    end = clock.now + 600.0
    while clock.now < end:
        before_moves, before_time = backend.moves, clock.now
        wait = idler.step()
        if backend.moves > before_moves:
            starts.append(before_time)
        elif starts:
            still.append(backend.moves == before_moves)
        backend.sleep(wait)
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    check(f"seed {seed}: izmedju pokreta kursor ne pomera ni piksel", all(still) and len(still) > 100, True)
    check(f"seed {seed}: pokret na svakih 20-60 s", all(20.0 <= g <= 62.0 for g in gaps) and len(gaps) >= 9, True)
firsts = []
for seed in range(12):
    clock, backend, hands, idler, calls = make_idler(seed)
    idle_for(clock, backend, idler, 19.5)
    firsts.append(backend.moves)
check("prvi pokret tek posle bar 20 s", firsts, [0] * 12)

clock, backend, hands, idler, calls = make_idler(1)
backend.exe = "opera.exe"
waits = idle_for(clock, backend, idler, 60.0)
check("igra nije u prvom planu: nijedan pomeraj", (backend.moves, set(waits)), (0, {0.5}))
clock, backend, hands, idler, calls = make_idler(1, area=lambda: None)
waits = idle_for(clock, backend, idler, 60.0)
check("nema prozora igre: nijedan pomeraj", (backend.moves, set(waits)), (0, {0.5}))

clock, backend, hands, idler, calls = make_idler(3)
while backend.moves == 0:
    backend.sleep(idler.step())
backend.pos = (backend.pos[0] + 150, backend.pos[1] + 90)   # igrac uzme mis
moves_then = backend.moves
paused_at = clock.now
while not hands.watch() and clock.now < paused_at + 40:
    paused_at = clock.now          # pauza pocinje na pocetku koraka koji vidi tudji pokret
    backend.sleep(idler.step())
check("posle tudjeg pokreta ruke stanu bez ijednog pomeraja", (hands.watch(), backend.moves), (True, moves_then))
while hands.watch() and clock.now < paused_at + 60:
    backend.sleep(idler.step())
check("pauza traje najmanje 10 s mira", 10.0 <= clock.now - paused_at < 11.5, True)
check("za to vreme nijedan pomeraj", backend.moves, moves_then)
idle_for(clock, backend, idler, 90.0)
check("posle mira lutanje nastavlja", backend.moves > moves_then, True)

# kursor vec stoji uz ivicu (izmedju ivice i uvlake): prvi pokret ulazi glatko, bez skoka
biggest, started = 0.0, 0
for seed in range(8):
    for start in ((960, 1190), (30, 540), (1900, 600)):
        clock, backend, hands, idler, calls = make_idler(seed)
        backend.pos = start
        idle_for(clock, backend, idler, 90.0)
        started += backend.moves > 0
        trail = [start] + backend.trail
        biggest = max([biggest] + [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(trail, trail[1:])])
check("start uz ivicu prozora: ruke se pokrenu", started, 24)
check("start uz ivicu prozora: najveci korak < 25 px", biggest < 25.0, True)

# kursor van prozora igre (drugi monitor): ruke ga ne diraju
for start in ((2500, 500), (-300, 400), (960, 1250)):
    clock, backend, hands, idler, calls = make_idler(2)
    backend.pos = start
    waits = idle_for(clock, backend, idler, 60.0)
    check("kursor van prozora %s: nijedan pomeraj" % (start,), (backend.moves, calls, set(waits)), (0, [], {0.5}))

print("\n== jedna nit za ruke ==")
worker = windows.HandsWorker()
done = threading.Event()
got = []
gate = threading.Event()
worker.submit(lambda: (gate.wait(5), "prvi")[1], lambda result, error: got.append((result, error)))
worker.submit(lambda: 1 / 0, lambda result, error: (got.append((result, type(error).__name__)), done.set()))
check("zauzet dok radi", worker.busy, True)
gate.set()
done.wait(5)
check("poslovi redom, greska ne gasi nit", got, [("prvi", None), (None, "ZeroDivisionError")])
check("slobodan posle", worker.busy, False)

print("\n== ruke lutaju dok nema posla (prave niti) ==")
windows.IDLE_FIRST_WAIT = 0.05      # kratka cekanja za test
stamps = []
worker = windows.HandsWorker(idle=lambda: (stamps.append(time.monotonic()), 0.02)[1])
time.sleep(0.5)
check("idle se zove dok nema posla", len(stamps) >= 5, True)
check("busy je False dok samo luta", worker.busy, False)
started, finished, after = [], threading.Event(), []


def slow_job():
    started.append(time.monotonic())
    seen = len(stamps)
    time.sleep(0.2)
    after.append(len(stamps) - seen)
    return "gotov"


got = []
worker.submit(slow_job, lambda result, error: (got.append((result, error)), finished.set()))
check("busy dok posao traje", worker.busy, True)
finished.wait(5)
check("posao se izvrsio, lutanje ne ulazi usred njega", (got, after), ([("gotov", None)], [0]))
check("busy je False posle posla", worker.busy, False)
count = len(stamps)
time.sleep(0.3)
check("lutanje se nastavlja posle posla", len(stamps) > count, True)

slow_step = []
worker = windows.HandsWorker(idle=lambda: (slow_step.append(time.monotonic()), time.sleep(0.3), 0.02)[2])
while not slow_step:
    time.sleep(0.01)
submitted, begun, finished = time.monotonic(), [], threading.Event()
worker.submit(lambda: begun.append(time.monotonic()), lambda result, error: finished.set())
finished.wait(5)
check("posao pocinje cim se zavrsi tekuci korak lutanja", begun[0] - submitted < 0.45, True)

calls_failing, finished = [], threading.Event()


def failing_idle():
    calls_failing.append(1)
    raise ValueError("lutanje puklo")


class Collect(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


collected = Collect()
windows.log.addHandler(collected)
worker = windows.HandsWorker(idle=failing_idle)
time.sleep(0.3)
worker.submit(lambda: "radi", lambda result, error: (got.append((result, error)), finished.set()))
finished.wait(5)
check("greska u lutanju ne gasi nit", (len(calls_failing) >= 1, got[-1]), (True, ("radi", None)))
check("ista greska u lutanju se javlja jednom", (len(calls_failing) >= 3, len(collected.records)), (True, 1))
windows.log.removeHandler(collected)
windows.IDLE_FIRST_WAIT = 1.0

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
