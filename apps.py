"""Запуск программ и ссылок с кнопок макропада.

У каждой программы свой номер (slot). Кнопка посылает F21–F24 с модификаторами,
фоновая программа ловит это сочетание и открывает то, что стоит под номером.
"""
import json
import os
import re

# системные программы: номер -> что открыть (названия показывает ui.html)
PRESETS = {0: "devmgmt.msc", 1: "taskmgr.exe", 2: "ms-settings:", 3: "control.exe",
           4: "explorer.exe", 5: "calc.exe", 6: "notepad.exe", 7: "mmsys.cpl",
           8: "ms-settings:appsfeatures", 9: "ncpa.cpl", 10: "diskmgmt.msc",
           11: "ms-screenclip:"}
FIRST_VK = 0x84   # F21
MOD_SETS = [frozenset(), frozenset({"Ctrl"}), frozenset({"Shift"}), frozenset({"Ctrl", "Shift"}),
            frozenset({"Ctrl", "Alt"}), frozenset({"Ctrl", "Shift", "Alt"})]
VKS = range(FIRST_VK, FIRST_VK + 4)


def slot_of(vk, mods):
    if vk not in VKS or mods not in MOD_SETS:
        return None
    return MOD_SETS.index(mods) * 4 + vk - FIRST_VK


def target(config_path, slot):
    if slot in PRESETS:
        return PRESETS[slot]
    try:
        entries = json.loads(config_path.read_text(encoding="utf-8")).get("apps", [])
        return next((e["target"] for e in entries if e["slot"] == slot), None)
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None


def open_slot(config_path, slot):
    """Открывает программу под номером. Возвращает "" или текст ошибки."""
    what = target(config_path, slot)
    if not what:
        return "Nothing is set for this button"
    # «youtube.com» без https:// тоже считается ссылкой
    if re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", what) and not re.search(r"\.(exe|lnk|msc|cpl|bat|url)$", what, re.I):
        what = "https://" + what
    try:
        os.startfile(what)
    except (OSError, AttributeError) as problem:
        return str(problem)
    return ""
