"""Stage - jedna LUMI na strimu dok igra Sims: jedan glas i jedan red za govor (sims_bot.py --stream).

Nasledjuje Pipeline iz main.py (chat, mozak za chat, glas, avatar, follow/sub/raid, caskanje kad je
tiho) i dodaje dva izvora govora: LUMI-ine recenice iz poteza u igri (say_game) i unapred napisane
recenice za pauzu i kad mozak ne odgovara (say_canned). Red, od najpreceg:

    unapred napisana > follow/sub/raid > odgovor chatu > recenica iz igre > sama zapocne

Poruku iz chata LUMI prvo "procita" (1,5-4 s), a posle odgovora chatu pravi pauzu od 2-5 s; za to
vreme se poruke skupljaju i bira se najzanimljivija, pa ne odgovara na svaku. Poruka starija od
CHAT_MAX_AGE_SECONDS se ne bira (odgovor na nju bi zvucao zakasnelo). Recenice iz igre idu i u toj pauzi.

Od recenica iz igre ceka samo najnovija, i samo dok je sveza (radnja je upravo zadata); zakasnela
se baca, jer bi zvucala kao da LUMI kasni za svojom igrom. Svaka izgovorena recenica ide u
logs/stage-DATUM.jsonl (za chat i koliko je poruka cekala).
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections import namedtuple
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import safety
from config import LOG_DIR
from main import IDLE_RECHECK_SECONDS, Pipeline, record_reply
from selector import EVENT_LABEL, OWN_LABEL
from speech import deliver

log = logging.getLogger("stage")

GAME_LINE_MAX_AGE_SECONDS = 6.0   # (procena) recenica iz igre starija od ovoga se ne izgovara
RECENT_CHAT_LINES = 5             # toliko poslednjih poruka gledalaca ide u potez u igri
CHAT_WAIT_TARGET_SECONDS = 15.0   # poruka ne bi trebalo da ceka duze (meri se u logu)
CHAT_MAX_AGE_SECONDS = 25.0       # starija poruka se ne bira (proba 27.11: cekanja 13-28 s)
READ_SECONDS = (1.5, 4.0)         # LUMI "cita" poruku pre odgovora: kratka 1,5 s, duga do 4 s
READ_CHARS_PER_SECOND = 25.0      # (procena) brzina citanja posle prve 3 s
REPLY_PAUSE_SECONDS = (2.0, 5.0)  # posle odgovora chatu nasumicna pauza (bila 8-15 s, poruke su cekale predugo)

CANNED = {
    "pause": ["Hang on, let me check something real quick.", "Wait, one sec, I need to look at this."],
    "resume": ["Okay, I'm back. Where were we?", "Alright, back to it."],
    "lumi_down": ["Hold on, my brain is lagging, give me a moment.", "Ugh, I'm buffering. One second, chat."],
}

Turn = namedtuple("Turn", "kind payload")


def read_seconds(msg) -> float:
    """Koliko LUMI cita poruku pre nego sto sme da je izabere (duza poruka, duze)."""
    return min(READ_SECONDS[1], READ_SECONDS[0] + len(msg.text) / READ_CHARS_PER_SECOND)


class Stage(Pipeline):
    def __init__(self, config, log_dir: Path = LOG_DIR, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(config)
        self.log_dir = log_dir
        self.clock = clock
        self.rng = random.Random()
        self.selector.clock = clock
        self.selector.read_delay = read_seconds
        self.selector.max_age = CHAT_MAX_AGE_SECONDS
        self._canned: list[str] = []
        self._game_line: tuple[str, float] | None = None
        self._game_notes = ""
        self._chat_snapshot: tuple[str, ...] = ()

    # ------------------------------------------------------------ ulazi (nit petlje)

    def say_game(self, text: str, made_at: float) -> None:
        """LUMI-ina recenica iz poteza u igri; ceka samo najnovija."""
        if text:
            self._game_line = (text, made_at)
            self._wake.set()

    def say_canned(self, kind: str) -> None:
        """Unapred napisana recenica (bez poziva modela): 'pause', 'resume', 'lumi_down'."""
        self._canned.append(self.rng.choice(CANNED[kind]))
        self._wake.set()

    def set_game(self, summary: str) -> None:
        self._game_notes = summary

    def game_notes(self) -> str:
        return self._game_notes

    def recent_chat(self) -> list[str]:
        """Poslednje poruke gledalaca ('ime: tekst') za potez u igri; sme da se zove iz druge niti."""
        return list(self._chat_snapshot)

    async def handle(self, event: dict) -> None:
        await super().handle(event)
        lines = [f"{m.user}: {m.text}" for m in self.selector.context
                 if m.user not in (OWN_LABEL, EVENT_LABEL) and safety.allow_incoming(m.text)[0]]
        self._chat_snapshot = tuple(lines[-RECENT_CHAT_LINES:])

    # ------------------------------------------------------------ red za govor

    def next_turn(self, now: float) -> Turn | None:
        """Sta LUMI sledece govori (i uzima to iz reda); None = nista sada."""
        if self._canned:
            return Turn("canned", self._canned.pop(0))
        if self.events.pending() and self.selector.cooldown_left() == 0.0:
            return Turn("event", None)
        target, context = self.selector.pick()
        if target is not None:
            return Turn("chat", (target, context))
        if self._game_line is not None:
            text, made_at = self._game_line
            self._game_line = None
            if now - made_at <= GAME_LINE_MAX_AGE_SECONDS:
                return Turn("game", text)
        if self.idle is not None and self._on_screen() and self.idle.seconds_until_due() == 0.0:
            return Turn("idle", None)
        return None

    def _wait_seconds(self) -> float | None:
        """Koliko najduze ceka pre nove provere (budi je i say_game, say_canned, handle)."""
        waits = [self.selector.seconds_until_ready()]
        if self.events.pending():
            waits.append(self.selector.cooldown_left())
        if self.idle is not None:
            waits.append(self.idle.seconds_until_due() if self._on_screen() else IDLE_RECHECK_SECONDS)
        waits = [w for w in waits if w is not None]
        return min(waits) if waits else None

    async def _respond_loop(self) -> None:
        while True:
            self._wake.clear()
            turn = self.next_turn(self.clock())
            if turn is not None:
                await self._turn(self._perform(turn))
                continue
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self._wait_seconds())
            except TimeoutError:
                pass

    async def _perform(self, turn: Turn) -> None:
        if turn.kind in ("canned", "game"):
            await self._speak(turn.kind, turn.payload)
        elif turn.kind == "event":
            await self._react()
        elif turn.kind == "chat":
            await self._reply(*turn.payload)
        else:
            await self._idle_line()

    async def _speak(self, kind: str, text: str, waited: float | None = None, since: float | None = None) -> None:
        print(f"\n  >> {text}\n")
        self.selector.add_own(text)
        self._log_spoken(kind, text, waited)
        if self.voice:
            await deliver(self.voice, self.avatar, text, since=since)

    async def _reply(self, target, context) -> None:
        reply = await self.brain.respond(target.user, target.text, context, self.game_notes())
        if not reply:
            self.selector.restore_passed()   # SKIP ili greska: ostale poruke ne nestaju
            return
        record_reply(target.user, target.text, reply)
        waited = self.clock() - target.received_at
        if waited > CHAT_WAIT_TARGET_SECONDS:
            log.warning("Poruka od %s je cekala %.1f s (cilj %.0f s).", target.user, waited, CHAT_WAIT_TARGET_SECONDS)
        self.selector.pause_after(self.rng.uniform(*REPLY_PAUSE_SECONDS))
        await self._speak("chat", reply, waited=waited, since=target.received_at)

    def _log_spoken(self, kind: str, text: str, waited: float | None) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "kind": kind, "text": text}
        if waited is not None:
            entry["waited"] = round(waited, 1)
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            with open(self.log_dir / f"stage-{today}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Recenica nije upisana u log.")
