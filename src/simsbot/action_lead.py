"""Radnje klikom na predmet (R2.2): koja radnja je na redu za ruke i sta se desilo na kraju grupe.

LUMI izabere do tri radnje (LumiLead); `mark` im dodaje `hands` pa mod ne ubacuje radnju sam nego
je ceka od ruku (najduze 15 s, kod opasnosti 8 s, pozar nikad). `on_state` za svako stanje iz igre
gleda sta mod javlja (`hands_batch`): cim je tekuca radnja na redu, ruke dobijaju posao
(`start_click`), a sledeca ide tek kad mod javi da je prethodna gotova. Ruke pokusavaju dva puta;
ako ne uspeju, posao javlja `giveup` pa radnju ubacuje mod. Na kraju grupe ispis i brojaci.
"""

import logging
import threading
import time

from simsbot import social
from simsbot.hands.input import OPERATOR_STOP
from simsbot.hands.jobs import ClickJob, ModEvents
from simsbot.hands.windows import Outcome

log = logging.getLogger(__name__)

HANDS_MAX_SECONDS = 15.0        # mod ne ceka ruke duze od ovoga po radnji
URGENT_HANDS_SECONDS = 8.0      # radnja zbog opasnosti (glad, WC, energija) ceka ruke krace
SOCIAL_HANDS_SECONDS = 20.0     # drustvena radnja ide kroz 2-3 podmenija (proba 29.11.: Witty Takedown nije stigao)
HANDS_GIVE_UP_SECONDS = 13.0    # posle ovoga ruke ne pocinju nov pokusaj
GIVE_UP_MARGIN_SECONDS = 2.0    # ruke odustaju bar toliko pre roka moda
FORGET_SECONDS = 20.0           # grupa koje mod vise nema, a ishod ne stize: zaboravi je
# Dan D: prolaznik ne ceka drugi pokusaj ruku - jedan pokusaj sa ovoliko vremena, pa mod (proba 28.11.).
INTRO_HANDS_SECONDS = 6.0


def _passerby(target: dict, state: dict) -> bool:
    """Meta radnje je Sim koji prolazi ulicom (social.passersby): on ne ceka ruke."""
    if target.get("type") != "sim":
        return False
    # I gost na vratima ne ceka drugi pokusaj (proba 30.11. 18:28: Liberty je otisla dok su ruke trazile metu).
    return any(str(row.get("id")) == str(target.get("id")) for row in social.passersby(state) + social.at_door(state))


def _lying(target: dict, state: dict) -> bool:
    """Meta je Sim koji spava (lezi u krevetu): telo mu je nisko, ruke ciljaju nize (proba 29.11.: Wake Up)."""
    if target.get("type") != "sim":
        return False
    row = next((r for r in state.get("people") or [] if str(r.get("id")) == str(target.get("id"))), None)
    return bool(row and (row.get("asleep") or "sleep" in str(row.get("doing") or "").lower()))


class ActionLead:
    """Vodi grupu radnji koju ruke zadaju klikom. `hands`: bilo sta sa start_click(job, events, done).

    done(outcome) se zove iz niti ruku kad posao zavrsi. Bez ruku (None) radnje idu kao pre: mod ih ubacuje.
    `memory` (ClickMemory) je samo drzac za ispis; ruke ga koriste preko BotHands.
    """

    def __init__(self, hands=None, memory=None, clock=time.monotonic) -> None:
        self.hands = hands
        self.memory = memory
        self.clock = clock
        self.events = ModEvents()
        pie = getattr(hands, "pie", None)
        if pie is not None:
            pie.events = self.events      # i pre prvog klika: kamera prati Sima (SimFollow)
        self.by_hands = 0
        self.by_mod = 0
        self._group: dict | None = None
        self._lock = threading.Lock()   # HTTP server radi u vise niti

    # ------------------------------------------------------------ LUMI-in odgovor
    def mark(self, result: dict | None, state: dict, urgent: bool, fire: bool) -> dict | None:
        """Odgovor sa `actions` dobija `hands` i rok; pozar, buđenje (nema `actions`) i izostanak ruku ga ne menjaju."""
        if self.hands is None or fire or not result or not result.get("actions") or result.get("batch") is None:
            return result
        seconds = URGENT_HANDS_SECONDS if urgent else HANDS_MAX_SECONDS
        social = {str(o.get("id")) for o in (state or {}).get("options") or [] if o.get("category")}
        if not urgent and any(str(a.get("id")) in social for a in result["actions"]):
            seconds = SOCIAL_HANDS_SECONDS
        marked = dict(result, hands=True, hands_max_seconds=seconds)
        with self._lock:
            self._group = {"batch": result["batch"], "max": seconds, "created": self.clock(), "seen_at": None, "jobs": {}}
        return marked

    # ------------------------------------------------------------ stanje iz igre
    def on_state(self, state: dict, messages: list[str], stamp: tuple | None = None) -> dict:
        """Polja za odgovor modu ('hands_job', 'pie_seen'). stamp = (mod_version, seq) za prepoznavanje restarta moda."""
        with self._lock:
            now = self.clock()
            self.events.feed(state, stamp)
            group = self._group
            if group is not None:
                last = state.get("last_batch") or {}
                if last.get("batch") == group["batch"]:
                    self._finish(group, last, messages)
                    self._group = None
                    self.events.clear_command()
                else:
                    self._advance(group, state, now)
            return self.events.reply_fields()

    def _advance(self, group: dict, state: dict, now: float) -> None:
        batch = self.events.batch_state()
        if batch is None or batch.get("batch") != group["batch"]:
            if now - (group["seen_at"] if group["seen_at"] is not None else group["created"]) >= FORGET_SECONDS:
                log.info("Grupa radnji %s nestala bez ishoda - zaboravljena.", group["batch"])
                self._group = None
                self.events.clear_command()
            return
        group["seen_at"] = now
        # Ruke je zaustavio prekidac korisnika: posle nastavka ista radnja ponovo ide rukama.
        for index, done in list(group["jobs"].items()):
            if done.outcome is not None and done.outcome.stopped and done.outcome.why == OPERATOR_STOP:
                del group["jobs"][index]
        item = next((i for i in batch.get("items") or [] if isinstance(i, dict) and i.get("index") == batch.get("current")), None)
        if (item is None or item.get("status") != "waiting" or not isinstance(item.get("index"), int)
                or item["index"] in group["jobs"] or not isinstance(item.get("target"), dict) or not item["target"]):
            return
        if any(job.outcome is None for job in group["jobs"].values()) or state.get("window"):
            return    # ruke su zauzete ili je otvoren prozor igre (njega resava WindowLead)
        if group.get("first") is None:
            group["first"] = item["index"]
        # Hitno je samo prva radnja (WC na ivici); posle nje obican rok (proba 29.11.: WC je pojeo rok kreveta).
        base = group["max"] if (group["max"] > URGENT_HANDS_SECONDS or item["index"] == group["first"]) else HANDS_MAX_SECONDS
        seconds = base - GIVE_UP_MARGIN_SECONDS
        if _passerby(item["target"], state):
            seconds = min(seconds, INTRO_HANDS_SECONDS)
        target = dict(item["target"])
        if _lying(target, state):
            target["lying"] = True
        job = ClickJob(group["batch"], item["index"], item.get("id") or "", item.get("label") or "", target,
                       give_up_at=now + seconds)
        group["jobs"][job.index] = job
        self.events.command(job.batch, job.index, 0, "wait")   # mod zna da je bot ziv dok ruke stignu na red
        try:
            self.hands.start_click(job, self.events, lambda outcome, job=job: setattr(job, "outcome", outcome))
        except Exception:
            log.exception("Ruke nisu pokrenute za radnju %s.", job.label)
            job.outcome = Outcome(False, "ruke nisu pokrenute")
            self.events.command(job.batch, job.index, 0, "giveup", "ruke nisu pokrenute")

    # ------------------------------------------------------------ kraj grupe
    def _finish(self, group: dict, last: dict, messages: list[str]) -> None:
        for index, row in enumerate(last.get("results") or []):
            text = row.get("label") or row.get("id") or "radnja"
            if row.get("by") == "hands":
                messages.append("  -> %s: rukama" % text)
                self.by_hands += 1
            else:
                messages.append("  -> %s: mod (%s)" % (text, self._why(group, index)))
                self.by_mod += 1
        messages.append("Radnje: %d rukama, %d mod" % (self.by_hands, self.by_mod))

    def _why(self, group: dict, index: int) -> str:
        seen = self.events.seen_item(group["batch"], index) or {}
        job = group["jobs"].get(index)
        outcome = job.outcome if job is not None else None
        return seen.get("why") or (outcome.why if outcome is not None and not outcome.ok else None) or "bez razloga"
