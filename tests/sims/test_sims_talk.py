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
import random  # noqa: E402
from idle import GAME_SHARE  # noqa: E402
GAME_MOVES = {"Roast the Sim.", "Review the Sim.", "Predict the Sim.", "Narrate the Sim."}
SHARE_MOVES = TMP / "share.md"
SHARE_MOVES.write_text("---\n- Plain one.\n" + "".join("- [game] %s\n" % m for m in sorted(GAME_MOVES)), encoding="utf-8")
idle = StageIdle(25.0, clock=lambda: T[0], moves_path=SHARE_MOVES)
idle.spoke("idle")
idle.in_game = True
idle.rng = random.Random(1)
picks = [idle.next_move() for _ in range(200)]
check("teme o igri (GAME_SHARE, proba 2.12.: 0.5 je bilo nepovezano)", GAME_SHARE, 0.65)
check("oko dve trecine o igri", 105 <= sum(p in GAME_MOVES for p in picks) <= 155, True)
check("bar 25 tema van igre", sum(not m.startswith(("[game] ", "[sleep] ")) for m in real._moves) >= 25, True)
check("bez obaveznih istraga i rang-listi", sum(("investigation" in m or "ranking" in m) for m in real._moves) <= 1, True)
check("teme van igre se oslanjaju na licnost", sum(("Likes" in m or "Stories she tells" in m or "Hot takes" in m
                                                    or "Her life" in m) for m in real._moves) >= 4, True)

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
check("sala u tisini: cele recenice do 30 reci", asyncio.run(brain.idle("Move.", [], 30.0)),
      "Hear me out, and I will not be taking questions. Cereal is soup. Cold, sad, breakfast soup.")  # bez "Okay," (proba 3.12.)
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

    async def respond(self, user, text, context, game="", worn=()):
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

print("\n== kraci govor u tisini ==")
check("tisina: najvise 30 reci (jedna predugacka recenica: cuti)",
      len((asyncio.run(fake_brain(" ".join(["word"] * 45) + ".").idle("M.", [], 1.0)) or "").split()) <= 30, True)
check("tisina: duga sala bez tacke se ne sece usred", asyncio.run(fake_brain("Short one. " + " ".join(["word"] * 40) + ".").idle("M.", [], 1.0)), "Short one.")
check("v3 trazi 8-20 reci", "8 to 20 words" in brain._build_idle_prompt("M.", [], 1.0), True)

print("\n== licnost (persona/lumi.md) ==")
import logging  # noqa: E402
import os  # noqa: E402
from persona import LORE_PATH, Persona  # noqa: E402

LORE_SECTIONS = ["## Who LUMI is", "## Personality", "## How she talks", "## Likes", "## Dislikes", "## Hot takes",
                 "## Her life", "## Stories she tells", "## Chat and viewers", "## Games", "## Boundaries",
                 "## Consistency"]
BASE_TEXT = "You are LUMI."
TMP_BASE, TMP_LORE = TMP / "base.md", TMP / "lore.md"
TMP_BASE.write_text("# opis\n---\n" + BASE_TEXT + "\n", encoding="utf-8")
TMP_LORE.write_text("# opis\n---\nLoves rain.\n", encoding="utf-8")


class Warnings(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


WARN = Warnings()
logging.getLogger("persona").addHandler(WARN)
p = Persona(TMP_BASE, lore=TMP_LORE)
check("lore se dodaje", p.text().endswith("Loves rain."), True)
check("osnova ide prva", p.text().startswith(BASE_TEXT), True)
TMP_LORE.write_text("# opis\n---\nHates mornings.\n", encoding="utf-8")
os.utime(TMP_LORE, (1, 2e9))
check("lore se cita ponovo", p.text().endswith("Hates mornings."), True)
missing = Persona(TMP_BASE, lore=TMP / "nema.md")
check("lore ne postoji: radi bez njega", (missing.text(), missing.text()), (BASE_TEXT, BASE_TEXT))
check("i jednom upozori", sum("nema.md" in line for line in WARN.lines), 1)
(TMP / "prazan.md").write_text("# opis\n---\n\n", encoding="utf-8")
check("lore prazan: radi bez njega", Persona(TMP_BASE, lore=TMP / "prazan.md").text(), BASE_TEXT)
check("pravi lore: dovoljno veliki", len(Persona(lore=LORE_PATH).text()) - len(Persona().text()) > 8000, True)
check("pravi lore: ima sve delove",
      [h for h in LORE_SECTIONS if h not in LORE_PATH.read_text(encoding="utf-8")] if LORE_PATH.exists() else "nema fajla", [])
check("chat mozak koristi lore", Brain(api_key="test").persona.lore, LORE_PATH)
from simsbot.lumi import LumiPlayer  # noqa: E402
check("mozak igre koristi lore", LumiPlayer(None).persona.lore, LORE_PATH)

print("\n== flert ==")
for path in (REPO / "persona" / "sims.md", REPO / "persona" / "streamer.md"):
    text = path.read_text(encoding="utf-8")
    check(path.name + ": bez zabrane flerta", "no flirting or dating jokes" in text, False)
    check(path.name + ": flert dozvoljen", "Flirting is welcome" in text, True)
    check(path.name + ": nikad tinejdzer i odrasli", "never push romance between a teen and an adult" in text, True)
check("sims.md: romansa ostaje pristojna", "Romance is sweet and polite" in (REPO / "persona" / "sims.md").read_text(encoding="utf-8"), True)

print("\n== brojevi ==")
from spoken import drop_numbers  # noqa: E402
check("friendship score", drop_numbers("David's got his heart on his sleeve and a 83 friendship score to prove it."), "")
check("vestina", drop_numbers("Cooking skill ten and still burnt. Iconic."), "Iconic.")
check("nivo", drop_numbers("Level 3 charisma, level 0 shame. He tries."), "He tries.")
check("procenat", drop_numbers("Fun at 57% is a cry for help. TV time."), "TV time.")
check("potreba kao do sada", drop_numbers("Fun is 26 and food is 32, cooking now. This man bores me."), "This man bores me.")
check("sat i novac ostaju", drop_numbers("Bed at 11 with 500 simoleons, like a legend."), "Bed at 11 with 500 simoleons, like a legend.")
check("chat odgovor bez brojke stata", asyncio.run(fake_brain("Fun is at 4. Rough day.").respond("a", "b", [])), "Rough day.")
check("chat odgovor samo od brojki: cuti", asyncio.run(fake_brain("Fun is at 4.").respond("a", "b", [])), None)

print("\n== izlizane reci preko igre, chata i tisine ==")
sys.path.insert(0, str(REPO / "scripts"))
from replay_turn import LifeMemory, Recorder, GameStrings  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402

st = make_stage()
for kind, text in (("game", "That plate is a suspect."), ("chat", "Every suspect lies."), ("idle", "My top suspect is the fridge.")):
    st.selector.add_own(text)
check("izlizano preko igre, chata i tisine", "suspect" in st.worn_now(), True)
st.set_game("In The Sims 4 you play Ervin Rogers. Ervin is cooking.")
for text in ("Ervin again.", "Ervin, why.", "Ervin, no."):
    st.selector.add_own(text)
check("ime iz opisa igre se ne broji", "ervin" in st.worn_now(), False)
asyncio.run(brain.respond("dule63", "hi", [], "", ["suspect"]))
check("chat odgovor dobija izlizane reci", "do not use: suspect" in sent[-1]["messages"][0]["content"], True)


def new_brain():
    return LumiLead(Recorder(GameStrings(REPO / "cache")), clock=lambda: 0.0, memory=LifeMemory(None))


def turn_prompt(lead):
    """Jedan potez sa slobodnim Simom; vraca pitanje koje je otislo Recorder-u."""
    free = {"game_running": True, "name": "Ervin Rogers", "needs": {"hunger": 80, "energy": 80, "fun": 80, "social": 80,
            "hygiene": 80, "bladder": 80}, "doing": ["sim-stand"], "queue": [], "time": ["14:05", 2],
            "options": [{"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}]}
    lead.decide(free)
    return lead.player.asked[-1][0] if lead.player.asked else ""


lead = new_brain()
lead.worn_feed = lambda: ["suspect"]
check("potez u igri dobija izlizane reci sa strima", "suspect" in turn_prompt(lead), True)
check("bez stage-a potez radi kao do sada", "Worn out" in turn_prompt(new_brain()), False)
bot = SimpleNamespace(brain=new_brain())
SimsBot_attach = __import__("sims_bot").SimsBot.attach_stage
SimsBot_attach(bot, st, asyncio.new_event_loop())
check("attach_stage povezuje izlizane reci", bot.brain.worn_feed(), st.worn_now())

print("\n== opis igre: ko je u kuci, sta se desilo, poslednje radnje ==")
from simsbot.notes import game_summary  # noqa: E402
s = {"name": "Ervin Rogers", "doing": ["sim Chat"], "people": [
    {"name": "Robin Banks", "here": "lot", "at_door": True, "doing": "sim-stand"},
    {"name": "David Rogers", "household": True, "here": "house", "doing": "seating Sit"},
    {"name": "Milo Hu", "here": "street"}]}
out = game_summary(s, [{"say": "x", "did": ["Invite In (Robin)"], "time": "19:02"}], ["19:01 Robin is at the door."])
check("ko je u kuci", "In the house: Robin (guest, at the door), David (housemate, Sit)." in out, True)
check("prolaznik nije u kuci", "Milo" in out.split("In the house:")[1].split(".")[0], False)
check("dogadjaji", "Just happened: 19:01 Robin is at the door." in out, True)
check("poslednje radnje", "Your last moves: 19:02 Invite In (Robin)." in out, True)
check("gost otisao, novi dosao", "Robin" in game_summary(dict(s, people=[{"name": "Liberty Lee", "here": "house"}]), [], []), False)
check("bez dogadjaja i radnji: nema praznih delova",
      ("Just happened" in game_summary({"name": "A B"}, [], []), "Your last moves" in game_summary({"name": "A B"}, [], [])),
      (False, False))
check("radnja kao tekst (stari zapis istorije)",
      "Your last moves: 14:05 Read Something (Bookshelf)." in game_summary({"name": "A B"}, [{"did": "Read Something (Bookshelf)", "time": "14:05"}]),
      True)
lead = new_brain()
lead.happened.append("Robin is at the door.")
free = {"game_running": True, "name": "Ervin Rogers", "doing": ["sim-stand"], "queue": [], "time": ["19:01", 2],
        "needs": {}}
lead.decide(free)
lead.decide(free)
check("dogadjaji iz igre se pamte sa satom (jednom)", list(lead.recent_events), ["19:01 Robin is at the door."])
check("najvise 5 dogadjaja", lead.recent_events.maxlen, 5)
told = []
bot = SimpleNamespace(stage=object(), brain=lead, _lumi_down_said=False, _to_stage=lambda method, *args: told.append((method, args)))
__import__("sims_bot").SimsBot._tell_stage(bot, free)
check("sims_bot salje dogadjaje u opis", "Just happened: 19:01 Robin is at the door." in told[0][1][0], True)
for name in ("chat_idle", "chat_reply"):
    check(name + ": ne izmislja", "No durations" in __import__("prompts").render(
        name, game="", history="", earlier="", worn="", seconds=1, move="", user="", text=""), True)

print("\n== popravke posle pregleda ==")
st = make_stage()
st.set_game('In The Sims 4 you play Ervin Rogers. In the house: Robin (guest, at the door). Walking past: Milo. '
            'Just happened: 19:01 Cooking burned. Your last moves: 19:02 Invite In (Robin). '
            'Your last lines in the game: "Suspect number one." / "Robin, suspect two."')
for text in ("Suspect number one.", "Robin, suspect two.", "Every suspect lies."):
    st.selector.add_own(text)
check("izlizano i kad je rec u njenim recenicama iz igre", "suspect" in st.worn_now(), True)
for text in ("Robin again.", "Robin, why.", "Robin, no.", "Milo walks.", "Milo again.", "Milo, hi."):
    st.selector.add_own(text)
check("imena ljudi iz opisa se i dalje ne broje", [w for w in st.worn_now() if w in ("robin", "milo")], [])
lead = new_brain()
lead.happened.append('"Cook" did not start - the game refused: no ingredients')
lead.happened.append("Robin just came home.")
lead.decide(dict(free, time=["19:05", 2]))
check("dijagnostika bota ne ide u opis igre", list(lead.recent_events), ["19:05 Robin just came home."])
check("stari dogadjaj (preko 60 min igre) se ne pominje",
      "Just happened" in game_summary(dict(s, time=["20:30", 2]), [], ["19:01 Robin is at the door."]), False)
check("svez dogadjaj ostaje", "Just happened: 19:01 Robin is at the door." in game_summary(dict(s, time=["19:40", 2]), [],
                                                                                          ["19:01 Robin is at the door."]), True)
check("preko ponoci", "Just happened" in game_summary(dict(s, time=["00:10", 3]), [], ["23:50 Robin left."]), True)
for name in ("chat_idle", "chat_reply"):
    check(name + ": red o izmisljanju vazi samo za igru", "About the game: only say what" in __import__("prompts").render(
        name, game="", history="", earlier="", worn="", seconds=1, move="", user="", text=""), True)
check("teme za spavanje ne traze dugu pricu",
      [m for m in real._moves if m.startswith("[sleep] ") and "long" in m.lower()], [])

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
