"""Pricanje u tisini na strimu (src/stage.py, src/idle.py, brain.idle): kada, o cemu i koliko dugo.

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_talk.py
"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import main  # noqa: E402
import stage as stage_module  # noqa: E402
from brain import Brain  # noqa: E402
from idle import MOVES_PATH, SLEEP_GAP_SECONDS, SLEEP_PARTS, IdleChatter, StageIdle  # noqa: E402

ok = True
TMP = Path(tempfile.mkdtemp(prefix="talk-"))
main.chat_log_path = lambda: str(TMP / "chat.jsonl")


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


T = [1000.0]
MOVES = TMP / "idle.md"
MOVES.write_text("# opis\n\n---\n\n- Plain one.\n- [game] Roast the Sim.\n- [sleep] Sleep report.\n", encoding="utf-8")


def make_idle(base=25.0):
    idle = StageIdle(base, clock=lambda: T[0], moves_path=MOVES)
    idle.spoke("idle")
    return idle


print("\n== kada progovori ==")
idle = make_idle()
check("posle svoje sale ceka 25 s", idle.seconds_until_due(), 25.0)
T[0] += 20
idle.spoke("game")
check("recenica iz igre ne vraca brojac na pocetak", idle.seconds_until_due(), 5.0)
T[0] += 4
idle.spoke("game")
check("ali ne govori odmah preko nje", idle.seconds_until_due(), stage_module.IDLE_MIN_GAP_SECONDS)
T[0] += 10
check("rok je prosao", idle.seconds_until_due(), 0.0)
idle.chat_activity()
check("poruka iz chata: brojac ispocetka", idle.seconds_until_due(), 25.0)
T[0] += 25
idle.spoke("chat")
check("odgovor chatu: brojac ispocetka", idle.seconds_until_due(), 25.0)
for _ in range(6):
    idle.next_move()
    idle.spoke("idle")
check("bez odgovora chata pauza ne raste", idle.seconds_until_due(), 25.0)

print("\n== spavanje ==")
idle = make_idle()
idle.sleeping = True
check("dok Sim spava pauza je kratka", idle.seconds_until_due(), SLEEP_GAP_SECONDS)
check("posle odgovora chatu ni tada odmah", (idle.spoke("chat"), idle.seconds_until_due())[1], SLEEP_GAP_SECONDS)
idle.in_game = True
parts = []
for _ in range(SLEEP_PARTS):
    parts.append(idle.next_move())
    idle.spoke("idle")
check("monolog pocinje temom za spavanje", parts[0], "Sleep report.")
check("pa se nastavlja", all("Sleep report." not in p and "same" in p for p in parts[1:]), True)
check("poslednji deo je zavrsetak", "end it" in parts[-1].lower(), True)
idle.next_move()
idle.sleeping = False
check("probudio se: nema nastavka monologa", idle.next_move() in ("Plain one.", "Roast the Sim."), True)

print("\n== teme ==")
idle = make_idle()
check("bez igre nema tema o igri", {idle.next_move() for _ in range(30)}, {"Plain one."})
idle.in_game = True
check("u igri ih ima, bez spavanja", {idle.next_move() for _ in range(30)}, {"Plain one.", "Roast the Sim."})
old = IdleChatter(15, 60, moves_path=MOVES)
old.spoke()
check("main.py (bez igre) ne dobija oznacene teme", {old.next_move() for _ in range(30)}, {"Plain one."})
real = StageIdle(25.0)
real._load()
check("pravi spisak: bar 25 tema", len(real._moves) >= 25, True)
check("pravi spisak: ima tema o igri i spavanju",
      (sum(m.startswith("[game] ") for m in real._moves) >= 10, sum(m.startswith("[sleep] ") for m in real._moves) >= 3),
      (True, True))
check("pravi fajl", MOVES_PATH.name, "idle.md")

print("\n== duzina i prompt ==")
LONG = ("Okay, hear me out, and I will not be taking questions. Cereal is soup. Cold, sad, breakfast soup. "
        "And this man eats it standing up at two in the morning like the fridge owes him an apology.")
sent = []


def fake_brain(text, stop="end_turn"):
    brain = Brain(api_key="test")

    async def create(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    brain.client = SimpleNamespace(messages=SimpleNamespace(create=create))
    return brain


brain = fake_brain(LONG)
check("sala u tisini ostaje cela", asyncio.run(brain.idle("Move.", [], 30.0)), LONG)
check("odgovor chatu je i dalje kratak", len(asyncio.run(brain.respond("a", "b", [])).split()) <= 22, True)
asyncio.run(brain.idle("Move.", [], 30.0, "In The Sims 4 you play Ervin.", ["Liberty is under investigation."]))
prompt = sent[-1]["messages"][0]["content"]
check("zna sta je na ekranu", "On screen right now: In The Sims 4 you play Ervin." in prompt, True)
check("zna svoje ranije fore", "Liberty is under investigation." in prompt, True)
asyncio.run(brain.idle("Move.", [], 30.0))
check("bez igre kaze da ne igra", "You are not playing a game right now." in sent[-1]["messages"][0]["content"], True)
check("odsecena na pola (max_tokens): ostaju cele recenice",
      asyncio.run(fake_brain("He cooks. He cleans. And then he", "max_tokens").idle("M.", [], 1.0)), "He cooks. He cleans.")
check("odsecena pre kraja prve recenice: nista", asyncio.run(fake_brain("And then he", "max_tokens").idle("M.", [], 1.0)), None)

print("\n== stage ==")
CONFIG = SimpleNamespace(can_reply=True, can_speak=False, can_animate=False, anthropic_key="test", streamer_name="lumi",
                         reply_cooldown=3.0, idle_chatter_seconds=25, idle_chatter_max_seconds=60)
got = []


class FakeBrain:
    async def idle(self, move, context, quiet, game="", earlier=(), worn=()):
        got.append((move, game, list(earlier), list(worn)))
        return "Joke %d." % len(got)

    async def react(self, description, context):
        return "Thanks."

    async def respond(self, user, text, context, game=""):
        return "Yes."


def make_stage():
    st = stage_module.Stage(CONFIG, log_dir=TMP, clock=lambda: T[0])
    st.brain = FakeBrain()
    st.idle.path = MOVES
    st.selector.read_delay = lambda msg: 2.0
    return st


async def step(st):
    turn = st.next_turn(T[0])
    if turn is not None:
        await st._turn(st._perform(turn))
    return turn.kind if turn else None


st = make_stage()
check("stage koristi StageIdle sa pauzom iz .env", (type(st.idle).__name__, st.idle.base), ("StageIdle", 25))
st.set_game("In The Sims 4 you play Ervin.")
T[0] += 26
check("tisina: progovori", asyncio.run(step(st)), "idle")
check("dobila je igru", got[-1][1], "In The Sims 4 you play Ervin.")
for _ in range(3):
    T[0] += 8
    st.say_game("Pasta.", made_at=T[0])
    asyncio.run(step(st))
T[0] += 5
check("recenice iz igre je ne ucutkuju", asyncio.run(step(st)), "idle")
check("zna prethodnu salu", got[-1][2], ["Joke 1."])
rows = [json.loads(line) for path in TMP.glob("stage-*.jsonl") for line in path.read_text(encoding="utf-8").splitlines()]
check("i te recenice su u stage logu", [r["kind"] for r in rows].count("idle"), 2)
T[0] += 26
st.selector.add("mia", "hello lumi how are you")
check("stigla je poruka koju jos cita: ne pocinje salu", asyncio.run(step(st)), None)
T[0] += 3
check("chat ide prvi", asyncio.run(step(st)), "chat")
st._wake.clear()
st.set_sleeping(True)
check("Sim je zaspao: budi petlju", (st.idle.sleeping, st._wake.is_set()), (True, True))
st._wake.clear()
st.set_sleeping(True)
check("isto stanje ne budi", st._wake.is_set(), False)

print("\n== izlizane reci i brojke ==")
from worn import worn_words  # noqa: E402
FISH = ["The tilapia knows.", "David fears the tilapia.", "Tilapia's lawyer called David."]
check("tri puta ista rec: izlizana, ime nije", worn_words(FISH + ["David again."], ["David Rogers"]), ["tilapia"])
check("dva puta jos moze", worn_words(FISH[:2], ["David Rogers"]), [])
check("stara fora se vraca posle 8 recenica", worn_words(FISH + ["New one."] * 2 + ["Other."] * 2 + ["Last."] * 4), ["last", "other"][:1])
st = make_stage()
st.set_game("In The Sims 4 you play Ervin. Low needs: hunger 30, fun 4. Game time 22:28, day 1.")
for text in FISH:
    st.selector.add_own(text)
T[0] += 26
asyncio.run(step(st))
check("bez brojki potreba", got[-1][1], "In The Sims 4 you play Ervin. Low needs: hunger, fun. Game time 22:28, day 1.")
check("izlizane reci stizu do mozga", "tilapia" in got[-1][3], True)
asyncio.run(brain.idle("M.", [], 1.0, "", [], ["tilapia"]))
check("i u prompt", "do not use them: tilapia" in sent[-1]["messages"][0]["content"], True)

from simsbot.lumi import tidy_say  # noqa: E402
check("brojka potrebe se ne izgovara", tidy_say("Fun is 26 and food is 32, cooking now. This man bores me."), "This man bores me.")
check("cela recenica od brojki: cuti", tidy_say("Hunger's at 8."), "")
check("obican broj ostaje", tidy_say("Bed at 11, like a legend."), "Bed at 11, like a legend.")

print("\n== sims_bot javlja spavanje ==")
from sims_bot import SimsBot  # noqa: E402
told = []
bot = SimpleNamespace(stage=object(), brain=SimpleNamespace(history=[]), _lumi_down_said=False,
                      _to_stage=lambda method, *args: told.append((method, args)))
SimsBot._tell_stage(bot, {"name": "Ervin", "doing": ["bed sleep"], "needs": {}})
SimsBot._tell_stage(bot, {"name": "Ervin", "doing": ["sim-stand"], "needs": {}})
check("spava, pa ne spava", [args for method, args in told if method == "set_sleeping"], [(True,), (False,)])

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
