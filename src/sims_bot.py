"""Sims bot - drugi bot koji igra The Sims 4 (vidi docs/sims-plan.md).

M3: prima stanje iz igre (sims_mod) i bira radnje prostim pravilima
(gladan -> jede). Od M4 bira Claude.

Pokretanje (iz foldera projekta, pre ili posle igre - svejedno):
    .venv\\Scripts\\python.exe src\\sims_bot.py
"""

import argparse
import asyncio
import logging
import threading
import time
from pathlib import Path

from config import LOG_DIR
from simsbot import DEFAULT_PORT
from simsbot.monitor import StateMonitor
from simsbot.rules import RuleBrain
from simsbot.server import StateServer

log = logging.getLogger("sims-bot")

# Bez stanja ovoliko sekundi = igra pauzirana, u meniju ili zatvorena.
SILENCE_SECONDS = 15.0


class SimsBot:
    def __init__(self, log_dir: Path = LOG_DIR) -> None:
        self.monitor = StateMonitor(log_dir)
        self.brain = RuleBrain()
        self._messages: list[str] = []
        self._lock = threading.Lock()
        self._latest: dict | None = None
        self._received_at = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake = asyncio.Event()

    def on_state(self, payload: dict) -> dict:
        """Poziva ga HTTP nit za svako stanje iz igre. Mora biti brz."""
        # Pravila su brza, pa se odluka vraca odmah u odgovoru. (Claude u M4
        # ce odlucivati u pozadini, a radnja ce ici u odgovoru na sledece stanje.)
        action, want_options, messages = self.brain.decide(payload.get("state") or {})
        with self._lock:
            self._latest = payload
            self._received_at = time.monotonic()
            self._messages.extend(messages)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._wake.set)
        return {"ok": True, "action": action, "want_options": want_options}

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
                messages, self._messages = self._messages, []
                silent_for = time.monotonic() - self._received_at
            if payload is not None and not connected:
                log.info("Igra je povezana (mod %s).", payload.get("mod_version", "?"))
                connected = True
            for message in messages:
                log.info(message)

            if payload is not None:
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
    parser = argparse.ArgumentParser(description="Sims bot")
    # Mod u igri uvek gadja 8770 (bridge.py) - drugi port je samo za testove.
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=argparse.SUPPRESS)
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args()
    port = args.port

    bot = SimsBot(args.log_dir)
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
