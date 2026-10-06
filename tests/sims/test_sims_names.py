"""Mod salje kljuceve imena (radnja, predmet, stavka podmenija) - lazna igra, Python 3.7."""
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
from lumi_sims import game_api, ticker  # noqa: E402

ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"

# Ime radnje (display_name) i ime predmeta iz kataloga, kao u igri.
fg.AFFORDANCES[5001].display_name = fg.loc(0xABC)
fg.TV.catalog_name = 0x7777  # GameObject.catalog_name, kao u igri
fg.FRIDGE.definition.catalog_name_key = 0xF00D  # rezerva: preko definicije


# Podmeni kao u igri: za svaki red posebna proxy radnja sa picker_row_data.
def proxy_menu(cls, target, context):
    for recipe_id, key in ((9001, 0xBEEF), (9002, 0xCAFE)):
        row = types.SimpleNamespace(name=fg.LocalizedString(key), tag=fg.RECIPES[recipe_id])
        proxy = type("_PickerPieMenuProxyInteraction", (cls,), {"picker_row_data": row})
        yield fg.FakeAOP(proxy, target)


cook = fg.menu_aff("fridge_Cook_PieMenu", 5099, proxy_menu, base=fg.PickerSuperInteraction)
cook.display_name = fg.loc(0x777)
fg.FRIDGE._super_affordances = tuple(fg.FRIDGE._super_affordances) + fg.register(cook)

options, _ = game_api.available_actions(fg.LUMI_SIM)
by_action = {o["action"]: o for o in options}
snack = by_action.get("fridge GrabSnack")
check("kljuc imena radnje", (snack or {}).get("name_key"), "0x00000ABC")
check("kljuc imena predmeta (rezerva preko definicije)", (snack or {}).get("object_key"), "0x0000F00D")
cooked = [o for o in options if o["action"].startswith("fridge Cook PieMenu")]
check("stavke podmenija imaju ime recepta", [o["action"] for o in cooked],
      ["fridge Cook PieMenu: Snack Chips", "fridge Cook PieMenu: Snack Fruit"])
check("i kljuc imena stavke", [o.get("choice_key") for o in cooked], ["0x0000BEEF", "0x0000CAFE"])
check("radnja bez imena nema kljuc", "name_key" in by_action.get("tv WatchKids", {}), False)
lamp = next(o for o in options if o["action"] == "lamp TurnOn")
check("predmet bez kljuca iz kataloga", "object_key" in lamp, False)
tv = next(o for o in options if o["object"].startswith("tv"))
check("kljuc imena predmeta (catalog_name)", tv.get("object_key"), "0x00007777")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
