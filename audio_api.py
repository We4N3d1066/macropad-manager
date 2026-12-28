"""То, что вкладка Audio Mixer просит у Windows. Вся работа со звуком в одном потоке."""
import base64
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

from audio import MASTER, Audio, exe_icon

CARD = "#15151d"   # цвет карточки, на который накладывается значок


def png(rows):
    raw = b"".join(b"\0" + bytes(v for pixel in row for v in pixel) for row in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def start_com():
    try:
        import comtypes
        comtypes.CoInitialize()
    except ImportError:
        pass   # об отсутствии библиотеки скажет первый запрос


class Sound:
    def __init__(self):
        self.thread = ThreadPoolExecutor(max_workers=1, initializer=start_com)
        self.audio = None
        self.icons = {}
        self.devices, self.listed = None, 0.0

    def call(self, function, *args):
        return self.thread.submit(function, *args).result(timeout=10)

    def _audio(self):
        if self.audio is None:
            self.audio = Audio()
        return self.audio

    def _icon(self, key):
        path = self._audio().paths.get(key)
        if path not in self.icons:
            rows = exe_icon(path, 40, CARD)
            self.icons[path] = "data:image/png;base64," + base64.b64encode(png(rows)).decode() if rows else ""
        return self.icons[path]

    def _mic(self):
        """Громкость микрофона по умолчанию: (интерфейс, id) или (None, None)."""
        device = self._audio().utils.GetMicrophone()
        if device is None:
            return None, None
        if not hasattr(device, "EndpointVolume"):
            device = self._audio().utils.CreateDevice(device)
        return device.EndpointVolume, device.id

    def _devices(self):
        if self.devices is None or time.monotonic() - self.listed > 5:
            utils = self._audio().utils
            self.devices = [[{"id": d.id, "name": d.FriendlyName or "Unknown device"}
                             for d in utils.GetAllDevices(data_flow=flow, device_state=1)] for flow in (0, 1)]
            self.listed = time.monotonic()
        return self.devices

    def _state(self):
        audio = self._audio()
        items = audio.refresh()
        level, muted = audio.get(MASTER)
        state = {"master": {"level": level, "muted": muted}, "apps": [], "mic": None,
                 "outputs": [], "inputs": [], "output": None, "input": None}
        for key, name in items[1:]:
            try:
                level, muted = audio.get(key)
                state["apps"].append({"key": key, "name": name, "level": level, "muted": muted,
                                      "icon": self._icon(key)})
            except Exception:   # приложение закрылось
                continue
        try:
            mic, state["input"] = self._mic()
            if mic:
                state["mic"] = {"level": mic.GetMasterVolumeLevelScalar(), "muted": bool(mic.GetMute())}
        except Exception:
            pass   # микрофона может не быть
        try:
            state["outputs"], state["inputs"] = self._devices()
            state["output"] = audio.utils.GetSpeakers().id
        except Exception as problem:
            state["error"] = f"Devices: {problem}"
        return state

    def _set(self, kind, key, value):
        """kind: "level" или "mute"; key: "mic", "master" или имя приложения."""
        if key == "mic":
            mic = self._mic()[0]
            if kind == "mute":
                mic.SetMute(bool(value), None)
            else:
                mic.SetMasterVolumeLevelScalar(min(1.0, max(0.0, value)), None)
            return
        audio = self._audio()
        if key != MASTER and key not in audio.apps:
            audio.refresh()
        if kind == "mute":
            audio.mute(key, bool(value))
        else:
            audio.set(key, value)

    def _default(self, device):
        self._audio().utils.SetDefaultDevice(device)
        self.devices = None
