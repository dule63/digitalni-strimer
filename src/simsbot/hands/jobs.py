"""Posao ruku za jedan prozor igre: sta je prozor, dokle se ceka i sta su ruke uradile.

Bot (simsbot/window_lead.py) pravi posao cim se prozor otvori, a ruke ga resavaju
u svojoj niti (`run_window_job`). Dve strane se dogovaraju preko ovog objekta: bot
popuni `task` i postavi `go` kad je LUMI-ina odluka potvrdjena (mod je zna), a ruke
upisu `outcome`. `BotHands` je jedino mesto u botu sa pravim ulazima (WinBackend).
"""

import json
import logging
import math
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from config import LOG_DIR, REPO_ROOT

from . import blocker, screen, windows
from .idle import Idler, SimFollow
from .input import OPERATOR_STOP, PLAYER_QUIET_SECONDS, Hands, HandsStopped, WinBackend
from .pie import (ATTEMPTS, QUEUED_WAIT_SECONDS, SELECT_WAIT_SECONDS, TWO_TRIES_MIN_SECONDS, ClickMemory, Failure,
                  PieHands, wait_still)
from .windows import HandsWorker, Outcome, Task, WindowHands

log = logging.getLogger(__name__)

SETTLE_SECONDS = 1.3        # prozor se otvara uz animaciju: ruke ga gledaju tek posle toga
MOVE_LEAD_SECONDS = 1.5     # koliko pre klika (move_at) kursor krece ka izboru
POLL_SECONDS = 0.1          # provera da li je odluka stigla / da li je vreme za pokret
PLAYER_POLL_SECONDS = 0.2   # provera da li igrac jos drzi mis
AREA_CACHE_SECONDS = 5.0    # prozor igre za lutanje se trazi najvise na svakih ovoliko
FOCUS_ACK_SECONDS = 1.5     # koliko se ceka da mod potvrdi fokus (korak 'focus' u njegovoj stavci)
CLICK_ACK_SECONDS = 1.5     # isto za 'clicking': mod mora da trazi LUMI-inu stavku pre klika na predmet
EVENTS_KEPT = 300           # dogadjaji kuka koje bot pamti
MENU_LOOK_SECONDS = 3.0     # dok ruke nemaju posla: toliko izmedju pogleda da li je neki meni ostao na ekranu
MENU_NAMES_SHOWN = 14       # imena stavki menija u JSON-u neuspeha
ITEM_DONE = "done"
ITEM_TAKEN = ("pushed", "failed", "skipped")   # mod je sam preuzeo radnju (ili je nije bilo)
MOD_MARGIN_SECONDS = 2.0    # mod preuzima ovoliko posle roka ruku (rok moda = give_up_at + ovo)
CLICK_MIN_LEFT = 1.0        # klik u meniju se ne pocinje ako do roka moda ostaje manje od ovoga
# Proba 2.12.: Hand Buzzer i Impersonate - ruke su procitale poslednji natpis, a mod je bas tada preuzeo radnju.
# Kad je meni otvoren i LUMI-ina stavka je u njemu, ostao je samo put kroz podmenije: ruke i mod cekaju jos ovoliko.
MENU_EXTRA_SECONDS = 8.0
WINDOW_OPEN = "prozor igre je otvoren"
# Proba 2.12. (druga): Invite In i Share Secret - Robin je hodala, ruke su jurile metu i promasile. Odluka korisnika
# 3.12.: ruke kliknu na Sima samo dok stoji. Dok hoda cekaju; mod tada ne broji rok (najvise WALK_WAIT_SECONDS).
STILL_DISTANCE = 0.15       # m: manji pomak je stajanje (Sim se njise dok prica)
STILL_SECONDS = 1.0         # toliko bez pomaka = stoji (mod salje polozaj mete na 0.5 s)
WALK_WAIT_SECONDS = 20.0    # najduze cekanje da Sim stane, po radnji (isto u modu: HANDS_WALK_MAX_SECONDS)
WALK_POLL_SECONDS = 0.25
WALKING = "Sim hoda"
WALK_STARTED = "Sim je krenuo pre klika"


@dataclass
class HandsJob:
    window_id: int
    rows: list[str]                 # natpisi redova, za glance i skrol
    opened: float                   # monotonic: kad je mod otvorio prozor
    move_at: float                  # kursor ne krece ka izboru pre ovoga
    give_up_at: float               # dokle se ceka odluka (go)
    is_closed: Callable[[], bool]
    task: Task | None = None        # puni WindowLead kad je plan potvrdjen
    go: threading.Event = field(default_factory=threading.Event)
    outcome: Outcome | None = None  # puni nit ruku na kraju


def _wait_until(hands: Hands, clock: Callable[[], float], moment: float, closed: Callable[[], bool]) -> bool:
    """Ceka do `moment` (pomocu backend.sleep). Vraca True ako se prozor u medjuvremenu zatvorio."""
    while clock() < moment:
        if closed():
            return True
        hands.backend.sleep(min(POLL_SECONDS, moment - clock()))
    return closed()


def run_window_job(job: HandsJob, hands: Hands, eyes, clock: Callable[[], float] = time.monotonic) -> Outcome:
    """Nit ruku: sacekaj igraca, udji kursorom u prozor, cekaj LUMI-inu odluku, pa klikni. Uvek vraca ishod."""
    solver = WindowHands(hands, eyes, job.is_closed, clock)
    try:
        # Igrac drzi mis: cekaj mir, ali ne duze nego sto ostavlja vremena za klik; inace mod preuzima.
        patience = job.give_up_at - MOVE_LEAD_SECONDS
        while hands.watch():
            if clock() >= patience:
                return Outcome(False, "igrac drzi mis", stopped=True)
            hands.backend.sleep(PLAYER_POLL_SECONDS)
        reason = hands.ready()
        if reason:
            return Outcome(False, reason, stopped=True)
        if _wait_until(hands, clock, job.opened + SETTLE_SECONDS, job.is_closed):
            return Outcome(True, "zatvoren pre klika")
        solver.glance(job.rows)
        while not job.go.is_set():
            if job.is_closed():
                return Outcome(True, "zatvoren pre klika")
            if clock() >= job.give_up_at:
                return Outcome(False, "nema odluke na vreme")
            hands.backend.sleep(POLL_SECONDS)
        if _wait_until(hands, clock, job.move_at, job.is_closed):
            return Outcome(True, "zatvoren pre klika")
        return solver.solve(job.task)
    except HandsStopped as exc:
        return Outcome(False, str(exc), solver.steps, stopped=True)
    finally:
        hands.release()


# ---------------------------------------------------------------- tasteri igre (dan D)
def run_keys(hands: Hands, keys: list[str], read_seconds: float = 0.0) -> Outcome:
    """Nit ruku: tasteri redom (tap), pa read_seconds cekanja (covek cita panel). Uvek vraca ishod."""
    try:
        reason = hands.ready()
        if reason:
            return Outcome(False, reason, stopped=True)
        for name in keys:
            hands.tap(name)
        if read_seconds > 0:
            hands.backend.sleep(read_seconds)
        return Outcome(True, "tasteri")
    except HandsStopped as exc:
        return Outcome(False, str(exc), stopped=True)
    finally:
        hands.release()


# Proba 29.11. 17:25: mod je odgovorio na "Invite Over" (izbor primljen), a prozor je ostao na ekranu i igra na
# pauzi - sve je stalo. Posle odgovora moda ruke pogledaju: ako se naslov prozora jos vidi, jednom Esc.
STALE_LOOK_DELAY_SECONDS = 1.5     # igra sama zatvara prozor posle odgovora - prvo joj se da vremena
STALE_ESC_SETTLE_SECONDS = 0.8


def run_close_stale(hands: Hands, eyes, title: str) -> Outcome:
    """Nit ruku: naslov prozora na koji je mod odgovorio jos na ekranu -> Esc (samo tada: Esc bez prozora otvara meni)."""
    try:
        reason = hands.ready()
        if reason:
            return Outcome(False, reason, stopped=True)
        hands.backend.sleep(STALE_LOOK_DELAY_SECONDS)
        if not screen.find_text(eyes.look(1).lines, title):
            return Outcome(True, "prozor zatvoren")
        hands.tap("esc")
        hands.backend.sleep(STALE_ESC_SETTLE_SECONDS)
        if screen.find_text(eyes.look(1).lines, title):
            return Outcome(False, "prozor i posle Esc na ekranu")
        return Outcome(True, "Esc zatvorio prozor koji je ostao na ekranu")
    except HandsStopped as exc:
        return Outcome(False, str(exc), stopped=True)
    finally:
        hands.release()


# ---------------------------------------------------------------- radnje na predmetu (R2.2)
class ModEvents:
    """Sta mod javlja o radnjama za ruke (hands_batch, pie_events, last_batch) i sta bot njemu naredjuje (hands_job).

    HTTP nit hrani (feed), nit ruku cita i naredjuje. Brojac dogadjaja moda ('n') krece iznova pri
    lumi.reload: restart se prepoznaje po promeni verzije / vracenom 'seq' poruke ili po 'n' koje ide
    unazad, i tada se zaboravlja sve (inace bi mod, koji dogadjaje salje samo ako je n > pie_seen, cutao).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states = 0                       # stanja sa dogadjajima kuka (raste i posle restarta moda)
        self._focus_sim = 0                    # broj zahteva da mod vrati kameru na Sima (mod radi na promenu)
        self._reset()

    def _reset(self) -> None:
        self._events: dict[int, dict] = {}
        self._last_n = 0
        self._batch: dict | None = None
        self._last: dict | None = None        # last_batch kakav je stigao
        self._job: dict | None = None
        self._window: dict | None = None      # otvoren prozor igre iz poslednjeg stanja
        self._camera: dict | None = None      # polozaj kamere (R2.2b)
        self._sim_pos: list | None = None     # gde je aktivni Sim (kamera ga prati)
        self._stamp: tuple | None = None
        self._seen: dict[tuple, dict] = {}    # poslednja vidjena stavka po (grupa, indeks): razlog posle kraja grupe

    # ---- nit servera
    def feed(self, state: dict, stamp: tuple | None = None) -> None:
        """stamp = (mod_version, seq) iz poruke moda; bez njega restart se prepoznaje samo po 'n'."""
        with self._lock:
            if self._restarted(stamp):
                log.info("Mod se ponovo pokrenuo (%s) - zaboravljam dogadjaje i naloge ruku.", stamp)
                self._reset()
            if stamp is not None:
                self._stamp = stamp
            if "pie_events" in state:
                self._states += 1
            for event in state.get("pie_events") or []:
                number = event.get("n")
                if not isinstance(number, int):
                    continue
                if number < self._last_n and number not in self._events:
                    log.info("Brojac dogadjaja moda je krenuo iznova (%d posle %d) - zaboravljam stare.", number, self._last_n)
                    stamp_kept = self._stamp
                    self._reset()
                    self._stamp = stamp_kept
                if number not in self._events:
                    self._events[number] = event
                    self._last_n = max(self._last_n, number)
            for number in sorted(self._events)[:-EVENTS_KEPT]:
                del self._events[number]
            self._window = state.get("window") or None
            if "camera" in state:
                self._camera = state.get("camera") or None
            if "sim_pos" in state:
                self._sim_pos = state.get("sim_pos") or None
            batch = state.get("hands_batch")
            if isinstance(batch, dict) and batch:
                # Samo stavke koje su recnici (mod nikad ne salje drugacije, ali losa poruka ne sme da obori obradu).
                self._batch = dict(batch, items=[i for i in batch.get("items") or [] if isinstance(i, dict)])
                for item in self._batch["items"]:
                    self._seen[(self._batch.get("batch"), item.get("index"))] = item
            else:
                self._batch = None
            last = state.get("last_batch")
            if isinstance(last, dict) and last:
                self._last = dict(last, results=[r for r in last.get("results") or [] if isinstance(r, dict)])
            self._drop_finished_job()

    def _restarted(self, stamp: tuple | None) -> bool:
        if stamp is None or self._stamp is None:
            return False
        (version, seq), (old_version, old_seq) = stamp, self._stamp
        return version != old_version or (isinstance(seq, int) and isinstance(old_seq, int) and seq < old_seq)

    def _drop_finished_job(self) -> None:
        """Nalog se ponavlja dok mod ne zavrsi tu radnju (ili ne pocne druga grupa)."""
        job = self._job
        if job is None:
            return
        item = self._item(job["batch"], job["index"])
        newer = self._batch is not None and self._batch.get("batch") != job["batch"]
        if newer or (item is not None and item.get("status") in (ITEM_DONE,) + ITEM_TAKEN):
            self._job = None

    # ---- nit ruku
    def last_n(self) -> int:
        with self._lock:
            return self._last_n

    def since(self, number: int, what: str | None = None) -> list[dict]:
        with self._lock:
            return [event for n, event in sorted(self._events.items())
                    if n > number and (what is None or event.get("what") == what)]

    def states(self) -> int:
        """Koliko je stanja sa dogadjajima kuka stiglo do sada: novo stanje = mod je javio sve hovere do tada."""
        with self._lock:
            return self._states

    def camera(self) -> dict | None:
        """{"camera": [...], "target": [...]} iz poslednjeg stanja koje ga je nosilo, ili None."""
        with self._lock:
            return self._camera

    def sim_pos(self) -> list | None:
        """[x, y, z] aktivnog Sima iz poslednjeg stanja, ili None (nije na placu, stariji mod)."""
        with self._lock:
            return self._sim_pos

    def window_open(self):
        """Id otvorenog prozora igre (iz poslednjeg stanja) ili None. Dok je otvoren, ruke ne klikcu u svet."""
        with self._lock:
            if not self._window:
                return None
            return self._window.get("id", True)

    def item(self, batch, index) -> dict | None:
        """Stavka grupe kako je mod vidi; posle kraja grupe sazetak iz last_batch (status done/pushed/failed)."""
        with self._lock:
            return self._item(batch, index)

    def _item(self, batch, index) -> dict | None:
        if self._batch and self._batch.get("batch") == batch:
            return next((i for i in self._batch.get("items") or [] if i.get("index") == index), None)
        last = self._last
        if last and last.get("batch") == batch:
            results = last.get("results") or []
            if isinstance(index, int) and 0 <= index < len(results):
                row = results[index]
                status = ITEM_DONE if row.get("by") == "hands" and row.get("ok") else ("pushed" if row.get("ok") else "failed")
                seen = self._seen.get((batch, index)) or {}
                return {"index": index, "id": row.get("id"), "label": row.get("label"), "status": status,
                        "why": seen.get("why"), "by": row.get("by"), "result": row.get("result")}
        return None

    def seen_item(self, batch, index) -> dict | None:
        """Poslednja stavka koju je mod poslao u hands_batch (ima razlog 'why' kad je mod preuzeo)."""
        with self._lock:
            return self._seen.get((batch, index))

    def batch_state(self) -> dict | None:
        with self._lock:
            return self._batch

    def command(self, batch, index, attempt: int, do: str, why: str | None = None, more: float | None = None,
                walking: bool = False) -> None:
        """Tekuci nalog modu; ponavlja se u svakom odgovoru dok mod ne zavrsi tu radnju (to je i znak da bot zivi).

        more: ruke su u meniju sa LUMI-inom stavkom - mod produzava rok ove radnje za toliko (jednom po radnji).
        walking: meta (Sim) hoda i ruke cekaju da stane - mod dok traje ne broji rok.
        """
        job = {"batch": batch, "index": index, "attempt": attempt, "do": do}
        if why:
            job["why"] = why
        if more:
            job["more"] = more
        if walking:
            job["walking"] = True
        with self._lock:
            self._job = job

    def clear_command(self) -> None:
        with self._lock:
            self._job = None

    def focus_sim(self) -> None:
        """Mod neka vrati kameru na aktivnog Sima (kao klik na njegov portret)."""
        with self._lock:
            self._focus_sim += 1

    def reply_fields(self) -> dict:
        with self._lock:
            fields = {"focus_sim": self._focus_sim} if self._focus_sim else {}
            if self._job is None:
                return fields
            return dict(fields, hands_job=dict(self._job), pie_seen=self._last_n)


@dataclass
class ClickJob:
    """Jedna LUMI-ina radnja koju ruke zadaju klikom na predmet."""
    batch: int
    index: int
    option_id: str
    label: str
    target: dict                    # {"id", "type", "name", "level"} iz hands_batch
    give_up_at: float               # posle ovoga ruke ne pocinju novi pokusaj
    outcome: Outcome | None = None  # puni ga ko je pokrenuo posao (done), na kraju
    view_tried: bool = False        # prvi pokusaj je bio bez kamere iz moda (R2.2c)
    one_try: bool = False           # kratak rok (hitno): jedan pokusaj sa celim vremenom, pa mod (run_click_job)
    extended: bool = False          # rok je vec produzen za MENU_EXTRA_SECONDS (meni sa stavkom je otvoren)
    may_wait_walk: bool = True      # sme da ceka da Sim stane i da modu zaustavi rok (prolaznik ne: on odlazi)
    walked: float = 0.0             # koliko je vec cekano da Sim stane (zbir svih pokusaja)
    gave_up: bool = False           # posle prozora igre vec je poslat 'giveup' (action_lead.py)

    @property
    def last_click_at(self) -> float:
        """Posle ovoga nijedan klik misem (guard): mod preuzima MOD_MARGIN_SECONDS posle roka ruku."""
        return self.give_up_at + MOD_MARGIN_SECONDS - CLICK_MIN_LEFT


def _give_up(events: ModEvents, job: ClickJob, attempt: int, why: str, steps: list[str] | None = None,
             stopped: bool = False) -> Outcome:
    events.command(job.batch, job.index, attempt, "giveup", why)
    return Outcome(False, why, steps or [], stopped=stopped)


def _wait_item(events: ModEvents, job: ClickJob, pie, clock, wanted, seconds: float) -> dict | None:
    """Ceka da stavka u modu zadovolji `wanted(stavka)`; vraca je ili None. Staje i kad je mod preuzeo radnju."""
    deadline = clock() + seconds
    while True:
        item = events.item(job.batch, job.index)
        if item is not None and (wanted(item) or item.get("status") in ITEM_TAKEN):
            return item
        if clock() >= deadline:
            return None
        pie.sleep(0.05)


def _taken(item: dict | None) -> Failure | None:
    if item is not None and item.get("status") in ITEM_TAKEN:
        return Failure("mod je preuzeo radnju (%s)" % (item.get("why") or "bez razloga"), retry=False, no_giveup=True)
    return None


def _wait_still(job: ClickJob, pie, events: ModEvents, clock, attempt: int, record: dict):
    """Meta je Sim: ceka da stoji (bez pomaka STILL_SECONDS). Polozaj na kom stoji, None (nije Sim) ili Failure.

    Dok Sim hoda, ruke ne mrdaju ka njemu; modu ide 'walking' pa on ne broji rok, a rok ruku se pomera za isto.
    """
    target_pos = getattr(pie, "_target_pos", None)
    if job.target.get("type") != "sim" or target_pos is None:
        return None
    last = target_pos(job)
    if last is None:
        return None
    since = clock()
    walk_from = None
    while clock() - since < STILL_SECONDS:
        pie.sleep(WALK_POLL_SECONDS)
        taken = _taken(events.item(job.batch, job.index))
        if taken:
            return taken
        pos = target_pos(job)
        if pos is not None and math.dist(pos, last) > STILL_DISTANCE:
            if not job.may_wait_walk:
                # Prolaznik ne staje: mod ga preuzima odmah, ne posle celog roka (pregled 3.12.: 6 s je odlazio).
                return Failure(WALKING, retry=False)
            last, since = pos, clock()
            if walk_from is None:
                walk_from = clock()
                events.command(job.batch, job.index, attempt, "wait", walking=True)
        walking_for = clock() - walk_from if walk_from is not None else 0.0
        if job.walked + walking_for >= WALK_WAIT_SECONDS:
            job.walked += walking_for
            record["walked"] = round(job.walked, 1)
            return Failure(WALKING, retry=False)
    if walk_from is not None:
        waited = clock() - walk_from
        record["walked"] = round(waited, 1)
        job.walked += waited
        job.give_up_at += waited        # mod za to vreme nije brojao rok
    return last


def _make_guard(job: ClickJob, events: ModEvents, clock, attempt: int):
    """Razlog zasto sada ne sme nijedan klik misem (ili None): prozor igre, mod preuzeo, rok moda."""
    def guard() -> str | None:
        if events.window_open() is not None:
            return "prozor igre je otvoren"
        item = events.item(job.batch, job.index)
        if item is None:
            return "mod ne drzi radnju"
        if item.get("status") != "clicking" or item.get("attempt") != attempt:
            return "mod je preuzeo radnju" if item.get("status") in ITEM_TAKEN + (ITEM_DONE,) else "mod ne drzi radnju"
        if clock() > job.last_click_at:
            return "nema vremena (rok moda)"
        return None

    return guard


STUCK_MENU = "meni je ostao na ekranu"


def _stuck(pie, failure: Failure) -> Failure:
    """Dan D: meni koji ni Esc ni klik u prazno nisu zatvorili zaustavlja posao (sledeci klik bi ga pogodio)."""
    if getattr(pie, "left_open", None):
        return Failure(STUCK_MENU, retry=False)
    return failure


def _clear(pie) -> bool:
    """Meni od ranije (ili koji je igra kasno otvorila) zatvoren; True = ekran je cist."""
    clear = getattr(pie, "clear_menu", None)
    return True if clear is None else clear()


def _close(pie, failure: Failure) -> Failure:
    """Zatvori meni i vrati razlog neuspeha (ili STUCK_MENU kad meni nije nestao)."""
    pie.close()
    return _stuck(pie, failure)


def _attempt(job: ClickJob, pie, events: ModEvents, memory, clock, attempt: int, record: dict, marks: list) -> Failure | None:
    """Jedan pokusaj: fokus kamere, smirena slika, nisanjenje, klik, put kroz meni, potvrda. None = uspelo."""
    if not _clear(pie):
        return Failure(STUCK_MENU, retry=False)     # nijedan pokret ka meti dok je na ekranu neki meni
    kind = job.target.get("type") or ""
    rect = pie.game_rect()
    record["rect"] = [rect.x, rect.y, rect.w, rect.h]
    view_ready = getattr(pie, "can_view", None)
    clicking_sent = False
    still = _wait_still(job, pie, events, clock, attempt, record)
    if isinstance(still, Failure):
        return still
    if attempt == 1 and view_ready is not None and view_ready(job):
        # R2.2c: ruke same nadju metu (izracunato mesto, strelice ako treba), bez kamere iz moda. Nalog 'clicking'
        # ide odmah (kamera iz moda ne treba): mod ga potvrdi dok ruke traze, pa klik ne ceka na potvrdu.
        job.view_tried = True
        events.command(job.batch, job.index, attempt, "clicking")
        clicking_sent = True
        found = pie.view_aim(job, rect)
        if getattr(pie, "search", None):
            record["search"] = pie.search      # poza, meta, izracunat piksel, svaki hover (za JSON neuspeha)
        if isinstance(found, Failure):
            record["view"] = found.why
            return found
        x, y, how = found
        dy = None
    else:
        focus_try = attempt - (1 if job.view_tried else 0)
        if focus_try == 1 or kind == "sim":      # kamera se ne vraca na predmet koji miruje; Sim se krece
            events.command(job.batch, job.index, attempt, "focus")
            item = _wait_item(events, job, pie, clock,
                              lambda i: i.get("step") == "focus" and i.get("attempt") == attempt, FOCUS_ACK_SECONDS)
            if _taken(item):
                return _taken(item)
            if item is None:
                record["focus_ack"] = False
            seconds = wait_still(pie.grab, rect, pie.sleep, pie.now)
            memory.settled(seconds)
            record["settle"] = round(seconds, 2)
        if clock() >= job.give_up_at:
            return Failure("nema vremena", retry=False)
        aimed = pie.aim(job, rect, focus_try)
        if isinstance(aimed, Failure):
            record["aim"] = {"why": aimed.why}
            return aimed                       # hover nije potvrdio metu: nema klika naslepo
        x, y, dy, how = aimed
    marks.append((x, y))
    record["aim"] = {"x": x, "y": y, "dy": dy, "how": how}
    if not clicking_sent:
        events.command(job.batch, job.index, attempt, "clicking")
    item = _wait_item(events, job, pie, clock,
                      lambda i: i.get("status") == "clicking" and i.get("attempt") == attempt, CLICK_ACK_SECONDS)
    if _taken(item):
        return _taken(item)
    if item is None:
        return Failure("mod nije potvrdio klik")
    if clock() >= job.give_up_at:
        return Failure("nema vremena", retry=False)
    if still is not None:
        now_pos = pie._target_pos(job)
        if now_pos is not None and math.dist(now_pos, still) > STILL_DISTANCE:
            return Failure(WALK_STARTED)       # bez klika; sledeci pokusaj opet ceka da stane
    pie.guard = _make_guard(job, events, clock, attempt)

    menu = pie.open(job, x, y)
    if isinstance(menu, Failure):
        if menu.missed_target and dy is not None:
            memory.miss(kind, dy)
        return _stuck(pie, menu)
    learn = getattr(pie, "learn_from_menu", None)
    if learn is not None:
        learn(job, menu, (x, y), rect)      # tacka sveta pod kursorom uci kameru (i kad je kamera bila iz moda)
    record["menu"] = {"target": menu.get("target"), "count": menu.get("count"), "want": menu.get("want"),
                      "items": [i.get("name") for i in (menu.get("items") or [])[:MENU_NAMES_SHOWN]]}
    want = menu.get("want")
    if not want:
        return _close(pie, Failure("mod nije javio trazenu stavku"))
    if want.get("item_id") is None:
        return _close(pie, Failure("radnje nema u meniju", retry=False))
    if not job.extended:
        # Meta je pogodjena i stavka je u meniju: ostao je samo put kroz podmenije (proba 2.12.: 4 nivoa, Sim hoda).
        job.extended = True
        job.give_up_at += MENU_EXTRA_SECONDS
        record["more"] = MENU_EXTRA_SECONDS
        events.command(job.batch, job.index, attempt, "clicking", more=MENU_EXTRA_SECONDS)

    n0 = events.last_n()
    done = pie.choose(menu, pie.path_texts(menu))
    if isinstance(done, Failure):
        return _stuck(pie, done)
    deadline = clock() + SELECT_WAIT_SECONDS
    select = None
    while select is None:
        found = events.since(n0, "select")
        if found:
            select = found[-1]
        elif clock() >= deadline:
            break
        else:
            pie.sleep(0.05)
    if select is None:
        return _close(pie, Failure("izbor nije stigao do igre"))
    if select.get("ignored"):
        return _close(pie, Failure("pogresna stavka"))
    if not select.get("ok"):
        # Proba 29.11. 16:15: Discuss Fine Cuisine dok Ervin kuva - igra je vratila "ne", a radnju je stavila u red
        # iza kuvanja; onda ju je i mod ubacio. "Ne" vazi tek kad mod ni posle cekanja ne vidi radnju u redu.
        item = _wait_item(events, job, pie, clock, lambda i: i.get("status") == ITEM_DONE, QUEUED_WAIT_SECONDS)
        if item is None or item.get("status") != ITEM_DONE:
            return _close(pie, Failure("igra nije prihvatila izbor"))
        record["queued_after_no"] = True
        if dy is not None:
            memory.ok(kind, dy)
        return None
    item = _wait_item(events, job, pie, clock,
                      lambda i: i.get("status") == ITEM_DONE or events.window_open() is not None, QUEUED_WAIT_SECONDS)
    if item is None or item.get("status") != ITEM_DONE:
        # Izbor je primljen: ako se otvorio prozor igre ("Cook..."), dalje ga vodi tok prozora (radnja ulazi u red
        # tek posle njega). Inace novi pokusaj ne sme (radnja bi mogla da udje dvaput), a ni giveup.
        if _taken(item):
            return _taken(item)
        if events.window_open() is not None:
            record["window"] = True
            if dy is not None:
                memory.ok(kind, dy)
            return None
        return Failure("radnja nije potvrdjena u redu", retry=False, no_giveup=True)
    if dy is not None:
        memory.ok(kind, dy)
    return None


def _save_failure(job: ClickJob, pie, out_dir: Path, why: str, tries: list, marks: list) -> None:
    """Slika i razlog neuspeha: out_dir/<grupa>-<indeks>.png i .json."""
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        rect = pie.game_rect()
        view = getattr(pie.eyes, "view", None)
        info = {"batch": job.batch, "index": job.index, "option_id": job.option_id, "label": job.label,
                "target": job.target, "why": why, "tries": tries, "trail": list(pie.trail),
                "rect": [rect.x, rect.y, rect.w, rect.h]}
        if view is not None:
            info["lines"] = [{"text": line.text, "box": [round(v) for v in line.box]} for line in view.lines]
        name = "%s-%s" % (job.batch, job.index)
        (out_dir / (name + ".json")).write_text(json.dumps(info, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        screen.save_png(out_dir / (name + ".png"), pie.grab(rect), [(x - rect.x, y - rect.y) for x, y in marks])
    except Exception:
        log.exception("Slika neuspeha za radnju %s-%s nije sacuvana.", job.batch, job.index)


def run_click_job(job: ClickJob, pie, events: ModEvents, memory, out_dir: Path, clock=time.monotonic) -> Outcome:
    """Nit ruku: jedna LUMI-ina radnja klikom na predmet i stavku menija; do ATTEMPTS pokusaja. Uvek vraca ishod.

    Neuspeh: nalog 'giveup' modu (on odmah ubacuje radnju) i slika + razlog u out_dir (osim kad su ruke stale).
    """
    hands = pie.hands
    tries: list[dict] = []
    marks: list[tuple[int, int]] = []
    try:
        reason = hands.ready()
        if reason:
            return _give_up(events, job, 1, reason, stopped=True)
        why = "nema vremena"
        failure = None
        # Kratak rok (hitna radnja): drugi pokusaj ne bi stao, pa prvi dobija celo vreme, a posle njega radi mod.
        job.one_try = job.last_click_at - clock() < TWO_TRIES_MIN_SECONDS
        for attempt in range(1, ATTEMPTS + 1):
            if clock() >= job.give_up_at:
                why = "nema vremena"
                failure = None
                break
            record: dict = {"attempt": attempt}
            tries.append(record)
            failure = _attempt(job, pie, events, memory, clock, attempt, record, marks)
            if failure is None:
                why_ok = "rukama (prozor igre)" if record.get("window") else "rukama"
                return Outcome(True, why_ok, ["pokusaj %d" % attempt])
            record["why"] = why = failure.why
            log.info("Ruke: %s - pokusaj %d: %s", job.label or job.option_id, attempt, failure.why)
            if failure.why == WINDOW_OPEN:
                # Proba 2.12.: "Always Connected" usred WC-a -> mod je ubacio radnju. Prozor resava WindowLead (isti
                # radnik ruku), mod dok je prozor otvoren ne broji vreme: ruke staju bez giveup, a ActionLead istu
                # radnju zadaje ponovo kad se prozor zatvori.
                _clear(pie)
                return Outcome(False, WINDOW_OPEN, ["pokusaj %d: %s" % (attempt, WINDOW_OPEN)], stopped=True)
            if not failure.retry or job.one_try:
                break
        steps = ["pokusaj %d: %s" % (t["attempt"], t.get("why", "?")) for t in tries]
        if tries:
            _save_failure(job, pie, Path(out_dir), why, tries, marks)
        # Posle svakog neuspeha, sta god da ga je izazvalo, meni se zatvori dok mod jos drzi grupu (javlja i nove menije).
        _clear(pie)
        if tries and failure is not None and failure.no_giveup:
            outcome = Outcome(False, why, steps)    # izbor je primljen / mod je vec odlucio: nista se vise ne naredjuje
        else:
            outcome = _give_up(events, job, max(len(tries), 1), why, steps)
        return outcome
    except HandsStopped as exc:
        steps = ["pokusaj %d: %s" % (t["attempt"], t.get("why", "stale ruke")) for t in tries]
        if str(exc) == OPERATOR_STOP:
            # Prekidac korisnika: igra stoji, pa mod ne sme da ubaci radnju (giveup); posle nastavka je ruke rade ponovo.
            return Outcome(False, OPERATOR_STOP, steps, stopped=True)
        outcome = _give_up(events, job, max(len(tries), 1), str(exc), steps, stopped=True)
        if tries:
            # Da se vidi sta je pomerilo kursor (proba 2026-10-28: "igrac" usred menija za kuvanje).
            tries[-1]["jump"] = getattr(hands, "last_jump", None)
            _save_failure(job, pie, Path(out_dir), str(exc), tries, marks)
        return outcome
    finally:
        pie.guard = None
        hands.release()


class _LastLook:
    """Oci koje pamte poslednji pogled, za sliku kad ruke ne uspeju."""

    def __init__(self, eyes) -> None:
        self.eyes = eyes
        self.view: windows.View | None = None

    def look(self, scale: int = 1) -> windows.View:
        self.view = self.eyes.look(scale)
        return self.view


class BotHands:
    """Ruke u botu: jedan radnik sa lutanjem kursora, poslovima za prozore i radnjama klikom. Nikad u testovima (pravi miš).

    strings: tekstovi igre (GameStrings) - treba ih kruznom meniju da bi znao imena natpisa.
    """

    def __init__(self, out_dir: Path | None = None, idle: bool = True, strings=None) -> None:
        self.out_dir = out_dir or LOG_DIR / "hands" / datetime.now().strftime("bot-%Y-%m-%d_%H-%M-%S")
        self.hands = Hands(WinBackend())
        # Na pocetku mis drzi igrac (upravo je pokrenuo bota i prelazi u igru): ruke krecu tek posle
        # PLAYER_QUIET_SECONDS mira sa igrom u prvom planu (kraj pauze javlja lutanje, Idler.step).
        self.hands.start_paused()
        self.hands.on_player = self._on_player
        self.eyes = _LastLook(windows.Eyes())
        self._area_cache: tuple[float, screen.Rect | None] = (float("-inf"), None)
        self.vision = None    # postavlja sims_bot.main: blocker.Vision (Claude gleda sliku zaglavljenog prozora)
        self._unblocks = 0
        self.memory = ClickMemory(REPO_ROOT / "cache" / "hands_world.json")
        # events (ModEvents) postavlja ActionLead (i stize sa svakim poslom); PieHands radi samo u niti ruku.
        self.pie = PieHands(self.hands, self.eyes, self._grab, screen.Reader().read, None, self.memory,
                            self.hands.backend.sleep, self.hands.backend.now, strings=strings, area=self._area)
        follow = SimFollow(self.pie, self._area).step
        self._menu_look = 0.0
        idler = Idler(self.hands, self._area, follow)

        def idle_step() -> float:
            # Meni koji je ostao (igrac uzeo mis, stigao poziv): zatvara se cim ruke smeju, a ne tek uz sledeci posao.
            now = time.monotonic()
            due = self.pie.pending or now - self._menu_look >= MENU_LOOK_SECONDS
            if due and self.hands.ready() is None and self._area() is not None:
                self._menu_look = now
                try:
                    self.pie.clear_menu()
                except HandsStopped:
                    pass
                finally:
                    self.hands.release()
            return idler.step()

        self.worker = HandsWorker(idle=idle_step if idle else None)

    def _grab(self, region: screen.Rect | None = None):
        """Slika regiona ekrana (None = prozor igre), bez citanja teksta."""
        rect = region or self._area()
        if rect is None:
            raise HandsStopped("prozor igre nije nadjen")
        return screen.capture(rect)

    def _area(self) -> screen.Rect | None:
        """Prozor igre za lutanje (pamti se AREA_CACHE_SECONDS)."""
        at, rect = self._area_cache
        now = time.monotonic()
        if now - at >= AREA_CACHE_SECONDS:
            found = screen.find_game_window()
            rect = found[1] if found else None
            self._area_cache = (now, rect)
        return rect

    def _on_player(self, paused: bool) -> None:
        if paused:
            log.info("Ruke stoje: igrac koristi mis")
        else:
            log.info("Ruke nastavljaju posle %d s mira", PLAYER_QUIET_SECONDS)

    def hold(self, on: bool) -> None:
        """Prekidac korisnika: True zaustavi ruke (i usred pokreta), False ih pusti dalje."""
        if on == self.hands.operator_hold:
            return
        self.hands.operator_hold = on
        log.info("Ruke stoje: prekidac korisnika" if on else "Ruke nastavljaju: prekidac korisnika")

    def set_away(self, reason: str | None) -> None:
        """Sim nije kod kuce (skola, posao): ruke staju i usred pokreta; None = opet smeju."""
        if reason == self.hands.away:
            return
        self.hands.away = reason
        log.info("Ruke stoje: %s" % reason if reason else "Ruke nastavljaju: Sim je kod kuce")

    def started(self) -> bool:
        """True kad ruke nisu u pauzi igraca (na pocetku: kad se mis smiri, a igra je u prvom planu)."""
        return not self.hands.player_paused

    def start(self, job: HandsJob) -> None:
        """Posao ide u nit ruku; ishod se upisuje u job.outcome."""
        self.worker.submit(lambda: run_window_job(job, self.hands, self.eyes), lambda result, error: self._done(job, result, error))

    def start_keys(self, keys: list[str], done: Callable[[Outcome], None], read_seconds: float = 0.0) -> None:
        """Tasteri igre idu u istu nit ruku kao klikovi; done(ishod) iz niti ruku."""
        def finished(result, error):
            if error is not None or result is None:
                log.error("Tasteri %s nisu pritisnuti", keys, exc_info=error)
                result = Outcome(False, "greska: %s" % (error,))
            done(result)
        def press():
            if self.pie.pending and self.hands.ready() is None:
                try:
                    _clear(self.pie)
                except HandsStopped as exc:
                    return Outcome(False, str(exc), stopped=True)
            return run_keys(self.hands, list(keys), read_seconds)
        self.worker.submit(press, finished)

    def busy(self) -> bool:
        return self.worker.busy

    def start_close_stale(self, title: str) -> None:
        """Posle odgovora moda: prozor koji je ostao na ekranu zatvara Esc (run_close_stale)."""
        def finished(result, error):
            if error is not None or result is None:
                log.error("Provera prozora posle moda nije uspela", exc_info=error)
            elif result.why != "prozor zatvoren":
                log.info("Prozor \"%s\" posle odgovora moda: %s", title, result.why)

        def close():
            # Slika pre naslova (proba 30.11.): naslov "Aged Up" nije prepoznat i igra je stajala 71 s.
            outcome = blocker.run_unblock(self.hands, self.eyes, None, self.out_dir, "posle-moda", STALE_LOOK_DELAY_SECONDS)
            if outcome.why == "nema prozora":
                return run_close_stale(self.hands, self.eyes, title)
            return outcome
        self.worker.submit(close, finished)

    def start_unblock(self, done: Callable[[Outcome], None], ask: bool = True) -> None:
        """Igra stoji, a niko je nije pauzirao: ruke zatvaraju prozor koji je drzi (blocker.run_unblock)."""
        self._unblocks += 1
        tag = "%d" % self._unblocks

        def finished(result, error):
            if error is not None or result is None:
                log.error("Zatvaranje prozora nije uspelo", exc_info=error)
                result = Outcome(False, "greska: %s" % (error,))
            done(result)
        self.worker.submit(lambda: blocker.run_unblock(self.hands, self.eyes, self.vision if ask else None,
                                                       self.out_dir, tag), finished)

    def start_click(self, job: ClickJob, events: ModEvents, done: Callable[[Outcome], None]) -> None:
        """Radnja klikom ide u istu nit ruku (prozori i lutanje se nikad ne preklapaju); done(ishod) na kraju."""
        self.pie.events = events
        self.worker.submit(lambda: run_click_job(job, self.pie, events, self.memory, self.out_dir),
                           lambda result, error: self._click_done(job, events, result, error, done))

    def _click_done(self, job: ClickJob, events: ModEvents, result: Outcome | None, error: Exception | None,
                    done: Callable[[Outcome], None]) -> None:
        if error is not None or result is None:
            log.error("Posao ruku za radnju %s nije uspeo", job.label or job.option_id, exc_info=error)
            result = Outcome(False, "greska: %s" % (error,))
            events.command(job.batch, job.index, 1, "giveup", result.why)   # mod odmah preuzima
        if result.stopped and result.why == WINDOW_OPEN:
            log.info("Ruke: %s - stale dok je otvoren prozor igre (posle njega ponovo)", job.label or job.option_id)
        else:
            log.info("Ruke: %s - %s", job.label or job.option_id,
                     "rukama" if result.ok else "ruke odustale (%s)" % result.why)
        done(result)

    def _done(self, job: HandsJob, result: Outcome | None, error: Exception | None) -> None:
        if error is not None or result is None:
            log.error("Posao ruku za prozor %s nije uspeo", job.window_id, exc_info=error)
            result = Outcome(False, "greska: %s" % (error,))
        job.outcome = result
        if not result.ok and not result.stopped:
            self._save_failure(job, result)

    def _save_failure(self, job: HandsJob, outcome: Outcome) -> None:
        """Poslednja slika i razlog, za pregled posle (logs/hands/bot-*/<id>.png|.json)."""
        view = self.eyes.view
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            info = {"window_id": job.window_id, "why": outcome.why, "steps": outcome.steps}
            if view is not None:
                info["rect"] = [view.rect.x, view.rect.y, view.rect.w, view.rect.h]
                info["lines"] = [{"text": line.text, "box": [round(v) for v in line.box]} for line in view.lines]
                if view.image is not None:
                    screen.save_png(self.out_dir / ("%s.png" % job.window_id), view.image)
            (self.out_dir / ("%s.json" % job.window_id)).write_text(
                json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            log.exception("Slika neuspeha za prozor %s nije sacuvana.", job.window_id)
