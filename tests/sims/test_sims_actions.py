"""Radnje klikom na predmet (R2.2), strana bota: ModEvents, posao jedne radnje (run_click_job), ActionLead i LumiLead.

Lazne ruke, lazan svet, lazan mod i lazan Claude: nista ne pomera pravi mis, ne slika pravi ekran i ne zove
pravi API.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_actions.py
"""

import json
import logging
import random
import sys
import tempfile
from concurrent import futures
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from simsbot import action_lead  # noqa: E402
from simsbot.action_lead import ActionLead  # noqa: E402
from simsbot.hands import jobs as jobs_module  # noqa: E402
from simsbot.hands import pie  # noqa: E402
from simsbot.hands.input import KEYS, Hands  # noqa: E402
from simsbot.hands.jobs import ClickJob, ModEvents, run_click_job  # noqa: E402
from simsbot.hands.windows import Outcome  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPlayer, LumiTurn  # noqa: E402
from hands_fakes import Clock, FakeEyes  # noqa: E402
from pie_fakes import STRINGS, FakeWorld, WorldBackend, objects  # noqa: E402


class Records(logging.Handler):
    """Hvata poruke iz loga da test ne ispisuje beleske ruku."""

    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelno, record.getMessage()))


RECORDS = Records()
for name in ("simsbot", "sims-bot"):
    logging.getLogger(name).addHandler(RECORDS)
    logging.getLogger(name).propagate = False
    logging.getLogger(name).setLevel(logging.INFO)

ok = True
TMP = Path(tempfile.mkdtemp(prefix="actions-test-"))


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


FRIDGE_TARGET = {"id": 101, "type": "object_fridge", "name": "Fridge", "level": 0}
SIM_TARGET = {"id": 104, "type": "sim", "name": "Mia", "level": 0}
TERMINAL = ("done", "pushed", "failed")


# ---------------------------------------------------------------- lazni mod
class FakeMod:
    """Mod kakvog vidi bot: odgovara na naloge ruku kao ticker i na 0.5 s salje stanje (ModEvents.feed)."""

    def __init__(self, world, events, clock, labels, batch=7, target=FRIDGE_TARGET, confirm=True):
        self.world, self.events, self.clock = world, events, clock
        self.batch, self.confirm = batch, confirm
        self.items = [{"index": i, "id": "101:5004:%d" % i, "label": label, "status": "waiting", "target": target,
                       "step": None, "attempt": 0, "why": None, "interaction": None} for i, label in enumerate(labels)]
        self.current, self.pie_seen, self.selected_base = 0, 0, 0
        self.focus_calls = []
        self.version, self.seq = "t1", 0
        self.tick_at = self.fed_at = float("-inf")
        self.last_batch = None
        self.window = None      # otvoren prozor igre koji mod javlja botu ({"id": ...})
        self.over = False       # grupa je zatvorena (posle poslednjeg stanja koje je jos nosilo hands_batch)
        self.report_camera = True   # False: igra jos nije javila kameru (stanje bez polozaja kamere)

    def item(self):
        return self.items[self.current] if self.current < len(self.items) else None

    def tick(self):
        now = self.clock.now
        if now - self.tick_at < 0.1:
            return
        self.tick_at = now
        reply = self.events.reply_fields()
        job = reply.get("hands_job")
        self.pie_seen = max(self.pie_seen, reply.get("pie_seen", 0))
        item = self.item()
        if job and item and item["status"] not in TERMINAL and job["batch"] == self.batch and job["index"] == item["index"]:
            self._apply(item, job)
        if item and item["status"] == "clicking" and self.confirm and len(self.world.selected) > self.selected_base:
            item.update(status="done", interaction=900 + item["index"], by="hands", ok=True, result="u redu od igraca")
        finished = self._advance()
        if finished or now - self.fed_at >= 0.5:
            self.feed()

    def _apply(self, item, job):
        attempt = job.get("attempt") or 0
        if job["do"] == "focus" and item.get("focused") != attempt:
            item.update(focused=attempt, status="focus", step="focus", attempt=attempt)
            self.focus_calls.append(attempt)
            self.world.focus(item["target"]["id"])
        elif job["do"] == "clicking" and (item["status"] != "clicking" or item["attempt"] != attempt):
            item.update(status="clicking", step="clicking", attempt=attempt)
            self.selected_base = len(self.world.selected)
        elif job["do"] == "giveup":
            item.update(status="pushed", why=job.get("why"), ok=True, result="ubaceno", by="mod")

    def _advance(self):
        while self.item() is not None and self.item()["status"] in TERMINAL:
            self.current += 1
        if self.item() is None and self.last_batch is None:
            self.last_batch = {"batch": self.batch, "results": [
                {"id": i["id"], "label": i["label"], "ok": bool(i.get("ok")), "result": i.get("result"), "by": i.get("by")}
                for i in self.items]}
            return True
        return False

    def feed(self):
        self.fed_at = self.clock.now
        self.seq += 1
        state = {}
        if self.last_batch is not None:
            state["last_batch"] = self.last_batch     # kao u modu: ostaje u svim kasnijim stanjima
        if not self.over:
            # Poslednje stanje grupe nosi i hands_batch i dogadjaje (mod ga pravi pre nego sto zatvori grupu).
            state["hands_batch"] = {"batch": self.batch, "current": min(self.current, len(self.items) - 1),
                                    "items": [dict(i) for i in self.items]}
            state["pie_events"] = [e for e in self.world.events.items if e["n"] > self.pie_seen]
            camera = self.world.camera if self.report_camera else None
            state["camera"] = {"camera": list(camera["camera"]), "target": list(camera["target"])} if camera else None
            self.over = self.last_batch is not None
        if self.window:
            state["window"] = self.window
        self.events.feed(state, (self.version, self.seq))


# ---------------------------------------------------------------- okolina za jedan posao
ENVS = []


def make_env(name, objs=None, labels=("Have a Quick Meal: Cereal (fridge)",), target=FRIDGE_TARGET, confirm=True,
             hover=True, give_up=13.0):
    clock = Clock()
    world = FakeWorld(objs or objects())
    backend = WorldBackend(clock, world)
    ENVS.append(backend)
    hands = Hands(backend, random.Random(3))
    events = ModEvents()
    commands = []
    original = events.command

    def record(batch, index, attempt, do, why=None):
        commands.append((attempt, do))
        original(batch, index, attempt, do, why)

    events.command = record
    memory = pie.ClickMemory(TMP / ("%s.json" % name))
    if not hover:
        world.hover_enabled = False
        for _ in range(3):
            memory.hover_seen(False)
    sleeps = []

    def sleep(seconds):
        sleeps.append((seconds, backend.pos))
        backend.sleep(seconds)

    eyes = FakeEyes(world)
    pie_hands = pie.PieHands(hands, eyes, world.grab, world.read_crop, events, memory, sleep, clock, strings=STRINGS)
    mod = FakeMod(world, events, clock, labels, target=target, confirm=confirm)
    backend.on_sleep = mod.tick
    mod.feed()
    job = ClickJob(mod.batch, 0, mod.items[0]["id"], labels[0], dict(target), clock.now + give_up)
    out = TMP / ("out-" + name)
    return SimpleNamespace(clock=clock, world=world, backend=backend, hands=hands, events=events, commands=commands,
                           memory=memory, sleeps=sleeps, pie=pie_hands, mod=mod, job=job, out=out)


def run(env):
    return run_click_job(env.job, env.pie, env.events, env.memory, env.out, env.clock)


def mod_acts(env):
    """Mod stize da obradi nalog koji je bot poslao poslednji (cekanje od 0.2 s na lazni sat)."""
    env.clock.now += 0.2
    env.mod.tick()


def escapes(env):
    return len([e for e in env.backend.events if e[0] == "key"])


def wrong_object_world():
    """Sredina ekrana je stvarno Stove: oba pokusaja pogode pogresan predmet, a frizider je negde daleko."""
    objs = objects()
    objs[0]["rect"] = (100, 700, 220, 790)
    objs[1]["rect"] = (800, 480, 1100, 640)
    return objs


def glances(env):
    return [s for s, _ in env.sleeps if pie.GLANCE_SECONDS[0] <= s <= pie.GLANCE_SECONDS[1] and s != pie.HOVER_WAIT_SECONDS]


# ---------------------------------------------------------------- ModEvents
print("\n== ModEvents ==")
events = ModEvents()
check("prazno: bez polja za odgovor", events.reply_fields(), {})
pie_events = [{"n": 1, "what": "hover", "target_id": 5}, {"n": 2, "what": "menu", "target_id": 5}, {"n": 3, "what": "hover", "target_id": 6}]
events.feed({"pie_events": pie_events}, ("v1", 10))
events.feed({"pie_events": pie_events[1:]}, ("v1", 11))
check("bez duplikata po n", (events.last_n(), len(events.since(0))), (3, 3))
check("since: posle n i po vrsti", ([e["n"] for e in events.since(1)], [e["n"] for e in events.since(0, "hover")]), ([2, 3], [1, 3]))
batch_state = {"batch": 4, "current": 0, "items": [{"index": 0, "status": "clicking", "why": None}, {"index": 1, "status": "waiting"}]}
events.feed({"hands_batch": batch_state}, ("v1", 12))
check("item iz hands_batch", (events.item(4, 0)["status"], events.item(4, 1)["status"], events.item(5, 0), events.item(4, 7)), ("clicking", "waiting", None, None))
events.command(4, 0, 1, "focus")
check("nalog + pie_seen", events.reply_fields(), {"hands_job": {"batch": 4, "index": 0, "attempt": 1, "do": "focus"}, "pie_seen": 3})
events.command(4, 0, 1, "giveup", "pogodjen Stove")
check("giveup nosi razlog", events.reply_fields()["hands_job"], {"batch": 4, "index": 0, "attempt": 1, "do": "giveup", "why": "pogodjen Stove"})
events.feed({"hands_batch": batch_state}, ("v1", 13))
check("nalog se ponavlja dok mod ne zavrsi radnju", "hands_job" in events.reply_fields(), True)
done_state = dict(batch_state, items=[{"index": 0, "status": "pushed", "why": "pogodjen Stove"}, {"index": 1, "status": "waiting"}])
events.feed({"hands_batch": done_state}, ("v1", 14))
check("radnja zavrsena (mod preuzeo): nalog nestaje", events.reply_fields(), {})
events.command(4, 1, 1, "focus")
events.feed({"last_batch": {"batch": 4, "results": [{"id": "a", "label": "A", "ok": True, "result": "ok", "by": "mod"},
                                                    {"id": "b", "label": "B", "ok": True, "result": "u redu od igraca", "by": "hands"}]}},
            ("v1", 15))
check("posle kraja grupe: sazetak iz last_batch", (events.item(4, 0)["status"], events.item(4, 0)["why"], events.item(4, 1)["status"]),
      ("pushed", "pogodjen Stove", "done"))
check("kraj grupe gasi nalog", events.reply_fields(), {})
events.command(9, 0, 1, "focus")
events.feed({"hands_batch": {"batch": 10, "current": 0, "items": []}}, ("v1", 16))
check("nova grupa gasi nalog stare", events.reply_fields(), {})

events = ModEvents()
events.feed({"pie_events": [{"n": 40, "what": "menu"}, {"n": 41, "what": "select"}]}, ("v1", 100))
events.command(4, 0, 1, "focus")
events.feed({"pie_events": [{"n": 1, "what": "menu"}]}, ("v1", 3))
check("seq poruke ide unazad = mod se restartovao: brojac i nalog zaboravljeni", (events.last_n(), events.reply_fields()), (1, {}))
events = ModEvents()
events.feed({"pie_events": [{"n": 40, "what": "menu"}]})
events.feed({"pie_events": [{"n": 2, "what": "hover"}]})
check("n ide unazad bez pecata: isto zaboravlja", (events.last_n(), [e["n"] for e in events.since(0)]), (2, [2]))
events = ModEvents()
events.feed({"pie_events": [{"n": 5, "what": "menu"}]}, ("v1", 1))
events.feed({"pie_events": [{"n": 1, "what": "menu"}]}, ("v2", 2))
check("nova verzija moda = restart", events.last_n(), 1)
events.feed({"pie_events": [{"n": n, "what": "hover"} for n in range(2, 400)]})
check("pamti se najvise EVENTS_KEPT dogadjaja, ali brojac ide dalje", (len(events.since(0)), events.last_n()), (300, 399))

# ---------------------------------------------------------------- run_click_job: uspeh
print("\n== run_click_job: uspeh ==")
env = make_env("ok1")
outcome = run(env)
check("ishod: rukama", (outcome.ok, outcome.why, outcome.stopped), (True, "rukama", False))
check("redosled naloga: focus, clicking", env.commands, [(1, "focus"), (1, "clicking")])
check("izabrana LUMI-ina stavka", env.world.selected, [11])
check("mod je primio fokus jednom", env.mod.focus_calls, [1])
check("radnja je u redu od igraca", env.mod.items[0]["status"], "done")
check("pamcenje dobija ok(-0.05)", pie.ClickMemory(TMP / "ok1.json").candidates("object_fridge")[0], -0.05)
check("smirivanje slike je zabelezeno", json.loads((TMP / "ok1.json").read_text(encoding="utf-8"))["settle"]["count"], 1)
check("pre poslednjeg klika pogled ~1 s", len(glances(env)), 1)
check("nema slike uspeha", env.out.exists(), False)
check("mod nema vise naloga za ovu radnju", env.events.reply_fields(), {})
check("Esc nije pritisnut", escapes(env), 0)

# ---------------------------------------------------------------- run_click_job: pogresan predmet
print("\n== run_click_job: pogresan predmet ==")
env = make_env("wrong1", wrong_object_world(), hover=False)
outcome = run(env)
check("ishod: odustale ruke, razlog sa imenom", (outcome.ok, outcome.why, outcome.stopped), (False, "pogodjen Stove", False))
check("naloga: focus, clicking, clicking (kamera se ne vraca na predmet), pa giveup", env.commands,
      [(1, "focus"), (1, "clicking"), (2, "clicking"), (2, "giveup")])
check("dva Esc-a (po jedan za svaki pogresan meni)", escapes(env), 2)
check("nista nije izabrano", env.world.selected, [])
mod_acts(env)
check("mod je preuzeo (pushed) sa razlogom", (env.mod.items[0]["status"], env.mod.items[0]["why"]), ("pushed", "pogodjen Stove"))
png, js = env.out / "7-0.png", env.out / "7-0.json"
check("slika i razlog u out_dir", (png.exists(), js.exists(), png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"), (True, True, True))
info = json.loads(js.read_text(encoding="utf-8"))
check("JSON: razlog, dva pokusaja, tacke, meta", (info["why"], len(info["tries"]), [t["aim"]["how"] for t in info["tries"]], info["target"]["id"]),
      ("pogodjen Stove", 2, ["guess", "guess"], 101))
check("JSON: tacke su razlicite (drugi pokusaj pomereno)", info["tries"][0]["aim"]["y"] != info["tries"][1]["aim"]["y"], True)
check("JSON: grupa, indeks, stavka", (info["batch"], info["index"], info["option_id"]), (7, 0, "101:5004:0"))
check("pamcenje: promasaji, bez uspeha",
      json.loads((TMP / "wrong1.json").read_text(encoding="utf-8"))["offsets"]["object_fridge"], {"0.0": [0, 1], "-0.05": [0, 1]})

env = make_env("wrong2", wrong_object_world(), hover=False)
env.events.feed({"last_batch": None})
env.mod.items[0]["target"] = dict(FRIDGE_TARGET)
# klik u prazno (nista na tom mestu): "klik nije otvorio meni", bez Esc-a
env.world.objects[1]["rect"] = (0, 0, 10, 10)
outcome = run(env)
check("klik u prazno: razlog", (outcome.ok, outcome.why), (False, "klik nije otvorio meni"))
check("klik u prazno: nema Esc-a", escapes(env), 0)

# ---------------------------------------------------------------- run_click_job: ostali neuspesi
print("\n== run_click_job: ostali neuspesi ==")
env = make_env("noitem")
env.world.objects[0]["want_id"] = None
outcome = run(env)
check("radnje nema u meniju: bez drugog pokusaja", (outcome.ok, outcome.why, env.commands), (False, "radnje nema u meniju", [(1, "focus"), (1, "clicking"), (1, "giveup")]))
check("meni je zatvoren jednim Esc-om", (escapes(env), env.world.menu), (1, None))

env = make_env("ignored")
env.world.refuse_select = True
outcome = run(env)
check("mod odbio izbor: 'pogresna stavka' u oba pokusaja", (outcome.ok, outcome.why, env.world.selected), (False, "pogresna stavka", []))
check("meni zatvoren posle svakog pokusaja", (escapes(env), env.world.menu), (2, None))

env = make_env("noqueue", confirm=False)
outcome = run(env)
check("izbor primljen, a mod ne vidi radnju u redu: nema drugog pokusaja (ne sme dvaput)", (outcome.ok, outcome.why, env.world.selected),
      (False, "radnja nije potvrdjena u redu", [11]))

env = make_env("front")
env.backend.exe = "opera.exe"
outcome = run(env)
check("igra nije u prvom planu: odmah giveup, stale ruke", (outcome.ok, outcome.stopped, outcome.why.startswith("igra nije u prvom planu")), (False, True, True))
check("giveup nalog i nijedan klik", (env.commands, env.backend.clicks()), ([(1, "giveup")], []))
check("nema slike kad su ruke stale", env.out.exists(), False)

env = make_env("player")
env.backend.drift_at = 40
outcome = run(env)
check("igrac pomerio mis: giveup 'igrac...', stale", (outcome.ok, outcome.stopped, outcome.why.startswith("igrac")), (False, True, True))
check("nema slike", env.out.exists(), False)
check("nalog giveup ostaje modu", env.events.reply_fields()["hands_job"]["do"], "giveup")

env = make_env("late", wrong_object_world(), hover=False)
env.job.give_up_at = env.clock.now + 3.0
close_menu = env.pie.close


def close_late():
    """Rok istekne bas tokom prvog pokusaja (posle pogresnog klika) - ne zavisi od toga koliko traju pokreti."""
    env.job.give_up_at = min(env.job.give_up_at, env.clock.now)
    return close_menu()


env.pie.close = close_late
outcome = run(env)
check("rok prosao posle prvog pokusaja: nema drugog, 'nema vremena'", (outcome.ok, outcome.why, escapes(env)), (False, "nema vremena", 1))
check("giveup nalog posle jednog pokusaja", env.commands[-1], (1, "giveup"))

env = make_env("simtwice", target=SIM_TARGET, hover=False)
outcome = run(env)
check("meta Sim: fokus se ponavlja pred svaki pokusaj", (outcome.ok, env.commands[:4], env.mod.focus_calls),
      (False, [(1, "focus"), (1, "clicking"), (2, "focus"), (2, "clicking")], [1, 2]))

env = make_env("taken", wrong_object_world(), hover=False)
env.mod.items[0].update(status="pushed", why="istekao rok ruku", by="mod", ok=True, result="x")
env.mod.feed()
outcome = run(env)
check("mod je vec preuzeo radnju: ruke staju bez klika", (outcome.ok, env.backend.clicks()), (False, []))
check("razlog kaze da je mod preuzeo", outcome.why.startswith("mod je preuzeo radnju"), True)

env = make_env("noack", hover=False)
env.backend.on_sleep = None     # mod ne odgovara na naloge
outcome = run(env)
check("mod ne potvrdjuje klik: ruke ne klikcu", (outcome.ok, outcome.why, env.backend.clicks()), (False, "mod nije potvrdio klik", []))

print("\n== izbor primljen, a radnja se ne ponavlja ==")
env = make_env("accepted-window", confirm=False)
orig_tick = env.mod.tick


def open_window_after_pick():
    orig_tick()
    if env.world.selected and env.mod.window is None:
        env.mod.window = {"id": 55, "type": "picker"}      # izbor je otvorio prozor ("Cook...")
        env.mod.feed()


env.backend.on_sleep = open_window_after_pick
outcome = run(env)
check("izbor otvorio prozor igre: ruke su gotove, tok prozora preuzima", (outcome.ok, outcome.why), (True, "rukama (prozor igre)"))
check("bez giveup naloga (mod ne sme da ubaci istu radnju)", [c for c in env.commands if c[1] == "giveup"], [])
check("pamcenje dobija ok(-0.05)", pie.ClickMemory(TMP / "accepted-window.json").candidates("object_fridge")[0], -0.05)
check("Esc nije pritisnut", escapes(env), 0)

env = make_env("accepted-nodone", confirm=False)
outcome = run(env)
check("izbor primljen, nista u redu i nema prozora: neuspeh bez drugog pokusaja", (outcome.ok, outcome.why, env.world.selected),
      (False, "radnja nije potvrdjena u redu", [11]))
check("i bez giveup naloga (mod je vec dobio izbor)", [c for c in env.commands if c[1] == "giveup"], [])

print("\n== mod preuzeo usred menija / prozor usred posla ==")
objs = objects()
objs[0]["want"], objs[0]["want_id"] = ["More Choices", "Cook Dinner"], 15
env = make_env("late-pick", objs, hover=False)
env.memory.ok("object_fridge", -0.05)    # prvi pokusaj pogadja frizider
orig_tick = env.mod.tick


def push_after_first_menu_click():
    if env.world.menu is not None and env.world.menu["page"] >= 1 and env.mod.items[0]["status"] == "clicking":
        env.mod.items[0].update(status="pushed", ok=True, result="ubaceno", by="mod", why="istekao rok ruku")
    orig_tick()


env.backend.on_sleep = push_after_first_menu_click
outcome = run(env)
check("mod preuzeo posle prvog klika u meniju: drugi klik se ne desava", (outcome.ok, outcome.why.startswith("mod je preuzeo radnju"), env.world.selected),
      (False, True, []))
check("klikovi: predmet + kategorija, ne vise", len(env.backend.clicks()), 2)
check("meni zatvoren Esc-om; radnju je ubacio mod (ostaje pushed, nista nije izabrano)", (escapes(env), env.mod.items[0]["status"], env.world.selected), (1, "pushed", []))

objs = objects()
objs[0]["want"], objs[0]["want_id"] = ["More Choices", "Cook Dinner"], 15
env = make_env("window-mid", objs, hover=False)
env.memory.ok("object_fridge", -0.05)    # prvi pokusaj pogadja frizider
orig_tick = env.mod.tick


def window_after_open():
    orig_tick()
    if env.world.menu is not None and env.mod.window is None:
        env.mod.window = {"id": 77, "type": "choice"}       # LUMI-in prozor iskoci dok je meni otvoren
        env.mod.feed()


env.backend.on_sleep = window_after_open
outcome = run(env)
check("prozor igre usred posla: posle klika na predmet nijedan klik vise", (outcome.ok, outcome.why, len(env.backend.clicks())),
      (False, "prozor igre je otvoren", 1))
check("Esc se ne pritiska dok je prozor otvoren", escapes(env), 0)
check("mod dobija giveup (prozor ostaje LUMI-in)", env.commands[-1][1], "giveup")

env = make_env("nowindow-click", hover=False)
env.mod.window = {"id": 78, "type": "picker"}
env.mod.feed()
outcome = run(env)
check("prozor otvoren od pocetka: nijedan klik na predmet", (outcome.ok, outcome.why, env.backend.clicks()), (False, "prozor igre je otvoren", []))

env = make_env("expired", hover=False)
env.job.give_up_at = env.clock.now - 1
outcome = run(env)
check("rok je prosao pre prvog pokusaja: bez pokusaja, bez slike", (outcome.ok, outcome.why, env.out.exists(), env.commands), (False, "nema vremena", False, [(1, "giveup")]))

# ---------------------------------------------------------------- R2.2b/c: ruke same nalaze predmet
print("\n== R2.2b/c: predmet bez kamere iz moda ==")
from simsbot.hands import view  # noqa: E402

CAMERA = {"camera": [0.0, 10.0, -10.0], "target": [0.0, 0.0, 0.0]}
RIGHT_SCAN = KEYS["right"][0]


def view_env(name, fridge_pos=(1.5, 0.0, 1.0), **world):
    objs = objects()
    objs[0].update(pos=list(fridge_pos), lift=0.9)
    objs[1].update(pos=[30.0, 0.0, 30.0])                 # sporet daleko, van slike
    env = make_env(name, objs, target=dict(FRIDGE_TARGET, pos=list(fridge_pos)), hover=True)
    env.world.camera = {"camera": list(CAMERA["camera"]), "target": list(CAMERA["target"])}
    env.world.clock = env.clock
    for key_name, value in world.items():
        setattr(env.world, key_name, value)
    env.mod.feed()
    return env


def arrows(env):
    return [e[1] for e in env.backend.events if e[0] == "key" and e[1] != KEYS["esc"][0]]


env = view_env("view1")
start_camera = dict(env.world.camera)
outcome = run(env)
check("predmet na ekranu: rukama, bez naloga focus", (outcome.ok, outcome.why, env.commands), (True, "rukama", [(1, "clicking")]))
check("kamera se nije pomerila (ni mod ni strelice)", (env.mod.focus_calls, env.world.camera == start_camera, arrows(env)), ([], True, []))
check("izabrana LUMI-ina stavka", env.world.selected, [11])
learned = pie.ClickMemory(TMP / "view1.json")
check("iz tacke klika naucena zizna (prava 1.15 visine)", abs(learned.focal(1200) - 1.15 * 1200) < 0.01 * 1200, True)
check("i visina klika za frizider (prava 0.9 m)", abs(learned.lift("object_fridge") - 0.9) < 0.05, True)
info = env.mod.items[0]
check("radnja je u redu od igraca", info["status"], "done")

env = view_env("view2", fridge_pos=(-14.0, 0.0, 0.0))  # desno van slike
outcome = run(env)
check("predmet van ekrana: strelica desno, pa klik rukama", (outcome.ok, set(arrows(env)), env.mod.focus_calls), (True, {RIGHT_SCAN}, []))
check("kamera je klizila strelicom (ne skok iz moda)", env.world.camera["target"][0] < -5, True)
check("naucena brzina kamere (prava 8 m/s)", abs(pie.ClickMemory(TMP / "view2.json").pan_speed() - 8.0) < 0.5, True)
check("izabrana LUMI-ina stavka", env.world.selected, [11])

env = view_env("view3", fridge_pos=(-14.0, 0.0, 0.0), key_sign={"forward": 1, "right": -1})
outcome = run(env)
check("strelice obrnute u igri: nauci smer i stigne", (outcome.ok, pie.ClickMemory(TMP / "view3.json").pan_sign("right")), (True, -1))
check("bez kamere iz moda", env.mod.focus_calls, [])

env = view_env("view4", true_mirror=-1)
outcome = run(env)
check("slika u ogledalu, a ruke to ne znaju: nadje predmet na drugoj strani ekrana, bez kamere iz moda",
      (outcome.ok, outcome.why, env.commands, env.mod.focus_calls), (True, "rukama", [(1, "clicking")], []))
check("i nauci da je slika u ogledalu", pie.ClickMemory(TMP / "view4.json").mirror(), -1)
env = view_env("view4b", true_mirror=-1)
env.memory = pie.ClickMemory(TMP / "view4.json")
env.pie.memory = env.memory
outcome = run(env)
check("sledeci put (isto pamcenje) odmah rukama, bez kamere iz moda", (outcome.ok, env.commands, env.mod.focus_calls), (True, [(1, "clicking")], []))

env = make_env("view5", target=dict(FRIDGE_TARGET, pos=[1.5, 0.0, 1.0]))
outcome = run(env)
check("igra jos nije javila kameru, a hover bez tacke sveta: od sredine, pa kamera iz moda",
      (outcome.ok, env.commands[0], env.pie.search["fresh"], env.pie.search["spot"]), (True, (2, "focus"), False, [960, 600]))

env = view_env("view6", fridge_pos=(-14.0, 0.0, 0.0), pan_speed=0.0)
outcome = run(env)
check("strelice ne pomeraju kameru: odustane od njih, drugi pokusaj preko moda", (outcome.ok, env.mod.focus_calls), (True, [2]))
check("posle dva mrtva pritiska strelice se pamte kao neispravne", pie.ClickMemory(TMP / "view6.json").pan_works(), False)

# ---------------------------------------------------------------- R2.2c ispravka: ucenje iz svakog hovera
print("\n== R2.2c ispravka: kamera uci iz svakog hovera, ispravke ka meti ==")
TRUE_F = 1.15 * 1200          # prava zizna laznog sveta (FakeWorld.true_focal)


def search_steps(env):
    """Koliko tacaka je kursor obisao trazeci metu u prvom pokusaju (1 = pogodio iz prve)."""
    return len(env.pie.search.get("steps") or [])


def wrong_memory(env, mirror):
    """Pamcenje koje veruje u pogresnu ziznu (0.6x prave) i u ogledalo `mirror`."""
    for _ in range(3):
        env.memory.add_focal(0.6 * TRUE_F, 1200)
        env.memory.note_mirror(mirror)


def timed_commands(env):
    times = []
    original = env.events.command

    def record(batch, index, attempt, do, why=None):
        times.append((attempt, do, env.clock.now))
        original(batch, index, attempt, do, why)

    env.events.command = record
    return times


env = view_env("fix-ab", fridge_pos=(3.0, 0.0, 2.0), true_mirror=-1)
wrong_memory(env, 1)
outcome = run(env)
check("(a) pogresna zizna (0.6x) i pogresno ogledalo: rukama u prvom pokusaju, bez kamere iz moda",
      (outcome.ok, env.commands, env.mod.focus_calls, env.world.selected), (True, [(1, "clicking")], [], [11]))
check("(a) prva tacka promasi, posle najvise 3 ispravke hover javi metu", 2 <= search_steps(env) <= 1 + pie.VIEW_CORRECTIONS, True)
check("(a) ispravke idu kroz Hands.move_to (pokret se vidi u tragu)", any("ispravka" in line for line in env.pie.trail), True)
for spot in ((-2.5, 0.0, 3.0), (2.0, 0.0, -1.5), (-3.0, 0.0, -1.0), (4.0, 0.0, 3.5)):
    env = view_env("fix-ab", fridge_pos=spot, true_mirror=-1)
    outcome = run(env)
    check("(b) radnja na %s: rukama u prvom pokusaju" % (spot,), (outcome.ok, env.commands), (True, [(1, "clicking")]))
learned = pie.ClickMemory(TMP / "fix-ab.json")
check("(b) posle nekoliko radnji pamcenje zna pravu ziznu (1.15 visine)", abs(learned.focal(1200) - TRUE_F) < 0.02 * TRUE_F, True)
check("(b) i da je slika u ogledalu", learned.mirror(), -1)
env = view_env("fix-ab", fridge_pos=(-1.0, 0.0, 2.5), true_mirror=-1)
outcome = run(env)
check("(b) naucen model: pogodi iz prve", (outcome.ok, search_steps(env)), (True, 1))

for number, spot in enumerate(((3.0, 0.0, 2.0), (-2.5, 0.0, 3.0), (-1.0, 0.0, 2.5))):
    env = view_env("fix-e", fridge_pos=spot, true_mirror=-1, hover_on_change=True)     # isto pamcenje
    # Kursor ne krece sa prave sredina ekrana - meta: pokret duz zraka iz sredine ne kaze gde je bio hover
    # (prvi hover je pod polaznom tackom), pa bi ishod zavisio od slucajne krivine putanje.
    env.backend.pos = (400, 1000)
    if number == 0:
        wrong_memory(env, 1)
    outcome = run(env)
    check("(e) igra javlja hover samo pri prelasku (tacka = mesto ulaska, ne kraj pokreta), meta %s: rukama" % (spot,),
          (outcome.ok, env.commands, search_steps(env) <= 1 + pie.VIEW_CORRECTIONS), (True, [(1, "clicking")], True))
check("(e) i tada nauci ogledalo", env.memory.mirror(), -1)

env = view_env("fix-c", fridge_pos=(3.0, 0.0, 2.0), hover_pos=False)
wrong_memory(env, 1)
before = list(env.memory._data["view"]["focal"])
outcome = run(env)
check("(c) hover bez pick.pos: nista ne puca, drugi pokusaj (kamera iz moda) uradi radnju",
      (outcome.ok, env.mod.focus_calls, env.world.selected), (True, [2], [11]))
check("(c) prvi pokusaj ne ispravlja naslepo (jedna tacka)", search_steps(env), 1)
check("(c) hover bez tacke ne uci kameru (uci samo meni iz drugog pokusaja)", env.memory._data["view"]["focal"][:3], before)

env = view_env("fix-d", fridge_pos=(3.0, 0.0, 2.0), refuse_select=True)
wrong_memory(env, 1)
outcome = run(env)
info = json.loads((env.out / "7-0.json").read_text(encoding="utf-8"))
search = info["tries"][0].get("search") or {}
check("(d) JSON promasaja: poza kamere, polozaj mete i izracunati piksel prvog pokusaja",
      (search.get("pose"), search.get("pos"), len(search.get("spot") or [])), (CAMERA, [3.0, 0.0, 2.0], 2))
hover_rows = search.get("hovers") or []
check("(d) i za svaki hover: piksel, pick.type, pick.pos, target_id",
      bool(hover_rows) and all(set(row) >= {"at", "type", "pos", "target_id"} for row in hover_rows), True)
check("(d) poslednji hover je meta, sa tackom na njoj", (hover_rows[-1]["target_id"], len(hover_rows[-1]["pos"])), (101, 3))

env = view_env("fix-nocam", fridge_pos=(2.5, 0.0, 1.5))
env.mod.report_camera = False
env.mod.feed()
outcome = run(env)
check("stanje bez polozaja kamere: od sredine ekrana, ispravke iz hovera, rukama u prvom pokusaju",
      (outcome.ok, env.commands, env.mod.focus_calls, env.pie.search["fresh"], env.pie.search["spot"]),
      (True, [(1, "clicking")], [], False, [960, 600]))

env = view_env("fix-time", fridge_pos=(3.0, 0.0, 2.0))
env.world.objects[0]["size"] = (3, 3)        # meta se hoverom tesko nalazi
times = timed_commands(env)
began = env.clock.now
env.job.give_up_at = began + 8.0
run(env)
focus_at = next((t for attempt, do, t in times if do == "focus"), None)
check("rok 8 s: trazenje staje kad drugom pokusaju ostaje tek koliko mu treba, drugi (kamera iz moda) krece odmah",
      (any("isteklo vreme" in line for line in env.pie.trail),
       focus_at is not None and focus_at - began <= pie.FIRST_TRY_MIN_SECONDS + 1.5), (True, True))
env = view_env("fix-time2", fridge_pos=(3.0, 0.0, 2.0))
env.world.objects[0]["size"] = (3, 3)
run(env)
check("rok 13 s: prvo trazenje ne traje duze od ~6 s", env.pie.search["seconds"] <= pie.FIRST_TRY_SECONDS + 1.5, True)

# ---------------------------------------------------------------- ActionLead
print("\n== ActionLead.mark ==")


class FakeHands:
    """Ruke koje samo pamte posao; test sam javlja ishod."""

    def __init__(self):
        self.jobs, self.dones, self.fail = [], [], None

    def start_click(self, job, events, done):
        if self.fail:
            raise self.fail
        self.jobs.append(job)
        self.dones.append(done)


NOW = [500.0]


def lead_with(hands=None):
    return ActionLead(hands if hands is not None else FakeHands(), clock=lambda: NOW[0])


ACTIONS = {"batch": 3, "actions": [{"id": "101:5004:%d" % i, "label": "Act %d" % i, "reason": "LUMI", "interrupt": False} for i in range(3)],
           "action": {"id": "101:5004:0"}}
lead = lead_with()
marked = lead.mark(dict(ACTIONS), {}, False, False)
check("hands i 15 s", (marked["hands"], marked["hands_max_seconds"], marked["batch"], len(marked["actions"])), (True, 15.0, 3, 3))
check("ivica (opasnost): 8 s", lead_with().mark(dict(ACTIONS), {}, True, False)["hands_max_seconds"], 8.0)
check("pozar: nepromenjeno", lead_with().mark(dict(ACTIONS), {}, True, True), ACTIONS)
wake = {"action": {"cancel": "sleep", "label": "budjenje"}}
check("budjenje (nema actions): nepromenjeno", lead_with().mark(dict(wake), {}, False, False), wake)
check("bez ruku: nepromenjeno", ActionLead(None).mark(dict(ACTIONS), {}, False, False), ACTIONS)
check("bez odgovora: None", lead_with().mark(None, {}, False, False), None)
check("ulaz nije izmenjen", "hands" in ACTIONS, False)


def hb(batch=3, current=0, statuses=("waiting", "waiting", "waiting"), why=None):
    return {"batch": batch, "current": current, "items": [
        {"index": i, "id": "101:5004:%d" % i, "label": "Act %d" % i, "status": status, "target": dict(FRIDGE_TARGET),
         "step": None, "attempt": 0, "why": why if status == "pushed" else None, "interaction": None}
        for i, status in enumerate(statuses)]}


print("\n== ActionLead: lose popunjeno stanje ==")
bad_hands = FakeHands()
bad_lead = lead_with(bad_hands)
bad_lead.mark(dict(ACTIONS, batch=3), {}, False, False)
for bad_item in ({"status": "waiting", "target": dict(FRIDGE_TARGET)}, {"index": 0, "status": "waiting"},
                 {"index": 0, "status": "waiting", "target": "frizider"}, {"index": "a", "status": "waiting", "target": dict(FRIDGE_TARGET)}, "gluposti"):
    bad_lead.on_state({"hands_batch": {"batch": 3, "current": 0, "items": [bad_item]}}, [])
check("hands_batch sa lose popunjenom stavkom: bez izuzetka i bez posla", bad_hands.jobs, [])

print("\n== ActionLead.on_state ==")
hands = FakeHands()
lead = lead_with(hands)
lead.mark(dict(ACTIONS), {}, False, False)
messages = []
reply = lead.on_state({"game_running": True}, messages)
check("pre hands_batch: nista ne pocinje, nista ne salje", (hands.jobs, reply, messages), ([], {}, []))
reply = lead.on_state({"hands_batch": hb()}, messages)
check("tekuca radnja je waiting: ruke dobijaju posao", (len(hands.jobs), hands.jobs[0].index, hands.jobs[0].batch, hands.jobs[0].label),
      (1, 0, 3, "Act 0"))
check("rok ruku: 13 s", hands.jobs[0].give_up_at, NOW[0] + 13.0)
check("cim posao krene mod cuje da je bot ziv", reply["hands_job"], {"batch": 3, "index": 0, "attempt": 0, "do": "wait"})
check("meta iz hands_batch", hands.jobs[0].target, FRIDGE_TARGET)
lead.on_state({"hands_batch": hb()}, messages)
check("isti posao se ne pokrece dvaput", len(hands.jobs), 1)

lead.on_state({"hands_batch": hb(current=0, statuses=("clicking", "waiting", "waiting"))}, messages)
check("radnja je u toku: sledeca ne krece", len(hands.jobs), 1)
done_first = hb(current=1, statuses=("done", "waiting", "waiting"))
lead.on_state({"hands_batch": done_first, "window": {"id": 9, "type": "picker"}}, messages)
check("otvoren prozor igre odlaze sledecu radnju", len(hands.jobs), 1)
lead.on_state({"hands_batch": done_first}, messages)
check("posao prve jos radi: druga ceka", len(hands.jobs), 1)
hands.dones[0](Outcome(True, "rukama"))
reply = lead.on_state({"hands_batch": done_first}, messages)
check("prva gotova (mod javlja done), ruke slobodne: druga krece", (len(hands.jobs), hands.jobs[1].index), (2, 1))
check("nalog za drugu", reply["hands_job"]["index"], 1)
pushed = hb(current=2, statuses=("done", "pushed", "waiting"), why="pogodjen Stove")
hands.dones[1](Outcome(False, "pogodjen Stove"))
lead.on_state({"hands_batch": pushed}, messages)
check("druga ubacena (mod): treca krece", (len(hands.jobs), hands.jobs[2].index), (3, 2))
hands.dones[2](Outcome(True, "rukama"))
end = {"last_batch": {"batch": 3, "results": [
    {"id": "101:5004:0", "label": "Act 0", "ok": True, "result": "u redu od igraca", "by": "hands"},
    {"id": "101:5004:1", "label": "Act 1", "ok": True, "result": "ubaceno", "by": "mod"},
    {"id": "101:5004:2", "label": "Act 2", "ok": True, "result": "u redu od igraca", "by": "hands"}]}}
messages.clear()
reply = lead.on_state(end, messages)
check("kraj grupe: poruke po radnji i brojac", messages, ["  -> Act 0: rukama", "  -> Act 1: mod (pogodjen Stove)", "  -> Act 2: rukama",
                                                         "Radnje: 2 rukama, 1 mod"])
check("posle kraja nema naloga", reply, {})
messages.clear()
lead.on_state(end, messages)
check("kraj se ne ispisuje dvaput", messages, [])

lead.mark(dict(ACTIONS, batch=4), {}, False, False)
messages.clear()
lead.on_state({"last_batch": {"batch": 4, "results": [{"id": "x", "label": "Act X", "ok": True, "result": "ok", "by": "hands"}]}}, messages)
check("brojaci se skupljaju", messages[-1], "Radnje: 3 rukama, 1 mod")

hands = FakeHands()
lead = lead_with(hands)
lead.mark(dict(ACTIONS, batch=5), {}, True, False)
lead.on_state({"hands_batch": hb(batch=5)}, [])
check("opasnost: rok ruku 6 s (8 s minus rezerva)", hands.jobs[0].give_up_at, NOW[0] + 6.0)

hands = FakeHands()
lead = lead_with(hands)
lead.mark(dict(ACTIONS, batch=6), {}, False, False)
lead.on_state({"hands_batch": hb(batch=99)}, [])
check("tudja grupa ne pokrece ruke", hands.jobs, [])
NOW[0] += action_lead.FORGET_SECONDS + 1
lead.on_state({"game_running": True}, [])
lead.on_state({"hands_batch": hb(batch=6)}, [])
check("grupa koje mod nema 20 s se zaboravlja", hands.jobs, [])

hands = FakeHands()
hands.fail = RuntimeError("nema ruku")
lead = lead_with(hands)
lead.mark(dict(ACTIONS, batch=8), {}, False, False)
reply = lead.on_state({"hands_batch": hb(batch=8)}, [])
check("ruke se ne pokrecu (izuzetak): giveup modu", reply["hands_job"], {"batch": 8, "index": 0, "attempt": 0, "do": "giveup", "why": "ruke nisu pokrenute"})

hands = FakeHands()
lead = ActionLead(hands, clock=lambda: NOW[0])
lead.mark(dict(ACTIONS, batch=10), {}, False, False)
lead.on_state({"hands_batch": hb(batch=10)}, [], ("v1", 50))
lead.on_state({"pie_events": [{"n": 30, "what": "menu"}], "hands_batch": hb(batch=10)}, [], ("v1", 51))
reply = lead.on_state({"hands_batch": hb(batch=10)}, [], ("v1", 3))
check("restart moda (seq unazad): brojac dogadjaja se zaboravlja", lead.events.last_n(), 0)

# ---------------------------------------------------------------- LumiLead
print("\n== LumiLead: potvrda i ruke ==")
NOW_L = [1000.0]
OPTIONS = [{"id": "2:20:0", "action": "fridge GrabSnack PieMenu: Food Snack Cereal", "object": "fridgeLOW 01", "distance": 4.8},
           {"id": "3:30", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "distance": 1.7}]
NEEDS = {"hunger": 60, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 90}


class FakeMessages:
    def __init__(self):
        self.say, self.steps = "Cereal.", [1]

    def parse(self, **kwargs):
        return SimpleNamespace(parsed_output=LumiTurn(say=self.say, steps=list(self.steps)), stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=100, output_tokens=10, cache_read_input_tokens=0,
                                                     cache_creation_input_tokens=0))


def game_state(needs=None, **extra):
    s = {"game_running": True, "name": "Andrew Lewandowski", "needs": dict(NEEDS, **(needs or {})), "doing": ["sim-stand"],
         "queue": [], "time": ["14:05", 2], "traits": ["Lazy"], "mood": ["Sad", 1], "money": 6500,
         "household": ["Andrew Lewandowski"], "skills": {}, "options": OPTIONS}
    s.update(extra)
    return s


def new_turn(needs=None, **extra):
    brain = LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages()), log_dir=Path(tempfile.mkdtemp(prefix="lumi-actions-"))),
                     clock=lambda: NOW_L[0])
    brain.decide(game_state(needs, **extra))
    futures.wait([brain.player._future], timeout=5)
    NOW_L[0] += 5
    command, _, _ = brain.decide(game_state(needs, **extra))
    return brain, command


brain, command = new_turn()
check("potez: radnja zadata", (command["batch"], len(command["actions"])), (1, 1))
check("last_mark: slobodan potez nije opasnost ni pozar", brain.last_mark, (False, False))
NOW_L[0] += 16
_, _, msgs = brain.decide(game_state())
check("bez hands_batch: posle 15 s 'igra nije potvrdila' (kao danas)", msgs, ["  -> igra nije potvrdila zadato - idem dalje"])

brain, command = new_turn()
NOW_L[0] += 16
_, _, msgs = brain.decide(game_state(hands_batch={"batch": 1, "current": 0, "items": [{"index": 0, "status": "clicking"}]}))
check("ruke rade na ovoj grupi: nema poruke posle 15 s, ceka se", (msgs, brain.pending is not None), ([], True))
NOW_L[0] += 20
_, _, msgs = brain.decide(game_state(hands_batch={"batch": 1, "current": 0, "items": [{"index": 0, "status": "clicking"}]}))
check("i posle 36 s dok mod javlja grupu", (msgs, brain.pending is not None), ([], True))
_, _, msgs = brain.decide(game_state(hands_batch={"batch": 99, "current": 0, "items": []}))
check("hands_batch tudje grupe ne pomaze", msgs, ["  -> igra nije potvrdila zadato - idem dalje"])

brain, command = new_turn()
NOW_L[0] += 3
_, _, msgs = brain.decide(game_state(last_batch={"batch": 1, "results": [
    {"id": "2:20:0", "label": "x", "ok": True, "result": "ok", "by": "mod"}]}))
check("radnju je zadao mod: uz nju ' (mod)'", msgs, ["  -> fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01) (mod): krenulo"])
brain, command = new_turn()
NOW_L[0] += 3
_, _, msgs = brain.decide(game_state(last_batch={"batch": 1, "results": [
    {"id": "2:20:0", "label": "x", "ok": False, "result": "igra ne dozvoljava: no water", "by": "mod"}]}))
check("mod, igra odbila", msgs, ["  -> fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01) (mod): igra odbila (no water)"])
brain, command = new_turn()
NOW_L[0] += 3
_, _, msgs = brain.decide(game_state(last_batch={"batch": 1, "results": [
    {"id": "2:20:0", "label": "x", "ok": True, "result": "u redu od igraca", "by": "hands"}]}))
check("ruke: bez dodatka", msgs, ["  -> fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01): krenulo"])

brain, command = new_turn(needs={"hunger": 5})
check("last_mark: glad ispod 10 = opasnost", brain.last_mark, (True, False))
check("ActionLead.mark sa tim", lead_with().mark(dict(command), {}, *brain.last_mark)["hands_max_seconds"], 8.0)
fire_brain, fire_command = new_turn(fire=2, options=[{"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}])
check("last_mark: pozar", fire_brain.last_mark, (True, True))
check("ActionLead.mark sa pozarom: bez ruku", "hands" in lead_with().mark(dict(fire_command), {}, *fire_brain.last_mark), False)

print("\n== BotHands.start_click (lazni radnik; prave ruke se ne prave) ==")


class FakeWorker:
    """Radnik ruku koji samo pamti posao; test sam ga izvrsi ili javi gresku."""

    def __init__(self):
        self.submitted = []

    def submit(self, job, done):
        self.submitted.append((job, done))


def bare_bot_hands(worker):
    """BotHands bez konstruktora: bez WinBackend-a, ekrana i OCR-a."""
    bot_hands = object.__new__(jobs_module.BotHands)
    bot_hands.worker, bot_hands.pie, bot_hands.memory, bot_hands.out_dir = worker, SimpleNamespace(events=None), "memorija", TMP / "bothands"
    return bot_hands


worker = FakeWorker()
bot_hands = bare_bot_hands(worker)
events, outcomes = ModEvents(), []
click = ClickJob(7, 0, "101:5004:0", "Cereal", dict(FRIDGE_TARGET), 0.0)
bot_hands.start_click(click, events, outcomes.append)
check("posao ide u radnika ruku, PieHands dobija dogadjaje moda", (len(worker.submitted), bot_hands.pie.events is events), (1, True))
worker.submitted[0][1](None, RuntimeError("nema ekrana"))
check("izuzetak u radniku: done dobija giveup 'greska: ...'", [(o.ok, o.why) for o in outcomes], [(False, "greska: nema ekrana")])
check("i mod odmah dobija nalog da preuzme", events.reply_fields()["hands_job"], {"batch": 7, "index": 0, "attempt": 1, "do": "giveup", "why": "greska: nema ekrana"})

worker, events, outcomes = FakeWorker(), ModEvents(), []
bot_hands = bare_bot_hands(worker)
calls = []
real_run = jobs_module.run_click_job
jobs_module.run_click_job = lambda *args: calls.append(args) or Outcome(True, "rukama")
try:
    bot_hands.start_click(click, events, outcomes.append)
    result = worker.submitted[0][0]()
finally:
    jobs_module.run_click_job = real_run
check("radnik izvrsava run_click_job sa pie, pamcenjem i fasciklom za slike", (result.ok, calls[0][1:]), (True, (bot_hands.pie, events, "memorija", TMP / "bothands")))
worker.submitted[0][1](result, None)
check("uspeh stize do done bez naloga modu", ([o.ok for o in outcomes], events.reply_fields()), ([True], {}))
check("izuzetak je u logu", any(level == logging.ERROR and "nije uspeo" in text for level, text in RECORDS.lines), True)

print("\n== ulazi ruku ==")
kinds = {e[0] for backend in ENVS for e in backend.events}
ARROW_SCANS = {KEYS[name][0] for name in ("up", "down", "left", "right")}
check("samo Esc i strelice (kamera), nema char/wheel",
      ({e[1] for backend in ENVS for e in backend.events if e[0] == "key"} <= {KEYS["esc"][0]} | ARROW_SCANS, "char" in kinds, "wheel" in kinds),
      (True, False, False))
check("svi klikovi u prozoru igre", all(0 <= x < 1920 and 0 <= y < 1200 for backend in ENVS for x, y in backend.clicks()), True)

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
