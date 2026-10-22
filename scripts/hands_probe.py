"""Proba "ruku" u pravoj igri (faza R): LUMI-ne ruke i oci bez LUMI.

Stoji umesto Sims bota. Kad mod javi da je prozor otvoren, proba ga resava istim
postupkom koji ce koristiti LUMI (simsbot/hands/windows.py): kursor "cita"
spisak, pa klikne izabrani red (kod recepata: recept, pa velicinu); u polje za
tekst prvo klikne, pa kuca. Sta ce izabrati odlucuje sama proba (red otprilike
na dve trecine spiska) - ovde se gledaju ruke, ne izbor.

Slike i nalazi idu u logs/hands/<vreme>/. Sims bot sada ima ruke (src/sims_bot.py,
LUMI bira u prozorima); ova proba ostaje za merenje i slike, a ne radi zajedno sa botom (isti port).
Proba sveta (kamera, klik na predmet, kruzni meni) je u scripts/world_probe.py.

Pokretanje (Sims bot mora biti ugasen, igra otvorena sa ucitanim sejvom):

    .venv\\Scripts\\python.exe scripts\\hands_probe.py

Zatim u igri: klikni frizider pa "Cook...", ili u konzoli (Ctrl+Shift+C):

    lumi.window picker
    lumi.window text
    lumi.window ok

i ne diraj mis dok se prozor ne zatvori. Ctrl+C gasi probu; mod se tada vraca na staro.

    .venv\\Scripts\\python.exe scripts\\hands_probe.py look

samo uslika igru i procita tekst (5 s posle pokretanja - prebaci se u igru).

Kako se R2.0 (zivi kursor) proverava u igri: pokreni probu, prebaci se u igru i
ne diraj mis. Kursor stoji potpuno mirno (bez drhtanja i sitnog
pomeranja); na 20-60 s jedan miran pokret ka simu, potrebama ili satu, i tamo
ostane; nikad ne klikce (izmena 2026-10-22 posle probe u igri). "Cook..." se i dalje
resava, a lutanje i prozor se nikad ne preklapaju (isti radnik). Pomeri mis -
ruke stanu ("Ruke stoje: igrac koristi mis" u logu), a posle 10 s mira nastave
("Ruke nastavljaju posle 10 s mira"). Opcija --no-idle iskljucuje i taj retki pokret.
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
from simsbot.hands import screen, windows  # noqa: E402
from simsbot.hands.idle import Idler  # noqa: E402
from simsbot.hands.input import PLAYER_QUIET_SECONDS, Hands, HandsStopped, WinBackend  # noqa: E402
from simsbot.hands.windows import HandsWorker, Target, Task, Typing, WindowHands  # noqa: E402
from simsbot.server import StateServer  # noqa: E402
from simsbot.strings import GameStrings, loc_text  # noqa: E402

log = logging.getLogger("hands-probe")

SETTLE_SECONDS = 1.3      # prozor se otvara uz animaciju
FOCUS_WAIT_SECONDS = 15.0
TEST_TEXT = "Lumi test 7"
MAX_SHOTS = 10            # slika po prozoru (cuvanje slike traje ~0,3 s)
# Citanje spiska: osnova + po redu, najvise ovoliko.
READ_BASE_SECONDS, READ_PER_ROW_SECONDS, READ_MAX_SECONDS = 2.0, 0.5, 10.0
AREA_CACHE_SECONDS = 5.0  # prozor igre za lutanje se trazi najvise na svakih ovoliko


class RecordingEyes:
    """Oci koje svaki pogled sacuvaju kao sliku i procitan tekst, za pregled posle probe."""

    def __init__(self, eyes, out_dir: Path, number: int, report: dict) -> None:
        self.eyes, self.out, self.number, self.report = eyes, out_dir, number, report
        self.count = 0

    def look(self, scale: int = 1):
        started = time.perf_counter()
        view = self.eyes.look(scale)
        took = round((time.perf_counter() - started) * 1000)
        self.count += 1
        if self.count <= MAX_SHOTS and view.image is not None:
            name = f"{self.number:02d}-{self.count:02d}"
            screen.save_png(self.out / f"{name}.png", view.image)
            (self.out / f"{name}.json").write_text(json.dumps(
                {"rect": [view.rect.x, view.rect.y, view.rect.w, view.rect.h], "look_ms": took, "scale": scale,
                 "lines": [{"text": line.text, "box": [round(v) for v in line.box]} for line in view.lines]},
                ensure_ascii=False, indent=1), encoding="utf-8")
            if screen.is_blank(view.image):
                self.report["notes"].append("slika je jednobojna - da li je igra u pravom fullscreen-u?")
        self.report["looks"].append({"n": self.count, "ms": took, "lines": len(view.lines), "scale": scale})
        return view


class Probe:
    def __init__(self, out_dir: Path, strings: GameStrings, idle: bool = True) -> None:
        self.out = out_dir
        self.strings = strings
        self.hands = Hands(WinBackend())
        self.hands.on_player = self._on_player
        self.eyes = windows.Eyes()
        self._area_cache: tuple[float, screen.Rect | None] = (float("-inf"), None)
        # Jedan radnik: prozor i lutanje se nikad ne preklapaju.
        self.worker = HandsWorker(idle=Idler(self.hands, self._area).step if idle else None)
        self._lock = threading.Lock()
        self._state: dict = {}
        self._command: dict | None = None
        self._busy = False
        self._seen: set = set()
        self._closed: dict[int, threading.Event] = {}
        self._count = 0
        self._connected = False

    def _area(self) -> screen.Rect | None:
        """Prozor igre za lutanje (pamti se AREA_CACHE_SECONDS)."""
        at, rect = self._area_cache
        now = time.monotonic()
        if now - at >= AREA_CACHE_SECONDS:
            found = screen.find_game_window()
            rect = found[1] if found else None
            self._area_cache = (now, rect)
        return rect

    def _job_done(self, result, error) -> None:
        if error is not None:  # _run se pokvario pre svog try: bez ovoga _busy ostaje True
            log.error("Posao ruku nije uspeo", exc_info=error)
            with self._lock:
                self._busy = False

    def _on_player(self, paused: bool) -> None:
        if paused:
            log.info("Ruke stoje: igrac koristi mis")
        else:
            log.info("Ruke nastavljaju posle %d s mira", PLAYER_QUIET_SECONDS)

    # ------------------------------------------------------------ veza sa modom
    def on_state(self, payload: dict) -> dict:
        state = payload.get("state") or {}
        start = None
        with self._lock:
            self._state = state
            if not self._connected:
                self._connected = True
                log.info("Igra je povezana (mod %s). Cekam prozor: \"Cook...\" na frizideru ili lumi.window.",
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
            self.worker.submit(lambda: self._run(start), self._job_done)
        reply = {"ok": True, "action": None, "want_options": False, "windows": True}
        if command:
            reply["window"] = command
        return reply

    def _outcome(self, dialog_id: int) -> dict:
        with self._lock:
            last = self._state.get("last_dialog") or {}
        return last if last.get("id") == dialog_id else {}

    def _force(self, window: dict, answer: dict) -> bool:
        """Ruke nisu uspele: neka mod sam preda odgovor, da igra ne ostane zaglavljena."""
        with self._lock:
            self._command = dict(answer, id=window["id"])
        return self._closed[window["id"]].wait(4.0)

    # ------------------------------------------------------------ sta treba uraditi
    def _text(self, loc) -> str | None:
        return loc_text(loc, self.strings)

    def _button(self, window: dict, cancel: bool = False) -> str | None:
        for choice in window.get("choices") or []:
            if (choice["id"] == window.get("cancel_id")) == cancel:
                label = self._text(choice.get("label"))
                if label:
                    return label
        return None

    def _plan(self, window: dict) -> tuple[Task, dict, list[str]]:
        """(posao za ruke, odgovor koji bi mod predao, natpisi redova za citanje)."""
        kind = window.get("type")
        if kind == "picker":
            names, seen = [], set()
            rows = window.get("rows") or []
            for row in rows:
                row["_name"] = self._text(row.get("name")) or row.get("sim") or self._text({"key": row.get("def")})
                if row["_name"] and row["_name"] not in seen:
                    seen.add(row["_name"])
                    names.append(row["_name"])
            allowed = [r for r in rows if r.get("enabled") and r["_name"]]
            if not allowed:
                return Task(), {"response": "cancel"}, names
            row = allowed[len(allowed) * 2 // 3]
            clicks = [Target(row["_name"])]
            serving = self._text(row.get("serving"))
            if serving:
                clicks.append(Target(serving, below=row["_name"]))
            log.info("  biram: %s%s (red %s)", row["_name"], " / " + serving if serving else "", row["id"])
            return Task(clicks=clicks, rows=names), {"response": "ok", "picks": [row["id"]]}, names
        ok = self._button(window) or "OK"
        if kind == "text":
            inputs = window.get("inputs") or []
            answer = {"response": "ok", "text": {inputs[0]["name"]: TEST_TEXT} if inputs else None}
            return Task(typing=[Typing(TEST_TEXT)], clicks=[Target(ok, button=True)]), answer, []
        return Task(clicks=[Target(ok, button=True)]), {"response": "ok"}, []

    # ------------------------------------------------------------ jedan prozor
    def _run(self, window: dict) -> None:
        self._count += 1
        report = {"n": self._count, "id": window["id"], "type": window.get("type"), "kind": window.get("kind"),
                  "title": self._text(window.get("title_text")), "text": self._text(window.get("body_text")),
                  "window": window, "looks": [], "notes": []}
        log.info("PROZOR %d (%s, %s): %s", report["n"], window.get("type"), window.get("kind"),
                 report["title"] or report["text"] or "bez naslova")
        closed = self._closed[window["id"]]
        solver = WindowHands(self.hands, RecordingEyes(self.eyes, self.out, self._count, report), closed.is_set)
        try:
            self._wait_focus()
            time.sleep(SETTLE_SECONDS)
            task, answer, names = self._plan(window)
            report["task"] = {"clicks": [vars(t) for t in task.clicks], "typing": [vars(t) for t in task.typing]}
            report["answer"] = answer
            if names:
                reading = min(READ_MAX_SECONDS, READ_BASE_SECONDS + READ_PER_ROW_SECONDS * len(names))
                log.info("  citam spisak (%d naziva) %.1f s", len(names), reading)
                solver.browse(names, lambda: True, reading, reading)
            outcome = solver.solve(task) if (task.clicks or task.typing) else windows.Outcome(False, "nema sta da se izabere")
            report["hands"] = {"ok": outcome.ok, "why": outcome.why, "steps": outcome.steps, "stopped": outcome.stopped}
            for step in outcome.steps:
                log.info("  %s", step)
            log.info("  RUKE: %s (%s)", "USPELE" if outcome.ok else "NISU USPELE", outcome.why)
            if not outcome.ok and not outcome.stopped:
                forced = self._force(window, answer)
                report["forced"] = forced
                log.info("  mod sam predaje odgovor: %s", "zatvoren" if forced else "NIJE zatvoren")
            elif outcome.stopped:
                log.info("  Prozor ostaje tebi (mod ga sam zatvara posle 90 s).")
        except HandsStopped as exc:
            report["notes"].append("ruke stale: %s" % exc)
            log.info("  RUKE STALE: %s. Prozor ostaje tebi (mod ga sam zatvara posle 90 s).", exc)
        except Exception as exc:
            report["notes"].append("greska: %r" % exc)
            log.exception("  greska u probi")
        finally:
            self.hands.release()
            result = self._outcome(window["id"])
            report["outcome"] = {k: result.get(k) for k in ("chosen", "picks", "typed", "by", "events", "open_seconds")}
            (self.out / f"{report['n']:02d}-report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            log.info("  IGRA PRIMILA: odgovor %s, izbor %s, tekst %s (predao: %s, otvoren %s s)",
                     result.get("chosen"), result.get("picks"), result.get("typed"), result.get("by"),
                     result.get("open_seconds"))
            with self._lock:
                self._busy = False

    def _wait_focus(self) -> None:
        deadline = time.monotonic() + FOCUS_WAIT_SECONDS
        reason = self.hands.ready()
        while reason and time.monotonic() < deadline:
            time.sleep(0.5)
            reason = self.hands.ready()
        if reason:
            raise HandsStopped(reason)


def look_once(out_dir: Path) -> None:
    """Samo slika i citanje - npr. da se vidi kako se cita kruzni meni."""
    print("Prebaci se u igru - slikam za 5 sekundi...")
    time.sleep(5)
    try:
        view = windows.Eyes().look()
    except HandsStopped as exc:
        print(f"Nije uspelo: {exc} (da li je Sims otvoren?)")
        return
    screen.save_png(out_dir / "look.png", view.image)
    (out_dir / "look.json").write_text(json.dumps(
        {"rect": [view.rect.x, view.rect.y, view.rect.w, view.rect.h],
         "lines": [{"text": line.text, "box": [round(v) for v in line.box]} for line in view.lines]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Sacuvano: {out_dir / 'look.png'} ({len(view.lines)} redova teksta, "
          f"jednobojna: {screen.is_blank(view.image)})")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Proba ruku u igri")
    parser.add_argument("mode", nargs="?", choices=("run", "look"), default="run")
    parser.add_argument("--no-idle", action="store_true", help="iskljuci lutanje kursora izmedju poslova")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=argparse.SUPPRESS)
    args = parser.parse_args()

    out_dir = LOG_DIR / "hands" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.mode == "look":
        look_once(out_dir)
        return 0

    strings = GameStrings(REPO_ROOT / "cache")
    probe = Probe(out_dir, strings, idle=not args.no_idle)
    try:
        server = StateServer(args.port, probe.on_state)
        server.start()
    except OSError as exc:
        print(f"Proba nije pokrenuta: {exc}\nDa li je sims_bot.py jos pokrenut? Ugasi ga pa probaj opet.")
        return 1
    log.info("Proba ruku slusa na 127.0.0.1:%d. Slike i nalazi: %s", args.port, out_dir)
    log.info("U igri: \"Cook...\" na frizideru ili lumi.window picker | text | ok. Ne diraj mis dok ruke rade. "
             "Ctrl+C za kraj.")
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
