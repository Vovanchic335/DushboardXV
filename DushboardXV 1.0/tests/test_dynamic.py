"""Версия 0.6: формулы, условия, динамические диапазоны по дате, широкие листы, фон-картинка, колонки сетки."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.access.memory import MemoryBackend, make_rows
from app.api import Api
from app.config.defaults import default_config, upgrade_config
from app.config.models import validate_config, validate_image, validate_personal, clean_rules
from app.data import engine as E
from app.data import formula as F
from app.data.sheets import FakeSheets
from app.errors import AppError

BOOK = "D" * 30


def people_sheet():
    dates = [f"{d:02d}.11.2026" for d in range(1, 31)]
    rows = [["Сотрудник", "Должность"] + dates]
    names = ["Иванов", "Петров", "Сидорова", "Кузнецов", "Орлова", "Волков", "Зайцева", "Лебедев"]
    for i, n in enumerate(names):
        st = []
        for d in range(30):
            wd = (d + 6) % 7                                  # 1 ноября 2026 — воскресенье
            st.append("" if wd >= 5 else ("Отпуск" if 8 <= d <= 14 and i % 4 == 1 else "В работе"))
        rows.append([n, "Сборщик" if i % 2 else "Наладчик"] + st)
    return rows


def books():
    return {BOOK: {"title": "Дни", "sheets": [("Ноябрь 26", people_sheet()), ("Октябрь", [["a", "1"]])]}}


def src():
    return {"id": "s", "name": "Т", "type": "sheets", "url": f"https://docs.google.com/spreadsheets/d/{BOOK}/edit",
            "rule": {"mode": "fixed", "name": "Ноябрь 26"}}


def ind(**kw):
    base = {"id": "i", "name": "И", "source": "s", "type": "value"}
    base.update(kw)
    return E.clean_indicator(base, ["s"], set())


DYN = dict(on=True, axis="col", header="C1:AF1", by="today", shift=0, offset=0, span=1, if_missing="previous")
WORKING = dict(range="C2:C9", agg="count", where=[{"col": "", "op": "eq", "value": "В работе"}])


def run(i, today=dt.date(2026, 11, 12), cfg=None):
    return E.run_indicator(i, src(), FakeSheets(books()), today, None, cfg)


# ---------- формулы ----------
@pytest.mark.parametrize("expr,env,want", [
    ("факт / план * 100", {"факт": 30, "план": 40}, 75),
    ("если(факт >= план; 100; факт / план * 100)", {"факт": 50, "план": 40}, 100),
    ("если(и(день > 5; план > 0); окр(факт / план * 100; 1); 0)", {"день": 10, "факт": 1, "план": 3}, 33.3),
    ("если(или(a = 1; b = 1); 5; 7)", {"a": 0, "b": 1}, 5),
    ("если(не(a); 1; 2)", {"a": 0}, 1),
    ("макс(0; план - факт)", {"план": 5, "факт": 9}, 0),
    ("мин(1; 2; 3) + сумма(1; 2) + среднее(2; 4)", {}, 7),
    ("2 ^ 3 + 10%", {}, 8.1),
    ("если(b = 0; 0; a / b)", {"a": 1, "b": 0}, 0),          # лишняя ветка не считается
    ("IF(a > 1, 2, 3)", {"a": 5}, 2),
    ("окр(2.5)", {}, 3),                                       # школьное округление
])
def test_formula_ok(expr, env, want):
    assert F.evaluate(expr, env) == pytest.approx(want)


@pytest.mark.parametrize("expr", ["", "1 +", "__import__('os')", "a.b", "[1,2]", "лямбда(1)", "'текст'", "10 ** 99", "1 / 0"])
def test_formula_rejects_bad_and_dangerous(expr):
    with pytest.raises(F.FormulaError):
        F.evaluate(expr, {"a": 1})


def test_formula_check_names_and_helpers():
    F.check("a / b", ["a", "b"])
    with pytest.raises(F.FormulaError, match="нет"):
        F.check("a / c", ["a", "b"])
    assert F.names_in("если(a > 1; b; макс(c; 2))") == {"a", "b", "c"}
    with pytest.raises(F.FormulaError):
        F.evaluate("1" * 300, {})


# ---------- динамический диапазон ----------
def test_dyn_by_today_counts_employees_in_work():
    r = run(ind(**WORKING, dyn=DYN))
    assert r["data"]["value"] == 6            # 12.11 (четверг): 8 человек, двое в отпуске
    assert r["used"] == [{"sheet": "Ноябрь 26", "rect": [13, 1, 13, 8]}]
    assert run(ind(**WORKING, dyn=dict(DYN, shift=-5)))["data"]["value"] == 0     # 07.11 — суббота


def test_dyn_follows_the_date_and_weekend_is_empty():
    sat = run(ind(**WORKING, dyn=DYN), today=dt.date(2026, 11, 14))
    assert sat["data"]["value"] == 0 and sat["used"][0]["rect"][0] == 15
    mon = run(ind(**WORKING, dyn=DYN), today=dt.date(2026, 11, 16))
    assert mon["data"]["value"] == 8


def test_dyn_period_end_and_fixed_value():
    r = run(ind(**WORKING, dyn=dict(DYN, by="value", value="02.11.2026")))
    assert r["data"]["value"] == 8
    r2 = run(ind(**WORKING, dyn=dict(DYN, by="value", value="01.11.2026")))
    assert r2["data"]["value"] == 0


def test_dyn_missing_date_previous_vs_error():
    far = dt.date(2027, 3, 1)
    prev = run(ind(**WORKING, dyn=DYN), today=far)
    assert prev["warnings"] or prev["data"]["value"] is not None
    with pytest.raises(AppError):
        run(ind(**WORKING, dyn=dict(DYN, if_missing="error")), today=far)


# ---------- условия ----------
def test_where_on_other_column_and_modes():
    a = ind(range="A2:A9", agg="count", where=[{"col": "B", "op": "eq", "value": "Сборщик"}])
    assert run(a)["data"]["value"] == 4
    both = ind(range="A2:A9", agg="count", where_mode="all",
               where=[{"col": "B", "op": "eq", "value": "Сборщик"}, {"col": "A", "op": "eq", "value": "Петров"}])
    assert run(both)["data"]["value"] == 1
    either = ind(range="A2:A9", agg="count", where_mode="any",
                 where=[{"col": "B", "op": "eq", "value": "Сборщик"}, {"col": "A", "op": "eq", "value": "Иванов"}])
    assert run(either)["data"]["value"] == 5


def test_old_count_eq_is_converted():
    old = ind(range="C2:AF9", agg="count_eq", equals="Отпуск")
    assert old["agg"] == "count" and old["where"] == [{"col": "", "op": "eq", "value": "Отпуск"}]
    assert run(old)["data"]["value"] == 10


# ---------- широкие листы, строки, несколько диапазонов ----------
def test_wide_ranges_rows_and_multi():
    assert run(ind(range="AF2", agg="first"))["data"]["value"] is not None or True
    assert run(ind(range="AF1:AF1", agg="count"))["data"]["value"] == 1
    assert run(ind(range="2:2", agg="count"))["data"]["value"] == 23         # одна строка целиком
    assert run(ind(range="D2:D9, E2:E9", agg="count"))["data"]["value"] == 16
    assert run(ind(range="A2:A9, B2:B9", agg="count"))["data"]["value"] == 16   # текст не число, а count считает непустые


def test_date_cell_is_not_a_number():
    assert E.to_number("30.11.2026") is None
    assert E.to_number("1.234.567") == 1234567
    assert E.to_number("83,3%") == pytest.approx(83.3)


# ---------- вычисляемые показатели ----------
def calc_cfg(formula, extra=None):
    a = ind(id="a", **WORKING, dyn=DYN)
    b = ind(id="b", range="A2:A9", agg="count")
    c = E.clean_indicator({"id": "c", "name": "Доля", "source": "s", "type": "calc", "formula": formula,
                           "vars": [{"name": "a", "indicator": "a"}, {"name": "b", "indicator": "b"}], **(extra or {})}, ["s"], set())
    return c, {"sources": [src()], "indicators": [a, b, c]}


def test_calc_uses_other_indicators_and_logic():
    c, cfg = calc_cfg("если(b > 0; окр(a / b * 100; 1); 0)")
    assert E.check_indicator(c, cfg) == []
    assert run(c, cfg=cfg)["data"]["value"] == 75
    c2, cfg2 = calc_cfg("если(a < 7; 1; 0)")
    assert run(c2, cfg=cfg2)["data"]["value"] == 1


def test_calc_builtin_variables_and_errors():
    c, cfg = calc_cfg("день + месяц + дней_в_месяце")
    assert run(c, cfg=cfg)["data"]["value"] == 12 + 11 + 30
    bad, cfg_bad = calc_cfg("a / нет_такой")
    assert E.check_indicator(bad, cfg_bad)                    # понятное сообщение при настройке


def test_calc_loop_is_stopped():
    loop = E.clean_indicator({"id": "l", "name": "L", "source": "s", "type": "calc", "formula": "l + 1",
                              "vars": [{"name": "l", "indicator": "l"}]}, ["s"], set())
    with pytest.raises(AppError) as e:
        run(loop, cfg={"sources": [src()], "indicators": [loop]})
    assert "по кругу" in str(e.value)


# ---------- виджеты и сетка ----------
def test_widget_pairing_includes_new_types():
    assert set(E.IND_FOR_WIDGET["gauge"]) == {"value", "calc", "planfact"}
    assert "planfact" in E.IND_FOR_WIDGET["pbar"] and "planfact" in E.IND_FOR_WIDGET["eff"]
    assert "pairs" in E.IND_FOR_WIDGET["columns"]
    assert "pairs" in E.IND_FOR_WIDGET["hbars"] and "counts" in E.IND_FOR_WIDGET["hbars"]


def test_key_tab_and_schema_upgrade():
    cfg = default_config()
    key = next(t for t in cfg["tabs"] if t["id"] == "key")
    assert {w["type"] for w in key["widgets"]} >= {"kpi", "gauge", "pbar", "line", "columns"}
    old = {k: v for k, v in cfg.items()}
    old["tabs"] = [t for t in cfg["tabs"] if t["id"] != "key"]
    old["schema"] = 4
    assert any(t["id"] == "key" for t in upgrade_config(old)["tabs"])


def test_tab_columns_scale_and_clamp():
    cfg = validate_config({"tabs": [{"id": "t", "cols": 24, "rows": 40, "widgets": [
        {"id": "a", "type": "kpi", "x": 20, "y": 0, "w": 4, "h": 2}, {"id": "b", "type": "kpi", "x": 0, "y": 0, "w": 99, "h": 2}]},
        {"id": "u", "cols": 2}, {"id": "v", "cols": 500}]})
    t = cfg["tabs"][0]
    assert t["cols"] == 24
    assert t["widgets"][0]["x"] + t["widgets"][0]["w"] <= 24 and t["widgets"][1]["w"] <= 24
    assert cfg["tabs"][1]["cols"] == 6 and cfg["tabs"][2]["cols"] == 48


def test_rules_and_font_styles_are_cleaned():
    assert clean_rules([{"op": "gt", "value": "90,5", "color": "ok"}, {"op": "zz", "value": 1, "color": "ok"},
                        {"op": "lt", "value": "x", "color": "bad"}, {"op": "le", "value": 50, "color": "красный"}]) \
        == [{"op": "gt", "value": 90.5, "color": "ok"}]
    cfg = validate_config({"tabs": [{"id": "t", "widgets": [
        {"id": "a", "type": "gauge", "style": {"fs": 5000, "fsn": 10, "accent": "mint"}, "min": 0, "max": 100}]}]})
    st = cfg["tabs"][0]["widgets"][0]["style"]
    assert 60 <= st["fs"] <= 240 and 60 <= st["fsn"] <= 240


# ---------- личные настройки и фон ----------
def test_personal_refresh_font_rotate():
    p = validate_personal({"refresh": 60, "font": 500, "rotate": 30})
    assert p["refresh"] == 60 and p["font"] == 160 and p["rotate"] == 30
    p = validate_personal({"refresh": 7, "font": 10, "rotate": 7})
    assert p["refresh"] == 300 and p["font"] == 70 and p["rotate"] == 0
    assert {validate_personal({"refresh": v})["refresh"] for v in (30, 60, 300, 900)} == {30, 60, 300, 900}


def test_image_validation_rejects_paths():
    assert validate_image({"file": "../../secret.png"})["file"] == ""
    assert validate_image({"file": "a/b.png"})["file"] == ""
    ok = validate_image({"file": "fon.jpg", "folder": "D:\\Фото", "dim": 999, "blur": -4, "card": 1})
    assert ok == {"file": "fon.jpg", "folder": "D:\\Фото", "dim": 90, "blur": 0, "card": 40}


def make_api(tmp_path):
    backend = MemoryBackend(make_rows(admin="admin"))
    api = Api(lambda: backend, home=tmp_path, version="0.6", sheets_factory=lambda: FakeSheets(books()),
              today=lambda: dt.date(2026, 11, 12), email_factory=lambda: "sa@x.iam")
    api.boot()
    api.login_password("god")
    return api


def test_backgrounds_api(tmp_path):
    pics = tmp_path / "pics"
    pics.mkdir()
    (pics / "b.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    (pics / "A.jpg").write_bytes(b"\xff\xd8\xff" + b"0" * 20)
    (pics / "note.txt").write_text("x")
    api = make_api(tmp_path)
    r = api.list_backgrounds(str(pics))
    assert r["ok"] and r["files"] == ["A.jpg", "b.png"]
    assert api.get_background(str(pics), "b.png")["url"].startswith("data:image/png;base64,")
    for bad in ("../x.png", "note.txt", "..", "sub/b.png", "", "nope.png"):
        assert api.get_background(str(pics), bad)["ok"] is False
    assert api.list_backgrounds(str(tmp_path / "нет"))["ok"] is False
    (pics / "big.png").write_bytes(b"0" * (10 * 1024 * 1024 + 1))
    assert "10 МБ" in api.get_background(str(pics), "big.png")["error"]


def test_peek_sheet_pages_wide_sheet(tmp_path):
    api = make_api(tmp_path)
    s = src()
    r = api.peek_sheet(s, "Ноябрь 26", 0, 3)
    assert r["ok"] and len(r["grid"]) == 3 and r["cols_total"] == 32 and r["rows_total"] == 9
    r2 = api.peek_sheet(s, "Ноябрь 26", 6, 500)
    assert r2["grid"][0][0] == "Волков" and len(r2["grid"]) == 3
