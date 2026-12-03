"""M3: lista mogucih radnji, zadavanje radnje, bot bira po pravilima.

Mod u laznoj igri (Python 3.7) + pravi Sims bot (Python 3.13).
Argumenti: <putanja do LumiSims.ts4script> <folder projekta>
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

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


# Bez argumenata: mod i repo iz ovog repoa.
ts4script = sys.argv[1] if len(sys.argv) > 1 else fg.TS4SCRIPT
repo = sys.argv[2] if len(sys.argv) > 2 else fg.REPO
logs_dir = os.path.join(repo, "logs")
before_logs = set(f for f in os.listdir(logs_dir) if f.startswith("sims-"))

# Zaostali test bot na istom portu (3.12.: proces od ranije) bi odgovarao umesto novog - ostali padovi su tada lazni.
import socket  # noqa: E402
with socket.socket() as _probe:
    check("port 18770 slobodan (nema zaostalog test bota)", _probe.connect_ex(("127.0.0.1", 18770)) == 0, False)
bot = subprocess.Popen(
    [os.path.join(repo, ".venv", "Scripts", "python.exe"), "-u", os.path.join(repo, "src", "sims_bot.py"), "--port", "18770", "--log-dir", tempfile.mkdtemp(prefix="simsbot-test-"), "--brain", "rules"],
    cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
)
bot_lines = []
threading.Thread(target=lambda: [bot_lines.append(l.rstrip()) for l in bot.stdout], daemon=True).start()
wait_until(lambda: any("slusa na" in l for l in bot_lines), timeout=30.0)   # bot ucitava tekstove igre ~10 s

root = tempfile.mkdtemp()
mods = os.path.join(root, "The Sims 4", "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(ts4script, script)
sys.path.insert(0, script)

import lumi_sims  # noqa: E402
from lumi_sims import ticker  # noqa: E402

# test ne sme da prica sa pravim botom na 8770
ticker.TICKER.bridge.url = "http://127.0.0.1:18770/v1/state"

check("verzija", lumi_sims.VERSION, "0.4.0")
check("nove komande", "lumi.options" in fg.REGISTERED and "lumi.do" in fg.REGISTERED, True)
fg.Zone().on_loading_screen_animation_finished()
alarm = fg.ALARMS[-1]
T = ticker.TICKER

print("\n== lumi.options: sta Sim sada moze ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.options"](_connection=1)
for line in fg.CONSOLE:
    print("      | " + line)
listed = [l.split(". ", 1)[1].split("  (")[0] for l in fg.CONSOLE if ". " in l and l.strip()[0].isdigit()]
check("najblize prvo; bez debug, skrivenih, dalekih, prozora za izbor, ekrana igre; iste lampe jednom",
      listed, ["lamp TurnOn", "fridge GrabSnack", "fridge Clean",
               "fridge GrabSnack PieMenu #1", "fridge GrabSnack PieMenu: Snack Chips",
               "fridge GrabSnack PieMenu: Snack Fruit", "tv WatchKids", "toilet Use Sitting", "bed Sleep"])
check("ime predmeta iz definicije", any("(fridgeCheap, 2.0m)" in l for l in fg.CONSOLE), True)
check("statistika: 8 u blizini, 5 razlicitih sa radnjama", fg.CONSOLE[0].startswith("Moguce radnje: 9 (predmeta u blizini 8, provereno 5"), True)

print("\n== lumi.do: rucno zadavanje ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.do"]("9", _connection=1)
check("ispis", fg.CONSOLE[-1], "LUMI: bed Sleep -> ZADATO (TestResult(True))")
check("igra dobila radnju na kraj reda", fg.PUSHED[-1], ("bed_Sleep", 102, "LAST"))
check("Sim sada spava", fg.LUMI_SIM.doing, "bed_Sleep")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.do"]("99", _connection=1)
check("nepostojeci broj", fg.CONSOLE[-1], "LUMI: prvo lumi.options, pa lumi.do <broj iz liste>.")

print("\n== uzina iz podmenija: igra dobija i izabranu uzinu ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.options"](_connection=1)
fg.REGISTERED["lumi.do"]("5", _connection=1)
check("ispis", fg.CONSOLE[-1], "LUMI: fridge GrabSnack PieMenu: Snack Chips -> ZADATO (TestResult(True))")
check("kao klik u podmeniju", fg.PUSHED[-1], ("fridge_GrabSnack_PieMenu", 101, "LAST", (9001,)))
fg.REGISTERED["lumi.do"]("7", _connection=1)
check("obicna radnja takodje ide kao stavka menija", fg.PUSHED[-1], ("tv_WatchKids", 104, "LAST", ()))

print("\n== bezbednost: bot ne moze da zada radnju van liste ==")
pushed = len(fg.PUSHED)
T._handle_reply({"ok": True, "action": {"id": "105:5041", "reason": "hak"}})  # daleki stereo
check("odbijeno", (T.last_action["ok"], T.last_action["result"]), (False, "radnja nije bila u ponudjenoj listi"))
check("igra nista nije dobila", len(fg.PUSHED), pushed)

print("\n== igra odbije u trenutku zadavanja ==")
fg.BLOCKED_BY_GAME.add(5031)
ok_, result = T.execute("104:5031:0")
check("odbijeno uz razlog", (ok_, result), (False, "igra ne dozvoljava: not tired enough"))
fg.BLOCKED_BY_GAME.discard(5031)

print("\n== bot bira po pravilima (glad 20%) ==")
ticker.SEND_EVERY_SECONDS = 0.05
fg.LUMI_SIM.doing = "sim-stand"
T.want_options = True
T.last_action = None
pushed = len(fg.PUSHED)
for _ in range(20):
    fg.REAL_ALARMS[-1].fire()  # deo liste radnji
    alarm.fire()
    time.sleep(0.15)
    if len(fg.PUSHED) > pushed:
        break
check("bot je zadao radnju", fg.PUSHED[pushed:pushed + 1], [("fridge_GrabSnack", 101, "LAST")])
check("bot ispisao odluku", wait_until(lambda: any("ODLUKA: fridge GrabSnack (fridgeCheap) - hunger 20%" in l for l in bot_lines)), True)
for _ in range(5):
    fg.REAL_ALARMS[-1].fire()
    alarm.fire()
    time.sleep(0.15)
check("bot dobio potvrdu", wait_until(lambda: any("-> fridge GrabSnack (fridgeCheap): Sim je krenuo" in l for l in bot_lines)), True)
check("dok jede, bot ne trazi listu", T.want_options, False)
check("bot ispisao moguce radnje", any(l.split("  ", 1)[-1].startswith("Moguce radnje: 9") for l in bot_lines), True)

print("\n== budjenje (prekid spavanja) ==")
fg.LUMI_SIM.doing = "bed_sleep"
ok_, result = T.cancel("sleep", "test")
check("probudjen", (ok_, result), (True, "prekinuto: bed sleep"))
check("kao klik na X u igri", fg.CANCELLED[-1], ("bed_sleep", "USER_CANCEL", "LUMI Sims bot"))
check("Sim sada stoji", fg.LUMI_SIM.doing, "sim-stand")
check("nista da se prekine", T.cancel("sleep")[0], False)
fg.LUMI_SIM.doing = "career_Work"
check("bot ne sme da prekine posao", T.cancel("work"), (False, "bot ne sme da prekine 'work'"))
check("posao i dalje traje", fg.LUMI_SIM.doing, "career_Work")
T._handle_reply({"ok": True, "action": {"cancel": "sleep", "reason": "dan je"}})
check("prekid preko odgovora bota", T.last_action["id"], "cancel:sleep")

print("\n== prekid zabave (TV) da bi Sim jeo ==")
T.offered["101:5001"] = "fridge GrabSnack (fridgeCheap)"
fg.LUMI_SIM.doing = "tv-watch-comedy"
n = len(fg.CANCELLED)
ok_, result = T.execute("101:5001", "glad", interrupt=True)
check("TV zaustavljen kao klik na X", fg.CANCELLED[n:], [("tv-watch-comedy", "USER_CANCEL", "LUMI Sims bot")])
check("uzina zadata", (ok_, result.endswith("(zaustavljeno: tv-watch-comedy)")), (True, True))

fg.LUMI_SIM.doing = "bed_sleep"
n = len(fg.CANCELLED)
T.execute("101:5001", "glad", interrupt=True)
check("spavanje se NE prekida ni kad bot trazi", fg.CANCELLED[n:], [])

print("\n== ista radnja dvaput u redu ==")
fg.LUMI_SIM.doing = "sim-stand"
pushed = len(fg.PUSHED)
fg.FakeSim.queue = [fg.types.SimpleNamespace(guid64=5001)]
ok_, result = T.execute("101:5001", "glad")
check("ne dodaje duplikat", (ok_, result, len(fg.PUSHED)), (True, "vec radi ili ceka u redu", pushed))
fg.FakeSim.queue = []

print("\n--- izlaz bota ---")
for line in bot_lines:
    print("   " + line)
bot.terminate()
bot.wait(5)
for f in os.listdir(logs_dir):
    if f.startswith("sims-") and f not in before_logs:
        os.remove(os.path.join(logs_dir, f))

log_text = open(os.path.join(root, "The Sims 4", "mod_logs", "lumi_sims.log"), encoding="utf-8").read()
check("radnje u logu igre", "Radnja fridge GrabSnack (fridgeCheap) ZADATA" in log_text, True)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
