"""Lazni svet za testove ruku na kruznom meniju: predmeti na ekranu, meni od natpisa (OCR) i dogadjaji moda.

Koriste ga test_sims_pie.py i test_sims_actions.py. Nista ne pomera pravi mis i ne slika pravi ekran.
"""

import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hands import screen  # noqa: E402
from simsbot.hands.input import KEYS  # noqa: E402
from hands_fakes import CHAR, FakeBackend, line  # noqa: E402


T_KEYS = {}


def key(text):
    """Kljuc teksta kakav mod salje; tekst je u laznom STBL-u."""
    code = T_KEYS.setdefault(text, 0x100 + len(T_KEYS))
    return {"key": "0x%X" % code}


class Strings:
    @property
    def strings(self):
        return {int(k, 16) if isinstance(k, str) else k: t for t, k in ((t, c) for t, c in T_KEYS.items())} if False else \
            {code: text for text, code in T_KEYS.items()}


STRINGS = Strings()
CATS = [7000]


def item(text, item_id):
    return {"kind": "item", "text": text, "id": item_id}


def category(text, children, special=None):
    CATS[0] += 1
    return {"kind": "cat", "text": text, "children": children, "special": special, "key": str(CATS[0])}


class Events:
    def __init__(self):
        self.items = []

    def add(self, event):
        self.items.append(dict(event, n=len(self.items) + 1))

    def last_n(self):
        return len(self.items)

    def since(self, n, what):
        return [e for e in self.items if e["n"] > n and e["what"] == what]


class FakeWorld:
    """Predmeti na ekranu i kruzni meni od natpisa. Klik na predmet daje 'menu' dogadjaj, kao mod."""
    RING = 140

    def __init__(self, objects):
        self.objects = objects
        self.events = Events()
        self.menu = None            # {"entries", "stack": [entries...], "center", "page"}
        self.game_menu = False
        self.esc_opens_game_menu = False
        self.hover_enabled = True
        self.hidden = set()         # natpisi koje citanje nikad ne vidi
        self.crop_only = set()      # natpisi koje vidi samo uvecano citanje isecka
        self.garble = {}            # natpis -> kako ga citanje pogresno cita
        self.selected = []
        self.refuse_select = False  # cuvar moda odbija izbor (dogadjaj 'ignored'), meni ostaje otvoren
        self.decoys = []            # [(natpis, x, y)] - isti tekst negde drugde na ekranu (HUD, prozor...)
        self.region = None
        self.wall = (100, 100, 300, 400)

    # ---- predmeti
    def _object_at(self, x, y):
        for obj in self.objects:
            x0, y0, x1, y1 = obj["rect"]
            if x0 <= x <= x1 and y0 <= y <= y1:
                return obj
        return None

    def hover(self, x, y):
        if not self.hover_enabled:
            return
        obj = self._object_at(x, y)
        self.events.add({"what": "hover", "target_id": obj["id"] if obj else None,
                         "target": obj["name"] if obj else None, "interactable": bool(obj),
                         "pick": {"type": "PICK_OBJECT", "level": obj["level"]} if obj else {"type": "PICK_FLOOR", "level": 0}})

    # ---- meni
    def _event(self, obj):
        items, cats = [], {}

        def walk(entries, parent):
            for entry in entries:
                if entry["kind"] == "item":
                    items.append({"id": entry["id"], "name": key(entry["text"]), "cat": parent, "safe": True})
                else:
                    cats[entry["key"]] = {"name": key(entry["text"]), "parent": parent, "special": entry["special"]}
                    walk(entry["children"], entry["key"])

        walk(obj["entries"], None)
        event = {"what": "menu", "target_id": obj["id"], "target": obj["name"], "count": len(items), "items": items,
                 "categories": cats, "pick": {"type": "PICK_OBJECT", "level": obj["level"]}}
        if obj.get("want"):
            event["want"] = {"item_id": obj.get("want_id", 1), "how": "aop", "more": False, "path": [key(t) for t in obj["want"]]}
        return event

    def _visible_entries(self):
        """Natpisi koje meni trenutno crta (u posebnoj kategoriji 'More' su stavke tek posle klika na nju)."""
        out = []
        for entry in self.menu["stack"][-1]:
            out.append(entry)
            if entry["kind"] == "cat" and entry["special"] == "MORE_CATEGORY" and self.menu["page"] >= 1:
                out.extend(entry["children"])
        return [e for e in out if not (e["kind"] == "cat" and e["special"] == "MORE_CATEGORY" and e in self._moved())] \
            if False else out

    def _moved(self):
        return []

    def _slots(self):
        """[(entry, levo, gore, sirina)] - natpisi rasporedjeni u krug oko tacke klika."""
        entries = self._visible_entries()
        cx, cy = self.menu["center"]
        slots = []
        for i, entry in enumerate(entries):
            angle = math.radians(-90 + 360.0 * i / len(entries))
            width = sum(len(w) for w in entry["text"].split()) * CHAR + CHAR * (len(entry["text"].split()) - 1)
            x = cx + self.RING * math.cos(angle)
            y = cy + self.RING * math.sin(angle)
            slots.append((entry, x - width / 2, y - 7, width))
        return slots

    def slot_center(self, text):
        for entry, left, top, width in self._slots():
            if entry["text"] == text:
                return left + width / 2, top + 7
        raise KeyError(text)

    def lines(self, crop=False):
        found = []
        if self.menu:
            for entry, left, top, width in self._slots():
                text = entry["text"]
                if text in self.hidden or (text in self.crop_only and not crop):
                    continue
                found.append(line(self.garble.get(text, text), left, top))
        found += [line(text, x, y) for text, x, y in self.decoys]
        if self.game_menu:
            found += [line("Resume Game", 800, 400), line("Options", 800, 450), line("Save Game", 800, 500)]
        return found

    # ---- ulazi
    def click(self, x, y):
        if self.menu:
            for entry, left, top, width in self._slots():
                if left <= x <= left + width and top <= y <= top + 14:
                    self._choose(entry)
                    return
            self.menu = None          # klik u prazno zatvara meni
            return
        obj = self._object_at(x, y)
        if obj is not None:
            self.menu = {"stack": [obj["entries"]], "center": (x, y), "page": 0}
            self.events.add(self._event(obj))
        elif self.wall[0] <= x <= self.wall[2] and self.wall[1] <= y <= self.wall[3]:
            self.menu = {"stack": [[item("Build Mode", 99)]], "center": (x, y), "page": 0}
            self.events.add({"what": "menu", "target_id": None, "target": None, "count": 1, "categories": {},
                             "items": [{"id": 99, "name": key("Build Mode"), "cat": None, "safe": True}],
                             "pick": {"type": "PICK_WALL", "level": 0}})

    def _choose(self, entry):
        if entry["kind"] == "item" and self.refuse_select:
            self.events.add({"what": "select", "choice_id": entry["id"], "ok": False, "ignored": True})
        elif entry["kind"] == "item":
            self.selected.append(entry["id"])
            self.events.add({"what": "select", "choice_id": entry["id"], "ok": True})
            self.menu = None
        elif entry["special"] == "MORE_CATEGORY":
            self.menu["page"] += 1
        else:
            self.menu["stack"].append(entry["children"])

    def key(self, scan):
        if scan != KEYS["esc"][0]:
            return
        if self.game_menu:
            self.game_menu = False
        elif self.menu and self.esc_opens_game_menu:
            self.game_menu = True
        else:
            self.menu = None

    def wheel(self, pos, notches):
        pass

    def char(self, ch):
        pass

    def image(self):
        return None

    # ---- slika i citanje isecka
    def grab(self, region):
        self.region = region
        return np.zeros((8, 8, 4), dtype=np.uint8)

    def read_crop(self, image, scale):
        region, shifted = self.region, []
        for found in self.lines(crop=True):
            left, top, width, height = found.box
            if region.x <= left and left + width <= region.x + region.w and region.y <= top and top + height <= region.y + region.h:
                words = [screen.Word(w.text, w.x - region.x, w.y - region.y, w.w, w.h) for w in found.words]
                shifted.append(screen.Line(found.text, words))
        return shifted


class WorldBackend(FakeBackend):
    """Lazne ruke koje javljaju svetu i hover; on_sleep (ako je zadat) se zove posle svakog cekanja (lazni mod)."""

    on_sleep = None

    def move(self, x, y):
        super().move(x, y)
        self.ui.hover(x, y)

    def sleep(self, seconds):
        super().sleep(seconds)
        if self.on_sleep is not None:
            self.on_sleep()


def fridge_entries():
    return [item("Have a Quick Meal", 11), item("Grab a Snack", 12), item("Cook", 13), item("Clean", 14),
            category("More Choices", [item("Cook Dinner", 15)], special="MORE_CATEGORY")]


def objects():
    return [{"id": 101, "name": "Fridge", "type": "object_fridge", "level": 0, "rect": (900, 490, 1020, 580),
             "entries": fridge_entries(), "want": ["Have a Quick Meal"], "want_id": 11},
            {"id": 102, "name": "Stove", "type": "object_stove", "level": 0, "rect": (1100, 490, 1220, 580),
             "entries": [item("Cook", 21), item("Clean", 22)]},
            {"id": 103, "name": "Plant", "type": "object_plant", "level": 1, "rect": (1300, 490, 1400, 580),
             "entries": [item("Water", 31)]},
            {"id": 104, "name": "Mia", "type": "sim", "level": 0, "rect": (500, 700, 560, 800),
             "entries": [category("Friendly", [item("Chat", 41), item("Tell Joke", 42)]), item("Hug", 43)]}]
