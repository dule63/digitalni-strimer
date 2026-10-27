"""Merenje ruku u laznom svetu (nije test, alat): koliko radnji urade ruke, kad, i da li ikad kliknu pored mete.

Svaki scenario pusti run_click_job N puta sa nasumicnim polozajem mete i polaznom tackom kursora, svaki put
sa praznim pamcenjem (model kamere je podrazumevani, kao na novom lotu). Scenariji "niz-*" su obicna igra:
jedno pamcenje za sve radnje redom (ruke uce kameru i visinu predmeta iz prethodnih radnji). Broji:
- radnje rukama, i u kom pokusaju;
- vreme do kraja radnje rukama (mediana, p90, najduze);
- klikove na svet (ne u meni) koji nisu pali na metu - to je greska koja se vidi na strimu.
Sa --delovi jos i delove vremena iz kojih su sastavljene konstante u pie.py (FIND_TO_CLICK_SECONDS,
FOCUS_SECONDS, HOVER_STEP_SECONDS, pa SECOND_TRY_SECONDS): od potvrde hoverom do klika stavke, od naloga 'focus'
do prve tacke, jedan korak (pokret + cekanje hovera), ceo pokusaj sa kamerom iz moda.
Rok ruku 13 s je obican posao, 6 s hitan (8 s moda minus 2 s rezerve), kao u action_lead.py.

    .venv\\Scripts\\python.exe tests\\sims\\measure_hands.py            # svi scenariji
    .venv\\Scripts\\python.exe tests\\sims\\measure_hands.py hitno-40 40    # samo neki, i broj ponavljanja
    .venv\\Scripts\\python.exe tests\\sims\\measure_hands.py --delovi       # i delovi vremena (p90)
"""

import logging
import random
import statistics
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from simsbot.hands import pie  # noqa: E402
from simsbot.hands.input import Hands  # noqa: E402
from simsbot.hands.jobs import ClickJob, ModEvents, run_click_job  # noqa: E402
from hands_fakes import GAME, Clock, FakeEyes  # noqa: E402
from pie_fakes import FRIDGE_TARGET, STRINGS, FakeMod, FakeWorld, WorldBackend, objects  # noqa: E402

for _name in ("simsbot", "sims-bot"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)

TMP = Path(tempfile.mkdtemp(prefix="measure-hands-"))
CAMERA = {"camera": [0.0, 10.0, -10.0], "target": [0.0, 0.0, 0.0]}

# ime: (rok ruku s, velicina mete px, prava zizna (udeo visine), hover samo pri promeni, kamera u stanju, prvi pokusaj)
SCENARIOS = {
    "13s-mala":    (13.0, (30, 30), 1.3, True, True, True),
    "13s-40":      (13.0, (40, 40), 1.6, True, True, True),
    "hitno-40":    (6.0, (40, 40), 1.6, True, True, True),
    "hitno-1.15":  (6.0, (40, 40), 1.15, True, True, True),
    "tacan-model": (13.0, (140, 120), 1.6, True, True, True),
    "bez-poze":    (13.0, (140, 120), 1.6, True, False, True),
    "samo-drugi":  (13.0, (140, 120), 1.6, True, True, False),
    "niz-mala":    (13.0, (30, 30), 1.3, True, True, True),
    "niz-hitno":   (6.0, (40, 40), 1.15, True, True, True),
}


def one_run(name, seed, give_up, size, focal, on_change, camera, view_first):
    rng = random.Random(seed * 7919 + 17)
    clock = Clock()
    objs = objects()[:2]
    pos = [round(rng.uniform(-4.0, 4.0), 2), 0.0, round(rng.uniform(-2.5, 4.0), 2)]
    objs[0].update(pos=pos, lift=0.9, size=size)     # pamcenje ne zna visinu (0.6 m), kao view_env
    objs[1].update(pos=[30.0, 0.0, 30.0])
    world = FakeWorld(objs)
    world.camera = {"camera": list(CAMERA["camera"]), "target": list(CAMERA["target"])}
    world.clock = clock
    world.true_focal = focal * GAME.h
    world.hover_on_change = on_change
    backend = WorldBackend(clock, world)
    backend.pos = (rng.randrange(40, GAME.w - 40), rng.randrange(40, GAME.h - 40))
    hands = Hands(backend, random.Random(seed))
    events = ModEvents()
    memory = pie.ClickMemory(TMP / (("%s.json" % name) if name.startswith("niz-") else ("%s-%d.json" % (name, seed))))
    pie_hands = pie.PieHands(hands, FakeEyes(world), world.grab, world.read_crop, events, memory, backend.sleep, clock,
                             strings=STRINGS)
    if not view_first:
        pie_hands.can_view = lambda job: False
    target = dict(FRIDGE_TARGET, pos=list(pos))
    mod = FakeMod(world, events, clock, ("Have a Quick Meal",), target=target)
    mod.report_camera = camera
    backend.on_sleep = mod.tick
    mod.feed()
    wrong = []
    world_click = world.click
    parts = {"found": None, "focus": None, "aim_at": None, "steps": [], "first": None, "picked": None}

    def click(x, y):
        if world.menu is None:
            x0, y0, x1, y1 = world.rect_of(objs[0])
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                wrong.append((round(clock.now, 2), x, y))
        chosen = len(world.selected)
        world_click(x, y)
        if len(world.selected) > chosen:
            parts["picked"] = clock.now

    world.click = click
    real_view, real_aim, real_move = pie_hands.view_aim, pie_hands.aim, pie_hands._move_traced
    real_wait = getattr(pie_hands, "_hover_wait", None)     # starije verzije (pre ispravke) ga nemaju
    step_start = [None]

    def view_aim(*a, **k):
        found = real_view(*a, **k)
        if not isinstance(found, pie.Failure):
            parts["found"] = clock.now
        else:
            parts["first"] = "%s (%d ispravki, %.1f s)" % (found.why, max(len(pie_hands.search.get("steps") or []) - 1, 0),
                                                         clock.now)
        return found

    def aim(*a, **k):
        if parts["aim_at"] is None:
            parts["aim_at"] = clock.now
        found = real_aim(*a, **k)
        if not isinstance(found, pie.Failure):
            parts["found"] = clock.now
        return found

    def move(*a, **k):
        step_start[0] = clock.now
        return real_move(*a, **k)

    def wait():
        real_wait()
        parts["steps"].append(clock.now - step_start[0])

    pie_hands.view_aim, pie_hands.aim, pie_hands._move_traced = view_aim, aim, move
    if real_wait is not None:
        pie_hands._hover_wait = wait
    real_command = events.command

    def command(batch, index, attempt, do, why=None):
        if do == "focus" and parts["focus"] is None:
            parts["focus"] = clock.now
        real_command(batch, index, attempt, do, why)

    events.command = command
    job = ClickJob(mod.batch, 0, mod.items[0]["id"], "Have a Quick Meal", target, clock.now + give_up)
    outcome = run_click_job(job, pie_hands, events, memory, TMP / "out", clock)
    attempt = int(outcome.steps[0].split()[-1]) if outcome.ok and outcome.steps else None
    return SimpleNamespace(ok=outcome.ok, attempt=attempt, seconds=clock.now, wrong=wrong, why=outcome.why, parts=parts)


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))] if values else float("nan")


def main():
    args = sys.argv[1:]
    detail = "--delovi" in args
    args = [a for a in args if a != "--delovi"]
    count = int(args.pop()) if args and args[-1].isdigit() else 100
    names = args or list(SCENARIOS)
    print("%-12s %5s %9s %8s %7s %6s %6s %6s %s" % ("scenario", "n", "rukama", "1./2.", "pored", "med", "p90", "max", "razlozi (mod)"))
    for name in names:
        runs = [one_run(name, seed, *SCENARIOS[name]) for seed in range(1, count + 1)]
        done = [r for r in runs if r.ok]
        times = [r.seconds for r in done]
        whys = {}
        for r in runs:
            if not r.ok:
                whys[r.why] = whys.get(r.why, 0) + 1
        print("%-12s %5d %9s %8s %7d %6.2f %6.2f %6.2f %s" % (
            name, len(runs), "%d/%d" % (len(done), len(runs)),
            "%d/%d" % (sum(r.attempt == 1 for r in done), sum(r.attempt == 2 for r in done)),
            sum(len(r.wrong) for r in runs),
            statistics.median(times) if times else float("nan"), pct(times, 0.9), max(times) if times else float("nan"),
            ", ".join("%s: %d" % kv for kv in sorted(whys.items(), key=lambda kv: -kv[1]))))
        if detail:
            after = [r.seconds - r.parts["found"] for r in done if r.parts["found"] is not None]
            to_click = [r.parts["picked"] - r.parts["found"] for r in done if r.parts["found"] and r.parts["picked"]]
            focus = [r.parts["aim_at"] - r.parts["focus"] for r in runs if r.parts["focus"] is not None and r.parts["aim_at"]]
            steps = [d for r in runs for d in r.parts["steps"]]
            second = [r.seconds - r.parts["focus"] for r in done if r.attempt is not None and r.parts["focus"] is not None]
            firsts = {}
            for r in runs:
                if r.parts["first"]:
                    key = r.parts["first"].split(" (")[0] + " (" + r.parts["first"].split(" (")[1].split(",")[0] + ")"
                    firsts[key] = firsts.get(key, 0) + 1
            if firsts:
                print("  prvi pokusaj nije uspeo: " + ", ".join("%s: %d" % kv for kv in sorted(firsts.items(), key=lambda kv: -kv[1])))
            for label, values in (("  od potvrde do kraja", after), ("  od potvrde do klika stavke", to_click), ("  fokus do prve tacke", focus),
                                  ("  jedan korak", steps), ("  pokusaj sa fokusom", second)):
                if values:
                    print("%-24s n=%-4d med %.2f  p90 %.2f  max %.2f" % (label, len(values), statistics.median(values),
                                                                        pct(values, 0.9), max(values)))


if __name__ == "__main__":
    main()
