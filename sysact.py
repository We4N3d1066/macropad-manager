"""Системные функции на кнопках: микрофон, частота экрана, закрытие зависшей программы."""
import ctypes
import os
import time
from ctypes import wintypes

VK = 0x7D   # F14; что делать, решают модификаторы
ACTIONS = {frozenset(): "mic", frozenset({"Ctrl"}): "hz", frozenset({"Shift"}): "kill"}

# без этих процессов Windows остаётся без панели задач, меню «Пуск» или всех приложений магазина
PROTECTED = {"explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "services.exe", "lsass.exe",
             "applicationframehost.exe", "shellexperiencehost.exe", "searchhost.exe",
             "startmenuexperiencehost.exe", "textinputhost.exe"}
CONFIRM = 2.5   # столько секунд ждём второго нажатия
pending = [None, 0.0]


def toggle_mic(utils):
    """Выключает или включает микрофон по умолчанию во всей Windows."""
    device = utils.GetMicrophone()
    if device is None:
        return "MICROPHONE", "No microphone"
    if not hasattr(device, "EndpointVolume"):
        device = utils.CreateDevice(device)
    end = device.EndpointVolume
    muted = not end.GetMute()
    end.SetMute(muted, None)
    return "MICROPHONE", "Muted" if muted else "Microphone on"


def foreground():
    """(номер процесса, имя файла, заголовок) активного окна."""
    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    window = user32.GetForegroundWindow()
    if not window:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    title = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(window, title, 200)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x1000, False, pid.value)   # только узнать имя
    path = ctypes.create_unicode_buffer(600)
    size = wintypes.DWORD(600)
    if handle:
        kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        kernel32.CloseHandle(handle)
    return pid.value, path.value.replace("/", "\\").split("\\")[-1], title.value


def terminate(pid):
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x0001, False, pid)
    if not handle:
        return False
    done = bool(kernel32.TerminateProcess(handle, 1))
    kernel32.CloseHandle(handle)
    return done


def close_program():
    """Первое нажатие спрашивает, второе закрывает то же самое окно."""
    found = foreground()
    if not found or not found[1]:
        return "CLOSE PROGRAM", "Windows does not allow this"
    pid, name, title = found
    if name.lower() in PROTECTED or title == "MacroPad Manager" or pid == os.getpid():
        return "CLOSE PROGRAM", "This window cannot be closed"
    short = name.rsplit(".", 1)[0][:30]
    if pending[0] != pid or time.monotonic() - pending[1] > CONFIRM:
        pending[0], pending[1] = pid, time.monotonic()
        return "PRESS AGAIN TO CLOSE", short
    pending[0] = None
    return ("CLOSED", short) if terminate(pid) else ("CLOSE PROGRAM", "Windows does not allow this")
