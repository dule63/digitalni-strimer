"""Mod javlja raspored skole/posla, sta je Sim sam izabrao i nivo recepta, i
pauzira igru kad bot nestane (lazna igra, Python 3.7).

    py -3.7 tests\\sims\\test_sims_life.py
"""
import os
import shutil
import sys
import tempfile
import time
import types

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
from lumi_sims import game_api, snapshot, ticker  # noqa: E402

T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # nista ne slusa - bot "nije tu"

print("\n== raspored skole i posla ==")
check("bez posla: prazno, bez greske", (snapshot.build().get("jobs"), snapshot.build()["errors"]), ([], []))
school = fg.career("career_Teen_HighSchool", next_in=95, start=(8, 0), end=(15, 0), day=4)
fg.LUMI_SIM.career_tracker = [school]
snap = snapshot.build()
check("skola sutra ujutru", snap["jobs"], [{
    "name": "Teen HighSchool", "category": "School", "at_work": False, "work_time": False, "day_off": False,
    "level": 3, "performance": 42, "next_in": 95, "next_start": "08:00", "next_end": "15:00", "next_day": 4}])
check("u lumi.status", "Raspored: Teen HighSchool (School); sledeci put za 1 h 35 min (08:00-15:00)" in snapshot.describe(snap), True)
fg.LUMI_SIM.career_tracker = [fg.career("career_Teen_HighSchool", at_work=True, work_time=True, ends_in=130, next_in=1300)]
job = snapshot.build()["jobs"][0]
check("sada je u skoli, jos 2 h 10 min", (job["at_work"], job["ends_in"]), (True, 130))
check("opis", snapshot.describe_job(job).startswith("Teen HighSchool (School): sada je tamo, jos 2 h 10 min"), True)
late = fg.career("career_Teen_HighSchool", at_work=False, work_time=True, ends_in=300)
check("skola traje, a Sim nije tamo", "TRAJE, a Sim nije tamo" in snapshot.describe_job(game_api.jobs(types.SimpleNamespace(career_tracker=[late]))[0]), True)
broken = type("career_Broken", (), {"career_category": types.SimpleNamespace(name="Work")})()
jobs = game_api.jobs(types.SimpleNamespace(career_tracker=[broken, school]))
check("jedan posao pukne - ostali stizu", ("error" in jobs[0], jobs[1]["next_in"]), (True, 95))
no_shift = fg.career("career_Adult_Freelance", category="Work", next_in=None)
check("posao bez smene: bez 'next_in'", "next_in" in game_api.jobs(types.SimpleNamespace(career_tracker=[no_shift]))[0], False)
fg.LUMI_SIM.career_tracker = [school]

print("\n== sta je Sim sam izabrao ==")
fg.LUMI_SIM.doing = "tv_WatchNews"
check("zadao igrac/bot: prazno", snapshot.build().get("auto"), [])
fg.AUTONOMOUS.add("tv_WatchNews")
snap = snapshot.build()
check("slobodna volja", snap.get("auto"), ["tv WatchNews"])
check("u lumi.status", "Sam izabrao: tv WatchNews" in snapshot.describe(snap), True)
fg.AUTONOMOUS.clear()

print("\n== nivo recepta ==")
cooking = type("statistic_Skill_AdultMajor_HomestyleCooking", (), {})
gourmet = type("statistic_Skill_AdultMajor_GourmetCooking", (), {})
recipes = [
    (0xA1, type("recipe_Food_Homestyle_MacNCheese-Single", (), {"required_skill_level": 2, "required_skill": cooking})),
    # starija verzija igre: samo skill_test
    (0xA2, type("recipe_Food_Gourmet_Lobster-Single", (), {"skill_test": types.SimpleNamespace(skill_range_min=5, skill=gourmet)})),
    (0xA3, type("recipe_Food_Snack_Chips", (), {})),
]


def cook_menu(cls, target, context):
    for key, recipe in recipes:
        row = types.SimpleNamespace(name=fg.LocalizedString(key), tag=recipe)
        yield fg.FakeAOP(type("_PickerPieMenuProxyInteraction", (cls,), {"picker_row_data": row}), target)


stove = fg.GameObject(120, "object_stove", fg.pos(1, 1), [
    fg.menu_aff("stove_Cook_PieMenu_Lunch_1Serving_Ingredients", 5120, cook_menu, base=fg.PickerSuperInteraction)])
fg.OBJECTS.append(stove)
options, _ = game_api.available_actions(fg.LUMI_SIM)
cooked = [(o["action"].split(": ")[1], o.get("recipe_level"), o.get("recipe_skill")) for o in options if "stove Cook" in o["action"]]
check("nivo i vestina uz svaki recept", cooked, [
    ("Food Homestyle MacNCheese-Single", 2, "HomestyleCooking"),
    ("Food Gourmet Lobster-Single", 5, "GourmetCooking"),
    ("Food Snack Chips", None, None)])
check("obicne radnje nemaju nivo", any("recipe_level" in o for o in options if "Cook" not in o["action"]), False)
fg.OBJECTS.remove(stove)

print("\n== LUMI zada vise radnji odjednom ==")
fg.LUMI_SIM.doing = "tv_WatchNews"
options, _ = game_api.available_actions(fg.LUMI_SIM)
T.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
by_action = {o["action"]: o["id"] for o in options}
fg.PUSHED.clear()
fg.CANCELLED.clear()
fg.BLOCKED_BY_GAME.add(5011)  # igra u medjuvremenu vise ne dozvoljava spavanje
T._handle_reply({"ok": True, "want_options": True, "batch": 7, "action": {"id": by_action["fridge GrabSnack"]}, "actions": [
    {"id": by_action["lamp TurnOn"], "reason": "LUMI: Lights.", "interrupt": True},
    {"id": by_action["bed Sleep"], "reason": "LUMI: sledeci korak"},
    {"id": by_action["toilet Use Sitting"], "reason": "LUMI: sledeci korak"},
    {"id": by_action["fridge GrabSnack"], "reason": "cetvrta - previse"}]})
check("zadate redom, najvise tri", [name for name, *_ in fg.PUSHED], ["lamp_TurnOn", "toilet_Use_Sitting"])
check("samo prva prekida ono sto je radio", [name for name, *_ in fg.CANCELLED], ["tv_WatchNews"])
check("ishod svake ide botu, sa brojem grupe", (T.last_batch["batch"], [r["ok"] for r in T.last_batch["results"]],
                                                [r["id"] for r in T.last_batch["results"]]),
      (7, [True, False, True], [by_action["lamp TurnOn"], by_action["bed Sleep"], by_action["toilet Use Sitting"]]))
check("'action' se ne izvrsava kad stigne 'actions'", len(fg.PUSHED), 2)
fg.BLOCKED_BY_GAME.discard(5011)
T._handle_reply({"ok": True, "action": {"id": by_action["bed Sleep"], "reason": "stari nacin"}})
check("jedna radnja i dalje radi po starom", fg.PUSHED[-1][0], "bed_Sleep")

print("\n== LUMI upravlja brzinom igre ==")
fg.GAME["speed"] = "SPEED3"
T._handle_reply({"ok": True, "speed": "SPEED2"})
check("budan i kod kuce: brzina 2", fg.GAME["speed"], "SPEED2")
T._handle_reply({"ok": True, "speed": "SPEED3"})
check("spava ili je u skoli: brzina 3", fg.GAME["speed"], "SPEED3")
fg.GAME["speed"] = "SUPER_SPEED3"
T._handle_reply({"ok": True, "speed": "SPEED3"})
check("igra vec premotava san: ne dira", fg.GAME["speed"], "SUPER_SPEED3")
fg.GAME["speed"] = "PAUSED"
T._handle_reply({"ok": True, "speed": "SPEED2"})
check("pauziranu igru ne pokrece", fg.GAME["speed"], "PAUSED")
fg.GAME["speed"] = "NORMAL"
T._handle_reply({"ok": True, "speed": "WARP9"})
T._handle_reply({"ok": True})
check("nepoznata brzina ili bez nje: nista", fg.GAME["speed"], "NORMAL")
log_text = open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
check("u logu samo kad se brzina promeni", log_text.count("Brzina igre:"), 2)

print("\n== bot nestane -> pauza, vrati se -> nastavak ==")
ticker.BOT_LOST_PAUSE_SECONDS = 0.05
ticker.PROBE_EVERY_SECONDS = 0.0
fg.Zone().on_loading_screen_animation_finished()  # ucitan sejv: tajmeri krecu
tick, scan = fg.ALARMS[-1], fg.REAL_ALARMS[-1]
fg.GAME["speed"] = "SPEED2"
tick.fire()
for _ in range(100):
    if T.bridge.connected is False:
        break
    time.sleep(0.05)
time.sleep(0.07)
tick.fire()
check("bot u ovoj igri nije ni bio tu: igra tece (igrac igra sam)", fg.GAME["speed"], "SPEED2")

T.bridge.last_ok_at = time.time()  # bot je bio povezan, pa nestao
shown_before = len(fg.SHOWN_DIALOGS)
tick.fire()
check("prvih sekundi jos nista", fg.GAME["speed"], "SPEED2")
time.sleep(0.07)
tick.fire()
check("posle roka: pauza", fg.GAME["speed"], "PAUSED")
note = fg.SHOWN_DIALOGS[-1]
check("obavestenje u igri", (len(fg.SHOWN_DIALOGS) - shown_before, type(note).__name__, "paused" in note.text().raw),
      (1, "UiDialogNotification", True))
sent = T.bridge._seq
scan.fire()
check("dok stoji: proverava vezu", T.bridge._seq, sent + 1)
check("i dalje pauza", fg.GAME["speed"], "PAUSED")
T.bridge.connected = True  # bot se vratio
scan.fire()
check("bot se vratio: ista brzina kao pre", fg.GAME["speed"], "SPEED2")
tick.fire()

T.bridge.connected = False  # novi prekid
tick.fire()
time.sleep(0.07)
tick.fire()
check("novi prekid: opet pauza", fg.GAME["speed"], "PAUSED")
fg.GAME["speed"] = "NORMAL"  # igrac sam pusti igru
scan.fire()
time.sleep(0.07)
tick.fire()
check("igrac nastavio sam: mod vise ne pauzira", fg.GAME["speed"], "NORMAL")

T.bridge.connected = True
tick.fire()
T.bridge.connected = False
fg.REGISTERED["lumi.pause"](_connection=1)
tick.fire()
time.sleep(0.07)
tick.fire()
check("lumi.pause: mod ne dira igru", fg.GAME["speed"], "NORMAL")
fg.REGISTERED["lumi.resume"](_connection=1)

print("\n== LUMI ne odgovara -> pauza, vrati se -> nastavak ==")
HOLD = "LUMI is not answering, so the game is paused."
T.bridge.connected = True
tick.fire()
T.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
fg.GAME["speed"] = "SPEED2"
shown_before = len(fg.SHOWN_DIALOGS)
T._handle_reply({"ok": True, "speed": "SPEED2", "hold": HOLD})
check("bot javio da LUMI ne odgovara: pauza i obavestenje",
      (fg.GAME["speed"], len(fg.SHOWN_DIALOGS) - shown_before, fg.SHOWN_DIALOGS[-1].text().raw), ("PAUSED", 1, HOLD))
T.bridge._reply = {"ok": True, "hold": HOLD}
sent = T.bridge._seq
scan.fire()
check("i dalje ne odgovara: igra stoji, stanje se i dalje salje", (fg.GAME["speed"], T.bridge._seq), ("PAUSED", sent + 1))
fg.PUSHED.clear()
T.bridge._reply = {"ok": True, "speed": "SPEED2", "batch": 9,
                   "actions": [{"id": by_action["lamp TurnOn"], "reason": "LUMI: Back. Lights."}]}
scan.fire()
check("vratila se: igra nastavlja i njen potez se izvrsava", (fg.GAME["speed"], [name for name, *_ in fg.PUSHED]),
      ("SPEED2", ["lamp_TurnOn"]))
T._handle_reply({"ok": True, "hold": HOLD})
fg.GAME["speed"] = "NORMAL"  # igrac sam pusti igru
scan.fire()
T._handle_reply({"ok": True, "hold": HOLD})
check("igrac pustio sam dok LUMI ne odgovara: mod ne pauzira ponovo", fg.GAME["speed"], "NORMAL")
T._handle_reply({"ok": True})
T._handle_reply({"ok": True, "hold": HOLD})
check("posle oporavka, nov prekid opet pauzira", fg.GAME["speed"], "PAUSED")
T.bridge._reply = {"ok": True}
scan.fire()
check("i opet nastavlja", fg.GAME["speed"], "NORMAL")

print("\n== pauza tasterom dok LUMI ne odgovara (dan D) ==")
T._held, T._hold_ignored = None, False
fg.GAME["speed"] = "SPEED2"
T._handle_reply({"ok": True, "keys": True, "hold": HOLD})
check("keys+hold dok igra tece: mod NE pauzira", (fg.GAME["speed"], T._held), ("SPEED2", None))
fg.GAME["speed"] = "PAUSED"            # bot je pritisnuo P
shown_before = len(fg.SHOWN_DIALOGS)
T._handle_reply({"ok": True, "keys": True, "hold": HOLD})
check("keys+hold, igra pauzirana: mod drzi (held=lumi), obavestenje",
      (T._held, len(fg.SHOWN_DIALOGS) - shown_before), ("lumi", 1))
check("stanje nosi held", T._attach({}).get("held"), "lumi")
T.bridge._reply = {"ok": True, "keys": True}
scan.fire()
check("LUMI se vratila (keys, bez hold): mod ne pusta igru sam", (fg.GAME["speed"], T._held), ("PAUSED", "lumi"))
fg.GAME["speed"] = "SPEED2"            # bot je pritisnuo 2
scan.fire()
check("bot pritisnuo 2: held nestaje, hold_ignored ostaje False", (T._held, T._hold_ignored), (None, False))
fg.GAME["speed"] = "PAUSED"
T._handle_reply({"ok": True, "keys": True, "hold": HOLD})
fg.GAME["speed"] = "NORMAL"            # igrac je sam pustio igru
scan.fire()
check("igrac pustio dok hold traje: hold_ignored", (T._held, T._hold_ignored), (None, True))
T._handle_reply({"ok": True, "keys": True})
fg.GAME["speed"] = "PAUSED"
T._handle_reply({"ok": True, "unpause": "SPEED2"})
check("unpause SPEED2 na pauziranu igru: SPEED2", fg.GAME["speed"], "SPEED2")
T._handle_reply({"ok": True, "unpause": "SPEED3"})
check("unpause na igru koja tece: ne dira", fg.GAME["speed"], "SPEED2")
T._held, T._hold_ignored = None, False
fg.GAME["speed"] = "PAUSED"            # bot je pritisnuo P, mod jos ne zna (kuca dok igra stoji)
T.bridge._reply = {"ok": True, "keys": True, "hold": HOLD}
scan.fire()
check("kucanje: odgovor sa keys+hold -> mod drzi (held=lumi)", T._held, "lumi")
T.bridge._reply = {"ok": True, "keys": True}
scan.fire()
fg.GAME["speed"] = "SPEED2"
scan.fire()
check("posle kucanja: bot pustio tasterom, held nestaje", (T._held, T._hold_ignored), (None, False))
fg.GAME["speed"] = "NORMAL"

log_text = open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
check("u logu: pauza", "Sims bot je nestao - igra je PAUZIRANA" in log_text, True)
check("u logu: povratak", "Sims bot se vratio - igra se nastavlja" in log_text, True)
check("u logu: LUMI", ("LUMI ne odgovara - igra je PAUZIRANA" in log_text, "LUMI se vratila - igra se nastavlja" in log_text), (True, True))
check("bez gresaka u logu", "Traceback" in log_text, False)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
