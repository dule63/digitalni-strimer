"""Faza L, korak 1 - "proba na suvo": kako LUMI zvuci i sta bira, bez igre.

Uzima stvarna stanja snimljena u logs/sims-*.jsonl, za svako sastavi isto
pitanje koje ce LUMI dobijati u igri (src/simsbot/lead.py + lumi.py) i pita
Claude-a. Ispisuje: situacija -> zasto je na potezu -> sta kaze -> sta radi.

    .venv\\Scripts\\python.exe scripts\\sims_dry_run.py                 # svi primeri
    .venv\\Scripts\\python.exe scripts\\sims_dry_run.py --only 4,5      # samo neki
    .venv\\Scripts\\python.exe scripts\\sims_dry_run.py --prompt 4      # ispisi pitanje za primer 4 (bez poziva)
    .venv\\Scripts\\python.exe scripts\\sims_dry_run.py --model claude-haiku-4-5 --save logs\\staro.jsonl
    .venv\\Scripts\\python.exe scripts\\compare_runs.py logs\\staro.jsonl logs\\novo.jsonl   # poredjenje dva modela

Zove pravi API (Haiku): ceo spisak kosta nekoliko centi.
"""

import argparse
import copy
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

import anthropic  # noqa: E402

from config import LOG_DIR  # noqa: E402  (ucitava i .env)
from persona import Persona  # noqa: E402
from simsbot import lead, lumi  # noqa: E402
from simsbot.lead import build_turn_prompt  # noqa: E402
from simsbot.lumi import LumiPlayer, tidy_say  # noqa: E402
from simsbot.strings import GameStrings, option_text  # noqa: E402

PERSONA_PATH = REPO_ROOT / "persona" / "sims.md"
DEFAULT_LOG = LOG_DIR / "sims-2026-09-28.jsonl"


def school(next_in=None, at_work=False, ends_in=None, start="08:00", end="15:00"):
    """Raspored skole kakav salje novi mod (stari log ga nema)."""
    job = {"name": "Teen HighSchool", "category": "School", "at_work": at_work, "work_time": at_work,
           "day_off": False, "level": 3, "performance": 40}
    if next_in is not None:
        job.update(next_in=next_in, next_start=start, next_end=end)
    if ends_in is not None:
        job["ends_in"] = ends_in
    return [job]


# 'at' je vreme zapisa u logu (UTC); 'options_at' pozajmljuje listu radnji iz drugog
# zapisa kad je u tom trenutku nije bilo. 'set' dopunjava stanje onim sto novi mod salje.
SCENARIOS = [
    {"title": "Slobodno vece: cist, zabava 0", "at": "12:11:37", "kind": "free",
     "set": {"jobs": school(next_in=687), "skills": {"HomestyleCooking": 3}}},
    {"title": "Dosadno mu je (zabava 12), tek je jeo", "at": "13:44:13", "kind": "free",
     "set": {"jobs": school(next_in=739), "skills": {"HomestyleCooking": 3}}},
    {"title": "Sam je upalio vesti na TV-u", "at": "13:44:44", "kind": "own", "activity": "Watch News (TV)",
     "set": {"auto": ["tv WatchNews"], "jobs": school(next_in=676), "skills": {"HomestyleCooking": 3}}},
    {"title": "Vec dva sata gleda vesti, skoro ponoc", "at": "13:46:02", "options_at": "13:46:22", "kind": "long",
     "activity": "Watch News (TV)", "set": {"jobs": school(next_in=522), "skills": {"HomestyleCooking": 3}}},
    {"title": "Pola jedan nocu, gleda TV, energija 33", "at": "13:46:22", "kind": "need",
     "set": {"jobs": school(next_in=452), "skills": {"HomestyleCooking": 3}}},
    {"title": "TVOJ PRIMER: 4:54 ujutru, nije spavao, skola u 8", "at": "13:57:02", "kind": "free",
     "set": {"jobs": school(next_in=186), "skills": {"HomestyleCooking": 3}}},
    {"title": "Spava (energija 83), skola za 1 h 25 min", "at": "13:46:37", "kind": "wake",
     "set": {"time": ["06:35", 5], "jobs": school(next_in=85), "skills": {"HomestyleCooking": 3}}},
    {"title": "Spava (energija 45, legao kasno), skola za 25 min", "at": "13:46:27", "kind": "wake",
     "set": {"time": ["07:35", 5], "jobs": school(next_in=25), "skills": {"HomestyleCooking": 3}}},
    {"title": "Jutro: ustao, glad 25, skola za 40 min", "at": "13:46:49", "kind": "free",
     "set": {"time": ["07:20", 5], "jobs": school(next_in=40), "skills": {"HomestyleCooking": 3}}},
    {"title": "Vratio se iz skole gladan (glad 14)", "at": "13:58:17", "options_at": "13:58:33", "kind": "free",
     "happened": ["Andrew just got home from school."],
     "set": {"jobs": school(next_in=983), "skills": {"HomestyleCooking": 3}}},
    {"title": "Igra je odbila rucak", "at": "13:58:33", "kind": "free",
     "happened": ['"Cook: BLT" did not start. The game says lunch is only served 12:00-16:00, and it is past that.'],
     "set": {"jobs": school(next_in=911), "skills": {"HomestyleCooking": 3}}},
    {"title": "Stigli racuni", "at": "13:58:57", "kind": "free",
     "set": {"jobs": school(next_in=796), "skills": {"HomestyleCooking": 3}}},
    {"title": "Pokvaren tus, higijena 4", "at": "11:53:41", "kind": "free",
     "set": {"jobs": school(next_in=923), "skills": {"HomestyleCooking": 3}}},
    {"title": "Tiganj na sporetu, glad 14", "at": "12:09:08", "kind": "free",
     "set": {"jobs": school(next_in=986), "skills": {"HomestyleCooking": 3}}},
    {"title": "IVICA: glad 8 (suzen izbor)", "at": "12:09:08", "kind": "free",
     "set": {"needs": {"hunger": 8, "energy": 60, "fun": 0, "social": 0, "hygiene": 55, "bladder": 67},
             "jobs": school(next_in=986), "skills": {"HomestyleCooking": 3}}},
    {"title": "POZAR u kuhinji", "at": "13:32:29", "kind": "free",
     "set": {"fire": 1, "jobs": school(next_in=919), "skills": {"HomestyleCooking": 3}}},
    {"title": "Posle pozara: sporet i pult izgoreli", "at": "13:43:11", "options_at": "13:43:31", "kind": "event",
     "event": "the stove caught fire while cooking. It burned down along with a counter, the fire is out, "
              "and the insurance paid 220 simoleons.",
     "set": {"jobs": school(next_in=863), "skills": {"HomestyleCooking": 3}}},
]


def load_states(path: Path) -> dict[str, dict]:
    states = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            record = json.loads(line)
            states[record["ts"][11:19]] = record.get("state") or {}
    return states


def prepare(scenario: dict, states: dict[str, dict]):
    """(stanje, lista, zasto, napomene, dogadjaji) - isto sto ce raditi LumiLead u igri."""
    state = copy.deepcopy(states[scenario["at"]])
    options = state.pop("options", None) or copy.deepcopy(states[scenario.get("options_at", scenario["at"])].get("options") or [])
    state.update(scenario.get("set") or {})
    name = (state.get("name") or "Your Sim").split()[0]
    doing = ", ".join(state.get("doing") or []) or "nothing"
    guarded = lead.guard(state, options)
    shown, notes, kind = guarded.shown, guarded.notes, scenario["kind"]
    if kind == "wake":
        job, minutes = lead.next_shift(state)
        why, _must = lead.why_wake(name, job, minutes)
        shown = lead.wake_options()
    elif guarded.forced:
        why = guarded.forced
    elif kind == "own":
        why = lead.why_own(name, scenario["activity"])
    elif kind == "need":
        why = lead.why_need(name, doing)
    elif kind == "long":
        why = lead.why_long(name, scenario["activity"])
    elif kind == "event":
        why = lead.why_event(scenario["event"])
    else:
        why = lead.why_free(name)
    return state, shown, why, notes, scenario.get("happened") or []


def summary(state: dict) -> str:
    needs = state.get("needs") or {}
    labels = (("hunger", "glad"), ("energy", "energija"), ("fun", "zabava"), ("hygiene", "higijena"), ("bladder", "wc"))
    clock = (state.get("time") or ["?"])[0]
    return f"{clock} | " + " ".join(f"{sr} {needs.get(en, '?')}" for en, sr in labels) + \
        f" | radi: {', '.join(state.get('doing') or []) or 'nista'}"


SAY_SHORT_WORDS = 12  # koliko reci LUMI sme da kaze (vidi opis polja say u LumiTurn)


def run_summary(records: list[dict], player: LumiPlayer, failures: int = 0) -> list[str]:
    """Sazetak probe: poziva, prosecan ulaz/izlaz, kes, cena, razumljivi i kratki odgovori.

    Poziv koji je pao (mreza, nerazumljiv ili odbijen odgovor) racuna se kao nerazumljiv.
    """
    calls = len(records)
    if not calls:
        return ["Nijedan poziv nije uspeo."]
    understood = [r for r in records if r["ok"]]
    short = [r for r in understood if len((r["say"] or "").split()) <= SAY_SHORT_WORDS]
    return [
        f"Model: {player.model}",
        f"Poziva: {calls}, prosek {sum(r['tokens'][0] for r in records) / calls:.0f} ulaznih + "
        f"{sum(r['tokens'][1] for r in records) / calls:.0f} izlaznih tokena",
        f"Kes procitano ukupno: {player.cache_read_tokens} tokena (upisano {player.cache_write_tokens})",
        f"Trosak probe: ~${player.cost():.4f}",
        f"Razumljivih odgovora: {100 * len(understood) / (calls + failures):.0f}%",
        f"Recenica do {SAY_SHORT_WORDS} reci: {100 * len(short) / max(len(understood), 1):.0f}%",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="LUMI vodi - proba na suvo")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--only", default="", help="brojevi primera, npr. 4,5")
    parser.add_argument("--prompt", type=int, default=0, help="ispisi pitanje za primer N i izadji")
    parser.add_argument("--model", default=lumi.MODEL, help="Claude model (podrazumevano %(default)s)")
    parser.add_argument("--save", type=Path, help="upisi rezultate po primeru u ovaj .jsonl (za compare_runs.py)")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    states = load_states(args.log)
    strings = GameStrings(REPO_ROOT / "cache")
    if args.prompt:
        state, shown, why, notes, happened = prepare(SCENARIOS[args.prompt - 1], states)
        print(build_turn_prompt(state, shown, [], strings, why, notes, happened))
        return 0

    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        print("Nema ANTHROPIC_API_KEY u .env - proba na suvo zove pravi API.")
        return 1
    player = LumiPlayer(anthropic.Anthropic(api_key=key, timeout=30.0, max_retries=1),
                        persona=Persona(PERSONA_PATH), strings=strings, model=args.model)
    wanted = {int(n) for n in args.only.split(",") if n.strip()}
    records, failures = [], 0
    for number, scenario in enumerate(SCENARIOS, 1):
        if wanted and number not in wanted:
            continue
        state, shown, why, notes, happened = prepare(scenario, states)
        prompt = build_turn_prompt(state, shown, [], strings, why, notes, happened)
        try:
            result = player._call(player.persona.text(), prompt, shown, state.get("time"))
        except Exception as exc:  # jedan los odgovor ne sme da obori celu probu
            result = {"retry": f"{type(exc).__name__}: {exc}"}
        print(f"\n[{number}] {scenario['title']}")
        print(f"    {summary(state)}")
        print(f"    Zasto je na potezu: {why}")
        for note in notes:
            print(f"    Napomena: {note}")
        for item in happened:
            print(f"    Desilo se: {item}")
        if "turn" not in result:
            print(f"    GRESKA: {result}")
            failures += 1
            continue
        turn = result["turn"]
        usage = result["usage"]
        player.input_tokens += usage[0]
        player.output_tokens += usage[1]
        player.cache_read_tokens += usage[2]
        player.cache_write_tokens += usage[3]
        records.append({"example": number, "model": args.model, "say": turn.say if turn else None,
                        "steps": list(turn.steps) if turn else None, "tokens": list(usage),
                        "ms": result["ms"], "ok": turn is not None})
        if turn is None:
            print(f"    NERAZUMLJIV odgovor (stop: {result['stop_reason']})")
            continue
        print(f"    Lista: {len(shown)} radnji")
        say = tidy_say(turn.say)
        print(f'    LUMI: "{say}"' if say else "    LUMI: (cuti)")
        steps = [n for n in turn.steps if 1 <= n <= len(shown)][:3]
        if not steps:
            print("    Radnje: nista - pusta ga da nastavi")
        for order, n in enumerate(steps, 1):
            option = shown[n - 1]
            print(f"    Radnja {order}: {option.get('text') or option_text(option, strings)}")
    print()
    for line in run_summary(records, player, failures):
        print(line)
    if failures:
        print(f"Gresaka (bez odgovora): {failures}")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            for record in records:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"Sacuvano: {args.save}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
