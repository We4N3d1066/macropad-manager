"""Запись в макропад 1189:8890 и файл настроек (тот же, что у прошлой версии)."""
import json
import time
from pathlib import Path

import hid

CONFIG = Path.home() / ".macropad_manager.json"

NAMES = {1: "Кнопка 1", 2: "Кнопка 2", 3: "Кнопка 3", 4: "Кнопка 4",
         5: "Кнопка 5", 6: "Кнопка 6", 13: "Крутилка влево",
         14: "Нажатие крутилки", 15: "Крутилка вправо"}

KEYS = {chr(65 + i): 0x04 + i for i in range(26)}
KEYS.update({str((i + 1) % 10): 0x1E + i for i in range(10)})
KEYS.update({f"F{i + 1}": 0x3A + i for i in range(12)})
KEYS.update({f"F{i + 13}": 0x68 + i for i in range(12)})
KEYS.update({"Enter": 0x28, "Esc": 0x29, "Backspace": 0x2A, "Tab": 0x2B,
             "Пробел": 0x2C, "PrtSc": 0x46, "Home": 0x4A, "PageUp": 0x4B,
             "Delete": 0x4C, "End": 0x4D, "PageDown": 0x4E, "Вправо": 0x4F,
             "Влево": 0x50, "Вниз": 0x51, "Вверх": 0x52})
MODS = {"Ctrl": 1, "Shift": 2, "Alt": 4, "Win": 8}
MEDIA = {"Пауза / играть": 0xCD, "Следующий трек": 0xB5, "Предыдущий трек": 0xB6,
         "Громче": 0xE9, "Тише": 0xEA, "Без звука": 0xE2}
MOUSE = {"Левый клик": (1, 0), "Правый клик": (2, 0), "Средний клик": (4, 0),
         "Колесо вверх": (0, 1), "Колесо вниз": (0, 0xFF)}
KINDS = ["Клавиши", "Медиа", "Мышь"]


def key_bind(key, mods=()):
    return {"kind": "Клавиши", "value": key, "mods": list(mods)}


def default_config():
    shot = key_bind("S", ["Win", "Shift"])
    layer = {"1": shot, "2": shot,
             "3": {"kind": "Мышь", "value": "Левый клик"},
             "4": {"kind": "Медиа", "value": "Следующий трек"},
             "5": {"kind": "Медиа", "value": "Пауза / играть"},
             "6": {"kind": "Мышь", "value": "Правый клик"}}
    return {"accent": "#9b5cff", "profile": "Основной",
            "profiles": {"Основной": {"1": layer}}}


def describe(bind):
    if not bind:
        return "Не назначено"
    return " + ".join(bind.get("mods", []) + [bind["value"]])


def write_led(mode, pause=0.05):
    """Режим подсветки кнопок (0, 1, 2), команда как в родной программе."""
    path = next((d["path"] for d in hid.enumerate(0x1189, 0x8890)
                 if d["interface_number"] == 1), None)
    if path is None:
        raise OSError("Макропад не найден. Проверь USB-кабель.")
    dev = hid.device()
    dev.open_path(path)
    try:
        for data in ((0xB0, 0x18, mode), (0xAA, 0xA1)):
            if dev.write(bytes([3, *data]).ljust(65, b"\0")) < 0:
                raise OSError("Не удалось записать в макропад.")
            time.sleep(pause)
    finally:
        dev.close()


def write_binds(items, layer, pause=0.05):
    """items: список (номер элемента, бинд или None для снятия)."""
    path = next((d["path"] for d in hid.enumerate(0x1189, 0x8890)
                 if d["interface_number"] == 1), None)
    if path is None:
        raise OSError("Макропад не найден. Проверь USB-кабель.")
    dev = hid.device()
    dev.open_path(path)

    def send(*data):
        if dev.write(bytes([3, *data]).ljust(65, b"\0")) < 0:
            raise OSError("Не удалось записать в макропад.")
        time.sleep(pause)

    try:
        for num, bind in items:
            kind = bind["kind"] if bind else "Клавиши"
            tag = (layer << 4) | (KINDS.index(kind) + 1)
            send(0xA1, layer)
            if kind == "Клавиши":
                mods = sum(MODS[m] for m in bind["mods"]) if bind else 0
                usage = KEYS[bind["value"]] if bind else 0
                send(num, tag, 1, 0, mods, 0)
                send(num, tag, 1, 1, mods, usage)
            elif kind == "Медиа":
                send(num, tag, MEDIA[bind["value"]], 0)
            else:
                buttons, wheel = MOUSE[bind["value"]]
                send(num, tag, buttons, 0, 0, wheel, 0)
            send(0xAA, 0xAA)
    finally:
        dev.close()
