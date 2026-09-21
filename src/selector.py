"""Odluka o tome kojoj poruci vredi odgovoriti.

Bot ne sme da odgovara na svaku poruku: skupo je, a i nezanimljivo za
gledanje. Poruke se skupljaju u bafer, a kad LUMI zavrsi prethodni odgovor
i prodje kratka pauza, bira se najzanimljivija.
"""

import time
from collections import deque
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
    ) -> None:
        self.bot_name = bot_name.lower()
        # Pauza od kraja jednog odgovora do izbora sledeceg.
        self.cooldown = cooldown_seconds
        self.max_age = max_age_seconds
        # Kontekst koji ide modelu - ukljucuje i poruke na koje se ne odgovara.
        self.context: deque[ChatMessage] = deque(maxlen=context_size)
        self.candidates: list[ChatMessage] = []
        self.last_reply_at = float("-inf")
        # Gledalac -> kad je izabrana njegova poruka.
        self._answered_at: dict[str, float] = {}

    def add(self, user: str, text: str) -> None:
        """Prima poruku iz chata. Filtrirane ulaze u kontekst, ali ne u izbor."""
        msg = ChatMessage(user=user, text=text.strip(), received_at=time.monotonic())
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
        self.context.append(ChatMessage(user=OWN_LABEL, text=text, received_at=time.monotonic()))

    def add_event(self, text: str) -> None:
        self.context.append(ChatMessage(user=EVENT_LABEL, text=text, received_at=time.monotonic()))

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
        return max(0.0, self.last_reply_at + self.cooldown - time.monotonic())

    def seconds_until_ready(self) -> float | None:
        """Koliko jos do sledeceg izbora. None = nema kandidata, ceka se poruka."""
        now = time.monotonic()
        self._drop_stale(now)
        if not self.candidates:
            return None
        return max(0.0, self.last_reply_at + self.cooldown - now)

    def pick(self) -> tuple[ChatMessage | None, list[ChatMessage]]:
        """Vraca poruku za odgovor (ili None) i kontekst chata."""
        if self.seconds_until_ready() != 0.0:
            return None, list(self.context)

        best = max(self.candidates, key=self._score)
        self.candidates.clear()
        self._answered_at[best.user] = time.monotonic()
        return best, list(self.context)

    def done(self) -> None:
        """LUMI je zavrsila odgovor - odavde se racuna pauza do sledeceg."""
        self.last_reply_at = time.monotonic()
