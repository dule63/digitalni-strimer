"""Prozor koji drzi igru (src/simsbot/hands/blocker.py i SimsBot._check_stuck) - bez pravog ekrana i bez API-ja.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_blocker.py
"""

import logging
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import sims_bot  # noqa: E402
from simsbot.hands import blocker  # noqa: E402
from simsbot.hands.input import HandsStopped  # noqa: E402
from simsbot.hands.screen import Line, Rect, Word  # noqa: E402
from simsbot.hands.windows import Outcome  # noqa: E402

logging.basicConfig(level=logging.CRITICAL)
ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def scene(border=(52, 24, 63), icons=(), size=(1200, 1920), hud=False):
    """Ekran igre: tamna slika, okvir, beo prozor i ikonice (ime, x, y) u njemu."""
    image = np.full((*size, 4), 40, np.uint8)
    image[:, :6, :3] = image[:, -6:, :3] = border
    image[210:990, 720:1206, :3] = 245
    with np.load(blocker.ASSETS) as data:
        for name, x, y in icons:
            icon = data[name].repeat(2, 0).repeat(2, 1)
            h, w = icon.shape
            image[y - h // 2:y - h // 2 + h, x - w // 2:x - w // 2 + w, :3] = icon[:, :, None]
        for name, (x, y, w, h) in blocker.HUD_BOXES.items() if hud else ():
            image[y:y + h, x:x + w, :3] = np.clip(data[name], 0, 255).astype(np.uint8)[:, :, None]
    return image


def near(got, want):
    return got is not None and abs(got[0] - want[0]) <= 3 and abs(got[1] - want[1]) <= 3


print("\n== slika ==")
BOTH = (("x", 1184, 234), ("check", 1170, 952))
check("prozor zatamni ekran", blocker.is_blocked(scene()), True)
check("pauza bez prozora (svetao okvir)", blocker.is_blocked(scene(border=(170, 80, 220))), False)
check("obicna igra", blocker.is_blocked(scene(border=(40, 90, 40))), False)
check("X", near(blocker.find_icon(scene(icons=BOTH), "x"), (1184, 234)), True)
check("stikla", near(blocker.find_icon(scene(icons=BOTH), "check"), (1170, 952)), True)
check("nema X", blocker.find_icon(scene(), "x"), None)
check("komande igre se vide", blocker.hud_visible(scene(border=(40, 90, 40), hud=True)), True)
check("fotoaparat: komandi nema", blocker.hud_visible(scene(border=(40, 90, 40))), False)
dark = scene(hud=True)
dark[:, :, :3] = dark[:, :, :3] * 0.39
check("zatamnjene komande se ne racunaju", blocker.hud_visible(dark), False)
check("belo svuda nije komanda", blocker.hud_visible(np.full((1200, 1920, 4), 255, np.uint8)), False)
check("druga rezolucija: ne dira se nista", blocker.hud_visible(scene(size=(1080, 1920))), True)
check("nema stikle", blocker.find_icon(scene(icons=BOTH[:1]), "check"), None)


class FakeScreen:
    """Prozor koji nestane kad ruke kliknu `closes` (ili Esc kad je closes='esc')."""

    def __init__(self, icons=(), buttons=(), closes=None, border=(52, 24, 63), ready=None):
        self.icons, self.buttons, self.closes, self.border = icons, buttons, closes, border
        self.open, self.done, self.bounds, self.reason = True, [], None, ready
        self.backend = SimpleNamespace(sleep=lambda s: None)

    def ready(self):
        return self.reason

    def click(self, x, y):
        self.done.append((x, y))
        if self.closes != "esc" and near((x, y), self.closes or (-99, -99)):
            self.open = False

    def tap(self, name):
        self.done.append(name)
        if self.closes == name:
            self.open = False

    def release(self):
        pass

    def look(self, scale=1):
        lines = [Line(t, [Word(t, x - 20, y - 8, 40, 16)]) for t, x, y in self.buttons] if self.open else []
        image = scene(icons=self.icons, border=self.border) if self.open else scene(border=(40, 90, 40), hud=True)
        return SimpleNamespace(image=image, lines=lines, rect=Rect(0, 0, 1920, 1200))


def unblock(screen, vision=None):
    outcome = blocker.run_unblock(screen, screen, vision)
    return outcome.ok, outcome.why, len(screen.done)


print("\n== zatvaranje ==")
check("X zatvara", unblock(FakeScreen(BOTH, closes=(1184, 234))), (True, "zatvoren: X", 1))
check("nema X: stikla zatvara", unblock(FakeScreen(BOTH[1:], closes=(1170, 952))), (True, "zatvoren: stikla", 1))
check("X ne pomaze: stikla", unblock(FakeScreen(BOTH, closes=(1170, 952))), (True, "zatvoren: stikla", 2))
check("dugme Cancel pre OK", unblock(FakeScreen(buttons=(("OK", 957, 645), ("Cancel", 957, 693)), closes=(957, 693))),
      (True, "zatvoren: dugme", 1))
check("Esc tek na kraju", unblock(FakeScreen(BOTH, closes="esc")), (True, "zatvoren: Esc", 3))
check("nista ne pomaze", unblock(FakeScreen()), (False, "prozor je i dalje na ekranu", 1))
check("nema prozora: bez klika i bez Esc", unblock(FakeScreen(border=(40, 90, 40)))[::2], (True, 0))
asked = []
check("stikla je siva: Claude prvo izabere osobinu, pa stiklu",
      unblock(FakeScreen(BOTH[1:], closes=(900, 500)), lambda image, tried: asked.append(list(tried)) or
              ((800, 500) if len(asked) == 1 else (900, 500))), (True, "zatvoren: Claude", 3))
check("Claude zna sta je vec probano", [len(t) for t in asked], [1, 2])
check("nezatamnjen prozor: Claude ga nadje", unblock(FakeScreen(closes=(900, 500), border=(40, 90, 40)),
      lambda image, tried: None if tried else (900, 500)), (True, "zatvoren: Claude", 1))


class Plain(FakeScreen):
    """Obicna igra sa obavestenjem gore desno: Claude bi kliknuo na njegov X."""

    def look(self, scale=1):
        return SimpleNamespace(image=scene(border=(40, 90, 40), hud=True), lines=[], rect=Rect(0, 0, 1920, 1200))


check("obicna igra: Claude se i ne pita, nema klika ni Esc", unblock(Plain(), lambda i, t: (1894, 84)), (True, "nema prozora", 0))
check("meni igre (komandi nema), Claude ne vidi prozor", unblock(FakeScreen(border=(40, 90, 40)), lambda i, t: None),
      (True, "Claude ne vidi prozor", 0))
check("igrac drzi mis", unblock(FakeScreen(BOTH, ready="igrac koristi mis")), (False, "igrac koristi mis", 0))


class Api:
    def __init__(self, text):
        self.messages, self.text, self.sent = self, text, None

    def create(self, **kwargs):
        self.sent = kwargs
        if self.text is None:
            raise RuntimeError("nema mreze")
        return SimpleNamespace(content=[SimpleNamespace(text=self.text)])


image = scene()
api = Api('```json\n{"found": true, "x": 585, "y": 476}\n```')
check("Claude: koordinate se vracaju u piksele ekrana", blocker.Vision(api, "m")(image, [(10, 20)]), (1170, 952))
check("Claude: salje se slika", api.sent["messages"][0]["content"][0]["source"]["media_type"], "image/png")
check("Claude: nema prozora", blocker.Vision(Api('{"found": false}'), "m")(image, []), None)
check("Claude: besmislen odgovor", blocker.Vision(Api("hm"), "m")(image, []), None)
check("Claude: van ekrana", blocker.Vision(Api('{"found": true, "x": 5000, "y": 1}'), "m")(image, []), None)
check("Claude: greska ne rusi ruke", blocker.Vision(Api(None), "m")(image, []), None)


class FakeHands:
    def __init__(self):
        self.asks, self.keys, self.outcome = [], [], Outcome(True, "nema prozora")

    def started(self):
        return True

    def start_unblock(self, done, ask):
        self.asks.append(ask)
        if self.outcome is not None:
            done(self.outcome)

    def start_keys(self, keys, done):
        self.keys += keys


def bot():
    made = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-blocker-")), "rules")
    made.hands, made.now = FakeHands(), 0.0
    made.clock = lambda: made.now
    return made


def knock(made, seconds=5.0, **extra):
    made.now += seconds
    made.on_state({"state": dict({"knock": True, "speed": "PAUSED", "game_running": True}, **extra)})


print("\n== bot: igra stoji ==")
made = bot()
knock(made)
check("prvo kucanje: jos se ceka", made.hands.asks, [])
knock(made)
check("drugo kucanje: ruke traze prozor", made.hands.asks, [True])
knock(made)
knock(made)
check("pa opet, ali Claude najvise jednom u 20 s", made.hands.asks, [True, False])
for label, extra in (("mod drzi pauzu", {"held": "lumi"}), ("prozor resava LUMI", {"window": {"id": 1}})):
    made = bot()
    for _ in range(4):
        knock(made, **extra)
    check(label + ": ne dira se", made.hands.asks, [])
made = bot()
made.operator_hold = True
for _ in range(4):
    knock(made)
check("prekidac korisnika: ne dira se", made.hands.asks, [])
made = bot()
made.hands.outcome = None   # ruke jos rade
for _ in range(5):
    knock(made)
check("dok ruke rade, ne krece novi posao", made.hands.asks, [True])
made = bot()
made.hands.outcome = Outcome(True, "zatvoren: X")
for _ in range(4):
    knock(made)
check("zatvoren, a igra i dalje stoji: taster 2", (len(made.hands.asks), made.hands.keys), (1, ["2"]))
made = bot()
knock(made)
made.on_state({"state": {"light": True}})
knock(made)
check("igra je krenula izmedju: broji se ispocetka", made.hands.asks, [])

print("\n== fotoaparat drzi kursor (proba 30.11. 19:26) ==")


class Camera(FakeScreen):
    """Klik ne moze (kursor skace); Esc zatvara. `moving`: kursor se i dalje mice - to je igrac."""

    def __init__(self, moving=False, exe="ts4_x64.exe", esc_closes=True, hold=False):
        super().__init__(border=(40, 90, 40))
        self.moving, self.esc_closes, self.operator_hold, self.x = moving, esc_closes, hold, 0
        self.backend = SimpleNamespace(sleep=lambda s: None, cursor=self.cursor, foreground_exe=lambda: exe, key=self.key)

    def cursor(self):
        self.x += 1 if self.moving else 0
        return self.x, 5

    def click(self, x, y):
        raise HandsStopped("igrac je pomerio mis")

    def key(self, scan, down, extended):
        self.done.append((scan, down))
        if not down and self.esc_closes:
            self.open = False


def camera(**kw):
    cam = Camera(**kw)
    outcome = blocker.run_unblock(cam, cam, lambda image, tried: (1386, 284) if cam.open else None)
    return outcome.ok, outcome.why, len(cam.done)


check("kursor miruje: Esc zatvara", camera(), (True, "zatvoren: Esc (igra je drzala kursor)", 2))
check("Esc ne pomaze: javlja", camera(esc_closes=False), (False, "prozor je i dalje na ekranu", 2))
check("igrac stvarno pomera mis: nista", camera(moving=True), (False, "igrac je pomerio mis", 0))
check("druga aplikacija u prvom planu: nista", camera(exe="claude.exe"), (False, "igrac je pomerio mis", 0))
check("prekidac korisnika: nista", camera(hold=True), (False, "igrac je pomerio mis", 0))
check("Claude nije pitan: log to i kaze", unblock(FakeScreen(border=(40, 90, 40))),
      (True, "ekran nije zatamnjen, Claude nije pitan", 0))

print("\nSVE PROLAZI" if ok else "\nIMA GRESAKA")
sys.exit(0 if ok else 1)
