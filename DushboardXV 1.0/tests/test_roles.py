import json

import pytest

from app.access.memory import MemoryBackend, make_rows
from app.access.roles import (GOD_NAME, Account, default_roles, dump_accounts, dump_roles, parse_accounts,
                              parse_roles)
from app.api import Api

ROLES = json.dumps({"v": 2, "roles": [
    {"name": "Старший", "color": "#f27a85", "perms": ["manage_accounts", "manage_roles", "edit_layout", "edit_sources"]},
    {"name": "Админ", "color": "#7aa6ff", "perms": ["edit_layout", "edit_appearance", "create_sections", "edit_sources"]},
    {"name": "Оператор", "color": "#6fd3b0", "perms": ["edit_layout"]},
    {"name": "Пользователь", "color": "#9aa4bd", "perms": []},
], }, ensure_ascii=False)
ACCOUNTS = "Петя: pp11: Старший\nИван: ii11: Админ\nОля: oo11: Оператор"


def make(tmp_path, with_roles=True):
    b = MemoryBackend(make_rows(admin=ACCOUNTS, roles=ROLES if with_roles else ""))
    api = Api(lambda: b, home=tmp_path, version="0.3")
    api.boot()
    return api, b


def names(view):
    return [a["name"] for a in view["accounts"]]


def test_parse_dump_roundtrip_and_defaults():
    assert [r.name for r in parse_roles("")] == ["Админ", "Пользователь"]
    assert [r.name for r in parse_roles("{мусор")] == ["Админ", "Пользователь"]
    roles = parse_roles(ROLES)
    assert [r.name for r in parse_roles(dump_roles(roles))] == ["Старший", "Админ", "Оператор", "Пользователь"]
    # «БОГ» в списке игнорируется, «Пользователь» всегда последний
    r = parse_roles(json.dumps({"roles": [{"name": "БОГ"}, {"name": "Пользователь"}, {"name": "Х"}]}))
    assert [x.name for x in r] == ["Х", "Пользователь"]
    accs, warns = parse_accounts(dump_accounts([Account("А", "p:q", "Админ")]))
    assert accs[0].password == "p:q" and not warns


def test_god_sees_everything_and_can_do_everything(tmp_path):
    api, b = make(tmp_path)
    api.login_password("god")
    v = api.get_access_admin()
    assert v["ok"] and v["is_god"] and v["roles"][0]["name"] == GOD_NAME and not v["roles"][0]["editable"]
    assert all(r["editable"] for r in v["roles"][1:])
    assert names(v) == ["Петя", "Иван", "Оля"]
    v = api.save_account(None, "Вася", "vv11", "Старший")
    assert "Вася" in names(v)
    assert b.rows[3][7].endswith("Вася: vv11: Старший")
    assert api.delete_account("Вася")["ok"]


def test_hierarchy_cannot_touch_equal_or_higher(tmp_path):
    api, _ = make(tmp_path)
    assert api.login_password("pp11")["role"] == "Старший"
    v = api.get_access_admin()
    by = {a["name"]: a for a in v["accounts"]}
    assert not by["Петя"]["editable"] and by["Петя"]["password"] is None      # себя нельзя
    assert by["Иван"]["editable"] and by["Иван"]["password"] == "ii11"
    # назначить роль «Старший» (равную своей) нельзя, ниже можно
    assert api.save_account(None, "Новый", "nn11", "Старший")["ok"] is False
    assert api.save_account(None, "Новый", "nn11", "Оператор")["ok"] is True
    assert api.save_account("Иван", "Иван", "", "Старший")["ok"] is False
    assert api.delete_account("Петя")["ok"] is False
    assert api.delete_account(GOD_NAME)["ok"] is False


def test_lower_role_cannot_manage_higher(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("ii11")                                   # Админ: нет manage_accounts
    assert api.get_access_admin()["ok"] is False
    assert api.save_account(None, "Х", "xxxx", "Оператор")["ok"] is False
    assert api.save_role(None, "Роль", "#ffffff", [])["ok"] is False


def test_password_rules(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("god")
    assert api.save_account(None, "Х", "ab", "Админ")["ok"] is False          # короткий
    assert api.save_account(None, "Х", "god", "Админ")["ok"] is False          # как у БОГа
    assert api.save_account(None, "Х", "ii11", "Админ")["ok"] is False          # уже занят
    assert api.save_account(None, "иван", "zzzz", "Админ")["ok"] is False       # имя занято без учёта регистра
    assert api.save_account(None, "БОГ", "zzzz", "Админ")["ok"] is False
    assert api.save_account(None, "А:Б", "zzzz", "Админ")["ok"] is False
    assert api.save_account("Иван", "Иван2", "", "Админ")["ok"] is True          # пустой пароль = не менять
    assert api.login_password("ii11")["ok"] is True


def role_perms(api, name):
    return next(r for r in api.get_access_admin()["roles"] if r["name"] == name)["perms"]


def test_role_permission_ceiling_like_discord(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("pp11")                                    # у Старшего нет create_sections
    v = api.get_access_admin()
    assert "create_sections" not in {c["key"] for c in v["catalog"]}          # чего нет у вас — не видно вовсе
    assert "create_sections" not in role_perms(api, "Админ")
    # просим выдать Оператору право, которого у нас нет: оно молча не выдаётся
    api.save_role("Оператор", "Оператор", "#6fd3b0", ["edit_layout", "create_sections"])
    # правим Админа: невидимые нам права остаются как были, видимые меняются
    assert api.save_role("Админ", "Админ", "#7aa6ff", ["edit_layout"])["ok"] is True
    assert api.save_role("Старший", "Старший", "#ffffff", [])["ok"] is False            # свою роль нельзя
    assert api.save_role(None, "Мастер", "#e9d36a", ["edit_layout", "manage_accounts", "create_sections"])["ok"] is True
    v = api.get_access_admin()
    assert [r["name"] for r in v["roles"]] == ["Старший", "Админ", "Оператор", "Мастер", "Пользователь"]   # БОГ скрыт
    api.login_password("god")
    assert "create_sections" in role_perms(api, "Админ")                    # у Админа право осталось
    assert "create_sections" not in role_perms(api, "Оператор")             # а Оператору не выдалось
    assert "create_sections" not in role_perms(api, "Мастер")


def test_rename_updates_accounts_and_delete_is_guarded(tmp_path):
    api, b = make(tmp_path)
    api.login_password("god")
    assert api.delete_role("Оператор")["ok"] is False             # назначена Оле
    assert api.delete_role("Пользователь")["ok"] is False
    v = api.save_role("Оператор", "Сборщик", "#6fd3b0", ["edit_layout"])
    assert next(a for a in v["accounts"] if a["name"] == "Оля")["role"] == "Сборщик"
    assert "Оля: oo11: Сборщик" in b.rows[3][7]
    assert api.save_role("Сборщик", "Админ", "#6fd3b0", [])["ok"] is False   # имя занято
    api.save_account("Оля", "Оля", "", "Админ")
    assert api.delete_role("Сборщик")["ok"] is True


def test_move_role_limits(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("pp11")
    assert api.move_role("Админ", -1)["ok"] is False              # выше своей роли нельзя
    assert api.move_role("Админ", 1)["ok"] is True                # Админ ↔ Оператор
    names_ = [r["name"] for r in api.get_access_admin()["roles"]]
    assert names_.index("Оператор") < names_.index("Админ")
    assert api.move_role("Админ", 1)["ok"] is False               # ниже «Пользователь» нельзя
    api.login_password("god")
    assert api.move_role("Старший", -1)["ok"] is False


def test_roles_column_missing(tmp_path):
    api, _ = make(tmp_path, with_roles=False)
    api.login_password("god")
    v = api.get_access_admin()
    assert v["roles_supported"] is True                           # колонка есть, ячейка пуста — роли по умолчанию
    rows = make_rows(admin="Иван: ii11: Админ")
    rows = [r[:-1] for r in rows]                                  # колонки «Роли» нет вовсе
    b = MemoryBackend(rows)
    api2 = Api(lambda: b, home=tmp_path / "x", version="0.3")
    api2.boot()
    api2.login_password("god")
    assert api2.get_access_admin()["roles_supported"] is False
    r = api2.save_role(None, "Новая", "#ffffff", [])
    assert r["ok"] is False and "Роли" in r["error"]
    assert api2.save_account(None, "Вася", "vvvv", "Админ")["ok"] is True      # учётки при этом работают


def test_deleted_account_loses_access(tmp_path):
    api, b = make(tmp_path)
    api.login_password("pp11")
    b.rows[3][7] = "Иван: ii11: Админ"                              # Петю удалили прямо в таблице
    assert api.save_account(None, "Х", "xxxx", "Оператор")["ok"] is False
    assert api.get_dashboard()["ok"] is False                      # сессия закрыта


def test_permissions_follow_role_changes_in_table(tmp_path):
    api, b = make(tmp_path)
    api.login_password("pp11")
    b.rows[3][7] = "Петя: pp11: Оператор"                           # понизили в таблице
    assert api.save_account(None, "Х", "xxxx", "Оператор")["ok"] is False
    assert api.get_dashboard()["role"] == "Оператор"


def test_everything_json_serializable(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("god")
    json.dumps(api.get_access_admin())
    json.dumps(api.get_dashboard())


def test_create_sections_without_edit_total(tmp_path):
    """Роль только с «Создавать участки»: участок создать можно, а менять состав «Производства» — нет."""
    import copy
    api, _ = make(tmp_path)
    api.login_password("god")
    api.save_role(None, "Строитель", "#e9d36a", ["create_sections"])
    api.save_account(None, "Стас", "stas1", "Строитель")
    api.login_password("stas1")
    cfg = api.get_dashboard()["config"]
    new = copy.deepcopy(cfg)
    new["sections"].append({"id": "sp", "title": "Спектр", "kind": "section", "include": []})
    new["tabs"].append({"id": "sp_t", "section": "sp", "title": "Главная", "rows": 24, "widgets": []})
    assert api.save_shared_config(new)["ok"] is True
    cfg = api.get_dashboard()["config"]
    sneaky = copy.deepcopy(cfg)
    next(s for s in sneaky["sections"] if s["kind"] == "total")["include"].append("sp")
    assert api.save_shared_config(sneaky)["ok"] is False
    renamed = copy.deepcopy(cfg)
    renamed["sections"][-1]["title"] = "Иначе"
    assert api.save_shared_config(renamed)["ok"] is False        # переименовывать нельзя
    gone = copy.deepcopy(cfg)
    gone["sections"] = [s for s in gone["sections"] if s["id"] != "sp"]
    assert api.save_shared_config(gone)["ok"] is False           # удалять нельзя


def _names(v):
    return [r["name"] for r in v["roles"]]


def test_higher_roles_are_hidden_until_allowed(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("pp11")                                    # Старший
    v = api.get_access_admin()
    assert GOD_NAME not in _names(v) and "Старший" in _names(v)     # свою видит всегда, БОГа — нет
    assert all(not r["god"] for r in v["roles"])
    assert api.set_role_see(GOD_NAME, "all")["ok"] is False        # у БОГа видимость меняет только БОГ
    api.login_password("god")
    v = api.set_role_see(GOD_NAME, ["Старший"])
    assert v["ok"] and next(r for r in v["roles"] if r["god"])["see"] == ["Старший"]
    api.login_password("pp11")
    assert GOD_NAME in _names(api.get_access_admin())              # Старшему разрешили
    api.login_password("ii11")                                     # Админ — не в списке; и прав на «Доступ» у него нет
    assert api.get_access_admin()["ok"] is False


def test_accounts_of_hidden_roles_are_hidden(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("god")
    api.save_role("Оператор", "Оператор", "#6fd3b0", ["edit_layout"], [])
    api.login_password("pp11")                                     # Старший видит всех ниже
    assert {a["name"] for a in api.get_access_admin()["accounts"]} == {"Петя", "Иван", "Оля"}
    # Оператору (ниже) даём право управлять учётками — он должен видеть только себя и тех, кто ниже
    api.login_password("pp11")
    api.save_role("Оператор", "Оператор", "#6fd3b0", ["edit_layout", "manage_accounts"])
    api.login_password("oo11")
    v = api.get_access_admin()
    assert {a["name"] for a in v["accounts"]} == {"Оля"}            # Петя (Старший) и Иван (Админ) выше — скрыты
    assert _names(v) == ["Оператор", "Пользователь"]


def test_own_role_visibility_and_audience_rules(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("pp11")                                     # Старший: manage_roles
    v = api.set_role_see("Старший", ["Админ", "Старший", "Нет такой"])   # свою роль и лишнее отбрасываем
    me = next(r for r in v["roles"] if r["name"] == "Старший")
    assert me["see_editable"] and me["see"] == ["Админ"]
    assert api.set_role_see("Админ", "all")["ok"] is True          # нижнюю можно
    api.login_password("god")
    assert api.set_role_see("Старший", "all")["ok"] is True
    api.login_password("ii11")                                     # Админ видит «Старшего» (всем разрешено), но менять не может
    # у Админа нет manage_roles — видимость он менять не может вообще
    assert api.set_role_see("Старший", [])["ok"] is False


def test_rename_and_delete_update_see_lists(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("god")
    api.save_role("Админ", "Админ", "#7aa6ff", ["edit_layout"], ["Оператор"])
    v = api.save_role("Оператор", "Сборщик", "#6fd3b0", ["edit_layout"])
    assert next(r for r in v["roles"] if r["name"] == "Админ")["see"] == ["Сборщик"]
    api.save_account("Оля", "Оля", "", "Админ")
    v = api.delete_role("Сборщик")
    assert next(r for r in v["roles"] if r["name"] == "Админ")["see"] == []


def test_catalog_shows_only_my_perms(tmp_path):
    api, _ = make(tmp_path)
    api.login_password("pp11")
    keys = {c["key"] for c in api.get_access_admin()["catalog"]}
    assert keys == {"manage_accounts", "manage_roles", "edit_layout", "edit_sources"} | {k for k in keys if k in ("add_widgets", "edit_widgets", "manage_tabs", "edit_indicators")}
    assert "create_sections" not in keys and "edit_appearance" not in keys
    api.login_password("god")
    assert len(api.get_access_admin()["catalog"]) == 13


def test_god_visibility_survives_other_role_edits(tmp_path):
    api, b = make(tmp_path)
    api.login_password("god")
    api.set_role_see(GOD_NAME, "all")
    api.save_role(None, "Мастер", "#e9d36a", [])
    v = api.get_access_admin()
    assert next(r for r in v["roles"] if r["god"])["see"] == "all"
    api.login_password("pp11")
    assert GOD_NAME in _names(api.get_access_admin())
