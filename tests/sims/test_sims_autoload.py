"""Pri pokretanju igre mod sam ucita noviju razvojnu kopiju (lazna igra, Python 3.7).

Svaki slucaj u posebnom procesu - igra ucitava mod jednom po pokretanju.
    py -3.7 test_sims_autoload.py
"""

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST = os.path.join(REPO, "sims_mod", "dist")
MARKER = "SEND_EVERY_SECONDS = 9.5"


def prepare(case):
    """Mods + razvojna kopija sa izmenjenim tickerom (salje na 2.5 s umesto 5)."""
    root = tempfile.mkdtemp()
    sims = os.path.join(root, "The Sims 4")
    mods = os.path.join(sims, "Mods")
    os.makedirs(mods)
    script = os.path.join(mods, "LumiSims.ts4script")
    shutil.copy2(os.path.join(DIST, "LumiSims.ts4script"), script)
    if case == "bez kopije":
        return sims, script

    dev = os.path.join(sims, "mod_data", "lumi_sims_dev", "lumi_sims")
    shutil.copytree(os.path.join(DIST, "pyc", "lumi_sims"), dev)  # copy2 - cuva vremena kao build.py
    built_ticker = os.path.getmtime(os.path.join(dev, "ticker.pyc"))
    src = open(os.path.join(REPO, "sims_mod", "lumi_sims", "ticker.py"), encoding="utf-8").read()
    changed = src.replace("SEND_EVERY_SECONDS = 2.5", MARKER)
    assert changed != src
    tmp = os.path.join(root, "ticker_new.py")
    open(tmp, "w", encoding="utf-8").write(changed)
    py_compile.compile(tmp, cfile=os.path.join(dev, "ticker.pyc"), doraise=True)

    archive = os.path.getmtime(script)
    if case == "isti build":  # --install sa zatvorenom igrom: vremena kao iz build.py
        os.utime(os.path.join(dev, "ticker.pyc"), (built_ticker, built_ticker))
    elif case == "starija kopija":
        for name in os.listdir(dev):
            os.utime(os.path.join(dev, name), (archive - 3600, archive - 3600))
    elif case == "novija kopija":  # --install dok je igra bila otvorena
        for name in os.listdir(dev):
            os.utime(os.path.join(dev, name), (archive + 600, archive + 600))
    return sims, script


def child(sims, script):
    """Kao igra: ucita mod iz glavnog menija, pa ucita sejv."""
    sys.path.insert(0, HERE)
    import fake_game as fg

    zone = fg.GAME["zone"]
    fg.GAME["zone"] = None  # glavni meni - sejv jos nije ucitan
    sys.path.insert(0, script)
    import lumi_sims
    from lumi_sims import ticker

    ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
    alarms_at_start = len(fg.ALARMS)

    fg.GAME["zone"] = zone
    fg.Zone().on_loading_screen_animation_finished()
    fg.CONSOLE.clear()
    fg.REGISTERED["lumi.status"](_connection=1)

    log_text = open(os.path.join(sims, "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
    print("RESULT", {
        "version": lumi_sims.VERSION,
        "send_every": ticker.SEND_EVERY_SECONDS,
        "alarms_at_start": alarms_at_start,
        "alarms_after_zone": len(fg.ALARMS),
        "alarm_owner_is_ticker": bool(fg.ALARMS) and fg.ALARMS[-1].owner is ticker.TICKER,
        "status_ok": fg.CONSOLE[1:2] == ["Sim: Lumi Lovelace"],
        "log_says_newer": "je novija od LumiSims.ts4script (" in log_text,
        "log_reloaded": "lumi.reload: osvezeno log, game_api, people, snapshot, bridge, ticker, commands" in log_text,
        "log_errors": log_text.count("ERROR"),
    })


EXPECT = {
    "bez kopije": {"send_every": 2.5, "log_says_newer": False},
    "isti build": {"send_every": 2.5, "log_says_newer": False},
    "starija kopija": {"send_every": 2.5, "log_says_newer": False},
    "novija kopija": {"send_every": 9.5, "log_says_newer": True, "log_reloaded": True},
}
COMMON = {"version": "0.4.0", "alarms_at_start": 0, "alarms_after_zone": 1,
          "alarm_owner_is_ticker": True, "status_ok": True, "log_errors": 0}


def main():
    ok = True
    for case, expect in EXPECT.items():
        sims, script = prepare(case)
        out = subprocess.run([sys.executable, __file__, "--child", sims, script],
                             capture_output=True, text=True)
        line = next((l for l in out.stdout.splitlines() if l.startswith("RESULT ")), None)
        print("\n== %s ==" % case)
        if line is None:
            ok = False
            print("  FAIL nema rezultata\n" + out.stdout[-1500:] + out.stderr[-1500:])
            continue
        got = eval(line[len("RESULT "):])
        for key, want in dict(COMMON, **expect).items():
            passed = got.get(key) == want
            ok = ok and passed
            print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", key, got.get(key),
                                     "" if passed else " (ocekivano %r)" % (want,)))
    print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
    return ok


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        child(sys.argv[2], sys.argv[3])
    else:
        sys.exit(0 if main() else 1)
