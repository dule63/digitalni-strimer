"""Prozor koji prekrije ekran i zaustavi igru: ruke ga zatvore kao igrac - X, dugme, stikla.

Proba 30.11. 14:35: "Ervin Rogers Aged Up!" je stajao 71 s. Mod je na njega odgovorio, ali je prozor ostao na
ekranu, a naslov (po kome je radio run_close_stale) nije prepoznat. Zato se ovde ne gleda naslov, nego slika:
dok stoji prozor, igra zatamni ekran i ostavi tamnocrven okvir. X i stikla se traze po izgledu
(assets/blocker.npz, isecci sa pravih snimaka), dugmad po natpisu. Ako nista ne pomogne, slika prozora igre ide
Claude-u (isti kljuc kao LUMI) koji kaze gde treba kliknuti; tek na kraju ide Esc.
"""

import base64
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Callable

import numpy as np

from . import screen
from . import win
from .input import KEYS, Hands, HandsStopped
from .windows import Outcome

log = logging.getLogger(__name__)

ASSETS = Path(__file__).resolve().parent / "assets" / "blocker.npz"
BASE_HEIGHT = 1200          # isecci su sa ekrana ove visine
MIN_SCORE = 0.75            # X i stikla: koliko isecak mora da lici
MIN_LIGHT = 120             # dugmad prozora su svetla; HUD iza prozora je zatamnjen
SETTLE_SECONDS = 1.2        # igra zatvara prozor uz animaciju
STILL_SECONDS = 0.6         # kursor koji se posle skoka ovoliko ne mice nije igracev (uzela ga je igra)
MAX_VISION_STEPS = 4        # npr. prvo osobina, pa stikla
VISION_WIDTH = 960
# Redom: prvo ono sto samo zatvara. Cela linija mora da bude bas ovo.
BUTTONS = ("close", "cancel", "not now", "later", "no", "ok", "done", "continue", "confirm", "accept")

VISION_PROMPT = """This is a screenshot ({w}x{h}) of The Sims 4. The game is stuck because a dialog window may be covering it.
Find the ONE next click that gets this dialog closed: the X, a check mark, or a button like OK or Cancel.
If the check mark is greyed out because something must be chosen first, click a valid choice instead.
If there is no dialog (normal game view, the main menu, the pause menu, build mode, Create-a-Sim), answer none.
Never choose anything that quits, saves, deletes, buys or leaves the game.
Already tried without success, as (x, y): {tried}.
Answer only JSON: {{"found": true, "x": 0, "y": 0}} or {{"found": false}}."""


# ---------------------------------------------------------------- slika
def is_blocked(image: np.ndarray) -> bool:
    """Igra stoji pod prozorom: okvir ekrana je na obe strane isti i tamnocrven (na pauzi bez prozora je svetao)."""
    height, width = image.shape[:2]
    rows = [int(height * part) for part in (0.3, 0.5, 0.7)]
    edges = np.array([image[y, x, :3] for y in rows for x in (2, width - 3)], dtype=int)
    if np.abs(edges[::2] - edges[1::2]).max() > 8:   # leva i desna ivica u istom redu
        return False
    blue, green, red = edges.mean(axis=0)
    return bool(red - green >= 20 and blue - green >= 10 and red < 110)


def _gray(image: np.ndarray) -> np.ndarray:
    """Siva slika svedena na visinu BASE_HEIGHT, pa upola manja (trazenje je brze, slova se ne vide)."""
    gray = image[:, :, :3].mean(axis=2).astype(np.float32)
    if gray.shape[0] != BASE_HEIGHT:
        scale = BASE_HEIGHT / gray.shape[0]
        ys = np.minimum((np.arange(BASE_HEIGHT) / scale).astype(int), gray.shape[0] - 1)
        xs = np.minimum((np.arange(int(gray.shape[1] * scale)) / scale).astype(int), gray.shape[1] - 1)
        gray = gray[ys][:, xs]
    h, w = gray.shape[0] // 2 * 2, gray.shape[1] // 2 * 2
    return gray[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))


def _window_sums(values: np.ndarray, h: int, w: int) -> np.ndarray:
    total = np.pad(values, ((1, 0), (1, 0))).astype(np.float64).cumsum(axis=0).cumsum(axis=1)
    return total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w]


def _find(gray: np.ndarray, template: np.ndarray) -> tuple[float, int, int] | None:
    """Najbolje mesto isecka na slici: (skor, x, y sredine u pikselima _gray) ili None. Znak nije bitan (belo na zelenom)."""
    th, tw = template.shape
    if gray.shape[0] < th or gray.shape[1] < tw:
        return None
    pattern = (template - template.mean()).astype(np.float64)
    norm = np.sqrt((pattern ** 2).sum())
    shape = (gray.shape[0] + th, gray.shape[1] + tw)
    product = np.fft.irfft2(np.fft.rfft2(gray, shape) * np.fft.rfft2(pattern[::-1, ::-1], shape), shape)
    product = product[th - 1:gray.shape[0], tw - 1:gray.shape[1]]
    sums, squares = _window_sums(gray, th, tw), _window_sums(gray.astype(np.float64) ** 2, th, tw)
    n = th * tw
    spread = np.sqrt(np.maximum(squares - sums ** 2 / n, 0))
    score = np.where((spread / np.sqrt(n) > 12) & (sums / n > MIN_LIGHT), np.abs(product) / (norm * spread + 1e-6), 0)
    y, x = np.unravel_index(int(score.argmax()), score.shape)
    return float(score[y, x]), int(x) + tw // 2, int(y) + th // 2


_templates: dict | None = None


def _load_templates() -> None:
    global _templates
    if _templates is None:
        with np.load(ASSETS) as data:
            _templates = {key: data[key] for key in data.files}


def find_icon(image: np.ndarray, name: str) -> tuple[int, int] | None:
    """Sredina ikonice 'x' ili 'check' u pikselima slike, ili None."""
    _load_templates()
    found = _find(_gray(image), _templates[name])
    if found is None or found[0] < MIN_SCORE:
        return None
    scale = image.shape[0] / BASE_HEIGHT * 2
    return int(found[1] * scale), int(found[2] * scale)


def find_button(image: np.ndarray, lines: list[screen.Line]) -> tuple[int, int] | None:
    """Dugme sa natpisom iz BUTTONS (cela linija) na svetloj podlozi, ili None."""
    for want in BUTTONS:
        for line in lines:
            if screen.normalize(line.text) != want:
                continue
            x, y, w, h = line.box
            spot = image[max(0, int(y)):int(y + h) + 1, max(0, int(x)):int(x + w) + 1, :3]
            if spot.size and np.percentile(spot, 75) > 170:
                return int(x + w / 2), int(y + h / 2)
    return None


# Komande igre na ekranu 1920x1200: cekic (gore desno) i objektiv kod brzine - (x, y, sirina, visina).
HUD_BOXES = {"wrench": (1382, 8, 46, 40), "lens": (1030, 1118, 38, 38)}
HUD_SCORE = 0.85
HUD_LIGHT = 200   # zatamnjen ekran ima iste ikonice, ali im najsvetlija tacka ne prelazi 100


def hud_visible(image: np.ndarray) -> bool:
    """Vide se obicne komande igre, dakle preko ekrana nema prozora (obavestenje gore desno nije prozor).

    Mereno 30.11. na 193 snimka: obicna igra 0.91-1.00, fotoaparat ispod 0.2. Bez ove provere je Claude na 3 od 15
    slika obicne igre hteo da klikne na X obavestenja. Na drugoj rezoluciji odgovor je True (ne dira se nista).
    """
    if image.shape[:2] != (BASE_HEIGHT, 1920):
        return True
    _load_templates()
    for name, (x, y, w, h) in HUD_BOXES.items():
        want = _templates[name].astype(np.float32)
        want = want - want.mean()
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                part = image[y + dy:y + dy + h, x + dx:x + dx + w, :3].mean(axis=2)
                if part.shape != want.shape or part.max() < HUD_LIGHT:
                    continue
                got = part - part.mean()
                if got.std() < 10:
                    continue   # jednobojno (npr. druga aplikacija): nema ikonice
                if (got * want).sum() >= HUD_SCORE * np.sqrt((got ** 2).sum() * (want ** 2).sum()):
                    return True
    return False


# ---------------------------------------------------------------- Claude gleda sliku
class Vision:
    """Pita Claude-a gde se klikne. Zove se samo kad igra stoji, a X, dugme i stikla nisu pomogli."""

    def __init__(self, client, model: str) -> None:
        self.client, self.model = client, model

    def __call__(self, image: np.ndarray, tried: list[tuple[int, int]]) -> tuple[int, int] | None:
        step = max(1, round(image.shape[1] / VISION_WIDTH))
        h, w = image.shape[0] // step * step, image.shape[1] // step * step
        small = image[:h, :w].reshape(h // step, step, w // step, step, 4).mean(axis=(1, 3)).astype(np.uint8)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            screen.save_png(path, small)
            data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
        prompt = VISION_PROMPT.format(w=small.shape[1], h=small.shape[0],
                                      tried=[(x // step, y // step) for x, y in tried] or "nothing")
        try:
            response = self.client.messages.create(
                model=self.model, max_tokens=300, thinking={"type": "disabled"},
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}},
                    {"type": "text", "text": prompt}]}])
            text = "".join(getattr(block, "text", "") for block in response.content)
            found = re.search(r"\{[^{}]*\}", text, re.S)
            if found is None:
                log.info("Claude nije dao koordinate: %s", text[:120])
                return None
            answer = json.loads(found.group(0))
            if not answer.get("found"):
                return None
            x, y = int(answer["x"]) * step, int(answer["y"]) * step
        except Exception as exc:
            log.warning("Slika zaglavljenog prozora nije procitana: %s", exc)
            return None
        return (x, y) if 0 <= x < image.shape[1] and 0 <= y < image.shape[0] else None


# ---------------------------------------------------------------- zatvaranje
def _cursor_taken(hands: Hands) -> bool:
    """Ruke su stale jer je kursor skocio, a sad miruje: pomerila ga je igra (fotoaparat), a ne igrac."""
    at = hands.backend.cursor()
    for _ in range(6):
        hands.backend.sleep(STILL_SECONDS / 6)
        if hands.backend.cursor() != at:
            return False
    return True


def _force_esc(hands: Hands) -> bool:
    """Esc i kad ruke misle da igrac drzi mis. Samo dok je igra u prvom planu i prekidac nije ukljucen."""
    if hands.operator_hold or not win.is_game_exe(hands.backend.foreground_exe()):
        return False
    scan, extended = KEYS["esc"]
    hands.backend.key(scan, True, extended)
    hands.backend.sleep(0.07)
    hands.backend.key(scan, False, extended)
    hands.backend.sleep(SETTLE_SECONDS)
    return True


def run_unblock(hands: Hands, eyes, vision: Callable | None = None, out_dir: Path | None = None,
                tag: str = "", delay: float = 0.0) -> Outcome:
    """Nit ruku: zatvori prozor koji drzi igru. Uvek vraca ishod; 'nema prozora' = nema sta da se zatvori.

    vision se pita i kad ekran nije zatamnjen (neki prozori ga ne zatamne): tada je njegovo 'none' kraj.
    """
    tried: list[tuple[int, int]] = []
    steps: list[str] = []

    def look():
        view = eyes.look(1)
        if out_dir is not None:
            try:
                screen.save_png(Path(out_dir) / ("stoji-%s-%d.png" % (tag, len(steps))), view.image, tried[-1:])
            except OSError:
                log.exception("Slika zaglavljenog prozora nije sacuvana.")
        return view

    def click(view, spot: tuple[int, int], what: str):
        tried.append(spot)
        steps.append("%s %s" % (what, spot))
        hands.bounds = view.rect
        hands.click(view.rect.x + spot[0], view.rect.y + spot[1])
        hands.backend.sleep(SETTLE_SECONDS)
        return look()

    def closed(view) -> bool:
        # Zatamnjen prozor je zatvoren kad zatamnjenja nema; ostali (fotoaparat) kad se vrate komande igre.
        return not is_blocked(view.image) and (dimmed or hud_visible(view.image))

    dimmed = False
    try:
        reason = hands.ready()
        if reason:
            return Outcome(False, reason, stopped=True)
        hands.backend.sleep(delay)
        view = look()
        dimmed = is_blocked(view.image)
        if not dimmed and hud_visible(view.image):
            return Outcome(True, "nema prozora", steps)   # obicna igra: nista se ne klikce i Claude se ne pita
        if not dimmed and vision is None:
            return Outcome(True, "ekran nije zatamnjen, Claude nije pitan" if tag != "posle-moda" else "nema prozora")
        if dimmed:
            for what, find in (("X", lambda v: find_icon(v.image, "x")),
                               ("dugme", lambda v: find_button(v.image, v.lines)),
                               ("stikla", lambda v: find_icon(v.image, "check"))):
                spot = find(view)
                if spot is None:
                    continue
                view = click(view, spot, what)
                if not is_blocked(view.image):
                    return Outcome(True, "zatvoren: %s" % what, steps)
        for _ in range(MAX_VISION_STEPS if vision is not None else 0):
            spot = vision(view.image, tried)
            if spot is None:
                if not dimmed and not tried:
                    return Outcome(True, "Claude ne vidi prozor", steps)
                break
            view = click(view, spot, "Claude")
            if closed(view):
                return Outcome(True, "zatvoren: Claude", steps)
        if not dimmed and not tried:
            return Outcome(False, "prozor je i dalje na ekranu", steps)
        hands.tap("esc")
        steps.append("Esc")
        hands.backend.sleep(SETTLE_SECONDS)
        view = look()
        if not closed(view):
            return Outcome(False, "prozor je i dalje na ekranu", steps)
        return Outcome(True, "zatvoren: Esc", steps)
    except HandsStopped as exc:
        # Proba 30.11. 19:26: Claude je pokazao X, a fotoaparat drzi kursor, pa klik ne moze da se izvede.
        if tried and not hands.operator_hold and _cursor_taken(hands) and _force_esc(hands):
            steps.append("Esc")
            try:
                if closed(look()):
                    return Outcome(True, "zatvoren: Esc (igra je drzala kursor)", steps)
            except HandsStopped:
                pass
            return Outcome(False, "prozor je i dalje na ekranu", steps)
        return Outcome(False, str(exc), steps, stopped=True)
    finally:
        hands.bounds = None
        hands.release()
