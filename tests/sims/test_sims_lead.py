"""Faza L: sta LUMI vidi na potezu - napomene, suzavanje izbora, raspored, pitanje (bez igre i bez API-ja).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_lead.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot import lead, rules  # noqa: E402
from simsbot.lead import build_turn_prompt  # noqa: E402
from simsbot.lumi import LumiPlayer, LumiTurn, tidy_say  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


TV = {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
SNACK = {"id": "2:20:0", "action": "fridge GrabSnack PieMenu: Food Snack Cereal", "object": "fridgeLOW 01", "distance": 4.8}
SHOWER = {"id": "3:30", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "distance": 1.7}
TOILET = {"id": "5:50", "action": "toilet-use-sitting", "object": "toiletC 02", "distance": 1.2}
BED = {"id": "6:60", "action": "bed sleep", "object": "bedSingleSC 01", "distance": 5.4}
SINK = {"id": "7:70", "action": "sink washHands", "object": "sinkPedC 01", "distance": 0.6}
BILLS = {"id": "8:80", "action": "mailbox PayBills", "object": "Mailbox", "distance": 9.1}
FIX_SHOWER = {"id": "3:31", "action": "object Repair Shower", "object": "ShowerSC1x1 01", "distance": 1.7}
FIX_TV = {"id": "1:11", "action": "object Repair Electronics", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
SPOILED = {"id": "9:91", "action": "generic consume food", "object": "Food Cereal (spoiled)", "distance": 1.0}
PAN = {"id": "10:1", "action": "cleanup Dishes Aggregate", "object": "FryingPan EggScrambled", "distance": 2.0}
MAC = "Food Homestyle MacNCheese-Single"
STOVE_MAC = {"id": "11:1", "action": "stove Cook PieMenu Lunch 1Serving Ingredients: " + MAC, "object": "stoveMinorLOW 01",
             "distance": 1.9, "recipe_level": 2, "recipe_skill": "HomestyleCooking"}
FRIDGE_MAC = dict(STOVE_MAC, id="11:2", action="fridge Cook PieMenu Lunch 1Serving Ingredients: " + MAC, object="fridgeLOW 01")
SALAD = {"id": "11:3", "action": "fridge Cook PieMenu Lunch 1Serving Ingredients: Food Homestyle GardenSalad-Single",
         "object": "fridgeLOW 01", "distance": 0.8, "recipe_level": 0, "recipe_skill": "HomestyleCooking"}
EXT = {"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}
CALL = {"id": "12:1", "action": "fire CallFirefighter", "object": "fire", "distance": 2.0}
HOME = [TV, SNACK, SHOWER, TOILET, BED, SINK]
NEEDS = {"hunger": 60, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 90}


def state(needs=None, **extra):
    s = {"game_running": True, "name": "Andrew Lewandowski", "needs": dict(NEEDS, **(needs or {})),
         "doing": ["sim-stand"], "time": ["14:05", 2], "traits": ["Lazy"], "mood": ["Sad", 1], "money": 6500,
         "household": ["Andrew Lewandowski"]}
    s.update(extra)
    return s


def school(**fields):
    job = {"name": "Teen HighSchool", "category": "School", "at_work": False, "work_time": False, "day_off": False}
    job.update(fields)
    return [job]


def ids(options):
    return [o["id"] for o in options]


print("\n== mirno stanje: cela lista, bez napomena ==")
g = lead.guard(state(), HOME)
check("sve se nudi", (ids(g.shown), g.notes, g.forced), (ids(HOME), [], None))

print("\n== recenica spremna za izgovor ==")
check("bez postapalice na pocetku", [tidy_say(t) for t in ("Right, let's fix the shower.", "Alright, okay, breakfast.", "So. Dishes.")],
      ["Let's fix the shower.", "Breakfast.", "Dishes."])
check("'Rightfully so' nije postapalica", tidy_say("Rightfully annoyed about this."), "Rightfully annoyed about this.")
long_line = "Of course the stove exploded. Of course it did. Bathroom, then we are eating something before school kills us tomorrow."
check("predugacka: samo cele recenice do 15 reci", tidy_say(long_line), "Of course the stove exploded. Of course it did.")
one = "Three hours of sleep and a news binge are not cutting it so nap first and we will see"
check("jedna predugacka recenica ostaje cela", tidy_say(one), one)
check("prazno ostaje prazno", (tidy_say(""), tidy_say("   ")), ("", ""))

print("\n== opasno se ne nudi ==")
g = lead.guard(state(), HOME + [FIX_TV, SPOILED])
check("popravka elektronike i pokvarena hrana", ("1:11" in ids(g.shown), "9:91" in ids(g.shown)), (False, False))

print("\n== napomene umesto autopilota ==")
g = lead.guard(state(needs={"hunger": 30, "hygiene": 12}), HOME + [BILLS])
check("potrebe: najniza prva, sa recima", g.notes[-2:], ["Hygiene is very low (12).", "Hunger is low (30)."])
check("racuni", g.notes[0], "Bills are due at the mailbox. Unpaid bills get the power and the water cut.")
check("nista nije suzeno - bira LUMI", (g.forced, len(g.shown)), (None, 7))
g = lead.guard(state(needs={"energy": 30}, time=["00:28", 3]), HOME)
check("umor nocu: krevet, ne dremka", g.notes, ["Energy is low (30). It is night: that means the bed (Sleep), not a nap."])
g = lead.guard(state(needs={"energy": 30}, time=["15:10", 3]), HOME)
check("umor danju: dremka", g.notes, ["Energy is low (30). It is daytime: a nap is fine, a full sleep now would wreck the night."])
g = lead.guard(state(needs={"fun": 12, "social": 0}), HOME)
check("dosada dobija napomenu, druzenje jos ne (do S3 nema cime da se popravi)", g.notes, ["Fun is very low (12)."])
broken = [o for o in HOME if o is not SHOWER] + [FIX_SHOWER]
g = lead.guard(state(needs={"hygiene": 5}), broken)
check("pokvaren tus: napomena, popravka je u listi", ("The shower or bath is broken. 'Repair' fixes it; until then it cannot be used." in g.notes,
                                                     "3:31" in ids(g.shown)), (True, True))
g = lead.guard(state(), HOME + [PAN, FRIDGE_MAC, SALAD])
check("tiganj na sporetu: kuvanje se ne nudi, ciscenje da", ("11:2" in ids(g.shown), "11:3" in ids(g.shown), "10:1" in ids(g.shown)),
      (False, False, True))
check("i pise zasto", g.notes[0].startswith("A dirty pan is still sitting on the stove"), True)

print("\n== sporet po razlici vestine i recepta ==")
kitchen = HOME + [STOVE_MAC, FRIDGE_MAC, SALAD]
risky = [o["id"] for o in rules.fire_risk_cooking(kitchen, {"HomestyleCooking": 3})]
check("vestina 3, recept 2: rizicno (i sa sporeta i iz frizidera)", risky, ["11:1", "11:2"])
check("vestina 4, recept 2: bezbedno", rules.fire_risk_cooking(kitchen, {"HomestyleCooking": 4}), [])
check("salata se ne kuva na sporetu", "11:3" in risky, False)
old_mod = [dict(o) for o in kitchen]
for o in old_mod:
    o.pop("recipe_level", None)
check("stari mod bez nivoa recepta: prag 3", ([o["id"] for o in rules.fire_risk_cooking(old_mod, {"HomestyleCooking": 2})],
                                              rules.fire_risk_cooking(old_mod, {"HomestyleCooking": 3})), (["11:1", "11:2"], []))
g = lead.guard(state(skills={"HomestyleCooking": 3}), kitchen)
check("LUMI ne vidi rizicno, salatu vidi", ("11:1" in ids(g.shown), "11:2" in ids(g.shown), "11:3" in ids(g.shown)), (False, False, True))
check("napomena o sporetu", g.notes[0].startswith("Stove recipes above your Sim's cooking skill are not on the list"), True)

print("\n== ivica opasnosti: suzen izbor ==")
g = lead.guard(state(needs={"hunger": 8}), HOME + [SALAD, BILLS])
check("glad 8: samo hrana", (ids(g.shown), g.forced), (["2:20:0", "11:3"], "Hunger is at 8. This cannot wait - the list only has what fixes it."))
g = lead.guard(state(needs={"hunger": 10}), HOME)
check("glad 10: jos nije ivica", g.forced, None)
g = lead.guard(state(needs={"bladder": 3}), HOME)
check("WC 3: samo WC", ids(g.shown), ["5:50"])
g = lead.guard(state(needs={"energy": 2, "hunger": 9}), HOME)
check("dve ivice: prvo niza (energija)", ids(g.shown), ["6:60"])
g = lead.guard(state(needs={"hygiene": 0}), HOME)
check("higijena 0 nije ivica (niko ne umire od toga)", g.forced, None)
g = lead.guard(state(needs={"hunger": 5}), [TV, SHOWER])
check("nema hrane u listi: nista se ne suzava", (g.forced, ids(g.shown)), (None, ["1:10", "3:30"]))

print("\n== pozar ==")
g = lead.guard(state(needs={"hunger": 5}, fire=1), HOME + [EXT, CALL])
check("samo gasenje i vatrogasci (i kad je gladan)", (ids(g.shown), g.forced.startswith("FIRE in the house.")), (["12:2", "12:1"], True))
g = lead.guard(state(fire=0), HOME + [CALL])
check("vatra ugasena: lista je obicna", g.forced, None)

print("\n== raspored ==")
check("stari mod (nema 'jobs'): bez reda rasporeda", lead.schedule_line(state()), None)
check("nema posla", lead.schedule_line(state(jobs=[])), "nothing coming up")
s = state(jobs=school(next_in=95, next_start="08:00", next_end="15:00"))
check("red rasporeda", lead.schedule_line(s), "School 08:00-15:00, starts in 1 h 35 min")
check("napomena kad je blizu", lead.guard(s, HOME).notes[0].startswith("School starts in 1 h 35 min (08:00). It is not optional."), True)
far = state(jobs=school(next_in=600, next_start="08:00", next_end="15:00"))
check("daleko: bez napomene", lead.guard(far, HOME).notes, [])
there = state(jobs=school(at_work=True, work_time=True, ends_in=130, next_in=1300, next_start="08:00", next_end="15:00"))
check("u skoli je", (lead.schedule_line(there), lead.guard(there, HOME).notes, lead.next_shift(there)),
      ("School: there right now, 2 h 10 min left", [], None))
missing = state(jobs=school(work_time=True))
check("skola traje, a nije tamo", lead.guard(missing, HOME).notes, ["School is in session right now and your Sim is not there."])
job, minutes = lead.next_shift(s)
why, must = lead.why_wake("Andrew", job, minutes)
check("budjenje sa izborom", (must, "or give them a little longer (no steps)" in why, lead.wake_options()[0]["id"]), (False, True, "cancel:sleep"))
why, must = lead.why_wake("Andrew", job, 25)
check("25 min do skole: samo budjenje", (must, why.startswith("Andrew is asleep and school starts in 25 min. Out of time")), (True, True))
check("minuti u tekst", [lead.minutes_text(m) for m in (5, 60, 186)], ["5 min", "1 h", "3 h 6 min"])

print("\n== pitanje za LUMI ==")
s = state(needs={"hunger": 20}, jobs=school(next_in=95, next_start="08:00", next_end="15:00"), skills={"HomestyleCooking": 3},
          auto=["tv WatchNews"], doing=["seating Sit", "tv WatchNews"], queue=["watch-passive"])
g = lead.guard(s, HOME)
history = [{"time": "13:10", "say": "Cereal again. Lifestyle.", "did": "Have a Quick Meal: Cereal (Fridge)"},
           {"time": "13:40", "say": "", "did": None}]
prompt = build_turn_prompt(s, g.shown, history, None, lead.why_own("Andrew", "Watch News (TV)"), g.notes,
                           ['"Cook: BLT" did not start.'])
for piece in ("Your Sim: Andrew Lewandowski.", "Schedule: School 08:00-15:00, starts in 1 h 35 min.",
              "Skills: HomestyleCooking 3.", "Doing right now: seating Sit, tv WatchNews. Started on their own: tv WatchNews.",
              'What just happened:\n- "Cook: BLT" did not start.',
              '- 13:10 "Cereal again. Lifestyle." -> Have a Quick Meal: Cereal (Fridge)',
              "- 13:40 (said nothing) -> left them to it",
              'Why you are up: Andrew just started "Watch News (TV)" on their own.',
              "Keep in mind:\n- Hunger is low (20).",
              "2. fridge GrabSnack PieMenu: Food Snack Cereal (fridgeLOW 01, 4.8 m)",
              "Say your line, then give the steps."):
    check("u pitanju: " + piece[:44].replace("\n", " "), piece in prompt, True)
check("pasivni deo radnje nije 'red'", "Still queued" in prompt, False)
wake = build_turn_prompt(state(doing=["bed sleep"]), lead.wake_options(), [], None, "why")
check("budjenje kao jedina stavka", "1. Wake up now" in wake, True)
check("bez liste: samo reakcija", "There is no list this time: you can only react (no steps)." in build_turn_prompt(state(), [], [], None, "why"), True)
turn = LumiTurn(say="Okay, breakfast.", steps=[2, 3])
check("format poteza", (turn.say, turn.steps, sorted(LumiTurn.model_json_schema()["required"])), ("Okay, breakfast.", [2, 3], ["say", "steps"]))

print("\n== cistiji spisak ==")


def with_text(option_id, text, obj="x 01", distance=1.0):
    return {"id": option_id, "action": "a", "object": obj, "text": text, "distance": distance}


COOK1 = with_text("20:1", "Cook: Garden Salad (Crisponix Budget Dee-Lux, fridge)", distance=2.0)
COOK2 = with_text("20:2", "Cook: Garden Salad (Crisponix Budget Dee-Lux, fridge)", distance=3.0)
HARVEST_BAD = with_text("21:1", "Harvest …}…} (Mushroom Plant)")
HARVEST_ALL = with_text("21:2", "Harvest All (Mushroom Plant)")
DISPOSE_SPAWNER = with_text("22:1", "Dispose of Dead Plant (Object Spawner 37)")
DISPOSE_PLANT = with_text("22:2", "Dispose of Dead Plant (Mushroom Plant)")
DIG = with_text("23:1", "Dig (dirtMoundGENdirt placeholder name)")
SPAWNER_OBJ = {"id": "24:1", "action": "object Sit", "object": "Object Spawner 12", "distance": 1.0}
messy = [TV, COOK1, HARVEST_BAD, HARVEST_ALL, DISPOSE_SPAWNER, COOK2, DISPOSE_PLANT, DIG, SPAWNER_OBJ, SHOWER]
check("smece van, prvi duplikat ostaje, redosled isti", ids(lead.tidy_options(messy, None, "Andrew")),
      ["1:10", "20:1", "21:2", "22:2", "3:30"])
check("spisak bez smeca ostaje isti", lead.tidy_options(HOME, None, "Andrew"), HOME)
check("'placeholder' bez obzira na velika slova", lead.tidy_options([with_text("1", "Dig (PlaceHolder)")], None, None), [])


class FakeMessages:
    def parse(self, **kwargs):
        raise AssertionError("nema pitanja u ovom testu")


brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(options=messy), ["sim-stand"], [], False, 1000.0)
check("_moment salje ociscen spisak", ids(moment.shown), ["1:10", "20:1", "21:2", "22:2", "3:30"])
junk_food = {"id": "2:99", "action": "fridge GrabSnack", "object": "Object Spawner 3", "text": "Grab a Snack (placeholder)", "distance": 1.0}
moment = brain._moment(state(needs={"hunger": 8}, options=[TV, junk_food]), ["sim-stand"], [], False, 1000.0)
check("opasnost: cistka ne prazni spisak, ostaje onaj iz igre", (moment.must, ids(moment.shown)), (True, ["2:99"]))

print("\n== nered u kuci ==")
FIX_SINK = {"id": "30:1", "action": "object Repair Sink", "object": "sinkPedC 01", "distance": 2.0}
HIRE_SINK = {"id": "30:2", "action": "object Hire Repair Service", "object": "sinkPedC 01", "distance": 2.0}
REPLACE_SINK = {"id": "30:3", "action": "object ReplaceBrokenObject", "object": "sinkPedC 01", "distance": 2.0}
PUDDLE = {"id": "31:1", "action": "Puddle Mop Small", "object": "Puddle Small", "distance": 3.0}
DISHES = [{"id": "32:%d" % n, "action": "cleanup Dishes Aggregate", "object": "Food Cereal (empty plate)", "distance": 2.0 + n}
          for n in range(4)]
MESSY = HOME + [FIX_SINK, HIRE_SINK, REPLACE_SINK, PUDDLE] + DISHES
SUFFIX = " Sort it out today once your Sim's needs are fine — chat notices."
g = lead.guard(state(), MESSY)
check("sve troje: pokvareno, bara, tacan broj tanjira (hire/replace se ne broje)", g.notes,
      ["The house is a mess: the sink is broken, there is a puddle on the floor and 4 dirty dishes are lying around." + SUFFIX])
check("nered ne menja listu (osim opasnog Hire)", ids(g.shown), [i for i in ids(MESSY) if i != "30:2"])
g = lead.guard(state(), HOME + [FIX_SINK])
check("samo pokvareno", g.notes, ["The house is a mess: the sink is broken." + SUFFIX])
g = lead.guard(state(), HOME + DISHES[:1])
check("jedan tanjir", g.notes, ["The house is a mess: a dirty dish is lying around." + SUFFIX])
g = lead.guard(state(), HOME + [PUDDLE, dict(PUDDLE, id="31:2")] + DISHES[:2])
check("dve bare, dva tanjira", g.notes,
      ["The house is a mess: there are 2 puddles on the floor and 2 dirty dishes are lying around." + SUFFIX])
g = lead.guard(state(), HOME + [FIX_SINK, dict(FIX_TV, id="1:12"), dict(TOILET, id="5:51", action="object Unclog Toilet")])
check("vise pokvarenih: imena, bez opasne popravke TV-a", g.notes,
      ["The house is a mess: the sink and the toilet are broken." + SUFFIX])
check("nema nereda: nema napomene", (lead.house_mess(HOME), lead.guard(state(), HOME).notes), ({}, []))
check("hire i replace sami nisu nered", lead.house_mess([HIRE_SINK, REPLACE_SINK]), {})

print("\n== nered: koliko dugo ==")
since = rules.game_minutes(state())          # 14:05, dan 2
g = lead.guard(state(time=["16:50", 2]), HOME + DISHES[:1], since)
check("manje od 180 min: bez sati", g.notes[0].endswith("chat notices."), True)
g = lead.guard(state(time=["17:05", 2]), HOME + DISHES[:1], since)
check("tacno 180 min: 3 sata", g.notes[0].endswith("chat notices. It has been like this for 3 hours."), True)
g = lead.guard(state(time=["19:30", 2]), HOME + DISHES[:1], since)
check("5 sati i 25 min: 5 sati", g.notes[0].endswith("It has been like this for 5 hours."), True)
check("bez brojaca: bez sati", lead.guard(state(time=["23:30", 2]), HOME + DISHES[:1]).notes[0].endswith("chat notices."), True)

brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
check("pocetno: nema brojaca", brain.mess_since, None)
brain._track_mess(HOME + DISHES[:2], since)
brain._track_mess(HOME + DISHES[:1], since + 100)
check("brojac se pamti od prvog puta", brain.mess_since, since)
moment = brain._moment(state(time=["17:30", 2], options=HOME + DISHES[:1]), ["sim-stand"], [], False, 1000.0)
check("_moment: 3 sata u napomeni", [n for n in moment.notes if "house is a mess" in n][0].endswith("for 3 hours."), True)
brain._track_mess(HOME, since + 200)
check("cisto: brojac se brise", brain.mess_since, None)
brain._track_mess(HOME + [PUDDLE], since + 300)
check("novi nered: brojac krece iz pocetka", brain.mess_since, since + 300)
brain.pending = {"batch": 0, "at": 1000.0}      # zadato, ceka potvrdu: decide() ne pita LUMI
brain.decide(state(time=["15:00", 2], options=HOME))
check("decide() sa cistom listom brise brojac", brain.mess_since, None)
brain.decide(state(time=["15:10", 2], options=HOME + [PUDDLE]))
check("decide() sa baro pokrece brojac", brain.mess_since, rules.game_minutes(state(time=["15:10", 2])))

print("\n== nered: bez duplikata sa 'is broken' ==")
mixed = [o for o in HOME if o is not SHOWER] + [FIX_SHOWER, FIX_SINK] + DISHES[:2]
g = lead.guard(state(), mixed)
check("tus ima svoju napomenu", [n for n in g.notes if "shower" in n.lower()],
      ["The shower or bath is broken. 'Repair' fixes it; until then it cannot be used."])
check("a nered ne pominje tus", [n for n in g.notes if n.startswith("The house is a mess")],
      ["The house is a mess: the sink is broken and 2 dirty dishes are lying around." + SUFFIX])
only_shower = [o for o in HOME if o is not SHOWER] + [FIX_SHOWER]
g = lead.guard(state(), only_shower)
check("samo tus pokvaren: samo stara napomena", g.notes,
      ["The shower or bath is broken. 'Repair' fixes it; until then it cannot be used."])
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
brain._track_mess(only_shower, since)
check("samo tus pokvaren: brojac nereda se ne pokrece", brain.mess_since, None)

print("\n== nered: potrebe idu pre nereda ==")
hungry = lead.guard(state(needs={"hunger": 20}), MESSY)
check("gladan: nema napomene o neredu", [n for n in hungry.notes if "house is a mess" in n], [])
check("ali tanjiri ostaju na spisku", "32:0" in ids(hungry.shown), True)

print("\n== propalo ciscenje posudja ==")
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
start = rules.game_minutes(state(time=["20:00", 2]))
brain.dish_watch = {"32": start}
messages = []
brain._check_dishes(state(time=["20:20", 2], options=HOME + DISHES), messages)
check("20 min: jos se ceka", (brain.dish_blocked_until, messages), (None, []))
brain._check_dishes(state(time=["20:30", 2], options=HOME + DISHES), messages)
check("30 min i tanjir je tu: propalo, blok 4 sata", (brain.dish_blocked_until, brain.dish_watch, len(messages)),
      (start + 30 + lead.DISH_BLOCK_GAME_MINUTES, {}, 1))
check("LUMI saznaje", "Clearing the dishes did not work" in brain.happened[-1], True)
moment = brain._moment(state(time=["21:00", 2], options=HOME + DISHES), ["sim-stand"], [], False, 1000.0)
check("tanjiri van spiska, napomena na vrhu, nered ih ne broji",
      ("32:0" in ids(moment.shown), moment.notes[0].startswith("The dirty dishes are off the list"),
       [n for n in moment.notes if "dirty dish" in n and "mess" in n]), (False, True, []))
moment = brain._moment(state(time=["00:31", 3], options=HOME + DISHES), ["sim-stand"], [], False, 1000.0)
check("posle bloka: tanjiri opet na spisku", "32:0" in ids(moment.shown), True)
brain.dish_watch, brain.dish_blocked_until = {"32": start}, None
brain._check_dishes(state(time=["21:00", 2], options=HOME), messages)
check("tanjir je otisao: uspelo, bez bloka", (brain.dish_watch, brain.dish_blocked_until), ({}, None))

print("\n== kucni posao: majstor, popravke pre svega, zapoceto se zavrsava, jelo pa tanjir ==")
HIRE_TV = {"id": "1:12", "action": "object Hire Repair Service", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
check("majstor za TV da, sam popravak TV-a ne, majstor za lavabo ne (Sim ga popravlja sam)",
      (rules.is_risky(HIRE_TV), rules.is_risky(FIX_TV), rules.is_risky(HIRE_SINK)), (False, True, True))
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
broken = HOME + [FIX_SINK, HIRE_SINK, HIRE_TV, FIX_TV]
moment = brain._moment(state(options=broken), ["sim-stand"], [], False, 1000.0)
check("slobodan, a nesto je pokvareno: samo popravke, mora da bira",
      (moment.kind, sorted(ids(moment.shown)), moment.must), ("chore", ["1:12", "30:1"], True))
check("majstor se pamti kad ga LUMI izabere", (lead.is_hire(HIRE_TV), lead.is_chore(HIRE_TV), lead.is_chore(FIX_SINK)), (True, False, True))
brain.hired["1"] = rules.game_minutes(state())
moment = brain._moment(state(options=broken), ["sim-stand"], [], False, 1000.0)
check("majstor vec pozvan: ne zove se ponovo, ostaje lavabo", sorted(ids(moment.shown)), ["30:1"])
moment = brain._moment(state(needs={"hunger": 15}, options=broken), ["sim-stand"], [], False, 1000.0)
check("glad ispod 20: popravke ne idu pre potrebe", moment.kind != "chore", True)

fixing = ["object Repair Sink"]
check("popravlja, glad 30: ne pita se (zapoceto se zavrsava)",
      brain._moment(state(needs={"hunger": 30}, options=broken), fixing, [], False, 1000.0), None)
moment = brain._moment(state(needs={"hunger": 15}, options=broken), fixing, [], False, 1000.0)
check("popravlja, glad 15: prekida posao zbog hrane",
      (moment.kind, ids(moment.shown), moment.interrupt, moment.must), ("need", ["2:20:0"], True, True))
check("kuva, glad 15: kuvanje se ne prekida",
      brain._moment(state(needs={"hunger": 15}, options=broken), ["stove MakeFood Pot Staging Basic"], [], False, 1000.0), None)

brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
brain.task = PUDDLE
moment = brain._moment(state(options=HOME + [PUDDLE]), ["sim-stand"], [], False, 1000.0)
check("posle potrebe: nazad na zapoceti posao", (moment.kind, ids(moment.shown), moment.key), ("chore", ["31:1"], "task"))
moment = brain._moment(state(options=HOME), ["sim-stand"], [], False, 1000.0)
check("posao je gotov (nema ga na spisku): slobodan izbor", (moment.kind, brain.task), ("free", None))

MEAL = {"id": "40:1", "action": "generic consume food", "object": "Food MacNCheese", "distance": 1.0}
brain.meal_step = "eat"
moment = brain._moment(state(options=HOME + [MEAL] + DISHES[:1]), ["sim-stand"], [], False, 1000.0)
check("skuvao: prvo pojede", (moment.kind, ids(moment.shown), moment.key), ("chore", ["40:1"], "meal-eat"))
moment = brain._moment(state(options=HOME + DISHES[:1]), ["sim-stand"], [], False, 1000.0)
check("pojeo: pa skloni tanjir", (moment.key, ids(moment.shown)), ("meal-clean", ["32:0"]))
check("jelo i kuvanje su 'hrana' (posle njih nista u isti red)", (lead.is_food(SNACK), lead.is_food(SALAD), lead.is_food(TV)),
      (True, True, False))

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
