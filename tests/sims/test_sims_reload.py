"""lumi.reload: nova verzija moda bez izlaska iz igre (lazna igra, Python 3.7)."""

import os
import py_compile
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

import lumi_sims  # noqa: E402
from lumi_sims import ticker  # noqa: E402

ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom

print("\n== bez razvojne kopije ==")
fg.REGISTERED["lumi.reload"](_connection=1)
check("jasna poruka", fg.CONSOLE[-1].startswith("LUMI: nema nove verzije u"), True)

fg.Zone().on_loading_screen_animation_finished()
old_alarm = fg.ALARMS[-1]
old_ticker = ticker.TICKER
hook_before = fg.Zone.on_loading_screen_animation_finished

print("\n== nova verzija: ticker salje na 2.5 s ==")
dev = os.path.join(sims, "mod_data", "lumi_sims_dev", "lumi_sims")
shutil.copytree(os.path.join(REPO, "sims_mod", "dist", "pyc", "lumi_sims"), dev)
src = open(os.path.join(REPO, "sims_mod", "lumi_sims", "ticker.py"), encoding="utf-8").read()
changed = src.replace("SEND_EVERY_SECONDS = 2.5", "SEND_EVERY_SECONDS = 9.5")
assert changed != src
tmp_src = os.path.join(root, "ticker_new.py")
open(tmp_src, "w", encoding="utf-8").write(changed)
py_compile.compile(tmp_src, cfile=os.path.join(dev, "ticker.pyc"), doraise=True)

fg.CONSOLE.clear()
fg.REGISTERED["lumi.reload"](_connection=1)
check("ispis", fg.CONSOLE[-1].startswith("LUMI: nova verzija od") and "(7 modula)" in fg.CONSOLE[-1], True)
check("nov kod je aktivan", ticker.SEND_EVERY_SECONDS, 9.5)
check("stari tajmer ugasen", old_alarm.cancelled, True)
check("nov tajmer pokrenut", len(fg.ALARMS), 2)
check("nov TICKER objekat", ticker.TICKER is not old_ticker, True)
check("kuka na zonu nije duplirana", fg.Zone.on_loading_screen_animation_finished is hook_before, True)

print("\n== posle reload-a, putovanje koristi nov tajmer ==")
new_ticker = ticker.TICKER
fg.Zone().on_loading_screen_animation_finished()
check("jos jedan tajmer (nov TICKER)", len(fg.ALARMS), 3)
check("tajmer pripada novom TICKER-u", fg.ALARMS[-1].owner is new_ticker, True)
check("stari TICKER ostao ugasen", old_ticker._timer, None)

print("\n== komande i dalje rade ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.status"](_connection=1)
check("lumi.status", fg.CONSOLE[1], "Sim: Lumi Lovelace")

log_text = open(os.path.join(sims, "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
check("reload u logu", "lumi.reload: osvezeno log, game_api, people, snapshot, bridge, ticker, commands" in log_text, True)
from lumi_sims import reload as reload_module  # noqa: E402

files = {name[:-3] for name in os.listdir(os.path.join(REPO, "sims_mod", "lumi_sims")) if name.endswith(".py")}
check("svaki modul moda je na spisku za osvezavanje (osim __init__ i reload)",
      sorted(files - {"__init__", "reload"}), sorted(reload_module.ORDER))

print("\n== igra upaljena sa starim reload.py (bez people na spisku) ==")
from lumi_sims import people  # noqa: E402

full_order = reload_module.ORDER
reload_module.ORDER = tuple(name for name in full_order if name != "people")
del people.door_ids
fg.REGISTERED["lumi.reload"](_connection=1)
check("people je ipak osvezen", (hasattr(people, "door_ids"), hasattr(ticker.people, "door_ids")), (True, True))
reload_module.ORDER = full_order

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
