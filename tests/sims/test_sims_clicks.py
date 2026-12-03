"""Klik na predmet (faza R, R2.2): meta radnje, LUMI-ina stavka u kruznom meniju, cuvar izbora
i grupa radnji za ruke u tickeru (lazna igra, Python 3.7).

    py -3.7 test_sims_clicks.py
"""

import json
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
from lumi_sims import game_api, snapshot, ticker  # noqa: E402

LOG = os.path.join(sims, "mod_logs", "lumi_sims.log")
OBJECT = fg.PickType.PICK_OBJECT
SIM_INFO = fg.LUMI_SIM


def log_text():
    return open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""


def drain_queue():
    for item in list(fg.SIM_INSTANCE.queue):
        item.cancel("USER_CANCEL", "ciscenje")
    fg.CANCELLED.clear()


fg.Zone().on_loading_screen_animation_finished()

print("\n== game_api: klik ==")
EVENTS = []
game_api.on_world_events(EVENTS.append)
game_api.world_recording(True)
options, _stats = game_api.available_actions(SIM_INFO)
FRUIT_ID = "101:5004:2"
PAIR = game_api._OFFERED_PAIRS[FRUIT_ID]

print("\n-- meta radnje --")
by_id = {o["id"]: o for o in options}
check("opcija nosi vrstu predmeta", by_id[FRUIT_ID]["obj_type"], "object_fridge")
check("meta iz id-a (sa polozajem, za racun gde je na ekranu)", game_api.action_target(FRUIT_ID),
      {"id": 101, "type": "object_fridge", "name": "fridgeCheap", "level": 0, "pos": [2.0, 0.0, 0.0]})
check("nepostojeci predmet", game_api.action_target("424242:5001"), None)
check("neispravan id", game_api.action_target("nesto"), None)
check("Sim je cilj", game_api.action_target("900:5001"),
      {"id": 900, "type": "sim", "name": "Mia Moon", "level": 0, "pos": [-3.0, 0.0, 5.0]})
check("polozaj predmeta po id-u", (game_api.object_position(101), game_api.object_position(424242)), ([2.0, 0.0, 0.0], None))
sys.modules["camera"]._camera_position = sys.modules["camera"]._target_position = None
check("kamera bez polozaja: nista", game_api.camera_pose(), None)
sys.modules["camera"].update(1, fg.pos(2, 1), fg.pos(-6, -9, 12.5), False)
check("kamera: polozaj i tacka gledanja iz igre", game_api.camera_pose(), {"camera": [-6.0, 12.5, -9.0], "target": [2.0, 0.0, 1.0]})
check("meta iz para ima prednost", game_api.action_target("424242:5001", PAIR)["id"], 101)

print("\n-- sacuvani parovi --")
held = game_api.hold_pairs([FRUIT_ID, "nema:1"])
check("par i nepoznat id", held, {FRUIT_ID: PAIR, "nema:1": None})
game_api.offer_pairs({})
check("lista zamenjena, par ostaje kod nas", (game_api.hold_pairs([FRUIT_ID]), held[FRUIT_ID] is PAIR),
      ({FRUIT_ID: None}, True))

print("\n-- push_held --")
drain_queue()
del fg.PUSHED[:]
check("sa sacuvanim parom radi i kad je lista prazna", game_api.push_held(SIM_INFO, FRUIT_ID, PAIR)[0], True)
check("zadata uzina Fruit", fg.PUSHED, [("fridge_GrabSnack_PieMenu", 101, "LAST", (9002,))])
del fg.PUSHED[:]
check("bez para: kao push_action", game_api.push_held(SIM_INFO, "101:5001", None)[0], True)
check("zadata radnja iz id-a", [p[:2] for p in fg.PUSHED], [("fridge_GrabSnack", 101)])
check("bez para i zastarela lista", game_api.push_held(SIM_INFO, FRUIT_ID, None),
      (False, "lista radnji je zastarela - sacekaj novu"))
check("Sim van placa", game_api.push_held(fg.SimInfo("Ne", "Postoji"), FRUIT_ID, PAIR), (False, "Sim nije na lotu"))
fg.LUMI_SIM.doing = "tv_WatchKids"
fg.CANCELLED.clear()
check("stop_leisure zaustavlja zabavu", game_api.stop_leisure(SIM_INFO), ["tv WatchKids"])
check("igra je dobila otkazivanje", [c[0] for c in fg.CANCELLED], ["tv_WatchKids"])
check("stop_leisure: Sim van placa", game_api.stop_leisure(fg.SimInfo("Ne", "Postoji")), [])
drain_queue()

print("\n-- stop_leisure: tanjir iza TV-a (proba 2026-11-26) --")


class Running:
    """Radnja koja radi (si_state), sa guid64 kao u igri."""

    def __init__(self, name, guid):
        self.affordance = type(name, (), {"guid64": guid})
        self.guid64 = guid

    def cancel(self, finishing_type, reason):
        fg.CANCELLED.append((self.affordance.__name__, finishing_type, reason))


PLATE_GUID = 13161
running = [Running("tv-watch-romance", 13100), Running("seating_Sit", 13101), Running("cleanup_Dishes_Aggregate", PLATE_GUID)]
real_si_state = fg.FakeSim.si_state
fg.FakeSim.si_state = property(lambda self: list(running))
fg.CANCELLED.clear()
fg.SIM_INSTANCE.queue.append(fg.QueuedInteraction(fg.aff("tv-watch-sports", 13170), None, "pie"))
fg.SIM_INSTANCE.queue.append(fg.QueuedInteraction(fg.aff("cleanup_Dishes_Aggregate", PLATE_GUID), None, "pie"))
stopped = game_api.stop_leisure(SIM_INFO, keep=PLATE_GUID)
check("tanjir u redu se ne otkazuje sam", "cleanup Dishes Aggregate" not in stopped, True)
check("TV koji ceka u redu se otkazuje", "tv-watch-sports" in stopped, True)
check("TV koji radi se otkazuje", "tv-watch-romance" in stopped, True)
check("sedenje uz jelo ostaje (cela rec, ne 'eat' u 'seating')", "seating Sit" in stopped, False)
check("tanjir ostaje u redu", [q.affordance.__name__ for q in fg.SIM_INSTANCE.queue], ["cleanup_Dishes_Aggregate"])
print("\n-- stop_leisure: posle zavrsnog pregleda --")
running[:] = [Running("tv_WatchCooking", 13102)]
fg.CANCELLED.clear()
fg.SIM_INSTANCE.queue.append(fg.QueuedInteraction(fg.aff("book_Read", 13180), None, "pie"))
stopped = game_api.stop_leisure(SIM_INFO, keep={PLATE_GUID, 13180})
check("kanal o kuvanju je zabava (TV se zaustavlja)", "tv WatchCooking" in stopped, True)
check("ruke: u redu je druga radnja nego trazena - ni ona se ne otkazuje", "book Read" in stopped, False)
fg.FakeSim.si_state = real_si_state
drain_queue()


def menu_for(target_id, ref):
    del EVENTS[:]
    fg.generate_choices(target_id, OBJECT, ref)
    return EVENTS[-1]


print("\n-- trazena stavka u meniju --")
KEY = lambda k: {"key": "0x%08X" % k}  # noqa: E731
game_api.want_menu_item(101, FRUIT_ID, PAIR)
menu = menu_for(101, 7)
want = menu["want"]
check("sa parom: aop, stavka Fruit", (want["how"], want["item_id"], want["more"]), ("aop", 22, False))
check("put: kategorija pa stavka", want["path"], [KEY(0x7004), KEY(0x6012)])
game_api.want_menu_item(101, "101:5004:1", None)
check("bez para: uzina Chips i Fruit su ista radnja - nista", menu_for(101, 8)["want"], {"item_id": None, "how": "none"})

game_api.want_menu_item(101, "101:5002", None)
want = menu_for(101, 9)["want"]
check("bez para: guid (jedina takva)", (want["how"], want["item_id"]), ("guid", 12))
check("put kroz podkategoriju, od vrha", want["path"], [KEY(0x7001), KEY(0x7002), KEY(0x6002)])

game_api.want_menu_item(101, "101:5003", None)
want = menu_for(101, 10)["want"]
check("kategorija More Choices: more", (want["how"], want["item_id"], want["more"]), ("guid", 13, True))

grab = fg.FRIDGE._super_affordances[0]
game_api.want_menu_item(101, "101:5001", None)
check("guid nije jedinstven, imena nema: nista", menu_for(101, 11)["want"], {"item_id": None, "how": "none"})
grab.display_name = fg.loc(0x6001)
game_api.want_menu_item(101, "101:5001", None)
want = menu_for(101, 12)["want"]
check("po imenu stavke", (want["how"], want["item_id"], want["path"]), ("name", 11, [KEY(0x6001)]))
del grab.display_name

game_api.want_menu_item(101, "101:9999", None)
check("radnje nema u meniju", menu_for(101, 13)["want"], {"item_id": None, "how": "none"})

game_api.want_menu_item(102, "102:5011", None)
check("meni drugog predmeta: nema want", "want" in menu_for(101, 14), False)
game_api.want_menu_item(None)
check("obrisana: nema want", "want" in menu_for(101, 15), False)

print("\n-- cuvar izbora --")
game_api.world_recording(False)
drain_queue()
game_api.guard_select(11)
del EVENTS[:]
check("drugi choice_id: igra ne dobija izbor", fg.CLIENT.select_interaction(12, 7), None)
check("red nepromenjen", list(fg.SIM_INSTANCE.queue), [])
check("dogadjaj ignored, i kad snimanje nije ukljuceno", EVENTS,
      [{"what": "select", "choice_id": 12, "ok": False, "ignored": True}])
del EVENTS[:]
check("isti choice_id: radnja u redu", bool(fg.CLIENT.select_interaction(11, 7)), True)
check("u redu od igraca", [(q.affordance.__name__, q.context.source) for q in fg.SIM_INSTANCE.queue],
      [("fridge_GrabSnack", "PIE_MENU")])
check("bez snimanja nema dogadjaja o uspehu", EVENTS, [])
drain_queue()
game_api.guard_select(-1)
check("-1: nista se ne sme izabrati", fg.CLIENT.select_interaction(11, 7), None)
game_api.guard_select(None)
check("iskljucen: sve prolazi", bool(fg.CLIENT.select_interaction(12, 7)), True)
drain_queue()


class Broken(object):
    def __ne__(self, other):
        raise RuntimeError("cuvar puca")


game_api.guard_select(Broken())
check("greska u cuvaru: izbor se pusta", bool(fg.CLIENT.select_interaction(11, 7)), True)
check("greska u logu", "Cuvar izbora u meniju nije uspeo" in log_text(), True)
game_api.guard_select(None)
drain_queue()
game_api.world_recording(False)

print("\n== ticker: grupa za ruke ==")
T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
SENT = []
T.bridge.offer = SENT.append
T.bridge.connected = True
ticker._hook_world()  # dogadjaji kuka idu tickeru
game_api.world_recording(False)
options, _stats = game_api.available_actions(SIM_INFO)
FRUIT, BED, TOILET, GRAB = "101:5004:2", "102:5011", "103:5021", "101:5001"
T.offered = dict((o["id"], "%s (%s)" % (o["action"], o["object"])) for o in options)
for needed in (FRUIT, BED, TOILET, GRAB):
    assert needed in T.offered, needed

# Vreme se pomera rukom: tick dobija "sada", a ticker cita sat samo preko ticker.time.
REAL_TIME = ticker.time
CLOCK = [REAL_TIME.monotonic()]
ticker.time = type("FakeTime", (), {"monotonic": staticmethod(lambda: CLOCK[0]), "time": staticmethod(REAL_TIME.time)})
REAL_FIRE = game_api.fire_count
BATCH = [0]


def start(actions, hands=True, **extra):
    BATCH[0] += 1
    T._handle_reply(dict(extra, batch=BATCH[0], actions=[a if isinstance(a, dict) else {"id": a} for a in actions],
                         hands=hands))
    return BATCH[0]


def job(index, do, attempt=1, why=None, batch=None):
    T._handle_reply({"hands_job": {"batch": batch or BATCH[0], "index": index, "attempt": attempt, "do": do,
                                   "why": why}})


def tick(seconds=0.0, heard=True):
    CLOCK[0] += seconds
    if T._hands is None:
        return
    if heard:
        T._hands["heard"] = CLOCK[0]
    T._hands_tick(CLOCK[0])


def statuses():
    return [i["status"] for i in T._hands["items"]]


def reset():
    drain_queue()
    del fg.PUSHED[:]
    del SENT[:]
    del fg.FOCUSED[:]
    game_api.fire_count = REAL_FIRE
    T.bridge.connected = True


check("moderni mod javlja hands_actions", "hands_actions" in snapshot.build()["features"], True)

print("\n-- bez 'hands': kao danas --")
reset()
start([GRAB], hands=False)
check("odmah zadato, nema grupe", ([p[:2] for p in fg.PUSHED], T._hands), ([("fridge_GrabSnack", 101)], None))
check("last_batch bez 'by'", [sorted(r) for r in T.last_batch["results"]], [["id", "label", "ok", "result"]])
reset()
T.bridge.connected = None
start([GRAB])
check("bot nije povezan: kao danas", ([p[:2] for p in fg.PUSHED], T._hands), ([("fridge_GrabSnack", 101)], None))
reset()
T.enabled = False
start([GRAB])
check("lumi.pause: kao danas", ([p[:2] for p in fg.PUSHED], T._hands), ([("fridge_GrabSnack", 101)], None))
T.enabled = True

print("\n-- grupa: tri radnje cekaju kursor --")
reset()
batch = start([FRUIT, BED, TOILET], hands_max_seconds=15)
check("nista nije zadato", fg.PUSHED, [])
check("grupa: tri radnje, prva tekuca", (T._hands["batch"], statuses(), T._hands["current"]), (batch, ["waiting"] * 3, 0))
check("beleske kuka ukljucene", game_api._WORLD_EVENTS["active"], True)
check("u logu", "Ruke: grupa %s - 3 radnji ceka kursor" % batch in log_text(), True)
T._hands["sent"] = 0.0
tick()
state = SENT[-1]
hb = state["hands_batch"]
check("stanje: hands_batch", (hb["batch"], hb["current"], [i["status"] for i in hb["items"]]), (batch, 0, ["waiting"] * 3))
check("meta prve radnje", hb["items"][0]["target"],
      {"id": 101, "type": "object_fridge", "name": "fridgeCheap", "level": 0, "pos": [2.0, 0.0, 0.0]})
check("dok ruke rade stanje nosi kameru", state["camera"], {"camera": [-6.0, 12.5, -9.0], "target": [2.0, 0.0, 1.0]})
fg.FRIDGE.position = fg.pos(2.5, 0)
T._hands["sent"] = 0.0
tick()
check("polozaj tekuce mete se osvezava (Sim koji hoda)", SENT[-1]["hands_batch"]["items"][0]["target"]["pos"], [2.5, 0.0, 0.0])
fg.FRIDGE.position = fg.pos(2, 0)
n_camera = T._world_n
sys.modules["camera"].update(1, fg.pos(2, 1), fg.pos(-6, -9, 12.5), False)
check("kamera iz igre se i dalje belezi kao dogadjaj", T._world_n, n_camera + 1)
T._hands["sent"] = 0.0
tick()
check("ali ne ide botu u pie_events (bilo ih je stotine u sekundi)", [e["what"] for e in SENT[-1]["pie_events"]], [])
T._handle_reply({"pie_seen": T._world_n})
del fg.FOCUSED[:]   # zapisi kamere iz ove provere ne smetaju proveri fokusa ispod
check("sve mete", [i["target"]["type"] for i in hb["items"]], ["object_fridge", "object_bed", "object_toilet"])
check("polja radnje", sorted(hb["items"][0]), sorted(["index", "id", "label", "status", "target", "step", "attempt",
                                                      "why", "interaction"]))
check("stanje je lako i ide kao JSON", ("needs" in state, len(json.dumps(state)) > 0), (False, True))
check("sa pie_events (jos nista)", state["pie_events"], [])

print("\n-- focus: jednom po pokusaju --")
job(0, "focus", 1)
job(0, "focus", 1)
check("kamera jednom", fg.FOCUSED, [("object", 101, False)])
check("status focus", (T._hands["items"][0]["status"], T._hands["items"][0]["step"], T._hands["items"][0]["attempt"]),
      ("focus", "focus", 1))
check("trazena stavka je za frizider", game_api._WORLD_EVENTS["want"]["target_id"], 101)
job(1, "focus", 1)
check("nalog za drugu radnju se preskace", (len(fg.FOCUSED), T._hands["items"][1]["status"]), (1, "waiting"))
job(0, "focus", 1, batch=batch + 99)
check("nalog za drugu grupu se preskace", len(fg.FOCUSED), 1)

print("\n-- clicking: meni daje cuvara --")
job(0, "clicking", 1)
item0 = T._hands["items"][0]
check("status clicking, do menija nista se ne sme izabrati", (item0["status"], game_api._WORLD_EVENTS["guard"]), ("clicking", -1))
n_before = T._world_n
fg.generate_choices(101, OBJECT, 3)
check("cuvar je LUMI-ina stavka (Fruit)", game_api._WORLD_EVENTS["guard"], 22)
T._hands["sent"] = 0.0
tick()
state = SENT[-1]
check("pie_events: hover/meni sa want", [(e["what"], e.get("want", {}).get("item_id")) for e in state["pie_events"]],
      [("menu", 22)])
check("pie_events nose redni broj", state["pie_events"][0]["n"], n_before + 1)
T._handle_reply({"pie_seen": T._world_n})
T._hands["sent"] = 0.0
tick()
check("posle pie_seen nema starih", SENT[-1]["pie_events"], [])
queue_before = list(fg.SIM_INSTANCE.queue)
check("pogresan izbor se ne izvrsava", fg.CLIENT.select_interaction(21, 3), None)
check("red nepromenjen, nije izabrano", (list(fg.SIM_INSTANCE.queue), item0.get("selected_at")), (queue_before, None))
check("odbijen izbor stize kao dogadjaj", [(e["what"], e["choice_id"], e.get("ignored")) for e in T.world_events if e["what"] == "select"][-1:],
      [("select", 21, True)])
tick()
check("bez izbora nema potvrde", (item0["status"], item0["interaction"]), ("clicking", None))
# Proba 29.11.: igra vrati "ne" za LUMI-inu stavku, a radnju stavi u red - izbor se pamti, red odlucuje.
T._hands_event({"what": "select", "choice_id": 22, "ok": False})
check("'ne' igre za LUMI-inu stavku: izbor zapamcen", item0.get("selected_at") is not None, True)
tick()
check("'ne' i nista novo u redu: nema potvrde", (item0["status"], item0["interaction"]), ("clicking", None))
item0["selected_at"] = None
T._hands_event({"what": "select", "choice_id": 22, "ok": False, "ignored": True})
check("odbijen od cuvara: izbor se ne pamti", item0.get("selected_at"), None)
check("izbor LUMI-ine stavke prolazi", bool(fg.CLIENT.select_interaction(22, 3)), True)
check("izbor zapamcen", item0.get("selected_at") is not None, True)
new_id = fg.SIM_INSTANCE.queue[-1].id
tick()
check("potvrda: done i id radnje", (item0["status"], item0["interaction"]), ("done", new_id))
check("sledeca je tekuca", (T._hands["current"], statuses()), (1, ["done", "waiting", "waiting"]))
check("posle potvrde: trazena stavka skinuta, cuvar -1 do kraja grupe", (game_api._WORLD_EVENTS["guard"], game_api._WORLD_EVENTS["want"]), (-1, None))
check("u logu: u redu od igraca", "u redu od igraca" in log_text(), True)
check("nista nije zadato sa strane mod", fg.PUSHED, [])

print("\n-- giveup, rok, tisina --")
job(1, "giveup", 1, why="igrac koristi mis")
check("giveup: mod zadaje radnju", ([p[:2] for p in fg.PUSHED], T._hands["items"][1]["status"],
                                    T._hands["items"][1]["why"]), ([("bed_Sleep", 102)], "pushed", "igrac koristi mis"))
tick()
check("tekuca je treca", T._hands["current"], 2)
job(2, "focus", 1)
tick(16)
check("16 s bez kraja: istekao rok", (T._hands is None, [p[:2] for p in fg.PUSHED][-1]), (True, ("toilet_Use_Sitting", 103)))
check("u logu: rok", "mod ubacio sam (istekao rok ruku)" in log_text(), True)
results = T.last_batch["results"]
check("last_batch: ishod po radnji sa 'by'", [(r["id"], r["ok"], r["by"]) for r in results],
      [(FRUIT, True, "hands"), (BED, True, "mod"), (TOILET, True, "mod")])
check("ishod ima tekst", [r["result"] for r in results][0], "u redu od igraca")
check("last_batch.batch i last_action", (T.last_batch["batch"], T.last_action["id"], "by" in T.last_action), (batch, TOILET, False))
check("u logu: zbir", "Ruke: grupa %s - 1 rukama, 2 mod" % batch in log_text(), True)
check("kraj grupe: ishod odmah poslat", (SENT[-1]["last_batch"]["batch"], "hands_batch" in SENT[-1]), (batch, True))
check("beleske kuka vracene", game_api._WORLD_EVENTS["active"], False)
check("cuvar skinut", game_api._WORLD_EVENTS["guard"], None)

reset()
start([TOILET])
tick(4, heard=False)
check("4 s bez hands_job: bot ne javlja", ([p[:2] for p in fg.PUSHED], T._hands), ([("toilet_Use_Sitting", 103)], None))
check("u logu: tisina", "mod ubacio sam (bot ne javlja)" in log_text(), True)
reset()
start([TOILET])
tick(2, heard=False)
check("2 s tisine jos nije kasno", (fg.PUSHED, T._hands is not None), ([], True))
job(0, "focus", 1)
tick(2, heard=False)
check("nalog bota osvezava tisinu", (fg.PUSHED, T._hands is not None), ([], True))
tick(2, heard=False)
check("pa opet tisina", (T._hands, len(fg.PUSHED)), (None, 1))

reset()
start([TOILET], hands_max_seconds=8)
check("rok iz odgovora", T._hands["max"], 8.0)
tick(7)
check("8 s: jos ceka", (fg.PUSHED, T._hands is not None), ([], True))
tick(2)
check("posle 9 s: rok", (len(fg.PUSHED), T._hands), (1, None))
reset()
start([TOILET], hands_max_seconds=30)
check("rok nikad preko 20 s (drustvene radnje sa podmenijima)", T._hands["max"], 20.0)
tick(19)
check("19 s: jos ceka", T._hands is not None, True)
tick(2)
check("21 s: rok", T._hands, None)

print("\n-- pozar i nestanak bota: sve preostalo odmah --")
reset()
start([FRUIT, BED, TOILET])
job(0, "focus", 1)
game_api.fire_count = lambda: 1
T._hands["sent"] = 0.0
tick()
check("pozar: sve zadato odjednom", ([p[0] for p in fg.PUSHED], T._hands),
      (["fridge_GrabSnack_PieMenu", "bed_Sleep", "toilet_Use_Sitting"], None))
check("pozar u logu", "mod ubacio sam (pozar - mod odmah)" in log_text(), True)
check("svi ishodi od moda", [r["by"] for r in T.last_batch["results"]], ["mod"] * 3)
reset()
start([BED, TOILET])
T.bridge.connected = False
tick()
check("bot nestao: sve zadato odmah", ([p[0] for p in fg.PUSHED], T._hands), (["bed_Sleep", "toilet_Use_Sitting"], None))
check("u logu: bot nestao", "mod ubacio sam (bot nestao)" in log_text(), True)

print("\n-- prozor igre ne broji u rok --")
reset()
start([TOILET])
job(0, "focus", 1)
T._window = {"info": {"id": 1}, "events": [], "opened": CLOCK[0]}  # kao otvoren prozor igre
for _ in range(10):
    tick(1, heard=False)
T._window = None
check("10 s prozora: nema push-a", (fg.PUSHED, T._hands is not None), ([], True))
for _ in range(6):
    tick(1)
check("16 s od pocetka, 6 s bez prozora: jos ceka", (fg.PUSHED, T._hands is not None), ([], True))
for _ in range(10):
    tick(1)
check("kad prodje 15 s bez prozora: rok", (len(fg.PUSHED), T._hands), (1, None))

print("\n-- ruke prekinute prozorom: 'wait' sa razlogom vraca radnju na cekanje --")
reset()
start([TOILET])
job(0, "clicking", 1)
for _ in range(10):
    tick(1)
job(0, "wait", 0, why="prozor igre je otvoren")
item = T._hands["items"][0]
check("radnja nazad na 'waiting', bez cuvara menija", (item["status"], item["guard"]), ("waiting", -1))
for _ in range(10):
    tick(1)
check("rok krece iznova: 20 s od pocetka, jos ceka ruke", (fg.PUSHED, T._hands is not None), ([], True))
job(0, "focus", 1)
check("ruke ponovo: fokus prihvacen", item["status"], "focus")
job(0, "giveup", why="test")
reset()
start([TOILET])
job(0, "wait")
check("obican 'wait' (bez razloga) ne dira radnju", T._hands["items"][0]["status"], "waiting")
job(0, "giveup", why="test")   # grupa se zavrsava, da ne smeta sledecem delu

print("\n-- proba 2.12.: meni sa stavkom otvoren - rok se produzava jednom --")
reset()
start([TOILET])
job(0, "clicking", 1)
for _ in range(10):
    tick(1)
MORE = {"hands_job": {"batch": BATCH[0], "index": 0, "attempt": 1, "do": "clicking", "more": 8.0}}
T._handle_reply(dict(MORE))
T._handle_reply(dict(MORE))   # nalog se ponavlja u svakom odgovoru - produzenje vazi jednom
for _ in range(10):
    tick(1)
check("20 s od pocetka (rok 15 + 8): jos ceka ruke", (fg.PUSHED, T._hands is not None), ([], True))
for _ in range(4):
    tick(1)
check("posle 23 s: rok", (len(fg.PUSHED), T._hands), (1, None))

print("\n-- Sim hoda: rok stoji dok ruke cekaju (odluka 3.12.) --")
reset()
start([TOILET])
job(0, "clicking", 1)
WALK = {"hands_job": {"batch": BATCH[0], "index": 0, "attempt": 1, "do": "wait", "walking": True}}
for _ in range(30):
    T._handle_reply(dict(WALK))
    tick(1)
check("30 s hoda: 20 s rok stoji, 10 s se broji - jos ceka", (fg.PUSHED, T._hands is not None), ([], True))
for _ in range(6):
    T._handle_reply(dict(WALK))
    tick(1)
check("posle 20 s cekanja rok ide dalje: mod preuzima", (len(fg.PUSHED), T._hands), (1, None))
reset()
start([TOILET])
job(0, "clicking", 1)
WALK = {"hands_job": dict(WALK["hands_job"], batch=BATCH[0])}
for _ in range(5):
    T._handle_reply(dict(WALK))
    tick(1)
for _ in range(14):
    tick(1)
check("Sim stao (bot ne salje 'walking'): rok se broji od tada", (fg.PUSHED, T._hands is not None), ([], True))
for _ in range(3):
    tick(1)
check("15 s bez hodanja: rok", len(fg.PUSHED), 1)

print("\n-- interrupt: zabava staje tek posle potvrde --")
reset()
fg.LUMI_SIM.doing = "tv_WatchKids"
start([{"id": FRUIT, "interrupt": True}])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 4)
fg.CANCELLED.clear()
fg.CLIENT.select_interaction(22, 4)
check("pre potvrde zabava nije dirnuta", fg.CANCELLED, [])
tick()
check("posle potvrde: stop_leisure", ([c[0] for c in fg.CANCELLED], T.last_batch["results"][0]["by"]),
      (["tv_WatchKids"], "hands"))
reset()
fg.LUMI_SIM.doing = "tv_WatchKids"
fg.CANCELLED.clear()
start([{"id": TOILET, "interrupt": True}])
job(0, "giveup", 1, why="test")
check("rezerva moda sa interrupt: zabava staje pri ubacivanju", [c[0] for c in fg.CANCELLED], ["tv_WatchKids"])
fg.LUMI_SIM.doing = "sim-stand"

print("\n-- pogresan meni, stavke nema, pokusaj 2 --")
reset()
start([FRUIT])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(102, OBJECT, 5)
check("meni drugog predmeta: nista se ne sme izabrati", game_api._WORLD_EVENTS["guard"], -1)
check("izbor iz tudjeg menija odbijen", fg.CLIENT.select_interaction(22, 5), None)
job(0, "focus", 2)
check("novi pokusaj: stari cuvar ne vazi (-1), status focus", (game_api._WORLD_EVENTS["guard"], T._hands["items"][0]["status"],
                                                 T._hands["items"][0]["attempt"]), (-1, "focus", 2))
check("kamera ponovo za novi pokusaj", fg.FOCUSED, [("object", 101, False), ("object", 101, False)])
job(0, "clicking", 2)
fg.generate_choices(101, OBJECT, 6)
check("drugi pokusaj: cuvar je LUMI-ina stavka", game_api._WORLD_EVENTS["guard"], 22)
job(0, "giveup", 2, why="test")
reset()
start([TOILET])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(103, OBJECT, 7)
check("stavke nema u meniju: cuvar -1", game_api._WORLD_EVENTS["guard"], -1)
check("nista se ne izvrsava", fg.CLIENT.select_interaction(11, 7), None)
job(0, "giveup", 1, why="radnje nema u meniju")
check("giveup 'radnje nema u meniju': nema push, ishod 'nije u meniju igre' (dan D)",
      (T._hands, len(fg.PUSHED), [(r["ok"], r["result"]) for r in T.last_batch["results"]]),
      (None, 0, [(False, "nije u meniju igre")]))

print("\n-- ponuda vazi jos 20 s (dan D) --")
reset()
saved_offered, saved_pairs = dict(T.offered), dict(game_api._OFFERED_PAIRS)
here = str(fg.SIM_INSTANCE.id)     # Sim koji je sigurno instanciran u laznoj igri
listed = [{"id": TOILET, "action": "toilet Use", "object": "toilet", "person": here},
          {"id": BED, "action": "bed Sleep", "object": "bed", "person": "987654"}]
T._new_offer(listed, saved_pairs, CLOCK[0])
T._new_offer([], {}, CLOCK[0] + 10)
check("prolaznik nestao sa spiska, 10 s kasnije: radnja zadata", T.execute(TOILET)[0], True)
check("osoba otisla sa placa: bez push, 'osoba je otisla'", T.execute(BED), (False, "osoba je otisla"))
T._new_offer([], {}, CLOCK[0] + 31)
CLOCK[0] += 31
check("posle 20 s od nestanka: 'radnja nije bila u ponudjenoj listi'", T.execute(TOILET), (False, "radnja nije bila u ponudjenoj listi"))
T.offered = saved_offered
game_api.offer_pairs(saved_pairs)

print("\n-- odbijene radnje, bez mete, nova grupa --")
reset()
T.offered["424242:5001"] = "ghost"
start(["nije:ponudjeno", TOILET, "424242:5001"])
check("odbijena odmah, bez mete odmah, treca ceka", statuses(), ["skipped", "waiting", "failed"])
check("bez mete: razlog i nista zadato", (T._hands["items"][2]["why"], fg.PUSHED), ("nema mete", []))
job(1, "giveup", 1, why="test")
tick()
check("kraj grupe: ishod odbijene i neuspele", [(r["ok"], r["by"]) for r in T.last_batch["results"]],
      [(False, "mod"), (True, "mod"), (False, "mod")])
check("razlog odbijene", T.last_batch["results"][0]["result"], "radnja nije bila u ponudjenoj listi")
reset()
start(["nije:ponudjeno"])
check("sve odbijeno: grupe nema, ishod odmah", (T._hands, T.last_batch["results"][0]["ok"]), (None, False))
reset()
start([BED, TOILET])
second = start([GRAB], hands=False)
check("nova grupa: preostale zadaje mod", ([p[0] for p in fg.PUSHED], T._hands),
      (["bed_Sleep", "toilet_Use_Sitting", "fridge_GrabSnack"], None))
check("u logu: nova grupa", "mod ubacio sam (nova grupa)" in log_text(), True)
reset()
start([{"cancel": "sleep"}, TOILET])
check("prekid ide odmah", (statuses(), T._hands["items"][0]["id"]), (["skipped", "waiting"], "cancel:sleep"))
job(1, "giveup", 1, why="test")
tick()

reset()
start([FRUIT, TOILET])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 8)
T.enabled = False
T._scan_tick()
T.enabled = True
check("lumi.pause usred grupe: nista se ne zadaje, cuvar skinut",
      (T._hands, fg.PUSHED, game_api._WORLD_EVENTS["guard"], game_api._WORLD_EVENTS["want"]), (None, [], None, None))
check("ishod: nije uradjeno", [(r["ok"], r["result"], r["by"]) for r in T.last_batch["results"]],
      [(False, "lumi.pause", "mod")] * 2)

print("\n-- zavrsna ispravka --")
from lumi_sims import reload as lumi_reload  # noqa: E402

RELOADS = []
real_reload_all = lumi_reload.reload_all
lumi_reload.reload_all = lambda: RELOADS.append(1)
reset()
start([TOILET])
T._reload_due = True
T._scan_tick()
check("M1: reload ceka dok grupa radi", (RELOADS, T._reload_due, T._hands is not None), ([], True, True))
job(0, "giveup", 1, why="test")
check("M1: akcija je ipak zadata", [p[:2] for p in fg.PUSHED], [("toilet_Use_Sitting", 103)])
T._scan_tick()
check("M1: posle grupe se osvezava", (RELOADS, T._reload_due), ([1], False))
T._window = {"info": {"id": 1}, "events": [], "opened": CLOCK[0]}
T._window_tick = lambda: None
T._reload_due = True
T._scan_tick()
check("M1: reload ceka dok je prozor otvoren", (len(RELOADS), T._reload_due), (1, True))
T._window = None
del T._window_tick
T._scan_tick()
check("M1: pa se osvezava", (len(RELOADS), T._reload_due), (2, False))
lumi_reload.reload_all = lambda: 1 / 0
T._reload_due = True
T._scan_tick()
check("m1: greska u reload-u se loguje, ne baca", "nije uspeo - ostaje stari kod" in log_text(), True)
lumi_reload.reload_all = real_reload_all

reset()
start([FRUIT])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 9)
fg.CLIENT.select_interaction(22, 9)
del fg.PUSHED[:]
job(0, "giveup", 1, why="red nije potvrdjen")
check("M2: izbor primljen, a red nepotvrdjen: mod ne ubacuje drugi put",
      (fg.PUSHED, [(r["ok"], r["by"], r["result"]) for r in T.last_batch["results"]]),
      ([], [(True, "hands", "izbor primljen, red nije potvrdjen")]))

# Proba 27.11 (4): "Clean Up" je primljen, ali se nikad nije pojavio u redu; bot je javio "krenulo", a Ervin je gledao TV.
reset()
start([FRUIT])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 9)
fg.CLIENT.select_interaction(22, 9)
del fg.SIM_INSTANCE.queue[:]          # igra je izbor primila, ali radnju izbacila
del fg.PUSHED[:]
job(0, "giveup", 1, why="red nije potvrdjen")
check("M2b: izbor primljen, a radnje nema ni u redu ni da radi: mod je ubaci sam",
      (len(fg.PUSHED), [(r["by"]) for r in T.last_batch["results"]]), (1, ["mod"]))

# Proba 28.11: zamena sporeta - ruke su izabrale "Replace", predmet je odmah zamenjen (nov predmet, nista u redu),
# a mod je posle toga pokusao isto i javio "igra odbila".
reset()
start([FRUIT])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 9)
fg.CLIENT.select_interaction(22, 9)
del fg.SIM_INSTANCE.queue[:]
fg.OBJECTS.remove(fg.FRIDGE)          # predmet je nestao (zamenjen novim)
del fg.PUSHED[:]
try:
    job(0, "giveup", 1, why="red nije potvrdjen")
finally:
    fg.OBJECTS.insert(4, fg.FRIDGE)
check("zamena: predmet nestao -> ok rukama, bez push (dan D)",
      (fg.PUSHED, [(r["ok"], r["by"], r["result"]) for r in T.last_batch["results"]]),
      ([], [(True, "hands", "uradjeno odmah")]))
# Proba 29.11. 16:51: frizider zamenjen na istom mestu (isti predmet, vise nije pokvaren) - mod ga ne menja opet.
reset()
start([FRUIT])
T._hands["items"][0]["label"] = "object ReplaceBrokenObject (fridgeLOW 01)"
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 9)
fg.CLIENT.select_interaction(22, 9)
del fg.SIM_INSTANCE.queue[:]
del fg.PUSHED[:]
_broken = game_api.object_broken
game_api.object_broken = lambda object_id: False
try:
    job(0, "giveup", 1, why="red nije potvrdjen")
finally:
    game_api.object_broken = _broken
check("zamena na istom mestu: vise nije pokvaren -> ok rukama, bez push",
      (fg.PUSHED, [(r["ok"], r["by"], r["result"]) for r in T.last_batch["results"]]),
      ([], [(True, "hands", "zamenjeno odmah")]))
check("object_broken: predmet bez stanja nije pokvaren", game_api.object_broken(101), False)
check("object_exists: frizider postoji", game_api.object_exists(101), True)
check("object_exists: nepostojeci predmet", game_api.object_exists(987654), False)

reset()
start([FRUIT, TOILET])
job(0, "focus", 1)
job(0, "clicking", 1)
fg.generate_choices(101, OBJECT, 10)
tick(4, heard=False)
check("M3: ubaceno zbog tisine", T._hands["items"][0]["status"], "pushed")
check("M3: kasni izbor posle ubacivanja ne prolazi", (fg.CLIENT.select_interaction(22, 10), list(fg.SIM_INSTANCE.queue)),
      (None, []))
job(1, "giveup", 1, why="test")
check("M3: posle kraja grupe cuvara nema", (T._hands, game_api._WORLD_EVENTS["guard"]), (None, None))
check("M3: izbor opet prolazi", bool(fg.CLIENT.select_interaction(22, 11)), True)

reset()
start([BED, TOILET, GRAB], hands_max_seconds=8)
job(0, "focus", 1)
tick(5)
job(0, "giveup", 1, why="test")
check("M4: prva zadata, ostale jos ceka", (len(fg.PUSHED), T._hands["current"]), (1, 1))
tick(4)
check("hitna grupa (proba 29.11.): kratak rok samo za prvu radnju, ostale cekaju ruke", (len(fg.PUSHED), T._hands["current"]), (1, 1))
tick(12)
check("druga radnja: obican rok (15 s), pa mod", (len(fg.PUSHED), T._hands["current"]), (2, 2))
job(2, "giveup", 1, why="test")

reset()
start([BED, TOILET])
T._hands["heard"] = CLOCK[0] - 2
job(1, "focus", 1)
check("m2: nalog za drugu radnju iste grupe osvezava tisinu", T._hands["heard"], CLOCK[0])
job(0, "giveup", 1, why="test")
job(1, "giveup", 1, why="test")

reset()
start([TOILET])
fg.REGISTERED["lumi.world"]("on", _connection=1)
fg.REGISTERED["lumi.world"]("off", _connection=1)
check("m3: lumi.world off ne gasi beleske pod grupom", game_api._WORLD_EVENTS["active"], True)
T._world = {"started": [], "speed_before": "NORMAL", "targets": [], "at_start": set()}
T._world_end("test")
check("m3: kraj probe takodje ne", game_api._WORLD_EVENTS["active"], True)
job(0, "giveup", 1, why="test")
check("m3: posle grupe se gase", game_api._WORLD_EVENTS["active"], False)

T.on_world_event({"what": "x", "obj": object(), "ids": {1, 2}})
check("m4: dogadjaj je JSON", json.loads(json.dumps(T.world_events[-1]))["what"], "x")
check("m4: nepoznati tipovi postaju tekst", isinstance(T.world_events[-1]["obj"], str), True)

part = fg.GameObject(111, "object_fridge_part", fg.pos(2, 0), [fg.aff("part_x", 5099)])
part.part_owner = fg.FRIDGE
fg.OBJECTS.append(part)
check("m7: deo predmeta -> vlasnik", game_api.action_target("111:5099")["id"], 101)
fg.OBJECTS.remove(part)

reset()
start([FRUIT, TOILET])
offered_backup = dict(T.offered)
T.start()
T.offered = offered_backup
check("m8: promena zone zatvara grupu", (T._hands, [r["result"] for r in T.last_batch["results"]],
                                         game_api._WORLD_EVENTS["guard"]), (None, ["promena zone"] * 2, None))
T.stop()

print("\n-- greska u obradi grupe --")
reset()
start([BED])


def broken_queue(sim_info):
    raise RuntimeError("red puca")


game_api_queue = game_api.queue_details
game_api.queue_details = broken_queue
T.bridge._reply = {"hands_job": {"batch": BATCH[0], "index": 0, "attempt": 1, "do": "clicking"}}
T._scan_tick()  # odgovor bota baca gresku u obradi grupe
game_api.queue_details = game_api_queue
check("greska: mod zadaje preostalo i zatvara grupu", (T._hands, [p[0] for p in fg.PUSHED]), (None, ["bed_Sleep"]))
check("greska u logu", "Grupa radnji za ruke nije obradjena" in log_text(), True)
check("cuvar skinut", game_api._WORLD_EVENTS["guard"], None)

ticker.time = REAL_TIME

print("\n-- prekidac korisnika (igra zadrzana): grupa ceka, mod ne ubacuje --")
reset()
start([TOILET])
T._held = "lumi"   # bot je poslao 'hold' (Ctrl+Alt+P), igra stoji
for _ in range(20):
    tick(1.0, heard=False)
check("20 s pauze: nista nije ubaceno, grupa ceka", (fg.PUSHED, T._hands is not None), ([], True))
T._held = None
tick(2, heard=False)
check("posle pauze rokovi teku ispocetka: 2 s jos nije kasno", (fg.PUSHED, T._hands is not None), ([], True))
tick(2, heard=False)
check("posle pauze tisina opet vazi", [p[:2] for p in fg.PUSHED], [("toilet_Use_Sitting", 103)])
game_api.fire_count = REAL_FIRE
T.bridge.connected = None

print("\n-- korak C: telefon i radnja na sebi --")
reset()
PHONE_AFF = fg.aff("phone_Picker_Chat", 9911, base=fg.PickerSuperInteraction)
fg.register(PHONE_AFF)
PHONE_ID = "phone:9911:0"
game_api._OFFERED_PAIRS[PHONE_ID] = fg.FakeAOP(PHONE_AFF, fg.SIM_INSTANCE)
T.offered[PHONE_ID] = "phone Picker Chat (phone)"
check("telefon nema metu za ruke", game_api.action_target(PHONE_ID, game_api._OFFERED_PAIRS[PHONE_ID]), None)
start([PHONE_ID])
check("radnja telefona ne ide rukama: mod je zadaje", [p[0] for p in fg.PUSHED], ["phone_Picker_Chat"])
check("ishod: by mod-phone", [r["by"] for r in T.last_batch["results"]], ["mod-phone"])
SELF_AFF = fg.aff("sim_Daydream", 9912)
fg.register(SELF_AFF)
target = game_api.action_target("%d:%d" % (fg.SIM_INSTANCE.id, SELF_AFF.guid64))
check("meta radnje na sebi je nas Sim", (target["id"], target["type"]), (fg.SIM_INSTANCE.id, "sim"))
reset()

print("\n-- predmet se pokvari dok radnja ceka (proba 30.11.) --")
REAL_BROKEN = game_api.object_unusable
for label, broken, want in (("sink washHands", True, True), ("object Repair Sink", True, False),
                            ("sink washHands", False, False)):
    reset()
    game_api.object_unusable = lambda target, value=broken: value
    start([FRUIT, BED], hands_max_seconds=15)
    T._hands["items"][0]["label"] = label
    tick()
    item = T._hands["items"][0]
    check("%s, pokvaren=%s: preskoceno" % (label, broken),
          item["status"] == "skipped" and item["result"] == "predmet se pokvario", want)
game_api.object_unusable = REAL_BROKEN
REAL_VALUES = game_api.state_values
for values, want in ((["BrokenState_Broken"], True), (["Brokenness_Broken"], True), (["BrokenState_Unbroken"], False),
                     (["FlushBroken_No", "Toilet_Broken_No", "Unavailable_No"], False), ([], False)):
    game_api.state_values = lambda obj, value=values: value
    check("object_unusable %s" % values, game_api.object_unusable(103), want)
game_api.state_values = REAL_VALUES
if T._hands is not None:
    T._hands_drop("kraj testa")
reset()

print("\n-- gost na vratima i Sim koji je otisao (proba 30.11. 17:55) --")
REAL_DOOR, REAL_HERE = ticker.people.door_ids, ticker.people.is_here


def with_people(door=(), here=True, first=None, seconds=15):
    if "777" not in door:
        T._door_dropped = {}
    if T._hands is not None:
        T._hands_drop("kraj testa")
    reset()
    CLOCK[0] = ticker.time.monotonic()
    ticker.people.door_ids = lambda: set(door)
    ticker.people.is_here = lambda sim_id: here
    start([FRUIT, BED], hands_max_seconds=seconds)
    if first:
        T._hands["items"][0]["target"] = dict(T._hands["items"][0]["target"], **first)
    hands = T._hands
    hands.update(started=CLOCK[0], begun=CLOCK[0], tick_at=CLOCK[0])
    tick(1.1)
    return [(i["status"], i["result"]) for i in hands["items"]]


DOOR = ("skipped", "neko je na vratima")
check("neko zvoni: sve se pusta", with_people(["902"]), [DOOR, DOOR])
check("grupa je gotova, ishod je kod bota", (T._hands, [r["result"] for r in T.last_batch["results"]]),
      (None, ["neko je na vratima"] * 2))
check("nista nije ubaceno umesto ruku", fg.PUSHED, [])
check("radnja je bas prema gostu: nastavlja", with_people(["902"], first={"id": "902", "type": "sim"})[0][0], "waiting")
check("hitno (WC): nastavlja", with_people(["902"], seconds=8)[0][0], "waiting")
check("David je otisao: samo ta radnja se preskace", with_people(here=False, first={"id": "901", "type": "sim"}),
      [("skipped", "Sim je otisao"), ("waiting", None)])
check("ne zna se: nastavlja", with_people(here=None, first={"id": "901", "type": "sim"})[0][0], "waiting")
check("predmet, nikoga na vratima: nastavlja", with_people()[0][0], "waiting")
ticker.people.door_ids, ticker.people.is_here = REAL_DOOR, REAL_HERE
check("prave funkcije rade u laznoj igri", (isinstance(ticker.people.door_ids(), dict),
      ticker.people.is_here("999999")), (True, False))
reset()

print("\n-- lazno zvono (proba 30.11. 19:16) --")
with_people(["777"])
check("isti gost ne prekida opet u istom minutu", with_people(["777"])[0][0], "waiting")
check("drugi gost prekida", with_people(["778"])[0][0], "skipped")
if T._hands is not None:
    T._hands_drop("kraj testa")
reset()
from types import SimpleNamespace as NS  # noqa: E402

ticker.people.door_ids, ticker.people.is_here = REAL_DOOR, REAL_HERE
REAL_ROW, REAL_OTHERS, REAL_LOT = ticker.people.person_row, ticker.people._others, game_api._on_active_lot
ticker.people._others = lambda sim: [NS(id=5)]
ticker.people.person_row = lambda sim, other, group=(): {"id": "5", "name": "Summer Holiday", "at_door": True, "service": False}
for on_lot, want in ((True, {"5": "Summer Holiday"}), (False, {})):
    game_api._on_active_lot = lambda obj, value=on_lot: value
    check("zvoni %s placa" % ("sa" if on_lot else "van"), ticker.people.door_ids(), want)
ticker.people.person_row, ticker.people._others, game_api._on_active_lot = REAL_ROW, REAL_OTHERS, REAL_LOT

print("\n-- ko zove --")
REAL_MANAGER = game_api.services.sim_info_manager
game_api.services.sim_info_manager = lambda: NS(get=lambda sim_id: NS(first_name="Liberty", last_name="Lee") if sim_id == 42 else None)
for label, dialog, want in (("poziv", NS(_target_sim_id=42, owner=NS(id=1)), "Liberty Lee"),
                            ("bez posiljaoca", NS(_target_sim_id=None, owner=NS(id=1)), None),
                            ("nas Sim", NS(_target_sim_id=42, owner=NS(id=42)), None),
                            ("nepoznat", NS(_target_sim_id=43, owner=NS(id=1)), None), ("stari prozor", NS(), None)):
    check(label, game_api._dialog_sender(dialog), want)
game_api.services.sim_info_manager = REAL_MANAGER

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
