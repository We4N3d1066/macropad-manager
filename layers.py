"""Программные слои. На самом макропаде переключателя нет, поэтому в его первый
слой записываются бинды того слоя профиля, который сейчас выбран."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "layer.txt"
DEFAULT_KEYS = {"1": "Ctrl+Alt+1", "2": "Ctrl+Alt+2", "3": "Ctrl+Alt+3"}
PAUSE = 0.008   # пауза между пакетами: с обычной (0.05) слой меняется больше секунды
MODIFIERS = {"Ctrl": (0x11,), "Alt": (0x12,), "Shift": (0x10,), "Win": (0x5B, 0x5C)}


def active():
    try:
        value = STATE.read_text(encoding="utf-8").strip()
    except OSError:
        return "1"
    return value if value in DEFAULT_KEYS else "1"


def remember(number):
    STATE.write_text(str(number), encoding="utf-8")


def parse(text):
    """'Ctrl+Alt+1' -> (код клавиши, множество модификаторов) или None."""
    *mods, key = str(text).split("+")
    if not mods or any(m not in MODIFIERS for m in mods):
        return None
    if len(key) == 1 and key.isascii() and key.isalnum():
        return ord(key.upper()), frozenset(mods)
    if key[:1] == "F" and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        return 0x6F + int(key[1:]), frozenset(mods)
    return None


def hotkeys(config):
    """{(код, модификаторы): номер слоя}"""
    saved = {**DEFAULT_KEYS, **(config.get("layerKeys") or {})}
    return {parse(text): n for n, text in saved.items() if parse(text)}


def switch(core, config, number):
    """Записывает в макропад кнопки 1–6 выбранного слоя. Кноб слои не трогают."""
    profile = config.get("profiles", {}).get(config.get("profile"), {})
    binds = profile.get(str(number), {})
    core.write_binds([(n, binds.get(str(n))) for n in range(1, 7)], 1, pause=PAUSE)
    remember(number)
