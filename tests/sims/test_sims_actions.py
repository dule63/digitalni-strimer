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
from simsbot.hands.jobs import MENU_EXTRA_SECONDS, ClickJob, ModEvents, run_click_job  # noqa: E402
from simsbot.hands.input import OPERATOR_STOP  # noqa: E402
from simsbot.hands.windows import Outcome  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPlayer, LumiTurn  # noqa: E402
from hands_fakes import GAME, Clock, FakeEyes  # noqa: E402
from pie_fakes import FRIDGE_TARGET, SIM_TARGET, STRINGS, FakeMod, FakeWorld, WorldBackend, objects  # noqa: E402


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


from simsbot.hands.input import HandsStopped  # noqa: E402


# ---------------------------------------------------------------- okolina za jedan posao
ENVS = []


def make_env(name, objs=None, labels=("Have a Quick Meal: Cereal (fridge)",), target=FRIDGE_TARGET, confirm=True,
             hover=True, give_up=13.0, seed=3):
    clock = Clock()
    world = FakeWorld(objs or objects())
    backend = WorldBackend(clock, world)
    ENVS.append(backend)
    hands = Hands(backend, random.Random(seed))
    backend.hands = hands
    events = ModEvents()
    commands, extra = [], []
    original = events.command

    def record(batch, index, attempt, do, why=None, more=None, walking=False):
        if more:
            extra.append((attempt, do, more))     # produzenje roka (meni sa stavkom je otvoren) - posebno
        else:
            commands.append((attempt, do + ("-walking" if walking else "")))
        original(batch, index, attempt, do, why, more, walking)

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
                           extra=extra, memory=memory, sleeps=sleeps, pie=pie_hands, mod=mod, job=job, out=out)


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
events = ModEvents()
events.feed({"game_running": True})                              # stanje bez dogadjaja kuka (nije lako stanje ruku)
events.feed({"pie_events": []}, ("v1", 1))
events.feed({"pie_events": [{"n": 1, "what": "hover"}]}, ("v1", 2))
events.feed({"pie_events": []}, ("v2", 1))                       # restart moda
check("states(): broji stanja sa dogadjajima kuka (ruke cekaju novo stanje posle pokreta), raste i posle restarta",
      events.states(), 3)

# ---------------------------------------------------------------- run_click_job: uspeh
print("\n== run_click_job: uspeh ==")
env = make_env("ok1")
OK1_GIVE_UP = env.job.give_up_at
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
# Proba 2.12.: Hand Buzzer i Impersonate - ruke su bile na poslednjem natpisu, a mod je preuzeo radnju.
check("meni sa stavkom otvoren: modu 'more' jednom", env.extra, [(1, "clicking", MENU_EXTRA_SECONDS)])
check("i rok ruku je produzen", (env.job.extended, round(env.job.give_up_at - OK1_GIVE_UP, 1)), (True, MENU_EXTRA_SECONDS))
events = ModEvents()
events.command(4, 0, 1, "clicking", more=8.0)
check("nalog 'more' ide modu", events.reply_fields()["hands_job"], {"batch": 4, "index": 0, "attempt": 1, "do": "clicking", "more": 8.0})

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

env = make_env("nolabel", give_up=20.0)
env.world.hidden.add("Have a Quick Meal")
outcome = run(env)
check("natpis nije nadjen: jedan pokusaj, giveup, meni zatvoren (dan D)",
      (outcome.ok, outcome.why, [c for c in env.commands if c[1] == "giveup"], env.world.menu),
      (False, "natpis nije nadjen: Have a Quick Meal", [(1, "giveup")], None))

env = make_env("stuckjob", give_up=20.0)
env.world.objects[0]["want_id"] = None
env.world.sticky_menu = 99
outcome = run(env)
check("meni ostao i posle klika u prazno: posao staje, jedan pokusaj (dan D)",
      (outcome.ok, outcome.why, [c[0] for c in env.commands if c[1] == "clicking"]), (False, "meni je ostao na ekranu", [1]))

env = make_env("ignored", give_up=20.0)    # oba pokusaja staju u rok (test je o odbijenom izboru, ne o vremenu)
env.world.refuse_select = True
outcome = run(env)
check("mod odbio izbor: 'pogresna stavka' u oba pokusaja", (outcome.ok, outcome.why, env.world.selected), (False, "pogresna stavka", []))
check("meni zatvoren posle svakog pokusaja", (escapes(env), env.world.menu), (2, None))

env = make_env("says-no")
env.world.select_says_no = True
outcome = run(env)
check("igra rekla 'ne', a radnja je u redu (proba 29.11.): uspeh rukama, jedan izbor",
      (outcome.ok, env.world.selected, [c for c in env.commands if c[1] == "giveup"]), (True, [11], []))

env = make_env("says-no-noqueue", confirm=False, give_up=20.0)
env.world.select_says_no = True
outcome = run(env)
check("igra rekla 'ne' i radnje nema u redu: i dalje 'nije prihvatila'", (outcome.ok, outcome.why),
      (False, "igra nije prihvatila izbor"))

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
saved = sorted(p.suffix for p in env.out.glob("*")) if env.out.exists() else []
check("slika i trag: sta je pomerilo kursor (gde smo ga ostavili, gde je bio)",
      (saved, json.loads(next(env.out.glob("*.json")).read_text(encoding="utf-8"))["tries"][-1]["jump"] is not None
       if saved else None), ([".json", ".png"], True))
check("nalog giveup ostaje modu", env.events.reply_fields()["hands_job"]["do"], "giveup")

env = make_env("operator")
env.backend.operator_at = 40   # posle 40 pomeraja korisnik pritisne Ctrl+Alt+P
outcome = run(env)
check("prekidac korisnika: ruke stanu, stale", (outcome.ok, outcome.stopped, outcome.why), (False, True, OPERATOR_STOP))
check("prekidac korisnika: bez giveup naloga (mod ne sme da ubaci radnju dok igra stoji)",
      [c for c in env.commands if c[1] == "giveup"], [])

env = make_env("late", wrong_object_world(), hover=False)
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

# ---------------------------------------------------------------- Sim hoda: ruke cekaju da stane (odluka 3.12.)
print("\n== Sim koji hoda: klik samo dok stoji (proba 2.12.: Invite In, Share Secret) ==")


def walking_env(name, walk_seconds, passerby=False):
    """Meta je Sim koji hoda walk_seconds (pomak 0.3 m na 0.25 s), pa stane."""
    env = make_env(name, target=dict(SIM_TARGET, pos=[1.5, 0.0, 1.0]), hover=False)
    env.job.may_wait_walk = not passerby
    target = env.mod.items[0]["target"]
    stop_at = env.clock.now + walk_seconds
    env.walk = {"stop_at": stop_at, "moved_at": env.clock.now}
    times = []
    recorded = env.events.command

    def timed(batch, index, attempt, do, why=None, more=None, walking=False):
        if not more:
            times.append((attempt, do + ("-walking" if walking else ""), env.clock.now))
        recorded(batch, index, attempt, do, why, more, walking)

    env.events.command = timed
    tick = env.backend.on_sleep

    def walk():
        if env.clock.now < stop_at and env.clock.now - env.walk["moved_at"] >= 0.25:
            target["pos"] = [target["pos"][0] + 0.3, 0.0, 1.0]
            env.walk["moved_at"] = env.clock.now
            env.mod.feed()
        tick()

    env.backend.on_sleep = walk
    return env, times


env, times = walking_env("walk3", 3.0)
give_up_before = env.job.give_up_at
outcome = run(env)
first_move = next((t for a, do, t in times if do in ("focus", "clicking")), None)
check("Sim hoda: modu ide 'walking' (rok stoji)", times[0][1], "wait-walking")
check("nista ka meti dok hoda: prvi nalog tek 1 s posle poslednjeg koraka", first_move is not None and first_move >= env.walk["moved_at"] + 0.99, True)
check("ceka se dok hoda + 1 s potvrde, rok ruku pomeren za isto", (round(env.job.walked), round(env.job.give_up_at - give_up_before)), (4, 4))

env, times = walking_env("walkforever", 60.0)
outcome = run(env)
check("Sim hoda stalno: bez klika, 'Sim hoda' (pa mod)", (outcome.ok, outcome.why, env.backend.clicks()), (False, "Sim hoda", []))
check("cekanje najvise 20 s", round(env.job.walked), 20)
check("modu ide giveup", env.commands[-1], (1, "giveup"))

env, times = walking_env("walkpasserby", 60.0, passerby=True)
started_at = env.clock.now
outcome = run(env)
check("prolaznik koji hoda: bez 'walking' (mod ne zaustavlja rok)", [do for a, do, t in times if "walking" in do], [])
check("prolaznik: 'Sim hoda' bez klika, mod odmah", (outcome.ok, outcome.why, env.backend.clicks(), env.commands[-1]),
      (False, "Sim hoda", [], (1, "giveup")))
check("prolaznik: odustaje na prvi korak, ne posle celog roka (pregled 3.12.)", env.clock.now - started_at < 1.0, True)

env = make_env("walkstart", target=dict(SIM_TARGET, pos=[1.5, 0.0, 1.0]), hover=False)
original_aim = env.pie.aim
moves = []


def aim_then_walk(job, rect, attempt):
    found = original_aim(job, rect, attempt)
    if not moves:      # Sim krene tek posto su ruke nanisanile (samo prvi put)
        target = env.mod.items[0]["target"]
        target["pos"] = [target["pos"][0] + 1.0, 0.0, 1.0]
        env.mod.feed()
        moves.append(env.clock.now)
    return found


env.pie.aim = aim_then_walk
outcome = run(env)
tries = json.loads((env.out / ("%s-0.json" % env.mod.batch)).read_text(encoding="utf-8"))["tries"] if env.out.exists() else []
check("Sim krenuo posle nisanjenja: prvi pokusaj bez klika", [t.get("why") for t in tries][:1] or [None],
      ["Sim je krenuo pre klika"])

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
# Proba 2.12.: posle prozora je mod ubacio WC. Sada ruke staju bez giveup; ActionLead radnju zadaje ponovo.
check("bez giveup: ruke stale zbog prozora (mod ne preuzima)", (env.commands[-1][1], outcome.stopped), ("clicking", True))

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


def view_env(name, fridge_pos=(1.5, 0.0, 1.0), seed=3, give_up=13.0, **world):
    objs = objects()
    objs[0].update(pos=list(fridge_pos), lift=0.9)
    objs[1].update(pos=[30.0, 0.0, 30.0])                 # sporet daleko, van slike
    env = make_env(name, objs, target=dict(FRIDGE_TARGET, pos=list(fridge_pos)), hover=True, seed=seed, give_up=give_up)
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

# Strelice su iskljucene (proba 27.11: odvele su kameru daleko); ovi testovi cuvaju njihovo ponasanje za dan D.
pie.PAN_WITH_KEYS = True
env = view_env("view2", fridge_pos=(-14.0, 0.0, 0.0))  # desno van slike
outcome = run(env)
check("predmet van ekrana: taster D (desno), pa klik rukama", (outcome.ok, set(arrows(env)), env.mod.focus_calls), (True, {KEYS["d"][0]}, []))
check("kamera se pomera W A S D, ne strelicama", set(arrows(env)) <= {KEYS[k][0] for k in "wasd"}, True)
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
      (outcome.ok, env.commands[:2], env.pie.search["fresh"], env.pie.search["spot"]),
      (True, [(1, "clicking"), (2, "focus")], False, [960, 600]))
check("nalog 'clicking' prvog pokusaja ide pre trazenja (mod ga potvrdi dok ruke traze)",
      env.commands.count((1, "clicking")), 1)

env = view_env("view6", fridge_pos=(-14.0, 0.0, 0.0), pan_speed=0.0)
outcome = run(env)
check("strelice ne pomeraju kameru: odustane od njih, drugi pokusaj preko moda", (outcome.ok, env.mod.focus_calls), (True, [2]))
check("posle dva mrtva pritiska strelice se pamte kao neispravne", pie.ClickMemory(TMP / "view6.json").pan_works(), False)
pie.PAN_WITH_KEYS = False
env = view_env("view2off", fridge_pos=(-14.0, 0.0, 0.0))
outcome = run(env)
check("strelice iskljucene: predmet van ekrana - bez strelica, kamera iz moda",
      (outcome.ok, arrows(env), env.mod.focus_calls), (True, [], [2]))

print("\n== Enter vraca kameru na Sima (dan D) ==")
env = view_env("enter1")
sim_at = (9.0, 0.0, 6.0)
env.world.enter_pos = sim_at
env.pie._rect = GAME
check("Enter, hover kod Sima: uspeh", (env.pie.center_on_sim(list(sim_at)), env.memory.enter_works()), (True, True))
check("Enter je jedan pritisak tastera", arrows(env), [KEYS["enter"][0]])
env = view_env("enter_slow")
env.world.enter_pos, env.world.enter_after = sim_at, 2.0
env.world.clock = env.clock
env.pie._rect = GAME
check("Enter, kamera klizi 2 s: ruke sacekaju i vide Sima (proba 29.11.)", env.pie.center_on_sim(list(sim_at)), True)
env = view_env("enter2")
env.pie._rect = GAME
check("Enter ne pomeri kameru: neuspeh", env.pie.center_on_sim([9.0, 0.0, 6.0]), False)
env.pie.center_on_sim([9.0, 0.0, 6.0])
check("posle 2 neuspeha Enter se pamti kao neispravan", pie.ClickMemory(TMP / "enter2.json").enter_works(), False)
(TMP / "old_view.json").write_text(json.dumps({"version": 1, "offsets": {}, "hover": {"seen": 0, "jobs_without": 0},
                                              "esc_opens_menu": False, "settle": {"count": 0, "max": 0.0}, "layout": {},
                                              "view": {"focal": [], "mirror": {"1": 0, "-1": 0}, "lift": {},
                                                       "pan": {"speed": [], "sign": {"forward": 1, "right": 1},
                                                               "dead": 0, "skips": 0}}}), encoding="utf-8")
check("stari hands_world.json bez 'enter': enter_works() je True", pie.ClickMemory(TMP / "old_view.json").enter_works(), True)

env = view_env("view7", true_focal=view.DEFAULT_FOCAL * 1200)
env.world.objects[0].update(size=(20, 20), lift=pie.DEFAULT_LIFT)   # sitan predmet (tanjir), model ga tacno racuna
env.pie._jitter = lambda x, y: (x + 14, y)                          # pomak prve tacke ga promasi
outcome = run(env)
steps = env.pie.search["steps"]
check("sitan predmet: pomak promasi, pa bas izracunata tacka - rukama, bez kamere iz moda",
      (outcome.ok, outcome.why, env.mod.focus_calls, steps[1]["at"] == list(env.pie.search["spot"])),
      (True, "rukama", [], True))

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

    def record(batch, index, attempt, do, why=None, more=None, walking=False):
        if not more:
            times.append((attempt, do + ("-walking" if walking else ""), env.clock.now))
        original(batch, index, attempt, do, why, more, walking)

    env.events.command = record
    return times


# Test ne zavisi od jednog srecnog semena (I2): svojstva (rok, nijedan klik pored mete) vaze za svako od SEEDS, a
# ucenje kamere se meri kao stopa preko RATE_SEEDS (polozaj mete i polazak kursora po semenu). Izmereno preko 200
# semena (2026-10-27): (a) 90 % u prvom pokusaju, (e) 81 %, rukama 200/200, nijedan klik pored mete; pragovi su
# dovoljno ispod toga da slucaj ne obara test.
SEEDS = range(1, 11)
RATE_SEEDS = range(1, 21)
FIRST_TRY_MIN_RATE = 12       # od 20: rukama vec u prvom pokusaju
BY_HAND_MIN_RATE = 19         # od 20: rukama u prvom ili drugom pokusaju


def wrong_clicks(env, target_id=101):
    """Klikovi na svet (ne u meni) koji nisu pali na metu - greska koja se vidi na strimu. Puni se tokom posla."""
    wrong = []
    world_click = env.world.click

    def click(x, y):
        if env.world.menu is None:
            obj = env.world._object_at(x, y)
            if obj is None or obj["id"] != target_id:
                wrong.append((x, y))
        world_click(x, y)

    env.world.click = click
    return wrong


def spot_for(seed):
    """Nasumican polozaj mete na ekranu i polazna tacka kursora (bilo gde u prozoru) za seme."""
    rng = random.Random(seed * 7919 + 17)
    spot = (round(rng.uniform(-4.0, 4.0), 2), 0.0, round(rng.uniform(-2.5, 4.0), 2))
    return spot, (rng.randrange(40, 1880), rng.randrange(40, 1160))


def rate_runs(prefix, prepare=None, seeds=SEEDS, **world):
    """Po jedan posao za svako seme, svaki sa svojim pamcenjem: [(ishod, env, klikovi pored mete)]."""
    rows = []
    for seed in seeds:
        spot, start = spot_for(seed)
        env = view_env("%s-%d" % (prefix, seed), fridge_pos=spot, seed=seed, **world)
        env.backend.pos = start
        if prepare is not None:
            prepare(env)
        wrong = wrong_clicks(env)
        rows.append((run(env), env, wrong))
    return rows


def by_hand(rows, attempt=None):
    return sum(1 for outcome, env, _ in rows if outcome.ok and (attempt is None or outcome.steps == ["pokusaj %d" % attempt]))


rows = rate_runs("fix-a", prepare=lambda env: wrong_memory(env, 1), seeds=RATE_SEEDS, true_mirror=-1)
check("(a) pogresna zizna (0.6x) i pogresno ogledalo, 20 polozaja: bar 12/20 rukama u prvom pokusaju (bez kamere iz moda)",
      by_hand(rows, 1) >= FIRST_TRY_MIN_RATE, True)
check("(a) i bar 19/20 rukama (prvi ili drugi pokusaj)", by_hand(rows) >= BY_HAND_MIN_RATE, True)
check("(a) nijedan klik pored mete", sum(len(wrong) for _, _, wrong in rows), 0)
first = [env for outcome, env, _ in rows if outcome.steps == ["pokusaj 1"]]
check("(a) kad prvi pokusaj uspe, najvise 3 ispravke", all(search_steps(env) <= 1 + pie.VIEW_CORRECTIONS for env in first), True)
check("(a) ispravke idu kroz Hands.move_to (pokret se vidi u tragu)",
      any("ispravka" in line for env in first for line in env.pie.trail), True)
env = view_env("fix-ab", fridge_pos=(3.0, 0.0, 2.0), true_mirror=-1)
wrong_memory(env, 1)
run(env)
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

# (e) Igra javlja hover samo pri prelasku (tacka = mesto ulaska, ne kraj pokreta), kursor krece bilo odakle (i sa
# prave sredina ekrana - meta, gde ni putanja ne kaze gde je bio hover): to je stvarna stopa, ne izbegnut slucaj.
rows = rate_runs("fix-e", prepare=lambda env: wrong_memory(env, 1), seeds=RATE_SEEDS, true_mirror=-1, hover_on_change=True)
check("(e) hover samo pri prelasku, 20 polozaja: bar 12/20 rukama u prvom pokusaju",
      by_hand(rows, 1) >= FIRST_TRY_MIN_RATE, True)
check("(e) i bar 19/20 rukama (prvi ili drugi pokusaj)", by_hand(rows) >= BY_HAND_MIN_RATE, True)
check("(e) nijedan klik pored mete", sum(len(wrong) for _, _, wrong in rows), 0)
for seed in (1, 2):
    for number in range(6):           # isto pamcenje kroz nekoliko radnji: ogledalo se nauci (200 semena: najvise 6)
        spot, start = spot_for(seed * 100 + number)
        env = view_env("fix-e-learn-%d" % seed, fridge_pos=spot, seed=seed * 100 + number, true_mirror=-1, hover_on_change=True)
        env.backend.pos = start
        if number == 0:
            wrong_memory(env, 1)
        run(env)
    check("(e) i tada nauci ogledalo (seme %d, 6 radnji)" % seed, env.memory.mirror(), -1)

# Rok: nijedan korak (pokret + hover) se ne pocinje ako ne staje u svoj rok, i nijedan klik naslepo (C1).
# Meta 3x3 px se hoverom tesko nalazi: trazenje traje do kraja svog vremena.
ROUNDED = 0.005               # search["seconds"] je zaokruzeno na 0.01 s


def tiny_runs(prefix, give_up):
    rows = []
    for seed in SEEDS:
        env = view_env("%s-%d" % (prefix, seed), fridge_pos=(3.0, 0.0, 2.0), seed=seed, give_up=give_up)
        env.world.objects[0]["size"] = (3, 3)
        env.backend.pos = spot_for(seed)[1]
        times = timed_commands(env)
        wrong = wrong_clicks(env)
        began = env.clock.now
        rows.append((run(env), env, wrong, times, began))
    return rows


rows = tiny_runs("fix-time", 8.0)
check("rok 8 s (hitno, 10 semena): jedan pokusaj sa celim vremenom - bez kamere iz moda, pa giveup modu",
      all(not any(do == "focus" for _, do, _ in times) and times[-1][1] == "giveup" for _, _, _, times, _ in rows), True)
check("rok 8 s: trazenje se zavrsi do poslednjeg klika minus vreme za meni (korak koji ne staje se ne pocinje)",
      all(began + env.pie.search["seconds"] <= env.job.last_click_at - pie.FIND_TO_CLICK_SECONDS + ROUNDED
          for _, env, _, _, began in rows), True)
check("rok 8 s: nijedan klik (meta nije potvrdjena hoverom)", sum(len(env.backend.clicks()) for _, env, _, _, _ in rows), 0)
rows = tiny_runs("fix-time2", 13.0)
check("rok 13 s (10 semena): prvo trazenje se zavrsi do svog roka (6 s, ili koliko ostavlja drugi pokusaj)",
      all(env.pie.search["seconds"] <= min(pie.FIRST_TRY_SECONDS, env.job.last_click_at - pie.SECOND_TRY_SECONDS - began) + ROUNDED
          for _, env, _, _, began in rows), True)
check("rok 13 s: drugi pokusaj (kamera iz moda) krece odmah posle prvog",
      all(next(t for _, do, t in times if do == "focus") - began - env.pie.search["seconds"] <= 0.5
          for _, env, _, times, began in rows), True)
check("rok 13 s: nijedan klik pored mete", sum(len(wrong) for _, _, wrong, _, _ in rows), 0)

# Hitna radnja sa pogresnim modelom (prava zizna 1.15, pamcenje 1.6) i malom metom: ruke ili urade radnju, ili je
# daju modu - nikad klik pored mete (pre ispravke: ~70 % takvih radnji je kliknulo na pod pored mete).


def urgent(env):
    env.world.objects[0]["size"] = (40, 40)
    env.world.true_focal = 1.15 * 1200


rows = rate_runs("fix-urgent", prepare=urgent, give_up=6.0)
check("hitno 6 s, pogresan model, mala meta (10 semena): nijedan klik pored mete", sum(len(w) for _, _, w in rows), 0)
check("hitno: jedan pokusaj (nikad kamera iz moda), neuspeh ide modu (giveup)",
      all(env.mod.focus_calls == [] and (outcome.ok or env.commands[-1][1] == "giveup") for outcome, env, _ in rows), True)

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
check("ivica (opasnost): 10 s", lead_with().mark(dict(ACTIONS), {}, True, False)["hands_max_seconds"], 10.0)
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


print("\n== ActionLead: prolaznik (dan D) ==")
WALKER = {"id": 904, "type": "sim", "name": "Walker Lee", "level": 0}
walker_hands = FakeHands()
walker_lead = lead_with(walker_hands)
walker_lead.mark(dict(ACTIONS), {}, False, False)
walk_batch = hb()
for row in walk_batch["items"]:
    row["target"] = dict(WALKER)
walker_lead.on_state({"hands_batch": walk_batch, "people": [{"id": "904", "name": "Walker Lee", "here": "street",
                                                             "household": False, "service": False}]}, [])
check("upoznavanje sa prolaznikom: rok ruku 6 s (jedan pokusaj)", walker_hands.jobs[0].give_up_at - NOW[0], 6.0)

print("\n== ActionLead: rokovi (proba 29.11.) ==")
urgent_hands = FakeHands()
urgent_lead = lead_with(urgent_hands)
check("hitna grupa: 10 s", urgent_lead.mark(dict(ACTIONS), {}, True, False)["hands_max_seconds"], 10.0)
urgent_lead.on_state({"hands_batch": hb()}, [])
check("hitna grupa: prva radnja 8 s", urgent_hands.jobs[0].give_up_at - NOW[0], 8.0)
urgent_hands.jobs[0].outcome = Outcome(True, "rukama")
urgent_lead.on_state({"hands_batch": hb(current=1, statuses=("done", "waiting", "waiting"))}, [])
check("hitna grupa: sledeca radnja obican rok 13 s", urgent_hands.jobs[-1].give_up_at - NOW[0], 13.0)
SOCIAL_STATE = {"options": [{"id": "101:5004:0", "category": "7001", "person": "901"}]}
social_mark = lead_with().mark(dict(ACTIONS), SOCIAL_STATE, False, False)
check("drustvena radnja (podmeniji): 20 s", social_mark["hands_max_seconds"], 20.0)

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

print("\n== ActionLead: proba 2.12. ==")
lead.mark(dict(ACTIONS, batch=7), {}, False, False)
messages.clear()
lead.on_state({"last_batch": {"batch": 7, "results": [
    {"id": "a", "label": "Share Secret", "ok": False, "result": "nije u meniju igre", "by": "mod"},
    {"id": "b", "label": "Prank", "ok": True, "result": "ubaceno", "by": "mod"}]}}, messages)
check("radnja koju mod NIJE ubacio se ne broji kao 'mod'", messages[0], "  -> Share Secret: preskoceno (nije u meniju igre)")
check("brojac: samo stvarno ubacena", messages[-1], "Radnje: 3 rukama, 2 mod")

ROBIN = {"id": 905, "type": "sim", "name": "Robin Banks", "level": 0}
door_hands = FakeHands()
door_lead = lead_with(door_hands)
door_lead.mark(dict(ACTIONS, batch=8), {}, False, False)
door_batch = hb(batch=8)
for row in door_batch["items"]:
    row["target"] = dict(ROBIN)
door_lead.on_state({"hands_batch": door_batch, "people": [{"id": "905", "name": "Robin Banks", "here": "lot", "at_door": True,
                                                           "household": False, "service": False}]}, [])
check("gost na vratima (Invite In): rok ruku 10 s", door_hands.jobs[0].give_up_at - NOW[0], 10.0)

window_hands = FakeHands()
window_lead = lead_with(window_hands)
window_lead.mark(dict(ACTIONS, batch=9), {}, True, False)
window_lead.on_state({"hands_batch": hb(batch=9)}, [])
window_hands.dones[0](Outcome(False, "prozor igre je otvoren", stopped=True))
reply = window_lead.on_state({"hands_batch": hb(batch=9, statuses=("clicking", "waiting", "waiting")), "window": {"id": 31}}, [])
check("WC prekinut prozorom: dok je prozor otvoren nista", len(window_hands.jobs), 1)
check("mod dobija 'wait' sa razlogom: radnja nazad na cekanje",
      (reply["hands_job"]["do"], reply["hands_job"].get("why")), ("wait", "prozor igre je otvoren"))
window_lead.on_state({"hands_batch": hb(batch=9)}, [])
check("prozor zatvoren: ista radnja opet rukama", (len(window_hands.jobs), window_hands.jobs[-1].index), (2, 0))
window_hands.dones[1](Outcome(False, "prozor igre je otvoren", stopped=True))
reply = window_lead.on_state({"hands_batch": hb(batch=9, statuses=("clicking", "waiting", "waiting"))}, [])
check("drugi prozor: ne ponavlja se u krug", len(window_hands.jobs), 2)
check("drugi prozor: mod odmah preuzima", (reply["hands_job"]["do"], reply["hands_job"].get("why")),
      ("giveup", "prozor igre je otvoren"))

hands = FakeHands()
lead = lead_with(hands)
lead.mark(dict(ACTIONS, batch=5), {}, True, False)
lead.on_state({"hands_batch": hb(batch=5)}, [])
check("opasnost: rok ruku 8 s (10 s minus rezerva)", hands.jobs[0].give_up_at, NOW[0] + 8.0)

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
lead = lead_with(hands)
lead.mark(dict(ACTIONS, batch=9), {}, False, False)
lead.on_state({"hands_batch": hb(batch=9)}, [])
hands.dones[0](Outcome(False, OPERATOR_STOP, stopped=True))
lead.on_state({"hands_batch": hb(batch=9)}, [])
check("posle prekidaca ista radnja ponovo ide rukama", (len(hands.jobs), hands.jobs[-1].index), (2, 0))
hands.dones[1](Outcome(False, "igrac koristi mis", stopped=True))
lead.on_state({"hands_batch": hb(batch=9)}, [])
check("druga stala ruka (igrac): bez novog posla, kao do sada", len(hands.jobs), 2)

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
NEEDS = {"hunger": 45, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 90}


class FakeMessages:
    def __init__(self):
        self.say, self.steps = "Cereal.", [1]

    def parse(self, **kwargs):
        return SimpleNamespace(parsed_output=LumiTurn(why="", steps=list(self.steps), names=[], say=self.say), stop_reason="end_turn",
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
check("ActionLead.mark sa tim", lead_with().mark(dict(command), {}, *brain.last_mark)["hands_max_seconds"], 10.0)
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
ARROW_SCANS = {KEYS[name][0] for name in ("w", "a", "s", "d", "enter")}   # dan D: kamera W A S D i Enter
check("samo Esc, W A S D i Enter (kamera), nema char/wheel",
      ({e[1] for backend in ENVS for e in backend.events if e[0] == "key"} <= {KEYS["esc"][0]} | ARROW_SCANS, "char" in kinds, "wheel" in kinds),
      (True, False, False))
check("svi klikovi u prozoru igre", all(0 <= x < 1920 and 0 <= y < 1200 for backend in ENVS for x, y in backend.clicks()), True)

print("\n== Sim koji spava: ruke ciljaju nize (proba 29.11.: Wake Up David) ==")
_sleeper = {"people": [{"id": "77", "asleep": True, "doing": "bed sleep"}, {"id": "78", "asleep": False, "doing": "sim-stand"}]}
check("Sim u krevetu lezi", action_lead._lying({"type": "sim", "id": 77}, _sleeper), True)
check("budan Sim ne lezi", action_lead._lying({"type": "sim", "id": 78}, _sleeper), False)
check("predmet nikad ne lezi", action_lead._lying({"type": "object_bed", "id": 77}, _sleeper), False)

# ---------------------------------------------------------------- meni NIKAD ne ostaje na ekranu (proba 30.11. 20:09)
print("\n== meni nikad ne ostaje na ekranu (proba 30.11. 20:09) ==")


def late_env(name, delay=0.35, **kw):
    """Igra javi meni odmah, a nacrta ga tek posle `delay` sekundi (kao u igri)."""
    env = make_env(name, give_up=20.0, **kw)
    env.world.clock, env.world.draw_delay = env.clock, delay
    return env


env = late_env("late-noitem")
env.world.objects[0]["want_id"] = None
outcome = run(env)
check("20:10:07 radnje nema u meniju, meni se jos crta: ipak je zatvoren", (outcome.why, env.world.menu), ("radnje nema u meniju", None))

env = late_env("late-wrong", objs=wrong_object_world(), hover=False)
outcome = run(env)
check("pogodjen pogresan predmet, meni se jos crta: zatvoren", env.world.menu, None)

env = late_env("late-slow", delay=0.75)
env.world.objects[0]["want_id"] = None
run(env)
check("meni se crta 0.75 s: zatvoren", env.world.menu, None)

env = late_env("late-window", delay=0.0)
env.world.hidden.add("Have a Quick Meal")
real_open = env.pie.open
env.pie.open = lambda job, x, y: (real_open(job, x, y), setattr(env.events, "window_open", lambda: 68))[0]
run(env)
env.pie.open = real_open
check("20:09:36 stigao poziv dok je meni otvoren: meni nije zaboravljen", bool(env.pie.pending), True)
env.events.window_open = lambda: None
check("cim poziv prodje, ruke ga zatvore", (env.pie.clear_menu(), env.world.menu, env.pie.pending), (True, None, []))

env = late_env("late-next")
env.world.menu = {"stack": [env.world.objects[1]["entries"]], "center": (960, 700), "page": 0, "at": 0.0}
env.pie._rect, env.pie._click = GAME, (960, 700)
env.pie.pending = [e["text"] for e in env.world.objects[1]["entries"]]
before = len(env.backend.events)
seen = []
real_hover = env.world.hover
env.world.hover = lambda x, y: (seen.append(env.world.menu is not None), real_hover(x, y))[1]
outcome = run(env)
check("sledeci posao prvo zatvori stari meni, pa tek onda trazi metu", (outcome.ok, env.world.menu), (True, None))
first_click = next(e for e in env.backend.events[before:] if e[0] in ("key", "down"))
check("prva radnja ruku je zatvaranje", first_click[0], "key")

env = late_env("late-stopped")
real_choose = env.pie.choose


def stopped(*args):
    raise HandsStopped("igrac je pomerio mis")


env.pie.choose = stopped
outcome = run(env)
check("igrac uzeo mis usred menija: meni je zapamcen", (outcome.stopped, bool(env.pie.pending)), (True, True))
check("posle mira ruke ga prvo zatvore", (env.pie.clear_menu(), env.world.menu), (True, None))

env = late_env("late-ground", delay=0.1)
env.memory.set_esc_opens_menu(True)
env.world.objects[0]["want_id"] = None
env.world.ground_menu = True
run(env)
check("klik u prazno otvorio nov meni (Go Here): i on je zatvoren", (env.world.menu, env.pie.pending), (None, []))

env = late_env("late-missed", delay=0.0)
env.pie.clear_menu()
env.world.click(960, 540)
env.mod.feed()
check("meni koji je mod javio kasno (posle roka): ruke ga nadju i zatvore",
      (env.world.menu is not None, env.pie.clear_menu(), env.world.menu), (True, True, None))

env = late_env("late-ok", delay=0.2)
outcome = run(env)
esc_before = escapes(env)
check("uspela radnja: posle nje nema zatvaranja ni Esc", (outcome.ok, env.pie.clear_menu(), escapes(env) - esc_before, env.pie.pending),
      (True, True, 0, []))

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
