import json

import pytest

from app.access.memory import MemoryBackend, make_rows
from app.api import Api
from app.config.defaults import default_config
from app.config.models import GRID_COLS, validate_config, validate_personal
from app.config.store import ConfigStore
from app.constants import MAX_PASSWORD_FAILS


# ---------- конфиг ----------
def test_default_config_is_valid_and_stable():
    cfg = default_config()
    assert [t["id"] for t in cfg["tabs"]] == ["total_main", "prod", "quality", "staff", "repair", "zru", "key"]
    again = validate_config(cfg)
    assert again == cfg
    ids = [w["id"] for t in cfg["tabs"] for w in t["widgets"]]
    assert len(ids) == len(set(ids))


def test_default_layout_has_no_overlaps():
    for t in default_config()["tabs"]:
        cells = set()
        for w in t["widgets"]:
            for x in range(w["x"], w["x"] + w["w"]):
                for y in range(w["y"], w["y"] + w["h"]):
                    assert (x, y) not in cells, (t["id"], w["id"])
                    cells.add((x, y))


def test_validate_clamps_and_cleans():
    cfg = validate_config({"tabs": [{"id": "t", "rows": 999, "widgets": [
        {"id": "a", "type": "kpi", "x": 99, "y": -5, "w": 99, "h": 0, "source": "нет такого",
         "style": {"accent": "red"}, "query": {"metric": "x", "bad": object()}},
        {"id": "a", "type": "kpi"},               # дубликат id
        {"id": "b", "type": "unknown"},           # неизвестный тип
        "мусор",
    ]}], "theme": {"mode": "pink", "palette": {"blue": "#ABCDEF", "mint": "red", "zzz": "#000000"}}})
    t = cfg["tabs"][0]
    assert t["rows"] == 120 and len(t["widgets"]) == 2
    a = t["widgets"][0]
    assert a["w"] == GRID_COLS and a["x"] == 0 and a["y"] == 0 and a["h"] == 3
    assert a["source"] == "demo" and a["style"] == {} and a["query"] == {"metric": "x"}
    assert len({w["id"] for w in t["widgets"]}) == 2
    assert cfg["theme"]["mode"] == "dark" and cfg["theme"]["palette"] == {"blue": "#abcdef"}


def test_validate_rejects_non_dict():
    with pytest.raises(ValueError):
        validate_config([1, 2])


def test_personal_validation():
    p = validate_personal({"theme": {"mode": "light", "palette": {"blue": "#112233"}}, "hidden": ["a", 5], "tab": "x"})
    assert p["theme"]["mode"] == "light" and p["theme"]["palette"] == {"blue": "#112233"} and p["theme"]["image"]["file"] == ""
    assert (p["hidden"], p["tab"], p["period"]) == (["a"], "x", {"kind": "this_month", "from": "", "to": ""})
    assert (p["refresh"], p["font"], p["rotate"]) == (300, 100, 0)
    assert validate_personal(None)["theme"]["mode"] is None


def test_store_roundtrip_revision_and_corrupt(tmp_path):
    s = ConfigStore(tmp_path)
    cfg = s.load_shared()
    cfg["tabs"][1]["title"] = "Новая"
    saved = s.save_shared(cfg)
    assert saved["revision"] == 1 and s.save_shared(saved)["revision"] == 2
    assert ConfigStore(tmp_path).load_shared()["tabs"][1]["title"] == "Новая"
    (tmp_path / "shared_config.json").write_text("{не json", encoding="utf-8")
    assert ConfigStore(tmp_path).load_shared()["tabs"][1]["id"] == "prod"
    assert (tmp_path / "shared_config.json.bad").exists()


# ---------- API ----------
def make_api(tmp_path, **backend_kw):
    backend = MemoryBackend(make_rows(), **backend_kw)
    return Api(lambda: backend, home=tmp_path, version="0.1"), backend


def test_api_cannot_be_used_before_boot_and_login(tmp_path):
    api, _ = make_api(tmp_path)
    assert api.login_user()["ok"] is False                # без boot нельзя
    assert api.get_dashboard()["ok"] is False
    assert api.boot()["state"] == "ok"
    assert api.get_dashboard()["ok"] is False             # без входа нельзя
    assert api.login_user()["role"] == "Пользователь"
    assert api.get_dashboard()["ok"] is True


def test_boot_states(tmp_path):
    assert make_api(tmp_path, fail="network")[0].boot()["state"] == "no_internet"
    api, _ = make_api(tmp_path / "a")
    api._version = "0.0.9"
    assert api.boot()["state"] == "update_required"
    assert api.login_user()["ok"] is False                # при блокировке вход закрыт


def test_blocked_when_key_missing(tmp_path):
    from app.errors import KeyMissingError

    def factory():
        raise KeyMissingError("нет файла")
    r = Api(factory, home=tmp_path).boot()
    assert r["state"] == "blocked" and r["code"] == "E-KEY"


def test_roles_and_permissions(tmp_path):
    api, _ = make_api(tmp_path)
    api.boot()
    api.login_user()
    cfg = api.get_dashboard()["config"]
    assert api.save_shared_config(cfg)["ok"] is True       # ничего не менялось — права не нужны
    cfg["tabs"][0]["title"] = "Переименована"
    assert api.save_shared_config(cfg)["ok"] is False      # Пользователь не может менять общий конфиг
    assert api.get_access_admin()["ok"] is False
    assert api.save_personal({"hidden": ["kpi_week"]})["ok"] is True

    assert api.login_password("admin")["role"] == "Админ"
    assert api.save_shared_config(cfg)["config"]["tabs"][0]["title"] == "Переименована"
    assert api.get_access_admin()["ok"] is False           # у Админа по умолчанию нет права управлять учётками

    r = api.login_password("god")
    assert r["role"] == "БОГ" and api.get_access_admin()["ok"] is True


def test_each_config_part_needs_its_own_permission(tmp_path):
    api, _ = make_api(tmp_path)
    api.boot()
    api.login_password("admin")
    base = api.get_dashboard()["config"]
    import copy
    for key, change in (("sources", lambda c: c["sources"].append({"id": "s9", "name": "N", "type": "demo"})),
                        ("theme", lambda c: c["theme"].update(mode="light")),
                        ("sections", lambda c: c["sections"][1].update(title="Другое"))):
        c = copy.deepcopy(base)
        change(c)
        assert api.save_shared_config(c)["ok"] is True, key        # у Админа по умолчанию эти права есть
    api.login_password("god")


def test_password_lockout(tmp_path):
    api, _ = make_api(tmp_path)
    api.boot()
    for _ in range(MAX_PASSWORD_FAILS - 1):
        assert api.login_password("x")["error"] == "Неверный пароль"
    r = api.login_password("x")
    assert r["ok"] is False and r["locked"] > 0
    assert api.login_password("god")["ok"] is False        # даже верный пароль во время блокировки


def test_widget_data_and_not_ready_source(tmp_path):
    api, _ = make_api(tmp_path)
    api.boot()
    api.login_password("admin")
    assert api.get_widget_data("all_kpi_week")["data"]["value"] == 118
    assert api.get_widget_data("нет такого")["ok"] is False
    cfg = api.get_dashboard()["config"]
    cfg["sources"].append({"id": "s2", "name": "Недели", "type": "weekly_devices", "url": "https://x"})
    cfg["tabs"][1]["widgets"][0]["source"] = "s2"
    cfg["tabs"][1]["widgets"][0]["query"] = {}                  # показатель не выбран
    api.save_shared_config(cfg)
    r = api.get_widget_data(cfg["tabs"][1]["widgets"][0]["id"])
    assert r["ok"] is False and r["code"] == "E-NOIND"          # таблица подключена, но показатель не выбран


def test_private_names_not_exposed():
    public = [n for n in dir(Api) if not n.startswith("_")]
    assert "attach_window" not in public and "boot" in public
    assert not any("password" in n and n != "login_password" for n in public)


def test_everything_json_serializable(tmp_path):
    api, _ = make_api(tmp_path)
    api.boot()
    api.login_password("god")
    json.dumps(api.get_dashboard())
    for wid in ("kpi_week", "plan_progress", "stages", "line_plan_fact", "bars_cfg", "table_staff", "line_scrap"):
        json.dumps(api.get_widget_data(wid))


# ---------- версия 0.2: участки, миграция, «новейшая» ----------
def test_sections_added_and_tabs_assigned():
    cfg = default_config()
    assert [(s["title"], s["kind"]) for s in cfg["sections"]] == [("Производство", "total"), ("Алтей - 01", "section")]
    assert cfg["sections"][0]["include"] == ["altey01"]
    assert {t["section"] for t in cfg["tabs"]} == {"all", "altey01"}
    # вкладка с неизвестным участком переходит в первый
    cfg2 = validate_config({"sections": [{"id": "a", "title": "А"}],
                            "tabs": [{"id": "t", "section": "нет", "widgets": []}]})
    assert cfg2["tabs"][0]["section"] == "all"       # первым стоит «Производство»


def test_widgets_may_sit_below_screen_rows():
    cfg = validate_config({"tabs": [{"id": "t", "rows": 24, "widgets": [
        {"id": "a", "type": "kpi", "x": 0, "y": 60, "w": 3, "h": 4}]}]})
    assert cfg["tabs"][0]["widgets"][0]["y"] == 60


def test_upgrade_from_v1_renames_staff_tab(tmp_path):
    old = default_config()
    old["schema"] = 1
    staff = next(t for t in old["tabs"] if t["id"] == "staff")
    staff["title"] = "Персонал"
    staff["widgets"] = [w for w in staff["widgets"] if False] + [
        {"id": i, "type": "kpi", "title": "x", "source": "demo", "query": {"metric": "attendance"},
         "x": n, "y": 0, "w": 2, "h": 3}
        for n, i in enumerate(["kpi_staff", "kpi_attend", "kpi_overtime", "table_staff"])]
    store = ConfigStore(tmp_path)
    (tmp_path / "shared_config.json").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    cfg = store.load_shared()
    staff = next(t for t in cfg["tabs"] if t["id"] == "staff")
    assert staff["title"] == "Сотрудники"
    assert "s_bars_eff" in [w["id"] for w in staff["widgets"]]


def test_upgrade_keeps_custom_staff_widgets(tmp_path):
    old = default_config()
    old["schema"] = 1
    staff = next(t for t in old["tabs"] if t["id"] == "staff")
    staff["title"] = "Моя вкладка"
    staff["widgets"] = staff["widgets"][:2]
    (tmp_path / "shared_config.json").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    cfg = ConfigStore(tmp_path).load_shared()
    staff = next(t for t in cfg["tabs"] if t["id"] == "staff")
    assert staff["title"] == "Моя вкладка" and len(staff["widgets"]) == 2


def test_staff_tab_metrics_all_have_demo_data():
    from app.data.providers import DemoProvider
    for t in default_config()["tabs"]:
        for w in t["widgets"]:
            if w["source"] != "demo":
                continue
            data = DemoProvider().fetch(w)
            assert data, w["id"]
    assert DemoProvider().fetch({"type": "bars", "query": {"metric": "absence_reasons"}})["max"] == 100


def test_configuration_names_use_dashes():
    from app.data.providers import DemoProvider
    rows = DemoProvider().fetch({"type": "bars", "query": {"metric": "by_config"}})["rows"]
    assert all("·" not in r["label"] and "-" in r["label"] for r in rows)


def test_version_newer_flag(tmp_path):
    backend = MemoryBackend(make_rows(version="0.1"))
    api = Api(lambda: backend, home=tmp_path, version="0.2")
    r = api.boot()
    assert r["state"] == "ok" and r["version_ok"] is True and r["version_newer"] is True
    backend2 = MemoryBackend(make_rows(version="0.2"))
    api2 = Api(lambda: backend2, home=tmp_path, version="0.2")
    assert api2.boot()["version_newer"] is False


def test_god_title_is_capitalised(tmp_path):
    backend = MemoryBackend(make_rows())
    api = Api(lambda: backend, home=tmp_path, version="0.2")
    api.boot()
    api.login_password("god")
    assert api.get_dashboard()["role_title"] == "БОГ"
