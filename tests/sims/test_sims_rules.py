"""Pravila (RuleBrain, '--brain rules'): rezerva kad LUMI nema i osnova za testove moda.

Kad igra LUMI (simsbot/lead.py), pravila nista ne rade sama - vidi test_sims_lead.py.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_rules.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import sims_bot  # noqa: E402
from simsbot import rules  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


# Vreme pod kontrolom testa.
NOW = [1000.0]
rules.time = SimpleNamespace(monotonic=lambda: NOW[0])


OPTIONS = [
    {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8},
    {"id": "2:20:0", "action": "fridge GrabSnack PieMenu #1", "object": "fridgeLOW 01", "distance": 4.8},
    {"id": "3:30", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "distance": 1.7},
    {"id": "4:40", "action": "bookshelf ReadRandom Rallyable", "object": "bookcaseWallSC1x1x2 01", "distance": 2.0},
    {"id": "5:50", "action": "toilet-use-sitting", "object": "toiletC 02", "distance": 1.2},
]
NEEDS = {"hunger": 60, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 90}


def state(needs=None, doing=("sim-stand",), options=OPTIONS, last_action=None):
    s = {"game_running": True, "name": "Andrew Lewandowski", "needs": dict(NEEDS, **(needs or {})),
         "doing": list(doing), "time": ["14:05", 2], "traits": ["PracticeMakesPerfect", "Lazy"],
         "mood": ["Sad", 1], "money": 6697, "household": ["Andrew Lewandowski"]}
    if options is not None:
        s["options"] = options
    if last_action is not None:
        s["last_action"] = last_action
    return s


def make(_=None):
    """Pravila; drugi clan je tu samo da stari pozivi 'brain, fake = make()' ostanu citljivi."""
    return rules.RuleBrain(), SimpleNamespace(calls=[])


print("\n== kriticna potreba: pravila odmah, bez Claude-a ==")
brain, fake = make(None)
action, _, msgs = brain.decide(state(needs={"hunger": 15}))
check("uzina odmah", ((action or {}).get("id"), action and action["reason"]), ("2:20:0", "hunger 15%"))

print("\n== prekid zabave zbog hitne potrebe: pravila ==")
brain, fake = make(None)
action, _, _ = brain.decide(state(needs={"bladder": 30}, doing=["tv-watch-comedy", "seating Sit"]))
check("WC, prekida TV", ((action or {}).get("id"), (action or {}).get("interrupt")), ("5:50", True))
action, want, _ = brain.decide(state(doing=["tv-watch-comedy", "seating Sit"]))
check("zauzet i nista hitno: ni lista ni Claude", (action, want), (None, False))

print("\n== gotova hrana pre nove (pravila) ==")
PLATE = {"id": "9:90", "action": "generic consume food", "object": "Food Cereal", "distance": 3.0}
COOK = {"id": "2:21:0", "action": "fridge Cook PieMenu Lunch 1Serving Ingredients #5", "object": "fridgeLOW 01", "distance": 4.8}
with_plate = OPTIONS + [COOK, PLATE]
brain, fake = make(None)
action, _, _ = brain.decide(state(needs={"hunger": 15}, options=with_plate))
check("kriticna glad: pojede sto je napravljeno", ((action or {}).get("id"), action and action["reason"]), ("9:90", "hunger 15%"))
rule_brain = rules.RuleBrain()
action, _, _ = rule_brain.decide(state(needs={"hunger": 40}, options=with_plate))
check("glad 40: tanjir pre uzine", (action or {}).get("id"), "9:90")
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 25}, options=OPTIONS + [COOK]))
check("bez tanjira: kuva", (action or {}).get("id"), "2:21:0")

print("\n== racuni i vodovod: pravila pre LUMI ==")
BILLS = {"id": "8:80", "action": "mailbox PayBills", "object": "Mailbox", "distance": 1.1}
FIX_SHOWER = {"id": "3:31", "action": "object Repair Shower", "object": "ShowerSC1x1 01", "distance": 7.4}
HIRE = {"id": "3:32", "action": "object Hire Repair Service", "object": "ShowerSC1x1 01", "distance": 7.4}
FIX_TV = {"id": "6:60", "action": "object Repair Electronics", "object": "tvSurfaceLOW1x1 01", "distance": 2.0}
no_water = [o for o in OPTIONS if "shower" not in o["action"]]  # kao u igri: nema vode, tus pokvaren
brain, fake = make(None)
action, _, _ = brain.decide(state(options=no_water + [HIRE, FIX_SHOWER, BILLS]))
check("racuni pre svega", (action or {}).get("id"), "8:80")
check("razlog", action["reason"], "racuni cekaju (inace igra iskljuci struju i vodu)")
brain, fake = make(None)
action, _, _ = brain.decide(state(needs={"hygiene": 0}, options=no_water + [HIRE, FIX_SHOWER, BILLS]))
check("higijena 0 bez tusa: kriticno ne blokira racune", (action or {}).get("id"), "8:80")
brain, fake = make(None)
action, _, _ = brain.decide(state(needs={"bladder": 10}, options=no_water + [BILLS]))
check("kriticna potreba koja moze da se resi ide pre racuna", (action or {}).get("id"), "5:50")
brain, fake = make(None)
action, _, _ = brain.decide(state(options=no_water + [HIRE, FIX_SHOWER]))
check("popravka tusa sam, ne majstor", ((action or {}).get("id"), action and action["reason"]),
      ("3:31", "pokvaren vodovod: ShowerSC1x1 01"))
check("popravka elektronike je opasna, vodovoda nije", (rules.is_risky(FIX_TV), rules.is_risky(FIX_SHOWER)), (True, False))
REPLACE = {"id": "3:33", "action": "object ReplaceBrokenObject", "object": "ShowerSC1x1 01", "distance": 7.4}
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 10}, options=no_water + [REPLACE, FIX_SHOWER]))
check("higijena 10, tus pokvaren: popravka, ne 'tus' iz imena predmeta", (action or {}).get("id"), "3:31")
rb = rules.RuleBrain()
action, _, _ = rb.decide(state(options=OPTIONS + [BILLS]))
check("i samo pravila placaju racune", (action or {}).get("id"), "8:80")
rb.pending, rb.quiet_until = None, 0
NOW[0] += 60
action, _, _ = rb.decide(state(options=OPTIONS + [BILLS]))
check("ne ponovo za minut (opcija ostala u listi)", (action or {}).get("id") != "8:80", True)
rb.pending, rb.quiet_until = None, 0
NOW[0] += 600
action, _, _ = rb.decide(state(options=OPTIONS + [BILLS]))
check("posle 10 min opet", (action or {}).get("id"), "8:80")

print("\n== pokvaren tus: prvo popravka, ne pranje ruku u krug ==")
SINK = {"id": "7:70", "action": "sink washHands", "object": "sinkPedC 01", "distance": 0.6}
TOILET_FIX = {"id": "5:51", "action": "object Repair Toilet", "object": "toiletC 02", "distance": 1.2}
broken = no_water + [SINK, HIRE, REPLACE, FIX_SHOWER]
brain, fake = make(None)
action, _, msgs = brain.decide(state(needs={"hygiene": 0}, options=broken))
check("higijena 0, tus pokvaren: popravka", ((action or {}).get("id"), action and action["reason"]),
      ("3:31", "hygiene 0%, a tus/kada je pokvaren - prvo popravka"))
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0}, options=OPTIONS + [SINK]))
check("tus radi: tus, ne lavabo", (action or {}).get("id"), "3:30")
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0}, options=no_water + [SINK]))
check("nema tusa ni popravke: pranje ruku", (action or {}).get("id"), "7:70")
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0}, options=broken + [BILLS]))
check("racuni i dalje pre popravke (bez vode tus ne radi)", (action or {}).get("id"), "8:80")
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0, "bladder": 10}, options=broken))
check("WC radi i hitan: prvo WC", (action or {}).get("id"), "5:50")
no_toilet = [o for o in broken if "toilet" not in o["action"]] + [TOILET_FIX]
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 15, "bladder": 10}, options=no_toilet))
check("tus i WC pokvareni, WC hitniji: prvo WC", ((action or {}).get("id"), action and action["reason"]),
      ("5:51", "bladder 10%, a WC je pokvaren - prvo popravka"))
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 10}, doing=["tv-watch-sports", "seating Sit"], options=broken))
check("gleda TV, higijena 10: prekida zbog popravke",
      ((action or {}).get("id"), (action or {}).get("interrupt"), action and action["reason"]),
      ("3:31", True, "hygiene 10%, a tus/kada je pokvaren - prvo popravka (prekida zabavu)"))
action, want, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0}, doing=["object Repair Shower"], options=broken))
check("popravku ne prekida zbog pranja ruku", (action, want), (None, False))
action, _, _ = rules.RuleBrain().decide(state(needs={"hygiene": 0}, doing=["sim-stand"], options=broken)
                                        | {"queue": ["Repair Active"]})
check("ni kad u imenu nema 'shower'", action, None)
rb = rules.RuleBrain()
rb.decide(state(needs={"hygiene": 0}, options=broken))
rb.pending, rb.quiet_until = None, 0
NOW[0] += 5
action, _, _ = rb.decide(state(needs={"hygiene": 0}, options=broken))
check("popravka upravo zadata, Sim opet slobodan: lavabo dok ceka", (action or {}).get("id"), "7:70")

print("\n== kuhinja: tiganj na sporetu ==")
PAN = {"id": "10:1", "action": "cleanup Dishes Aggregate", "object": "FryingPan EggScrambled", "distance": 2.0}
TRAY = {"id": "10:2", "action": "Collect Clean Dish", "object": "IngredientTray Carb", "distance": 0.6}
RESUME = {"id": "10:3", "action": "crafting resume", "object": "IngredientTray Carb", "distance": 0.6}
TILAPIA_PLATE = {"id": "10:4", "action": "cleanup Dishes Aggregate", "object": "Food PanFriedTilapia (empty plate)", "distance": 1.0}
kitchen = OPTIONS + [COOK, TRAY, RESUME, PAN]
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 25}, options=kitchen))
check("gladan 25%, tiganj na sporetu: prvo tiganj (ne posuda)", ((action or {}).get("id"), action and action["reason"]),
      ("10:1", "kuhinja: ostalo posudje od kuvanja (FryingPan EggScrambled) - dok stoji, kuvanje propada"))
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 15}, options=kitchen))
check("gladan 15%, tiganj na sporetu: uzina, ne kuvanje", (action or {}).get("id"), "2:20:0")
rb = rules.RuleBrain()
check("tiganj na sporetu: kuvanje se ne nudi (ni LUMI)", "2:21:0" in [o["id"] for o in rb._fresh(kitchen, NOW[0])], False)
check("samo posuda sa sastojcima: kuvanje moze", "2:21:0" in [o["id"] for o in rb._fresh(OPTIONS + [COOK, TRAY], NOW[0])], True)
check("tanjir 'PanFriedTilapia' nije posudje", rules.is_cookware_cleanup(TILAPIA_PLATE), False)
action, _, _ = rules.RuleBrain().decide(state(options=OPTIONS + [TRAY]))
check("posuda bez tiganja: i nju skloni", (action or {}).get("id"), "10:2")
rb = rules.RuleBrain()
rb.decide(state(options=OPTIONS + [PAN]))
rb.pending, rb.quiet_until = None, 0
NOW[0] += 60
action, _, _ = rb.decide(state(options=OPTIONS + [PAN]))
check("isti tiganj ne ponovo za minut (ako ciscenje nije uspelo)", (action or {}).get("id") != "10:1", True)

print("\n== kuvanje propalo: 10 min bez kuvanja ==")
rb = rules.RuleBrain()
cook_only = OPTIONS + [COOK]
action, _, _ = rb.decide(state(needs={"hunger": 25}, options=cook_only))
check("kuva", (action or {}).get("id"), "2:21:0")
NOW[0] += 5
s = state(needs={"hunger": 25}, doing=["sim-stand", "carry holdobject"], last_action={"id": "2:21:0", "ok": True})
s["queue"] = ["put down anywhere"]
rb.decide(s)
NOW[0] += 6
s = state(needs={"hunger": 25}, options=cook_only)
s["queue"] = ["stand Passive"]
NOW[0] += 5
action, _, msgs = rb.decide(s)
check("primetio neuspeh", "  -> kuvanje nije uspelo (Sim nije poceo da kuva) - 10 min bez kuvanja" in msgs, True)
check("umesto kuvanja uzina", (action or {}).get("id"), "2:20:0")
check("kuvanje se ne nudi", "2:21:0" in [o["id"] for o in rb._fresh(cook_only, NOW[0])], False)
NOW[0] += 601
check("posle 10 min opet moze", "2:21:0" in [o["id"] for o in rb._fresh(cook_only, NOW[0])], True)
rb = rules.RuleBrain()
rb.decide(state(needs={"hunger": 25}, options=cook_only))
NOW[0] += 5
rb.decide(state(needs={"hunger": 25}, doing=["stove MakeFood FryingPan Staging Basic"], last_action={"id": "2:21:0", "ok": True}))
NOW[0] += 30
rb.decide(state(needs={"hunger": 25}, options=cook_only))
check("kuvanje uspelo: nema zabrane", (rb.cook_watch, rb.cook_blocked_until), (None, 0.0))
rb = rules.RuleBrain()
rb.decide(state(needs={"hunger": 25}, options=cook_only))
NOW[0] += 5
rb.decide(state(needs={"hunger": 25}, last_action={"id": "2:21:0", "ok": False, "result": "Day and Time Test"}))
NOW[0] += 11
rb.decide(state(needs={"hunger": 25}, options=cook_only))
check("igra odbila (rucak posle 16h): kuvanje nije zabranjeno", (rb.cook_watch, rb.cook_blocked_until), (None, 0.0))
print("\n== kuvanje propalo kod pulta, a Sim odmah radi drugo (proba u igri 2026-10-26) ==")
rb = rules.RuleBrain()
action, _, _ = rb.decide(state(needs={"hunger": 25}, options=cook_only))
check("kuva", (action or {}).get("id"), "2:21:0")
NOW[0] += 3
s = state(needs={"hunger": 25}, doing=["seating Sit", "tv-watch-comedy"], options=None, last_action={"id": "2:21:0", "ok": True})
s["queue"] = ["mixer TV WatchNewsAndCooking", "fridge CreateTray"]
_, _, msgs = rb.decide(s)
check("sastojci tek na redu: nista", [m for m in msgs if "kuvanje" in m], [])
NOW[0] += 3
s = state(needs={"hunger": 25}, doing=["sim-stand", "carry holdobject"], options=None)
s["queue"] = ["counter Ico Transition", "putdownchooser", "reaction SmellBad", "sim-stand"]
s["time"] = ["14:10", 2]
_, _, msgs = rb.decide(s)
check("primetio odmah, iako Sim nije besposlen", "  -> kuvanje nije uspelo (Sim je spustio sastojke kod pulta) - 10 min bez kuvanja" in msgs, True)
check("kuvanje se posle toga ne nudi", "2:21:0" in [o["id"] for o in rb._fresh(cook_only, NOW[0])], False)

print("\n== pracenje kuvanja (cook_watch_step) ==")
watch = rules.new_cook_watch(0.0)
check("spusta nesto pre nego sto su sastojci uzeti: nije neuspeh",
      rules.cook_watch_step(watch, ["carry holdobject"], ["put down anywhere", "fridge CreateTray"], 2.0, 100, False), (None, ""))
check("sastojci se uzimaju", rules.cook_watch_step(watch, ["fridge CreateTray"], [], 4.0, 104, False), (None, ""))
check("odnese do sporeta i kuva: uspelo",
      rules.cook_watch_step(watch, ["stove MakeFood FryingPan Staging Basic", "generic cook"], [], 6.0, 108, False), ("ok", ""))
watch = rules.new_cook_watch(0.0)
rules.cook_watch_step(watch, ["fridge CreateTray"], [], 1.0, 100, False)
check("sastojci u ruci, Sim cita: jos nije neuspeh", rules.cook_watch_step(watch, ["book read", "carry holdobject"], [], 2.0, 110, False), (None, ""))
check("30 min igre bez pripreme: neuspeh", rules.cook_watch_step(watch, ["book read", "carry holdobject"], [], 3.0, 140, False), ("failed", "no_prep"))
watch = rules.new_cook_watch(0.0)
rules.cook_watch_step(watch, [], ["fridge CreateTray"], 1.0, 100, False)
check("igra stoji (nema vremena igre): posle 5 min real. zaboravi",
      rules.cook_watch_step(watch, ["carry holdobject"], [], 301.0, None, False), ("forget", ""))
watch = rules.new_cook_watch(0.0)
check("nikad nije poceo (igra odbila u tisini): zaboravi posle 90 s", rules.cook_watch_step(watch, ["sim-stand"], [], 91.0, 100, False), ("forget", ""))

action, _, _ = rules.RuleBrain().decide(state(needs={"bladder": 30}, doing=["stove MakeFood FryingPan Staging Basic"]))
check("kuvanje se ne prekida zbog WC-a (inace tiganj ostane na sporetu)", action, None)

print("\n== sporet tek kad Sim ume da kuva ==")
MAC = "Food Homestyle MacNCheese-Single"
STOVE_MAC = {"id": "11:1", "action": "stove Cook PieMenu Lunch 1Serving Ingredients: " + MAC, "object": "stoveMinorLOW 01", "distance": 1.9}
FRIDGE_MAC = {"id": "11:2", "action": "fridge Cook PieMenu Lunch 1Serving Ingredients: " + MAC, "object": "fridgeLOW 01", "distance": 0.8}
SALAD = {"id": "11:3", "action": "fridge Cook PieMenu Lunch 1Serving Ingredients: Food Homestyle GardenSalad-Single", "object": "fridgeLOW 01", "distance": 0.8}
kitchen2 = OPTIONS + [STOVE_MAC, FRIDGE_MAC, SALAD]
rb = rules.RuleBrain()
rb.decide(state(needs={"hunger": 60}, options=kitchen2) | {"skills": {"HomestyleCooking": 1}})
ids = [o["id"] for o in rb._fresh(kitchen2, NOW[0])]
check("kuvanje 1: bez sporeta (i isti recept iz frizidera)", ("11:1" in ids, "11:2" in ids, "11:3" in ids), (False, False, True))
rb.decide(state(needs={"hunger": 60}, options=kitchen2) | {"skills": {"HomestyleCooking": 3}})
ids = [o["id"] for o in rb._fresh(kitchen2, NOW[0])]
check("kuvanje 3: sve moze", ("11:1" in ids, "11:2" in ids, "11:3" in ids), (True, True, True))
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 25}, options=kitchen2) | {"skills": {}})
check("gladan, ne ume da kuva: salata", (action or {}).get("id"), "11:3")
check("nema vestina u stanju (stari mod): kao da ne ume", "11:1" in [o["id"] for o in rules.RuleBrain()._fresh(kitchen2, NOW[0])], False)

print("\n== pozar ==")
CALL = {"id": "12:1", "action": "fire CallFirefighter", "object": "fire", "distance": 2.0}
EXT = {"id": "12:2", "action": "fire Extinguish", "object": "fire", "distance": 2.0}
brain, fake = make(None)
s = state(needs={"hunger": 10}, doing=["sim-stand", "fire Panic"], options=None) | {"fire": 1}
action, want, msgs = brain.decide(s)
check("pozar bez liste: trazi listu, nista drugo", (action, want, msgs), (None, True, ["POZAR! Dok gori, bot samo gasi ili zove vatrogasce."]))
s = state(needs={"hunger": 10}, doing=["sim-stand", "fire Panic"], options=OPTIONS + [COOK, CALL, EXT]) | {"fire": 1}
action, want, msgs = brain.decide(s)
check("gasi (ne kuva, iako je gladan)", ((action or {}).get("id"), action and action["reason"], (action or {}).get("interrupt")),
      ("12:2", "POZAR: gasi", True))
NOW[0] += 5
brain.decide(state(doing=["fire Extinguish"], last_action={"id": "12:2", "ok": True}) | {"fire": 1})
NOW[0] += 12
action, _, _ = brain.decide(state(options=OPTIONS + [CALL]) | {"fire": 1})
check("samo poziv u listi: zove vatrogasce", ((action or {}).get("id"), action and action["reason"]), ("12:1", "POZAR: zove vatrogasce"))
brain.pending = None
NOW[0] += 60
action, want, _ = brain.decide(state(options=OPTIONS + [CALL]) | {"fire": 1})
check("ne zove ponovo za minut", (action, want), (None, True))
action, want, _ = brain.decide(state(doing=["sim-stand", "fire OnFire"], options=OPTIONS + [CALL, EXT]))
check("Sim sam gori: ne dira ga", (action, want), (None, False))
NOW[0] += 20
action, _, msgs = brain.decide(state(options=OPTIONS) | {"fire": 0})
check("ugasen: javlja i nastavlja", "POZAR je ugasen - bot nastavlja normalno." in msgs, True)
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 19}, doing=["sim-stand", "carry holdobject"]) | {"queue": ["Collect Dish Continuation"]})
check("ne prekida nosenje posudja zbog gladi", action, None)

print("\n== izmedju dva koraka Sim nije slobodan (red radnji) ==")
brain, fake = make(None)
s = state(doing=["carry holdobject", "sim-stand"])
s["queue"] = ["generic consume food"]
action, want, _ = brain.decide(s)
check("krece da jede: LUMI se ne pita", (action, want), (None, False))
s = state(needs={"hunger": 30}, doing=["sim-stand"])
s["queue"] = ["Food Eat Active"]
action, _, _ = brain.decide(s)
check("gladan, ali jelo ceka u redu: ne prekida", action, None)
s = state(doing=["sim-stand"])
s["queue"] = ["si Career HighSchool"]
action, _, _ = brain.decide(s)
check("polazi u skolu: nista", action, None)
s = state(doing=["sim-stand", "reaction SmellBad"][:1])
s["queue"] = ["stand Passive", "idle Hunger", "reaction SmellBad"]
check("samo pasivno u redu: slobodan", rules.is_idle(s["doing"], s["queue"]), True)

print("\n== pokvarena hrana ==")
SPOILED = {"id": "9:91", "action": "generic consume food", "object": "Food Cereal (spoiled)", "distance": 1.0}
EMPTY = {"id": "9:92", "action": "cleanup Dishes Aggregate", "object": "Food MacNCheese (empty plate)", "distance": 1.1}
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 15}, options=[SPOILED, EMPTY] + OPTIONS))
check("gladan 15%: uzina, ne pokvaren tanjir", (action or {}).get("id"), "2:20:0")
check("pokvaren obrok je opasan, prazan tanjir nije", (rules.is_risky(SPOILED), rules.is_risky(EMPTY)), (True, False))

print("\n== izbor mozga ==")
check("'--brain rules' daje pravila", type(sims_bot.make_brain("rules", None)).__name__, "RuleBrain")
check("opis", sims_bot.describe_brain(rules.RuleBrain()), "Igraju samo pravila (nema ANTHROPIC_API_KEY ili je zadato --brain rules).")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
