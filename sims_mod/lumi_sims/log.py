"""Log fajl moda: Documents/Electronic Arts/The Sims 4/mod_logs/lumi_sims.log

Igra ne prikazuje greske script modova, pa je ovaj fajl jedini nacin da se
vidi sta se desilo u igri. Log nikad ne sme da obori mod - greske se gutaju.
"""

import os
import time
import traceback

MAX_BYTES = 1024 * 1024  # preko ovoga se fajl prazni


def _log_path():
    # __file__ je unutar .ts4script arhive, npr.
    # ...\The Sims 4\Mods\LumiSims.ts4script\lumi_sims\log.pyc
    here = os.path.dirname(os.path.abspath(__file__))
    before, sep, _ = here.partition(os.sep + "Mods" + os.sep)
    if not sep:
        return None
    return os.path.join(before, "mod_logs", "lumi_sims.log")


_PATH = _log_path()


def _write(level, message):
    if _PATH is None:
        return
    try:
        os.makedirs(os.path.dirname(_PATH), exist_ok=True)
        if os.path.exists(_PATH) and os.path.getsize(_PATH) > MAX_BYTES:
            os.remove(_PATH)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(_PATH, "a", encoding="utf-8") as fh:
            fh.write("%s  %s  %s\n" % (stamp, level, message))
    except Exception:
        pass


def info(message, *args):
    _write("INFO ", message % args if args else message)


def error(message, *args):
    _write("ERROR", message % args if args else message)


def exception(message, *args):
    """Kao error, uz ceo traceback trenutne greske."""
    _write("ERROR", (message % args if args else message) + "\n" + traceback.format_exc())


def path():
    return _PATH
