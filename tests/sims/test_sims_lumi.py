"""M4: LUMI bira radnje (lazni Claude klijent - bez mreze i troska).

    .venv\\Scripts\\python.exe test_sims_lumi.py
"""

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import anthropic  # noqa: E402
import httpx2  # noqa: E402

import sims_bot  # noqa: E402
from simsbot import lumi, rules  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


# Vreme pod kontrolom testa.
NOW = [1000.0]
rules.time = SimpleNamespace(monotonic=lambda: NOW[0])


class FakeMessages:
    def __init__(self):
        self.calls = []
        self.choice, self.thought = 4, "Reading, obviously. He is an intellectual now, chat."
        self.error = None

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            parsed_output=lumi.LumiPick(choice=self.choice, thought=self.thought),
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1800, output_tokens=40),
        )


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


def make(log_dir):
    client = SimpleNamespace(messages=FakeMessages())
    brain = lumi.LumiBrain(lumi.LumiPlayer(client, log_dir=log_dir))
    return brain, client.messages


def wait(brain):
    if brain.player._future is not None:
        brain.player._future.result(timeout=5)


log_dir = Path(tempfile.mkdtemp(prefix="lumi-test-"))

print("\n== besposlen Sim: LUMI bira ==")
brain, fake = make(log_dir)
action, want, msgs = brain.decide(state())
check("prvo stanje: pita LUMI, ceka", (action, want, len(fake.calls)), (None, True, 1))
call = fake.calls[0]
check("model i format", (call["model"], call["output_format"].__name__, call["max_tokens"]), ("claude-haiku-4-5", "LumiPick", 300))
check("sistemski prompt je LUMI iz persona/sims.md", call["system"].startswith("You are LUMI, a live AI streamer"), True)
prompt = call["messages"][0]["content"]
for piece in ("Your Sim: Andrew Lewandowski.", "Needs (0 = empty, 100 = full): hunger 60, energy 70",
              "Lives with: nobody, lives alone.", "Doing right now: nothing - just standing around.",
              "4. bookshelf ReadRandom Rallyable (bookcaseWallSC1x1x2 01, 2.0 m)", "Time in game: 14:05, day 2."):
    check("u promptu: " + piece[:40], piece in prompt, True)
check("bez istorije na pocetku", "recent decisions" in prompt, False)
wait(brain)
NOW[0] += 5
action, want, msgs = brain.decide(state())
check("izbor LUMI ide u odgovoru", (action or {}).get("id"), "4:40")
check("razlog je LUMI-ina recenica", action["reason"], "LUMI: Reading, obviously. He is an intellectual now, chat.")
check("ne prekida nista (Sim je slobodan)", "interrupt" in action, False)
check("ispis odluke", msgs[-1], "ODLUKA: bookshelf ReadRandom Rallyable (bookcaseWallSC1x1x2 01) - LUMI: Reading, obviously. He is an intellectual now, chat.")
entry = json.loads(next(log_dir.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
check("log odluke", (entry["id"], entry["choice"], entry["tokens"], entry["skipped"]), ("4:40", 4, [1800, 40], None))

print("\n== potvrda, pa sledeca odluka sa istorijom ==")
NOW[0] += 5
brain.decide(state(doing=["bookshelf ReadRandom"], last_action={"id": "4:40", "ok": True}))
check("potvrdjeno", brain.pending, None)
NOW[0] += 12
fake.choice, fake.thought = 3, "Shower time. Not because he smells. Because I said so."
brain.decide(state())
wait(brain)
prompt = fake.calls[-1]["messages"][0]["content"]
check("istorija u promptu", '- 14:05 bookshelf ReadRandom Rallyable (bookcaseWallSC1x1x2 01): "Reading, obviously.' in prompt, True)
check("upravo izabrana radnja se ne nudi ponovo", "bookshelf" in prompt.split("can do right now")[1], False)
check("lista prenumerisana", "3. shower TakeShower" in prompt, True)
NOW[0] += 5
action, _, _ = brain.decide(state(options=[o for o in OPTIONS if "bookshelf" not in o["action"]]))
check("broj 3 iz skracene liste = tus", (action or {}).get("id"), "3:30")

print("\n== kriticna potreba: pravila odmah, bez Claude-a ==")
brain, fake = make(None)
action, _, msgs = brain.decide(state(needs={"hunger": 15}))
check("uzina odmah", ((action or {}).get("id"), action and action["reason"]), ("2:20:0", "hunger 15%"))
check("Claude nije pitan", len(fake.calls), 0)

print("\n== prekid zabave zbog hitne potrebe: pravila ==")
brain, fake = make(None)
action, _, _ = brain.decide(state(needs={"bladder": 30}, doing=["tv-watch-comedy", "seating Sit"]))
check("WC, prekida TV", ((action or {}).get("id"), (action or {}).get("interrupt")), ("5:50", True))
check("Claude nije pitan", len(fake.calls), 0)
action, want, _ = brain.decide(state(doing=["tv-watch-comedy", "seating Sit"]))
check("zauzet i nista hitno: ni lista ni Claude", (action, want, len(fake.calls)), (None, False, 0))

print("\n== nepostojeci broj ==")
brain, fake = make(None)
fake.choice = 99
brain.decide(state())
wait(brain)
NOW[0] += 5
action, _, msgs = brain.decide(state())
check("preskoceno", (action, "nepostojeci broj (99" in " ".join(msgs)), (None, True))
wait(brain)
check("ne pita odmah ponovo (razmak 8 s)", len(fake.calls), 1)
NOW[0] += 4
brain.decide(state())
wait(brain)
check("posle 8 s pita ponovo", len(fake.calls), 2)

print("\n== odgovor zakasnio (Sim je u medjuvremenu bio u skoli) ==")
brain, fake = make(log_dir)
brain.decide(state())
wait(brain)
NOW[0] += 25
action, _, _ = brain.decide(state())
check("bacen", action, None)
wait(brain)
check("odmah novo pitanje", len(fake.calls), 2)
entry = json.loads(next(log_dir.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
check("u logu kao zakasnelo", entry["skipped"], "zakasnilo")

print("\n== id se promenio u novoj listi ==")
brain, fake = make(None)
fake.choice = 1
brain.decide(state())
wait(brain)
NOW[0] += 5
moved = [dict(OPTIONS[0], id="1:11")] + OPTIONS[1:]
action, _, _ = brain.decide(state(options=moved))
check("ista radnja iz nove liste", (action or {}).get("id"), "1:11")

print("\n== greske API-ja ==")
request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
brain, fake = make(None)
fake.error = anthropic.APIConnectionError(request=request)
brain.decide(state())
wait(brain)
NOW[0] += 5
action, _, msgs = brain.decide(state())
check("mreza: poruka i pauza", "nova proba za 30 s" in " ".join(msgs), True)
fake.error = None
NOW[0] += 10
brain.decide(state())
wait(brain)
check("pre 30 s ne pita", len(fake.calls), 1)
NOW[0] += 25
brain.decide(state())
wait(brain)
check("posle 30 s pita", len(fake.calls), 2)

brain, fake = make(None)
fake.error = anthropic.AuthenticationError("invalid x-api-key", response=httpx2.Response(401, request=request), body=None)
brain.decide(state())
wait(brain)
NOW[0] += 5
action, _, msgs = brain.decide(state())
check("los kljuc: LUMI iskljucena", ("LUMI iskljucena" in " ".join(msgs), brain.player.available), (True, False))
NOW[0] += 25  # besposlen 20+ s -> pravila nadju zabavu
action, _, msgs = brain.decide(state())
check("dalje biraju pravila", (action or {}).get("reason"), "dosadno mu je")
check("Claude vise nije pitan", len(fake.calls), 1)

print("\n== trosak u granicama ==")
lumi.MAX_CALLS_PER_HOUR, lumi.COST_REPORT_EVERY = 2, 2
brain, fake = make(None)
all_msgs = []
for _ in range(4):
    _, _, msgs = brain.decide(state())
    all_msgs += msgs
    wait(brain)
    NOW[0] += 5
    _, _, msgs = brain.decide(state(last_action={"id": "x", "ok": True}))
    all_msgs += msgs
    brain.pending = None
    brain.quiet_until = 0
    NOW[0] += 10
check("najvise 2 pitanja na sat", len(fake.calls), 2)
check("ispis troska", any(m.startswith("LUMI trosak: 2 odluka, 3600 + 80 tokena, ~$0.00") for m in all_msgs), True)
check("racun troska", round(brain.player.cost(), 4), round((3600 * 1 + 80 * 5) / 1e6, 4))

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
check("racuni pre svega, bez Claude-a", ((action or {}).get("id"), len(fake.calls)), ("8:80", 0))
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
brain, fake = make(None)
brain.decide(state(options=OPTIONS + [FIX_TV]))
wait(brain)
shown = fake.calls[-1]["messages"][0]["content"]
check("elektroniku ne popravlja i LUMI je ne vidi", ("Repair Electronics" in shown, len(fake.calls)), (False, 1))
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
check("higijena 0, tus pokvaren: popravka", ((action or {}).get("id"), action and action["reason"], len(fake.calls)),
      ("3:31", "hygiene 0%, a tus/kada je pokvaren - prvo popravka", 0))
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
prompt = lumi.build_prompt(state() | {"skills": {"HomestyleCooking": 1, "Logic": 2}}, OPTIONS, [])
check("LUMI zna vestine", "Skills: HomestyleCooking 1, Logic 2." in prompt, True)
check("i zasto nema sporeta", "the stove is off-limits (fire risk)" in prompt, True)
check("vestina 3: bez napomene", "off-limits" in lumi.build_prompt(state() | {"skills": {"HomestyleCooking": 3}}, OPTIONS, []), False)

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
check("Claude nije pitan", len(fake.calls), 0)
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
wait(brain)
check("krece da jede: LUMI se ne pita", (action, want, len(fake.calls)), (None, False, 0))
s = state(needs={"hunger": 30}, doing=["sim-stand"])
s["queue"] = ["Food Eat Active"]
action, _, _ = brain.decide(s)
check("gladan, ali jelo ceka u redu: ne prekida", action, None)
s = state(doing=["sim-stand"])
s["queue"] = ["si Career HighSchool"]
action, _, _ = brain.decide(s)
wait(brain)
check("polazi u skolu: nista", (action, len(fake.calls)), (None, 0))
s = state(doing=["sim-stand", "reaction SmellBad"][:1])
s["queue"] = ["stand Passive", "idle Hunger", "reaction SmellBad"]
brain.decide(s)
wait(brain)
check("samo pasivno u redu: slobodan, pita LUMI", len(fake.calls), 1)

print("\n== pokvarena hrana ==")
SPOILED = {"id": "9:91", "action": "generic consume food", "object": "Food Cereal (spoiled)", "distance": 1.0}
EMPTY = {"id": "9:92", "action": "cleanup Dishes Aggregate", "object": "Food MacNCheese (empty plate)", "distance": 1.1}
action, _, _ = rules.RuleBrain().decide(state(needs={"hunger": 15}, options=[SPOILED, EMPTY] + OPTIONS))
check("gladan 15%: uzina, ne pokvaren tanjir", (action or {}).get("id"), "2:20:0")
brain, fake = make(None)
brain.decide(state(options=[SPOILED, EMPTY] + OPTIONS))
wait(brain)
shown = fake.calls[-1]["messages"][0]["content"]
check("LUMI ne vidi pokvaren obrok", "Food Cereal (spoiled)" in shown, False)
check("prazan tanjir vidi, sa oznakom", "cleanup Dishes Aggregate (Food MacNCheese (empty plate), 1.1 m)" in shown, True)

print("\n== bez ANTHROPIC_API_KEY ==")
brain = lumi.LumiBrain(lumi.LumiPlayer(None))
check("samo pravila", sims_bot.describe_brain(brain), "Odluke: samo pravila (nema ANTHROPIC_API_KEY).")
action, _, _ = brain.decide(state(needs={"hygiene": 30}))
check("pravila rade", (action or {}).get("id"), "3:30")
check("testovi mogu da iskljuce LUMI", type(sims_bot.make_brain("rules", log_dir)).__name__, "RuleBrain")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
