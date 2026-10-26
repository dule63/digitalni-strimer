"""Klik na predmet i put kroz kruzni meni rukama (faza R, R2.2).

Cetiri dela: pamcenje naucenog (ClickMemory, cache/hands_world.json), cekanje da se
slika smiri posle pomeranja kamere (wait_still), trazenje natpisa na ekranu uz
pomoc tacnog spiska iz moda (find_label) i PieHands - nisanjenje, otvaranje menija,
put do LUMI-ine stavke i zatvaranje menija.

Ruke samo klikcu; sta je igra primila zna mod. Mod odbija svaki izbor koji nije
LUMI-in, pa je i pogadjanje mesta natpisa bezbedno. Jedini taster je Esc, i to samo
dok je meni na ekranu.
"""

import json
import logging
import math
import os
import shutil
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import screen, view, windows
from .world_probe import (FRAME_EVERY_SECONDS, GAME_MENU_WORDS, HOVER_EDGE_PX, MOVE_MIN_DIFF, frame_diff,
                          menu_labels, submenu_labels)
from ..strings import loc_text

log = logging.getLogger(__name__)

ATTEMPTS = 2
SETTLE_MAX_SECONDS = 2.5
SETTLE_STILL_FRAMES = 3
SETTLE_MIN_SECONDS = 0.3
SETTLE_RELATIVE = 0.25            # smireno = ispod ovoliko najvece razlike do tada
# Plan je trazio 0.35 s, ali mod salje dogadjaje na 0.5 s (stanje u rezimu probe) pa hover
# stize i do 0.5 s kasno; R2.1 je zato merio sa 0.8 s.
HOVER_WAIT_SECONDS = 0.8
HOVER_POINTS = 4
MENU_WAIT_SECONDS = 1.5
MENU_SETTLE_SECONDS = 0.45
SUBMENU_SETTLE_SECONDS = 0.45
SELECT_WAIT_SECONDS = 1.5
QUEUED_WAIT_SECONDS = 2.0
GLANCE_SECONDS = (0.7, 1.2)
GLANCE_DX = (30, 90)              # pogled: kursor stane ovoliko desno od natpisa
GLANCE_DY = 6
LOOSE_MATCH = 0.55
MORE_PAGES = 2
DEFAULT_DY = (0.0, -0.05, -0.10, 0.05, -0.15, -0.20)   # udeo visine prozora; minus = nagore
PIE_RADIUS = 0.35                 # udeo visine: isecak oko tacke klika
EMPTY_DY = 0.30                   # zatvaranje klikom u prazno: ispod sredine
CLOSE_LOOK_SECONDS = 0.4
MORE_CATEGORY = "MORE_CATEGORY"
MORE_TEXT = "More Choices"
LABEL_SAMPLES = 5
GUESS_MIN_SAMPLES = 2
HOVER_NONE_JOBS = 3               # toliko posla zaredom bez hovera = igra ne javlja hover
MEMORY_VERSION = 1
NEAR_FACTOR = 1.2                 # natpisi menija se traze najvise PIE_RADIUS * ovo od tacke klika
HOVER_MIN_REMAINING = 4.0         # manje od ovoliko sekundi do roka: bez trazenja hoverom
# Kamera i ekran (R2.2b): koliko iznad poda predmeta ide klik dok se ne nauci (metri), koliko uzoraka se pamti.
DEFAULT_LIFT = 0.6
SIM_LIFT = 1.0
VIEW_SAMPLES = 9
PAN_SPEED_LIMITS = (0.2, 100.0)   # m/s; van toga je pogresno merenje
PAN_DEAD_LIMIT = 2                # toliko pritisaka zaredom bez pomeranja kamere = strelice ne rade
PAN_RETRY_AFTER = 10              # strelice koje "ne rade" se ipak probaju jednom posle ovoliko preskocenih poslova
# Trazenje predmeta na ekranu (R2.2c): tacke oko izracunatog mesta - blize i dalje od sredine ekrana
# (pogresna zizna) i malo nagore (pogresna visina klika).
VIEW_RADIAL = (0.88, 1.12)
VIEW_UP_PX = 35
PAN_PULSES = 4                    # najvise pritisaka strelica po pokusaju
PAN_FIRST_SECONDS = 0.25          # prvi pritisak dok se brzina kamere ne zna (meri se)
PAN_SECONDS = (0.12, 0.9)         # najkraci i najduzi pritisak
PAN_SETTLE_SECONDS = 0.35         # posle pritiska: kamera stane, igra javi nov polozaj
PAN_MIN_MOVE = 0.05               # metara; manje = kamera se nije pomerila
PAN_KEYS = {("forward", 1): "up", ("forward", -1): "down", ("right", 1): "right", ("right", -1): "left"}


# ---------------------------------------------------------------- pamcenje
def _dy_key(dy: float) -> str:
    return str(round(float(dy), 2) + 0.0)     # + 0.0: -0.0 postaje 0.0


class ClickMemory:
    """Naucene mere (pomaci tacke klika po vrsti predmeta, hover, Esc, raspored natpisa), trajno u jednom fajlu."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._data = self._load()

    @staticmethod
    def _empty() -> dict:
        return {"version": MEMORY_VERSION, "offsets": {}, "hover": {"seen": 0, "jobs_without": 0},
                "esc_opens_menu": False, "settle": {"count": 0, "max": 0.0}, "layout": {},
                "view": ClickMemory._empty_view()}

    @staticmethod
    def _empty_view() -> dict:
        return {"focal": [], "mirror": {"1": 0, "-1": 0}, "lift": {},
                "pan": {"speed": [], "sign": {"forward": 1, "right": 1}, "dead": 0, "skips": 0}}

    @staticmethod
    def _parse_view(raw: dict) -> dict:
        """Odeljak 'view' (R2.2b); staro pamcenje ga nema."""
        pan = raw["pan"]
        return {"focal": [float(v) for v in raw["focal"]][-VIEW_SAMPLES:],
                "mirror": {"1": int(raw["mirror"]["1"]), "-1": int(raw["mirror"]["-1"])},
                "lift": {str(kind): [float(v) for v in values][-VIEW_SAMPLES:] for kind, values in raw["lift"].items()},
                "pan": {"speed": [float(v) for v in pan["speed"]][-VIEW_SAMPLES:],
                        "sign": {axis: (-1 if int(pan["sign"][axis]) < 0 else 1) for axis in ("forward", "right")},
                        "dead": int(pan["dead"]), "skips": int(pan.get("skips", 0))}}

    def _load(self) -> dict:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            log.info("Pamcenje ruku (%s) jos ne postoji - pocinje prazno.", self.path.name)
            return self._empty()
        except OSError as exc:
            log.warning("Pamcenje ruku (%s) se ne cita (%s) - pocinje prazno.", self.path.name, exc)
            return self._empty()
        try:
            raw = json.loads(text)
            if not isinstance(raw, dict) or raw.get("version") != MEMORY_VERSION:
                raise ValueError("verzija")
            data = self._empty()
            data["offsets"] = {str(kind): {_dy_key(float(key)): [int(pair[0]), int(pair[1])] for key, pair in rows.items()}
                               for kind, rows in raw["offsets"].items()}
            data["hover"] = {"seen": int(raw["hover"]["seen"]), "jobs_without": int(raw["hover"]["jobs_without"])}
            data["esc_opens_menu"] = bool(raw["esc_opens_menu"])
            data["settle"] = {"count": int(raw["settle"]["count"]), "max": float(raw["settle"]["max"])}
            data["layout"] = {str(count): {str(index): [[float(a), float(r)] for a, r in samples][-LABEL_SAMPLES:]
                                           for index, samples in places.items()}
                              for count, places in raw["layout"].items()}
            if "view" in raw:
                try:
                    data["view"] = self._parse_view(raw["view"])
                except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
                    log.warning("Pamcenje kamere u %s je pokvareno (%r) - kamera se uci ispocetka.", self.path.name, exc)
            return data
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
            log.warning("Pamcenje ruku (%s) je pokvareno (%r) - pocinje prazno.", self.path.name, exc)
            self._keep_bad()
            return self._empty()

    def _keep_bad(self) -> None:
        """Pokvaren fajl se cuva kao .bad pre nego sto ga prvi upis prepise."""
        try:
            shutil.copyfile(self.path, self.path.with_name(self.path.name + ".bad"))
        except OSError:
            log.exception("Kopija pokvarenog pamcenja (.bad) nije sacuvana.")

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_name(self.path.name + ".tmp")
            temp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            log.exception("Pamcenje ruku nije upisano (%s).", self.path)

    # ---- pomaci tacke klika
    def _counts(self, kinds) -> dict[float, list[int]]:
        total: dict[float, list[int]] = {}
        for rows in kinds:
            for key, (hit, miss) in rows.items():
                pair = total.setdefault(float(key), [0, 0])
                pair[0] += hit
                pair[1] += miss
        return total

    @staticmethod
    def _ranked(counts: dict[float, list[int]]) -> list[float]:
        """Pomaci sa bar jednim uspehom: po udelu uspeha pa po |dy|."""
        good = [(dy, hit, miss) for dy, (hit, miss) in counts.items() if hit > 0]
        return [dy for dy, hit, miss in sorted(good, key=lambda row: (-row[1] / (row[1] + row[2]), abs(row[0])))]

    def candidates(self, obj_type: str) -> list[float]:
        """Pomaci za pokusaje: ovog tipa, pa zbirno svih tipova, pa podrazumevani."""
        offsets = self._data["offsets"]
        result: list[float] = []
        for dy in (self._ranked(self._counts([offsets.get(obj_type, {})]))
                   + self._ranked(self._counts(offsets.values())) + list(DEFAULT_DY)):
            if all(abs(dy - seen) > 1e-9 for seen in result):
                result.append(dy)
        return result

    def _bump(self, obj_type: str, dy: float, column: int) -> None:
        row = self._data["offsets"].setdefault(str(obj_type), {}).setdefault(_dy_key(dy), [0, 0])
        row[column] += 1
        self._save()

    def ok(self, obj_type: str, dy: float) -> None:
        self._bump(obj_type, dy, 0)

    def miss(self, obj_type: str, dy: float) -> None:
        self._bump(obj_type, dy, 1)

    # ---- hover
    def hover_seen(self, seen: bool) -> None:
        """Jedan posao (nisanjenje): da li je igra javila bar jedan hover."""
        hover = self._data["hover"]
        if seen:
            hover["seen"] += 1
            hover["jobs_without"] = 0
        else:
            hover["jobs_without"] += 1
        self._save()

    def hover_works(self) -> bool | None:
        hover = self._data["hover"]
        if hover["seen"] > 0:
            return True
        if hover["jobs_without"] >= HOVER_NONE_JOBS:
            return False
        return None

    # ---- Esc
    @property
    def esc_opens_menu(self) -> bool:
        return bool(self._data["esc_opens_menu"])

    def set_esc_opens_menu(self, value: bool) -> None:
        self._data["esc_opens_menu"] = bool(value)
        self._save()

    # ---- smirivanje slike
    def settled(self, seconds: float) -> None:
        settle = self._data["settle"]
        settle["count"] += 1
        settle["max"] = round(max(settle["max"], float(seconds)), 2)
        self._save()

    # ---- kamera i ekran (R2.2b): zizna daljina, ogledalo, visina klika, strelice
    def focal(self, rect_h: float) -> float:
        """Zizna daljina u pikselima za prozor visine rect_h (naucena kao udeo visine)."""
        samples = self._data["view"]["focal"]
        return (statistics.median(samples) if samples else view.DEFAULT_FOCAL) * rect_h

    def add_focal(self, focal_px: float, rect_h: float) -> None:
        fraction = float(focal_px) / rect_h
        low, high = view.FOCAL_LIMITS
        if not low <= fraction <= high:
            return
        samples = self._data["view"]["focal"]
        samples.append(round(fraction, 4))
        del samples[:-VIEW_SAMPLES]
        self._save()

    def mirror(self) -> int | None:
        """+1 / -1 po vecini pogodaka; None dok se ne zna (racun tada koristi +1)."""
        votes = self._data["view"]["mirror"]
        if votes["1"] == votes["-1"]:
            return None
        return 1 if votes["1"] > votes["-1"] else -1

    def note_mirror(self, mirror: int | None) -> None:
        if mirror in (1, -1):
            self._data["view"]["mirror"][str(mirror)] += 1
            self._save()

    def lift(self, obj_type: str) -> float:
        samples = self._data["view"]["lift"].get(str(obj_type))
        if samples:
            return round(statistics.median(samples), 3)
        return SIM_LIFT if obj_type == "sim" else DEFAULT_LIFT

    def add_lift(self, obj_type: str, meters: float | None) -> None:
        if meters is None:
            return
        samples = self._data["view"]["lift"].setdefault(str(obj_type), [])
        samples.append(round(float(meters), 3))
        del samples[:-VIEW_SAMPLES]
        self._save()

    def pan_speed(self) -> float | None:
        samples = self._data["view"]["pan"]["speed"]
        return round(statistics.median(samples), 3) if samples else None

    def add_pan_speed(self, meters_per_second: float) -> None:
        low, high = PAN_SPEED_LIMITS
        if not low <= meters_per_second <= high:
            return
        samples = self._data["view"]["pan"]["speed"]
        samples.append(round(float(meters_per_second), 3))
        del samples[:-VIEW_SAMPLES]
        self._save()

    def pan_sign(self, axis: str) -> int:
        """+1: strelica nagore/desno pomera kameru napred/desno; -1: obrnuto."""
        return self._data["view"]["pan"]["sign"][axis]

    def flip_pan_sign(self, axis: str) -> None:
        sign = self._data["view"]["pan"]["sign"]
        sign[axis] = -sign[axis]
        self._save()

    def pan_moved(self, moved: bool) -> None:
        pan = self._data["view"]["pan"]
        pan["dead"] = 0 if moved else pan["dead"] + 1
        self._save()

    def pan_works(self) -> bool:
        return self._data["view"]["pan"]["dead"] < PAN_DEAD_LIMIT

    def pan_retry(self) -> bool:
        """Strelice su proglasene neispravnim: True jednom na PAN_RETRY_AFTER poziva (prolazna greska ne gasi ih zauvek)."""
        pan = self._data["view"]["pan"]
        pan["skips"] += 1
        retry = pan["skips"] >= PAN_RETRY_AFTER
        if retry:
            pan["skips"] = 0
        self._save()
        return retry

    # ---- raspored natpisa u meniju (ugao u stepenima, poluprecnik kao udeo visine prozora)
    def remember_label(self, count: int, index: int, angle: float, radius: float) -> None:
        samples = self._data["layout"].setdefault(str(count), {}).setdefault(str(index), [])
        samples.append([round(float(angle), 1), round(float(radius), 3)])
        del samples[:-LABEL_SAMPLES]
        self._save()

    def guess(self, count: int, index: int) -> tuple[float, float] | None:
        samples = self._data["layout"].get(str(count), {}).get(str(index), [])
        if len(samples) < GUESS_MIN_SAMPLES:
            return None
        ref = samples[0][0]
        # Ugao se poredi oko prvog uzorka, da -179 i 179 ne budu daleko.
        deltas = [(angle - ref + 180.0) % 360.0 - 180.0 for angle, _ in samples]
        angle = (ref + statistics.median(deltas) + 180.0) % 360.0 - 180.0
        return angle, statistics.median(radius for _, radius in samples)


# ---------------------------------------------------------------- smirena slika
def wait_still(grab, region, sleep, now) -> float:
    """Ceka da se slika smiri (kamera stala). Vraca koliko je trajalo.

    Igra tece i Simovi se mrdaju, pa prag nije nula nego deo najvece razlike do tada.
    """
    previous = grab(region)
    began = now()
    peak, still = 0.0, 0
    while True:
        sleep(FRAME_EVERY_SECONDS)
        frame = grab(region)
        elapsed = now() - began
        diff = frame_diff(previous, frame)
        previous = frame
        peak = max(peak, diff)
        still = still + 1 if diff < max(MOVE_MIN_DIFF, SETTLE_RELATIVE * peak) else 0
        if elapsed >= SETTLE_MAX_SECONDS:
            return elapsed
        if still >= SETTLE_STILL_FRAMES and elapsed >= SETTLE_MIN_SECONDS:
            return elapsed


# ---------------------------------------------------------------- natpis na ekranu
def find_label(view, wanted: str, expected, strings_fallback=None) -> screen.Match | None:
    """Gde je na ekranu natpis `wanted`: tacno citanje, pa uz pomoc tacnog spiska iz moda.

    (a) obicno trazenje teksta (pa, ako ga ima, drugi nacini pisanja u strings_fallback);
    (b) svaki procitani red se dodeli najslicnijem natpisu iz `expected` (natpisi tog
        nivoa menija); vazi red dodeljen `wanted` sa slicnoscu >= LOOSE_MATCH.
    """
    texts = [wanted]
    if strings_fallback:
        texts += [strings_fallback] if isinstance(strings_fallback, str) else list(strings_fallback)
    for text in texts:
        matches = screen.find_text(view.lines, text)
        if matches:
            return matches[0]
    candidates = list(expected or [])
    if all(screen.normalize(text) != screen.normalize(wanted) for text in candidates):
        candidates.append(wanted)
    want = screen.normalize(wanted)
    best = None
    for line in view.lines:
        scored = []
        for text in candidates:
            found = screen.find_text([line], text, min_score=0.0)
            if found:
                scored.append((found[0].score, text, found[0]))
        if not scored:
            continue
        score, text, match = max(scored, key=lambda row: row[0])
        if screen.normalize(text) == want and score >= LOOSE_MATCH and (best is None or score > best.score):
            best = match
    return best


# ---------------------------------------------------------------- ruke na kruznom meniju
@dataclass
class Failure:
    """Zasto korak nije uspeo i da li ima smisla pokusati ponovo (retry) kod drugog pomaka."""
    why: str
    retry: bool = True
    missed_target: bool = False     # klik nije pogodio predmet: pomak se belezi kao promasaj
    no_giveup: bool = False         # izbor je vec primljen / mod je odlucio: modu se ne javlja giveup

    def __str__(self) -> str:
        return self.why


class PieHands:
    """Nisanjenje, otvaranje kruznog menija i klikovi do LUMI-ine stavke.

    events: last_n(), since(n, what); read_crop(slika, razmera) -> redovi; grab(region)
    daje sliku bez citanja. Pocetak je uvek aim -> open -> choose; posle neuspeha
    open/choose su vec zatvorili meni. HandsStopped se ne hvata (hvata ga posao).
    """

    def __init__(self, hands, eyes, grab, read_crop, events, memory, sleep, now, strings=None, area=None) -> None:
        self.hands, self.eyes, self.grab, self.read_crop = hands, eyes, grab, read_crop
        self.events, self.memory, self.sleep, self.now = events, memory, sleep, now
        self.strings = strings
        self.area = area                     # () -> prozor igre ili None (jeftinije od citanja ekrana)
        # () -> razlog (str) zasto sada ne sme nijedan klik, ili None. Postavlja posao (prozor igre, rok, mod preuzeo).
        self.guard: Callable[[], str | None] | None = None
        self._rect: screen.Rect | None = None
        self._click: tuple[int, int] | None = None
        self._texts: list[str] = []          # natpisi menija koji je (verovatno) na ekranu
        self.trail: list[str] = []           # sta se desilo, za sliku neuspeha

    # ------------------------------------------------------------ pomocno
    def _note(self, text: str) -> None:
        self.trail.append(text)
        log.info("  %s", text)

    def _inside(self, x: float, y: float) -> tuple[int, int]:
        """Tacka uvucena HOVER_EDGE_PX od ivice prozora igre."""
        rect = self._rect
        margin = min(HOVER_EDGE_PX, (rect.w - 1) // 2, (rect.h - 1) // 2)
        return (int(min(max(round(x), rect.x + margin), rect.x + rect.w - 1 - margin)),
                int(min(max(round(y), rect.y + margin), rect.y + rect.h - 1 - margin)))

    def _blocked(self) -> str | None:
        """Razlog zasto sada ne sme klik (prozor igre, rok, mod preuzeo), ili None."""
        return self.guard() if self.guard is not None else None

    def _near(self, view) -> windows.View:
        """Samo redovi blizu tacke klika: isti natpis negde drugde na ekranu (HUD, prozor) se ne racuna."""
        cx, cy = self._click
        limit = NEAR_FACTOR * PIE_RADIUS * self._rect.h
        lines = []
        for line in view.lines:
            x, y, w, h = line.box
            if math.hypot(view.rect.x + x + w / 2 - cx, view.rect.y + y + h / 2 - cy) <= limit:
                lines.append(line)
        return windows.View(view.rect, view.image, lines)

    def _wait_event(self, what: str, after: int, timeout: float) -> dict | None:
        deadline = self.now() + timeout
        while True:
            found = self.events.since(after, what)
            if found:
                return found[-1]
            if self.now() >= deadline:
                return None
            self.sleep(0.05)

    def game_rect(self) -> screen.Rect:
        """Prozor igre; HandsStopped ako ga nema."""
        rect = self.area() if self.area is not None else None
        return rect if rect is not None else self.eyes.look(1).rect

    # ------------------------------------------------------------ kamera i ekran (R2.2b/c)
    def _pose(self) -> view.Pose | None:
        camera = getattr(self.events, "camera", None)
        return view.Pose.from_state(camera()) if camera is not None else None

    def _target_pos(self, job) -> tuple[float, float, float] | None:
        """Polozaj mete iz najnovijeg stanja moda (Sim hoda), inace iz posla."""
        item = self.events.item(job.batch, job.index) if hasattr(self.events, "item") else None
        pos = ((item or {}).get("target") or {}).get("pos") or job.target.get("pos")
        try:
            pos = tuple(float(v) for v in pos)
        except (TypeError, ValueError):
            return None
        return pos if len(pos) == 3 else None

    def can_view(self, job) -> bool:
        """Ima li sve sto treba da ruke same nadju metu: polozaj kamere i polozaj mete."""
        return self._pose() is not None and self._target_pos(job) is not None

    def _project(self, job, rect, pose) -> tuple[int, int] | None:
        pos = self._target_pos(job)
        if pose is None or pos is None:
            return None
        point = view.lifted(pos, self.memory.lift(job.target.get("type") or ""))
        return view.project(pose, point, rect, self.memory.focal(rect.h), self.memory.mirror() or 1)

    def view_aim(self, job, rect) -> tuple[int, int, str] | Failure:
        """Prvi pokusaj bez kamere iz moda: (x, y, how) gde kliknuti, ili Failure (drugi pokusaj ide preko moda)."""
        self._rect = rect
        self.hands.bounds = rect
        self.trail = []
        pose = self._pose()
        spot = self._project(job, rect, pose)
        if spot is None or not view.in_safe(rect, *spot):
            moved = self.pan_to(job, rect)
            if isinstance(moved, Failure):
                return moved
            pose = self._pose()
            spot = self._project(job, rect, pose)
            if spot is None or not view.in_safe(rect, *spot):
                self._note("meta nije na ekranu ni posle strelica")
                return Failure("meta nije na ekranu")
            wait_still(self.grab, rect, self.sleep, self.now)
        x0, y0 = spot
        cx, cy = rect.x + rect.w / 2.0, rect.y + rect.h / 2.0
        mirrored = (2 * cx - x0, y0) if self.memory.mirror() is None else None
        points = []
        candidates = [(x0, y0)] + ([mirrored] if mirrored else []) \
            + [(cx + (x0 - cx) * k, cy + (y0 - cy) * k) for k in VIEW_RADIAL] + [(x0, y0 - VIEW_UP_PX)]
        for x, y in candidates:
            point = (int(round(x)), int(round(y)))
            if view.in_safe(rect, *point) and point not in points:
                points.append(point)
        deadline = getattr(job, "give_up_at", None)
        hurry = deadline is not None and deadline - self.now() < HOVER_MIN_REMAINING
        if self.memory.hover_works() is False or hurry:
            return x0, y0, "guess"
        seen = False
        for number, (x, y) in enumerate(points[:HOVER_POINTS]):
            n0 = self.events.last_n()
            self.hands.move_to(x, y, overshoot=number == 0)
            self.sleep(HOVER_WAIT_SECONDS)
            hovers = self.events.since(n0, "hover")
            seen = seen or bool(hovers)
            if hovers and hovers[-1].get("target_id") == job.target.get("id"):
                self.memory.hover_seen(True)
                if mirrored is not None and (x, y) == (int(round(mirrored[0])), int(round(mirrored[1]))) and abs(x0 - cx) >= view.MIN_SIDE_PX:
                    self._note("meta je na drugoj strani ekrana - slika igre je u ogledalu")
                    self.memory.note_mirror(-1)
                return x, y, "hover"
        self.memory.hover_seen(seen)
        self._note("meta nije pod kursorom ni na jednoj od %d tacaka oko (%d, %d)" % (min(len(points), HOVER_POINTS), x0, y0))
        return Failure("meta nije nadjena na ekranu")

    def pan_to(self, job, rect) -> bool | Failure:
        """Strelicama (kratki pritisci, kao igrac) dovede metu u sigurni deo ekrana. True ili Failure."""
        retry = False
        if not self.memory.pan_works():
            if not self.memory.pan_retry():
                return Failure("strelice ne pomeraju kameru")
            retry = True
            self._note("strelice se probaju ponovo (ranije nisu pomerale kameru)")
        for pulse in range(PAN_PULSES):
            pose = self._pose()
            pos = self._target_pos(job)
            if pose is None or pos is None:
                return Failure("nema polozaja kamere")
            spot = self._project(job, rect, pose)
            if spot is not None and view.in_comfort(rect, *spot):
                return True
            if not self.memory.pan_works() and not (retry and pulse == 0):
                return Failure("strelice ne pomeraju kameru")
            if self.now() >= job.give_up_at:
                return Failure("nema vremena", retry=False)
            mirror = self.memory.mirror() or 1
            forward, right = view.ground_offset(pose, pos, mirror)
            axis, distance = ("forward", forward) if abs(forward) >= abs(right) else ("right", right)
            want = 1 if distance > 0 else -1
            key = PAN_KEYS[(axis, want * self.memory.pan_sign(axis))]
            speed = self.memory.pan_speed()
            seconds = PAN_FIRST_SECONDS if speed is None else min(PAN_SECONDS[1], max(PAN_SECONDS[0], abs(distance) / speed))
            self._note("kamera: %s %.2f s (meta %.1f m %s)" % (key, seconds, abs(distance), axis))
            self.hands.hold(key, seconds)
            self.sleep(PAN_SETTLE_SECONDS)
            after = self._pose()
            moved = 0.0
            if after is not None:
                dx, dz = after.target[0] - pose.target[0], after.target[2] - pose.target[2]
                moved = math.hypot(dx, dz)
            self.memory.pan_moved(moved >= PAN_MIN_MOVE)
            if moved >= PAN_MIN_MOVE:
                self.memory.add_pan_speed(moved / seconds)
                along_forward, along_right = view.ground_offset(pose, (pose.target[0] + dx, pose.target[1], pose.target[2] + dz), mirror)
                along = along_forward if axis == "forward" else along_right
                if along * want < 0:
                    self._note("kamera je otisla na drugu stranu - smer strelica %s se okrece" % axis)
                    self.memory.flip_pan_sign(axis)
        spot = self._project(job, rect, self._pose())
        if spot is not None and view.in_comfort(rect, *spot):
            return True
        return Failure("meta nije na ekranu" if self.memory.pan_works() else "strelice ne pomeraju kameru")

    def learn_from_menu(self, job, menu: dict, click: tuple[int, int], rect) -> None:
        """Igra javi tacku sveta pod kursorom ('pick' u meniju): iz para piksel-tacka se uce zizna, ogledalo, visina."""
        pose = self._pose()
        try:
            picked = tuple(float(v) for v in ((menu.get("pick") or {}).get("pos") or ()))
        except (TypeError, ValueError):
            return
        if pose is None or len(picked) != 3:
            return
        self.memory.note_mirror(view.mirror_from_hit(pose, picked, click, rect))
        focal = view.focal_from_hit(pose, picked, click, rect, self.memory.mirror() or 1)
        if focal is not None:
            self.memory.add_focal(focal, rect.h)
        pos = self._target_pos(job)
        if pos is not None:
            low, high = view.LIFT_LIMITS
            lift = picked[1] - pos[1]
            if low <= lift <= high:
                self.memory.add_lift(job.target.get("type") or "", lift)

    def path_texts(self, menu: dict) -> list[str | None]:
        """Natpisi puta do LUMI-ine stavke (kategorije pa stavka) iz `want.path` meni-dogadjaja."""
        return [loc_text(part, self.strings) for part in (menu.get("want") or {}).get("path") or []]

    # ------------------------------------------------------------ nisanjenje
    def aim(self, job, rect, attempt: int) -> tuple[int, int, float, str]:
        """(x, y, dy, how): tacka klika na predmet. how: 'hover' (igra je potvrdila metu) ili 'guess'."""
        self._rect = rect
        self.hands.bounds = rect
        if attempt <= 1 and not getattr(job, "view_tried", False):
            self.trail = []
        target = job.target
        dys = self.memory.candidates(target.get("type") or "")
        cx, cy = rect.x + rect.w // 2, rect.y + rect.h // 2
        points = [self._inside(cx, cy + dy * rect.h) + (dy,) for dy in dys]
        first = min(max(attempt, 1) - 1, len(points) - 1)     # drugi pokusaj = malo pomereno
        deadline = getattr(job, "give_up_at", None)
        hurry = deadline is not None and deadline - self.now() < HOVER_MIN_REMAINING
        if self.memory.hover_works() is not False and not hurry:
            seen = False
            for x, y, dy in points[first:first + HOVER_POINTS]:
                n0 = self.events.last_n()
                self.hands.move_to(x, y, overshoot=False)
                self.sleep(HOVER_WAIT_SECONDS)
                hovers = self.events.since(n0, "hover")
                seen = seen or bool(hovers)
                if hovers and hovers[-1].get("target_id") == target.get("id"):
                    self.memory.hover_seen(True)
                    return x, y, dy, "hover"
            self.memory.hover_seen(seen)
        x, y, dy = points[first]
        return x, y, dy, "guess"

    # ------------------------------------------------------------ otvaranje
    def open(self, job, x: int, y: int) -> dict | Failure:
        """Klik na predmet. Vraca 'menu' dogadjaj moda ako je to meni mete, inace Failure (meni je zatvoren)."""
        n0 = self.events.last_n()
        self._click = (x, y)
        blocked = self._blocked()
        if blocked:
            return Failure(blocked, retry=False)
        self.hands.click(x, y)
        event = self._wait_event("menu", n0, MENU_WAIT_SECONDS)
        if event is None:
            self._note("klik (%d, %d) nije otvorio meni" % (x, y))
            return Failure("klik nije otvorio meni", missed_target=True)
        self._texts = [label.text for label in menu_labels(event, self.strings)]
        target = job.target
        if event.get("target_id") == target.get("id"):
            return event
        pick = event.get("pick") or {}
        level = target.get("level")
        if level is not None and pick.get("level") is not None and pick["level"] != level:
            failure = Failure("drugi sprat", retry=False)
        elif pick.get("type") == "PICK_WALL":
            failure = Failure("pogodjen zid", missed_target=True)
        else:
            failure = Failure("pogodjen %s" % (event.get("target") or "nista"), missed_target=True)
        self._note("klik (%d, %d): %s" % (x, y, failure.why))
        self.close()
        return failure

    # ------------------------------------------------------------ put kroz meni
    def choose(self, menu: dict, labels) -> bool | Failure:
        """Klikne put natpisa `labels` (kategorije pa stavka). Pre poslednjeg klika kursor 'pogleda' natpis."""
        if not labels or any(not text for text in labels):
            self.close()
            return Failure("put do stavke nije poznat")
        current = menu_labels(menu, self.strings)
        for depth, text in enumerate(labels):
            self.sleep(MENU_SETTLE_SECONDS if depth == 0 else SUBMENU_SETTLE_SECONDS)
            self._texts = list(dict.fromkeys(self._texts + [label.text for label in current]))
            spot = self._locate(menu, text, current)
            if spot is None:
                self._note("natpis nije nadjen: %s" % text)
                self.close()
                return Failure("natpis nije nadjen: %s" % text)
            blocked = self._blocked()
            if blocked:
                self._note("klik zabranjen: %s" % blocked)
                self.close()
                return Failure(blocked, retry=False)
            if depth == len(labels) - 1:
                self._glance(*spot)
                blocked = self._blocked()
                if blocked:
                    self._note("klik zabranjen: %s" % blocked)
                    self.close()
                    return Failure(blocked, retry=False)
            self.hands.click(*spot)
            if depth < len(labels) - 1:
                label = next((l for l in current if screen.normalize(l.text) == screen.normalize(text)), None)
                current = submenu_labels(menu, label.category, self.strings) if label and label.category else []
        return True       # _texts ostaju: ako igra ipak ne primi izbor, close() zna sta da trazi na ekranu

    def _locate(self, menu: dict, text: str, current) -> tuple[int, int] | None:
        """Gde kliknuti natpis `text` na ovom nivou menija (uz 'More Choices' i pamcenje rasporeda)."""
        expected = [label.text for label in current]
        index = next((i for i, t in enumerate(expected) if screen.normalize(t) == screen.normalize(text)), None)
        for page in range(MORE_PAGES + 1):
            view = self._near(self.eyes.look(1))
            match, found_in = find_label(view, text, expected), view
            if match is None:
                found_in = self._near(self._crop_view())
                match = find_label(found_in, text, expected)
            if match is not None:
                spot = found_in.at(match)
                if index is not None:
                    self._remember(len(expected), index, spot)
                return spot
            more = self._find_more(menu, view, found_in)
            if more is None or page == MORE_PAGES:
                break
            if self._blocked():
                return None
            self._note("klik na \"%s\" (strana %d)" % (more[0], page + 2))
            self.hands.click(*more[1])
            self.sleep(SUBMENU_SETTLE_SECONDS)
        if index is not None:
            guessed = self.memory.guess(len(expected), index)
            if guessed is not None:
                angle, radius = guessed
                cx, cy = self._click
                x, y = self._inside(cx + radius * self._rect.h * math.cos(math.radians(angle)),
                                    cy + radius * self._rect.h * math.sin(math.radians(angle)))
                self._note("natpis \"%s\" nije procitan - klik na zapamceno mesto (%d, %d)" % (text, x, y))
                return x, y
        return None

    def _crop_view(self) -> windows.View:
        """Isecak PIE_RADIUS oko tacke klika, procitan uvecano (sitna slova)."""
        rect, (cx, cy) = self._rect, self._click
        radius = int(PIE_RADIUS * rect.h)
        left, top = max(rect.x, cx - radius), max(rect.y, cy - radius)
        right, bottom = min(rect.x + rect.w, cx + radius), min(rect.y + rect.h, cy + radius)
        region = screen.Rect(left, top, right - left, bottom - top)
        image = self.grab(region)
        return windows.View(region, image, self.read_crop(image, 2))

    def _find_more(self, menu: dict, *views) -> tuple[str, tuple[int, int]] | None:
        names = [loc_text(info.get("name"), self.strings) for info in (menu.get("categories") or {}).values()
                 if info.get("special") == MORE_CATEGORY]
        for name in [n for n in names if n] + [MORE_TEXT]:
            for view in views:
                found = screen.find_text(view.lines, name)
                if found:
                    return name, view.at(found[0])
        return None

    def _remember(self, count: int, index: int, spot: tuple[int, int]) -> None:
        cx, cy = self._click
        angle = math.degrees(math.atan2(spot[1] - cy, spot[0] - cx))
        self.memory.remember_label(count, index, angle, math.hypot(spot[0] - cx, spot[1] - cy) / self._rect.h)

    def _glance(self, x: int, y: int) -> None:
        rng = self.hands.rng
        gx, gy = self._inside(x + rng.randint(*GLANCE_DX), y + rng.randint(-GLANCE_DY, GLANCE_DY))
        self.hands.move_to(gx, gy, overshoot=False)
        self.sleep(rng.uniform(*GLANCE_SECONDS))

    # ------------------------------------------------------------ zatvaranje
    def _visible(self, view, texts) -> list[str]:
        return [text for text in texts if screen.find_text(view.lines, text)]

    def close(self) -> bool:
        """Zatvara meni koji je na ekranu. Esc samo ako se vidi natpis menija; True = meni vise nije vidljiv."""
        texts, self._texts = self._texts, []
        if not texts or self._rect is None:
            return True
        window_open = getattr(self.events, "window_open", None)
        if window_open is not None and window_open() is not None:
            return False      # prozor igre je otvoren: Esc/klik bi ga pogodili, a meni je ionako nestao
        if not self._visible(self.eyes.look(1), texts):
            return True
        by_click = self.memory.esc_opens_menu
        self._dismiss(by_click)
        self.sleep(CLOSE_LOOK_SECONDS)
        view = self.eyes.look(1)
        words = self._visible(view, GAME_MENU_WORDS)
        if len(words) >= 2 and not by_click:
            self._note("Esc je otvorio meni igre (%s) - drugi Esc, od sada zatvaranje klikom u prazno" % ", ".join(words))
            self.hands.press("esc")
            self.memory.set_esc_opens_menu(True)
            self.sleep(CLOSE_LOOK_SECONDS)
            view = self.eyes.look(1)
            if self._visible(view, texts):
                self._dismiss(True)
                self.sleep(CLOSE_LOOK_SECONDS)
                view = self.eyes.look(1)
        closed = not self._visible(view, texts)
        if not closed:
            self._note("meni je ostao na ekranu")
        return closed

    def _dismiss(self, by_click: bool) -> None:
        if by_click:
            rect = self._rect
            self.hands.click(*self._inside(rect.x + rect.w // 2, rect.y + rect.h // 2 + EMPTY_DY * rect.h))
        else:
            self.hands.press("esc")
