"""MacroPad Manager: своё окно без рамки, внутри движок WebView2 (pywebview)."""
import ctypes
import json
import secrets
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_W, MIN_H = 640, 420
LOG = ROOT / "log.txt"
# без секретного ключа посторонняя страница могла бы переназначить клавиши
TOKEN = secrets.token_urlsafe(24)
TYPES = {".html": "text/html; charset=utf-8", ".png": "image/png", ".otf": "font/otf"}
CALLS = ("connected", "load", "save", "write", "window", "move", "resize", "note",
         "audio_state", "audio_set", "audio_default",
         "display_state", "display_toggle", "terminal", "app_icon", "export_profile", "layer_state", "layer_switch",
         "autostart_state", "autostart_set", "led_set",
         "app_open", "pick_program", "item_icon", "rate_toggle")
user32 = dwmapi = None  # заполняется в main(), есть только в Windows


def log(text):
    """Журнал для разбора поломок: log.txt рядом с программой."""
    try:
        with LOG.open("a", encoding="utf-8") as file:
            file.write(f"{time.strftime('%H:%M:%S')} {text}\n")
    except OSError:
        pass


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


class Api:
    """То, что страница может попросить у Python (всё с «_» ей не видно)."""

    def __init__(self):
        self._window = None
        self._usb = threading.Lock()
        self._restore = None  # (x, y, w, h) до разворачивания
        self._dragging = False
        self._seen = None  # что в прошлый раз нашли на USB
        self._sound = None

    # ---------- макропад и настройки ----------
    def connected(self):
        try:
            with self._usb:
                found = sorted(d["interface_number"] for d in hid.enumerate(0x1189, 0x8890))
        except Exception as problem:
            log(f"USB: ошибка {problem!r}")
            raise
        if found != self._seen:
            self._seen = found
            log(f"USB: интерфейсы макропада {found}")
        try:
            self._refit()
        except Exception as problem:
            log(f"окно: {problem!r}")
        return 1 in found

    def load(self):
        log("страница запросила настройки")
        try:
            return json.dumps(json.loads(core.CONFIG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return json.dumps(core.default_config())

    def save(self, config):
        core.CONFIG.write_text(json.dumps(json.loads(config), ensure_ascii=False, indent=2), encoding="utf-8")

    def write(self, number, bind, layer):
        import layers
        # в макропаде живёт только его первый слой: туда идут кнопки активного слоя и кноб
        if str(layer) != (layers.active() if int(number) <= 6 else "1"):
            return ""   # другой слой: бинд только сохраняется и запишется при переключении
        try:
            with self._usb:
                core.write_binds([(number, json.loads(bind))], 1)
            return ""
        except Exception as problem:  # текст ошибки покажет страница
            return str(problem) or type(problem).__name__

    def note(self, text):
        log(f"окно: {text}"[:300])

    # ---------- звук ----------
    def _audio(self):
        if self._sound is None:
            from audio_api import Sound
            self._sound = Sound()
        return self._sound

    def audio_state(self):
        sound = self._audio()
        return sound.call(sound._state)

    def audio_set(self, kind, key, value):
        sound = self._audio()
        sound.call(sound._set, kind, key, value)

    def audio_default(self, device):
        sound = self._audio()
        sound.call(sound._default, device)

    # ---------- разрешение ----------
    def display_state(self):
        import display
        state = {"modes": display.modes(), "current": display.current()}
        try:
            state["rates"] = display.rates()
        except Exception:   # без частоты смена разрешения всё равно должна работать
            pass
        return state

    def display_toggle(self, first, second):
        import display
        size, error = display.toggle(first, second)
        if not error and self._restore:   # развёрнутое окно подгоняем под новый экран
            time.sleep(1.5)
            self._maximize()
        return {"current": size, "error": error}

    def _refit(self):
        """Экран мог смениться кнопкой макропада: развёрнутое окно подгоняем заново."""
        if not (self._restore and user32) or self._dragging:
            return
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(self._hwnd(), 2), ctypes.byref(info))
        work = (info.work.left, info.work.top, info.work.right, info.work.bottom)
        if work != getattr(self, "_work", work):
            self._maximize()
        self._work = work

    def app_icon(self, name):
        import actions
        return actions.app_icon(name)

    def export_profile(self, name, data):
        safe = "".join(c for c in name if c.isalnum() or c in " -_").strip() or "profile"
        folder = Path.home() / "Desktop"
        if not folder.is_dir():
            folder = Path.home()
        path, number = folder / f"MacroPad {safe}.json", 2
        while path.exists():
            path, number = folder / f"MacroPad {safe} {number}.json", number + 1
        path.write_text(data, encoding="utf-8")
        return f"Saved: {path.name}"

    def rate_toggle(self):
        import display
        rate, error = display.toggle_rate()
        return {"rate": rate, "error": error}

    def item_icon(self, key):
        import icons
        return icons.icon(str(key))

    def app_open(self, slot):
        import apps
        return apps.open_slot(core.CONFIG, slot)

    def pick_program(self):
        """Обычное окно выбора файла. Возвращает путь и название или None."""
        import webview
        desktop = Path.home() / "Desktop"
        chosen = self._window.create_file_dialog(
            webview.OPEN_DIALOG, directory=str(desktop) if desktop.is_dir() else "",
            file_types=("Programs (*.exe;*.lnk;*.bat;*.url)", "All files (*.*)"))
        if not chosen:
            return None
        path = chosen if isinstance(chosen, str) else chosen[0]
        return {"target": path, "name": Path(path).stem}

    def led_set(self, mode):
        try:
            if mode not in (0, 1, 2):
                raise ValueError("Unknown lighting mode")
            with self._usb:
                core.write_led(mode)
            return ""
        except Exception as problem:
            return str(problem) or type(problem).__name__

    def autostart_state(self):
        import tray
        return tray.autostart_enabled()

    def autostart_set(self, on):
        import tray
        try:
            tray.set_autostart(bool(on))
            return {"on": tray.autostart_enabled(), "error": ""}
        except Exception as problem:
            return {"on": tray.autostart_enabled(), "error": str(problem) or type(problem).__name__}

    def layer_state(self):
        import layers
        return layers.active()

    def layer_switch(self, number, config):
        import layers
        try:
            with self._usb:
                layers.switch(core, json.loads(config), str(number))
            return ""
        except Exception as problem:
            return str(problem) or type(problem).__name__

    def terminal(self, kind):
        import actions
        return actions.open_terminal(kind)

    # ---------- окно ----------
    def _hwnd(self):
        return self._window.native.Handle.ToInt64()

    def _rect(self):
        r = wintypes.RECT()
        user32.GetWindowRect(self._hwnd(), ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def _place(self, x, y, w, h):
        user32.SetWindowPos(self._hwnd(), None, x, y, w, h, 0x0014)  # не менять порядок и фокус

    def _frame(self, flat):
        """Windows 11: в развёрнутом окне не нужны скруглённые углы и тонкая рамка."""
        corners = ctypes.c_int(1 if flat else 2)                 # прямые / скруглённые
        border = wintypes.DWORD(0xFFFFFFFE if flat else 0xFFFFFFFF)  # без рамки / обычная
        for attribute, value in ((33, corners), (34, border)):
            dwmapi.DwmSetWindowAttribute(self._hwnd(), attribute, ctypes.byref(value), ctypes.sizeof(value))

    def _margins(self):
        """Невидимые поля окна: на сколько видимая часть меньше самого окна."""
        outer, seen = wintypes.RECT(), wintypes.RECT()
        user32.GetWindowRect(self._hwnd(), ctypes.byref(outer))
        if dwmapi.DwmGetWindowAttribute(self._hwnd(), 9, ctypes.byref(seen), ctypes.sizeof(seen)):
            return 0, 0, 0, 0
        return (seen.left - outer.left, seen.top - outer.top,
                outer.right - seen.right, outer.bottom - seen.bottom)

    def _maximize(self):
        """Разворачивает на рабочую область, чтобы панель задач оставалась видна."""
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(self._hwnd(), 2), ctypes.byref(info))
        work = info.work
        self._restore = self._restore or self._rect()
        self._frame(True)
        left, top, right, bottom = self._margins()
        self._place(work.left - left, work.top - top,
                    work.right - work.left + left + right, work.bottom - work.top + top + bottom)

    def window(self, action):
        if action == "min":
            self._window.minimize()
        elif action == "close":
            self._window.destroy()
        elif self._restore:
            self._frame(False)
            self._place(*self._restore)
            self._restore = None
        else:
            self._maximize()

    def move(self):
        self._drag(0)

    def resize(self, edges):
        self._drag(edges)

    def _drag(self, edges):
        """Тянет окно за мышью, пока нажата левая кнопка. Края: 1 верх, 2 лево, 4 право, 8 низ."""
        if self._dragging:
            return
        self._dragging = True
        try:
            start, now = wintypes.POINT(), wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(start))
            x, y, w, h = self._rect()
            button = 2 if user32.GetSystemMetrics(23) else 1  # кнопки мыши поменяны местами
            while user32.GetAsyncKeyState(button) & 0x8000:
                time.sleep(0.008)
                user32.GetCursorPos(ctypes.byref(now))
                dx, dy = now.x - start.x, now.y - start.y
                if abs(dx) + abs(dy) < 3:
                    continue
                if self._restore:  # потянули развёрнутое окно
                    self._frame(False)
                    if edges:
                        self._restore = None
                    else:
                        old_w, old_h = self._restore[2:]
                        self._restore = None
                        x, y, w, h = now.x - old_w // 2, start.y - 20, old_w, old_h
                        start.x, start.y = now.x, now.y
                        dx = dy = 0
                left, top, width, height = x, y, w, h
                if not edges:
                    left, top = x + dx, y + dy
                if edges & 2:
                    width = max(MIN_W, w - dx)
                    left = x + w - width
                if edges & 4:
                    width = max(MIN_W, w + dx)
                if edges & 1:
                    height = max(MIN_H, h - dy)
                    top = y + h - height
                if edges & 8:
                    height = max(MIN_H, h + dy)
                self._place(left, top, width, height)
        finally:
            self._dragging = False


class Handler(BaseHTTPRequestHandler):
    """Связь страницы с Python: сервер слушает только этот компьютер."""

    def log_message(self, *args):
        pass  # под pythonw нет консоли

    def reply(self, code, body=b"", kind="application/json"):
        try:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass  # окно уже закрыли, отвечать некому

    def ours(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        path = (ROOT / self.path.split("?")[0].lstrip("/")).resolve()
        if not self.ours() or not path.is_relative_to(ROOT) or path.suffix not in TYPES or not path.is_file():
            return self.reply(404)
        self.reply(200, path.read_bytes(), TYPES[path.suffix])

    def do_POST(self):
        name = self.path.removeprefix("/api/")
        if name not in CALLS or not self.ours() or self.headers.get("X-Token") != TOKEN:
            return self.reply(403)
        try:
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
            result = getattr(self.server.api, name)(*args)
        except Exception as problem:
            log(f"{name}: ошибка {problem!r}")
            return self.reply(500)
        self.reply(200, json.dumps(result).encode())


def serve(api):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.api = api
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/ui.html?token={TOKEN}"


def start_knob():
    """Крутилка-микшер живёт отдельно (значок у часов) и остаётся после закрытия окна."""
    try:
        import background
        import tray
        try:
            background.stop_outdated()   # после обновления не нужен Exit в трее
        except OSError as problem:
            log(f"не удалось закрыть старую крутилку: {problem!r}")
        if getattr(sys, "frozen", False):
            # в сборке запускаем через проводник, как двойным кликом: при прямом
            # запуске из окна у фоновой части не появлялись всплывающие окошки
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.OpenMutexW.restype = wintypes.HANDLE
            running = kernel32.OpenMutexW(0x100000, False, "MacroPadMixer")
            if running:
                kernel32.CloseHandle(wintypes.HANDLE(running))
            else:
                subprocess.Popen(["explorer.exe", tray.command("mixer.pyw")[0]])
        else:
            subprocess.Popen(tray.command("mixer.pyw", "--quiet"))
    except OSError as problem:
        log(f"крутилка не запустилась: {problem!r}")


def main():
    global user32, dwmapi, hid, core, webview
    import hid
    import webview

    import core

    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    for function in (dwmapi.DwmSetWindowAttribute, dwmapi.DwmGetWindowAttribute):
        function.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

    api = Api()
    api._window = webview.create_window(
        "MacroPad Manager", serve(api), width=1280, height=800,
        min_size=(MIN_W, MIN_H), frameless=True, easy_drag=False, background_color="#0d0d11")
    api._window.events.shown += api._maximize
    start_knob()
    log(f"запуск, pywebview {getattr(webview, '__version__', '?')}")
    webview.start(gui="edgechromium")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        log(f"падение: {error!r}")
        ctypes.windll.user32.MessageBoxW(None, f"{type(error).__name__}: {error}", "MacroPad Manager", 0x10)
        raise
