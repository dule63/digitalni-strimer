"""Posao ruku za jedan prozor igre: sta je prozor, dokle se ceka i sta su ruke uradile.

Bot (simsbot/window_lead.py) pravi posao cim se prozor otvori, a ruke ga resavaju
u svojoj niti (`run_window_job`). Dve strane se dogovaraju preko ovog objekta: bot
popuni `task` i postavi `go` kad je LUMI-ina odluka potvrdjena (mod je zna), a ruke
upisu `outcome`. `BotHands` je jedino mesto u botu sa pravim ulazima (WinBackend).
"""

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from config import LOG_DIR

from . import screen, windows
from .idle import Idler
from .input import PLAYER_QUIET_SECONDS, Hands, HandsStopped, WinBackend
from .windows import HandsWorker, Outcome, Task, WindowHands

log = logging.getLogger(__name__)

SETTLE_SECONDS = 1.3        # prozor se otvara uz animaciju: ruke ga gledaju tek posle toga
MOVE_LEAD_SECONDS = 1.5     # koliko pre klika (move_at) kursor krece ka izboru
POLL_SECONDS = 0.1          # provera da li je odluka stigla / da li je vreme za pokret
PLAYER_POLL_SECONDS = 0.2   # provera da li igrac jos drzi mis
AREA_CACHE_SECONDS = 5.0    # prozor igre za lutanje se trazi najvise na svakih ovoliko


@dataclass
class HandsJob:
    window_id: int
    rows: list[str]                 # natpisi redova, za glance i skrol
    opened: float                   # monotonic: kad je mod otvorio prozor
    move_at: float                  # kursor ne krece ka izboru pre ovoga
    give_up_at: float               # dokle se ceka odluka (go)
    is_closed: Callable[[], bool]
    task: Task | None = None        # puni WindowLead kad je plan potvrdjen
    go: threading.Event = field(default_factory=threading.Event)
    outcome: Outcome | None = None  # puni nit ruku na kraju


def _wait_until(hands: Hands, clock: Callable[[], float], moment: float, closed: Callable[[], bool]) -> bool:
    """Ceka do `moment` (pomocu backend.sleep). Vraca True ako se prozor u medjuvremenu zatvorio."""
    while clock() < moment:
        if closed():
            return True
        hands.backend.sleep(min(POLL_SECONDS, moment - clock()))
    return closed()


def run_window_job(job: HandsJob, hands: Hands, eyes, clock: Callable[[], float] = time.monotonic) -> Outcome:
    """Nit ruku: sacekaj igraca, udji kursorom u prozor, cekaj LUMI-inu odluku, pa klikni. Uvek vraca ishod."""
    solver = WindowHands(hands, eyes, job.is_closed, clock)
    try:
        # Igrac drzi mis: cekaj mir, ali ne duze nego sto ostavlja vremena za klik; inace mod preuzima.
        patience = job.give_up_at - MOVE_LEAD_SECONDS
        while hands.watch():
            if clock() >= patience:
                return Outcome(False, "igrac drzi mis", stopped=True)
            hands.backend.sleep(PLAYER_POLL_SECONDS)
        reason = hands.ready()
        if reason:
            return Outcome(False, reason, stopped=True)
        if _wait_until(hands, clock, job.opened + SETTLE_SECONDS, job.is_closed):
            return Outcome(True, "zatvoren pre klika")
        solver.glance(job.rows)
        while not job.go.is_set():
            if job.is_closed():
                return Outcome(True, "zatvoren pre klika")
            if clock() >= job.give_up_at:
                return Outcome(False, "nema odluke na vreme")
            hands.backend.sleep(POLL_SECONDS)
        if _wait_until(hands, clock, job.move_at, job.is_closed):
            return Outcome(True, "zatvoren pre klika")
        return solver.solve(job.task)
    except HandsStopped as exc:
        return Outcome(False, str(exc), solver.steps, stopped=True)
    finally:
        hands.release()


class _LastLook:
    """Oci koje pamte poslednji pogled, za sliku kad ruke ne uspeju."""

    def __init__(self, eyes) -> None:
        self.eyes = eyes
        self.view: windows.View | None = None

    def look(self, scale: int = 1) -> windows.View:
        self.view = self.eyes.look(scale)
        return self.view


class BotHands:
    """Ruke u botu: jedan radnik sa lutanjem kursora i poslovima za prozore. Nikad u testovima (pravi miš)."""

    def __init__(self, out_dir: Path | None = None, idle: bool = True) -> None:
        self.out_dir = out_dir or LOG_DIR / "hands" / datetime.now().strftime("bot-%Y-%m-%d_%H-%M-%S")
        self.hands = Hands(WinBackend())
        self.hands.on_player = self._on_player
        self.eyes = _LastLook(windows.Eyes())
        self._area_cache: tuple[float, screen.Rect | None] = (float("-inf"), None)
        self.worker = HandsWorker(idle=Idler(self.hands, self._area).step if idle else None)

    def _area(self) -> screen.Rect | None:
        """Prozor igre za lutanje (pamti se AREA_CACHE_SECONDS)."""
        at, rect = self._area_cache
        now = time.monotonic()
        if now - at >= AREA_CACHE_SECONDS:
            found = screen.find_game_window()
            rect = found[1] if found else None
            self._area_cache = (now, rect)
        return rect

    def _on_player(self, paused: bool) -> None:
        if paused:
            log.info("Ruke stoje: igrac koristi mis")
        else:
            log.info("Ruke nastavljaju posle %d s mira", PLAYER_QUIET_SECONDS)

    def start(self, job: HandsJob) -> None:
        """Posao ide u nit ruku; ishod se upisuje u job.outcome."""
        self.worker.submit(lambda: run_window_job(job, self.hands, self.eyes), lambda result, error: self._done(job, result, error))

    def _done(self, job: HandsJob, result: Outcome | None, error: Exception | None) -> None:
        if error is not None or result is None:
            log.error("Posao ruku za prozor %s nije uspeo", job.window_id, exc_info=error)
            result = Outcome(False, "greska: %s" % (error,))
        job.outcome = result
        if not result.ok and not result.stopped:
            self._save_failure(job, result)

    def _save_failure(self, job: HandsJob, outcome: Outcome) -> None:
        """Poslednja slika i razlog, za pregled posle (logs/hands/bot-*/<id>.png|.json)."""
        view = self.eyes.view
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            info = {"window_id": job.window_id, "why": outcome.why, "steps": outcome.steps}
            if view is not None:
                info["rect"] = [view.rect.x, view.rect.y, view.rect.w, view.rect.h]
                info["lines"] = [{"text": line.text, "box": [round(v) for v in line.box]} for line in view.lines]
                if view.image is not None:
                    screen.save_png(self.out_dir / ("%s.png" % job.window_id), view.image)
            (self.out_dir / ("%s.json" % job.window_id)).write_text(
                json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            log.exception("Slika neuspeha za prozor %s nije sacuvana.", job.window_id)
