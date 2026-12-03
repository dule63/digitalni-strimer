"""Proba 2.12. (20:08): prava stanja iz igre (tests/sims/data/proba-2026-12-02.json), bez igre, mreze i troska.

Svaka situacija koja je na probi posla naopako ostaje ovde kao test, da se ne vrati:
- 07:41, skola za 18 min: LUMI je dobila "use the time before for food and a wash", izabrala WC i tus;
  igra je odvela Sima u skolu usred posla.
- 10:15, Sim u skoli: ruke su i dalje klikcale tus; tus je ostao u redu igre i izvrsio se posle skole.
- 15:23, zabava 0: spisak je bio dobar, LUMI je napisala "phone for fun", a izabrala tus (napomena dva puta).
- 15:39, telefonski poziv: LUMI nije rekla nista (sirov odgovor nije zapisan, pa se nije znalo zasto).
- 19:04 (proba 19:00): traka "Welcome Wagon" gore levo je proglasena za meni; Esc je otvorio meni igre.

Druga proba 2.12. (20:42):
- "Fun is at zero, so ..." i "Fun is at two" izgovoreno; "Robin was rude, so ..." izmisljeno (nije se desilo).
- Budjenje u 07:48 za skolu u 08:00: san je isao SUPER_SPEED3, a pitanje je stiglo u 06:47.
- Robin u kuci: telefon biran tri puta, svaki put prekinut; zabava celo vece 0-7.
- Tisina: frizider, lampa i stolica - tri vica o predmetima za 5 minuta.
- Ruke: rok moda pred poslednjim natpisom, prozor igre usred WC-a, rokovi - ti testovi su u test_sims_actions.py
  i test_sims_clicks.py (sekcije "proba 2.12.").

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_proba.py
"""

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

import numpy as np  # noqa: E402

from replay_turn import GameStrings, LifeMemory, Recorder  # noqa: E402
from simsbot.action_lead import ActionLead  # noqa: E402
from simsbot.hands import screen  # noqa: E402
from simsbot.hands.input import Hands  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPlayer  # noqa: E402
from simsbot.notes import game_summary  # noqa: E402
from simsbot.lumi import tidy_say  # noqa: E402
from spoken import drop_numbers  # noqa: E402
from idle import FAMILY_GAP, StageIdle, _family  # noqa: E402

ok = True
STATES = json.loads((REPO / "tests" / "sims" / "data" / "proba-2026-12-02.json").read_text(encoding="utf-8"))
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


print("\n== 07:41, skola za 18 min ==")
prompt = turn_prompt(STATES["pre_skole_0741"])
items = offered(prompt)
check("ima pitanje", bool(items), True)
check("ne kaze 'wash' pred samu skolu", "use the time before for food and a wash" in prompt, False)
check("kaze da nema vremena za dugo", "No time for a shower" in prompt, True)
check("nema tusa ni kupanja na spisku", [i for i in items if "Shower" in i or "Bath" in i], [])
check("nema kuvanja na spisku", [i for i in items if i.startswith("Cook")], [])
check("WC i brza hrana ostaju", (any(i.startswith("Use (") for i in items), any("Quick Meal" in i for i in items)), (True, True))

print("\n== 15:23, posle skole, zabava 0 ==")
prompt = turn_prompt(STATES["posle_skole_1523"])
items = offered(prompt)
check("na spisku samo zabava", [i for i in items if "Shower" in i or "Use (" in i or "Quick Meal" in i], [])
check("zabava je tu: knjiga, a telefon tek kad druge zabave nema (proba 3.12.)",
      (any(i.startswith("Read Something") for i in items), "Phone: Play Game" in items), (True, False))
check("napomena o zabavi jednom", prompt.count("Fun is very low (0)"), 1)

print("\n== 10:15, Sim je u skoli ==")
check("opis igre kaze da je u skoli", "Right now: at school" in game_summary(STATES["u_skoli_1015"], []), True)
check("opis igre ne kaze da stoji", "nothing" in game_summary(STATES["u_skoli_1015"], []), False)


class FakeHands:
    def __init__(self):
        self.away, self.started = [], []

    def set_away(self, reason):
        self.away.append(reason)

    def start_click(self, job, events, done):
        self.started.append(job.label)


fake = FakeHands()
actions = ActionLead(fake, clock=lambda: 0.0)
actions.on_state(STATES["u_skoli_1015"], [])
check("Sim u skoli: ruke staju", fake.away[-1:], ["Sim nije kod kuce (skola ili posao)"])
actions.on_state(STATES["posle_skole_1523"], [])
check("Sim kod kuce: ruke smeju dalje", fake.away[-1:], [None])
backend = SimpleNamespace(foreground_exe=lambda: "TS4_x64.exe", cursor=lambda: (0, 0), now=lambda: 0.0)
hands = Hands(backend)
hands.away = "Sim nije kod kuce (skola ili posao)"
check("Hands.ready: van kuce ne rade (i usred pokreta)", hands.ready(), "Sim nije kod kuce (skola ili posao)")

print("\n== 15:39, telefonski poziv ==")
log_dir = Path(tempfile.mkdtemp(prefix="proba-"))
player = LumiPlayer(None, log_dir=log_dir)
player.log_turn({"turn": SimpleNamespace(say="Fun at zero, so Robin it is.", choice=1)}, "window", "", ["OK"])
row = json.loads(next(log_dir.glob("sims-lumi-*.jsonl")).read_text(encoding="utf-8").splitlines()[-1])
check("sirov odgovor se pamti kad se iz njega nesto izbaci", row.get("raw"), "Fun at zero, so Robin it is.")
window_prompt = (REPO / "prompts" / "sims_window.v2.md").read_text(encoding="utf-8") if (REPO / "prompts" / "sims_window.v2.md").exists() else ""
check("prompt prozora: bez brojeva", "Never say a number" in window_prompt, True)

print("\n== 19:04, traka 'Welcome Wagon' nije meni ==")
data = np.load(REPO / "tests" / "sims" / "data" / "welcome_wagon.npz")
image = np.zeros((1200, 1920, 3), dtype=np.uint8) + 60
image[0:200, 0:420] = data["top_left"]
image[440:560, 0:260] = data["go_here"]
Line = SimpleNamespace
lines = [Line(text="Welcome Wagon", box=(73, 117, 142, 17)), Line(text="Go Here", box=(103, 490, 74, 15))]
check("traka dogadjaja nije natpis menija", [l.text for l in screen.pie_labels(image, lines)], ["Go Here"])

print("\n== druga proba 2.12.: sta LUMI izgovara ==")
check("'Fun is at zero, so ...': ostaje samo radnja",
      tidy_say("Fun is at zero, so Ervin's pulling out the phone like it owes him money."),
      "Ervin's pulling out the phone like it owes him money.")
check("'Fun is at two, so ...'", tidy_say("Fun is at two, so he gets the phone back out. Priorities, Ervin."),
      "He gets the phone back out. Priorities, Ervin.")
check("'Robin was rude, so ...': izmisljen razlog ispada",
      tidy_say("Robin was rude, so Ervin is making a quick stop before bed. Dignity intact, mostly."),
      "Ervin is making a quick stop before bed. Dignity intact, mostly.")
check("broj recima tri reci od potrebe", drop_numbers("Fun is at two."), "")
check("obicna recenica ostaje", tidy_say("Robin wants to come over and Ervin is already acting like a host."),
      "Robin wants to come over and Ervin is already acting like a host.")
check("kratko 'so' ostaje (nema sta da ostane)", tidy_say("It is late, so bed."), "It is late, so bed.")
sims_persona = " ".join((REPO / "persona" / "sims.md").read_text(encoding="utf-8").split())
check("persona: zamisljati, ne izmisljati dogadjaje", "Imagining is not reporting" in sims_persona, True)
check("persona: LUMI nije u kuci", "nobody in the house can see you" in sims_persona, True)
check("persona: nema vise 'invent silly motives'", "invent silly motives" in sims_persona, False)

print("\n== druga proba 2.12.: budjenje za skolu ==")
speed_lead = LumiLead(Recorder(STRINGS), clock=lambda: 0.0, memory=LifeMemory(None))
check("02:47, skola za 5 h: san moze brzo", speed_lead.speed(STATES["spava_0247"]), "SPEED3")
check("05:47, skola za 2 h 12 min: brzina 2 (gasi SUPER_SPEED3)", speed_lead.speed(STATES["spava_0547"]), "SPEED2")

print("\n== druga proba 2.12.: zabava dok je Robin u kuci ==")
for key in ("gost_zabava_1901", "gost_zabava_2121"):
    prompt = turn_prompt(STATES[key])
    items = offered(prompt)
    check(key + ": telefon se ne nudi dok je gost tu", [i for i in items if i.startswith("Phone")], [])
    check(key + ": sala sa gostom je na spisku", any(i.startswith("Tell Funny Story (Robin") for i in items), True)
    check(key + ": bez 'Talking does not fix Fun' (protivreci sali)", "Talking does not fix Fun" in prompt, False)
    check(key + ": napomena o zabavi jednom", prompt.count("Fun is very low (0)"), 1)

print("\n== druga proba 2.12.: teme u tisini ==")
idle = StageIdle(25.0, clock=lambda: 0.0)
idle.in_game, idle._opened = True, True
idle.rng.seed(7)
picked = [idle.next_move() for _ in range(300)]
families = [_family(m) for m in picked]
close = [i for i in range(len(families)) if families[i] is not None
         and families[i] in families[max(0, i - FAMILY_GAP):i]]
check("predmeti u kuci: najvise jedna tema na FAMILY_GAP+1 poteza", close, [])
check("teme o predmetima i dalje dolaze", sum(f is not None for f in families) > 10, True)

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
