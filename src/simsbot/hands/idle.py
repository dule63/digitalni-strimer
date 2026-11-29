"""Lutanje: dok nema posla, kursor stoji potpuno mirno, a povremeno napravi jedan miran pokret sa razlogom.

Razlog je Sim, potreba koja opada ili sat; kursor tamo ostane do sledeceg pokreta.
Nema drhtanja ni pomeranja u mestu (izmena 2026-10-22 posle probe u igri).
Idler.step() izmedju pokreta samo ceka i proverava igraca, i kaze koliko sekundi
do sledeceg poziva; zove ga nit ruku (HandsWorker). Lutanje koristi samo
pomeranje: nikad klik, tockic, taster ni kucanje. Cim igrac uzme mis ili igra
izgubi prvi plan, ruke stoje (Hands.ready), a nastavljaju kad mis 10 s miruje.
"""

import logging
import math
from collections.abc import Callable
from types import SimpleNamespace

from . import view
from .input import Hands, HandsStopped
from .screen import Rect

log = logging.getLogger(__name__)

# Kamera prati Sima (proba 2026-10-28: iznosio djubre, a kamera ostala na kuci). Samo strelicama, bez klika:
# promasen klik na portret pao bi na pod i poslao Sima da hoda.
FOLLOW_AFTER_SECONDS = 2.0     # Sim van kadra ovoliko -> kamera ide za njim
# Posle zahteva modu da vrati kameru, novi tek posle ovoliko (polozaj kamere iz moda ume da kasni ili ne prati,
# pa bi se inace trazilo stalno).
FOLLOW_REPEAT_SECONDS = 30.0

EDGE_MARGIN_PX = 60            # lutanje ostaje ovoliko uvuceno od ivica prozora igre
MOVE_EVERY_SECONDS = (20.0, 60.0)
SLOWNESS = (1.4, 2.0)          # lutanje je sporije od obicnog pokreta
MIN_MOVE_PX = 20               # pokret sa razlogom je uvek bar ovoliko dug
WAIT_SLICE_SECONDS = 1.0       # najduze cekanje izmedju dve provere igraca
NOT_READY_SECONDS = 0.5

# Zone lutanja: (tezina, udeli prozora (x0, x1, y0, y1)). Zone su PROCENA gde su
# sim, potrebe i sat u interfejsu igre; tacna mesta se mere u R2.1.
ZONES = {
    "sim": (0.5, (0.40, 0.60, 0.35, 0.60)),
    "needs": (0.3, (0.72, 0.92, 0.80, 0.93)),
    "clock": (0.2, (0.04, 0.18, 0.84, 0.95)),
}


def _inset(area: Rect) -> Rect:
    """Prozor uvucen EDGE_MARGIN_PX sa svake strane (manje ako je prozor sitan)."""
    m = min(EDGE_MARGIN_PX, (area.w - 1) // 2, (area.h - 1) // 2)
    return Rect(area.x + m, area.y + m, area.w - 2 * m, area.h - 2 * m)


def _into(rect: Rect, x: float, y: float) -> tuple[int, int]:
    return (min(max(int(round(x)), rect.x), rect.x + rect.w - 1),
            min(max(int(round(y)), rect.y), rect.y + rect.h - 1))


class SimFollow:
    """Dok ruke nemaju posla: kad je Sim van kadra FOLLOW_AFTER_SECONDS, mod vrati kameru na njega
    (kao klik na portret Sima), najvise jednom na FOLLOW_REPEAT_SECONDS.

    Proba 27.11: strelice su odvele kameru daleko od placa - polozaj kamere iz moda ne prati pritiske,
    pa je bot mislio da se kamera ne mice i pritiskao dalje. Strelice se ovde vise ne koriste (dan D).
    pie (PieHands) daje dogadjaje moda (polozaj kamere i Sima, focus_sim) i naucenu kameru.
    """

    def __init__(self, pie, area: Callable[[], Rect | None]) -> None:
        self.pie = pie
        self.area = area
        self._off_since: float | None = None
        self._asked_at: float | None = None

    def step(self) -> bool:
        """True ako je kamera pomerena (ili pokusano)."""
        events, rect = self.pie.events, self.area()
        if events is None or rect is None or events.window_open() is not None:
            self._off_since = None
            return False
        pos, pose = events.sim_pos(), view.Pose.from_state(events.camera())
        if pos is None or pose is None:
            self._off_since = None
            return False
        memory = self.pie.memory
        spot = view.project(pose, view.lifted(pos, memory.lift("sim")), rect, memory.focal(rect.h), memory.mirror() or 1)
        if spot is not None and view.in_safe(rect, *spot):
            self._off_since = None
            return False
        now = self.pie.now()
        if self._off_since is None:
            self._off_since = now
            return False
        if now - self._off_since < FOLLOW_AFTER_SECONDS:
            return False
        if self._asked_at is not None and now - self._asked_at < FOLLOW_REPEAT_SECONDS:
            return False
        self._off_since, self._asked_at = None, now
        # Dan D: prvo Enter (kao igrac); mod tek kad Enter ne uspe ili je proglasen neispravnim.
        center = getattr(self.pie, "center_on_sim", None)
        if center is not None and (memory.enter_works() or memory.enter_retry()):
            if center(pos):
                log.info("Kamera: Sim je bio van kadra - Enter ga je vratio")
                return True
        log.info("Kamera: Sim je van kadra - mod vraca kameru na njega")
        self.pie.events.focus_sim()
        return True


class Idler:
    def __init__(self, hands: Hands, area: Callable[[], Rect | None], follow: Callable[[], bool] | None = None) -> None:
        self.hands = hands
        self.area = area
        self.follow = follow   # SimFollow.step: kamera prati Sima dok nema posla
        self.rng = hands.rng
        self._next_move = 0.0
        self._scheduled = False  # rok vazi samo dok ruke rade; posle zastoja se ispocetka

    def _schedule(self, now: float) -> None:
        self._next_move = now + self.rng.uniform(*MOVE_EVERY_SECONDS)
        self._scheduled = True

    def step(self) -> float:
        """Izmedju pokreta samo ceka; vraca sekunde do sledeceg poziva."""
        area = self.area()
        if area is None or self.hands.ready() is not None:
            self._scheduled = False
            return NOT_READY_SECONDS
        backend = self.hands.backend
        cursor = backend.cursor()
        if not area.contains(*cursor):  # kursor je ostao na drugom monitoru: ruke ga ne hvataju
            self._scheduled = False
            return NOT_READY_SECONDS
        if self.follow is not None:
            try:
                if self.follow():
                    self.hands.release()      # posle strelica se kursor poredi odavde
                    return NOT_READY_SECONDS
            except HandsStopped:
                self._scheduled = False
                return NOT_READY_SECONDS
        now = backend.now()
        if not self._scheduled:
            self._schedule(now)
        if now < self._next_move:
            try:
                self.hands.keep_watch()     # posle posla ruke ne pamte kursor: odavde se poredi
                self.hands._check_cursor()  # igrac je pomerio mis dok smo cekali: pauza pocinje odmah
            except HandsStopped:
                self._scheduled = False
                return NOT_READY_SECONDS
            return max(0.05, min(WAIT_SLICE_SECONDS, self._next_move - now))
        # Ruke ne smeju iz uvucenog prozora ni usput (putanja je kriva).
        # Ako kursor vec stoji izmedju ivice i uvlake, putanja sme u ceo prozor, pa ulazi glatko.
        inset = _inset(area)
        saved, self.hands.bounds = self.hands.bounds, inset if inset.contains(*cursor) else area
        try:
            self.hands.move_to(*self._wander_target(area, inset, cursor), slowness=self.rng.uniform(*SLOWNESS),
                               overshoot=False, precise=False)
            self._schedule(backend.now())
        except HandsStopped:
            self._scheduled = False
            return NOT_READY_SECONDS
        finally:
            self.hands.bounds = saved
        return max(0.05, min(WAIT_SLICE_SECONDS, self._next_move - backend.now()))

    def _wander_target(self, area: Rect, inset: Rect, cursor: tuple[int, int]) -> tuple[int, int]:
        """Mesto u nekoj zoni, bar MIN_MOVE_PX od kursora (nekoliko pokusaja, pa sta ispadne)."""
        names = list(ZONES)
        for _ in range(10):
            zone = self.rng.choices(names, weights=[ZONES[n][0] for n in names])[0]
            x0, x1, y0, y1 = ZONES[zone][1]
            # Zone se racunaju od celog prozora, pa se cilj uvuce (npr. sat tik uz ivicu).
            target = _into(inset, area.x + area.w * self.rng.uniform(x0, x1), area.y + area.h * self.rng.uniform(y0, y1))
            if math.hypot(target[0] - cursor[0], target[1] - cursor[1]) >= MIN_MOVE_PX:
                break
        return target
