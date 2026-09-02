"""Ucitavanje persone iz tekstualnog fajla.

Fajl se ponovo cita kad se promeni, pa mozes da dorajujes licnost
dok bot radi - bez restartovanja.
"""

import logging
from pathlib import Path

from config import REPO_ROOT

log = logging.getLogger(__name__)

PERSONA_PATH = REPO_ROOT / "persona" / "streamer.md"
SEPARATOR = "\n---\n"


class PersonaError(Exception):
    pass


class Persona:
    def __init__(self, path: Path = PERSONA_PATH) -> None:
        self.path = path
        self._text = ""
        self._mtime = 0.0

    def text(self) -> str:
        """Vraca sistemski prompt, ucitan ponovo ako je fajl izmenjen."""
        try:
            mtime = self.path.stat().st_mtime
        except FileNotFoundError:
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
