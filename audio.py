"""Звук Windows и значки программ: общее для окна и крутилки."""
import ctypes
from ctypes import wintypes

NICE = {"telegram": "Telegram", "obs64": "OBS", "dota2": "Dota 2", "project8": "Deadlock",
        "deadlock": "Deadlock", "brave": "Brave", "chrome": "Chrome", "msedge": "Edge",
        "firefox": "Firefox", "discord": "Discord", "spotify": "Spotify", "steam": "Steam",
        "steamwebhelper": "Steam"}
MASTER = "master"


# ---------- звук ----------
class Audio:
    def __init__(self):
        from pycaw.pycaw import AudioUtilities
        self.utils = AudioUtilities
        self.apps = {}
        self.paths = {}   # ключ -> путь к exe, для значка

    def _endpoint(self):
        speakers = self.utils.GetSpeakers()
        if hasattr(speakers, "EndpointVolume"):       # новые версии pycaw
            return speakers.EndpointVolume
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        face = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return face.QueryInterface(IAudioEndpointVolume)

    def refresh(self):
        """Список (ключ, название): общий звук и приложения со звуком."""
        self.apps = {}
        for session in self.utils.GetAllSessions():
            try:
                if session.State == 2 or not session.Process:   # закрытые и системные звуки
                    continue
                name = session.Process.name().rsplit(".", 1)[0]
                self.apps.setdefault(name.lower(), []).append(session.SimpleAudioVolume)
                try:
                    self.paths[name.lower()] = session.Process.exe()
                except Exception:   # защищённый процесс: будет значок с буквой
                    pass
            except Exception:   # приложение закрылось, пока читали список
                continue
        names = sorted(((k, NICE.get(k, k.capitalize())) for k in self.apps), key=lambda x: x[1].lower())
        return [(MASTER, "Master")] + names

    def get(self, key):
        """(громкость 0..1, выключен ли звук)."""
        if key == MASTER:
            end = self._endpoint()
            return end.GetMasterVolumeLevelScalar(), bool(end.GetMute())
        volume = self.apps[key][0]
        return volume.GetMasterVolume(), bool(volume.GetMute())

    def set(self, key, level):
        level = min(1.0, max(0.0, level))
        if key == MASTER:
            self._endpoint().SetMasterVolumeLevelScalar(level, None)
        else:
            for volume in self.apps[key]:
                volume.SetMasterVolume(level, None)

    def mute(self, key, on):
        if key == MASTER:
            self._endpoint().SetMute(on, None)
        else:
            for volume in self.apps[key]:
                volume.SetMute(on, None)


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def exe_icon(path, size, bg):
    """Значок программы из её exe, уже наложенный на цвет фона (или None)."""
    if not path or not hasattr(ctypes, "windll"):
        return None
    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user32.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR] + [ctypes.c_int] * 3 + \
        [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT]
    user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON, ctypes.c_int,
                                  ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT]
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p,
                                       wintypes.HANDLE, wintypes.DWORD]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]

    icon, ident = wintypes.HICON(), wintypes.UINT()
    got = user32.PrivateExtractIconsW(path, 0, size, size, ctypes.byref(icon), ctypes.byref(ident), 1, 0)
    if got in (0, 0xFFFFFFFF) or not icon:
        return None
    # описание картинки 32 бита, строки сверху вниз
    header = (ctypes.c_int32 * 11)(40, size, -size, 1 | (32 << 16), 0, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    dc = gdi32.CreateCompatibleDC(None)
    bitmap = gdi32.CreateDIBSection(dc, header, 0, ctypes.byref(bits), None, 0)
    try:
        if not bitmap:
            return None
        old = gdi32.SelectObject(dc, bitmap)
        r, g, b = rgb(bg)
        ctypes.memmove(bits, bytes((b, g, r, 255)) * (size * size), size * size * 4)
        user32.DrawIconEx(dc, 0, 0, icon, size, size, 0, None, 3)
        gdi32.GdiFlush()
        data = ctypes.string_at(bits, size * size * 4)
        gdi32.SelectObject(dc, old)
    finally:
        if bitmap:
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(dc)
        user32.DestroyIcon(icon)
    return [[(data[i + 2], data[i + 1], data[i]) for i in range(y * size * 4, (y + 1) * size * 4, 4)]
            for y in range(size)]
