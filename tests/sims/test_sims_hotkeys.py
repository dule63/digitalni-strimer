"""Precice za prekidac (src/simsbot/hotkeys.py) sa laznim Windows API-jem - bez prave tastature.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_hotkeys.py
"""

import logging
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hotkeys import PAUSE_HOTKEY, RESUME_HOTKEY, Hotkeys  # noqa: E402

logging.basicConfig(level=logging.CRITICAL)
ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


class FakeApi:
    """Lazni RegisterHotKey/GetMessage: odbija zadate precice i vraca zadate pritiske (id), pa None."""

    def __init__(self, presses, refuse=()):
        self.presses = list(presses)
        self.refuse = set(refuse)
        self.ids = {}

    def register(self, hotkey_id, mods, vk):
        combo = next(c for c, i in self.wanted.items() if i == hotkey_id)
        if combo in self.refuse:
            return False
        self.ids[hotkey_id] = (mods, vk)
        return True

    def next_hotkey(self):
        return self.presses.pop(0) if self.presses else None


print("\n== pritisci stizu do akcija ==")
calls = []
api = FakeApi(presses=[1, 2, 1, None])
hk = Hotkeys({PAUSE_HOTKEY: lambda: calls.append("pause"), RESUME_HOTKEY: lambda: calls.append("resume")}, api=api)
api.wanted = hk.ids
hk.run_blocking()
check("pritisci stizu redom", calls, ["pause", "resume", "pause"])
check("obe precice prijavljene", hk.registered, [PAUSE_HOTKEY, RESUME_HOTKEY])
check("Ctrl+Alt+P i Ctrl+Alt+R bez ponavljanja", sorted(api.ids.values()),
      [(0x4003, ord("P")), (0x4003, ord("R"))])

print("\n== zauzeta precica i pukla akcija ne ruse bota ==")
api = FakeApi(presses=[None], refuse={PAUSE_HOTKEY})
taken = Hotkeys({PAUSE_HOTKEY: lambda: None}, api=api)
api.wanted = taken.ids
taken.run_blocking()
check("zauzeta precica ne rusi bota", taken.registered, [])
api = FakeApi(presses=[1, 1, None])
seen = []


def boom():
    seen.append(1)
    raise RuntimeError("akcija pukla")


broken = Hotkeys({PAUSE_HOTKEY: boom}, api=api)
api.wanted = broken.ids
broken.run_blocking()
check("pukla akcija: petlja ide dalje", len(seen), 2)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
