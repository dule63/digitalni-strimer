"""Ruke: pravi Windows ulazi misa i tastature, kao da za racunarom sedi covek.

Sve ide kroz SendInput, pa igra dobija isto sto i od pravog misa i tastature.
Ruke rade samo dok je prozor igre u prvom planu. Cim igrac sam pomeri mis ili
prebaci na drugi program, staju (HandsStopped) i taj posao zavrsava mod.

WinBackend je jedino mesto koje stvarno salje ulaze; testovi daju lazni.
"""

import ctypes
import logging
import math
import random
import time
from collections.abc import Callable
from ctypes import wintypes

from . import win

log = logging.getLogger(__name__)
# Koliko piksela kursor sme da odstupi od mesta gde smo ga ostavili. Vise od
# toga znaci da je mis pomerio igrac.
CURSOR_TOLERANCE = 6
# Toliko sekundi posle klika ruku pomeren kursor nije igrac nego igra (proba 2026-10-28: dva puta posle klika u
# meniju za kuvanje, a igrac nije dirao mis): ruke prihvate novo mesto i nastave.
# shortcut: pravi igrac koji zgrabi mis bas u toj sekundi primeti se tek na sledecem pomeranju.
AFTER_CLICK_JUMP_SECONDS = 1.5
# Prvi plan se proverava na svakih ovoliko koraka putanje (i pre svakog klika i tastera).
FOCUS_CHECK_EVERY_STEPS = 12
PATH_STEP_SECONDS = 0.008  # ~125 pomeraja u sekundi, kao obican mis
# Prelet: samo za duze pokrete; kursor prodje 5-25 px iza cilja (i do 8 px u stranu),
# zastane, pa se ispravi. Od ivice prozora igre najmanje OVERSHOOT_EDGE_PX.
# R2.2d: prelet je redji slucaj; obicno je zamah koji stane pored cilja (dole).
OVERSHOOT_MIN_DISTANCE = 300
OVERSHOOT_CHANCE = 1 / 5
OVERSHOOT_EDGE_PX = 10
# Ljudski kursor (R2.2d). Pokret do tacke klika: brz zamah koji stane malo pored cilja, pa 1-2
# kratke, spore ispravke. "(procena)" = nije iz plana, izabrano da izgleda prirodno.
SWING_MIN_DISTANCE = 120            # (procena) kraci pokret je jedan potez (i brzi: rok ruku je 13 s)
SWING_REACH = (0.85, 0.97)          # zamah stane na ovom delu puta...
SWING_ASIDE_PX = (3, 12)            # ...i ovoliko u stranu
SWING_SHARE = 0.75                  # (procena) zamah je brz: ovoliko osnovnog vremena za njegovu duzinu
SWING_SETTLE_SECONDS = (0.02, 0.08)  # (procena) ruka stane posle zamaha (i izmedju ispravki)
SECOND_CORRECTION_CHANCE = 0.35     # (procena) dve ispravke umesto jedne
SECOND_CORRECTION_MIN_PX = 8        # ostatak kraci od ovoga: uvek jedna ispravka
CORRECTION_REACH = (0.55, 0.85)     # (procena) prva od dve ispravke prodje ovoliko ostatka puta...
CORRECTION_ASIDE_PX = 3             # ...i najvise ovoliko u stranu
CORRECTION_SLOWNESS = (0.6, 0.9)    # (procena) puta osnovno vreme za tu duzinu: i tako je ispravka mnogo sporija od zamaha
CORRECTION_CURVE = 0.2              # ispravka je skoro prava (deo krivine obicnog pokreta)
# Brzina: svaki pokret svoj tempo (puta osnovno vreme iz travel_seconds), ponekad zastoj na pola puta.
TEMPO = (0.75, 1.4)
MID_PAUSE_CHANCE = 1 / 6
MID_PAUSE_SECONDS = (0.1, 0.3)
MID_PAUSE_MIN_DISTANCE = 200        # (procena) kraci pokret ne zastaje usput
MID_PAUSE_AT = (0.4, 0.6)           # deo pokreta gde kursor zastane
CLICK_HESITATE_SECONDS = (0.05, 0.4)  # oklevanje pred klikom (kursor vec stoji na meti)
# Pokret sa rokom (move_to budget): kad obican pokret ne stane u rok, ide zamah i jedna ispravka bez zastoja,
# brze - ali nijedan potez brze od ovoga puta osnovno vreme (najbrzi obican zamah je ~0.48x). Ni tako ne staje:
# pokret se ne pocinje.
HURRY_MIN_PACE = 0.5
# Oblik putanje: ubrzanje/usporenje i kriva se razlikuju od pokreta do pokreta, bez drhtanja
# (nema visokofrekventnog suma: samo jedan blag talas preko celog pokreta).
PEAK_SKEW = (0.8, 1.25)             # (procena) vreme^k: k < 1 krene brze, k > 1 duze ubrzava
WOBBLE_SHARE = (0.01, 0.035)        # (procena) talas krive: amplituda kao deo duzine pokreta...
WOBBLE_MAX_PX = 12                  # ...najvise ovoliko piksela
WOBBLE_WAVES = (2, 3)               # pola-talasa preko pokreta: 1-2 promene zakrivljenosti
# Igrac uzme mis: ruke cekaju ovoliko sekundi mira pre nego sto nastave.
PLAYER_QUIET_SECONDS = 10.0
# Razlog kad ruke stoje zbog prekidaca korisnika (Ctrl+Alt+P): mod tada ne preuzima radnju.
OPERATOR_STOP = "zaustavio korisnik"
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
    # Tasteri igre (tastatura, dan D): brzina, pauza, paneli, kamera. US raspored, nijedan nije prosiren.
    "1": (0x02, False), "2": (0x03, False), "3": (0x04, False), "0": (0x0B, False),
    "p": (0x19, False), "o": (0x18, False), "r": (0x13, False), "l": (0x26, False), "j": (0x24, False),
    "g": (0x22, False), "i": (0x17, False), "y": (0x15, False),
    "w": (0x11, False), "a": (0x1E, False), "s": (0x1F, False), "d": (0x20, False),
    "z": (0x2C, False), "x": (0x2D, False), ",": (0x33, False), ".": (0x34, False),
}
KEY_HESITATE_SECONDS = (0.15, 0.6)   # covek kratko okleva pre tastera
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


def _profile(t: float, skew: float, blend: float) -> float:
    """Koliko je puta predjeno u trenutku t (0..1): krene i stane polako, a gde je najbrze zavisi od pokreta.

    skew pomera najbrzi deo (vreme^skew), blend mesa ostriji (_ease) i blazi (smoothstep) oblik.
    """
    s = t ** skew
    return blend * _ease(s) + (1.0 - blend) * s * s * (3.0 - 2.0 * s)


def base_seconds(distance: float) -> float:
    """Osnovno vreme pokreta: dalji cilj trazi vise vremena, ali ne srazmerno (kao kod coveka)."""
    return 0.18 + 0.09 * math.log2(1.0 + distance / 12.0)


def travel_seconds(distance: float, rng: random.Random) -> float:
    """Osnovno vreme uz malo nasumicnosti (svaki pokret malo drugaciji)."""
    return base_seconds(distance) * rng.uniform(0.85, 1.25)


def mouse_path(start: tuple[int, int], end: tuple[int, int], rng: random.Random,
               slowness: float = 1.0, curve: float = 1.0, pause: float = 0.0,
               duration: float | None = None) -> list[tuple[int, int, float]]:
    """Tacke (x, y, pauza pre te tacke) od start do end: blaga kriva, nejednaka brzina.

    Putanja je glatka, bez drhtanja (izmena 2026-10-22 posle probe u igri): kriva sa dve kontrolne
    tacke i jednim blagim talasom (1-2 promene zakrivljenosti), brzina krene i stane polako, a gde je
    najbrza razlikuje se od pokreta do pokreta (R2.2d).
    slowness: koliko puta sporije od obicnog pokreta (2.0 = dvaput duze).
    curve: deo obicne krivine (0 = prava linija; ispravke su skoro prave).
    pause: sekundi zastoja usput - kursor uspori do stajanja, zastane, pa nastavi istom krivom.
    duration: tacno trajanje pokreta bez zastoja (inace travel_seconds * slowness).
    """
    sx, sy = start
    ex, ey = end
    distance = math.hypot(ex - sx, ey - sy)
    if distance < 2:
        return [(ex, ey, 0.0)]
    if duration is None:
        duration = travel_seconds(distance, rng) * slowness
    steps = max(6, int(duration / PATH_STEP_SECONDS))
    # Dve kontrolne tacke malo sa strane - putanja nije prava linija.
    nx, ny = -(ey - sy) / distance, (ex - sx) / distance
    bend = min(distance * 0.18, 90.0) * curve
    b1, b2 = rng.uniform(-bend, bend), rng.uniform(-bend, bend) * 0.6
    c1 = (sx + (ex - sx) * 0.3 + nx * b1, sy + (ey - sy) * 0.3 + ny * b1)
    c2 = (sx + (ex - sx) * 0.7 + nx * b2, sy + (ey - sy) * 0.7 + ny * b2)
    # Blaga nepravilnost: jedan spor talas u stranu, nula na pocetku i na kraju (nije drhtanje).
    wobble = min(distance * rng.uniform(*WOBBLE_SHARE), WOBBLE_MAX_PX) * curve * rng.choice((-1, 1))
    waves = rng.choice(WOBBLE_WAVES)
    skew, blend = rng.uniform(*PEAK_SKEW), rng.random()
    # Zastoj: dva poteza istom krivom; prvi stane na delu `split` koraka (i puta), drugi krene odatle.
    split = min(steps - 1, max(1, int(round(steps * rng.uniform(*MID_PAUSE_AT))))) if pause > 0 else 0

    def progress(i: int) -> float:
        if not split:
            return _profile(i / steps, skew, blend)
        share = split / steps
        if i <= split:
            return share * _profile(i / split, skew, blend)
        return share + (1.0 - share) * _profile((i - split) / (steps - split), skew, blend)

    points = []
    for i in range(1, steps + 1):
        t = progress(i)
        u = 1.0 - t
        side = wobble * math.sin(waves * math.pi * t)
        x = u * u * u * sx + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * ex + nx * side
        y = u * u * u * sy + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * ey + ny * side
        points.append((int(round(x)), int(round(y)), duration / steps + (pause if split and i == split + 1 else 0.0)))
    points[-1] = (ex, ey, points[-1][2])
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
        # Prekidac korisnika (Ctrl+Alt+P na strimu): dok je ukljucen, ruke ne rade nista.
        self.operator_hold = False
        # Sim je u skoli ili na poslu: razlog zasto ruke stoje (i usred pokreta), None = Sim je kod kuce.
        # Proba 2.12.: ruke su klikcale tus dok je Sim bio u skoli; tus je ostao u redu i izvrsio se posle.
        self.away: str | None = None
        self._player_at: tuple[int, int] | None = None  # gde smo poslednji put videli kursor u pauzi
        self._player_since = 0.0                        # od kada kursor miruje
        # Zove se sa True kad pauza pocne i sa False kad se zavrsi.
        self.on_player: Callable[[bool], None] | None = None
        # Kad nije None, svaka tacka kroz koju kursor prodje dodaje se ovde (ruke traze gde je igra javila hover).
        self.trace: list[tuple[int, int]] | None = None
        self._clicked_at = float("-inf")   # kad su ruke poslednji put pustile taster
        # Kad ruke stanu zbog igraca: (gde smo ostavili kursor, gde je bio) - za JSON neuspeha.
        self.last_jump: tuple[tuple[int, int], tuple[int, int]] | None = None

    def ready(self) -> str | None:
        """None = ruke smeju da rade; inace razlog zasto ne."""
        if self.operator_hold:
            return OPERATOR_STOP
        if self.away:
            return self.away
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
            if self.backend.now() - self._clicked_at < AFTER_CLICK_JUMP_SECONDS:
                log.info("    kursor pomeren posle klika %s -> %s (igra) - ruke nastavljaju", self._at, (x, y))
                self._at = (x, y)
                return
            self.last_jump = (self._at, (x, y))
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
        self._clicked_at = float("-inf")   # skok posle klika vazi samo dok posao traje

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

    def _swing_point(self, start: tuple[int, int], target: tuple[int, int]) -> tuple[int, int]:
        """Gde brz zamah stane: malo pre cilja (SWING_REACH puta) i malo u stranu."""
        dx, dy = target[0] - start[0], target[1] - start[1]
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        reach = self.rng.uniform(*SWING_REACH)
        aside = self.rng.uniform(*SWING_ASIDE_PX) * self.rng.choice((-1, 1))
        return self._clamp(start[0] + dx * reach - uy * aside, start[1] + dy * reach + ux * aside, OVERSHOOT_EDGE_PX)

    def _partway(self, here: tuple[int, int], target: tuple[int, int]) -> tuple[int, int]:
        """Prva od dve ispravke: deo ostatka puta od here do cilja, malo u stranu."""
        dx, dy = target[0] - here[0], target[1] - here[1]
        dist = math.hypot(dx, dy)
        reach = self.rng.uniform(*CORRECTION_REACH)
        aside = self.rng.uniform(-CORRECTION_ASIDE_PX, CORRECTION_ASIDE_PX)
        return self._clamp(here[0] + dx * reach - dy / dist * aside, here[1] + dy * reach + dx / dist * aside,
                           OVERSHOOT_EDGE_PX)

    def _travel(self, end: tuple[int, int], seconds: float, curve: float = 1.0, pause: float = 0.0) -> None:
        """Jedna putanja od trenutnog mesta kursora do end (seconds bez zastoja); sve tacke ostaju u bounds."""
        start = self.backend.cursor()
        path = mouse_path(start, end, self.rng, curve=curve, pause=pause, duration=seconds)
        # Ako kursor krece spolja (van bounds), ne hvata se na ivicu u jednom koraku.
        clamp = self.bounds is None or self.bounds.contains(*start)
        for step, (px, py, wait) in enumerate(path):
            self.backend.sleep(wait)
            self._check_cursor()
            if step % FOCUS_CHECK_EVERY_STEPS == 0:
                self._check_focus()
            if clamp and step < len(path) - 1:  # krajnja tacka je tacno cilj
                px, py = self._clamp(px, py)
            if (px, py) == self._at and step < len(path) - 1:
                continue   # spor deo pokreta: kursor jos nije presao ceo piksel (pravi mis tada nista ne javlja)
            self.backend.move(px, py)
            self._at = (px, py)
            if self.trace is not None:
                self.trace.append((px, py))

    def _stroke(self, start: tuple[int, int], end: tuple[int, int], pace: float, curve: float = 1.0,
                pause: float = 0.0) -> list:
        """Potez plana: ["go", kraj, sekundi, krivina, zastoj, osnovno vreme]."""
        distance = math.hypot(end[0] - start[0], end[1] - start[1])
        return ["go", end, travel_seconds(distance, self.rng) * pace, curve, pause, base_seconds(distance)]

    def _plan(self, start: tuple[int, int], target: tuple[int, int], pace: float, pause: float,
              overshoot: bool, precise: bool, extras: bool = True) -> list[list]:
        """Potezi i zastoji jednog pokreta, pre nego sto krene (da se zna koliko traje).

        extras=False (malo vremena): bez preleta i bez druge ispravke - zamah i jedna ispravka.
        """
        distance = math.hypot(target[0] - start[0], target[1] - start[1])
        if (extras and overshoot and distance > OVERSHOOT_MIN_DISTANCE
                and self.rng.random() < OVERSHOOT_CHANCE):
            beyond = self._overshoot_point(start, target)
            return [self._stroke(start, beyond, pace, pause=pause),
                    ["rest", self.rng.uniform(0.08, 0.20)],          # ruka shvati da je prosla cilj
                    self._stroke(beyond, target, pace * self.rng.uniform(*CORRECTION_SLOWNESS), CORRECTION_CURVE)]
        if precise and distance >= SWING_MIN_DISTANCE:
            swing = self._swing_point(start, target)
            plan = [self._stroke(start, swing, pace * SWING_SHARE, pause=pause)]
            here = swing
            if (extras and math.hypot(target[0] - here[0], target[1] - here[1]) >= SECOND_CORRECTION_MIN_PX
                    and self.rng.random() < SECOND_CORRECTION_CHANCE):
                part = self._partway(here, target)
                plan += [["rest", self.rng.uniform(*SWING_SETTLE_SECONDS)],
                         self._stroke(here, part, pace * self.rng.uniform(*CORRECTION_SLOWNESS), CORRECTION_CURVE)]
                here = part
            return plan + [["rest", self.rng.uniform(*SWING_SETTLE_SECONDS)],
                           self._stroke(here, target, pace * self.rng.uniform(*CORRECTION_SLOWNESS), CORRECTION_CURVE)]
        return [self._stroke(start, target, pace, pause=pause)]

    @staticmethod
    def _plan_seconds(plan: list[list]) -> float:
        return sum(step[1] if step[0] == "rest" else step[2] + step[4] for step in plan)

    @staticmethod
    def _squeeze(plan: list[list], budget: float) -> list[list] | None:
        """Potezi brze, da ceo plan stane u budget (nijedan brze od HURRY_MIN_PACE osnovnog vremena); None = ne staje."""
        fixed = sum(step[1] if step[0] == "rest" else step[4] for step in plan)
        goes = [step for step in plan if step[0] == "go"]
        floors = [min(step[2], HURRY_MIN_PACE * step[5]) for step in goes]
        normal = sum(step[2] for step in goes)
        room = budget - fixed
        if room < sum(floors) - 1e-9:
            return None
        share = 1.0 if normal - sum(floors) <= 1e-9 else min(1.0, (room - sum(floors)) / (normal - sum(floors)))
        for step, floor in zip(goes, floors):
            step[2] = floor + (step[2] - floor) * share
        return plan

    def move_to(self, x: int, y: int, slowness: float = 1.0, overshoot: bool = True, precise: bool = True,
                budget: float | None = None) -> bool:
        """Kursor tacno na (x, y), kao ruka (R2.2d): svaki pokret svojim tempom, ponekad zastoj na pola puta.

        precise: (x, y) je tacka klika - brz zamah stane malo pored cilja, pa 1-2 kratke, spore ispravke.
        False (lutanje, pogled na natpis): jedan potez. overshoot: dug pokret ponekad prodje iza cilja
        pa se vrati (redji slucaj od zamaha). Svaka tacka putanje ide kroz _travel (i u trace).
        budget: najvise ovoliko sekundi. Obican pokret koji ne staje postaje zamah i jedna ispravka, brze
        (_squeeze); ako ni to ne staje, kursor se ne pomera i vraca se False. Inace True.
        """
        if self.bounds is not None and not self.bounds.contains(x, y):
            raise HandsStopped("cilj (%d, %d) je van prozora igre" % (x, y))
        self._check_focus()
        self._check_cursor()
        target = (int(x), int(y))
        start = self.backend.cursor()
        distance = math.hypot(target[0] - start[0], target[1] - start[1])
        pace = slowness * self.rng.uniform(*TEMPO)
        pause = 0.0
        if distance >= MID_PAUSE_MIN_DISTANCE and self.rng.random() < MID_PAUSE_CHANCE:
            pause = self.rng.uniform(*MID_PAUSE_SECONDS)
        plan = self._plan(start, target, pace, pause, overshoot, precise)
        if budget is not None and self._plan_seconds(plan) > budget:
            plan = self._squeeze(self._plan(start, target, pace, 0.0, overshoot, precise, extras=False), budget)
            if plan is None:
                return False
        for step in plan:
            if step[0] == "rest":
                self.backend.sleep(step[1])
            else:
                self._travel(step[1], step[2], curve=step[3], pause=step[4])
        return True

    def click(self, x: int, y: int) -> None:
        self.move_to(x, y)
        self._pause(*CLICK_HESITATE_SECONDS)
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
        self._clicked_at = self.backend.now()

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

    def tap(self, name: str) -> None:
        """Jedan pritisak tastera igre posle kratkog oklevanja; igrac koji drzi mis ili igra van prvog plana: HandsStopped."""
        self.keep_watch()
        self._check_focus()
        self._check_cursor()
        self._pause(*KEY_HESITATE_SECONDS)
        self._check_focus()
        self._check_cursor()
        self.press(name)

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
