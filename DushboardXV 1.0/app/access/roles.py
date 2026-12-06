"""Роли, права и учётки (как в Дискорде).

Хранение в таблице доступа:
  * учётки — одна ячейка, по строке на учётку: «Имя: пароль: роль»;
  * роли   — одна ячейка (колонка «Роли»), JSON: порядок сверху вниз, цвет, права.

Иерархия: чем выше роль в списке, тем она старше. «БОГ» всегда выше всех и не хранится в списке.
«Пользователь» всегда последняя. Редактировать можно только тех, кто ниже тебя.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

GOD_NAME = "БОГ"
USER_NAME = "Пользователь"
ADMIN_NAME = "Админ"
GOD_RANK = 10_000
MAX_NAME_LEN = 30
ROLES_FORMAT = 2        # 2: подробные права (0.4); в формате 1 были укрупнённые
DEFAULT_COLORS = ["#7aa6ff", "#6fd3b0", "#f2a88a", "#b79cf5", "#f27a85", "#e9d36a"]

# Права, которые есть у любой роли (в списке галочек не показываются)
BASE_PERMS = ("view", "personal")

# key, название, подсказка, группа. Правило: всё, что можно настроить или создать, имеет свою галочку.
PERMISSIONS: list[tuple[str, str, str, str]] = [
    ("edit_layout", "Двигать виджеты и менять их размер", "Режим «Настроить»: перетаскивание, «Выровнять»", "Дашборд"),
    ("add_widgets", "Добавлять и удалять виджеты", "Создание новых виджетов на вкладках и удаление существующих", "Дашборд"),
    ("edit_widgets", "Менять настройки виджетов", "Тип, название, цвет, какой показатель показывать", "Дашборд"),
    ("manage_tabs", "Управлять вкладками", "Добавлять, переименовывать, переставлять и удалять вкладки", "Дашборд"),
    ("edit_appearance", "Менять оформление для всех", "Тема и палитра по умолчанию для всех пользователей", "Дашборд"),
    ("create_sections", "Создавать участки", "Добавлять новые участки", "Участки"),
    ("rename_sections", "Переименовывать участки", "Менять названия участков и раздела «Производство»", "Участки"),
    ("delete_sections", "Удалять участки", "Вместе с их вкладками и виджетами", "Участки"),
    ("edit_total", "Менять состав «Производства»", "Какие участки входят в сумму", "Участки"),
    ("edit_sources", "Подключать таблицы", "Ссылки на таблицы и правила выбора листа", "Данные"),
    ("edit_indicators", "Настраивать показатели", "Откуда брать цифры: адреса ячеек, фильтры, агрегаты", "Данные"),
    ("manage_accounts", "Управлять учётками", "Создавать, менять и удалять учётки ниже своей роли", "Доступ"),
    ("manage_roles", "Управлять ролями", "Создавать и настраивать роли ниже своей, менять их порядок", "Доступ"),
]
# Права из прошлых версий (роли уже записаны в таблице): каждое превращается в набор новых
LEGACY_PERMS = {
    "manage_sections": ["create_sections", "rename_sections", "delete_sections", "edit_total"],
}
LEGACY_ALSO = {   # старое право расширилось: кто имел его, получает и новые
    "edit_layout": ["add_widgets", "edit_widgets", "manage_tabs"],
    "edit_sources": ["edit_indicators"],
}
PERM_KEYS = [p[0] for p in PERMISSIONS]
ALL_PERMS = frozenset(PERM_KEYS) | frozenset(BASE_PERMS)


SEE_ALL = "all"


@dataclass
class RoleDef:
    name: str
    color: str = DEFAULT_COLORS[0]
    perms: list[str] = field(default_factory=list)
    # Кто ВЫШЕ-НИЖЕ видит эту роль: «all» — все, кто ниже; список — только перечисленные роли; пусто — никто.
    # Роли выше всегда видят нижние, поэтому настройка касается только тех, кто ниже.
    see: object = field(default_factory=list)

    def to_json(self) -> dict:
        return {"name": self.name, "color": self.color, "perms": sorted(self.perms), "see": dump_see(self.see)}


@dataclass
class Account:
    name: str
    password: str
    role: str


def default_roles() -> list[RoleDef]:
    return [
        RoleDef(ADMIN_NAME, "#7aa6ff", [p for p in PERM_KEYS if p not in ("manage_accounts", "manage_roles")]),
        RoleDef(USER_NAME, "#9aa4bd", []),
    ]


# ---------- «кто видит роль» ----------
def clean_see(raw):
    if raw == SEE_ALL:
        return SEE_ALL
    if isinstance(raw, (list, tuple, set)):
        out: list[str] = []
        for x in raw:
            if isinstance(x, str) and x.strip() and not any(same_name(x, y) for y in out):
                out.append(x.strip())
        return out
    return []


def dump_see(see):
    return SEE_ALL if see == SEE_ALL else sorted(see or [])


# ---------- проверка значений ----------
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_color(v, fallback: str = DEFAULT_COLORS[0]) -> str:
    return v.lower() if isinstance(v, str) and _COLOR.match(v) else fallback


def clean_perms(perms, migrate: bool = False) -> list[str]:
    """Оставляет только известные права. migrate=True — при чтении ролей из таблицы: старые права (0.3) разворачиваются в новые."""
    if not isinstance(perms, (list, tuple, set)):
        return []
    have = set(perms)
    if migrate:
        for old, new in {**LEGACY_PERMS, **LEGACY_ALSO}.items():
            if old in have:
                have |= set(new)
    return [p for p in PERM_KEYS if p in have]


def check_name(name, what: str = "Название") -> str:
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    if not n:
        raise ValueError(f"{what} не может быть пустым")
    if len(n) > MAX_NAME_LEN:
        raise ValueError(f"{what} длиннее {MAX_NAME_LEN} символов")
    if ":" in n:
        raise ValueError(f"В поле «{what}» нельзя использовать двоеточие")
    return n


def same_name(a: str, b: str) -> bool:
    return a.strip().casefold().replace("ё", "е") == b.strip().casefold().replace("ё", "е")


# ---------- роли ----------
def parse_roles(text: str) -> list[RoleDef]:
    """Пустая или испорченная ячейка → роли по умолчанию. «Пользователь» всегда в конце."""
    roles: list[RoleDef] = []
    try:
        raw = json.loads(text) if text and text.strip() else None
    except ValueError:
        raw = None
    if isinstance(raw, dict):
        migrate = not isinstance(raw.get("v"), int) or raw["v"] < ROLES_FORMAT
        seen: set[str] = set()
        for item in raw.get("roles") or []:
            if not isinstance(item, dict):
                continue
            try:
                name = check_name(item.get("name"))
            except ValueError:
                continue
            key = name.casefold()
            if key in seen or same_name(name, GOD_NAME):
                continue
            seen.add(key)
            roles.append(RoleDef(name, clean_color(item.get("color")), clean_perms(item.get("perms"), migrate=migrate),
                                 clean_see(item.get("see"))))
    return normalize_roles(roles) if roles else default_roles()


def parse_god_see(text: str):
    """Кто видит роль «БОГ». Хранится рядом с ролями: {"god": {"see": ...}}."""
    try:
        raw = json.loads(text) if text and text.strip() else None
    except ValueError:
        return []
    g = raw.get("god") if isinstance(raw, dict) else None
    return clean_see(g.get("see")) if isinstance(g, dict) else []


def normalize_roles(roles: list[RoleDef]) -> list[RoleDef]:
    user = next((r for r in roles if same_name(r.name, USER_NAME)), None)
    rest = [r for r in roles if r is not user]
    if user is None:
        user = RoleDef(USER_NAME, "#9aa4bd", [])
    user.name = USER_NAME
    return rest + [user]


def dump_roles(roles: list[RoleDef], god_see=None) -> str:
    return json.dumps({"v": ROLES_FORMAT, "god": {"see": dump_see(god_see)},
                       "roles": [r.to_json() for r in normalize_roles(roles)]}, ensure_ascii=False, separators=(",", ":"))


# ---------- учётки ----------
def parse_accounts(text: str) -> tuple[list[Account], list[str]]:
    """Возвращает (учётки, предупреждения).

    «Имя: пароль: роль» — обычная строка. Строка без двоеточий — старый формат (просто пароль админа):
    читается как учётка «Админ». Пароль может содержать двоеточия: имя — до первого, роль — после последнего.
    """
    accounts: list[Account] = []
    warns: list[str] = []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        n = s.count(":")
        if n == 0:
            accounts.append(Account(ADMIN_NAME, s, ADMIN_NAME))
        elif n >= 2:
            name, rest = s.split(":", 1)
            password, role = rest.rsplit(":", 1)
            name, password, role = name.strip(), password.strip(), role.strip()
            if name and password and role:
                accounts.append(Account(name, password, role))
                continue
            warns.append(f"Строка «{name or '…'}» неполная и пропущена")
        else:
            warns.append(f"Строка «{s.split(':', 1)[0]}» не в формате «Имя: пароль: роль» и пропущена")
    return accounts, warns


def dump_accounts(accounts: list[Account]) -> str:
    return "\n".join(f"{a.name}: {a.password}: {a.role}" for a in accounts)


# ---------- справочник ----------
@dataclass
class Identity:
    """Кто вошёл в программу."""
    name: str
    role: str
    is_god: bool = False


class Directory:
    def __init__(self, roles: list[RoleDef], accounts: list[Account], roles_supported: bool, warnings=None, god_see=None):
        self.god_see = clean_see(god_see)
        self.roles = normalize_roles(roles)
        self.accounts = accounts
        self.roles_supported = roles_supported
        self.warnings = list(warnings or [])

    # --- роли ---
    def find_role(self, name: str) -> RoleDef | None:
        return next((r for r in self.roles if same_name(r.name, name)), None)

    def rank(self, role_name: str) -> int:
        if same_name(role_name, GOD_NAME):
            return GOD_RANK
        for i, r in enumerate(self.roles):
            if same_name(r.name, role_name):
                return len(self.roles) - i
        return 1                                    # неизвестная роль приравнивается к «Пользователь»

    def perms(self, ident: Identity) -> set[str]:
        if ident.is_god:
            return set(ALL_PERMS)
        r = self.find_role(ident.role)
        return set(BASE_PERMS) | (set(r.perms) if r else set())

    def color(self, role_name: str) -> str:
        if same_name(role_name, GOD_NAME):
            return "#f5c451"
        r = self.find_role(role_name)
        return r.color if r else "#9aa4bd"

    def see_of(self, role_name: str):
        if same_name(role_name, GOD_NAME):
            return self.god_see
        r = self.find_role(role_name)
        return r.see if r else []

    def audience(self, role_name: str) -> list[str]:
        """Роли, которым вообще можно показать эту роль: только те, что ниже неё."""
        rk = self.rank(role_name)
        return [r.name for r in self.roles if self.rank(r.name) < rk]

    def can_see(self, ident: Identity, role_name: str) -> bool:
        """Видит ли вошедший эту роль (и её учётки). Нижние роли не видят верхние, пока верхняя им это не разрешила."""
        if ident.is_god:
            return True
        mine, target = self.canonical_role(ident.role), (GOD_NAME if same_name(role_name, GOD_NAME) else self.canonical_role(role_name))
        if same_name(mine, target) or self.rank(target) < self.rank(mine):
            return True
        see = self.see_of(target)
        return see == SEE_ALL or any(same_name(mine, x) for x in see)

    def canonical_role(self, role_name: str) -> str:
        r = self.find_role(role_name)
        return r.name if r else USER_NAME

    # --- учётки ---
    def find_account(self, name: str) -> Account | None:
        return next((a for a in self.accounts if same_name(a.name, name)), None)

    def account_by_password(self, password: str, same) -> Account | None:
        for a in self.accounts:
            if a.password and same(password, a.password):
                return a
        return None
