"""Otkucaji moda: dok igra tece, salje stanje botu i izvrsava njegove radnje.

Tajmer igre kuca svakog minuta vremena u igri (u glavnom toku igre). Na
svakom tiku se proverava da li je bot poslao radnju i napravi se deo liste
mogucih radnji; slanje stanja se ogranicava na ~5 s stvarnog vremena - na
brzini 3 minut u igri traje manje od sekunde, pa bi bez toga bot bio zatrpan.

Prozore igre sa izborom (koji bi zaustavili igru) mod odmah odgovara sam.
"""

import random
import sys
import time

from . import VERSION, game_api, log, snapshot
from .bridge import BotBridge

SEND_EVERY_SECONDS = 5.0
# Lista radnji se pravi u delovima na svakih 0.1 s stvarnog vremena (game_api.OptionScan).
SCAN_EVERY_SECONDS = 0.1
# Sta bot sme da prekine. Za sada samo spavanje - da ume da probudi Sima.
CANCELLABLE = ("sleep", "nap")


class Ticker:
    def __init__(self):
        self.bridge = BotBridge(version=VERSION)
        self.enabled = True
        self._timer = None
        self._scan_timer = None
        self._last_sent = 0.0
        # Bot trazi listu radnji samo kad mu treba - pravljenje liste kosta.
        self.want_options = True
        self._scan = None   # lista u izradi (game_api.OptionScan)
        self._ready = None  # gotova lista, ide uz sledece stanje
        # Bot sme da zada samo radnju koja je bila u poslednjoj poslatoj listi.
        self.offered = {}
        self.last_action = None
        self.last_dialog = None

    def start(self):
        """Posle svakog ucitavanja zone - stari tajmer (ako ga ima) se gasi."""
        self.stop()
        self.offered = {}
        self._scan = self._ready = None
        _hook_dialogs()  # posle lumi.reload kuka mozda jos ne postoji
        self._timer = game_api.start_repeating_timer(self, self._tick, sim_minutes=1)
        try:
            self._scan_timer = game_api.start_real_time_timer(self, self._scan_tick, SCAN_EVERY_SECONDS)
        except Exception:
            self._scan_timer = None
            log.exception("Tajmer za listu radnji nije pokrenut - lista se pravi na tiku igre (sporije).")
        log.info("Tajmer pokrenut - saljem stanje botu na svakih %ss.", SEND_EVERY_SECONDS)

    def stop(self):
        for name in ("_timer", "_scan_timer"):
            handle = getattr(self, name)
            if handle is None:
                continue
            try:
                game_api.stop_timer(handle)
            except Exception:
                log.exception("Tajmer nije ugasen.")
            setattr(self, name, None)

    def _tick(self):
        if not self.enabled:
            return
        try:
            self._handle_reply(self.bridge.take_reply())
        except Exception:
            log.exception("Odgovor bota nije obradjen.")
        if self._scan_timer is None:
            self._scan_tick()

        now = time.monotonic()
        if now - self._last_sent < SEND_EVERY_SECONDS:
            return
        self._last_sent = now
        try:
            snap = snapshot.build()
            if self._ready is not None and snap.get("game_running"):
                options, stats, pairs = self._ready
                self._ready = None  # sledeci tik pocinje novu listu
                snap["options"], snap["options_stats"] = options, stats
                game_api.offer_pairs(pairs)
                self.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
            if self.last_action is not None:
                snap["last_action"] = self.last_action
            if self.last_dialog is not None:
                snap["last_dialog"] = self.last_dialog
            self.bridge.offer(snap)
        except Exception:
            log.exception("Stanje nije poslato.")

    def _scan_tick(self):
        if not self.enabled:
            return
        try:
            self._advance_scan()
        except Exception:
            self._scan = None
            log.exception("Lista radnji nije napravljena.")

    def _advance_scan(self):
        """Dok bot trazi listu: jos jedan deo liste (~15 ms)."""
        if not self.want_options:
            self._scan = self._ready = None
            return
        if self._ready is not None:
            return  # gotova lista ceka slanje
        if self._scan is None:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                return
            self._scan = game_api.OptionScan(sim_info)
        if self._scan.step():
            self._ready = (self._scan.options, self._scan.stats, self._scan.pairs)
            self._scan = None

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


    def on_dialog(self, dialog):
        """Prozor igre sa izborom. True = mod je odgovorio, prozor se ne prikazuje."""
        info = game_api.describe_dialog(dialog)
        if info["answerable"] and not self.enabled:
            info["answerable"], info["why"] = False, "lumi.pause - igra igrac"
        if not info["answerable"]:
            # Kratko - obavestenja stizu cesto.
            log.info("Prozor igre prikazan igracu (%s): %s %s", info["why"], info["kind"], info["source"])
            return False
        choice = choose_dialog_response(info)
        ok, result = game_api.answer_dialog(dialog, choice)
        log.info("Prozor igre %s: izabrano %s od %s (%s) %s", "ODGOVOREN" if ok else "NIJE ODGOVOREN",
                 choice, [c["id"] for c in info["choices"]], result, info)
        if ok:
            self.last_dialog = dict(info, chosen=choice, at=round(time.time(), 3))
        return ok


def choose_dialog_response(info):
    """Kao ugradjeni auto_respond igre: 'Cancel' ako postoji (odbij poziv, ne
    putuj nigde), inace nasumicno. Od M4 bira LUMI."""
    ids = [c["id"] for c in info["choices"]]
    if info.get("cancel_id") in ids:
        return info["cancel_id"]
    return random.choice(ids)


TICKER = Ticker()


def _on_zone_ready():
    # TICKER se trazi tek sada - posle lumi.reload to je nov tajmer sa novim kodom.
    sys.modules[__name__].TICKER.start()


def _on_dialog(dialog):
    return sys.modules[__name__].TICKER.on_dialog(dialog)


def _hook_dialogs():
    try:
        game_api.on_dialog_shown(_on_dialog)
    except Exception:
        log.exception("Kuka za prozore igre nije postavljena - igra ce stajati na prozorima.")


def install():
    game_api.on_zone_ready(_on_zone_ready)
    _hook_dialogs()
    log.info("Ceka se ucitavanje sejva.")
