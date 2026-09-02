"""Odluka o tome kojoj poruci vredi odgovoriti.

Bot ne sme da odgovara na svaku poruku: skupo je, a i nezanimljivo za
gledanje. Poruke se skupljaju u bafer, a na svakih par sekundi bira se
najzanimljivija - ili nijedna.
"""

import time
from collections import deque
from dataclasses import dataclass

import safety


@dataclass
class ChatMessage:
    user: str
    text: str
    received_at: float


class MessageSelector:
    def __init__(
        self,
        bot_name: str,
        cooldown_seconds: float = 10.0,
        context_size: int = 20,
        max_age_seconds: float = 60.0,
    ) -> None:
        self.bot_name = bot_name.lower()
        self.cooldown = cooldown_seconds
        self.max_age = max_age_seconds
        # Kontekst koji ide modelu - ukljucuje i poruke na koje se ne odgovara.
        self.context: deque[ChatMessage] = deque(maxlen=context_size)
        self.candidates: list[ChatMessage] = []
        self.last_reply_at = 0.0

    def add(self, user: str, text: str) -> None:
        """Prima poruku iz chata. Filtrirane ulaze u kontekst, ali ne u izbor."""
        msg = ChatMessage(user=user, text=text.strip(), received_at=time.monotonic())
        self.context.append(msg)

        allowed, _ = safety.allow_incoming(text)
        if allowed:
            self.candidates.append(msg)

    def _score(self, msg: ChatMessage) -> float:
        """Vise je zanimljivije. Namerno prosto - dorada dolazi sa iskustvom."""
        score = 0.0
        lowered = msg.text.lower()

        if self.bot_name in lowered:
            score += 10.0          # direktno obracanje
        if "?" in msg.text:
            score += 4.0           # pitanje
        if 15 <= len(msg.text) <= 200:
            score += 2.0           # ni jednorec ni esej
        score += min(len(msg.text) / 100.0, 1.0)

        return score

    def pick(self) -> tuple[ChatMessage | None, list[ChatMessage]]:
        """Vraca poruku za odgovor (ili None) i kontekst chata."""
        now = time.monotonic()

        # Bacamo kandidate koji su ostareli - odgovor na poruku od pre minut
        # deluje kao da bot kasni za razgovorom.
        self.candidates = [
            m for m in self.candidates if now - m.received_at <= self.max_age
        ]

        if now - self.last_reply_at < self.cooldown:
            return None, list(self.context)
        if not self.candidates:
            return None, list(self.context)

        best = max(self.candidates, key=self._score)
        self.candidates.clear()
        self.last_reply_at = now

        return best, list(self.context)
