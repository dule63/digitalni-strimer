"""Snimljena proba -> stari i novi LUMI-ini redovi (potezi u igri i pricanje u tisini), bez glasa i bez igre.

    .venv\\Scripts\\python.exe scripts\\speech_replay.py --log logs\\sims-2026-12-02.jsonl --from 18:00
    ... --turns 20 --idle 20     # koliko poteza i sala u tisini (podrazumevano 20 i 20)

Pusta stanja iz logs/sims-DATUM.jsonl kroz LUMI-in mozak (LumiLead) sa danasnjim promptovima i personom.
Kad je u snimku LUMI rekla recenicu iz igre (logs/sims-lumi-DATUM.jsonl), pita Claude-a isto pitanje i ispise
staru i novu recenicu. Na svakih ~30 s igre (14 s dok Sim spava) LUMI sama prica; stara sala iz tog trenutka je
iz logs/stage-DATUM.jsonl. Na kraju: koliko redova cita brojke, koliko tema u tisini je van igre, izlizane reci.

Trosi API (mali iznos, Haiku): svaki potez i svaka sala je jedan poziv. --from je UTC vreme iz logova (HH:MM).
"""

import argparse
import asyncio
import json
import os
import re
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO_ROOT / "src"), str(REPO_ROOT / "scripts")]

import anthropic  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from brain import Brain  # noqa: E402
from idle import GAME_TAG, SLEEP_TAG, StageIdle  # noqa: E402
from replay_turn import Recorder  # noqa: E402
from selector import OWN_LABEL, MessageSelector  # noqa: E402
from simsbot.lead import LumiLead  # noqa: E402
from simsbot.lumi import LumiPlayer, tidy_say  # noqa: E402
from simsbot.memory import LifeMemory  # noqa: E402
from simsbot.notes import game_summary  # noqa: E402
from simsbot.rules import sleeping  # noqa: E402
from simsbot.strings import GameStrings  # noqa: E402
from spoken import drop_numbers  # noqa: E402
from stage import _NEED_NUMBER  # noqa: E402
from worn import worn_words  # noqa: E402

IDLE_EVERY_SECONDS, IDLE_SLEEP_SECONDS = 30.0, 14.0
OLD_TIC = re.compile(r"suspect|case file|investigat|ranking", re.I)


def read_jsonl(path: Path, since: str) -> list[dict]:
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [row for row in rows if row.get("ts", "")[11:16] >= since]


def stamp(row: dict) -> float:
    return datetime.fromisoformat(row["ts"]).timestamp()


class Replay:
    def __init__(self, args) -> None:
        log = Path(args.log)
        day = log.stem.removeprefix("sims-")
        self.states = read_jsonl(log, args.since)
        self.old_turns = {stamp(r): r["say"] for r in read_jsonl(log.with_name(f"sims-lumi-{day}.jsonl"), args.since)
                          if r.get("say")}
        self.old_idle = [(stamp(r), r["text"]) for r in read_jsonl(log.with_name(f"stage-{day}.jsonl"), args.since)
                         if r.get("kind") == "idle"]
        self.max_turns, self.max_idle = args.turns, args.idle
        strings = GameStrings(REPO_ROOT / "cache")
        self.now = [0.0]
        self.player = Recorder(strings)
        self.lead = LumiLead(self.player, clock=lambda: self.now[0], memory=LifeMemory(None))
        self.sender = LumiPlayer(anthropic.Anthropic(), strings=strings)
        self.brain = Brain(os.environ["ANTHROPIC_API_KEY"])
        self.selector = MessageSelector(bot_name="lumi")
        self.idle = StageIdle(25.0, clock=lambda: self.now[0])
        self.idle.in_game = True
        self.earlier: deque[str] = deque(maxlen=12)
        self.rows: list[tuple[str, str, str, str]] = []   # (sat, vrsta, staro, novo)
        self.moves: list[str] = []
        self.lead.worn_feed = self.worn_now

    def worn_now(self) -> list[str]:
        own = [m.text for m in self.selector.context if m.user == OWN_LABEL]
        return worn_words(own, re.findall(r"[A-Z][a-z]+", self.game))

    @property
    def game(self) -> str:
        return getattr(self, "_game", "")

    async def run(self) -> None:
        used: set[float] = set()
        turns = idles = 0
        last_idle = 0.0
        for entry in self.states:
            state = entry["state"]
            self.now[0] = stamp(entry)
            before = len(self.player.asked)
            self.lead.decide(state)
            self._game = game_summary(state, list(self.lead.history), list(self.lead.recent_events))
            clock = (state.get("time") or ["?"])[0]
            due = [t for t in self.old_turns if t <= self.now[0] + 3 and t not in used]
            if due and len(self.player.asked) > before and turns < self.max_turns:
                await self._turn(state, clock, self.old_turns[due[-1]])
                used.update(due)
                turns += 1
            self.idle.sleeping = sleeping(state.get("doing")) is not None
            gap = IDLE_SLEEP_SECONDS if self.idle.sleeping else IDLE_EVERY_SECONDS
            if self.now[0] - last_idle >= gap and idles < self.max_idle and state.get("needs"):
                last_idle = self.now[0]
                await self._idle_line(clock)
                idles += 1
            if turns >= self.max_turns and idles >= self.max_idle:
                break

    async def _turn(self, state: dict, clock: str, old: str) -> None:
        prompt, shown, game_time = self.player.asked[-1]
        result = await asyncio.to_thread(self.sender._call, self.sender.persona.text(), prompt, shown, game_time)
        turn = result.get("turn")
        if turn is None:
            self.rows.append((clock, "igra", old, "(bez poteza)"))
            return
        say = tidy_say(turn.say)
        self.lead.history.append({"say": say, "did": list(turn.names), "time": clock, "kind": "free"})
        if say:
            self.selector.add_own(say)
        self.rows.append((clock, "igra", old, say))

    async def _idle_line(self, clock: str) -> None:
        move = self.idle.next_move()
        self.moves.append(move)
        game = _NEED_NUMBER.sub(r"\1", self.game)
        line = await self.brain.idle(move, list(self.selector.context), 30.0, game, list(self.earlier), self.worn_now())
        self.idle.spoke("idle")
        if line:
            self.earlier.append(line)
            self.selector.add_own(line)
        old = min(self.old_idle, key=lambda row: abs(row[0] - self.now[0]))[1] if self.old_idle else ""
        self.rows.append((clock, "tisina", old, line or "(cuti)"))

    def report(self) -> None:
        for clock, kind, old, new in self.rows:
            print(f"{clock} {kind.upper()}\n   pre  [{len(old.split()):2}]: {old}\n   posle[{len(new.split()):2}]: {new}")
        new_lines = [new for _, _, _, new in self.rows if not new.startswith("(")]
        old_lines = [old for _, _, old, _ in self.rows if old]
        idle_lines = [new for _, kind, _, new in self.rows if kind == "tisina" and not new.startswith("(")]
        moves = {m for m in self.moves}
        real = self.idle._moves
        off_game = sum(1 for m in self.moves if any(m == r.removeprefix(GAME_TAG) and not r.startswith((GAME_TAG, SLEEP_TAG))
                                                    for r in real))
        print("\n== provera ==")
        print(f"redova: {len(new_lines)} novih, {len(old_lines)} starih")
        print(f"cita brojke: staro {sum(drop_numbers(x) != x for x in old_lines)}, novo {sum(drop_numbers(x) != x for x in new_lines)}")
        print(f"tema u tisini van igre: {off_game} od {len(self.moves)} ({len(moves)} razlicitih)")
        print(f"suspect/case file/istraga/rang: staro {sum(bool(OLD_TIC.search(x)) for x in old_lines)}, "
              f"novo {sum(bool(OLD_TIC.search(x)) for x in new_lines)}")
        if idle_lines:
            print(f"duzina sale u tisini: najvise {max(len(x.split()) for x in idle_lines)} reci, "
                  f"prosek {sum(len(x.split()) for x in idle_lines) / len(idle_lines):.1f}")
        print("izlizane reci na kraju:", ", ".join(self.worn_now()) or "nema")
        print(self.brain.usage_summary())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True, help=r"logs\sims-DATUM.jsonl")
    parser.add_argument("--from", dest="since", default="00:00", help="UTC HH:MM iz logova")
    parser.add_argument("--turns", type=int, default=20)
    parser.add_argument("--idle", type=int, default=20)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv(REPO_ROOT / ".env")
    replay = Replay(args)
    asyncio.run(replay.run())
    replay.report()


if __name__ == "__main__":
    main()
