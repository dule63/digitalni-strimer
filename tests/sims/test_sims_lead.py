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
check("zalutala zagrada (proba 27.11: '...for everyone.}') se ne izgovara",
      [tidy_say(t) for t in ("Making mac and cheese for everyone.}", "{Cook} time.", "Snack [now].")],
      ["Making mac and cheese for everyone.", "Cook time.", "Snack now."])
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
      list(LumiTurn.model_fields), ["why", "steps", "names", "say", "look"])   # dan D: panel posle svega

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
# Proba 27.11: LUMI je napisala "Snuggle (David...)" a broj je bio Farhanov Snuggle - ista radnja je prosla kao pogodak.
SNUG = ["Snuggle (Farhan, Friendly, 3.0 m)", "Watch TV (TV)", "Snuggle (David, Friendly, 4.6 m)"]
check("ista radnja, druga osoba: ide po imenu osobe",
      resolve_steps([1], ["Snuggle (David, Friendly, 4.6 m)"], SNUG)[0], [3])
check("ista radnja, isti predmet: broj ostaje", resolve_steps([3], ["Snuggle (David, Friendly)"], SNUG)[0], [3])
check("ista radnja, drugi predmet (sporet/frizider): ide po predmetu",
      resolve_steps([1], ["Cook: Mac and Cheese, group meal (The YumCooker, stove)"],
                    ["Cook: Mac and Cheese, group meal (Crisponix, fridge)", "Cook: Mac and Cheese, group meal (The YumCooker, stove)"])[0], [2])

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
      ["The house is a mess: the sink, the tv and the toilet are broken. Fix it now."])   # WC je hitan (strim 3.12.)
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
      ["The house is a mess: the sink is broken and 2 dirty dishes are lying around. Fix it now."])   # tus je hitan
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
      (moment.key, ids(moment.shown)), ("emergency:80", ["80:2"]))   # hitno (strim 3.12.)
brain.task = CLEAN_WC
moment = brain._moment(state(options=broken_fridge), ["sim-stand"], [], False, 1000.0)
check("pokvari se dok cisti WC: prvo popravka", moment.key, "emergency:80")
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
      (moment.key, sorted(ids(moment.shown))), ("emergency:80", ["80:2", "80:3"]))   # frizider hitan, lavabo posle
moment = brain._moment(state(options=HOME + [BURNT] + PLATES[:1]), ["sim-stand"], [], False, 1000.0)
check("izgoreo pult: zamena pre tanjira", (moment.key, ids(moment.shown)), ("emergency:90", ["90:1"]))   # posle pozara: hitno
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
        if moment.key == "emergency:34":
            brain.task = CLEAN_WC           # hitna popravka WC-a gotova, sledi zapoceto ciscenje (strim 3.12.)
        options = [o for o in options if o not in moment.shown]
    return keys


check("ceo kucni red iz kataloga", order_walk(),
      ["emergency:34", "meal-eat", "repair", "unknown:44:Test_Weird", "task", "meal-clean", "dishes", "cleaning",
       "puddles", "homework", "bed"])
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

print("\n== korak C: vrata, razgovor, gost, ispracaj, prolaznik, Social ==")
CATS_C = {"7001": {"name": {"key": "0x00007001", "tokens": ["Friendly"]}, "parent": None},
          "7004": {"name": {"key": "0x00007004", "tokens": ["Mean"]}, "parent": None}}


def person_c(pid, name, household=False, here="house", service=False, at_door=False, friendship=20.0, **extra):
    row = {"id": pid, "name": name, "household": household, "here": here, "service": service, "at_door": at_door,
           "age": "ADULT", "friendship": friendship, "romance": 0.0, "bits": [], "asleep": False, "room": 3,
           "trouble": [], "with_us": False}
    row.update(extra)
    return row


def on_person(pid, oid, action, name, category=None):
    option = {"id": "%s:%s" % (pid, oid), "action": action, "object": name, "target": "other", "person": pid,
              "obj_type": "sim", "distance": 2.0}
    if category:
        option["category"] = category
    return option


DAVID_C = person_c("901", "David Rogers", household=True)
DAVID_TALKING = dict(DAVID_C, with_us=True)
MIA_AT_DOOR = person_c("902", "Mia Moon", here="lot", at_door=True)
MIA_INSIDE = person_c("902", "Mia Moon")
MAID_C = person_c("903", "Maid Jones", service=True)
WALKER_C = person_c("904", "Walker Lee", here="street")
GREET_MIA = on_person("902", "1:0", "social Greet Neighbor", "Mia Moon")
CHAT_MIA = on_person("902", "2:0", "mixer social Chat targeted Friendly", "Mia Moon", "7001")
GOODBYE_MIA = on_person("902", "3", "ask toLeaveLot", "Mia Moon")
CHAT_DAVID = on_person("901", "9501:0", "mixer social Chat targeted Friendly", "David Rogers", "7001")
GOODBYE_DAVID = on_person("901", "9590:0", "mixer social SayGoodbye", "David Rogers", "7001")
PHONE_CHAT = {"id": "phone:1:0", "action": "phone Picker Chat", "object": "phone", "source": "phone", "distance": 0.0}
PHONE_SERVICES = {"id": "phone:5:4", "action": "phone PickServices Start Services", "object": "phone",
                  "source": "phone", "distance": 0.0}
EAT_MEAL = {"id": "15:1", "action": "generic consume food", "object": "Food Homestyle MacNCheese", "distance": 1.0}
PLATE_C = {"id": "32:9", "action": "cleanup Dishes Aggregate", "object": "Food Cereal (empty plate)", "distance": 2.0}
FIX_STOVE_C = {"id": "33:1", "action": "object Repair Sink", "object": "sinkPedC 01", "distance": 2.0}
MEAN_FROM_DAVID = {"from": "901", "action": "mixer social Insult Mean", "category": "7004"}
MIXERS_C = [on_person("901", "%d:%d" % (9000 + i, i), "mixer social Friendly%02d" % i, "David Rogers", "7001")
            for i in range(80)]


def moment_c(options=(), doing=("sim-stand",), queue=(), brain=None, **fields):
    brain = brain or new_brain()
    brain.options = list(options)
    fields.setdefault("categories", CATS_C)
    fields["needs"] = dict({"social": 80}, **fields.get("needs", {}))
    return brain._moment(state(options=list(options), **fields), list(doing), list(queue), False, 1000.0)


def mark_c(brain, moment, **fields):
    fields.setdefault("categories", CATS_C)
    brain._mark(moment, state(options=brain.options, **fields), 1000.0)


m = moment_c([GREET_MIA, EAT_MEAL], people=[MIA_AT_DOOR], time=["15:00", 2], brain=(lambda b: (setattr(b, "meal_step", "eat"), b)[1])(new_brain()))
check("vrata pre skuvanog jela", (m.key, m.must, ids(m.shown)), ("door:902:2", True, [GREET_MIA["id"]]))
check("vrata i kad je glad ispod poda", moment_c([GREET_MIA, SNACK], people=[MIA_AT_DOOR], needs={"hunger": 25},
                                                time=["15:00", 2]).key, "door:902:2")
check("sigurnosna mreza ispred vrata", moment_c([GREET_MIA, TOILET], people=[MIA_AT_DOOR], needs={"bladder": 3}).kind, "edge")
check("vrata ne prekidaju tus", moment_c([GREET_MIA], doing=["Shower TakeShower Passive"], people=[MIA_AT_DOOR]), None)
check("vrata prekidaju kuvanje", (lambda mm: (mm.key, mm.interrupt))(
    moment_c([GREET_MIA], doing=["stove Cook Passive"], people=[MIA_AT_DOOR], time=["15:00", 2])), ("door:902:2", True))
brain = new_brain()
first = moment_c([GREET_MIA, TV], people=[MIA_AT_DOOR], time=["15:00", 2], brain=brain)
mark_c(brain, first, people=[MIA_AT_DOOR], time=["15:00", 2])
check("vrata se pitaju jednom", moment_c([GREET_MIA, TV], people=[MIA_AT_DOOR], time=["15:00", 2], brain=brain).kind, "free")
# Proba 27.11: "Invite In" je zadat, ali ga je igra izbacila (Ervin je sam poceo da prica sa Davidom);
# Summer je stajala na vratima sat vremena, a vrata se vise nisu pitala.
check("gost i dalje na vratima posle 10 min: jos ne",
      moment_c([GREET_MIA, TV], people=[MIA_AT_DOOR], time=["15:10", 2], brain=brain).kind, "free")
again = moment_c([GREET_MIA, CHAT_DAVID, TV], doing=["sim BeAffectionate", "sim Chat"], people=[MIA_AT_DOOR, DAVID_TALKING],
                 talk={"with": ["901"], "incoming": []}, time=["15:25", 2], brain=brain)
check("gost i dalje na vratima posle 25 min: opet vrata, pre razgovora sa Davidom, prekida razgovor",
      (again.key, again.interrupt, ids(again.shown)), ("door:902:2", True, [GREET_MIA["id"]]))
check("vrata uvek prekidaju ono sto Sim radi (osim tusa, sna...)",
      moment_c([GREET_MIA, TV], doing=["sim Chat"], people=[MIA_AT_DOOR], time=["15:00", 2]).interrupt, True)

print("\n== telefon: policija i vatrogasci samo kad treba (proba 27.11: poziv policiji umesto upoznavanja) ==")
POLICE = {"id": "phone:31:0", "action": "phone Burglar CallPolice", "object": "phone", "source": "phone", "distance": 0.0}
FIRE_CALL = {"id": "phone:32:0", "action": "phone CallFirefighter", "object": "phone", "source": "phone", "distance": 0.0}
plain = ids(moment_c([POLICE, FIRE_CALL, TV]).shown)
check("bez provalnika i pozara: nema poziva policiji ni vatrogascima", (POLICE["id"] in plain, FIRE_CALL["id"] in plain),
      (False, False))
TALK = {"with": ["901"], "incoming": []}
m = moment_c([CHAT_DAVID, PLATE_C], people=[DAVID_TALKING], talk=TALK, time=["17:20", 2])
check("razgovor: David je zapricao", (m.key, m.kind, m.must), ("talk:901:17", "talk", True))
m = moment_c([CHAT_DAVID, GOODBYE_DAVID, TV], doing=["Food Eat Passive"], people=[DAVID_TALKING], talk=TALK,
             time=["17:20", 2])
check("razgovor dok jede: samo mikseri, bez prekida",
      (m.interrupt, all(o.get("category") for o in m.shown), any("keep eating" in n for n in m.notes)), (False, True, True))


def third_talk_moment():
    brain = new_brain()
    for _ in range(2):
        mm = moment_c([CHAT_DAVID, GOODBYE_DAVID], people=[DAVID_TALKING], talk=TALK, time=["17:20", 2], brain=brain)
        mark_c(brain, mm, people=[DAVID_TALKING], talk=TALK, time=["17:20", 2])
        moment_c([CHAT_DAVID, GOODBYE_DAVID], people=[DAVID_C], talk={"with": [], "incoming": []}, time=["17:30", 2],
                 brain=brain)
    return moment_c([CHAT_DAVID, GOODBYE_DAVID], people=[DAVID_TALKING], talk=TALK, time=["17:40", 2], brain=brain)


m = third_talk_moment()
check("treci put u satu: kratko, nije prinudno", (m.must, m.shown[0]["id"], any("briefly" in n for n in m.notes)),
      (False, GOODBYE_DAVID["id"], True))
brain = new_brain()
brain.meal_step = "clean"
brain.talk_ours.add("901")
m = moment_c([CHAT_DAVID, PLATE_C], doing=["sim Chat"], people=[DAVID_TALKING], talk=TALK, brain=brain)
check("razgovor traje: tanjir ceka", (m.kind, PLATE_C["id"] in ids(m.shown), any("wrap up" in n for n in m.notes)),
      ("talk", False, True))


def wrap_after_exchanges(n):
    brain = new_brain()
    brain.meal_step = "clean"
    brain.talk_ours.add("901")
    for _ in range(n):
        mm = moment_c([CHAT_DAVID, GOODBYE_DAVID, PLATE_C], doing=["sim Chat"], people=[DAVID_TALKING], talk=TALK,
                      brain=brain)
        mark_c(brain, mm, people=[DAVID_TALKING], talk=TALK)
    mm = moment_c([CHAT_DAVID, GOODBYE_DAVID, PLATE_C], doing=["sim Chat"], people=[DAVID_TALKING], talk=TALK, brain=brain)
    return mm.must, ids(mm.shown)


check("posle 4 razmene uz posao: Sim ode na posao, bez Goodbye (strim 3.12.)", wrap_after_exchanges(4), (True, [PLATE_C["id"]]))
check("posle 3 razmene jos nije", wrap_after_exchanges(3)[0], False)
check("razgovor bez posla koji ceka: nije prinudan", (lambda b: (b.talk_ours.add("901"), moment_c(
    [CHAT_DAVID, GOODBYE_DAVID], doing=["sim Chat"], people=[DAVID_TALKING], talk=TALK, brain=b))[1])(new_brain()).must,
      False)
brain = new_brain()
brain.meal_step = "clean"
m = moment_c([PLATE_C, CHAT_MIA], people=[MIA_INSIDE], brain=brain)
check("gost u kuci: tanjir ceka", (m.key, any("guest is here" in n for n in m.notes)), ("host:902", True))
check("gost u kuci: popravka ceka", moment_c([FIX_STOVE_C, CHAT_MIA], people=[MIA_INSIDE]).key, "host:902")
brain = new_brain()
brain.meal_step = "clean"
check("sobarica u kuci: tanjir se radi", moment_c([PLATE_C], people=[MAID_C], brain=brain).key, "meal-clean")
check("ukucanin u kuci: popravka se radi", moment_c([FIX_STOVE_C, CHAT_DAVID], people=[DAVID_C]).key, "repair")
m = moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["01:00", 3])
check("ispracaj u 1h je prinudan", (m.key, m.must, ids(m.shown)), ("guest-leave:902", True, [GOODBYE_MIA["id"]]))
check("ispracaj u 22h nije prinudan", moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["22:10", 3]).must, False)
check("ispracaj pred skolu", moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["06:30", 3],
                                      jobs=school(next_in=90, next_start="08:00", next_end="15:00")).key,
      "guest-leave:902")
check("popodne bez ispracaja", moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["15:00", 3]).key, "host:902")
brain = new_brain()
first = moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["01:00", 3], brain=brain)
mark_c(brain, first, people=[MIA_INSIDE], time=["01:00", 3])
check("ispracaj se ne pita na svakom stanju",
      moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["01:20", 3], brain=brain).kind, "free")
check("ispracaj opet posle 60 min",
      moment_c([GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], time=["02:05", 3], brain=brain).key, "guest-leave:902")


def events_after_two_states(**fields):
    brain = new_brain()
    fields.setdefault("categories", CATS_C)
    for _ in range(2):
        brain._notice(state(**fields), ["sim-stand"], [], False, 1000.0, [])
    return list(brain.happened)


check("prolaznik je dogadjaj jednom", events_after_two_states(people=[WALKER_C]), ["Walker Lee is walking past the house."])
check("zlo prema nama je dogadjaj", events_after_two_states(people=[DAVID_TALKING], name="Ervin Rogers",
                                                            talk={"with": ["901"], "incoming": [MEAN_FROM_DAVID]}),
      ["David was mean to Ervin."])
check("ukucanin u nevolji je dogadjaj", events_after_two_states(people=[dict(DAVID_C, trouble=["sick"])]), ["David is sick."])


def relationship_event(before, after):
    brain = new_brain()
    brain._notice(state(people=[dict(DAVID_C, bits=before)], name="Ervin Rogers"), ["sim-stand"], [], False, 1000.0, [])
    brain._notice(state(people=[dict(DAVID_C, bits=after)], name="Ervin Rogers"), ["sim-stand"], [], False, 1000.0, [])
    return list(brain.happened)


check("nov prijatelj je dogadjaj", relationship_event(["Friend"], ["Friend", "GoodFriends"]),
      ["Ervin and David are now GoodFriends."])
check("bez promene nema dogadjaja", relationship_event(["Friend"], ["Friend"]), [])
check("tehnicke oznake odnosa nisu dogadjaj", relationship_event(["Friend"], ["Friend", "SocialContext Casual",
                                                                            "SpecialBits Greeted", "has met"]), [])

print("\n== proba 27.11: ukucanin stize kuci, prolaznici, crveno druzenje ==")


def events_over(*rows_per_state, times=None):
    brain = new_brain()
    for i, rows in enumerate(rows_per_state):
        clock = (times or [])[i] if times else "15:00"
        brain._notice(state(people=list(rows), time=[clock, 3], categories=CATS_C, name="David Rogers"),
                      ["sim-stand"], [], False, 1000.0, [])
    return list(brain.happened)


ERVIN_HOME = person_c("903", "Ervin Rogers", household=True, here="house")
check("ukucanin stigao kuci: dogadjaj", events_over([], [ERVIN_HOME]), ["Ervin just came home."])
check("ukucanin je tu od pocetka: nista", events_over([ERVIN_HOME], [ERVIN_HOME]), [])
check("ode i vrati se: opet", events_over([], [ERVIN_HOME], [], [ERVIN_HOME]), ["Ervin just came home.", "Ervin just came home."])
WALKERS = [person_c(str(960 + i), "Walker%d Lee" % i, here="street") for i in range(5)]
check("pet prolaznika u satu: jedan red, najvise dva imena",
      events_over([WALKERS[0], WALKERS[1]], WALKERS, times=["15:00", "15:20"]),
      ["Walker0 Lee and Walker1 Lee are walking past the house."])
check("novi prolaznik posle sat vremena: nov red",
      events_over([WALKERS[0]], [WALKERS[0], WALKERS[1]], [WALKERS[2]], times=["15:00", "15:30", "16:10"]),
      ["Walker0 Lee is walking past the house.", "Walker2 Lee is walking past the house."])

STARGAZE = ["generic Stargaze", "Solo Stargazing"]
m = moment_c([TV, CHAT_DAVID, PHONE_CHAT], doing=STARGAZE, needs={"social": 22}, people=[DAVID_C])
check("crveno druzenje (ispod 35), neko je tu, Sim radi nesto svoje: potez za druzenje",
      (m.kind if m else None, m.key if m else None, m.must if m else None, ids(m.shown)[:2] if m else None),
      ("need", ("social", "very low" if 22 < 20 else "low"), False, [CHAT_DAVID["id"], "phone:1:0"]))
brain = new_brain()
first = moment_c([TV, CHAT_DAVID], doing=STARGAZE, needs={"social": 22}, people=[DAVID_C], brain=brain)
mark_c(brain, first, needs={"social": 22}, people=[DAVID_C])
check("druzenje se ne pita na svakom stanju",
      moment_c([TV, CHAT_DAVID], doing=STARGAZE, needs={"social": 22}, people=[DAVID_C], brain=brain), None)
check("crveno druzenje bez ikoga i bez telefona: nista",
      moment_c([TV], doing=STARGAZE, needs={"social": 22}), None)
check("druzenje 50: nista", moment_c([TV, CHAT_DAVID], doing=STARGAZE, needs={"social": 50}, people=[DAVID_C]), None)
m = moment_c([CHAT_DAVID, PHONE_CHAT, TV], needs={"social": 5}, people=[DAVID_C])
check("Social na ivici: prinudno druzenje", (m.kind, m.must, ids(m.shown)), ("need", True, [CHAT_DAVID["id"], "phone:1:0"]))
check("Social nizak: napomena", any(n.startswith("Social is low") for n in moment_c([CHAT_DAVID, TV], needs={"social": 25},
                                                                                     people=[DAVID_C]).notes), True)
check("Social nizak bez radnji za druzenje: bez napomene", any(n.startswith("Social is low") for n in moment_c(
    [TV], needs={"social": 25}).notes), False)
check("80 miksera: popravka ostaje na slobodnom spisku",
      FIX_STOVE_C["id"] in ids(moment_c(MIXERS_C + [FIX_STOVE_C], people=[MIA_INSIDE, DAVID_C]).shown), True)
check("80 miksera: na spisku najvise 8 za Davida",
      len([o for o in moment_c(MIXERS_C + [TV], people=[DAVID_C]).shown if o.get("person") == "901"]), 8)
brain = new_brain()
m = moment_c([FIX_TV, PHONE_SERVICES, TV], skills={"Handiness": 1}, brain=brain)
check("pokvaren TV, jedini izlaz telefon: potez za majstora", (m.key, ids(m.shown)), ("repair", ["phone:5:4"]))
brain.options = [FIX_TV, PHONE_SERVICES, TV]
answer(brain, m, [1])
check("majstor preko telefona pozvan: ne zove se opet", moment_c([FIX_TV, PHONE_SERVICES, TV], skills={"Handiness": 1},
                                                                brain=brain).key != "repair", True)

print("\n== korak C: zivot sa ukucaninom ==")
import tempfile  # noqa: E402
from simsbot.memory import LifeMemory  # noqa: E402

BED_MINE = {"id": "40:1", "action": "bed sleep", "object": "bedTwin 01", "bed_owner": "self", "distance": 3.0}
BED_FREE_C = {"id": "41:1", "action": "bed sleep", "object": "bedTwin 02", "distance": 4.0}
BED_DAVID_C = {"id": "42:1", "action": "bed sleep", "object": "bedDouble 01", "bed_owner": "901", "distance": 5.0}
BED_FREE_40 = {"id": "40:1", "action": "bed sleep", "object": "bedTwin 01", "distance": 3.0}
BED_OTHER_41 = {"id": "41:1", "action": "bed sleep", "object": "bedTwin 02", "distance": 4.0}
TOILET_USED = dict(TOILET, used_by=["901"])
SHOWER_USED = dict(SHOWER, used_by=["901"])
SERVE_DAVIDS_MEAL = {"id": "50:1", "action": "generic consume food", "object": "Food Homestyle MacNCheese",
                     "distance": 2.0}
SERVE_SPOILED = {"id": "51:1", "action": "generic consume food", "object": "Food Cereal (spoiled)", "distance": 2.0}
EXTINGUISH_DAVID = on_person("901", "7:0", "fire ExtinguishSim", "David Rogers")
NIGHT = {"time": ["23:30", 2], "needs": {"energy": 60}}

m = moment_c([BED_MINE, BED_FREE_C, BED_DAVID_C], people=[DAVID_C], **NIGHT)
check("samo moj krevet", (m.key, ids(m.shown)), ("bed", [BED_MINE["id"]]))


def remembered_bed_after_sleep(bed):
    folder = Path(tempfile.mkdtemp())
    brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0,
                          memory=LifeMemory(folder / "lumi_life.json"))
    mm = moment_c([bed], brain=brain, **NIGHT)
    brain.options = [bed]
    answer(brain, mm, [1])
    return LifeMemory(folder / "lumi_life.json").own_bed


check("bez vlasnika: prvi krevet se pamti", remembered_bed_after_sleep(BED_FREE_C), "41")


def moment_with_memory(own_bed, options, **fields):
    memory = LifeMemory(None)
    memory.own_bed = own_bed
    brain = lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0, memory=memory)
    return moment_c(options, brain=brain, **fields)


check("zapamcen krevet vazi posle restarta",
      ids(moment_with_memory("40", [BED_FREE_40, BED_OTHER_41], **NIGHT).shown), [BED_FREE_40["id"]])
check("zapamcen krevet nestao: ostali kreveti", ids(moment_with_memory("99", [BED_OTHER_41], **NIGHT).shown),
      [BED_OTHER_41["id"]])
check("tudji krevet nikad", BED_DAVID_C["id"] in ids(moment_c([BED_DAVID_C, TV], people=[DAVID_C]).shown), False)
check("zauzet tus ispada", SHOWER_USED["id"] in ids(moment_c([SHOWER_USED, TV], people=[DAVID_C]).shown), False)
check("zauzet WC na ivici ostaje", ids(moment_c([TOILET_USED], people=[DAVID_C], needs={"bladder": 3}).shown),
      [TOILET_USED["id"]])
m = moment_c([SALAD, SERVE_DAVIDS_MEAL], needs={"hunger": 40}, time=["18:00", 2], people=[DAVID_C])
check("Davidovo jelo umesto kuvanja", (ids(m.shown), any("fresh food" in n for n in m.notes)),
      ([SERVE_DAVIDS_MEAL["id"]], True))
check("pokvareno Davidovo jelo ne", SERVE_SPOILED["id"] in ids(moment_c([SALAD, SERVE_SPOILED], needs={"hunger": 40},
                                                                         time=["18:00", 2], people=[DAVID_C]).shown), False)
check("pokvareno jelo ne skida kuvanje", SALAD["id"] in ids(moment_c([SALAD, SERVE_SPOILED], needs={"hunger": 40},
                                                                     time=["18:00", 2], people=[DAVID_C]).shown), True)
# Proba 27.11: Ervin je svaki put kuvao samo za sebe (grupna porcija je ispadala kao duplikat istog imena).
SALAD_GROUP = dict(SALAD, id="11:9", action="fridge Cook PieMenu Lunch 8Servings Ingredients: Food Homestyle GardenSalad-Large")
LUNCH = dict(needs={"hunger": 40}, time=["13:00", 2])
m = moment_c([SALAD, SALAD_GROUP, TV], people=[DAVID_C], **LUNCH)
check("ukucanin kod kuce: samo grupna porcija", (SALAD["id"] in ids(m.shown), SALAD_GROUP["id"] in ids(m.shown)),
      (False, True))
# Proba 27.11 (4): sam je skuvao sersu za sve dok je David bio na poslu - ostatak se pokvario i bacen je.
m = moment_c([SALAD, SALAD_GROUP, TV], **LUNCH)
check("sam u kuci: samo porcija za jednog", (SALAD["id"] in ids(m.shown), SALAD_GROUP["id"] in ids(m.shown)), (True, False))
m = moment_c([SALAD, SALAD_GROUP, TV], people=[dict(DAVID_C, asleep=True)], **LUNCH)
check("ukucanin spava: porcija za jednog", (SALAD["id"] in ids(m.shown), SALAD_GROUP["id"] in ids(m.shown)), (True, False))
m = moment_c([SALAD, SALAD_GROUP, TV], people=[dict(DAVID_C, here="street")], **LUNCH)
check("ukucanin nije kod kuce: porcija za jednog", SALAD_GROUP["id"] in ids(m.shown), False)
m = moment_c([SALAD, TV], people=[DAVID_C], **LUNCH)
check("nema grupne porcije: ostaje porcija za jednog", SALAD["id"] in ids(m.shown), True)
m = moment_c([SALAD_GROUP, TV], **LUNCH)
check("sam, a ima samo grupna: ostaje", SALAD_GROUP["id"] in ids(m.shown), True)

print("\n== raznovrsnost: ista drustvena radnja sa istom osobom ne ponovo satima (proba 27.11: 'Enthuse About Cooking' 3x) ==")
ENTHUSE = on_person("901", "9601:0", "socials Targeted Friendly SimPreference Recent Likes Cooking", "David Rogers", "7001")
JOKE_D = on_person("901", "9602:0", "mixer social TellJoke", "David Rogers", "7002")
brain = new_brain()
first = moment_c([ENTHUSE, JOKE_D, TV], people=[DAVID_C], time=["13:00", 6], brain=brain)
pick = next(i for i, o in enumerate(first.shown, 1) if o["id"] == ENTHUSE["id"])
brain._apply({"moment": first, "happened": []},
             {"turn": LumiTurn(why="", steps=[pick], names=[], say="Cooking talk."), "shown": first.shown},
             state(options=brain.options, people=[DAVID_C], time=["13:00", 6]), ["sim-stand"], [], 1000.0, [])
brain.pending = None
later = moment_c([ENTHUSE, JOKE_D, TV], people=[DAVID_C], time=["15:00", 6], brain=brain)
check("dva sata kasnije: iste radnje sa Davidom nema, druge ima",
      (ENTHUSE["id"] in ids(later.shown), JOKE_D["id"] in ids(later.shown)), (False, True))
much_later = moment_c([ENTHUSE, JOKE_D, TV], people=[DAVID_C], time=["17:30", 6], brain=brain)
check("posle 4 sata opet sme", ENTHUSE["id"] in ids(much_later.shown), True)

print("\n== posle grupnog obroka: Call to Meal (proba 27.11: Ervin je jeo sam, David nije znao za hranu) ==")
CALL_MEAL = {"id": "52:1", "action": "Food CallToMeal", "object": "Food PlateFork Multi", "distance": 1.5}
GRAB_PLATE = {"id": "52:2", "action": "generic consume food", "object": "Food PlateFork Multi", "distance": 1.5}


def cooked_brain():
    b = new_brain()
    b.meal_step = "eat"
    return b


brain = cooked_brain()
m = moment_c([GRAB_PLATE, CALL_MEAL, TV], people=[DAVID_C], brain=brain, time=["19:30", 2])
check("skuvao za sve, David kod kuce: prvo poziv za sto", (m.key, m.must, ids(m.shown)),
      ("meal-call:52", True, [CALL_MEAL["id"]]))
mark_c(brain, m, people=[DAVID_C], time=["19:30", 2])
check("pozvao: sledece jede (ne zove opet)",
      moment_c([GRAB_PLATE, CALL_MEAL, TV], people=[DAVID_C], brain=brain, time=["19:35", 2]).key, "meal-eat")
check("David nije kod kuce: odmah jede",
      moment_c([GRAB_PLATE, CALL_MEAL, TV], brain=cooked_brain(), time=["19:30", 2]).key, "meal-eat")
check("David spava: odmah jede",
      moment_c([GRAB_PLATE, CALL_MEAL, TV], people=[dict(DAVID_C, asleep=True)], brain=cooked_brain(),
               time=["19:30", 2]).key, "meal-eat")
# Proba 29.11. 16:15: igra je Ervinu sama dala tanjir - poziv za sto ide i dok on vec jede.
m = moment_c([CALL_MEAL, TV], doing=["generic consume food", "seating Sit"], people=[DAVID_C],
             brain=cooked_brain(), time=["12:05", 2])
check("Ervin vec jede, David nije: poziv za sto ipak ide", (m.key if m else None, ids(m.shown) if m else None),
      ("meal-call:52", [CALL_MEAL["id"]]))
check("David vec jede: nema poziva",
      getattr(moment_c([GRAB_PLATE, CALL_MEAL, TV], people=[dict(DAVID_C, doing="generic consume food")],
                       brain=cooked_brain(), time=["19:30", 2]), "key", None), "meal-eat")
check("gost na vratima ostaje ispred poziva za sto",
      moment_c([GREET_MIA, CALL_MEAL, TV], people=[DAVID_C, MIA_AT_DOOR], brain=cooked_brain(), time=["15:00", 2]).key,
      "door:902:2")
check("bez skuvanog jela (meal_step None) nema poziva",
      getattr(moment_c([CALL_MEAL, TV], doing=["generic consume food", "seating Sit"], people=[DAVID_C],
                       time=["12:05", 2]), "key", None) == "meal-call:52", False)
check("u vreme obroka (12h, glad 50) poziv za sto ne ispada kao uzina",
      getattr(moment_c([CALL_MEAL, SALAD_GROUP, TV], doing=["generic consume food", "seating Sit"], people=[DAVID_C],
                       needs={"hunger": 50}, brain=cooked_brain(), time=["12:05", 2]), "key", None), "meal-call:52")
check("Ervin sit (glad 90) dok jede: poziv za sto i dalje ide",
      getattr(moment_c([CALL_MEAL, TV], doing=["generic consume food", "seating Sit"], people=[DAVID_C],
                       needs={"hunger": 90}, brain=cooked_brain(), time=["12:05", 2]), "key", None), "meal-call:52")

# Proba 29.11. 16:15: palacinke za sve su stajale na pultu, a u 19:30 je skuvao spagete za sve.
SERVING = {"id": "53:3", "action": "generic food Grab", "object": "Food PlateFork Multi", "distance": 3.0}
check("porcija sa serpe nije uzina", lead.is_snack(SERVING), False)
check("poziv za sto nije uzina", lead.is_snack(CALL_MEAL), False)
check("pokvarena serpa nisu ostaci", lead.is_leftovers(dict(SERVING, object="Food PlateFork Multi (spoiled)")), False)
brain = new_brain()
brain.group_dish = "PanFriedTilapia"
m = moment_c([SERVING, SALAD_GROUP, SALAD, SNACK, TV], people=[DAVID_C], needs={"hunger": 46}, brain=brain,
             time=["19:30", 2])
check("ostaci na pultu (19:30, glad 46): nema novog kuvanja ni uzine, porcija ostaje",
      (SERVING["id"] in ids(m.shown), any(lead.is_cooking(o) or lead.is_snack(o) for o in m.shown)), (True, False))
check("napomena kaze koje jelo ceka", any(n.startswith("Pan Fried Tilapia for everyone") for n in m.notes), True)
check("bez ostataka kuvanje ostaje",
      any(lead.is_cooking(o) for o in moment_c([SALAD_GROUP, SALAD, TV], people=[DAVID_C], needs={"hunger": 46},
                                                time=["19:30", 2]).shown), True)
m = moment_c([EXTINGUISH_DAVID, TV], people=[dict(DAVID_C, trouble=["fire"])])
check("David gori: gasi ga", (m.kind, ids(m.shown)), ("edge", [EXTINGUISH_DAVID["id"]]))
m = moment_c([TV, SNACK], people=[dict(DAVID_C, trouble=["hunger"])])
check("David gladan: napomena za grupni obrok", any("David is starving" in n for n in m.notes), True)
m = moment_c([SHOWER_USED, TOILET_USED, TV], people=[DAVID_C], needs={"bladder": 3, "hygiene": 30},
             jobs=school(next_in=20, next_start="08:00", next_end="15:00"), time=["07:40", 3])
check("jutro: tus zauzet ispada, WC na ivici ceka", (m.kind, ids(m.shown)), ("edge", [TOILET_USED["id"]]))

m = moment_c([dict(CHAT_DAVID), TV], people=[DAVID_C])
check("mikser na spisku nosi vrstu (za tekst 'Chat (David, Friendly)')",
      next(o for o in m.shown if o.get("category")).get("social_kind"), "friendly")

print("\n== C2: ciljevi, laksa verzija ==")


def tok(text):
    return {"tokens": [text]}


ASP = {"name": tok("Computer Whiz"), "milestone": tok("Technically Adept"),
       "objectives": [{"text": tok("Reach level 2 in Programming"), "done": True},
                      {"text": tok("Play games for 5 hours"), "done": False},
                      {"text": tok("Build a gaming rig"), "done": False}]}
WANTS_C = [tok("Talk to David"), tok("Watch TV")]
ASP_OBJ_1_TEXT, WANT_2_TEXT = "Play games for 5 hours", "Watch TV"


def goals_brain():
    return lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0,
                         memory=LifeMemory(None))


m = moment_c([TV], aspiration=ASP, wants=WANTS_C)
check("potez za ciljeve kad ih nema", (m.kind, m.must, [o["text"] for o in m.shown]),
      ("goals", False, ["Play games for 5 hours", "Build a gaming rig", "Talk to David", "Watch TV"]))
brain = goals_brain()
brain.meal_step = "clean"
check("ciljevi ne idu pre tanjira", moment_c([PLATE_C, TV], aspiration=ASP, wants=WANTS_C, brain=brain).key, "meal-clean")
check("bez aspiracije i zelja: slobodan potez", moment_c([TV]).kind, "free")


def goals_after_pick(ids_picked):
    brain = goals_brain()
    mm = moment_c([TV], aspiration=ASP, wants=WANTS_C, brain=brain)
    numbers = [next(i for i, o in enumerate(mm.shown, 1) if o["id"] == pick) for pick in ids_picked]
    sent = brain._apply({"moment": mm, "happened": []},
                        {"turn": LumiTurn(why="", steps=numbers, names=[], say="Goals!"), "shown": mm.shown},
                        state(options=[TV], aspiration=ASP, wants=WANTS_C), ["sim-stand"], [], 1000.0, [])
    return [g["text"] for g in brain.memory.goals], sent, brain


check("izbor se cuva", goals_after_pick(["goal:0", "goal:3"])[0], [ASP_OBJ_1_TEXT, WANT_2_TEXT])
check("ne vise od 2", len(goals_after_pick(["goal:0", "goal:1", "goal:2"])[0]), 2)
check("pseudo-radnja ne ide modu", goals_after_pick(["goal:0"])[1], None)
picked_brain = goals_after_pick(["goal:0", "goal:3"])[2]
m = moment_c([TV], aspiration=ASP, wants=WANTS_C, brain=picked_brain)
check("posle izbora: slobodan potez sa napomenom o ciljevima",
      (m.kind, next((n for n in m.notes if n.startswith("Your goals:")), None)),
      ("free", "Your goals: Play games for 5 hours; Watch TV. Wants right now: Talk to David, Watch TV. "
               "Mention them now and then; they never come before the house or your needs."))
brain = goals_brain()
first = moment_c([TV], aspiration=ASP, wants=WANTS_C, brain=brain)
mark_c(brain, first, aspiration=ASP, wants=WANTS_C)
check("ciljevi se pitaju jednom dnevno", moment_c([TV], aspiration=ASP, wants=WANTS_C, brain=brain).kind, "free")
done_asp = dict(ASP, objectives=[dict(o, done=True) for o in ASP["objectives"]])
check("cilj ispunjen: novi izbor", moment_c([TV], aspiration=done_asp, wants=WANTS_C[:1], time=["15:00", 3],
                                            brain=picked_brain).kind, "goals")

check("ciljevi ne kad je potreba niska", moment_c([TV], aspiration=ASP, wants=WANTS_C, needs={"hunger": 30}).kind, "free")

print("\n== pun WC se ne nudi (proba 27.11.) ==")
m = moment_c([TV, TOILET], needs={"bladder": 91})
check("besika 91: slobodan potez bez WC-a", (m.kind, ids(m.shown)), ("free", [TV["id"]]))
m = moment_c([TV, TOILET], needs={"bladder": 60})
check("besika 60: WC je na spisku", TOILET["id"] in ids(m.shown), True)
check("besika 3: sigurnosna mreza i dalje daje WC", ids(moment_c([TV, TOILET], needs={"bladder": 3}).shown), [TOILET["id"]])

print("\n== poziv u goste kad je Social nizak (proba 28.11.) ==")
INVITE_PHONE = {"id": "phone:9904:0", "action": "phone Picker Invite Over", "object": "phone", "source": "phone",
                "distance": 0.0}
m = moment_c([TV, INVITE_PHONE], people=[DAVID_C], needs={"social": 20}, time=["17:00", 2])
# Proba 29.11. 17:25: prozor za vise Simova zaglavio igru - za strim poziv telefonom ne ide LUMI-ju.
check("Social nizak: poziv u goste telefonom je iskljucen (ni na spisku ni u napomeni)",
      (INVITE_PHONE["id"] in ids(m.shown), any("Invite Over" in n for n in m.notes)), (False, False))
m = moment_c([TV, INVITE_PHONE], people=[DAVID_C], needs={"social": 20}, time=["23:30", 2])
check("kasno nocu: bez poziva u goste", any("Invite Over" in n for n in m.notes), False)
m = moment_c([TV, INVITE_PHONE], people=[DAVID_C], needs={"social": 80}, time=["17:00", 2])
check("Social pun: bez napomene", any("Invite Over" in n for n in m.notes), False)

print("\n== zabava pri dnu: prava zabava, ne prica sa Davidom (proba 28.11.) ==")
SNUGGLE_D = {"id": "901:9601:0", "action": "mixer social Snuggle", "object": "David", "person": "901",
             "target": "other", "category": "111", "distance": 1.0}
m = moment_c([SNUGGLE_D, TV], people=[DAVID_C], needs={"fun": 0, "social": 60})
# Proba 2.12.: zabava 0, a LUMI je izabrala tus - ispod FUN_EDGE_BELOW potez je prinudan, samo zabava.
check("Fun 0: samo zabava, prinudno, bez Snuggle", (m.kind, m.must, ids(m.shown)), ("need", True, [TV["id"]]))
check("Fun 0: napomena da prica ne puni zabavu", any("Talking does not fix Fun" in n for n in m.notes), True)
m = moment_c([SNUGGLE_D, TV], people=[DAVID_C], needs={"fun": 0, "social": 20})
check("Fun 0 i Social nizak: druzenje ostaje", SNUGGLE_D["id"] in ids(m.shown), True)
TOILET_D = {"id": "5:50", "action": "toilet-use-sitting", "object": "toiletC 02", "distance": 1.2}
m = moment_c([TV, TOILET_D], people=[DAVID_C], needs={"fun": 0, "social": 60, "bladder": 3})
check("Fun 0, ali WC na dnu: WC nije sklonjen", TOILET_D["id"] in ids(m.shown), True)
m = moment_c([SNUGGLE_D, TV], people=[DAVID_C], needs={"fun": 50, "social": 60})
check("Fun u redu: spisak kao pre", (SNUGGLE_D["id"] in ids(m.shown), any("Talking does not fix" in n for n in m.notes)),
      (True, False))
m = moment_c([SNUGGLE_D], people=[DAVID_C], needs={"fun": 0, "social": 60})
check("Fun 0 bez zabave na spisku: druzenje ostaje", SNUGGLE_D["id"] in ids(m.shown), True)

print("\n== radnja koje nema u meniju igre (dan D) ==")
TV_ID = TV["id"]
brain = new_brain()
brain.pending = {"batch": 5, "texts": ["Watch TV"], "at": 1000.0}
notes = []
brain._confirm(state(last_batch={"batch": 5, "results": [
    {"id": TV_ID, "label": "TV", "ok": False, "result": "nije u meniju igre", "by": "mod"}]}), 1000.0, notes)
m = moment_c(HOME, brain=brain, time=["15:05", 2])
check("'nije u meniju igre': radnje nema na spisku ni 60 min kasnije", TV_ID in ids(m.shown), False)
check("LUMI dobija napomenu", any("is not in the game's menu right now" in n for n in m.notes), True)
m = moment_c(HOME, brain=brain, time=["16:06", 2])
check("posle 120 min radnja se vraca", TV_ID in ids(m.shown), True)
brain = new_brain()
brain.pending = {"batch": 6, "texts": ["Replace"], "at": 1000.0}
notes = []
brain._confirm(state(last_batch={"batch": 6, "results": [
    {"id": "30:3", "label": "Replace", "ok": True, "result": "uradjeno odmah", "by": "hands"}]}), 1000.0, notes)
check("_confirm: ok rukama -> 'krenulo', ne 'igra odbila'", notes, ["  -> Replace: krenulo"])

print("\n== upoznavanje koje ne uspe (dan D) ==")
INTRO_W = on_person("904", "9700:0", "mixer social FriendlyIntroduction greetings", "Walker Lee", "7001")
for outcome_ok, label in ((False, "neuspelo upoznavanje: ista radnja odmah ponovo na spisku"),
                          (True, "uspelo upoznavanje: ista radnja ceka 3 sata")):
    brain = new_brain()
    brain.options = [INTRO_W]
    first = moment_c([INTRO_W], brain=brain, people=[WALKER_C])
    turn = {"turn": LumiTurn(why="", steps=[1], names=[], say="Hi there."), "shown": [INTRO_W]}
    brain._apply({"moment": lead.Moment("free", "why", [INTRO_W], []), "happened": []}, turn,
                 state(options=[INTRO_W], people=[WALKER_C], categories=CATS_C), ["sim-stand"], [], 1000.0, [])
    batch = brain.pending["batch"]
    brain._confirm(state(last_batch={"batch": batch, "results": [
        {"id": INTRO_W["id"], "label": "Intro", "ok": outcome_ok, "result": "x", "by": "mod"}]}), 1000.0, [])
    again = moment_c([INTRO_W], brain=brain, people=[WALKER_C], time=["14:35", 2])
    check(label, INTRO_W["id"] in ids(again.shown), not outcome_ok)

print("\n== gost ostaje, skola na vreme, glad pre price (dan D) ==")
# Proba 28.11: Oliver je bio unutra, Ervin gladan (31), a u 20:50 LUMI je izabrala "Ask to Leave".
m = moment_c([GOODBYE_MIA, CHAT_MIA, SNACK, TV], people=[MIA_INSIDE], needs={"hunger": 30}, time=["20:50", 3])
check("gost, 20:50, glad 30: nema ispracaja", (m.kind, str(m.key).startswith("guest-leave")), ("free", False))
check("gost, 20:50, glad 30: Ask to Leave nije na spisku", GOODBYE_MIA["id"] in ids(m.shown), False)
m = moment_c([GOODBYE_MIA, CHAT_MIA, TV], people=[MIA_INSIDE], needs={"energy": 15}, time=["20:50", 3])
check("gost, energija 15: ispracaj", str(m.key).startswith("guest-leave:"), True)
m = moment_c([SALAD, SALAD_GROUP, TV], people=[MIA_INSIDE], **LUNCH)
check("gost u kuci, gladan: kuva se grupni obrok", (SALAD["id"] in ids(m.shown), SALAD_GROUP["id"] in ids(m.shown)),
      (False, True))
SOON = dict(time=["07:15", 3], jobs=school(next_in=45, next_start="08:00", next_end="15:00"))
m = moment_c([SALAD, SNACK, TV], needs={"hunger": 40}, **SOON)
check("skola za 45 min: nema kuvanja, ima brze hrane", (SALAD["id"] in ids(m.shown), SNACK["id"] in ids(m.shown)),
      (False, True))
m = moment_c([SALAD, SNACK, TV], needs={"hunger": 40}, time=["06:00", 3],
             jobs=school(next_in=120, next_start="08:00", next_end="15:00"))
check("skola za 2 h: kuvanje ostaje", SALAD["id"] in ids(m.shown), True)
m = moment_c([SALAD, SNACK, GOODBYE_MIA, CHAT_MIA], people=[MIA_INSIDE], needs={"hunger": 30}, **SOON)
check("gost + skola za 45 min + glad 30: brza hrana, ispracaj dozvoljen",
      (SALAD["id"] in ids(m.shown), str(m.key).startswith("guest-leave")), (False, True))
m = moment_c([CHAT_DAVID, SNACK, TV], people=[DAVID_C], needs={"hunger": 31})
check("glad 31, David u sobi: prvo hrana, bez druzenja", (m.shown[0]["id"], CHAT_DAVID["id"] in ids(m.shown)),
      (SNACK["id"], False))
check("glad 31: napomena o jelu", any("talking will not fill your stomach" in n for n in m.notes), True)
m = moment_c([CHAT_DAVID, SNACK, TV], people=[DAVID_C], needs={"hunger": 31, "social": 15})
check("glad 31 i Social 15: druzenje ostaje", CHAT_DAVID["id"] in ids(m.shown), True)

print("\n== bez drugog kuvanja (proba 29.11.) ==")
# Spageti su se kuvali, a LUMI je u potezu zbog prolaznika zadala i tilapiju - Ervin je posle kuvao sit i umoran.
brain = new_brain()
brain.meal_step = "eat"
check("jelo se kuva ili ceka na stolu: nema novog kuvanja",
      SALAD["id"] in ids(moment_c([SALAD, TV], brain=brain, needs={"hunger": 30}).shown), False)
brain = new_brain()
brain.cook_watch = {"at": 1000.0, "place": "fridge"}
check("kuvanje je tek zadato: nema novog kuvanja",
      SALAD["id"] in ids(moment_c([SALAD, TV], brain=brain, needs={"hunger": 30}).shown), False)
check("inace kuvanje ostaje", SALAD["id"] in ids(moment_c([SALAD, TV], needs={"hunger": 30}).shown), True)

print("\n== paneli tasterima (dan D) ==")
PANEL_STATE = dict(skills={"HomestyleCooking": 3, "Logic": 1}, jobs=school(next_in=600, next_start="08:00", next_end="15:00"),
                   traits=["Lazy", "Geek"])
check("offered_panels: bez relationships/aspiration u stanju",
      lead.offered_panels(state(**PANEL_STATE)), ["needs", "skills", "career", "traits"])
check("offered_panels: bez posla nema career", "career" in lead.offered_panels(state(skills={"Logic": 1})), False)
check("offered_panels: inventar se nikad ne nudi", "inventory" in lead.offered_panels(state(**PANEL_STATE)), False)
check("panel_words: vestine iz imena", {"homestyle", "cooking", "logic"} <= lead.panel_words(state(**PANEL_STATE), "skills"), True)
check("panel_words: odnosi su imena ljudi", "david" in lead.panel_words(state(people=[DAVID_C]), "relationships"), True)
brain = new_brain()
free_m = lead.Moment("free", "why", [TV], [])
notes, panels = brain._panel_offer(free_m, state(**PANEL_STATE), [], [])
# Proba 29.11: LUMI (Haiku) nijednom nije sama izabrala panel - bot joj sada kaze koji i sta tamo pise.
check("free potez: bot trazi tacno jedan panel (prvi posle potreba)", panels, ["skills"])
check("napomena kaze koji panel, sta da stavi u look i sta tamo pise",
      notes, ['This turn, open the skills panel first: put "skills" in look, and your line says something it shows '
              '(Homestyle Cooking 3, Logic 1).'])
check("need potez: nema spiska", brain._panel_offer(lead.Moment("need", "why", [TV], []), state(**PANEL_STATE), [], [])[1], [])
check("pozar u kuci (gasenje na spisku): nema spiska panela", brain._panel_offer(free_m, state(options=[EXT], **PANEL_STATE), [], [])[1], [])
check("telefon nudi vatrogasce bez pozara (proba 29.11.): panel se ipak nudi",
      bool(brain._panel_offer(free_m, state(options=[FIRE_CALL], **PANEL_STATE), [], [])[1]), True)
check("pozar u stanju (fire 1): nema spiska panela", brain._panel_offer(free_m, state(fire=1, **PANEL_STATE), [], [])[1], [])
check("Sim gori: nema spiska panela", brain._panel_offer(free_m, state(**PANEL_STATE), ["fire OnFire"], [])[1], [])
msgs = []
check("look skills, say pominje 'Cooking': panel ide",
      (brain._take_look("skills", "Cooking skill is climbing nicely.", panels, state(**PANEL_STATE), msgs), brain.take_look()),
      (True, "skills"))
check("take_look posle uzimanja: None", brain.take_look(), None)
for _ in range(3):
    brain._take_look("", "Okay.", [], state(**PANEL_STATE), msgs)
check("posle pogleda: 3 poteza bez panela", brain._panel_offer(free_m, state(**PANEL_STATE), [], [])[1], [])
brain._take_look("", "Okay.", [], state(**PANEL_STATE), msgs)
check("cetvrti miran potez: sledeci panel u krug (posle skills ide career)",
      brain._panel_offer(free_m, state(**PANEL_STATE), [], [])[1], ["career"])
brain = new_brain()
brain._take_look("skills", "Time for a snack.", panels, state(**PANEL_STATE), msgs)
check("look skills, say ne pominje nista iz panela: nema panela", brain.take_look(), None)
check("odbacen pogled je u porukama", msgs[-1], "  -> pogled odbacen: recenica ne pominje panel")
brain._take_look("inventory", "Inventory time.", panels, state(**PANEL_STATE), msgs)
check("look=inventory (nije ponudjen): None", brain.take_look(), None)
brain._take_look("skills", "Cooking again.", panels, state(window={"id": 3}, **PANEL_STATE), msgs)
check("prozor igre otvoren: panel se ne otvara", brain.take_look(), None)
check("nova vestina: skills", lead.suggested_panel(state(skills={"Logic": 1}), state(skills={"Logic": 2})), "skills")
check("prijateljstvo +10: relationships",
      lead.suggested_panel(state(people=[DAVID_C]), state(people=[dict(DAVID_C, friendship=35.0)])), "relationships")
check("nista se nije promenilo: None", lead.suggested_panel(state(**PANEL_STATE), state(**PANEL_STATE)), None)
brain = new_brain()
brain.turns_since_look = 0
brain._note_change(state(skills={"Logic": 1}))
brain._note_change(state(skills={"Logic": 2}))
notes, panels = brain._panel_offer(free_m, state(skills={"Logic": 2}), [], [])
check("nova vestina: skills ponudjen i posle 1 poteza", ("skills" in panels,
      "Something just changed in skills: a good moment to glance at it." in notes), (True, True))

print("\n== proba 30.11.: radnje koje bi sigurno propale ==")
INTRO = on_person("904", "4:0", "mixer social FriendlyIntroduction", "Walker Lee", "7001")
shown_for = lambda brain=None, **f: ids(moment_c([INTRO, TV], brain=brain, **f).shown)  # noqa: E731
check("prolaznik blizu: upoznavanje se nudi", INTRO["id"] in shown_for(people=[dict(WALKER_C, distance=6.0)]), True)
check("prolaznik na 22 m: ne nudi se", INTRO["id"] in shown_for(people=[dict(WALKER_C, distance=22.1)]), False)
check("neko na vratima nije predaleko", INTRO["id"] in shown_for(people=[dict(WALKER_C, distance=22.1, at_door=True)]), True)
check("dalek prolaznik se ne pominje", events_over([dict(WALKERS[0], distance=22.1)]), [])
brain = new_brain()
brain.passerby_seen.add(("904", 3))
brain.pending = {"batch": 5, "texts": ["Friendly Introduction (Walker)"], "at": 1000.0}
brain._confirm(state(time=["15:00", 3], last_batch={"batch": 5, "results": [{"id": "904:4:0", "ok": False, "result": "x"}]}),
               1001.0, [])
NEAR = [dict(WALKER_C, distance=6.0)]
check("posle promasaja pauza od sat vremena igre",
      (INTRO["id"] in shown_for(brain, people=NEAR, time=["15:30", 3]), INTRO["id"] in shown_for(brain, people=NEAR, time=["16:05", 3])),
      (False, True))
brain = new_brain()
brain._notice_dishes(state(doing=["sink washDish After Eat Counter"], time=["20:35", 3]))
busy = moment_c([PLATE_C, TV], brain=brain, time=["20:41", 3])
free = moment_c([PLATE_C, TV], brain=brain, time=["20:46", 3])
check("Sim upravo opere sud: tanjir se ne nudi 10 min igre, pa opet",
      (PLATE_C["id"] in ids(busy.shown), PLATE_C["id"] in ids(free.shown)), (False, True))
check("panel: dovoljan je i sam naziv panela",
      bool({"career", "panel", "first"} & lead.panel_words(state(), "career")), True)

print("\n== proba 30.11. 17:31: tekst aspiracije je kljuc igre ==")
KEYED = {"name": {"key": "0xA5683150"}, "milestone": {"key": "0x0D850ACE"}, "objectives": [{"text": {"key": "0x1A2A00D6"}}]}
check("bez tekstova igre: prazna napomena, bez greske", lead.panel_hint(state(aspiration=KEYED), "aspiration"), "")
check("reci panela bez kljuca igre", lead.panel_words(state(aspiration=KEYED), "aspiration"), {"aspiration"})


class KeyStrings:
    strings = {0xA5683150: "Master Chef", 0x0D850ACE: "Aluminum Chef"}


check("sa tekstovima igre", lead.panel_hint(state(aspiration=KEYED), "aspiration", KeyStrings()), " (Master Chef, Aluminum Chef)")
real_hint = lead.panel_hint
for panel in lead.PANEL_DATA:
    for value in (KEYED, None, [], {}):
        try:
            good = isinstance(real_hint(state(aspiration=value), panel), str)
        except Exception as exc:
            good = repr(exc)
        if good is not True:
            check("panel %s uz aspiraciju %r" % (panel, value), good, True)

print("\n== gost je uvek pre ukucana (proba 30.11. 17:55) ==")
CHAT_SET = [CHAT_DAVID, GOODBYE_DAVID, CHAT_MIA, GOODBYE_MIA, GREET_MIA, TV]
GO_AWAY_MIA = on_person("902", "9", "mixer social GoAway", "Mia Moon", "7001")
day_c = dict(time=["15:00", 3], needs={"social": 80})
m = moment_c(CHAT_SET, people=[DAVID_C, MIA_AT_DOOR], **day_c)
check("na vratima: samo doček, odmah", (m.key, m.must, m.interrupt, ids(m.shown)), ("door:902:3", True, True, [GREET_MIA["id"]]))
check("danju se gost ne tera", GO_AWAY_MIA["id"] in ids(moment_c(CHAT_SET + [GO_AWAY_MIA], people=[MIA_AT_DOOR], **day_c).shown), False)
m = moment_c(CHAT_SET, people=[DAVID_C, MIA_INSIDE], **day_c)
check("gost u kuci, niko ne prica: LUMI prilazi gostu", (m.key, m.must, ids(m.shown)), ("host:902", True, [CHAT_MIA["id"]]))
brain = new_brain()
brain.host_at["902"] = moment_c.__globals__["lead"].game_minutes(state(time=["14:50", 3]))
m = moment_c(CHAT_SET, people=[DAVID_C, MIA_INSIDE], brain=brain, **day_c)
check("posle toga slobodan potez, ali bez price sa Davidom", (m.kind, CHAT_DAVID["id"] in ids(m.shown), CHAT_MIA["id"] in ids(m.shown)),
      ("free", False, True))
check("bez gosta David se nudi kao i do sada", CHAT_DAVID["id"] in ids(moment_c(CHAT_SET, people=[DAVID_C], **day_c).shown), True)
check("ukucanin u nevolji sme i uz gosta", CHAT_DAVID["id"] in ids(moment_c(CHAT_SET, people=[dict(DAVID_C, trouble=["fire"]), MIA_INSIDE],
                                                                               brain=brain, **day_c).shown), True)
brain = new_brain()
free_moment = moment_c(CHAT_SET, people=[DAVID_C], brain=brain, **day_c)
rings = state(people=[MIA_AT_DOOR], time=["15:00", 3])
check("zazvonila je dok je LUMI birala: izbor se baca", brain._guest_came(free_moment, rings), True)
check("potez je vec o njoj: ne baca se", brain._guest_came(moment_c(CHAT_SET, people=[MIA_AT_DOOR], **day_c), rings), False)
brain.door_asked["door:902:3"] = 900
check("vec je docekana: ne baca se", brain._guest_came(free_moment, rings), False)
for result, visitor, waits in (("neko je na vratima", [], False), ("Sim je otisao", [], False), ("x", [MIA_AT_DOOR], False), ("x", [], True)):
    brain = new_brain()
    brain.pending = {"batch": 7, "texts": ["Apologize (David)"], "at": 1000.0}
    brain._confirm(state(people=visitor, last_batch={"batch": 7, "results": [{"id": "901:1:0", "ok": False, "result": result}]}), 1001.0, [])
    check("posle '%s'%s: pauza %s" % (result, " i gosta na vratima" if visitor else "", waits), brain.quiet_until > 1001.0, waits)

print("\n== zabava dok je gost u kuci (proba 30.11. 21:30: 51 -> 41 i 20 -> 14) ==")


def host_turn(fun, spoke_at="14:30", came_at="14:00", shown=CHAT_SET, social=80, **f):
    """Potez u 15:00, gost u kuci od came_at; spoke_at = poslednji prinudni potez za njega (None = jos nijedan)."""
    brain = new_brain()
    brain.guest_since["902"] = lead.game_minutes(state(time=[came_at, 3]))
    if spoke_at:
        brain.host_at["902"] = lead.game_minutes(state(time=[spoke_at, 3]))
    return moment_c(shown, people=[DAVID_C, MIA_INSIDE], brain=brain, time=["15:00", 3],
                    needs={"social": social, "fun": fun}, **f)


both = sorted([CHAT_MIA["id"], TV["id"]])
m = host_turn(16)
check("zabava 16: razgovor sa gostom i zabava", (m.key, m.must, sorted(ids(m.shown))), ("host:902", True, both))
check("kaze joj da razgovor ne dize zabavu", any("Talking does not fix Fun" in n for n in m.notes), True)
check("zabava 24: isto", sorted(ids(host_turn(24).shown)), both)
check("zabava 25: samo razgovor, kao do sada", ids(host_turn(25).shown), [CHAT_MIA["id"]])
check("gost tek usao: prvo razgovor, i sa zabavom 5", ids(host_turn(5, spoke_at=None).shown), [CHAT_MIA["id"]])
check("razgovor iz prosle posete se ne racuna", ids(host_turn(5, spoke_at="13:00").shown), [CHAT_MIA["id"]])
check("David se ne nudi ni tada", CHAT_DAVID["id"] in ids(host_turn(5).shown), False)
check("nema zabave na spisku: razgovor", ids(host_turn(5, shown=[CHAT_MIA]).shown), [CHAT_MIA["id"]])
m = host_turn(5, shown=[TV])
check("sa gostom nema razgovora: nije potez domacina", getattr(m, "key", None) == "host:902", False)
watch = dict(doing=["tv WatchCooking Foodie", "seating Sit"])
host_key = lambda m: getattr(m, "key", None) == "host:902"  # noqa: E731
check("zabava koju je izabrala se ne prekida", host_key(host_turn(16, **watch)), False)
check("a sa zabavom 35 se vraca gostu", host_key(host_turn(35, **watch)), True)
check("TV koji je Sim sam upalio: gost ide", host_key(host_turn(16, auto=["tv WatchCooking Foodie"], **watch)), True)
check("gost tek usao: TV ne ceka", host_key(host_turn(16, spoke_at=None, **watch)), True)
m = moment_c(CHAT_SET, people=[DAVID_C, MIA_AT_DOOR], time=["15:00", 3], needs={"social": 80, "fun": 3})
check("vrata i dalje prva; zabava 3: sme i da ga posalje (strim 3.12.)", (m.key, ids(m.shown)), ("door:902:3", [GREET_MIA["id"], GOODBYE_MIA["id"]]))

print("\n== brzina na vratima i gost koji ostaje (proba 30.11. 18:28) ==")
guest_must = lead.guest_must_leave
speed_of = lambda **f: new_brain().speed(state(**dict({"doing": ["tv Watch"]}, **f)))  # noqa: E731
check("neko zvoni dok gleda TV: brzina 1", speed_of(people=[MIA_AT_DOOR]), "NORMAL")
check("niko ne zvoni: kao i do sada", speed_of(people=[]) != "NORMAL", True)
check("spava: ne usporava", speed_of(people=[MIA_AT_DOOR], doing=["bed sleep"]), "SPEED3")
STAY = [CHAT_MIA, GOODBYE_MIA, TV]


def stay(minutes, clock, day=3, **f):
    brain = new_brain()
    now_at = moment_c.__globals__["lead"].game_minutes(state(time=[clock, day]))
    brain.guest_since["902"] = now_at - minutes
    m = moment_c(STAY, people=[dict(MIA_INSIDE, with_us=True)], brain=brain, time=[clock, day],
                 talk={"with": ["902"], "incoming": []}, **f)
    return GOODBYE_MIA["id"] in ids(m.shown)


check("posle 10 min u 22:50: bez oprostaja", stay(10, "22:50"), False)
check("posle 100 min u 22:50: LUMI sme da se oprosti", stay(100, "22:50"), True)
check("posle 10 min u 01:00: sme", stay(10, "01:00"), True)
check("Ervin je umoran: sme i odmah", stay(10, "16:00", needs={"energy": 5}) or guest_must(state(time=["16:00", 3], needs={"energy": 5})), True)

print("\n== zabava (proba 30.11. 19:22) ==")
JOG = {"id": "900:7", "action": "terrain-jog", "object": "Ervin Rogers", "distance": 0.0, "target": "self"}
check("zabava 27: dzogiranje se ne nudi", JOG["id"] in ids(moment_c([JOG, TV], needs={"fun": 27}).shown), False)
check("zabava 70: nudi se", JOG["id"] in ids(moment_c([JOG, TV], needs={"fun": 70}).shown), True)
DIRTY_WC = {"id": "103:8", "action": "toilet Clean", "object": "toiletC 02", "distance": 3.0}
watching = dict(doing=["tv WatchCooking Foodie", "seating Sit"])
key_of = lambda m: m.key if m else None  # noqa: E731
check("slobodan, zabava 9: ciscenje ide prvo (redosled kucnih poslova je isti)",
      key_of(moment_c([DIRTY_WC, TV], needs={"fun": 9})), "cleaning")
check("gleda TV, zabava 9: ciscenje ceka", key_of(moment_c([DIRTY_WC, TV], needs={"fun": 9}, **watching)) == "cleaning", False)
check("gleda TV, zabava 40: ciscenje ide", key_of(moment_c([DIRTY_WC, TV], needs={"fun": 40}, **watching)), "cleaning")
check("TV je sam upalio: ciscenje ide", key_of(moment_c([DIRTY_WC, TV], needs={"fun": 9}, auto=["tv WatchCooking Foodie"], **watching)), "cleaning")
check("gleda TV, zabava 9, a nesto je pokvareno: popravka ide",
      key_of(moment_c([FIX_STOVE_C, DIRTY_WC, TV], needs={"fun": 9}, **watching)), "repair")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
