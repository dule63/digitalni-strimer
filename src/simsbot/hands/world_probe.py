"""Proba sveta (faza R, R2.1): kamera, klik na predmet, kruzni meni - pitanja i dokazi.

Cisti delovi (merenje kamere, tacke za hover, natpisi menija, izvestaj) i veza sa
modom (ModLink). Tok probe (WorldProbe) je dole; pokrece ga scripts/world_probe.py.

Mod u probi sam pauzira igru, belezi dogadjaje kuka (hover, meni, izbor, kamera) i
salje ih botu; bot salje numerisane naloge (start, focus, cancel, end). Ruke samo
klikcu i pomeraju mis; sta je igra stvarno primila zna mod.
"""

import json
import logging
import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import screen
from .input import HandsStopped
from ..strings import loc_text

log = logging.getLogger(__name__)

CAMERA_WATCH_SECONDS = 3.0      # koliko se gleda kamera posle komande
FRAME_EVERY_SECONDS = 0.05
NOISE_FRAMES = 3                # slike pre komande, za sum mirne slike
MOVE_MIN_DIFF = 2.0             # srednja razlika sivog (0-255) ispod ovoga je mirno
MOVE_NOISE_FACTOR = 3.0
JUMP_MAX_SECONDS = 0.15
SMOOTH_MIN_SECONDS = 0.30
STILL_FRAMES_TO_SETTLE = 4
HOVER_DY = (0.0, -0.05, -0.10, -0.15, -0.20, 0.05)   # udeo visine prozora; minus = nagore
HOVER_DX = (0.0, -0.04, 0.04)                          # udeo sirine
# Mod u probi salje stanje na 0.5 s, pa hover stigne i do 0.5 s kasno (izmena: bilo 0.35).
HOVER_WAIT_SECONDS = 0.8
HOVER_PROBE_POINTS = 4          # toliko tacaka bez ijednog 'hover' = igra ne javlja hover
MENU_WAIT_SECONDS = 2.0
MENU_SETTLE_SECONDS = 0.6
SUBMENU_SETTLE_SECONDS = 0.5
SELECT_WAIT_SECONDS = 2.0
DONE_WAIT_SECONDS = 3.0
EDGE_OFFSETS_PX = (30, 10, 2)   # od dalje ka ivici
EDGE_HOLD_SECONDS = 1.5
EMPTY_DY = 0.30                 # rezerva za "klik u prazno": ispod sredine
CLOSE_METHODS = ("esc", "empty")  # naizmenicno po ciljevima
TARGET_ORDER = ("fridge", "bed", "toilet", "sim", "self")
TARGET_MAX_SECONDS = 45.0
RUN_MAX_SECONDS = 360.0
GAME_MENU_WORDS = ("Resume", "Options", "Save")  # bar dve = Esc je otvorio meni igre

HOVER_EDGE_PX = 60              # tacke za hover su uvucene ovoliko od ivice prozora
START_WAIT_SECONDS = 10.0       # prvi nalog: mod jos nije u rezimu probe, pa odgovara sporije
RELOAD_MOD_SECONDS = 5.0        # toliko posle prvog stanja bot trazi reload_mod
CLOSE_SETTLE_SECONDS = 0.5      # posle Esc-a / klika u prazno, pre pogleda
MAX_CATEGORY_DEPTH = 6


# ---------------------------------------------------------------- merenje kamere
def frame_diff(a: np.ndarray, b: np.ndarray) -> float:
    """Srednja apsolutna razlika sivog (0-255) dve slike, na svakom cetvrtom pikselu."""
    gray_a = a[::4, ::4, :3].astype(np.float32).mean(axis=2)
    gray_b = b[::4, ::4, :3].astype(np.float32).mean(axis=2)
    return float(np.abs(gray_a - gray_b).mean())


@dataclass
class Motion:
    kind: str            # still | jump | smooth | unclear
    seconds: float       # od prve do poslednje pokretne slike
    moving_frames: int
    noise: float
    peak: float


def motion(samples: list[tuple[float, float]], noise: float) -> Motion:
    """Da li se slika pomerala, i da li glatko ili skokom. samples: (vreme, razlika dve uzastopne slike)."""
    threshold = max(MOVE_MIN_DIFF, noise * MOVE_NOISE_FACTOR)
    peak = max((d for _, d in samples), default=0.0)
    moving = [t for t, d in samples if d > threshold]
    if not moving:
        return Motion("still", 0.0, 0, noise, peak)
    seconds = moving[-1] - moving[0]
    if seconds <= JUMP_MAX_SECONDS:
        kind = "jump"
    elif seconds >= SMOOTH_MIN_SECONDS and len(moving) >= 3:
        kind = "smooth"
    else:
        kind = "unclear"
    return Motion(kind, seconds, len(moving), noise, peak)


# ---------------------------------------------------------------- tacke za hover i klik
def hover_points(rect) -> list[tuple[float, float, int, int]]:
    """(dx, dy, x, y): prvo srednja kolona od sredine nagore pa nadole, pa leva, pa desna. Sve uvuceno HOVER_EDGE_PX."""
    cx, cy = rect.x + rect.w / 2, rect.y + rect.h / 2
    low_x, high_x = rect.x + HOVER_EDGE_PX, rect.x + rect.w - 1 - HOVER_EDGE_PX
    low_y, high_y = rect.y + HOVER_EDGE_PX, rect.y + rect.h - 1 - HOVER_EDGE_PX
    points = []
    for dx in HOVER_DX:
        for dy in HOVER_DY:
            x = int(round(min(max(cx + dx * rect.w, low_x), high_x)))
            y = int(round(min(max(cy + dy * rect.h, low_y), high_y)))
            points.append((dx, dy, x, y))
    return points


def best_point(points_hit: list) -> tuple[float, float, int, int] | None:
    """Pogodjena tacka najbliza sredini (prva po redu pri istoj udaljenosti)."""
    if not points_hit:
        return None
    best = min(points_hit, key=lambda p: abs(p[0]) + abs(p[1]))
    return best[0], best[1], best[2], best[3]


# ---------------------------------------------------------------- natpisi kruznog menija
@dataclass
class Label:
    text: str
    item_ids: list[int]
    category: str | None = None   # kljuc kategorije ako je natpis kategorija, inace None


def _category_key(item: dict) -> str | None:
    cat = item.get("cat")
    return None if cat in (None, "", 0, "0") else str(cat)


def _chain(menu: dict, key: str | None, strings) -> list[tuple[str, str | None]]:
    """Kategorije od najvise ka onoj u kojoj je stavka: [(kljuc, ime ili None)]."""
    categories = menu.get("categories") or {}
    chain, seen = [], set()
    while key is not None and key not in seen and len(chain) < MAX_CATEGORY_DEPTH:
        seen.add(key)
        info = categories.get(key) or {}
        chain.append((key, loc_text(info.get("name"), strings)))
        parent = info.get("parent")
        key = None if parent in (None, "", 0, "0") else str(parent)
    chain.reverse()
    return chain


def _name(item: dict, strings) -> str | None:
    return loc_text(item.get("name"), strings)


def menu_labels(menu: dict, strings) -> list[Label]:
    """Natpisi prvog nivoa menija: stavke bez kategorije i (jednom) najvisa kategorija ostalih."""
    labels: list[Label] = []
    by_text: dict[str, Label] = {}
    for item in menu.get("items") or []:
        chain = _chain(menu, _category_key(item), strings)
        if chain:
            key, text = chain[0]
            if not text:
                continue
            label = by_text.get(text)
            if label is None:
                label = by_text[text] = Label(text, [], key)
                labels.append(label)
            label.item_ids.append(item["id"])
        else:
            text = _name(item, strings)
            if text:
                labels.append(Label(text, [item["id"]], None))
    return labels


def submenu_labels(menu: dict, category: str, strings) -> list[Label]:
    """Natpisi unutar jedne kategorije: njene stavke i njene podkategorije."""
    category = str(category)
    labels: list[Label] = []
    by_text: dict[str, Label] = {}
    for item in menu.get("items") or []:
        chain = _chain(menu, _category_key(item), strings)
        keys = [key for key, _ in chain]
        if category not in keys:
            continue
        below = chain[keys.index(category) + 1:]
        if below:
            key, text = below[0]
            if not text:
                continue
            label = by_text.get(text)
            if label is None:
                label = by_text[text] = Label(text, [], key)
                labels.append(label)
            label.item_ids.append(item["id"])
        else:
            text = _name(item, strings)
            if text:
                labels.append(Label(text, [item["id"]], None))
    return labels


def choose_item(menu: dict, strings, inside_category: bool) -> tuple[list[str], dict] | None:
    """Sigurna stavka za probu: (put natpisa kroz meni, stavka sa servera) ili None.

    Stavka mora biti `safe`. inside_category: prvo kategorija "Friendly" (ako ima
    sigurnu stavku), pa prva kategorija sa sigurnom stavkom; inace prva sigurna
    stavka prvog nivoa, pa ona iz kategorije.
    """
    plain, grouped = [], []   # (put, stavka)
    for item in menu.get("items") or []:
        if not item.get("safe"):
            continue
        text = _name(item, strings)
        if not text:
            continue
        chain = _chain(menu, _category_key(item), strings)
        names = [name for _, name in chain]
        if any(not name for name in names):
            continue
        (grouped if chain else plain).append((names + [text], item))
    if inside_category and grouped:
        friendly = [entry for entry in grouped if entry[0][0].lower() == "friendly"]
        pool = friendly or grouped
        top = pool[0][0][0]
        # U izabranoj kategoriji ide stavka koja je najmanje duboko (manje klikova).
        return min((entry for entry in pool if entry[0][0] == top), key=lambda entry: len(entry[0]))
    if plain:
        return plain[0]
    if grouped:
        top = grouped[0][0][0]
        return min((entry for entry in grouped if entry[0][0] == top), key=lambda entry: len(entry[0]))
    return None


def label_hits(view, labels: list[Label]) -> dict[str, list]:
    """Za svaki natpis koji OCR nadje na ekranu: [x, y, skor, procitano] (mesto na ekranu)."""
    found: dict[str, list] = {}
    for label in labels:
        if label.text in found:
            continue
        matches = screen.find_text(view.lines, label.text)
        if matches:
            x, y = view.at(matches[0])
            found[label.text] = [x, y, round(matches[0].score, 2), matches[0].text]
    return found


# ---------------------------------------------------------------- izvestaj
def _ms(motion_row: dict | None) -> str:
    if not motion_row:
        return "-"
    kinds = {"smooth": "glatko", "jump": "skok", "still": "mirno", "unclear": "nejasno"}
    text = kinds.get(motion_row.get("kind"), str(motion_row.get("kind")))
    if motion_row.get("kind") in ("smooth", "jump", "unclear"):
        text += " %.2f" % motion_row.get("seconds", 0.0)
    return text


def _target_row(row: dict) -> list[str]:
    if not row.get("present", True):
        return [row["kind"], "nema na placu", "-", "-", "-", "-", "-", "-"]
    center = {True: "da", False: "ne", None: "?"}[row.get("center_hit")]
    best = row.get("best")
    best_text = "-" if not best else "%+.2f (%d)" % (best["dy"], best.get("dy_px", 0))
    click = row.get("click") or {}
    if not click:
        hit_text = "-"
    elif click.get("menu_event") is False:
        hit_text = "nema menija" + (" (%s)" % click["pick"]["type"] if click.get("pick") else "")
    else:
        pick = click.get("pick") or {}
        what = click.get("target") or "nista"
        hit_text = "%s %s sp.%s%s" % (what, pick.get("type", "?"), pick.get("level", "?"),
                                      "" if click.get("hit") else " (PROMASIO)")
    menu = row.get("menu") or {}
    menu_text = "-" if not menu else "%s / %s (s%s)" % (menu.get("server"), menu.get("found"), menu.get("scale", 1))
    choice = row.get("choice") or {}
    if not choice:
        choice_text = "-"
    elif not choice.get("path"):
        choice_text = choice.get("note", "-")
    else:
        choice_text = "\"%s\"" % " > ".join(choice["path"])
        if choice.get("queued"):
            choice_text += " u redu (%s), %s" % (choice.get("source"), "otkazano" if choice.get("cancelled") else "NIJE otkazano")
        else:
            choice_text += " " + choice.get("note", "nije u redu")
    close = row.get("close") or {}
    if close.get("note"):
        close_text = "%s: %s" % (close.get("method"), close["note"])
    else:
        close_text = "-" if not close else "%s: %s" % (close.get("method"), {True: "zatvoren", False: "OSTAO", None: "?"}[close.get("closed")])
    return [row["kind"], _ms(row.get("camera")), center, best_text, hit_text, menu_text, choice_text, close_text]


def summary_text(report: dict) -> str:
    """Kratak ASCII izvestaj za kontrolera (summary.txt)."""
    status = report.get("status", "NIJE POKRENUTO")
    reason = report.get("reason")
    first = "R2.1 proba sveta: %s" % status + (" (%s)" % reason if reason and status != "GOTOVO" else "")
    lines = [first]
    window = report.get("window")
    lines.append("vreme %s, trajanje %d s, prozor %s, mod features %s" % (
        report.get("time", "?"), report.get("seconds", 0), "%dx%d" % tuple(window[:2]) if window else "?",
        ",".join(report.get("features") or []) or "?"))
    if report.get("speed_before") is not None or report.get("speed_after") is not None:
        after = str(report.get("speed_after") or "?").lower()
        lines.append("igra: %s (pre probe %s); pokrenuto %d, otkazano %d" % (
            "pauzirana" if after == "paused" else "brzina " + after, report.get("speed_before", "?"),
            report.get("started", 0), report.get("cancelled", 0)))
    rows = [r for r in report.get("targets") or [] if r.get("present", True)]
    if rows:
        counts = {}
        for row in rows:
            kind = (row.get("camera") or {}).get("kind")
            counts[kind] = counts.get(kind, 0) + 1
        seconds = [r["camera"]["seconds"] for r in rows if (r.get("camera") or {}).get("kind") == "smooth"]
        span = " (%.2f-%.2f s)" % (min(seconds), max(seconds)) if seconds else ""
        lines.append("kamera: glatko %d/%d%s, skok %d/%d, mirno %d/%d; dogadjaji kamere od klijenta: %d" % (
            counts.get("smooth", 0), len(rows), span, counts.get("jump", 0), len(rows), counts.get("still", 0),
            len(rows), report.get("camera_events", 0)))
    edge = report.get("edge")
    if edge:
        parts = ["%s px %s" % (px, "mirno" if kind == "still" else "POMERA") for px, kind in edge.items()]
        margin = report.get("safe_margin_px")
        lines.append("ivica: %s -> EDGE_MARGIN_PX >= %s" % (", ".join(parts), margin if margin is not None else "?"))
    hover = report.get("hover_works")
    lines.append("hover (has_choices pri prelasku): %s" % {True: "DA", False: "NE", None: "nije proveren"}[hover])
    table = [["cilj", "kamera", "sredina", "najbolja dy (px)", "klik pogodio", "meni srv/OCR", "izbor", "zatvaranje"]]
    table += [_target_row(row) for row in report.get("targets") or []]
    widths = [max(len(r[i]) for r in table) for i in range(len(table[0]) - 1)]
    for row in table:
        lines.append(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row[:-1])) + " | " + row[-1])
    for row in report.get("targets") or []:
        names = row.get("menu_names")
        if names:
            lines.append("meni %s (server redom): %s" % (row["kind"], ", ".join(names)))
    notes = report.get("notes") or []
    if notes:
        lines.append("NAPOMENE:")
        lines.extend("- %s" % note for note in notes)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- veza sa modom
class ModLink:
    """Veza server (nit sa HTTP-om) <-> proba (druga nit): stanje, dogadjaji i nalozi modu."""

    def __init__(self, clock=time.monotonic, sleep=time.sleep, wall=time.time) -> None:
        self.clock, self.sleep = clock, sleep
        self._lock = threading.Lock()
        self._state: dict = {}
        self._first_at: float | None = None
        self._reload_since: float | None = None
        self._events: list[dict] = []
        self._last_n = 0
        self._done: dict[int, dict] = {}
        self._command: dict | None = None
        # Mod izvrsava samo nalog sa brojem vecim od svih koje je vec video (u ovoj igri). Brojevi zato
        # krecu od vremena pokretanja probe: druga proba u istoj igri nikad ne pocinje ispod prve.
        self._cmd = int(wall()) * 1000
        self._close: list = []

    # ---- nit servera
    def on_state(self, payload: dict) -> dict:
        state = payload.get("state") or {}
        now = self.clock()
        with self._lock:
            self._state = state
            if self._first_at is None:
                self._first_at = now
            if self._reload_since is None and "reload_mod" in (state.get("features") or []):
                self._reload_since = now
            world = state.get("world") or {}
            for event in world.get("events") or []:
                if event.get("n", 0) > self._last_n:
                    self._events.append(event)
                    self._last_n = event["n"]
            done = world.get("done")
            if done and done.get("cmd") is not None:
                self._done[done["cmd"]] = done
            reply = {"ok": True, "action": None, "want_options": False, "windows": True}
            if self._command is not None:
                reply["world"] = dict(self._command, seen=self._last_n)
            if self._reload_since is not None and now - self._reload_since <= RELOAD_MOD_SECONDS:
                reply["reload_mod"] = True
            if self._close:
                reply["window"] = {"id": self._close.pop(0), "response": "cancel"}
            return reply

    # ---- nit probe
    def state(self) -> dict:
        with self._lock:
            return self._state

    def connected_for(self) -> float:
        """Sekundi od prvog stanja iz igre (0 dok nijedno nije stiglo)."""
        with self._lock:
            return 0.0 if self._first_at is None else self.clock() - self._first_at

    def send(self, do: str, **fields) -> int:
        with self._lock:
            self._cmd += 1
            self._command = dict(fields, cmd=self._cmd, do=do)
            return self._cmd

    def wait_done(self, cmd: int, timeout: float) -> dict | None:
        deadline = self.clock() + timeout
        while True:
            with self._lock:
                done = self._done.get(cmd)
            if done is not None:
                return done
            if self.clock() >= deadline:
                return None
            self.sleep(0.05)

    def events(self, after: int = 0, what: str | None = None) -> list[dict]:
        with self._lock:
            return [e for e in self._events if e.get("n", 0) > after and (what is None or e.get("what") == what)]

    def last_n(self) -> int:
        with self._lock:
            return self._last_n

    def wait_event(self, what: str, after: int, timeout: float) -> dict | None:
        deadline = self.clock() + timeout
        while True:
            found = self.events(after, what)
            if found:
                return found[0]
            if self.clock() >= deadline:
                return None
            self.sleep(0.05)

    def close_window(self, window_id) -> None:
        with self._lock:
            if window_id not in self._close:
                self._close.append(window_id)


# ---------------------------------------------------------------- tok probe
class _Abort(Exception):
    """Proba staje: (status, razlog)."""

    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status, self.reason = status, reason


class WorldProbe:
    """Jedna proba sveta: ivica, pa za svaki cilj kamera, hover, klik, meni, izbor, zatvaranje.

    grab(region) daje sliku bez citanja teksta (region None = ceo prozor igre),
    refocus() vraca igru u prvi plan. Sva cekanja idu kroz hands.backend (u testu lazni sat).
    Jedini taster je Esc, i to samo dok je meni na ekranu.
    """

    def __init__(self, hands, eyes, grab, link, out_dir: Path, strings, refocus) -> None:
        self.hands, self.eyes, self.grab, self.link = hands, eyes, grab, link
        self.out, self.strings, self.refocus = Path(out_dir), strings, refocus
        self.rect: screen.Rect | None = None
        self.targets: dict[str, dict] = {}
        self.report: dict = {"status": "GOTOVO", "reason": None, "targets": [], "notes": []}
        self.hover_works: bool | None = None
        self._hover_points = 0
        self._open_menu: dict | None = None     # 'menu' dogadjaj koji je (verovatno) jos na ekranu
        self._open_labels: list[str] = []       # natpisi tog menija (i podmenija), za proveru na ekranu
        self._started_ids: set = set()
        self._cancelled = 0
        self._target_started = 0.0

    # ------------------------------------------------------------ pomocno
    def _now(self) -> float:
        return self.hands.backend.now()

    def _sleep(self, seconds: float) -> None:
        self.hands.backend.sleep(seconds)

    def _note(self, text: str) -> None:
        log.info("  %s", text)
        self.report["notes"].append(text)

    def _world(self) -> dict:
        return self.link.state().get("world") or {}

    def _png(self, name: str, image, marks: list[tuple[int, int]] | None = None) -> None:
        if image is not None:
            screen.save_png(self.out / name, image, [self._rel(x, y) for x, y in marks or ()])

    def _rel(self, x: int, y: int) -> tuple[int, int]:
        return x - self.rect.x, y - self.rect.y

    def _center(self) -> tuple[int, int]:
        return self.rect.x + self.rect.w // 2, self.rect.y + self.rect.h // 2

    def _target_over(self) -> bool:
        return self._now() - self._target_started > TARGET_MAX_SECONDS

    # ------------------------------------------------------------ tok
    def run(self, kinds=TARGET_ORDER, max_seconds: float = RUN_MAX_SECONDS) -> dict:
        kinds = list(kinds)
        started = self._now()
        deadline = started + max_seconds
        self.report["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.out.mkdir(parents=True, exist_ok=True)
        try:
            try:
                self._begin()
                self._unit(self._edge)
                for index, kind in enumerate(kinds):
                    if self._now() >= deadline:
                        self._note("vreme probe je isteklo (%d s) - preskoceno: %s" % (max_seconds, ", ".join(kinds[index:])))
                        break
                    self._unit(lambda index=index, kind=kind: self._target(index, kind))
            except _Abort as stop:
                self.report["status"], self.report["reason"] = stop.status, stop.reason
            except HandsStopped as exc:
                self.report["status"], self.report["reason"] = "PREKINUTO", str(exc)
            except KeyboardInterrupt:
                self.report["status"], self.report["reason"] = "PREKINUTO", "prekinuto sa tastature"
                raise
            except Exception as exc:
                log.exception("Greska u probi sveta")
                self.report["status"], self.report["reason"] = "PREKINUTO", "greska: %r" % (exc,)
        finally:
            self._finish(started)
        return self.report

    def _unit(self, work) -> None:
        """Jedan deo probe; ako igra nije u prvom planu, jednom je vrati napred pa ponovi deo."""
        for attempt in (0, 1):
            try:
                work()
                return
            except HandsStopped as exc:
                reason = str(exc)
                if "igrac" in reason:
                    raise _Abort("PREKINUTO", "igrac je uzeo mis")
                if "prvom planu" in reason and attempt == 0:
                    self._note("igra nije bila u prvom planu - vracam je napred i ponavljam")
                    if not self.refocus():
                        raise _Abort("PREKINUTO", "igra nije u prvom planu")
                    self._dismiss_open()
                    continue
                raise _Abort("PREKINUTO", reason)

    def _finish(self, started: float) -> None:
        report = self.report
        try:
            self._dismiss_open()
        except HandsStopped as exc:
            self._note("ciscenje menija nije uspelo: %s" % exc)
        except Exception:
            log.exception("Ciscenje menija nije uspelo")
        try:
            self._started_ids |= set(self._world().get("started") or [])
            cmd = self.link.send("end")
            if self.link.wait_done(cmd, DONE_WAIT_SECONDS) is None:
                self._note("mod nije potvrdio kraj probe (end)")
        except Exception:
            log.exception("Kraj probe (end) nije poslat")
        self.hands.release()
        report["seconds"] = int(self._now() - started)
        report["speed_after"] = self.link.state().get("speed")
        report["started"], report["cancelled"] = len(self._started_ids), self._cancelled
        report["hover_works"] = self.hover_works
        report["camera_events"] = len(self.link.events(what="camera"))
        if self.rect is not None:
            report["window"] = [self.rect.w, self.rect.h]
        try:
            (self.out / "world.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            (self.out / "summary.txt").write_text(summary_text(report), encoding="utf-8")
        except OSError:
            log.exception("Izvestaj nije upisan")

    def _begin(self) -> None:
        cmd = self.link.send("start")
        done = self.link.wait_done(cmd, START_WAIT_SECONDS)
        if done is None or not done.get("ok"):
            raise _Abort("NIJE POKRENUTO", "mod: %s" % ((done or {}).get("result") or "nema odgovora"))
        state = self.link.state()
        world = state.get("world") or {}
        self.report["features"] = state.get("features")
        self.report["speed_before"] = world.get("speed_before")
        self.targets = {t["kind"]: t for t in world.get("targets") or []}
        try:
            view = self.eyes.look()
        except HandsStopped as exc:
            raise _Abort("NIJE POKRENUTO", str(exc))
        self.rect = view.rect
        self.hands.bounds = view.rect
        self._png("00-start.png", view.image)

    # ------------------------------------------------------------ kamera
    def _frames(self, region, seconds: float) -> tuple[list[tuple[float, float]], object]:
        """Slike na FRAME_EVERY_SECONDS tokom `seconds`: [(vreme, razlika od prethodne)] i poslednja slika."""
        previous = self.grab(region)
        began = self._now()
        samples = []
        while True:
            self._sleep(FRAME_EVERY_SECONDS)
            frame = self.grab(region)
            elapsed = self._now() - began
            samples.append((elapsed, frame_diff(previous, frame)))
            previous = frame
            if elapsed >= seconds:
                return samples, frame

    def _noise(self, region) -> float:
        """Razlika dve uzastopne slike mirnog prizora (sum slike)."""
        frames = [self.grab(region)]
        for _ in range(NOISE_FRAMES - 1):
            self._sleep(FRAME_EVERY_SECONDS)
            frames.append(self.grab(region))
        diffs = [frame_diff(a, b) for a, b in zip(frames, frames[1:])]
        return sum(diffs) / len(diffs)

    def _focus(self, target: dict) -> dict:
        """Kamera na cilj: salje nalog i gleda ceo prozor dok se ne smiri. Vraca merenje i slike."""
        noise = self._noise(None)
        threshold = max(MOVE_MIN_DIFF, noise * MOVE_NOISE_FACTOR)
        first = self.grab(None)
        n0 = self.link.last_n()
        cmd = self.link.send("focus", target=target["id"])
        began = self._now()
        previous, samples, moved, still = first, [], False, 0
        while True:
            self._sleep(FRAME_EVERY_SECONDS)
            frame = self.grab(None)
            elapsed = self._now() - began
            diff = frame_diff(previous, frame)
            previous = frame
            samples.append((elapsed, diff))
            if diff > threshold:
                moved, still = True, 0
            else:
                still += 1
            if elapsed >= CAMERA_WATCH_SECONDS or (moved and still >= STILL_FRAMES_TO_SETTLE):
                break
        done = self.link.wait_done(cmd, DONE_WAIT_SECONDS) or {}
        return {"motion": motion(samples, noise), "first": first, "last": frame, "n0": n0, "done": done}

    def _camera(self, nn: str, target: dict, row: dict) -> None:
        result = self._focus(target)
        measured, done = result["motion"], result["done"]
        self._sleep(0.5)    # mod javlja dogadjaje do pola sekunde kasno
        events = self.link.events(result["n0"], "camera")
        camera = {"kind": measured.kind, "seconds": round(measured.seconds, 2), "moving_frames": measured.moving_frames,
                  "noise": round(measured.noise, 2), "peak": round(measured.peak, 1), "ok": bool(done.get("ok")),
                  "how": done.get("result"), "events": len(events)}
        if events:
            last = events[-1].get("target")
            camera["last_target"] = last
            if last and target.get("pos"):
                camera["distance"] = round(math.dist(last, target["pos"]), 1)
        row["camera"] = camera
        if not done.get("ok"):
            self._note("%s: kamera - mod kaze: %s" % (target["kind"], done.get("result") or "nema odgovora"))
        self._png("%s-%s-cam-first.png" % (nn, target["kind"]), result["first"])
        self._png("%s-%s-cam-last.png" % (nn, target["kind"]), result["last"])

    # ------------------------------------------------------------ ivica
    def _edge(self) -> None:
        me = self.targets.get("self")
        if me is None:
            self._note("ivica preskocena: aktivni Sim nije medju ciljevima")
            return
        rect = self.rect
        cx, cy = self._center()
        region = screen.Rect(rect.x + rect.w // 4, rect.y + rect.h // 4, rect.w // 2, rect.h // 2)
        self.hands.move_to(cx, cy, overshoot=False)
        self._focus(me)
        noise = self._noise(region)
        edge, moved = {}, []
        for offset in EDGE_OFFSETS_PX:
            self.hands.move_to(rect.x + rect.w - 1 - offset, rect.y + rect.h // 2, overshoot=False)
            samples, last = self._frames(region, EDGE_HOLD_SECONDS)
            measured = motion(samples, noise)
            edge[str(offset)] = measured.kind
            self._png("00-edge-%d.png" % offset, last)
            self.hands.move_to(cx, cy, overshoot=False)
            if measured.kind != "still":
                moved.append(offset)
                self._focus(me)
        self.report["edge"] = edge
        safe = [o for o in EDGE_OFFSETS_PX if o not in moved and all(o > m for m in moved)]
        self.report["safe_margin_px"] = min(safe) if safe else ">%d" % max(EDGE_OFFSETS_PX)

    # ------------------------------------------------------------ cilj
    def _target(self, index: int, kind: str) -> None:
        nn = "%02d" % (index + 1)
        row = self._fresh_row(kind)
        target = self.targets.get(kind)
        if target is None:
            row["present"] = False
            self._note("%s: nema na placu" % kind)
            return
        log.info("CILJ %s: %s (%s)", kind, target.get("name"), target.get("id"))
        row["present"] = True
        row["id"], row["name"] = target["id"], target.get("name")
        self._target_started = self._now()
        self._camera(nn, target, row)
        results = self._hover(nn, target, row)
        point, pre = self._click_point(target, row)
        event = self._click(nn, target, row, point, pre)
        labels, hits, scale = self._read_menu(nn, row, event, point) if event else ([], {}, 1)
        if event and row["click"]["hit"]:
            self._choose(nn, kind, row, event, labels, hits, scale)
        self._close(nn, index, target, row, event, hits, point, results)

    def _fresh_row(self, kind: str) -> dict:
        for row in self.report["targets"]:
            if row["kind"] == kind:
                row.clear()
                row["kind"] = kind
                return row
        row = {"kind": kind}
        self.report["targets"].append(row)
        return row

    # ------------------------------------------------------------ hover
    def _hover(self, nn: str, target: dict, row: dict) -> list[dict]:
        if self.hover_works is False:
            return []
        points = hover_points(self.rect)
        middle = [p for p in points if p[0] == 0.0]
        sides = [p for p in points if p[0] != 0.0]
        results, hits = [], []
        for number, (dx, dy, x, y) in enumerate(middle + sides):
            if number >= len(middle) and hits:
                break    # srednja kolona je dala tacke: strane ne trebaju (vreme)
            if self._now() - self._target_started > TARGET_MAX_SECONDS / 2:
                self._note("%s: hover prekinut (vreme)" % target["kind"])
                break
            n0 = self.link.last_n()
            self.hands.move_to(x, y, overshoot=False)
            self._sleep(HOVER_WAIT_SECONDS)
            events = self.link.events(n0, "hover")
            result = {"dx": dx, "dy": dy, "x": x, "y": y, "event": bool(events), "target_id": None, "target": None, "pick": None}
            if events:
                last = events[-1]
                self.hover_works = True
                result.update(target_id=last.get("target_id"), target=last.get("target"), pick=last.get("pick"),
                              interactable=last.get("interactable"))
            results.append(result)
            self._hover_points += 1
            if result["target_id"] == target["id"]:
                hits.append((dx, dy, x, y))
            if self.hover_works is None and self._hover_points >= HOVER_PROBE_POINTS:
                self.hover_works = False
                self._note("igra ne javlja hover (nijedan 'hover' dogadjaj na %d tacaka)" % HOVER_PROBE_POINTS)
                break
        row["hover"] = results
        row["hover_hits"] = len(hits)
        if self.hover_works:
            center = next((r for r in results if r["dx"] == 0.0 and r["dy"] == 0.0), None)
            row["center_hit"] = None if center is None else center["target_id"] == target["id"]
        if results:
            self._png("%s-%s-hover.png" % (nn, target["kind"]), self.grab(None), [(h[2], h[3]) for h in hits])
        best = best_point(hits)
        if best is not None:
            row["best"] = {"dx": best[0], "dy": best[1], "x": best[2], "y": best[3], "dy_px": best[3] - self._center()[1]}
        return results

    # ------------------------------------------------------------ tacka klika
    def _click_point(self, target: dict, row: dict) -> tuple[tuple[int, int], dict | None]:
        """(tacka, 'menu' dogadjaj ako je trazenje klikom vec otvorilo pravi meni)."""
        best = row.get("best")
        if best is not None:
            return (best["x"], best["y"]), None
        cx, cy = self._center()
        if self.hover_works is False:
            for dx, dy, x, y in [p for p in hover_points(self.rect) if p[0] == 0.0][:5]:
                n0 = self.link.last_n()
                self.hands.click(x, y)
                event = self.link.wait_event("menu", n0, MENU_WAIT_SECONDS)
                hit = event is not None and event.get("target_id") == target["id"]
                if dy == 0.0:
                    row["center_hit"] = hit
                if event is None:
                    continue
                self._remember_menu(event)
                if hit:
                    row["best"] = {"dx": dx, "dy": dy, "x": x, "y": y, "dy_px": y - cy, "by": "klik"}
                    return (x, y), event
                self._esc_and_verify(event, "pogresan meni (%s)" % ((event.get("pick") or {}).get("type") or "?"))
            self._note("%s: trazenje klikom nije nasao cilj u 5 klikova" % target["kind"])
        return (cx, cy), None

    # ------------------------------------------------------------ klik
    def _click(self, nn: str, target: dict, row: dict, point: tuple[int, int], pre: dict | None) -> dict | None:
        event = pre
        if event is None:
            n0 = self.link.last_n()
            self.hands.click(*point)
            event = self.link.wait_event("menu", n0, MENU_WAIT_SECONDS)
        click = {"x": point[0], "y": point[1], "menu_event": event is not None, "hit": False}
        if event is None:
            seen = next((r for r in row.get("hover") or [] if (r["x"], r["y"]) == point and r.get("event")), None)
            if seen is not None:    # bez menija: bar hover kaze sta je tu (npr. PICK_WALL)
                click.update(target_id=seen["target_id"], target=seen["target"], pick=seen["pick"])
        else:
            self._remember_menu(event)
            click.update(target_id=event.get("target_id"), target=event.get("target"), pick=event.get("pick"),
                         hit=event.get("target_id") == target["id"])
        row["click"] = click
        self._png("%s-%s-click.png" % (nn, target["kind"]), self.grab(None), [point])
        if event is None:
            self._note("%s: klik (%d, %d) nije dao kruzni meni%s" % (
                target["kind"], point[0], point[1], " (%s)" % click["pick"]["type"] if click.get("pick") else ""))
        elif not click["hit"]:
            self._note("%s: klik je pogodio %s (%s), a ne cilj" % (
                target["kind"], click.get("target") or "nista", (click.get("pick") or {}).get("type")))
        return event

    def _remember_menu(self, event: dict) -> None:
        self._open_menu = event
        self._open_labels = [label.text for label in menu_labels(event, self.strings)]

    # ------------------------------------------------------------ meni
    def _read_menu(self, nn: str, row: dict, event: dict, point: tuple[int, int]):
        kind = row["kind"]
        labels = menu_labels(event, self.strings)
        self._sleep(MENU_SETTLE_SECONDS)
        view = self.eyes.look(1)
        hits = label_hits(view, labels)
        scale = 1
        if labels and len(hits) * 2 < len(labels):
            better_view = self.eyes.look(2)
            better = label_hits(better_view, labels)
            if len(better) > len(hits):
                view, hits, scale = better_view, better, 2
        row["menu"] = {"server": event.get("count", len(event.get("items") or [])), "labels": len(labels),
                       "found": len(hits), "scale": scale}
        names = [self._item_text(event, item) for item in event.get("items") or []]
        row["menu_names"] = names[:14] + (["..."] if len(names) > 14 else [])
        self._png("%s-%s-menu.png" % (nn, kind), view.image, [(h[0], h[1]) for h in hits.values()])
        spots = [(h[0] - point[0], h[1] - point[1]) for h in hits.values()]
        detail = {"items": names, "labels": [vars(label) for label in labels], "found": hits, "scale": scale,
                  "click": list(point), "pick": event.get("pick"), "categories": event.get("categories"),
                  "corners": None if not spots else {"left": min(s[0] for s in spots), "right": max(s[0] for s in spots),
                                                      "top": min(s[1] for s in spots), "bottom": max(s[1] for s in spots)}}
        (self.out / ("%s-%s-menu.json" % (nn, kind))).write_text(
            json.dumps(detail, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return labels, hits, scale

    def _item_text(self, menu: dict, item: dict) -> str:
        text = loc_text(item.get("name"), self.strings) or "?%s" % (item.get("name") or {}).get("key", "")
        cat = _category_key(item)
        if cat:
            text += " [%s]" % (loc_text(((menu.get("categories") or {}).get(cat) or {}).get("name"), self.strings) or cat)
        return text

    # ------------------------------------------------------------ izbor
    def _choose(self, nn: str, kind: str, row: dict, event: dict, labels: list[Label], hits: dict, scale: int) -> None:
        chosen = choose_item(event, self.strings, inside_category=(kind == "sim"))
        if chosen is None:
            row["choice"] = {"note": "nema sigurne stavke u meniju"}
            return
        path, item = chosen
        choice = row["choice"] = {"path": path, "item_id": item["id"], "aff": item.get("aff")}
        before = set(self._world().get("started") or [])
        current = labels
        n0 = self.link.last_n()
        for depth, text in enumerate(path):
            if depth == 0:
                found = hits.get(text)
                spot = (found[0], found[1]) if found else None
            else:
                self._sleep(SUBMENU_SETTLE_SECONDS)
                view = self.eyes.look(scale)
                matches = screen.find_text(view.lines, text)
                spot = view.at(matches[0]) if matches else None
            if spot is None:
                choice["note"] = "natpis \"%s\" nije nadjen na ekranu" % text
                choice["closed_by_esc"] = self._esc_and_verify(event, "natpis nije nadjen")
                self._note("%s: %s" % (kind, choice["note"]))
                return
            last = depth == len(path) - 1
            if last:
                n0 = self.link.last_n()
            self.hands.click(*spot)
            if not last:
                label = next((l for l in current if l.text == text), None)
                current = submenu_labels(event, label.category, self.strings) if label and label.category else []
                self._open_labels = [l.text for l in current]
        self._open_menu, self._open_labels = None, []
        select = self.link.wait_event("select", n0, SELECT_WAIT_SECONDS)
        choice["select"] = select is not None
        choice["select_match"] = bool(select) and select.get("choice_id") == item["id"]
        choice["select_ok"] = bool(select) and bool(select.get("ok"))
        new_id, queue_row = self._wait_started(before)
        if new_id is None:
            choice["queued"] = False
            choice["note"] = "nije u redu radnji"
        else:
            self._started_ids.add(new_id)
            choice.update(queued=True, source=queue_row.get("source"), queue_name=queue_row.get("name"), queue_id=new_id)
            self._png("%s-%s-queued.png" % (nn, kind), self.grab(None))
            choice["cancelled"] = self._cancel(new_id)
        self._close_game_window(kind, choice)

    def _wait_started(self, before: set) -> tuple[int | None, dict]:
        deadline = self._now() + SELECT_WAIT_SECONDS
        while True:
            world = self._world()
            new = [i for i in world.get("started") or [] if i not in before]
            if new:
                return new[0], next((r for r in world.get("queue") or [] if r.get("id") == new[0]), {})
            if self._now() >= deadline:
                return None, {}
            self._sleep(0.25)

    def _cancel(self, interaction_id) -> bool:
        cmd = self.link.send("cancel", id=interaction_id)
        self.link.wait_done(cmd, DONE_WAIT_SECONDS)
        deadline = self._now() + SELECT_WAIT_SECONDS
        while True:
            if all(r.get("id") != interaction_id for r in self._world().get("queue") or []):
                self._cancelled += 1
                return True
            if self._now() >= deadline:
                self._note("radnja %s nije skinuta iz reda posle otkazivanja" % interaction_id)
                return False
            self._sleep(0.25)

    def _close_game_window(self, kind: str, choice: dict) -> None:
        window = self.link.state().get("window")
        if not window:
            return
        self.link.close_window(window.get("id"))
        choice["window"] = window.get("type") or True
        self._note("%s: izbor je otvorio prozor igre (%s) - zatvoren sa cancel" % (kind, window.get("type", "?")))
        deadline = self._now() + SELECT_WAIT_SECONDS
        while self.link.state().get("window") and self._now() < deadline:
            self._sleep(0.25)

    # ------------------------------------------------------------ zatvaranje
    def _visible(self, view, texts) -> list[str]:
        return [text for text in texts if screen.find_text(view.lines, text)]

    def _esc_and_verify(self, event: dict, why: str) -> bool:
        """Esc dok je meni na ekranu; proverava da je nestao. Nikad drugi Esc (taj bi otvorio meni igre)."""
        texts = {label.text for label in menu_labels(event, self.strings)} | set(self._open_labels)
        self.hands.press("esc")
        self._sleep(CLOSE_SETTLE_SECONDS)
        visible = self._visible(self.eyes.look(1), texts)
        if visible:
            self._sleep(CLOSE_SETTLE_SECONDS)
            visible = self._visible(self.eyes.look(1), texts)
        if visible:
            self._note("Esc nije zatvorio meni (%s)" % why)
            return False
        self._open_menu, self._open_labels = None, []
        return True

    def _dismiss_open(self) -> None:
        """Ako je meni mozda ostao otvoren i vidi se na ekranu - jedan Esc."""
        if not self._open_labels or self.rect is None:
            return
        if self._visible(self.eyes.look(1), self._open_labels):
            self.hands.press("esc")
            self._note("meni je ostao otvoren - zatvoren Esc-om")
        self._open_menu, self._open_labels = None, []

    def _close(self, nn: str, index: int, target: dict, row: dict, event: dict | None, hits: dict,
               point: tuple[int, int], results: list[dict]) -> None:
        kind = target["kind"]
        method = CLOSE_METHODS[index % 2]
        close = row["close"] = {"method": method, "closed": None, "new_menu": False}
        menu, shown = self._open_menu, hits
        if menu is None:
            if event is None or self._target_over():
                close["note"] = "nije bilo menija"
                return
            n0 = self.link.last_n()
            self.hands.click(*point)
            menu = self.link.wait_event("menu", n0, MENU_WAIT_SECONDS)
            if menu is None:
                close["note"] = "ponovni klik nije dao meni"
                return
            self._remember_menu(menu)
            self._sleep(MENU_SETTLE_SECONDS)
            shown = label_hits(self.eyes.look(1), menu_labels(menu, self.strings))
        known = list(shown)
        labels = menu_labels(menu, self.strings)
        before = self.link.last_n()
        started_before = set(self._world().get("started") or [])
        if method == "esc":
            self.hands.press("esc")
        else:
            spot = self._empty_spot(results, [(h[0], h[1]) for h in shown.values()])
            close["empty_at"] = list(spot)
            self.hands.click(*spot)
        self._sleep(CLOSE_SETTLE_SECONDS)
        view = self.eyes.look(1)
        visible = label_hits(view, labels)
        if known:
            close["closed"] = not any(text in visible for text in known)
        again = self.link.wait_event("menu", before, 0.4)
        if again is not None:
            close["new_menu"] = True
            names = [self._item_text(again, item) for item in (again.get("items") or [])[:4]]
            self._note("%s: posle zatvaranja (%s) otvorio se nov meni: %s" % (kind, method, ", ".join(names) or "?"))
            self._remember_menu(again)
            self._esc_and_verify(again, "nov meni posle zatvaranja")
        elif close["closed"] or not known:
            self._open_menu, self._open_labels = None, []
        if self.link.events(before, "select"):
            self._note("%s: zatvaranje (%s) je izabralo radnju" % (kind, method))
            for new in [i for i in self._world().get("started") or [] if i not in started_before]:
                self._started_ids.add(new)
                self._cancel(new)
        words = self._visible(view, GAME_MENU_WORDS)
        if len(words) >= 2:
            self.hands.press("esc")
            close["game_menu"] = True
            self._note("%s: Esc je otvorio meni igre (%s) - drugi Esc ga zatvara" % (kind, ", ".join(words)))
        self._png("%s-%s-close.png" % (nn, kind), view.image)

    def _empty_spot(self, results: list[dict], avoid: list[tuple[int, int]]) -> tuple[int, int]:
        """Prazno mesto: tacka hovera bez mete ili sa podom/terenom (ne preko natpisa menija), inace ispod sredine."""
        def clear(x: int, y: int) -> bool:
            return all(abs(x - ax) > 160 or abs(y - ay) > 30 for ax, ay in avoid)

        for result in results:
            empty = result.get("event") and (result["target_id"] is None
                                             or (result.get("pick") or {}).get("type") in ("PICK_FLOOR", "PICK_TERRAIN"))
            if empty and clear(result["x"], result["y"]):
                return result["x"], result["y"]
        cx, cy = self._center()
        return cx, min(cy + int(EMPTY_DY * self.rect.h), self.rect.y + self.rect.h - 1 - HOVER_EDGE_PX)
