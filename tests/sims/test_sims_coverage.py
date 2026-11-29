"""lumi.coverage u laznoj igri: sve radnje i sva stanja, samo citanje, u delovima (Python 3.7).

    py -3.7 tests\\sims\\test_sims_coverage.py
"""

import json
import os
import shutil
import sys
import tempfile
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
from lumi_sims import ticker  # noqa: E402

T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
T.bridge.offer = lambda snap: None
T.bridge.take_reply = lambda: None

# Sporet sa stanjem koje ima dve moguce vrednosti (kao ObjectState.values u igri) i radnjom za programere.
OK_VALUE, BROKEN_VALUE = type("Test_Ok", (), {}), type("Test_Broken", (), {})
STATE = type("Test_State", (), {"values": (OK_VALUE, BROKEN_VALUE)})
STOVE = fg.GameObject(1800, "object_stoveMinor", fg.pos(1.0, 1.0),
                      [fg.aff("stoveMinor_Cook", 7960), fg.aff("stoveMinor_Repair", 7961),
                       fg.aff("stoveMinor_Debug_Break", 7962)])
STOVE.state_component = types.SimpleNamespace(_states={STATE: BROKEN_VALUE})
fg.OBJECTS.append(STOVE)
fg.FakeSim.potential_phone_interactions = lambda self, ctx: iter([fg.FakeAOP(fg.aff("phone_Call_Chat", 9910), self)])
sys.modules["services"].sim_info_manager = lambda: types.SimpleNamespace(instanced_sims_gen=lambda: iter([fg.OTHER_SIM]))
MIXER_HUG = type("mixer_social_Hug", (), {"guid64": 9921, "allow_user_directed": True, "category": fg.FRIENDLY})


def _hug_gen(cls, target, context, scoring_gsi_handler, **kwargs):
    yield fg.FakeAOP(MIXER_HUG, target), fg.TestResult(True)   # kao u igri: par (aop, rezultat)


fg.OtherSim._super_affordances = (fg.aff("social_Friendly_Chat", 9920),
                                  type("social_Super_Friendly", (), {"guid64": 9922, "allow_user_directed": False,
                                       "potential_pie_menu_sub_interactions_gen": classmethod(_hug_gen)}))
fg.FakeSim._super_affordances = (fg.aff("sim_Practice_Thinking", 9930),)

tested = []
real_test = fg.FakeSim.test_super_affordance


def counting_test(self, affordance, target, context, picked_object=None):
    tested.append(affordance.__name__)
    return real_test(self, affordance, target, context, picked_object)


fg.FakeSim.test_super_affordance = counting_test
del fg.PUSHED[:]
speed_before = ticker.game_api.game_speed()

fg.REGISTERED["lumi.coverage"](_connection=1)
print("     ", fg.CONSOLE[-1])
steps = 0
while T.coverage is not None:
    T._coverage_step()
    steps += 1
    assert steps < 500
path = os.path.join(root, "The Sims 4", "mod_logs", "lumi_coverage.json")
data = json.load(open(path, encoding="utf-8"))
print("      stats:", data["stats"], "| greske:", data["errors"])

check("coverage ne pauzira, ne zadaje i ne testira", (ticker.game_api.game_speed(), fg.PUSHED, tested),
      (speed_before, [], []))
check("sve radnje predmeta su u izvestaju",
      sorted(r["action"] for r in data["objects"] if r["obj_type"] == "object_stoveMinor"),
      ["stoveMinor Cook", "stoveMinor Debug Break", "stoveMinor Repair"])
check("blokirano u modu ima razlog", next(r for r in data["objects"] if "Debug" in r["action"])["mod_blocked"],
      "blocked word: debug")
check("obicna radnja nije blokirana", next(r for r in data["objects"] if r["action"] == "stoveMinor Cook")["mod_blocked"],
      None)
check("sva moguca stanja", data["states"]["Test_State"], {"now": ["Test_Broken"], "all": ["Test_Ok", "Test_Broken"]})
check("radnje na Simovima: sopstveni i drugi", sorted({r["target"] for r in data["sims"]}), ["other", "self"])
check("telefon", [r["action"] for r in data["phone"]], ["phone Call Chat"])
check("mikser je u izvestaju sa kategorijom",
      [(r["action"], r.get("category")) for r in data["sims"] if r["action"].startswith("mixer")],
      [("mixer social Hug", str(fg.FRIENDLY.guid64))])
check("korak ne prelazi 30 ms", data["stats"]["max_step_ms"] <= 30, True)
chunked = ticker.game_api.CoverageScan(fg.LUMI_SIM)
while not chunked.step(budget_seconds=0):
    pass
check("radi u delovima (jedan deo = nekoliko predmeta)", chunked.data["stats"]["steps"] > 3, True)

fg.FakeSim.test_super_affordance = real_test
fg.OBJECTS.remove(STOVE)
print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
