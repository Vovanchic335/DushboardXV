"""Проверка разрешения на запуск, вход по паролям, чтение и запись учёток и ролей.

Все решения принимаются здесь, на стороне Python. Интерфейс только показывает результат.
"""
from __future__ import annotations

import datetime as dt
import hmac
import re
from dataclasses import dataclass, replace
from enum import Enum

from ..constants import SOFTWARE_ROW_NAME
from ..errors import AccessDenied, AccessFormatError, AppError, NetworkError
from ..version import compare_versions, parse_version
from .backend import AccessBackend
from .roles import (GOD_NAME, Account, Directory, Identity, dump_accounts, dump_roles, parse_accounts,
                    parse_god_see, parse_roles)

ON_WORDS = {"вкл", "on", "true", "yes", "да", "1"}
DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%Y/%m/%d", "%Y.%m.%d")


class AccessState(str, Enum):
    OK = "ok"
    UPDATE_REQUIRED = "update_required"
    BLOCKED = "blocked"
    NO_INTERNET = "no_internet"


@dataclass(frozen=True)
class AccessInfo:
    name: str
    enabled: bool
    expires_raw: str
    version: str
    god_password: str
    accounts_raw: str           # ячейка «Пароли Админов»: строки «Имя: пароль: роль»
    row: int                    # номер строки ПО (с нуля)
    admin_col: int | None       # колонка «Пароли Админов» (с нуля)
    roles_raw: str = ""         # ячейка «Роли» (JSON)
    roles_col: int | None = None


@dataclass
class AccessResult:
    state: AccessState
    code: str = ""
    info: AccessInfo | None = None
    table_version: str | None = None
    detail: str = ""


# ---------- разбор таблицы ----------

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower().replace("ё", "е"))


def _cell(row: list[str], idx: int | None) -> str:
    if idx is None or idx >= len(row):
        return ""
    return str(row[idx])


def _map_columns(header_row: list[str]) -> dict[str, int]:
    cols: dict[str, int] = {}
    for i, raw in enumerate(header_row):
        h = _norm(raw)
        if not h:
            continue
        if h.startswith("состояние"):
            cols.setdefault("status", i)
        elif h.startswith("срок"):
            cols.setdefault("expiry", i)
        elif h.startswith("название"):
            cols.setdefault("name", i)
        elif h.startswith("версия"):
            cols.setdefault("version", i)
        elif "парол" in h and "бог" in h:
            cols.setdefault("god", i)
        elif "парол" in h and "админ" in h:
            cols.setdefault("admin", i)
        elif h.startswith("роли"):
            cols.setdefault("roles", i)
    return cols


def parse_access_table(rows: list[list[str]], software: str = SOFTWARE_ROW_NAME) -> AccessInfo:
    header_idx, cols = None, {}
    for i, row in enumerate(rows[:10]):
        m = _map_columns(row)
        if {"status", "expiry", "name", "version"} <= m.keys():
            header_idx, cols = i, m
            break
    if header_idx is None:
        raise AccessFormatError("В таблице не найдена строка заголовков", "E-FORMAT")
    for j in range(header_idx + 1, len(rows)):
        row = rows[j]
        if _cell(row, cols["name"]).strip().lower() == software.lower():
            return AccessInfo(
                name=software,
                enabled=_norm(_cell(row, cols["status"])) in ON_WORDS,
                expires_raw=_cell(row, cols["expiry"]).strip(),
                version=_cell(row, cols["version"]).strip(),
                god_password=_cell(row, cols.get("god")).strip(),
                accounts_raw=_cell(row, cols.get("admin")).strip(),
                row=j,
                admin_col=cols.get("admin"),
                roles_raw=_cell(row, cols.get("roles")).strip(),
                roles_col=cols.get("roles"),
            )
    raise AccessFormatError(f"В таблице нет строки «{software}»", "E-NOROW")


def parse_date(text: str) -> dt.date | None:
    s = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


# ---------- проверка запуска ----------

def check_access(backend: AccessBackend, app_version: str, software: str = SOFTWARE_ROW_NAME,
                 today: dt.date | None = None) -> AccessResult:
    try:
        table = backend.read_table()
    except NetworkError as e:
        return AccessResult(AccessState.NO_INTERNET, e.code, detail=str(e))
    except AccessDenied as e:
        return AccessResult(AccessState.BLOCKED, e.code, detail=str(e))
    except AppError as e:
        return AccessResult(AccessState.BLOCKED, e.code, detail=str(e))

    try:
        info = parse_access_table(table.rows, software)
    except AccessFormatError as e:
        return AccessResult(AccessState.BLOCKED, e.code, detail=str(e))

    if not info.enabled:
        return AccessResult(AccessState.BLOCKED, "E-OFF", info, info.version, "Состояние: выключено")

    expires = parse_date(info.expires_raw)
    if expires is None:
        return AccessResult(AccessState.BLOCKED, "E-DATE", info, info.version, "Не задан срок действия")
    if today is None:
        now = table.server_now
        today = now.astimezone().date() if now else dt.date.today()
    if today > expires:
        return AccessResult(AccessState.BLOCKED, "E-EXPIRED", info, info.version, "Срок действия истёк")

    try:
        parse_version(info.version)
        newer_in_table = compare_versions(app_version, info.version) < 0
    except ValueError:
        return AccessResult(AccessState.BLOCKED, "E-VERSION", info, info.version, "Неверный формат версии")
    if newer_in_table:
        return AccessResult(AccessState.UPDATE_REQUIRED, "E-UPDATE", info, info.version)
    return AccessResult(AccessState.OK, "", info, info.version)


# ---------- вход ----------

def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def directory_of(info: AccessInfo) -> Directory:
    accounts, warns = parse_accounts(info.accounts_raw)
    return Directory(parse_roles(info.roles_raw), accounts, roles_supported=info.roles_col is not None, warnings=warns,
                     god_see=parse_god_see(info.roles_raw))


def authenticate(info: AccessInfo, password: str) -> Identity | None:
    """Кто вошёл по этому паролю. Пароль Бога проверяется первым. Пустые пароли не считаются."""
    pw = (password or "").strip()
    if not pw:
        return None
    if info.god_password and _same(pw, info.god_password):
        return Identity(GOD_NAME, GOD_NAME, True)
    d = directory_of(info)
    acc = d.account_by_password(pw, _same)
    if acc is None:
        return None
    return Identity(acc.name, d.canonical_role(acc.role), False)


def reload_info(backend: AccessBackend, software: str = SOFTWARE_ROW_NAME) -> AccessInfo:
    """Свежая копия строки ПО из таблицы (перед любой записью, чтобы не затереть чужие правки)."""
    return parse_access_table(backend.read_table().rows, software)


def write_accounts(backend: AccessBackend, info: AccessInfo, accounts: list[Account]) -> AccessInfo:
    if info.admin_col is None:
        raise AccessFormatError("В таблице нет колонки «Пароли Админов»", "E-NOADMINCOL")
    text = dump_accounts(accounts)
    backend.write_cell(info.row, info.admin_col, text)
    return replace(info, accounts_raw=text)


def write_roles(backend: AccessBackend, info: AccessInfo, roles, god_see=None) -> AccessInfo:
    if info.roles_col is None:
        raise AccessFormatError(
            "В таблице доступа нет колонки «Роли». Добавьте заголовок «Роли» справа от «Пароли Админов».", "E-NOROLESCOL")
    text = dump_roles(roles, parse_god_see(info.roles_raw) if god_see is None else god_see)
    backend.write_cell(info.row, info.roles_col, text)
    return replace(info, roles_raw=text)
