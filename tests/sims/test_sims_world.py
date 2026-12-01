"""Proba sveta (faza R, R2.1): kamera, ciljevi, kuke za klik i kruzni meni, red radnji
(lazna igra, Python 3.7).

    py -3.7 test_sims_world.py
"""

import json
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
sims = os.path.join(root, "The Sims 4")
mods = os.path.join(sims, "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(os.path.join(REPO, "sims_mod", "dist", "LumiSims.ts4script"), script)
sys.path.insert(0, script)

import lumi_sims  # noqa: E402,F401
from lumi_sims import game_api, snapshot, ticker  # noqa: E402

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
# ticker.install() je kuke vec zakacio pri ucitavanju moda; ovde se samo menja ko prima dogadjaje
game_api.on_world_events(EVENTS.append)
check("sve zakaceno", [getattr(getattr(owner, name), "_lumi_hook", False) for owner, name in HOOKED], [True] * 5)
hooked = [getattr(owner, name) for owner, name in HOOKED]
game_api.on_world_events(EVENTS.append)
check("drugi put ne kaci ponovo", [getattr(owner, name) for owner, name in HOOKED] == hooked, True)
check("originali sacuvani, nijedan omotan dvaput",
      [hasattr(h, "__wrapped__") and not getattr(h.__wrapped__, "_lumi_hook", False) for h in hooked], [True] * 5)

print("\n-- bez beleske: pokretaci ne daju dogadjaje --")
game_api.world_recording(False)
ICM_PICKS_BEFORE = len(fg.PICKS)
fg.has_choices(101, OBJECT)
message = fg.generate_choices(101, OBJECT, 7)
fg.CLIENT.select_interaction(11, 7)
CAMERA.update(800, fg.pos(1, 2, 3), fg.pos(4, 5, 6), False)
check("nijedan dogadjaj", EVENTS, [])
check("igra je ipak radila svoje", (len(fg.PICKS) - ICM_PICKS_BEFORE, len(message.items), len(fg.INTERACTABLE) > 0), (2, 7, True))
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
check("broj stavki", (menu["count"], len(menu["items"])), (7, 7))
check("imena kao kljucevi", [i["name"] for i in menu["items"]],
      [{"key": "0x%08X" % k} for k in (0x6001, 0x6002, 0x6003, 0x6004, 0x6005, 0x6011, 0x6012)])
check("kategorije stavki (0 = nema)", [i["cat"] for i in menu["items"]], [None, 7002, 7003, None, 7001, 7004, 7004])
check("radnje", [(i["aff"], i["guid"]) for i in menu["items"]],
      [("fridge_GrabSnack", 5001), ("fridge_Clean", 5002), ("fridge_Debug_Refill", 5003),
       ("fridge_ChooseRecipe_Picker", 5006), ("fridge_GrabSnack", 5001),
       ("fridge_GrabSnack_PieMenu", 5004), ("fridge_GrabSnack_PieMenu", 5004)])
check("sigurne: samo obicne", [i["safe"] for i in menu["items"]], [True, True, False, False, False, True, True])
check("zabranjena stavka", [i["disabled"] for i in menu["items"]], [False, False, False, False, True, False, False])
check("redosled i ocena", [(i["id"], i["priority"], i["score"]) for i in menu["items"]][:2], [(11, 3, 11.0), (12, 0, 12.0)])
cats = menu["categories"]
check("kategorije: sa roditeljima", sorted(cats), ["7001", "7002", "7003", "7004"])
check("podkategorija ima roditelja", (cats["7002"]["parent"], cats["7001"]["parent"]), ("7001", None))
check("More Choices je posebna", (cats["7003"]["special"], cats["7001"]["special"]), ("MORE_CATEGORY", None))
check("ime kategorije", cats["7001"]["name"], {"key": "0x00007001"})
check("collapsible i priority", (cats["7002"]["collapsible"], cats["7002"]["priority"]), (True, 2))
check("pick potrosen", game_api._WORLD_EVENTS["pick"], None)
EVENTS.clear()

print("\n-- izbor i kamera --")
result = fg.CLIENT.select_interaction(11, 7)
check("igra je primila izbor", bool(result), True)
select = EVENTS[-1]
check("select", (select["what"], select["choice_id"], select["ref"], select["ok"], select["result"]),
      ("select", 11, 7, True, "TestResult(True)"))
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
check("greska callback-a ne dira rezultat", bool(fg.CLIENT.select_interaction(11, 9)), True)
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

print("\n== ticker: proba sveta ==")
T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
SENT = []
T.bridge.offer = SENT.append
ticker._hook_world()  # prvi blok je preusmerio dogadjaje na svoju listu
game_api.world_recording(False)
FEATURES = ["world", "reload_mod", "knock", "hands_actions", "people"]
CMD = [0]


def pause():
    fg.GAME["speed"] = "PAUSED"


def play():
    fg.GAME["speed"] = "NORMAL"


def world_cmd(do, **fields):
    CMD[0] += 1
    return dict(fields, cmd=CMD[0], do=do)


def world_tick(**reply):
    """Jedan otkucaj probe sveta sa odgovorom bota."""
    T.bridge._reply = reply
    T._world_sent = 0.0
    T._scan_tick()


def last_state():
    return SENT[-1]


def drain_queue():
    for item in list(fg.SIM_INSTANCE.queue):
        item.cancel("USER_CANCEL", "ciscenje")
    fg.CANCELLED.clear()


check("kuka za dogadjaje je ticker-ova", game_api._WORLD_EVENTS["callback"].__name__, "_on_world_event")
check("features u punom stanju", snapshot.build()["features"], FEATURES)
light = snapshot.light()
check("lako stanje", (sorted(light), light["name"], light["speed"], light["errors"]),
      (["errors", "features", "game_running", "light", "name", "speed", "time"], "Lumi Lovelace", "NORMAL", []))
check("lako stanje je oznaceno (bot ga ne cita kao celo stanje)", light["light"], True)
check("celo stanje nije oznaceno kao lako", "light" in snapshot.build(), False)
check("lako stanje bez knock", "knock" in light, False)
check("knock na zahtev", snapshot.light(knock=True)["knock"], True)

print("\n-- kucanje dok igra stoji --")
play()
SENT.clear()
T._scan_tick()
check("igra tece: ne kuca", SENT, [])
pause()
T._held, T._last_knock, T._last_sent = None, 0.0, 0.0
T._scan_tick()
check("pauzirano: lako stanje sa knock", len(SENT), 1)
check("knock i features", (SENT[0]["knock"], SENT[0]["features"], SENT[0]["speed"]), (True, FEATURES, "PAUSED"))
check("lako: bez potreba i liste", [k for k in ("needs", "options", "doing") if k in SENT[0]], [])
T._scan_tick()
check("ponovo pre 5 s: ne salje", len(SENT), 1)
T._last_knock -= 6
T._last_sent = time.monotonic()
T._scan_tick()
check("skoro je poslato stanje: ne kuca", len(SENT), 1)
T._last_sent = 0.0
T._scan_tick()
check("posle 5 s kuca ponovo", len(SENT), 2)
fg.REGISTERED["lumi.pause"](_connection=1)
T._last_knock = 0.0
T._scan_tick()
check("lumi.pause: ne kuca", len(SENT), 2)
fg.REGISTERED["lumi.resume"](_connection=1)
T._held, T.bridge.connected, T._last_probe = "bot", False, 0.0
T._scan_tick()
check("igra zadrzana (_held): ne kuca, ide staro stanje", (len(SENT), "knock" in SENT[-1]), (3, False))
T._held, T.bridge.connected = None, None

print("\n-- odgovor na kucanje: samo proba i reload --")
T.offered = {"101:5001": "fridge GrabSnack (fridgeCheap)"}
pushed = len(fg.PUSHED)
T._last_knock = time.monotonic()
T.bridge._reply = {"action": {"id": "101:5001"}, "actions": [{"id": "101:5001"}], "speed": "SPEED3", "hold": "stani",
                   "want_options": True}
T._scan_tick()
check("nijedna radnja nije zadata", (len(fg.PUSHED), fg.GAME["speed"], T._held), (pushed, "PAUSED", None))
check("odgovor potrosen", T.bridge._reply, None)
check("u logu jednom", log_text().count("Odgovor dok igra stoji - izvrsavam samo proba/reload"), 1)
T.bridge._reply = {"action": None}
T._scan_tick()
check("ne ponavlja se u logu", log_text().count("Odgovor dok igra stoji - izvrsavam samo proba/reload"), 1)

print("\n-- start: igra se pauzira --")
play()
drain_queue()
fg.CLIENT.select_interaction(11, 1)  # radnja koja je u redu pre probe
before = fg.SIM_INSTANCE.queue[0].id
T._handle_reply({"world": world_cmd("start")})
check("igra pauzirana", fg.GAME["speed"], "PAUSED")
check("proba aktivna", T._world is not None, True)
check("ishod", T._world_done, {"cmd": CMD[0], "do": "start", "ok": True, "result": "pocelo"})
check("pamti brzinu pre probe", T._world["speed_before"], "NORMAL")
check("beleski kuka ukljucene", game_api._WORLD_EVENTS["active"], True)
check("u logu", "Proba sveta: pocinje (igra pauzirana, bila NORMAL), ciljeva 5" in log_text(), True)
T._handle_reply({"world": world_cmd("start")})
check("drugi start: vec radi", (T._world_done["ok"], T._world_done["result"]), (True, "vec radi"))
SENT.clear()
world_tick()
state = last_state()
check("lako stanje u probi", (state.get("knock"), state["features"], state["speed"]), (None, FEATURES, "PAUSED"))
world = state["world"]
check("stanje sa ciljevima", [t["kind"] for t in world["targets"]], ["fridge", "bed", "toilet", "sim", "self"])
check("stanje: aktivno, ishod, brzina pre", (world["active"], world["done"]["do"], world["speed_before"]),
      (True, "start", "NORMAL"))
check("stanje: red i loaded_at", ([q["id"] for q in world["queue"]], world["loaded_at"] == ticker.LOADED_AT),
      ([before], True))
check("stanje ide kao JSON", json.loads(json.dumps(state))["world"]["active"], True)
SENT.clear()
T._world_sent = time.monotonic()
T._scan_tick()
check("ne salje cesce od 0.5 s", SENT, [])

print("\n-- kamera: ista komanda dvaput --")
fg.FOCUSED.clear()
focus = world_cmd("focus", target=101)
world_tick(world=focus)
world_tick(world=focus)
check("jedan red u kameri", fg.FOCUSED, [("object", 101, False)])
check("ishod", T._world_done, {"cmd": focus["cmd"], "do": "focus", "ok": True, "result": "focus_on_object"})
world_tick(world=world_cmd("focus", target=424242))
check("nepostojeci cilj", (T._world_done["ok"], T._world_done["result"]), (False, "nema predmeta 424242"))
world_tick(world=world_cmd("nesto"))
check("nepoznata komanda", (T._world_done["ok"], T._world_done["result"]), (False, "nepoznata komanda 'nesto'"))

print("\n-- dogadjaji: samo posle seen, najvise 20 --")
base = T._world_n
for i in range(25):
    T.on_world_event({"what": "test", "i": i})
SENT.clear()
world_tick(world=dict(focus, seen=base))
events = last_state()["world"]["events"]
check("najvise 20, redom", ([e["n"] for e in events], len(events)), (list(range(base + 1, base + 21)), 20))
world_tick(world=dict(focus, seen=base + 20))
check("samo novi posle seen", [e["n"] for e in last_state()["world"]["events"]], list(range(base + 21, base + 26)))
world_tick(world=dict(focus, seen=base + 25))
check("sve primljeno", last_state()["world"]["events"], [])
for i in range(25):
    T.on_world_event({"what": "test", "i": i})
check("pamti poslednjih 40", (len(T.world_events), T.world_events[0]["n"], T.world_events[-1]["n"]),
      (ticker.WORLD_MAX_EVENTS, T._world_n - 39, T._world_n))

print("\n-- izbor iz menija -> started -> cancel --")
fg.generate_choices(101, OBJECT, 3)
menu_n = T._world_n
fg.CLIENT.select_interaction(11, 3)
world_tick(world=dict(focus, seen=menu_n - 1))
state = last_state()["world"]
started_id = [q["id"] for q in state["queue"] if q["id"] != before][0]
check("started ima novu radnju, ne staru", state["started"], [started_id])
check("radnja u redu: izvor pie_menu", [(q["id"], q["source"]) for q in state["queue"]],
      [(before, "pie_menu"), (started_id, "pie_menu")])
check("dogadjaji: meni i izbor", [e["what"] for e in state["events"]], ["menu", "select"])
fg.CANCELLED.clear()
world_tick(world=world_cmd("cancel", id=before))
check("radnja od pre probe: odbijeno", (T._world_done["ok"], T._world_done["result"], fg.CANCELLED),
      (False, "nije pokrenuto u probi", []))
world_tick(world=world_cmd("cancel", id=started_id))
check("radnja iz probe: otkazana", (T._world_done["ok"], [c[0] for c in fg.CANCELLED]), (True, ["fridge_GrabSnack"]))
check("a stara ostaje u redu", [q.id for q in fg.SIM_INSTANCE.queue], [before])

print("\n-- kraj probe --")
fg.CLIENT.select_interaction(11, 4)
world_tick(world=world_cmd("focus", target=102))
new_id = fg.SIM_INSTANCE.queue[-1].id
check("proba prati i novu", T._world["started"], [started_id, new_id])
fg.CANCELLED.clear()
fg.FOCUSED.clear()
SENT.clear()
world_tick(world=world_cmd("end"))
check("proba zavrsena", T._world, None)
check("otkazano samo ono sto je u redu iz probe", [c[0] for c in fg.CANCELLED], ["fridge_GrabSnack"])
check("stara radnja nije dirnuta", [q.id for q in fg.SIM_INSTANCE.queue], [before])
check("kamera na aktivnom Simu", fg.FOCUSED, [("object", 800, False)])
check("igra i dalje pauzirana", fg.GAME["speed"], "PAUSED")
check("beleske iskljucene", game_api._WORLD_EVENTS["active"], False)
check("poslednje stanje: active False", (last_state()["world"]["active"], last_state()["world"]["why"],
                                         last_state()["world"]["done"]["do"], last_state()["world"]["done"]["ok"]),
      (False, "kraj probe", "end", True))
check("u logu", "Proba sveta: kraj (kraj probe), otkazano 1" in log_text(), True)
world_tick(world=world_cmd("focus", target=101))
check("focus bez probe: odbijeno", (T._world_done["ok"], T._world_done["result"]), (False, "proba nije pocela"))
world_tick(world=world_cmd("cancel", id=before))
check("cancel bez probe: odbijeno", (T._world_done["ok"], T._world_done["result"]), (False, "proba nije pocela"))
drain_queue()

print("\n-- bot nestao: 15 s bez 'world' u odgovoru --")
T._handle_reply({"world": world_cmd("start")})
check("nova proba", T._world is not None, True)
T._world_seen_at -= 16
SENT.clear()
T._world_sent = 0.0
T._scan_tick()
check("proba zavrsena", T._world, None)
check("stanje kaze zasto", (last_state()["world"]["active"], last_state()["world"]["why"]), (False, "bot nestao"))
check("igra i dalje pauzirana", fg.GAME["speed"], "PAUSED")
check("u logu", "Proba sveta: kraj (bot nestao), otkazano 0" in log_text(), True)

print("\n-- lumi.camera i lumi.world --")
fg.CONSOLE.clear()
fg.FOCUSED.clear()
fg.REGISTERED["lumi.camera"]("fridge", _connection=1)
check("kamera na frizider: ispis", fg.CONSOLE[-1], "LUMI: kamera na fridgeCheap (101) - focus_on_object")
check("kamera", fg.FOCUSED, [("object", 101, False)])
fg.REGISTERED["lumi.camera"](_connection=1)
check("podrazumevano: aktivni Sim", fg.CONSOLE[-1], "LUMI: kamera na Lumi Lovelace (800) - focus_on_object")
fg.REGISTERED["lumi.camera"]("sim", _connection=1)
check("drugi Sim", "(900)" in fg.CONSOLE[-1], True)
fg.CAMERA_FAILS = True
fg.REGISTERED["lumi.camera"]("bed", _connection=1)
check("rezerva za kameru", fg.CONSOLE[-1], "LUMI: kamera na bed (102) - focus_on_position")
fg.CAMERA_FAILS = False
fg.REGISTERED["lumi.camera"]("krevet", _connection=1)
check("uputstvo", fg.CONSOLE[-1], "LUMI: lumi.camera fridge | bed | toilet | sim | me")
fg.REGISTERED["lumi.world"]("on", _connection=1)
check("beleske ukljucene", (T.world_manual, game_api._WORLD_EVENTS["active"]), (True, True))
fg.generate_choices(101, OBJECT, 5)
fg.CONSOLE.clear()
fg.REGISTERED["lumi.world"](_connection=1)
check("lumi.world: broj stavki", any("menu: 7 stavki za fridgeCheap (101), pick PICK_OBJECT" in l for l in fg.CONSOLE), True)
check("lumi.world: prva imena kao kljucevi", any("0x00006001, 0x00006002" in l for l in fg.CONSOLE), True)
check("lumi.world: ceo JSON u logu", '"what": "menu"' in log_text(), True)
fg.REGISTERED["lumi.world"]("off", _connection=1)
check("beleske iskljucene", (T.world_manual, game_api._WORLD_EVENTS["active"]), (False, False))

print("\n-- reload_mod --")
dev = os.path.join(sims, "mod_data", "lumi_sims_dev", "lumi_sims")
T._last_knock = 0.0
T.bridge._reply = {"reload_mod": True}
T._scan_tick()
T._scan_tick()
check("bez razvojne kopije: nema ucitavanja", "lumi.reload: osvezeno" in log_text(), False)
check("jednom u logu: nema novije kopije", log_text().count("reload_mod: nema novije kopije"), 1)
shutil.copytree(os.path.join(REPO, "sims_mod", "dist", "pyc", "lumi_sims"), dev)
for name in os.listdir(dev):
    os.utime(os.path.join(dev, name), (ticker.LOADED_AT - 100, ticker.LOADED_AT - 100))
T.bridge._reply = {"reload_mod": True}
T._scan_tick()
T._scan_tick()
check("starija kopija: nema ucitavanja", ("lumi.reload: osvezeno" in log_text(), sys.modules["lumi_sims.ticker"].TICKER is T),
      (False, True))
for name in os.listdir(dev):
    os.utime(os.path.join(dev, name), (time.time() + 5, time.time() + 5))
T.bridge._reply = {"reload_mod": True}
T._scan_tick()
check("novija kopija: ceka sledeci otkucaj", (T._reload_due, "lumi.reload: osvezeno" in log_text()), (True, False))
check("u logu", "reload_mod: nova razvojna kopija - ucitavam" in log_text(), True)
T._scan_tick()
check("osvezeno", "lumi.reload: osvezeno" in log_text(), True)
check("nov TICKER", sys.modules["lumi_sims.ticker"].TICKER is not T, True)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
