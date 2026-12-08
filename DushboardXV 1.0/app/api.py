"""Единственная точка связи интерфейса с Python.

ВАЖНО для защиты: интерфейс (HTML/JS) только рисует и просит. Все решения принимаются здесь:
кто вошёл, какие у него права, что можно читать и сохранять. Любой метод, который меняет
данные, сам проверяет права. Имена, начинающиеся с «_», наружу (в JS) не выдаются.
"""
from __future__ import annotations

import datetime as dt
import functools
import logging
import threading
import time
from dataclasses import replace  # noqa: F401  (пригодится при расширении)

from .access import roles as R
from .access.service import (AccessResult, AccessState, authenticate, check_access, directory_of,
                             reload_info, write_accounts, write_roles, _same)
from .cast import cast_manager
from . import tv
from .config.diff import required_perms
from .config.models import validate_config
from .config.store import ConfigStore
from .constants import (LOCK_SECONDS, MAX_PASSWORD_FAILS, MIN_ADMIN_PASSWORD_LEN, VERSION, WINDOW_LOGIN,
                        WINDOW_MAIN, WINDOW_MAIN_MIN)
from .data import engine
from .data.providers import DemoProvider, ProviderNotReady, get_provider
from .data.rules import describe, period_options, resolve_period
from .data.sheets import parse_sheet_url
from .errors import AppError, KeyMissingError
import base64
import os
from pathlib import Path

from .paths import backgrounds_dir, data_dir
from .version import compare_versions

log = logging.getLogger(__name__)

IMG_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}
MAX_IMG_BYTES = 10 * 1024 * 1024

_ERR_TITLES = {"E-NOIND": "Не выбран показатель", "E-NOSHEET": "Лист не найден", "E-SCOPE": "Не входит в выбранный раздел",
               "E-DENIED": "Нет доступа к таблице", "E-NOTFOUND": "Таблица не найдена", "E-KEY": "Нет ключа сервисной учётки",
               "E-NET": "Нет связи с Google", "E-IND": "Показатель настроен неверно"}


def api_method(fn):
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except PermissionError as e:
            return {"ok": False, "error": str(e) or "Недостаточно прав"}
        except AppError as e:
            return {"ok": False, "error": str(e), "code": e.code}
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception:  # noqa: BLE001
            log.exception("Ошибка в методе %s", fn.__name__)
            return {"ok": False, "error": "Внутренняя ошибка программы. Подробности записаны в журнал."}
    return wrapper


class Api:
    def __init__(self, backend_factory, home=None, version: str = VERSION, sheets_factory=None, today=None,
                 email_factory=None):
        self._backend_factory = backend_factory
        self._sheets_factory = sheets_factory
        self._sheets = None
        self._today = today or dt.date.today
        self._email_factory = email_factory
        self._version = version
        self._store = ConfigStore(home or data_dir())
        self._lock = threading.RLock()
        self._backend = None
        self._info = None
        self._boot_ok = False
        self._version_ok = None
        self._version_newer = False
        self._me: R.Identity | None = None
        self._dir: R.Directory | None = None
        self._fails = 0
        self._locked_until = 0.0
        self._window = None

    # ---------- служебное (в JS не выдаётся) ----------
    def _attach_window(self, window) -> None:
        self._window = window

    def _need_login(self) -> None:
        if self._me is None or self._dir is None:
            raise PermissionError("Не выполнен вход")

    def _perms(self) -> set[str]:
        self._need_login()
        return self._dir.perms(self._me)

    def _need(self, perm: str) -> None:
        if perm not in self._perms():
            raise PermissionError("Недостаточно прав")

    def _my_rank(self) -> int:
        return R.GOD_RANK if self._me.is_god else self._dir.rank(self._me.role)

    def _refresh(self) -> None:
        """Перечитывает таблицу доступа и заново проверяет, кто мы и что нам можно."""
        self._info = reload_info(self._backend)
        self._dir = directory_of(self._info)
        me = self._me
        if me is not None and not me.is_god and me.name != R.USER_NAME:
            acc = self._dir.find_account(me.name)
            if acc is None:
                self._me = None
                raise PermissionError("Ваша учётка удалена. Войдите заново.")
            me.role = self._dir.canonical_role(acc.role)

    def _identity_info(self) -> dict:
        d, me = self._dir, self._me
        return {"role": me.role, "role_title": me.role, "role_color": d.color(me.role), "account": me.name,
                "is_god": me.is_god, "perms": sorted(d.perms(me))}

    # ---------- запуск и вход ----------
    @api_method
    def boot(self):
        """Проверка разрешения на запуск. Вызывается при старте и по кнопке «Повторить»."""
        with self._lock:
            self._me, self._dir, self._boot_ok, self._info, self._version_ok = None, None, False, None, None
            self._version_newer = False
            try:
                self._backend = self._backend_factory()
                res = check_access(self._backend, self._version)
            except KeyMissingError as e:
                log.error("Не найден ключ сервисной учётки: %s", e)
                res = AccessResult(AccessState.BLOCKED, e.code, detail=str(e))
            except Exception as e:  # noqa: BLE001
                log.exception("Не удалось подготовить доступ к таблице")
                res = AccessResult(AccessState.BLOCKED, "E-INIT", detail=type(e).__name__)
            self._info = res.info
            self._dir = directory_of(res.info) if res.info else None
            self._boot_ok = res.state == AccessState.OK
            if res.table_version:
                try:
                    cmp = compare_versions(self._version, res.table_version)
                    self._version_ok = cmp >= 0
                    self._version_newer = cmp > 0      # новее, чем указано в таблице
                except ValueError:
                    self._version_ok = None
            if res.state != AccessState.OK:
                log.warning("Запуск не разрешён: %s %s %s", res.state.value, res.code, res.detail)
            return {"ok": True, "state": res.state.value, "code": res.code, "detail": res.detail or "",
                    "app_version": self._version, "table_version": res.table_version,
                    "version_ok": self._version_ok, "version_newer": self._version_newer}

    @api_method
    def login_user(self):
        with self._lock:
            if not self._boot_ok:
                raise PermissionError("Запуск не разрешён")
            self._me = R.Identity(R.USER_NAME, R.USER_NAME)
            return {"ok": True, "role": self._me.role}

    @api_method
    def login_password(self, password):
        with self._lock:
            if not self._boot_ok or self._info is None:
                raise PermissionError("Запуск не разрешён")
            wait = self._locked_until - time.time()
            if wait > 0:
                return {"ok": False, "error": "Слишком много попыток", "locked": int(wait) + 1}
            ident = authenticate(self._info, password if isinstance(password, str) else "")
            if ident is None:
                self._fails += 1
                if self._fails >= MAX_PASSWORD_FAILS:
                    self._fails = 0
                    self._locked_until = time.time() + LOCK_SECONDS
                    return {"ok": False, "error": "Слишком много попыток", "locked": LOCK_SECONDS}
                return {"ok": False, "error": "Неверный пароль"}
            self._fails = 0
            self._dir = directory_of(self._info)
            self._me = ident
            return {"ok": True, "role": ident.role}

    @api_method
    def logout(self):
        with self._lock:
            self._me = None
            return {"ok": True}

    # ---------- дашборд ----------
    @api_method
    def get_dashboard(self):
        self._need("view")
        return {"ok": True, **self._identity_info(), "config": self._store.load_shared(),
                "personal": self._store.load_personal(), "app_version": self._version,
                "version_ok": self._version_ok, "version_newer": self._version_newer}

    def _client(self):
        """Читалка таблиц; создаётся при первой надобности (ключа может ещё не быть)."""
        if self._sheets is None:
            if self._sheets_factory is None:
                raise KeyMissingError("Чтение таблиц не подключено")
            self._sheets = self._sheets_factory()
        return self._sheets

    @api_method
    def get_widget_data(self, widget_id, period=None):
        self._need("view")
        cfg = self._store.load_shared()
        widget = next((w for t in cfg["tabs"] for w in t["widgets"] if w["id"] == widget_id), None)
        if widget is None:
            raise ValueError("Виджет не найден")
        source = next((s for s in cfg["sources"] if s["id"] == widget["source"]), None)
        if source is None:
            raise ValueError("Источник не найден")
        tab = next(t for t in cfg["tabs"] if widget in t["widgets"])
        sec = next((x for x in cfg["sections"] if x["id"] == tab["section"]), None)
        scope = (sec.get("include") if sec and sec.get("kind") == "total" else [tab["section"]]) or []
        if source["type"] in ("sheets", "manual"):
            try:
                return {"ok": True, "data": engine.fetch_widget(cfg, widget, scope, self._client if source["type"] == "sheets" else None,
                                                                self._today(), resolve_period(period, self._today()))}
            except AppError as e:
                return {"ok": False, "error": str(e), "code": e.code, "title": _ERR_TITLES.get(e.code, "Не удалось получить данные")}
        try:
            data = get_provider(source).fetch(widget, scope)
        except ProviderNotReady as e:
            return {"ok": False, "error": str(e), "not_ready": True}
        return {"ok": True, "data": data}

    @api_method
    def list_metrics(self, widget_type, source_id=None):
        """Что можно показать в виджете. Для тестовых данных — готовые метрики, для таблицы — настроенные показатели."""
        self._need("view")
        cfg = self._store.load_shared()
        src = next((s for s in cfg["sources"] if s["id"] == source_id), None) if source_id else None
        if src is not None and src["type"] in ("sheets", "manual"):
            kinds = engine.IND_FOR_WIDGET.get(str(widget_type), [])
            return {"ok": True, "kind": "indicator",
                    "metrics": {i["id"]: i["name"] for i in cfg["indicators"]
                                if i["type"] in kinds and (i["source"] == src["id"] or i["type"] == "calc")}}
        return {"ok": True, "kind": "metric", "metrics": DemoProvider().metrics(str(widget_type))}

    # ---------- подключение таблиц: проверка, просмотр листа ----------
    def _need_data_edit(self) -> None:
        if not ({"edit_sources", "edit_indicators"} & self._perms()):
            raise PermissionError("Недостаточно прав")

    @staticmethod
    def _draft_source(raw) -> dict:
        cfg = validate_config({"sources": [raw]}) if isinstance(raw, dict) else None
        if not cfg or cfg["sources"][0]["type"] != "sheets":
            raise ValueError("Это не Google-таблица")
        return cfg["sources"][0]

    @api_method
    def period_info(self, period=None):
        """Выбранный период дашборда: название, границы и список вариантов для меню."""
        self._need("view")
        today = self._today()
        per = resolve_period(period, today)
        return {"ok": True, "kind": per.kind, "label": per.label, "start": per.start.isoformat(), "end": per.end.isoformat(),
                "ref": per.ref.isoformat(), "options": period_options(today)}

    @api_method
    def service_email(self):
        self._need_data_edit()
        try:
            email = self._email_factory() if self._email_factory else ""
        except Exception:  # noqa: BLE001
            email = ""
        return {"ok": True, "email": email}

    @api_method
    def test_source(self, source, period=None):
        """Кнопка «Проверить» у таблицы: доступна ли, какие в ней листы, какой лист выберет правило сегодня."""
        self._need("edit_sources")
        src = self._draft_source(source)
        sid, _ = parse_sheet_url(src["url"])
        client = self._client()
        client.clear_cache()
        title, sheets = client.list_sheets(sid)
        today = self._today()
        res = {"ok": True, "title": title, "today": today.isoformat(), "sheets": describe(sheets, today, src["rule"].get("year")),
               "chosen": [], "rule_error": ""}
        try:
            from .data.rules import clean_rule, pick_sheets
            per = resolve_period(period, today)
            follow = clean_rule(src["rule"])["follow"]
            res["chosen"] = pick_sheets(src["rule"], sheets, per.ref if follow else today, (per.start, per.end) if follow else None)
            res["period"] = per.label
        except AppError as e:
            res["rule_error"] = str(e)
        return res

    @api_method
    def test_indicator(self, indicator, source, period=None, others=None):
        """Кнопка «Проверить» у показателя: что именно прочитается сейчас и в каком виде.
        others — все показатели из окна настройки (даже несохранённые): формулы могут ссылаться на них."""
        self._need_data_edit()
        saved = self._store.load_shared()
        draft = dict(indicator or {})
        if isinstance(source, dict) and source:
            src = dict(self._draft_source(source), id="s")
            sources = [s for s in saved["sources"] if s["id"] != source.get("id")] + [dict(src, id=source.get("id") or "s")]
            draft["source"] = source.get("id") or "s"
        elif draft.get("type") == "calc":          # формуле своя таблица не нужна
            sources = list(saved["sources"])
            draft["source"] = ""
        else:
            raise ValueError("Не выбрана таблица")
        draft["id"] = draft.get("id") or "draft_ind"
        inds = [i for i in (others if isinstance(others, list) else saved["indicators"]) if isinstance(i, dict) and i.get("id") != draft.get("id")]
        cfg = validate_config({"sources": sources, "indicators": inds + [draft]})
        ind = next(i for i in cfg["indicators"] if i["id"] == draft["id"])
        s_ = next((x for x in cfg["sources"] if x["id"] == ind["source"]), None)
        out = engine.run_indicator(ind, s_, self._client(), self._today(), resolve_period(period, self._today()), cfg)
        return {"ok": True, **out}

    @api_method
    def peek_sheet(self, source, sheet=None, row0=0, nrows=120, period=None):
        """Лист как на экране. Читается ВЕСЬ лист (число колонок не ограничено); строки отдаются порциями: row0, nrows.
        Нужен, чтобы увидеть адреса нужных ячеек и выделить их мышью."""
        self._need_data_edit()
        src = self._draft_source(source)
        sid, _ = parse_sheet_url(src["url"])
        client = self._client()
        _, sheets = client.list_sheets(sid)
        today = self._today()
        names = [s.title for s in sheets]
        if sheet and sheet in names:
            use = sheet
        else:
            from .data.rules import clean_rule, pick_sheets
            try:
                per = resolve_period(period, today)
                fol = clean_rule(src["rule"])["follow"]
                use = pick_sheets(src["rule"], sheets, per.ref if fol else today, (per.start, per.end) if fol else None)[-1]
            except AppError:
                use = names[0]
        rows = client.read_sheet(sid, use)
        r0 = max(0, int(row0))
        n = max(1, min(int(nrows), 500))
        cols_total = max((len(r) for r in rows), default=0)
        return {"ok": True, "sheet": use, "sheets": names, "row0": r0, "grid": [list(r) for r in rows[r0:r0 + n]],
                "rows_total": len(rows), "cols_total": cols_total}

    # ---------- настройки ----------
    @api_method
    def save_shared_config(self, config):
        """Каждое различие требует своей галочки (см. app/config/diff.py): вкладки, виджеты, участки, источники, показатели…"""
        self._need_login()
        mine = self._perms()
        new = validate_config(config)
        old = self._store.load_shared()
        if required_perms(old, new) - mine:
            raise PermissionError("Недостаточно прав для этого изменения")
        return {"ok": True, "config": self._store.save_shared(new)}

    @api_method
    def save_personal(self, prefs):
        self._need("personal")
        return {"ok": True, "personal": self._store.save_personal(prefs)}

    # ---------- учётки и роли (как в Дискорде) ----------
    # Правило одно: изменять можно только то, что НИЖЕ твоей роли. БОГ выше всех.

    def _access_view(self) -> dict:
        d, me, mine, rank = self._dir, self._me, self._perms(), self._my_rank()
        can_acc, can_roles = "manage_accounts" in mine, "manage_roles" in mine
        counts: dict[str, int] = {}
        for a in d.accounts:
            counts[d.canonical_role(a.role)] = counts.get(d.canonical_role(a.role), 0) + 1
        mine_role = d.canonical_role(me.role)

        def see_info(name: str, low: bool, own: bool) -> dict:
            """Кто видит роль. Настраивать можно у нижних ролей и у своей собственной (но не у вышестоящих)."""
            ok = can_roles and d.roles_supported and (low or own or (me.is_god and R.same_name(name, R.GOD_NAME)))
            return {"see_editable": bool(ok), "see": R.dump_see(d.see_of(name)) if ok else None,
                    "audience": d.audience(name) if ok else []}

        roles = []
        if d.can_see(me, R.GOD_NAME):
            roles.append({"name": R.GOD_NAME, "color": d.color(R.GOD_NAME), "perms": sorted(R.ALL_PERMS & mine), "rank": R.GOD_RANK,
                          "god": True, "editable": False, "movable": False, "accounts": 0,
                          **see_info(R.GOD_NAME, False, me.is_god)})
        for r in d.roles:
            if not d.can_see(me, r.name):
                continue
            rk = d.rank(r.name)
            low = rk < rank
            roles.append({"name": r.name, "color": r.color, "perms": sorted((set(R.BASE_PERMS) | set(r.perms)) & mine),     # чужих прав, которых нет у вас, не видно
                          "rank": rk, "god": False, "editable": can_roles and low and d.roles_supported,
                          "movable": can_roles and low and d.roles_supported and r.name != R.USER_NAME,
                          "builtin": r.name == R.USER_NAME, "accounts": counts.get(r.name, 0),
                          **see_info(r.name, low, R.same_name(r.name, mine_role) and not me.is_god)})
        accounts = []
        for a in d.accounts:
            role = d.canonical_role(a.role)
            if not d.can_see(me, role):
                continue                                    # учётки скрытых ролей для этого человека не существуют
            edit = can_acc and d.rank(role) < rank and not (not me.is_god and R.same_name(a.name, me.name))
            accounts.append({"name": a.name, "role": role, "role_known": d.find_role(a.role) is not None,
                             "color": d.color(role), "editable": edit, "password": a.password if edit else None})
        return {"ok": True, "can_accounts": can_acc, "can_roles": can_roles, "roles_supported": d.roles_supported,
                "warnings": d.warnings, "my_rank": rank, "my_perms": sorted(mine),
                "catalog": [{"key": k, "label": lbl, "hint": h, "group": g} for k, lbl, h, g in R.PERMISSIONS
                            if k in mine],                  # права, которых нет у вас, вы не видите вовсе
                "roles": roles, "accounts": accounts, "min_password": MIN_ADMIN_PASSWORD_LEN, **self._identity_info()}

    @api_method
    def get_access_admin(self):
        mine = self._perms()
        if not ({"manage_accounts", "manage_roles"} & mine):
            raise PermissionError("Недостаточно прав")
        with self._lock:
            self._refresh()
            return self._access_view()

    def _check_password(self, pw: str, ignore: str | None = None) -> str:
        pw = str(pw or "").strip()
        if len(pw) < MIN_ADMIN_PASSWORD_LEN:
            raise ValueError(f"Пароль слишком короткий (минимум {MIN_ADMIN_PASSWORD_LEN} символа)")
        if "\n" in pw or "\r" in pw:
            raise ValueError("В пароле нельзя использовать перенос строки")
        if self._info.god_password and _same(pw, self._info.god_password):
            raise ValueError("Такой пароль уже занят")
        for a in self._dir.accounts:
            if ignore and R.same_name(a.name, ignore):
                continue
            if _same(pw, a.password):
                raise ValueError("Такой пароль уже занят другой учёткой: вход идёт только по паролю")
        return pw

    @api_method
    def save_account(self, old_name, name, password, role):
        """Создаёт учётку (old_name пустой) или меняет существующую. Пустой пароль при правке = не менять."""
        self._need("manage_accounts")
        with self._lock:
            self._refresh()
            self._need("manage_accounts")
            d, rank = self._dir, self._my_rank()
            name = R.check_name(name, "Имя")
            if R.same_name(name, R.GOD_NAME) or R.same_name(name, R.USER_NAME):
                raise ValueError("Это имя занято")
            target_role = d.find_role(str(role or ""))
            if target_role is None:
                raise ValueError("Выберите роль из списка")
            if d.rank(target_role.name) >= rank:
                raise PermissionError("Нельзя назначить роль не ниже своей")
            accounts = [R.Account(a.name, a.password, a.role) for a in d.accounts]
            if old_name:
                cur = next((a for a in accounts if R.same_name(a.name, str(old_name))), None)
                if cur is None:
                    raise ValueError("Учётка не найдена")
                if d.rank(cur.role) >= rank or (not self._me.is_god and R.same_name(cur.name, self._me.name)):
                    raise PermissionError("Эту учётку менять нельзя")
                if any(a is not cur and R.same_name(a.name, name) for a in accounts):
                    raise ValueError("Учётка с таким именем уже есть")
                pw = self._check_password(password, ignore=cur.name) if str(password or "").strip() else cur.password
                cur.name, cur.password, cur.role = name, pw, target_role.name
            else:
                if any(R.same_name(a.name, name) for a in accounts):
                    raise ValueError("Учётка с таким именем уже есть")
                accounts.append(R.Account(name, self._check_password(password), target_role.name))
            self._info = write_accounts(self._backend, self._info, accounts)
            self._dir = directory_of(self._info)
            log.info("%s: учётка «%s» сохранена (роль %s)", self._me.name, name, target_role.name)
            return self._access_view()

    @api_method
    def delete_account(self, name):
        self._need("manage_accounts")
        with self._lock:
            self._refresh()
            self._need("manage_accounts")
            d, rank = self._dir, self._my_rank()
            cur = d.find_account(str(name or ""))
            if cur is None:
                raise ValueError("Учётка не найдена")
            if d.rank(cur.role) >= rank or (not self._me.is_god and R.same_name(cur.name, self._me.name)):
                raise PermissionError("Эту учётку удалять нельзя")
            rest = [a for a in d.accounts if a is not cur]
            self._info = write_accounts(self._backend, self._info, rest)
            self._dir = directory_of(self._info)
            log.info("%s: учётка «%s» удалена", self._me.name, cur.name)
            return self._access_view()

    def _merge_perms(self, old: set, sent: set) -> set:
        """Как в Дискорде: менять можно только те галочки, которые есть у тебя самого. Остальные не видны и остаются как были."""
        if self._me.is_god:
            return sent
        mine = self._perms()
        return (sent & mine) | (old - mine)

    @api_method
    def save_role(self, old_name, name, color, perms, see=None):
        self._need("manage_roles")
        with self._lock:
            self._refresh()
            self._need("manage_roles")
            d, rank = self._dir, self._my_rank()
            if not d.roles_supported:
                raise ValueError("В таблице доступа нет колонки «Роли». Добавьте заголовок «Роли» справа от «Пароли Админов».")
            roles = [R.RoleDef(r.name, r.color, list(r.perms), r.see if r.see == R.SEE_ALL else list(r.see)) for r in d.roles]
            god_see = d.god_see if d.god_see == R.SEE_ALL else list(d.god_see)
            new_perms = set(R.clean_perms(perms))
            if old_name:
                cur = next((r for r in roles if R.same_name(r.name, str(old_name))), None)
                if cur is None:
                    raise ValueError("Роль не найдена")
                if d.rank(cur.name) >= rank:
                    raise PermissionError("Эту роль менять нельзя")
                new_perms = self._merge_perms(set(cur.perms), new_perms)
                new_name = cur.name if cur.name == R.USER_NAME else R.check_name(name, "Название роли")
                if R.same_name(new_name, R.GOD_NAME) or any(r is not cur and R.same_name(r.name, new_name) for r in roles):
                    raise ValueError("Роль с таким названием уже есть")
                renamed = new_name != cur.name
                old_role_name = cur.name
                cur.name, cur.color, cur.perms = new_name, R.clean_color(color, cur.color), sorted(new_perms)
                if see is not None:
                    cur.see = self._clean_audience(d, old_role_name, see)
            else:
                new_name = R.check_name(name, "Название роли")
                if R.same_name(new_name, R.GOD_NAME) or any(R.same_name(r.name, new_name) for r in roles):
                    raise ValueError("Роль с таким названием уже есть")
                new_perms = self._merge_perms(set(), new_perms)
                palette = R.DEFAULT_COLORS
                roles.insert(len(roles) - 1, R.RoleDef(new_name, R.clean_color(color, palette[len(roles) % len(palette)]),
                                                       sorted(new_perms), []))
                renamed = False
            if renamed:                                   # переименовали роль — обновляем списки «кто видит»
                for r in roles:
                    if r.see != R.SEE_ALL:
                        r.see = [new_name if R.same_name(x, old_role_name) else x for x in r.see]
                if god_see != R.SEE_ALL:
                    god_see = [new_name if R.same_name(x, old_role_name) else x for x in god_see]
            info = write_roles(self._backend, self._info, roles, god_see)
            if renamed:
                accounts = [R.Account(a.name, a.password, new_name if R.same_name(a.role, old_role_name) else a.role)
                            for a in d.accounts]
                info = write_accounts(self._backend, info, accounts)
            self._info = info
            self._dir = directory_of(info)
            log.info("%s: роль «%s» сохранена", self._me.name, new_name)
            return self._access_view()

    @staticmethod
    def _clean_audience(d, role_name: str, see):
        """Показать роль можно только тем, кто ниже неё. Лишнее (себя и вышестоящих) молча отбрасываем."""
        see = R.clean_see(see)
        if see == R.SEE_ALL:
            return see
        ok = d.audience(role_name)
        return [x for x in ok if any(R.same_name(x, y) for y in see)]

    @api_method
    def set_role_see(self, name, see):
        """«Кто видит эту роль». Можно менять у нижних ролей и у своей собственной; у вышестоящих — нельзя.
        Роль «БОГ» настраивает только БОГ."""
        self._need("manage_roles")
        with self._lock:
            self._refresh()
            self._need("manage_roles")
            d, me, rank = self._dir, self._me, self._my_rank()
            if not d.roles_supported:
                raise ValueError("В таблице доступа нет колонки «Роли». Добавьте заголовок «Роли» справа от «Пароли Админов».")
            name = str(name or "")
            roles = [R.RoleDef(r.name, r.color, list(r.perms), r.see if r.see == R.SEE_ALL else list(r.see)) for r in d.roles]
            gs = d.god_see if d.god_see == R.SEE_ALL else list(d.god_see)
            if R.same_name(name, R.GOD_NAME):
                if not me.is_god:
                    raise PermissionError("Видимость этой роли настраивает только БОГ")
                gs = self._clean_audience(d, R.GOD_NAME, see)
            else:
                cur = next((r for r in roles if R.same_name(r.name, name)), None)
                if cur is None or not d.can_see(me, cur.name):
                    raise ValueError("Роль не найдена")
                own = R.same_name(cur.name, d.canonical_role(me.role)) and not me.is_god
                if not (d.rank(cur.name) < rank or own):
                    raise PermissionError("Видимость вышестоящей роли менять нельзя")
                cur.see = self._clean_audience(d, cur.name, see)
            self._info = write_roles(self._backend, self._info, roles, gs)
            self._dir = directory_of(self._info)
            return self._access_view()

    @api_method
    def delete_role(self, name):
        self._need("manage_roles")
        with self._lock:
            self._refresh()
            self._need("manage_roles")
            d, rank = self._dir, self._my_rank()
            cur = d.find_role(str(name or ""))
            if cur is None:
                raise ValueError("Роль не найдена")
            if cur.name == R.USER_NAME:
                raise ValueError("Роль «Пользователь» удалить нельзя")
            if d.rank(cur.name) >= rank:
                raise PermissionError("Эту роль удалять нельзя")
            used = [a.name for a in d.accounts if R.same_name(d.canonical_role(a.role), cur.name)]
            if used:
                raise ValueError(f"Роль назначена учёткам ({len(used)}). Сначала переназначьте их.")
            rest = [R.RoleDef(r.name, r.color, list(r.perms), r.see if r.see == R.SEE_ALL else [x for x in r.see if not R.same_name(x, cur.name)])
                    for r in d.roles if r is not cur]
            gs = d.god_see if d.god_see == R.SEE_ALL else [x for x in d.god_see if not R.same_name(x, cur.name)]
            self._info = write_roles(self._backend, self._info, rest, gs)
            self._dir = directory_of(self._info)
            return self._access_view()

    @api_method
    def move_role(self, name, delta):
        """Сдвигает роль на одну позицию (delta = -1 выше, +1 ниже). Выше своей роли поднять нельзя."""
        self._need("manage_roles")
        with self._lock:
            self._refresh()
            self._need("manage_roles")
            d, rank = self._dir, self._my_rank()
            roles = list(d.roles)
            i = next((k for k, r in enumerate(roles) if R.same_name(r.name, str(name or ""))), None)
            if i is None:
                raise ValueError("Роль не найдена")
            j = i + (-1 if int(delta) < 0 else 1)
            if roles[i].name == R.USER_NAME or j < 0 or j >= len(roles) - 1:
                raise ValueError("Здесь двигать некуда")
            if d.rank(roles[i].name) >= rank or d.rank(roles[j].name) >= rank:
                raise PermissionError("Нельзя двигать роли не ниже своей")
            roles[i], roles[j] = roles[j], roles[i]
            self._info = write_roles(self._backend, self._info, roles)
            self._dir = directory_of(self._info)
            return self._access_view()

    @api_method
    def request_update(self):
        self._need_login()
        return {"ok": False, "error": "Автообновление пока не подключено. Обратитесь к разработчику приложения."}

    # ---------- фон программы (картинки) ----------
    @staticmethod
    def _bg_folder(folder) -> Path:
        f = str(folder or "").strip()
        return Path(f).expanduser() if f else backgrounds_dir()

    @api_method
    def list_backgrounds(self, folder=""):
        """Картинки из папки (по умолчанию — «backgrounds» рядом с программой) для выпадающего списка."""
        self._need("view")
        p = self._bg_folder(folder)
        if not p.is_dir():
            return {"ok": False, "error": f"Папка не найдена: {p}", "default": str(backgrounds_dir())}
        files = sorted((f.name for f in p.iterdir() if f.is_file() and f.suffix.lower() in IMG_TYPES), key=str.casefold)
        return {"ok": True, "folder": str(p), "default": str(backgrounds_dir()), "files": files[:500]}

    @api_method
    def get_background(self, folder, file):
        """Картинка целиком в виде data-URL (окно программы не читает файлы с диска напрямую)."""
        self._need("view")
        name = str(file or "")
        if not name or name != Path(name).name or Path(name).suffix.lower() not in IMG_TYPES:
            raise ValueError("Это не картинка")
        p = self._bg_folder(folder) / name
        if not p.is_file():
            raise ValueError("Файл не найден. Возможно, его переименовали или удалили.")
        if p.stat().st_size > MAX_IMG_BYTES:
            raise ValueError("Картинка больше 10 МБ. Возьмите файл поменьше.")
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        return {"ok": True, "url": f"data:{IMG_TYPES[p.suffix.lower()]};base64,{data}"}

    @api_method
    def pick_folder(self):
        """Окно выбора папки Windows (только в окне программы)."""
        self._need("view")
        w = self._window
        if w is None:
            return {"ok": False, "error": "Выбор папки работает в окне программы. Здесь впишите путь вручную."}
        import webview
        res = w.create_file_dialog(webview.FOLDER_DIALOG)
        return {"ok": True, "folder": (res[0] if res else "")}

    @api_method
    def open_backgrounds_folder(self):
        self._need("view")
        p = backgrounds_dir()
        if hasattr(os, "startfile"):
            os.startfile(str(p))          # type: ignore[attr-defined]
            return {"ok": True, "folder": str(p)}
        return {"ok": True, "folder": str(p), "note": "Откройте эту папку в проводнике."}

    @api_method
    def set_fullscreen(self, on):
        """Режим показа: окно на весь экран (и обратно)."""
        self._need("view")
        w = self._window
        want = bool(on)
        if w is not None and want != getattr(self, "_full", False):
            try:
                w.toggle_fullscreen()
            except Exception:  # noqa: BLE001
                log.exception("Не удалось переключить полноэкранный режим")
        self._full = want
        return {"ok": True, "native": w is not None}

    # ---------- трансляция на ТВ ----------
    @api_method
    def cast_status(self):
        """Жив ли поток, куда он ведёт и что для этого нужно на этом ПК."""
        self._need("view")
        st = cast_manager.status()
        st["device"] = tv.active_name()
        return st

    @api_method
    def cast_devices(self):
        """Ищет телевизоры в сети: Chromecast/Android TV и приёмники Miracast."""
        self._need("view")
        return tv.devices()

    @api_method
    def cast_start(self, device_id="", kind="", audio=False):
        """Запускает показ. kind: chromecast (поток на ТВ) | miracast (средствами Windows) | link (ссылка)."""
        self._need("view")
        kind = kind or ("chromecast" if device_id else "link")
        if kind == "miracast":
            if not tv.miracast_supported():
                return {"ok": False,
                        "error": "Miracast требует Wi-Fi адаптера с поддержкой Wi-Fi Direct. "
                                 "На этом компьютере его нет — используйте Chromecast или ссылку."}
            return tv.open_miracast_panel()
        # Транслируется только окно программы: оно должно быть развёрнуто и не перекрыто.
        self._cast_raise_window(True)
        host = tv.host_of(device_id) if (kind == "chromecast" and device_id) else ""
        r = cast_manager.start(with_audio=bool(audio), prefer=host)
        if not r.get("ok"):
            self._cast_raise_window(False)
            return r
        if kind == "chromecast" and device_id:
            play = tv.play_chromecast(device_id, r.get("media") or "")
            if not play.get("ok"):
                cast_manager.stop()                 # не оставляем висеть поток без зрителя
                self._cast_raise_window(False)
                return play
            r["device"] = play.get("device")
        return r

    @api_method
    def cast_stop(self):
        """Останавливает поток и показывает остановку на телевизоре."""
        self._need("view")
        tv.stop_all()
        r = cast_manager.stop()
        self._cast_raise_window(False)
        return r

    def _cast_raise_window(self, on: bool):
        """Пока идёт показ, окно держится поверх остальных — иначе захват покажет чужие окна."""
        w = self._window
        if w is None:
            return
        try:
            if on:
                w.restore()
                w.show()
            w.on_top = bool(on)
        except Exception:  # noqa: BLE001
            log.debug("Не удалось поднять окно программы", exc_info=True)

    # ---------- окно ----------
    @api_method
    def window_mode(self, mode):
        w = self._window
        if w is None:
            return {"ok": True}
        size = WINDOW_MAIN if mode == "main" else WINDOW_LOGIN
        try:
            w.resize(*size)
            try:
                import webview
                scr = webview.screens[0]
                w.move(max(0, (scr.width - size[0]) // 2), max(0, (scr.height - size[1]) // 2 - 20))
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            log.exception("Не удалось изменить размер окна")
        return {"ok": True, "min": list(WINDOW_MAIN_MIN)}

    @api_method
    def close_app(self):
        w = self._window
        if w is not None:
            w.destroy()
        return {"ok": True}
