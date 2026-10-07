"""Proba "ruku" u pravoj igri (faza R, korak 0): da li LUMI moze da igra pravim misem i tastaturom.

Stoji umesto Sims bota. Kad mod javi da je prozor otvoren, proba sama uslika
ekran, procita tekst, pomeri kursor na red, klikne, proba potvrdu i kucanje.
Sve slike i nalaze cuva u logs/hands/<vreme>/ - iz njih se vidi sta radi, a sta ne.

Pokretanje (Sims bot mora biti ugasen, igra otvorena sa ucitanim sejvom):

    .venv\\Scripts\\python.exe scripts\\hands_probe.py

Zatim u igri (Ctrl+Shift+C), jedno po jedno - posle svake komande zatvori
konzolu (Esc) i ne diraj mis dok se prozor ne zatvori:

    lumi.window picker
    lumi.window text
    lumi.window ok

Dok proba radi, i pravi prozori igre (npr. "Cook..." na frizideru) ostaju
otvoreni i proba ih resava isto. Ctrl+C gasi probu; mod se tada vraca na staro.

    .venv\\Scripts\\python.exe scripts\\hands_probe.py look

samo uslika igru i procita tekst (5 s posle pokretanja - prebaci se u igru).
"""

import argparse
import json
import logging
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import LOG_DIR, REPO_ROOT  # noqa: E402
from simsbot import DEFAULT_PORT  # noqa: E402
from simsbot.hands import screen  # noqa: E402
from simsbot.hands.input import Hands, HandsStopped, WinBackend  # noqa: E402
from simsbot.server import StateServer  # noqa: E402
from simsbot.strings import GameStrings, loc_text  # noqa: E402

log = logging.getLogger("hands-probe")

SETTLE_SECONDS = 1.3      # prozor se otvara uz animaciju
CLOSE_WAIT_SECONDS = 2.5  # koliko cekamo da mod javi da je prozor zatvoren
FOCUS_WAIT_SECONDS = 15.0
TEST_TEXT = "Lumi test 7"
PICK_ROW = 2              # treci red sa spiska


class Probe:
    def __init__(self, out_dir: Path, strings: GameStrings) -> None:
        self.out = out_dir
        self.strings = strings
        self.hands = Hands(WinBackend())
        self.reader = screen.Reader()
        self._lock = threading.Lock()
        self._state: dict = {}
        self._command: dict | None = None
        self._busy = False
        self._seen: set = set()
        self._closed: dict[int, threading.Event] = {}
        self._count = 0
        self._connected = False
        self._image = None  # poslednja slika iz _look

    # ------------------------------------------------------------ veza sa modom
    def on_state(self, payload: dict) -> dict:
        state = payload.get("state") or {}
        start = None
        with self._lock:
            self._state = state
            if not self._connected:
                self._connected = True
                log.info("Igra je povezana (mod %s). Cekam prozor - u igri ukucaj lumi.window picker.",
                         payload.get("mod_version", "?"))
            last = state.get("last_dialog") or {}
            if last.get("id") in self._closed:
                self._closed[last["id"]].set()
            window = state.get("window")
            if window and window.get("id") not in self._seen and not self._busy:
                self._seen.add(window["id"])
                self._closed[window["id"]] = threading.Event()
                self._busy = True
                start = window
            command, self._command = self._command, None
        if start is not None:
            threading.Thread(target=self._run, args=(start,), name="hands-probe", daemon=True).start()
        reply = {"ok": True, "action": None, "want_options": False, "windows": True}
        if command:
            reply["window"] = command
        return reply

    def _wait_closed(self, dialog_id: int, seconds: float = CLOSE_WAIT_SECONDS) -> bool:
        return self._closed[dialog_id].wait(seconds)

    def _outcome(self, dialog_id: int) -> dict:
        with self._lock:
            last = self._state.get("last_dialog") or {}
        return last if last.get("id") == dialog_id else {}

    def _force(self, window: dict, **answer) -> None:
        """Ruke nisu uspele: neka mod sam preda odgovor, da igra ne ostane zaglavljena."""
        with self._lock:
            self._command = dict(answer, id=window["id"])

    # ------------------------------------------------------------ oci
    def _look(self, name: str, report: dict, marks: list | None = None, scale: int = 1):
        found = screen.find_game_window()
        if found is None:
            raise HandsStopped("prozor igre nije nadjen")
        _, rect = found
        image = screen.capture(rect)
        if screen.is_blank(image):
            report["notes"].append("slika je jednobojna - da li je igra u pravom fullscreen-u?")
        started = time.perf_counter()
        lines = self.reader.read(image, scale)
        took = round((time.perf_counter() - started) * 1000)
        path = self.out / f"{report['n']:02d}-{name}.png"
        screen.save_png(path, image, [(x - rect.x, y - rect.y) for x, y in marks or []])
        (self.out / f"{report['n']:02d}-{name}.json").write_text(json.dumps(
            {"rect": [rect.x, rect.y, rect.w, rect.h], "ocr_ms": took, "scale": scale,
             "lines": [{"text": line.text, "box": [round(v) for v in line.box]} for line in lines]},
            ensure_ascii=False, indent=1), encoding="utf-8")
        report["shots"].append({"name": name, "file": path.name, "lines": len(lines), "ocr_ms": took})
        log.info("  slika %s (procitano %d redova teksta za %d ms)", path.name, len(lines), took)
        self._image = image
        return rect, lines

    def _snap(self):
        """Samo slika, bez citanja i cuvanja."""
        found = screen.find_game_window()
        if found is None:
            raise HandsStopped("prozor igre nije nadjen")
        return screen.capture(found[1])

    def _confirm_candidates(self, rect, before, moving, after, spot, report: dict) -> list[tuple[int, int]]:
        """Dugme za potvrdu nema natpis: trazimo sta je posle klika na red promenilo izgled."""
        height, width = after.shape[:2]
        row_y = spot[1] - rect.y
        spots = screen.changed_spots(before, after, ignore=moving)
        report["changed"] = [list(s) for s in spots[:12]]
        found = []
        for x, y, w, h, area in spots:
            center_x, center_y = x + w // 2, y + h // 2
            if abs(center_y - row_y) < 40:
                continue  # sam red koji se obelezio
            if not (16 <= w <= 220 and 16 <= h <= 140 and area >= 4):
                continue
            if not (0.08 * height < center_y < 0.9 * height and 0.1 * width < center_x < 0.9 * width):
                continue  # ivice ekrana su dugmad same igre (sat, potrebe)
            found.append((rect.x + center_x, rect.y + center_y))
        return found[:2]

    def _find(self, rect, lines, target: str, report: dict, what: str, lowest: bool = False):
        """lowest: medju jednako dobrim uzmi najnize na ekranu (dugme je ispod teksta koji ga pominje)."""
        hits = screen.find_text(lines, target)
        if lowest:
            hits = sorted(hits, key=lambda h: (-round(h.score, 1), -h.y))
        report["finds"].append({"what": what, "target": target,
                                "hits": [{"text": h.text, "score": round(h.score, 2), "at": h.center} for h in hits[:3]]})
        if not hits:
            log.info("  %s \"%s\": NIJE nadjeno na ekranu", what, target)
            return None
        hit = hits[0]
        x, y = rect.x + hit.center[0], rect.y + hit.center[1]
        log.info("  %s \"%s\": nadjeno kao \"%s\" na (%d, %d), slicnost %.2f", what, target, hit.text, x, y, hit.score)
        return x, y

    # ------------------------------------------------------------ jedan prozor
    def _run(self, window: dict) -> None:
        self._count += 1
        report = {"n": self._count, "id": window["id"], "type": window.get("type"), "kind": window.get("kind"),
                  "title": loc_text(window.get("title_text"), self.strings),
                  "text": loc_text(window.get("body_text"), self.strings),
                  "window": window, "shots": [], "finds": [], "steps": [], "notes": [], "closed_by": None}
        log.info("PROZOR %d (%s, %s): %s", report["n"], window.get("type"), window.get("kind"),
                 report["title"] or report["text"] or "bez naslova")
        try:
            self._wait_focus(report)
            self.hands.backend.sleep(SETTLE_SECONDS)
            kind = window.get("type")
            if kind == "picker":
                self._picker(window, report)
            elif kind == "text":
                self._text(window, report)
            else:
                self._choice(window, report)
        except HandsStopped as exc:
            report["notes"].append("ruke stale: %s" % exc)
            log.info("  RUKE STALE: %s. Prozor ostaje tebi (mod ga sam zatvara posle 90 s).", exc)
        except Exception as exc:
            report["notes"].append("greska: %r" % exc)
            log.exception("  greska u probi")
        finally:
            self.hands.release()
            outcome = self._outcome(window["id"])
            report["outcome"] = {k: outcome.get(k) for k in ("chosen", "picks", "typed", "by", "events", "open_seconds")}
            with self._lock:
                report["speed_after"] = self._state.get("speed")
            (self.out / f"{report['n']:02d}-report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            log.info("  ISHOD: zatvorio %s | igra primila: odgovor %s, izbor %s, tekst %s",
                     report["closed_by"] or "niko (jos otvoren)", outcome.get("chosen"), outcome.get("picks"),
                     outcome.get("typed"))
            log.info("  Sledeci prozor moze (lumi.window text / ok, ili \"Cook...\" na frizideru).")
            with self._lock:
                self._busy = False

    def _wait_focus(self, report: dict) -> None:
        deadline = time.monotonic() + FOCUS_WAIT_SECONDS
        reason = self.hands.ready()
        while reason and time.monotonic() < deadline:
            time.sleep(0.5)
            reason = self.hands.ready()
        if reason:
            raise HandsStopped(reason)
        with self._lock:
            report["speed_open"] = self._state.get("speed")

    def _step(self, report: dict, window: dict, name: str, action) -> bool:
        """Jedan pokusaj: uradi, pa cekaj da mod javi da je prozor zatvoren."""
        action()
        closed = self._wait_closed(window["id"])
        report["steps"].append({"step": name, "closed": closed})
        log.info("  %s -> prozor zatvoren? %s", name, "DA" if closed else "ne")
        if closed:
            report["closed_by"] = name
        return closed

    def _give_up(self, report: dict, window: dict, **answer) -> None:
        self._force(window, **answer)
        closed = self._wait_closed(window["id"], 4.0)
        report["steps"].append({"step": "mod", "closed": closed})
        report["closed_by"] = "mod (ruke nisu uspele)" if closed else None
        log.info("  ruke nisu uspele -> mod sam predaje odgovor: %s", "zatvoren" if closed else "NIJE zatvoren")

    def _buttons(self, window: dict) -> list[tuple[int, str]]:
        """(id, natpis) dugmica; Cancel na kraju."""
        found = []
        for choice in window.get("choices") or []:
            label = loc_text(choice.get("label"), self.strings)
            if label:
                found.append((choice["id"], label))
        return sorted(found, key=lambda item: item[0] == window.get("cancel_id"))

    def _picker(self, window: dict, report: dict) -> None:
        rows = [r for r in window.get("rows") or [] if r.get("enabled")]
        if not rows:
            report["notes"].append("nema dozvoljenih redova")
            self._give_up(report, window, response="cancel")
            return
        row = rows[min(PICK_ROW, len(rows) - 1)]
        name = loc_text(row.get("name"), self.strings) or row.get("sim") or loc_text({"key": row.get("def")}, self.strings)
        report["row"] = {"id": row["id"], "name": name}
        rect, lines = self._look("1-open", report)
        spot = self._find(rect, lines, name, report, "red") if name else None
        if spot is None:
            rect, lines = self._look("1-open-x2", report, scale=2)
            spot = self._find(rect, lines, name, report, "red (uvecano)") if name else None
        if spot is None:
            self._give_up(report, window, response="ok", picks=[row["id"]])
            return
        # Dve slike pre klika: sta se izmedju njih razlikuje, krece se samo (igra iza prozora).
        first = self._image
        self.hands.backend.sleep(0.9)
        before = self._snap()
        moving = screen.moving_mask(first, before)
        self.hands.click(*spot)
        log.info("  klik na red")
        self.hands.backend.sleep(0.6)
        rect, lines = self._look("2-clicked", report, [spot])
        after = self._image
        if self._wait_closed(window["id"], 0.3):
            report["closed_by"] = "klik na red"
            return
        if self._step(report, window, "Enter", lambda: self.hands.press("enter")):
            return
        for where in self._confirm_candidates(rect, before, moving, after, spot, report):
            name = "klik na mesto koje se promenilo (%d, %d)" % where
            if self._step(report, window, name, lambda w=where: self.hands.click(*w)):
                return
        if self._step(report, window, "dupli klik na red", lambda: self.hands.double_click(*spot)):
            return
        for button_id, label in self._buttons(window):
            if button_id == window.get("cancel_id"):
                continue
            where = self._find(rect, lines, label, report, "dugme", lowest=True)
            if where and self._step(report, window, "klik na dugme \"%s\"" % label, lambda w=where: self.hands.click(*w)):
                return
        self._look("3-still-open", report, [spot])
        self._give_up(report, window, response="ok", picks=[row["id"]])

    def _text(self, window: dict, report: dict) -> None:
        inputs = window.get("inputs") or []
        field = inputs[0]["name"] if inputs else None
        report["typed_wanted"] = TEST_TEXT
        rect, lines = self._look("1-open", report)
        self.hands.type_text(TEST_TEXT)
        log.info("  ukucano \"%s\" (Unicode)", TEST_TEXT)
        self.hands.backend.sleep(0.4)
        rect, lines = self._look("2-typed", report)
        seen = bool(screen.find_text(lines, TEST_TEXT, 0.7))
        report["steps"].append({"step": "kucanje (unicode)", "seen_on_screen": seen})
        log.info("  tekst se vidi u polju? %s", "DA" if seen else "ne")
        if not seen:
            self.hands.type_text(TEST_TEXT, unicode=False)
            self.hands.backend.sleep(0.4)
            rect, lines = self._look("2-typed-scan", report)
            seen = bool(screen.find_text(lines, TEST_TEXT, 0.7))
            report["steps"].append({"step": "kucanje (scan kodovi)", "seen_on_screen": seen})
            log.info("  drugi nacin kucanja - tekst se vidi? %s", "DA" if seen else "ne")
        if self._step(report, window, "Enter", lambda: self.hands.press("enter")):
            return
        for button_id, label in self._buttons(window):
            if button_id == window.get("cancel_id"):
                continue
            where = self._find(rect, lines, label, report, "dugme", lowest=True)
            if where and self._step(report, window, "klik na dugme \"%s\"" % label, lambda w=where: self.hands.click(*w)):
                return
        self._look("3-still-open", report)
        self._give_up(report, window, response="ok", text={field: TEST_TEXT} if field else None)

    def _choice(self, window: dict, report: dict) -> None:
        rect, lines = self._look("1-open", report)
        buttons = self._buttons(window)
        report["buttons"] = buttons
        for button_id, label in buttons:
            where = self._find(rect, lines, label, report, "dugme", lowest=True)
            if where is None:
                continue
            self.hands.move_to(*where)
            self.hands.backend.sleep(0.3)
            self._look("2-hover", report, [where])
            if self._step(report, window, "klik na dugme \"%s\"" % label, lambda w=where: self.hands.click(*w)):
                return
            break
        if self._step(report, window, "Enter", lambda: self.hands.press("enter")):
            return
        self._look("3-still-open", report)
        first = buttons[0][0] if buttons else "ok"
        self._give_up(report, window, response=first)


def look_once(out_dir: Path) -> None:
    """Samo slika i citanje - npr. da se vidi kako se cita kruzni meni."""
    print("Prebaci se u igru - slikam za 5 sekundi...")
    time.sleep(5)
    found = screen.find_game_window()
    if found is None:
        print("Prozor igre nije nadjen (da li je Sims otvoren?).")
        return
    _, rect = found
    image = screen.capture(rect)
    lines = screen.Reader().read(image)
    screen.save_png(out_dir / "look.png", image)
    (out_dir / "look.json").write_text(json.dumps(
        {"rect": [rect.x, rect.y, rect.w, rect.h],
         "lines": [{"text": line.text, "box": [round(v) for v in line.box]} for line in lines]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Sacuvano: {out_dir / 'look.png'} ({len(lines)} redova teksta, jednobojna: {screen.is_blank(image)})")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Proba ruku u igri")
    parser.add_argument("mode", nargs="?", choices=("run", "look"), default="run")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=argparse.SUPPRESS)
    args = parser.parse_args()

    out_dir = LOG_DIR / "hands" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.mode == "look":
        look_once(out_dir)
        return 0

    strings = GameStrings(REPO_ROOT / "cache")
    probe = Probe(out_dir, strings)
    try:
        server = StateServer(args.port, probe.on_state)
        server.start()
    except OSError as exc:
        print(f"Proba nije pokrenuta: {exc}\nDa li je sims_bot.py jos pokrenut? Ugasi ga pa probaj opet.")
        return 1
    log.info("Proba ruku slusa na 127.0.0.1:%d. Slike i nalazi: %s", args.port, out_dir)
    log.info("U igri: lumi.window picker, pa Esc da zatvoris konzolu, i ne diraj mis. Ctrl+C za kraj.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nProba zavrsena. Slike i nalazi su u", out_dir)
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
