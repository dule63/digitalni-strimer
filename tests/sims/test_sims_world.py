"""Proba sveta (faza R, R2.1): kamera, ciljevi, kuke za klik i kruzni meni, red radnji
(lazna igra, Python 3.7).

    py -3.7 test_sims_world.py
"""

import os
import shutil
import sys
import tempfile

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
sims = os.path.join(root, "The Sims 4")
mods = os.path.join(sims, "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(os.path.join(REPO, "sims_mod", "dist", "LumiSims.ts4script"), script)
sys.path.insert(0, script)

import lumi_sims  # noqa: E402,F401
from lumi_sims import game_api  # noqa: E402

LOG = os.path.join(sims, "mod_logs", "lumi_sims.log")
ICM = sys.modules["server_commands.interaction_commands"]
CAMERA = sys.modules["camera"]
OBJECT, SIM = fg.PickType.PICK_OBJECT, fg.PickType.PICK_SIM


def log_text():
    return open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""


fg.Zone().on_loading_screen_animation_finished()
SIM_INFO = fg.LUMI_SIM

print("\n== game_api: svet ==")
print("\n-- ciljevi --")
targets = game_api.world_targets(SIM_INFO)
by_kind = {t["kind"]: t for t in targets}
check("vrste redom", [t["kind"] for t in targets], ["fridge", "bed", "toilet", "sim", "self"])
check("id-jevi", [t["id"] for t in targets], [101, 102, 103, 900, 800])
check("frizider", (by_kind["fridge"]["name"], by_kind["fridge"]["pos"], by_kind["fridge"]["level"],
                   by_kind["fridge"]["distance"]), ("fridgeCheap", [2, 0, 0], 0, 2.0))
check("krevet i WC imaju pos i level", [(by_kind[k]["pos"], by_kind[k]["level"]) for k in ("bed", "toilet")],
      [([6, 0, 1], 0), ([4, 0, 4], 0)])
check("drugi Sim po imenu", (by_kind["sim"]["name"], by_kind["sim"]["name_key"], by_kind["sim"]["level"]),
      ("Mia Moon", None, 0))
check("aktivni Sim", (by_kind["self"]["name"], by_kind["self"]["distance"]), ("Lumi Lovelace", 0.0))
check("svaki red ima sva polja", all(set(t) == {"kind", "id", "name", "name_key", "pos", "level", "distance"}
                                     for t in targets), True)
check("Sim van placa: nema ciljeva", game_api.world_targets(fg.SimInfo("Ne", "Postoji")), [])

fg.OTHER_SIM.is_hidden = lambda: True
check("skriveni Sim se ne nudi", [t["kind"] for t in game_api.world_targets(SIM_INFO)],
      ["fridge", "bed", "toilet", "self"])
del fg.OTHER_SIM.is_hidden

print("\n-- kamera --")
fg.FOCUSED.clear()
check("predmet", game_api.focus_camera(101), (True, "focus_on_object"))
check("follow je False", fg.FOCUSED, [("object", 101, False)])
check("Sim je takodje cilj", game_api.focus_camera(900), (True, "focus_on_object"))
ok_missing, why = game_api.focus_camera(424242)
check("nepostojeci id", (ok_missing, why), (False, "nema predmeta 424242"))
fg.CAMERA_FAILS = True
fg.FOCUSED.clear()
check("rezerva: focus_on_position", game_api.focus_camera(101), (True, "focus_on_position"))
check("kamera na polozaj predmeta", fg.FOCUSED, [("position", (2, 0, 0))])
fg.CAMERA_FAILS = False

print("\n-- kuke --")
EVENTS = []
HOOKED = [(CAMERA, "update"), (ICM, "_get_targets_from_pick"), (ICM, "_send_interactable_message"),
          (ICM, "create_pie_menu_message"), (fg.Client, "select_interaction")]
originals = [getattr(owner, name) for owner, name in HOOKED]
game_api.on_world_events(EVENTS.append)
check("sve zakaceno", [getattr(getattr(owner, name), "_lumi_hook", False) for owner, name in HOOKED], [True] * 5)
hooked = [getattr(owner, name) for owner, name in HOOKED]
game_api.on_world_events(EVENTS.append)
check("drugi put ne kaci ponovo", [getattr(owner, name) for owner, name in HOOKED] == hooked, True)
check("originali nisu izgubljeni", all(h.__wrapped__ is o for h, o in zip(hooked, originals)), True)

print("\n-- bez beleske: pokretaci ne daju dogadjaje --")
game_api.world_recording(False)
ICM_PICKS_BEFORE = len(fg.PICKS)
fg.has_choices(101, OBJECT)
message = fg.generate_choices(101, OBJECT, 7)
fg.CLIENT.select_interaction(11, 7)
CAMERA.update(800, fg.pos(1, 2, 3), fg.pos(4, 5, 6), False)
check("nijedan dogadjaj", EVENTS, [])
check("igra je ipak radila svoje", (len(fg.PICKS) - ICM_PICKS_BEFORE, len(message.items), len(fg.INTERACTABLE) > 0), (2, 5, True))
for item in list(fg.SIM_INSTANCE.queue):
    item.cancel("USER_CANCEL", "ciscenje")
fg.CANCELLED.clear()

print("\n-- hover --")
game_api.world_recording(True)
fg.has_choices(101, OBJECT)
check("jedan dogadjaj: hover", [e["what"] for e in EVENTS], ["hover"])
hover = EVENTS[0]
check("hover meta", (hover["target_id"], hover["target"], hover["interactable"]), (101, "fridgeCheap", True))
check("hover nosi pick", (hover["pick"]["type"], hover["pick"]["target_id"], hover["pick"]["target"],
                          hover["pick"]["pos"], hover["pick"]["level"]), ("PICK_OBJECT", 101, "fridgeCheap", [2, 0, 0], 0))
EVENTS.clear()
fg.has_choices(900, SIM)
check("hover na Simu", (EVENTS[0]["target"], EVENTS[0]["pick"]["type"]), ("Mia Moon", "PICK_SIM"))
EVENTS.clear()

print("\n-- meni --")
message = fg.generate_choices(101, OBJECT, 7)
check("igra dobila svoju poruku", type(message).__name__, "PieMenuCreate")
check("jedan dogadjaj: menu (pick nije dogadjaj)", [e["what"] for e in EVENTS], ["menu"])
menu = EVENTS[0]
check("ref, meta, pick", (menu["ref"], menu["target_id"], menu["target"], menu["pick"]["type"]),
      (7, 101, "fridgeCheap", "PICK_OBJECT"))
check("broj stavki", (menu["count"], len(menu["items"])), (5, 5))
check("imena kao kljucevi", [i["name"] for i in menu["items"]],
      [{"key": "0x%08X" % k} for k in (0x6001, 0x6002, 0x6003, 0x6004, 0x6005)])
check("kategorije stavki (0 = nema)", [i["cat"] for i in menu["items"]], [None, 7002, 7003, None, 7001])
check("radnje", [(i["aff"], i["guid"]) for i in menu["items"]],
      [("fridge_GrabSnack", 5001), ("fridge_Clean", 5002), ("fridge_Debug_Refill", 5003),
       ("fridge_ChooseRecipe_Picker", 5006), ("fridge_GrabSnack", 5001)])
check("sigurne: samo obicne", [i["safe"] for i in menu["items"]], [True, True, False, False, False])
check("zabranjena stavka", [i["disabled"] for i in menu["items"]], [False, False, False, False, True])
check("redosled i ocena", [(i["id"], i["priority"], i["score"]) for i in menu["items"]][:2], [(11, 3, 11.0), (12, 0, 12.0)])
cats = menu["categories"]
check("kategorije: sa roditeljima", sorted(cats), ["7001", "7002", "7003"])
check("podkategorija ima roditelja", (cats["7002"]["parent"], cats["7001"]["parent"]), ("7001", None))
check("More Choices je posebna", (cats["7003"]["special"], cats["7001"]["special"]), ("MORE_CATEGORY", None))
check("ime kategorije", cats["7001"]["name"], {"key": "0x00007001"})
check("collapsible i priority", (cats["7002"]["collapsible"], cats["7002"]["priority"]), (True, 2))
check("pick potrosen", game_api._WORLD_EVENTS["pick"], None)
EVENTS.clear()

print("\n-- izbor i kamera --")
result = fg.CLIENT.select_interaction(11, 7)
check("igra je primila izbor", result, True)
select = EVENTS[-1]
check("select", (select["what"], select["choice_id"], select["ref"], select["ok"], select["result"]),
      ("select", 11, 7, True, "True"))
EVENTS.clear()
CAMERA.update(800, fg.pos(1, 3, 2), fg.pos(4, 6, 5.123), False)
check("camera", EVENTS, [{"what": "camera", "target": [1, 2, 3], "camera": [4, 5.12, 6], "follow": False}])
EVENTS.clear()

print("\n-- greska u kuki ne menja ishod igre --")
fg.MENU_ITEMS_FAIL = True
broken = fg.generate_choices(101, OBJECT, 8)
check("igra dobija svoju poruku", type(broken).__name__, "PieMenuCreate")
check("bez dogadjaja", EVENTS, [])
check("u logu", "Dogadjaj sveta nije zabelezen" in log_text(), True)
fg.MENU_ITEMS_FAIL = False


def boom(event):
    raise RuntimeError("callback puca")


game_api._WORLD_EVENTS["callback"] = boom
check("greska callback-a ne dira rezultat", fg.CLIENT.select_interaction(11, 9), True)
game_api._WORLD_EVENTS["callback"] = EVENTS.append
for item in list(fg.SIM_INSTANCE.queue):
    item.cancel("USER_CANCEL", "ciscenje")
fg.CANCELLED.clear()


def failing(*args, **kwargs):
    raise ValueError("greska igre")


# greska same igre se ne guta (omotac se izvrsi nad funkcijom koja baca)
try:
    game_api._world_hook("pick", failing, (), {})
    raised = False
except ValueError:
    raised = True
check("greska igre se ne guta", raised, True)

print("\n-- red radnji sa izvorom --")
EVENTS.clear()
fg.generate_choices(101, OBJECT, 10)
fg.CLIENT.select_interaction(11, 10)
queue = game_api.queue_details(SIM_INFO)
queued = [q for q in queue if q["state"] == "queued"]
check("jedna radnja u redu", len(queued), 1)
item = queued[0]
check("izvor je igrac (pie_menu)", (item["source"], item["name"], item["guid"], item["target_id"]),
      ("pie_menu", "fridge GrabSnack", 5001, 101))
check("nepoznat izvor ostaje tekst", game_api._source_name("NESTO"), "NESTO")
check("autonomija", game_api._source_name(fg.InteractionContext.SOURCE_AUTONOMY), "autonomy")
check("radnja koja radi nema id u lazna igri - preskace se", [q for q in queue if q["state"] == "running"], [])
real_si_state = fg.FakeSim.si_state
fg.FakeSim.si_state = property(lambda self: [fg.SIM_INSTANCE.queue[0]])
both = game_api.queue_details(SIM_INFO)
fg.FakeSim.si_state = real_si_state
check("radnja i u redu i u si_state: jedan red, 'running'", [(q["id"], q["state"]) for q in both],
      [(item["id"], "running")])

print("\n-- otkazivanje --")
fg.CANCELLED.clear()
check("otkazano", game_api.cancel_interaction(SIM_INFO, item["id"]), (True, "fridge GrabSnack"))
check("igra je dobila otkazivanje", fg.CANCELLED, [("fridge_GrabSnack", "USER_CANCEL", "LUMI proba sveta")])
check("skinuta iz reda", [q for q in game_api.queue_details(SIM_INFO) if q["state"] == "queued"], [])
check("nepostojeci id", game_api.cancel_interaction(SIM_INFO, 424242), (False, "nema radnje 424242"))

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
