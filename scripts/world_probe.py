"""Proba sveta u pravoj igri (faza R, R2.1): kamera, klik na predmet, kruzni meni.

Stoji umesto Sims bota (isti port, 8770). Mod sam pauzira igru i javlja sta je
primio (hover, kruzni meni, izbor, kamera); ruke pomeraju kameru preko moda,
klikcu predmete i biraju sigurnu stavku, koju mod odmah otkaze. Jedini taster je
Esc, i to samo dok je meni na ekranu. Igra ostaje pauzirana.

    .venv\\Scripts\\python.exe scripts\\world_probe.py
    .venv\\Scripts\\python.exe scripts\\world_probe.py --targets fridge,bed
    .venv\\Scripts\\python.exe scripts\\world_probe.py --front-only

Pre pokretanja: igra otvorena (Windowed Fullscreen) sa ucitanim sejvom, mod sa
funkcijom "world" (build.py --install, pa u igri lumi.reload ili restart igre),
Sims bot i hands_probe ugaseni. Igru sama dovede u prvi plan (--no-front: odbrojava
5 s da to uradis sam). Za vreme probe (oko 3 min) niko ne dira mis - pomeren mis
prekida probu.

Rezultati su u logs/hands/<vreme>/world/: summary.txt (kratak izvestaj), world.json,
slike i menu.json po cilju. Poslednji red na izlazu je "SUMMARY: <putanja>".

--front-only: samo dovede igru u prvi plan, ispise "FRONT: ok" ili "FRONT: nije uspelo" i izadje
(0 ili 4); bez servera, bez probe i bez pokreta misa. Za kontrolera koji pre sims_bot.py
treba da dovede igru napred kad korisnika nema.

Izlazni kodovi: 0 GOTOVO, 2 nije pokrenuto (nema igre, port zauzet, mod ne salje
stanje, sejv nije ucitan, otvoren prozor), 3 stara verzija moda, 4 igra nije u
prvom planu ili je slika jednobojna, 5 prekinuto (igrac je uzeo mis...).
"""

import argparse
import ctypes
import logging
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import LOG_DIR, REPO_ROOT  # noqa: E402
from simsbot import DEFAULT_PORT  # noqa: E402
from simsbot.hands import screen, win, windows  # noqa: E402
from simsbot.hands import world_probe as wp  # noqa: E402
from simsbot.hands.input import Hands, WinBackend  # noqa: E402
from simsbot.server import StateServer  # noqa: E402
from simsbot.strings import GameStrings  # noqa: E402

log = logging.getLogger("world-probe")

STATE_WAIT_SECONDS = 30.0
WINDOW_WAIT_SECONDS = 10.0
NO_FRONT_COUNTDOWN_SECONDS = 5
AFTER_FRONT_SECONDS = 2.0       # prelaz celog ekrana u prvi plan
ALT_SCAN = 0x38                 # levi Alt
SW_RESTORE = 9
OUTCOME_CODES = {"GOTOVO": 0, "PREKINUTO": 5, "NIJE POKRENUTO": 2}


# ---------------------------------------------------------------- igra u prvi plan
def game_in_front() -> bool:
    return win.is_game_exe(win.exe_of_window(win.foreground_window()))


def find_game_hwnd() -> int | None:
    """Prozor igre; i sklopljen (screen.find_game_window sklopljene preskace)."""
    found = screen.find_game_window()
    if found is not None:
        return found[0]
    user32 = win.user32()
    hwnds: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd) and win.is_game_exe(win.exe_of_window(hwnd)):
            hwnds.append(int(hwnd))
        return True

    user32.EnumWindows(visit, 0)
    return hwnds[0] if hwnds else None


def _wait_front(seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while True:
        if game_in_front():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def bring_game_to_front(hwnd, tries: int = 3) -> bool:
    """Igra u prvi plan. Prvo Alt trik, pa spajanje ulaza niti; Alt ide prozoru koji je tada napred (terminal)."""
    if game_in_front():
        return True
    user32, kernel32 = win.user32(), win.kernel32()
    user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    user32.BringWindowToTop.argtypes = (wintypes.HWND,)
    user32.AllowSetForegroundWindow.argtypes = (wintypes.DWORD,)
    user32.AttachThreadInput.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    backend = WinBackend()
    for attempt in range(tries):
        if attempt:
            time.sleep(1.0)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.AllowSetForegroundWindow(0xFFFFFFFF)
        backend.key(ALT_SCAN, True)
        try:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
        finally:
            backend.key(ALT_SCAN, False)
        if _wait_front(0.5):
            break
        front_thread, _ = win.window_thread_and_pid(win.foreground_window())
        mine = kernel32.GetCurrentThreadId()
        attached = bool(front_thread) and front_thread != mine and user32.AttachThreadInput(mine, front_thread, True)
        try:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(mine, front_thread, False)
        if _wait_front(3.0):
            break
    else:
        return False
    time.sleep(AFTER_FRONT_SECONDS)
    return True


# ---------------------------------------------------------------- izlazi
class Finish(Exception):
    """Kraj bez probe (ili posle nje): kod izlaza i tekst."""

    def __init__(self, code: int, status: str, reason: str) -> None:
        super().__init__(reason)
        self.code, self.status, self.reason = code, status, reason


def wait_for_state(link: wp.ModLink) -> dict:
    deadline = time.monotonic() + STATE_WAIT_SECONDS
    while not link.state():
        if time.monotonic() >= deadline:
            raise Finish(2, "NIJE POKRENUTO", "mod ne salje stanje (sejv nije ucitan, lumi.pause, ili stara verzija moda dok igra stoji)")
        time.sleep(0.25)
    return link.state()


def check_state(link: wp.ModLink) -> None:
    state = link.state()
    if "world" not in (state.get("features") or []):
        raise Finish(3, "NIJE POKRENUTO", "u igri je stara verzija moda - build.py --install, pa u igri lumi.reload (ili restart igre)")
    if not state.get("game_running") or not state.get("name"):
        raise Finish(2, "NIJE POKRENUTO", "sejv nije ucitan (mod ne javlja aktivnog Sima)")
    deadline = time.monotonic() + WINDOW_WAIT_SECONDS
    while link.state().get("window"):
        if time.monotonic() >= deadline:
            raise Finish(2, "NIJE POKRENUTO", "u igri je otvoren prozor (%s) vise od %d s - zatvori ga" % (
                link.state()["window"].get("type", "?"), WINDOW_WAIT_SECONDS))
        time.sleep(0.25)


def prepare_screen(hwnd, no_front: bool) -> screen.Rect:
    if no_front:
        for left in range(NO_FRONT_COUNTDOWN_SECONDS, 0, -1):
            print("Prebaci se u igru - pocinjem za %d s..." % left, flush=True)
            time.sleep(1.0)
    elif not bring_game_to_front(hwnd):
        raise Finish(4, "NIJE POKRENUTO", "igra nije dovedena u prvi plan")
    if not game_in_front():
        raise Finish(4, "NIJE POKRENUTO", "igra nije u prvom planu")
    found = screen.find_game_window()
    if found is None:
        raise Finish(2, "NIJE POKRENUTO", "igra nije pokrenuta")
    rect = found[1]
    if screen.is_blank(screen.capture(rect)):
        raise Finish(4, "NIJE POKRENUTO", "slika igre je jednobojna (da li je igra u pravom fullscreen-u? prebaci na Windowed Fullscreen)")
    return rect


def run(args, out_dir: Path) -> tuple[int, str]:
    """(izlazni kod, tekst izvestaja)."""
    hwnd = find_game_hwnd()
    if hwnd is None:
        raise Finish(2, "NIJE POKRENUTO", "igra nije pokrenuta")
    link = wp.ModLink()
    try:
        server = StateServer(args.port, link.on_state)
        server.start()
    except OSError:
        raise Finish(2, "NIJE POKRENUTO", "port %d zauzet - ugasi sims_bot.py / hands_probe.py" % args.port)
    try:
        print("Cekam stanje iz igre (do %d s)..." % STATE_WAIT_SECONDS, flush=True)
        wait_for_state(link)
        check_state(link)
        strings = GameStrings(REPO_ROOT / "cache")
        if not strings.strings:
            raise Finish(2, "NIJE POKRENUTO", "tekstovi igre nisu procitani (Strings_ENG_US.package)")
        rect = prepare_screen(hwnd, args.no_front)
        hands = Hands(WinBackend())
        hands.on_player = lambda paused: log.info("Igrac koristi mis - ruke stoje" if paused else "Ruke nastavljaju")
        probe = wp.WorldProbe(hands, windows.Eyes(), lambda region=None: screen.capture(region or rect), link, out_dir,
                              strings, lambda: bring_game_to_front(hwnd) if not args.no_front else game_in_front())
        kinds = [k.strip() for k in args.targets.split(",") if k.strip()]
        report = probe.run(kinds, args.max_seconds)
        return OUTCOME_CODES.get(report["status"], 5), wp.summary_text(report)
    finally:
        server.stop()


def front_only() -> int:
    """Igra u prvi plan i izlaz: 0 ako je napred, 4 ako nije (ili nije pokrenuta). Mis se ne pomera."""
    hwnd = find_game_hwnd()
    if hwnd is not None and bring_game_to_front(hwnd):
        print("FRONT: ok")
        return 0
    print("FRONT: nije uspelo")
    return 4


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Proba sveta u igri: kamera, klik na predmet, kruzni meni (R2.1)")
    parser.add_argument("--targets", default=",".join(wp.TARGET_ORDER),
                        help="ciljevi redom (podrazumevano %(default)s)")
    parser.add_argument("--max-seconds", type=float, default=wp.RUN_MAX_SECONDS, help="najduze trajanje probe (podrazumevano %(default)s)")
    parser.add_argument("--no-front", action="store_true", help="ne dovodi igru u prvi plan; odbrojava 5 s da to uradis sam")
    parser.add_argument("--front-only", action="store_true",
                        help="samo dovede igru u prvi plan i izadje (FRONT: ok -> 0, nije uspelo -> 4); bez probe i bez misa")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.front_only:
        return front_only()
    unknown = [k for k in args.targets.split(",") if k.strip() and k.strip() not in wp.TARGET_ORDER]
    if unknown:
        parser.error("nepoznat cilj: %s (postoje: %s)" % (", ".join(unknown), ", ".join(wp.TARGET_ORDER)))

    out_dir = LOG_DIR / "hands" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S") / "world"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = out_dir / "summary.txt"
    try:
        code, text = run(args, out_dir)
        print(text)
    except Finish as stop:
        code = stop.code
        text = wp.summary_text({"status": stop.status, "reason": stop.reason})
        summary.write_text(text, encoding="utf-8")
        print("%s: %s" % (stop.status, stop.reason))
    except KeyboardInterrupt:
        code, text = 5, wp.summary_text({"status": "PREKINUTO", "reason": "prekinuto sa tastature"})
        if not summary.exists():
            summary.write_text(text, encoding="utf-8")
        print("PREKINUTO: prekinuto sa tastature")
    print("SUMMARY: %s" % summary)
    return code


if __name__ == "__main__":
    sys.exit(main())
