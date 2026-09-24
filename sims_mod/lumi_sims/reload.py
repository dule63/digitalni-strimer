"""lumi.reload - nova verzija moda bez izlaska iz igre.

Igra ucitava script modove samo pri pokretanju. Zato build.py --install pored
LumiSims.ts4script upise i iste .pyc fajlove u
Documents/Electronic Arts/The Sims 4/mod_data/lumi_sims_dev/lumi_sims/, a ova
komanda ih izvrsi u vec ucitane module - isti objekti, nov kod.

Kuka na ucitavanje zone i registracija komandi ostaju; tajmer se gasi i
pali sa novim kodom. Izmene u __init__.py i u samom reload.py i dalje traze
restart igre.
"""

import importlib.machinery
import os
import sys

from . import log

# Redosled je bitan: svaki modul vidi vec osvezene module pre sebe.
ORDER = ("log", "game_api", "snapshot", "bridge", "ticker", "commands")


def dev_folder():
    """.../The Sims 4/mod_data/lumi_sims_dev/lumi_sims (pored mod_logs)."""
    log_path = log.path()
    if not log_path:
        return None
    sims_root = os.path.dirname(os.path.dirname(log_path))
    return os.path.join(sims_root, "mod_data", "lumi_sims_dev", "lumi_sims")


def reload_all():
    """Vraca (uspelo, opis)."""
    folder = dev_folder()
    if folder is None or not os.path.isdir(folder):
        return False, "nema nove verzije u %s - pokreni build.py --install" % folder

    old_ticker = sys.modules.get("lumi_sims.ticker")
    if old_ticker is not None:
        old_ticker.TICKER.stop()

    reloaded, failed = [], []
    for name in ORDER:
        path = os.path.join(folder, name + ".pyc")
        full_name = "lumi_sims." + name
        module = sys.modules.get(full_name)
        if module is None or not os.path.exists(path):
            continue
        try:
            importlib.machinery.SourcelessFileLoader(full_name, path).exec_module(module)
            reloaded.append(name)
        except Exception:
            failed.append(name)
            log.exception("lumi.reload: modul %s nije osvezen.", name)

    ticker = sys.modules["lumi_sims.ticker"]
    game_api = sys.modules["lumi_sims.game_api"]
    if game_api.is_game_running():
        ticker.TICKER.start()

    stamp = os.path.getmtime(os.path.join(folder, "game_api.pyc"))
    import time

    built = time.strftime("%H:%M:%S", time.localtime(stamp))
    log.info("lumi.reload: osvezeno %s (verzija od %s)%s", ", ".join(reloaded), built,
             ("; NIJE: " + ", ".join(failed)) if failed else "")
    if failed:
        return False, "osvezeno %d, palo %d (%s) - vidi log" % (len(reloaded), len(failed), ", ".join(failed))
    return True, "nova verzija od %s ucitana (%d modula)" % (built, len(reloaded))
