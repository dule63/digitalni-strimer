"""LUMI Sims mod - most izmedju The Sims 4 i LUMI-inog Sims bota.

Igra ucitava ovaj paket iz LumiSims.ts4script (Python 3.7). Sve sto dira
igru je u game_api.py - kad patch igre nesto pokvari, popravlja se samo tamo.

Delovi su prilagodjeni iz Sims 4 Community Library (CC BY 4.0),
autor ColonolNutty: https://creativecommons.org/licenses/by/4.0/
"""

VERSION = "0.3.1"

from . import log  # noqa: E402

log.info("LUMI mod %s ucitan.", VERSION)

from . import commands  # noqa: E402,F401  - registruje lumi.* komande
from . import reload  # noqa: E402
from . import ticker  # noqa: E402

try:
    reload.load_newer_dev_copy()
except Exception:
    log.exception("Novija razvojna kopija nije ucitana - radi verzija iz Mods.")

try:
    ticker.install()
except Exception:
    log.exception("Tajmer nije instaliran - stanje se nece slati botu.")
