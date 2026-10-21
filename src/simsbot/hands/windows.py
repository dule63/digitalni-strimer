"""Ruke resavaju prozor igre: "citaju" spisak, klikcu ono sto je LUMI izabrala, kucaju tekst.

Nema posebnog postupka za svaku vrstu prozora. Posao (Task) je spisak natpisa
koje treba kliknuti redom i teksta koji treba ukucati, a postupak je uvek isti:
pogledaj ekran, nadji natpis (po potrebi skroluj), klikni, pitaj mod da li se
prozor zatvorio, pa dalje. Tako se isto resavaju spisak sa jednim klikom,
recept koji se prvo rasiri pa se bira velicina, i prozor sa dugmicima.

Sta u prozoru pise i sta je igra primila zna mod. Ako ruke ne uspeju (natpis
nije nadjen, prozor ostao otvoren, igrac uzeo mis), ishod je neuspeh i izbor
predaje mod - igra nikad ne ostaje zaglavljena.
"""

import logging
import queue
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import screen
from .input import Hands, HandsStopped

# Posle klika: koliko se ceka da mod javi da je prozor zatvoren.
CLOSE_WAIT_SECONDS = 2.5
# Posle klika koji prozor ne zatvara (red se rasiri): koliko da se ekran smiri.
SETTLE_SECONDS = 0.45
SCROLL_NOTCHES = 3
MAX_SCROLLS = 14
# Citanje spiska: koliko se kursor zadrzi na jednom redu.
HOVER_SECONDS = (0.35, 0.85)
TYPED_MIN_SCORE = 0.75
log = logging.getLogger(__name__)

# Radnik ruku: prvo cekanje pre lutanja i najmanje cekanje izmedju koraka lutanja (s).
IDLE_FIRST_WAIT = 1.0
IDLE_MIN_WAIT = 0.01


@dataclass
class Target:
    """Natpis na ekranu koji treba kliknuti."""
    text: str
    below: str | None = None   # trazi ga ispod ovog natpisa (velicina porcije ispod svog recepta)
    button: bool = False       # dugme: medju jednako dobrim uzmi najnize na ekranu


@dataclass
class Typing:
    """Tekst koji treba ukucati u polje (0 = prvo polje odozgo)."""
    text: str
    field: int = 0


@dataclass
class Task:
    clicks: list[Target] = field(default_factory=list)
    typing: list[Typing] = field(default_factory=list)
    # Natpisi redova spiska, redom kako ih igra prikazuje. Po njima ruke znaju
    # gde je spisak i na koju stranu da skroluju.
    rows: list[str] = field(default_factory=list)


@dataclass
class Outcome:
    ok: bool
    why: str = ""
    steps: list[str] = field(default_factory=list)
    stopped: bool = False   # ruke su stale (igra nije u prvom planu ili je igrac uzeo mis)


@dataclass
class View:
    """Jedan pogled na ekran: gde je prozor igre, slika i procitan tekst."""
    rect: screen.Rect
    image: np.ndarray | None
    lines: list[screen.Line]

    def at(self, match: screen.Match) -> tuple[int, int]:
        """Mesto na ekranu (ne na slici) u sredini nadjenog natpisa."""
        x, y = match.center
        return self.rect.x + x, self.rect.y + y


class Eyes:
    """Pravi ekran: prozor igre, slika, Windows OCR."""

    def __init__(self) -> None:
        self._reader = screen.Reader()

    def look(self, scale: int = 1) -> View:
        found = screen.find_game_window()
        if found is None:
            raise HandsStopped("prozor igre nije nadjen")
        _, rect = found
        image = screen.capture(rect)
        return View(rect, image, self._reader.read(image, scale))


class _Failed(Exception):
    pass


def pick(view: View, target: Target) -> screen.Match | None:
    """Gde je na ovom pogledu natpis koji treba kliknuti, ili None."""
    hits = screen.find_text(view.lines, target.text)
    if target.below:
        anchors = screen.find_text(view.lines, target.below)
        if not anchors:
            return None
        hits = [h for h in hits if h.y > anchors[0].y]
        hits.sort(key=lambda h: h.y)
    elif target.button:
        hits.sort(key=lambda h: (-round(h.score, 1), -h.y))
    return hits[0] if hits else None


class WindowHands:
    def __init__(self, hands: Hands, eyes, is_closed: Callable[[], bool],
                 clock: Callable[[], float] = time.monotonic, rng: random.Random | None = None) -> None:
        self.hands = hands
        self.eyes = eyes
        self.is_closed = is_closed
        self.clock = clock
        self.rng = rng or hands.rng
        self.steps: list[str] = []

    # ------------------------------------------------------------ pomocno
    def _sleep(self, seconds: float) -> None:
        self.hands.backend.sleep(seconds)

    def _look(self, scale: int = 1) -> View:
        view = self.eyes.look(scale)
        self.hands.bounds = view.rect
        return view

    def _wait_closed(self, seconds: float) -> bool:
        deadline = self.clock() + seconds
        while self.clock() < deadline:
            if self.is_closed():
                return True
            self._sleep(0.1)
        return self.is_closed()

    def _visible_rows(self, view: View, rows: list[str]) -> list[tuple[int, screen.Match]]:
        """(redni broj u spisku, mesto) za redove koji se sada vide, odozgo nadole."""
        seen = []
        for index, name in enumerate(rows):
            hits = screen.find_text(view.lines, name)
            if hits:
                seen.append((index, hits[0]))
        return sorted(seen, key=lambda item: item[1].y)

    def _texts(self, view: View) -> list[str]:
        return sorted(screen.normalize(line.text) for line in view.lines)

    # ------------------------------------------------------------ citanje spiska
    def browse(self, rows: list[str], until: Callable[[], bool], min_seconds: float, max_seconds: float) -> None:
        """Dok LUMI odlucuje: kursor prelazi preko redova kao da cita, skroluje ako ih ima jos.

        Traje najmanje min_seconds; posle toga do until() ili max_seconds. Nista ne klikce.
        """
        started = self.clock()
        view = self._look()
        visible = self._visible_rows(view, rows)
        seen = {index for index, _ in visible}
        position, scrolls = 0, 0
        while True:
            elapsed = self.clock() - started
            if elapsed >= max_seconds or (elapsed >= min_seconds and until()):
                return
            if position < len(visible):
                x, y = view.at(visible[position][1])
                self.hands.move_to(x + self.rng.randint(-12, 40), y + self.rng.randint(-4, 6))
                position += 1
                self._sleep(self.rng.uniform(*HOVER_SECONDS))
                continue
            if visible and len(seen) < len(rows) and scrolls < MAX_SCROLLS:
                # Ima redova koji se ne vide: skroluj dalje i procitaj nove.
                before = self._texts(view)
                self.hands.scroll(-SCROLL_NOTCHES)
                scrolls += 1
                self._sleep(SETTLE_SECONDS)
                view = self._look()
                if self._texts(view) == before:
                    scrolls = MAX_SCROLLS  # kraj spiska
                    continue
                fresh = [(i, m) for i, m in self._visible_rows(view, rows) if i not in seen]
                seen.update(i for i, _ in fresh)
                visible, position = fresh, 0
                continue
            self._sleep(0.3)  # sve je procitano - ceka se odluka

    # ------------------------------------------------------------ resavanje
    def solve(self, task: Task) -> Outcome:
        """Ukucaj i klikni sve iz posla. Uvek vraca ishod; ruke koje stanu nisu greska."""
        self.steps = []
        try:
            for typing in task.typing:
                self._type(typing, task)
            for number, target in enumerate(task.clicks, 1):
                spot = self._locate(target, task.rows)
                if spot is None:
                    return Outcome(False, "\"%s\" nije nadjen na ekranu" % target.text, self.steps)
                self.hands.click(*spot)
                self.steps.append("klik \"%s\" (%d, %d)" % (target.text, spot[0], spot[1]))
                if number == len(task.clicks):
                    break
                if self._wait_closed(SETTLE_SECONDS):
                    return Outcome(True, "zatvoren posle \"%s\"" % target.text, self.steps)
            if self._wait_closed(CLOSE_WAIT_SECONDS):
                return Outcome(True, "zatvoren", self.steps)
            return Outcome(False, "prozor je ostao otvoren", self.steps)
        except _Failed as exc:
            return Outcome(False, str(exc), self.steps)
        except HandsStopped as exc:
            return Outcome(False, "ruke su stale: %s" % exc, self.steps, stopped=True)
        finally:
            self.hands.release()

    def _locate(self, target: Target, rows: list[str]) -> tuple[int, int] | None:
        """Mesto natpisa na ekranu; ako se ne vidi, skroluje spisak ka njemu."""
        view = self._look()
        hit = pick(view, target)
        if hit is not None:
            return view.at(hit)
        view = self._look(scale=2)  # sitna slova: jos jednom, uvecano
        hit = pick(view, target)
        if hit is not None:
            return view.at(hit)
        visible = self._visible_rows(view, rows)
        if not visible:
            return None  # ne znamo gde je spisak, nema sta da se skroluje
        wanted = target.below or target.text
        index = next((i for i, name in enumerate(rows) if screen.normalize(name) == screen.normalize(wanted)), None)
        down = index is None or index > max(i for i, _ in visible)
        self.hands.move_to(*view.at(visible[len(visible) // 2][1]))
        for direction in ((-1, 1) if down else (1, -1)):
            for _ in range(MAX_SCROLLS):
                before = self._texts(view)
                self.hands.scroll(direction * SCROLL_NOTCHES)
                self.steps.append("skrol %s" % ("dole" if direction < 0 else "gore"))
                self._sleep(SETTLE_SECONDS)
                view = self._look()
                hit = pick(view, target)
                if hit is not None:
                    return view.at(hit)
                if self._texts(view) == before:
                    break  # kraj spiska na ovu stranu
        return None

    def _type(self, typing: Typing, task: Task) -> None:
        """Klikni u polje, obrisi sta vec pise, ukucaj i proveri da se tekst vidi u polju."""
        button = next((t for t in reversed(task.clicks) if t.button), None)
        if button is None:
            raise _Failed("ne znam gde je polje (nema dugmeta za potvrdu)")
        view = self._look()
        anchor = pick(view, button)
        if anchor is None or view.image is None:
            raise _Failed("dugme \"%s\" nije nadjeno, pa ni polje za tekst" % button.text)
        x, y = anchor.center
        fields = list(reversed(screen.find_text_fields(view.image, x, y)))  # odozgo nadole
        if typing.field >= len(fields):
            raise _Failed("polje za tekst nije nadjeno na ekranu")
        box = fields[typing.field]
        self.hands.click(view.rect.x + x + self.rng.randint(-90, 60), view.rect.y + box.center)
        self.steps.append("klik u polje")
        self._sleep(0.25)
        existing = " ".join(line.text for line in screen.lines_in_band(self._look().lines, box.top - 4, box.bottom + 4))
        if existing.strip():
            self.hands.press("end")
            self.hands.press("backspace", len(existing) + 2)
            self.steps.append("obrisano \"%s\"" % existing)
        self.hands.type_text(typing.text)
        self.steps.append("ukucano \"%s\"" % typing.text)
        self._sleep(0.35)
        shown = screen.lines_in_band(self._look().lines, box.top - 4, box.bottom + 4)
        if not screen.find_text(shown, typing.text, TYPED_MIN_SCORE):
            raise _Failed("ukucani tekst se ne vidi u polju (vidi se: \"%s\")" % " ".join(l.text for l in shown))


class HandsWorker:
    """Jedna nit za ruke: bot i dalje odgovara igri dok kursor putuje.

    Poslovi idu redom. done(ishod, greska) se zove iz te niti kad posao zavrsi.
    Dok nema posla, nit zove idle() (lutanje kursora): ceka posao najvise onoliko
    sekundi koliko je idle() poslednji put vratio (prvi put IDLE_FIRST_WAIT).
    Posao ima prednost - pocinje cim se zavrsi tekuci korak lutanja.
    """

    def __init__(self, idle: Callable[[], float] | None = None) -> None:
        self._jobs: queue.Queue = queue.Queue()
        self._pending = 0  # samo poslovi; lutanje se ne racuna
        self._lock = threading.Lock()
        self._idle = idle
        self._idle_errors: set[type] = set()
        self._wait = IDLE_FIRST_WAIT  # koliko do sledeceg koraka lutanja
        self._thread = threading.Thread(target=self._run, name="lumi-hands", daemon=True)
        self._thread.start()

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._pending > 0

    def submit(self, job: Callable[[], object], done: Callable[[object, Exception | None], None]) -> None:
        with self._lock:
            self._pending += 1
        self._jobs.put((job, done))

    def _next_job(self):
        """Sledeci posao; dok ga nema, lutanje."""
        while self._idle is not None:
            try:
                return self._jobs.get(timeout=self._wait)
            except queue.Empty:
                try:
                    self._wait = max(IDLE_MIN_WAIT, float(self._idle()))
                except Exception as exc:  # greska u lutanju ne gasi nit
                    self._wait = IDLE_FIRST_WAIT
                    if type(exc) not in self._idle_errors:  # svaka vrsta greske se javlja jednom
                        self._idle_errors.add(type(exc))
                        log.error("Greska u lutanju kursora (%s); nastavlja za %.0f s", type(exc).__name__,
                                  IDLE_FIRST_WAIT, exc_info=exc)
        return self._jobs.get()

    def _run(self) -> None:
        while True:
            job, done = self._next_job()
            result, error = None, None
            try:
                result = job()
            except Exception as exc:  # posao ne sme da ugasi nit
                error = exc
            finally:
                with self._lock:
                    self._pending -= 1
            try:
                done(result, error)
            except Exception:
                pass
