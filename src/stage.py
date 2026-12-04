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
import re
import time
from collections import deque, namedtuple
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import safety
from config import LOG_DIR
from idle import IDLE_MIN_GAP_SECONDS, StageIdle  # noqa: F401 (IDLE_MIN_GAP_SECONDS i za testove)
from main import IDLE_RECHECK_SECONDS, Pipeline, record_idle, record_reply
from selector import EVENT_LABEL, OWN_LABEL
from speech import deliver
from worn import PHRASE_LINES, worn_openers, worn_phrases, worn_words

log = logging.getLogger("stage")

GAME_LINE_MAX_AGE_SECONDS = 6.0   # (procena) recenica iz igre starija od ovoga se ne izgovara
RECENT_CHAT_LINES = 5             # toliko poslednjih poruka gledalaca ide u potez u igri
CHAT_WAIT_TARGET_SECONDS = 15.0   # poruka ne bi trebalo da ceka duze (meri se u logu)
CHAT_MAX_AGE_SECONDS = 25.0       # starija poruka se ne bira (proba 27.11: cekanja 13-28 s)
READ_SECONDS = (1.5, 4.0)         # LUMI "cita" poruku pre odgovora: kratka 1,5 s, duga do 4 s
READ_CHARS_PER_SECOND = 25.0      # (procena) brzina citanja posle prve 3 s
EARLIER_LINES = 12                # toliko svojih ranijih sala LUMI vidi kad prica u tisini
SILENT_WORDS_PER_SECOND = 2.5     # (procena) brzina glasa pri VOICE_SPEED ~0.95, za probu bez glasa
REPLY_PAUSE_SECONDS = (2.0, 5.0)  # posle odgovora chatu nasumicna pauza (bila 8-15 s, poruke su cekale predugo)

# Kraj strima (--minutes uz --stream): LUMI se odjavi svojim recima; ako model ne odgovori, jedna od ovih.
FAREWELL_MOVE = ("The stream is ending right now. Say goodbye to chat warmly: thank them for watching and hanging out, "
                 "and tell them you will see them soon. One or two short sentences, no question.")
FAREWELL_FALLBACK = ["Thanks for watching, everyone, that was a lot of fun. See ya soon!",
                     "That's it for today, chat. Thank you for hanging out with me and Ervin, see ya soon!"]
FAREWELL_THINK_SECONDS = 20.0    # najduze za recenicu od modela
FAREWELL_WAIT_SECONDS = 90.0     # najduze dok ne zavrsi ono sto prica i ne izgovori odjavu
CANNED = {
    "pause": ["Hang on, let me check something real quick.", "Wait, one sec, I need to look at this."],
    "resume": ["Okay, I'm back. Where were we?", "Alright, back to it."],
    "lumi_down": ["Hold on, my brain is lagging, give me a moment.", "Ugh, I'm buffering. One second, chat."],
}

_NEED_NUMBER = re.compile(r"\b(hunger|bladder|energy|fun|social|hygiene) \d+(?:\.\d+)?")

Turn = namedtuple("Turn", "kind payload")
# Delovi opisa igre (simsbot/notes.py) u kojima su imena ljudi; ostatak (njene recenice, radnje) nisu imena.
_NAME_PARTS = re.compile(r"(?:you play|In the house:|Walking past:)([^.]*)")


def _people_names(notes: str) -> list[str]:
    """Imena iz opisa igre, za worn_words (pregled 2.12.: "Suspect" iz njene recenice je vazio kao ime)."""
    return [word for part in _NAME_PARTS.findall(notes) for word in re.findall(r"[A-Z][a-z]+", part)]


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
        self.silent_pace = False    # bez glasa: pauza koliko bi trajao izgovor (sims_bot, proba bez glasa)
        self._goodbye: str | None = None     # odjava ceka na red (pre svega ostalog)
        self.closing = False                 # posle odjave LUMI vise ne prica
        self._goodbye_done = asyncio.Event()
        if self.idle is not None:
            self.idle = StageIdle(config.idle_chatter_seconds, clock)
        self._earlier: deque[str] = deque(maxlen=EARLIER_LINES)
        self._spoken: deque[str] = deque(maxlen=PHRASE_LINES)   # sve izgovoreno osim gotovih recenica
        self._kind = "idle"   # vrsta govora koja je upravo u toku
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
        if self.idle is not None:
            self.idle.in_game = bool(summary)

    async def farewell(self) -> str:
        """Kraj strima: LUMI se odjavi i posle toga cuti. Ceka da odjava bude izgovorena; vraca recenicu."""
        line = None
        if self.brain is not None:
            try:
                line = await asyncio.wait_for(
                    self.brain.idle(FAREWELL_MOVE, list(self.selector.context), 0.0, self.game_notes(),
                                    list(self._earlier), self.worn_now()), FAREWELL_THINK_SECONDS)
            except Exception:
                log.exception("Odjava od modela nije stigla - ide gotova recenica.")
        line = line or self.rng.choice(FAREWELL_FALLBACK)
        log.info("Kraj strima - LUMI se odjavljuje: %s", line)
        self._goodbye_done.clear()
        self._goodbye, self.closing = line, True
        self._wake.set()
        if self._responder is None:
            await self._speak("goodbye", line)
            return line
        try:
            await asyncio.wait_for(self._goodbye_done.wait(), FAREWELL_WAIT_SECONDS)
        except TimeoutError:
            log.warning("Odjava nije izgovorena za %.0f s - strim se gasi i bez nje.", FAREWELL_WAIT_SECONDS)
        return line

    def set_away(self, away: bool) -> None:
        """Sim je u skoli ili na poslu: tisina bez tema o igri (StageIdle.away)."""
        if self.idle is not None:
            self.idle.away = away

    def set_sleeping(self, sleeping: bool) -> None:
        """Sim spava: LUMI tada prica monolog (StageIdle)."""
        if self.idle is not None and self.idle.sleeping != sleeping:
            self.idle.sleeping = sleeping
            self._wake.set()

    def game_notes(self) -> str:
        return self._game_notes

    def worn_now(self) -> list[str]:
        """Izlizane reci u svemu sto je LUMI skoro izgovorila (igra, chat, tisina); imena iz opisa igre se ne broje.

        Sme da se zove iz niti igre (LumiLead.worn_feed): cita samo kopiju konteksta.
        """
        own = [m.text for m in list(self.selector.context) if m.user == OWN_LABEL]
        names = _people_names(self._game_notes)
        spoken = list(self._spoken)
        # Strim 3.12.: fraze i prva rec ("Ha,") kroz poslednjih 60 izgovorenih recenica, ne samo reci.
        return (worn_words(own, names) + [f'"{phrase}"' for phrase in worn_phrases(spoken, names)]
                + [f'starting with "{word}"' for word in worn_openers(spoken)])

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
        if self._goodbye is not None:
            text, self._goodbye = self._goodbye, None
            return Turn("goodbye", text)
        if self.closing:
            return None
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
        # Poruka koju jos cita je vazna: duga sala bi joj pojela rok (CHAT_MAX_AGE_SECONDS).
        if (self.idle is not None and not self.selector.candidates and self._on_screen()
                and self.idle.seconds_until_due() == 0.0):
            return Turn("idle", None)
        return None

    def _wait_seconds(self) -> float | None:
        """Koliko najduze ceka pre nove provere (budi je i say_game, say_canned, handle)."""
        waits = [self.selector.seconds_until_ready()]
        if self.events.pending():
            waits.append(self.selector.cooldown_left())
        if self.idle is not None:
            due = self.idle.seconds_until_due()
            waits.append(due if due > 0.0 and self._on_screen() else IDLE_RECHECK_SECONDS)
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

    async def _turn(self, speech) -> None:
        try:
            await speech
        except Exception:
            # Jedna losa poruka ne sme da ugasi LUMI za ostatak strima.
            log.exception("Greska pri odgovoru - nastavljam.")
        finally:
            self.selector.done()
            if self.idle is not None:
                self.idle.spoke(self._kind)

    async def _perform(self, turn: Turn) -> None:
        self._kind = turn.kind
        if turn.kind == "goodbye":
            try:
                await self._speak("goodbye", turn.payload)
            finally:
                self._goodbye_done.set()
        elif turn.kind in ("canned", "game"):
            await self._speak(turn.kind, turn.payload)
        elif turn.kind == "event":
            await self._react()
        elif turn.kind == "chat":
            await self._reply(*turn.payload)
        else:
            await self._idle_line()

    async def _idle_line(self) -> None:
        move, quiet = self.idle.next_move(), self.idle.quiet_for()
        log.info("Tisina %.0f s - LUMI sama prica: %s", quiet, move[:60])
        # Brojke potreba ostaju u igri: u sali zvuce kao status ("a stomach at thirty").
        game = _NEED_NUMBER.sub(r"\1", self.game_notes())
        line = await self.brain.idle(move, list(self.selector.context), quiet, game, list(self._earlier),
                                     self.worn_now())
        if not line:
            return
        self._earlier.append(line)
        record_idle(move, line)
        await self._speak("idle", line)

    async def _speak(self, kind: str, text: str, waited: float | None = None, since: float | None = None) -> None:
        print(f"\n  >> {text}\n")
        self.selector.add_own(text)
        self._log_spoken(kind, text, waited)
        if self.voice:
            await deliver(self.voice, self.avatar, text, since=since)
        elif self.silent_pace:
            # Proba 3.12. bez glasa: bez vremena izgovora recenice u snu su isle na 9 s. Pauza koliko bi trajao glas.
            await asyncio.sleep(len(text.split()) / SILENT_WORDS_PER_SECOND)

    async def _reply(self, target, context) -> None:
        reply = await self.brain.respond(target.user, target.text, context, self.game_notes(), self.worn_now())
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
        if kind != "canned":
            self._spoken.append(text)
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
