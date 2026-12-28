"""Значок у часов и автозапуск вместе с Windows (только ctypes и winreg)."""
import ctypes
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "MacroPadKnob"
TITLE = "MacroPad Manager"
OPEN, AUTOSTART, EXIT = 1, 2, 3


def pythonw():
    """Python без консольного окна."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet if quiet.is_file() else sys.executable)


def command(script, *args):
    """Чем запускать часть программы: готовым exe в сборке или Python из исходников."""
    if getattr(sys, "frozen", False):
        name = {"mixer.pyw": "MacroPadKnob.exe", "MacroPad.pyw": "MacroPadManager.exe"}[script]
        return [str(Path(sys.executable).with_name(name)), *args]
    return [pythonw(), str(ROOT / script), *args]


# ---------- автозапуск ----------
def autostart_command():
    *program, quiet = command("mixer.pyw", "--quiet")
    return " ".join(f'"{part}"' for part in program) + " " + quiet


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_NAME)[0] == autostart_command()
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass


def open_manager():
    """Показывает уже открытое окно программы или запускает её."""
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    window = user32.FindWindowW(None, TITLE)
    if window:
        if user32.IsIconic(window):
            user32.ShowWindow(window, 9)   # развернуть из свёрнутого
        user32.SetForegroundWindow(window)
    else:
        subprocess.Popen(command("MacroPad.pyw"))


# ---------- значок ----------
class IconData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


def run(on_exit):
    """Живёт в своём потоке; on_exit вызывается, когда в меню выбрали Exit."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32")
    kernel32 = ctypes.WinDLL("kernel32")
    proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WindowClass(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("proc", proc_type), ("clsExtra", ctypes.c_int),
                    ("wndExtra", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON),
                    ("cursor", wintypes.HANDLE), ("background", wintypes.HBRUSH),
                    ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]

    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + \
        [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
                                  ctypes.c_int, wintypes.UINT]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]

    callback_message = 0x8000 + 1
    restarted = user32.RegisterWindowMessageW("TaskbarCreated")   # проводник перезапустился
    data = IconData()

    def add():
        for _ in range(30):   # сразу после входа в Windows панель задач может быть не готова
            if shell32.Shell_NotifyIconW(0, ctypes.byref(data)):
                return
            time.sleep(1)

    def menu(window):
        import core
        import i18n
        lang = i18n.current(core.CONFIG)
        items = user32.CreatePopupMenu()
        user32.AppendMenuW(items, 0, OPEN, i18n.tr("Open MacroPad Manager", lang))
        user32.AppendMenuW(items, 8 if autostart_enabled() else 0, AUTOSTART, i18n.tr("Start with Windows", lang))
        user32.AppendMenuW(items, 0x800, 0, None)   # разделитель
        user32.AppendMenuW(items, 0, EXIT, i18n.tr("Exit", lang))
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(window)   # иначе меню не закроется по клику мимо
        choice = user32.TrackPopupMenu(items, 0x0100 | 0x0002, point.x, point.y, 0, window, None)
        user32.DestroyMenu(items)
        if choice == OPEN:
            open_manager()
        elif choice == AUTOSTART:
            set_autostart(not autostart_enabled())
        elif choice == EXIT:
            shell32.Shell_NotifyIconW(2, ctypes.byref(data))
            on_exit()

    def procedure(window, message, wparam, lparam):
        try:
            if message == callback_message:
                if lparam == 0x0202:      # левый клик
                    open_manager()
                elif lparam == 0x0205:    # правый клик
                    menu(window)
                return 0
            if message == 0x0010:   # WM_CLOSE: программа обновилась и просит выйти
                shell32.Shell_NotifyIconW(2, ctypes.byref(data))
                on_exit()
                return 0
            if message == restarted:
                add()
        except Exception as problem:
            user32.MessageBoxW(None, f"{type(problem).__name__}: {problem}", TITLE, 0x10)
        return user32.DefWindowProcW(window, message, wparam, lparam)

    instance = kernel32.GetModuleHandleW(None)
    kind = WindowClass(proc=proc_type(procedure), instance=instance, name="MacroPadTray")
    user32.RegisterClassW(ctypes.byref(kind))
    window = user32.CreateWindowExW(0, kind.name, TITLE + " tray", 0, 0, 0, 0, 0, None, None, instance, None)

    data.cbSize = ctypes.sizeof(IconData)
    data.hWnd, data.uID = window, 1
    data.uFlags = 1 | 2 | 4   # сообщения, значок, подсказка
    data.uCallbackMessage = callback_message
    data.hIcon = user32.LoadImageW(None, str(ROOT / "icon.ico"), 1, 0, 0, 0x10 | 0x40)
    data.szTip = "MacroPad knob mixer"
    add()

    message = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))


def start(on_exit):
    threading.Thread(target=run, args=(on_exit,), daemon=True).start()
