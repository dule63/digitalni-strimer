"""lumi.inspect: stanja predmeta (lazna igra, Python 3.7)."""
import json, os, shutil, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_game as fg

root = tempfile.mkdtemp()
mods = os.path.join(root, "The Sims 4", "Mods"); os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(fg.TS4SCRIPT, script)
sys.path.insert(0, script)
import lumi_sims  # noqa
from lumi_sims import ticker
ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"

# Tanjir sa stanjem svezine i statistikom, kao sto ocekujemo u igri.
Fresh = type("ObjectStateValue_Freshness_Spoiled", (), {})
State = type("ObjectState_Freshness", (), {})
Stat = type("commodity_Freshness", (), {"get_value": lambda self: -42.0})
plate = fg.GameObject(1400, "object_food_cereal", fg.pos(0.3, 0.3), [fg.aff("generic_consume_food", 7700)],
                      definition_name="Food_Cereal")
plate.state_component = types.SimpleNamespace(_states={State: Fresh})
plate.commodity_tracker = types.SimpleNamespace(get_all_commodities=lambda: [Stat()])
fg.OBJECTS.append(plate)
fg.REGISTERED["lumi.inspect"]("food", _connection=1)
print(fg.CONSOLE[-1])
log = open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
first = json.loads(next(l for l in log.splitlines() if "lumi.inspect" in l).split("lumi.inspect ", 1)[1])
print(json.dumps(first, indent=1)[:900])
ok = first["details"]["states"] == {"ObjectState_Freshness": "ObjectStateValue_Freshness_Spoiled"} and first["details"]["commodities"] == {"commodity_Freshness": -42.0}
fg.REGISTERED["lumi.inspect"]("fridge", _connection=1)
print(fg.CONSOLE[-1])
inspect_ok = "GRESKA" not in fg.CONSOLE[-1]

# lumi.break (proba posle strima 3.12.): u meniju nema "Break", a igra ima "Break Object (DEBUG)".
del fg.PUSHED[:]
wc = fg.GameObject(1401, "object_toilet", fg.pos(0.5, 0.5),
                   [fg.aff("toilet_Use", 7701), fg.aff("debug_BreakObject", 7702, user=False),
                    fg.aff("sink_Upgrade_BreakLess", 7703)])
fg.OBJECTS.append(wc)
fg.REGISTERED["lumi.break"]("toilet", _connection=1)
print(fg.CONSOLE[-1])
broke = ([name for name, target, _ in fg.PUSHED] == ["debug_BreakObject"] and fg.PUSHED[0][1] == 1401
         and "ZADATO" in fg.CONSOLE[-1])
fg.REGISTERED["lumi.break"]("nemapredmeta", _connection=1)
print(fg.CONSOLE[-1])
missing_ok = "nema predmeta" in fg.CONSOLE[-1]
print("SVE PROLAZI" if ok and inspect_ok and broke and missing_ok else "IMA PADOVA")
sys.exit(0 if ok and inspect_ok and broke and missing_ok else 1)
