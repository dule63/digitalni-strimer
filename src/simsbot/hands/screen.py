"""Oci: slika prozora igre i citanje teksta sa nje.

Slika se uzima sa ekrana (GDI), pa igra mora da radi bez okvira preko celog
ekrana ("windowed fullscreen") - u pravom fullscreen-u slika ume da bude crna.
Tekst cita ugradjeni Windows OCR (engleski), lokalno i besplatno.

Sta pise u prozoru i sta je igra primila zna mod. Oci sluze samo da ruke nadju
*gde* na ekranu je tekst koji je mod vec imenovao.
"""

import ctypes
import re
import struct
import zlib
from ctypes import wintypes
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from . import win

OCR_LANGUAGE = "en-US"
MIN_MATCH = 0.8          # koliko procitani tekst mora da lici na trazeni
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000


@dataclass
class Rect:
    """Pravougaonik u pikselima ekrana."""
    x: int
    y: int
    w: int
    h: int

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h


@dataclass
class Word:
    """Procitana rec; koordinate su u pikselima slike."""
    text: str
    x: float
    y: float
    w: float
    h: float


@dataclass
class Line:
    text: str
    words: list[Word] = field(default_factory=list)

    @property
    def box(self) -> tuple[float, float, float, float]:
        return _box(self.words)


@dataclass
class Match:
    """Nadjen tekst: gde je na slici i koliko lici na trazeni."""
    text: str
    score: float
    x: float
    y: float
    w: float
    h: float

    @property
    def center(self) -> tuple[int, int]:
        return int(round(self.x + self.w / 2)), int(round(self.y + self.h / 2))


def _box(words: list[Word]) -> tuple[float, float, float, float]:
    left = min(w.x for w in words)
    top = min(w.y for w in words)
    right = max(w.x + w.w for w in words)
    bottom = max(w.y + w.h for w in words)
    return left, top, right - left, bottom - top


# ---------------------------------------------------------------- prozor igre
def find_game_window() -> tuple[int, Rect] | None:
    """(hwnd, povrsina za crtanje u pikselima ekrana) najveceg vidljivog prozora igre."""
    user32 = win.user32()
    found: list[tuple[int, int, Rect]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        if not win.is_game_exe(win.exe_of_window(hwnd)):
            return True
        client = wintypes.RECT()
        origin = wintypes.POINT(0, 0)
        if user32.GetClientRect(hwnd, ctypes.byref(client)) and user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            rect = Rect(int(origin.x), int(origin.y), int(client.right), int(client.bottom))
            if rect.w > 200 and rect.h > 200:
                found.append((rect.w * rect.h, int(hwnd), rect))
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        return None
    _, hwnd, rect = max(found, key=lambda item: item[0])
    return hwnd, rect


# ---------------------------------------------------------------- slika
class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


_gdi32 = None


def _gdi():
    global _gdi32
    if _gdi32 is None:
        lib = ctypes.WinDLL("gdi32", use_last_error=True)
        lib.CreateCompatibleDC.argtypes = (wintypes.HDC,)
        lib.CreateCompatibleDC.restype = wintypes.HDC
        lib.CreateCompatibleBitmap.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
        lib.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        lib.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
        lib.SelectObject.restype = wintypes.HGDIOBJ
        lib.BitBlt.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD)
        lib.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                  ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        lib.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
        lib.DeleteDC.argtypes = (wintypes.HDC,)
        _gdi32 = lib
    return _gdi32


def capture(rect: Rect) -> np.ndarray:
    """Slika dela ekrana kao niz (visina, sirina, 4) u redosledu B, G, R, A."""
    user32, gdi = win.user32(), _gdi()
    screen = user32.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    bitmap = gdi.CreateCompatibleBitmap(screen, rect.w, rect.h)
    previous = gdi.SelectObject(memory, bitmap)
    try:
        if not gdi.BitBlt(memory, 0, 0, rect.w, rect.h, screen, rect.x, rect.y, SRCCOPY | CAPTUREBLT):
            raise OSError("ekran nije uslikan (BitBlt)")
        header = _BITMAPINFOHEADER(ctypes.sizeof(_BITMAPINFOHEADER), rect.w, -rect.h, 1, 32, 0, 0, 0, 0, 0, 0)
        buffer = ctypes.create_string_buffer(rect.w * rect.h * 4)
        gdi.SelectObject(memory, previous)  # GetDIBits trazi da bitmapa nije izabrana
        if gdi.GetDIBits(memory, bitmap, 0, rect.h, buffer, ctypes.byref(header), 0) != rect.h:
            raise OSError("ekran nije uslikan (GetDIBits)")
    finally:
        gdi.SelectObject(memory, previous)
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    image = np.frombuffer(buffer, dtype=np.uint8).reshape(rect.h, rect.w, 4).copy()
    image[:, :, 3] = 255
    return image


def is_blank(image: np.ndarray) -> bool:
    """Cela slika iste boje - igra je u pravom fullscreen-u ili prozor nije uhvacen."""
    return bool(image[:, :, :3].std() < 1.0)


def crop(image: np.ndarray, x: int, y: int, w: int, h: int) -> np.ndarray:
    return image[max(0, y):max(0, y) + h, max(0, x):max(0, x) + w]


def save_png(path: Path, image: np.ndarray, marks: list[tuple[int, int]] | None = None) -> None:
    """Cuva sliku za pregled; marks su mesta klika (crveni krstic)."""
    rgb = image[:, :, [2, 1, 0]].copy()
    height, width = rgb.shape[:2]
    for mx, my in marks or ():
        for dx in range(-14, 15):
            for t in (-1, 0, 1):
                if 0 <= my + t < height and 0 <= mx + dx < width:
                    rgb[my + t, mx + dx] = (255, 0, 0)
                if 0 <= my + dx < height and 0 <= mx + t < width:
                    rgb[my + dx, mx + t] = (255, 0, 0)
    rows = np.concatenate([np.zeros((height, 1), dtype=np.uint8), rgb.reshape(height, width * 3)], axis=1)

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows.tobytes(), 3))
                     + chunk(b"IEND", b""))


# ---------------------------------------------------------------- sta se promenilo
def _changed(a: np.ndarray, b: np.ndarray, threshold: int) -> np.ndarray:
    return np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3].astype(np.int16)).max(axis=2) > threshold


def moving_mask(a: np.ndarray, b: np.ndarray, threshold: int = 35, cell: int = 16) -> np.ndarray:
    """Delovi slike koji se sami menjaju (igra iza prozora se krece), malo prosireni.

    a i b su dve slike istog prizora u razmaku od oko sekunde.
    """
    diff = _changed(a, b, threshold)
    height, width = diff.shape
    gh, gw = -(-height // cell), -(-width // cell)
    padded = np.zeros((gh * cell, gw * cell), dtype=bool)
    padded[:height, :width] = diff
    grid = padded.reshape(gh, cell, gw, cell).any(axis=(1, 3))
    grown = grid.copy()
    grown[1:, :] |= grid[:-1, :]
    grown[:-1, :] |= grid[1:, :]
    grown[:, 1:] |= grid[:, :-1]
    grown[:, :-1] |= grid[:, 1:]
    return grown.repeat(cell, axis=0).repeat(cell, axis=1)[:height, :width]


def changed_spots(before: np.ndarray, after: np.ndarray, ignore: np.ndarray | None = None,
                  threshold: int = 35, cell: int = 8) -> list[tuple[int, int, int, int, int]]:
    """Mesta gde se slika promenila: (x, y, sirina, visina, povrsina u celijama), najveca prva.

    Sluzi da se nadje dugme bez natpisa: posle klika na red dugme za potvrdu
    promeni izgled (iz sivog u aktivno).
    """
    diff = _changed(before, after, threshold)
    if ignore is not None:
        diff &= ~ignore
    gh, gw = diff.shape[0] // cell, diff.shape[1] // cell
    grid = diff[:gh * cell, :gw * cell].reshape(gh, cell, gw, cell).mean(axis=(1, 3)) > 0.25
    seen = np.zeros_like(grid)
    spots = []
    for gy, gx in zip(*np.nonzero(grid)):
        if seen[gy, gx]:
            continue
        seen[gy, gx] = True
        stack, cells = [(int(gy), int(gx))], []
        while stack:
            y, x = stack.pop()
            cells.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        ys, xs = [c[0] for c in cells], [c[1] for c in cells]
        spots.append((min(xs) * cell, min(ys) * cell, (max(xs) - min(xs) + 1) * cell,
                      (max(ys) - min(ys) + 1) * cell, len(cells)))
    return sorted(spots, key=lambda spot: -spot[4])


# ---------------------------------------------------------------- polja za tekst
@dataclass
class Field:
    """Polje za tekst na slici: gornja i donja ivica unutrasnjosti (pikseli slike)."""
    top: int
    bottom: int

    @property
    def center(self) -> int:
        return (self.top + self.bottom) // 2


PURE = 253           # unutrasnjost polja je cisto bela
LINE_BELOW = 215     # gornja ivica polja je tamnija linija
BACKDROP_BELOW = 110  # ovako tamno je samo igra iza prozora
FIELD_SPAN = 60      # gleda se traka ove polusirine oko dugmeta, ne jedna kolona
MAX_LINE = 6         # ivica polja je tanka; deblje sivo je traka sa dugmicima
FIELD_HEIGHT = (12, 220)
FIELD_SEARCH = 600   # koliko piksela iznad dugmeta se trazi


def find_text_fields(image: np.ndarray, x: int, y_button: int, limit: int = 4) -> list[Field]:
    """Polja za tekst iznad dugmeta, od najnizeg navise (mereno na slikama iz probe u igri).

    Polje je cisto belo iznutra, sa tankom tamnijom linijom kao gornjom ivicom i
    jedva vidljivom donjom. Od dugmeta (x, y_button) ide se navise i trazi taj
    sklop. Gleda se sredisnja vrednost trake oko x, pa slova natpisa (koja
    pokrivaju mali deo trake) ne smetaju; a ivica mora biti linija preko cele
    trake, pa je red teksta ne moze glumiti. Staje se kad se izadje iz prozora.
    """
    height, width = image.shape[:2]
    if not (0 <= x < width and 0 <= y_button < height):
        return []
    left, right = max(0, x - FIELD_SPAN), min(width, x + FIELD_SPAN)
    band = image[:, left:right, :3].mean(axis=2)
    profile = np.median(band, axis=1)

    def is_line(first: int, last: int, below: float) -> bool:
        """Redovi first..last cine vodoravnu liniju: u svakoj koloni trake ima tamniji piksel."""
        return bool((band[first:last + 1].min(axis=0) < below).all())

    floor = max(0, y_button - FIELD_SEARCH)
    fields = []
    y = y_button
    while y > floor and len(fields) < limit:
        if profile[y] >= LINE_BELOW:
            y -= 1
            continue
        edge = y
        while y > floor and profile[y] < LINE_BELOW:
            y -= 1
        if edge - y > MAX_LINE:
            if profile[y + 1:edge + 1].min() < BACKDROP_BELOW:
                break      # kraj prozora
            continue       # traka sa dugmicima
        top = edge + 1
        while top < edge + MAX_LINE and profile[top] < PURE:   # prelaz od ivice do belog
            top += 1
        bottom = top
        while bottom < y_button and profile[bottom] >= PURE:
            bottom += 1
        after = bottom
        while after < y_button and profile[after] < PURE and after - bottom <= MAX_LINE:
            after += 1
        thin_bottom_edge = 0 < after - bottom <= MAX_LINE and after < y_button
        if (FIELD_HEIGHT[0] <= bottom - top <= FIELD_HEIGHT[1] and thin_bottom_edge
                and is_line(y + 1, edge, LINE_BELOW + 15) and is_line(bottom, after - 1, PURE)):
            fields.append(Field(top, bottom - 1))
    return fields


def lines_in_band(lines: list["Line"], top: float, bottom: float) -> list["Line"]:
    """Redovi teksta cija je sredina izmedju top i bottom (npr. ono sto pise u polju)."""
    found = []
    for line in lines:
        _, y, _, h = line.box
        if top <= y + h / 2 <= bottom:
            found.append(line)
    return found


# ---------------------------------------------------------------- kruzni meni
# Delovi ekrana sa komandama igre (udeo sirine i visine: levo, gore, desno, dole) - tu nema natpisa menija.
PIE_HUD = ((0.0, 0.68, 0.27, 1.0), (0.70, 0.67, 1.0, 1.0), (0.70, 0.0, 1.0, 0.18), (0.80, 0.18, 1.0, 0.36),
           (0.40, 0.925, 0.60, 1.0), (0.0, 0.0, 0.09, 0.06), (0.405, 0.0, 0.595, 0.105),
           # Trake dogadjaja gore levo (proba 2.12. 19:04: "Welcome Wagon" je proglasena za meni, Esc je otvorio
           # meni igre i ruke su izgubile 30 s).
           (0.0, 0.0, 0.20, 0.14))


def pie_labels(image: np.ndarray | None, lines: list["Line"]) -> list["Line"]:
    """Natpisi BILO KOG kruznog menija na slici: tekst na beloj zaobljenoj dugmadi, a oko dugmeta svet.

    Proba 30.11. 20:10: ruke su trazile natpise menija koji su same otvorile, pa drugi meni (ili onaj koji se jos crta)
    nisu videle. Mereno na 184 slike iz proba: na 10 od 46 neuspeha "hover nije potvrdio metu" stajao je neki meni.
    """
    if image is None:
        return []
    height, width = image.shape[:2]
    k = height / 1200
    rgb = image[:, :, :3].astype(np.int16)
    low, high = rgb.min(axis=2), rgb.max(axis=2)
    white = (low >= 205) & (high - low <= 22)

    def part(y0, y1, x0, x1):
        piece = white[max(0, int(y0)):max(0, int(y1)), max(0, int(x0)):max(0, int(x1))]
        return float(piece.mean()) if piece.size else 0.0

    found = []
    for line in lines:
        x, y, w, h = line.box
        cx, cy = x + w / 2, y + h / 2
        if any(a * width <= cx <= c * width and b * height <= cy <= d * height for a, b, c, d in PIE_HUD):
            continue
        if not 8 * k <= h <= 34 * k or w < 14 * k:
            continue
        around = (part(y - 6 * k, y - 2 * k, x, x + w), part(y + h + 3 * k, y + h + 7 * k, x, x + w),
                  part(y, y + h, x - 14 * k, x - 4 * k), part(y, y + h, x + w + 4 * k, x + w + 14 * k))
        outside = (part(cy - 34 * k, cy - 27 * k, x, x + w), part(cy + 27 * k, cy + 34 * k, x, x + w))
        if min(around) >= 0.85 and max(outside) <= 0.5:
            found.append(line)
    return found


# ---------------------------------------------------------------- citanje teksta
class Reader:
    """Windows OCR. Pravi se jednom; read() je brz (~0,1 s za ceo ekran)."""

    def __init__(self, language: str = OCR_LANGUAGE) -> None:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        self._engine = OcrEngine.try_create_from_language(Language(language))
        if self._engine is None:
            raise RuntimeError(f"Windows nema citanje teksta za jezik {language} "
                               "(Settings > Time & language > Language > dodaj English)")
        self.max_side = int(OcrEngine.max_image_dimension)

    def read(self, image: np.ndarray, scale: int = 1) -> list[Line]:
        """Tekst sa slike. scale=2 uveca sliku pre citanja (sitna slova); koordinate ostaju iste."""
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        if scale > 1:
            image = image.repeat(scale, axis=0).repeat(scale, axis=1)
        height, width = image.shape[:2]
        if max(height, width) > self.max_side:
            raise ValueError(f"slika {width}x{height} je veca od dozvoljene za citanje ({self.max_side})")
        writer = DataWriter()
        writer.write_bytes(np.ascontiguousarray(image).tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.BGRA8, width, height)
        result = self._engine.recognize_async(bitmap).get()
        lines = []
        for line in result.lines:
            words = []
            for word in line.words:
                r = word.bounding_rect
                words.append(Word(word.text, r.x / scale, r.y / scale, r.width / scale, r.height / scale))
            if words:
                lines.append(Line(line.text, words))
        return lines


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


# Znakovi koje citanje mesa ("OK" procita kao "0K"). Pri poredjenju se svode na isto.
_LOOKALIKE = str.maketrans({"0": "o", "1": "l", "i": "l", "5": "s", "8": "b"})


def _similar(want: str, got: str) -> float:
    if want == got:
        return 1.0
    a, b = want.translate(_LOOKALIKE), got.translate(_LOOKALIKE)
    if a == b or a.replace(" ", "") == b.replace(" ", ""):  # i rec procitana u dva dela
        return 0.97
    if len(a) <= 3:
        return 0.0  # kratke reci (OK, No) moraju da se poklope cele
    if len(b) >= 8 and a.startswith(b) and len(b) >= 0.55 * len(a):
        return 0.86  # dug natpis prelomljen u dva reda: na ekranu je u ovom redu samo pocetak
    return SequenceMatcher(None, a, b).ratio()


def find_text(lines: list[Line], target: str, min_score: float = MIN_MATCH) -> list[Match]:
    """Mesta na slici gde pise target, najbolje prvo; pri istom skoru ono koje je vise gore.

    Trazi se medju uzastopnim recima istog reda, jer red na ekranu cesto ima i
    drugi tekst (cenu, opis). Trpi sitne greske citanja.
    """
    want = normalize(target)
    if not want:
        return []
    count = len(want.split())
    found = []
    for line in lines:
        best = None
        for size in sorted({max(1, count - 1), count, count + 1}):
            for start in range(0, len(line.words) - size + 1):
                part = line.words[start:start + size]
                got = normalize(" ".join(w.text for w in part))
                if not got:
                    continue
                score = _similar(want, got)
                if best is None or score > best.score:
                    best = Match(" ".join(w.text for w in part), score, *_box(part))
        if best is not None and best.score >= min_score:
            found.append(best)
    return sorted(found, key=lambda m: (-m.score, m.y, m.x))
