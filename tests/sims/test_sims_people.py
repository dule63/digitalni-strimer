"""Ljudi oko Sima: ko je na placu i ispred kuce, odnos, razgovor, krevet (korak C; lazna igra, Python 3.7).

    py -3.7 tests\\sims\\test_sims_people.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_game as fg  # noqa: E402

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
shutil.copy(fg.TS4SCRIPT, script)
sys.path.insert(0, script)
import lumi_sims  # noqa: E402,F401
from lumi_sims import people, snapshot  # noqa: E402

SIM_INFO = fg.LUMI_SIM
TWIN_BED = fg.GameObject(4001, "object_bedTwin", fg.pos(5, 5), [fg.aff("bed_Sleep_Twin", 9101)])
fg.OBJECTS.append(TWIN_BED)
TWIN_BED_ID = TWIN_BED.id
FRIENDLY_CAT = fg.FRIENDLY

DAVID = fg.FakePerson(901, "David", "Rogers", household=True, age="ADULT", position=fg.pos(1, 1), room=3,
                      doing=[fg.FakeMixer("sim_Chat", is_super=True),
                             fg.FakeMixer("mixer_social_Hug_targeted_Friendly_MiddleScore", target=fg.SIM_INSTANCE,
                                          category=FRIENDLY_CAT)],
                      bed=TWIN_BED)
MIA = fg.FakePerson(902, "Mia", "Moon", position=fg.pos(3, 6), room=0,
                    doing=[fg.FakeMixer("frontDoor_RingDoorbell", is_super=True)], situations=["situation_Visit"])
MAID = fg.FakePerson(903, "Maid", "Jones", position=fg.pos(4, 4), room=2,
                     doing=[fg.FakeMixer("maid_Cleanup", is_super=True)], situations=["situation_ServiceNpc_Maid"])
WALKER = fg.FakePerson(904, "Walker", "Lee", position=fg.pos(8, 12), on_lot=False,
                       doing=[fg.FakeMixer("terrain_Walk", is_super=True)])
FAR = fg.FakePerson(905, "Far", "Away", position=fg.pos(80, 80), on_lot=False)
fg.PEOPLE[:] = [DAVID, MIA, MAID, WALKER, FAR]
fg.GROUP[:] = [DAVID]
fg.RELATIONS.update({901: (35.0, 0.0, ["Friend"]), 902: (5.0, 0.0, [])})

print("\n== ljudi na placu i ispred kuce ==")
rows = people.people(SIM_INFO)
by_name = {r["name"]: r for r in rows}
check("svi ljudi, bez naseg Sima", sorted(p["name"] for p in rows), ["David Rogers", "Maid Jones", "Mia Moon", "Walker Lee"])
check("ukucanin", by_name["David Rogers"]["household"], True)
check("gost na vratima", (by_name["Mia Moon"]["at_door"], by_name["Mia Moon"]["household"]), (True, False))
check("ukucanin nije na vratima", by_name["David Rogers"]["at_door"], False)
check("sobarica je sluzba", by_name["Maid Jones"]["service"], True)
check("gost nije sluzba", by_name["Mia Moon"]["service"], False)
check("prolaznik je na ulici", by_name["Walker Lee"]["here"], "street")
check("David je u kuci", (by_name["David Rogers"]["here"], by_name["David Rogers"]["room"]), ("house", 3))
check("Mia je na placu, napolju", by_name["Mia Moon"]["here"], "lot")
check("odnos", (by_name["David Rogers"]["friendship"], by_name["David Rogers"]["bits"]), (35.0, ["Friend"]))
check("starost", by_name["David Rogers"]["age"], "ADULT")
check("David je u grupi sa nama", by_name["David Rogers"]["with_us"], True)
check("Davidov krevet", by_name["David Rogers"]["bed"], str(TWIN_BED_ID))
check("najblizi prvi", rows[0]["name"], "David Rogers")

print("\n== razgovor ==")
talk = people.talk(SIM_INFO)
check("David je u razgovoru sa nama", talk["with"], ["901"])
check("David nam radi zagrljaj", [i["action"] for i in talk["incoming"]], ["mixer social Hug targeted Friendly MiddleScore"])
check("kategorija zagrljaja", [i["category"] for i in talk["incoming"]], [str(FRIENDLY_CAT.guid64)])

print("\n== nevolja ukucanina ==")
DAVID.on_fire = True
DAVID.sim_info._needs = {"motive_Hunger": -95.0}
DAVID.sim_info._buffs = ["buff_Illness_Sick"]
check("gori, gladan, bolestan", people.people(SIM_INFO)[0]["trouble"], ["hunger", "fire", "sick"])
DAVID.on_fire, DAVID.sim_info._needs, DAVID.sim_info._buffs = False, None, []

print("\n== kreveti ==")
fg.LUMI_BED[0] = None
check("vlasnici kreveta", people.bed_owners(SIM_INFO), {str(TWIN_BED_ID): "901"})

print("\n== greska jednog polja ne brise red ==")
real = fg.RelationshipTracker.get_relationship_score


def broken(self, target_sim_id, track):
    raise RuntimeError("patch igre")


fg.RelationshipTracker.get_relationship_score = broken
row = next(r for r in people.people(SIM_INFO) if r["id"] == "901")
check("pukne odnos: ostala polja stizu", (row["name"], row["friendship"], row["household"]), ("David Rogers", 0.0, True))
fg.RelationshipTracker.get_relationship_score = real

print("\n== stanje ==")
snap = snapshot.build()
check("stanje ima people, talk i categories", {"people", "talk", "categories"} <= set(snap), True)
check("kategorija iz razgovora je u stanju", str(FRIENDLY_CAT.guid64) in snap.get("categories", {}), True)
check("bez gresaka", snap["errors"], [])
check("starost naseg Sima", snap.get("age"), "TEEN")

fg.PEOPLE[:] = []
fg.GROUP[:] = []
check("bez ljudi: prazno", (people.people(SIM_INFO), people.talk(SIM_INFO)), ([], {"with": [], "incoming": []}))

print("\n== C2: aspiracija i zelje ==")
import types  # noqa: E402

OBJ_DONE = types.SimpleNamespace(display_text=fg.loc(0xA101))
OBJ_OPEN = types.SimpleNamespace(display_text=fg.loc(0xA102))
MILESTONE_1 = types.SimpleNamespace(display_name=fg.loc(0xA111), objectives=(OBJ_DONE,))
MILESTONE_2 = types.SimpleNamespace(display_name=fg.loc(0xA112), objectives=(OBJ_DONE, OBJ_OPEN))
# Igra vraca parove (nivo, etapa) - AspirationTrack._sorted_aspirations (proba 27.11: etapa je bila prazna).
TRACK = types.SimpleNamespace(display_text=fg.loc(0xA100), get_aspirations=lambda: ((1, MILESTONE_1), (2, MILESTONE_2)))
fg.LUMI_SIM.aspiration_tracker = types.SimpleNamespace(
    active_track=TRACK, milestone_completed=lambda m: m is MILESTONE_1, objective_completed=lambda o: o is OBJ_DONE)
# Tekst zelje daje cilj u mestu (goal_instance.get_display_name), kao WhimsTracker.send_goals_update.
WANTS = [types.SimpleNamespace(whim=object(), goal_instance=types.SimpleNamespace(get_display_name=lambda: fg.loc(0xA201))),
         types.SimpleNamespace(whim=None, goal_instance=None),
         types.SimpleNamespace(whim=object(), goal_instance=types.SimpleNamespace(get_display_name=lambda: fg.loc(0xA202)))]
fg.LUMI_SIM.whim_tracker = types.SimpleNamespace(slots_gen=lambda: iter(WANTS))
asp = people.aspiration(SIM_INFO)
check("mod: aspiracija i etapa", (asp["name"]["key"], asp["milestone"]["key"], [o["done"] for o in asp["objectives"]]),
      ("0x0000A100", "0x0000A112", [True, False]))
check("mod: zelje (bez praznih mesta)", [w["key"] for w in people.wants(SIM_INFO)], ["0x0000A201", "0x0000A202"])
fg.LUMI_SIM.aspiration_tracker._active_aspiration = MILESTONE_1
check("mod: trenutna etapa iz igre (_active_aspiration)", people.aspiration(SIM_INFO)["milestone"]["key"], "0x0000A111")
del fg.LUMI_SIM.aspiration_tracker._active_aspiration
snap = snapshot.build()
check("stanje ima aspiraciju i zelje", (snap["aspiration"]["name"]["key"], len(snap["wants"])), ("0x0000A100", 2))
del fg.LUMI_SIM.aspiration_tracker, fg.LUMI_SIM.whim_tracker
check("bez aspiracije: None i prazne zelje", (people.aspiration(SIM_INFO), people.wants(SIM_INFO)), (None, []))

print("\n== ugnezdeni tekst igre nosi i svoje delove (proba 27.11: 'Have Dinner' -> '… (3)') ==")


def tok(raw_text="", first="", last="", text_string=None, number=0):
    return types.SimpleNamespace(raw_text=raw_text, first_name=first, last_name=last,
                                 text_string=text_string or types.SimpleNamespace(hash=0, tokens=()), number=number)


RECIPE = types.SimpleNamespace(hash=0xB2074807, tokens=())
INNER = types.SimpleNamespace(hash=0x7F13707D, tokens=(tok(first="Ervin", last="Rogers"), tok(), tok(text_string=RECIPE)))
LABEL = types.SimpleNamespace(hash=0x0EF51AAC, tokens=(tok(text_string=INNER), tok(number=3)))
from lumi_sims import game_api as _ga  # noqa: E402
check("ugnezdeni tekst: kljuc i njegovi delovi", _ga._loc_text(LABEL),
      {"key": "0x0EF51AAC", "tokens": [{"key": "0x7F13707D", "tokens": ["Ervin Rogers", "", {"key": "0xB2074807"}]}, "3"]})
DEEP = LABEL
for _ in range(6):
    DEEP = types.SimpleNamespace(hash=0x1, tokens=(tok(text_string=DEEP),))
check("ugnezdeno preduboko: staje, ne puca", isinstance(_ga._loc_text(DEEP), dict), True)

print("\n== plumbob: LUMI uvek igra svog Sima (proba 27.11: sejv se ucitao sa Davidom) ==")
from lumi_sims import game_api, ticker  # noqa: E402


class SwitchClient:
    def __init__(self, active):
        self.active_sim_info, self.switched = active, []

    def set_active_sim_info(self, sim_info):
        self.switched.append(sim_info.first_name)
        self.active_sim_info = sim_info
        return True


ERVIN_HOME = fg.FakePerson(951, "Ervin", "Rogers", household=True)
ERVIN_AWAY = fg.FakePerson(952, "Mila", "Rogers", household=True)
ERVIN_AWAY.sim_info._instance = None   # u skoli: nije u igri (nema instance)
fg.PEOPLE[:] = [ERVIN_HOME, ERVIN_AWAY]
real_client = fg.GAME["client"]
client = fg.GAME["client"] = SwitchClient(fg.LUMI_SIM)
check("prebaci na ukucanina kod kuce", (game_api.switch_active_sim("Ervin Rogers"), client.switched),
      ((True, "prebacen"), ["Ervin"]))
check("vec je on: nista", (game_api.switch_active_sim("Ervin Rogers"), client.switched),
      ((True, "vec je aktivan"), ["Ervin"]))
client.active_sim_info = fg.LUMI_SIM
check("nije kod kuce: ne prebacuje", (game_api.switch_active_sim("Mila Rogers")[0], client.switched), (False, ["Ervin"]))
check("nema ga u domacinstvu", game_api.switch_active_sim("Neko Drugi"), (False, "nema ga u domacinstvu"))
client.switched.clear()
T = ticker.Ticker() if hasattr(ticker, "Ticker") else None
handler = getattr(ticker, "handle_play_as", None)
check("ticker zna za play_as", callable(handler), True)
if callable(handler):
    handler("Ervin Rogers", now=100.0)
    handler("Ervin Rogers", now=101.0)   # isti zahtev odmah posle: ne pokusava ponovo
    client.active_sim_info = fg.LUMI_SIM
    handler("Ervin Rogers", now=106.0)   # posle 5 s: nov pokusaj
    check("mod prebacuje najvise na 5 s", client.switched, ["Ervin", "Ervin"])
fg.GAME["client"] = real_client
fg.PEOPLE[:] = []

print("\n== kamera na Sima (zahtev bota focus_sim, proba 27.11: strelice su odvele kameru) ==")
fg.FOCUSED.clear()
fg.FakeSim.is_on_active_lot = lambda self: True
check("Sim na placu: kamera na njega", (game_api.focus_active_sim(), fg.FOCUSED), ((True, "focus_on_object"), [("object", 800, False)]))
fg.FakeSim.is_on_active_lot = lambda self: False
fg.FOCUSED.clear()
check("Sim nije na placu (skola): kamera se ne dira", (game_api.focus_active_sim(), fg.FOCUSED), ((False, "Sim nije na placu"), []))
fg.FakeSim.is_on_active_lot = lambda self: True
handler = getattr(ticker, "handle_focus_sim", None)
check("ticker zna za focus_sim", callable(handler), True)
if callable(handler):
    fg.FOCUSED.clear()
    for number in (1, 1, 1, 2, None):
        handler(number)
    check("kamera se pomera samo na nov broj zahteva", len(fg.FOCUSED), 2)
del fg.FakeSim.is_on_active_lot

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
