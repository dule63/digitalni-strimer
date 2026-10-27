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

import numpy as np

from .screen import Rect

Vec = tuple[float, float, float]

UP: Vec = (0.0, 1.0, 0.0)
# Udeo visine prozora (~35 stepeni vidnog polja) dok se ne nauci. Izmereno na slikama promasaja iz probe
# 2026-10-26 (poznat polozaj kamere i 5 predmeta): 1.6; ranija procena 1.07 je bila 0.67x prava i promasivala.
DEFAULT_FOCAL = 1.6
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


# Mapa pod -> ekran iz hovera, kad polozaja kamere nema (R2.2c, ispravka): piksel ~ A * (x, z) + b.
FIT_MIN_METERS = 0.2          # dva hovera bliza od ovoga (po podu) ne govore nista o mapi
FIT_MIN_PX = 10               # isto, u pikselima
FIT_MIN_SPREAD = 0.05         # m^2: tri+ tacke skoro na pravoj - mapa se racuna samo iz poslednje dve
FIT_LAST = 6                  # najvise ovoliko poslednjih hovera ulazi u mapu


def ground_map(pairs, mirror: int = 1) -> tuple[np.ndarray, np.ndarray] | None:
    """(A, b) tako da je piksel ~ A @ (x, z) + b, iz parova (piksel, tacka igre) sa hovera; None kad se ne moze.

    Tri ili vise tacaka: najmanji kvadrati (pokriva i skracenje dubine). Dve: okret i razmera, a da li je
    slika u ogledalu kaze `mirror` (+1: (x, z) -> ekran cuva smer obrtanja, kao bez ogledala).
    """
    rows = [((float(p[0]), float(p[1])), (float(w[0]), float(w[2]))) for p, w in pairs][-FIT_LAST:]
    if len(rows) >= 3:
        ground = np.array([g for _, g in rows])
        spread = np.linalg.det(np.cov(ground.T, bias=True))
        if spread >= FIT_MIN_SPREAD:
            design = np.column_stack([ground, np.ones(len(rows))])
            solution, *_ = np.linalg.lstsq(design, np.array([p for p, _ in rows]), rcond=None)
            return solution[:2].T, solution[2]
    if len(rows) < 2:
        return None
    (p0, g0), (p1, g1) = rows[-2], rows[-1]
    gx, gz = g1[0] - g0[0], g1[1] - g0[1]
    px, py = p1[0] - p0[0], p1[1] - p0[1]
    norm = gx * gx + gz * gz
    if math.sqrt(norm) < FIT_MIN_METERS or math.hypot(px, py) < FIT_MIN_PX:
        return None
    if mirror >= 0:       # [[a, -b], [b, a]]
        a, b = (gx * px + gz * py) / norm, (gx * py - gz * px) / norm
        matrix = np.array([[a, -b], [b, a]])
    else:                 # [[a, b], [b, -a]]
        a, b = (gx * px - gz * py) / norm, (gz * px + gx * py) / norm
        matrix = np.array([[a, b], [b, -a]])
    return matrix, np.array(p1) - matrix @ np.array(g1)


def height_px(matrix: np.ndarray, meters: float) -> float:
    """Koliko piksela nagore je `meters` visine, iz mape pod -> ekran (ground_map).

    Pod se po dubini skracuje (sin nagiba kamere), a visina (cos nagiba): bocna razmera s1 i dubinska s2
    daju visinu kao sqrt(s1^2 - s2^2). Iz samo dve tacke mapa nema skracenja, pa je to 0.
    """
    s1, s2 = np.linalg.svd(np.asarray(matrix, dtype=float), compute_uv=False)
    return float(meters) * math.sqrt(max(s1 * s1 - s2 * s2, 0.0))


PATH_TOLERANCE_PX = 6         # putanja kursora sme ovoliko da promasi pravac tacke (zaokruzivanje, mala greska poze)
SURE_SPREAD = 1.1             # zizne tacaka jednog pokreta se slazu (max/min) - to ogledalo je pravo
WRONG_SPREAD = 1.25           # ...a ovoliko se ne slazu za drugo ogledalo


def _ray_hits(center, direction, path, tolerance) -> list[tuple[int, float]]:
    """Mesta (indeks tacke putanje, t) gde putanja sece zrak center + t * direction (t >= MIN_SIDE_PX, direction jedinicni).

    Presek duzi je tacan; tacka putanje bliza zraku od `tolerance` vazi kad putanja samo okrzne zrak. Od niza
    susednih takvih tacaka ostaje ona najbliza zraku (putanja pod malim uglom je dugo blizu zraka).
    """
    ux, uy = direction
    rows = []                          # (indeks, t, udaljenost od zraka)
    for index in range(len(path)):
        qx, qy = path[index][0] - center[0], path[index][1] - center[1]
        along, side = qx * ux + qy * uy, ux * qy - uy * qx
        if index:
            px, py = path[index - 1][0] - center[0], path[index - 1][1] - center[1]
            before = ux * py - uy * px
            if before * side < 0:          # duz izmedju dve tacke prelazi preko pravca
                share = before / (before - side)
                cross = (px + share * (qx - px)) * ux + (py + share * (qy - py)) * uy
                if cross >= MIN_SIDE_PX:       # blize sredini svaki zrak prolazi kroz putanju - ne govori nista
                    rows.append((index, cross, 0.0))
                    continue
        if along >= MIN_SIDE_PX and abs(side) <= tolerance:
            rows.append((index, along, abs(side)))
    runs: list[list] = []              # [poslednji indeks niza, najbliza tacka (indeks, t, udaljenost)]
    for row in rows:
        if runs and row[0] == runs[-1][0] + 1:
            runs[-1][0] = row[0]
            if row[2] < runs[-1][1][2]:
                runs[-1][1] = row
        else:
            runs.append([row[0], row])
    return [(best[0], best[1]) for _, best in runs]


def _locate_all(pose: Pose, points, path, rect: Rect, side: int, tolerance: float) -> list:
    """Za ogledalo `side`: za svaku tacku (piksel, zizna ili None, indeks na putanji) ili None.

    Tacke idu redom kako ih je igra javila, pa se traze od poslednje: poslednja je poslednji presek
    putanje sa njenim zrakom, svaka ranija - poslednji presek pre sledece.
    """
    cx, cy = _center(rect)
    low, high = FOCAL_LIMITS
    found = [None] * len(points)
    limit = len(path)
    for number in range(len(points) - 1, -1, -1):
        space = _camera_space(pose, tuple(float(v) for v in points[number]))
        if space is None or space[2] < MIN_DEPTH:
            continue
        dx, dy = side * space[0] / space[2], -space[1] / space[2]
        length = math.hypot(dx, dy)
        if length < MIN_SIDE:          # tacka je na sredini ekrana: kursor je bio tu (zizna se ne vidi)
            near = [i for i in range(limit) if math.hypot(path[i][0] - cx, path[i][1] - cy) <= tolerance + MIN_SIDE_PX]
            if near:
                found[number] = ((int(round(cx)), int(round(cy))), None, near[-1])
                limit = near[-1] + 1
            continue
        hits = [(i, t) for i, t in _ray_hits((cx, cy), (dx / length, dy / length), path[:limit], tolerance)
                if low * rect.h <= t / length <= high * rect.h]
        if hits:
            index, along = hits[-1]
            found[number] = ((int(round(cx + dx / length * along)), int(round(cy + dy / length * along))),
                             along / length, index)
            limit = index + 1
    return found


def locate_on_path(pose: Pose, points, path, rect: Rect, mirror: int | None = None,
                   tolerance: float = PATH_TOLERANCE_PX):
    """Gde je kursor bio kad je igra javila tacke `points` (hoveri jednog pokreta, redom) pod njim.

    Igra javi hover kad kursor predje na drugu stvar (ne kad stane), pa piksel tog trenutka nije kraj
    pokreta. Za svaku ziznu tacka pada na zrak iz sredine ekrana (pravac X/Z, -Y/Z), pa je njen piksel
    mesto gde putanja kursora (`path`, redom) sece taj zrak - odatle i zizna. Pravo ogledalo je ono za
    koje se nadje vise tacaka i cije se zizne slazu; "sigurno" kad drugo ocigledno ne odgovara.

    Vraca (nadjeno po tackama: (piksel, zizna ili None) ili None, ogledalo, sigurno) ili None.
    """
    if not points or not path:
        return None
    scored = []
    for side in (1, -1):
        found = _locate_all(pose, points, path, rect, side, tolerance)
        focals = [row[1] for row in found if row is not None and row[1] is not None]
        spread = max(focals) / min(focals) if focals else float("inf")
        count = sum(row is not None for row in found)
        scored.append(((count, -spread, side == (mirror or 1)), side, found, spread, count))
    scored.sort(reverse=True)
    (_, side, found, spread, count), (_, _, other, other_spread, other_count) = scored
    if count == 0:
        return None
    cx = _center(rect)[0]
    sideways = any(row is not None and abs(row[0][0] - cx) >= MIN_SIDE_PX for row in found)
    sure = sideways and found != other and (other_count < count or (spread <= SURE_SPREAD and other_spread >= WRONG_SPREAD))
    return [None if row is None else (row[0], row[1] if sure or not sideways else None) for row in found], side, sure
