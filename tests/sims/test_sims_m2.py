"""M2: mod (lazna igra, Python 3.7) salje stanje pravom Sims botu (Python 3.13).

Argumenti: <putanja do LumiSims.ts4script> <folder projekta>
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_game as fg  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def wait_until(fn, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.05)
    return False


def post(path, body, headers):
    req = Request("http://127.0.0.1:18770" + path, data=body, method="POST", headers=headers)
    try:
        with urlopen(req, timeout=3) as r:
            return r.status
    except HTTPError as e:
        return e.code


# Bez argumenata: mod i repo iz ovog repoa.
ts4script = sys.argv[1] if len(sys.argv) > 1 else fg.TS4SCRIPT
repo = sys.argv[2] if len(sys.argv) > 2 else fg.REPO
logs_dir = os.path.join(repo, "logs")
before_logs = set(f for f in os.listdir(logs_dir) if f.startswith("sims-")) if os.path.isdir(logs_dir) else set()

# ---- pokreni pravog Sims bota
# Zaostali test bot na istom portu (3.12.: proces od ranije) bi odgovarao umesto novog - ostali padovi su tada lazni.
import socket  # noqa: E402
with socket.socket() as _probe:
    check("port 18770 slobodan (nema zaostalog test bota)", _probe.connect_ex(("127.0.0.1", 18770)) == 0, False)
bot = subprocess.Popen(
    [os.path.join(repo, ".venv", "Scripts", "python.exe"), "-u", os.path.join(repo, "src", "sims_bot.py"), "--port", "18770", "--log-dir", tempfile.mkdtemp(prefix="simsbot-test-"), "--brain", "rules"],
    cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
)
bot_lines = []


def read_bot():
    import threading

    def pump():
        for line in bot.stdout:
            bot_lines.append(line.rstrip())
    threading.Thread(target=pump, daemon=True).start()


read_bot()
# Bot pri pokretanju ucita ~58 000 tekstova igre (cache/), sto traje ~10 s.
check("bot se pokrenuo", wait_until(lambda: any("slusa na 127.0.0.1:18770" in l for l in bot_lines), timeout=30.0), True)

print("\n== zastita servera ==")
good = {"Content-Type": "application/json", "X-Lumi-Sims": "1"}
check("bez zaglavlja -> 403", post("/v1/state", b"{}", {"Content-Type": "application/json"}), 403)
check("pogresna putanja -> 404", post("/v1/x", b"{}", good), 404)
check("los JSON -> 400", post("/v1/state", b"{nije json", good), 400)
check("prevelik -> 413", post("/v1/state", b"{}", dict(good, **{"Content-Length": "999999999"})), 413)

# ---- ucitaj mod kao igra
root = tempfile.mkdtemp()
mods = os.path.join(root, "The Sims 4", "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(ts4script, script)
sys.path.insert(0, script)

print("\n== ucitavanje ==")
import lumi_sims  # noqa: E402
from lumi_sims import ticker  # noqa: E402

# test ne sme da prica sa pravim botom na 8770
ticker.TICKER.bridge.url = "http://127.0.0.1:18770/v1/state"

check("verzija", lumi_sims.VERSION, "0.4.0")
check("komande", sorted(fg.REGISTERED), ["lumi.bot", "lumi.break", "lumi.camera", "lumi.catalog", "lumi.coverage", "lumi.do", "lumi.inspect", "lumi.options", "lumi.pause", "lumi.ping", "lumi.reload", "lumi.resume", "lumi.status", "lumi.window", "lumi.world"])
check("pre ucitavanja sejva nema tajmera", len(fg.ALARMS), 0)

print("\n== ucitan sejv ==")
check("originalna funkcija igre i dalje vraca svoje", fg.Zone().on_loading_screen_animation_finished(), "zone-ok")
check("tajmer pokrenut", len(fg.ALARMS), 1)
alarm = fg.ALARMS[0]
check("ponavlja se, 1 minut u igri", (alarm.repeating, alarm.span), (True, ("sim_minutes", 1)))

print("\n== slanje botu ==")
scan_alarm = fg.REAL_ALARMS[-1]  # lista radnji se pravi na tajmeru po stvarnom vremenu
for _ in range(5):
    scan_alarm.fire()
check("lista gotova pre slanja", ticker.TICKER._ready is not None, True)
t0 = time.time()
alarm.fire()
check("tik ne ceka mrezu", time.time() - t0 < 0.05, True)
bridge = ticker.TICKER.bridge
check("povezan", wait_until(lambda: bridge.connected is True), True)
reply = bridge.take_reply()
check("odgovor bota", (reply["ok"], reply["action"]["reason"]), (True, "hunger 20% (prekida zabavu)"))
check("bot javio vezu", wait_until(lambda: any("Igra je povezana (mod 0.4.0)" in l for l in bot_lines)), True)
check("bot ispisao Sima", wait_until(lambda: any("Lumi Lovelace | Happy 2/3" in l for l in bot_lines)), True)

sent = bridge.sent
alarm.fire()
time.sleep(0.3)
check("odmah posle - ne salje (5 s razmak)", bridge.sent, sent)

ticker.SEND_EVERY_SECONDS = 0.05
fg.LUMI_SIM.doing = "fridge_GrabSnack"
time.sleep(0.1)
alarm.fire()
check("promena stigla do bota", wait_until(lambda: any("radi: fridge GrabSnack" in l for l in bot_lines)), True)

print("\n== komande ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.bot"](_connection=1)
check("lumi.bot", fg.CONSOLE[0], "Sims bot: povezan")
fg.REGISTERED["lumi.pause"](_connection=1)
sent = bridge.sent
time.sleep(0.1)
alarm.fire()
time.sleep(0.3)
check("pauzirano - ne salje", bridge.sent, sent)
fg.REGISTERED["lumi.resume"](_connection=1)
time.sleep(0.1)
alarm.fire()
check("nastavljeno - salje", wait_until(lambda: bridge.sent == sent + 1), True)

print("\n== putovanje na drugi lot ==")
fg.Zone().on_loading_screen_animation_finished()
check("stari tajmer ugasen", alarm.cancelled, True)
check("nov tajmer", len(fg.ALARMS), 2)
alarm = fg.ALARMS[1]

print("\n== bot ugasen usred igre ==")
bot.terminate()
bot.wait(5)
time.sleep(0.1)
t0 = time.time()
alarm.fire()
check("igra i dalje ne ceka", time.time() - t0 < 0.05, True)
check("mod primetio", wait_until(lambda: bridge.connected is False), True)
fg.CONSOLE.clear()
fg.REGISTERED["lumi.bot"](_connection=1)
check("lumi.bot javlja", fg.CONSOLE[0].startswith("Sims bot: NIJE dostupan"), True)

print("\n== log igre ==")
log_text = open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
check("tajmer u logu", "Tajmer pokrenut" in log_text, True)
check("veza u logu", "Povezan sa Sims botom" in log_text, True)
check("prekid u logu", "Sims bot nije dostupan" in log_text, True)

print("\n--- izlaz bota ---")
for line in bot_lines:
    print("   " + line)

# lazni podaci ne ostaju u pravim logovima
for f in os.listdir(logs_dir):
    if f.startswith("sims-") and f not in before_logs:
        os.remove(os.path.join(logs_dir, f))

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
