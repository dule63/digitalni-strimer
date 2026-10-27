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

import numpy as np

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
# stize i do 0.5 s kasno; R2.1 je zato merio sa 0.8 s. Posle pokreta ruke cekaju bar HOVER_SETTLE_SECONDS
# (igra salje hover serveru, mod ga upise), pa prvo novo stanje moda - u njemu su svi hoveri do tada;
# najduze HOVER_WAIT_SECONDS (kao ranije), i toliko se racuna kad se gleda da li korak staje u rok.
HOVER_WAIT_SECONDS = 0.8
HOVER_SETTLE_SECONDS = 0.3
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
# Kamera i ekran (R2.2b): koliko iznad poda predmeta ide klik dok se ne nauci (metri), koliko uzoraka se pamti.
DEFAULT_LIFT = 0.6
SIM_LIFT = 1.0
VIEW_SAMPLES = 9
PAN_SPEED_LIMITS = (0.2, 100.0)   # m/s; van toga je pogresno merenje
PAN_DEAD_LIMIT = 2                # toliko pritisaka zaredom bez pomeranja kamere = strelice ne rade
PAN_RETRY_AFTER = 10              # strelice koje "ne rade" se ipak probaju jednom posle ovoliko preskocenih poslova
# Trazenje predmeta na ekranu (R2.2c, ispravka posle probe 2026-10-26): kursor ode na izracunato mesto; svaki
# hover javlja tacku sveta pod kursorom, pa se iz nje i polozaja mete racuna kratka ispravka ka meti.
VIEW_CORRECTIONS = 3              # najvise ispravki posle prvog pokreta
VIEW_UP_PX = 35                   # model kaze "tu je", a hover nije meta: jos malo nagore (telo predmeta)
VIEW_MIN_STEP_PX = 8              # ispravka kraca od ovoga = model misli da je kursor vec na meti
VIEW_PROBE_PX = 160               # bez polozaja kamere: jedan pokret u stranu da se vidi kako pod ide po ekranu
VIEW_FLOOR_METERS = 0.3           # bez polozaja kamere: hover je "na podu" ako je ovoliko blizu poda mete
# Vreme pokusaja (posle zavrsnog pregleda R2.2c/d). Sve se racuna od poslednjeg trenutka kad klik jos sme
# (job.last_click_at: rok ruku + 1 s; mod preuzima 2 s posle roka ruku). Trajanja su izmerena u laznom svetu
# (tests/sims/measure_hands.py --delovi, 90. percentil, ljudski kursor) i malo zaokruzena navise.
FIRST_TRY_SECONDS = 6.0           # cilj: prvi pokusaj (strelice + trazenje) ne traje duze od ovoga
FIND_TO_CLICK_SECONDS = 3.8       # od tacke koju je hover potvrdio do klika na stavku (klik, meni, pogled, stavka)
FOCUS_SECONDS = 1.0               # kamera iz moda: potvrda fokusa i smirena slika
HOVER_STEP_SECONDS = 2.0          # jedan pokret do tacke i cekanje hovera
# Drugi pokusaj (kamera iz moda): fokus, dve tacke za hover, pa meni i izbor.
SECOND_TRY_SECONDS = FOCUS_SECONDS + 2 * HOVER_STEP_SECONDS + FIND_TO_CLICK_SECONDS
FIRST_TRY_MIN_SECONDS = 2 * HOVER_STEP_SECONDS    # prvi pokusaj kraci od ovoga (pre drugog) nema smisla
# Manje vremena do poslednjeg klika od ovoga (hitna radnja): jedan pokusaj, koji trazi do
# last_click_at - FIND_TO_CLICK_SECONDS, pa mod - dva pokusaja ne bi stala.
TWO_TRIES_MIN_SECONDS = FIRST_TRY_MIN_SECONDS + SECOND_TRY_SECONDS
VIEW_LOCATE_LAST = 6              # ovoliko poslednjih hovera pokreta trazi se na putanji (redosled bira ogledalo)
VIEW_HOVERS_LOGGED = 3            # u JSON-u neuspeha: poslednji hoveri svakog pokreta
FOCUS_NEAR_METERS = 1.5           # drugi pokusaj uci iz hovera tek kad stanje javi kameru na meti (ne staru)
PAN_PULSES = 4                    # najvise pritisaka strelica po pokusaju
PAN_FIRST_SECONDS = 0.25          # prvi pritisak dok se brzina kamere ne zna (meri se)
PAN_SECONDS = (0.12, 0.9)         # najkraci i najduzi pritisak
PAN_SETTLE_SECONDS = 0.35         # posle pritiska: kamera stane, igra javi nov polozaj
PAN_POSE_WAIT_SECONDS = 0.6       # posle toga jos najvise ovoliko ceka nov polozaj (inace: zastareo/ne pomera se)
PAN_MIN_MOVE = 0.05               # metara; manje = kamera se nije pomerila
PAN_KEYS = {("forward", 1): "up", ("forward", -1): "down", ("right", 1): "right", ("right", -1): "left"}
# Klik ne ide uvek u isti piksel predmeta (R2.2d): svaka tacka koju hover proverava pomeri se malo nasumicno,
# pa klik ide u tacku koju je hover potvrdio kao metu - nikad u nepotvrdjen pomak (bez hovera: bez pomaka).
CLICK_SPREAD_PX = (4, 14)         # (procena) koliko daleko od izracunate tacke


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
def _pick_pos(event: dict) -> tuple[float, float, float] | None:
    """Tacka sveta pod kursorom iz hover/menu dogadjaja ('pick.pos'), ili None."""
    try:
        pos = tuple(float(v) for v in ((event.get("pick") or {}).get("pos") or ()))
    except (TypeError, ValueError, AttributeError):
        return None
    return pos if len(pos) == 3 else None


def _last_click(job) -> float | None:
    """Posle ovoga guard ne pusta klik (ClickJob.last_click_at); posao bez toga: rok ruku, ili None."""
    return getattr(job, "last_click_at", getattr(job, "give_up_at", None))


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
        self.search: dict = {}               # prvi pokusaj: poza, meta, tacke i hoveri (za JSON neuspeha)
        self._stale: view.Pose | None = None  # poza koja se nije promenila posle strelica (zastarela)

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

    def _jitter(self, x: float, y: float) -> tuple[int, int]:
        """(x, y) pomereno CLICK_SPREAD_PX u nasumicnom pravcu (uvuceno od ivice): hover ce proveriti tu tacku."""
        rng = self.hands.rng
        angle, radius = rng.uniform(0.0, 2.0 * math.pi), rng.uniform(*CLICK_SPREAD_PX)
        return self._inside(x + radius * math.cos(angle), y + radius * math.sin(angle))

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

    def _hover_wait(self) -> None:
        """Posle pokreta: bar HOVER_SETTLE_SECONDS, pa do prvog novog stanja moda, najduze HOVER_WAIT_SECONDS."""
        states = getattr(self.events, "states", None)
        if states is None:
            self.sleep(HOVER_WAIT_SECONDS)
            return
        self.sleep(HOVER_SETTLE_SECONDS)
        seen = states()
        limit = self.now() + HOVER_WAIT_SECONDS - HOVER_SETTLE_SECONDS
        while states() == seen and self.now() < limit:
            self.sleep(min(0.05, limit - self.now()))     # ne preko roka koraka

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
    def _raw_pose(self) -> view.Pose | None:
        camera = getattr(self.events, "camera", None)
        return view.Pose.from_state(camera()) if camera is not None else None

    def _pose(self) -> view.Pose | None:
        """Polozaj kamere iz stanja; None i kad je zastareo (strelice su pritisnute, a igra nije javila nov)."""
        pose = self._raw_pose()
        if pose is not None and pose == self._stale:
            return None
        self._stale = None
        return pose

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
        """Mogu li ruke same da nadju metu: polozaj mete, i polozaj kamere ili hover (tada se krece od sredine)."""
        if self._target_pos(job) is None:
            return False
        return self._pose() is not None or self.memory.hover_works() is not False

    def _project(self, job, rect, pose) -> tuple[int, int] | None:
        pos = self._target_pos(job)
        if pose is None or pos is None:
            return None
        point = view.lifted(pos, self.memory.lift(job.target.get("type") or ""))
        return view.project(pose, point, rect, self.memory.focal(rect.h), self.memory.mirror() or 1)

    def view_aim(self, job, rect) -> tuple[int, int, str] | Failure:
        """Prvi pokusaj bez kamere iz moda: (x, y, how) gde kliknuti, ili Failure (drugi pokusaj ide preko moda).

        Kursor ode na izracunato mesto (bez polozaja kamere: na sredinu ekrana); dok hover nije meta, iz tacke
        sveta pod kursorom i polozaja mete racuna se kratka ispravka (najvise VIEW_CORRECTIONS).
        """
        self._rect = rect
        self.hands.bounds = rect
        self.trail = []
        began = self.now()
        if getattr(job, "one_try", False):
            until = _last_click(job) - FIND_TO_CLICK_SECONDS       # jedini pokusaj: trazi dok jos stizu meni i izbor
        else:
            until = min(began + FIRST_TRY_SECONDS, _last_click(job) - SECOND_TRY_SECONDS)
        pose = self._pose()
        pos = self._target_pos(job)
        aim = view.lifted(pos, self.memory.lift(job.target.get("type") or ""))     # telo mete, ne pod
        camera = getattr(self.events, "camera", None)
        self.search = {"pose": dict(camera() or {}) if camera is not None else None, "fresh": pose is not None,
                       "pos": list(pos), "focal": round(self.memory.focal(rect.h), 1), "mirror": self.memory.mirror(),
                       "spot": None, "steps": [], "hovers": []}
        if pose is not None:
            spot = self._project(job, rect, pose)
            if spot is None or not view.in_safe(rect, *spot):
                moved = self.pan_to(job, rect, until)
                pose = self._pose()
                if isinstance(moved, Failure) and (pose is not None or not moved.retry):
                    return moved
                if pose is None:
                    self._note("igra nije javila nov polozaj kamere posle strelica - trazim od sredine ekrana")
                    spot = None
                else:
                    spot = self._project(job, rect, pose)
                    if spot is None or not view.in_safe(rect, *spot):
                        self._note("meta nije na ekranu ni posle strelica")
                        return Failure("meta nije na ekranu")
                wait_still(self.grab, rect, self.sleep, self.now)
        else:
            spot = None
            self._note("nema polozaja kamere - trazim od sredine ekrana")
        if spot is None:
            spot = (int(rect.x + rect.w // 2), int(rect.y + rect.h // 2))
        self.search["spot"] = list(spot)
        if self.memory.hover_works() is False:
            # Igra ne javlja hover: klik bez potvrde (stari put). Dok hover radi (ili se ne zna), nikad.
            if pose is None:
                return Failure("nema polozaja kamere ni hovera")
            return spot[0], spot[1], "guess"
        found = self._search(job, rect, pose, (pos, aim), spot, until)
        self.search["seconds"] = round(self.now() - began, 2)
        return found

    def _search(self, job, rect, pose, target, spot, until) -> tuple[int, int, str] | Failure:
        """Kursor na `spot`, pa ispravke iz hovera dok hover ne javi metu (najvise VIEW_CORRECTIONS).

        target: (polozaj mete na podu, tacka na telu mete). Par (piksel, tacka) iz hovera: sa polozajem kamere
        piksel je mesto na putanji kursora gde je igra javila hover (view.locate_on_path); bez njega - kraj pokreta.
        """
        floor, aim = target
        pairs: list[tuple] = []      # (piksel, tacka igre, ogledalo ili None, zizna ili None, korak)
        seen, nudged = False, False
        visited: list[tuple[int, int]] = []      # izracunate tacke (pre pomaka): ispravka na isto mesto ne pomaze
        x, y = spot
        for step in range(VIEW_CORRECTIONS + 1):
            goal = (x, y)
            if step == 0:
                # R2.2d: ne uvek isti piksel. Samo prva tacka: ispravke su racunate iz hovera (i tako se razlikuju),
                # a pomak ispravke bi mali predmet (posude, bara) mogao da promasi i potrosi jos jedan korak.
                jittered = self._jitter(x, y)
                goal = jittered if view.in_safe(rect, *jittered) else (x, y)
            n0 = self.events.last_n()
            before = self._pose() if pose is not None else None
            path = self._move_traced(goal[0], goal[1], overshoot=step == 0, until=until)
            if path is None:
                # Korak (pokret + hover) ne bi stao u rok: ne pocinje se.
                self._note("prvi pokusaj: isteklo vreme za trazenje (%d ispravki)" % max(step - 1, 0))
                break
            visited.append((x, y))
            computed, (x, y) = (x, y), goal      # hover posle pokreta proverava bas ovu tacku
            self._hover_wait()
            hovers = self.events.since(n0, "hover")
            seen = seen or bool(hovers)
            self.search["steps"].append({"at": [x, y], "hovers": len(hovers)})
            for hover in hovers[-VIEW_HOVERS_LOGGED:]:
                pick = hover.get("pick") or {}
                self.search["hovers"].append({"at": [x, y], "step": step, "type": pick.get("type"),
                                              "pos": pick.get("pos"), "target_id": hover.get("target_id")})
            if hovers and hovers[-1].get("target_id") == job.target.get("id"):
                self.memory.hover_seen(True)
                if step:
                    self._note("meta nadjena posle %d ispravki (%d, %d)" % (step, x, y))
                return x, y, "hover"
            touched = [_pick_pos(h) for h in hovers if h.get("target_id") == job.target.get("id")]
            touched = [t for t in touched if t is not None]
            if touched:
                # Kursor je presao preko mete; ta tacka je na ivici mete (tu je usao), pa cilj ide pola puta ka njoj.
                aim = tuple((a + b) / 2.0 for a, b in zip(aim, touched[-1]))
            picked = _pick_pos(hovers[-1]) if hovers else None
            if pose is not None:
                after = self._pose()
                pose = after or pose
                if picked is not None and after is not None and after == before:
                    found = self.learn_from_hover(after, hovers, path, rect)
                    if found is not None:
                        pairs.append(found + (step,))
                        self.search["hovers"][-1]["hit"] = list(found[0])
            elif picked is not None:
                pairs.append(((x, y), picked, None, None, step))
            if step == VIEW_CORRECTIONS:
                break
            if step == 0 and pose is not None and picked is not None and (x, y) != computed:
                # Pomak prve tacke (R2.2d) skida kursor sa sitnog predmeta (proba 2026-10-27: tanjir ~24 px na stolu,
                # pomak 8-11 px, hover javi sto ili stolicu): prvo bas izracunata tacka, pa tek onda ispravke iz hovera.
                self._note("ispravka 1: (%d, %d) -> izracunata tacka (%d, %d)" % (x, y, computed[0], computed[1]))
                x, y = computed
                continue
            fresh = bool(pairs) and pairs[-1][4] == step
            nxt = self._correct(rect, pose, pairs, (floor, aim), (x, y), fresh)
            if nxt is None:
                break
            if any(math.hypot(nxt[0] - a, nxt[1] - b) < VIEW_MIN_STEP_PX for a, b in visited):
                if nudged or (hovers and not fresh):
                    break                 # nista novo (hover bez tacke sveta): ista tacka bi dala isti hover
                nudged, nxt = True, (computed[0], computed[1] - VIEW_UP_PX)   # od izracunate tacke, bez pomaka
            nxt = (int(round(nxt[0])), int(round(nxt[1])))
            if not view.in_safe(rect, *nxt):
                self._note("ispravka vodi van sigurnog dela ekrana (%d, %d)" % nxt)
                break
            self._note("ispravka %d: (%d, %d) -> (%d, %d)" % (step + 1, x, y, nxt[0], nxt[1]))
            x, y = nxt
        if not self.search["steps"]:
            return Failure("nema vremena za trazenje")      # ni prvi korak nije stao u rok: kursor se nije pomerio
        self.memory.hover_seen(seen)
        self._note("meta nije pod kursorom posle %d tacaka od (%d, %d)" % (len(self.search["steps"]), spot[0], spot[1]))
        return Failure("meta nije nadjena na ekranu")

    def _move_traced(self, x: int, y: int, overshoot: bool, until: float | None = None) -> list[tuple[int, int]] | None:
        """Kursor do (x, y) kroz Hands.move_to; vraca sve tacke kroz koje je prosao (od polaska).

        until: pokret i cekanje hovera (HOVER_WAIT_SECONDS) moraju da se zavrse do tada. Ako ne mogu ni brzim
        pokretom, kursor se ne pomera i vraca se None.
        """
        budget = None if until is None else until - self.now() - HOVER_WAIT_SECONDS
        if budget is not None and budget <= 0:
            return None
        path = [tuple(self.hands.backend.cursor())]
        self.hands.trace = path
        try:
            moved = self.hands.move_to(x, y, overshoot=overshoot, budget=budget)
        finally:
            self.hands.trace = None
        return path if moved is not False else None

    def _local_model(self, rect, pairs) -> tuple[float, int]:
        """Zizna i ogledalo za ovaj pokusaj: iz hovera ovog pokusaja (poslednje ogledalo, srednja zizna), inace pamcenje."""
        mirrors = [pair[2] for pair in pairs if pair[2] is not None]
        focals = [pair[3] for pair in pairs if pair[3] is not None]
        return (statistics.median(focals) if focals else self.memory.focal(rect.h),
                mirrors[-1] if mirrors else self.memory.mirror() or 1)

    def _correct(self, rect, pose, pairs, target, here, fresh) -> tuple[float, float] | None:
        """Sledeca tacka kursora ka meti, ili None kad nema iz cega da se racuna.

        target: (polozaj mete na podu, tacka na telu mete); fresh: poslednji par je iz ovog pokreta. Sa
        polozajem kamere: pomak = projekcija mete minus projekcija tacke iz hovera, od piksela tog hovera
        (zizna i ogledalo iz hovera ovog pokusaja). Bez njega: mapa pod -> ekran iz hovera na podu
        (view.ground_map); dok nje nema - pokret u stranu da se vidi kako pod ide po ekranu.
        """
        floor, aim = target
        if pose is not None:
            focal, mirror = self._local_model(rect, pairs)
            goal = view.project(pose, aim, rect, focal, mirror)
            if goal is None:
                return None
            if not fresh:
                return goal                       # nema novog hovera: kuda model kaze
            start = view.project(pose, pairs[-1][1], rect, focal, mirror)
            if start is None:
                return goal
            base = pairs[-1][0]
            return base[0] + goal[0] - start[0], base[1] + goal[1] - start[1]
        level = [(pair[0], pair[1]) for pair in pairs if abs(pair[1][1] - floor[1]) <= VIEW_FLOOR_METERS]
        fit = view.ground_map(level, self.memory.mirror() or 1)
        if fit is None:
            if not fresh:
                return None
            for dx, dy in ((VIEW_PROBE_PX, 0), (0, VIEW_PROBE_PX), (-VIEW_PROBE_PX, 0), (0, -VIEW_PROBE_PX)):
                probe = (here[0] + dx, here[1] + dy)
                if view.in_safe(rect, *probe):
                    self._note("bez polozaja kamere: pokret u stranu da se vidi kako pod ide po ekranu")
                    return probe
            return None
        matrix, offset = fit
        goal = matrix @ (floor[0], floor[2]) + offset
        if fresh and level[-1][0] == here:
            point = level[-1][1]
            goal = np.array(here, dtype=float) + matrix @ (floor[0] - point[0], floor[2] - point[2])
        return float(goal[0]), float(goal[1]) - view.height_px(matrix, aim[1] - floor[1])

    def learn_from_hover(self, pose, hovers, path, rect) -> tuple[tuple[int, int], tuple, int, float | None] | None:
        """Hoveri jednog pokreta javljaju tacke sveta pod kursorom: gde su bile na putanji (view.locate_on_path)
        uci ogledalo i ziznu. Vraca (piksel, tacka, ogledalo, zizna) za poslednji hover, ili None.
        """
        rows = [(hover, _pick_pos(hover)) for hover in hovers[-VIEW_LOCATE_LAST:]]
        rows = [(hover, point) for hover, point in rows if point is not None]
        if not rows or rows[-1][0] is not hovers[-1]:
            return None
        located = view.locate_on_path(pose, [point for _, point in rows], path, rect, self.memory.mirror())
        if located is None:
            return None
        found, mirror, sure = located
        if sure:
            self.memory.note_mirror(mirror)
        focals = [row[1] for row in found if row is not None and row[1] is not None]
        if focals:
            self.memory.add_focal(statistics.median(focals), rect.h)
        if found[-1] is None:
            return None
        return found[-1][0], rows[-1][1], mirror, found[-1][1]

    def pan_to(self, job, rect, until: float | None = None) -> bool | Failure:
        """Strelicama (kratki pritisci, kao igrac) dovede metu u sigurni deo ekrana. True ili Failure.

        until: posle ovoga se ne pritiska (rok prvog pokusaja). Ako se polozaj kamere posle pritiska
        nije nimalo promenio, smatra se zastarelim (self._stale) dok igra ne javi drugi.
        """
        retry = False
        if not self.memory.pan_works():
            if not self.memory.pan_retry():
                return Failure("strelice ne pomeraju kameru")
            retry = True
            self._note("strelice se probaju ponovo (ranije nisu pomerale kameru)")
        for pulse in range(PAN_PULSES):
            pose = self._raw_pose()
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
            if until is not None and self.now() + seconds + PAN_SETTLE_SECONDS + PAN_POSE_WAIT_SECONDS > until:
                return Failure("prvi pokusaj: isteklo vreme za strelice")    # pritisak ne bi stao u rok
            self._note("kamera: %s %.2f s (meta %.1f m %s)" % (key, seconds, abs(distance), axis))
            self.hands.hold(key, seconds)
            self.sleep(PAN_SETTLE_SECONDS)
            after = self._raw_pose()
            waited_until = self.now() + PAN_POSE_WAIT_SECONDS
            while after == pose and self.now() < waited_until:     # stanje moda stize na 0.5 s
                self.sleep(0.05)
                after = self._raw_pose()
            moved = 0.0
            if after is not None:
                dx, dz = after.target[0] - pose.target[0], after.target[2] - pose.target[2]
                moved = math.hypot(dx, dz)
                self._stale = pose if after == pose else None   # isti polozaj posle pritiska: zastareo
            self.memory.pan_moved(moved >= PAN_MIN_MOVE)
            if moved >= PAN_MIN_MOVE:
                self.memory.add_pan_speed(moved / seconds)
                along_forward, along_right = view.ground_offset(pose, (pose.target[0] + dx, pose.target[1], pose.target[2] + dz), mirror)
                along = along_forward if axis == "forward" else along_right
                if along * want < 0:
                    self._note("kamera je otisla na drugu stranu - smer strelica %s se okrece" % axis)
                    self.memory.flip_pan_sign(axis)
        spot = self._project(job, rect, self._raw_pose())
        if spot is not None and view.in_comfort(rect, *spot):
            return True
        return Failure("meta nije na ekranu" if self.memory.pan_works() else "strelice ne pomeraju kameru")

    def _learn_focused(self, job, hovers, path, rect) -> None:
        """Drugi pokusaj (kamera iz moda): hover uci kameru samo kad stanje vec javlja kameru na meti."""
        picked = _pick_pos(hovers[-1]) if hovers else None
        pose, pos = self._pose(), self._target_pos(job)
        if picked is None or pose is None or pos is None:
            return
        if math.hypot(pose.target[0] - pos[0], pose.target[2] - pos[2]) <= FOCUS_NEAR_METERS:
            self.learn_from_hover(pose, hovers, path, rect)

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
    def aim(self, job, rect, attempt: int) -> tuple[int, int, float, str] | Failure:
        """(x, y, dy, how): tacka klika na predmet. how: 'hover' (igra je potvrdila metu) ili 'guess'.

        'guess' (klik bez potvrde) samo kad igra ne javlja hover. Dok hover radi (ili se jos ne zna), tacka koju
        hover nije potvrdio - ili nema vremena da je potvrdi - daje Failure: radnju tada ubacuje mod, bez klika
        pored mete. Svaka tacka (pokret + hover) mora da stane do poslednjeg klika minus FIND_TO_CLICK_SECONDS.
        """
        self._rect = rect
        self.hands.bounds = rect
        if attempt <= 1 and not getattr(job, "view_tried", False):
            self.trail = []
        target = job.target
        dys = self.memory.candidates(target.get("type") or "")
        cx, cy = rect.x + rect.w // 2, rect.y + rect.h // 2
        points = [self._inside(cx, cy + dy * rect.h) + (dy,) for dy in dys]
        first = min(max(attempt, 1) - 1, len(points) - 1)     # drugi pokusaj = malo pomereno
        if self.memory.hover_works() is False:
            x, y, dy = points[first]
            return x, y, dy, "guess"
        deadline = _last_click(job)
        until = None if deadline is None else deadline - FIND_TO_CLICK_SECONDS
        seen, tried = False, 0
        for x, y, dy in points[first:first + HOVER_POINTS]:
            x, y = self._jitter(x, y)   # R2.2d: klik (posle potvrde hoverom) ne ide uvek u isti piksel
            n0 = self.events.last_n()
            path = self._move_traced(x, y, overshoot=False, until=until)
            if path is None:
                if tried:
                    self.memory.hover_seen(seen)
                self._note("nema vremena da hover potvrdi metu (%d tacaka) - bez klika, radnju ubacuje mod" % tried)
                return Failure("nema vremena za hover", retry=False)
            tried += 1
            self._hover_wait()
            hovers = self.events.since(n0, "hover")
            seen = seen or bool(hovers)
            self._learn_focused(job, hovers, path, rect)
            if hovers and hovers[-1].get("target_id") == target.get("id"):
                self.memory.hover_seen(True)
                return x, y, dy, "hover"
        self.memory.hover_seen(seen)
        self._note("hover nije potvrdio metu ni u jednoj od %d tacaka - bez klika naslepo" % tried)
        return Failure("hover nije potvrdio metu")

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
        self.hands.move_to(gx, gy, overshoot=False, precise=False)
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
