"""Значки для списка программ: те же, что показывает сама Windows, а для ссылок значок сайта."""
import base64
import ctypes
import http.client
import os
import urllib.request
from ctypes import wintypes
from urllib.parse import urlsplit

from audio_api import CARD, png

SIZE = 48
ROOT = os.environ.get("SystemRoot") or r"C:\Windows"
SYS = ROOT + "\\System32\\"
APPS = "shell:AppsFolder\\"
TERMINAL_APP = APPS + "Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"
# номер системной программы (см. apps.PRESETS) -> где взять значок, по очереди
SYSTEM = {
    "0": [SYS + "devmgmt.msc"],
    "1": [SYS + "Taskmgr.exe"],
    "2": [APPS + "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel"],
    "3": [SYS + "control.exe"],
    "4": [ROOT + "\\explorer.exe"],
    "5": [APPS + "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", SYS + "calc.exe"],
    "6": [APPS + "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App", SYS + "notepad.exe"],
    "7": [SYS + "mmsys.cpl"],
    "8": [SYS + "appwiz.cpl"],
    "9": [SYS + "ncpa.cpl"],
    "10": [SYS + "diskmgmt.msc"],
    "11": [APPS + "Microsoft.ScreenSketch_8wekyb3d8bbwe!App", SYS + "SnippingTool.exe"],
    "term:wt": [TERMINAL_APP, SYS + "WindowsPowerShell\\v1.0\\powershell.exe"],
    "term:powershell": [SYS + "WindowsPowerShell\\v1.0\\powershell.exe"],
    "term:cmd": [SYS + "cmd.exe"],
    "res": [SYS + "desk.cpl"],
}
found = {}


def data_url(kind, raw):
    return f"data:{kind};base64," + base64.b64encode(raw).decode()


def shell_icon(path):
    """Значок файла, ярлыка или приложения из магазина, каким его рисует проводник."""
    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class Bitmap(ctypes.Structure):
        _fields_ = [("type", wintypes.LONG), ("width", wintypes.LONG), ("height", wintypes.LONG),
                    ("stride", wintypes.LONG), ("planes", wintypes.WORD), ("depth", wintypes.WORD),
                    ("bits", ctypes.c_void_p)]

    shell32, gdi32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("gdi32")
    ctypes.WinDLL("ole32").CoInitialize(None)
    # IShellItemImageFactory
    iid = GUID(0xbcc18b79, 0xba16, 0x442f, (ctypes.c_ubyte * 8)(0x80, 0xc4, 0x8a, 0x59, 0xc3, 0x0c, 0x46, 0x3b))
    factory = ctypes.c_void_p()
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    if shell32.SHCreateItemFromParsingName(path, None, ctypes.byref(iid), ctypes.byref(factory)) or not factory:
        return None
    table = ctypes.cast(ctypes.cast(factory, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    get_image = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.SIZE, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HBITMAP))(table[3])
    release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(table[2])
    bitmap = wintypes.HBITMAP()
    try:
        if get_image(factory, wintypes.SIZE(SIZE, SIZE), 0x4, ctypes.byref(bitmap)):   # только значок
            return None
    finally:
        release(factory)
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    dc = gdi32.CreateCompatibleDC(None)
    try:
        info = Bitmap()
        gdi32.GetObjectW(bitmap, ctypes.sizeof(info), ctypes.byref(info))
        width, height = info.width, abs(info.height)
        header = (ctypes.c_int32 * 11)(40, width, -height, 1 | (32 << 16), 0, 0, 0, 0, 0, 0, 0)
        buffer = ctypes.create_string_buffer(width * height * 4)
        if not width or not gdi32.GetDIBits(dc, bitmap, 0, height, buffer, header, 0):
            return None
    finally:
        gdi32.DeleteDC(dc)
        gdi32.DeleteObject(bitmap)
    return compose(buffer.raw, width, height)


def compose(data, width, height):
    """BGRA с уже умноженной прозрачностью -> строки RGB на цвете карточки."""
    back = tuple(int(CARD[i:i + 2], 16) for i in (1, 3, 5))
    opaque = not any(data[3::4])   # у старых значков прозрачности нет совсем
    rows = []
    for y in range(height):
        row = []
        for i in range(y * width * 4, (y + 1) * width * 4, 4):
            alpha = 255 if opaque else data[i + 3]
            row.append(tuple(min(255, data[i + 2 - n] + back[n] * (255 - alpha) // 255) for n in range(3)))
        rows.append(row)
    return rows


def file_icon(path):
    if not hasattr(ctypes, "windll"):
        return ""
    rows = None
    if path.lower().endswith((".cpl", ".exe")):
        from audio import exe_icon
        rows = exe_icon(path, SIZE, CARD)
    rows = rows or shell_icon(path)
    return data_url("image/png", png(rows)) if rows else ""


KINDS = ((b"\0\0\1\0", "image/x-icon"), (b"\x89PNG", "image/png"), (b"GIF8", "image/gif"),
         (b"\xff\xd8", "image/jpeg"), (b"<svg", "image/svg+xml"))


def site_icon(url):
    """favicon.ico с самого сайта."""
    parts = urlsplit(url)
    request = urllib.request.Request(f"{parts.scheme}://{parts.netloc}/favicon.ico",
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=5) as answer:
        raw = answer.read(600_000)
    kind = next((kind for start, kind in KINDS if raw.startswith(start)), None)
    return data_url(kind, raw) if kind else ""


def icon(key):
    """key: номер системной программы, «term:…», «res» или «app:путь/ссылка». "" если значка нет."""
    if key in found:
        return found[key]
    result = ""
    try:
        if key.startswith("app:"):
            target = key[4:]
            result = site_icon(target) if target.lower().startswith(("http://", "https://")) else file_icon(target)
        else:
            for path in SYSTEM.get(key, []):
                result = file_icon(path)
                if result:
                    break
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        pass
    if result:
        found[key] = result   # пустое не запоминаем: сайт мог быть недоступен
    return result
