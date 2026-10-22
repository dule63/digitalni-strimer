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
link = wp.ModLink(t.clock, t.sleep)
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

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
