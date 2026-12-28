"""Переводы для всплывающих окошек и меню в трее. Окно программы переводится в ui.html."""
import json

WORDS = {   # английский: (русский, китайский)
    "LAYER": ("СЛОЙ", "层"),
    "Layer": ("Слой", "层"),
    "SELECT SOURCE": ("ВЫБЕРИ ИСТОЧНИК", "选择音源"),
    "Master": ("Общая", "主音量"),
    "Microphone": ("Микрофон", "麦克风"),
    "Microphone on": ("Микрофон включён", "麦克风已开启"),
    "No microphone": ("Микрофон не найден", "未找到麦克风"),
    "MICROPHONE": ("МИКРОФОН", "麦克风"),
    "REFRESH RATE": ("ЧАСТОТА ЭКРАНА", "刷新率"),
    "CLOSE PROGRAM": ("ЗАКРЫТИЕ ПРОГРАММЫ", "关闭程序"),
    "PRESS AGAIN TO CLOSE": ("НАЖМИ ЕЩЁ РАЗ, ЧТОБЫ ЗАКРЫТЬ", "再按一次关闭"),
    "CLOSED": ("ЗАКРЫТО", "已关闭"),
    "This window cannot be closed": ("Это окно закрывать нельзя", "无法关闭此窗口"),
    "Windows does not allow this": ("Windows не даёт это сделать", "Windows 不允许此操作"),
    "This screen offers only one refresh rate": ("У экрана только одна частота", "屏幕只有一种刷新率"),
    "Muted": ("Без звука", "已静音"),
    "RESOLUTION": ("РАЗРЕШЕНИЕ", "分辨率"),
    "TERMINAL": ("ТЕРМИНАЛ", "终端"),
    "MACROPAD": ("МАКРОПАД", "宏键盘"),
    "Set it up on the Extras tab": ("Настрой на вкладке Экстра", "请在扩展功能页设置"),
    "Open MacroPad Manager": ("Открыть MacroPad Manager", "打开 MacroPad Manager"),
    "Start with Windows": ("Запускать вместе с Windows", "开机启动"),
    "Exit": ("Выход", "退出"),
    "PROGRAM": ("ПРОГРАММА", "程序"),
    "Nothing is set for this button": ("Для этой кнопки ничего не задано", "此按键未设置任何内容"),
}


def tr(text, lang):
    pair = WORDS.get(text)
    return pair[lang == "zh"] if pair and lang in ("ru", "zh") else text


def current(config_path):
    try:
        return json.loads(config_path.read_text(encoding="utf-8")).get("lang", "en")
    except (OSError, ValueError, AttributeError):
        return "en"
