"""Lutanje: dok nema posla, kursor ne stoji zamrznut nego se ponasa kao ruka na misu.

Idler.step() uradi najvise jednu sitnicu (drhtanje u mestu ili spor pokret) i
kaze koliko sekundi do sledeceg poziva; zove ga nit ruku (HandsWorker). Lutanje
koristi samo pomeranje: nikad klik, tockic, taster ni kucanje. Cim igrac uzme
mis ili igra izgubi prvi plan, ruke stoje (Hands.ready), a nastavljaju kad mis
10 s miruje.
"""

import math
from collections.abc import Callable

from .input import Hands, HandsStopped
from .screen import Rect

EDGE_MARGIN_PX = 60            # lutanje ostaje ovoliko uvuceno od ivica prozora igre
MOVE_EVERY_SECONDS = (5.0, 15.0)
TREMBLE_EVERY_SECONDS = (1.5, 4.0)
TREMBLE_PX = (1.0, 3.0)        # sitno drhtanje u mestu: najmanje i najvise (px)
SLOWNESS = (1.4, 2.0)          # lutanje je sporije od obicnog pokreta
NEAR_PX = (20, 120)            # "near": ovoliko od trenutnog mesta
NOT_READY_SECONDS = 0.5

# Zone lutanja: (tezina, udeli prozora (x0, x1, y0, y1)). "near" nema zonu - ide
# od trenutnog mesta kursora. Zone su PROCENA gde su sim, potrebe i sat u
# interfejsu igre; tacna mesta se mere u R2.1.
ZONES = {
    "near": (0.40, None),
    "sim": (0.30, (0.40, 0.60, 0.35, 0.60)),
    "needs": (0.15, (0.72, 0.92, 0.80, 0.93)),
    "clock": (0.15, (0.04, 0.18, 0.84, 0.95)),
}


def _inset(area: Rect) -> Rect:
    """Prozor uvucen EDGE_MARGIN_PX sa svake strane (manje ako je prozor sitan)."""
    m = min(EDGE_MARGIN_PX, (area.w - 1) // 2, (area.h - 1) // 2)
    return Rect(area.x + m, area.y + m, area.w - 2 * m, area.h - 2 * m)


def _into(rect: Rect, x: float, y: float) -> tuple[int, int]:
    return (min(max(int(round(x)), rect.x), rect.x + rect.w - 1),
            min(max(int(round(y)), rect.y), rect.y + rect.h - 1))


class Idler:
    def __init__(self, hands: Hands, area: Callable[[], Rect | None]) -> None:
        self.hands = hands
        self.area = area
        self.rng = hands.rng
        self._next_move = self._next_tremble = 0.0
        self._scheduled = False  # rokovi vaze samo dok ruke rade; posle zastoja se ispocetka

    def _schedule(self, now: float, move: bool = True, tremble: bool = True) -> None:
        if move:
            self._next_move = now + self.rng.uniform(*MOVE_EVERY_SECONDS)
        if tremble:
            self._next_tremble = now + self.rng.uniform(*TREMBLE_EVERY_SECONDS)
        self._scheduled = True

    def step(self) -> float:
        """Uradi najvise jednu stvar; vraca sekunde do sledeceg poziva."""
        area = self.area()
        if area is None or self.hands.ready() is not None:
            self._scheduled = False
            return NOT_READY_SECONDS
        backend = self.hands.backend
        cursor = backend.cursor()
        if not area.contains(*cursor):  # kursor je ostao na drugom monitoru: ruke ga ne hvataju
            self._scheduled = False
            return NOT_READY_SECONDS
        now = backend.now()
        if not self._scheduled:
            self._schedule(now)
        # Ruke ne smeju iz uvucenog prozora ni usput (putanja je kriva, drhtanje je sa strane).
        # Ako kursor vec stoji izmedju ivice i uvlake, putanja sme u ceo prozor, pa ulazi glatko.
        inset = _inset(area)
        work = inset if inset.contains(*cursor) else area
        saved, self.hands.bounds = self.hands.bounds, work
        try:
            if now >= self._next_move:
                self.hands.move_to(*self._wander_target(area, inset), slowness=self.rng.uniform(*SLOWNESS), overshoot=False)
                self._schedule(backend.now())
            elif now >= self._next_tremble:
                self.hands.move_to(*self._tremble_target(work), overshoot=False)
                self._schedule(backend.now(), move=False)
        except HandsStopped:
            self._scheduled = False
            return NOT_READY_SECONDS
        finally:
            self.hands.bounds = saved
        return max(0.05, min(self._next_move, self._next_tremble) - backend.now())

    def _tremble_target(self, work: Rect) -> tuple[int, int]:
        """Celobrojni pomeraj od trenutnog mesta, TREMBLE_PX px (kad ostane u prozoru)."""
        cx, cy = self.hands.backend.cursor()
        low, high = TREMBLE_PX
        reach = int(high)
        offsets = [(dx, dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)
                   if low <= math.hypot(dx, dy) <= high]
        dx, dy = self.rng.choice(offsets)
        return _into(work, cx + dx, cy + dy)

    def _wander_target(self, area: Rect, inset: Rect) -> tuple[int, int]:
        names = list(ZONES)
        zone = self.rng.choices(names, weights=[ZONES[n][0] for n in names])[0]
        shares = ZONES[zone][1]
        if shares is None:  # "near"
            cx, cy = self.hands.backend.cursor()
            distance, angle = self.rng.uniform(*NEAR_PX), self.rng.uniform(0, 2 * math.pi)
            return _into(inset, cx + distance * math.cos(angle), cy + distance * math.sin(angle))
        # Zone se racunaju od celog prozora, pa se cilj uvuce (npr. sat tik uz ivicu).
        x0, x1, y0, y1 = shares
        return _into(inset, area.x + area.w * self.rng.uniform(x0, x1), area.y + area.h * self.rng.uniform(y0, y1))
