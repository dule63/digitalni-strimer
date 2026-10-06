"""lumi.catalog u laznoj igri: ne sme da pukne kad delova nema (Python 3.7)."""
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
fg.Manager.types = property(lambda self: dict(self.items))
fg.sims4.common = fg.module("sims4.common", get_available_packs=lambda: [types.SimpleNamespace(name="BASE_GAME")])
fg.FakeSim.potential_phone_interactions = lambda self, ctx: iter([fg.FakeAOP(fg.aff("phone_Call_Chat", 9900), self)])
fg.REGISTERED["lumi.catalog"](_connection=1)
print(fg.CONSOLE[-1])
data = json.load(open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_catalog.json"), encoding="utf-8"))
print("delovi:", sorted(k for k in data if k != "errors"), "| greske:", sorted(data["errors"]))
print("paketi:", data.get("packs"), "| vrste:", data["tuning"]["counts"], "| telefon:", data.get("phone"))
ok = data.get("packs") == ["BASE_GAME"] and data["phone"][0]["name"] == "phone_Call_Chat" and "RECIPE" in data["tuning"]["names"]
print("SVE PROLAZI" if ok else "IMA PADOVA")
