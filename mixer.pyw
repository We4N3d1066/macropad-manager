"""Крутилка макропада как микшер: зажал, накрутил приложение, отпустил.

Работает сама по себе и живёт значком у часов, окно программы открывать не нужно.
Запуск с консолью для проверки: py mixer.pyw   (выход: Ctrl+C)
"""
import ctypes
import json
import queue
import signal
import sys
import threading
from ctypes import wintypes

import actions
import background
import core
import apps
import i18n
import sysact
import layers
import display
import tray
from audio import MASTER, Audio, exe_icon, rgb

PRESS_CODE = 0xF1          # медиа-код нажатия: Windows и игры на него не реагируют
VK_LEFT, VK_RIGHT = 0x7C, 0x7E   # F13 и F15
VK_RESOLUTION = 0x7F             # F16: кнопка «сменить разрешение»
VK_TERMINAL = 0x80               # F17: кнопка «открыть терминал»
ACTIONS = {VK_RESOLUTION: "resolution", VK_TERMINAL: "terminal"}
HOTKEYS = dict(layers.hotkeys({}))   # сочетания слоёв; обновляются из настроек


def step_size():
    """Шаг крутилки из настроек программы (вкладка Audio Mixer)."""
    try:
        value = int(json.loads(core.CONFIG.read_text(encoding="utf-8")).get("step", 5))
    except (OSError, ValueError, TypeError):
        value = 5
    return min(25, max(1, value)) / 100


# ---------- что делает крутилка ----------
class Mixer:
    def __init__(self, audio, view):
        self.audio, self.view = audio, view
        self.target, self.name = MASTER, "Master"
        self.items, self.index = [], 0
        self.held = False

    def event(self, kind):
        try:
            getattr(self, "on_" + kind)()
        except Exception as problem:   # приложение могло закрыться
            print("Ошибка звука:", repr(problem))
            self.target, self.name, self.held = MASTER, "Master", False

    def on_down(self):
        self.held = True
        self.items = self.audio.refresh()
        keys = [k for k, _ in self.items]
        self.index = keys.index(self.target) if self.target in keys else 0
        self.view.list(self.items, self.index)

    def on_up(self):
        if not self.held:
            return
        self.held = False
        self.target, self.name = self.items[self.index]
        level, muted = self.audio.get(self.target)
        self.view.level(self.target, self.name, level, muted)

    def on_left(self):
        self.turn(-1)

    def on_right(self):
        self.turn(1)

    def turn(self, step):
        if self.held:
            self.index = (self.index + step) % len(self.items)   # список по кругу
            self.view.list(self.items, self.index)
            return
        if self.target != MASTER:
            self.audio.refresh()
            if self.target not in self.audio.apps:   # приложение закрыли
                self.target, self.name = MASTER, "Master"
        level, muted = self.audio.get(self.target)
        level = min(1.0, max(0.0, round(level + step * step_size(), 2)))
        self.audio.set(self.target, level)
        self.view.level(self.target, self.name, level, muted)


# ---------- гладкие формы и значки ----------
def capsule(width, height, layers, bg):
    """Пиксели капсул со сглаженными краями. layers: (длина, цвет) снизу вверх."""
    radius = height / 2
    base = rgb(bg)
    paint = [(max(length, height), rgb(color)) for length, color in layers if length > 0]
    rows = []
    for y in range(height):
        row = []
        for x in range(width):
            pixel = base
            for length, color in paint:
                nearest = min(max(x + 0.5, radius), length - radius)
                distance = ((x + 0.5 - nearest) ** 2 + (y + 0.5 - radius) ** 2) ** 0.5
                cover = min(1.0, max(0.0, radius - distance + 0.5))
                if cover:
                    pixel = tuple(round(p + (c - p) * cover) for p, c in zip(pixel, color))
            row.append(pixel)
        rows.append(row)
    return rows


def tile(size, radius, fill, edge, line, bg):
    """Пиксели скруглённого квадрата с рамкой и сглаженными краями."""
    half = size / 2
    fill, edge, bg = rgb(fill), rgb(edge), rgb(bg)

    def mix(a, b, part):
        return tuple(round(p + (c - p) * part) for p, c in zip(a, b))

    def cover(x, y, inset):
        r = max(0.0, radius - inset)
        flat = half - inset - r
        dx, dy = max(abs(x + 0.5 - half) - flat, 0.0), max(abs(y + 0.5 - half) - flat, 0.0)
        return min(1.0, max(0.0, r - (dx * dx + dy * dy) ** 0.5 + 0.5))

    return [[mix(mix(bg, edge, cover(x, y, 0)), fill, cover(x, y, line)) for x in range(size)]
            for y in range(size)]


# ---------- окошко поверх экрана ----------
class Overlay:
    BG, ROW, TEXT, DIM = "#14141b", "#2b1f45", "#f1f0f5", "#8f8d9c"

    def __init__(self, root, accent=None, paths=None):
        import tkinter
        self.tk = tkinter
        self.root = root
        self.theme(accent)
        self.paths = paths if paths is not None else {}
        self.cache, self.shown = {}, []
        self.k = max(1.0, root.winfo_screenheight() / 1080)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.0)
        self.canvas = tkinter.Canvas(root, bg=self.BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        root.geometry("10x10+-2000+-2000")
        self.timer = None
        self.anim, self.values = None, {}   # плавная шкала: что сейчас показано
        self._no_focus()

    def _no_focus(self):
        """Окошко не забирает фокус у игры и пропускает клики сквозь себя."""
        if not hasattr(ctypes, "windll"):
            return
        self.root.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00080000 | 0x80 | 0x20)
        corner = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(corner), 4)

    def px(self, value):
        return int(value * self.k)

    lang = "en"

    def text(self, x, y, text, size=12, color=None, anchor="w", bold=False):
        text = i18n.tr(text, self.lang)
        font = ("Segoe UI", -self.px(size), "bold" if bold else "normal")
        return self.canvas.create_text(self.px(x), self.px(y), text=text, fill=color or self.TEXT, font=font, anchor=anchor)

    def rect(self, x, y, w, h, color):
        self.canvas.create_rectangle(self.px(x), self.px(y), self.px(x + w), self.px(y + h), fill=color, width=0)

    def screen(self):
        """Размер главного экрана прямо сейчас: Tk может помнить старый после смены разрешения."""
        if hasattr(ctypes, "windll"):
            metrics = ctypes.windll.user32.GetSystemMetrics
            return metrics(0), metrics(1)
        return self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def place(self, width, height):
        """Ставит окошко внизу по центру."""
        screen_width, screen_height = self.screen()
        x = (screen_width - width) // 2
        y = screen_height - height - self.px(110)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def show(self, height, stay, width=340):
        width, height = self.px(width), self.px(height)
        self.place(width, height)
        # экран может ещё перестраиваться: ставим на место повторно
        self.visible = visible = object()
        for delay in (400, 1100):
            self.root.after(delay, lambda: self.visible is visible and self.place(width, height))
        self.root.attributes("-alpha", 0.96)
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        if stay:
            self.timer = self.root.after(stay, self.hide)

    def hide(self):
        self.visible = None
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("10x10+-2000+-2000")

    def image(self, x, y, rows, anchor="w"):
        picture = self.tk.PhotoImage(width=len(rows[0]), height=len(rows))
        picture.put(" ".join("{" + " ".join("#%02x%02x%02x" % p for p in row) + "}" for row in rows))
        self.shown.append(picture)   # иначе Tk потеряет картинку
        return self.canvas.create_image(self.px(x), self.px(y), image=picture, anchor=anchor)

    def icon(self, key, name, x, y, size, bg):
        """Значок источника; y это середина строки."""
        pixels = self.px(size)
        path = self.paths.get(key)
        cached = self.cache.get((path, pixels, bg))
        if cached is None and path:
            cached = self.cache[(path, pixels, bg)] = exe_icon(path, pixels, bg)
        if cached:
            return self.image(x, y, cached)
        # нет значка: кружок с буквой, для Master динамик
        self.image(x, y, capsule(pixels, pixels, [(pixels, self.accent)], bg))
        cx, k = x + size / 2, size / 24
        if key == MASTER:
            points = [(-7, -3), (-3, -3), (2, -7), (2, 7), (-3, 3), (-7, 3)]
            self.canvas.create_polygon([v for dx, dy in points for v in (self.px(cx + dx * k), self.px(y + dy * k))],
                                       fill="#ffffff", width=0)
            self.canvas.create_line(self.px(cx + 5 * k), self.px(y - 4 * k), self.px(cx + 7 * k), self.px(y),
                                    self.px(cx + 5 * k), self.px(y + 4 * k), fill="#ffffff", width=max(1, self.px(1.6 * k)))
        else:
            self.text(cx, y, name[:1].upper(), round(size * 0.58), "#ffffff", anchor="center", bold=True)

    def message(self, title, text):
        self.clear()
        self.text(20, 26, title, 13, self.DIM, bold=True)
        self.text(20, 54, text[:40], 18, bold=True)
        self.show(80, 1800)

    def layer(self, number):
        """Смена слоя: три клавиши, выбранная подсвечена, как на вкладке Device."""
        self.clear()
        self.text(18, 30, "LAYER", 12, self.DIM, bold=True)
        size = self.px(36)
        for i, name in enumerate(layers.DEFAULT_KEYS):
            chosen = name == str(number)
            fill, edge = (self.ROW, self.accent) if chosen else ("#1d1d25", "#2e2e39")
            x = 80 + i * 44
            self.image(x, 30, tile(size, self.px(9), fill, edge, max(1, self.px(1.5)), self.BG))
            self.text(x + 18, 30, name, 16, self.TEXT if chosen else self.DIM, anchor="center", bold=True)
        self.show(60, 1100, width=222)

    def theme(self, color=None):
        """Цвет программы: акцент и подложка выбранной строки."""
        if color == "none":
            color = "#62616e"
        self.accent = color if color and len(color) == 7 and color.startswith("#") else "#e9e9f2"
        self.ROW = "#%02x%02x%02x" % tuple(round(a * 0.2 + b * 0.8) for a, b in zip(rgb(self.accent), rgb(self.BG)))

    def stop(self):
        if self.anim:
            self.root.after_cancel(self.anim)
            self.anim = None

    def clear(self):
        self.stop()
        self.canvas.delete("all")
        self.shown = []

    def list(self, items, index):
        self.clear()
        first = max(0, min(index - 3, len(items) - 7))
        visible = items[first:first + 7]
        self.text(20, 24, "SELECT SOURCE", 12, self.DIM, bold=True)
        for row, (key, name) in enumerate(visible):
            y = 42 + row * 40
            chosen = first + row == index
            if chosen:
                self.rect(10, y, 320, 36, self.ROW)
                self.rect(10, y, 4, 36, self.accent)
            self.icon(key, name, 24, y + 18, 24, self.ROW if chosen else self.BG)
            self.text(60, y + 18, name[:26], 16, bold=chosen)
        self.show(52 + len(visible) * 40, 0)

    def level(self, key, name, level, muted):
        self.clear()
        self.icon(key, name, 20, 27, 28, self.BG)
        self.text(60, 27, name[:20], 16, bold=True)
        label = self.text(320, 27, "", 16, self.DIM if muted else self.TEXT, anchor="e")
        width, height = self.px(300), self.px(12)
        color = self.DIM if muted else self.accent

        def picture(value):
            return capsule(width, height, [(width, "#34333e"), (round(width * value), color)], self.BG)

        start = self.values.get(key, level)
        bar = self.image(20, 58, picture(start))
        held = self.shown.pop()   # картинку шкалы меняем на каждом кадре

        def frame(value):
            nonlocal held
            value += (level - value) * 0.3
            if abs(level - value) < 0.004:
                value = level
            self.values[key] = value
            rows = picture(value)
            held = self.tk.PhotoImage(width=width, height=height)
            held.put(" ".join("{" + " ".join("#%02x%02x%02x" % p for p in row) + "}" for row in rows))
            self.canvas.itemconfig(bar, image=held)
            self.canvas.itemconfig(label, text=i18n.tr("Muted", self.lang) if muted else f"{round(value * 100)}%")
            self.anim = self.root.after(15, frame, value) if value != level else None

        self.shown.append(held)
        frame(start)
        self.show(80, 1500)


# ---------- сигналы макропада ----------
class Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class Header(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("size", wintypes.DWORD),
                ("device", wintypes.HANDLE), ("wparam", wintypes.WPARAM)]


class RawDevice(ctypes.Structure):
    _fields_ = [("page", wintypes.USHORT), ("usage", wintypes.USHORT),
                ("flags", wintypes.DWORD), ("target", wintypes.HWND)]


def press_state(report):
    """True = крутилку нажали, False = отпустили, None = это другой медиа-код."""
    if len(report) < 2 or not any(report[1:]):
        return False
    return True if report[1] == PRESS_CODE else None


def listen(events):
    """Отдельный поток: кладёт в очередь left / right / down / up / resolution / terminal."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, wintypes.HINSTANCE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = wintypes.HHOOK
    user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + \
        [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.UINT]
    user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
                                       ctypes.POINTER(wintypes.UINT), wintypes.UINT]
    user32.GetRawInputDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
                                              ctypes.POINTER(wintypes.UINT)]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    def on_key(code, message, data):
        if code == 0:
            key = ctypes.cast(data, ctypes.POINTER(Key)).contents
            if key.vk in (VK_LEFT, VK_RIGHT):
                if message in (0x100, 0x104):
                    events.put("left" if key.vk == VK_LEFT else "right")
                return 1   # другим программам эти клавиши не нужны
            if key.vk in ACTIONS:
                if message in (0x100, 0x104) and not pressed:
                    events.put(ACTIONS[key.vk])
                if message in (0x100, 0x104):
                    pressed.add(key.vk)
                else:
                    pressed.discard(key.vk)
                return 1
            if key.vk in apps.VKS:   # кнопки «открыть программу»
                down = message in (0x100, 0x104)
                held = frozenset(name for name, codes in layers.MODIFIERS.items()
                                 if any(user32.GetAsyncKeyState(c) & 0x8000 for c in codes))
                slot = apps.slot_of(key.vk, held)
                if down and slot is not None and key.vk not in pressed:
                    events.put(f"app{slot}")
                if down:
                    pressed.add(key.vk)
                else:
                    pressed.discard(key.vk)
                # клавишу не забираем: иначе Windows увидит «голые» Ctrl+Shift и сменит раскладку
                return user32.CallNextHookEx(None, code, message, data)
            if key.vk == sysact.VK:   # микрофон, частота экрана, зависшая программа
                down = message in (0x100, 0x104)
                held = frozenset(name for name, codes in layers.MODIFIERS.items()
                                 if any(user32.GetAsyncKeyState(c) & 0x8000 for c in codes))
                if down and held in sysact.ACTIONS and key.vk not in pressed:
                    events.put("sys" + sysact.ACTIONS[held])
                if down:
                    pressed.add(key.vk)
                else:
                    pressed.discard(key.vk)
                return user32.CallNextHookEx(None, code, message, data)
            if HOTKEYS:
                down = message in (0x100, 0x104)
                held = frozenset(name for name, codes in layers.MODIFIERS.items()
                                 if any(user32.GetAsyncKeyState(c) & 0x8000 for c in codes))
                number = HOTKEYS.get((key.vk, held)) if held else None
                if number and down:
                    if key.vk not in pressed:
                        events.put("layer" + number)
                        pressed.add(key.vk)
                    return 1
                if not down and key.vk in pressed:
                    pressed.discard(key.vk)
                    return 1
        return user32.CallNextHookEx(None, code, message, data)

    pressed = set()   # чтобы удержание не переключало много раз
    callback = proc_type(on_key)
    window = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, None, None)
    device = RawDevice(0x0C, 0x01, 0x100, window)
    if (not user32.SetWindowsHookExW(13, callback, kernel32.GetModuleHandleW(None), 0)
            or not user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device))):
        events.put("failed")
        return

    held = False
    message = wintypes.MSG()
    head = ctypes.sizeof(Header)
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == 0x00FF:   # WM_INPUT
            size = wintypes.UINT(0)
            user32.GetRawInputData(message.lParam, 0x10000003, None, ctypes.byref(size), head)
            buffer = ctypes.create_string_buffer(size.value)
            if user32.GetRawInputData(message.lParam, 0x10000003, buffer, ctypes.byref(size), head) == size.value:
                info = Header.from_buffer(buffer)
                name = ctypes.create_unicode_buffer(512)
                length = wintypes.UINT(512)
                user32.GetRawInputDeviceInfoW(info.device, 0x20000007, name, ctypes.byref(length))
                if "VID_1189&PID_8890" in name.value.upper():
                    data = buffer.raw[head:]
                    step = int.from_bytes(data[:4], "little")
                    for i in range(int.from_bytes(data[4:8], "little")):
                        state = press_state(data[8 + i * step:8 + (i + 1) * step])
                        if state is not None and state != held:
                            held = state
                            events.put("down" if state else "up")
        user32.DispatchMessageW(ctypes.byref(message))


def switch_resolution(view):
    """Переключает два разрешения, выбранные на вкладке Extras."""
    try:
        first, second = json.loads(core.CONFIG.read_text(encoding="utf-8"))["res"]["pair"]
    except (OSError, ValueError, KeyError, TypeError):
        return view.message("RESOLUTION", "Set it up on the Extras tab")
    try:
        size, error = display.toggle(first, second)
        view.message("RESOLUTION", error or f"{size[0]} × {size[1]}")
    except Exception as problem:
        view.message("RESOLUTION", str(problem))


def system_action(view, audio, name):
    try:
        if name == "mic":
            title, text = sysact.toggle_mic(audio.utils)
        elif name == "kill":
            title, text = sysact.close_program()
        else:
            import display
            rate, error = display.toggle_rate()
            title, text = "REFRESH RATE", error or f"{rate} Hz"
    except Exception as problem:   # без сообщения кнопка выглядела бы мёртвой
        print("Системная функция не сработала:", repr(problem))
        title, text = "PROGRAM", "Windows does not allow this"
    view.message(i18n.tr(title, view.lang), i18n.tr(text, view.lang))


def open_terminal(view):
    try:
        kind = json.loads(core.CONFIG.read_text(encoding="utf-8")).get("term", "wt")
    except (OSError, ValueError):
        kind = "wt"
    error = actions.open_terminal(kind)
    if error:
        view.message("TERMINAL", error)


def read_config():
    try:
        return json.loads(core.CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def refresh_hotkeys():
    config = read_config()
    if config is not None:
        HOTKEYS.clear()
        HOTKEYS.update(layers.hotkeys(config))


def switch_layer(view, number):
    config = read_config()
    if config is None:
        return
    view.layer(number)          # плашка сразу, запись следом
    view.root.update_idletasks()

    def write():
        try:
            layers.switch(core, config, number)
        except OSError as problem:
            view.message("MACROPAD", str(problem))

    view.root.after(10, write)


# ---------- крутилка макропада ----------
def normal_binds():
    """Что было на крутилке до микшера (из настроек программы)."""
    default = {13: {"kind": "Медиа", "value": "Тише"}, 14: {"kind": "Медиа", "value": "Без звука"},
               15: {"kind": "Медиа", "value": "Громче"}}
    try:
        config = json.loads(core.CONFIG.read_text(encoding="utf-8"))
        saved = config["profiles"][config["profile"]].get("1", {})
    except (OSError, ValueError, KeyError):
        saved = {}
    return [(n, saved.get(str(n)) or default[n]) for n in (13, 14, 15)]


def mixer_binds():
    core.MEDIA["Микшер"] = PRESS_CODE
    return [(13, core.key_bind("F13")), (14, {"kind": "Медиа", "value": "Микшер"}), (15, core.key_bind("F15"))]


def knob_enabled():
    """Переключатель Knob mixer на вкладке Audio Mixer (None, если настройки не прочитались)."""
    try:
        return bool(json.loads(core.CONFIG.read_text(encoding="utf-8")).get("knobMixer", True))
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return None


def knob_binds(on):
    return mixer_binds() if on else normal_binds()


def main():
    import tkinter
    console = ctypes.windll.kernel32
    console.CreateMutexW(None, False, "MacroPadMixer")
    if console.GetLastError() == 183:
        if "--quiet" in sys.argv:
            return   # уже работает, второй не нужен
        raise OSError("Микшер уже запущен.")
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except OSError:
        pass
    background.remember()
    audio = Audio()
    try:
        root = tkinter.Tk()
        signal.signal(signal.SIGINT, lambda *args: root.quit())   # Ctrl+C
        view = Overlay(root, paths=audio.paths)
        mixer = Mixer(audio, view)
        events = queue.Queue()
        threading.Thread(target=listen, args=(events,), daemon=True).start()

        knob = {"on": knob_enabled() is not False, "retry": None}

        def setup():
            """Настраивает крутилку; если макропад не вставлен, пробует снова."""
            if knob["retry"]:
                root.after_cancel(knob["retry"])
                knob["retry"] = None
            try:
                core.write_binds(knob_binds(knob["on"]), 1)
            except OSError:
                knob["retry"] = root.after(3000, setup)

        def watch():
            """Переключатель в программе действует сразу, без перезапуска."""
            on = knob_enabled()
            if on is not None and on != knob["on"]:
                knob["on"] = on
                view.hide()
                setup()
            refresh_hotkeys()
            view.lang = i18n.current(core.CONFIG)
            try:
                view.theme(json.loads(core.CONFIG.read_text(encoding="utf-8")).get("theme"))
            except (OSError, ValueError, AttributeError):
                pass
            root.after(500, watch)

        def pump():
            while not events.empty():
                kind = events.get()
                if kind == "exit":
                    return root.quit()
                if kind == "failed":
                    print("Не удалось подписаться на сигналы макропада.")
                    return root.destroy()
                if kind == "resolution":
                    switch_resolution(view)
                elif kind.startswith("layer"):
                    switch_layer(view, kind[-1])
                elif kind.startswith("app"):
                    error = apps.open_slot(core.CONFIG, int(kind[3:]))
                    if error:
                        view.message("PROGRAM", error)
                elif kind.startswith("sys"):
                    system_action(view, audio, kind[3:])
                elif kind == "terminal":
                    open_terminal(view)
                else:
                    mixer.event(kind)
            root.after(10, pump)

        print("Микшер работает. Выход: значок у часов или Ctrl+C.")
        setup()
        tray.start(lambda: events.put("exit"))
        watch()
        pump()
        root.mainloop()
    finally:
        try:
            core.write_binds(normal_binds(), 1)
            print("Крутилке возвращены обычные действия.")
        except OSError:
            print("Макропад отключён: настройка крутилки осталась от микшера.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"{type(error).__name__}: {error}")
        ctypes.windll.user32.MessageBoxW(None, f"{type(error).__name__}: {error}", "MacroPad Mixer", 0x10)
