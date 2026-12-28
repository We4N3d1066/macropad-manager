"""Замечает, что файлы фоновой части обновились, и закрывает старый экземпляр."""
import ctypes
import hashlib
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAMP = ROOT / "mixer.stamp"
FILES = ("mixer.pyw", "tray.py", "audio.py", "core.py", "display.py", "actions.py", "layers.py", "i18n.py", "apps.py", "sysact.py", "background.py", "icon.ico")


def stamp():
    """Отпечаток файлов, из которых собрана фоновая часть."""
    digest = hashlib.sha1()
    paths = [ROOT / name for name in FILES]
    if getattr(sys, "frozen", False):   # в сборке исходников рядом нет, сверяем сам exe
        paths = [Path(sys.executable).with_name("MacroPadKnob.exe")]
    for path in paths:
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def remember():
    """Вызывает фоновая часть при запуске: вот с какими файлами она работает."""
    try:
        STAMP.write_text(stamp(), encoding="utf-8")
    except OSError:
        pass


def outdated():
    try:
        return STAMP.read_text(encoding="utf-8") != stamp()
    except OSError:
        return True   # старая версия отпечаток не записывала


def stop_outdated():
    """Если работает фоновая часть из старых файлов, закрывает её."""
    if not outdated():
        return False
    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    window = user32.FindWindowW("MacroPadTray", None)   # скрытое окно значка у часов
    if not window:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    process = kernel32.OpenProcess(0x100000 | 0x0001, False, pid.value)
    if not process:
        return False
    try:
        user32.PostMessageW(window, 0x0010, 0, 0)   # WM_CLOSE: просим выйти по-хорошему
        if kernel32.WaitForSingleObject(process, 3000) != 0:
            kernel32.TerminateProcess(process, 0)   # старые версии просьбу не понимают
            kernel32.WaitForSingleObject(process, 3000)
    finally:
        kernel32.CloseHandle(process)
    return True
