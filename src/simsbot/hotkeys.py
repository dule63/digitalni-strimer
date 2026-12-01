"""Prekidac za korisnika na strimu: globalne precice koje rade i kad Sims nije u prvom planu.

Ctrl+Alt+P zaustavi ruke i pauzira igru, Ctrl+Alt+R pusti dalje (sims_bot.py --stream / --fake-chat).
Windows trazi da se RegisterHotKey(None, ...) i cekanje poruka rade u istoj niti, pa sve to
radi jedna daemon nit (start). Zauzeta precica ili pukla akcija nikad ne rusi bota.
"""

import ctypes
import logging
import threading
from ctypes import wintypes
from typing import Callable

log = logging.getLogger(__name__)

PAUSE_HOTKEY = ("ctrl+alt", "P")
RESUME_HOTKEY = ("ctrl+alt", "R")

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000   # drzan taster ne salje pritisak ponovo
WM_HOTKEY = 0x0312
_MODS = {"ctrl+alt": MOD_CONTROL | MOD_ALT | MOD_NOREPEAT}


class HotkeyApi:
    """Pravi Windows: RegisterHotKey i GetMessageW u niti koja ih zove."""

    def __init__(self) -> None:
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        self.user32.RegisterHotKey.restype = wintypes.BOOL
        self.user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        self.user32.GetMessageW.restype = ctypes.c_int

    def register(self, hotkey_id: int, mods: int, vk: int) -> bool:
        return bool(self.user32.RegisterHotKey(None, hotkey_id, mods, vk))

    def next_hotkey(self) -> int | None:
        """Ceka sledeci pritisak; None = kraj (WM_QUIT ili greska)."""
        msg = wintypes.MSG()
        while True:
            got = self.user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if got <= 0:
                return None
            if msg.message == WM_HOTKEY:
                return int(msg.wParam)


class Hotkeys:
    def __init__(self, actions: dict[tuple[str, str], Callable[[], None]], api: "HotkeyApi | None" = None) -> None:
        self.actions = actions
        self.api = api
        self.ids = {combo: number for number, combo in enumerate(actions, 1)}
        self.registered: list[tuple[str, str]] = []

    def run_blocking(self) -> None:
        """Prijavi precice i izvrsava akcije za pritiske dok api ne javi kraj."""
        api = self.api or HotkeyApi()
        by_id = {}
        for combo, number in self.ids.items():
            mods, key = combo
            if api.register(number, _MODS[mods], ord(key)):
                self.registered.append(combo)
                by_id[number] = self.actions[combo]
            else:
                log.warning("Precica %s+%s je zauzeta - prekidac radi samo misem/igrom", mods, key)
        if not by_id:
            return
        while True:
            number = api.next_hotkey()
            if number is None:
                return
            action = by_id.get(number)
            if action is None:
                continue
            try:
                action()
            except Exception:
                log.exception("Precica %s nije uspela - nastavljam.", number)

    def start(self) -> None:
        threading.Thread(target=self.run_blocking, name="hotkeys", daemon=True).start()
