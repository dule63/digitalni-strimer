"""Mod javlja vestine i pozar (lazna igra, Python 3.7)."""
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
from lumi_sims import snapshot, ticker  # noqa: E402

ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"


class Stat:
    def __init__(self, name, level):
        self.stat_type = type(name, (), {})
        self.level = level

    def get_user_value(self):
        return self.level


print("\n== vestine ==")
snap = snapshot.build()
check("bez vestina: prazno, bez greske", (snap.get("skills"), snap["errors"]), ({}, []))
fg.LUMI_SIM.all_skills = lambda: iter([Stat("statistic_Skill_AdultMajor_HomestyleCooking", 2),
                                       Stat("statistic_Skill_AdultMajor_Logic", 0),
                                       Stat("statistic_Skill_Child_Mental", 4)])
check("nivoi od 1", snapshot.build().get("skills"), {"HomestyleCooking": 2, "Child_Mental".replace("_", ""): 4})
del fg.LUMI_SIM.all_skills
fg.LUMI_SIM.commodity_tracker = [types.SimpleNamespace(is_skill=True, stat_type=type("statistic_Skill_AdultMajor_Charisma", (), {}),
                                                       get_user_value=lambda: 3),
                                 types.SimpleNamespace(is_skill=False, stat_type=type("commodity_Hunger", (), {}),
                                                       get_user_value=lambda: 50)]
check("rezerva: commodity_tracker", snapshot.build().get("skills"), {"Charisma": 3})

print("\n== pozar ==")
check("nema vatre", snapshot.build().get("fire"), 0)
Fire = type("Fire", (fg.GameObject,), {})
burning = fg.GameObject(901, "fire", fg.pos(2, 0), [])
burning.__class__ = type("fire", (Fire,), {})  # kao u igri: podesena klasa izvedena iz Fire
fg.OBJECTS.append(burning)
snap = snapshot.build()
check("vatra na sporetu", snap.get("fire"), 1)
check("u lumi.status", "POZAR: gori (1)" in snapshot.describe(snap), True)
fg.OBJECTS.remove(burning)
check("ugasena", snapshot.build().get("fire"), 0)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
