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
# Isti potez se ne ponavlja dok ne prodje ovoliko drugih (proba 3.12.: sa 3 je "New house rule" doslo 7 puta
# u 109 recenica, a pitanje o tostu 3 puta za 10 minuta).
NO_REPEAT = 8
# Teme iste vrste (reci u tekstu teme) ne dolaze jedna za drugom: posle jedne prodje bar FAMILY_GAP drugih.
# Proba 2.12. (druga): za 5 minuta frizider "gleda", lampa "planira", stolica "bulji" - tri ista vica.
FAMILIES = (("object", "something in this house"),)
FAMILY_GAP = 4

# Samo na strimu uz igru (StageIdle): posle recenice iz igre ne govori odmah preko nje, a dok Sim spava
# (do 2 min bez radnji) prica monolog iz SLEEP_PARTS delova sa kratkim pauzama.
IDLE_MIN_GAP_SECONDS = 4.0
SLEEP_GAP_SECONDS = 8.0
SLEEP_PARTS = 3
# Oznake na pocetku teme u idle.md: samo uz igru / samo dok Sim spava.
GAME_TAG, SLEEP_TAG = "[game] ", "[sleep] "
# Dok Sim ne spava: verovatnoca da tema bude o igri; ostalo je LUMI-in zivot, ukusi, price, pitanja chatu
# (proba 2.12.: skoro sve sale su bile o igri, pa je zvucala kao komentator, a ne kao covek).
# Proba 2.12. sa 0.5: teme van igre su se smenjivale sa igrom bez veze, pa je zvucala nepovezano.
GAME_SHARE = 0.65

CONTINUE_MOVE = "Keep going with the same story or theory you just started: the next part, and make it more ridiculous."
FINISH_MOVE = "Last part of the same story or theory: end it with one line that pays the whole thing off."

OPENING_MOVE = (
    "The stream just started. Open it: say hi to whoever is here and set the "
    "vibe for today. Don't ask how everyone is doing."
)
FALLBACK_MOVE = "Say whatever is on your mind right now, as long as it is not about chat being quiet."


def _family(move: str) -> int | None:
    """Redni broj vrste teme (FAMILIES) ili None."""
    lowered = move.lower()
    return next((i for i, keys in enumerate(FAMILIES) if any(key in lowered for key in keys)), None)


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
        self._recent_families: deque[int | None] = deque(maxlen=FAMILY_GAP)
        self._last_activity = time.monotonic()
        self._streak = 0          # koliko puta je progovorila bez odgovora chata
        self._opened = False
        self.rng = random.Random()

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

        moves = self._allowed(self._load())
        fresh = [m for m in moves if m not in self._recent] or moves
        if not fresh:
            return FALLBACK_MOVE
        fresh = [m for m in fresh if _family(m) is None or _family(m) not in self._recent_families] or fresh
        move = self.rng.choice(fresh)
        self._recent.append(move)
        self._recent_families.append(_family(move))
        return move

    def _allowed(self, moves: list[str]) -> list[str]:
        """Teme koje sada imaju smisla: ovde (bez igre) samo one bez oznake."""
        return [m for m in moves if not m.startswith((GAME_TAG, SLEEP_TAG))]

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


class StageIdle(IdleChatter):
    """Pricanje u tisini dok LUMI igra (stage.py).

    Razlika od IdleChatter: recenice iz igre ne vracaju brojac na pocetak (zbog toga je u pet dana proba
    progovorila 10 puta) i pauza ne raste kad chat cuti, jer gledaoci ipak gledaju.
    """

    def __init__(self, base_seconds: float, clock=time.monotonic, moves_path: Path = MOVES_PATH) -> None:
        super().__init__(base_seconds, base_seconds, moves_path)
        self.clock = clock
        self.in_game = False
        self.sleeping = False
        self.away = False    # Sim je u skoli ili na poslu: LUMI ga ne vidi, pa ni tema o igri
        self._last_activity = self._last_speech = clock()
        self._part = 0   # koliko je delova monologa dok Sim spava vec receno

    def chat_activity(self) -> None:
        self._last_activity = self.clock()
        self._part = 0   # chat je prekinuo monolog

    def spoke(self, kind: str = "idle") -> None:
        self._last_speech = self.clock()
        if kind not in ("game", "canned"):
            self._last_activity = self._last_speech
        if kind == "idle":
            self._opened = True

    def quiet_for(self) -> float:
        return self.clock() - self._last_activity

    def seconds_until_due(self) -> float:
        interval = min(self.base, SLEEP_GAP_SECONDS) if self.sleeping else self.base
        return max(0.0, interval - self.quiet_for(), IDLE_MIN_GAP_SECONDS - (self.clock() - self._last_speech))

    def next_move(self) -> str:
        if not self.sleeping or not self.in_game or not self._opened:
            self._part = 0
            return self._clean(super().next_move())
        self._part = self._part % SLEEP_PARTS + 1
        if self._part == 1:
            return self._clean(super().next_move())
        return FINISH_MOVE if self._part == SLEEP_PARTS else CONTINUE_MOVE

    @staticmethod
    def _clean(move: str) -> str:
        return move.removeprefix(GAME_TAG).removeprefix(SLEEP_TAG)

    def _allowed(self, moves: list[str]) -> list[str]:
        if not self.in_game or self.away:
            # Proba 3.12.: "Ervin's at school, hands in pockets" - dok je van kuce teme o igri bi bile izmisljene.
            return super()._allowed(moves)
        if self.sleeping:
            return [m for m in moves if m.startswith(SLEEP_TAG)] or super()._allowed(moves)
        # Prvo grupa (o igri sa GAME_SHARE, inace van igre), pa tema u njoj; prazna grupa ustupa drugoj.
        game, plain = [m for m in moves if m.startswith(GAME_TAG)], super()._allowed(moves)
        first, second = (game, plain) if self.rng.random() < GAME_SHARE else (plain, game)
        return first or second
