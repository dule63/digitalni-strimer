"""Ruke: pravi Windows ulazi misa i tastature, kao da za racunarom sedi covek.

Sve ide kroz SendInput, pa igra dobija isto sto i od pravog misa i tastature.
Ruke rade samo dok je prozor igre u prvom planu. Cim igrac sam pomeri mis ili
prebaci na drugi program, staju (HandsStopped) i taj posao zavrsava mod.

WinBackend je jedino mesto koje stvarno salje ulaze; testovi daju lazni.
"""

import ctypes
import math
import random
import time
from collections.abc import Callable
from ctypes import wintypes

from . import win

# Koliko piksela kursor sme da odstupi od mesta gde smo ga ostavili. Vise od
# toga znaci da je mis pomerio igrac.
CURSOR_TOLERANCE = 6
# Prvi plan se proverava na svakih ovoliko koraka putanje (i pre svakog klika i tastera).
FOCUS_CHECK_EVERY_STEPS = 12
PATH_STEP_SECONDS = 0.008  # ~125 pomeraja u sekundi, kao obican mis
# Prelet: samo za duze pokrete; kursor prodje 5-25 px iza cilja (i do 8 px u stranu),
# zastane, pa se ispravi. Od ivice prozora igre najmanje OVERSHOOT_EDGE_PX.
OVERSHOOT_MIN_DISTANCE = 300
OVERSHOOT_CHANCE = 1 / 3
OVERSHOOT_EDGE_PX = 10
# Igrac uzme mis: ruke cekaju ovoliko sekundi mira pre nego sto nastave.
PLAYER_QUIET_SECONDS = 10.0
# Dok se drzi taster (kamera), mis i prvi plan se proveravaju na ovoliko.
HOLD_STEP_SECONDS = 0.05

# Scan kodovi tastera (drugi clan: prosireni taster).
KEYS = {
    "enter": (0x1C, False),
    "esc": (0x01, False),
    "backspace": (0x0E, False),
    "tab": (0x0F, False),
    "space": (0x39, False),
    "up": (0x48, True),
    "down": (0x50, True),
    "left": (0x4B, True),
    "right": (0x4D, True),
    "home": (0x47, True),
    "end": (0x4F, True),
    "delete": (0x53, True),
}
SHIFT_SCAN = 0x2A

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
WHEEL_DELTA = 120


class HandsStopped(Exception):
    """Ruke ne smeju dalje: igra nije u prvom planu, igrac je uzeo mis ili Windows odbija ulaz."""


# ---------------------------------------------------------------- putanja kursora
def _ease(t: float) -> float:
    """Krene polako, ubrza, uspori pred ciljem - kao ruka."""
    return t * t * t * (10.0 - 15.0 * t + 6.0 * t * t)


def travel_seconds(distance: float, rng: random.Random) -> float:
    """Dalji cilj trazi vise vremena, ali ne srazmerno (kao kod coveka)."""
    return (0.18 + 0.09 * math.log2(1.0 + distance / 12.0)) * rng.uniform(0.85, 1.25)


def mouse_path(start: tuple[int, int], end: tuple[int, int], rng: random.Random,
               slowness: float = 1.0) -> list[tuple[int, int, float]]:
    """Tacke (x, y, pauza pre te tacke) od start do end: blaga kriva, nejednaka brzina.

    Putanja je glatka, bez drhtanja (izmena 2026-10-22 posle probe u igri).
    slowness: koliko puta sporije od obicnog pokreta (2.0 = dvaput duze).
    """
    sx, sy = start
    ex, ey = end
    distance = math.hypot(ex - sx, ey - sy)
    if distance < 2:
        return [(ex, ey, 0.0)]
    duration = travel_seconds(distance, rng) * slowness
    steps = max(6, int(duration / PATH_STEP_SECONDS))
    # Dve kontrolne tacke malo sa strane - putanja nije prava linija.
    nx, ny = -(ey - sy) / distance, (ex - sx) / distance
    bend = min(distance * 0.18, 90.0)
    b1, b2 = rng.uniform(-bend, bend), rng.uniform(-bend, bend) * 0.6
    c1 = (sx + (ex - sx) * 0.3 + nx * b1, sy + (ey - sy) * 0.3 + ny * b1)
    c2 = (sx + (ex - sx) * 0.7 + nx * b2, sy + (ey - sy) * 0.7 + ny * b2)
    points = []
    for i in range(1, steps + 1):
        t = _ease(i / steps)
        u = 1.0 - t
        x = u * u * u * sx + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * ex
        y = u * u * u * sy + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * ey
        points.append((int(round(x)), int(round(y)), duration / steps))
    points[-1] = (ex, ey, duration / steps)
    return points


def typing_pause(ch: str, rng: random.Random) -> float:
    """Pauza posle slova: nejednaka, duza posle razmaka i ponekad zastoj."""
    pause = rng.uniform(0.07, 0.17)
    if ch in " .,!?-":
        pause += rng.uniform(0.03, 0.12)
    if rng.random() < 0.05:
        pause += rng.uniform(0.25, 0.6)
    return pause


# ---------------------------------------------------------------- Windows
class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class WinBackend:
    """Jedino mesto koje stvarno pomera mis i pritiska tastere."""

    def __init__(self) -> None:
        self._user32 = win.user32()
        self._user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
        self._user32.SendInput.restype = wintypes.UINT

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def now(self) -> float:
        return time.monotonic()

    def cursor(self) -> tuple[int, int]:
        point = wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(point))
        return int(point.x), int(point.y)

    def foreground_exe(self) -> str:
        return win.exe_of_window(win.foreground_window())

    def _send(self, item: _INPUT) -> None:
        if self._user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(_INPUT)) != 1:
            raise HandsStopped("Windows je odbio ulaz (da li je igra pokrenuta kao administrator?)")

    def _mouse(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
        item = _INPUT(type=INPUT_MOUSE)
        item.u.mi = _MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
        self._send(item)

    def move(self, x: int, y: int) -> None:
        metrics = self._user32.GetSystemMetrics
        left, top, width, height = metrics(76), metrics(77), metrics(78), metrics(79)
        dx = int(round((x - left) * 65535 / max(1, width - 1)))
        dy = int(round((y - top) * 65535 / max(1, height - 1)))
        self._mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, dx, dy)

    def button(self, down: bool) -> None:
        self._mouse(MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP)

    def wheel(self, notches: int) -> None:
        self._mouse(MOUSEEVENTF_WHEEL, data=notches * WHEEL_DELTA)

    def key(self, scan: int, down: bool, extended: bool = False) -> None:
        flags = KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if extended else 0)
        item = _INPUT(type=INPUT_KEYBOARD)
        item.u.ki = _KEYBDINPUT(0, scan, flags, 0, 0)
        self._send(item)

    def char(self, ch: str, down: bool) -> None:
        """Slovo kao Unicode paket - ne zavisi od rasporeda tastature."""
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            code = int.from_bytes(data[i:i + 2], "little")
            item = _INPUT(type=INPUT_KEYBOARD)
            item.u.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE | (0 if down else KEYEVENTF_KEYUP), 0, 0)
            self._send(item)

    def char_scan(self, ch: str) -> tuple[int, bool] | None:
        """(scan kod, treba Shift) za slovo po rasporedu tastature prozora u prvom planu."""
        thread, _ = win.window_thread_and_pid(win.foreground_window())
        layout = self._user32.GetKeyboardLayout(thread)
        found = self._user32.VkKeyScanExW(ch, layout)
        if found == -1:
            return None
        vk, state = found & 0xFF, (found >> 8) & 0xFF
        if state & ~1:  # Ctrl ili Alt kombinacije ne kucamo
            return None
        scan = self._user32.MapVirtualKeyExW(vk, 0, layout)
        return (int(scan), bool(state & 1)) if scan else None


# ---------------------------------------------------------------- ruke
class Hands:
    def __init__(self, backend, rng: random.Random | None = None) -> None:
        self.backend = backend
        self.rng = rng or random.Random()
        self._at: tuple[int, int] | None = None  # gde smo ostavili kursor
        # Povrsina prozora igre (ima contains(x, y)); van nje ruke ne idu.
        self.bounds = None
        # Pauza igraca: tudji pokret misa zaustavlja ruke dok mis ne miruje PLAYER_QUIET_SECONDS.
        self._player_pause = False
        self._player_at: tuple[int, int] | None = None  # gde smo poslednji put videli kursor u pauzi
        self._player_since = 0.0                        # od kada kursor miruje
        # Zove se sa True kad pauza pocne i sa False kad se zavrsi.
        self.on_player: Callable[[bool], None] | None = None
        # Kad nije None, svaka tacka kroz koju kursor prodje dodaje se ovde (ruke traze gde je igra javila hover).
        self.trace: list[tuple[int, int]] | None = None

    def ready(self) -> str | None:
        """None = ruke smeju da rade; inace razlog zasto ne."""
        if self.watch():
            return "igrac koristi mis"
        exe = self.backend.foreground_exe()
        if not win.is_game_exe(exe):
            return "igra nije u prvom planu (%s)" % (exe or "nepoznat prozor")
        return None

    def _check_focus(self) -> None:
        reason = self.ready()
        if reason:
            raise HandsStopped(reason)

    def _check_cursor(self) -> None:
        if self._at is None:
            return
        x, y = self.backend.cursor()
        if abs(x - self._at[0]) > CURSOR_TOLERANCE or abs(y - self._at[1]) > CURSOR_TOLERANCE:
            self._start_player_pause((x, y))
            raise HandsStopped("igrac je pomerio mis")

    @property
    def player_paused(self) -> bool:
        return self._player_pause

    def start_paused(self) -> None:
        """Pocni u pauzi igraca (bot je tek pokrenut): kraj pauze je isti kao inace, posle mira i u prvom planu."""
        self._start_player_pause(self.backend.cursor())

    def _start_player_pause(self, at: tuple[int, int]) -> None:
        self._player_at, self._player_since = at, self.backend.now()
        if not self._player_pause:
            self._player_pause = True
            if self.on_player:
                self.on_player(True)

    def watch(self) -> bool:
        """True = igrac drzi mis (pauza traje). Van pauze ne radi nista.

        Pomeren kursor pocinje pauzu ispocetka; kad mis miruje PLAYER_QUIET_SECONDS
        i igra je u prvom planu, pauza se zavrsava (staro mesto kursora se zaboravlja).
        """
        if not self._player_pause:
            return False
        now, at = self.backend.now(), self.backend.cursor()
        if at != self._player_at:
            self._player_at, self._player_since = at, now
            return True
        if now - self._player_since < PLAYER_QUIET_SECONDS:
            return True
        if not win.is_game_exe(self.backend.foreground_exe()):
            return True  # mirno je, ali igra nije u prvom planu: pauza traje dok ne bude
        self._player_pause = False
        self._at = None
        if self.on_player:
            self.on_player(False)
        return False

    def keep_watch(self) -> None:
        """Ruke cekaju, a ne znaju gde su ostavile kursor (posle posla ili pauze igraca): ovo mesto je polazno.

        Bez toga se tudji pokret dok ruke cekaju ne bi primetio, pa bi sledeci pokret oteo mis igracu.
        """
        if self._at is None:
            self._at = self.backend.cursor()

    def _pause(self, low: float, high: float) -> None:
        self.backend.sleep(self.rng.uniform(low, high))

    def release(self) -> None:
        """Posle zavrsenog posla: sledeci put se ne poredi sa starim mestom kursora.

        Ne prekida pauzu igraca - nju zavrsava samo mir (watch).
        """
        self._at = None

    def _clamp(self, x: float, y: float, margin: int = 0) -> tuple[int, int]:
        """Tacka uvucena u bounds (sa razmakom od ivice); bez bounds ostaje kakva jeste."""
        x, y = int(round(x)), int(round(y))
        b = self.bounds
        if b is None:
            return x, y
        # Ako je prozor premali za razmak, razmak se smanji da opseg ostane smislen.
        m = min(margin, (b.w - 1) // 2, (b.h - 1) // 2)
        return (min(max(x, b.x + m), b.x + b.w - 1 - m),
                min(max(y, b.y + m), b.y + b.h - 1 - m))

    def _overshoot_point(self, start: tuple[int, int], target: tuple[int, int]) -> tuple[int, int]:
        """Tacka malo iza cilja (u pravcu pokreta) i malo u stranu."""
        dx, dy = target[0] - start[0], target[1] - start[1]
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        beyond, aside = self.rng.uniform(5, 25), self.rng.uniform(-8, 8)
        return self._clamp(target[0] + ux * beyond - uy * aside,
                           target[1] + uy * beyond + ux * aside, OVERSHOOT_EDGE_PX)

    def _travel(self, end: tuple[int, int], slowness: float) -> None:
        """Jedna putanja od trenutnog mesta kursora do end; sve tacke ostaju u bounds (ako je polazak u njima)."""
        start = self.backend.cursor()
        path = mouse_path(start, end, self.rng, slowness=slowness)
        # Ako kursor krece spolja (van bounds), ne hvata se na ivicu u jednom koraku.
        clamp = self.bounds is None or self.bounds.contains(*start)
        for step, (px, py, pause) in enumerate(path):
            self.backend.sleep(pause)
            self._check_cursor()
            if step % FOCUS_CHECK_EVERY_STEPS == 0:
                self._check_focus()
            if clamp and step < len(path) - 1:  # krajnja tacka je tacno cilj
                px, py = self._clamp(px, py)
            self.backend.move(px, py)
            self._at = (px, py)
            if self.trace is not None:
                self.trace.append((px, py))

    def move_to(self, x: int, y: int, slowness: float = 1.0, overshoot: bool = True) -> None:
        if self.bounds is not None and not self.bounds.contains(x, y):
            raise HandsStopped("cilj (%d, %d) je van prozora igre" % (x, y))
        self._check_focus()
        self._check_cursor()
        target = (int(x), int(y))
        start = self.backend.cursor()
        if (overshoot and math.hypot(target[0] - start[0], target[1] - start[1]) > OVERSHOOT_MIN_DISTANCE
                and self.rng.random() < OVERSHOOT_CHANCE):
            self._travel(self._overshoot_point(start, target), slowness)
            self._pause(0.08, 0.20)  # ruka shvati da je prosla cilj
        self._travel(target, slowness)

    def click(self, x: int, y: int) -> None:
        self.move_to(x, y)
        self._pause(0.06, 0.16)
        self._press_button()

    def double_click(self, x: int, y: int) -> None:
        self.click(x, y)
        self._pause(0.07, 0.13)
        self._press_button()

    def _press_button(self) -> None:
        self._check_focus()
        self._check_cursor()
        self.backend.button(True)
        self._pause(0.045, 0.105)
        self.backend.button(False)

    def scroll(self, notches: int) -> None:
        """Tockic: pozitivno = nagore, negativno = nadole."""
        for _ in range(abs(notches)):
            self._check_focus()
            self.backend.wheel(1 if notches > 0 else -1)
            self._pause(0.06, 0.13)

    def press(self, name: str, times: int = 1) -> None:
        scan, extended = KEYS[name]
        for _ in range(times):
            self._check_focus()
            self.backend.key(scan, True, extended)
            self._pause(0.04, 0.09)
            self.backend.key(scan, False, extended)
            if times > 1:
                self._pause(0.03, 0.07)

    def hold(self, name: str, seconds: float) -> None:
        """Drzi taster (strelice: pomeranje kamere) ovoliko sekundi. Taster se uvek pusti, i kad ruke stanu."""
        scan, extended = KEYS[name]
        self.keep_watch()
        self._check_focus()
        self._check_cursor()
        end = self.backend.now() + seconds
        self.backend.key(scan, True, extended)
        try:
            steps = 0
            while self.backend.now() < end - 1e-9:
                self.backend.sleep(min(HOLD_STEP_SECONDS, end - self.backend.now()))
                self._check_cursor()
                steps += 1
                if steps % 2 == 0:
                    self._check_focus()
        finally:
            self.backend.key(scan, False, extended)

    def type_text(self, text: str, unicode: bool = True) -> None:
        """Kuca slovo po slovo. unicode=False salje scan kodove po rasporedu tastature igre."""
        for ch in text:
            self._check_focus()
            if unicode:
                self.backend.char(ch, True)
                self._pause(0.02, 0.05)
                self.backend.char(ch, False)
            else:
                self._type_scan(ch)
            self.backend.sleep(typing_pause(ch, self.rng))

    def _type_scan(self, ch: str) -> None:
        found = self.backend.char_scan(ch)
        if found is None:
            raise HandsStopped("slovo %r ne postoji na ovoj tastaturi" % ch)
        scan, shift = found
        if shift:
            self.backend.key(SHIFT_SCAN, True)
            self._pause(0.02, 0.05)
        self.backend.key(scan, True)
        self._pause(0.02, 0.05)
        self.backend.key(scan, False)
        if shift:
            self.backend.key(SHIFT_SCAN, False)
