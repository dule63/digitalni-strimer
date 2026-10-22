"""Klik na predmet (faza R, R2.2): meta radnje, LUMI-ina stavka u kruznom meniju, cuvar izbora
i grupa radnji za ruke u tickeru (lazna igra, Python 3.7).

    py -3.7 test_sims_clicks.py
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
check("meta iz id-a", game_api.action_target(FRUIT_ID),
      {"id": 101, "type": "object_fridge", "name": "fridgeCheap", "level": 0})
check("nepostojeci predmet", game_api.action_target("424242:5001"), None)
check("neispravan id", game_api.action_target("nesto"), None)
check("Sim je cilj", game_api.action_target("900:5001"), {"id": 900, "type": "sim", "name": "Mia Moon", "level": 0})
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
game_api.world_recording(True)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
