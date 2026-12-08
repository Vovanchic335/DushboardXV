import datetime as dt

import pytest

from app.access.memory import MemoryBackend, make_rows
from app.api import Api
from app.config.diff import required_perms
from app.data import engine as E
from app.data.rules import clean_rule, pick_sheets, render_template, sheet_period
from app.data.sheets import FakeSheets, SheetInfo, parse_sheet_url
from app.errors import AccessDenied, AppError

TODAY = dt.date(2026, 11, 15)
BOOK = "B" * 30


def books():
    nov = [["Сотрудник", "Явка", "Переработки", "Причина"],
           ["Иванов", "100%", "2,5", "Отпуск"], ["Петров", "92,3%", "0", "Больничный"],
           ["Сидоров", "71,4%", "4", "Отпуск"], ["Итого", "", "6,5", ""]]
    octo = [["Сотрудник", "Явка", "Переработки", "Причина"], ["Иванов", "90%", "10", ""], ["Итого", "", "10", ""]]
    w1 = [["Конфигурация", "СДАНО"], ["Алтей 01-220", "10"], ["i-REL-220", "5"]]
    w2 = [["Конфигурация", "СДАНО"], ["Алтей 01-220", "12"], ["i-REL-220", "3"], ["Новая", "1"]]
    return {BOOK: {"title": "Тест", "sheets": [
        ("Октябрь", octo), ("Ноябрь", nov), ("26.10-30.10", w1), ("02.11-06.11", w2), ("09.11-13.11", w2), ("Справка", [["x"]])]}}


def src(**rule):
    return {"id": "s", "name": "Т", "type": "sheets", "url": f"https://docs.google.com/spreadsheets/d/{BOOK}/edit", "rule": rule}


def MONTH():
    return src(mode="template", template="{Месяц}")


def ind(**kw):
    base = {"id": "i", "name": "И", "source": "s", "type": "value"}
    base.update(kw)
    return E.clean_indicator(base, ["s"], set())


def weekly_only():
    b = books()
    b[BOOK]["sheets"] = [x for x in b[BOOK]["sheets"] if x[0][0].isdigit()]
    return b


def run(i, s=None, today=TODAY, bk=None):
    return E.run_indicator(i, s or MONTH(), FakeSheets(bk or books()), today)


# ---------- мелочи ----------
def test_a1():
    assert E.parse_range("B5") == (1, 4, 1, 4)
    assert E.parse_range("d5:d20") == (3, 4, 3, 19)
    assert E.parse_range("A5:A") == (0, 4, 0, None)
    assert E.parse_range("$A$1:$C$3") == (0, 0, 2, 2)
    for bad in ["", "5", "A1:B2:C3", "Ё1", "A"]:
        with pytest.raises(ValueError):
            E.parse_range(bad)
    assert E.parse_cols("A,C-E") == [0, 2, 3, 4]
    assert E.idx_to_col(27) == "AB"


@pytest.mark.parametrize("t,v", [("83,33%", 83.33), ("1 234,5", 1234.5), ("12 ч", 12), ("—", None), ("", None),
                                 ("1.234,5", 1234.5), ("1,234.5", 1234.5), ("-5,5", -5.5), ("abc", None)])
def test_numbers(t, v):
    assert E.to_number(t) == v


def test_url_parse():
    assert parse_sheet_url("https://docs.google.com/spreadsheets/d/AbC_123-xyz/edit?gid=77#gid=77") == ("AbC_123-xyz", 77)
    with pytest.raises(ValueError):
        parse_sheet_url("https://example.com")


# ---------- правила листов ----------
def sheets(*names):
    return [SheetInfo(n, i, i) for i, n in enumerate(names)]


def test_sheet_period_recognition():
    f = lambda n: sheet_period(n, TODAY)
    assert f("09.11-13.11") == (dt.date(2026, 11, 9), dt.date(2026, 11, 13))
    assert f("9–13 ноября") == (dt.date(2026, 11, 9), dt.date(2026, 11, 13))
    assert f("Ноябрь 2025") == (dt.date(2025, 11, 1), dt.date(2025, 11, 30))
    assert f("Неделя 46") == (dt.date(2026, 11, 9), dt.date(2026, 11, 13))
    assert f("Лист1") is None and f("Справка") is None


def test_pick_modes():
    sh = sheets("Октябрь", "Ноябрь", "Декабрь", "Справка")
    assert pick_sheets({"mode": "latest"}, sh, TODAY) == ["Ноябрь"]          # декабрь ещё впереди
    assert pick_sheets({"mode": "latest", "shift": -1}, sh, TODAY) == ["Октябрь"]
    assert pick_sheets({"mode": "template", "template": "{Месяц}"}, sh, TODAY) == ["Ноябрь"]
    assert pick_sheets({"mode": "template", "template": "{Месяц}", "shift": 1}, sh, TODAY) == ["Декабрь"]
    assert pick_sheets({"mode": "contains", "text": "спр"}, sh, TODAY) == ["Справка"]
    assert pick_sheets({"mode": "position", "from": "end", "n": 2}, sh, TODAY) == ["Декабрь"]
    assert pick_sheets({"mode": "fixed", "name": "октябрь"}, sh, TODAY) == ["Октябрь"]
    assert pick_sheets({"mode": "fixed", "gid": 2}, sh, TODAY) == ["Декабрь"]
    assert pick_sheets({}, sh, TODAY) == ["Октябрь"]
    with pytest.raises(AppError):
        pick_sheets({"mode": "fixed", "name": "Нет такого"}, sh, TODAY)
    with pytest.raises(AppError):
        pick_sheets({"mode": "template", "template": "{Месяц} {ГГГГ}"}, sh, TODAY)
    with pytest.raises(AppError):
        pick_sheets({"mode": "template", "template": "{Ерунда}"}, sh, TODAY)


def test_period_mode_takes_all_weeks_of_month():
    sh = sheets("26.10-30.10", "02.11-06.11", "09.11-13.11", "16.11-20.11")
    assert pick_sheets({"mode": "period", "unit": "month"}, sh, TODAY) == ["02.11-06.11", "09.11-13.11", "16.11-20.11"]
    assert pick_sheets({"mode": "period", "unit": "week"}, sh, TODAY) == ["09.11-13.11"]
    assert pick_sheets({"mode": "period", "unit": "month", "shift": -1}, sh, TODAY) == ["26.10-30.10"]


def test_template_tokens():
    s, e = dt.date(2026, 11, 9), dt.date(2026, 11, 13)
    assert render_template("{Месяц} {ГГГГ}", s, e) == "Ноябрь 2026"
    assert render_template("{С:ДД}.{С:ММ}-{По:ДД}.{По:ММ}", s, e) == "09.11-13.11"
    assert render_template("Неделя {Нед}", s, e) == "Неделя 46"
    assert clean_rule({"mode": "ерунда", "shift": "x", "n": 9999})["mode"] == "fixed"


# ---------- показатели ----------
def test_value_cell_and_aggregates():
    assert run(ind(range="C5", unit="ч"))["data"] == {"value": 6.5, "unit": "ч", "caption": "Ноябрь"}
    assert run(ind(range="B2:B4", agg="avg"))["data"]["value"] == pytest.approx(87.9, abs=0.01)
    assert run(ind(range="C2:C4", agg="sum"))["data"]["value"] == 6.5
    assert run(ind(range="D2:D4", agg="count_eq", equals="отпуск"))["data"]["value"] == 2
    assert run(ind(range="A2:A5", agg="count"))["data"]["value"] == 4
    r = run(ind(range="D2:D4", agg="sum"))                      # текст — чисел нет
    assert r["data"]["value"] is None and r["warnings"]


def test_value_over_all_weeks_of_month():
    i = ind(range="B2:B4", agg="sum", sheets_agg="sum", rule={"mode": "period", "unit": "month"})
    r = run(i, bk=weekly_only())
    assert r["sheets"] == ["02.11-06.11", "09.11-13.11"] and r["data"]["value"] == 32      # (10+5+... нет: 12+3+1)*2


def test_pairs_to_bars_progress_stages():
    i = ind(type="pairs", labels="A2:A5", values="C2:C5", exclude=["Итого"], unit="ч")
    out = run(i)
    assert [r["label"] for r in out["data"]["rows"]] == ["Иванов", "Петров", "Сидоров"]
    bars = E.shape("bars", i, out)
    assert bars["rows"][0] == {"label": "Иванов", "values": {"ч": 2.5}} and bars["categories"] == ["ч"]
    assert E.shape("stages", i, out)["stages"][2] == {"name": "Сидоров", "count": 4}
    prog = E.shape("progress", dict(i, max=10), run(dict(i, max=10)))
    assert prog["rows"][0]["total"] == 10


def test_pairs_percent_and_sort_top_and_extra():
    i = ind(type="pairs", labels="A2:A4", values="B2:B4", unit="%", max=100, sort="desc", top=2,
            extra=[{"name": "Часы", "range": "C2:C4"}])
    d = E.shape("bars", i, run(i))
    assert [r["label"] for r in d["rows"]] == ["Иванов", "Петров"] and d["max"] == 100
    assert d["categories"] == ["%", "Часы"] and d["rows"][1]["values"] == {"%": 92.3, "Часы": 0}


def test_pairs_merge_weeks_by_label():
    i = ind(type="pairs", labels="A2:A", values="B2:B", rule={"mode": "period", "unit": "month"})
    rows = {r["label"]: r["vals"][0] for r in run(i, bk=weekly_only())["data"]["rows"]}
    assert rows == {"Алтей 01-220": 24, "i-REL-220": 6, "Новая": 2}


def test_series():
    i = ind(type="series", labels="A2:A4", series=[{"name": "Явка", "range": "B2:B4", "area": True}])
    d = run(i)["data"]
    assert d["labels"] == ["Иванов", "Петров", "Сидоров"] and d["series"][0]["values"] == [100, 92.3, 71.4]


def test_table_filters_sort_columns_viewer_filters():
    i = ind(type="table", range="A1:D5", filters=[{"col": "A", "op": "ne", "value": "Итого"},
                                                   {"col": "D", "op": "eq", "value": "Отпуск"}],
            sort={"col": "C", "dir": "desc"}, columns="A,C", viewer_filters="D")
    d = run(i)["data"]
    assert d["columns"] == ["Сотрудник", "Переработки"] and d["rows"] == [["Сидоров", "4"], ["Иванов", "2,5"]]
    assert d["total"] == 2
    j = ind(type="table", range="A1:D5", filters=[{"col": "B", "op": "ge", "value": "90"}], viewer_filters="A,D", columns="A,B,D")
    d = run(j)["data"]
    assert [r[0] for r in d["rows"]] == ["Иванов", "Петров"]
    assert {f["name"] for f in d["filters"]} == {"Сотрудник", "Причина"}


def test_bad_addresses_give_readable_errors():
    with pytest.raises(AppError, match="[Аа]дрес"):
        run(ind(range="ЫЫ"))
    with pytest.raises(AppError, match="Не указан"):
        run(ind(type="pairs", labels="A2:A5"))
    with pytest.raises(AppError, match="источник"):
        E.run_indicator(E.clean_indicator({"type": "value", "range": "A1"}, ["s"], set()), src(), FakeSheets(books()), TODAY)


def test_missing_table_and_network():
    with pytest.raises(AccessDenied):
        E.run_indicator(ind(range="A1"), dict(MONTH(), url="https://docs.google.com/spreadsheets/d/zzzzzzzzzzzzzzzzzzzzzzzz/edit"),
                        FakeSheets(books()), TODAY)


def test_latest_prefers_newest_dated_sheet():
    assert run(ind(range="A1"), src(mode="latest"))["sheets"] == ["09.11-13.11"]


def test_url_gid_picks_sheet_when_no_rule():
    s = dict(src(), url=f"https://docs.google.com/spreadsheets/d/{BOOK}/edit?gid=1001#gid=1001", rule={})
    assert run(ind(range="A1"), s)["sheets"] == ["Ноябрь"]


# ---------- через API ----------
def make_api(tmp_path, fake=None):
    b = MemoryBackend(make_rows(admin="admin"))
    api = Api(lambda: b, home=tmp_path, version="0.4", sheets_factory=lambda: fake or FakeSheets(books()),
              today=lambda: TODAY, email_factory=lambda: "sa@x.iam")
    api.boot()
    api.login_password("god")
    return api


def test_api_end_to_end(tmp_path):
    api = make_api(tmp_path)
    cfg = api.get_dashboard()["config"]
    cfg["sources"].append(MONTH())
    cfg["indicators"].append({"id": "i_ot", "name": "Переработки", "source": "s", "type": "value", "range": "C5", "unit": "ч"})
    cfg["indicators"].append({"id": "i_p", "name": "По людям", "source": "s", "type": "pairs", "labels": "A2:A4", "values": "C2:C4"})
    w = next(w for t in cfg["tabs"] for w in t["widgets"] if w["type"] == "kpi")
    w["source"], w["query"] = "s", {"indicator": "i_ot"}
    r = api.save_shared_config(cfg)
    assert r["ok"], r
    d = api.get_widget_data(w["id"])
    assert d["ok"] and d["data"]["value"] == 6.5
    m = api.list_metrics("kpi", "s")["metrics"]
    assert m["i_ot"] == "Переработки" and "i_p" not in m       # calc-показатели доступны в любом источнике
    assert api.list_metrics("bars", "s")["metrics"] == {"i_p": "По людям"}
    assert api.list_metrics("kpi", "demo")["kind"] == "metric"
    # тип показателя не подходит виджету
    w["query"] = {"indicator": "i_p"}
    api.save_shared_config(cfg)
    bad = api.get_widget_data(w["id"])
    assert not bad["ok"] and bad["code"] == "E-IND"


def test_api_test_source_and_peek_and_test_indicator(tmp_path):
    api = make_api(tmp_path)
    r = api.test_source(MONTH())
    assert r["ok"] and r["chosen"] == ["Ноябрь"] and len(r["sheets"]) == 6 and r["rule_error"] == ""
    r = api.test_source(src(mode="fixed", name="Нет"))
    assert r["ok"] and r["chosen"] == [] and "не найден" in r["rule_error"]
    p = api.peek_sheet(MONTH())
    assert p["ok"] and p["sheet"] == "Ноябрь" and p["grid"][1][0] == "Иванов" and p["cols_total"] == 4 and p["rows_total"] == 5
    assert api.peek_sheet(MONTH(), "Октябрь")["sheet"] == "Октябрь"
    t = api.test_indicator({"type": "value", "range": "C5"}, MONTH())
    assert t["ok"] and t["data"]["value"] == 6.5 and t["sheets"] == ["Ноябрь"]
    bad = api.test_indicator({"type": "value", "range": "!!"}, MONTH())
    assert not bad["ok"] and "дрес" in bad["error"]
    assert api.service_email()["email"] == "sa@x.iam"


def test_api_access_denied_message(tmp_path):
    api = make_api(tmp_path, FakeSheets({}))
    r = api.test_source(MONTH())
    assert not r["ok"] and r["code"] == "E-NOTFOUND"


def test_data_permissions(tmp_path):
    b = MemoryBackend(make_rows(admin="Оля: oooo: Оператор", roles=(
        '{"v":2,"roles":[{"name":"Оператор","color":"#6fd3b0","perms":["edit_layout"]},{"name":"Пользователь","color":"#9aa4bd","perms":[]}]}')))
    api = Api(lambda: b, home=tmp_path, version="0.4", sheets_factory=lambda: FakeSheets(books()), today=lambda: TODAY)
    api.boot()
    api.login_password("oooo")
    assert not api.test_source(MONTH())["ok"]
    assert not api.peek_sheet(MONTH())["ok"]
    assert not api.test_indicator({"type": "value", "range": "A1"}, src())["ok"]
    cfg = api.get_dashboard()["config"]
    cfg["sections"].append({"id": "n", "title": "Новый", "kind": "section", "include": []})
    assert not api.save_shared_config(cfg)["ok"]                     # создавать участки нельзя
    cfg = api.get_dashboard()["config"]
    cfg["tabs"][1]["widgets"][0]["x"] = 5
    assert api.save_shared_config(cfg)["ok"]                          # двигать виджеты можно
    cfg = api.get_dashboard()["config"]
    cfg["tabs"][1]["widgets"][0]["title"] = "Другое имя"
    assert not api.save_shared_config(cfg)["ok"]                     # менять настройки виджета нельзя


# ---------- diff прав ----------
def test_required_perms():
    from app.config.defaults import default_config
    import copy
    old = default_config()

    def mod(f):
        n = copy.deepcopy(old)
        f(n)
        return required_perms(old, n)
    assert mod(lambda n: None) == set()
    assert mod(lambda n: n["sections"].append({"id": "z", "title": "Z", "kind": "section", "include": []})) == {"create_sections"}
    assert mod(lambda n: n["sections"].__setitem__(1, dict(n["sections"][1], title="Иначе"))) == {"rename_sections"}
    assert mod(lambda n: n["sections"][0].update(include=[])) == {"edit_total"}
    assert mod(lambda n: n["tabs"][1].update(title="X")) == {"manage_tabs"}
    assert mod(lambda n: n["tabs"][1]["widgets"].pop()) == {"add_widgets"}
    assert mod(lambda n: n["tabs"][1]["widgets"][0].update(y=3)) == {"edit_layout"}
    assert mod(lambda n: n["tabs"][1]["widgets"][0].update(title="Q")) == {"edit_widgets"}
    assert mod(lambda n: n["theme"].update(mode="light")) == {"edit_appearance"}
    assert mod(lambda n: n["sources"][0].update(name="Q")) == {"edit_sources"}
    assert mod(lambda n: n["indicators"].append({"id": "q"})) == {"edit_indicators"}

    def remove_section(n):
        n["sections"] = [s for s in n["sections"] if s["id"] != "altey01"]
        n["tabs"] = [t for t in n["tabs"] if t["section"] != "altey01"]
        n["sections"][0]["include"] = []
    assert mod(remove_section) == {"delete_sections"}      # удалённый участок сам выпадает из суммы


def test_old_roles_format_is_migrated():
    from app.access.roles import parse_roles
    r = parse_roles('{"v":1,"roles":[{"name":"Админ","perms":["edit_layout","manage_sections","edit_sources"]}]}')
    assert {"add_widgets", "edit_widgets", "manage_tabs", "create_sections", "delete_sections", "edit_total", "edit_indicators"} <= set(r[0].perms)
    r2 = parse_roles('{"v":2,"roles":[{"name":"А","perms":["edit_layout"]}]}')
    assert r2[0].perms == ["edit_layout"]


# ---------- 0.5: период дашборда ----------
def test_resolve_period_kinds():
    from app.data.rules import resolve_period, period_options
    t = dt.date(2026, 11, 15)                                   # воскресенье
    p = resolve_period({"kind": "this_week"}, t)
    assert (p.start, p.end, p.ref) == (dt.date(2026, 11, 9), dt.date(2026, 11, 15), t) and p.label == "9–15 ноября"
    p = resolve_period({"kind": "last_week"}, t)
    assert (p.start, p.end, p.ref) == (dt.date(2026, 11, 2), dt.date(2026, 11, 8), dt.date(2026, 11, 8))
    p = resolve_period({"kind": "last_month"}, t)
    assert (p.start, p.end, p.ref) == (dt.date(2026, 10, 1), dt.date(2026, 10, 31), dt.date(2026, 10, 31)) and p.label == "октябрь 2026"
    p = resolve_period({"kind": "last_year"}, t)
    assert p.label == "2025 год" and p.ref == dt.date(2025, 12, 31)
    p = resolve_period({"kind": "custom", "from": "2026-11-20", "to": "2026-11-01"}, t)        # перепутанные даты
    assert (p.start, p.end) == (dt.date(2026, 11, 1), dt.date(2026, 11, 20)) and p.ref == t
    assert resolve_period({"kind": "custom", "from": "мусор", "to": "x"}, t).kind == "this_month"
    assert resolve_period(None, t).kind == "this_month" and resolve_period({"kind": "???"}, t).kind == "this_month"
    assert [o["kind"] for o in period_options(t)][:3] == ["this_week", "last_week", "this_month"]


def test_period_moves_all_rules_and_auto_span():
    from app.data.rules import resolve_period
    s = MONTH()
    last = resolve_period({"kind": "last_month"}, TODAY)
    # правило «Месяц» следует за выбором: октябрь вместо ноября
    assert run(ind(range="C2", agg="first"), s, bk=None)["data"]["caption"] == "Ноябрь"
    out = E.run_indicator(ind(range="C2", agg="first"), s, FakeSheets(books()), TODAY, last)
    assert out["sheets"] == ["Октябрь"] and out["data"]["value"] == 10
    # свой отдельный период не подчиняется выбору, если follow=False
    s2 = src(mode="template", template="{Месяц}", follow=False)
    out = E.run_indicator(ind(range="C2", agg="first"), s2, FakeSheets(books()), TODAY, last)
    assert out["sheets"] == ["Ноябрь"]
    # «все листы за период: как выбрано вверху» — недели, попавшие в выбранный диапазон
    weeks = src(mode="period", unit="auto")
    nov = resolve_period({"kind": "this_month"}, TODAY)
    out = E.run_indicator(ind(range="C2:C3", agg="sum", sheets_agg="sum"), weeks, FakeSheets(weekly_only()), TODAY, nov)
    assert out["sheets"] == ["02.11-06.11", "09.11-13.11"]
    wk = resolve_period({"kind": "this_week"}, TODAY)
    assert E.run_indicator(ind(range="C2:C3", agg="sum"), weeks, FakeSheets(weekly_only()), TODAY, wk)["sheets"] == ["09.11-13.11"]


def test_pie_shape_and_widget_pairing():
    i = ind(type="pairs", labels="A2:A4", values="B2:B4", unit="шт.")
    out = run(i, src(mode="fixed", name="02.11-06.11"))
    cfg = {"indicators": [i], "sources": [src(mode="fixed", name="02.11-06.11")]}
    d = E.shape("pie", i, out)
    assert d["slices"] and all(x["value"] > 0 for x in d["slices"]) and d["unit"] == "шт."
    assert "pie" in E.WIDGET_FOR["pairs"]


def test_api_period_param_and_personal(tmp_path):
    from app.config.models import validate_personal
    assert validate_personal({"period": {"kind": "last_month"}})["period"]["kind"] == "last_month"
    assert validate_personal({})["period"]["kind"] == "this_month"
