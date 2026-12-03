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

from simsbot.hands import pie, screen, windows  # noqa: E402
from simsbot.hands.input import KEYS, Hands  # noqa: E402
from hands_fakes import GAME, Clock, FakeBackend, FakeEyes, line  # noqa: E402
from pie_fakes import STRINGS, WorldBackend, objects  # noqa: E402
from pie_fakes import FakeWorld as World  # noqa: E402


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
check("pokvaren fajl se cuva kao .bad", (TMP / "broken.json.bad").read_text(encoding="utf-8"), "{nije json")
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
print("\n== pamcenje: kamera i ekran (R2.2b) ==")
from simsbot.hands import view  # noqa: E402

cam = pie.ClickMemory(TMP / "view.json")
check("pocetno: zizna procena, ogledalo nepoznato, visina po vrsti", (cam.focal(1200), cam.mirror(), cam.lift("object_fridge"), cam.lift("sim")),
      (round(view.DEFAULT_FOCAL * 1200, 3), None, pie.DEFAULT_LIFT, pie.SIM_LIFT))
for fraction in (1.10, 1.20, 1.15, 3.5, 0.1):
    cam.add_focal(fraction * 1200, 1200)
check("zizna: medijana pogodaka (udeo visine, van granica se odbacuje)", round(cam.focal(1200), 1), round(1.15 * 1200, 1))
check("zizna je udeo visine: drugi prozor, ista slika", round(cam.focal(1000), 1), round(1.15 * 1000, 1))
cam.note_mirror(-1)
cam.note_mirror(-1)
cam.note_mirror(1)
check("ogledalo: vecina glasova", cam.mirror(), -1)
# Proba 29.11.: Sim koji spava lezi nisko - svoja visina, ne ona za Sima koji stoji.
check("Sim koji lezi: niza visina i svoj kljuc",
      (cam.lift("sim-lying"), pie.lift_kind({"type": "sim", "lying": True}), pie.lift_kind({"type": "sim"}),
       pie.lift_kind({"type": "object_bed", "lying": True})), (pie.LYING_SIM_LIFT, "sim-lying", "sim", "object_bed"))
cam.add_lift("object_fridge", 0.9)
cam.add_lift("object_fridge", 1.0)
cam.add_lift("object_fridge", 0.95)
check("visina klika po vrsti: medijana", (cam.lift("object_fridge"), cam.lift("object_bed")), (0.95, pie.DEFAULT_LIFT))
check("strelice: brzina i smer nepoznati", (cam.pan_speed(), cam.pan_sign("forward"), cam.pan_sign("right"), cam.pan_works()), (None, 1, 1, True))
cam.add_pan_speed(6.0)
cam.add_pan_speed(8.0)
cam.flip_pan_sign("forward")
check("strelice: brzina (medijana) i okrenut smer", (cam.pan_speed(), cam.pan_sign("forward")), (7.0, -1))
cam.pan_moved(False)
check("jednom se kamera nije pomerila: i dalje probaj", cam.pan_works(), True)
cam.pan_moved(False)
check("dvaput zaredom: strelice ne rade", cam.pan_works(), False)
again = pie.ClickMemory(TMP / "view.json")
check("sve preziva ponovno ucitavanje",
      (round(again.focal(1200), 1), again.mirror(), again.lift("object_fridge"), again.pan_speed(), again.pan_sign("forward"), again.pan_works()),
      (round(1.15 * 1200, 1), -1, 0.95, 7.0, -1, False))
check("neispravne strelice se probaju tek posle 10 preskocenih poslova", [again.pan_retry() for _ in range(10)], [False] * 9 + [True])
check("i opet posle sledecih 10", [pie.ClickMemory(TMP / "view.json").pan_retry() for _ in range(3)], [False] * 3)
again.pan_moved(True)
check("pomerila se: strelice opet rade", again.pan_works(), True)
(TMP / "old_view.json").write_text(json.dumps({"version": pie.MEMORY_VERSION, "offsets": {"object_fridge": {"-0.05": [2, 0]}},
                                               "hover": {"seen": 1, "jobs_without": 0}, "esc_opens_menu": False,
                                               "settle": {"count": 1, "max": 0.8}, "layout": {}}), encoding="utf-8")
old_memory = pie.ClickMemory(TMP / "old_view.json")
check("staro pamcenje (bez kamere) se cita kao i do sada", (old_memory.candidates("object_fridge")[0], old_memory.hover_works(), old_memory.mirror()),
      (-0.05, True, None))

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
BACKENDS = []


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
check("hover: meta pogodjena na drugoj tacki (-0.05) - ta tacka, malo pomerena (R2.2d)",
      (math.hypot(x - 960, y - 540) <= pie.CLICK_SPREAD_PX[1] + 1, dy, how), (True, -0.05, "hover"))
check("tacka klika je ona koju je hover potvrdio (na frizideru)", (env.backend.pos, env.world._object_at(x, y)["id"]),
      ((x, y), 101))
spots = {(x, y)}
for _ in range(5):
    sx, sy, _, sh = env.pie.aim(FRIDGE, GAME, 1)
    spots.add((sx, sy))
    check("ponovljen nisan: hover potvrdi bas tu tacku (na frizideru)", (sh, env.world._object_at(sx, sy)["id"]), ("hover", 101))
check("isti tip predmeta: klik ne ide uvek u isti piksel (6 nisana, bar 5 razlicitih tacaka)", len(spots) >= 5, True)
check("bez klika", env.backend.clicks(), [])
check("memorija je videla hover", env.memory.hover_works(), True)
check("hands.bounds je prozor igre", env.hands.bounds, GAME)

env = make("aim2")
env.memory.ok("object_fridge", -0.05)
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 1)
check("naucen pomak ide prvi: jedno pomeranje, hover", (abs(y - 540) <= pie.CLICK_SPREAD_PX[1] + 1, dy, how, env.backend.moves > 0),
      (True, -0.05, "hover", True))

env = make("aim3")
env.world.hover_enabled = False
outcomes = []
for job in range(3):
    found = env.pie.aim(FRIDGE, GAME, 1)
    outcomes.append(found.why if isinstance(found, pie.Failure) else found[3])
check("hover se jos ne zna: bez klika naslepo (Failure) dok tri posla ne prodju bez ijednog hovera",
      (outcomes, env.memory.hover_works(), env.backend.clicks()), (["hover nije potvrdio metu"] * 3, False, []))
check("tek kad je jasno da igra ne javlja hover: 'guess' (stari put, igra bez hovera)", env.pie.aim(FRIDGE, GAME, 1)[3], "guess")
moves_before = env.backend.moves
x, y, dy, how = env.pie.aim(FRIDGE, GAME, 2)
check("hover ne radi: drugi pokusaj uzima drugu tacku bez pomeranja", (y, dy, how, env.backend.moves - moves_before), (540, -0.05, "guess", 0))
check("prvi pokusaj bez hovera uzima prvu tacku", env.pie.aim(FRIDGE, GAME, 1)[:3], (960, 600, 0.0))

env = make("aim4")
nothing = SimpleNamespace(target={"id": 999, "type": "object_fridge", "name": "Nista", "level": 0})
found = env.pie.aim(nothing, GAME, 1)
check("hover radi, a meta nije potvrdjena ni na jednoj tacki: Failure (bez klika naslepo), drugi pokusaj sme",
      (isinstance(found, pie.Failure), found.why, found.retry, env.backend.clicks()), (True, "hover nije potvrdio metu", True, []))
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

env = make("aim6")
env.world.hover_enabled = True
rushed = SimpleNamespace(target=dict(FRIDGE.target), give_up_at=env.clock() + 3.0)
moves_before = env.backend.moves
found = env.pie.aim(rushed, GAME, 1)
check("hover radi, a do roka nema vremena da potvrdi metu: Failure bez pomeranja i bez klika (radnju ubacuje mod)",
      (isinstance(found, pie.Failure), found.why, found.retry, env.backend.moves - moves_before, env.backend.clicks(),
       env.memory.hover_works()), (True, "nema vremena za hover", False, 0, [], None))
# Ima vremena za jednu tacku, ne za dve: prva tacka (dy 0) promasi frizider, druga se ne pocinje.
tight = SimpleNamespace(target=dict(FRIDGE.target), give_up_at=env.clock() + pie.FIND_TO_CLICK_SECONDS + 2.0)
began = env.clock()
found = env.pie.aim(tight, GAME, 1)
check("tacka koja ne bi stala do roka se ne pocinje: Failure posle prve tacke, bez klika",
      (isinstance(found, pie.Failure), found.why, env.backend.clicks()), (True, "nema vremena za hover", []))
check("i svaka zapoceta tacka (pokret + hover) se zavrsila do roka minus vreme za meni",
      env.clock() <= tight.give_up_at - pie.FIND_TO_CLICK_SECONDS + 1e-9, True)
roomy = SimpleNamespace(target=dict(FRIDGE.target), give_up_at=env.clock() + 12.0)
check("dovoljno vremena: hover radi", env.pie.aim(roomy, GAME, 1)[3], "hover")

print("\n== cekanje hovera posle pokreta ==")


def hover_wait(arrivals):
    """Koliko traje _hover_wait kad nova stanja moda stizu u `arrivals` sekundi posle kraja pokreta."""
    env = make("wait")
    began = env.clock()
    env.world.events.states = lambda: sum(1 for at in arrivals if env.clock() >= began + at - 1e-9)
    env.pie._hover_wait()
    return env.clock() - began


check("novo stanje moda posle smirivanja: cekanje se zavrsi tada (ne fiksnih 0.8 s)",
      pie.HOVER_SETTLE_SECONDS < hover_wait([0.45]) <= 0.45 + 1e-6, True)
check("stanje stiglo tokom smirivanja se ne racuna (moze biti od pre hovera): ceka se sledece",
      abs(hover_wait([0.1, 0.6]) - 0.6) < 1e-6, True)
check("nijedno novo stanje: najduze HOVER_WAIT_SECONDS, ni malo preko", abs(hover_wait([]) - pie.HOVER_WAIT_SECONDS) < 1e-6, True)
check("bez brojaca stanja (stari dogadjaji): fiksno HOVER_WAIT_SECONDS", (lambda env: (env.pie._hover_wait(), env.clock())[1])(make("wait0")),
      pie.HOVER_WAIT_SECONDS)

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
# Proba 27.11: na Davidu je "Friendly" (kategorija) pronadjen u redu "Become Best Friends" (druga stavka menija).
social_menu = ["Add to Group", "Open Profile", "Hug", "Become Best Friends", "Friendly", "Funny"]
check("rec iz druge stavke menija nije trazeni natpis",
      pie.find_label(SimpleNamespace(lines=[line("Become Best Friends", 600, 300)]), "Friendly", social_menu), None)
both = pie.find_label(SimpleNamespace(lines=[line("Become Best Friends", 600, 300), line("Friendly", 900, 500)]),
                      "Friendly", social_menu)
check("kad su obe na ekranu: prava kategorija", (both.text, both.x) if both else None, ("Friendly", 900))
blurry = pie.find_label(SimpleNamespace(lines=[line("Become Best Friends", 600, 300), line("Frlendly", 900, 500)]),
                        "Friendly", social_menu)
check("i kad je kategorija lose procitana", (blurry.text, blurry.x) if blurry else None, ("Frlendly", 900))
# Proba 27.11 (4): "Friendly" je prihvacen kao "Family" (0.57) i kao "Friends" (0.80, prelomljeno "Become Best / Friends").
pie_level = ["Friendly", "Family", "Funny", "Become Best Friends"]
check("jedna rec: 'Family' nije 'Friendly'",
      pie.find_label(SimpleNamespace(lines=[line("Family", 600, 300)]), "Friendly", pie_level), None)
check("jedna rec: prelomljeno 'Friends' nije 'Friendly'",
      pie.find_label(SimpleNamespace(lines=[line("Become Best", 600, 280), line("Friends", 600, 300)]), "Friendly", pie_level), None)
dots = pie.find_label(SimpleNamespace(lines=[line("Family", 600, 300), line("Friendly...", 900, 500)]), "Friendly", pie_level)
check("jedna rec: 'Friendly...' (kako igra pise kategoriju) je pogodak", (dots.text, dots.x) if dots else None, ("Friendly...", 900))
alt = pie.find_label(SimpleNamespace(lines=[line("Eat Cereal", 9, 9)]), "Have a Quick Meal", expected, strings_fallback="Eat Cereal")
check("drugi nacin pisanja iz strings_fallback", alt.text if alt else None, "Eat Cereal")

# ---------------------------------------------------------------- natpisi sa brojem (dan D)
print("\n== natpisi sa brojem (dan D) ==")
check("strip_count: Pan Fried Tilapia (6)", pie.strip_count("Pan Fried Tilapia (6)"), "Pan Fried Tilapia")
check("strip_count: Spaghetti ($25)", pie.strip_count("Spaghetti ($25)"), "Spaghetti")
check("strip_count: bez broja ne menja", pie.strip_count("Mac and Cheese"), "Mac and Cheese")
recipes = ["Pan Fried Tilapia (6)", "Mac and Cheese (4)", "Spaghetti (25)"]
found = pie.find_label(SimpleNamespace(lines=[line("Pan Fried Tilapia", 600, 300), line("Mac and Cheese", 800, 300)]),
                       "Pan Fried Tilapia (6)", recipes)
check("natpis sa brojem nadjen kad ekran pokazuje samo ime", found.text if found else None, "Pan Fried Tilapia")
found = pie.find_label(SimpleNamespace(lines=[line("Spaghetti", 600, 300)]), "Spaghetti (25)", ["Spaghetti (8)", "Spaghetti (25)"])
check("dve stavke se razlikuju samo brojem: bez broja nema pogotka", found, None)
found = pie.find_label(SimpleNamespace(lines=[line("Spaghetti (25)", 600, 300), line("Spaghetti (8)", 600, 340)]),
                       "Spaghetti (25)", ["Spaghetti (8)", "Spaghetti (25)"])
check("dve stavke sa brojem na ekranu: bira se ceo natpis", (found.text, found.y) if found else None, ("Spaghetti (25)", 300))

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

# Proba 3.12.: "Stories", "Friendly Introduction", "Use" nisu procitani - podmeni se jos crtao (slika posle ga ima).
env = make("ch-late")
menu = opened(env, SIM)
env.world.late["Tell Joke"] = 2      # prvi pogled (ceo ekran i isecak) ga jos ne vidi
result = env.pie.choose(menu, ["Friendly", "Tell Joke"])
check("podmeni se jos crta: ruke pogledaju ponovo i izaberu", (result, env.world.selected), (True, [42]))
env = make("ch-late0")
menu = opened(env, SIM)
env.world.late["Tell Joke"] = 2
pie.LABEL_RELOOKS, saved_relooks = 0, pie.LABEL_RELOOKS
result = env.pie.choose(menu, ["Friendly", "Tell Joke"])
pie.LABEL_RELOOKS = saved_relooks
check("(isto bez ponovnog pogleda: ne uspeva - test razlikuje)", env.world.selected, [])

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
check("natpis nigde, pamcenje ima mesto: nema klika naslepo (dan D)", (isinstance(result, pie.Failure), env.world.selected), (True, []))

env = make("ch8")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
result = env.pie.choose(menu, ["Cook"])
check("bez svega: razlog, bez drugog pokusaja (dan D)", (isinstance(result, pie.Failure), result.why, result.retry), (True, "natpis nije nadjen: Cook", False))
check("jedan Esc, meni zatvoren, nista izabrano", (len(presses(env.backend)), env.world.menu, env.world.selected), (1, None, []))

env = make("ch9")
menu = opened(env)
result = env.pie.choose(menu, [])
check("prazan put: neuspeh i meni zatvoren", (isinstance(result, pie.Failure), env.world.menu), (True, None))

env = make("ch10")
menu = opened(env)
env.world.decoys.append(("Have a Quick Meal", 100, 50))
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("isti natpis daleko od menija (HUD) se ne klikce: bira se onaj u meniju", (result, env.world.selected), (True, [11]))
check("nijedan klik blizu varalice", all(abs(x - 100) > 300 or abs(y - 50) > 300 for x, y in env.backend.clicks()), True)

env = make("ch11")
menu = opened(env)
env.world.hidden.add("Have a Quick Meal")
env.world.decoys.append(("Have a Quick Meal", 100, 50))
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("natpis menija se ne vidi, a varalica je daleko: nije nadjen", (isinstance(result, pie.Failure), env.world.selected), (True, []))

env = make("ch12")
menu = opened(env, SIM)
clicks_before = len(env.backend.clicks())
state_guard = {"calls": 0}


def guard():
    state_guard["calls"] += 1
    return "prozor igre je otvoren" if len(env.backend.clicks()) > clicks_before else None


env.pie.guard = guard
result = env.pie.choose(menu, ["Friendly", "Chat"])
check("guard pre svakog klika: posle prvog klika zabrana, bez drugog", (isinstance(result, pie.Failure), result.retry, result.why),
      (True, False, "prozor igre je otvoren"))
check("samo jedan klik (kategorija), nista izabrano", (len(env.backend.clicks()) - clicks_before, env.world.selected), (1, []))
check("meni zatvoren Esc-om", (len(presses(env.backend)), env.world.menu), (1, None))

env = make("ch13")
env.pie.aim(FRIDGE, GAME, 1)
env.pie.guard = lambda: "prozor igre je otvoren"
failure = env.pie.open(FRIDGE, 960, 540)
check("guard pre klika na predmet: bez klika, bez ponavljanja", (failure.why, failure.retry, env.backend.clicks()), ("prozor igre je otvoren", False, []))

env = make("ch14")
menu = opened(env)
env.world.events.window_open = lambda: 55
env.world.hidden.add("Have a Quick Meal")
env.pie.choose(menu, ["Have a Quick Meal"])
check("otvoren prozor igre: close() ne pritiska Esc (pogodio bi prozor)", presses(env.backend), [])
clicks_before = len(env.backend.clicks())
env.pie._texts = ["Grab a Snack"]
env.pie.close()
check("otvoren prozor igre: close() ne klikce ni u prazno", (presses(env.backend), len(env.backend.clicks()) - clicks_before), ([], 0))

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
check("sledece zatvaranje: klik na traku sa satom (ispod nje nema sveta)", new_clicks[-1], (970, 1178))
check("meni zatvoren", env.world.menu, None)

env = make("close2")
check("close bez otvorenog menija: nista", (env.pie.close(), presses(env.backend)), (True, []))
menu = opened(env)
env.world.menu = None     # meni je nestao sam
check("close kad meni vise nije na ekranu: bez Esc-a", (env.pie.close(), presses(env.backend)), (True, []))

# ---------------------------------------------------------------- potvrda natpisa pre klika (dan D)
print("\n== potvrda natpisa pre klika (dan D) ==")
env = make("conf1")
menu = opened(env)
looks = {"n": 0}
real_look = env.eyes.look


def moving_look(scale=1):
    looks["n"] += 1
    seen = real_look(scale)
    if looks["n"] == 1:        # prvo citanje vidi meni na starom mestu, posle toga se meni pomeri 60 px nize
        cx, cy = env.world.menu["center"]
        env.world.menu["center"] = (cx, cy + 60)
    return seen


env.eyes.look = moving_look
result = env.pie.choose(menu, ["Have a Quick Meal"])
check("meni se pomerio posle citanja: klik ide na novo mesto", (result, env.world.selected), (True, [11]))

env = make("conf2")
menu = opened(env, SIM)
calls = []
real_confirm = env.pie._confirm_spot
env.pie._confirm_spot = lambda *args: calls.append(args[0]) or real_confirm(*args)
result = env.pie.choose(menu, ["Friendly", "Chat"])
check("kategorija pa stavka: svaki klik posle potvrde", (result, calls), (True, ["Friendly", "Chat"]))

# ---------------------------------------------------------------- meni ne sme da ostane otvoren (dan D)
print("\n== meni ostaje otvoren (dan D) ==")
env = make("stuck1")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
env.world.sticky_menu = 1          # Esc igra ne primi
keys_before, clicks_before = len(presses(env.backend)), len(env.backend.clicks())
result = env.pie.choose(menu, ["Cook"])
check("Esc nije zatvorio meni: Esc pa klik u prazno, meni zatvoren",
      (len(presses(env.backend)) - keys_before, len(env.backend.clicks()) - clicks_before, env.world.menu), (1, 1, None))
check("posle uspelog zatvaranja nista ne ostaje zapamceno", env.pie.left_open, [])

env = make("stuck2")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
env.world.sticky_menu = 99         # meni ne nestaje nicim
env.pie.choose(menu, ["Cook"])
check("meni ostao: natpisi zapamceni", bool(env.pie.left_open), True)
clicks_before = len(env.backend.clicks())
failure = env.pie.open(FRIDGE, 960, 540)
fridge_clicks = [c for c in env.backend.clicks()[clicks_before:] if 900 <= c[0] <= 1020 and 490 <= c[1] <= 580]
check("sledeci posao: meni i dalje na ekranu -> bez klika na predmet", (getattr(failure, "why", None), getattr(failure, "retry", None), fridge_clicks),
      ("meni je ostao na ekranu", False, []))

env = make("stuck3")
menu = opened(env, STOVE)
env.world.hidden.add("Cook")
env.world.sticky_menu = 4   # ni Esc ni klik u prazno, nijednom - pa sledece zatvaranje uspe
env.pie.choose(menu, ["Cook"])
check("dva odbijena zatvaranja: meni zapamcen", bool(env.pie.left_open), True)
order_from = len(env.backend.events)
menu = env.pie.open(FRIDGE, 960, 540)
kinds = [e[0] for e in env.backend.events[order_from:] if e[0] in ("key", "down")]
check("sledeci posao: prvo zatvaranje (Esc), pa klik na predmet", (kinds[:1], isinstance(menu, dict), env.pie.left_open), (["key"], True, []))

# ---------------------------------------------------------------- hover koji kasni (proba 29.11.)
print("\n== hover koji kasni (proba 29.11.) ==")
# WC i David: hover je javio metu sa putanje kursora, a igra je tek posle javila pod gde je kursor stao - klik u pod.
env = make("late1")
env.pie._rect = GAME
env.world.events.add({"what": "hover", "target_id": 101, "pick": {"type": "PICK_OBJECT", "pos": [1.0, 0.6, 1.0]}})
check("meta i dalje pod kursorom (nema novog hovera): klik sme", env.pie._hover_holds(FRIDGE), True)
env.backend.on_sleep = lambda: (env.world.events.add({"what": "hover", "target_id": None,
                                                      "pick": {"type": "PICK_FLOOR", "pos": [2.0, 0.0, 1.0]}})
                                if not getattr(env, "late_done", False) else None, setattr(env, "late_done", True))
check("posle cekanja stigao hover poda: klik ne sme", env.pie._hover_holds(FRIDGE), False)
env.backend.on_sleep = None
check("hover na Simu koji nije meta se ne koristi za ispravku",
      pie.model_hovers([{"target_id": 104, "pick": {"type": "PICK_SIM", "pos": [1, 1, 1]}},
                        {"target_id": 102, "pick": {"type": "PICK_OBJECT", "pos": [1, 0.5, 1]}}], FRIDGE.target),
      [{"target_id": 102, "pick": {"type": "PICK_OBJECT", "pos": [1, 0.5, 1]}}])
check("kad je meta Sim, hover na njoj ostaje", len(pie.model_hovers([{"target_id": 104, "pick": {"type": "PICK_SIM"}}], SIM.target)), 1)
check("blizu mete: ispravka najvise 24 px", pie.damp_step((100, 100), (180, 160), near=True), (119, 114))
check("daleko od mete: ispravka cela", pie.damp_step((100, 100), (180, 160), near=False), (180, 160))

# ---------------------------------------------------------------- ulazi
print("\n== ulazi ==")
kinds = {e[0] for backend in BACKENDS for e in backend.events}
check("samo tasteri 'esc', nema char/wheel", ({e[1] for backend in BACKENDS for e in backend.events if e[0] == "key"}, "char" in kinds, "wheel" in kinds),
      ({KEYS["esc"][0]}, False, False))
check("svi klikovi u prozoru igre", all(GAME.contains(x, y) for backend in BACKENDS for x, y in backend.clicks()), True)
check("bilo je klikova", sum(len(backend.clicks()) for backend in BACKENDS) > 10, True)

print("\n== pie_labels: bilo koji meni po izgledu (proba 30.11.) ==")


def picture(*pills, size=(1200, 1920), panel=None):
    """(slika, redovi): zelena scena sa belim zaobljenim natpisima (tekst, x, y sredine); panel = velika bela tabla."""
    image = np.full((*size, 4), 90, np.uint8)
    image[:, :, 1] = 140
    if panel:
        x0, y0, x1, y1 = panel
        image[y0:y1, x0:x1, :3] = 245
    found = []
    for text, x, y in pills:
        w = len(text) * 10
        if not panel:
            image[y - 19:y + 19, x - w // 2 - 26:x + w // 2 + 26, :3] = 245
        image[y - 5:y + 5, x - w // 2:x + w // 2, :3] = 120
        found.append(screen.Line(text, [screen.Word(text, x - w / 2, y - 8, w, 16)]))
    return image, found


names = lambda pic: [l.text for l in screen.pie_labels(*pic)]  # noqa: E731
check("natpisi menija u svetu", names(picture(("Flatter", 700, 667), ("Send Home", 1180, 483))), ["Flatter", "Send Home"])
check("jedan natpis (meni frizidera)", names(picture(("Cook Together With...", 960, 951))), ["Cook Together With..."])
check("bela tabla prozora nije meni", names(picture(("OK", 957, 645), ("Cancel", 957, 693), panel=(700, 400, 1250, 800))), [])
check("komande i paneli igre nisu meni", names(picture(("Bladder", 1495, 900), ("Casual Discussion", 945, 103), ("Sun. 6:08 PM", 973, 1178))), [])
check("bez slike (lazne oci): nista", screen.pie_labels(None, []), [])


class Scene:
    """Ekran sa menijem koji ruke NISU otvorile; nestane na klik `closes` ('hud'/'ground'/...) ili nikad."""

    def __init__(self, closes):
        self.closes, self.open, self.clicks, self.keys = closes, True, [], []
        self.hands = SimpleNamespace(rng=random.Random(1), click=self.click, press=self.keys.append, bounds=None)

    def click(self, x, y):
        self.clicks.append((x, y))
        spots = pie.CLOSE_SPOTS.get(self.closes, ())
        if any(abs(x - 1920 * fx) < 60 and abs(y - 1200 * fy) < 60 for fx, fy in spots):
            self.open = False

    def look(self, scale=1):
        image, found = picture(("Cook Together With...", 960, 951)) if self.open else picture()
        return windows.View(GAME, image, found)

    def pie(self, esc_opens=True):
        clock = Clock()
        memory = SimpleNamespace(esc_opens_menu=esc_opens, set_esc_opens_menu=lambda v: None)
        events = SimpleNamespace(last_n=lambda: 0, since=lambda n, what: [])
        made = pie.PieHands(self.hands, self, None, None, events, memory, lambda s: setattr(clock, "now", clock.now + s), clock,
                            strings=STRINGS, area=lambda: GAME)
        return made


for closes in ("hud", "ground", "ground2"):
    scene = Scene(closes)
    made = scene.pie()
    check("nepoznat meni, zatvara ga '%s'" % closes, (made.clear_menu(), scene.open, scene.keys), (True, False, []))
    near_label = [c for c in scene.clicks if abs(c[0] - 960) < 200 and abs(c[1] - 951) < 60]
    check("nijedan klik na natpis niti na staro mesto (960, 960)", near_label, [])
    scene.open, before = True, len(scene.clicks)
    made.clear_menu()
    check("sledeci put odmah nacin koji radi", len(scene.clicks) - before, 1)
scene = Scene("nikad")
made = scene.pie()
check("natpis koji nije meni ne zaustavlja ruke zauvek", (made.clear_menu(), made.pending), (True, []))
count = len(scene.clicks)
check("i neko vreme se ne dira", (made.clear_menu(), len(scene.clicks) - count), (True, 0))
scene = Scene("hud")
scene.open = False
check("cist ekran: nijedan klik ni taster", (scene.pie().clear_menu(), scene.clicks, scene.keys), (True, [], []))

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
