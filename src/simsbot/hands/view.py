"""Gde je predmet na ekranu: racun iz polozaja kamere i tacke u koju gleda (R2.2b).

Igra drzi polozaj kamere i tacku u koju kamera gleda (mod ih salje dok ruke rade); ugla
vidnog polja nema, pa se zizna daljina (f, u pikselima) uci iz pogodaka. Pretpostavke:
tacka gledanja je sredina ekrana, gore je osa y igre, kamera nije nagnuta u stranu. Da li
je x osa igre na ekranu okrenuta kao u ogledalu (mirror -1) takodje se uci.

    ekran x = sredina + mirror * f * X / Z,  ekran y = sredina - f * Y / Z
    (X desno, Y gore, Z napred - u prostoru kamere)
"""

import math
from dataclasses import dataclass

from .screen import Rect

Vec = tuple[float, float, float]

UP: Vec = (0.0, 1.0, 0.0)
DEFAULT_FOCAL = 1.07          # udeo visine prozora (~50 stepeni vidnog polja) - procena dok se ne nauci
FOCAL_LIMITS = (0.3, 3.0)     # zizna daljina u udelima visine prozora; van toga je pogresan pogodak
MIN_DEPTH = 0.5               # metara ispred kamere; blize ili iza - nema je na ekranu
MIN_SIDE = 0.05               # |X/Z| ispod ovoga se zizna i ogledalo ne uce (premalo vodoravnog pomaka)
MIN_SIDE_PX = 30              # isto, u pikselima pogotka
LIFT_LIMITS = (-0.5, 3.0)     # visina klika iznad poda predmeta, u metrima
EDGE_PX = 80                  # kamera krece vec kad je kursor 30 px od ivice
# Delovi ekrana pod interfejsom igre (udeli sirine i visine prozora: x0, x1, y0, y1) - procena.
UI_ZONES = (
    (0.00, 0.25, 0.72, 1.00),   # portret Sima dole levo
    (0.40, 0.60, 0.90, 1.00),   # kontrole vremena dole u sredini
    (0.72, 1.00, 0.60, 1.00),   # panel dole desno (potrebe, ciljevi)
    (0.65, 1.00, 0.00, 0.07),   # dugmad gore desno
    (0.00, 0.22, 0.05, 0.30),   # panel gore levo
)


def _sub(a: Vec, b: Vec) -> Vec:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _norm(a: Vec) -> Vec | None:
    length = math.sqrt(_dot(a, a))
    return None if length < 1e-9 else (a[0] / length, a[1] / length, a[2] / length)


@dataclass(frozen=True)
class Pose:
    """Polozaj kamere i tacka u koju gleda (metri, koordinate igre)."""
    camera: Vec
    target: Vec

    @classmethod
    def from_state(cls, data) -> "Pose | None":
        """{"camera": [x, y, z], "target": [x, y, z]} iz stanja moda, ili None kad nije upotrebljivo."""
        try:
            camera = tuple(float(v) for v in data["camera"])
            target = tuple(float(v) for v in data["target"])
        except (TypeError, KeyError, ValueError):
            return None
        if len(camera) != 3 or len(target) != 3:
            return None
        pose = cls(camera, target)
        return pose if pose.basis() is not None else None

    def basis(self) -> tuple[Vec, Vec, Vec] | None:
        """(napred, desno, gore) kamere; None ako kamera gleda pravo nagore/nadole ili u samu sebe."""
        forward = _norm(_sub(self.target, self.camera))
        if forward is None:
            return None
        right = _norm(_cross(forward, UP))
        if right is None:
            return None
        return forward, right, _cross(right, forward)


def _camera_space(pose: Pose, point: Vec) -> tuple[float, float, float] | None:
    axes = pose.basis()
    if axes is None:
        return None
    forward, right, up = axes
    d = _sub(point, pose.camera)
    return _dot(d, right), _dot(d, up), _dot(d, forward)


def _center(rect: Rect) -> tuple[float, float]:
    return rect.x + rect.w / 2.0, rect.y + rect.h / 2.0


def project(pose: Pose, point, rect: Rect, focal_px: float, mirror: int = 1) -> tuple[int, int] | None:
    """Tacka igre -> piksel ekrana (u prozoru `rect`), ili None kad je iza kamere."""
    space = _camera_space(pose, tuple(point))
    if space is None:
        return None
    x, y, z = space
    if z < MIN_DEPTH:
        return None
    cx, cy = _center(rect)
    return int(round(cx + mirror * focal_px * x / z)), int(round(cy - focal_px * y / z))


def lifted(pos, lift: float) -> Vec:
    """Tacka `lift` metara iznad poda predmeta (klik ide na telo predmeta, ne na pod)."""
    return float(pos[0]), float(pos[1]) + float(lift), float(pos[2])


def in_safe(rect: Rect, x: float, y: float) -> bool:
    """Tacka je u delu ekrana gde klik pogadja svet: dalje od ivica i van panela igre."""
    if not (rect.x + EDGE_PX <= x < rect.x + rect.w - EDGE_PX and rect.y + EDGE_PX <= y < rect.y + rect.h - EDGE_PX):
        return False
    fx, fy = (x - rect.x) / rect.w, (y - rect.y) / rect.h
    return not any(x0 <= fx < x1 and y0 <= fy < y1 for x0, x1, y0, y1 in UI_ZONES)


def in_comfort(rect: Rect, x: float, y: float, share: float = 0.6) -> bool:
    """Tacka je u sigurnom delu i u sredisnjem delu ekrana (share sirine i visine): tu kamera dovodi metu."""
    cx, cy = _center(rect)
    return in_safe(rect, x, y) and abs(x - cx) <= share * rect.w / 2 and abs(y - cy) <= share * rect.h / 2


def mirror_from_hit(pose: Pose, point, hit: tuple[float, float], rect: Rect) -> int | None:
    """+1 ili -1: na koju stranu sredine je pogodak pao u odnosu na stranu tacke u kameri (None: premalo pomaka)."""
    space = _camera_space(pose, tuple(point))
    if space is None or space[2] < MIN_DEPTH:
        return None
    x, _, z = space
    side = hit[0] - _center(rect)[0]
    if abs(x / z) < MIN_SIDE or abs(side) < MIN_SIDE_PX:
        return None
    return 1 if (side > 0) == (x > 0) else -1


def focal_from_hit(pose: Pose, point, hit: tuple[float, float], rect: Rect, mirror: int) -> float | None:
    """Zizna daljina (px) iz vodoravnog odstupanja pogotka; None kad je premalo pomaka ili je besmislena."""
    space = _camera_space(pose, tuple(point))
    if space is None or space[2] < MIN_DEPTH:
        return None
    x, _, z = space
    if abs(x / z) < MIN_SIDE or abs(hit[0] - _center(rect)[0]) < MIN_SIDE_PX:
        return None
    focal = mirror * (hit[0] - _center(rect)[0]) * z / x
    low, high = FOCAL_LIMITS
    return focal if low * rect.h <= focal <= high * rect.h else None


def lift_from_hit(pose: Pose, pos, hit: tuple[float, float], rect: Rect, focal_px: float) -> float | None:
    """Koliko metara iznad poda predmeta je pogodak (iz uspravnog polozaja); None kad je besmisleno."""
    axes = pose.basis()
    space = _camera_space(pose, tuple(float(v) for v in pos))
    if axes is None or space is None:
        return None
    forward, _, up = axes
    _, y0, z0 = space
    k = (_center(rect)[1] - hit[1]) / focal_px          # Y / Z koje pogodak trazi
    denominator = k * forward[1] - up[1]
    if abs(denominator) < 1e-9:
        return None
    lift = (y0 - k * z0) / denominator
    low, high = LIFT_LIMITS
    return lift if low <= lift <= high else None


def unproject_to_height(pose: Pose, pixel: tuple[float, float], rect: Rect, focal_px: float, mirror: int,
                        height: float) -> Vec | None:
    """Tacka igre na visini `height` koju kamera vidi u pikselu (obrnuto od project); None ako zrak ne sece tu visinu."""
    axes = pose.basis()
    if axes is None:
        return None
    forward, right, up = axes
    cx, cy = _center(rect)
    a, b = mirror * (pixel[0] - cx) / focal_px, (cy - pixel[1]) / focal_px
    ray = tuple(forward[i] + a * right[i] + b * up[i] for i in range(3))
    if abs(ray[1]) < 1e-9:
        return None
    t = (height - pose.camera[1]) / ray[1]
    if t <= 0:
        return None
    return tuple(pose.camera[i] + t * ray[i] for i in range(3))


def ground_offset(pose: Pose, point, mirror: int = 1) -> tuple[float, float]:
    """(napred, desno na ekranu) u metrima po podu: koliko kamera treba da se pomeri da meta dodje u sredinu."""
    axes = pose.basis()
    if axes is None:
        return 0.0, 0.0
    forward, right, _ = axes
    ground_forward = _norm((forward[0], 0.0, forward[2])) or (0.0, 0.0, 1.0)
    ground_right = _norm((right[0], 0.0, right[2])) or (1.0, 0.0, 0.0)
    d = _sub(tuple(float(v) for v in point), pose.target)
    d = (d[0], 0.0, d[2])
    return _dot(d, ground_forward), mirror * _dot(d, ground_right)
