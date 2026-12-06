"""Папки программы."""
import os
import sys
from pathlib import Path

from .constants import APP_NAME


def data_dir() -> Path:
    """Папка данных пользователя (настройки, логи). Для тестов можно задать DUSHBOARDXV_HOME."""
    env = os.environ.get("DUSHBOARDXV_HOME")
    if env:
        p = Path(env)
    elif os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(base) / APP_NAME
    else:
        p = Path.home() / ".local" / "share" / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def app_dir() -> Path:
    """Папка, где лежит программа (рядом с .exe или корень проекта)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def ui_dir() -> Path:
    return Path(__file__).resolve().parent / "ui"


def log_file() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "app.log"


def backgrounds_dir() -> Path:
    """Папка с картинками для фона: «backgrounds» рядом с программой. Если туда нельзя писать — в папке данных."""
    for base in (app_dir(), data_dir()):
        p = base / "backgrounds"
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:
            continue
    return data_dir()
