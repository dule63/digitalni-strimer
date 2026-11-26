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
g = lead.guard(state(needs={"bladder": 19, "hunger": 25}), HOME)
check("proba 24.11: WC 19 i glad 25 - samo WC (kuvala je jaja)", ids(g.shown), ["5:50"])
g = lead.guard(state(needs={"bladder": 20}), HOME)
check("WC 20: jos nije ivica", g.forced, None)
g = lead.guard(state(needs={"bladder": 15, "hunger": 8}), HOME)
check("WC 15 i glad 8: prvo glad (niza)", ids(g.shown), ["2:20:0"])
g = lead.guard(state(needs={"bladder": 12, "hunger": 15}), HOME)
check("WC 12 i glad 15: glad nije na ivici - WC", ids(g.shown), ["5:50"])
g = lead.guard(state(needs={"bladder": 30, "hunger": 40}), HOME)
check("WC nizak: napomena da je WC brz i ide pre dugog",
      "Bladder is low (30). The toilet is quick: do it before anything long like cooking." in g.notes, True)
g = lead.guard(state(needs={"energy": 2, "hunger": 9}), HOME)
check("dve ivice: prvo niza (energija)", ids(g.shown), ["6:60"])
g = lead.guard(state(needs={"energy": 33, "bladder": 50}, time=["23:33", 2]), HOME)
check("proba 26.11: 23:33, energija 33 - samo WC pa krevet (gledala je TV)", (ids(g.shown), (g.forced or "")[:12]),
      (["5:50", "6:60"], "It is 23:33 "))
g = lead.guard(state(needs={"energy": 33, "hygiene": 40}, time=["02:10", 3]), HOME)
check("posle ponoci, prljav: tus pa krevet", ids(g.shown), ["3:30", "6:60"])
g = lead.guard(state(needs={"energy": 33}, time=["14:00", 2]), HOME)
check("danju energija 33: lista se ne suzava (dremka je izbor)", g.forced, None)
g = lead.guard(state(needs={"energy": 40}, time=["23:33", 2]), HOME)
check("nocu energija 40: jos nije sigurnosna mreza (krevet je kucni posao)", g.forced, None)
g = lead.guard(state(needs={"energy": 30, "hunger": 8}, time=["23:33", 2]), HOME)
check("nocu energija 30, glad 8: prvo glad (ivica)", ids(g.shown), ["2:20:0"])
g = lead.guard(state(needs={"energy": 30}, time=["23:33", 2]), [TV, SNACK])
check("nocu bez kreveta u listi: nista se ne suzava", g.forced, None)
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
              "First write why: one private sentence"):
    check("u pitanju: " + piece[:44].replace("\n", " "), piece in prompt, True)
check("pasivni deo radnje nije 'red'", "Still queued" in prompt, False)
wake = build_turn_prompt(state(doing=["bed sleep"]), lead.wake_options(), [], None, "why")
check("budjenje kao jedina stavka", "1. Wake up now" in wake, True)
check("bez liste: samo reakcija", "There is no list this time: you can only react (no steps)." in build_turn_prompt(state(), [], [], None, "why"), True)
turn = LumiTurn(why="Hungry.", steps=[2, 3], names=["a", "b"], say="Okay, breakfast.")
check("format poteza", (turn.say, turn.steps, sorted(LumiTurn.model_json_schema()["required"])),
      ("Okay, breakfast.", [2, 3], ["names", "say", "steps", "why"]))
check("prvo razlog, pa koraci i imena, pa recenica (proba 26.11: brojevi bez razmisljanja - TV u 23:33)",
      list(LumiTurn.model_fields), ["why", "steps", "names", "say"])

print("\n== broj iz liste se proverava imenom ==")
from simsbot.lead import resolve_steps  # noqa: E402
LABELS = ["Watch TV (TV)", "Grab a Snack (Fridge)", "Take Shower (Shower Stall)"]
check("ime i broj se slazu", resolve_steps([3], ["Take Shower (Shower Stall)"], LABELS), ([3], [], True))
check("bez imena: brojevi kao do sada (bez ponavljanja, u opsegu)", resolve_steps([2, 2, 9], [], LABELS), ([2], [], True))
fixed = resolve_steps([1], ["Take Shower (Shower Stall)"], LABELS)
check("pogresan broj, tacno ime: ide po imenu", (fixed[0], len(fixed[1]), fixed[2]), ([3], 1, True))
check("ime prepisano sa razdaljinom iz liste", resolve_steps([3], ["Take Shower (Shower Stall, 1.7 m)"], LABELS)[0], [3])
check("velika/mala slova i razmaci ne smetaju", resolve_steps([1], ["take shower  (shower stall)"], LABELS)[0], [3])
check("samo radnja bez predmeta, jedina takva", resolve_steps([1], ["Take Shower"], LABELS)[0], [3])
gone = resolve_steps([1], ["Fly to the Moon (Rocket)"], LABELS)
check("imena nema u listi: korak se baca, recenica ne odgovara", (gone[0], len(gone[1]), gone[2]), ([], 1, False))
check("drugi korak bez para: prvi ostaje, recenica odgovara",
      resolve_steps([3, 1], ["Take Shower (Shower Stall)", "Fly (Rocket)"], LABELS), ([3], resolve_steps([3, 1], ["Take Shower (Shower Stall)", "Fly (Rocket)"], LABELS)[1], True))
check("vise imena nego brojeva: visak se ne gleda", resolve_steps([3], ["Take Shower (Shower Stall)", "Watch TV (TV)"], LABELS)[0], [3])
check("manje imena: broj bez imena ostaje", resolve_steps([3, 1], ["Take Shower (Shower Stall)"], LABELS)[0], [3, 1])
check("dve iste stavke: broj na jednu od njih ostaje",
      resolve_steps([3], ["Cook (Fridge)"], ["Watch TV (TV)", "Cook (Fridge)", "Cook (Fridge)"])[0], [3])
check("dve iste stavke, pogresan broj: prva (najbliza)",
      resolve_steps([1], ["Cook (Fridge)"], ["Watch TV (TV)", "Cook (Fridge)", "Cook (Fridge)"])[0], [2])
FISH = ["Go Fishing (Go(ne) Fish(ing) Sign, fishing)", "Watch TV (TV)", "Use (The Ambassador, toilet)"]
check("proba 24.11: prepisan samo predmet, broj tacan - korak ostaje (bila je ucutkana)",
      resolve_steps([1], ["Go(ne) Fish(ing) Sign"], FISH), ([1], [], True))
check("samo predmet, pogresan broj, predmet jedinstven: ide po predmetu",
      resolve_steps([2], ["Go(ne) Fish(ing) Sign"], FISH)[0], [1])
check("deo imena koji pase na vise stavki, pogresan broj: korak se baca",
      resolve_steps([2], ["Use"], ["Use (The Ambassador, toilet)", "Watch TV (TV)", "Use (Sink)"])[0], [])
check("deo imena koji pase na stavku pod tim brojem: ostaje",
      resolve_steps([1], ["Use"], ["Use (The Ambassador, toilet)", "Watch TV (TV)", "Use (Sink)"])[0], [1])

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
check("vise pokvarenih: imena, i TV (za njega ima majstora i zamene)", g.notes,
      ["The house is a mess: the sink, the tv and the toilet are broken." + SUFFIX])
check("nema nereda: nema napomene", (lead.house_mess(HOME), lead.guard(state(), HOME).notes), ({}, []))
# Igra nudi Hire/Replace samo uz pokvaren predmet (svi logovi 26-28.10), pa su i sami znak kvara.
check("hire i replace: pokvaren lavabo, jednom", lead.house_mess([HIRE_SINK, REPLACE_SINK])["broken"], ["sink"])
BURNT = {"id": "90:1", "action": "fire ReplaceBurntObject", "object": "Counter 01", "distance": 2.0}
check("izgorelo posle pozara je pokvareno", lead.house_mess([BURNT])["broken"], ["counter"])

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

print("\n== tanjir koji Sim stalno spusti: 3 pokusaja, pa se samo on preskace ==")
# Svaki tanjir je svoj predmet (prvi deo id-ja), kao u igri.
PLATES = [{"id": "5%d:1:0" % n, "action": "cleanup Dishes Aggregate", "object": "Food %s (empty plate)" % food,
           "distance": 3.0 - n} for n, food in enumerate(["Cereal", "MacNCheese", "Chips"])]
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
start = rules.game_minutes(state(time=["20:00", 2]))
brain.dish_tries = {"50": [2, start]}
moment = brain._moment(state(time=["20:00", 2], options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("posle 2 pokusaja tanjir je jos na spisku", "50:1:0" in ids(moment.shown), True)
brain.dish_tries = {"50": [3, start]}
moment = brain._moment(state(time=["20:10", 2], options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("posle 3 pokusaja: van spiska dok se ceka ishod, ostali tanjiri ostaju",
      (sorted(ids(moment.shown)), moment.notes[0].startswith("A chore that keeps getting dropped")),
      (["51:1:0", "52:1:0"], True))
messages = []
brain._check_dishes(state(time=["20:20", 2], options=HOME + PLATES), messages)
check("20 min: jos se ceka", (brain.dish_skip, messages), ({}, []))
brain._check_dishes(state(time=["20:30", 2], options=HOME + PLATES), messages)
check("30 min i tanjir je tu: preskace se sat od poslednjeg pokusaja", (brain.dish_skip, brain.dish_tries, len(messages)),
      ({"50": start + lead.DISH_SKIP_GAME_MINUTES}, {}, 1))
check("LUMI saznaje", "keeps dropping one chore" in brain.happened[-1], True)
moment = brain._moment(state(time=["20:40", 2], options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("preskocen tanjir nije na spisku, ostali jesu", sorted(i for i in ids(moment.shown) if i.startswith("5")),
      ["51:1:0", "52:1:0"])
brain._check_dishes(state(time=["21:00", 2], options=HOME + PLATES), messages)
moment = brain._moment(state(time=["21:00", 2], options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("posle sata: opet na spisku", "50:1:0" in ids(moment.shown), True)
brain.dish_tries = {"51": [1, start]}
brain._check_dishes(state(time=["20:05", 2], options=HOME + PLATES[:1]), messages)
check("tanjir je otisao: oprano, brojac se brise", brain.dish_tries, {})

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
check("popravlja, glad 40: ne pita se (zapoceto se zavrsava)",
      brain._moment(state(needs={"hunger": 40}, options=broken), fixing, [], False, 1000.0), None)
check("popravlja, glad 30: glad ima prag 35, prekida posao zbog hrane",
      brain._moment(state(needs={"hunger": 30}, options=broken), fixing, [], False, 1000.0).key, ("hunger", "task"))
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

print("\n== odrzavanje doma: popravke, pa tanjiri (najblizi prvi), pa bare ==")
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(options=HOME + [FIX_SINK, PUDDLE] + PLATES), ["sim-stand"], [], False, 1000.0)
check("pokvareno ide prvo", (moment.kind, ids(moment.shown), moment.must), ("chore", ["30:1"], True))
moment = brain._moment(state(options=HOME + [PUDDLE] + PLATES), ["sim-stand"], [], False, 1000.0)
check("pa tanjiri, najblizi prvi, mora da bira", (moment.kind, ids(moment.shown), moment.key, moment.must),
      ("chore", ["52:1:0", "51:1:0", "50:1:0"], "dishes", True))
CLEAN_WC = {"id": "70:1", "action": "toilet Clean", "object": "toiletC 02", "distance": 1.4}
CLEAN_SHOWER = {"id": "71:1", "action": "shower Clean", "object": "ShowerSC1x1 01", "distance": 1.3}
BOOKS = {"id": "72:1", "action": "bookshelf CleanUp", "object": "bookcaseWallSC1x1x2 01", "distance": 5.3}
TRASH = {"id": "73:1", "action": "Empty Trash", "object": "trashcan Indoor MedCapacity", "distance": 4.0}
CARRYING = {"id": "74:1", "action": "Collect Clean Dish", "object": "Food Cereal", "distance": 1.2}
DIRTY = [CLEAN_WC, CLEAN_SHOWER, BOOKS, TRASH]
check("ciscenje: WC, tus, police, kanta da; tanjir koji Sim vec nosi i tanjiri ne",
      ([lead.is_cleaning(o) for o in DIRTY], lead.is_cleaning(CARRYING), lead.is_cleaning(PLATES[0])),
      ([True] * 4, False, False))
moment = brain._moment(state(options=HOME + [PUDDLE] + DIRTY + PLATES[:1]), ["sim-stand"], [], False, 1000.0)
check("tanjiri pre ciscenja", moment.key, "dishes")
moment = brain._moment(state(options=HOME + [PUDDLE, CARRYING] + DIRTY), ["sim-stand"], [], False, 1000.0)
check("pa prljavo u kuci, mora da bira", (moment.key, sorted(ids(moment.shown)), moment.must),
      ("cleaning", ["70:1", "71:1", "72:1", "73:1"], True))
brain.dish_tries = {"73": [3, rules.game_minutes(state())]}
moment = brain._moment(state(options=HOME + DIRTY), ["sim-stand"], [], False, 1000.0)
check("kanta zadata 3 puta, a i dalje je tu: van spiska (nema vrtenja u krug)", "73:1" in ids(moment.shown), False)
brain.dish_tries = {}
moment = brain._moment(state(options=HOME + [PUDDLE]), ["sim-stand"], [], False, 1000.0)
check("pa bara", (moment.kind, ids(moment.shown), moment.key), ("chore", ["31:1"], "puddles"))
moment = brain._moment(state(needs={"hygiene": 15}, options=HOME + DIRTY), ["toilet Clean"], [], False, 1000.0)
check("cisti WC, higijena 15: prekida posao zbog potrebe",
      (moment.kind, moment.interrupt, moment.must), ("need", True, True))
brain.task = CLEAN_WC
moment = brain._moment(state(options=HOME + DIRTY), ["sim-stand"], [], False, 1000.0)
check("posle potrebe: nazad na WC", (moment.key, ids(moment.shown)), ("task", ["70:1"]))
moment = brain._moment(state(needs={"bladder": 15}, options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("potreba ispod 20 ide pre tanjira (WC 15 je od 26.11. ivica: samo WC)", (moment.kind, ids(moment.shown)), ("edge", ["5:50"]))
moment = brain._moment(state(options=HOME + PLATES), ["seating Sit", "tv-watch-comedy"], ["watch-passive"], False, 1000.0)
check("gleda TV, a tanjiri stoje: prekida se zbog tanjira", (moment.kind, moment.key), ("chore", "dishes"))

print("\n== posle svakog jela tanjir u sudoperu, i nista posle tanjira u istom redu ==")


def answer(brain, moment, steps):
    """LUMI-in odgovor na potez (bez API-ja)."""
    result = {"turn": LumiTurn(why="", steps=steps, names=[], say="Okay."), "shown": moment.shown}
    return brain._apply({"moment": moment, "happened": []}, result, state(options=brain.options),
                        ["sim-stand"], [], 1000.0, [])


brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
brain.options = HOME
free = lead.Moment("free", "why", [SNACK, TV], [])
sent = answer(brain, free, [1, 2])
check("brza uzina: posle nje nista u red, sledi tanjir", ([a["id"] for a in sent["actions"]], brain.meal_step),
      (["2:20:0"], "clean"))
brain.pending, brain.quiet_until = None, 0.0
moment = brain._moment(state(options=HOME + PLATES[:1]), ["sim-stand"], [], False, 1000.0)
check("pojeo: tanjir pre svega ostalog", (moment.key, ids(moment.shown)), ("meal-clean", ["50:1:0"]))
brain.options = HOME + PLATES
sent = answer(brain, lead.Moment("chore", "why", PLATES + [TV], [], must=True), [1, 4])
check("tanjir: posle njega nista u red (inace ga spusti), pokusaj se broji",
      ([a["id"] for a in sent["actions"]], brain.dish_tries["50"][0], brain.task["id"]), (["50:1:0"], 1, "50:1:0"))

print("\n== spavanje: od 23h krevet, nocu nema dremke ==")
NAP = {"id": "60:1", "action": "sofa Nap", "object": "sitLoveseatSC2x1 01", "distance": 3.0}
MIRROR = {"id": "61:1", "action": "mirror SelfPepTalk", "object": "mirror wall", "distance": 1.0}
night = HOME + [NAP, MIRROR]
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(time=["01:46", 2], needs={"energy": 39, "fun": 18}, options=night), ["sim-stand"], [], False, 1000.0)
check("pola 2 ujutru, energija 39: samo krevet, mora", (moment.kind, ids(moment.shown), moment.key, moment.must),
      ("chore", ["6:60"], "bed", True))
moment = brain._moment(state(time=["23:30", 2], needs={"energy": 60, "bladder": 40, "hygiene": 30}, options=night),
                       ["sim-stand"], [], False, 1000.0)
check("pre spavanja WC i tus kad trebaju, pa krevet", ids(moment.shown), ["5:50", "3:30", "6:60"])
moment = brain._moment(state(time=["23:30", 2], needs={"energy": 90}, options=night), ["sim-stand"], [], False, 1000.0)
check("odmoran u 23:30: jos ne mora u krevet, ali dremke nema", (moment.kind, "60:1" in ids(moment.shown)), ("free", False))
moment = brain._moment(state(time=["22:00", 2], needs={"energy": 40}, options=night), ["sim-stand"], [], False, 1000.0)
check("22h: jos nije vreme za krevet, dremke nema (noc je)", (moment.kind, "60:1" in ids(moment.shown)), ("free", False))
moment = brain._moment(state(time=["14:00", 2], needs={"energy": 40}, options=night), ["sim-stand"], [], False, 1000.0)
check("danju dremka ostaje", "60:1" in ids(moment.shown), True)
moment = brain._moment(state(time=["01:46", 2], needs={"energy": 39}, options=night + PLATES), ["sim-stand"], [], False, 1000.0)
check("nocu tanjiri pre kreveta (kuca pre svega, odluka 2026-10-28)", moment.key, "dishes")
moment = brain._moment(state(time=["01:46", 2], needs={"energy": 39}, options=night),
                       ["seating Sit", "tv-watch-comedy"], ["watch-passive"], False, 1000.0)
check("gleda TV u pola 2: prekida se zbog kreveta", moment.key, "bed")

print("\n== pokvareno pre svega: pre tanjira od jela, pre zapocetog ciscenja, pre kreveta ==")
FIX_FRIDGE = {"id": "80:1", "action": "object Repair Fridge", "object": "fridgeLOW 01", "distance": 2.0}
HIRE_FRIDGE = {"id": "80:2", "action": "object Hire Repair Service", "object": "fridgeLOW 01", "distance": 2.0}
broken_fridge = HOME + [FIX_FRIDGE, HIRE_FRIDGE] + PLATES[:1] + [CLEAN_WC]
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
brain.meal_step = "clean"
moment = brain._moment(state(time=["23:43", 5], needs={"energy": 60}, options=broken_fridge), ["sim-stand"], [], False, 1000.0)
check("frizider pokvaren posle vecere u 23:43 (proba): prvo majstor, ne tanjir ni krevet",
      (moment.key, ids(moment.shown)), ("repair", ["80:2"]))
brain.task = CLEAN_WC
moment = brain._moment(state(options=broken_fridge), ["sim-stand"], [], False, 1000.0)
check("pokvari se dok cisti WC: prvo popravka", moment.key, "repair")
brain.hired["80"] = rules.game_minutes(state())
moment = brain._moment(state(options=broken_fridge), ["sim-stand"], [], False, 1000.0)
check("majstor pozvan: nazad na zapoceto ciscenje", (moment.key, ids(moment.shown)), ("task", ["70:1"]))
brain.task = None
moment = brain._moment(state(options=broken_fridge), ["sim-stand"], [], False, 1000.0)
check("pa tanjir od jela", moment.key, "meal-clean")
brain.task = FIX_SINK
moment = brain._moment(state(options=HOME + [FIX_SINK, PUDDLE]), ["sim-stand"], [], False, 1000.0)
check("zapoceta popravka se zavrsava pre druge", (moment.key, ids(moment.shown)), ("task", ["30:1"]))

print("\n== pokvareno: LUMI bira popravku, majstora ili zamenu; izgorelo samo zamena ==")
REPLACE_FRIDGE = {"id": "80:3", "action": "object ReplaceBrokenObject", "object": "fridgeLOW 01", "distance": 2.0}
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(options=HOME + [FIX_FRIDGE, HIRE_FRIDGE, REPLACE_FRIDGE, FIX_SINK, REPLACE_SINK]),
                       ["sim-stand"], [], False, 1000.0)
check("frizider: majstor ili zamena (sam ne - struja); lavabo: popravka ili zamena",
      (moment.key, sorted(ids(moment.shown))), ("repair", ["30:1", "30:3", "80:2", "80:3"]))
moment = brain._moment(state(options=HOME + [BURNT] + PLATES[:1]), ["sim-stand"], [], False, 1000.0)
check("izgoreo pult: zamena pre tanjira", (moment.key, ids(moment.shown)), ("repair", ["90:1"]))
check("zamena se ne vodi kao zapocet posao (gotova je odmah)", lead.is_chore(REPLACE_FRIDGE), False)

print("\n== hrana samo kad je gladan ==")
food = HOME + [SALAD, MEAL]
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(time=["21:33", 2], needs={"hunger": 85}, options=food), ["sim-stand"], [], False, 1000.0)
check("sit u 21:33 (proba: druga vecera): nema kuvanja ni uzine, skuvano jelo ostaje",
      [i for i in ids(moment.shown) if i in ("2:20:0", "11:3", "40:1")], ["40:1"])
moment = brain._moment(state(time=["15:00", 2], needs={"hunger": 60}, options=food), ["sim-stand"], [], False, 1000.0)
check("glad 60 van obroka: nema hrane", "11:3" in ids(moment.shown), False)
moment = brain._moment(state(time=["18:30", 2], needs={"hunger": 60}, options=food), ["sim-stand"], [], False, 1000.0)
check("glad 60 u vreme vecere: hrana se nudi", "11:3" in ids(moment.shown), True)
moment = brain._moment(state(time=["15:00", 2], needs={"hunger": 45}, options=food), ["sim-stand"], [], False, 1000.0)
check("glad 45: hrana se nudi uvek", ("11:3" in ids(moment.shown), "2:20:0" in ids(moment.shown)), (True, True))
moment = brain._moment(state(needs={"hunger": 30}, options=HOME + PLATES), ["sim-stand"], [], False, 1000.0)
check("glad 30 i prljavi tanjiri: prvo jelo, ne tanjiri (prag gladi 35)", moment.kind, "free")

print("\n== obrok je pravo jelo, i ne isto dva puta zaredom ==")
SPAGHETTI = dict(SALAD, id="11:4", action=SALAD["action"].replace("GardenSalad", "Spaghetti"))
meals = HOME + [SALAD, SPAGHETTI, MEAL]
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)


def food_ids(moment):
    return sorted(i for i in ids(moment.shown) if i in ("2:20:0", "11:3", "11:4", "40:1"))


moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 34}, options=meals), ["sim-stand"], [], False, 1000.0)
check("vecera, glad 34 (proba: cereal): samo kuvanje i skuvano, bez uzine", food_ids(moment), ["11:3", "11:4", "40:1"])
moment = brain._moment(state(time=["15:00", 3], needs={"hunger": 30}, options=meals), ["sim-stand"], [], False, 1000.0)
check("van obroka, glad 30: isto samo kuvanje", "2:20:0" in ids(moment.shown), False)
moment = brain._moment(state(time=["15:00", 3], needs={"hunger": 45}, options=meals), ["sim-stand"], [], False, 1000.0)
check("izmedju obroka, glad 45: uzina se nudi", "2:20:0" in ids(moment.shown), True)
moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 8}, options=meals), ["sim-stand"], [], False, 1000.0)
check("ivica gladi (8): uzina ostaje, brzo resava", "2:20:0" in ids(moment.shown), True)
moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 34}, options=HOME + [MEAL]), ["sim-stand"], [], False, 1000.0)
check("nema kuvanja na spisku: uzina ostaje (ne ostaje gladan)", "2:20:0" in ids(moment.shown), True)
brain.cook_blocked_until = 2000.0
moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 34}, options=meals), ["sim-stand"], [], False, 1000.0)
check("kuvanje je propalo: uzina ostaje", "2:20:0" in ids(moment.shown), True)
brain.cook_blocked_until = 0.0
check("ime jela: kuvano i uzina", (lead.meal_key(SALAD), lead.meal_key(SNACK), lead.meal_key(MEAL)), ("GardenSalad", "Cereal", None))
brain.meals.extend(["GardenSalad"])
moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 34}, options=meals), ["sim-stand"], [], False, 1000.0)
check("jeo salatu prosli put: salate nema, spagete i skuvano jelo ostaju", food_ids(moment), ["11:4", "40:1"])
brain.meals.extend(["Spaghetti"])
moment = brain._moment(state(time=["18:09", 3], needs={"hunger": 34}, options=HOME + [SALAD, SPAGHETTI]), ["sim-stand"], [], False, 1000.0)
check("jeo sve sto ima: nista se ne krije (ne ostaje gladan)", food_ids(moment), ["11:3", "11:4"])
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
brain.options = HOME + [SALAD]
answer(brain, lead.Moment("free", "why", [SALAD, TV], []), [1])
check("izabrano jelo se pamti", list(brain.meals), ["GardenSalad"])

print("\n== korak B: blokirano sa razlogom ne ide LUMI-ju ==")
TV_UNLOCK = {"id": "1:15", "action": "television Unlocking UnlockFor Everyone", "object": "tvSurfaceLOW1x1 01",
             "distance": 1.8}
brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)
moment = brain._moment(state(options=HOME + [TV_UNLOCK]), ["sim-stand"], [], False, 1000.0)
check("zakljucavanje TV-a nije na spisku", "1:15" in ids(moment.shown), False)

print("\n== korak B: kucni red iz kataloga, rezerva za nepoznato, domaci ==")
import dataclasses  # noqa: E402

from simsbot import situations  # noqa: E402

FIX_TOILET = {"id": "34:1", "action": "object Repair Toilet", "object": "toiletC 02", "distance": 1.2}
CLEAN_WC = {"id": "35:1", "action": "toilet Clean", "object": "toiletC 03", "distance": 1.5}
TRASH_CAN = {"id": "36:1", "action": "trashcan Empty Trash", "object": "trashcanIndoor 01", "distance": 2.5}
LAMP_TOUCH = {"id": "44:1", "action": "lamp Touch", "object": "lampTable 01", "distance": 2.0}
HOMEWORK = {"id": "45:1", "action": "homework DoHomework", "object": "Homework Teen", "distance": 0.5}
ODD_LAMP = {"id": "44", "object": "lampTable 01", "obj_type": "object_lamp", "states": ["Test_Weird"]}
BROKEN_FAR = {"id": "30", "object": "sinkPedC 01", "obj_type": "object_sink", "states": ["Test_Broken"]}


def new_brain():
    return lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)


def moment_for(house=(), options=(), brain=None, **fields):
    brain = brain or new_brain()
    brain.options = list(options)
    return brain._moment(state(options=list(options), house=list(house), **fields), ["sim-stand"], [], False, 1000.0)


def second_moment_key(house=(), options=(), **fields):
    brain = new_brain()
    first = moment_for(house, options, brain, **fields)
    brain._mark(first, state(options=list(options), house=list(house), **fields), 1000.0)
    second = moment_for(house, options, brain, **fields)
    return second.key if second is not None else None


def order_walk():
    """Sve situacije odjednom: kljuc poteza, pa se njegove radnje sklone - i tako redom."""
    brain = new_brain()
    brain.meal_step, brain.task = "eat", FIX_TOILET
    options = [MEAL, FIX_TOILET, FIX_SINK, LAMP_TOUCH, CLEAN_WC] + PLATES + [TRASH_CAN, PUDDLE, HOMEWORK, BED]
    fields = {"time": ["17:00", 2], "jobs": school(), "house": [ODD_LAMP]}
    keys = []
    for _ in range(15):
        moment = moment_for(fields["house"], options, brain, **{k: v for k, v in fields.items() if k != "house"})
        if moment is None or moment.kind != "chore":
            if fields["time"][0] == "17:00":
                fields.update(time=["23:30", 2], needs={"energy": 60})
                continue
            break
        keys.append(moment.key)
        if fields["time"][0] == "23:30":
            break
        brain._mark(moment, state(options=options, **fields), 1000.0)
        if moment.key == "meal-clean":
            brain.meal_step = None          # kao posle LUMI-inog izbora (_apply)
            continue
        if keys.count("task") == 1 and moment.key == "task":
            brain.task = CLEAN_WC           # popravka gotova, sledi zapoceto ciscenje
        options = [o for o in options if o not in moment.shown]
    return keys


check("ceo kucni red iz kataloga", order_walk(),
      ["meal-eat", "task", "repair", "unknown:44:Test_Weird", "task", "meal-clean", "dishes", "cleaning", "puddles",
       "homework", "bed"])
moment = moment_for(house=[ODD_LAMP], options=PLATES[:1] + [LAMP_TOUCH])
check("nepoznato posle popravki, pre tanjira", moment.key, "unknown:44:Test_Weird")
check("rezerva vidi sve sto igra nudi na predmetu", ids(moment.shown), ["44:1"])
moment = moment_for(house=[ODD_LAMP], options=[LAMP_TOUCH])
check("rezerva nije prinudna", (moment.key, moment.must), ("unknown:44:Test_Weird", False))
check("rezerva se pita jednom", second_moment_key(house=[ODD_LAMP], options=PLATES[:1] + [LAMP_TOUCH]), "dishes")
moment = moment_for(house=[ODD_LAMP], options=[TV])
check("predmet nestao: nema poteza sa praznim spiskom", moment.kind != "chore", True)
saved_catalog = situations.CATALOG
situations.CATALOG = tuple(dataclasses.replace(s, states=("Test_Broken",)) if s.key == "repair" else s
                           for s in situations.CATALOG)
check("pokvaren dalji predmet iz house ide u popravku",
      ids(moment_for(house=[BROKEN_FAR], options=[FIX_SINK, TV]).shown), ["30:1"])
situations.CATALOG = saved_catalog
moment = moment_for(options=[HOMEWORK, TV], time=["17:00", 2], jobs=school())
check("domaci na skolski dan pre 21h", (moment.key, ids(moment.shown)), ("homework", ["45:1"]))
check("domaci jednom dnevno", second_moment_key(options=[HOMEWORK, TV], time=["17:00", 2], jobs=school()), None)
check("domaci posle 21h ne", moment_for(options=[HOMEWORK, TV], time=["21:30", 2], jobs=school()).kind, "free")
check("domaci kad je slobodan dan ne",
      moment_for(options=[HOMEWORK, TV], time=["17:00", 2], jobs=school(day_off=True)).kind, "free")
brain = new_brain()
messages = []
brain.decide(state(options=[LAMP_TOUCH], house=[ODD_LAMP]))
brain.asked = None
brain.notices.clear()
moment_for(house=[ODD_LAMP], options=[LAMP_TOUCH], brain=brain)
moment_for(house=[ODD_LAMP], options=[LAMP_TOUCH], brain=brain)
check("upozorenje 'fali unos' jednom", brain.unknown_warned, {("object_lamp", "Test_Weird")})

print("\n== korak B: pokvaren predmet bez bezbednog izlaza ==")


def no_exit_moment():
    """Dva poteza sa pokvarenim TV-om (samo opasna popravka, Handiness 1): (koliko napomena 'no safe way', bilo 'repair')."""
    brain = new_brain()
    notes, repair = 0, False
    for _ in range(2):
        moment = moment_for(options=HOME + [FIX_TV], brain=brain, skills={"Handiness": 1})
        notes += sum("no safe way" in note for note in moment.notes)
        repair = repair or moment.key == "repair"
        brain._mark(moment, state(options=HOME + [FIX_TV]), 1000.0)   # LUMI je odgovorila na potez
    return notes, repair


check("bez izlaza: jedna napomena, nema poteza za popravku", no_exit_moment(), (1, False))

print("\n== korak B: popravke posle zavrsnog pregleda ==")
ODD_TV = {"id": "1", "object": "tvSurfaceLOW1x1 01", "obj_type": "object_tv", "states": ["Test_Weird"]}
moment = moment_for(house=[ODD_TV], options=[FIX_TV, TV], skills={"Handiness": 1})
check("rezerva ne nudi opasnu popravku", (moment.key, "1:11" in ids(moment.shown)), ("unknown:1:Test_Weird", False))
moment = moment_for(options=[HOMEWORK, BED, TV], time=["00:30", 3], jobs=school(), needs={"energy": 50})
check("posle ponoci krevet, ne domaci", moment.key, "bed")
brain = new_brain()
busy = brain._moment(state(options=HOME + [FIX_TV], skills={"Handiness": 1}), ["shower TakeShower"], [], False, 1000.0)
idle = moment_for(options=HOME + [FIX_TV], brain=brain, skills={"Handiness": 1})
check("napomena 'no safe way' ne propada dok je Sim zauzet",
      (busy is None or not any("no safe way" in n for n in busy.notes), any("no safe way" in n for n in idle.notes)),
      (True, True))
ODD_LAMP2 = dict(ODD_LAMP, id="46")
LAMP2_TOUCH = dict(LAMP_TOUCH, id="46:1")
check("deset istih lampi: jedan rezervni potez",
      second_moment_key(house=[ODD_LAMP, ODD_LAMP2], options=PLATES[:1] + [LAMP_TOUCH, LAMP2_TOUCH]), "dishes")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
