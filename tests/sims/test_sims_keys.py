"""Tastatura (dan D): KeyLead bira tastere za brzinu i pauzu, proverava ih iz stanja i prelazi na mod kao rezervu.

Lazne ruke i lazan sat: nista ne pritiska pravu tastaturu.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_keys.py
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot import key_lead  # noqa: E402
from simsbot.hands.windows import Outcome  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


class FakeKeyHands:
    """start_keys pamti tastere i odmah javlja ishod (ili ga drzi za kasnije)."""

    def __init__(self, result=None, later=False):
        self.pressed, self.reads, self.later, self.waiting = [], [], later, []
        self.result = result or Outcome(True, "tasteri")
        self.is_busy = False

    def start_keys(self, keys, done, read_seconds=0.0):
        self.pressed += list(keys)
        self.reads.append(read_seconds)
        if self.later:
            self.waiting.append(done)
        else:
            done(self.result)

    def busy(self):
        return self.is_busy


NOW = [100.0]


def lead(hands=None, stopped=None):
    hands = hands or FakeKeyHands()
    return key_lead.KeyLead(hands, clock=lambda: NOW[0], stopped=stopped), hands


def st(speed, held=None, running=True):
    state = {"game_running": running, "speed": speed}
    if held:
        state["held"] = held
    return state


HOLD = "LUMI is not answering, so the game is paused."

print("\n== brzina tasterom ==")
keys, hands = lead()
reply = keys.on_state(st("SPEED2"), "SPEED3", None)
check("SPEED2 -> zeli SPEED3: taster 3, odgovor bez speed", (hands.pressed, reply), (["3"], {"keys": True}))
NOW[0] += 1
keys.on_state(st("SPEED3"), "SPEED3", None)
NOW[0] += 1
keys.on_state(st("SPEED3"), "SPEED2", None)
check("promena pre 5 s: ceka", hands.pressed, ["3"])
NOW[0] += 5
keys.on_state(st("SPEED3"), "SPEED2", None)
check("posle 5 s: taster 2", hands.pressed, ["3", "2"])
# Proba 29.11. 16:51: taster je cekao iza posla ruku i dva puta se brojao kao neuspeh -> 300 s rezerve moda.
keys, hands = lead()
hands.is_busy = True
keys.on_state(st("SPEED3"), "SPEED2", None)
check("ruke rade: brzina se ne pritiska", hands.pressed, [])
hands.is_busy = False
keys.on_state(st("SPEED3"), "SPEED2", None)
hands.is_busy = True
for _ in range(6):
    NOW[0] += 10
    keys.on_state(st("SPEED3"), "SPEED2", None)
check("pritisak ceka iza posla ruku 60 s: nema rezerve ni novog pritiska", (hands.pressed, keys.fails, keys._fallback_until > NOW[0]),
      (["2"], 0, False))
hands.is_busy = False
NOW[0] += 1
keys.on_state(st("SPEED2"), "SPEED2", None)
check("posle posla ruku brzina stigla: bez neuspeha", (keys.fails, keys._expect), (0, None))
keys, hands = lead()
keys.on_state(st("PAUSED"), "SPEED2", None)
check("igra pauzirana (igrac), zeli SPEED2: nista", hands.pressed, [])
keys.on_state(st("SUPER_SPEED3"), "SPEED3", None)
check("SUPER_SPEED3, zeli SPEED3: nista", hands.pressed, [])
keys.on_state(st(None), "SPEED2", None)
keys.on_state(st("NORMAL", running=False), "SPEED2", None)
check("bez brzine ili igra ne tece: nista", hands.pressed, [])
keys, hands = lead()
keys.on_state(st("NORMAL"), "SPEED2", None)
NOW[0] += 1
keys.on_state(st("NORMAL"), None, None)
check("want None = isto kao prosli put; ceka se provera, nema novog pritiska", hands.pressed, ["2"])

print("\n== pauza dok LUMI ne odgovara ==")
keys, hands = lead()
reply = keys.on_state(st("SPEED2"), "SPEED2", HOLD)
check("hold, igra tece: taster p; odgovor ima hold i keys", (hands.pressed, reply), (["p"], {"keys": True, "hold": HOLD}))
NOW[0] += 1
keys.on_state(st("PAUSED", held="lumi"), None, HOLD)
check("pauza potvrdjena: nema novih tastera", hands.pressed, ["p"])
NOW[0] += 10
keys.on_state(st("PAUSED", held="lumi"), "SPEED2", None)
check("held=lumi, hold nestao: taster 2", hands.pressed, ["p", "2"])
keys, hands = lead()
keys.on_state(st("PAUSED", held="lumi"), None, None)
check("novi KeyLead (restart), held=lumi, bez hold: taster 2", hands.pressed, ["2"])
keys, hands = lead()
keys.on_state(st("PAUSED", held="lumi"), "SPEED2", HOLD)
NOW[0] += 10
keys.on_state(st("NORMAL"), "SPEED2", HOLD)
check("igrac pustio dok hold traje: ne pauzira ponovo", hands.pressed, [])
keys.on_state(st("NORMAL"), "SPEED2", None)
NOW[0] += 10
keys.on_state(st("SPEED2"), "SPEED2", HOLD)
check("posle oporavka nov prekid: opet p", hands.pressed[-1:], ["p"])

print("\n== rezerva: mod ==")
keys, hands = lead()
for _ in range(2):
    keys.on_state(st("SPEED2"), "SPEED3", None)
    NOW[0] += key_lead.KEY_CHECK_SECONDS + 0.1
reply = keys.on_state(st("SPEED2"), "SPEED3", None)
check("dva neuspeha: rezerva -> odgovor ima speed, nema keys", reply, {"speed": "SPEED3"})
reply = keys.on_state(st("PAUSED", held="lumi"), "SPEED3", None)
check("rezerva, pauzirano zbog LUMI, ona se vratila: unpause", reply, {"speed": "SPEED3", "unpause": "SPEED3"})
check("rezerva sa hold: hold ide modu", keys.on_state(st("SPEED2"), "SPEED2", HOLD), {"speed": "SPEED2", "hold": HOLD})
NOW[0] += key_lead.KEY_FALLBACK_SECONDS + 1
before = len(hands.pressed)
reply = keys.on_state(st("SPEED2"), "SPEED3", None)
check("posle KEY_FALLBACK_SECONDS: opet tasteri", (reply, hands.pressed[before:]), ({"keys": True}, ["3"]))
keys, hands = lead(FakeKeyHands(Outcome(False, "igrac koristi mis", stopped=True)))
keys.on_state(st("SPEED2"), "SPEED3", None)
NOW[0] += 0.1
keys.on_state(st("SPEED2"), "SPEED3", None)
NOW[0] += 0.1
reply = keys.on_state(st("SPEED2"), "SPEED3", None)
check("ruke stale (stopped) se racuna kao neuspeh", reply, {"speed": "SPEED3"})

print("\n== prekidac korisnika ==")
stop = [True]
keys, hands = lead(stopped=lambda: stop[0])
for _ in range(3):
    keys.on_state(st("SPEED2"), "SPEED3", None)
    NOW[0] += key_lead.KEY_CHECK_SECONDS + 0.1
check("prekidac korisnika: nijedan taster, nijedan neuspeh", (hands.pressed, keys.fails), ([], 0))

print("\n== paneli (dan D) ==")
keys, hands = lead()
keys.look("skills")
low, high = key_lead.PANEL_READ_SECONDS
check("look skills: taster l pa read_seconds u (1.2, 2.5)", (hands.pressed, low <= hands.reads[-1] <= high), (["l"], True))
keys.on_state(st("SPEED2"), "SPEED2", None)
NOW[0] += 2.9
keys.on_state(st("SPEED2"), "SPEED2", None)
check("pre 3 s: jos nema vracanja", hands.pressed, ["l"])
NOW[0] += 5.2
keys.on_state(st("SPEED2"), "SPEED2", None)
check("posle radnje 3-8 s: taster o", hands.pressed, ["l", "o"])
keys, hands = lead()
keys.look("needs")
NOW[0] += 9
keys.on_state(st("SPEED2"), "SPEED2", None)
check("look needs: nema vracanja", hands.pressed, ["o"])
keys.look("nepostoji")
check("nepoznat panel: nista", hands.pressed, ["o"])

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
