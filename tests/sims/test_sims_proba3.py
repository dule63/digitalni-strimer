"""Proba 3.12. (bez glasa): prava stanja iz igre (tests/sims/data/proba-2026-12-03.json), bez igre, mreze i troska.

Sta je na probi poslo naopako i ostaje ovde kao test:
- 15:08, zabava 0 i WC 25: LUMI je dobila samo zabavu - "phone, then a game, then the toilet".
- 16:00, zabava 7: telefon 4 puta za 40 s (igrica traje ~10 min igre), i telefon umesto knjige.
- 19:21, jelo se spusta na pult posle kuvanja: pitanje o gladi, izabran i cips.
- 07:52, skola za 7 min: jedina ponuda je bila tanjir; Sim je otisao u skolu, mod: "Sim nije na lotu".
- Brojke: "Charisma 1", "Homestyle Cooking at 2", "at 98 on the relationships panel", "Bladder's at a quarter",
  "energy is in the basement"; 3 cela poteza izbacena zbog brojke (cutala).
- Tisina: "New house rule" 7 puta, tost 3 puta, 8 recenica pocinje sa "Right,"; u skoli "hands in pockets".
- Bez glasa recenice u snu na 9 s.
- Ruke: natpisi "Use", "Stories", "Friendly Introduction" nisu procitani (meni se jos crtao) - test je u
  test_sims_pie.py ("podmeni se jos crta").

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_proba3.py
"""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

from replay_turn import GameStrings, LifeMemory, Recorder  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import tidy_say  # noqa: E402
from spoken import drop_numbers, drop_opener  # noqa: E402
import idle  # noqa: E402
from idle import NO_REPEAT, StageIdle  # noqa: E402
import stage as stage_module  # noqa: E402

ok = True
STATES = json.loads((REPO / "tests" / "sims" / "data" / "proba-2026-12-03.json").read_text(encoding="utf-8"))
STRINGS = GameStrings(REPO / "cache")


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def turn_prompt(state: dict) -> str:
    lead = LumiLead(Recorder(STRINGS), clock=lambda: 0.0, memory=LifeMemory(None))
    lead.decide(state)
    return lead.player.asked[-1][0] if lead.player.asked else ""


def offered(prompt: str) -> list[str]:
    rows = prompt.split("can do right now")[-1].splitlines()
    return [row.split(". ", 1)[1] for row in rows if row[:1].isdigit() and ". " in row]


print("\n== 15:08: zabava 0, WC 25 ==")
prompt = turn_prompt(STATES["wc_i_zabava_1508"])
items = offered(prompt)
check("WC je prvi na spisku", items[:1] and items[0].startswith("Use ("), True)
check("napomena: prvo WC, pa zabava", "Bladder is low too: that comes first" in prompt, True)
check("telefon nije na spisku (ima knjige)", [i for i in items if i.startswith("Phone")], [])
check("poslednji red: bez brojeva (sims_turn v3)", "Your line never contains a number" in prompt, True)

print("\n== 16:00: zabava 7, knjiga postoji ==")
items = offered(turn_prompt(STATES["zabava_telefon_1600"]))
check("telefon se ne nudi kad ima druge zabave", [i for i in items if i.startswith("Phone")], [])
check("knjiga je tu", any(i.startswith("Read Something") for i in items), True)

print("\n== 19:21: jelo se spusta na pult ==")
prompt = turn_prompt(STATES["hrana_stize_1921"])
check("nema pitanja o gladi dok jelo stize", "Hunger is low" in prompt, False)
check("ni cipsa/hrane na spisku zbog gladi", [i for i in offered(prompt) if "Snack" in i or "Quick Meal" in i], [])

print("\n== 07:52: skola za 7 min ==")
items = offered(turn_prompt(STATES["tanjir_pred_skolu_0752"]))
check("tanjir se ne nudi pred skolu", [i for i in items if i.startswith("Clean Up")], [])

print("\n== brojke ==")
check("vestine", drop_numbers("Charisma 1, Homestyle Cooking 1. Ervin, you are a foodie."), "Ervin, you are a foodie.")
check("vestina sa 'at'", drop_numbers("Homestyle Cooking at 2 and he is watching."), "")
check("odnosi", drop_numbers("David's at 98 on the relationships panel. Hostage situation."), "Hostage situation.")
check("'a quarter'", drop_numbers("Bladder's at a quarter and the man still wants fun."), "")
check("zabranjena fraza uz potrebu", drop_numbers("Your energy is in the basement. Bed. Now."), "Bed. Now.")
check("obicna recenica ostaje", drop_numbers("He is cooking for two tonight."), "He is cooking for two tonight.")
# Pregled 3.12.: ove obicne recenice je filter brisao (a odgovor chatu od jedne takve recenice je nestajao).
for line in ("We had fun for two hours.", "I will be back in five, energy drink first.",
             "Dinner for 2, cooking like a pro.", "Half the fun is the mess.", "A quarter of the fun, honestly.",
             "That was fun, Robin screaming at the toaster."):
    check("obican govor ostaje: %s" % line, drop_numbers(line), line)
check("'so that' nije razlog", tidy_say("Robin left, so that is the end of the party."),
      "Robin left, so that is the end of the party.")
check("tidy_say: postapalica i brojka", tidy_say("Right, Homestyle Cooking at 2. Study mode, very serious."),
      "Study mode, very serious.")

print("\n== tisina ==")
check("bez 'Right,' na pocetku", drop_opener("Right, the bed has called two witnesses."), "The bed has called two witnesses.")
check("i dve postapalice", drop_opener("Okay, so, here's the thing."), "Here's the thing.")
check("pravo 'Right' ostaje", drop_opener("Right now Ervin is asleep."), "Right now Ervin is asleep.")
quiet = StageIdle(25.0, clock=lambda: 0.0)
quiet.in_game, quiet._opened = True, True
quiet.rng.seed(3)
picked = [quiet.next_move() for _ in range(300)]
rule = [i for i, m in enumerate(picked) if "house rule" in m]
check("'house rule' najvise jednom na NO_REPEAT+1 tema", [b - a for a, b in zip(rule, rule[1:]) if b - a <= NO_REPEAT], [])
toast = [m for m in idle.IdleChatter(1, 1)._load() if "toast" in m.lower()]
check("tema bez primera 'toast' (biran je svaki put)", toast, [])
away = StageIdle(25.0, clock=lambda: 0.0)
away.in_game, away._opened, away.away = True, True, True
picked = [away.next_move() for _ in range(100)]
game_moves = {m.removeprefix(idle.GAME_TAG) for m in away._load() if m.startswith(idle.GAME_TAG)}
check("Sim u skoli: nijedna tema o igri", [m for m in picked if m in game_moves], [])

print("\n== tempo bez glasa ==")
slept = []


async def fake_sleep(seconds):
    slept.append(seconds)

CONFIG = SimpleNamespace(can_reply=True, can_speak=False, can_animate=False, anthropic_key="test",
                         streamer_name="lumi", reply_cooldown=0, idle_chatter_seconds=25.0,
                         idle_chatter_max_seconds=25.0)
real_sleep = stage_module.asyncio.sleep
stage_module.asyncio.sleep = fake_sleep
try:
    st = stage_module.Stage(CONFIG, log_dir=Path(__import__("tempfile").mkdtemp(prefix="proba3-")))
    asyncio.run(st._speak("idle", "one two three four five six seven eight nine ten"))
    check("bez silent_pace: bez pauze (testovi, glas)", slept, [])
    st.silent_pace = True
    asyncio.run(st._speak("idle", "one two three four five six seven eight nine ten"))
    check("bez glasa: pauza koliko bi trajao izgovor (10 reci)", [round(s, 1) for s in slept],
          [round(10 / stage_module.SILENT_WORDS_PER_SECOND, 1)])
finally:
    stage_module.asyncio.sleep = real_sleep

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
