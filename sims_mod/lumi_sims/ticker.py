"""Otkucaji moda: dok igra tece, na svakih par sekundi salje stanje botu.

Tajmer igre kuca svakog minuta vremena u igri (u glavnom toku igre), a
slanje se ogranicava po stvarnom vremenu - na brzini 3 minut u igri traje
manje od sekunde, pa bi bez toga bot bio zatrpan.
"""

import time

from . import VERSION, game_api, log, snapshot
from .bridge import BotBridge

SEND_EVERY_SECONDS = 5.0


class Ticker:
    def __init__(self):
        self.bridge = BotBridge(version=VERSION)
        self.enabled = True
        self._timer = None
        self._last_sent = 0.0

    def start(self):
        """Posle svakog ucitavanja zone - stari tajmer (ako ga ima) se gasi."""
        self.stop()
        self._timer = game_api.start_repeating_timer(self, self._tick, sim_minutes=1)
        log.info("Tajmer pokrenut - saljem stanje botu na svakih %ss.", SEND_EVERY_SECONDS)

    def stop(self):
        if self._timer is None:
            return
        try:
            game_api.stop_timer(self._timer)
        except Exception:
            log.exception("Tajmer nije ugasen.")
        self._timer = None

    def _tick(self):
        if not self.enabled:
            return
        now = time.monotonic()
        if now - self._last_sent < SEND_EVERY_SECONDS:
            return
        self._last_sent = now
        try:
            self.bridge.offer(snapshot.build())
        except Exception:
            log.exception("Stanje nije poslato.")


TICKER = Ticker()


def install():
    game_api.on_zone_ready(TICKER.start)
    log.info("Ceka se ucitavanje sejva.")
