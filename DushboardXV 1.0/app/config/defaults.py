"""Настройки по умолчанию: три вкладки как на макете, на тестовых данных."""
from .models import DEFAULT_SECTION, DEFAULT_TOTAL, TOTAL_SECTION_ID, validate_config


def _w(wid, wtype, title, x, y, w, h, metric, accent=None, **params):
    d = {"id": wid, "type": wtype, "title": title, "source": "demo",
         "query": {"metric": metric}, "params": params, "x": x, "y": y, "w": w, "h": h}
    if accent:
        d["style"] = {"accent": accent}
    return d


def staff_widgets() -> list:
    """Вкладка «Сотрудники»: показатели в том порядке, как их попросил заказчик."""
    return [
        _w("kpi_staff_total", "kpi", "Общее количество сотрудников", 0, 0, 4, 4, "staff_total", "blue"),
        _w("kpi_staff_avail", "kpi", "Доступно сотрудников на текущей неделе", 4, 0, 4, 4, "staff_available", "mint"),
        _w("kpi_staff_need", "kpi", "Требуется сотрудников на текущей неделе", 8, 0, 4, 4, "staff_required", "lav"),
        _w("kpi_dept_eff", "kpi", "Эффективность отдела, %", 0, 4, 3, 4, "dept_eff", "peach"),
        _w("kpi_attend", "kpi", "% явки", 3, 4, 3, 4, "attendance", "mint"),
        _w("kpi_overtime", "kpi", "Переработки, ч", 6, 4, 3, 4, "overtime", "blue"),
        _w("kpi_absence", "kpi", "% отсутствий", 9, 4, 3, 4, "absence_pct", "lav"),
        _w("bars_reasons", "bars", "Причины отсутствия", 0, 8, 4, 7, "absence_reasons", "peach"),
        _w("bars_rating", "bars", "Рейтинг сотрудника, %", 0, 15, 4, 13, "rating", "lav"),
        _w("bars_emp_eff", "bars", "Эффективность сотрудника, %", 4, 8, 4, 20, "employee_eff", "mint"),
        _w("bars_training", "bars", "Прогресс обучения, %", 8, 8, 4, 20, "training", "blue"),
    ]


# Таблицы с данными, которые дал заказчик (ссылки внесены сразу; адреса ячеек настраиваются в программе)
_G = "https://docs.google.com/spreadsheets/d/"
PRESET_SOURCES = [
    {"id": "src_overtime", "name": "Переработки Алтей-01", "type": "sheets", "rule": {"mode": "latest"},
     "url": _G + "1B7W1DkHMbyWvfogQXeX4HHuuhvsQkJdM9YD7nu98CjI/edit?gid=845368908"},
    {"id": "src_devices", "name": "Учёт устройств, ЗРУ, брак", "type": "sheets", "rule": {"mode": "latest"},
     "url": _G + "1wtexjZxgNFdR1LnQ0dlAqyOAY-rAHMuS6zwq3oOCwSg/edit?gid=2090846625"},
    {"id": "src_repair", "name": "Ремонт блоков", "type": "sheets", "rule": {"mode": "fixed", "gid": 0},
     "url": _G + "19KjwDCtI0mg_snZMDcLXxGI7GYatBkMxE7cflxTD3P0/edit?gid=0"},
]
PRESET_INDICATORS = [
    # лист «ЗРУ» ищется по названию; диапазон таблицы указывается в окне показателя (кнопка «Выбрать на листе»)
    {"id": "ind_zru", "name": "ЗРУ: список устройств", "source": "src_devices", "type": "table", "range": "",
     "rule": {"mode": "contains", "text": "ЗРУ", "from": "end"}},
]


def zru_tab() -> dict:
    return {"id": "zru", "section": DEFAULT_SECTION["id"], "title": "ЗРУ", "rows": 24, "widgets": [
        {"id": "zru_table", "type": "table", "title": "Устройства в ЗРУ", "source": "src_devices",
         "query": {"indicator": "ind_zru"}, "params": {}, "x": 0, "y": 0, "w": 12, "h": 20}]}


def key_tab() -> dict:
    """Вкладка «Ключевые показатели»: пять виджетов из списка заказчика на тестовых данных.
    Чтобы показать настоящие цифры, откройте настройку виджета и выберите показатель из таблицы."""
    return {"id": "key", "section": DEFAULT_SECTION["id"], "title": "Ключевые показатели", "rows": 24, "cols": 12, "widgets": [
        _w("key_year", "kpi", "Выпущено устройств за год", 0, 0, 3, 4, "done_year", "lav"),
        _w("key_month", "kpi", "Выпущено устройств за месяц", 3, 0, 3, 4, "done_month", "blue"),
        _w("key_eff", "gauge", "Эффективность отдела", 6, 0, 6, 8, "dept_eff_g"),
        _w("key_week", "pbar", "Выполнение плана недели", 0, 4, 6, 4, "plan_week_pct"),
        _w("key_line", "line", "Прогресс выполнения плана месяца", 0, 8, 12, 10, "plan_fact_month"),
        _w("key_cols", "columns", "Сдано по конфигурациям", 0, 18, 12, 6, "by_config", categories=["НЗИ", "Долг"]),
    ]}


_OLD_STAFF_IDS = {"kpi_staff", "kpi_attend", "kpi_overtime", "table_staff"}


def upgrade_config(raw: dict) -> dict:
    """Переносит настройки, сохранённые версией 0.1, на новую схему (ничего не теряя без нужды)."""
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
    if raw.get("schema", 1) >= 2:
        return raw
    for t in raw.get("tabs") or []:
        if not isinstance(t, dict) or t.get("id") != "staff":
            continue
        if t.get("title") == "Персонал":
            t["title"] = "Сотрудники"
        ids = {w.get("id") for w in t.get("widgets") or [] if isinstance(w, dict)}
        if ids == _OLD_STAFF_IDS:           # админ ничего там не менял: берём новый набор виджетов
            t["widgets"] = staff_widgets()
    return raw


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


def default_config() -> dict:
    prod = {
        "id": "prod", "title": "Производство план/факт", "rows": 24, "widgets": [
            _w("kpi_week", "kpi", "Сдано за неделю", 0, 0, 3, 4, "done_week", "mint"),
            _w("kpi_month", "kpi", "Сдано за месяц", 3, 0, 3, 4, "done_month", "blue"),
            _w("kpi_year", "kpi", "Сдано за год", 6, 0, 3, 4, "done_year", "lav"),
            _w("kpi_wip", "kpi", "Сейчас в работе", 9, 0, 3, 4, "wip", "peach"),
            _w("plan_progress", "progress", "Выполнение плана", 0, 4, 5, 6, "plan_progress"),
            _w("stages", "stages", "Где сейчас устройства", 0, 10, 5, 14, "stages"),
            _w("line_plan_fact", "line", "План и факт по неделям", 5, 4, 7, 10, "plan_fact"),
            _w("bars_cfg", "bars", "Сдано по конфигурациям · ноябрь", 5, 14, 7, 10, "by_config",
               categories=["НЗИ", "Долг"]),
        ]}
    quality = {
        "id": "quality", "title": "Качество и брак", "rows": 24, "widgets": [
            _w("kpi_scrap_pct", "kpi", "Брак за месяц", 0, 0, 4, 4, "scrap_month", "peach"),
            _w("kpi_scrap_cnt", "kpi", "Забраковано за месяц", 4, 0, 4, 4, "scrap_count", "lav"),
            _w("kpi_scrap_year", "kpi", "Брак за год", 8, 0, 4, 4, "scrap_year", "blue"),
            _w("line_scrap", "line", "Динамика брака по месяцам", 0, 4, 7, 20, "scrap_dynamic"),
            _w("bars_scrap", "bars", "Причины брака", 7, 4, 5, 20, "scrap_pareto"),
        ]}
    staff = {"id": "staff", "title": "Сотрудники", "rows": 28, "widgets": staff_widgets()}
    return validate_config({
        "revision": 1,
        "sources": [{"id": "demo", "name": "Тестовые данные", "type": "demo", "url": "", "options": {}}]
        + [dict(p) for p in PRESET_SOURCES],
        "indicators": [dict(i) for i in PRESET_INDICATORS],
        "sections": [dict(DEFAULT_TOTAL), dict(DEFAULT_SECTION)],
        "tabs": [total_tab()] + [dict(t, section=DEFAULT_SECTION["id"]) for t in (prod, quality, staff, zru_tab(), key_tab())],
        "theme": {"mode": "dark", "palette": {}},
    })
