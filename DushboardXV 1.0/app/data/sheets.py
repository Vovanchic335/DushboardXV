"""Чтение любых Google-таблиц (не таблицы доступа) по ключу сервисной учётки.

Клиент умеет две вещи: перечислить листы таблицы и прочитать лист целиком (как видит человек: «отформатированные» значения).
Всё читается кэшем на короткое время, чтобы вкладка из 10 виджетов не делала 10 запросов к Google.
Сессию (AuthorizedSession) можно подставить снаружи; для тестов есть FakeSheets.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

from ..access.backend import BASE_URL, http_request
from ..errors import AppError

META_TTL = 300      # список листов меняется редко
DATA_TTL = 20       # значения листа (чтобы автообновление раз в 30 секунд видело свежие данные)
MAX_CELLS = 10_000_000  # защита от случайного подключения гигантской таблицы


@dataclass(frozen=True)
class SheetInfo:
    title: str
    gid: int
    index: int
    hidden: bool = False


class SheetsClient(Protocol):
    def list_sheets(self, spreadsheet_id: str) -> tuple[str, list[SheetInfo]]: ...
    def read_sheet(self, spreadsheet_id: str, title: str) -> list[list[str]]: ...
    def clear_cache(self) -> None: ...


_ID_RE = re.compile(r"/spreadsheets/d/([A-Za-z0-9_-]+)")
_BARE_ID = re.compile(r"^[A-Za-z0-9_-]{20,}$")
_GID_RE = re.compile(r"[#&?]gid=(\d+)")


def parse_sheet_url(text: str) -> tuple[str, int | None]:
    """Ссылка (или просто id) → (id таблицы, gid листа из ссылки или None)."""
    s = (text or "").strip()
    m = _ID_RE.search(s)
    if m:
        g = _GID_RE.search(s)
        return m.group(1), (int(g.group(1)) if g else None)
    if _BARE_ID.match(s):
        return s, None
    raise ValueError("Не похоже на ссылку на Google-таблицу. Скопируйте адрес из браузера целиком.")


class GoogleSheets:
    def __init__(self, session: Any):
        self._session = session
        self._lock = threading.Lock()
        self._meta: dict[str, tuple[float, tuple[str, list[SheetInfo]]]] = {}
        self._data: dict[tuple[str, str], tuple[float, list[list[str]]]] = {}

    @classmethod
    def from_key_file(cls, key_path: str) -> "GoogleSheets":
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
        creds = service_account.Credentials.from_service_account_file(
            key_path, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
        return cls(AuthorizedSession(creds))

    def clear_cache(self) -> None:
        with self._lock:
            self._meta.clear()
            self._data.clear()

    def list_sheets(self, spreadsheet_id: str) -> tuple[str, list[SheetInfo]]:
        now = time.time()
        with self._lock:
            hit = self._meta.get(spreadsheet_id)
            if hit and now - hit[0] < META_TTL:
                return hit[1]
        resp = http_request(self._session, "GET", f"{BASE_URL}/{spreadsheet_id}",
                            params={"fields": "properties.title,sheets.properties(sheetId,title,index,hidden)"})
        j = resp.json()
        sheets = [SheetInfo(p["title"], int(p.get("sheetId", 0)), int(p.get("index", i)), bool(p.get("hidden")))
                  for i, sh in enumerate(j.get("sheets", [])) for p in [sh.get("properties", {})]]
        sheets.sort(key=lambda x: x.index)
        out = (j.get("properties", {}).get("title", ""), sheets)
        with self._lock:
            self._meta[spreadsheet_id] = (now, out)
        return out

    def read_sheet(self, spreadsheet_id: str, title: str) -> list[list[str]]:
        key = (spreadsheet_id, title)
        now = time.time()
        with self._lock:
            hit = self._data.get(key)
            if hit and now - hit[0] < DATA_TTL:
                return hit[1]
        rng = "'" + title.replace("'", "''") + "'"
        resp = http_request(self._session, "GET", f"{BASE_URL}/{spreadsheet_id}/values/{quote(rng, safe='')}",
                            params={"valueRenderOption": "FORMATTED_VALUE", "majorDimension": "ROWS"})
        rows = [[("" if c is None else str(c)) for c in r] for r in resp.json().get("values", [])]
        if sum(len(r) for r in rows) > MAX_CELLS:
            raise AppError("Лист слишком большой (больше 10 миллионов заполненных ячеек)", "E-BIG")
        with self._lock:
            self._data[key] = (now, rows)
        return rows


class FakeSheets:
    """Таблицы «в памяти»: для тестов и dev_server.py.
    books = {"id таблицы": {"title": "Название", "sheets": [("Лист", [[...], ...]), ...]}}"""

    def __init__(self, books: dict | None = None, fail: Exception | None = None):
        self.books = books or {}
        self.fail = fail
        self.reads = 0

    def clear_cache(self) -> None:
        pass

    def _book(self, sid: str) -> dict:
        if self.fail:
            raise self.fail
        if sid not in self.books:
            from ..errors import AccessDenied
            raise AccessDenied("Таблица не найдена или у сервисной учётки нет доступа к ней", "E-NOTFOUND")
        return self.books[sid]

    def list_sheets(self, spreadsheet_id: str) -> tuple[str, list[SheetInfo]]:
        b = self._book(spreadsheet_id)
        return b.get("title", ""), [SheetInfo(t, 1000 + i, i) for i, (t, _) in enumerate(b["sheets"])]

    def read_sheet(self, spreadsheet_id: str, title: str) -> list[list[str]]:
        self.reads += 1
        for t, rows in self._book(spreadsheet_id)["sheets"]:
            if t == title:
                return [list(r) for r in rows]
        raise AppError(f"Лист «{title}» не найден", "E-NOSHEET")
