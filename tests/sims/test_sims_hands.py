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
sys.path.insert(0, str(Path(__file__).parent))

from simsbot.hands import screen, windows  # noqa: E402
from simsbot.hands.idle import EDGE_MARGIN_PX, Idler  # noqa: E402
from simsbot.hands.input import (CORRECTION_SLOWNESS, HURRY_MIN_PACE, KEYS, OVERSHOOT_MIN_DISTANCE,  # noqa: E402
                                 PLAYER_QUIET_SECONDS, SWING_MIN_DISTANCE, TEMPO, Hands, HandsStopped, base_seconds,
                                 mouse_path, travel_seconds)
from simsbot.hands.windows import Target, Task, Typing, WindowHands  # noqa: E402
from hands_fakes import (CHAR, GAME, RECIPES, SIZES, Clock, FakeBackend, FakeEyes, FakePicker,  # noqa: E402
                         FakeTextWindow, line, setup, text_window_image)

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))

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


def turns(points, spacing=4.0, limit=45.0):
    """Koliko puta putanja naglo promeni smer (vise od `limit` stepeni) - mera drhtanja.

    Tacke se prvo prorede na razmak `spacing` px, da zaokruzivanje na piksel ne izgleda kao skretanje.
    """
    kept = [points[0]]
    for p in points[1:]:
        if math.hypot(p[0] - kept[-1][0], p[1] - kept[-1][1]) >= spacing:
            kept.append(p)
    count = 0
    for a, b, c in zip(kept, kept[1:], kept[2:]):
        v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
        count += math.degrees(math.acos(max(-1.0, min(1.0, cos)))) > limit
    return count


# bez drhtanja (R2.2d): nijedan nagli zaokret unutar jednog poteza, ni sa zastojem; brojac hvata pravo drhtanje
smooth = [turns([(100, 100)] + [p[:2] for p in mouse_path((100, 100), end, random.Random(seed), pause=pause)])
          for seed in range(40) for end in ((900, 600), (130, 700), (400, 120)) for pause in (0.0, 0.2)]
check("bez drhtanja: 240 putanja, nijedan zaokret > 45 stepeni", max(smooth), 0)
shake = [(round(x - 0.53 * (2 if i % 2 else -2)), round(y + 0.85 * (2 if i % 2 else -2)))   # +-2 px poprecno
         for i, (x, y, _) in enumerate(mouse_path((100, 100), (900, 600), random.Random(1)))]
check("brojac zaokreta hvata drhtanje (+-2 px poprecno)", turns([(100, 100)] + shake) > 10, True)
# oblik i brzina se razlikuju od putanje do putanje (isti polazak i cilj)
shapes, peaks = set(), []
for seed in range(30):
    got = mouse_path((100, 100), (900, 600), random.Random(seed))
    offs = [((y - 100) * 800 - (x - 100) * 500) / math.hypot(800, 500) for x, y, _ in got]
    widest = max(range(len(offs)), key=lambda i: abs(offs[i]))
    shapes.add((round(offs[widest] / 5), round(widest / len(offs) * 10)))
    moved = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(got, got[1:])]
    peaks.append(max(range(len(moved)), key=moved.__getitem__) / len(moved))
check("oblik krive se razlikuje (30 putanja, bar 20 razlicitih)", len(shapes) >= 20, True)
check("najbrzi deo pokreta nije uvek na istom mestu", max(peaks) - min(peaks) >= 0.1, True)
# zastoj na pola puta: kursor uspori do stajanja, zastane, pa nastavi; trajanje je duze bas za zastoj
plain = mouse_path((100, 100), (900, 600), random.Random(7))
paused = mouse_path((100, 100), (900, 600), random.Random(7), pause=0.2)
stop = max(range(len(paused)), key=lambda i: paused[i][2])
check("zastoj: jedno cekanje od 0.2 s vise", round(sum(p[2] for p in paused) - sum(p[2] for p in plain), 3), 0.2)
check("zastoj je oko pola puta", 0.35 <= stop / len(paused) <= 0.65, True)
moved = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(paused, paused[1:])]
check("pred zastojem i posle njega kursor ide polako", max(moved[stop - 2:stop + 1]) < max(moved) / 3, True)
check("zastoj ne menja kraj", paused[-1][:2], (900, 600))
check("ispravka (curve=0) je prava linija",
      max(abs((y - 100) * 300 - (x - 100) * 40) / math.hypot(300, 40)
          for x, y, _ in mouse_path((100, 100), (400, 140), random.Random(2), curve=0.0)) <= 1.0, True)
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

print("\n== drzanje tastera (kamera strelicama) ==")
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(1))
t0 = backend.clock.now
hands.hold("right", 0.4)
check("pritisnut, drzan ~0.4 s, pa pusten", ([e for e in backend.events if e[0] == "key"], backend.released, round(backend.clock.now - t0, 2)),
      ([("key", KEYS["right"][0])], [KEYS["right"][0]], 0.4))
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(1))
original_sleep = backend.sleep


def leave_game(seconds):
    original_sleep(seconds)
    backend.exe = "opera.exe"


backend.sleep = leave_game
try:
    hands.hold("up", 1.0)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("igra izgubi prvi plan usred drzanja: staje, a taster je pusten", (stopped, backend.released),
      ("igra nije u prvom planu (opera.exe)", [KEYS["up"][0]]))
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(1))
original_sleep = backend.sleep


def player_moves(seconds):
    original_sleep(seconds)
    backend.pos = (backend.pos[0] + 90, backend.pos[1])


backend.sleep = player_moves
try:
    hands.hold("down", 1.0)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("igrac pomeri mis usred drzanja: staje, taster pusten", (stopped, backend.released), ("igrac je pomerio mis", [KEYS["down"][0]]))
backend = FakeBackend(Clock())
backend.exe = "opera.exe"
hands = Hands(backend, random.Random(1))
try:
    hands.hold("left", 0.3)
    stopped = None
except HandsStopped:
    stopped = True
check("igra nije napred: taster se ni ne pritisne", (stopped, backend.events, backend.released), (True, [], []))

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

print("\n== kursor skoci odmah posle klika ruku (igra otvori meni): nije igrac ==")
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(2))
hands.click(800, 600)
backend.pos = (960, 600)            # igra pomeri kursor kad otvori podmeni
hands.click(1000, 650)
check("ruke nastavljaju i kliknu", (backend.clicks()[-1], hands.player_paused), ((1000, 650), False))
backend.clock.now += 2.0
backend.pos = (500, 500)            # posle 2 s: to je igrac
try:
    hands.click(900, 700)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("kasniji skok je igrac", (stopped, hands.last_jump), ("igrac je pomerio mis", ((1000, 650), (500, 500))))
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(2))
hands.click(800, 600)
hands.release()
hands.keep_watch()
backend.pos = (100, 100)
try:
    hands.click(900, 700)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("posle zavrsenog posla skok odmah posle klika ne vazi", stopped, "igrac je pomerio mis")

print("\n== prekidac korisnika: ruke staju dok je ukljucen ==")
hands = Hands(FakeBackend(Clock()), random.Random(3))
check("bez prekidaca ruke smeju", hands.ready(), None)
hands.operator_hold = True
check("prekidac zaustavlja ruke", hands.ready(), "zaustavio korisnik")
try:
    hands.move_to(1500, 900)
    stopped = None
except HandsStopped as exc:
    stopped = str(exc)
check("pokret za vreme prekidaca staje", stopped, "zaustavio korisnik")
hands.operator_hold = False
check("posle prekidaca ruke opet smeju", hands.ready(), None)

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

print("\n== pocetak: ruke krecu u pauzi igraca ==")
backend = FakeBackend(Clock())
hands = Hands(backend, random.Random(2))
hands.start_paused()
check("odmah posle pokretanja: pauza", (hands.player_paused, hands.ready()), (True, "igrac koristi mis"))
backend.clock.now += 3.0
backend.pos = (backend.pos[0] + 40, backend.pos[1] + 10)   # igrac prelazi u igru
hands.watch()
backend.clock.now += PLAYER_QUIET_SECONDS - 1
check("mis se pomerio: 10 s se broji ispocetka", hands.ready(), "igrac koristi mis")
backend.clock.now += 1
check("10 s mira posle pomeranja: ruke krecu", (hands.ready(), hands.player_paused), (None, False))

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
check("dugi klik: prelet u 10-33 % slucajeva (od 60; redji od zamaha)", 6 <= sum(passed_over) <= 20, True)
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

print("\n== ljudski kursor: zamah, ispravke, tempo, zastoj (R2.2d) ==")


class Timed(Recorder):
    """Pamti i kada je kursor stigao u svaku tacku i kada je pritisnut taster."""

    def __init__(self, clock):
        super().__init__(clock)
        self.times, self.pressed = [], []

    def move(self, x, y):
        super().move(x, y)
        self.times.append(self.clock.now)

    def button(self, down):
        if down:
            self.pressed.append(self.clock.now)
        super().button(down)


def gesture(seed, target=(1500, 900), start=(300, 300), click=True, **kwargs):
    """Jedan pokret (klik ili move_to) uz spisak poteza: (kraj, sekundi, curve, pause, pocetak) svakog _travel."""
    backend = Timed(Clock())
    backend.pos = start
    hands = Hands(backend, random.Random(seed))
    legs = []
    original = hands._travel

    def travel(end, seconds, curve=1.0, pause=0.0):
        legs.append((end, seconds, curve, pause, backend.clock.now))
        original(end, seconds, curve=curve, pause=pause)

    hands._travel = travel
    hands.trace = []
    if click:
        hands.click(*target, **kwargs)
    else:
        hands.move_to(*target, **kwargs)
    return backend, hands, legs


gestures = [gesture(seed) for seed in range(120)]
swings = [(b, h, legs) for b, h, legs in gestures if legs[0][2] == 1.0 and len(legs) >= 2
          and overshot([legs[0][0]], long_start, long_target) < 0]
check("klik: svaki tacno na cilju (120)", all(b.clicks() == [long_target] for b, _, _ in gestures), True)
check("klik: kursor je na cilju pre klika", all(b.trail[-1] == long_target for b, _, _ in gestures), True)
check("zamah sa ispravkama je obican slucaj (bar 2/3)", len(swings) >= 80, True)
dx, dy = long_target[0] - long_start[0], long_target[1] - long_start[1]
dist = math.hypot(dx, dy)
reach = [((s[0] - long_start[0]) * dx + (s[1] - long_start[1]) * dy) / dist ** 2 for s in (legs[0][0] for _, _, legs in swings)]
aside = [abs((s[1] - long_start[1]) * dx - (s[0] - long_start[0]) * dy) / dist for s in (legs[0][0] for _, _, legs in swings)]
check("zamah stane na 85-97 % puta", 0.845 <= min(reach) and max(reach) <= 0.975, True)
check("zamah stane 3-12 px u stranu", 2.0 <= min(aside) and max(aside) <= 13.0, True)
check("mesto stajanja zamaha se razlikuje", len({legs[0][0] for _, _, legs in swings}) >= 0.9 * len(swings), True)
fixes = [len(legs) - 1 for _, _, legs in swings]
check("posle zamaha 1 ili 2 ispravke (obe se desavaju)", (set(fixes), min(fixes.count(1), fixes.count(2)) >= 10), ({1, 2}, True))


def speeds(backend, legs, start):
    """Brzina (px/s) svakog poteza: put od kraja proslog poteza do svog kraja, kroz vreme do sledeceg poteza."""
    out, here = [], start
    stamps = [leg[4] for leg in legs] + [backend.times[-1]]
    for leg, (t0, t1) in zip(legs, zip(stamps, stamps[1:])):
        out.append(math.hypot(leg[0][0] - here[0], leg[0][1] - here[1]) / max(t1 - t0, 1e-9))
        here = leg[0]
    return out


slow_fixes = []
for b, _, legs in swings:
    first, *rest = speeds(b, legs, long_start)
    slow_fixes += [speed < first / 2 for speed in rest]
check("ispravke su spore (manje od pola brzine zamaha) i skoro prave",
      (all(slow_fixes), all(leg[2] < 1.0 for _, _, legs in swings for leg in legs[1:])), (True, True))
durations = [b.times[-1] for b, _, _ in gestures]
check("trajanje pokreta se razlikuje (najduzi bar 1.6x najkraci)", max(durations) / min(durations) >= 1.6, True)
paused = sum(legs[0][3] > 0 for _, _, legs in gestures)
check("zastoj na pola puta oko 1 u 6 (120 pokreta: 8-35)", 8 <= paused <= 35, True)
check("zastoj traje 0.1-0.3 s", all(0.1 <= legs[0][3] <= 0.3 for _, _, legs in gestures if legs[0][3] > 0), True)
waits = [b.pressed[0] - b.times[-1] for b, _, _ in gestures]
check("oklevanje pred klikom 0.05-0.4 s, razlicito",
      (min(waits) >= 0.05, max(waits) <= 0.4, max(waits) - min(waits) > 0.2), (True, True, True))
check("bez drhtanja: najvise 3 zaokreta po pokretu (samo izmedju poteza)",
      max(turns([long_start] + b.trail) for b, _, _ in gestures) <= 3, True)
check("trace ima svaku tacku kroz koju je kursor prosao", all(h.trace == b.trail for b, h, _ in gestures), True)
loose = [gesture(seed, click=False, precise=False, overshoot=False) for seed in range(20)]
check("precise=False (lutanje, pogled): jedan potez, tacno na cilj",
      (all(len(legs) == 1 for _, _, legs in loose), all(b.pos == long_target for b, _, _ in loose)), (True, True))
tiny = [gesture(seed, target=(300 + SWING_MIN_DISTANCE - 2, 300)) for seed in range(20)]
check("kratak pokret (< SWING_MIN_DISTANCE): jedan potez", all(len(legs) == 1 for _, _, legs in tiny), True)
# igrac uzme mis (ili igra izgubi prvi plan) tokom ispravki posle zamaha: ruke staju, bez klika
backend, _, legs = swings[0]
swing_moves = backend.trail.index(legs[0][0]) + 1          # pomeraji do kraja zamaha
for what in ("drift_at", "leave_at"):
    stopped_backend = Timed(Clock())
    stopped_backend.pos = long_start
    setattr(stopped_backend, what, swing_moves + 2)
    try:
        Hands(stopped_backend, random.Random(gestures.index(swings[0]))).click(*long_target)
        stopped = None
    except HandsStopped as exc:
        stopped = str(exc)
    want = "igrac je pomerio mis" if what == "drift_at" else "igra nije u prvom planu (opera.exe)"
    check("tokom ispravke, " + what + ": staje bez klika", (stopped, stopped_backend.clicks()), (want, []))
# uz ivicu prozora: ni zamah ni ispravke ne izlaze iz bounds
edge_ok = True
for seed in range(40):
    backend = Timed(Clock())
    backend.pos = (700, 550)
    hands = Hands(backend, random.Random(seed))
    hands.bounds = box_edge = screen.Rect(100, 100, 1300, 900)
    hands.click(1395, 104)
    edge_ok = edge_ok and all(box_edge.contains(x, y) for x, y in backend.trail) and backend.clicks() == [(1395, 104)]
check("cilj u uglu prozora: sve tacke unutra, klik na cilju", edge_ok, True)

print("\n== pokret sa rokom (move_to budget) ==")
# Korak trazenja ne sme da pocne ako ne staje u svoj rok: pokret sa budget-om ili stane u njega (brze: zamah i
# jedna ispravka, bez zastoja), ili se ne pocinje (False, kursor se ne pomera).
roomy = [gesture(seed, click=False) for seed in range(30)]
roomy_budget = [gesture(seed, click=False, budget=100.0) for seed in range(30)]
check("dovoljan rok: isti pokret kao bez roka (isti potezi i vreme)",
      all(a.trail == b.trail and a.times == b.times for (a, _, _), (b, _, _) in zip(roomy, roomy_budget)), True)
FASTEST = TEMPO[0] * CORRECTION_SLOWNESS[0] * 0.85      # najbrza obicna ispravka, puta osnovno vreme
budget_ok, squeezed, refused, slow_enough = True, 0, 0, True
for seed in range(120):
    budget = 0.25 + (seed % 12) * 0.08                  # 0.25-1.13 s; obican pokret od ~1300 px traje ~0.6-1.6 s
    backend = Timed(Clock())
    backend.pos = long_start
    hands = Hands(backend, random.Random(seed))
    hands.trace = []
    legs = []
    original = hands._travel

    def travel(end, seconds, curve=1.0, pause=0.0, legs=legs, original=original, backend=backend):
        legs.append((end, seconds, pause, backend.cursor()))
        original(end, seconds, curve=curve, pause=pause)

    hands._travel = travel
    moved = hands.move_to(*long_target, budget=budget)
    if not moved:
        refused += 1
        budget_ok = budget_ok and backend.trail == [] and backend.pos == long_start and backend.clock.now == 0.0
        continue
    budget_ok = budget_ok and backend.clock.now <= budget + 1e-9 and backend.pos == long_target and hands.trace == backend.trail
    if len(legs) == 2 and all(leg[2] == 0.0 for leg in legs):
        squeezed += 1
    slow_enough = slow_enough and all(
        leg[1] >= min(HURRY_MIN_PACE, FASTEST) * base_seconds(math.hypot(leg[0][0] - leg[3][0], leg[0][1] - leg[3][1])) - 1e-9
        for leg in legs)
check("sa rokom: pokret se zavrsi do roka, tacno na cilju, trace ima svaku tacku (ili se ne pocinje: ni jedan pomeraj)",
      budget_ok, True)
check("kratak rok: zamah i jedna ispravka bez zastoja (desava se), a premali rok odbija pokret (desava se)",
      (squeezed >= 10, refused >= 5), (True, True))
check("ni u zurbi potez nije brzi od najbrze obicne ispravke (HURRY_MIN_PACE osnovnog vremena)", slow_enough, True)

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
solver.browse(RECIPES, lambda: True, 8.0, 20.0)     # 8 s: pet redova svojim tempom, pa skrol (R2.2d)
check("traje bar zadato vreme", 8.0 <= clock.now < 10.0, True)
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

print("\n== spisak: pamti gde je red ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
solver.browse(RECIPES, lambda: True, 40.0, 60.0)
check("browse je stigao do kraja spiska", ui.scroll, len(RECIPES) - FakePicker.SHOWN)
down = -sum(e[1] for e in backend.events if e[0] == "wheel")
mark, looks = len(backend.events), len(solver.eyes.scales)
result = solver.solve(Task(clicks=[Target("Garden Salad"), Target("Single Serving", below="Garden Salad")], rows=RECIPES))
check("izabrano", (result.ok, ui.picked), (True, ("Garden Salad", "Single Serving")))
wheel = [e[1] for e in backend.events[mark:] if e[0] == "wheel"]
check("skrolovi posle browse su samo nagore", (len(wheel) > 0, set(wheel)), (True, {1}))
check("zbir nagore je zbir nadole (+-jedan korak)", abs(sum(wheel) - down) <= windows.SCROLL_NOTCHES, True)
check("bez pogleda uvecano", 2 in solver.eyes.scales[looks:], False)

ui = FakePicker(RECIPES)
clock, backend, solver = setup(ui)
scrolls = []
real_scroll = solver.hands.scroll
solver.hands.scroll = lambda notches: (scrolls.append(notches), real_scroll(notches))[1]
solver.seen[RECIPES.index("Pancakes")] = 3
result = solver.solve(Task(clicks=[Target("Pancakes")], rows=RECIPES))
check("red vidjen na pomaku 3: tacno jedan usmeren skrol", (result.ok, ui.picked, scrolls), (True, ("Pancakes", None), [-3]))
check("bez pogleda uvecano", 2 in solver.eyes.scales, False)
check("pomak prati skrol", solver.offset, 3)

ui = FakePicker(RECIPES)
clock, backend, solver = setup(ui)
solver.offset = 7
ui.scroll = 7
scrolls = []
real_scroll = solver.hands.scroll
solver.hands.scroll = lambda notches: (scrolls.append(notches), real_scroll(notches))[1]
solver.seen[RECIPES.index("Rice Cake")] = 3
result = solver.solve(Task(clicks=[Target("Rice Cake")], rows=RECIPES))
check("ostatak puta u poslednjem koraku (7 -> 3: 3 + 1 nagore)", (result.ok, scrolls), (True, [3, 1]))

print("\n== kratak pogled umesto citanja ==")
ui = FakePicker(RECIPES, SIZES)
clock, backend, solver = setup(ui)
moves = []
real_move = solver.hands.move_to
solver.hands.move_to = lambda x, y, *a, **k: (moves.append((x, y)), real_move(x, y, *a, **k))[1]
seen_rows = solver.glance(RECIPES)
check("jedan pogled", solver.eyes.looks, 1)
check("vidi pet redova", seen_rows, FakePicker.SHOWN)
check("najvise jedan pokret kursora", len(moves), 1)
check("kursor je pored srednjeg reda", 580 <= moves[0][0] <= 1310 and 440 + 2 * 84 <= moves[0][1] < 440 + 3 * 84, True)
check("nista ne klikce i ne skroluje", [e for e in backend.events if e[0] in ("down", "up", "wheel")], [])
check("zapamcen pomak redova", sorted(solver.seen.items()), [(i, 0) for i in range(FakePicker.SHOWN)])
ui = FakeTextWindow()
clock, backend, solver = setup(ui)
check("prozor bez redova: nula redova", solver.glance([]), 0)
check("bez pokreta", (backend.moves, backend.events), (0, []))

print("\n== zatvoren pre klika: kursor ne klikce ==")
ui = FakePicker(RECIPES, SIZES)
ui.closed = True
clock, backend, solver = setup(ui)
result = solver.solve(Task(clicks=[Target("Garden Salad")], rows=RECIPES))
check("uspeh bez klika", (result.ok, result.why, [e for e in backend.events if e[0] == "down"]), (True, "zatvoren pre klika", []))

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

    def spy(x, y, slowness=1.0, overshoot=True, precise=True):
        calls.append((backend.cursor(), (x, y), slowness, overshoot, precise))
        original(x, y, slowness=slowness, overshoot=overshoot, precise=precise)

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
    summary["slow"] += [(c[2], c[3] or c[4]) for c in calls]
    summary["short"] += [math.hypot(c[1][0] - c[0][0], c[1][1] - c[0][1]) for c in calls]
check("lutanje 600 s: ni klik, ni tockic, ni taster, ni slovo", summary["clicks"], 0)
check("svaki polozaj unutar prozora uvucenog 60 px", summary["outside"], 0)
check("broj pokreta u 600 s je 10-30 (svaki seed)", all(10 <= n <= 30 for n in summary["moves"]), True)
check("pokret sporiji 1.4-2.0 puta, bez preleta i bez zamaha sa ispravkama", all(1.4 <= sl <= 2.0 and not over for sl, over in summary["slow"]), True)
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

# posle posla ruke ne pamte gde je kursor (release): tudji pokret dok cekaju ih ipak zaustavi
clock, backend, hands, idler, calls = make_idler(4)
hands.click(900, 600)
hands.release()
backend.sleep(idler.step())                                  # ruke cekaju sledeci pokret
backend.pos = (backend.pos[0] + 150, backend.pos[1] + 90)   # igrac uzme mis i drzi ga mirno
moves_then = backend.moves
wait = idler.step()
check("posle posla: tudji pokret dok ruke cekaju ih zaustavi", (hands.watch(), wait, backend.moves), (True, 0.5, moves_then))
idle_for(clock, backend, idler, 9.0)
check("posle posla: ni kad igrac drzi mis mirno, ruke ga ne otmu pre 10 s", backend.moves, moves_then)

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

print("\n== kamera prati Sima (SimFollow) ==")
from types import SimpleNamespace  # noqa: E402

from simsbot.hands.idle import FOLLOW_AFTER_SECONDS, FOLLOW_REPEAT_SECONDS, SimFollow  # noqa: E402
from simsbot.hands.jobs import ModEvents  # noqa: E402


class FollowEvents:
    def __init__(self):
        self.pos, self.window, self.focused = [0.0, 0.0, 0.0], None, 0

    def sim_pos(self):
        return self.pos

    def camera(self):
        return {"camera": [0.0, 10.0, -10.0], "target": [0.0, 0.0, 0.0]}

    def window_open(self):
        return self.window

    def focus_sim(self):
        self.focused += 1


clock = Clock()
follow_events = FollowEvents()
pans = []
# Proba 27.11: strelice su odvele kameru daleko od placa (polozaj kamere iz moda ne prati strelice).
# Sada kameru vraca mod (kao klik na portret Sima), strelice se ne koriste.
fake_pie = SimpleNamespace(events=follow_events, now=lambda: clock.now,
                           memory=SimpleNamespace(lift=lambda kind: 0.9, focal=lambda h: 1.6 * h, mirror=lambda: 1),
                           pan_to=lambda job, rect: pans.append(job.target["pos"]) or True)
follow = SimFollow(fake_pie, lambda: screen.Rect(0, 0, 1920, 1200))
check("Sim u kadru: kamera miruje", (follow.step(), follow_events.focused), (False, 0))
follow_events.pos = [60.0, 0.0, 0.0]
first = follow.step()
clock.now += FOLLOW_AFTER_SECONDS - 0.5
check("van kadra kratko (prolazi kraj ivice): jos ceka", (first, follow.step(), follow_events.focused), (False, False, 0))
clock.now += 1.0
check("van kadra 2 s: mod vraca kameru, strelice ne", (follow.step(), follow_events.focused, pans), (True, 1, []))
clock.now += FOLLOW_AFTER_SECONDS + 1
follow.step()
check("i dalje van kadra: ne trazi ponovo odmah", (follow.step(), follow_events.focused), (False, 1))
clock.now += FOLLOW_REPEAT_SECONDS
check("posle FOLLOW_REPEAT_SECONDS: opet", (follow.step(), follow_events.focused), (True, 2))
follow_events.window = 7
clock.now += FOLLOW_REPEAT_SECONDS + 5.0
check("otvoren prozor igre: kamera se ne dira", (follow.step(), follow.step(), follow_events.focused), (False, False, 2))
follow_events.window, follow_events.pos = None, None
check("Sim nije na placu (skola): nista", follow.step(), False)

# Dan D: Sim daleko van kadra - prvo Enter (kao igrac), mod tek kad Enter ne uspe.
enter_calls = []
enter_ok = [True]
enter_memory = SimpleNamespace(lift=lambda kind: 0.9, focal=lambda h: 1.6 * h, mirror=lambda: 1,
                               enter_works=lambda: enter_ok[0] is not None, enter_retry=lambda: False)
enter_pie = SimpleNamespace(events=follow_events, now=lambda: clock.now, memory=enter_memory,
                            center_on_sim=lambda pos: enter_calls.append(list(pos)) or bool(enter_ok[0]))
enter_follow = SimFollow(enter_pie, lambda: screen.Rect(0, 0, 1920, 1200))
follow_events.pos, focused_before = [60.0, 0.0, 0.0], follow_events.focused
enter_follow.step()
clock.now += FOLLOW_AFTER_SECONDS + 0.5
check("Sim daleko van kadra: Enter, bez moda", (enter_follow.step(), len(enter_calls), follow_events.focused - focused_before),
      (True, 1, 0))
enter_ok[0] = False
clock.now += FOLLOW_REPEAT_SECONDS + 1
enter_follow.step()
clock.now += FOLLOW_AFTER_SECONDS + 0.5
check("Enter ne uspe: odmah mod (focus_sim)", (enter_follow.step(), len(enter_calls), follow_events.focused - focused_before),
      (True, 2, 1))
enter_ok[0] = None                       # Enter proglasen neispravnim (enter_works False, bez nove probe)
clock.now += FOLLOW_REPEAT_SECONDS + 1
enter_follow.step()
clock.now += FOLLOW_AFTER_SECONDS + 0.5
check("Enter ne radi: preskace se, mod odmah", (enter_follow.step(), len(enter_calls), follow_events.focused - focused_before),
      (True, 2, 2))

print("\n== kursor: svaki pokret kroz ljudsku putanju (dan D) ==")
import re as _re  # noqa: E402
outside = []
for path in sorted((REPO / "src" / "simsbot" / "hands").glob("*.py")):
    for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if _re.search(r"backend\.move\(", text):
            outside.append("%s:%d" % (path.name, number))
inside = [where for where in outside if where.startswith("input.py:")]
check("kursor: backend.move samo u Hands._travel (input.py)", (len(inside), [w for w in outside if w not in inside]), (1, []))

events = ModEvents()
check("bez naloga: odgovor prazan", events.reply_fields(), {})
events.focus_sim()
check("zahtev za kameru ide modu i bez naloga ruku", events.reply_fields(), {"focus_sim": 1})
events.focus_sim()
check("svaki zahtev ima nov broj", events.reply_fields(), {"focus_sim": 2})

print("\n== tasteri (dan D, tastatura) ==")
from simsbot.hands import input as hands_input  # noqa: E402
from simsbot.hands.jobs import run_keys  # noqa: E402

check("KEYS: svi tasteri iz spec-a postoje", all(k in hands_input.KEYS for k in "1230polrjgiywasdzx,."), True)
check("KEYS: p je 0x19, nije prosiren", hands_input.KEYS["p"], (0x19, False))
key_clock = Clock()
key_backend = FakeBackend(key_clock)
key_hands = hands_input.Hands(key_backend, random.Random(5))
key_hands.tap("p")
check("tap: jedan pritisak tacnog scan koda", [e for e in key_backend.events if e[0] == "key"], [("key", 0x19)])
low, high = hands_input.KEY_HESITATE_SECONDS
check("tap: oklevanje pre pritiska", low <= key_clock.now <= high + 0.1, True)
key_backend.exe = "notepad.exe"
try:
    key_hands.tap("2")
    stopped = None
except hands_input.HandsStopped as exc:
    stopped = str(exc)
check("tap: igra nije u prvom planu -> HandsStopped, bez pritiska",
      (stopped is not None, [e for e in key_backend.events if e[0] == "key"]), (True, [("key", 0x19)]))
key_backend.exe = "ts4_x64.exe"
before = key_clock.now
outcome = run_keys(key_hands, ["l"], read_seconds=2.0)
check("run_keys: tasteri, pa cekanje citanja", (outcome.ok, outcome.why, key_clock.now - before >= 2.0),
      (True, "tasteri", True))
# Proba 29.11. 17:25: posle odgovora moda prozor "Invite Over" je ostao na ekranu, igra na pauzi.
from simsbot.hands.jobs import run_close_stale  # noqa: E402


class StaleEyes:
    """Naslov se vidi dok Esc nije pritisnut (ili uvek, ili nikad)."""

    def __init__(self, backend, shown, esc_closes=True):
        self.backend, self.shown, self.esc_closes = backend, shown, esc_closes

    def look(self, scale=1):
        pressed = any(e == ("key", hands_input.KEYS["esc"][0]) for e in self.backend.events)
        visible = self.shown and not (pressed and self.esc_closes)
        return SimpleNamespace(lines=[line("INVITE OVER TO CURRENT LOT...", 650, 190)] if visible else [])


TITLE = "Invite Over to Current Lot..."
esc_of = lambda b: [e for e in b.events if e == ("key", hands_input.KEYS["esc"][0])]  # noqa: E731
events_mark = len(key_backend.events)
outcome = run_close_stale(key_hands, StaleEyes(key_backend, shown=False), TITLE)
check("prozor se zatvorio sam: bez Esc (Esc bez prozora otvara meni igre)",
      (outcome.ok, outcome.why, esc_of(SimpleNamespace(events=key_backend.events[events_mark:]))),
      (True, "prozor zatvoren", []))
outcome = run_close_stale(key_hands, StaleEyes(key_backend, shown=True), TITLE)
check("naslov ostao na ekranu: jedan Esc i prozor nestao",
      (outcome.ok, len(esc_of(SimpleNamespace(events=key_backend.events[events_mark:])))), (True, 1))
key_backend.events.clear()
outcome = run_close_stale(key_hands, StaleEyes(key_backend, shown=True, esc_closes=False), TITLE)
check("ni Esc ne pomaze: javlja, samo jedan Esc",
      (outcome.ok, outcome.why, len(esc_of(key_backend))), (False, "prozor i posle Esc na ekranu", 1))

key_backend.exe = "notepad.exe"
outcome = run_keys(key_hands, ["o"])
check("run_keys: ruke stale -> stopped", (outcome.ok, outcome.stopped), (False, True))
key_backend.exe = "ts4_x64.exe"
key_hands.operator_hold = True
events_before = len(key_backend.events)
outcome = run_keys(key_hands, ["2"])
check("run_keys: prekidac korisnika -> nijedan taster", (outcome.ok, outcome.why, len(key_backend.events) - events_before),
      (False, hands_input.OPERATOR_STOP, 0))

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
