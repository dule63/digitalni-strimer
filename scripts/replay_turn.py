"""Pusta snimak igre (logs/sims-DATUM.jsonl) kroz LUMI-in mozak i ispise svako pitanje za potez koje bi postavila.

    .venv\\Scripts\\python.exe scripts\\replay_turn.py logs\\sims-2026-11-27.jsonl              # sva pitanja
    .venv\\Scripts\\python.exe scripts\\replay_turn.py logs\\sims-2026-11-27.jsonl --send 3     # 3. pitanje posalje (trosi API)
    ... --send 3 --without "Adult Entertainer"   # isto, bez redova sa tim tekstom (trazenje okidaca odbijanja)

Odgovora nema (svaki potez "nije stigao"), pa mozak pita iz pocetka u svakom stanju. Chat iz strima nije u snimku;
--chat "ime: tekst" ga dodaje.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPlayer  # noqa: E402
from simsbot.memory import LifeMemory  # noqa: E402
from simsbot.strings import GameStrings  # noqa: E402


class Recorder(LumiPlayer):
    """Ne zove API: pamti pitanja; odgovor je uvek 'nije stigao'."""

    def __init__(self, strings):
        super().__init__(None, strings=strings)
        self.asked: list[tuple[str, list, object]] = []
        self._waiting = False

    def can_ask(self, now):
        return not self._waiting

    def ask(self, prompt, shown, game_time, now):
        self.asked.append((prompt, shown, game_time))
        self._waiting = True

    def take(self, now, messages):
        if not self._waiting:
            return None
        self._waiting = False
        return {"failed": "replay"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("log")
    parser.add_argument("--send", type=int, default=None, help="redni broj pitanja (od 1) koje se salje")
    parser.add_argument("--times", type=int, default=1)
    parser.add_argument("--without", action="append", default=[])
    parser.add_argument("--chat", action="append", default=[])
    args = parser.parse_args()

    strings = GameStrings(REPO_ROOT / "cache")
    recorder = Recorder(strings)
    now = [0.0]
    lead = LumiLead(recorder, clock=lambda: now[0], memory=LifeMemory(None))
    lead.chat_feed = lambda: args.chat
    for line in Path(args.log).read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        now[0] = datetime.fromisoformat(entry["ts"]).timestamp()
        before = len(recorder.asked)
        lead.decide(entry["state"])
        lead.decide(entry["state"])   # drugi prolaz: pitanje iz prvog je "stiglo" (nije), pa pita ponovo
        for prompt, shown, game_time in recorder.asked[before:]:
            print(f"\n===== pitanje {recorder.asked.index((prompt, shown, game_time)) + 1} "
                  f"({entry['ts'][11:19]}, igra {game_time}) =====")
            if args.send is None:
                print(prompt)
    if args.send is None:
        return

    prompt, shown, game_time = recorder.asked[args.send - 1]
    for cut in args.without:
        prompt = "\n".join(line for line in prompt.splitlines() if cut not in line)
    print(prompt)
    import anthropic
    from dotenv import load_dotenv
    load_dotenv(REPO_ROOT / ".env")
    sender = LumiPlayer(anthropic.Anthropic(), strings=strings)
    for attempt in range(args.times):
        result = sender._call(sender.persona.text(), prompt, shown, game_time)
        print(f"--- slanje {attempt + 1}: stop={result.get('stop_reason')} "
              f"{result.get('retry') or result.get('fatal') or ''} turn={result.get('turn')}")


if __name__ == "__main__":
    main()
