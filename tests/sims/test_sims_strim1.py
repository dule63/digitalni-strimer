"""Popravke posle prvog strima 3.12. (plan 2026-12-04-posle-prvog-strima) - bez igre i bez API-ja.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_strim1.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot import lead  # noqa: E402
from simsbot.lumi import LumiPlayer  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


TV = {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
SHOWER = {"id": "3:30", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "distance": 1.7}
TOILET = {"id": "5:50", "action": "toilet-use-sitting", "object": "toiletC 02", "distance": 1.2}
NEEDS = {"hunger": 60, "energy": 70, "fun": 50, "social": 80, "hygiene": 80, "bladder": 90}


def state(needs=None, **extra):
    s = {"game_running": True, "name": "Ervin Rogers", "needs": dict(NEEDS, **(needs or {})),
         "doing": ["sim-stand"], "time": ["14:05", 2], "traits": ["Lazy"], "mood": ["Fine", 0], "money": 6500,
         "household": ["Ervin Rogers"]}
    s.update(extra)
    return s


def ids(options):
    return [o["id"] for o in options]


class FakeMessages:
    def parse(self, **kwargs):
        raise AssertionError("nema pitanja u ovom testu")


def new_brain():
    return lead.LumiLead(LumiPlayer(SimpleNamespace(messages=FakeMessages())), clock=lambda: 1000.0)


CATS_C = {"7001": {"name": {"key": "0x00007001", "tokens": ["Friendly"]}, "parent": None},
          "7004": {"name": {"key": "0x00007004", "tokens": ["Mean"]}, "parent": None}}


def person_c(pid, name, household=False, here="house", service=False, at_door=False, friendship=20.0, **extra):
    row = {"id": pid, "name": name, "household": household, "here": here, "service": service, "at_door": at_door,
           "age": "ADULT", "friendship": friendship, "romance": 0.0, "bits": [], "asleep": False, "room": 3,
           "trouble": [], "with_us": False}
    row.update(extra)
    return row


def on_person(pid, oid, action, name, category=None):
    option = {"id": "%s:%s" % (pid, oid), "action": action, "object": name, "target": "other", "person": pid,
              "obj_type": "sim", "distance": 2.0}
    if category:
        option["category"] = category
    return option


DAVID_C = person_c("901", "David Rogers", household=True)
DAVID_TALKING = dict(DAVID_C, with_us=True)
MIA_AT_DOOR = person_c("902", "Mia Moon", here="lot", at_door=True)
MIA_INSIDE = person_c("902", "Mia Moon")
GREET_MIA = on_person("902", "1:0", "social Greet Neighbor", "Mia Moon")
CHAT_MIA = on_person("902", "2:0", "mixer social Chat targeted Friendly", "Mia Moon", "7001")
GOODBYE_MIA = on_person("902", "3", "ask toLeaveLot", "Mia Moon")
CHAT_DAVID = on_person("901", "9501:0", "mixer social Chat targeted Friendly", "David Rogers", "7001")
GOODBYE_DAVID = on_person("901", "9590:0", "mixer social SayGoodbye", "David Rogers", "7001")
PHONE_SERVICES = {"id": "phone:5:4", "action": "phone PickServices Start Services", "object": "phone",
                  "source": "phone", "distance": 0.0}


def moment_c(options=(), doing=("sim-stand",), queue=(), brain=None, **fields):
    brain = brain or new_brain()
    brain.options = list(options)
    fields.setdefault("categories", CATS_C)
    fields["needs"] = dict({"social": 80}, **fields.get("needs", {}))
    return brain._moment(state(options=list(options), **fields), list(doing), list(queue), False, 1000.0)


print("== Task 1: gosti ne jedu potrebe ==")
check("tus sa higijenom 10 je hitan", lead.urgent_choice([SHOWER], dict(NEEDS, hygiene=10)), True)
check("tus sa higijenom 40 nije hitan", lead.urgent_choice([SHOWER], dict(NEEDS, hygiene=40)), False)
check("WC sa besikom 12 je hitan", lead.urgent_choice([TOILET], dict(NEEDS, bladder=12)), True)
check("TV nikad nije hitan", lead.urgent_choice([TV], dict(NEEDS, fun=0)), False)
b = new_brain()
asked = lead.Moment("free", "x", [SHOWER], [], key="h")
check("zvono ne baca hitan tus",
      b._guest_came(asked, state(needs={"hygiene": 10}, people=[MIA_AT_DOOR], time=["15:00", 2]), [SHOWER]), False)
check("zvono baca obican tus",
      b._guest_came(asked, state(needs={"hygiene": 60}, people=[MIA_AT_DOOR], time=["15:00", 2]), [SHOWER]), True)
b = new_brain()
b.guest_left_at = lead.game_minutes(state(time=["15:00", 2])) - 30
m = moment_c([GREET_MIA, GOODBYE_MIA], people=[MIA_AT_DOOR], time=["15:00", 2], brain=b)
check("30 min posle gosta: sme da ga posalje", GOODBYE_MIA["id"] in ids(m.shown), True)
b.guest_left_at -= 200
m = moment_c([GREET_MIA, GOODBYE_MIA], people=[MIA_AT_DOOR], time=["15:00", 2], brain=b)
check("posle 230 min: samo docek", GOODBYE_MIA["id"] in ids(m.shown), False)
m = moment_c([GREET_MIA, GOODBYE_MIA], people=[MIA_AT_DOOR], time=["15:00", 2], needs={"hygiene": 12})
check("prljav Ervin: sme da posalje gosta", GOODBYE_MIA["id"] in ids(m.shown), True)
b = new_brain()
b._notice_people(state(people=[MIA_INSIDE], time=["15:00", 2]))
b._notice_people(state(people=[], time=["16:00", 2]))
check("gost otisao: zapamceno vreme", b.guest_left_at, lead.game_minutes(state(time=["16:00", 2])))

print("\n== Task 2: LUMI reaguje na pozar ==")
b = new_brain()
b._notice(state(fire=0), ["sim-stand"], [], False, 1000.0, [])
b._notice(state(fire=1), ["sim-stand"], [], False, 1001.0, [])
check("pozar krenuo: glasan dogadjaj", any("fire" in e.lower() for e in b.loud), True)
b2 = new_brain()
b2._notice(state(), ["sim-stand"], [], False, 1000.0, [])
b2._notice(state(), ["fire OnFire"], [], False, 1001.0, [])
check("Sim se zapalio: glasan dogadjaj", any("caught fire" in e for e in b2.loud), True)
b2._notice(state(), ["fire OnFire"], [], False, 1002.0, [])
check("isti pozar Sima se ne ponavlja", sum("caught fire" in e for e in b2.loud), 1)
b._notice(state(fire=0), ["sim-stand"], [], False, 1002.0, [])
check("ugasen: i to je glasno", "The fire is out." in b.loud, True)
m = b._moment(state(fire=0, options=[TV]), ["sim-stand"], [], False, 1003.0)
check("posle pozara: potez je dogadjaj", (m.kind, lead.LOUD_NOTE in m.notes), ("event", True))
b._mark(m, state(fire=0, options=[TV]), 1003.0)
check("glasan dogadjaj se trosi", b.loud, [])

print("\n== Task 6: popravka koja vec traje se ne bira ponovo ==")
FIX_WC = {"id": "810:34928:0", "action": "object Repair Toilet", "object": "toiletC 02", "distance": 2.0}
b = new_brain()
check("popravka u toku se ne nudi",
      FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["object Repair Toilet"], [], 600)), False)
check("popravka u redu se ne nudi",
      FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["sim-stand"], ["object Repair Toilet"], 600)), False)
b.repair_started[FIX_WC["id"]] = 590
check("upravo krenula: ne nudi se", FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["sim-stand"], [], 600)), False)
check("posle 40 min: nudi se", FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["sim-stand"], [], 630)), True)
check("TV ostaje", TV["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["object Repair Toilet"], [], 600)), True)
b = new_brain()
b.pending = {"batch": 7, "texts": ["Repair (toilet)"]}
b._confirm(state(last_batch={"batch": 7, "results": [{"id": FIX_WC["id"], "ok": True}]}, options=[FIX_WC]), 1000.0, [])
check("krenulo: zapamceno", FIX_WC["id"] in b.repair_started, True)

print("\n== Task 7: bez Goodbye ukucaninu ==")
DIRTY_WC = {"id": "103:8", "action": "toilet Clean", "object": "toiletC 02", "distance": 3.0}
b = new_brain()
b.talk_turns = lead.TALK_WRAP_EXCHANGES
talk = {"with": ["901"], "incoming": []}
b.talk_ours.add("901")
m = moment_c([CHAT_DAVID, GOODBYE_DAVID, DIRTY_WC], people=[DAVID_TALKING], talk=talk, brain=b)
check("kraj razgovora sa Davidom: posao, ne Goodbye", (m.key, GOODBYE_DAVID["id"] in ids(m.shown)), ("cleaning", False))
check("napomena: bez pozdrava", any("no goodbye needed" in n for n in m.notes), True)
b = new_brain()
b.talk_ours.add("901")
m = moment_c([CHAT_DAVID, GOODBYE_DAVID, DIRTY_WC], people=[DAVID_TALKING], talk=talk, brain=b)
check("pre kraja: razgovor ide dalje", m.kind, "talk")

print("\n== Task 8: hitni kvarovi ==")
from simsbot import situations  # noqa: E402
FIX_FRIDGE = {"id": "791:34935:0", "action": "object Repair Fridge", "object": "fridgeLOW 01", "distance": 3.0}
HIRE_FRIDGE = {"id": "791:40000:0", "action": "object Hire Repair Service", "object": "fridgeLOW 01", "distance": 3.0}
BURNT = {"id": "792:1:0", "action": "fire ReplaceBurntObject", "object": "stoveMinorLOW 01", "distance": 2.0}
PUDDLE_L = {"id": "793:1", "action": "Puddle Mop Large", "object": "Puddle Large", "obj_type": "Puddle", "distance": 2.0}
PUDDLE_S = {"id": "794:1", "action": "Puddle Mop Small", "object": "Puddle Small", "obj_type": "Puddle", "distance": 2.0}
FIX_SINK = {"id": "795:1:0", "action": "object Repair Sink", "object": "sinkPedC 01", "distance": 2.0}
GREET_MIA2 = dict(GREET_MIA)
check("frizider je hitan", situations.is_emergency_fix(HIRE_FRIDGE), True)
check("izgorelo je hitno", situations.is_emergency_fix(BURNT), True)
check("lavabo nije hitan", situations.is_emergency_fix(FIX_SINK), False)
check("velika bara", (situations.is_big_puddle(PUDDLE_L), situations.is_big_puddle(PUDDLE_S)), (True, False))
key_of = lambda m: str(getattr(m, "key", None))  # noqa: E731
guest_in = dict(people=[MIA_INSIDE], time=["15:00", 2])
m = moment_c([FIX_FRIDGE, HIRE_FRIDGE, CHAT_MIA], needs={"hunger": 25}, **guest_in)
check("frizider + gost + glad 25: hitno, majstor",
      (key_of(m).startswith("emergency"), HIRE_FRIDGE["id"] in ids(m.shown), FIX_FRIDGE["id"] in ids(m.shown)),
      (True, True, False))
check("napomena za hitno", lead.EMERGENCY_NOTE in m.notes, True)
check("izgoreo sporet: hitno", key_of(moment_c([BURNT, CHAT_MIA], **guest_in)).startswith("emergency"), True)
check("velika bara: hitno", key_of(moment_c([PUDDLE_L, CHAT_MIA], **guest_in)).startswith("emergency"), True)
check("mala bara uz gosta: nije hitno", key_of(moment_c([PUDDLE_S, CHAT_MIA], **guest_in)).startswith("emergency"), False)
check("ivica pre hitnog", moment_c([FIX_FRIDGE, HIRE_FRIDGE, TOILET], needs={"bladder": 3}).kind, "edge")
check("vrata posle hitnog",
      key_of(moment_c([HIRE_FRIDGE, GREET_MIA2], people=[MIA_AT_DOOR], time=["15:00", 2])).startswith("emergency"), True)
check("Sim vec popravlja: ne pita se ponovo",
      key_of(moment_c([HIRE_FRIDGE, BURNT], doing=["object Repair Toilet"])).startswith("emergency"), False)
b = new_brain()
now = lead.game_minutes(state(time=["15:00", 2]))
b.phone_hired = {"toilet": now - 10}
m = moment_c([FIX_FRIDGE, PHONE_SERVICES], time=["15:00", 2], brain=b)
check("frizider posle majstora za WC: telefon se nudi",
      (key_of(m).startswith("emergency"), PHONE_SERVICES["id"] in ids(m.shown)), (True, True))
b.phone_hired = {"fridge": now - 10}
m = moment_c([FIX_FRIDGE, PHONE_SERVICES], time=["15:00", 2], brain=b)
check("majstor za frizider vec zvan: nema prinudnog poziva", (key_of(m).startswith("emergency"), key_of(m) == "repair"),
      (False, False))
check("napomena o neredu: hitno",
      "Fix it now." in (lead.mess_note({"broken": ["fridge"], "puddles": 0, "dishes": 0}, 0, urgent=True) or ""), True)
g = lead.guard(state(options=[HIRE_FRIDGE, TV], needs={"hunger": 25}), [HIRE_FRIDGE, TV])
check("guard: nered se pominje i kad je Sim gladan", any("Fix it now." in n for n in g.notes), True)

print("\n== zavrsni pregled ==")
# 1: hitan i glasan potez se ne bacaju kad neko zazvoni (inace petlja: isti potez se pita zauvek)
b = new_brain()
at_door = state(people=[MIA_AT_DOOR], time=["15:00", 2])
check("hitan potez + zvono: ne baca se", b._guest_came(lead.Moment("chore", "x", [HIRE_FRIDGE], [], key="emergency:791"), at_door), False)
check("glasan potez + zvono: ne baca se", b._guest_came(lead.Moment("event", "x", [TV], [], key="loud"), at_door), False)
# 5: hitnost se gleda na odgovoru koji stize, ne na proslom
b = new_brain()
check("ovaj odgovor je hitan tus: zvono ga ne baca",
      b._guest_came(lead.Moment("free", "x", [SHOWER], [], key="h"), state(needs={"hygiene": 10}, people=[MIA_AT_DOOR],
                                                                       time=["15:00", 2]), [SHOWER]), False)
# 2: vrata ne prekidaju hitnu popravku koja traje; hitan izbor ide kao hitna grupa
m = moment_c([GREET_MIA, TV], doing=["object Repair Toilet"], people=[MIA_AT_DOOR], time=["15:00", 2])
check("popravlja WC: vrata cekaju", key_of(m).startswith("door:"), False)
m = moment_c([GREET_MIA, TV], doing=["object Repair Sink"], people=[MIA_AT_DOOR], time=["15:00", 2])
check("popravlja lavabo (nije hitno): vrata idu", key_of(m).startswith("door:"), True)
check("hitan potez je hitna grupa", lead.urgent_moment(lead.Moment("chore", "x", [], [], key="emergency:791")), True)
# 3: odbijena hitna radnja se ne trazi ponovo odmah
b = new_brain()
b.pending = {"batch": 9, "texts": ["Hire (fridge)"]}
b._confirm(state(time=["15:00", 2], last_batch={"batch": 9, "results": [
    {"id": HIRE_FRIDGE["id"], "ok": False, "result": "Object failed state check"}]}, options=[HIRE_FRIDGE]), 1000.0, [])
m = moment_c([HIRE_FRIDGE, TV], time=["15:00", 2], brain=b)
check("odbijen majstor: hitno se ne ponavlja odmah", key_of(m).startswith("emergency"), False)
# 4: posle majstora na predmetu nema prinudne zamene istog predmeta
REPLACE_FRIDGE = {"id": "791:40001:0", "action": "object ReplaceBroken", "object": "fridgeLOW 01", "distance": 3.0}
b = new_brain()
b.hired["791"] = lead.game_minutes(state(time=["15:00", 2])) - 5
m = moment_c([REPLACE_FRIDGE, TV], time=["15:00", 2], brain=b)
check("majstor pozvan: zamena istog frizidera nije hitna", key_of(m).startswith("emergency"), False)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
