"""Действия раздела Extras, которым нужна программа на компьютере."""
import base64
import os
import subprocess
from pathlib import Path

TERMINALS = {"wt": "wt.exe", "powershell": "powershell.exe", "cmd": "cmd.exe"}


def discord_file():
    """Значок или exe установленного Discord (или None)."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    for name in ("Discord", "DiscordPTB", "DiscordCanary"):
        icon = base / name / "app.ico"
        if icon.is_file():
            return icon
        found = sorted((base / name).glob("app-*/Discord*.exe"), key=lambda p: p.stat().st_mtime)
        if found:
            return found[-1]
    return None


def app_icon(name):
    """Значок приложения с этого компьютера как data:-ссылка (или "")."""
    path = discord_file() if name == "discord" else None
    if not path:
        return ""
    from audio import exe_icon
    from audio_api import CARD, png
    rows = exe_icon(str(path), 48, CARD)
    return "data:image/png;base64," + base64.b64encode(png(rows)).decode() if rows else ""


def open_terminal(kind="wt"):
    """Открывает терминал в домашней папке. Возвращает "" или текст ошибки."""
    program = TERMINALS.get(kind, "wt.exe")
    command = [program, "-d", str(Path.home())] if program == "wt.exe" else [program]
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    try:
        subprocess.Popen(command, cwd=Path.home(), creationflags=flags)
    except FileNotFoundError:
        if program == "wt.exe":   # Windows Terminal не установлен
            return open_terminal("powershell")
        return f"{program} was not found"
    except OSError as problem:
        return str(problem)
    return ""
