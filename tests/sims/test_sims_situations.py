"""Korak B: katalog situacija u kuci - prepoznavanje, red, rezerva, izlazi iz opasnog (bez igre i bez API-ja).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_situations.py
"""

import dataclasses
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot import situations  # noqa: E402
from simsbot.strings import option_text, clean  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def ids(options):
    return [o["id"] for o in options]


class strings_with:
    """Lazni GameStrings: .strings i .get() kao pravi."""

    def __init__(self, table):
        self.strings = table

    def get(self, key, sim_name=None):
        if isinstance(key, str):
            key = int(key, 16) if key.lower().startswith("0x") else int(key)
        text = self.strings.get(key)
        return clean(text, sim_name) if text else None


# Test vrednosti stanja (pravi katalog se cuva za proveru iz izvestaja sa LUMI test).
saved_real_catalog, saved_real_quiet = situations.CATALOG, situations.QUIET_STATES
situations.CATALOG = tuple(dataclasses.replace(s, states=s.states + ("Test_Broken",)) if s.key == "repair" else s
                           for s in situations.CATALOG)
situations.QUIET_STATES = ("Test_Ok",)

MOP = {"id": "60:27284:0", "action": "Puddle Mop Small", "object": "Puddle Small", "obj_type": "Puddle_Small",
       "kind": "ClearSpaceSuperInteraction", "name_key": "0xB14F53FC", "object_key": "0xACCC0AD7"}
TV = {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
TV_UNLOCK = {"id": "1:15", "action": "television Unlocking UnlockFor Household", "object": "tvSurfaceLOW1x1 01"}
FIX_STOVE_FAR = {"id": "30:1", "action": "object Repair Stove", "object": "stoveMinorLOW 02", "distance": 9.0}
HOUSE_BROKEN = {"house": [{"id": "30", "object": "stoveMinorLOW 02", "states": ["Test_Broken"]}]}
HOUSE_ODD = {"house": [{"id": "44", "object": "lampTable 01", "states": ["Test_Weird"]}]}
HOUSE_QUIET = {"house": [{"id": "44", "object": "lampTable 01", "states": ["Test_Ok"]}]}

print("\n== tekst i blokade ==")
check("bara se brise, ime bez DEBUG", option_text(MOP, strings_with({0xB14F53FC: "Mop", 0xACCC0AD7: "** DEBUG **"})),
      "Mop (Puddle Small)")
check("TV zakljucavanje je blokirano", situations.blocked_reason(TV_UNLOCK) is not None, True)
check("debug tekst je blokiran", situations.blocked_reason(TV, text="Fix Me (** DEBUG **)") is not None, True)
check("obicna radnja nije blokirana", situations.blocked_reason(TV), None)
# lumi.coverage 29.11: 5 nepoznatih radnji.
for action in ("Add To World", "Put Away Item", "stereo LoudNoisesTurnOff"):
    check("blokirano: %s" % action, situations.blocked_reason({"action": action, "object": "Food PBJ"}) is not None, True)

print("\n== katalog ==")
check("svaki unos ima poznatu oblast", all(s.area in situations.AREAS for s in situations.CATALOG), True)
check("kljucevi su jedinstveni", len({s.key for s in situations.CATALOG}), len(situations.CATALOG))
check("oblast za bare", situations.area_of(MOP), "kuca")
check("oblast za TV", situations.area_of(TV), "zabava")
check("oblast za zakljucavanje", situations.area_of(TV_UNLOCK), "blokirano")
check("nepoznata radnja", situations.area_of({"action": "zzz Qwerty", "object": "x", "kind": ""}), "nepoznato")

print("\n== nalazi iz stanja igre ==")
check("nalaz iz stanja: poznato", [(f.thing, f.situation and f.situation.key) for f in situations.findings(HOUSE_BROKEN)],
      [("30", "repair")])
check("nalaz iz stanja: nepoznato", [f.situation for f in situations.findings(HOUSE_ODD)], [None])
check("obicno stanje nije nalaz", situations.findings(HOUSE_QUIET), [])
check("bez house nema nalaza", situations.findings({}), [])
PUDDLE_INSIDE = {"house": [{"id": "70", "object": "Puddle Small", "obj_type": "Puddle", "states": ["Puddle_State_Inside"]}]}
check("Puddle_State_Inside -> puddles (dan D)", [f.situation and f.situation.key for f in situations.findings(PUDDLE_INSIDE)],
      ["puddles"])
check("radnje na predmetu", ids(situations.options_on("30", [FIX_STOVE_FAR, TV])), ["30:1"])

print("\n== opasno ostaje zasticeno, ali nikad bez izlaza ==")
FIX_TV = {"id": "1:11", "action": "object Repair Electronics", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
HIRE_TV = {"id": "1:12", "action": "object Hire Repair Service", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}
SPOILED = {"id": "9:91", "action": "generic consume food", "object": "Food Cereal (spoiled)", "distance": 1.0}
check("samo opasna popravka, Handiness 1: nema je, a TV je bez izlaza", situations.safe_exits([FIX_TV], {"Handiness": 1}),
      ([], ["tv"]))
check("opasna + majstor: majstor ostaje, opasne nema", ids(situations.safe_exits([FIX_TV, HIRE_TV], {"Handiness": 1})[0]),
      ["1:12"])
check("Handiness 4: popravka je bezbedna", ids(situations.safe_exits([FIX_TV], {"Handiness": 4})[0]), ["1:11"])
check("bez vestina (stari mod): kao Handiness 0", situations.safe_exits([FIX_TV], None), ([], ["tv"]))
check("pokvarena hrana nikad", situations.safe_exits([SPOILED], {"Handiness": 10})[0], [])
check("obicne radnje ostaju istim redom", ids(situations.safe_exits([TV, FIX_TV, HIRE_TV], {})[0]), ["1:10", "1:12"])

print("\n== katalog iz izvestaja sa LUMI test (2026-11-26) ==")
real_quiet = saved_real_quiet
check("'$' na kraju je tacno ime: Servings_Small je obicno", situations._starts("Servings_Small", ("Servings_Small$",)), True)
check("'$' na kraju je tacno ime: Servings_SmallEmpty nije", situations._starts("Servings_SmallEmpty", ("Servings_Small$",)), False)
known = [prefix.rstrip("$") for s in saved_real_catalog for prefix in s.states]
check("nijedno poznato neobicno stanje nije na spisku obicnih", [v for v in known if situations._starts(v, real_quiet)], [])
for value, key in (("Brokenness_Broken", "repair"), ("BrokenState_Broken_Fridge", "repair"), ("Dirty_Dirty", "cleaning"),
                   ("Trashcan_Capacity_Full_MedCapacity", "cleaning"), ("Servings_SmallEmpty", "dishes"),
                   ("Freshness_Spoiled", "spoiled-food"), ("FireAlarm_On", "fire"),
                   ("FireState_Burn_Material_Change", "repair"), ("shower_VFX_NoWater", "bills")):
    entry = next((s for s in saved_real_catalog if s.states and situations._starts(value, s.states)), None)
    check("stanje %s -> %s" % (value, key), entry.key if entry else None, key)
for value in ("Brokenness_Unbroken", "BrokenState_Repairing", "Servings_Small", "Lighting_Off", "TVChannel_Cooking",
              "bed_CurrentlyInUse", "FireState_Burn_Material_Change_Not_Burning",
              # proba 2026-11-26: posude od kuvanja i svezi tanjiri (pozara nije bilo, fire = 0)
              "ContentsVisible_Visible", "LiveDragToFridge_Values_Cannot", "experimentalCookingFX_Off",
              "FireState_Burn_Incinerate_NoAsh_Not_Burning", "FireState_Burn_Incinerate_Burning"):
    check("obicno stanje %s" % value, situations._starts(value, real_quiet), True)
for action, want in (("Ghost Possess Break Electrocution", "blokirano"), ("generic Object Toddler Check Out", "blokirano"),
                     ("object Bane Sabotage Stove", "blokirano"), ("television Locking LockForEveryone", "blokirano"),
                     ("sink BrushTeeth", "potrebe"), ("mirror PsychSelfUp", "vestine"),
                     ("stove Cook PieMenu Dinner 8Servings Ingredients", "potrebe"), ("tv ChannelSurf", "zabava"),
                     ("mailbox GetMail", "kuca")):
    check("radnja %s -> %s" % (action, want), situations.area_of({"action": action, "object": "x", "obj_type": "object_x"}),
          want)

print("\n== izvestaj pokrivenosti (scripts/coverage_report.py) ==")
import importlib.util  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

spec = importlib.util.spec_from_file_location("coverage_report", REPO / "scripts" / "coverage_report.py")
coverage_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coverage_report)
SAMPLE_JSON = Path(__file__).resolve().parent / "coverage_sample.json"
sample = json.loads(SAMPLE_JSON.read_text(encoding="utf-8"))
situations.QUIET_STATES = ("Test_Ok", "Lighting_")
counts = coverage_report.report_counts(sample)
check("izvestaj broji nepoznate radnje", counts["nepoznato"], 1)
check("blokirano: i u modu i u katalogu", counts["blokirano"], 2)
check("telefon i druzenje", (counts["telefon"], counts["druzenje"]), (1, 1))
check("nepoznata stanja (Broken_No/Broken_Yes nisu ni obicna ni u katalogu)", counts["nepoznata stanja"], 2)
out = Path(tempfile.mkdtemp()) / "pokrivenost.md"
text = coverage_report.write_report(sample, out)
check("izvestaj ima zbir na vrhu", "Nepoznato: 1 radnji, 2 stanja" in text, True)
check("nepoznata radnja je u tabeli", "zzz Qwerty" in text, True)
check("blokirano sa razlogom", "blocked word: debug" in text and "zakljucavanja" in text, True)
done = subprocess.run([sys.executable, str(REPO / "scripts" / "coverage_report.py"), str(SAMPLE_JSON), "--out", str(out)],
                      capture_output=True, text=True)
check("izlazni kod sa nepoznatim", done.returncode, 1)
situations.QUIET_STATES = ("Test_Ok",)

print("\n== korak C: drustvo i telefon ==")
from simsbot import rules  # noqa: E402

GREET_MIA = {"id": "902:1:0", "action": "social Greet Neighbor", "object": "Mia Moon", "target": "other",
             "person": "902", "obj_type": "sim"}
WELCOME = {"id": "902:2:0", "action": "door Welcome", "object": "Mia Moon", "target": "other", "person": "902"}
GO_AWAY = {"id": "902:3", "action": "social GoAway Neighbor", "object": "Mia Moon", "target": "other", "person": "902"}
ASK_TO_LEAVE = {"id": "902:4", "action": "ask toLeaveLot", "object": "Mia Moon", "target": "other", "person": "902"}
GOODBYE = {"id": "902:5:0", "action": "mixer social SayGoodbye", "object": "Mia Moon", "target": "other",
           "person": "902", "category": "7001"}
CHAT_DAVID = {"id": "901:9501:3", "action": "mixer social Chat targeted Friendly", "object": "David Rogers",
              "target": "other", "person": "901", "obj_type": "sim", "category": "7001"}
PHONE_CHAT = {"id": "phone:1:0", "action": "phone Picker Chat", "object": "phone", "source": "phone"}
PHONE_INVITE = {"id": "phone:2:1", "action": "phone Picker Invite Over", "object": "phone", "source": "phone"}
PHONE_TAKE_PTO = {"id": "phone:3:2", "action": "phone TakePTO HighSchool", "object": "phone", "source": "phone"}
PHONE_ASK_ON_DATE = {"id": "phone:4:3", "action": "Travel DummyInteractions Phone AskOnDate Teen", "object": "phone",
                     "source": "phone"}
PHONE_SERVICES = {"id": "phone:5:4", "action": "phone PickServices Start Services", "object": "phone",
                  "source": "phone"}
PHONE_PAY_BILLS = {"id": "phone:6:5", "action": "phone PayBills", "object": "phone", "source": "phone"}
EXTINGUISH_DAVID = {"id": "901:7:0", "action": "fire ExtinguishSim", "object": "David Rogers", "target": "other",
                    "person": "901"}
DAYDREAM = {"id": "800:8", "action": "sim Daydream", "object": "Ervin Rogers", "target": "self", "obj_type": "sim"}
check("red iz specifikacije", situations.HOUSE_ORDER,
      ("door", "talk", "meal-eat", "task-repair", "repair", "unknown", "task", "meal-clean", "dishes", "cleaning",
       "puddles", "homework", "bed"))
check("prvo vrata, razgovor, ispracaj, pa poziv za sto (proba 29.11.)", situations.FIRST_ORDER, ("door", "talk", "guest-leave", "meal-call"))
check("kucni poslovi bez prvih", situations.HOUSE_CHORES[:2], ("meal-eat", "task-repair"))
check("pozdrav na vratima", [situations.is_greeting(o) for o in (GREET_MIA, WELCOME, GO_AWAY, CHAT_DAVID)],
      [True, True, True, False])
check("odlazak je ispracaj", [situations.is_goodbye(o) for o in (ASK_TO_LEAVE, GOODBYE, GO_AWAY, CHAT_DAVID)],
      [True, True, True, False])
check("telefon i Simovi su za drustvo", [situations.is_social_need(o) for o in (PHONE_CHAT, PHONE_INVITE, CHAT_DAVID,
                                                                                 PHONE_PAY_BILLS, DAYDREAM)],
      [True, True, True, False, False])
check("telefon: godisnji odmor blokiran", situations.blocked_reason(PHONE_TAKE_PTO) is not None, True)
check("telefon: izlazak blokiran", situations.blocked_reason(PHONE_ASK_ON_DATE) is not None, True)
check("telefon: chat nije blokiran", situations.blocked_reason(PHONE_CHAT), None)
check("telefon: majstor", situations.is_phone_service(PHONE_SERVICES), True)
check("pokvaren TV bez izlaza: telefon-majstor je izlaz",
      situations.safe_exits([FIX_TV, PHONE_SERVICES], {"Handiness": 1}), ([PHONE_SERVICES], []))
check("telefon-majstor je jedini izlaz za TV", situations.phone_exits([FIX_TV, PHONE_SERVICES], {"Handiness": 1}),
      ["tv"])
check("sa majstorom na TV-u telefon ne treba", situations.phone_exits([FIX_TV, HIRE_TV, PHONE_SERVICES], {}), [])
check("racuni preko telefona", situations.situation("bills").solves(PHONE_PAY_BILLS), True)
check("gasenje Sima je pozar", rules.fire_action_kind(EXTINGUISH_DAVID), "extinguish")
check("mikser je druzenje", situations.area_of(CHAT_DAVID), "druzenje")
check("telefon je telefon", situations.area_of(PHONE_CHAT), "telefon")
check("social vise nije 'later'", situations.situation("social").handled_by, "guard")
check("unosi za drustvo postoje", all(situations.situation(k) for k in ("door", "talk", "guest-leave", "passerby",
                                                                          "phone-call", "outing")), True)
check("napomena za vrata", "door" in situations.situation("door").note.lower(), True)

print("\n== nepoznate iz probe 27.11. ==")
_self = {"obj_type": "sim", "object": "sim", "target": "self"}
check("Call Over na sebi: blokirano", situations.area_of(dict(_self, action="sim CallOver")), "blokirano")
check("Call Over na drugom: druzenje", situations.area_of(dict(_self, action="sim CallOver", target="other")), "druzenje")
check("posmatranje razgovora: blokirano", situations.area_of(dict(_self, action="aggregate SocialObservation Chat")),
      "blokirano")
check("Look at the Bright Side: zabava", situations.area_of(dict(_self, action="self Cheerful LookAtBrightside")), "zabava")
check("Snuggle (Carry Hug) je blokiran",
      situations.blocked_reason({"action": "socialMixerInteraction Carry Hug", "target": "other"}) is not None, True)
check("obican zagrljaj nije blokiran",
      situations.blocked_reason({"action": "mixer social Hug Friendly", "target": "other"}), None)

print()
import importlib  # noqa: E402

importlib.reload(situations)   # pravi QUIET_STATES (gore ih testovi menjaju)
print("\n== probe 30.11: bare i gomila sudova ==")
for obj_type, values, want in (
        ("Puddle_Medium", ["Puddle_IsPuddle", "Puddle_State_Inside", "object_Existence_On", "puddle_Temperature_Values_Indoor_BG"], ["puddles"]),
        ("Puddle_Large", ["Puddle_IsPuddle", "Puddle_State_Outside", "object_Existence_On", "puddle_Temperature_Values_Outdoor_BG"], []),
        ("object_dish_stack", ["Is_DishStack", "DishStack_Visual_Few", "DishStack_Visual_Few_Food"], [])):
    got = situations.findings({"house": [{"id": "1", "object": "x", "obj_type": obj_type, "states": values}]})
    check(obj_type, [f.situation.key if f.situation else "NEPOZNATO" for f in got], want)

print("\n== proba 30.11. 19:26: fotoaparat ==")
for action, want in (("photography TakePhoto CellPhone", True), ("photography TakeSelfie CellPhone", True),
                     ("mixer social SharePhoto", False), ("tv WatchCooking Foodie", False)):
    check(action, situations.blocked_reason({"id": "1:1", "action": action, "object": "x"}) is not None, want)

print("SVE PROLAZI" if ok else "IMA PADOVA")
sys.exit(0 if ok else 1)
