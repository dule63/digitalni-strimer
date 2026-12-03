"""Faza L: LUMI vodi igru - potezi od pocetka do kraja (lazni Claude klijent, bez mreze i troska).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_turns.py
"""

import json
import logging
import os
import sys
import tempfile
from concurrent import futures
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import anthropic  # noqa: E402
import httpx2  # noqa: E402
from pydantic import ValidationError  # noqa: E402

import sims_bot  # noqa: E402
from simsbot import lumi  # noqa: E402
from simsbot.action_lead import ActionLead  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPick, LumiPlayer, LumiTurn  # noqa: E402
from simsbot.window_lead import WindowLead  # noqa: E402

class LogRecords(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelno, record.getMessage()))


LOG_RECORDS = LogRecords()
logging.getLogger("sims-bot").addHandler(LOG_RECORDS)
logging.getLogger("sims-bot").propagate = False

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


NOW = [1000.0]  # vreme pod kontrolom testa


class FakeMessages:
    """Claude koji odgovara ono sto test zada."""

    def __init__(self):
        self.calls = []
        self.say, self.steps = "Reading, obviously.", [4]
        self.names = []   # prepisana imena koraka (prazno = samo brojevi)
        self.why = "Andrew is free."
        self.error = None
        self.stop_reason = "end_turn"
        self.cache_read, self.cache_write = 1500, 0
        self.pick = LumiPick(say="Mac and cheese, obviously.", choice=2, text="")

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        if kwargs["output_format"] is LumiPick:
            turn = None if self.stop_reason == "refusal" else self.pick
        else:
            turn = None if self.stop_reason == "refusal" else LumiTurn(why=self.why, steps=list(self.steps), names=list(self.names), say=self.say)
        return SimpleNamespace(parsed_output=turn, stop_reason=self.stop_reason,
                               usage=SimpleNamespace(input_tokens=2000, output_tokens=30,
                                                     cache_read_input_tokens=self.cache_read,
                                                     cache_creation_input_tokens=self.cache_write))

    @property
    def prompt(self):
        return self.calls[-1]["messages"][0]["content"]


TV = {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
SNACK = {"id": "2:20:0", "action": "fridge GrabSnack PieMenu: Food Snack Cereal", "object": "fridgeLOW 01", "distance": 4.8}
SHOWER = {"id": "3:30", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "distance": 1.7}
BOOK = {"id": "4:40", "action": "bookshelf ReadRandom Rallyable", "object": "bookcaseWallSC1x1x2 01", "distance": 2.0}
TOILET = {"id": "5:50", "action": "toilet-use-sitting", "object": "toiletC 02", "distance": 1.2}
COOK = {"id": "2:21:0", "action": "fridge Cook PieMenu Lunch 1Serving Ingredients: Food Homestyle GardenSalad-Single",
        "object": "fridgeLOW 01", "distance": 4.8, "recipe_level": 0}
EXT = {"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}
CALL = {"id": "12:1", "action": "fire CallFirefighter", "object": "fire", "distance": 2.0}
OPTIONS = [TV, SNACK, SHOWER, BOOK, TOILET]
# Glad 45: hrana je na spisku (nudi se samo gladnom, lead.FOOD_HUNGER_BELOW).
NEEDS = {"hunger": 45, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 70}  # ispod lead.FULL_ENOUGH: WC ostaje na spisku i brojevi se ne pomeraju
WATCHING = ["seating Sit", "tv-watch-comedy"]


def state(needs=None, doing=("sim-stand",), options=OPTIONS, clock="14:05", **extra):
    s = {"game_running": True, "name": "Andrew Lewandowski", "needs": dict(NEEDS, **(needs or {})),
         "doing": list(doing), "queue": [], "time": [clock, 2], "traits": ["Lazy"], "mood": ["Sad", 1],
         "money": 6500, "household": ["Andrew Lewandowski"], "skills": {"HomestyleCooking": 3}}
    if options is not None:
        s["options"] = options
    s.update(extra)
    return s


def school(**fields):
    job = {"name": "Teen HighSchool", "category": "School", "at_work": False, "work_time": False, "day_off": False}
    job.update(fields)
    return [job]


def make(log_dir=None):
    fake = FakeMessages()
    brain = LumiLead(LumiPlayer(SimpleNamespace(messages=fake), log_dir=log_dir), clock=lambda: NOW[0])
    return brain, fake


def wait(brain):
    if brain.player._future is not None:
        futures.wait([brain.player._future], timeout=5)  # bez result(): izuzetak ostaje za take()


def turn(brain, asked_state, answered_state=None):
    """Jedan ceo potez: stanje koje pokrene pitanje, pa (5 s kasnije) stanje na kom stize odgovor."""
    first = brain.decide(asked_state)
    wait(brain)
    NOW[0] += 5
    return first, brain.decide(answered_state or asked_state)


def later(seconds):
    NOW[0] += seconds


log_dir = Path(tempfile.mkdtemp(prefix="lumi-turns-"))

print("\n== slobodan Sim: LUMI kaze, pa zada dve radnje ==")
brain, fake = make(log_dir)
fake.say, fake.steps = "Right, a shower, then breakfast.", [3, 2]
(command, want, msgs), (command2, want2, msgs2) = turn(brain, state())
check("prvo stanje: pita, jos nista ne salje", (command, want, msgs, len(fake.calls)), (None, True, [], 1))
system = fake.calls[0]["system"]
check("sistemski prompt je LUMI iz persona/sims.md", system[0]["text"].startswith("You are LUMI, a live AI streamer"), True)
check("sistem je jedan kesiran blok", (len(system), system[0]["type"], system[0]["cache_control"]), (1, "text", {"type": "ephemeral"}))
check("model i razmisljanje", (fake.calls[0]["model"], fake.calls[0]["thinking"], fake.calls[0]["max_tokens"]),
      ("claude-haiku-5-5", {"type": "disabled"}, 300))
check("format odgovora", fake.calls[0]["output_format"].__name__, "LumiTurn")
check("zasto je na potezu", "Why you are up: Andrew is free: nothing running, nothing queued." in fake.prompt, True)
check("recenica pa radnje, u ispisu tim redom", msgs2, [
    'LUMI: "A shower, then breakfast."',
    "  -> 1. shower TakeShower (ShowerSC1x1 01)",
    "  -> 2. fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01)"])
check("dve radnje redom, bez prekidanja (bio je slobodan)", [(a["id"], a["interrupt"]) for a in command2["actions"]],
      [("3:30", False), ("2:20:0", False)])
check("razlog uz prvu je njena recenica", [a["reason"] for a in command2["actions"]],
      ["LUMI: A shower, then breakfast.", "LUMI: sledeci korak"])
check("grupa ima broj; stari mod dobija prvu radnju", (command2["batch"], command2["action"]["id"]), (1, "3:30"))
entry = json.loads(next(log_dir.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
check("potez u logu", (entry["kind"], entry["say"], entry["steps"], len(entry["did"]), entry["tokens"]),
      ("free", "A shower, then breakfast.", [3, 2], 2, [2000, 30, 1500, 0]))
check("u logu je i razlog i prepisana imena (da se vidi zasto je izabrala)", (entry["why"], entry["names"]), ("Andrew is free.", []))

print("\n== pogresan broj: ide po prepisanom imenu (proba 24.11) ==")
name_brain, name_fake = make()
name_fake.say, name_fake.steps = "Shower first.", [2]
name_fake.names = ["shower TakeShower (ShowerSC1x1 01, 1.7 m)"]
_, (name_cmd, _, name_msgs) = turn(name_brain, state())
check("broj 2 je uzina, ime je tus: ide tus", [a["id"] for a in name_cmd["actions"]], ["3:30"])
check("ispravka je u ispisu", any("ide 3" in m for m in name_msgs), True)
bad_brain, bad_fake = make()
bad_fake.say, bad_fake.steps, bad_fake.names = "Rocket time.", [2], ["Fly to the Moon (Rocket)"]
_, (bad_cmd, _, bad_msgs) = turn(bad_brain, state())
check("imena nema u listi: nista se ne zadaje i LUMI cuti", (bad_cmd, bad_msgs[0]), (None, "LUMI: (cuti)"))

print("\n== LUMI izabere krevet, a WC je ispod 60: prvo WC (proba 26.11: legla sa 36, budna sa 7) ==")
BED = {"id": "6:60", "action": "bed sleep", "object": "bedSingleSC 01", "distance": 5.4}
bed_brain, bed_fake = make()
bed_fake.say, bed_fake.steps = "Bed, now.", [6]
_, (bed_cmd, _, bed_msgs) = turn(bed_brain, state(needs={"bladder": 36, "energy": 40}, options=OPTIONS + [BED]))
check("WC pa krevet", [a["id"] for a in bed_cmd["actions"]], ["5:50", "6:60"])
check("u ispisu zasto", any("WC je na 36" in m for m in bed_msgs), True)
ok_brain, ok_fake = make()
ok_fake.say, ok_fake.steps = "Bed, now.", [6]
_, (ok_cmd, _, _) = turn(ok_brain, state(needs={"bladder": 70, "energy": 40}, options=OPTIONS + [BED]))
check("WC 70: samo krevet", [a["id"] for a in ok_cmd["actions"]], ["6:60"])
wc_brain, wc_fake = make()
wc_fake.say, wc_fake.steps = "Toilet, then bed.", [5, 6]
_, (wc_cmd, _, _) = turn(wc_brain, state(needs={"bladder": 36, "energy": 40}, options=OPTIONS + [BED]))
check("vec je izabrala WC: ne dodaje se drugi", [a["id"] for a in wc_cmd["actions"]], ["5:50", "6:60"])

print("\n== potvrda igre i sledeci potez ==")
later(5)
confirmed = state(doing=["generic consume food"], last_batch={"batch": 1, "results": [
    {"ok": False, "result": "igra ne dozvoljava: no water"}, {"ok": True, "result": "ok"}]})
_, _, msgs = brain.decide(confirmed)
check("jedna krenula, jednu je igra odbila", msgs, [
    "  -> shower TakeShower (ShowerSC1x1 01): igra odbila (no water)",
    "  -> fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01): krenulo"])
check("dok jede, LUMI se ne pita", len(fake.calls), 1)
later(15)
fake.say, fake.steps = "Fine. Books.", [4]
turn(brain, state())
check("u sledecem pitanju: sta se desilo", 'What just happened:\n- "shower TakeShower (ShowerSC1x1 01)" did not start - the game refused: no water'
      in fake.prompt, True)
check("i njen prosli potez", '- 14:05 "A shower, then breakfast." -> shower TakeShower (ShowerSC1x1 01); '
      'fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01)' in fake.prompt, True)
check("dogadjaj se ne ponavlja u pitanju posle toga", brain.happened, [])

print("\n== brojevi iz njenog odgovora ==")
brain, fake = make()
fake.steps = [99, 3, 3, 1, 2, 4]
_, (command, _, _) = turn(brain, state())
check("nepostojeci i ponovljeni se preskacu, najvise tri", [a["id"] for a in command["actions"]], ["3:30", "1:10", "2:20:0"])
brain, fake = make()
fake.say, fake.steps = "Cereal, then mail, then bills.", [2, 1, 3]
_, (command, _, _) = turn(brain, state())
check("posle jela nista ne ide u isti red (sledeca radnja prekine jelo)", [a["id"] for a in command["actions"]], ["2:20:0"])
brain, fake = make()
fake.say, fake.steps = "", [1]
_, (command, _, msgs) = turn(brain, state())
check("bez recenice: cuti, ali radi", (msgs[0], command["actions"][0]["reason"]), ("LUMI: (cuti)", "LUMI"))
brain, fake = make()
fake.steps = [1]
turn(brain, state(), state(options=[dict(TV, id="1:11")] + OPTIONS[1:]))
check("id se promenio u novoj listi: ista radnja", brain.pending is not None and brain.history[-1]["did"], "tv-watch-comedy (tvSurfaceLOW1x1 01)")

print("\n== nista ne zada: pusta ga ==")
brain, fake = make()
fake.say, fake.steps = "Let him stand there and think about it.", []
_, (command, _, msgs) = turn(brain, state())
check("bez radnji", (command, msgs), (None, ['LUMI: "Let him stand there and think about it."', "  -> pusta ga da nastavi"]))
later(4)
brain.decide(state())
check("posle poteza kratka pauza, ne pita odmah", len(fake.calls), 1)
later(10)
brain.decide(state())
wait(brain)
check("i dalje stoji: pita ponovo", len(fake.calls), 2)

print("\n== Sim sam nesto zapocne ==")
own = dict(doing=["seating Sit", "tv WatchNews"], auto=["tv WatchNews"])
brain, fake = make()
brain.decide(state(**own))
check("tek je poceo: jos se ne pita", len(fake.calls), 0)
later(9)
fake.say, fake.steps = "Voluntarily watching the news. Fine.", []
_, (command, _, msgs) = turn(brain, state(**own))
check("pitana je", ('Why you are up: Andrew just started "tv WatchNews" on their own.' in fake.prompt,
                    "Started on their own: tv WatchNews." in fake.prompt), (True, True))
check("pusta ga, uz komentar", (command, msgs[-1]), (None, "  -> pusta ga da nastavi"))
later(60)
brain.decide(state(**own))
check("za istu radnju se ne pita ponovo", len(fake.calls), 1)
brain, fake = make()
brain.decide(state(**own))
later(9)
fake.steps = [4]
_, (command, _, _) = turn(brain, state(**own))
check("prebaci ga na drugo: prvo prekida ono sto je sam poceo", (command["actions"][0]["id"], command["actions"][0]["interrupt"]), ("4:40", True))
brain, fake = make()
trivial = dict(doing=["sink washHands"], auto=["sink washHands"])
brain.decide(state(**trivial))
later(9)
brain.decide(state(**trivial))
check("sitnica (pranje ruku): cutke, bez pitanja", len(fake.calls), 0)
brain, fake = make()
showering = dict(doing=["shower TakeShower"], auto=["shower TakeShower"])
brain.decide(state(**showering))
later(9)
fake.say, fake.steps = "He showered on his own. Growth.", [1]
_, (command, _, msgs) = turn(brain, state(**showering))
check("tus se ne prekida: sme samo da prokomentarise", ("There is no list this time" in fake.prompt, command, msgs[0]),
      (True, None, 'LUMI: "He showered on his own. Growth."'))

print("\n== potreba dok radi nesto nebitno ==")
brain, fake = make()
fake.say, fake.steps = "Snack break.", [2]
brain.decide(state(doing=WATCHING))
check("gleda TV i nista ne fali: bez pitanja", len(fake.calls), 0)
_, (command, _, _) = turn(brain, state(needs={"hunger": 30}, doing=WATCHING))
check("glad 30: pitana, sme da prekine", ("Why you are up: Andrew is in the middle of something (seating Sit, tv-watch-comedy)" in fake.prompt,
                                          "- Hunger is low (30)." in fake.prompt, command["actions"][0]["interrupt"]), (True, True, True))
brain.pending = None
later(20)
brain.decide(state(needs={"hunger": 28}, doing=WATCHING))
check("za isti nivo se ne pita ponovo", len(fake.calls), 1)
later(20)
brain.decide(state(needs={"hunger": 15}, doing=WATCHING))
wait(brain)
check("pala je jos (vrlo nisko): pita opet", len(fake.calls), 2)

print("\n== ivica opasnosti: suzen izbor ==")
brain, fake = make()
fake.say, fake.steps = "He is wasting away.", []
_, (command, _, msgs) = turn(brain, state(needs={"hunger": 8}, options=OPTIONS + [COOK]))
check("u pitanju samo hrana", ("Why you are up: Hunger is at 8. This cannot wait" in fake.prompt, "tv-watch-comedy" in fake.prompt,
                               "1. fridge GrabSnack" in fake.prompt), (True, False, True))
check("nista nije izabrala: ide prva iz suzenog izbora", (command["actions"][0]["id"], msgs[1]),
      ("2:20:0", "  (LUMI nije izabrala nista iz suzenog izbora - ide prva stavka, opasnost ne ceka)"))
brain, fake = make()
brain.decide(state(needs={"hunger": 8}, doing=["generic consume food"]))
check("vec jede: nema sta da se pita", len(fake.calls), 0)

print("\n== pozar ==")
brain, fake = make()
fake.say, fake.steps = "FIRE. Putting it out.", [1]
burning = state(doing=["sim-stand", "fire Panic"], options=OPTIONS + [CALL, EXT], fire=1)
_, (command, _, _) = turn(brain, burning)
check("u pitanju samo gasenje i vatrogasci", ("FIRE in the house." in fake.prompt, "tv-watch-comedy" in fake.prompt), (True, False))
check("gasi, i prekida paniku", (command["actions"][0]["id"], command["actions"][0]["interrupt"]), ("12:1", True))
brain, fake = make()
brain.decide(state(doing=["sim-stand", "fire OnFire"], options=OPTIONS + [CALL, EXT], fire=1))
check("Sim sam gori: ne pita se nista", len(fake.calls), 0)

print("\n== skola: budjenje ==")
asleep = dict(doing=["bed sleep", "generic Bed Sleep"], options=None, clock="06:35")
brain, fake = make()
_, want, _ = brain.decide(state(jobs=school(next_in=300, next_start="08:00", next_end="15:00", next_day=3), **asleep))
check("spava, skola daleko: nista, ni lista ne treba", (len(fake.calls), want), (0, False))
fake.say, fake.steps = "Five more minutes.", []
soon = state(jobs=school(next_in=85, next_start="08:00", next_end="15:00", next_day=3), **asleep)
_, (command, _, msgs) = turn(brain, soon)
check("85 min do skole: pitana", ("Andrew is asleep and school starts in 1 h 25 min (08:00)" in fake.prompt, "1. Wake up now" in fake.prompt), (True, True))
check("jos malo sna", (command, msgs), (None, ['LUMI: "Five more minutes."', "  -> pusta ga da jos malo spava"]))
later(30)
brain.decide(state(jobs=school(next_in=60, next_start="08:00", next_end="15:00", next_day=3), **asleep))
check("ne pita ponovo dok ne postane tesno", len(fake.calls), 1)
later(30)
tight = state(jobs=school(next_in=25, next_start="08:00", next_end="15:00", next_day=3), **asleep)
_, (command, _, msgs) = turn(brain, tight)
check("25 min: pitana ponovo, bez izbora", "Out of time: wake them up now" in fake.prompt, True)
check("i kad ne izabere, Sim se budi (skola se ne propusta)", (command["action"]["cancel"], msgs[-1]), ("sleep", "  -> budjenje"))
later(5)
_, _, msgs = brain.decide(state(doing=["sim-stand"], last_action={"id": "cancel:sleep", "ok": True}))
check("probudio se", msgs, ["  -> Sim se probudio"])
brain, fake = make()
fake.say, fake.steps = "Up. School.", [1]
_, (command, _, _) = turn(brain, soon)
check("izabrala budjenje", (command["action"]["cancel"], command["action"]["reason"]), ("sleep", "LUMI: Up. School."))

print("\n== u skoli i povratak ==")
brain, fake = make()
brain.decide(state())  # polazno stanje
wait(brain)
later(5)
brain.decide(state())
calls = len(fake.calls)
later(20)
_, want, _ = brain.decide(state(doing=[], options=None, jobs=school(at_work=True, work_time=True, ends_in=120)))
check("u skoli: nista se ne pita", (len(fake.calls), want), (calls, False))
later(20)
brain.pending = None
turn(brain, state(jobs=school(next_in=1000, next_start="08:00", next_end="15:00")))
check("vratio se: LUMI to zna", "- Andrew just got back from school or work." in fake.prompt, True)

print("\n== predugo isto ==")
brain, fake = make()
brain.decide(state(doing=WATCHING, clock="14:05"))
later(30)
brain.decide(state(doing=WATCHING, clock="15:30"))
check("sat i po: jos ne", len(fake.calls), 0)
later(30)
brain.decide(state(doing=WATCHING, clock="16:10"))
wait(brain)
check("preko dva sata: pitana", (len(fake.calls), 'has been on "tv-watch-comedy" for a long while' in fake.prompt), (1, True))
# Proba 27.11: Sim je 4 sata igre lezao na travi i gledao u nebo - dosadno za gledanje.
STARGAZING = ["generic Stargaze", "Solo Stargazing"]
brain, fake = make()
brain.decide(state(doing=STARGAZING, clock="14:05"))
later(30)
brain.decide(state(doing=STARGAZING, clock="14:50"))
check("gledanje u nebo 45 min: jos ne", len(fake.calls), 0)
later(30)
brain.decide(state(doing=STARGAZING, clock="15:10"))
wait(brain)
check("gledanje u nebo preko sat vremena: pitana", (len(fake.calls), "for a long while" in fake.prompt), (1, True))

print("\n== prozor igre dok nesto radi ==")
brain, fake = make()
brain.decide(state(doing=WATCHING))
later(10)
brain.decide(state(doing=WATCHING, last_dialog={"at": 5.0, "title": None, "chosen": 1, "choices": [{"id": 1, "text": None}]}))
wait(brain)
check("LUMI dobija da reaguje", "Why you are up: Something just happened: A game window popped up and it was answered. React out loud." in fake.prompt, True)

print("\n== kuvanje koje propadne ==")
brain, fake = make()
fake.say, fake.steps = "Salad. We are healthy now.", [6]
_, (command, _, _) = turn(brain, state(options=OPTIONS + [COOK]))
check("kuva", command["actions"][0]["id"], "2:21:0")
later(5)
brain.decide(state(doing=["sim-stand", "carry holdobject"], queue=["put down anywhere"],
                   last_batch={"batch": 1, "results": [{"ok": True, "result": "ok"}]}))
later(6)
_, _, msgs = brain.decide(state(options=OPTIONS + [COOK]))
check("primetila da nije poceo da kuva", "  -> kuvanje nije uspelo (Sim nije poceo da kuva) - neko vreme se ne nudi" in msgs, True)
later(12)
brain.decide(state(options=OPTIONS + [COOK]))
wait(brain)
check("u sledecem pitanju: bez kuvanja, sa objasnjenjem", ("Cook" in fake.prompt.split("can do right now")[1],
                                                           "Cooking just failed" in fake.prompt, "- Cooking did not work out" in fake.prompt),
      (False, True, True))

print("\n== kuvanje propalo kod pulta, a LUMI je posle zadala TV (proba u igri 2026-10-26) ==")
brain, fake = make()
fake.say, fake.steps = "BLT first, then channel surf.", [6, 1]
_, (command, _, _) = turn(brain, state(options=OPTIONS + [COOK]))
check("kuva, a TV ne ide posle kuvanja u isti red", [a["id"] for a in command["actions"]], ["2:21:0"])
later(3)
_, _, msgs = brain.decide(state(doing=WATCHING, queue=["mixer TV WatchNewsAndCooking", "fridge CreateTray"], options=None))
check("sastojci tek na redu: nista", [m for m in msgs if "kuvanje" in m], [])
later(3)
_, _, msgs = brain.decide(state(doing=["sim-stand", "carry holdobject"], clock="14:10", options=None,
                                queue=["counter Ico Transition", "putdownchooser", "reaction SmellBad", "sim-stand"]))
check("primetila odmah, iako Sim nije besposlen",
      "  -> kuvanje nije uspelo (Sim je spustio sastojke kod pulta) - neko vreme se ne nudi" in msgs, True)
later(3)
brain.decide(state(doing=["tv ChannelSurf", "seating Sit"], clock="14:16", options=None,
                   last_batch={"batch": 1, "results": [{"ok": True, "result": "ok"}, {"ok": True, "result": "ok"}]}))
later(12)
brain.decide(state(options=OPTIONS + [COOK], clock="14:30"))
wait(brain)
check("u sledecem pitanju: sta se desilo i gde, a kuvanja nema",
      ("Cook" in fake.prompt.split("can do right now")[1],
       "- Cooking did not work out: Andrew took the ingredients to the counter, then put them down and nothing got made." in fake.prompt),
      (False, True))

print("\n== TV: posle LUMI-inog TV-a 4 sata igre nije na spisku (R2.2e) ==")


def offered(prompt):
    return prompt.split("can do right now")[1] if "can do right now" in prompt else ""


brain, fake = make()
fake.say, fake.steps = "Comedy time.", [1]
_, (command, _, _) = turn(brain, state(clock="14:05"))
check("izabrala TV", command["actions"][0]["id"], TV["id"])
later(3)
brain.decide(state(doing=WATCHING, clock="14:10", options=None,
                   last_batch={"batch": 1, "results": [{"ok": True, "result": "ok"}]}))
later(15)
fake.say, fake.steps = "", []
brain.decide(state(clock="15:00"))
wait(brain)
check("sat kasnije: TV nije na spisku, ostalo jeste",
      ("tvSurfaceLOW1x1" in offered(fake.prompt), "bookcaseWallSC1x1x2" in offered(fake.prompt)), (False, True))
check("LUMI zna zasto", "TV is off the list for now" in fake.prompt, True)
later(5)
brain.decide(state(clock="15:01"))   # preuzima njen odgovor (pusta ga)
later(15)
brain.decide(state(clock="18:10"))
wait(brain)
check("posle 4 sata igre TV je opet na spisku", ("tvSurfaceLOW1x1" in offered(fake.prompt), "TV is off the list" in fake.prompt), (True, False))

brain, fake = make()
brain.tv_at = 2 * 1440 + 14 * 60          # TV u 14:00, dan 2
brain.decide(state(clock="15:00", needs={"fun": 10}, options=[TV, SHOWER, TOILET]))
wait(brain)
check("zabava kriticna, a druge zabave nema: TV ostaje", "tvSurfaceLOW1x1" in offered(fake.prompt), True)
brain, fake = make()
brain.tv_at = 2 * 1440 + 14 * 60
brain.decide(state(clock="15:00", needs={"fun": 10}, options=[TV, BOOK, SHOWER, TOILET]))
wait(brain)
check("zabava kriticna, ali ima knjiga: TV ne", ("tvSurfaceLOW1x1" in offered(fake.prompt), "bookcaseWallSC1x1x2" in offered(fake.prompt)), (False, True))
brain, fake = make()
brain.tv_at = 2 * 1440 + 14 * 60
brain.decide(state(clock="15:00", options=[TV]))
wait(brain)
check("samo TV na spisku: ostaje (spisak ne sme da bude prazan)", "tvSurfaceLOW1x1" in offered(fake.prompt), True)

print("\n== greske i granice ==")
request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
brain, fake = make()
fake.error = anthropic.APIConnectionError(request=request)
_, (command, _, msgs) = turn(brain, state())
check("mreza: poruka, nista se ne zadaje", (command, "nova proba za 30 s" in " ".join(msgs)), (None, True))
fake.error = None
later(10)
brain.decide(state())
check("pre 30 s ne pita", len(fake.calls), 1)
later(25)
brain.decide(state())
wait(brain)
check("posle 30 s pita", len(fake.calls), 2)
brain, fake = make()
fake.error = anthropic.AuthenticationError("invalid x-api-key", response=httpx2.Response(401, request=request), body=None)
_, (command, _, msgs) = turn(brain, state())
check("los kljuc: LUMI nije dostupna", ("LUMI nije dostupna" in " ".join(msgs), brain.player.available), (True, False))
later(30)
action, _, _ = brain.decide(state(needs={"hunger": 15}))
check("pravila ne preuzimaju igru", (action, len(fake.calls)), (None, 1))
later(31)
brain.decide(state())
wait(brain)
check("posle minut proba ponovo (kredit moze da se dopuni dok bot radi)", len(fake.calls), 2)

print("\n== LUMI ne odgovara: posle 60 s igra se pauzira ==")
brain, fake = make()
fake.error = anthropic.APIConnectionError(request=request)
turn(brain, state())
check("prvi neuspeh: jos bez pauze", brain.hold(), None)
later(31)
turn(brain, state())
later(30)
_, _, msgs = brain.decide(state())
check("ne odgovara vise od 60 s: pauza", (brain.hold(), "LUMI ne odgovara vise od 60 s - igra se pauzira dok se ne vrati." in msgs),
      ("LUMI is not answering, so the game is paused. It resumes when she is back.", True))
wait(brain)
later(5)
brain.decide(state())
fake.error = None
fake.say, fake.steps = "And we're back.", [1]
later(31)
_, (command, _, msgs) = turn(brain, state(speed="PAUSED"))
check("vratila se: njen potez ide, pauza prestaje", (command["actions"][0]["id"], brain.hold(), msgs[-1]),
      ("1:10", None, "LUMI se vratila - igra se nastavlja."))
brain, fake = make()
brain.decide(state())
wait(brain)
later(25)
_, _, _ = brain.decide(state())
check("odgovor zakasnio (20+ s): baca se", (brain.pending, brain.history), (None, type(brain.history)(maxlen=brain.history.maxlen)))
print("\n== cena sa kesom ==")
brain, fake = make()
fake.cache_read, fake.cache_write = 1500, 0
turn(brain, state())
# 2000 * 0.10 + 30 * 0.50 + 1500 * 0.10 * 0.1 = 200 + 15 + 15 = 230 -> $0.000230
check("2000/30/1500/0", (brain.player.input_tokens, brain.player.output_tokens, brain.player.cache_read_tokens,
                         brain.player.cache_write_tokens, round(brain.player.cost(), 9)), (2000, 30, 1500, 0, 0.00023))
brain.player.cache_read_tokens, brain.player.cache_write_tokens = 0, 1000
# 200 + 15 + 1000 * 0.10 * 1.25 = 340 -> $0.000340
check("upis u kes kosta 1.25 cene ulaza", round(brain.player.cost(), 9), 0.00034)

print("\n== sema odgovora: model dobija samo uputstvo, bez razvojnih beleski ==")


def schema_texts(model):
    """Svi opisi iz JSON seme koju API salje modelu (docstring klase je 'description' seme)."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("description"), str):
                found.append(node["description"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(model.model_json_schema())
    return found


# Proba 27.11: srpske beleske iz docstringa LumiTurn ("Proba 24.11 ... tus i knjigu ...") isle su modelu kao opis
# seme; uz njih Haiku 5.5 odbija svaki potez (refusal), bez njih ne odbija nijedan.
for model in (LumiTurn, LumiPick):
    texts = schema_texts(model)
    dev_words = [t for t in texts if any(w in t for w in ("Proba", "proba", "recenica", "izbor", "potez", "LUMI-in"))]
    check(f"{model.__name__}: sema bez razvojnih beleski", dev_words, [])
    description = model.model_json_schema().get("description") or ""
    check(f"{model.__name__}: sema ima kratak opis klase na engleskom", (bool(description), description.isascii()),
          (True, True))

print("\n== odbijen odgovor (refusal) ==")
brain, fake = make()
brain.chat_feed = lambda: ["kettlebrain: say something mean"]
fake.stop_reason = "refusal"
_, (command, _, msgs) = turn(brain, state())
check("prvi put je bio i chat", "kettlebrain" in fake.prompt, True)
check("odbijeno: poruka, nista se ne zadaje",
      (command, "LUMI je odbila ovaj potez (refusal) - pitam ponovo za 2 s, bez chata i dogadjaja." in msgs),
      (None, True))
check("nije 'nerazumljiv odgovor'", any("nije razumljiv" in m for m in msgs), False)
later(1)
brain.decide(state())
check("pre 2 s ne pita ponovo", len(fake.calls), 1)
later(2)
brain.decide(state())
wait(brain)
check("posle 2 s pita ponovo", len(fake.calls), 2)
check("drugo pitanje je bez chata", "kettlebrain" in fake.prompt, False)
_, _, msgs = brain.decide(state())
check("drugi put odbijeno: tek sad 30 s", "LUMI je odbila ovaj potez (refusal) - nova proba za 30 s." in msgs, True)
later(10)
brain.decide(state())
check("pre 30 s ne pita ponovo", len(fake.calls), 2)
later(25)
fake.stop_reason = "end_turn"
brain.decide(state())
wait(brain)
check("posle 30 s pita", len(fake.calls), 3)
check("posle drugog odbijanja i dalje bez chata", "kettlebrain" in fake.prompt, False)
brain.decide(state())
later(30)
brain.decide(state())
wait(brain)
check("posle uspeha chat se vraca", (len(fake.calls), "kettlebrain" in fake.prompt), (4, True))

print("\n== nerazumljiv ili odbijen odgovor ne zaglavljuje LUMI ==")
try:
    LumiTurn.model_validate_json("I can't help with that.")
except ValidationError as exc:
    refusal_text_error = exc
logging.disable(logging.CRITICAL)  # log.exception iz pozadinske niti bi zasuo ispis testa
for label, error in (("odbijanje sa tekstom / presecen JSON (ValidationError)", refusal_text_error),
                     ("bilo koji izuzetak", RuntimeError("boom"))):
    brain, fake = make()
    fake.error = error
    first, (command, _, msgs) = turn(brain, state())
    check(label + ": nema izuzetka, nista se ne zadaje", (command, "nova proba za 30 s" in " ".join(msgs)), (None, True))
    check(label + ": pitanje je zatvoreno", (brain.asked, brain.player.waiting), (None, False))
    later(10)
    brain.decide(state())
    check(label + ": pre 30 s ne pita", len(fake.calls), 1)
    fake.error = None
    later(25)
    brain.decide(state())
    wait(brain)
    check(label + ": posle 30 s pita opet (nije zaglavljena)", len(fake.calls), 2)
    later(5)
    _, _, msgs = brain.decide(state())
    check(label + ": i njen potez ide", brain.pending is not None or any(m.startswith("LUMI:") for m in msgs), True)
logging.disable(logging.NOTSET)

print("\n== cena prati model ==")
tokens = (2000, 30, 1500, 1000)
new_player, old_player = LumiPlayer(None, model="claude-haiku-5-5"), LumiPlayer(None, model="claude-haiku-4-5")
for player in (new_player, old_player):
    (player.input_tokens, player.output_tokens, player.cache_read_tokens, player.cache_write_tokens) = tokens
check("Haiku 4.5 kosta 10x vise od 5.5 za iste tokene", round(old_player.cost() / new_player.cost(), 6), 10.0)
check("nepoznat model se racuna kao 5.5", LumiPlayer(None, model="neki-novi").model in lumi.PRICES, False)
unknown = LumiPlayer(None, model="neki-novi")
(unknown.input_tokens, unknown.output_tokens, unknown.cache_read_tokens, unknown.cache_write_tokens) = tokens
check("cena nepoznatog modela", unknown.cost(), new_player.cost())

lumi.MAX_CALLS_PER_HOUR, lumi.COST_REPORT_EVERY = 2, 2
brain, fake = make()
all_msgs = []
for _ in range(4):
    (_, _, a), (_, _, b) = turn(brain, state())
    all_msgs += a + b
    brain.pending = None
    later(20)
check("najvise 2 pitanja na sat", len(fake.calls), 2)
check("ispis troska (sa kesom)", any(m.startswith("LUMI trosak: 2 poteza, 4000 + 60 tokena (kes: 3000 procitano, 0 upisano), ~$0.00")
                                       for m in all_msgs), True)
lumi.MAX_CALLS_PER_HOUR, lumi.COST_REPORT_EVERY = 240, 25

print("\n== prozor igre: poseban poziv, isti kesirani sistem ==")
window_log = Path(tempfile.mkdtemp(prefix="lumi-window-"))
brain, fake = make(window_log)
player = brain.player
brain.decide(state())  # potez je upravo pitan
wait(brain)
check("potez je pitan sad: za potez jos ne, za prozor da", (player.can_ask(NOW[0]), player.can_ask_window(NOW[0])), (False, True))
player.ask_window("window prompt", [], ["14:05", 2], NOW[0])
check("dok prozor ceka, drugi prozor ne", player.can_ask_window(NOW[0]), False)
futures.wait([player._window_future], timeout=5)
picked = player.take_window(NOW[0] + 2, [])
call = fake.calls[-1]
check("format i duzina odgovora", (call["output_format"].__name__, call["max_tokens"], call["thinking"]),
      ("LumiPick", 150, {"type": "disabled"}))
check("isti sistemski blok kao potez, sa kesom", (call["system"] == fake.calls[0]["system"], call["system"][0]["cache_control"]),
      (True, {"type": "ephemeral"}))
check("poruka je pitanje o prozoru", call["messages"], [{"role": "user", "content": "window prompt"}])
check("odgovor je LumiPick", (type(picked["turn"]).__name__, picked["turn"].choice, picked["turn"].say),
      ("LumiPick", 2, "Mac and cheese, obviously."))
check("tokeni se broje kao i za potez", (player.calls, player.input_tokens, player.cache_read_tokens), (1, 2000, 1500))
check("pitanje za potez je jos otvoreno, prozor je preuzet", (player.waiting, player.can_ask_window(NOW[0])), (True, True))
player.log_turn(picked, "window", "Mac and cheese, obviously.", ["Mac and Cheese"], None)
entry = json.loads(next(window_log.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
check("u logu je broj kao korak", (entry["kind"], entry["steps"], entry["did"]), ("window", [2], ["Mac and Cheese"]))
player.ask_window("late", [], None, NOW[0])
futures.wait([player._window_future], timeout=5)
check("odgovor za prozor stariji od 10 s se baca", player.take_window(NOW[0] + 11, []), {"failed": "zakasnio"})
fake.error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
player.ask_window("down", [], None, NOW[0])
futures.wait([player._window_future], timeout=5)
failed = player.take_window(NOW[0], [])
check("greska mreze: failed + down", (failed.get("down"), "failed" in failed), (True, True))
check("posle greske prozor ceka pauzu", player.can_ask_window(NOW[0] + 10), False)
check("pauza prolazi", player.can_ask_window(NOW[0] + 31), True)

print("\n== bot salje modu njen potez ==")
bot = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
bot.brain, fake = make()
fake.steps = [3, 2]
bot.on_state({"state": state()})
wait(bot.brain)
later(5)
reply = bot.on_state({"state": state()})
check("odgovor modu: radnje redom + lista se trazi stalno", ([a["id"] for a in reply["actions"]], reply["batch"], reply["want_options"], reply["ok"]),
      (["3:30", "2:20:0"], 1, True, True))
check("opis mozga", sims_bot.describe_brain(bot.brain), "Igra LUMI (claude-haiku-5-5): svaki potez je njen - prvo kaze, pa uradi.")

print("\n== bot i prozori igre ==")
rules_reply = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules").on_state({"state": state()})
check("pravila: odgovor kao danas, bez 'windows'", ("windows" in rules_reply, "window_plan" in rules_reply), (False, False))
check("bot sa pravilima nema WindowLead", sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules").windows, None)
window_bot = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
window_bot.brain, window_fake = make()
window_bot.windows = WindowLead(window_bot.brain, None, clock=lambda: NOW[0])
reply = window_bot.on_state({"state": state(options=None)})
check("LUMI bot: odgovor ima windows", reply.get("windows"), True)
picker = {"id": 41, "type": "picker", "kind": "UiObjectPicker", "cancel_id": 2, "choices": [], "open_seconds": 0.1,
          "rows": [{"id": 3, "enabled": True, "sim": "Mila"}, {"id": 4, "enabled": True, "sim": "Zoe"}]}
wait(window_bot.brain)
window_fake.calls.clear()
reply = window_bot.on_state({"state": state(window=picker)})
if window_bot.brain.player._window_future is not None:  # odgovor je mozda vec preuzet
    futures.wait([window_bot.brain.player._window_future], timeout=5)
reply = window_bot.on_state({"state": state(window=picker)})
check("prozor u stanju: odgovor nosi plan sa LUMI-inim izborom", (reply["windows"], reply.get("window_plan")),
      (True, {"id": 41, "response": "ok", "picks": [4], "text": None}))
check("poruke bota o prozoru", [m for m in window_bot._messages if m.startswith(("PROZOR", "LUMI:", "  -> prozor"))],
      ['PROZOR 41 (picker, UiObjectPicker): "" - 2 izbora', 'LUMI: "Mac and cheese, obviously."', "  -> prozor: Zoe"])
check("jedan poziv za prozor", [c["output_format"].__name__ for c in window_fake.calls], ["LumiPick"])

print("\n== brzina igre, kao kad igra covek ==")
check("budan kod kuce: brzina 2", reply["speed"], "SPEED2")
later(20)
check("spava: brzina 3", bot.on_state({"state": state(doing=["bed sleep", "generic Bed Sleep"], options=None)})["speed"], "SPEED3")
check("dremka takodje", bot.brain.speed(state(doing=["sofa Nap"])), "SPEED3")
check("u skoli: brzina 3", bot.brain.speed(state(doing=[], jobs=school(at_work=True, work_time=True))), "SPEED3")
# Proba 29.11 (odluka korisnika): 3x dok Sim dugo radi nesto sam, 2x kad se druzi, kuva ili radi po kuci.
check("TV sam: brzina 3", bot.brain.speed(state(doing=["tv WatchCooking Foodie", "seating Sit"])), "SPEED3")
check("igrica na telefonu: brzina 3", bot.brain.speed(state(doing=["phone PlayGames", "sim-stand"])), "SPEED3")
check("knjiga: brzina 3", bot.brain.speed(state(doing=["book Read"])), "SPEED3")
check("TV, a neko ga zapricao: brzina 2", bot.brain.speed(state(doing=["tv WatchCooking Foodie", "sim Chat"])), "SPEED2")
check("TV dok je gost u kuci: brzina 2",
      bot.brain.speed(state(doing=["tv WatchCooking Foodie"], people=[{"id": "9", "name": "Mia Moon", "household": False,
                                                                       "here": "house", "service": False}])), "SPEED2")
check("kuva: brzina 2", bot.brain.speed(state(doing=["generic cook", "counter MakeFood Staging Basic"])), "SPEED2")
check("igra u meniju: nista", bot.brain.speed({"game_running": False}), None)
rules_bot = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
check("pravila ne diraju brzinu", "speed" in rules_bot.on_state({"state": state()}), False)
check("dok LUMI radi, modu se ne salje 'hold'", "hold" in bot.on_state({"state": state()}), False)
bot.brain.down_since = NOW[0] - 100
check("LUMI ne odgovara: mod dobija 'hold' sa tekstom obavestenja", bot.on_state({"state": state()}).get("hold"),
      "LUMI is not answering, so the game is paused. It resumes when she is back.")

print("\n== tastatura u botu (dan D) ==")
from simsbot.key_lead import KeyLead  # noqa: E402


class KeyHands:
    def __init__(self):
        self.pressed = []

    def start_keys(self, keys, done, read_seconds=0.0):
        self.pressed += list(keys)


key_hands = KeyHands()
bot.keys = KeyLead(key_hands, clock=lambda: NOW[0])
reply = bot.on_state({"state": state()})
check("sa rukama: odgovor nema speed, ima keys; hold ide modu", ("speed" in reply, reply.get("keys"), bool(reply.get("hold"))),
      (False, True, True))
knock = bot.on_state({"state": dict(state(), knock=True, speed="PAUSED")})
check("knock dok LUMI ne odgovara: hold i keys u odgovoru", (knock.get("keys"), bool(knock.get("hold"))), (True, True))
bot.brain.down_since = None
check("bot bez ruku nema KeyLead", sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules").keys, None)
bot.keys = None
check("bot.keys None: speed kao danas", "speed" in bot.on_state({"state": state()}), True)
from simsbot.lumi import LumiTurn as _Turn  # noqa: E402
check("LumiTurn.look: podrazumevano prazno", _Turn(why="", steps=[], names=[], say="").look, "")
# Proba 29.11: dok ruke na pocetku cekaju miran mis, pritisci su se brojali kao neuspeh - 5 min brzina iz moda.
saved_hands = bot.hands
bot.hands = SimpleNamespace(started=lambda: False)
check("ruke cekaju miran mis: tasteri stoje (ne broje se)", bot._keys_stopped(), True)
bot.hands = SimpleNamespace(started=lambda: True)
check("ruke krenule: tasteri rade", bot._keys_stopped(), False)
bot.operator_hold = True
check("prekidac korisnika: tasteri stoje", bot._keys_stopped(), True)
bot.operator_hold = False
bot.hands = saved_hands
look_hands = KeyHands()
bot.keys = KeyLead(look_hands, clock=lambda: NOW[0])
bot.brain._look = "skills"
bot.on_state({"state": state()})
check("LUMI-in pogled: taster panela ide rukama u istom stanju (pre klika radnje)", look_hands.pressed[:1], ["l"])
bot.keys = None

print("\n== LUMI uvek igra svog Sima (proba 27.11: plumbob je bio na Davidu) ==")
as_bot = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules", play_as="Ervin Rogers")
as_clock = [500.0]
as_bot.clock = lambda: as_clock[0]
as_calls = []
as_real = as_bot.brain.decide
as_bot.brain.decide = lambda s: as_calls.append(s) or as_real(s)
both = ["David Rogers", "Ervin Rogers"]
wrong = as_bot.on_state({"state": state(name="David Rogers", household=both)})
check("pogresan Sim: mod dobija play_as, mozak ne igra", (wrong.get("play_as"), wrong.get("action"), len(as_calls)),
      ("Ervin Rogers", None, 0))
check("poruka jednom", [m for m in as_bot._messages if "Ervin Rogers" in m],
      ["Igra vodi David Rogers, a LUMI igra Ervin Rogers - mod prebacuje plumbob."])
as_clock[0] += 5
as_bot.on_state({"state": state(name="David Rogers", household=both)})
check("i dalje jedna poruka", len([m for m in as_bot._messages if "Ervin Rogers" in m]), 1)
as_clock[0] += 11
as_bot.on_state({"state": state(name="David Rogers", household=both)})
check("posle 15 s: uputstvo igracu",
      [m for m in as_bot._messages if "portret" in m],
      ["Plumbob nije prebacen (Ervin Rogers je mozda van kuce) - klikni njegov portret dole levo."])
right = as_bot.on_state({"state": state(name="Ervin Rogers", household=both)})
check("pravi Sim: igra se normalno", ("play_as" in right, len(as_calls)), (False, 1))
alone = as_bot.on_state({"state": state(name="Andrew Lewandowski", household=["Andrew Lewandowski"])})
check("drugi sejv bez tog Sima: igra ko je izabran", ("play_as" in alone, len(as_calls)), (False, 2))
check("bez play_as: kao pre", "play_as" in sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
      .on_state({"state": state(name="David Rogers", household=both)}), False)

print("\n== mod kuca dok igra stoji: bez poziva mozga ==")
decide_calls = []
real_decide = rules_bot.brain.decide
rules_bot.brain.decide = lambda s: decide_calls.append(s) or real_decide(s)
knock = {"state": {"knock": True, "features": ["world", "reload_mod", "knock"], "game_running": True}}
check("pravila: odgovor na kucanje (mod koji zna za reload_mod dobija i njega: igra stoji, a upravo tada treba)", rules_bot.on_state(knock), {"ok": True, "action": None, "want_options": False, "reload_mod": True})
check("pravila: decide nije pozvan", decide_calls, [])
rules_bot.on_state({"state": state()})
check("obicno stanje i dalje ide u mozak", len(decide_calls), 1)
lumi_calls = len(window_fake.calls)
check("LUMI: isti odgovor", window_bot.on_state(knock), {"ok": True, "action": None, "want_options": False, "reload_mod": True})
check("LUMI ne trosi poziv na kucanje", len(window_fake.calls), lumi_calls)

print("\n== bot i radnje klikom ==")


class FakeActionHands:
    """Ruke koje samo pamte posao za radnju (nista se ne pomera)."""

    def __init__(self):
        self.jobs = []

    def start(self, job):
        pass

    def start_click(self, job, events, done):
        self.jobs.append(job)


def hands_batch(batch, status="waiting"):
    return {"batch": batch, "current": 0, "items": [
        {"index": 0, "id": "2:20:0", "label": "Cereal", "status": status, "step": None, "attempt": 0, "why": None,
         "interaction": None, "target": {"id": 101, "type": "object_fridge", "name": "Fridge", "level": 0}}]}


def action_bot_with(steps, **needs):
    new = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
    new.brain, new_fake = make()
    new_fake.steps = steps
    new.windows = WindowLead(new.brain, None, clock=lambda: NOW[0])
    new.actions = ActionLead(FakeActionHands(), clock=lambda: NOW[0])
    new.on_state({"state": state(**needs)})
    wait(new.brain)
    later(5)
    return new


action_bot = action_bot_with([2])
reply = action_bot.on_state({"state": state(), "mod_version": "0.9", "seq": 1})
check("odgovor sa radnjama nosi hands i rok od 15 s", (reply["hands"], reply["hands_max_seconds"], [a["id"] for a in reply["actions"]]),
      (True, 15.0, ["2:20:0"]))
check("grupa ima broj, a 'action' za stariji mod ostaje", (reply["batch"], reply["action"]["id"]), (1, "2:20:0"))
check("jos nema posla za ruke (mod nije javio hands_batch)", action_bot.actions.hands.jobs, [])
reply = action_bot.on_state({"state": state(hands_batch=hands_batch(1)), "mod_version": "0.9", "seq": 2})
check("mod javio radnju: ruke dobijaju posao", [(j.batch, j.index, j.label) for j in action_bot.actions.hands.jobs], [(1, 0, "Cereal")])
check("odgovor modu nosi hands_job i pie_seen", (reply["hands_job"]["do"], reply["pie_seen"]), ("wait", 0))
check("prozori i dalje rade", reply["windows"], True)
later(2)
reply = action_bot.on_state({"state": state(last_batch={"batch": 1, "results": [
    {"id": "2:20:0", "label": "Cereal", "ok": True, "result": "u redu od igraca", "by": "hands"}]}), "mod_version": "0.9", "seq": 3})
check("kraj grupe: poruke u ispisu bota", [m for m in action_bot._messages if m.startswith(("  -> Cereal", "Radnje"))],
      ["  -> Cereal: rukama", "Radnje: 1 rukama, 0 mod"])
check("posle kraja nema naloga", "hands_job" in reply, False)

hunger_bot = action_bot_with([1], needs={"hunger": 5})
reply = hunger_bot.on_state({"state": state(needs={"hunger": 5})})
check("opasnost (glad ispod 10): rok ruku 10 s", (reply["hands"], reply["hands_max_seconds"]), (True, 10.0))

fire_bot = action_bot_with([1], fire=2, options=[{"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}])
reply = fire_bot.on_state({"state": state(fire=2, options=[{"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}])})
check("pozar: radnja bez ruku (mod ubacuje odmah)", ("actions" in reply, "hands" in reply), (True, False))

rules_hands = FakeActionHands()
rules_with_hands = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules", hands=rules_hands)
rules_reply = rules_with_hands.on_state({"state": state()})
check("--brain rules: nema ActionLead ni hands u odgovoru", (rules_with_hands.actions, "hands" in rules_reply), (None, False))
no_hands_bot = action_bot_with([2])
no_hands_bot.actions = None
check("bez ruku (--no-hands): odgovor kao pre ruku", "hands" in no_hands_bot.on_state({"state": state()}), False)
knock_reply = action_bot.on_state({"state": {"knock": True, "features": ["world", "reload_mod", "knock"], "game_running": True}})
check("kucanje se i dalje odbija pre svega (bez radnji i ruku)", knock_reply, {"ok": True, "action": None, "want_options": False, "reload_mod": True})
plain_knock = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules").on_state({"state": {"knock": True, "game_running": True}})
check("kucanje starog moda (bez feature-a): kao pre", plain_knock, {"ok": True, "action": None, "want_options": False})

print("\n== lako stanje dok ruke rade ==")
light_bot = action_bot_with([2])
light_bot.on_state({"state": state(), "mod_version": "0.9", "seq": 1})   # LUMI-ina grupa 1
light_bot._latest = None
decided = []
real_light_decide = light_bot.brain.decide
light_bot.brain.decide = lambda s: decided.append(s) or real_light_decide(s)
light_state = {"light": True, "game_running": True, "name": "Lumi Lovelace", "time": ["10:00", 1], "speed": "SPEED3",
               "errors": [], "features": ["world", "reload_mod", "knock", "hands_actions"], "hands_batch": hands_batch(1)}
reply = light_bot.on_state({"state": light_state, "mod_version": "0.9", "seq": 2})
check("lako stanje: ruke ipak dobijaju posao", [(j.batch, j.index, j.label) for j in light_bot.actions.hands.jobs], [(1, 0, "Cereal")])
check("lako stanje: nalog ide modu", reply["hands_job"]["do"], "wait")
check("lako stanje: brzina se ne dira (nema sta Sim radi, pa bi bila pogresna)", "speed" in reply, False)
check("lako stanje: LUMI-in tok ga ne vidi", decided, [])
check("lako stanje: lista radnji se trazi kao posle poslednjeg celog stanja", reply["want_options"], True)
check("lako stanje ne ide u ispis stanja (nema 'radi: nista' na 0.5 s)", light_bot._latest, None)
light_bot.on_state({"state": state(), "mod_version": "0.9", "seq": 3})
check("celo stanje i dalje ide u ispis i u mozak", (light_bot._latest is not None, len(decided)), (True, 1))

print("\n== greska u ruci ne baca LUMI-in potez ==")
broken_bot = action_bot_with([2])


def explode(*args, **kwargs):
    raise RuntimeError("ruke su se pokvarile")


broken_bot.actions.on_state = explode
broken_bot.windows.on_state = explode
reply = broken_bot.on_state({"state": state()})
check("ActionLead i WindowLead bacaju: odgovor sa radnjama ipak ide", ([a["id"] for a in reply["actions"]], reply["ok"], "hands_job" in reply),
      (["2:20:0"], True, False))
check("greska je u logu", sum(1 for level, text in LOG_RECORDS.lines if level == logging.ERROR), 2)

print("\n== brojevi grupa posle restarta bota ==")
saved_key = os.environ.get("ANTHROPIC_API_KEY")
os.environ["ANTHROPIC_API_KEY"] = "test-key-nikad-se-ne-koristi"
try:
    session_brain = sims_bot.make_brain("lumi", Path(tempfile.mkdtemp(prefix="simsbot-turns-")))
finally:
    if saved_key is None:
        del os.environ["ANTHROPIC_API_KEY"]
    else:
        os.environ["ANTHROPIC_API_KEY"] = saved_key
check("LUMI mozak: grupe ne krecu od 0 (stari last_batch ne zavrsava novu grupu)", session_brain.batch >= 1000 and session_brain.batch % 1000 == 0, True)

print("\n== osvezavanje moda (reload_mod) ==")
reload_bot = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
clock_now = [100.0]
reload_bot.clock = lambda: clock_now[0]
check("mod bez 'reload_mod' u features: nikad", "reload_mod" in reload_bot.on_state({"state": state()}), False)
clock_now[0] += 30
featured = state(features=["world", "reload_mod"])
check("prvo stanje sa feature-om: reload_mod", reload_bot.on_state({"state": featured}).get("reload_mod"), True)
clock_now[0] += 4
check("4 s posle: i dalje", reload_bot.on_state({"state": featured}).get("reload_mod"), True)
clock_now[0] += 2
check("6 s posle: vise ne (nema kucanja lumi.reload)", "reload_mod" in reload_bot.on_state({"state": featured}), False)
check("LUMI bot takodje trazi osvezavanje, a samo uz feature",
      ("reload_mod" in action_bot_with([2]).on_state({"state": state()}), action_bot_with([2]).on_state({"state": featured}).get("reload_mod")),
      (False, True))

print("\n== na pocetku LUMI ceka da ruke krenu (igrac pusti mis) ==")


class StartingHands(FakeActionHands):
    """Ruke koje na pocetku cekaju miran mis dok test ne kaze da su krenule."""

    def __init__(self):
        super().__init__()
        self.ready = False

    def started(self):
        return self.ready


def waiting_bot(hands):
    new = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="simsbot-turns-")), "rules")
    new.brain, new_fake = make()
    new_fake.steps = [2]
    new.clock = lambda: NOW[0]
    new.windows = WindowLead(new.brain, None, clock=lambda: NOW[0])
    new.actions = ActionLead(hands, clock=lambda: NOW[0])
    return new, new_fake


start_hands = StartingHands()
start_bot, start_fake = waiting_bot(start_hands)
asked = len(start_fake.calls)
reply = start_bot.on_state({"state": state()})
later(5)
reply = start_bot.on_state({"state": state()})
check("ruke cekaju: LUMI se ne pita i nema radnji", (len(start_fake.calls) - asked, "actions" in reply, reply["ok"]), (0, False, True))
start_hands.ready = True
start_bot.on_state({"state": state()})
wait(start_bot.brain)
later(5)
reply = start_bot.on_state({"state": state()})
check("ruke krenule: LUMI igra", [a["id"] for a in reply.get("actions") or []], ["2:20:0"])
start_hands.ready = False   # igrac kasnije pomeri mis: bot vise ne ceka (radnje preuzima mod, kao do sada)
check("posle prvog polaska bot vise ne ceka ruke", start_bot._hands_started(), True)

late_hands = StartingHands()
late_bot, late_fake = waiting_bot(late_hands)
asked = len(late_fake.calls)
late_bot.on_state({"state": state()})
later(sims_bot.START_WAIT_MAX_SECONDS + 1)
late_bot.on_state({"state": state()})
wait(late_bot.brain)
check("ruke ne krenu ni posle 60 s: LUMI ipak krece (mod ubacuje)", (late_bot._started, len(late_fake.calls) - asked >= 1), (True, True))

print("\n== LUMI-ine recenice idu napolje, chat ulazi u potez, opis igre za chat ==")
from simsbot.notes import game_summary  # noqa: E402
brain, fake = make()
said = []
brain.on_say = lambda say, kind: said.append((say, kind))
brain.chat_feed = lambda: ["mile: cook something!"]
fake.say, fake.steps = "Dinner time.", [2]
turn(brain, state())
check("recenica iz poteza ide napolje", said[-1:], [("Dinner time.", "free")])
check("chat je usao u pitanje", "- mile: cook something!" in fake.prompt, True)
brain.note_window(state(), "Ooh, pasta.", "picked Pasta")
check("recenica iz prozora ide napolje", said[-1], ("Ooh, pasta.", "window"))
brain.note_window(state(), "", "picked Pasta")
check("prazna recenica ne ide napolje", len(said), 2)
later(400)
brain.on_say = lambda say, kind: 1 / 0
fake.say, fake.steps = "Shower first.", [3]
(_, _, _), (command, _, _) = turn(brain, state())
check("pukla kuka ne rusi potez", (brain.history[-1]["say"], bool(command and command.get("actions"))), ("Shower first.", True))
brain2, fake2 = make()
fake2.say, fake2.steps = "Reading.", [4]
turn(brain2, state())
check("bez chat_feed: chat je tih", "Chat is quiet right now." in fake2.prompt, True)
check("opis igre", game_summary({"name": "Andrew Ivanov", "doing": ["Cook Mac and Cheese"], "mood": ["Happy", 1],
                                 "time": ["18:05", 3]}, [{"say": "Dinner time."}, {"say": ""}]),
      'In The Sims 4 you play Andrew Ivanov. Right now: Cook Mac and Cheese. Mood: Happy (1/3). '
      'Game time 18:05, day 3. Your last lines in the game: "Dinner time."')
check("opis igre: samo poslednje 3 recenice", game_summary({"name": "A B"}, [{"say": s} for s in "abcd"]),
      'In The Sims 4 you play A B. Your last lines in the game: "b" / "c" / "d"')
check("opis igre: Sim ne radi nista", game_summary({"name": "A B", "doing": ["sim-stand"]}, []),
      "In The Sims 4 you play A B. Right now: nothing - just standing around.")
# Proba 27.11: chat je dobio "generic Stargaze, Solo Stargazing" i izmislio kauc; "tv WatchKids" je postao "gleda sa decom".
check("opis igre: citljive radnje", game_summary({"name": "A B", "doing": ["seating Sit", "tv WatchKids"]}, []),
      "In The Sims 4 you play A B. Right now: Sit, Watch Kids.")
check("opis igre: gledanje u nebo", game_summary({"name": "A B", "doing": ["generic Stargaze", "Solo Stargazing"]}, []),
      "In The Sims 4 you play A B. Right now: Stargaze, Solo Stargazing.")
check("opis igre: ko je tu i niske potrebe",
      game_summary({"name": "David Rogers", "needs": {"social": 22, "hunger": 69, "bladder": 30},
                    "people": [{"id": "903", "name": "Ervin Rogers", "household": True, "here": "house"},
                               {"id": "960", "name": "Javon Buckley", "household": False, "here": "street"}]}, []),
      "In The Sims 4 you play David Rogers. Low needs: social 22, bladder 30. "
      "In the house: Ervin (housemate). Walking past: Javon.")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
