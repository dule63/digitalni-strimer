"""Otkucaji moda: dok igra tece, salje stanje botu i izvrsava njegove radnje.

Tajmer igre kuca svakog minuta vremena u igri (u glavnom toku igre). Na
svakom tiku se proverava da li je bot poslao radnju; slanje stanja se
ogranicava na ~5 s stvarnog vremena - na brzini 3 minut u igri traje manje
od sekunde, pa bi bez toga bot bio zatrpan.
"""

import sys
import time

from . import VERSION, game_api, log, snapshot
from .bridge import BotBridge

SEND_EVERY_SECONDS = 5.0
# Sta bot sme da prekine. Za sada samo spavanje - da ume da probudi Sima.
CANCELLABLE = ("sleep", "nap")


class Ticker:
    def __init__(self):
        self.bridge = BotBridge(version=VERSION)
        self.enabled = True
        self._timer = None
        self._last_sent = 0.0
        # Bot trazi listu radnji samo kad mu treba - pravljenje liste kosta.
        self.want_options = True
        # Bot sme da zada samo radnju koja je bila u poslednjoj poslatoj listi.
        self.offered = {}
        self.last_action = None

    def start(self):
        """Posle svakog ucitavanja zone - stari tajmer (ako ga ima) se gasi."""
        self.stop()
        self.offered = {}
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
        try:
            self._handle_reply(self.bridge.take_reply())
        except Exception:
            log.exception("Odgovor bota nije obradjen.")

        now = time.monotonic()
        if now - self._last_sent < SEND_EVERY_SECONDS:
            return
        self._last_sent = now
        try:
            snap = snapshot.build(include_options=self.want_options)
            if "options" in snap:
                self.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in snap["options"]}
            if self.last_action is not None:
                snap["last_action"] = self.last_action
            self.bridge.offer(snap)
        except Exception:
            log.exception("Stanje nije poslato.")

    def _handle_reply(self, reply):
        if not reply:
            return
        self.want_options = bool(reply.get("want_options", True))
        action = reply.get("action")
        if not action:
            return
        if action.get("cancel"):
            self.cancel(action["cancel"], action.get("reason", ""))
        else:
            self.execute(action.get("id", ""), action.get("reason", ""), bool(action.get("interrupt")))

    def cancel(self, word, reason=""):
        """Prekida trenutnu radnju (npr. budjenje). Samo reci sa spiska CANCELLABLE."""
        if word not in CANCELLABLE:
            ok, result = False, "bot ne sme da prekine '%s'" % word
        else:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                ok, result = False, "nema aktivnog Sima"
            else:
                ok, result = game_api.cancel_running(sim_info, word)
        log.info("Prekid '%s' %s: %s%s", word, "URADJEN" if ok else "ODBIJEN", result,
                 (" (bot: %s)" % reason) if reason else "")
        self.last_action = {"id": "cancel:%s" % word, "label": "prekid %s" % word, "ok": ok, "result": result}
        return ok, result

    def execute(self, option_id, reason="", interrupt=False):
        """Izvrsava radnju iz poslednje liste. Isti put koristi i lumi.do."""
        label = self.offered.get(option_id)
        if label is None:
            ok, result = False, "radnja nije bila u ponudjenoj listi"
        else:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                ok, result = False, "nema aktivnog Sima"
            else:
                ok, result = game_api.push_action(sim_info, option_id, interrupt=interrupt)
        log.info("Radnja %s %s: %s%s", label or option_id, "ZADATA" if ok else "ODBIJENA",
                 result, (" (bot: %s)" % reason) if reason else "")
        self.last_action = {"id": option_id, "label": label, "ok": ok, "result": result}
        return ok, result


TICKER = Ticker()


def _on_zone_ready():
    # TICKER se trazi tek sada - posle lumi.reload to je nov tajmer sa novim kodom.
    sys.modules[__name__].TICKER.start()


def install():
    game_api.on_zone_ready(_on_zone_ready)
    log.info("Ceka se ucitavanje sejva.")
