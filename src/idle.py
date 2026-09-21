"""Caskanje kad je chat tih: kada LUMI sama progovori i o cemu.

Posle zadate tisine LUMI zapocne nesto sama. Ako na to niko ne odgovori,
razmak do sledeceg se postepeno povecava - da ne trosi glas pricajuci
praznoj sobi - a prva poruka iz chata ga vraca na pocetni.
"""

import logging
import random
import time
from collections import deque
from pathlib import Path

from config import REPO_ROOT

log = logging.getLogger(__name__)

MOVES_PATH = REPO_ROOT / "persona" / "idle.md"
SEPARATOR = "\n---\n"

# Svaki sledeci razmak je ovoliko puta duzi, do zadatog maksimuma.
BACKOFF_FACTOR = 1.5
# Isti potez se ne ponavlja dok ne prodje ovoliko drugih.
NO_REPEAT = 3

OPENING_MOVE = (
    "The stream just started. Open it: say hi to whoever is here and set the "
    "vibe for today. Don't ask how everyone is doing."
)
FALLBACK_MOVE = "Say whatever is on your mind right now, as long as it is not about chat being quiet."


class IdleChatter:
    def __init__(
        self,
        base_seconds: float,
        max_seconds: float,
        moves_path: Path = MOVES_PATH,
    ) -> None:
        self.base = base_seconds
        self.max = max(max_seconds, base_seconds)
        self.path = moves_path
        self._moves: list[str] = []
        self._mtime = 0.0
        self._recent: deque[str] = deque(maxlen=NO_REPEAT)
        self._last_activity = time.monotonic()
        self._streak = 0          # koliko puta je progovorila bez odgovora chata
        self._opened = False

    @property
    def interval(self) -> float:
        return min(self.base * BACKOFF_FACTOR ** self._streak, self.max)

    def chat_activity(self) -> None:
        """Neko je nesto napisao - tisina se racuna ispocetka, razmak je opet kratak."""
        self._last_activity = time.monotonic()
        self._streak = 0

    def spoke(self) -> None:
        """LUMI je zavrsila da prica (odgovor ili caskanje)."""
        self._last_activity = time.monotonic()
        self._opened = True

    def quiet_for(self) -> float:
        return time.monotonic() - self._last_activity

    def seconds_until_due(self) -> float:
        return max(0.0, self.interval - self.quiet_for())

    def next_move(self) -> str:
        """Bira potez i broji ga kao jos jedan pokusaj bez odgovora chata."""
        self._streak += 1
        if not self._opened:
            return OPENING_MOVE

        moves = self._load()
        fresh = [m for m in moves if m not in self._recent] or moves
        if not fresh:
            return FALLBACK_MOVE
        move = random.choice(fresh)
        self._recent.append(move)
        return move

    def _load(self) -> list[str]:
        """Cita poteze iz persona/idle.md, ponovo kad se fajl promeni."""
        try:
            mtime = self.path.stat().st_mtime
        except FileNotFoundError:
            if self._mtime != -1:
                log.warning("Nema fajla %s - LUMI prica bez spiska tema.", self.path)
                self._mtime = -1
            return []

        if mtime != self._mtime:
            raw = self.path.read_text(encoding="utf-8")
            body = raw.split(SEPARATOR, 1)[1] if SEPARATOR in raw else raw
            self._moves = [
                line[2:].strip()
                for line in body.splitlines()
                if line.startswith("- ") and line[2:].strip()
            ]
            self._mtime = mtime
            self._recent.clear()
            log.info("Teme za caskanje ucitane (%d).", len(self._moves))
        return self._moves
