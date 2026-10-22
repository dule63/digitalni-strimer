"""Posao ruku za jedan prozor igre: sta je prozor, dokle se ceka i sta su ruke uradile.

Bot (simsbot/window_lead.py) pravi posao cim se prozor otvori, a ruke ga resavaju
u svojoj niti. Dve strane se dogovaraju preko ovog objekta: bot popuni `task` i
postavi `go` kad je LUMI-ina odluka potvrdjena (mod je zna), a ruke upisu `outcome`.
"""

import threading
from dataclasses import dataclass, field
from typing import Callable

from .windows import Outcome, Task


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
