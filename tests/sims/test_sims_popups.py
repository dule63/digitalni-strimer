"""Prozori igre u botu: LUMI bira, ruke klikcu, mod garantuje (lazni Claude i lazne ruke, bez mreze i bez misa).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_popups.py
"""

import json
import random
import sys
import tempfile
import threading
from concurrent import futures
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))

import anthropic  # noqa: E402
import httpx2  # noqa: E402

from hands_fakes import RECIPES as ROW_NAMES, SIZES, Clock, FakeBackend, FakeEyes, FakePicker  # noqa: E402
from simsbot.hands.input import PLAYER_QUIET_SECONDS, Hands, HandsStopped  # noqa: E402
from simsbot.hands.jobs import HandsJob, run_window_job  # noqa: E402
from simsbot.hands.windows import Outcome, Target, Task, Typing  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPick, LumiPlayer, LumiTurn  # noqa: E402
from simsbot.window_lead import (  # noqa: E402
    ANSWER_MAX_SECONDS, COMMAND_REPEAT_SECONDS, HANDS_MAX_SECONDS, LONG_OPEN_SECONDS, MOVE_LEAD_SECONDS,
    PLAN_ACK_MAX_SECONDS, SHORT_OPEN_SECONDS, WindowLead)

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


NOW = [1000.0]


class FakeMessages:
    """Claude koji odgovara ono sto test zada; moze da zadrzi odgovor dok mu se ne dozvoli."""

    def __init__(self):
        self.calls = []
        self.pick = LumiPick(say="Family size, because I am hungry.", choice=2, text="")
        self.error = None
        self.release = threading.Event()   # odgovor stize tek kad ga test pusti (landed): bez trka sa niti

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        self.release.wait(10)
        if self.error is not None:
            raise self.error
        turn = self.pick if kwargs["output_format"] is LumiPick else LumiTurn(why="", steps=[], names=[], say="Hm.")
        return SimpleNamespace(parsed_output=turn, stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=900, output_tokens=25,
                                                     cache_read_input_tokens=1500, cache_creation_input_tokens=0))

    def window_calls(self):
        return [c for c in self.calls if c["output_format"] is LumiPick]


class FakeHands:
    """Ruke koje samo pamte posao (nista se ne pomera)."""

    def __init__(self):
        self.jobs: list[HandsJob] = []

    def start(self, job):
        self.jobs.append(job)


def loc(key):
    return {"key": "0x%08X" % key}


class FakeStrings:
    """Tekstovi igre iz recnika (kao GameStrings, bez fajlova igre)."""

    def __init__(self, strings):
        self.strings = strings

    def get(self, key, sim_name=None):
        return None


STRINGS = FakeStrings({
    0x847A4379: "Cook...", 0xD0BACDFF: "Garden Salad", 0x53368121: "Mac and Cheese",
    0x1111: "Single Serving", 0x2222: "Family Size (4)", 0x5001: "Pick a book", 0x5002: "Pick one of these.",
    0x3001: "School Event", 0x3002: "A teacher asks you something.", 0x3003: "Join the play", 0x3004: "Not this time",
    0x4001: "Name the book", 0x4002: "Type a name for the book.", 0x4003: "OK", 0x4004: "Cancel",
    0x6001: "Cookbook", 0x6002: "Novel", 0x6003: "Comic"})

RECIPES = {"id": 31, "type": "picker", "kind": "UiRecipePicker", "title_text": loc(0x847A4379), "cancel_id": 2,
           "choices": [], "rows": [
               {"id": 0, "enabled": True, "name": loc(0xD0BACDFF), "serving": loc(0x1111), "price": 3},
               {"id": 1, "enabled": True, "name": loc(0xD0BACDFF), "serving": loc(0x2222), "price": 9},
               {"id": 2, "enabled": True, "name": loc(0x53368121), "serving": loc(0x1111), "price": 3}]}
LIST = {"id": 32, "type": "picker", "kind": "UiObjectPicker", "title_text": loc(0x5001), "cancel_id": 2, "choices": [],
        "rows": [{"id": 7, "enabled": True, "name": loc(0x6001)}, {"id": 8, "enabled": True, "name": loc(0x6002)},
                 {"id": 9, "enabled": True, "name": loc(0x6003)}]}
BUTTONS = {"id": 33, "type": "choice", "kind": "UiDialogOkCancel", "title_text": loc(0x3001), "body_text": loc(0x3002),
           "cancel_id": 2, "choices": [{"id": 1, "label": loc(0x3003)}, {"id": 2, "label": loc(0x3004)}]}
TEXT = {"id": 34, "type": "text", "kind": "LumiTextWindow", "title_text": loc(0x4001), "body_text": loc(0x4002),
        "cancel_id": 2, "inputs": [{"name": "lumi_text"}],
        "choices": [{"id": 1, "label": loc(0x4003)}, {"id": 2, "label": loc(0x4004)}]}
MULTI = dict(LIST, id=35, min_selectable=2, max_selectable=3)

OPTIONS = [{"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "distance": 1.8}]


def state(window=None, last_dialog=None, **extra):
    s = {"game_running": True, "name": "Andrew Lewandowski", "time": ["14:05", 2], "doing": ["sim-stand"], "queue": [],
         "needs": {"hunger": 60, "energy": 70}, "options": OPTIONS, "household": ["Andrew Lewandowski"]}
    if window is not None:
        s["window"] = window
    if last_dialog is not None:
        s["last_dialog"] = last_dialog
    s.update(extra)
    return s


def make(hands=True, log_dir=None):
    fake = FakeMessages()
    player = LumiPlayer(SimpleNamespace(messages=fake), log_dir=log_dir, clock=lambda: NOW[0], strings=STRINGS)
    brain = LumiLead(player, clock=lambda: NOW[0])
    fake_hands = FakeHands() if hands else None
    wl = WindowLead(brain, fake_hands, clock=lambda: NOW[0])
    wl.fake = fake
    return wl, brain, fake, fake_hands


def feed(wl, st):
    messages = []
    return wl.on_state(st, messages), messages


def landed(wl):
    """Pusti Claude-a da odgovori i sacekaj da odgovor stigne."""
    wl.fake.release.set()
    future = wl.lead.player._window_future
    if future is not None:
        futures.wait([future], timeout=5)


def at(seconds):
    NOW[0] = seconds


def opened_recipe(open_seconds=0.3, hands=True, log_dir=None, window=RECIPES):
    """Prozor se otvorio, LUMI je odgovorila, plan je poslat (jos nepotvrdjen). Vraca sve sto treba testu."""
    at(1000.0)
    wl, brain, fake, fake_hands = make(hands, log_dir)
    w = dict(window, open_seconds=open_seconds)
    first, msgs1 = feed(wl, state(window=w))
    landed(wl)
    at(1001.0)
    second, msgs2 = feed(wl, state(window=dict(w, open_seconds=open_seconds + 1.0)))
    return SimpleNamespace(wl=wl, brain=brain, fake=fake, hands=fake_hands, w=w, first=first, second=second,
                           msgs=msgs1 + msgs2, plan=second.get("window_plan"))


def shown(ctx, seconds, **extra):
    """Stanje u trenutku `seconds` posle otvaranja, sa potvrdjenim planom (osim ako se zada drugacije)."""
    at(1000.0 - ctx.w["open_seconds"] + seconds)
    plan = extra.pop("plan", ctx.plan)
    window = dict(ctx.w, open_seconds=seconds, plan=plan)
    return feed(ctx.wl, state(window=window, **extra))


# ================================================================== recepti

print("\n== recepti: jedan poziv, plan sa porcijom, ruke ulaze u prozor ==")
log_dir = Path(tempfile.mkdtemp(prefix="lumi-popups-"))
ctx = opened_recipe(log_dir=log_dir)
check("prvi odgovor modu: prozori se prikazuju", ctx.first, {"windows": True})
check("naslov i broj izbora", ctx.msgs[0], 'PROZOR 31 (picker, UiRecipePicker): "Cook..." - 3 izbora')
check("ruke su pokrenute odmah, sa natpisima redova", [(j.window_id, j.rows) for j in ctx.hands.jobs],
      [(31, ["Garden Salad", "Mac and Cheese"])])
job = ctx.hands.jobs[0]
check("plan za mod: porcija koju je LUMI izabrala", ctx.plan, {"id": 31, "response": "ok", "picks": [1], "text": None})
check("ispis: njena recenica i izbor", ctx.msgs[1:], ['LUMI: "Family size, because I am hungry."',
                                                        "  -> prozor: Garden Salad - Family Size (4)"])
check("jos nije potvrdjeno: ruke cekaju", (job.go.is_set(), job.task), (False, None))
check("tacno jedan poziv", len(ctx.fake.window_calls()), 1)
shown_prompt = ctx.fake.window_calls()[0]["messages"][0]["content"]
check("pitanje sadrzi porcije sa cenama", "2. Garden Salad - Family Size (4), 9 simoleons" in shown_prompt, True)
reply, _ = shown(ctx, 1.8)
check("plan potvrdjen: ruke dobijaju posao i go", (job.go.is_set(), job.task.clicks, job.task.typing, job.task.rows), (
    True, [Target("Garden Salad"), Target("Family Size (4)", below="Garden Salad")], [], ["Garden Salad", "Mac and Cheese"]))
check("recept: kursor krece 1.5 s pre 7 s", (job.opened, job.move_at, job.give_up_at),
      (1000.0 - 0.3, job.opened + LONG_OPEN_SECONDS - MOVE_LEAD_SECONDS, job.opened + HANDS_MAX_SECONDS))
check("potvrdjen plan se ne salje opet, komande nema", ("window_plan" in reply, "window" in reply), (False, False))
check("poziv samo jedan i posle potvrde", len(ctx.fake.window_calls()), 1)
entries = [json.loads(line) for line in next(log_dir.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()]
check("u logu jednom kind=window sa kesom", [(e["kind"], e["steps"], e["did"], e["tokens"][2]) for e in entries],
      [("window", [2], ["Garden Salad - Family Size (4)"], 1500)])

print("\n== kratak spisak: klik oko 5 s ==")
ctx = opened_recipe(window=LIST)
shown(ctx, 1.8)
check("spisak od 3 reda: move_at = opened + 5 - 1.5",
      ctx.hands.jobs[0].move_at, ctx.hands.jobs[0].opened + SHORT_OPEN_SECONDS - MOVE_LEAD_SECONDS)
check("plan: drugi red", ctx.plan, {"id": 32, "response": "ok", "picks": [8], "text": None})
long_list = dict(LIST, id=36, rows=[{"id": i, "enabled": True, "sim": "Sim %d" % i} for i in range(13)])
ctx = opened_recipe(window=long_list)
shown(ctx, 1.8)
check("spisak od 13 redova je dug: 7 s", ctx.hands.jobs[0].move_at, ctx.hands.jobs[0].opened + LONG_OPEN_SECONDS - MOVE_LEAD_SECONDS)

# ================================================================== kraj prozora

print("\n== ruke uspele, igra javlja da je igrac kliknuo ==")
ctx = opened_recipe()
brain = ctx.brain
brain.decide(state())  # polazno stanje za LumiLead
shown(ctx, 1.8)
ctx.hands.jobs[0].outcome = Outcome(True, "zatvoren", ["klik"])
reply, msgs = shown(ctx, 3.0)
check("ruke uspele, igra jos nije javila: bez komande", ("window" in reply, msgs), (False, []))
dialog = {"id": 31, "at": 5.0, "by": "player", "chosen": 1, "picks": [1], "events": [], "open_seconds": 4.2}
at(1005.0)
reply, msgs = feed(ctx.wl, state(last_dialog=dialog))
check("poruke o kraju", msgs, ["  -> ruke: igra primila LUMI-in izbor", "Prozori: 1 rukama, 0 mod"])
check("brojaci", (ctx.wl.by_hands, ctx.wl.by_mod), (1, 0))
check("istorija LUMI-ja ima red", brain.history[-1], {
    "time": "14:05", "say": "Family size, because I am hungry.",
    "did": 'picked "Garden Salad - Family Size (4)" in the window "Cook..."'})
check("is_closed za posao je sad istina", ctx.hands.jobs[0].is_closed(), True)
brain.decide(state(last_dialog=dialog))
check("_notice ne dodaje dogadjaj za prozor koji je resila", brain.happened, [])
other, other_fake, _ = make()[1:4]
other.decide(state())
other.decide(state(last_dialog=dict(dialog, id=99, at=6.0)))
check("tudj prozor se i dalje pominje", len(other.happened), 1)
check("posle kraja novi prozor moze", feed(ctx.wl, state(window=dict(LIST, open_seconds=0.1)))[1][0].startswith("PROZOR 32"), True)

print("\n== ruke stale: mod preuzima, komanda se ponavlja na 2 s ==")
ctx = opened_recipe()
shown(ctx, 1.8)
job = ctx.hands.jobs[0]
job.outcome = Outcome(False, "ruke su stale: igrac uzeo mis", [], stopped=True)
reply, _ = shown(ctx, 2.0)
check("sledeci odgovor nosi komandu = plan", reply.get("window"), ctx.plan)
reply, _ = shown(ctx, 2.0 + COMMAND_REPEAT_SECONDS - 0.5)
check("pre 2 s se ne ponavlja", "window" in reply, False)
reply, _ = shown(ctx, 2.0 + COMMAND_REPEAT_SECONDS + 0.1)
check("posle 2 s ponovo", reply.get("window"), ctx.plan)
at(1010.0)
reply, msgs = feed(ctx.wl, state(last_dialog={"id": 31, "at": 9.0, "by": "mod", "events": []}))
check("mod predao, razlog ruku u poruci", msgs[0], "  -> mod predao LUMI-in izbor (ruke su stale: igrac uzeo mis)")
check("brojac mod", (ctx.wl.by_hands, ctx.wl.by_mod, msgs[1]), (0, 1, "Prozori: 0 rukama, 1 mod"))

print("\n== plan nepotvrdjen 3 s ==")
ctx = opened_recipe()
check("odluka u 1.0 s: plan se salje", ctx.plan is not None and "window" not in ctx.second, True)
reply, _ = shown(ctx, 2.0, plan=None)
check("jos nepotvrdjen: plan opet, bez komande", (reply.get("window_plan"), "window" in reply), (ctx.plan, False))
reply, _ = shown(ctx, 1.3 + PLAN_ACK_MAX_SECONDS + 0.2, plan=None)
check("posle 3 s od odluke: komanda", (reply.get("window"), reply.get("window_plan")), (ctx.plan, ctx.plan))
check("ruke nisu dobile go", ctx.hands.jobs[0].go.is_set(), False)

print("\n== dok ruke rade, mod ne dira prozor do 16 s ==")
ctx = opened_recipe()
shown(ctx, 1.8)
reply, _ = shown(ctx, HANDS_MAX_SECONDS - 0.2)
check("pre 16 s nema komande", "window" in reply, False)
reply, _ = shown(ctx, HANDS_MAX_SECONDS + 0.2)
check("posle 16 s ima", reply.get("window"), ctx.plan)

print("\n== ruke uspele, a igra ne javlja zatvaranje ==")
ctx = opened_recipe()
shown(ctx, 1.8)
ctx.hands.jobs[0].outcome = Outcome(True, "zatvoren", [])
reply, _ = shown(ctx, 3.0)
check("odmah posle uspeha: nema komande", "window" in reply, False)
reply, _ = shown(ctx, 3.0 + 3.1)
check("3 s kasnije: komanda", reply.get("window"), ctx.plan)

print("\n== bez ruku: mod preda kad prozor odstoji ==")
ctx = opened_recipe(hands=False, window=LIST)
shown(ctx, 1.8)
reply, _ = shown(ctx, SHORT_OPEN_SECONDS - 0.2)
check("pre 5 s nema komande", "window" in reply, False)
reply, _ = shown(ctx, SHORT_OPEN_SECONDS + 0.1)
check("posle 5 s: komanda sa planom", reply.get("window"), ctx.plan)
ctx = opened_recipe(hands=False)
shown(ctx, 1.8)
reply, _ = shown(ctx, LONG_OPEN_SECONDS - 0.2)
check("recept bez ruku: pre 7 s nema", "window" in reply, False)
check("recept bez ruku: posle 7 s ima", shown(ctx, LONG_OPEN_SECONDS + 0.1)[0].get("window"), ctx.plan)

print("\n== mod ispravio klik ==")
ctx = opened_recipe()
shown(ctx, 1.8)
at(1004.0)
guard = [{"what": "pick", "ignored": True, "ok": False, "by": "player"}, {"what": "guard", "got": {}}]
_, msgs = feed(ctx.wl, state(last_dialog={"id": 31, "at": 9.0, "by": "mod", "events": guard}))
check("ruke promasile", msgs, ["  -> ruke promasile - mod ispravio na LUMI-in izbor", "Prozori: 0 rukama, 1 mod"])
ctx = opened_recipe()
shown(ctx, 1.8)
_, msgs = feed(ctx.wl, state(last_dialog={"id": 31, "at": 9.0, "by": "game", "events": []}))
check("prozor nestao sam", msgs, ["  -> prozor nestao sam", "Prozori: 0 rukama, 0 mod"])

print("\n== prozor nestao a ishod ne stize ==")
ctx = opened_recipe()
shown(ctx, 1.8)
job = ctx.hands.jobs[0]
at(1003.0)
feed(ctx.wl, state())
check("nestao iz stanja: posao zna da je zatvoren", job.is_closed(), True)
at(1003.0 + 5.1)
feed(ctx.wl, state())
check("posle 5 s zaboravljen: novi prozor se otvara", feed(ctx.wl, state(window=dict(LIST, open_seconds=0.1)))[1][0].startswith("PROZOR 32"), True)

# ================================================================== LUMI ne stize

print("\n== LUMI ne odgovori 8 s: pravilo ==")
at(1000.0)
wl, brain, fake, hands = make()
w = dict(LIST, open_seconds=0.2)
feed(wl, state(window=w))
at(1000.0 + 3.0)
reply, msgs = feed(wl, state(window=dict(w, open_seconds=3.2)))
check("posle 3 s jos ceka", (msgs, "window_plan" in reply), ([], False))
at(1000.0 - 0.2 + ANSWER_MAX_SECONDS + 0.3)
reply, msgs = feed(wl, state(window=dict(w, open_seconds=8.3)))
check("posle 8 s: prvi red, poruka sa razlogom", msgs, ["LUMI nije stigla da odgovori za 8 s - prozor bira pravilo: Cookbook",
                                                        "  -> prozor: Cookbook"])
check("plan je prvi red", reply["window_plan"], {"id": 32, "response": "ok", "picks": [7], "text": None})
check("pitanje je jos u letu: sledeci prozor ne moze da pita", wl.lead.player.can_ask_window(NOW[0]), False)
landed(wl)
at(NOW[0] + 1)
feed(wl, state(window=dict(w, open_seconds=9.3)))
check("zakasneli odgovor se preuzima i baca", (wl.lead.player._window_future, wl.lead.player.can_ask_window(NOW[0])), (None, True))
check("istorija: izbor pravila bez recenice", wl.lead.history[-1]["say"], "")

print("\n== dugmici: pravilo je Cancel ==")
at(1000.0)
wl, brain, fake, hands = make()
fake.error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
w = dict(BUTTONS, open_seconds=0.2)
feed(wl, state(window=w))
landed(wl)
at(1001.0)
reply, msgs = feed(wl, state(window=dict(w, open_seconds=1.2)))
check("greska LUMI: Cancel, razlog u poruci", (msgs[-2].startswith("LUMI nije dostupna (APIConnectionError"),
                                              msgs[-2].endswith("- prozor bira pravilo: Not this time"), msgs[-1]),
      (True, True, "  -> prozor: Not this time"))
check("plan: Cancel (id 2)", reply["window_plan"], {"id": 33, "response": 2, "picks": None, "text": None})
at(1000.0)
wl, brain, fake, hands = make()
wl.lead.player._not_before = 1100.0
reply, msgs = feed(wl, state(window=dict(w, open_seconds=0.2)))
check("LUMI ne moze ni da se pita: odmah pravilo", (len(fake.calls), msgs[1:]), (
    0, ["LUMI nije dostupna - prozor bira pravilo: Not this time", "  -> prozor: Not this time"]))
check("plan odmah u prvom odgovoru", reply["window_plan"]["response"], 2)

print("\n== broj van opsega ==")
at(1000.0)
wl, brain, fake, hands = make()
fake.pick = LumiPick(say="Whatever.", choice=99, text="")
feed(wl, state(window=dict(LIST, open_seconds=0.2)))
landed(wl)
at(1001.0)
reply, msgs = feed(wl, state(window=dict(LIST, open_seconds=1.2)))
check("nepostojeci broj: prvi red", (msgs[0], reply["window_plan"]["picks"]), ("LUMI je izabrala nepostojeci broj", [7]))

# ================================================================== tekst i ostalo

print("\n== polje za tekst ==")
at(1000.0)
wl, brain, fake, hands = make()
fake.pick = LumiPick(say="A name, finally.", choice=1, text="  Mila's  Book!! <3 ")
w = dict(TEXT, open_seconds=0.2)
feed(wl, state(window=w))
landed(wl)
at(1001.0)
reply, msgs = feed(wl, state(window=dict(w, open_seconds=1.2)))
check("tekst je ociscen", reply["window_plan"], {"id": 34, "response": 1, "picks": None, "text": {"lumi_text": "Mila's  Book 3"}})
check("ispis sa tekstom", msgs[-1], '  -> prozor: OK / tekst "Mila\'s  Book 3"')
feed(wl, state(window=dict(w, open_seconds=1.5, plan=reply["window_plan"])))
job = hands.jobs[0]
check("ruke kucaju isti tekst, pa klikcu OK", (job.task.typing, job.task.clicks), (
    [Typing("Mila's  Book 3")], [Target("OK", button=True)]))
check("istorija pominje tekst", wl.lead.history[-1]["did"], 'picked "OK" in the window "Name the book" and typed "Mila\'s  Book 3"')
at(1000.0)
wl, brain, fake, hands = make()
fake.pick = LumiPick(say="No.", choice=2, text="ignored")
feed(wl, state(window=dict(w, open_seconds=0.2)))
landed(wl)
at(1001.0)
reply, _ = feed(wl, state(window=dict(w, open_seconds=1.2)))
check("uz Cancel nema teksta", reply["window_plan"], {"id": 34, "response": 2, "picks": None, "text": None})
at(1000.0)
wl, brain, fake, hands = make()
fake.pick = LumiPick(say="Empty.", choice=1, text="***")
feed(wl, state(window=dict(w, open_seconds=0.2)))
landed(wl)
at(1001.0)
reply, _ = feed(wl, state(window=dict(w, open_seconds=1.2)))
check("prazan tekst postaje LUMI", reply["window_plan"]["text"], {"lumi_text": "LUMI"})

print("\n== nema sta da se bira (visestruki izbor) ==")
at(1000.0)
wl, brain, fake, hands = make()
reply, msgs = feed(wl, state(window=dict(MULTI, open_seconds=0.2)))
check("odmah cancel, bez poziva i bez ruku", (reply.get("window"), len(fake.calls), hands.jobs, msgs[1]),
      ({"id": 35, "response": "cancel"}, 0, [], "  -> nema sta da se bira - mod predaje cancel"))
at(1001.0)
check("komanda se ponavlja tek posle 2 s", "window" in feed(wl, state(window=dict(MULTI, open_seconds=1.2)))[0], False)
at(1002.5)
check("ponovo", feed(wl, state(window=dict(MULTI, open_seconds=2.7)))[0].get("window"), {"id": 35, "response": "cancel"})

print("\n== polja u odgovoru i potezi ==")
at(1000.0)
wl, brain, fake, hands = make()
check("bez prozora: samo windows", feed(wl, state())[0], {"windows": True})
reply, _ = feed(wl, state(window=dict(LIST, open_seconds=0.1)))
check("sa prozorom: windows i dalje", reply["windows"], True)
wl, brain, fake, hands = make()
brain.decide(state(window=dict(LIST, open_seconds=0.1)))
check("dok je prozor u stanju, LumiLead ne pita novi potez", len(fake.calls), 0)
at(1020.0)
fake.release.set()
brain.decide(state())
if brain.player._future is not None:
    futures.wait([brain.player._future], timeout=5)
check("bez prozora pita", [c["output_format"].__name__ for c in fake.calls], ["LumiTurn"])

# ================================================================== nit ruku (lazni ekran, lazan mis)

print("\n== run_window_job: klik tek posle move_at ==")


class TimedBackend(FakeBackend):
    """Lazne ruke koje pamte u koje vreme (lazni sat) je pao klik."""

    def __init__(self, clock, ui):
        super().__init__(clock, ui)
        self.down_times = []

    def button(self, down):
        if down:
            self.down_times.append(self.clock.now)
        super().button(down)


def hands_world(**job_fields):
    ui = FakePicker(ROW_NAMES, SIZES)
    clock = Clock()
    backend = TimedBackend(clock, ui)
    hands = Hands(backend, random.Random(7))
    fields = dict(window_id=1, rows=list(ROW_NAMES), opened=0.0, move_at=5.5, give_up_at=16.0, is_closed=lambda: ui.closed)
    fields.update(job_fields)
    job = HandsJob(**fields)
    job.task = Task(clicks=[Target("Mac and Cheese"), Target("Family Size (4)", below="Mac and Cheese")], rows=list(ROW_NAMES))
    return SimpleNamespace(ui=ui, clock=clock, backend=backend, hands=hands, eyes=FakeEyes(ui), job=job)


def player_grabs_mouse(world):
    """Igrac uzima mis: ruke to primete pri sledecem pokretu i staju."""
    world.hands.move_to(400, 400)
    world.backend.pos = (520, 460)
    try:
        world.hands.move_to(600, 300)
    except HandsStopped:
        pass


world = hands_world()
world.job.go.set()
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("ishod ok, igra je dobila tacan red i porciju", (outcome.ok, world.ui.picked), (True, ("Mac and Cheese", "Family Size (4)")))
check("prvi klik tek posle move_at (sat lazan)", world.backend.down_times[0] >= world.job.move_at, True)
check("pre klika kursor je vec usao u prozor (pogled + pokret)", world.eyes.looks >= 2 and world.backend.moves > 0, True)

print("\n== run_window_job: odluka nikad ne stize ==")
world = hands_world()
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("nema klika, ishod nije ok", (outcome.ok, outcome.why, world.backend.down_times, world.ui.picked),
      (False, "nema odluke na vreme", [], None))
check("cekalo je do give_up_at", world.clock.now >= world.job.give_up_at, True)

print("\n== run_window_job: igra nije u prvom planu ==")
world = hands_world()
world.job.go.set()
world.backend.exe = "opera.exe"
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("ruke stale, nema klika", (outcome.ok, outcome.stopped, "igra nije u prvom planu" in outcome.why, world.backend.down_times),
      (False, True, True, []))

print("\n== run_window_job: igrac pomerio mis pa miruje 10 s ==")
world = hands_world()
world.job.go.set()
pauses = []
world.hands.on_player = pauses.append
player_grabs_mouse(world)
check("pauza igraca je poceta", pauses, [True])
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("ruke nastavile i kliknule", (outcome.ok, world.ui.picked), (True, ("Mac and Cheese", "Family Size (4)")))
check("tek posle 10 s mira", world.backend.down_times[0] >= PLAYER_QUIET_SECONDS, True)
check("pauza zavrsena", pauses, [True, False])
world = hands_world(give_up_at=8.0)
world.job.go.set()
player_grabs_mouse(world)
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("rok prosao pre mira: stale, mod preuzima, bez klika", (outcome.ok, outcome.stopped, outcome.why, world.backend.down_times),
      (False, True, "igrac drzi mis", []))

print("\n== run_window_job: prozor zatvoren pre move_at ==")
world = hands_world()
world.job.is_closed = lambda: world.clock.now >= 3.0
world.job.go.set()
outcome = run_window_job(world.job, world.hands, world.eyes, world.clock)
check("mod ga je zatvorio: ok, nema klika", (outcome.ok, outcome.why, world.backend.down_times), (True, "zatvoren pre klika", []))

print("\n== korak C: izlasci se odbijaju, porcija za vise, izbor Sima ==")
from simsbot import window_lead  # noqa: E402


class TextStrings:
    """Lazni GameStrings sa tekstovima iz testa (kljuc -> tekst)."""

    def __init__(self, table):
        self.strings = table

    def get(self, key, sim_name=None):
        return self.strings.get(int(key, 16) if isinstance(key, str) else key)


C_STRINGS = TextStrings({0xC001: "Hang Out?", 0xC002: "Mia wants to hang out at the park. Join them?",
                         0xC003: "Sure", 0xC004: "No thanks", 0xC005: "OK", 0xC006: "Cook",
                         0xC007: "Single Serving", 0xC008: "Group Serving", 0xC009: "Mac and Cheese",
                         0xC00A: "Chat With...", 0xC00B: "Package from the mail"})
HANGOUT_INVITE = {"id": 70, "type": "choice", "title_text": loc(0xC001), "body_text": loc(0xC002),
                  "choices": [{"id": 1, "label": loc(0xC003)}, {"id": 2, "label": loc(0xC004)}], "cancel_id": 2}
INVITE_ONLY_OK = {"id": 71, "type": "choice", "title_text": loc(0xC001), "body_text": loc(0xC002),
                  "choices": [{"id": 1, "label": loc(0xC005)}]}
COOK_WINDOW = {"id": 72, "type": "choice", "title_text": loc(0xC006), "body_text": loc(0xC00B),
               "choices": [{"id": 1, "label": loc(0xC005)}]}
SERVING_WINDOW = {"id": 73, "type": "picker", "title_text": loc(0xC006),
                  "rows": [{"id": 1, "enabled": True, "name": loc(0xC009), "serving": loc(0xC007)},
                           {"id": 2, "enabled": True, "name": loc(0xC009), "serving": loc(0xC008)}]}
SIM_PICKER_CHAT = {"id": 74, "type": "picker", "title_text": loc(0xC00A),
                   "rows": [{"id": 901, "enabled": True, "sim": "David Rogers"},
                            {"id": 902, "enabled": True, "sim": "Mia Moon"}]}


def decided_choice(window, lumi_pick):
    choices = window_lead.offer(window, C_STRINGS)
    picked = next(c for c in choices if c.label == lumi_pick)
    return window_lead.final_choice(window, choices, picked, C_STRINGS, []).label


def fallback_row(window, household):
    choices = window_lead.offer(window, C_STRINGS)
    return window_lead.fallback(window, choices, household).label


def window_prompt(window, household):
    choices = window_lead.offer(window, C_STRINGS)
    return window_lead.build_window_prompt({"name": "Ervin Rogers", "household": household}, window, choices,
                                           C_STRINGS)


check("poziv na izlazak je prepoznat", window_lead.is_outing(HANGOUT_INVITE, C_STRINGS), True)
check("obican prozor nije izlazak", window_lead.is_outing(COOK_WINDOW, C_STRINGS), False)
check("dugme za odbijanje", window_lead.decline_choice(window_lead.offer(HANGOUT_INVITE, C_STRINGS)).label, "No thanks")
check("LUMI kaze da: ipak se odbija", decided_choice(HANGOUT_INVITE, lumi_pick="Sure"), "No thanks")
check("LUMI odbije sama: ostaje", decided_choice(HANGOUT_INVITE, lumi_pick="No thanks"), "No thanks")
check("bez dugmeta za odbijanje: LUMI-in izbor", decided_choice(INVITE_ONLY_OK, lumi_pick="OK"), "OK")
check("izlazak: napomena u pitanju", "say no politely" in window_prompt(HANGOUT_INVITE, ["Ervin Rogers"]), True)
check("porcija za vise kad je dvoje u kuci",
      fallback_row(SERVING_WINDOW, household=["David Rogers", "Ervin Rogers"]), "Mac and Cheese - Group Serving")
check("sam u kuci: prvi red", fallback_row(SERVING_WINDOW, household=["Ervin Rogers"]), "Mac and Cheese - Single Serving")
check("dvoje u kuci: napomena o porciji",
      "cook for the household" in window_prompt(SERVING_WINDOW, ["David Rogers", "Ervin Rogers"]).lower(), True)
check("sam u kuci: bez napomene o porciji", "cook for the household" in window_prompt(SERVING_WINDOW, ["Ervin Rogers"]).lower(),
      False)
check("izbor Sima u telefonu", [c.label for c in window_lead.offer(SIM_PICKER_CHAT, C_STRINGS)],
      ["David Rogers", "Mia Moon"])

print("\n== poziv 'mogu li da dodjem' (proba 30.11. 18:20) ==")
from simsbot import window_lead as wl  # noqa: E402

VISIT = {"id": 46, "type": "choice", "text": "0xA623C36A", "ok_id": 10001, "cancel_id": 10002,
         "body_text": {"key": None, "tokens": ["Liberty Lee would like to come over to hang out. Is that okay?"]},
         "choices": []}
OK_C, CANCEL_C = wl.Choice(1, "OK", [], 10001, None, "OK"), wl.Choice(2, "Cancel", [], 10002, None, "Cancel")
DAY, NIGHT = {"time": ["13:54", 4]}, {"time": ["23:30", 4]}
pick_of = lambda choice, st: wl.final_choice(VISIT, [OK_C, CANCEL_C], choice, None, [], st).label  # noqa: E731
check("dolazak nije izlazak", (wl.is_visit(VISIT, None), wl.is_outing(VISIT, None)), (True, False))
check("danju se prihvata", (pick_of(CANCEL_C, DAY), pick_of(OK_C, DAY)), ("OK", "OK"))
check("nocu LUMI bira", (pick_of(CANCEL_C, NIGHT), pick_of(OK_C, NIGHT)), ("Cancel", "OK"))
OUT = dict(VISIT, text="0x1", body_text={"key": None, "tokens": ["Want to go out tonight?"]})
check("izlazak se i dalje odbija", wl.final_choice(OUT, [OK_C, wl.Choice(2, "No", [], 10002, None, "No")], OK_C, None, [], DAY).label, "No")

print("\n== ko zove (proba 30.11. 19:13) ==")
CALL = {"id": 50, "type": "choice", "title_text": None, "body_text": {"key": None, "tokens": ["Should I get to know Javon?"]}}
check("bez posiljaoca: kao i do sada", "It is from" in wl._window_text(CALL, None), False)
check("sa posiljaocem: LUMI zna ko prica",
      "It is from Liberty Lee: they are the one talking" in wl._window_text(dict(CALL, caller="Liberty Lee"), None), True)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
