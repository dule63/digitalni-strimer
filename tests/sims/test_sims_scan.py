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

print("\n== korak C: radnje na Simovima, na sebi i telefon ==")
from collections import Counter  # noqa: E402

FRIENDLY_GUID, JOKES_GUID = fg.FRIENDLY.guid64, fg.JOKES.guid64


def mixer(name, guid, cat):
    return type(name, (), {"guid64": guid, "allow_user_directed": True, "category": cat})


def social(name, guid, mixers, user=False, refused=()):
    # Kao SuperInteraction.potential_pie_menu_sub_interactions_gen u igri: scoring_gsi_handler bez podrazumevane
    # vrednosti, a daje parove (aop, rezultat testa) - meni igre ih ne testira ponovo (ChoiceMenu.add_potential_aops).
    def gen(cls, target, context, scoring_gsi_handler, **kwargs):
        for m in mixers:
            yield fg.FakeAOP(m, target), fg.TestResult(m not in refused)
    return type(name, (), {"guid64": guid, "allow_user_directed": user,
                           "potential_pie_menu_sub_interactions_gen": classmethod(gen)})


CHAT = mixer("mixer_social_Chat_targeted_Friendly", 9501, fg.FRIENDLY)
JOKE = mixer("mixer_social_TellJoke", 9502, fg.JOKES)
MANY = [mixer("mixer_social_Many%02d" % i, 9600 + i, fg.FRIENDLY if i % 2 else fg.JOKES) for i in range(60)]
fg.register(CHAT, JOKE, *MANY)
REFUSED = mixer("mixer_social_Flirt_Refused", 9503, fg.FRIENDLY)
fg.register(REFUSED)
SOCIAL = social("social_Friendly_Super", 9500, [CHAT, JOKE, REFUSED], refused=(REFUSED,))
SOCIAL_MANY = social("social_Many_Super", 9599, MANY)
DAVID = fg.FakePerson(901, "David", "Rogers", household=True, position=fg.pos(1, 1), room=3,
                      affs=[SOCIAL, SOCIAL_MANY, fg.aff("social_GoAway_Neighbor", 9505)])
MIA = fg.FakePerson(902, "Mia", "Moon", position=fg.pos(2, 1), room=3, affs=[SOCIAL])
SHOWER_C = fg.GameObject(4101, "object_showerC", fg.pos(0.4, 0.1), [fg.aff("showerC_TakeShower", 9701)])
SHOWER_C.users = [DAVID]
BED_C = fg.GameObject(4102, "object_bedTwinC", fg.pos(0.5, 0.1), [fg.aff("bedTwinC_Sleep", 9702)])
DAVID.bed = BED_C
fg.OBJECTS.extend([SHOWER_C, BED_C])
fg.PEOPLE[:] = [DAVID, MIA]
fg.FakeSim._super_affordances = fg.register(fg.aff("sim_Daydream", 9801), fg.aff("homework_DoHomework", 9802))
PHONE_AFFS = fg.register(fg.aff("phone_Picker_Chat", 9901, base=fg.PickerSuperInteraction),
                         fg.aff("purchase_Vacation_phone", 9902, base=fg.PickerSuperInteraction),
                         fg.aff("phone_PayBills", 9903))
fg.FakeSim.potential_phone_interactions = lambda self, ctx: iter([fg.FakeAOP(a, self) for a in PHONE_AFFS])
found = scan(quiet=None)
opts = found.options
check("mikser na Davidu je na spisku", any(o["action"].startswith("mixer social Chat") and o.get("person") == "901"
                                           for o in opts), True)
chat = next((o for o in opts if o["action"].startswith("mixer social Chat") and o.get("person") == "901"), {})
check("mikser ima kategoriju i metu", (chat.get("category"), chat.get("target")), (str(FRIENDLY_GUID), "other"))
check("id miksera nosi guid miksera", chat.get("id", "").split(":")[:2], ["901", str(CHAT.guid64)])
check("par miksera je sacuvan (ruke i mod ga zadaju)",
      getattr(found.pairs.get(chat.get("id")), "affordance", None) is CHAT, True)
check("mikser koji je igra odbila (rezultat testa) nije na spisku",
      any(o["action"].startswith("mixer social Flirt") for o in opts), False)
check("drustvena radnja bez allow_user_directed daje miksere, a sama nije na spisku",
      any(o["action"] == "social Friendly Super" for o in opts), False)
check("obicna radnja na Simu ostaje",
      any(o["action"] == "social GoAway Neighbor" and o.get("person") == "901" for o in opts), True)
check("radnja na sebi", any(o.get("target") == "self" and o["action"] == "sim Daydream" for o in opts), True)
check("domaci na sebi (iz inventara, bez ekrana inventara)",
      any(o.get("target") == "self" and "homework" in o["action"].lower() for o in opts), True)
check("telefon: Chat (prozor za izbor) je na spisku",
      any(o.get("source") == "phone" and "Picker Chat" in o["action"] for o in opts), True)
check("telefon: id je phone:...", all(o["id"].startswith("phone:") for o in opts if o.get("source") == "phone")
      and any(o.get("source") == "phone" for o in opts), True)
check("telefon: Vacation picker nije", any("Vacation" in o["action"] for o in opts), False)
check("telefon: racuni", any(o["action"] == "phone PayBills" for o in opts), True)

print("\n== telefon: prozor za izbor Sima, kontekst menija telefona (proba 28.11.) ==")
INVITE = fg.aff("phone_Picker_Invite_Over", 9904, base=fg.PickerSuperInteraction)
TEXT = fg.aff("phone_Picker_Text", 9905, base=fg.PickerSuperInteraction)
fg.register(INVITE, TEXT)


class _MenuOnlyAOP(fg.FakeAOP):
    """Kao igra: radnja sa prozorom za izbor prolazi samo iz menija telefona."""

    def test(self, context):
        if context.source != fg.InteractionContext.SOURCE_PIE_MENU:
            return fg.TestResult(False, "needs the phone menu")
        return fg.TestResult(True)


class _NeverAOP(fg.FakeAOP):
    def test(self, context):
        return fg.TestResult(False, "no one to text")


fg.FakeSim.potential_phone_interactions = lambda self, ctx: iter([_MenuOnlyAOP(INVITE, self), _NeverAOP(TEXT, self)])
phone_scan = scan(quiet=None)
invite = next((o for o in phone_scan.options if "Invite Over" in o["action"]), None)
check("Invite Over iz menija telefona je na spisku", invite is not None, True)
check("radnja koju igra ne da ni iz menija nije na spisku",
      any("Picker Text" in o["action"] for o in phone_scan.options), False)
game_api._OFFERED_PAIRS.clear()
game_api._OFFERED_PAIRS.update(phone_scan.pairs)
fg.PUSHED.clear()
ok_push, why_push = game_api.push_action(fg.LUMI_SIM, invite["id"]) if invite else (False, "nema")
check("Invite Over se zadaje kontekstom menija telefona", (ok_push, [p[0] for p in fg.PUSHED]),
      (True, ["phone_Picker_Invite_Over"]))
fg.FakeSim.potential_phone_interactions = lambda self, ctx: iter([fg.FakeAOP(a, self) for a in PHONE_AFFS])
check("dva Sima iste klase: oba pregledana", {o.get("person") for o in opts if o.get("target") == "other"},
      {"901", "902"})
counts = Counter(o["person"] for o in opts if o.get("target") == "other" and "category" in o)
check("najvise 40 miksera po Simu", max(counts.values() or [0]) <= getattr(game_api, "MAX_SOCIALS_PER_PERSON", 0) == 40,
      True)
many = Counter(o.get("category") for o in opts if o.get("person") == "901" and o["action"].startswith("mixer social Many"))
check("kategorije ravnomerno, ne prvih 40", (sum(many.values()) > 0, abs(many[str(FRIENDLY_GUID)] - many[str(JOKES_GUID)]) <= 1),
      (True, True))
shower = next(o for o in opts if o["object"].startswith("showerC"))
bed = next(o for o in opts if o["object"].startswith("bedTwinC"))
check("tus koji koristi David", shower.get("used_by"), ["901"])
check("slobodan predmet nema used_by", "used_by" in bed, False)
check("Davidov krevet", bed.get("bed_owner"), "901")
check("soba predmeta", shower.get("room", "nema"), None)
fg.OBJECTS.append(FAR_STOVE)
order = scan(quiet=("Test_Ok",)).options
first_stove = next(i for i, o in enumerate(order) if o["id"].startswith("%d:" % FAR_STOVE_ID))
first_person = next((i for i, o in enumerate(order) if o.get("target") == "other"), -1)
check("predmet u neobicnom stanju se pregleda pre Simova", 0 <= first_stove < first_person, True)
fg.OBJECTS.remove(FAR_STOVE)
snap_c = {"categories": {}}
ticker.add_option_categories(snap_c, [{"id": "901:9501:0", "category": str(FRIENDLY_GUID)}, {"id": "1:2"}])
check("kategorije radnji idu u stanje (sa roditeljem)", sorted(snap_c["categories"]), sorted([str(FRIENDLY_GUID)]))
snap_j = {}
ticker.add_option_categories(snap_j, [{"id": "901:9502:1", "category": str(JOKES_GUID)}])
check("podkategorija nosi i roditelja", sorted(snap_j["categories"]), sorted([str(JOKES_GUID), str(FRIENDLY_GUID)]))

fg.FakeSim.test_super_affordance = slow_test
timed = game_api.OptionScan(fg.LUMI_SIM)
while not timed.step():
    pass
check("korak ne prelazi 15 ms (uz rezervu)", timed.stats["max_step_ms"] <= 30, True)
fg.FakeSim.test_super_affordance = real_test
fg.PEOPLE[:] = []
fg.FakeSim._super_affordances = ()
del fg.FakeSim.potential_phone_interactions
for obj in (SHOWER_C, BED_C):
    fg.OBJECTS.remove(obj)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
