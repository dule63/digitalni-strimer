"""Zajednicki Windows pozivi za ruke i oci.

Sve koordinate su u pravim pikselima ekrana. Windows skaliranje (npr. 125%) bi
inace davalo manje brojeve nego sto igra crta, pa se proces prvo proglasi
"svesnim" skaliranja (make_dpi_aware).
"""

import ctypes
import os
from ctypes import wintypes

# Igra se zove TS4_x64.exe; starije verzije i DX9 varijanta pocinju isto.
GAME_EXE_PREFIX = "ts4"

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_user32 = None
_kernel32 = None
_dpi_done = False


def make_dpi_aware() -> None:
    """Jednom po procesu, pre bilo kog poziva koji vraca koordinate."""
    global _dpi_done
    if _dpi_done:
        return
    _dpi_done = True
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # po monitoru
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def user32():
    global _user32
    if _user32 is None:
        make_dpi_aware()
        lib = ctypes.WinDLL("user32", use_last_error=True)
        lib.GetForegroundWindow.restype = wintypes.HWND
        lib.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        lib.GetWindowThreadProcessId.restype = wintypes.DWORD
        lib.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
        lib.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        lib.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
        lib.IsWindowVisible.argtypes = (wintypes.HWND,)
        lib.IsIconic.argtypes = (wintypes.HWND,)
        lib.GetSystemMetrics.argtypes = (ctypes.c_int,)
        lib.GetDC.argtypes = (wintypes.HWND,)
        lib.GetDC.restype = wintypes.HDC
        lib.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
        lib.GetKeyboardLayout.argtypes = (wintypes.DWORD,)
        lib.GetKeyboardLayout.restype = wintypes.HKL
        lib.VkKeyScanExW.argtypes = (wintypes.WCHAR, wintypes.HKL)
        lib.VkKeyScanExW.restype = ctypes.c_short
        lib.MapVirtualKeyExW.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.HKL)
        lib.MapVirtualKeyExW.restype = wintypes.UINT
        _user32 = lib
    return _user32


def kernel32():
    global _kernel32
    if _kernel32 is None:
        lib = ctypes.WinDLL("kernel32", use_last_error=True)
        lib.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        lib.OpenProcess.restype = wintypes.HANDLE
        lib.QueryFullProcessImageNameW.argtypes = (
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
        lib.CloseHandle.argtypes = (wintypes.HANDLE,)
        _kernel32 = lib
    return _kernel32


def window_thread_and_pid(hwnd) -> tuple[int, int]:
    pid = wintypes.DWORD()
    thread = user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(thread), int(pid.value)


def exe_of_window(hwnd) -> str:
    """Ime programa ciji je prozor (malim slovima, npr. 'ts4_x64.exe'), ili ''."""
    if not hwnd:
        return ""
    _, pid = window_thread_and_pid(hwnd)
    if not pid:
        return ""
    handle = kernel32().OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(520)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32().QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return os.path.basename(buffer.value).lower()
    finally:
        kernel32().CloseHandle(handle)


def foreground_window():
    return user32().GetForegroundWindow()


def is_game_exe(name: str) -> bool:
    return bool(name) and name.lower().startswith(GAME_EXE_PREFIX)
