"""Tastatura (dan D): brzina i pauza igre tasterom, kao covek, uz proveru iz stanja i mod kao rezervu.

KeyLead radi u glavnoj niti bota: za svako stanje odluci da li treba pritisnuti taster brzine (1 2 3)
ili pauze (P), posalje ga rukama (BotHands.start_keys) i sledecih stanja proveri da li je igra stvarno
promenila brzinu ('speed' u stanju moda). Posle KEY_FAILS_LIMIT neuspeha zaredom KEY_FALLBACK_SECONDS
brzinu i pauzu opet radi mod, kao pre (odgovor bez 'keys'). Pauza je bota kad mod javi held == "lumi".
"""

import logging
import random
import time
from collections.abc import Callable

log = logging.getLogger(__name__)

SPEED_KEYS = {"NORMAL": "1", "SPEED2": "2", "SPEED3": "3"}
PAUSE_KEY = "p"
PAUSED = "PAUSED"
RUNNING_SPEEDS = ("NORMAL", "SPEED2", "SPEED3", "SUPER_SPEED3")
DEFAULT_RESUME = "SPEED2"
KEY_CHECK_SECONDS = 3.0        # rok da stanje pokaze novu brzinu posle pritiska
KEY_FAILS_LIMIT = 2            # toliko neuspeha zaredom = tasteri ne rade, ide rezerva
KEY_FALLBACK_SECONDS = 300.0   # koliko dugo radi rezerva (mod) pre nove probe tasterima
SPEED_MIN_GAP_SECONDS = 5.0    # brzina se ne menja cesce od ovoga (igrac ne skace 2-3-2)
# Paneli (dan D): taster otvara panel, ruke "citaju", pa se posle PANEL_BACK_SECONDS vrati jezicak potreba.
PANEL_KEYS = {"needs": "o", "relationships": "r", "skills": "l", "career": "j", "aspiration": "g",
              "inventory": "i", "traits": "y"}
PANEL_READ_SECONDS = (1.2, 2.5)
PANEL_BACK_SECONDS = (3.0, 8.0)


def _reached(expect: str, speed: str | None) -> bool:
    return speed == expect or (expect == "SPEED3" and speed == "SUPER_SPEED3")


class KeyLead:
    """hands: start_keys(keys, done, read_seconds) i busy(). stopped(): prekidac korisnika je ukljucen."""

    def __init__(self, hands, clock: Callable[[], float] = time.monotonic,
                 stopped: Callable[[], bool] | None = None, rng: random.Random | None = None) -> None:
        self.hands = hands
        self.rng = rng or random.Random()
        self._back_due: float | None = None    # kad se vraca jezicak potreba (posle panela)
        self._back_wait = False                # panel je otvoren, rok za povratak jos nije postavljen
        self.clock = clock
        self.stopped = stopped or (lambda: False)
        self.want: str | None = None
        self.fails = 0
        self._fallback_until = float("-inf")
        self._expect: str | None = None       # brzina koju stanje treba da pokaze posle pritiska
        self._expect_at = 0.0
        self._outcome = None                  # ishod poslednjeg posla tastera (iz niti ruku)
        self._changed_at = float("-inf")      # poslednja potvrdjena promena brzine
        self._saw_held = False                # dok traje 'hold' mod je javio held == "lumi"
        self._ignored = False                 # igrac je sam pustio igru dok traje 'hold'

    # ------------------------------------------------------------ odgovor modu
    def on_state(self, state: dict, want_speed: str | None, hold: str | None) -> dict:
        """Deo odgovora modu. want_speed None = isto kao prosli put; hold = tekst dok LUMI ne odgovara."""
        now = self.clock()
        if want_speed is not None:
            self.want = want_speed
        speed, held = state.get("speed"), state.get("held")
        self._panel_back(now)
        if now < self._fallback_until:
            return self._fallback(speed, held, hold)
        reply = {"keys": True}
        if hold:
            reply["hold"] = hold
        if self.stopped():
            self._expect = None          # prekidac korisnika: nista se ne pritiska i ne broji
            return reply
        if not speed or not state.get("game_running"):
            return reply
        self._track_player(speed, held, hold)
        if self._busy():
            # Proba 29.11. 16:51: taster je cekao iza posla ruku (WC pa kuvanje), istekla je provera i dva takva
            # "neuspeha" su dala 300 s rezerve moda. Dok ruke rade nista se ne pritiska ni ne broji.
            if self._expect is not None:
                self._expect_at = now
            return reply
        if self._expect is not None:
            if _reached(self._expect, speed):
                self.fails, self._expect, self._changed_at = 0, None, now
            elif (self._outcome is not None and getattr(self._outcome, "stopped", False)) \
                    or now - self._expect_at >= KEY_CHECK_SECONDS:
                self._expect = None
                self.fails += 1
                if self.fails >= KEY_FAILS_LIMIT:
                    self.fails = 0
                    self._fallback_until = now + KEY_FALLBACK_SECONDS
                    log.info("Tasteri brzine ne rade - %d s brzinu i pauzu radi mod (rezerva).", KEY_FALLBACK_SECONDS)
                    return self._fallback(speed, held, hold)
            else:
                return reply             # ceka se provera prethodnog pritiska
        if hold and speed != PAUSED and not self._ignored and not held:
            self._press(PAUSE_KEY, PAUSED, now)
        elif not hold and speed == PAUSED and held == "lumi":
            target = self.want if self.want in SPEED_KEYS else DEFAULT_RESUME
            self._press(SPEED_KEYS[target], target, now)
        elif (not hold and speed in RUNNING_SPEEDS and self.want in SPEED_KEYS and not _reached(self.want, speed)
              and now - self._changed_at >= SPEED_MIN_GAP_SECONDS):
            self._press(SPEED_KEYS[self.want], self.want, now)
        return reply

    def _track_player(self, speed: str, held: str | None, hold: str | None) -> None:
        """Igra je potekla dok je mod drzao pauzu zbog LUMI, a 'hold' jos traje: pustio ju je igrac."""
        if not hold:
            self._saw_held = self._ignored = False
            return
        if held == "lumi":
            self._saw_held = True
        elif self._saw_held and speed != PAUSED:
            self._ignored = True

    # ------------------------------------------------------------ paneli
    def look(self, panel: str) -> None:
        """Otvori panel tasterom (pa ruke kratko 'citaju'); posle PANEL_BACK_SECONDS jezicak se vraca na potrebe."""
        key = PANEL_KEYS.get(panel)
        if key is None:
            return
        try:
            self.hands.start_keys([key], lambda outcome: None, read_seconds=self.rng.uniform(*PANEL_READ_SECONDS))
        except Exception:
            log.exception("Panel %s nije otvoren.", panel)
            return
        if panel != "needs":
            self._back_wait, self._back_due = True, None

    def _panel_back(self, now: float) -> None:
        if self._back_wait and not self._busy():
            self._back_wait, self._back_due = False, now + self.rng.uniform(*PANEL_BACK_SECONDS)
        if self._back_due is not None and now >= self._back_due and not self._busy():
            self._back_due = None
            try:
                self.hands.start_keys([PANEL_KEYS["needs"]], lambda outcome: None)
            except Exception:
                log.exception("Jezicak potreba nije vracen.")

    def _busy(self) -> bool:
        busy = getattr(self.hands, "busy", None)
        try:
            return bool(busy()) if busy is not None else False
        except Exception:
            return False

    def _fallback(self, speed: str | None, held: str | None, hold: str | None) -> dict:
        """Rezerva: kao pre tastera - mod drzi brzinu i pauzu; pauza zbog LUMI se nikad ne zaboravi."""
        reply = {}
        if self.want:
            reply["speed"] = self.want
        if hold:
            reply["hold"] = hold
        elif speed == PAUSED and held == "lumi":
            reply["unpause"] = self.want or DEFAULT_RESUME
        return reply

    def _press(self, key: str, expect: str, now: float) -> None:
        self._expect, self._expect_at, self._outcome = expect, now, None
        try:
            self.hands.start_keys([key], self._done)
        except Exception:
            log.exception("Taster %s nije poslat rukama.", key)
            self._outcome = _Stopped()

    def _done(self, outcome) -> None:
        self._outcome = outcome


class _Stopped:
    stopped = True
