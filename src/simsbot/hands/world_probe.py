"""Proba sveta (faza R, R2.1): kamera, klik na predmet, kruzni meni - pitanja i dokazi.

Cisti delovi (merenje kamere, tacke za hover, natpisi menija, izvestaj) i veza sa
modom (ModLink). Tok probe (WorldProbe) je dole; pokrece ga scripts/world_probe.py.

Mod u probi sam pauzira igru, belezi dogadjaje kuka (hover, meni, izbor, kamera) i
salje ih botu; bot salje numerisane naloge (start, focus, cancel, end). Ruke samo
klikcu i pomeraju mis; sta je igra stvarno primila zna mod.
"""

import threading
import time
from dataclasses import dataclass

import numpy as np

from . import screen
from ..strings import loc_text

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
        hit_text = "nema menija"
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

    def __init__(self, clock=time.monotonic, sleep=time.sleep) -> None:
        self.clock, self.sleep = clock, sleep
        self._lock = threading.Lock()
        self._state: dict = {}
        self._first_at: float | None = None
        self._reload_since: float | None = None
        self._events: list[dict] = []
        self._last_n = 0
        self._done: dict[int, dict] = {}
        self._command: dict | None = None
        self._cmd = 0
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
