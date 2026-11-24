"""LUMI-in chat mozak (src/brain.py): poziv Claude-u sa laznim klijentom, bez mreze i troska.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_chat.py
"""

import asyncio
import json
import sys
import tempfile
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

old_brain = Brain(api_key="test", model="claude-haiku-4-5")
old_brain.client = SimpleNamespace(messages=FakeMessages())
asyncio.run(old_brain.respond("mile", "lumi jel ti se svidja igra?", context))
# isti tokeni, 10x veca cena: 1000 * 1.00 + 20 * 5.00 + 3000 * 1.00 * 0.1 = 1400 -> $0.0014
check("usage_summary po ceni svog modela (Haiku 4.5)", old_brain.usage_summary().endswith("~$0.0014"), True)

print("\n== log poziva ==")
log_dir = Path(tempfile.mkdtemp(prefix="brain-log-"))
logged = Brain(api_key="test", log_dir=log_dir)
logged.client = SimpleNamespace(messages=FakeMessages())
asyncio.run(logged.respond("mile", "lumi jel ti se svidja igra?", context))
asyncio.run(logged.idle("ask chat a question", context, 95.0))
asyncio.run(logged.react("new follower: kuma", context))
files = list(log_dir.glob("brain-*.jsonl"))
rows = [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()] if files else []
check("jedan fajl, tri reda", (len(files), len(rows)), (1, 3))
check("vrste poziva", [r["kind"] for r in rows], ["reply", "idle", "event"])
check("tokeni: ulaz, izlaz, citanje, upis", rows[0]["tokens"], [1000, 20, 3000, 0])
check("model i duzina odgovora", (rows[0]["model"], rows[0]["chars"]), ("claude-haiku-5-5", len("Pa, ti ne pitaj.")))
check("polja reda", sorted(rows[0]), ["chars", "kind", "model", "ms", "tokens", "ts"])

print("\n== LUMI sme da preskoci poruku (SKIP) i zna sta je u igri ==")


class SayThis(FakeMessages):
    """Claude koji kaze zadati tekst."""

    def __init__(self, text):
        super().__init__()
        self.text = text

    async def create(self, **kwargs):
        response = await super().create(**kwargs)
        response.content = [SimpleNamespace(type="text", text=self.text)]
        return response


def run_respond(raw, game=""):
    picky = Brain(api_key="test", log_dir=skip_dir)
    picky.client = SimpleNamespace(messages=SayThis(raw))
    answer = asyncio.run(picky.respond("mile", "lumi jel ti se svidja igra?", context, game=game))
    return answer, picky.client.messages.calls[-1]


skip_dir = Path(tempfile.mkdtemp(prefix="brain-skip-"))
for raw in ("SKIP", "skip", "SKIP.", '"SKIP"', "SKIP - boring", "  Skip!  ", "SKIP: dull"):
    check("preskace: %r" % raw, run_respond(raw)[0], None)
for raw in ("**SKIP**", "`SKIP`", "SKIP\n\nThis repeats.", "SKIP.\nReason: boring", "SKIP (boring)", "SKIP boring",
            "(SKIP)", "“SKIP”", "SKIP;"):
    check("preskace i ovo: %r" % raw, run_respond(raw)[0], None)
check("rec skip u recenici nije preskakanje", run_respond("Skip school? Never.")[0], "Skip school? Never.")
check("skip na kraju recenice nije preskakanje", run_respond("Nobody gets to skip leg day.")[0], "Nobody gets to skip leg day.")
check("skipping je rec, ne preskakanje", run_respond("Skipping rope is cardio.")[0], "Skipping rope is cardio.")
_, call = run_respond("ok", game="In The Sims 4 you play Andrew Ivanov. Right now: Cook Mac and Cheese.")
check("opis igre ide u pitanje", "Andrew Ivanov" in call["messages"][0]["content"], True)
_, call = run_respond("ok")
check("bez igre pise da ne igra", "You are not playing a game right now." in call["messages"][0]["content"], True)
kinds = [json.loads(line)["kind"] for f in skip_dir.glob("brain-*.jsonl") for line in f.read_text(encoding="utf-8").splitlines()]
check("preskakanje se loguje kao reply-skip", kinds[:7], ["reply-skip"] * 7)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
