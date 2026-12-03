"""Lazni svet za testove ruku na kruznom meniju: predmeti na ekranu, meni od natpisa (OCR) i dogadjaji moda.

Koriste ga test_sims_pie.py i test_sims_actions.py. Nista ne pomera pravi mis i ne slika pravi ekran.
"""

import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot.hands import screen, view  # noqa: E402
from simsbot.hands.input import KEYS  # noqa: E402
from hands_fakes import CHAR, GAME, FakeBackend, line  # noqa: E402

# Dan D: kamera ide W A S D (isto znacenje kao strelice ranije: napred, nazad, levo, desno).
ARROWS = {KEYS[key][0]: name for key, name in (("w", "up"), ("s", "down"), ("a", "left"), ("d", "right"))}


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
        self.select_says_no = False  # igra vrati "ne" za izbor, a radnju ipak stavi u red (proba 29.11.)
        self.decoys = []            # [(natpis, x, y)] - isti tekst negde drugde na ekranu (HUD, prozor...)
        self.region = None
        self.wall = (100, 100, 300, 400)
        # Kamera (R2.2b): predmeti sa "pos" se crtaju projekcijom sa "pravim" mernim vrednostima igre.
        self.camera = None          # {"camera": [x, y, z], "target": [x, y, z]} - kao u stanju moda
        self.true_focal = 1.15 * GAME.h
        self.true_mirror = 1
        self.pan_speed = 8.0        # m/s dok se drzi strelica
        self.key_sign = {"forward": 1, "right": 1}
        self.clock = None
        self._down = {}             # strelica -> kad je pritisnuta
        self.pans = []              # (strelica, sekundi)
        self.hover_pos = True       # hover nosi tacku sveta pod kursorom (pick.pos), kao u igri
        self.floor_y = 0.0          # visina poda (pick.pos kad pod kursorom nema predmeta)
        self.hover_on_change = False  # True: hover samo kad se promeni stvar pod kursorom (pick.pos = mesto ulaska)
        self._hovered = None
        self.enter_pos = None       # Enter: kamera skoci na ovu tacku (Sim); None = Enter ne radi nista
        self.enter_after = 0.0      # kamera stigne tek posle ovoliko sekundi (u igri klizi)
        self._enter_due = None
        self.draw_delay = 0.0       # proba 30.11. 20:10: mod javi meni, a igra ga nacrta tek posle ovoliko sekundi
        self.late = {}              # proba 3.12.: natpis -> koliko citanja ga jos ne vidi (meni se jos crta)
        self.ground_menu = False    # klik u prazno zatvori meni, ali otvori nov (klik na zemlju)
        self.sticky_menu = 0        # toliko pokusaja zatvaranja (Esc, klik u prazno) igra ne primi - meni ostaje

    # ---- kamera
    def pose(self):
        return view.Pose.from_state(self.camera) if self.camera else None

    def rect_of(self, obj):
        """Pravougaonik predmeta na ekranu: zadat, ili projekcija polozaja predmeta kroz kameru."""
        if "pos" not in obj:
            return obj["rect"]
        pose = self.pose()
        center = view.project(pose, view.lifted(obj["pos"], obj.get("lift", 0.6)), GAME, self.true_focal,
                              self.true_mirror) if pose else None
        if center is None:
            return (-10 ** 6, -10 ** 6, -10 ** 6 + 1, -10 ** 6 + 1)
        w, h = obj.get("size", (140, 120))
        return (center[0] - w / 2, center[1] - h / 2, center[0] + w / 2, center[1] + h / 2)

    def pick_pos(self, obj, x, y):
        """Tacka igre pod kursorom na predmetu (kao 'pick' u igri): na visini tela predmeta."""
        pose = self.pose()
        if pose is None or "pos" not in obj:
            return None
        point = view.unproject_to_height(pose, (x, y), GAME, self.true_focal, self.true_mirror,
                                         obj["pos"][1] + obj.get("lift", 0.6))
        return [round(v, 3) for v in point] if point else None

    def focus(self, obj_id):
        """Kao focus_on_object u igri: kamera skoci na predmet (isti ugao i daljina)."""
        obj = next((o for o in self.objects if o["id"] == obj_id and "pos" in o), None)
        if obj is None or self.camera is None:
            return
        offset = [c - t for c, t in zip(self.camera["camera"], self.camera["target"])]
        target = [float(v) for v in obj["pos"]]
        self.camera = {"camera": [t + o for t, o in zip(target, offset)], "target": target}

    def _pan(self, name, seconds):
        self.pans.append((name, round(seconds, 2)))
        pose = self.pose()
        if pose is None:
            return
        forward, right, _ = pose.basis()
        ground_forward = view._norm((forward[0], 0.0, forward[2]))
        ground_right = view._norm((right[0], 0.0, right[2]))
        axis = ground_forward if name in ("up", "down") else tuple(self.true_mirror * v for v in ground_right)
        sign = (1 if name in ("up", "right") else -1) * self.key_sign["forward" if name in ("up", "down") else "right"]
        step = [sign * v * self.pan_speed * seconds for v in axis]
        self.camera = {"camera": [c + d for c, d in zip(self.camera["camera"], step)],
                       "target": [t + d for t, d in zip(self.camera["target"], step)]}

    # ---- predmeti
    def _object_at(self, x, y):
        for obj in self.objects:
            x0, y0, x1, y1 = self.rect_of(obj)
            if x0 <= x <= x1 and y0 <= y <= y1:
                return obj
        return None

    def hover(self, x, y):
        if not self.hover_enabled:
            return
        obj = self._object_at(x, y)
        if self.hover_on_change:
            # Kao has_choices u igri (verovatno): hover tek kad kursor predje na drugu stvar.
            if self._hovered == (obj["id"] if obj else None) and self.events.items:
                return
            self._hovered = obj["id"] if obj else None
        pick = {"type": "PICK_OBJECT", "level": obj["level"]} if obj else {"type": "PICK_FLOOR", "level": 0}
        pose = self.pose()
        if self.hover_pos and pose is not None:
            # Tacka sveta pod kursorom, kao 'pick.pos' u igri: na telu predmeta ili na podu.
            point = (self.pick_pos(obj, x, y) if obj and "pos" in obj else
                     view.unproject_to_height(pose, (x, y), GAME, self.true_focal, self.true_mirror, self.floor_y))
            if point is not None:
                pick["pos"] = [round(v, 3) for v in point]
        self.events.add({"what": "hover", "target_id": obj["id"] if obj else None,
                         "target": obj["name"] if obj else None, "interactable": bool(obj), "pick": pick})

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
                 "categories": cats, "pick": {"type": "PICK_OBJECT", "level": obj["level"],
                                              "pos": self.pick_pos(obj, *self.menu["center"])}}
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

    def _now(self):
        return self.clock.now if self.clock is not None else 0.0

    def _drawn(self):
        return self._now() - self.menu.get("at", -1e9) >= self.draw_delay

    def lines(self, crop=False):
        found = []
        if self.menu and self._drawn():
            for entry, left, top, width in self._slots():
                text = entry["text"]
                if text in self.hidden or (text in self.crop_only and not crop):
                    continue
                if self.late.get(text, 0) > 0:
                    self.late[text] -= 1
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
            if self.sticky_menu > 0:
                self.sticky_menu -= 1
                return
            self.menu = None          # klik u prazno zatvara meni
            if self.ground_menu:
                self.ground_menu = False
                self.menu = {"stack": [[item("Go Here", 98), item("Sit on Ground", 97)]], "center": (x, y), "page": 0, "at": self._now()}
                self.events.add({"what": "menu", "target_id": None, "target": "terrain", "count": 2, "categories": {},
                                 "items": [{"id": 98, "name": key("Go Here"), "cat": None, "safe": True},
                                           {"id": 97, "name": key("Sit on Ground"), "cat": None, "safe": True}],
                                 "pick": {"type": "PICK_TERRAIN", "level": 0}})
            return
        obj = self._object_at(x, y)
        if obj is not None:
            self.menu = {"stack": [obj["entries"]], "center": (x, y), "page": 0, "at": self._now()}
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
            self.events.add({"what": "select", "choice_id": entry["id"], "ok": not self.select_says_no})
            self.menu = None
        elif entry["special"] == "MORE_CATEGORY":
            self.menu["page"] += 1
        else:
            self.menu["stack"].append(entry["children"])

    def key(self, scan):
        if scan == KEYS["enter"][0] and self.enter_pos is not None and self.camera is not None:
            if self.enter_after and self.clock is not None:
                self._enter_due = self.clock.now + self.enter_after
                return
            self._enter_now()
            return
        if scan in ARROWS:
            self._down[scan] = self.clock.now if self.clock is not None else 0.0
            return
        if scan != KEYS["esc"][0]:
            return
        if self.game_menu:
            self.game_menu = False
        elif self.menu and self.esc_opens_game_menu:
            self.game_menu = True
        elif self.menu and self.sticky_menu > 0:
            self.sticky_menu -= 1
        else:
            self.menu = None

    def _enter_now(self):
        offset = [c - t for c, t in zip(self.camera["camera"], self.camera["target"])]
        target = [float(v) for v in self.enter_pos]
        self.camera = {"camera": [t + o for t, o in zip(target, offset)], "target": target}

    def tick(self):
        """Lazni sat je pomeren: kamera posle Entera stize kad joj dodje vreme."""
        if self._enter_due is not None and self.clock is not None and self.clock.now >= self._enter_due:
            self._enter_due = None
            self._enter_now()

    def key_up(self, scan):
        if scan in ARROWS and scan in self._down:
            started = self._down.pop(scan)
            self._pan(ARROWS[scan], (self.clock.now if self.clock is not None else started) - started)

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
        if hasattr(self.ui, "tick"):
            self.ui.tick()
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


# ---------------------------------------------------------------- lazni mod (strana bota, R2.2)
FRIDGE_TARGET = {"id": 101, "type": "object_fridge", "name": "Fridge", "level": 0}
SIM_TARGET = {"id": 104, "type": "sim", "name": "Mia", "level": 0}
TERMINAL = ("done", "pushed", "failed")


class FakeMod:
    """Mod kakvog vidi bot: odgovara na naloge ruku kao ticker i na 0.5 s salje stanje (ModEvents.feed)."""

    def __init__(self, world, events, clock, labels, batch=7, target=FRIDGE_TARGET, confirm=True):
        self.world, self.events, self.clock = world, events, clock
        self.batch, self.confirm = batch, confirm
        self.items = [{"index": i, "id": "101:5004:%d" % i, "label": label, "status": "waiting", "target": target,
                       "step": None, "attempt": 0, "why": None, "interaction": None} for i, label in enumerate(labels)]
        self.current, self.pie_seen, self.selected_base = 0, 0, 0
        self.focus_calls = []
        self.version, self.seq = "t1", 0
        self.tick_at = self.fed_at = float("-inf")
        self.last_batch = None
        self.window = None      # otvoren prozor igre koji mod javlja botu ({"id": ...})
        self.over = False       # grupa je zatvorena (posle poslednjeg stanja koje je jos nosilo hands_batch)
        self.report_camera = True   # False: igra jos nije javila kameru (stanje bez polozaja kamere)

    def item(self):
        return self.items[self.current] if self.current < len(self.items) else None

    def tick(self):
        now = self.clock.now
        if now - self.tick_at < 0.1:
            return
        self.tick_at = now
        reply = self.events.reply_fields()
        job = reply.get("hands_job")
        self.pie_seen = max(self.pie_seen, reply.get("pie_seen", 0))
        item = self.item()
        if job and item and item["status"] not in TERMINAL and job["batch"] == self.batch and job["index"] == item["index"]:
            self._apply(item, job)
        if item and item["status"] == "clicking" and self.confirm and len(self.world.selected) > self.selected_base:
            item.update(status="done", interaction=900 + item["index"], by="hands", ok=True, result="u redu od igraca")
        finished = self._advance()
        if finished or now - self.fed_at >= 0.5:
            self.feed()

    def _apply(self, item, job):
        attempt = job.get("attempt") or 0
        if job["do"] == "focus" and item.get("focused") != attempt:
            item.update(focused=attempt, status="focus", step="focus", attempt=attempt)
            self.focus_calls.append(attempt)
            self.world.focus(item["target"]["id"])
        elif job["do"] == "clicking" and (item["status"] != "clicking" or item["attempt"] != attempt):
            item.update(status="clicking", step="clicking", attempt=attempt)
            self.selected_base = len(self.world.selected)
        elif job["do"] == "giveup":
            item.update(status="pushed", why=job.get("why"), ok=True, result="ubaceno", by="mod")

    def _advance(self):
        while self.item() is not None and self.item()["status"] in TERMINAL:
            self.current += 1
        if self.item() is None and self.last_batch is None:
            self.last_batch = {"batch": self.batch, "results": [
                {"id": i["id"], "label": i["label"], "ok": bool(i.get("ok")), "result": i.get("result"), "by": i.get("by")}
                for i in self.items]}
            return True
        return False

    def feed(self):
        self.fed_at = self.clock.now
        self.seq += 1
        state = {}
        if self.last_batch is not None:
            state["last_batch"] = self.last_batch     # kao u modu: ostaje u svim kasnijim stanjima
        if not self.over:
            # Poslednje stanje grupe nosi i hands_batch i dogadjaje (mod ga pravi pre nego sto zatvori grupu).
            state["hands_batch"] = {"batch": self.batch, "current": min(self.current, len(self.items) - 1),
                                    "items": [dict(i) for i in self.items]}
            state["pie_events"] = [e for e in self.world.events.items if e["n"] > self.pie_seen]
            camera = self.world.camera if self.report_camera else None
            state["camera"] = {"camera": list(camera["camera"]), "target": list(camera["target"])} if camera else None
            self.over = self.last_batch is not None
        if self.window:
            state["window"] = self.window
        self.events.feed(state, (self.version, self.seq))
