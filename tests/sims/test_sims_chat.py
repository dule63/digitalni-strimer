"""LUMI-in chat mozak (src/brain.py): poziv Claude-u sa laznim klijentom, bez mreze i troska.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_chat.py
"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from brain import Brain  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


class FakeMessages:
    """Claude koji odgovara ono sto test zada."""

    def __init__(self):
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking="hmm"), SimpleNamespace(type="text", text="Pa, ti ne pitaj.")],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=20, cache_read_input_tokens=3000,
                                  cache_creation_input_tokens=None))


brain = Brain(api_key="test")
fake = FakeMessages()
brain.client = SimpleNamespace(messages=fake)
context = [SimpleNamespace(user="mile", text="lumi jel ti se svidja igra?")]

print("\n== odgovor na poruku ==")
answer = asyncio.run(brain.respond("mile", "lumi jel ti se svidja igra?", context))
call = fake.calls[0]
check("model", call["model"], "claude-haiku-5-5")
check("sistem je jedan kesiran blok", (len(call["system"]), call["system"][0]["type"], call["system"][0]["cache_control"]),
      (1, "text", {"type": "ephemeral"}))
check("sistem je LUMI iz persona/streamer.md", call["system"][0]["text"] == brain.persona.text(), True)
check("razmisljanje je iskljuceno", call["thinking"], {"type": "disabled"})
check("tekst iz text bloka, i kad ispred stoji thinking blok", answer, "Pa, ti ne pitaj.")

print("\n== trosak ==")
check("brojaci (kes citanje, upis je None = 0)", (brain.calls, brain.input_tokens, brain.output_tokens,
                                                  brain.cache_read_tokens, brain.cache_write_tokens), (1, 1000, 20, 3000, 0))
# 1000 * 0.10 + 20 * 0.50 + 3000 * 0.10 * 0.1 = 100 + 10 + 30 = 140 -> $0.000140
check("usage_summary", brain.usage_summary(),
      "1 poziva, 1000 ulaznih + 20 izlaznih tokena (kes: 3000 procitano, 0 upisano), ~$0.0001")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
