"""lumi.reload - nova verzija moda bez izlaska iz igre.

Igra ucitava script modove samo pri pokretanju. Zato build.py --install pored
LumiSims.ts4script upise i iste .pyc fajlove u
Documents/Electronic Arts/The Sims 4/mod_data/lumi_sims_dev/lumi_sims/, a ova
komanda ih izvrsi u vec ucitane module - isti objekti, nov kod.

Kuka na ucitavanje zone i registracija komandi ostaju; tajmer se gasi i
pali sa novim kodom. Izmene u __init__.py i u samom reload.py i dalje traze
restart igre.

Pri pokretanju igre se isto desi samo od sebe ako je razvojna kopija novija
od LumiSims.ts4script (build.py je radio dok je igra bila otvorena) - inace
bi igra radila sa starom verzijom dok neko ne ukuca lumi.reload.
"""

import importlib.machinery
import os
import sys

from . import log

# Redosled je bitan: svaki modul vidi vec osvezene module pre sebe.
ORDER = ("log", "game_api", "people", "snapshot", "bridge", "ticker", "commands")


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


def _archive_time():
    """Vreme fajla LumiSims.ts4script iz koga je igra ucitala mod, ili None."""
    # __file__ je npr. ...\Mods\LumiSims.ts4script\lumi_sims\reload.pyc
    archive = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isfile(archive):
        return None
    return os.path.getmtime(archive)


def _dev_time(folder):
    stamps = [os.path.getmtime(os.path.join(folder, name))
              for name in os.listdir(folder) if name.endswith(".pyc")]
    return max(stamps) if stamps else None


def load_newer_dev_copy():
    """Pri pokretanju igre: ucitaj razvojnu kopiju ako je novija od LumiSims.ts4script.

    build.py pravi oba fajla odjednom, a .pyc fajlove pre arhive - pa je kopija
    novija samo kad je --install radio dok je igra bila otvorena.
    """
    folder = dev_folder()
    if folder is None or not os.path.isdir(folder):
        return
    archive_time = _archive_time()
    dev_time = _dev_time(folder)
    if archive_time is None or dev_time is None or dev_time <= archive_time:
        return

    import time

    log.info("Razvojna kopija (%s) je novija od LumiSims.ts4script (%s) - ucitavam nju.",
             time.strftime("%d.%m. %H:%M:%S", time.localtime(dev_time)),
             time.strftime("%d.%m. %H:%M:%S", time.localtime(archive_time)))
    reload_all()
