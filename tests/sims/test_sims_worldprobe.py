"""Proba sveta (faza R, R2.1), strana bota: cisti delovi, veza sa modom, tok probe.

Lazni ekran, lazne ruke i lazan mod: nista ne pomera pravi mis, ne slika pravi ekran i
ne zove pravi API.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_worldprobe.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from simsbot.hands import screen, windows  # noqa: E402
from simsbot.hands import world_probe as wp  # noqa: E402
from hands_fakes import GAME, Clock, line  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


# ---------------------------------------------------------------- cisti delovi
print("\n== cisti delovi ==")

print("\n-- frame_diff i motion --")
dark, bright = np.zeros((40, 40, 4), dtype=np.uint8), np.full((40, 40, 4), 10, dtype=np.uint8)
check("frame_diff iste slike", wp.frame_diff(dark, dark), 0.0)
check("frame_diff razlika 10", round(wp.frame_diff(dark, bright), 3), 10.0)
check("frame_diff ne guta uint8", round(wp.frame_diff(bright, dark), 3), 10.0)

quiet = [(i * 0.05, 0.3) for i in range(20)]
check("jedan skok", wp.motion(quiet[:5] + [(0.25, 40.0)] + quiet[6:], 0.3).kind, "jump")
smooth = [(i * 0.05, 0.3) for i in range(4)] + [(0.2 + i * 0.05, 6.0) for i in range(10)] + [(0.7 + i * 0.05, 0.3) for i in range(5)]
m = wp.motion(smooth, 0.3)
check("deset slika po 6 kroz 0.5 s je glatko", (m.kind, m.moving_frames), ("smooth", 10))
check("trajanje 0.45-0.5 s", 0.45 <= m.seconds <= 0.5, True)
check("sve ispod praga je mirno", wp.motion([(i * 0.05, 1.5) for i in range(20)], 0.3).kind, "still")
check("visok sum podize prag", wp.motion(smooth, 3.0).kind, "still")
check("nema uzoraka", wp.motion([], 0.1).kind, "still")
check("dve pokretne slike u razmaku 0.2 s nisu ni skok ni glatko", wp.motion([(0.0, 9.0), (0.2, 9.0)], 0.1).kind, "unclear")

print("\n-- tacke za hover --")
points = wp.hover_points(GAME)
check("18 tacaka", len(points), 18)
check("prva je sredina", points[0], (0.0, 0.0, 960, 600))
check("prvih 6 su srednja kolona", [p[0] for p in points[:6]], [0.0] * 6)
check("pa leva pa desna", ([p[0] for p in points[6:12]], [p[0] for p in points[12:]]), ([-0.04] * 6, [0.04] * 6))
check("sve u prozoru uvucenom 60 px", all(GAME.x + 60 <= p[2] < GAME.x + GAME.w - 60 and GAME.y + 60 <= p[3] < GAME.y + GAME.h - 60
                                           for p in points), True)
small = wp.hover_points(screen.Rect(100, 50, 300, 200))
check("mali prozor: tacke ostaju u njemu", all(100 <= p[2] < 400 and 50 <= p[3] < 250 for p in small), True)
check("best_point: najbliza sredini", wp.best_point([(0.0, -0.15, 960, 420), (0.0, -0.05, 960, 540), (0.04, -0.05, 1037, 540)]),
      (0.0, -0.05, 960, 540))
check("best_point bez pogodaka", wp.best_point([]), None)

print("\n-- natpisi menija --")
STRINGS = SimpleNamespace(strings={0x7001: "Friendly", 0x7002: "Jokes", 0x7003: "More Choices", 0x11: "Grab a Snack",
                                   0x12: "Have Quick Meal", 0x13: "Chat", 0x14: "Tell Joke", 0x15: "Debug Thing",
                                   0x16: "Hidden Item", 0x17: "Watch"})


def name(code):
    return {"key": "0x%X" % code}


def item(item_id, code, cat=None, safe=True):
    return {"id": item_id, "name": name(code), "cat": cat, "safe": safe}


MENU = {"items": [item(1, 0x11), item(2, 0x15, safe=False), item(3, 0x13, "7001"), item(4, 0x14, "7002"),
                  item(5, 0x12, "7003"), {"id": 6, "name": None, "cat": None, "safe": True}],
        "categories": {"7001": {"name": name(0x7001), "parent": None, "special": None},
                       "7002": {"name": name(0x7002), "parent": "7001", "special": None},
                       "7003": {"name": name(0x7003), "parent": None, "special": "MORE_CATEGORY"}}}
labels = wp.menu_labels(MENU, STRINGS)
check("prvi nivo: stavke bez kategorije + najvise kategorije, bez Jokes",
      [l.text for l in labels], ["Grab a Snack", "Debug Thing", "Friendly", "More Choices"])
check("Friendly sadrzi i stavku iz Jokes", [l.item_ids for l in labels if l.text == "Friendly"], [[3, 4]])
check("kategorija ima kljuc, stavka nema", [l.category for l in labels], [None, None, "7001", "7003"])
sub = wp.submenu_labels(MENU, "7001", STRINGS)
check("podmeni Friendly: Chat i Jokes", [l.text for l in sub], ["Chat", "Jokes"])
check("podmeni Jokes", [l.text for l in wp.submenu_labels(MENU, "7002", STRINGS)], ["Tell Joke"])
check("tekst bez imena u igri se preskace", wp.menu_labels({"items": [item(9, 0x999)], "categories": {}}, STRINGS), [])
check("izbor u kategoriji: Friendly > Chat", wp.choose_item(MENU, STRINGS, True)[0], ["Friendly", "Chat"])
check("izbor van kategorije: prva sigurna na prvom nivou", wp.choose_item(MENU, STRINGS, False)[0], ["Grab a Snack"])
check("izbor vraca stavku sa servera", wp.choose_item(MENU, STRINGS, False)[1]["id"], 1)
unsafe = {"items": [item(1, 0x11, safe=False), item(2, 0x13, "7001", safe=False)], "categories": MENU["categories"]}
check("nesigurne se nikad ne biraju", (wp.choose_item(unsafe, STRINGS, False), wp.choose_item(unsafe, STRINGS, True)), (None, None))
only_cat = {"items": [item(2, 0x12, "7003")], "categories": MENU["categories"]}
check("bez stavke van kategorije ide iz kategorije", wp.choose_item(only_cat, STRINGS, False)[0], ["More Choices", "Have Quick Meal"])
check("sim bez Friendly uzima prvu kategoriju sa sigurnom", wp.choose_item(only_cat, STRINGS, True)[0], ["More Choices", "Have Quick Meal"])
check("sim bez ijedne kategorije uzima prvi nivo", wp.choose_item({"items": [item(1, 0x11)], "categories": {}}, STRINGS, True)[0], ["Grab a Snack"])
deep = {"items": [item(4, 0x14, "7002"), item(3, 0x13, "7001")], "categories": MENU["categories"]}
check("u kategoriji ide stavka sa manje klikova", wp.choose_item(deep, STRINGS, True)[0], ["Friendly", "Chat"])

view = windows.View(GAME, None, [line("Grab a Snack", 700, 300), line("Friendly", 900, 400), line("Watch TV", 100, 100)])
hits = wp.label_hits(view, labels)
check("label_hits: nadjeni natpisi i mesta", sorted(hits), ["Friendly", "Grab a Snack"])
check("label_hits: [x, y, skor, procitano]", (hits["Friendly"][0:2], hits["Friendly"][2], hits["Friendly"][3]),
      ([int(900 + 8 * 9 / 2), 407], 1.0, "Friendly"))

print("\n-- izvestaj --")
REPORT = {
    "status": "GOTOVO", "time": "2026-10-22 14:05:11", "seconds": 171, "window": [1920, 1080],
    "features": ["world", "reload_mod", "knock"], "speed_before": "NORMAL", "speed_after": "PAUSED",
    "started": 4, "cancelled": 4, "camera_events": 7,
    "edge": {"30": "still", "10": "still", "2": "smooth"}, "safe_margin_px": 10, "hover_works": True,
    "targets": [
        {"kind": "fridge", "present": True, "camera": {"kind": "smooth", "seconds": 0.62}, "center_hit": False,
         "best": {"dy": -0.05, "dy_px": -54}, "click": {"hit": True, "target": "fridge", "pick": {"type": "PICK_OBJECT", "level": 0}},
         "menu": {"server": 11, "found": 9, "scale": 1},
         "choice": {"path": ["Grab a Snack"], "queued": True, "source": "pie_menu", "cancelled": True},
         "close": {"method": "esc", "closed": True}, "menu_names": ["Cook... [kat]", "Grab a Snack"]},
        {"kind": "bed", "present": True, "camera": {"kind": "still", "seconds": 0.0}, "center_hit": True,
         "best": {"dy": 0.0, "dy_px": 0}, "click": {"hit": False, "target": None, "pick": {"type": "PICK_WALL", "level": 0}},
         "menu": {"server": 3, "found": 0, "scale": 2}, "choice": {"note": "klik nije pogodio cilj"},
         "close": {"method": "empty", "closed": False}},
        {"kind": "toilet", "present": False},
    ],
    "notes": ["toilet: klik pogodio PICK_WALL (zid) - predmet iza zida"],
}
text = wp.summary_text(REPORT)
rows = text.splitlines()
check("prvi red", rows[0], "R2.1 proba sveta: GOTOVO")
check("drugi red", rows[1], "vreme 2026-10-22 14:05:11, trajanje 171 s, prozor 1920x1080, mod features world,reload_mod,knock")
check("igra", rows[2], "igra: pauzirana (pre probe NORMAL); pokrenuto 4, otkazano 4")
check("kamera", rows[3], "kamera: glatko 1/2 (0.62-0.62 s), skok 0/2, mirno 1/2; dogadjaji kamere od klijenta: 7")
check("ivica", rows[4], "ivica: 30 px mirno, 10 px mirno, 2 px POMERA -> EDGE_MARGIN_PX >= 10")
check("hover", rows[5], "hover (has_choices pri prelasku): DA")
check("tabela: zaglavlje + red po cilju", [r.split(" | ")[0].strip() for r in rows[6:10]], ["cilj", "fridge", "bed", "toilet"])
check("red frizidera", "glatko 0.62" in rows[7] and "-0.05 (-54)" in rows[7] and "fridge PICK_OBJECT sp.0" in rows[7]
      and "11 / 9 (s1)" in rows[7] and "Grab a Snack\" u redu (pie_menu), otkazano" in rows[7] and "esc: zatvoren" in rows[7], True)
check("red kreveta pokazuje promasaj i ostao meni", "PROMASIO" in rows[8] and "empty: OSTAO" in rows[8], True)
check("cilj koga nema", "nema na placu" in rows[9], True)
check("meni redom", "meni fridge (server redom): Cook... [kat], Grab a Snack" in rows, True)
check("napomene", rows[-2:], ["NAPOMENE:", "- toilet: klik pogodio PICK_WALL (zid) - predmet iza zida"])
check("ASCII", text.isascii(), True)
check("PREKINUTO sa razlogom", wp.summary_text({"status": "PREKINUTO", "reason": "igrac je uzeo mis"}).splitlines()[0],
      "R2.1 proba sveta: PREKINUTO (igrac je uzeo mis)")
check("NIJE POKRENUTO sa razlogom", wp.summary_text({"status": "NIJE POKRENUTO", "reason": "igra nije pokrenuta"}).splitlines()[0],
      "R2.1 proba sveta: NIJE POKRENUTO (igra nije pokrenuta)")

# ---------------------------------------------------------------- veza sa modom
print("\n== ModLink ==")


class FakeTime:
    """Lazni sat: spavanje samo pomera vreme (a po potrebi poziva kuku, koja glumi mod)."""

    def __init__(self):
        self.now, self.hook = 100.0, None

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        if self.hook is not None:
            self.hook()


t = FakeTime()
link = wp.ModLink(t.clock, t.sleep, wall=lambda: 0.0)   # brojevi od 1, da se lako citaju
check("pre prvog stanja: 0 s, prazno", (link.connected_for(), link.state(), link.last_n()), (0.0, {}, 0))
r = link.on_state({"state": {"features": ["world"], "game_running": True}})
check("odgovor bez naloga", r, {"ok": True, "action": None, "want_options": False, "windows": True})
check("bez reload_mod feature-a nema reload_mod", "reload_mod" in r, False)
t.now += 2
check("connected_for", link.connected_for(), 2.0)
check("stanje se pamti", link.state()["game_running"], True)

cmd = link.send("start")
check("send vraca broj komande", cmd, 1)
r = link.on_state({"state": {"features": ["world"]}})
check("komanda ide u odgovor", r["world"], {"cmd": 1, "do": "start", "seen": 0})
check("wait_done bez ishoda istekne", (link.wait_done(1, 0.5), round(t.now, 1)), (None, 102.5))
r = link.on_state({"state": {"features": ["world"], "world": {"active": True, "done": {"cmd": 1, "do": "start", "ok": True, "result": "pocelo"},
                                                             "events": [{"n": 1, "what": "camera"}, {"n": 2, "what": "hover", "target_id": 101}]}}})
check("posle done-a ista komanda, isti broj", r["world"]["cmd"], 1)
check("seen je najveci primljen n", r["world"]["seen"], 2)
check("wait_done daje ishod", link.wait_done(1, 1.0)["result"], "pocelo")
link.on_state({"state": {"world": {"events": [{"n": 2, "what": "hover", "target_id": 101}, {"n": 3, "what": "menu"}]}}})
check("dogadjaji bez duplikata", [e["n"] for e in link.events()], [1, 2, 3])
check("filter po vrsti", [e["n"] for e in link.events(what="hover")], [2])
check("filter posle n", [e["n"] for e in link.events(after=1)], [2, 3])
check("last_n", link.last_n(), 3)
check("wait_event nalazi odmah", link.wait_event("menu", 0, 1.0)["n"], 3)
check("wait_event samo novije od after", link.wait_event("menu", 3, 0.3), None)
t.hook = lambda: link.on_state({"state": {"world": {"events": [{"n": 4, "what": "select", "ok": True}]}}})
check("wait_event ceka dogadjaj koji stigne", link.wait_event("select", 3, 1.0)["n"], 4)
t.hook = None
cmd2 = link.send("focus", target=101)
r = link.on_state({"state": {}})
check("nova komanda ima novi broj i polja", r["world"], {"cmd": 2, "do": "focus", "target": 101, "seen": 4})

# druga proba u istoj igri: mod pamti najveci broj naloga, pa nova proba mora da krene iznad stare
first = wp.ModLink(t.clock, t.sleep, wall=lambda: 1_000_000.0)
first_cmds = [first.send("start"), first.send("focus", target=1), first.send("end")]
second = wp.ModLink(t.clock, t.sleep, wall=lambda: 1_000_060.0)   # minut kasnije
check("druga proba: prvi nalog veci od svih naloga prve", second.send("start") > max(first_cmds), True)
check("bez zadatog sata brojevi idu od vremena pokretanja", wp.ModLink(t.clock, t.sleep).send("start") > 1_000_000_000, True)

# reload_mod: samo uz feature i samo prvih 5 s od prvog stanja koje ga ima
t = FakeTime()
link = wp.ModLink(t.clock, t.sleep)
check("bez feature-a nikad", "reload_mod" in link.on_state({"state": {"features": ["world"]}}), False)
t.now += 1
check("prvo stanje sa feature-om", link.on_state({"state": {"features": ["world", "reload_mod"]}}).get("reload_mod"), True)
t.now += 4.5
check("jos u prvih 5 s", link.on_state({"state": {"features": ["world", "reload_mod"]}}).get("reload_mod"), True)
t.now += 1.0
check("posle 5 s nema", "reload_mod" in link.on_state({"state": {"features": ["world", "reload_mod"]}}), False)

# prozor igre koji proba zatvara
t = FakeTime()
link = wp.ModLink(t.clock, t.sleep)
link.close_window(77)
link.close_window(77)
check("close_window: jednom", [link.on_state({"state": {}}).get("window") for _ in range(3)],
      [{"id": 77, "response": "cancel"}, None, None])

# ---------------------------------------------------------------- tok probe
print("\n== tok probe ==")

import json  # noqa: E402
import random  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

from hands_fakes import FakeBackend  # noqa: E402
from simsbot.hands.input import KEYS, Hands  # noqa: E402

WINDOW = screen.Rect(100, 50, 1600, 900)
CX, CY = WINDOW.x + WINDOW.w // 2, WINDOW.y + WINDOW.h // 2
TEXTURE = np.random.RandomState(5).randint(0, 256, 4096).astype(np.uint8)

TARGETS = [
    {"kind": "fridge", "id": 101, "name": "fridgeCheap", "name_key": None, "pos": [2.0, 0.0, 0.0], "level": 0, "distance": 2.0},
    {"kind": "bed", "id": 102, "name": "bedDouble", "name_key": None, "pos": [4.0, 0.0, 1.0], "level": 0, "distance": 4.0},
    {"kind": "toilet", "id": 103, "name": "toiletCheap", "name_key": None, "pos": [6.0, 0.0, 1.0], "level": 0, "distance": 6.0},
    {"kind": "sim", "id": 900, "name": "Bella", "name_key": None, "pos": [3.0, 0.0, 3.0], "level": 0, "distance": 3.0},
    {"kind": "self", "id": 800, "name": "Lumi", "name_key": None, "pos": [0.0, 0.0, 0.0], "level": 0, "distance": 0.0},
]
# zona pogotka u udelu visine prozora oko sredine, po cilju; toilet je ceo zid
ZONES = {101: (-0.17, -0.03), 102: (-0.083, 0.083), 900: (-0.12, 0.02), 800: (-0.10, 0.10)}
TEXTS = {0x101: "Grab a Snack", 0x102: "Cook...", 0x103: "Debug Fridge", 0x104: "Have Quick Meal", 0x111: "Take a Nap",
         0x112: "Cuddle", 0x121: "Chat", 0x122: "Tell Joke", 0x123: "Debug Sim", 0x124: "Dance", 0x131: "Watch",
         0x132: "Debug Self", 0x141: "Go Here", 0x7001: "Friendly", 0x7002: "Jokes", 0x7003: "More Choices"}
FAKE_STRINGS = SimpleNamespace(strings=TEXTS)
CATEGORIES = {"7001": {"name": name(0x7001), "parent": None, "special": None},
              "7002": {"name": name(0x7002), "parent": "7001", "special": None},
              "7003": {"name": name(0x7003), "parent": None, "special": "MORE_CATEGORY"}}


def entry(item_id, code, cat=None, safe=True):
    return {"id": item_id, "name": name(code), "cat": cat, "safe": safe, "aff": "aff_%x" % code}


MENUS = {
    101: [entry(1, 0x101), entry(2, 0x102, safe=False), entry(3, 0x103, safe=False), entry(4, 0x104, "7003")],
    102: [entry(11, 0x111), entry(12, 0x112, "7003")],
    900: [entry(21, 0x121, "7001"), entry(22, 0x122, "7002"), entry(23, 0x123, safe=False), entry(24, 0x124, "7003")],
    800: [entry(31, 0x131), entry(32, 0x132, safe=False)],
    0: [entry(41, 0x141, safe=False)],
}


class FakeWorld:
    """Lazna igra: kamera, sta je pod kursorom, kruzni meni, red radnji. Sve u pikselima ekrana."""

    def __init__(self, clock):
        self.clock = clock
        self.events, self.n = [], 0
        self.focus_id, self.cam_from, self.cam_to, self.cam_t0, self.pan = 800, 0.0, 0.0, None, 0.0
        self.camera_mode = "smooth"          # smooth | jump | still
        self.hover_enabled = True
        self.esc_opens_game_menu = False     # Esc zatvori meni, ali otvori i meni igre
        self.empty_opens_gohere = False      # klik u prazno zatvori meni, pa otvori "Go Here"
        self.ocr_blind_at_1 = False          # na razmeri 1 se ne cita nista
        self.window_after_select = None
        self.edge_px = 3                     # kursor ovoliko od desne ivice pomera kameru
        self.menu, self.game_menu = None, False
        self.queue, self.started, self.pending, self.next_id = [], [], [], 5000
        self.last_tick_pos = self.last_hover_pos = None
        self.window = None
        self.esc_count = 0

    # ---- dogadjaji
    def add(self, event):
        self.n += 1
        self.events.append(dict(event, n=self.n))

    # ---- kamera
    def position(self):
        t = self.clock.now
        if self.cam_t0 is None:
            base = self.cam_to
        elif self.camera_mode == "still":
            base = self.cam_from
        elif self.camera_mode == "jump":
            base = self.cam_to if t >= self.cam_t0 + 0.2 else self.cam_from
        else:
            frac = min(1.0, max(0.0, (t - self.cam_t0 - 0.2) / 0.5))
            base = self.cam_from + (self.cam_to - self.cam_from) * frac
        return base + self.pan

    def focus(self, target_id):
        self.cam_from, self.cam_t0, self.pan = self.position(), self.clock.now, 0.0
        self.cam_to = 100.0 * (target_id % 7) + 50.0
        self.focus_id, self.last_hover_pos = target_id, None
        target = next(t for t in TARGETS if t["id"] == target_id)
        self.add({"what": "camera", "target": [target["pos"][0] + 0.3, 0.0, target["pos"][2]], "camera": [9.0, 8.0, 9.0], "follow": False})

    def frame(self, region=None):
        width, height = (96, 64) if region is None else (48, 32)
        columns = TEXTURE[(np.arange(width) + int(round(self.position()))) % len(TEXTURE)]
        image = np.zeros((height, width, 4), dtype=np.uint8)
        image[:, :, 0] = image[:, :, 1] = image[:, :, 2] = columns
        return image

    # ---- sta je pod kursorom
    def pick_at(self, x, y):
        """(id cilja ili None, ime, tip pogotka)"""
        if self.focus_id == 103:
            return None, None, "PICK_WALL"
        zone = ZONES.get(self.focus_id)
        if zone and abs(x - CX) <= 0.1 * WINDOW.w and CY + zone[0] * WINDOW.h <= y <= CY + zone[1] * WINDOW.h:
            target = next(t for t in TARGETS if t["id"] == self.focus_id)
            return target["id"], target["name"], "PICK_SIM" if target["kind"] in ("sim", "self") else "PICK_OBJECT"
        return None, None, "PICK_FLOOR"

    def tick(self, dt, pos):
        if self.last_tick_pos == pos and pos != self.last_hover_pos and self.hover_enabled:
            self.last_hover_pos = pos
            target_id, target, pick = self.pick_at(*pos)
            self.add({"what": "hover", "target_id": target_id, "target": target, "interactable": target_id is not None,
                      "pick": {"type": pick, "target_id": target_id, "level": 0}})
        self.last_tick_pos = pos
        if pos[0] >= WINDOW.x + WINDOW.w - 1 - self.edge_px:
            self.pan += 250.0 * dt
        for ready, interaction_id in list(self.pending):
            if self.clock.now >= ready:
                self.pending.remove((ready, interaction_id))
                self.started.append(interaction_id)

    # ---- meni
    def open_menu(self, x, y, target_id, target, pick):
        items = MENUS.get(target_id or 0)
        event = {"what": "menu", "ref": 1, "target_id": target_id, "target": target,
                 "pick": {"type": pick, "target_id": target_id, "level": 0}, "count": len(items), "items": items,
                 "categories": CATEGORIES}
        self.add(event)
        self.menu = {"event": event, "pos": (x, y), "category": None}

    def entries(self):
        if self.menu is None:
            return []
        event, category = self.menu["event"], self.menu["category"]
        labels = wp.menu_labels(event, FAKE_STRINGS) if category is None else wp.submenu_labels(event, category, FAKE_STRINGS)
        x, y = self.menu["pos"]
        return [(label, x + 140, y - 120 + 40 * i) for i, label in enumerate(labels)]

    def click(self, x, y):
        if self.game_menu:
            return
        if self.menu is not None:
            for label, lx, ly in self.entries():
                if lx - 4 <= x <= lx + len(label.text) * 10 + 4 and ly - 4 <= y <= ly + 18:
                    self.choose(label)
                    return
            self.menu = None
            if self.empty_opens_gohere:
                self.open_menu(x, y, None, None, "PICK_FLOOR")
            return
        target_id, target, pick = self.pick_at(x, y)
        if pick != "PICK_WALL":
            self.open_menu(x, y, target_id, target, pick)

    def choose(self, label):
        if label.category is not None:
            self.menu["category"] = label.category
            return
        item_id = label.item_ids[0]
        item = next(i for items in MENUS.values() for i in items if i["id"] == item_id)
        self.add({"what": "select", "choice_id": item_id, "ref": 1, "ok": True, "result": "True"})
        self.next_id += 1
        self.queue.append({"id": self.next_id, "name": item["aff"], "guid": 1, "source": "pie_menu", "target_id": 101, "state": "queued"})
        self.pending.append((self.clock.now + 0.6, self.next_id))
        self.menu = None
        if self.window_after_select:
            self.window = dict(self.window_after_select)

    def key(self, scan):
        if scan != KEYS["esc"][0]:
            return
        self.esc_count += 1
        if self.game_menu:
            self.game_menu = False
        elif self.menu is not None:
            self.menu = None
            self.game_menu = self.esc_opens_game_menu
        else:
            self.game_menu = True

    def wheel(self, pos, notches):
        pass

    def char(self, ch):
        pass

    # ---- ekran
    def image(self):
        return self.frame(None)

    def lines(self, scale=1):
        if self.game_menu:
            return [line(word, 800 - WINDOW.x, 300 + 40 * i - WINDOW.y) for i, word in enumerate(("Resume", "Options", "Save", "Exit"))]
        if self.ocr_blind_at_1 and scale == 1:
            return []
        return [line(label.text, lx - WINDOW.x, ly - WINDOW.y) for label, lx, ly in self.entries()]


class WorldBackend(FakeBackend):
    """Lazne ruke koje javljaju svetu i protok vremena (u koracima od 0.1 s) i svaki pokret."""

    def __init__(self, clock, world):
        super().__init__(clock, world)
        self.world, self.moved_to = world, []

    def sleep(self, seconds):
        left = seconds
        while left > 1e-9:
            step = min(0.1, left)
            self.clock.now += step
            left -= step
            self.world.tick(step, self.pos)

    def move(self, x, y):
        super().move(x, y)
        self.moved_to.append(self.pos)


class WorldEyes:
    def __init__(self, world):
        self.world, self.scales = world, []

    def look(self, scale=1):
        self.scales.append(scale)
        return windows.View(WINDOW, self.world.image(), self.world.lines(scale))


class FakeMod:
    """Lazan mod sa istim metodama kao ModLink, sinhron: nalog se izvrsi cim se posalje."""

    def __init__(self, world, backend, targets=None, fail_start=False):
        self.world, self.backend, self.targets, self.fail_start = world, backend, targets or TARGETS, fail_start
        self.commands, self.done, self.closed_windows = [], {}, []
        self.active = False

    def state(self):
        w = self.world
        state = {"features": ["world", "reload_mod", "knock"], "game_running": True, "name": "Lumi", "speed": "PAUSED"}
        if self.active:
            state["world"] = {"active": True, "speed_before": "NORMAL", "targets": list(self.targets), "queue": list(w.queue),
                              "started": list(w.started), "events": []}
        if w.window:
            state["window"] = w.window
        return state

    def connected_for(self):
        return 100.0

    def send(self, do, **fields):
        cmd = len(self.commands) + 1
        self.commands.append((do, fields))
        w = self.world
        ok, result = True, do
        if do == "start":
            ok, result = (False, "nema aktivnog Sima") if self.fail_start else (True, "pocelo")
            self.active = ok
        elif do == "focus":
            if any(t["id"] == fields["target"] for t in TARGETS):
                w.focus(fields["target"])
                result = "focus_on_object"
            else:
                ok, result = False, "nema predmeta"
        elif do == "cancel":
            if fields["id"] in w.started:
                w.queue = [r for r in w.queue if r["id"] != fields["id"]]
                result = "otkazano"
            else:
                ok, result = False, "nije pokrenuto u probi"
        elif do == "end":
            self.active = False
        self.done[cmd] = {"cmd": cmd, "do": do, "ok": ok, "result": result}
        return cmd

    def wait_done(self, cmd, timeout):
        return self.done.get(cmd)

    def events(self, after=0, what=None):
        return [e for e in self.world.events if e["n"] > after and (what is None or e["what"] == what)]

    def last_n(self):
        return self.world.n

    def wait_event(self, what, after, timeout):
        found = self.events(after, what)
        if found:
            return found[0]
        self.backend.sleep(timeout)
        found = self.events(after, what)
        return found[0] if found else None

    def close_window(self, window_id):
        self.closed_windows.append(window_id)
        self.world.window = None


def run_probe(kinds=wp.TARGET_ORDER, setup=None, refocus_ok=True, targets=None, fail_start=False, seed=7, max_seconds=wp.RUN_MAX_SECONDS):
    clock = Clock()
    world = FakeWorld(clock)
    backend = WorldBackend(clock, world)
    mod = FakeMod(world, backend, targets, fail_start)
    hands = Hands(backend, random.Random(seed))
    out = Path(tempfile.mkdtemp()) / "world"
    refocused = []

    def refocus():
        refocused.append(clock.now)
        backend.exe = "ts4_x64.exe" if refocus_ok else "opera.exe"
        return refocus_ok

    if setup:
        setup(world, backend, mod)
    eyes = WorldEyes(world)
    probe = wp.WorldProbe(hands, eyes, lambda region=None: world.frame(region), mod, out, FAKE_STRINGS, refocus)
    report = probe.run(kinds, max_seconds)
    return SimpleNamespace(report=report, world=world, backend=backend, mod=mod, out=out, probe=probe, eyes=eyes, refocused=refocused,
                           rows={r["kind"]: r for r in report["targets"]})


def keys_pressed(run):
    return [e[1] for e in run.backend.events if e[0] == "key"]


def summary_of(run):
    return (run.out / "summary.txt").read_text(encoding="utf-8")


print("\n-- pun prolaz --")
full = run_probe()
rows, report = full.rows, full.report
check("status", (report["status"], report["reason"]), ("GOTOVO", None))
check("komande: start prvo, end poslednje", (full.mod.commands[0][0], full.mod.commands[-1][0]), ("start", "end"))
check("proba ne kuca: samo esc, nikad char ni tockic", ({e[0] for e in full.backend.events} - {"down", "up", "key"}, set(keys_pressed(full))),
      (set(), {0x01}))
check("svi klikovi u prozoru", all(WINDOW.contains(x, y) for x, y in full.backend.clicks()), True)
check("svi pokreti u prozoru", all(WINDOW.contains(x, y) for x, y in full.backend.moved_to), True)
check("nista nije ostalo otvoreno", (full.world.menu, full.world.game_menu, full.world.queue), (None, False, []))
check("ivica: samo 2 px pomera", report["edge"], {"30": "still", "10": "still", "2": "smooth"})
check("sigurna ivica", report["safe_margin_px"], 10)
fridge = rows["fridge"]
check("frizider: kamera glatko, 0.3-0.7 s", (fridge["camera"]["kind"], 0.3 <= fridge["camera"]["seconds"] <= 0.7), ("smooth", True))
check("frizider: mod je dao nacin i dogadjaj kamere", (fridge["camera"]["how"], fridge["camera"]["events"], fridge["camera"]["distance"]),
      ("focus_on_object", 1, 0.3))
check("frizider: sredina promasi", fridge["center_hit"], False)
check("frizider: najbolja tacka dy -0.05", fridge["best"]["dy"], -0.05)
check("frizider: dy u pikselima", fridge["best"]["dy_px"], int(round(CY - 0.05 * WINDOW.h)) - CY)
check("frizider: hover pogodio 3 tacke", fridge["hover_hits"], 3)
check("frizider: klik pogodio", (fridge["click"]["hit"], fridge["click"]["target"], fridge["click"]["pick"]["type"]), (True, "fridgeCheap", "PICK_OBJECT"))
check("frizider: meni sa servera i sa ekrana", (fridge["menu"]["server"], fridge["menu"]["found"], fridge["menu"]["scale"]), (4, 4, 1))
check("frizider: imena redom, kategorija oznacena", fridge["menu_names"], ["Grab a Snack", "Cook...", "Debug Fridge", "Have Quick Meal [More Choices]"])
check("frizider: izbor u redu od igraca i otkazan", (fridge["choice"]["path"], fridge["choice"]["select_match"], fridge["choice"]["queued"],
                                                     fridge["choice"]["source"], fridge["choice"]["cancelled"]),
      (["Grab a Snack"], True, True, "pie_menu", True))
check("frizider: Esc zatvorio", (fridge["close"]["method"], fridge["close"]["closed"], fridge["close"]["new_menu"]), ("esc", True, False))
bed = rows["bed"]
check("krevet: sredina pogadja", (bed["center_hit"], bed["best"]["dy"]), (True, 0.0))
check("krevet: zatvaranje klikom u prazno", (bed["close"]["method"], bed["close"]["closed"], bed["close"]["new_menu"]), ("empty", True, False))
empty_y = bed["close"]["empty_at"][1]
check("krevet: tacka praznog klika je van kreveta", not (CY + ZONES[102][0] * WINDOW.h <= empty_y <= CY + ZONES[102][1] * WINDOW.h), True)
toilet = rows["toilet"]
check("WC: iza zida, klik bez menija", (toilet["click"]["menu_event"], toilet["close"].get("note")), (False, "nije bilo menija"))
check("WC: hover kaze da je zid", toilet["click"]["pick"]["type"], "PICK_WALL")
check("WC: napomena i red u tabeli", ("toilet: klik (900, 500) nije dao kruzni meni (PICK_WALL)" in report["notes"],
                                      any("nema menija (PICK_WALL)" in l and "esc: nije bilo menija" in l for l in summary_of(full).splitlines())),
      (True, True))
check("sim: izbor kroz Friendly", (rows["sim"]["choice"]["path"], rows["sim"]["choice"]["queued"], rows["sim"]["choice"]["cancelled"]),
      (["Friendly", "Chat"], True, True))
check("sim: klik u prazno, zatvoreno", (rows["sim"]["close"]["method"], rows["sim"]["close"]["closed"]), ("empty", True))
check("self: izbor i Esc", (rows["self"]["choice"]["queued"], rows["self"]["close"]["method"], rows["self"]["close"]["closed"]), (True, "esc", True))
check("pokrenuto i otkazano", (report["started"], report["cancelled"]), (4, 4))
check("igra ostaje pauzirana", report["speed_after"], "PAUSED")
check("hover radi", report["hover_works"], True)
check("dogadjaji kamere", report["camera_events"] >= 6, True)
check("report ima prozor i mod features", (report["window"], report["features"]), ([1600, 900], ["world", "reload_mod", "knock"]))
files = sorted(p.name for p in full.out.iterdir())
check("fajlovi: summary, world, start, ivice", all(n in files for n in ("summary.txt", "world.json", "00-start.png", "00-edge-30.png", "00-edge-2.png")), True)
check("fajlovi: slike po cilju", all("01-fridge-%s" % n in files for n in ("cam-first.png", "cam-last.png", "hover.png", "click.png", "menu.png",
                                                                              "menu.json", "queued.png", "close.png")), True)
check("summary: prvi red", summary_of(full).splitlines()[0], "R2.1 proba sveta: GOTOVO")
saved = json.loads((full.out / "world.json").read_text(encoding="utf-8"))
check("world.json je ceo izvestaj", (saved["status"], [r["kind"] for r in saved["targets"]]), ("GOTOVO", ["fridge", "bed", "toilet", "sim", "self"]))
menu_json = json.loads((full.out / "01-fridge-menu.json").read_text(encoding="utf-8"))
check("menu.json: stavke, natpisi, nadjeno, uglovi", (len(menu_json["items"]), len(menu_json["labels"]), len(menu_json["found"]),
                                                      sorted(menu_json["corners"])), (4, 4, 4, ["bottom", "left", "right", "top"]))
check("summary: tabela ima red po cilju", [l.split(" | ")[0].strip() for l in summary_of(full).splitlines()
                                            if l.split(" | ")[0].strip() in ("fridge", "bed", "toilet", "sim", "self")],
      ["fridge", "bed", "toilet", "sim", "self"])

print("\n-- igrac pomeri mis --")
drift = run_probe(setup=lambda w, b, m: setattr(b, "drift_at", 150))
check("PREKINUTO", (drift.report["status"], drift.report["reason"]), ("PREKINUTO", "igrac je uzeo mis"))
check("end ipak poslat", drift.mod.commands[-1][0], "end")
check("summary: prvi red", summary_of(drift).splitlines()[0], "R2.1 proba sveta: PREKINUTO (igrac je uzeo mis)")

print("\n-- igra nije u prvom planu --")
away = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(b, "leave_at", 150))
check("vracena napred, nastavlja", (away.report["status"], len(away.refocused)), ("GOTOVO", 1))
check("napomena", any("prvom planu" in n for n in away.report["notes"]), True)
gone = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(b, "leave_at", 150), refocus_ok=False)
check("ne moze da se vrati - PREKINUTO", (gone.report["status"], gone.report["reason"]), ("PREKINUTO", "igra nije u prvom planu"))
check("end ipak poslat", gone.mod.commands[-1][0], "end")

print("\n-- mod odbija probu --")
refused = run_probe(fail_start=True)
check("NIJE POKRENUTO", (refused.report["status"], refused.report["reason"]), ("NIJE POKRENUTO", "mod: nema aktivnog Sima"))
check("nijedan pokret ni klik", (refused.backend.moves, refused.backend.events), (0, []))
check("summary postoji", summary_of(refused).splitlines()[0], "R2.1 proba sveta: NIJE POKRENUTO (mod: nema aktivnog Sima)")

print("\n-- cilj koga nema na placu --")
no_sim = run_probe(kinds=("sim", "self"), targets=[t for t in TARGETS if t["kind"] != "sim"])
check("sim: nema na placu", no_sim.rows["sim"], {"kind": "sim", "present": False})
check("self se ipak radi", no_sim.rows["self"]["click"]["hit"], True)

print("\n-- igra ne javlja hover: trazenje klikom --")
blind = run_probe(kinds=("fridge", "bed"), setup=lambda w, b, m: setattr(w, "hover_enabled", False))
fridge = blind.rows["fridge"]
check("hover_works False", blind.report["hover_works"], False)
check("trazenje klikom nalazi frizider na dy -0.05", (fridge["best"]["dy"], fridge["best"].get("by"), fridge["click"]["hit"]), (-0.05, "klik", True))
check("sredina promasena", fridge["center_hit"], False)
check("promaseni meni zatvoren Esc-om, pa izbor", (keys_pressed(blind)[0], fridge["choice"]["queued"]), (0x01, True))
check("krevet: sredina pogadja", (blind.rows["bed"]["center_hit"], blind.rows["bed"]["best"]["dy"]), (True, 0.0))
check("na kraju nista otvoreno", (blind.world.menu, blind.world.game_menu), (None, False))
only_wall = run_probe(kinds=("toilet",), setup=lambda w, b, m: setattr(w, "hover_enabled", False))
check("zid: 5 klikova bez menija pa klik na sredinu zapisa", (only_wall.rows["toilet"]["click"]["menu_event"], len(only_wall.backend.clicks())), (False, 6))

print("\n-- Esc otvara meni igre --")
gm = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(w, "esc_opens_game_menu", True))
check("meni igre zatvoren drugim Esc-om", (gm.world.game_menu, gm.world.esc_count), (False, 2))
check("napomena", any("Esc je otvorio meni igre" in n for n in gm.report["notes"]), True)
check("red zatvaranja", gm.rows["fridge"]["close"].get("game_menu"), True)

print("\n-- klik u prazno otvara Go Here --")
goto = run_probe(kinds=("fridge", "bed"), setup=lambda w, b, m: setattr(w, "empty_opens_gohere", True))
check("nov meni zatvoren Esc-om", (goto.rows["bed"]["close"]["new_menu"], goto.world.menu, goto.world.esc_count), (True, None, 2))
check("napomena sa stavkom", any("Go Here" in n for n in goto.report["notes"]), True)

print("\n-- OCR vidi tek uvecano --")
blur = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(w, "ocr_blind_at_1", True))
check("razmera 2", (blur.rows["fridge"]["menu"]["scale"], blur.rows["fridge"]["menu"]["found"]), (2, 4))
check("izbor radi i uvecano", blur.rows["fridge"]["choice"]["queued"], True)

print("\n-- izbor otvori prozor igre --")
dialog = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(w, "window_after_select", {"id": 77, "type": "dialog"}))
check("prozor zatvoren sa cancel", (dialog.mod.closed_windows, dialog.rows["fridge"]["choice"].get("window")), ([77], "dialog"))

print("\n-- kamera skace / ne radi --")
jumpy = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(w, "camera_mode", "jump"))
check("skok", jumpy.rows["fridge"]["camera"]["kind"], "jump")
still = run_probe(kinds=("fridge",), setup=lambda w, b, m: setattr(w, "camera_mode", "still"))
check("mirno", still.rows["fridge"]["camera"]["kind"], "still")

print("\n-- ogranicenja vremena --")
short = run_probe(max_seconds=60.0)
check("proba stane na vreme, i dalje GOTOVO", short.report["status"], "GOTOVO")
check("napomena o isteklom vremenu", any("isteklo" in n for n in short.report["notes"]), True)
check("preskoceni ciljevi nemaju red", len(short.report["targets"]) < 5, True)

print("\n-- scripts/world_probe.py --")
import importlib.util  # noqa: E402
import io  # noqa: E402
import socket  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402

spec = importlib.util.spec_from_file_location("world_probe_script", REPO / "scripts" / "world_probe.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def run_script(*args, **patches):
    """main() skripta sa lazno ne-pokrenutom igrom: nista ne dira pravu igru ni mis."""
    logs = Path(tempfile.mkdtemp())
    saved = {name: getattr(script, name) for name in ("LOG_DIR", *patches)}
    script.LOG_DIR = logs
    for name, value in patches.items():
        setattr(script, name, value)
    out = io.StringIO()
    old_argv, sys.argv = sys.argv, ["world_probe.py", *args]
    try:
        with redirect_stdout(out):
            code = script.main()
    finally:
        sys.argv = old_argv
        for name, value in saved.items():
            setattr(script, name, value)
    summaries = list(logs.rglob("summary.txt"))
    return code, out.getvalue().splitlines(), summaries[0].read_text(encoding="utf-8") if summaries else None, logs


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


code, out_lines, text, logs = run_script(find_game_hwnd=lambda: None)
check("nema igre: kod 2", code, 2)
check("nema igre: summary", text.splitlines()[0], "R2.1 proba sveta: NIJE POKRENUTO (igra nije pokrenuta)")
check("nema igre: poslednji red SUMMARY", out_lines[-1].startswith("SUMMARY: ") and out_lines[-1].endswith("summary.txt"), True)
check("nema igre: poruka", out_lines[-2], "NIJE POKRENUTO: igra nije pokrenuta")
check("nema igre: putanja je logs/hands/<vreme>/world", (logs / "hands").is_dir() and next((logs / "hands").iterdir()).name[:2] == "20", True)

busy = socket.socket()
busy.bind(("127.0.0.1", 0))
busy.listen(1)
port = busy.getsockname()[1]
code, out_lines, text, _ = run_script("--port", str(port), find_game_hwnd=lambda: 1)
busy.close()
check("port zauzet: kod 2", (code, out_lines[-2]), (2, "NIJE POKRENUTO: port %d zauzet - ugasi sims_bot.py / hands_probe.py" % port))

code, out_lines, text, _ = run_script("--port", str(free_port()), find_game_hwnd=lambda: 1, STATE_WAIT_SECONDS=0.5)
check("mod ne salje stanje: kod 2", (code, out_lines[-2].startswith("NIJE POKRENUTO: mod ne salje stanje")), (2, True))

code, out_lines, text, _ = run_script("--front-only", find_game_hwnd=lambda: None, bring_game_to_front=lambda hwnd: 1 / 0)
check("--front-only bez igre: kod 4, FRONT: nije uspelo, bez summary", (code, out_lines, text), (4, ["FRONT: nije uspelo"], None))
brought = []
code, out_lines, text, _ = run_script("--front-only", find_game_hwnd=lambda: 7, bring_game_to_front=lambda hwnd: brought.append(hwnd) or True)
check("--front-only sa igrom: kod 0, FRONT: ok, igra dovedena napred", (code, out_lines, brought), (0, ["FRONT: ok"], [7]))
code, out_lines, text, _ = run_script("--front-only", find_game_hwnd=lambda: 7, bring_game_to_front=lambda hwnd: False)
check("--front-only: igra se ne da dovesti napred: kod 4", (code, out_lines), (4, ["FRONT: nije uspelo"]))

check("nepoznat cilj", subprocess.run([sys.executable, str(REPO / "scripts" / "world_probe.py"), "--targets", "fridge,tv"],
                                      capture_output=True, text=True, cwd=REPO).returncode, 2)


def state_link(state):
    link = wp.ModLink()
    link.on_state({"state": state})
    return link


def stops_with(link):
    try:
        script.check_state(link)
    except script.Finish as stop:
        return stop.code, stop.reason
    return 0, None


good = {"features": ["world", "reload_mod", "knock"], "game_running": True, "name": "Lumi"}
check("stanje u redu", stops_with(state_link(good)), (0, None))
check("stara verzija moda: kod 3", stops_with(state_link({"features": ["knock"], "game_running": True, "name": "Lumi"}))[0], 3)
check("stara verzija: poruka kaze sta da se ukuca", "build.py --install, pa u igri lumi.reload" in stops_with(state_link({"game_running": True}))[1], True)
check("sejv nije ucitan: kod 2", stops_with(state_link(dict(good, game_running=False, name=None)))[0], 2)
script.WINDOW_WAIT_SECONDS = 0.3
check("otvoren prozor predugo: kod 2", stops_with(state_link(dict(good, window={"id": 1, "type": "picker"})))[0], 2)
script.WINDOW_WAIT_SECONDS = 10.0

print("\n-- scripts/world_probe.py --help --")
helped = subprocess.run([sys.executable, str(REPO / "scripts" / "world_probe.py"), "--help"], capture_output=True, text=True, cwd=REPO)
check("--help radi", (helped.returncode, "--targets" in helped.stdout, "--no-front" in helped.stdout, "--front-only" in helped.stdout),
      (0, True, True, True))

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
