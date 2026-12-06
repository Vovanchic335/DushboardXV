"""Поиск ключа сервисной учётки и создание подключения к таблице доступа."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .constants import ACCESS_SHEET_ID, ACCESS_SHEET_TAB
from .errors import KeyMissingError
from .paths import app_dir, data_dir


def find_key_file() -> Path:
    """Порядок поиска:
    1) переменная окружения DUSHBOARDXV_KEY;
    2) service_account.json рядом с программой;
    3) service_account.json в папке данных (%LOCALAPPDATA%\\DushboardXV);
    4) путь «service_account_file» из settings.json в папке данных.
    """
    candidates: list[Path] = []
    env = os.environ.get("DUSHBOARDXV_KEY")
    if env:
        candidates.append(Path(env))
    candidates.append(app_dir() / "service_account.json")
    candidates.append(data_dir() / "service_account.json")
    settings = data_dir() / "settings.json"
    if settings.exists():
        try:
            p = json.loads(settings.read_text(encoding="utf-8")).get("service_account_file")
            if p:
                candidates.append(Path(p))
        except (ValueError, OSError):
            pass
    for c in candidates:
        if c.is_file():
            return c
    raise KeyMissingError("Файл ключа сервисной учётки не найден: " + "; ".join(str(c) for c in candidates))


def real_backend_factory():
    """Подключение к настоящей таблице доступа."""
    from .access.backend import GoogleSheetsBackend
    key = find_key_file()
    return GoogleSheetsBackend.from_key_file(str(key), ACCESS_SHEET_ID, ACCESS_SHEET_TAB)


def real_sheets_factory():
    """Подключение к таблицам с данными (только чтение)."""
    from .data.sheets import GoogleSheets
    return GoogleSheets.from_key_file(str(find_key_file()))


def service_email() -> str:
    """Почта сервисной учётки: её нужно добавить в «Доступ» к таблице с данными. Не секрет."""
    try:
        return str(json.loads(find_key_file().read_text(encoding="utf-8")).get("client_email", ""))
    except Exception:  # noqa: BLE001
        return ""
