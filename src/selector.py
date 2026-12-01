"""Odluka o tome kojoj poruci vredi odgovoriti.

Bot ne sme da odgovara na svaku poruku: skupo je, a i nezanimljivo za
gledanje. Poruke se skupljaju u bafer, a kad LUMI zavrsi prethodni odgovor
i prodje kratka pauza, bira se najzanimljivija.
"""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import safety

# Uzastopne poruke istog gledaoca spajaju se u jednu ovim separatorom.
MERGE_SEPARATOR = " / "

# Pod ovim imenom LUMI-ine recenice stoje u kontekstu. Twitch ime ne moze
# biti krace od 4 znaka, pa se ne moze pomesati sa gledaocem.
OWN_LABEL = "You"
# Pod ovim imenom stoje follow, sub i raid - da LUMI posle zna sta se desilo.
EVENT_LABEL = "[stream event]"

# "?" od gledaoca kome je LUMI upravo odgovorila znaci "hej, cujes li me" -
# odgovor je vec na putu (Twitch video kasni), pa ga ne racunamo kao novo pitanje.
FOLLOWUP_WINDOW_SECONDS = 30.0


def has_content(text: str) -> bool:
    """False za poruke bez ijednog slova ili broja, npr. ? ili !!! ili ..."""
    return any(ch.isalnum() for ch in text)


@dataclass
class ChatMessage:
    user: str
    text: str
    received_at: float


class MessageSelector:
    def __init__(
        self,
        bot_name: str,
        cooldown_seconds: float = 3.0,
        context_size: int = 20,
        max_age_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.bot_name = bot_name.lower()
        # Pauza od kraja jednog odgovora do izbora sledeceg.
        self.cooldown = cooldown_seconds
        self.base_cooldown = cooldown_seconds
        self._pending_pause: float | None = None   # pause_after: duza pauza posle sledeceg done()
        self.clock = clock
        # Koliko LUMI "cita" poruku pre nego sto moze da je izabere (Stage postavlja 3-7 s).
        self.read_delay: Callable[[ChatMessage], float] = lambda msg: 0.0
        self.max_age = max_age_seconds
        # Kontekst koji ide modelu - ukljucuje i poruke na koje se ne odgovara.
        self.context: deque[ChatMessage] = deque(maxlen=context_size)
        self.candidates: list[ChatMessage] = []
        self._passed: list[ChatMessage] = []   # ostale iz poslednjeg izbora (pick)
        self.last_reply_at = float("-inf")
        # Gledalac -> kad je izabrana njegova poruka.
        self._answered_at: dict[str, float] = {}

    def add(self, user: str, text: str) -> None:
        """Prima poruku iz chata. Filtrirane ulaze u kontekst, ali ne u izbor."""
        msg = ChatMessage(user=user, text=text.strip(), received_at=self.clock())
        self.context.append(msg)

        allowed, _ = safety.allow_incoming(text)
        if not allowed:
            return

        if not has_content(msg.text):
            answered_at = self._answered_at.get(user, float("-inf"))
            if msg.received_at - answered_at <= FOLLOWUP_WINDOW_SECONDS:
                return

        # "Will there be games" pa "?" je jedno pitanje, ne dva. Pravimo nov
        # objekat jer je stari i u kontekstu, gde poruke ostaju odvojene.
        for i, pending in enumerate(self.candidates):
            if pending.user == user:
                self.candidates[i] = ChatMessage(
                    user=user,
                    text=pending.text + MERGE_SEPARATOR + msg.text,
                    received_at=msg.received_at,
                )
                return
        self.candidates.append(msg)

    def add_own(self, text: str) -> None:
        """LUMI-ina izgovorena recenica - da zna sta je vec rekla."""
        self.context.append(ChatMessage(user=OWN_LABEL, text=text, received_at=self.clock()))

    def add_event(self, text: str) -> None:
        self.context.append(ChatMessage(user=EVENT_LABEL, text=text, received_at=self.clock()))

    def _score(self, msg: ChatMessage) -> float:
        """Vise je zanimljivije. Namerno prosto - dorada dolazi sa iskustvom."""
        text = msg.text
        if not has_content(text):
            return -1.0            # samo "?" ili "!!!" - bira se tek ako nema nicega

        score = 0.0
        if self.bot_name in text.lower():
            score += 10.0          # direktno obracanje
        if "?" in text and len(text.split()) >= 2:
            score += 4.0           # pravo pitanje, ne samo "yo?"
        if 15 <= len(text) <= 200:
            score += 2.0           # ni jednorec ni esej
        score += min(len(text) / 100.0, 1.0)

        return score

    def _drop_stale(self, now: float) -> None:
        # Odgovor na poruku od pre minut deluje kao da bot kasni za razgovorom.
        self.candidates = [
            m for m in self.candidates if now - m.received_at <= self.max_age
        ]

    def cooldown_left(self) -> float:
        """Koliko jos traje pauza posle poslednjeg govora."""
        return max(0.0, self.last_reply_at + self.cooldown - self.clock())

    def _read_at(self, msg: ChatMessage) -> float:
        return msg.received_at + self.read_delay(msg)

    def seconds_until_ready(self) -> float | None:
        """Koliko jos do sledeceg izbora (pauza je prosla i bar jedna poruka je procitana). None = nema kandidata."""
        now = self.clock()
        self._drop_stale(now)
        if not self.candidates:
            return None
        first_read = min(self._read_at(m) for m in self.candidates)
        return max(0.0, self.last_reply_at + self.cooldown - now, first_read - now)

    def pick(self) -> tuple[ChatMessage | None, list[ChatMessage]]:
        """Vraca poruku za odgovor (ili None) i kontekst chata."""
        if self.seconds_until_ready() != 0.0:
            return None, list(self.context)

        now = self.clock()
        read = [m for m in self.candidates if self._read_at(m) <= now]
        best = max(read, key=self._score)
        # Ostale procitane cekaju u _passed: ako LUMI ovu preskoci (SKIP), restore_passed ih vraca.
        # Neprocitane (stigle malopre) ostaju kandidati.
        self._passed = [m for m in read if m is not best]
        self.candidates = [m for m in self.candidates if m not in read]
        self._answered_at[best.user] = self.clock()
        return best, list(self.context)

    def pause_after(self, seconds: float) -> None:
        """Posle ovog govora (odgovor chatu) pauza do sledeceg izbora je duza; vazi samo jednom."""
        self._pending_pause = seconds

    def restore_passed(self) -> None:
        """Izabrana poruka nije dobila odgovor (SKIP ili greska): ostale iz istog izbora opet cekaju."""
        self.candidates = self._passed + self.candidates
        self._passed = []

    def done(self) -> None:
        """LUMI je zavrsila odgovor - odavde se racuna pauza do sledeceg."""
        self.last_reply_at = self.clock()
        self.cooldown = self._pending_pause if self._pending_pause is not None else self.base_cooldown
        self._pending_pause = None
