"""Чтение и запись таблицы доступа.

GoogleSheetsBackend ходит в Google Sheets API по ключу сервисной учётки.
Сессию (AuthorizedSession) можно подставить снаружи, это нужно для тестов.
"""
from __future__ import annotations

import datetime as dt
import email.utils
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

from ..constants import ACCESS_SHEET_RANGE
from ..errors import AccessDenied, AppError, NetworkError

BASE_URL = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

_NETWORK_NAMES = {
    "ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout", "TransportError",
    "ProxyError", "SSLError", "ChunkedEncodingError", "ConnectionResetError", "TimeoutError",
}


@dataclass
class TableData:
    rows: list[list[str]]
    server_now: dt.datetime | None = None   # время сервера Google (из заголовка Date)


class AccessBackend(Protocol):
    def read_table(self) -> TableData: ...
    def write_cell(self, row: int, col: int, value: str) -> None: ...


def col_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    s, i = "", index + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _is_network_error(exc: BaseException) -> bool:
    return any(c.__name__ in _NETWORK_NAMES for c in type(exc).__mro__)


def http_request(session: Any, method: str, url: str, **kwargs):
    """Запрос к Google с понятными ошибками (сеть, доступ, таблица не найдена)."""
    try:
        resp = session.request(method, url, timeout=20, **kwargs)
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001
        names = {c.__name__ for c in type(e).__mro__}
        if "RefreshError" in names:
            email = getattr(getattr(session, 'credentials', None), 'client_email', '???')
            kid = getattr(getattr(session, 'credentials', None), 'private_key_id', '???')
            raise AccessDenied(
                f"Ключ сервисной учётки отозван в Google Cloud. "
                f"Учётка: {email} (ID ключа: {kid}). "
                f"Создайте новый ключ (Keys → Add key → Create new key → JSON) и замените service_account.json.",
                "E-AUTH") from e
        if _is_network_error(e) or isinstance(e, OSError):
            raise NetworkError(str(e)) from e
        raise
    status = resp.status_code
    if status in (401, 403):
        raise AccessDenied("Нет доступа к таблице", "E-DENIED")
    if status == 404:
        raise AccessDenied("Таблица не найдена", "E-NOTFOUND")
    if status == 429 or status >= 500:
        raise NetworkError(f"Сервис Google временно недоступен ({status})", "E-SVC")
    if status >= 400:
        raise AppError(f"Ошибка обращения к таблице ({status})", "E-HTTP")
    return resp


class GoogleSheetsBackend:
    def __init__(self, sheet_id: str, session: Any, tab: str | None = None,
                 read_range: str = ACCESS_SHEET_RANGE):
        self._id = sheet_id
        self._session = session
        self._tab = tab
        self._range = read_range

    @classmethod
    def from_key_file(cls, key_path: str, sheet_id: str, tab: str | None = None,
                      read_range: str = ACCESS_SHEET_RANGE) -> "GoogleSheetsBackend":
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
        creds = service_account.Credentials.from_service_account_file(key_path, scopes=SCOPES)
        return cls(sheet_id, AuthorizedSession(creds), tab, read_range)

    # ---- внутреннее ----
    def _a1(self, cells: str) -> str:
        if self._tab:
            return "'" + self._tab.replace("'", "''") + "'!" + cells
        return cells

    def _request(self, method: str, url: str, **kwargs):
        return http_request(self._session, method, url, **kwargs)

    # ---- API ----
    def read_table(self) -> TableData:
        url = f"{BASE_URL}/{self._id}/values/{quote(self._a1(self._range), safe='')}"
        resp = self._request("GET", url, params={
            "valueRenderOption": "FORMATTED_VALUE",
            "majorDimension": "ROWS",
        })
        data = resp.json()
        rows = [[("" if c is None else str(c)) for c in row] for row in data.get("values", [])]
        server_now = None
        raw_date = getattr(resp, "headers", {}).get("Date") if getattr(resp, "headers", None) else None
        if raw_date:
            try:
                server_now = email.utils.parsedate_to_datetime(raw_date)
            except (TypeError, ValueError):
                server_now = None
        return TableData(rows, server_now)

    def write_cell(self, row: int, col: int, value: str) -> None:
        cell = f"{col_letter(col)}{row + 1}"
        rng = self._a1(cell)
        url = f"{BASE_URL}/{self._id}/values/{quote(rng, safe='')}"
        self._request("PUT", url, params={"valueInputOption": "RAW"},
                      json={"range": rng, "majorDimension": "ROWS", "values": [[value]]})
