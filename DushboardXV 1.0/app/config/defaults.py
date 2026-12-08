"""Настройки по умолчанию: вкладки завода на реальных таблицах заказчика.

Адреса ячеек взяты из самих книг (ATL — переработки, DEV — учёт устройств, REP — отчётность ЗРУ),
поэтому при первом запуске дашборд сразу показывает настоящие цифры.
"""
from .models import DEFAULT_SECTION, DEFAULT_TOTAL, TOTAL_SECTION_ID, validate_config

_G = "https://docs.google.com/spreadsheets/d/"

# Таблицы, которые дал заказчик (ссылки внесены сразу; адреса ячеек настраиваются в программе)
PRESET_SOURCES = [
    {"id": "src_overtime", "name": "Переработки Алтей-01", "type": "sheets", "rule": {"mode": "latest"},
     "url": _G + "1B7W1DkHMbyWvfogQXeX4HHuuhvsQkJdM9YD7nu98CjI/edit?gid=845368908"},
    {"id": "src_devices", "name": "Учёт устройств, ЗРУ, брак", "type": "sheets", "rule": {"mode": "latest"},
     "url": _G + "1wtexjZxgNFdR1LnQ0dlAqyOAY-rAHMuS6zwq3oOCwSg/edit?gid=2090846625"},
    {"id": "src_repair", "name": "Отчётность ЗРУ устройств", "type": "sheets",
     "rule": {"mode": "fixed", "name": "Лист1"},
     "url": _G + "19KjwDCtI0mg_snZMDcLXxGI7GYatBkMxE7cflxTD3P0/edit?gid=0"},
]


def _sheet(name: str) -> dict:
    """Правило «конкретный лист по названию»."""
    return {"mode": "fixed", "name": name}


WEEK_RULE = {"mode": "latest"}                       # самый свежий лист-неделя по дате в названии


# ---------- показатели: адреса как в настоящих книгах ----------
PRESET_INDICATORS = [
    # ЗРУ: лист ищется по названию; шапка на строке 7, устройства ниже
    {"id": "ind_zru", "name": "ЗРУ: список устройств", "source": "src_devices", "type": "table", "range": "F7:I25",
     "rule": {"mode": "contains", "text": "ЗРУ", "from": "end"}},

    # --- план и факт (лист «данные») ---
    {"id": "ind_year", "name": "Выпущено за год", "source": "src_devices", "type": "value", "unit": "шт.",
     "rule": _sheet("данные"), "range": "A2", "caption": "за год"},
    {"id": "ind_month", "name": "Выпущено за месяц", "source": "src_devices", "type": "value", "unit": "шт.",
     "rule": _sheet("данные"), "range": "B2", "caption": "за месяц"},
    {"id": "ind_eff_dept", "name": "Эффективность отдела", "source": "src_devices", "type": "value", "unit": "%",
     "rule": _sheet("данные"), "range": "E2", "digits": 1, "caption": "отдел"},
    {"id": "ind_pf_month", "name": "План и факт месяца", "source": "src_devices", "type": "planfact", "unit": "шт.",
     "rule": _sheet("данные"), "plan": "I2", "fact": "J2", "label": "Месяц"},
    {"id": "ind_pf_week", "name": "План и факт недели", "source": "src_devices", "type": "planfact", "unit": "шт.",
     "rule": WEEK_RULE, "plan": "N43", "fact": "O43", "label": "Неделя"},
    {"id": "ind_week_series", "name": "Собрано по неделям", "source": "src_devices", "type": "sheets_series",
     "unit": "шт.", "range": "O4", "agg": "first", "cumulative": False, "label_mode": "dates",
     "group": "week", "fill_weeks": False, "fact_name": "Собрано",
     "plan": {"on": True, "mode": "value", "value": 100, "name": "Норма"}},
    {"id": "ind_stages", "name": "Этапы сборки", "source": "src_devices", "type": "pairs", "unit": "шт.",
     "rule": WEEK_RULE, "labels": "O5,R5,U5,Y5", "values": "O43,R43,U43,Y43"},
    {"id": "ind_mods", "name": "Выпуск по типам", "source": "src_devices", "type": "counts", "unit": "шт.",
     "rule": WEEK_RULE, "values": "O6:O42", "labels": "C6:C42", "value_name": "Собрано", "sort": "desc", "top": 12},

    # --- качество и брак ---
    {"id": "ind_fpy", "name": "FPY", "source": "src_devices", "type": "value", "unit": "%",
     "rule": _sheet("данные качество и брак"), "range": "I2", "total": "A2", "defects": "B2", "digits": 2,
     "caption": "брак за месяц"},
    {"id": "ind_scrap_pct", "name": "Брак за месяц", "source": "src_devices", "type": "value", "unit": "%",
     "rule": _sheet("данные качество и брак"), "range": "I2", "digits": 2, "caption": "за месяц"},
    {"id": "ind_scrap_cnt", "name": "Забраковано за месяц", "source": "src_devices", "type": "value", "unit": "шт.",
     "rule": _sheet("данные качество и брак"), "range": "B2", "caption": "за месяц"},
    {"id": "ind_scrap_line", "name": "Брак по месяцам", "source": "src_devices", "type": "series", "unit": "%",
     "rule": _sheet("данные качество и брак"), "labels": "D2:D13",
     "series": [{"name": "Брак, %", "range": "C2:C13", "color": "peach", "dashed": False, "area": True}]},
    {"id": "ind_scrap_bars", "name": "Причины брака", "source": "src_devices", "type": "pairs", "unit": "шт.",
     "rule": _sheet("данные качество и брак"), "labels": "E2:E23", "values": "F2:F23",
     "value_name": "Шт.", "skip_zero": True, "sort": "desc"},

    # --- сотрудники (лист месяца в «Переработках») ---
    {"id": "ind_attend", "name": "Явка отдела", "source": "src_overtime", "type": "value", "unit": "%",
     "range": "BQ3:BQ35", "agg": "avg", "digits": 1, "caption": "явка"},
    {"id": "ind_rest", "name": "Остаток часов", "source": "src_overtime", "type": "value", "unit": "ч",
     "range": "BN3:BN35", "agg": "sum", "digits": 0, "caption": "на конец месяца"},
    {"id": "ind_ot15", "name": "Переработки X1.5", "source": "src_overtime", "type": "value", "unit": "ч",
     "range": "BO3:BO35", "agg": "sum_pos", "digits": 0},
    {"id": "ind_ot2", "name": "Переработки X2", "source": "src_overtime", "type": "value", "unit": "ч",
     "range": "BP3:BP35", "agg": "sum_pos", "digits": 0},
    {"id": "ind_ot_total", "name": "Переработки, ч", "source": "", "type": "calc", "unit": "ч", "digits": 0,
     "formula": "x15 + x2", "caption": "всего",
     "vars": [{"name": "x15", "indicator": "ind_ot15"}, {"name": "x2", "indicator": "ind_ot2"}]},
    {"id": "ind_emp_eff", "name": "Эффективность сотрудника", "source": "src_overtime", "type": "pairs", "unit": "%",
     "labels": "B3:B35", "values": "BS3:BS35", "sort": "desc", "value_name": "Эффективность"},
    {"id": "ind_rating", "name": "Рейтинг сотрудника", "source": "src_overtime", "type": "pairs", "unit": "%",
     "labels": "B3:B35", "values": "BU3:BU35", "sort": "desc", "value_name": "Рейтинг"},
    {"id": "ind_training", "name": "Прогресс обучения", "source": "src_overtime", "type": "pairs", "unit": "%",
     "labels": "B3:B35", "values": "BT3:BT35", "sort": "desc", "value_name": "Обучение"},

    # --- ремонт ---
    {"id": "ind_rep_queue", "name": "Блоков в ремонте", "source": "src_repair", "type": "value", "unit": "шт.",
     "range": "B2", "caption": "ЗРУ"},
    {"id": "ind_rep_fixed", "name": "Отремонтировано", "source": "src_repair", "type": "value", "unit": "шт.",
     "range": "F2", "caption": "ЗРУ"},
    {"id": "ind_rep_work", "name": "Ремонт на участке", "source": "src_devices", "type": "pairs", "unit": "шт.",
     "rule": _sheet("Лист10"), "labels": "F9:F25", "values": "H9:H25", "value_name": "В ремонте"},
    {"id": "ind_rep_done", "name": "Отремонтировано на участке", "source": "src_devices", "type": "pairs",
     "unit": "шт.", "rule": _sheet("Лист10"), "labels": "F9:F25", "values": "I9:I25", "value_name": "Готово"},
    {"id": "ind_rep_versions", "name": "Ремонт по версиям", "source": "src_devices", "type": "pairs", "unit": "шт.",
     "rule": _sheet("ремонт"), "labels": "A2:A19", "values": "O2:O19", "value_name": "В работе"},
]


# ---------- виджеты ----------
def _w(wid, wtype, title, x, y, w, h, metric, accent=None, **params):
    """Виджет на тестовых данных (демо-разделы)."""
    d = {"id": wid, "type": wtype, "title": title, "source": "demo",
         "query": {"metric": metric}, "params": params, "x": x, "y": y, "w": w, "h": h}
    if accent:
        d["style"] = {"accent": accent}
    return d


def _iw(wid, wtype, title, x, y, w, h, indicator, source, accent=None, **params):
    """Виджет на реальном показателе из таблицы."""
    d = {"id": wid, "type": wtype, "title": title, "source": source,
         "query": {"indicator": indicator}, "params": params, "x": x, "y": y, "w": w, "h": h}
    if accent:
        d["style"] = {"accent": accent}
    return d


DEV = "src_devices"
ATL = "src_overtime"
REP = "src_repair"


def prod_tab() -> dict:
    """План и факт: цифры, цилиндры месяца и недели, график по неделям, этапы, выпуск по типам."""
    return {"id": "prod", "section": DEFAULT_SECTION["id"], "title": "План и факт", "rows": 30, "cols": 12, "widgets": [
        _iw("pf_year", "kpi", "Выпущено за год", 0, 0, 3, 4, "ind_year", DEV, "lav"),
        _iw("pf_month", "kpi", "Выпущено за месяц", 3, 0, 3, 4, "ind_month", DEV, "blue"),
        _iw("pf_eff", "eff", "Эффективность отдела", 6, 0, 3, 6, "ind_eff_dept", DEV, "peach"),
        _iw("pf_vbar_m", "vbar", "План месяца", 0, 4, 3, 9, "ind_pf_month", DEV, "blue"),
        _iw("pf_vbar_w", "vbar", "План недели", 3, 4, 3, 9, "ind_pf_week", DEV, "mint"),
        _iw("pf_line", "line", "Собрано по неделям", 6, 6, 6, 10, "ind_week_series", DEV),
        _iw("pf_mods", "hbars", "Выпуск по типам", 0, 13, 6, 11, "ind_mods", DEV, "blue"),
        _iw("pf_stages", "stages", "Где сейчас устройства", 6, 16, 6, 8, "ind_stages", DEV),
    ]}


def quality_tab() -> dict:
    """Качество: FPY, брак за месяц и динамика брака по месяцам."""
    return {"id": "quality", "section": DEFAULT_SECTION["id"], "title": "Качество и брак", "rows": 22, "cols": 12, "widgets": [
        _iw("q_fpy", "fpy", "FPY, % годных", 0, 0, 4, 6, "ind_fpy", DEV),
        _iw("q_scrap", "kpi", "Брак за месяц", 4, 0, 4, 4, "ind_scrap_pct", DEV, "peach"),
        _iw("q_defects", "kpi", "Забраковано, шт.", 8, 0, 4, 4, "ind_scrap_cnt", DEV, "lav"),
        _iw("q_line", "line", "Брак по месяцам", 0, 6, 7, 14, "ind_scrap_line", DEV),
        _iw("q_bars", "bars", "Причины брака", 7, 6, 5, 14, "ind_scrap_bars", DEV, "peach"),
    ]}


def staff_tab() -> dict:
    """Сотрудники: явка, переработки и три рейтинга из листа месяца."""
    return {"id": "staff", "section": DEFAULT_SECTION["id"], "title": "Сотрудники", "rows": 22, "cols": 12, "widgets": [
        _iw("s_attend", "kpi", "% явки", 0, 0, 3, 4, "ind_attend", ATL, "mint"),
        _iw("s_ot", "kpi", "Переработки, ч", 3, 0, 3, 4, "ind_ot_total", ATL, "blue"),
        _iw("s_rest", "kpi", "Остаток часов", 6, 0, 3, 4, "ind_rest", ATL, "lav"),
        _iw("s_eff", "kpi", "Эффективность отдела", 9, 0, 3, 4, "ind_eff_dept", DEV, "peach"),
        _iw("s_bars_eff", "bars", "Эффективность сотрудника", 0, 4, 4, 16, "ind_emp_eff", ATL, "mint"),
        _iw("s_bars_rating", "bars", "Рейтинг сотрудника", 4, 4, 4, 16, "ind_rating", ATL, "lav"),
        _iw("s_bars_training", "bars", "Прогресс обучения", 8, 4, 4, 16, "ind_training", ATL, "blue"),
    ]}


def repair_tab() -> dict:
    """Ремонт: сколько блоков в работе и что отремонтировано."""
    return {"id": "repair", "section": DEFAULT_SECTION["id"], "title": "Ремонт", "rows": 28, "cols": 12, "widgets": [
        _iw("r_work", "kpi", "Блоков в ремонте", 0, 0, 3, 4, "ind_rep_queue", REP, "peach"),
        _iw("r_fixed", "kpi", "Отремонтировано", 3, 0, 3, 4, "ind_rep_fixed", REP, "mint"),
        _iw("r_hb_work", "hbars", "Ремонт на участке", 0, 4, 6, 12, "ind_rep_work", DEV),
        _iw("r_hb_done", "hbars", "Отремонтировано на участке", 6, 4, 6, 12, "ind_rep_done", DEV, "mint"),
        _iw("r_bars", "bars", "Ремонт по версиям", 0, 16, 12, 10, "ind_rep_versions", DEV, "blue"),
    ]}


def zru_tab() -> dict:
    return {"id": "zru", "section": DEFAULT_SECTION["id"], "title": "ЗРУ", "rows": 24, "widgets": [
        {"id": "zru_table", "type": "table", "title": "Устройства в ЗРУ", "source": DEV,
         "query": {"indicator": "ind_zru"}, "params": {}, "x": 0, "y": 0, "w": 12, "h": 20}]}


def key_tab() -> dict:
    """Вкладка «Ключевые показатели» на тестовых данных: пример того, как выглядели прежние виджеты."""
    return {"id": "key", "section": DEFAULT_SECTION["id"], "title": "Ключевые показатели", "rows": 24, "cols": 12, "widgets": [
        _w("key_year", "kpi", "Выпущено устройств за год", 0, 0, 3, 4, "done_year", "lav"),
        _w("key_month", "kpi", "Выпущено устройств за месяц", 3, 0, 3, 4, "done_month", "blue"),
        _w("key_eff", "gauge", "Эффективность отдела", 6, 0, 6, 8, "dept_eff_g"),
        _w("key_week", "pbar", "Выполнение плана недели", 0, 4, 6, 4, "plan_week_pct"),
        _w("key_line", "line", "Прогресс выполнения плана месяца", 0, 8, 12, 10, "plan_fact_month"),
        _w("key_cols", "columns", "Сдано по конфигурациям", 0, 18, 12, 6, "by_config", categories=["НЗИ", "Долг"]),
    ]}


def total_tab() -> dict:
    """Сводка «Производство» (сумма включённых участков). Пока участок один, цифры те же."""
    return {"id": "total_main", "section": TOTAL_SECTION_ID, "title": "Сводка", "rows": 24, "widgets": [
        _w("all_kpi_week", "kpi", "Сдано за неделю", 0, 0, 3, 4, "done_week", "mint"),
        _w("all_kpi_month", "kpi", "Сдано за месяц", 3, 0, 3, 4, "done_month", "blue"),
        _w("all_kpi_year", "kpi", "Сдано за год", 6, 0, 3, 4, "done_year", "lav"),
        _w("all_kpi_wip", "kpi", "Сейчас в работе", 9, 0, 3, 4, "wip", "peach"),
        _w("all_plan", "progress", "Выполнение плана", 0, 4, 5, 6, "plan_progress"),
        _w("all_line", "line", "План и факт по неделям", 5, 4, 7, 10, "plan_fact"),
    ]}


# Наборы виджетов прежних версий: если админ их не менял, при обновлении вкладка переезжает на реальные данные
_OLD_STAFF_IDS = {"kpi_staff", "kpi_attend", "kpi_overtime", "table_staff"}
_DEMO_PROD_IDS = {"kpi_week", "kpi_month", "kpi_year", "kpi_wip", "plan_progress", "stages", "line_plan_fact", "bars_cfg"}
_DEMO_QUALITY_IDS = {"kpi_scrap_pct", "kpi_scrap_cnt", "kpi_scrap_year", "line_scrap", "bars_scrap"}
_DEMO_STAFF_IDS = {"kpi_staff_total", "kpi_staff_avail", "kpi_staff_need", "kpi_dept_eff", "kpi_attend",
                   "kpi_overtime", "kpi_absence", "bars_reasons", "bars_rating", "bars_emp_eff", "bars_training"}


def upgrade_config(raw: dict) -> dict:
    """Переносит сохранённые настройки на новую схему, ничего не теряя без нужды."""
    if not isinstance(raw, dict):
        return raw
    if raw.get("schema", 1) < 3:                 # 0.3: появился пункт «Производство» (сумма участков)
        secs = raw.get("sections") or []
        if not any(isinstance(x, dict) and x.get("kind") == "total" for x in secs):
            plain = [x.get("id") for x in secs if isinstance(x, dict) and x.get("id")] or [DEFAULT_SECTION["id"]]
            raw["sections"] = [dict(DEFAULT_TOTAL, include=plain)] + (secs or [dict(DEFAULT_SECTION)])
            raw.setdefault("tabs", []).insert(0, total_tab())
    if raw.get("schema", 1) < 4:                 # 0.4: таблицы с данными, показатели, вкладка ЗРУ
        have = {str(x.get("url", "")).split("/d/")[-1].split("/")[0] for x in raw.get("sources") or [] if isinstance(x, dict)}
        srcs = raw.setdefault("sources", [])
        for p in PRESET_SOURCES:
            if p["url"].split("/d/")[-1].split("/")[0] not in have:
                srcs.append(dict(p))
        raw.setdefault("indicators", [dict(i) for i in PRESET_INDICATORS])
        if not any(isinstance(t, dict) and t.get("id") == "zru" for t in raw.get("tabs") or []):
            raw.setdefault("tabs", []).append(zru_tab())
    if raw.get("schema", 1) < 5:                 # 0.6: вкладка «Ключевые показатели» с новыми виджетами
        if not any(isinstance(t, dict) and t.get("id") == "key" for t in raw.get("tabs") or []):
            secs = [x.get("id") for x in raw.get("sections") or [] if isinstance(x, dict)]
            if DEFAULT_SECTION["id"] in secs or not secs:
                raw.setdefault("tabs", []).append(key_tab())
    if raw.get("schema", 1) < 6:                 # 0.7: вкладки на реальных таблицах + ремонт
        have = {i.get("id") for i in raw.get("indicators") or [] if isinstance(i, dict)}
        inds = raw.setdefault("indicators", [])
        inds += [dict(i) for i in PRESET_INDICATORS if i["id"] not in have]
        tabs = raw.setdefault("tabs", [])
        for old_ids, new in ((_DEMO_PROD_IDS, prod_tab()), (_DEMO_QUALITY_IDS, quality_tab()), (_DEMO_STAFF_IDS, staff_tab())):
            for k, t in enumerate(tabs):
                if not isinstance(t, dict) or t.get("id") != new["id"]:
                    continue
                if {w.get("id") for w in t.get("widgets") or []} == old_ids:
                    tabs[k] = dict(new, section=t.get("section") or new["section"])
        if not any(isinstance(t, dict) and t.get("id") == "repair" for t in tabs):
            tabs.append(repair_tab())
    if raw.get("schema", 1) >= 2:
        for s in raw.get("sources") or []:          # gid=0 у отчёта ЗРУ: надёжнее искать лист по названию
            r = s.get("rule") if isinstance(s, dict) and s.get("id") == "src_repair" else None
            if isinstance(r, dict) and r.get("mode") == "fixed" and not r.get("name") and r.get("gid") in (0, None):
                r["name"], r["gid"] = "Лист1", None
        return raw
    for t in raw.get("tabs") or []:
        if not isinstance(t, dict) or t.get("id") != "staff":
            continue
        if t.get("title") == "Персонал":
            t["title"] = "Сотрудники"
        ids = {w.get("id") for w in t.get("widgets") or [] if isinstance(w, dict)}
        if ids == _OLD_STAFF_IDS:           # админ ничего там не менял: берём новый набор виджетов
            t["widgets"] = staff_tab()["widgets"]
    return raw


def default_config() -> dict:
    return validate_config({
        "revision": 1,
        "sources": [{"id": "demo", "name": "Тестовые данные", "type": "demo", "url": "", "options": {}}]
        + [dict(p) for p in PRESET_SOURCES],
        "indicators": [dict(i) for i in PRESET_INDICATORS],
        "sections": [dict(DEFAULT_TOTAL), dict(DEFAULT_SECTION)],
        "tabs": [total_tab()] + [dict(t, section=DEFAULT_SECTION["id"])
                                 for t in (prod_tab(), quality_tab(), staff_tab(), repair_tab(), zru_tab(), key_tab())],
        "theme": {"mode": "dark", "palette": {}},
    })
