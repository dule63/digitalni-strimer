"""Lista radnji u delovima: cela kuca, bez zasecanja (lazna igra, Python 3.7).

Kao u igri: puno predmeta blizu Sima (dnevna soba) i tus daleko u kupatilu.
Stara lista (120 ms odjednom) nije stizala do tusa.
    py -3.7 test_sims_scan.py
"""

import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_game as fg  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


root = tempfile.mkdtemp()
mods = os.path.join(root, "The Sims 4", "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(os.path.join(REPO, "sims_mod", "dist", "LumiSims.ts4script"), script)
sys.path.insert(0, script)

import lumi_sims  # noqa: E402,F401
from lumi_sims import game_api, ticker  # noqa: E402

T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
sent = []
T.bridge.offer = sent.append
T.bridge.take_reply = lambda: None
fg.Zone().on_loading_screen_animation_finished()
alarm = fg.ALARMS[-1]

# Dnevna soba: 30 razlicitih ukrasa blizu Sima, svaki sa 2 radnje.
for i in range(30):
    fg.OBJECTS.append(fg.GameObject(
        1000 + i, "object_decor%02d" % i, fg.pos(0.5 + i * 0.03, 0.2),
        [fg.aff("decor%02d_Admire" % i, 7000 + 2 * i), fg.aff("decor%02d_Touch" % i, 7001 + 2 * i)]))
SHOWER = fg.GameObject(1100, "object_shower", fg.pos(9, 3), [fg.aff("shower_TakeShower", 7500)],
                       definition_name="ShowerSC1x1")
fg.OBJECTS.append(SHOWER)

# Igra proverava radnju ~4 ms (kao u pravoj igri na velikim predmetima).
real_test = fg.FakeSim.test_super_affordance


def slow_test(self, affordance, target, context, picked_object=None):
    end = time.perf_counter() + 0.004
    while time.perf_counter() < end:
        pass
    return real_test(self, affordance, target, context, picked_object)


fg.FakeSim.test_super_affordance = slow_test

print("\n== jedna lista u delovima ==")
scan = game_api.OptionScan(fg.LUMI_SIM)
steps = 0
while not scan.step():
    steps += 1
    assert steps < 200
stats = scan.stats
labels = [o["action"] for o in scan.options]
print("      stats:", stats)
check("stigla do tusa u kupatilu", "shower TakeShower" in labels, True)
check("vise delova", stats["steps"] > 5, True)
check("nijedan deo ne zaseca (<= 25 ms)", stats["max_step_ms"] <= 25, True)
check("ukupno > 120 ms (stara lista bi stala)", stats["ms"] > 120, True)
check("i dalje najblizi prvi", labels[0], "decor00 Admire")

print("\n== ista lista kao cela odjednom (lumi.options) ==")
full, full_stats = game_api.available_actions(fg.LUMI_SIM)
check("iste radnje istim redom", [o["id"] for o in scan.options], [o["id"] for o in full])
check("lumi.options odjednom (1 deo)", full_stats["steps"], 1)

print("\n== kroz tajmere: deo liste na 0.1 s, lista ide uz stanje kad je gotova ==")
scan_alarm = fg.REAL_ALARMS[-1]
check("tajmer po stvarnom vremenu", (scan_alarm.span, scan_alarm.owner is T), (("real_seconds", 0.1), True))
ticker.SEND_EVERY_SECONDS = 0.0  # salji na svakom tiku, da se vidi svaki korak
game_api.offer_pairs({"stara": object()})
T.want_options = True
T._scan = T._ready = None
sent.clear()
for _ in range(100):
    scan_alarm.fire()  # deo liste
    alarm.fire()       # tik igre: slanje
    if sent and "options" in sent[-1]:
        break
    check_pairs = dict(game_api._OFFERED_PAIRS)
with_options = [s for s in sent if "options" in s]
check("stanja bez liste dok se pravi", len(sent) - len(with_options) > 3, True)
check("tacno jedna gotova lista", len(with_options), 1)
check("dok se pravi, zadaje se iz stare liste", list(check_pairs), ["stara"])
shower = next(o for o in with_options[0]["options"] if o["action"] == "shower TakeShower")
check("tus ponudjen botu", shower["object"], "ShowerSC1x1")
check("bot sme da zada tus", shower["id"] in T.offered, True)
ok_, result = T.execute(shower["id"], "hygiene 9%")
check("tus zadat", (ok_, fg.PUSHED[-1][0]), (True, "shower_TakeShower"))
scan_alarm.fire()
check("posle slanja krece nova lista", T._scan is not None, True)

print("\n== bot kaze da mu ne treba lista ==")
T.want_options = False
scan_alarm.fire()
check("lista se ne pravi", (T._scan, T._ready), (None, None))

print("\n== igra nema tajmer po stvarnom vremenu: lista na tiku igre ==")
alarms_mod = sys.modules["alarms"]
real_add = alarms_mod.add_alarm_real_time


def missing(*args, **kwargs):
    raise AttributeError("add_alarm_real_time")


alarms_mod.add_alarm_real_time = missing
T.start()
check("stari tajmeri ugaseni", (alarm.cancelled, scan_alarm.cancelled), (True, True))
check("bez tajmera za listu", T._scan_timer, None)
alarm = fg.ALARMS[-1]
T.want_options = True
sent.clear()
for _ in range(100):
    alarm.fire()
    if sent and "options" in sent[-1]:
        break
check("lista ipak stigne", "shower TakeShower" in [o["action"] for o in sent[-1].get("options", [])], True)
alarms_mod.add_alarm_real_time = real_add
T.start()
check("tajmer za listu opet radi", T._scan_timer is fg.REAL_ALARMS[-1], True)

print("\n== predmet nestane usred liste ==")
fg.FakeSim.test_super_affordance = real_test
scan = game_api.OptionScan(fg.LUMI_SIM)
scan.step(budget_seconds=0)
gone = fg.OBJECTS[-2]  # poslednji ukras


def destroyed(context):
    raise RuntimeError("objekat je unisten")


gone.super_affordances = destroyed
fg.TV.super_affordances = destroyed
while not scan.step(budget_seconds=0):
    pass
labels = [o["action"] for o in scan.options]
check("lista zavrsena bez pada", "shower TakeShower" in labels, True)
check("unisteni predmeti preskoceni", ("decor29 Admire" in labels, "tv WatchKids" in labels), (False, False))
del gone.super_affordances
del fg.TV.super_affordances

print("\n== tanjiri hrane: svaki posebno (svez cereal iza prljavog) ==")
DIRTY = fg.GameObject(1200, "object_food_cereal", fg.pos(0.3, -0.3), [fg.aff("cleanup_Dishes_Aggregate", 7600)],
                      definition_name="Food_Cereal")
FRESH = fg.GameObject(1201, "object_food_cereal", fg.pos(0.4, -0.4), [fg.aff("generic_consume_food", 7601),
                                                                     fg.aff("cleanup_Dishes_Aggregate", 7600)],
                      definition_name="Food_Cereal")
fg.OBJECTS.extend([DIRTY, FRESH])
full, _ = game_api.available_actions(fg.LUMI_SIM)
cereal = [(o["action"], o["id"].split(":")[0]) for o in full if o["object"] == "Food Cereal"]
check("oba tanjira, a svez nudi jelo", cereal,
      [("cleanup Dishes Aggregate", "1200"), ("generic consume food", "1201"), ("cleanup Dishes Aggregate", "1201")])
extra = [fg.GameObject(1300 + i, "object_food_chips", fg.pos(0.5, 0.5), [fg.aff("cleanup_Dishes_Aggregate", 7600)],
                       definition_name="Food_Chips") for i in range(10)]
fg.OBJECTS.extend(extra)
full, _ = game_api.available_actions(fg.LUMI_SIM)
check("najvise 8 tanjira", len({o["id"].split(":")[0] for o in full if o["object"].startswith("Food")}), 8)
check("obicni predmeti i dalje jednom po vrsti", sum(1 for o in full if o["action"] == "lamp TurnOn"), 1)
for obj in [DIRTY, FRESH] + extra:
    fg.OBJECTS.remove(obj)

print("\n== oznake tanjira: pokvaren / prazan ==")
import types as _t  # noqa: E402


def plate(oid, x, freshness, consumable):
    obj = fg.GameObject(oid, "object_food_tilapia", fg.pos(x, 0.9), [fg.aff("generic_consume_food", 7800)],
                        definition_name="Food_PanFriedTilapia")
    states = {type("Freshness", (), {}): type(freshness, (), {}),
              type("Consumable", (), {}): type(consumable, (), {})}
    obj.state_component = _t.SimpleNamespace(_states=states)
    return obj


plates = [plate(1500, 0.1, "Freshness_Fresh", "Consumable_Full"),
          plate(1501, 0.2, "Freshness_Spoiled", "Consumable_Full"),
          plate(1502, 0.3, "Freshness_Fresh", "Consumable_Empty"),
          plate(1503, 0.4, "Freshness_Stale", "Consumable_Full")]
fg.OBJECTS.extend(plates)
full, _ = game_api.available_actions(fg.LUMI_SIM)
labels = {o["id"].split(":")[0]: o["object"] for o in full if o["object"].startswith("Food PanFried")}
check("svez bez oznake", labels.get("1500"), "Food PanFriedTilapia")
check("pokvaren", labels.get("1501"), "Food PanFriedTilapia (spoiled)")
check("prazan tanjir", labels.get("1502"), "Food PanFriedTilapia (empty plate)")
check("ustajao", labels.get("1503"), "Food PanFriedTilapia (stale)")
check("bez stanja (lazni stari tanjiri) i dalje radi", game_api.food_tags(fg.FRIDGE), [])
for obj in plates:
    fg.OBJECTS.remove(obj)

print("\n== zbirna radnja (Clean Up tanjira): dozvola za igraca tek posle testa, kao u meniju igre ==")


class AggregateSuperInteraction:
    pass


# Igra pre testa drzi odgovor poslednje provere (proba 2026-10-28: False), a test ga postavi iznova.
STALE = fg.aff("cleanup_Dishes_Aggregate", 7900, user=False, base=AggregateSuperInteraction)
NEVER = fg.aff("maid_Cleanup_Aggregate", 7901, user=False, base=AggregateSuperInteraction)
OLD_PLAIN = fg.aff("object_SecretThing", 7902, user=False)
PLATE = fg.GameObject(1600, "object_food_cereal", fg.pos(0.2, 0.2), [STALE, NEVER, OLD_PLAIN], definition_name="Food_Cereal")
real_test = fg.FakeSim.test_super_affordance


def test_sets_user_directed(self, affordance, target, context, picked_object=None):
    if affordance is STALE:
        STALE.allow_user_directed = True      # test zbirne radnje postavi pravi odgovor
    return real_test(self, affordance, target, context, picked_object)


fg.FakeSim.test_super_affordance = test_sets_user_directed
fg.OBJECTS.append(PLATE)
full, _ = game_api.available_actions(fg.LUMI_SIM)
offered = sorted(o["action"] for o in full if o["id"].startswith("1600:"))
check("tanjir na spisku sa Clean Up; zbirna koja ni posle testa ne sme i obicna bez dozvole ne",
      offered, ["cleanup Dishes Aggregate"])
fg.OBJECTS.remove(PLATE)
fg.FakeSim.test_super_affordance = real_test

print("\n== korak B: stanje kuce iz igre (house) ==")
NEAR_STOVE_ID, FAR_STOVE_ID, FAR_AWAY_ID = 1700, 1701, 1702
NEAR_STOVE = fg.GameObject(NEAR_STOVE_ID, "object_stoveMinor", fg.pos(0.3, 0.3), [fg.aff("stoveMinor_Cook", 7950)],
                           states={"Test_State": "Test_Ok"})
FAR_STOVE = fg.GameObject(FAR_STOVE_ID, "object_stoveMinor", fg.pos(8.0, 4.0),
                          [fg.aff("stoveMinor_Cook", 7950), fg.aff("stoveMinor_Repair", 7951)],
                          states={"Test_State": "Test_Broken"})
FAR_AWAY = fg.GameObject(FAR_AWAY_ID, "object_trashcanOutdoor", fg.pos(30.0, 20.0), [fg.aff("trashcan_Empty", 7952)],
                         states={"Test_State": "Test_Broken"})
OFF_LOT = fg.GameObject(1703, "object_neighborThing", fg.pos(1.0, 1.0), [fg.aff("neighbor_Touch", 7953)],
                        states={"Test_State": "Test_Broken"}, on_lot=False)
STATE_OBJECTS = [NEAR_STOVE, FAR_STOVE, FAR_AWAY, OFF_LOT]
fg.OBJECTS.extend(STATE_OBJECTS)


def scan(quiet):
    found = game_api.OptionScan(fg.LUMI_SIM, quiet=quiet)
    while not found.step(budget_seconds=None):
        pass
    return found


def house_of(found):
    return found.house


def options_of(found):
    return found.options


def has_options(found, oid):
    return any(o["id"].startswith("%d:" % oid) for o in options_of(found))


check("bez spiska obicnih stanja: nema house", house_of(scan(quiet=None)), [])
check("prazan spisak je kao bez spiska", house_of(scan(quiet=())), [])
found = scan(quiet=("Test_Ok",))
check("dalji pokvaren sporet je u house", sorted(h["id"] for h in house_of(found)),
      sorted([str(FAR_STOVE_ID), str(FAR_AWAY_ID)]))
row = next(h for h in house_of(found) if h["id"] == str(FAR_STOVE_ID))
check("red u house", {k: v for k, v in row.items() if k != "distance"},
      {"id": str(FAR_STOVE_ID), "object": "stoveMinor", "obj_type": "object_stoveMinor", "states": ["Test_Broken"]})
check("radnje daljeg sporeta su na spisku", has_options(found, FAR_STOVE_ID), True)
check("i blizi isti sporet ostaje", has_options(found, NEAR_STOVE_ID), True)
check("obicno stanje nije u house", [h["id"] for h in house_of(scan(quiet=("Test_Ok", "Test_Broken")))], [])
check("'$' = tacno ime: Test_Ok$ ne pokriva Test_Broken",
      sorted(h["id"] for h in house_of(scan(quiet=("Test_Ok$",)))), sorted([str(FAR_STOVE_ID), str(FAR_AWAY_ID)]))
check("'$' = tacno ime: Test_Ok$ pokriva Test_Ok", any(h["id"] == str(NEAR_STOVE_ID) for h in house_of(scan(quiet=("Test_Ok$",)))),
      False)
check("pokvaren predmet van 25 m se ipak pregleda", has_options(found, FAR_AWAY_ID), True)
check("predmet van placa nije u house", any(h["id"] == "1703" for h in house_of(found)), False)
decor = [fg.GameObject(2000 + i, "object_bulk%03d" % i, fg.pos(0.1 + i * 0.01, 0.1), [fg.aff("bulk%03d_Look" % i, 8000 + i)])
         for i in range(100)]
fg.OBJECTS.extend(decor)
check("vise od 80 predmeta: pokvaren ostaje", has_options(scan(quiet=("Test_Ok",)), FAR_STOVE_ID), True)
for obj in decor + STATE_OBJECTS:
    fg.OBJECTS.remove(obj)
odd = [fg.GameObject(3000 + i, "object_lampOdd", fg.pos(2.0 + i * 0.1, 3.0), [fg.aff("lampOdd_Touch", 8500)],
                     states={"Test_State": "Test_Weird"}) for i in range(40)]
fg.OBJECTS.extend(odd)
found = scan(quiet=("Test_Ok",))
scanned = {o["id"].split(":")[0] for o in found.options if o["id"].startswith("3")}
# +1: obican pregled okoline i dalje pregleda jedan predmet te vrste (prvi van ogranicenja).
check("40 predmeta u cudnom stanju: svi su u house, pregleda se najvise 30 najblizih (+1 obican)",
      (len(found.house), len(scanned), "3000" in scanned, "3039" in scanned),
      (40, game_api.MAX_UNUSUAL_OBJECTS + 1, True, False))
for obj in odd:
    fg.OBJECTS.remove(obj)

print("\n== korak B: bot salje spisak obicnih stanja ==")
T._handle_reply({"want_options": True, "quiet_states": ["Test_Ok"]})
check("mod zapamti spisak", T.quiet_states, ("Test_Ok",))
T._handle_reply({"want_options": True})
check("odgovor bez spiska ne brise zapamceni", T.quiet_states, ("Test_Ok",))

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
