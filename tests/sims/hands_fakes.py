"""Zajednicki lazni ekran i lazne ruke za testove ruku (nista ne pomera pravi mis).

Koriste ih test_sims_hands.py i testovi koji pokrecu ruke bez prave igre.
"""

import random
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hands import screen, windows  # noqa: E402
from simsbot.hands.input import KEYS, Hands  # noqa: E402
from simsbot.hands.windows import WindowHands  # noqa: E402

GAME = screen.Rect(0, 0, 1920, 1200)
CHAR = 9


def line(text, x, y, height=14):
    """Red teksta kakav vraca citanje ekrana: reci sa svojim mestima."""
    words, at = [], x
    for word in text.split():
        width = len(word) * CHAR
        words.append(screen.Word(word, at, y, width, height))
        at += width + CHAR
    return screen.Line(text, words)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeBackend:
    """Lazne ruke: pamte sta su uradile i javljaju laznom prozoru."""

    def __init__(self, clock, ui=None):
        self.clock, self.ui = clock, ui
        self.pos = (300, 300)
        self.exe = "ts4_x64.exe"
        self.events = []
        self.drift_at = None   # posle ovoliko pomeraja "igrac" pomeri mis
        self.leave_at = None   # posle ovoliko pomeraja igra vise nije u prvom planu
        self.operator_at = None  # posle ovoliko pomeraja korisnik ukljuci prekidac (hands.operator_hold)
        self.hands = None        # make_env ga postavi, da lazni prekidac zna cije ruke drzi
        self.moves = 0
        self.released = []     # pusteni tasteri (scan kodovi)

    def sleep(self, seconds):
        self.clock.now += seconds

    def now(self):
        return self.clock.now

    def cursor(self):
        return self.pos

    def foreground_exe(self):
        return self.exe

    def move(self, x, y):
        self.moves += 1
        self.pos = (x, y)
        if self.drift_at is not None and self.moves == self.drift_at:
            self.pos = (x + 80, y + 50)
        if self.leave_at is not None and self.moves == self.leave_at:
            self.exe = "opera.exe"
        if self.operator_at is not None and self.moves == self.operator_at and self.hands is not None:
            self.hands.operator_hold = True

    def button(self, down):
        self.events.append(("down" if down else "up",) + self.pos)
        if down and self.ui is not None:
            self.ui.click(*self.pos)

    def wheel(self, notches):
        self.events.append(("wheel", notches))
        if self.ui is not None:
            self.ui.wheel(self.pos, notches)

    def key(self, scan, down, extended=False):
        if down:
            self.events.append(("key", scan))
            if self.ui is not None:
                self.ui.key(scan)
        else:
            self.released.append(scan)          # posebno, da stare provere spiska dogadjaja ostanu iste
            if self.ui is not None and hasattr(self.ui, "key_up"):
                self.ui.key_up(scan)

    def char(self, ch, down):
        if down:
            self.events.append(("char", ch))
            if self.ui is not None:
                self.ui.char(ch)

    def char_scan(self, ch):
        return None

    def clicks(self):
        return [(x, y) for kind, x, y in (e for e in self.events if e[0] == "down")]


class FakePicker:
    """Spisak kao u igri: vidi se 5 redova; recept sa velicinama se na klik rasiri, obican red se bira klikom."""
    TOP, LEFT, RIGHT, ROW, SUB, SHOWN = 440, 580, 1310, 84, 33, 5

    def __init__(self, rows, sizes=None, disabled=()):
        self.rows, self.sizes, self.disabled = list(rows), dict(sizes or {}), set(disabled)
        self.scroll, self.expanded, self.closed, self.picked = 0, None, False, None

    def items(self):
        y, bottom = self.TOP, self.TOP + self.ROW * self.SHOWN
        for name in self.rows[self.scroll:]:
            if y >= bottom:
                break
            yield "row", name, None, y, self.ROW
            y += self.ROW
            if self.expanded == name:
                for label in self.sizes[name]:
                    yield "size", name, label, y, self.SUB
                    y += self.SUB

    def lines(self):
        found = [line("COOK...", 907, 296, 24), line("Name", 686, 419), line("Price", 1232, 419)]
        for kind, name, label, y, height in self.items():
            found.append(line(name, 667, y + 32) if kind == "row" else line(label, 596, y + 9))
        return found

    def click(self, x, y):
        if self.closed or not self.LEFT <= x <= self.RIGHT:
            return
        for kind, name, label, top, height in list(self.items()):
            if top <= y < top + height:
                if name in self.disabled:
                    return
                if kind == "size":
                    self.picked, self.closed = (name, label), True
                elif name in self.sizes:
                    self.expanded = None if self.expanded == name else name
                else:
                    self.picked, self.closed = (name, None), True
                return

    def wheel(self, pos, notches):
        if self.LEFT <= pos[0] <= self.RIGHT and self.TOP <= pos[1] < self.TOP + self.ROW * self.SHOWN:
            self.scroll = max(0, min(len(self.rows) - self.SHOWN, self.scroll - notches))

    def key(self, scan):
        pass

    def char(self, ch):
        pass

    def image(self):
        return None


def text_window_image():
    """Prozor sa poljem za tekst, sa bojama izmerenim na slici iz igre (logs/hands, 07.10.)."""
    image = np.zeros((1200, 1920, 4), dtype=np.uint8)
    image[:, :, :3] = (42, 31, 20)
    image[464:736, 628:1292, :3] = 255                      # prozor
    for y, value in ((567, 176), (568, 202), (569, 227), (570, 245)):
        image[y, 649:1274, :3] = value                      # gornja ivica polja
    for y, value in ((598, 252), (599, 243), (600, 239)):
        image[y, 649:1274, :3] = value                      # slaba donja ivica
    image[627:736, 628:1292, :3] = 186                      # traka sa dugmicima
    for y in range(639, 676):
        image[y, 744:1176, :3] = 254 - (y - 639)            # dugme OK
    for y in range(687, 724):
        image[y, 744:1176, :3] = 254 - (y - 687)            # dugme Cancel
    image[490:512, 895:1025, :3] = (160, 70, 20)            # naslov (tamna slova)
    return image


class FakeTextWindow:
    """Prozor sa poljem za tekst. Tastatura je isprva u konzoli, kao u probi u igri."""

    def __init__(self, initial=""):
        self.value, self.console, self.focus = initial, "", "console"
        self.closed, self.result = False, None
        self._image = text_window_image()

    def lines(self):
        found = [line("LUMI TEST", 893, 490, 22), line("Type a name for the book.", 643, 533),
                 line("OK", 947, 651), line("Cancel", 933, 699)]
        if self.value:
            found.append(line(self.value, 660, 578))
        if self.console:
            found.append(line(self.console, 8, 10))
        return found

    def click(self, x, y):
        if self.closed:
            return
        if 652 <= x <= 1270 and 571 <= y <= 597:
            self.focus = "field"
        elif 744 <= x <= 1176 and 639 <= y <= 675:
            self.result, self.closed = self.value, True
        elif 744 <= x <= 1176 and 687 <= y <= 723:
            self.result, self.closed = None, True

    def wheel(self, pos, notches):
        pass

    def key(self, scan):
        if scan == KEYS["backspace"][0] and self.focus == "field":
            self.value = self.value[:-1]

    def char(self, ch):
        if self.focus == "field":
            self.value += ch
        else:
            self.console += ch

    def image(self):
        return self._image


class FakeEyes:
    def __init__(self, ui):
        self.ui, self.looks = ui, 0
        self.scales = []   # sa kojom razmerom je svaki pogled trazen

    def look(self, scale=1):
        self.looks += 1
        self.scales.append(scale)
        return windows.View(GAME, self.ui.image(), self.ui.lines())


def setup(ui, seed=7):
    clock = Clock()
    backend = FakeBackend(clock, ui)
    hands = Hands(backend, random.Random(seed))
    solver = WindowHands(hands, FakeEyes(ui), lambda: ui.closed, clock)
    return clock, backend, solver


RECIPES = ["Garden Salad", "Mac and Cheese", "Grilled Cheese", "Rice Cake", "Classic Vanilla Cupcakes",
           "BLT", "Chips and Salsa", "Pancakes", "Fish Tacos", "Scrambled Eggs", "Fruit Parfait", "Chili Con Carne"]
SIZES = {name: ["Single Serving", "Family Size (4)", "Party Size (8)"] for name in RECIPES}
