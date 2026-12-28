"""Разрешение главного экрана (WinAPI через ctypes)."""
import ctypes
from ctypes import wintypes


class DevMode(ctypes.Structure):
    _fields_ = [("name", wintypes.WCHAR * 32), ("spec", wintypes.WORD), ("driver", wintypes.WORD),
                ("size", wintypes.WORD), ("extra", wintypes.WORD), ("fields", wintypes.DWORD),
                ("x", ctypes.c_int32), ("y", ctypes.c_int32), ("orientation", wintypes.DWORD),
                ("fixed_output", wintypes.DWORD), ("color", ctypes.c_short), ("duplex", ctypes.c_short),
                ("y_resolution", ctypes.c_short), ("tt_option", ctypes.c_short), ("collate", ctypes.c_short),
                ("form", wintypes.WCHAR * 32), ("log_pixels", wintypes.WORD), ("bits", wintypes.DWORD),
                ("width", wintypes.DWORD), ("height", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("frequency", wintypes.DWORD), ("tail", wintypes.DWORD * 8)]


def _read(index):
    user32 = ctypes.WinDLL("user32")
    mode = DevMode()
    mode.size = ctypes.sizeof(DevMode)
    ok = user32.EnumDisplaySettingsW(None, ctypes.c_uint32(index), ctypes.byref(mode))
    return mode if ok else None


def _all():
    index = 0
    while True:
        mode = _read(index)
        if mode is None:
            return
        yield mode
        index += 1


def current():
    mode = _read(0xFFFFFFFF)   # ENUM_CURRENT_SETTINGS
    return [mode.width, mode.height]


def modes():
    """Все разрешения, которые предлагает драйвер, от большего к меньшему."""
    found = {(m.width, m.height) for m in _all() if m.bits == 32 and m.width >= 800}
    return [list(size) for size in sorted(found, reverse=True)]


def change(width, height):
    """Ставит разрешение с самой высокой частотой. Возвращает "" или текст ошибки."""
    fitting = [m for m in _all() if m.width == width and m.height == height and m.bits == 32]
    if not fitting:
        return f"{width}×{height} is not supported by this screen"
    mode = max(fitting, key=lambda m: m.frequency)
    mode.fields = 0x40000 | 0x80000 | 0x100000 | 0x400000   # глубина, ширина, высота, частота
    result = ctypes.WinDLL("user32").ChangeDisplaySettingsW(ctypes.byref(mode), 1)
    return "" if result == 0 else f"Windows refused to change the resolution (code {result})"


def toggle(first, second):
    """Если сейчас первое, ставит второе, иначе первое. Возвращает (новое, ошибка)."""
    target = second if current() == list(first) else first
    return list(target), change(*target)


def rates():
    """(обычная частота, самая высокая, текущая) для нынешнего разрешения."""
    now = _read(0xFFFFFFFF)
    found = sorted({m.frequency for m in _all()
                    if (m.width, m.height) == (now.width, now.height) and m.bits == 32 and m.frequency >= 50})
    if not found:
        found = [now.frequency]
    low = next((f for f in found if f >= 59), found[0])
    return low, found[-1], now.frequency


def toggle_rate():
    """Переключает между обычной и высокой частотой. Возвращает (новая, ошибка)."""
    low, high, now = rates()
    if low == high:
        return now, "This screen offers only one refresh rate"
    target = low if now == high else high
    size = current()
    mode = next(m for m in _all()
                if [m.width, m.height] == size and m.bits == 32 and m.frequency == target)
    mode.fields = 0x40000 | 0x80000 | 0x100000 | 0x400000
    result = ctypes.WinDLL("user32").ChangeDisplaySettingsW(ctypes.byref(mode), 1)
    if result:
        return now, f"Windows refused to change the refresh rate (code {result})"
    return target, ""
