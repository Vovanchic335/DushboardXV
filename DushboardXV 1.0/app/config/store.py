"""Хранение настроек.

Сейчас общий конфиг лежит в файле в папке данных. Позже его место займёт Drive:
для этого достаточно написать другой класс с теми же методами.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .defaults import default_config, upgrade_config
from .models import default_personal, validate_config, validate_personal

log = logging.getLogger(__name__)


def _atomic_write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class ConfigStore:
    def __init__(self, home: str | Path):
        self._dir = Path(home)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._shared = self._dir / "shared_config.json"
        self._personal = self._dir / "personal.json"

    def _read(self, path: Path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (ValueError, OSError):
            log.exception("Файл настроек повреждён: %s", path)
            try:
                os.replace(path, path.with_suffix(path.suffix + ".bad"))
            except OSError:
                pass
            return None

    def load_shared(self) -> dict:
        raw = self._read(self._shared)
        if raw is not None:
            try:
                return validate_config(upgrade_config(raw))
            except ValueError:
                log.exception("Общий конфиг не прошёл проверку, берём настройки по умолчанию")
        return default_config()

    def save_shared(self, cfg: dict) -> dict:
        new = validate_config(cfg)
        old = self._read(self._shared)
        old_rev = old.get("revision", 0) if isinstance(old, dict) and isinstance(old.get("revision"), int) else 0
        new["revision"] = old_rev + 1
        _atomic_write(self._shared, new)
        return new

    def load_personal(self) -> dict:
        raw = self._read(self._personal)
        return validate_personal(raw) if raw is not None else default_personal()

    def save_personal(self, prefs: dict) -> dict:
        new = validate_personal(prefs)
        _atomic_write(self._personal, new)
        return new
