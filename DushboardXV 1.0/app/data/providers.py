"""Поставщики данных для виджетов.

Каждый тип источника (см. SOURCE_TYPES) получит свой поставщик. Пока работает только «demo»:
тестовые данные в том виде, в каком их потом будут отдавать настоящие таблицы.

Формат ответа зависит от типа виджета:
  kpi      {"value": 118, "unit": "шт.", "caption": "9–13 ноября"}
  progress {"rows": [{"label": "План месяца", "value": 412, "total": 700}, ...]}
  stages   {"stages": [{"name": "Собрано", "count": 36}, ...]}
  line     {"labels": [...], "series": [{"name", "values", "color", "dashed", "area"}]}
  bars     {"categories": ["НЗИ", "Долг", ...], "rows": [{"label", "values": {"НЗИ": 61}}],
            "unit": "%" (необязательно), "max": 100 (необязательно: полная длина полосы)}
  table    {"columns": [...], "rows": [[...], ...]}
"""
from __future__ import annotations


class ProviderNotReady(Exception):
    """Источник этого типа ещё не подключён."""


METRICS = {
    "kpi": {
        "done_week": "Сдано за неделю", "done_month": "Сдано за месяц", "done_year": "Сдано за год",
        "wip": "Сейчас в работе", "scrap_month": "Брак за месяц, %", "scrap_count": "Забраковано за месяц",
        "scrap_year": "Брак за год, %",
        "staff_total": "Общее количество сотрудников", "staff_available": "Доступно сотрудников на текущей неделе",
        "staff_required": "Требуется сотрудников на текущей неделе", "dept_eff": "Эффективность отдела, %",
        "attendance": "% явки", "overtime": "Переработки, ч", "absence_pct": "% отсутствий",
    },
    "progress": {"plan_progress": "План месяца и недели"},
    "stages": {"stages": "Этапы сборки"},
    "line": {"plan_fact": "План и факт по неделям", "plan_fact_month": "План месяца и факт по неделям (даты)", "scrap_dynamic": "Динамика брака по месяцам"},
    "bars": {"by_config": "Сдано по конфигурациям", "scrap_pareto": "Причины брака",
             "absence_reasons": "Причины отсутствия, %", "employee_eff": "Эффективность сотрудника, %",
             "training": "Прогресс обучения, %", "rating": "Рейтинг сотрудника, %"},
    "table": {"staff": "Сотрудники"},
    "columns": {"by_config": "Сдано по конфигурациям", "scrap_pareto": "Причины брака", "absence_reasons": "Причины отсутствия, %",
                "employee_eff": "Эффективность сотрудника, %"},
    "gauge": {"dept_eff_g": "Эффективность отдела, %", "attendance_g": "% явки"},
    "pbar": {"plan_week_pct": "Выполнение плана недели, %", "plan_month_pct": "Выполнение плана месяца, %"},
    "fpy": {"fpy_month": "FPY за месяц (брак, %)", "fpy_week": "FPY за неделю (брак, %)", "fpy_year": "FPY за год (брак, %)"},
    "custom": {"custom_config": "Конфигурации (для своего виджета)", "custom_plan": "План месяца и недели"},
    "pie": {"pie_config": "Сдано по конфигурациям (доли)", "pie_absence": "Причины отсутствия (доли)",
            "pie_defects": "Причины брака (доли)"},
}

_KPI = {
    "done_week": {"value": 118, "unit": "шт.", "caption": "9–13 ноября"},
    "done_month": {"value": 412, "unit": "шт.", "caption": "ноябрь"},
    "done_year": {"value": 3906, "unit": "шт.", "caption": "с января"},
    "wip": {"value": 152, "unit": "шт.", "caption": "7 этапов"},
    "scrap_month": {"value": 2.1, "unit": "%", "caption": "ноябрь"},
    "scrap_count": {"value": 9, "unit": "шт.", "caption": "ноябрь"},
    "scrap_year": {"value": 1.4, "unit": "%", "caption": "с января"},
    "staff_total": {"value": 15, "unit": "чел.", "caption": "сейчас"},
    "staff_available": {"value": 13, "unit": "чел.", "caption": "9–13 ноября"},
    "staff_required": {"value": 14, "unit": "чел.", "caption": "9–13 ноября"},
    "dept_eff": {"value": 87.4, "unit": "%", "caption": "ноябрь"},
    "attendance": {"value": 90.8, "unit": "%", "caption": "ноябрь"},
    "overtime": {"value": 12, "unit": "ч", "caption": "ноябрь"},
    "absence_pct": {"value": 9.2, "unit": "%", "caption": "ноябрь"},
}

_ABSENCE = [("Отгул", 18), ("Больничный", 32), ("Отпуск", 41), ("Донорство", 6), ("Декретный отпуск", 3)]
_EMP_NAMES = [f"Сотрудник {i}" for i in range(1, 15)]
_EMP_EFF = [96, 91, 88, 85, 94, 79, 90, 83, 97, 72, 86, 92, 81, 89]
_EMP_TRAIN = [100, 85, 70, 100, 60, 45, 90, 75, 100, 30, 80, 95, 55, 65]
_EMP_RATING = [92, 88, 81, 84, 90, 70, 86, 78, 95, 66, 80, 89, 74, 83]

_STAGES = [("Собрано", 36), ("Очередь в СТП", 22), ("СТП", 33), ("Холод / ТК2", 18),
           ("Окончательная сборка", 27), ("На ТК3", 12), ("Упаковано", 4)]

_CONFIGS = [
    ("Алтей 01-220-4IT-4U-IO-RS2TX-BW", 61, 0, 0),
    ("Алтей 01-220-4IT-0-0-RS-BW", 48, 12, 3),
    ("Алтей 01-220-0-4U-0-RS", 37, 21, 0),
    ("Алтей 01-220-0-4U-0-RS-Arc", 29, 0, 5),
    ("i-REL-220-4I-4U-0-RSTX-BW", 19, 0, 0),
    ("Алтей 01-220-4I-4U-IO-RS2TX-Arc-BW", 14, 0, 2),
]

_DEFECTS = [("Пайка", 4), ("Компонент", 2), ("Корпус", 2), ("Прошивка", 1)]
_MONTHS = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя"]
_SCRAP = [0.8, 1.2, 0.9, 1.5, 3.1, 2.2, 1.1, 0.7, 1.0, 1.3, 2.1]


class DemoProvider:
    def fetch(self, widget: dict, scope=None) -> dict:
        # scope — список участков, по которым считаем (для «Производства» их несколько). Тестовые данные его не учитывают.
        wtype = widget["type"]
        metric = (widget.get("query") or {}).get("metric") or next(iter(METRICS.get(wtype, {"": ""})))
        if wtype == "kpi":
            return dict(_KPI.get(metric, {"value": 0, "unit": "", "caption": ""}))
        if wtype in ("gauge", "pbar"):
            demo = {"dept_eff_g": (87.4, "ноябрь"), "attendance_g": (90.8, "ноябрь"),
                    "plan_week_pct": (67.4, "9–13 ноября"), "plan_month_pct": (58.9, "ноябрь")}
            v, cap = demo.get(metric, (0, ""))
            return {"value": v, "unit": "%", "caption": cap}
        if wtype == "fpy":
            demo = {"fpy_month": (1.8, "ноябрь"), "fpy_week": (2.4, "9–13 ноября"), "fpy_year": (1.4, "с января")}
            v, cap = demo.get(metric, (0, ""))
            return {"value": v, "unit": "%", "caption": cap, "total": 412, "defects": round(412 * v / 100)}
        if wtype == "custom":
            if metric == "custom_plan":
                return {"rows": [{"label": "План месяца", "value": 412, "total": 700},
                                 {"label": "План недели", "value": 118, "total": 175}], "unit": "шт."}
            return {"rows": [{"label": n, "value": a + b + c, "total": 100} for n, a, b, c in _CONFIGS], "unit": "шт."}
        if wtype == "progress":
            return {"rows": [
                {"label": "План месяца", "value": 412, "total": 700},
                {"label": "План недели", "value": 118, "total": 175},
            ]}
        if wtype == "stages":
            return {"stages": [{"name": n, "count": c} for n, c in _STAGES]}
        if wtype == "line":
            if metric == "scrap_dynamic":
                return {"labels": _MONTHS, "unit": "%", "series": [
                    {"name": "Брак, %", "values": _SCRAP, "color": "peach", "area": True}]}
            if metric == "plan_fact_month":
                return {"labels": ["02.11 – 06.11", "09.11 – 13.11", "16.11 – 20.11", "23.11 – 27.11"], "unit": "шт.", "series": [
                    {"name": "План месяца", "values": [700, 700, 700, 700], "color": "blue", "dashed": True},
                    {"name": "Факт, нарастающим", "values": [126, 294, 412, None], "color": "mint", "area": True}]}
            return {"labels": ["Неделя 1", "Неделя 2", "Неделя 3", "Неделя 4"], "series": [
                {"name": "План, нарастающим", "values": [175, 350, 525, 700], "color": "blue", "dashed": True},
                {"name": "Факт, нарастающим", "values": [126, 294, 412, None], "color": "mint", "area": True},
            ]}
        if wtype in ("bars", "columns"):
            if metric == "scrap_pareto":
                return {"categories": ["Шт."], "rows": [{"label": n, "values": {"Шт.": c}} for n, c in _DEFECTS]}
            if metric == "absence_reasons":
                return {"categories": ["%"], "unit": "%", "max": 100,
                        "rows": [{"label": n, "values": {"%": c}} for n, c in _ABSENCE]}
            per_emp = {"employee_eff": _EMP_EFF, "training": _EMP_TRAIN, "rating": _EMP_RATING}.get(metric)
            if per_emp:
                return {"categories": ["%"], "unit": "%", "max": 100,
                        "rows": [{"label": n, "values": {"%": v}} for n, v in zip(_EMP_NAMES, per_emp)]}
            return {"categories": ["НЗИ", "Долг", "Запас"],
                    "rows": [{"label": n, "values": {"НЗИ": a, "Долг": b, "Запас": c}} for n, a, b, c in _CONFIGS]}
        if wtype == "pie":
            if metric == "pie_absence":
                return {"slices": [{"label": n, "value": c} for n, c in _ABSENCE], "unit": "%"}
            if metric == "pie_defects":
                return {"slices": [{"label": n, "value": c} for n, c in _DEFECTS], "unit": "шт."}
            return {"slices": [{"label": n, "value": a + b + c} for n, a, b, c in _CONFIGS], "unit": "шт."}
        if wtype == "table":
            att = [100, 92.3, 100, 71.4, 92.3, 100, 100, 92.3]
            return {"columns": ["Сотрудник", "Явка, %", "Переработки, ч"],
                    "rows": [[f"Сотрудник {i + 1}", f"{a:.1f}".replace(".", ","), "0"] for i, a in enumerate(att)]}
        raise ValueError(f"Неизвестный тип виджета: {wtype}")

    def metrics(self, wtype: str) -> dict:
        return METRICS.get(wtype, {})


def get_provider(source: dict):
    if source.get("type") == "demo":
        return DemoProvider()
    raise ProviderNotReady("Источник этого типа пока не подключён")
