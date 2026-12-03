"""Ucitavanje persone iz tekstualnog fajla.

Fajl se ponovo cita kad se promeni, pa mozes da dorajujes licnost
dok bot radi - bez restartovanja.

Uz osnovu (streamer.md ili sims.md: kako prica i pravila) ide i veliki opis LUMI (persona/lumi.md:
ko je, sta voli, njen zivot, price). Isti opis ide u oba mozga, pa je LUMI ista u chatu i u igri.
"""

import logging
from pathlib import Path

from config import REPO_ROOT

log = logging.getLogger(__name__)

PERSONA_PATH = REPO_ROOT / "persona" / "streamer.md"
LORE_PATH = REPO_ROOT / "persona" / "lumi.md"
SEPARATOR = "\n---\n"


class PersonaError(Exception):
    pass


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return None


class Persona:
    def __init__(self, path: Path = PERSONA_PATH, lore: Path | None = None) -> None:
        self.path = path
        self.lore = lore
        self._text = ""
        self._mtime = 0.0
        self._lore_text = ""
        self._lore_mtime: float | None = 0.0
        self._lore_warned = False

    def text(self) -> str:
        """Vraca sistemski prompt (osnova, pa opis LUMI), ucitan ponovo ako je neki fajl izmenjen."""
        base = self._base()
        lore = self._lore()
        return base + "\n\n" + lore if lore else base

    def _base(self) -> str:
        mtime = _mtime(self.path)
        if mtime is None:
            raise PersonaError(f"Persona fajl ne postoji: {self.path}")

        if mtime != self._mtime:
            raw = self.path.read_text(encoding="utf-8")
            if SEPARATOR not in raw:
                raise PersonaError(
                    f"{self.path.name} nema liniju '---' koja odvaja uputstvo "
                    "od samog prompta."
                )
            # Sve posle prvog '---' je prompt; iznad je dokumentacija za tebe.
            self._text = raw.split(SEPARATOR, 1)[1].strip()
            self._mtime = mtime
            if not self._text:
                raise PersonaError(f"{self.path.name} nema sadrzaj ispod '---'.")
            log.info("Persona ucitana (%d karaktera).", len(self._text))

        return self._text

    def _lore(self) -> str:
        """Opis LUMI ispod '---'; ako ga nema ili je prazan, bot radi sa osnovom i jednom upozori."""
        if self.lore is None:
            return ""
        mtime = _mtime(self.lore)
        if mtime == self._lore_mtime:
            return self._lore_text
        self._lore_mtime = mtime
        raw = self.lore.read_text(encoding="utf-8") if mtime is not None else ""
        self._lore_text = raw.split(SEPARATOR, 1)[1].strip() if SEPARATOR in raw else raw.strip()
        if self._lore_text:
            self._lore_warned = False
            log.info("Opis LUMI ucitan (%d karaktera).", len(self._lore_text))
        elif not self._lore_warned:
            self._lore_warned = True
            log.warning("Opis LUMI (%s) ne postoji ili je prazan - radim samo sa osnovnom personom.", self.lore)
        return self._lore_text
