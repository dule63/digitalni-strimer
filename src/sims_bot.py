"""Sims bot - drugi bot koji igra The Sims 4 (vidi docs/sims-plan.md).

M2: prima stanje iz igre (sims_mod) i ispisuje ga. Jos ne igra.

Pokretanje (iz foldera projekta, pre ili posle igre - svejedno):
    .venv\\Scripts\\python.exe src\\sims_bot.py
"""

import asyncio
import logging
import threading
import time

from config import LOG_DIR
from simsbot import DEFAULT_PORT
from simsbot.monitor import StateMonitor
from simsbot.server import StateServer

log = logging.getLogger("sims-bot")

# Bez stanja ovoliko sekundi = igra pauzirana, u meniju ili zatvorena.
SILENCE_SECONDS = 15.0


class SimsBot:
    def __init__(self) -> None:
        self.monitor = StateMonitor(LOG_DIR)
        self._lock = threading.Lock()
        self._latest: dict | None = None
        self._received_at = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake = asyncio.Event()

    def on_state(self, payload: dict) -> dict:
        """Poziva ga HTTP nit za svako stanje iz igre. Mora biti brz."""
        with self._lock:
            self._latest = payload
            self._received_at = time.monotonic()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._wake.set)
        # M3+: ovde ide radnja koju je bot u medjuvremenu izabrao.
        return {"ok": True, "action": None}

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        connected = False
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=SILENCE_SECONDS)
            except TimeoutError:
                pass
            self._wake.clear()

            with self._lock:
                payload, self._latest = self._latest, None
                silent_for = time.monotonic() - self._received_at

            if payload is not None:
                if not connected:
                    log.info("Igra je povezana (mod %s).", payload.get("mod_version", "?"))
                    connected = True
                for line in self.monitor.update(payload):
                    log.info(line)
            elif connected and silent_for >= SILENCE_SECONDS:
                log.warning(
                    "Igra ne salje stanje %.0f s - pauzirana, u meniju ili zatvorena.",
                    silent_for,
                )
                connected = False


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    port = DEFAULT_PORT  # isti port je upisan i u modu (bridge.py)

    bot = SimsBot()
    server = StateServer(port, bot.on_state)
    server.start()
    log.info("Sims bot slusa na 127.0.0.1:%d. Pokreni Sims i ucitaj sejv. Ctrl+C za kraj.", port)
    try:
        await bot.run()
    finally:
        server.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
    except OSError as exc:
        print(f"\nServer nije pokrenut: {exc}\nDa li je sims_bot.py vec pokrenut u drugom prozoru?")
        raise SystemExit(1)
