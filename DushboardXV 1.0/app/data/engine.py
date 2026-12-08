"""Движок данных: показатель = «откуда взять цифры и как их посчитать».

Показатель привязан к источнику (таблице), при необходимости имеет своё правило выбора листа
и описывает, какие ячейки читать (адреса в обычной записи Google: B5, D5:D20, A:A, A5:A, 5:5).
Типы показателей:
  value          одно число (ячейка или диапазон + условия + динамика по дате)  → «Показатель», «Спидометр», «Прогресс-бар»
  calc           вычисление по формуле из других показателей                     → то же
  pairs          подписи + значения (+ итог)                                     → «Столбцы», «Колонки», «Полосы», «Этапы», «Кольцо»
  series         подписи оси + несколько рядов                                   → «График-линия»
  sheets_series  по одному значению с каждого листа периода (недели), план/факт  → «График-линия»
  table          диапазон как таблица, с фильтрами и сортировкой                  → «Таблица»

Динамический диапазон (dyn): шапка с датами сверху (или слева), а под ней данные. Программа сама находит
колонку (строку) нужной даты и читает именно её — «на сегодня», «на начало периода», «последнюю заполненную».
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from ..errors import AppError
from . import formula as F
from .rules import MONTHS_SHORT, Period, clean_rule, describe, period_of, pick_sheets, sheet_period, week_start, _MONTH_IDX, _MONTH_RE  # noqa: F401
from .sheets import SheetsClient, parse_sheet_url

IND_TYPES = {"value": "Одно число", "calc": "Вычисление по формуле", "pairs": "Подписи и значения", "series": "График по ряду",
             "sheets_series": "Ряд по листам (недели)", "table": "Таблица",
             "counts": "Количество по подписям", "planfact": "План и факт"}
WIDGET_FOR = {"value": ["kpi", "gauge", "pbar", "fpy", "custom", "eff"], "calc": ["kpi", "gauge", "pbar", "fpy", "custom", "eff"],
              "pairs": ["bars", "columns", "progress", "stages", "pie", "vbar", "custom", "hbars", "eff"],
              "counts": ["bars", "columns", "pie", "progress", "stages", "vbar", "custom", "hbars", "eff"],
              "planfact": ["vbar", "progress", "pbar", "kpi", "gauge", "eff", "custom"],
              "series": ["line"], "sheets_series": ["line"], "table": ["table"]}
IND_FOR_WIDGET: dict[str, list[str]] = {}
for _t, _ws in WIDGET_FOR.items():
    for _w in _ws:
        IND_FOR_WIDGET.setdefault(_w, []).append(_t)
NUMERIC_TYPES = ("value", "calc")
AGGS = {"first": "Первое", "last": "Последнее", "sum": "Сумма", "avg": "Среднее", "min": "Минимум", "max": "Максимум",
        "count": "Количество", "distinct": "Сколько разных", "sum_pos": "Сумма положительных", "sum_neg": "Сумма отрицательных"}
SHEET_AGGS = {"sum": "Сумма по листам", "avg": "Среднее по листам", "min": "Минимум", "max": "Максимум",
              "last": "Последний лист", "first": "Первый лист"}
OPS = {"eq": "равно", "ne": "не равно", "contains": "содержит", "not_contains": "не содержит", "in": "одно из",
       "gt": "больше", "ge": "не меньше", "lt": "меньше", "le": "не больше", "empty": "пусто", "not_empty": "не пусто"}
DYN_BY = {"today": "Сегодняшняя дата", "period_start": "Начало периода", "period_end": "Конец периода",
          "value": "Заданная дата или текст", "last_filled": "Последняя заполненная"}
LABEL_MODES = {"dates": "Даты недели", "number": "Номер недели", "title": "Название листа"}
MAX_ROWS_OUT = 5000
MAX_RANGES = 20
BIG = 10 ** 6
BUILTIN_VARS = {"день": "день месяца сегодня", "месяц": "номер месяца", "год": "год", "неделя": "номер недели в году",
                "дней_в_месяце": "сколько дней в месяце"}


# ---------- адреса A1 ----------
_COL = re.compile(r"^[A-Za-z]{1,3}$")
_CELL = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d*)$")


def col_to_idx(s: str) -> int:
    n = 0
    for ch in s.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def idx_to_col(i: int) -> str:
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


Rng = tuple[int, int, int, int | None]    # колонка1, строка1 (с 0), колонка2 (>= BIG — до конца строки), строка2 (None = до конца)
_BAD = "Адрес «{}» написан неверно. Пример: B5, D5:D20, 5:5"


def parse_range(text: str) -> Rng:
    t = (text or "").strip().replace(" ", "")
    if not t:
        raise ValueError("Не указан адрес")
    parts = t.split(":")
    if len(parts) > 2:
        raise ValueError(_BAD.format(text))
    if len(parts) == 2 and all(p.isdigit() for p in parts):          # строки целиком: 5:5, 5:7
        a, b = int(parts[0]), int(parts[1])
        if a < 1 or b < 1:
            raise ValueError(_BAD.format(text))
        return 0, min(a, b) - 1, BIG, max(a, b) - 1
    cells = []
    for p in parts:
        m = _CELL.match(p)
        if not m:
            raise ValueError(_BAD.format(text))
        if m.group(2) == "0":
            raise ValueError(_BAD.format(text))
        cells.append((col_to_idx(m.group(1)), int(m.group(2)) - 1 if m.group(2) else None))
    if len(cells) == 1:
        c, r = cells[0]
        if r is None:
            raise ValueError(f"В адресе «{text}» нет номера строки")
        return c, r, c, r
    (c1, r1), (c2, r2) = cells
    if c1 > c2:
        c1, c2 = c2, c1
    if r1 is not None and r2 is not None and r1 > r2:
        r1, r2 = r2, r1
    return c1, r1 or 0, c2, r2


def parse_ranges(text: str, limit: int = MAX_RANGES) -> list[Rng]:
    """«B5, D5:D20, 7:7» → список диапазонов (для Ctrl-выделения нескольких областей)."""
    parts = [p for p in re.split(r"[,;]+", text or "") if p.strip()]
    if not parts:
        raise ValueError("Не указан адрес")
    if len(parts) > limit:
        raise ValueError(f"Слишком много областей (не больше {limit})")
    return [parse_range(p) for p in parts]


def a1(rng: Rng) -> str:
    c1, r1, c2, r2 = rng
    if c2 >= BIG:
        return f"{r1 + 1}:{(r2 if r2 is not None else r1) + 1}"
    return f"{idx_to_col(c1)}{r1 + 1}:{idx_to_col(c2)}{'' if r2 is None else r2 + 1}"


def _width(grid, r1, r2) -> int:
    return max((len(grid[r]) for r in range(r1, min(r2 + 1, len(grid)))), default=0)


def rect(grid: list[list[str]], rng: Rng) -> tuple[int, int, int, int]:
    """Прямоугольник (с0, р0, с1, р1) в реальных границах листа; бесконечные края обрезаны."""
    c1, r1, c2, r2 = rng
    r_end = len(grid) - 1 if r2 is None else min(r2, len(grid) - 1)
    c_end = (_width(grid, r1, r_end) - 1) if c2 >= BIG else c2
    return c1, r1, c_end, r_end


def cut(grid: list[list[str]], rng: Rng) -> list[list[str]]:
    c1, r1, c2, r2 = rng
    end = len(grid) if r2 is None else r2 + 1
    if c2 >= BIG:
        c2 = max(c1, _width(grid, r1, end) - 1)
    out = []
    for r in range(r1, end):
        row = grid[r] if r < len(grid) else []
        out.append([row[c] if c < len(row) else "" for c in range(c1, c2 + 1)])
    return out


def cells_of(grid: list[list[str]], rng: Rng):
    """Ячейки диапазона с адресами: (строка, колонка, значение). Пустой хвост листа не перебирается."""
    c1, r1, c2, r2 = rect(grid, rng)
    for r in range(r1, r2 + 1):
        row = grid[r]
        for c in range(c1, c2 + 1):
            yield r, c, (row[c] if c < len(row) else "")


def flat(block: list[list[str]]) -> list[str]:
    return [c for row in block for c in row]


def parse_cols(spec: str) -> list[int]:
    """«A,C-E» → [0, 2, 3, 4]."""
    out: list[int] = []
    for part in re.split(r"[,; ]+", (spec or "").strip()):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            if not (_COL.match(a) and _COL.match(b)):
                raise ValueError(f"Колонки «{part}» написаны неверно. Пример: A,C-E")
            out += list(range(col_to_idx(a), col_to_idx(b) + 1))
        else:
            if not _COL.match(part):
                raise ValueError(f"Колонка «{part}» написана неверно. Пример: A,C-E")
            out.append(col_to_idx(part))
    return out


# ---------- числа ----------
_NUM = re.compile(r"[-+\u2212]?\s*\d[\d\s\u00a0\u202f]*(?:[.,]\d+)*|[-+\u2212]?[.,]\d+")


_DATE_LIKE = re.compile(r"^\d{1,2}[./]\d{1,2}[./]\d{2,4}$")


def to_number(s) -> float | None:
    """«83,33%» → 83.33; «1 234,5» → 1234.5; «12 ч» → 12; «—» и текст → None."""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    if _DATE_LIKE.match(t):          # «30.11.2026» — это дата, а не число «30112026»
        return None
    m = _NUM.search(t)
    if not m:
        return None
    x = m.group(0).replace(" ", "").replace(" ", "").replace(" ", "").replace("−", "-")
    if "," in x and "." in x:
        x = x.replace(",", "") if x.rfind(".") > x.rfind(",") else x.replace(".", "").replace(",", ".")
    else:
        for sep in (",", "."):
            if x.count(sep) > 1:          # «1.234.567» — это разделители тысяч
                x = x.replace(sep, "")
        x = x.replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return None


# ---------- настройка показателя ----------
def _s(v, limit=120) -> str:
    return str(v).strip()[:limit] if isinstance(v, (str, int, float)) else ""


def _clamp_int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _num_or_none(v):
    if v in (None, ""):
        return None
    return to_number(v)


def clean_where(raw) -> list[dict]:
    out = []
    for f in (raw or [])[:8] if isinstance(raw, list) else []:
        if isinstance(f, dict) and f.get("op") in OPS:
            col = _s(f.get("col"), 4).upper()
            out.append({"col": col if _COL.match(col) else "", "op": f["op"], "value": _s(f.get("value"), 200)})
    return out


def clean_dyn(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    return {"on": bool(raw.get("on")), "axis": "row" if raw.get("axis") == "row" else "col", "header": _s(raw.get("header"), 40),
            "by": raw.get("by") if raw.get("by") in DYN_BY else "today", "value": _s(raw.get("value"), 40),
            "shift": _clamp_int(raw.get("shift"), 0, -400, 400), "offset": _clamp_int(raw.get("offset"), 0, -50, 50),
            "span": _clamp_int(raw.get("span"), 1, 0, 400), "if_missing": "previous" if raw.get("if_missing") == "previous" else "error"}


def _dyn_on(d) -> bool:
    return bool(d and d.get("on"))


def clean_indicator(raw, source_ids: list[str], seen: set[str]) -> dict | None:
    if not isinstance(raw, dict):
        return None
    iid = _s(raw.get("id"), 60) or "ind_" + __import__("uuid").uuid4().hex[:8]
    if iid in seen:
        iid = "ind_" + __import__("uuid").uuid4().hex[:8]
    seen.add(iid)
    t = raw.get("type") if raw.get("type") in IND_TYPES else "value"
    src = raw.get("source") if raw.get("source") in source_ids else ""
    ind = {
        "id": iid, "name": _s(raw.get("name"), 80) or "Показатель", "source": src, "type": t,
        "section": _s(raw.get("section"), 60),
        "rule": clean_rule(raw["rule"]) if isinstance(raw.get("rule"), dict) else None,
        "unit": _s(raw.get("unit"), 20), "caption": _s(raw.get("caption"), 60),
        "sheets_agg": raw.get("sheets_agg") if raw.get("sheets_agg") in SHEET_AGGS else "sum",
    }
    if t in ("value", "sheets_series"):
        agg = raw.get("agg") if raw.get("agg") in AGGS or raw.get("agg") == "count_eq" else "first"
        where = clean_where(raw.get("where"))
        if agg == "count_eq":                      # старое «равно тексту» стало условием
            agg = "count"
            if _s(raw.get("equals"), 80):
                where = [{"col": "", "op": "eq", "value": _s(raw.get("equals"), 80)}] + where
        ind.update(range=_s(raw.get("range"), 400), agg=agg, where=where,
                   where_mode="any" if raw.get("where_mode") == "any" else "all", dyn=clean_dyn(raw.get("dyn")),
                   digits=_clamp_int(raw.get("digits"), -1, -1, 6))
    if t == "value":                        # вторые числа того же листа: всего выпущено / сколько брака
        ind.update(total=_s(raw.get("total"), 40), defects=_s(raw.get("defects"), 40))
    if t == "sheets_series":
        pl = raw.get("plan") if isinstance(raw.get("plan"), dict) else {}
        ind.update(cumulative=raw.get("cumulative") is not False, label_mode=raw.get("label_mode") if raw.get("label_mode") in LABEL_MODES else "dates",
                   group=raw.get("group") if raw.get("group") in ("week", "month") else "week",
                   fill_weeks=raw.get("fill_weeks") is not False, fact_name=_s(raw.get("fact_name"), 40) or "Факт",
                   plan={"on": bool(pl.get("on")), "mode": pl.get("mode") if pl.get("mode") in ("cell", "value", "indicator") else "cell",
                         "range": _s(pl.get("range"), 40), "value": _num_or_none(pl.get("value")), "indicator": _s(pl.get("indicator"), 60),
                         "name": _s(pl.get("name"), 40) or "План"})
    elif t == "calc":
        vs, names = [], set()
        for v in (raw.get("vars") or [])[:12] if isinstance(raw.get("vars"), list) else []:
            if isinstance(v, dict) and F.NAME_RE.match(_s(v.get("name"), 30)) and _s(v.get("name"), 30).casefold() not in names:
                names.add(_s(v.get("name"), 30).casefold())
                vs.append({"name": _s(v.get("name"), 30), "indicator": _s(v.get("indicator"), 60)})
        ind.update(formula=_s(raw.get("formula"), F.MAX_LEN), vars=vs, digits=_clamp_int(raw.get("digits"), -1, -1, 6))
    elif t == "pairs":
        extra = []
        for e in (raw.get("extra") or [])[:8] if isinstance(raw.get("extra"), list) else []:
            if isinstance(e, dict):
                extra.append({"name": _s(e.get("name"), 40) or "Ряд", "range": _s(e.get("range"), 400)})
        ind.update(labels=_s(raw.get("labels"), 400), values=_s(raw.get("values"), 400), totals=_s(raw.get("totals"), 40),
                   value_name=_s(raw.get("value_name"), 40), extra=extra, dyn=clean_dyn(raw.get("dyn")),
                   exclude=[_s(x, 60) for x in (raw.get("exclude") or []) if isinstance(x, str) and x.strip()][:30],
                   skip_zero=bool(raw.get("skip_zero")), join=bool(raw.get("join")),
                   sort=raw.get("sort") if raw.get("sort") in ("none", "asc", "desc") else "none",
                   top=_clamp_int(raw.get("top"), 0, 0, 200), max=_num_or_none(raw.get("max")),
                   max_range=_s(raw.get("max_range"), 40))
    elif t == "counts":                     # сколько раз каждое значение встречается (статусы, причины, модификации)
        ind.update(values=_s(raw.get("values"), 400), labels=_s(raw.get("labels"), 400), dyn=clean_dyn(raw.get("dyn")),
                   value_name=_s(raw.get("value_name"), 40) or "Количество",
                   exclude=[_s(x, 60) for x in (raw.get("exclude") or []) if isinstance(x, str) and x.strip()][:30],
                   sort=raw.get("sort") if raw.get("sort") in ("none", "asc", "desc") else "desc",
                   top=_clamp_int(raw.get("top"), 0, 0, 200), max=_num_or_none(raw.get("max")))
    elif t == "planfact":                   # два числа одного листа: план и факт (прогресс месяца/недели)
        ind.update(label=_s(raw.get("label"), 40) or "План", plan=_s(raw.get("plan"), 40), fact=_s(raw.get("fact"), 40),
                   plan_agg=raw.get("plan_agg") if raw.get("plan_agg") in AGGS else "first",
                   fact_agg=raw.get("fact_agg") if raw.get("fact_agg") in AGGS else "first",
                   digits=_clamp_int(raw.get("digits"), -1, -1, 6))
    elif t == "series":
        sr = []
        for e in (raw.get("series") or [])[:8] if isinstance(raw.get("series"), list) else []:
            if isinstance(e, dict):
                sr.append({"name": _s(e.get("name"), 40) or "Ряд", "range": _s(e.get("range"), 400),
                           "color": e.get("color") if e.get("color") in ("blue", "mint", "peach", "lav") else "",
                           "dashed": bool(e.get("dashed")), "area": bool(e.get("area"))})
        ind.update(labels=_s(raw.get("labels"), 400), series=sr)
    elif t == "table":
        flt = []
        for f in (raw.get("filters") or [])[:20] if isinstance(raw.get("filters"), list) else []:
            if isinstance(f, dict) and f.get("op") in OPS:
                flt.append({"col": _s(f.get("col"), 4).upper(), "op": f["op"], "value": _s(f.get("value"), 200)})
        sort = raw.get("sort") if isinstance(raw.get("sort"), dict) else {}
        ind.update(range=_s(raw.get("range"), 40), header=raw.get("header") is not False,
                   columns=_s(raw.get("columns"), 80), filters=flt,
                   sort={"col": _s(sort.get("col"), 4).upper(), "dir": "desc" if sort.get("dir") == "desc" else "asc"},
                   viewer_filters=_s(raw.get("viewer_filters"), 40), limit=_clamp_int(raw.get("limit"), 500, 1, MAX_ROWS_OUT))
    return ind


def check_indicator(ind: dict, cfg: dict | None = None) -> list[str]:
    """Что не заполнено или написано неверно (понятные сообщения для окна настройки)."""
    errs: list[str] = []

    def need(label, text, what="адрес", multi=False):
        if not text:
            errs.append(f"Не указан {what}: {label}")
            return False
        try:
            (parse_ranges if multi else parse_range)(text)
        except ValueError as e:
            errs.append(f"{label}: {e}")
            return False
        return True

    t = ind["type"]
    if t != "calc" and not ind["source"]:
        errs.append("Не выбран источник (таблица)")
    if t in ("value", "sheets_series"):
        need("ячейка или диапазон", ind["range"], multi=True)
        d = ind.get("dyn")
        if _dyn_on(d):
            errs += _check_dyn(d)
    if t == "sheets_series":
        pl = ind["plan"]
        if pl["on"]:
            if pl["mode"] == "cell":
                need("ячейка плана", pl["range"])
            elif pl["mode"] == "value" and pl["value"] is None:
                errs.append("Не указано число плана")
            elif pl["mode"] == "indicator" and not pl["indicator"]:
                errs.append("Не выбран показатель плана")
    elif t == "calc":
        names = [v["name"] for v in ind["vars"]]
        if not ind["formula"]:
            errs.append("Не написана формула")
        else:
            try:
                F.check(ind["formula"], names + list(BUILTIN_VARS))
            except ValueError as e:
                errs.append(str(e))
        for v in ind["vars"]:
            if not v["indicator"]:
                errs.append(f"Для переменной «{v['name']}» не выбран показатель")
            elif cfg is not None:
                tgt = next((i for i in cfg.get("indicators", []) if i["id"] == v["indicator"]), None)
                if tgt is None:
                    errs.append(f"Показатель для «{v['name']}» не найден — возможно, его удалили")
                elif tgt["type"] not in NUMERIC_TYPES:
                    errs.append(f"«{tgt['name']}» — не число, его нельзя использовать в формуле")
    elif t == "pairs":
        need("подписи", ind["labels"], multi=True)
        need("значения", ind["values"], multi=True)
        if ind["totals"]:
            need("итоги", ind["totals"])
        for e in ind["extra"]:
            need(f"ряд «{e['name']}»", e["range"], multi=True)
        if _dyn_on(ind.get("dyn")):
            errs += _check_dyn(ind["dyn"])
    elif t == "counts":
        need("значения", ind["values"], multi=True)
        if ind["labels"]:
            need("подписи", ind["labels"], multi=True)
        if _dyn_on(ind.get("dyn")):
            errs += _check_dyn(ind["dyn"])
    elif t == "planfact":
        need("ячейка плана", ind["plan"])
        need("ячейка факта", ind["fact"])
    elif t == "series":
        need("подписи оси", ind["labels"], multi=True)
        if not ind["series"]:
            errs.append("Добавьте хотя бы один ряд")
        for e in ind["series"]:
            need(f"ряд «{e['name']}»", e["range"], multi=True)
    elif t == "table":
        if need("диапазон таблицы", ind["range"]):
            try:
                parse_cols(ind["columns"])
                parse_cols(ind["viewer_filters"])
            except ValueError as e:
                errs.append(str(e))
    return errs


def _check_dyn(d: dict) -> list[str]:
    if d["by"] == "last_filled" and not d["header"]:
        return ["Динамика: укажите, где лежат даты (шапка)"]
    if not d["header"]:
        return ["Динамика: укажите, где лежат даты (шапка)"]
    try:
        c1, r1, c2, r2 = parse_range(d["header"])
    except ValueError as e:
        return [f"Шапка с датами: {e}"]
    if d["axis"] == "col" and r2 is not None and r2 != r1:
        return ["Шапка с датами должна быть одной строкой, например B2:AZ2 (даты идут слева направо)"]
    if d["axis"] == "row" and c1 != c2:
        return ["Шапка с датами должна быть одним столбцом, например A5:A400 (даты идут сверху вниз)"]
    if d["by"] == "value" and not d["value"]:
        return ["Динамика: впишите дату или текст, который нужно найти"]
    return []


# ---------- даты в шапке таблицы ----------
_D_FULL = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)")
_D_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_D_SHORT = re.compile(r"(?<![\d.])(\d{1,2})[./](\d{1,2})(?![\d./])")
_D_WORD = re.compile(r"(?<!\d)(\d{1,2})\s*([А-Яа-яёЁ]{3,})\.?(?:\s+(\d{4}))?")
_D_DAY = re.compile(r"^\s*(\d{1,2})\s*(?:-?е|число|ч\.?)?\s*$", re.I)


def parse_date_cell(text, ref: dt.date) -> dt.date | None:
    """Понимает «16.11.2026», «2026-11-16», «16.11», «Пн 16.11», «16 ноя», «16 ноября 2026» и просто «16» (число месяца)."""
    t = str(text or "").strip()
    if not t:
        return None

    def mk(y, m, d):
        try:
            return dt.date(y, m, d)
        except ValueError:
            return None
    m = _D_ISO.search(t)
    if m:
        return mk(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _D_FULL.search(t)
    if m:
        y = int(m.group(3))
        return mk(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))
    m = _D_WORD.search(t)
    if m:
        mm = _MONTH_RE.match(m.group(2))
        if mm:
            return mk(int(m.group(3)) if m.group(3) else ref.year, _MONTH_IDX[mm.group(1).lower()], int(m.group(1)))
    m = _D_SHORT.search(t)
    if m:
        return mk(ref.year, int(m.group(2)), int(m.group(1)))
    m = _D_DAY.match(t)
    if m and 1 <= int(m.group(1)) <= 31:
        return mk(ref.year, ref.month, int(m.group(1)))
    return None


@dataclass
class Ctx:
    today: dt.date                      # «сегодня» для динамики: сегодня или край выбранного периода
    period: Period | None
    cfg: dict | None
    client: object
    warn: list[str] = field(default_factory=list)
    used: list[dict] = field(default_factory=list)
    stack: tuple[str, ...] = ()


def _dyn_target(d: dict, ctx: Ctx):
    by, p = d["by"], ctx.period
    if by == "today":
        base = ctx.today
    elif by == "period_start":
        base = p.start if p else period_of(ctx.today, "month", 0)[0]
    elif by == "period_end":
        base = p.end if p else period_of(ctx.today, "month", 0)[1]
    else:
        base = parse_date_cell(d["value"], ctx.today) or d["value"].strip()
    if isinstance(base, dt.date):
        base = base + dt.timedelta(days=d["shift"])
    return base


def _target_label(t) -> str:
    return f"{t:%d.%m.%Y}" if isinstance(t, dt.date) else f"«{t}»"


def _header(grid, d) -> list[tuple[int, str]]:
    c1, r1, c2, r2 = parse_range(d["header"])
    out = []
    if d["axis"] == "col":
        row = grid[r1] if r1 < len(grid) else []
        last = len(row) - 1 if c2 >= BIG else min(c2, len(row) - 1)
        out = [(c, row[c]) for c in range(c1, last + 1)]
    else:
        end = len(grid) - 1 if r2 is None else min(r2, len(grid) - 1)
        out = [(r, grid[r][c1] if c1 < len(grid[r]) else "") for r in range(r1, end + 1)]
    return out


def find_dyn(grid, d: dict, base: Rng, ctx: Ctx, sheet: str) -> tuple[int, int]:
    """Где лежит нужная дата. Возвращает (номер колонки или строки, сколько колонок/строк занимает блок даты)."""
    cells = _header(grid, d)
    ref = ctx.today
    found = None
    if d["by"] == "last_filled":
        c1, r1, c2, r2 = rect(grid, base)
        for idx, txt in cells:
            if not str(txt).strip():
                continue
            if d["axis"] == "col":
                has = any(c1 <= idx and idx < len(grid[r]) and str(grid[r][idx]).strip() for r in range(r1, r2 + 1))
            else:
                has = any(idx < len(grid) and c < len(grid[idx]) and str(grid[idx][c]).strip() for c in range(c1, c2 + 1))
            if has:
                found = idx
        if found is None:
            raise AppError(f"На листе «{sheet}» в выбранных ячейках нет данных ни под одной датой", "E-DYN")
    else:
        target = _dyn_target(d, ctx)
        best = None
        for idx, txt in cells:
            if isinstance(target, dt.date):
                dd = parse_date_cell(txt, ref)
                if dd == target:
                    found = idx
                    break
                if dd and dd < target and (best is None or dd >= best[0]):
                    best = (dd, idx)
            elif str(txt).strip().casefold() == str(target).casefold():
                found = idx
                break
        if found is None and d["if_missing"] == "previous" and best:
            found = best[1]
            ctx.warn.append(f"На листе «{sheet}» нет даты {_target_label(target)}, взята ближайшая прошлая")
        if found is None:
            raise AppError(f"На листе «{sheet}» в шапке {d['header']} не нашёл {_target_label(target)}. "
                           "Проверьте адрес шапки и формат дат, либо включите «Если даты нет — взять ближайшую прошлую».", "E-DYN")
    span = d["span"]
    if span == 0:                                          # объединённые ячейки: до следующей даты
        nxt = next((i for i, t in cells if i > found + d["offset"] * 0 and str(t).strip()), None)
        span = (nxt - found) if nxt is not None else max(1, (cells[-1][0] - found + 1) if cells else 1)
    return found, max(1, span)


def apply_dyn(grid, d: dict, rng: Rng, ctx: Ctx, sheet: str, found=None) -> tuple[Rng, tuple[int, int]]:
    f, span = found or find_dyn(grid, d, rng, ctx, sheet)
    c1, r1, c2, r2 = rng
    if d["axis"] == "col":
        n1 = f + d["offset"]
        if n1 < 0:
            raise AppError("Динамика: сдвиг уводит левее первой колонки", "E-DYN")
        return (n1, r1, n1 + span - 1, r2), (f, span)
    n1 = f + d["offset"]
    if n1 < 0:
        raise AppError("Динамика: сдвиг уводит выше первой строки", "E-DYN")
    return (c1, n1, c2, n1 + span - 1), (f, span)


# ---------- вычисление ----------
@dataclass
class Resolved:
    sheets: list[str]
    grids: list[tuple[str, list[list[str]]]]
    all_sheets: list[dict] = field(default_factory=list)


def resolve(source: dict, ind_rule: dict | None, client: SheetsClient, today: dt.date, period: Period | None = None) -> Resolved:
    if source.get("type") != "sheets":
        raise AppError("Источник не является Google-таблицей", "E-SRC")
    sid, url_gid = parse_sheet_url(source.get("url", ""))
    _, sheets = client.list_sheets(sid)
    rule = ind_rule or source.get("rule") or {}
    if (not rule or rule.get("mode", "fixed") == "fixed") and not (rule or {}).get("name") and not (rule or {}).get("gid") and url_gid is not None:
        rule = dict(clean_rule(rule), mode="fixed", gid=url_gid)
    span = None
    if period is not None and clean_rule(rule)["follow"]:     # правило подчиняется выбору периода вверху
        today, span = period.ref, (period.start, period.end)
    names = pick_sheets(rule, sheets, today, span)
    return Resolved(names, [(n, client.read_sheet(sid, n)) for n in names])


def _client_of(client):
    return client() if callable(client) else client


MANUAL_SHEET = "Ввод"


def _manual_resolved(source: dict) -> Resolved:
    """Ручной источник: данные лежат в настройках как обычная таблица (строки × столбцы)."""
    grid = (source.get("options") or {}).get("grid") or []
    rows = [[("" if c is None else str(c)) for c in row] for row in grid if isinstance(row, list)]
    return Resolved([MANUAL_SHEET], [(MANUAL_SHEET, rows)])


def run_indicator(ind: dict, source: dict | None, client, today: dt.date | None = None, period: Period | None = None,
                  cfg: dict | None = None, _stack: tuple[str, ...] = ()) -> dict:
    """Читает таблицу и считает показатель. Возвращает {"type", "sheets", "data", "warnings", "used"}; data зависит от типа."""
    today = today or dt.date.today()
    errs = check_indicator(ind, cfg)
    if errs:
        raise AppError("; ".join(errs[:3]), "E-IND")
    ctx = Ctx(today=period.ref if period is not None else today, period=period, cfg=cfg, client=client, stack=_stack + (ind["id"],))
    t = ind["type"]
    if t == "calc":
        data, sheets = _run_calc(ind, today, ctx), []
    else:
        if source is None:
            raise AppError("У показателя не выбран источник", "E-NOSRC")
        rule = ind.get("rule")
        if t == "sheets_series" and not rule and (source.get("rule") or {}).get("mode") != "period":
            rule = {"mode": "period", "unit": "auto", "follow": True}
        res = _manual_resolved(source) if source.get("type") == "manual" else resolve(source, rule, _client_of(client), today, period)
        sheets = res.sheets
        if t == "value":
            data = _run_value(ind, res, ctx)
        elif t == "pairs":
            data = _run_pairs(ind, res, ctx)
        elif t == "counts":
            data = _run_counts(ind, res, ctx)
        elif t == "planfact":
            data = _run_planfact(ind, res, ctx)
        elif t == "series":
            data = _run_series(ind, res, ctx)
        elif t == "sheets_series":
            data = _run_sheets_series(ind, res, ctx, source, today)
        else:
            data = _run_table(ind, res, ctx.warn)
    return {"type": "series" if t == "sheets_series" else t, "sheets": sheets, "data": data, "warnings": ctx.warn, "used": ctx.used,
            "ref": ctx.today.isoformat()}


def _num_out(v: float | None, digits: int = -1):
    if v is None:
        return None
    if digits >= 0:
        v = round(v, digits)
    return int(v) if float(v).is_integer() else round(v, 4)


def _agg_numbers(vals: list[float], how: str) -> float | None:
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    if how == "sum_pos":                     # переработки: считаются только часы сверх нормы
        pos = [v for v in vals if v > 0]
        return sum(pos) if pos else None
    if how == "sum_neg":                     # отгулы: сколько часов отработано обратно (без знака)
        neg = [v for v in vals if v < 0]
        return abs(sum(neg)) if neg else None
    return {"sum": sum(vals), "avg": sum(vals) / len(vals), "min": min(vals), "max": max(vals),
            "first": vals[0], "last": vals[-1]}[how]


_combine = _agg_numbers


def _where_ok(grid, r: int, c: int, val: str, conds: list[dict], mode: str) -> bool:
    if not conds:
        return True
    res = []
    for w in conds:
        if w["col"] == "":
            cell = val
        else:
            k = col_to_idx(w["col"])
            cell = grid[r][k] if r < len(grid) and k < len(grid[r]) else ""
        res.append(_match(cell, w["op"], w["value"]))
    return any(res) if mode == "any" else all(res)


def _agg_cells(cells: list[str], agg: str, counted: int | None = None) -> float | None:
    if agg == "count":
        return float(counted if counted is not None else sum(1 for c in cells if str(c).strip()))
    if agg == "distinct":
        return float(len({str(c).strip().casefold() for c in cells if str(c).strip()}))
    nums = [n for n in (to_number(c) for c in cells) if n is not None]
    return _agg_numbers(nums, agg) if nums else None


def _value_of_grid(ind: dict, name: str, grid, ctx: Ctx) -> float | None:
    """Одно число с одного листа: диапазоны → динамика → условия → свёртка."""
    rngs = parse_ranges(ind["range"])
    dyn = ind.get("dyn")
    if _dyn_on(dyn):
        found = None
        out = []
        for r in rngs:
            nr, found = apply_dyn(grid, dyn, r, ctx, name, found)
            out.append(nr)
        rngs = out
    cells: list[str] = []
    counted = 0
    for r in rngs:
        c1, r1, c2, r2 = rect(grid, r)
        if r2 >= r1 and c2 >= c1:
            ctx.used.append({"sheet": name, "rect": [c1, r1, c2, r2]})
        for rr, cc, val in cells_of(grid, r):
            if _where_ok(grid, rr, cc, val, ind["where"], ind["where_mode"]):
                cells.append(val)
                counted += 1
    if ind["agg"] == "count" and not ind["where"]:
        counted = None
    return _agg_cells(cells, ind["agg"], counted)


def _run_value(ind, res, ctx):
    per = []
    for name, grid in res.grids:
        v = _value_of_grid(ind, name, grid, ctx)
        if v is None:
            ctx.warn.append(f"На листе «{name}» в {ind['range']} нет числа")
        per.append(v)
    v = _agg_numbers(per, ind["sheets_agg"] if len(per) > 1 else "first")
    caption = ind["caption"] or (res.sheets[0] if len(res.sheets) == 1 else f"{len(res.sheets)} листа(ов)")
    return {"value": _num_out(v, ind["digits"]), "unit": ind["unit"], "caption": caption}


def _builtin_env(ref: dt.date) -> dict:
    import calendar
    return {"день": ref.day, "месяц": ref.month, "год": ref.year, "неделя": ref.isocalendar()[1],
            "дней_в_месяце": calendar.monthrange(ref.year, ref.month)[1]}


def _run_calc(ind, today, ctx: Ctx):
    cfg = ctx.cfg or {}
    env = _builtin_env(ctx.today)
    missing = []
    caption = ind["caption"]
    for v in ind["vars"]:
        tgt = next((i for i in cfg.get("indicators", []) if i["id"] == v["indicator"]), None)
        if tgt is None:
            raise AppError(f"Показатель для «{v['name']}» не найден", "E-IND")
        if tgt["id"] in ctx.stack or len(ctx.stack) > 6:
            raise AppError("Показатели ссылаются друг на друга по кругу. Разорвите цепочку.", "E-CYCLE")
        src = next((s for s in cfg.get("sources", []) if s["id"] == tgt["source"]), None) if tgt["type"] != "calc" else None
        sub = run_indicator(tgt, src, ctx.client, today, ctx.period, cfg, ctx.stack)
        ctx.warn += [f"«{tgt['name']}»: {w}" for w in sub["warnings"]]
        ctx.used += sub.get("used", [])
        val = sub["data"].get("value")
        if val is None:
            missing.append(v["name"])
        else:
            env[v["name"]] = float(val)
    if missing:
        ctx.warn.append("Нет числа для: " + ", ".join(missing) + " — результат не посчитан")
        return {"value": None, "unit": ind["unit"], "caption": caption}
    try:
        val = F.evaluate(ind["formula"], env)
    except F.FormulaError as e:
        ctx.warn.append(f"Формула не посчиталась: {e}")
        return {"value": None, "unit": ind["unit"], "caption": caption}
    return {"value": _num_out(val, ind["digits"]), "unit": ind["unit"], "caption": caption}


def _col_values(grid, text) -> list[str]:
    return flat([row for r in parse_ranges(text) for row in cut(grid, r)])


def _col_values_dyn(grid, text, ind, ctx, name, found) -> tuple[list[str], tuple | None]:
    out = []
    for r in parse_ranges(text):
        if _dyn_on(ind.get("dyn")):
            r, found = apply_dyn(grid, ind["dyn"], r, ctx, name, found)
        out += flat(cut(grid, r))
    return out, found


def _run_pairs(ind, res, ctx):
    warn = ctx.warn
    cats = [ind["value_name"] or ind["unit"] or "Значение"] + [e["name"] for e in ind["extra"]]
    cols = [ind["values"]] + [e["range"] for e in ind["extra"]]
    order: list[str] = []
    acc: dict[str, list[list[float | None]]] = {}
    totals: dict[str, list[float | None]] = {}
    excl = {x.casefold() for x in ind["exclude"]}
    for name, grid in res.grids:
        labels = [str(x).strip() for x in _col_values(grid, ind["labels"])]
        series, found = [], None
        for c in cols:
            vals, found = _col_values_dyn(grid, c, ind, ctx, name, found)
            series.append([to_number(x) for x in vals])
        tot = [to_number(x) for x in _col_values(grid, ind["totals"])] if ind["totals"] else None
        if labels and len(series[0]) != len(labels):
            warn.append(f"На листе «{name}»: подписей {len(labels)}, значений {len(series[0])} — лишнее отброшено")
        for i, lb in enumerate(labels):
            if not lb or lb.casefold() in excl:
                continue
            vals = [s[i] if i < len(s) else None for s in series]
            if all(v is None for v in vals):
                continue
            if lb not in acc:
                order.append(lb)
                acc[lb] = [[] for _ in cats]
                totals[lb] = []
            for k, v in enumerate(vals):
                acc[lb][k].append(v)
            if tot is not None:
                totals[lb].append(tot[i] if i < len(tot) else None)
    how = ind["sheets_agg"]
    rows = []
    for lb in order:
        vals = [_agg_numbers(x, how) for x in acc[lb]]
        if ind["skip_zero"] and all(not v for v in vals):
            continue
        rows.append({"label": lb, "vals": vals, "total": _agg_numbers(totals[lb], how) if ind["totals"] else None})
    if ind["sort"] != "none":
        rows.sort(key=lambda r: (r["vals"][0] is None, r["vals"][0] or 0), reverse=ind["sort"] == "desc")
    if ind["top"]:
        rows = rows[:ind["top"]]
    if not rows:
        warn.append("Не нашёл ни одной строки с числами. Проверьте адреса подписей и значений.")
    return {"categories": cats, "rows": rows, "max": ind["max"], "unit": ind["unit"]}


def _run_counts(ind, res, ctx):
    """Сколько раз каждое значение встречается (статусы, причины) или сумма чисел по подписям (модификации)."""
    warn = ctx.warn
    tally: dict[str, float] = {}
    order: list[str] = []
    excl = {x.casefold() for x in ind["exclude"]}
    for name, grid in res.grids:
        vals, found = _col_values_dyn(grid, ind["values"], ind, ctx, name, None)
        labels = [str(x).strip() for x in _col_values(grid, ind["labels"])] if ind["labels"] else []
        if labels and len(labels) != len(vals):
            warn.append(f"На листе «{name}»: подписей {len(labels)}, значений {len(vals)} — лишнее отброшено")
        for i, v in enumerate(vals):
            label = labels[i] if i < len(labels) else ""
            if not label:
                label = str(v).strip()
            if not label or label.casefold() in excl:
                continue
            num = to_number(v)
            if num is None:
                if not str(v).strip():
                    continue
                num = 1.0                  # текстовая метка — считаем вхождения
            if label not in tally:
                order.append(label)
                tally[label] = 0.0
            tally[label] += num
    rows = [{"label": lb, "vals": [tally[lb]], "total": None} for lb in order]
    if ind["sort"] != "none":
        rows.sort(key=lambda r: (r["vals"][0] is None, r["vals"][0] or 0), reverse=ind["sort"] == "desc")
    if ind["top"]:
        rows = rows[:ind["top"]]
    if not rows:
        warn.append("Не нашёл ни одного значения. Проверьте адреса.")
    return {"categories": [ind["value_name"] or "Количество"], "rows": rows, "max": ind["max"], "unit": ind["unit"]}


def _run_planfact(ind, res, ctx):
    """План и факт из двух ячеек одного листа — для цилиндров прогресса месяца и недели."""
    name, grid = res.grids[-1]
    plan = _value_of_grid({"range": ind["plan"], "agg": ind["plan_agg"], "where": [], "where_mode": "all", "dyn": None},
                          name, grid, ctx)
    fact = _value_of_grid({"range": ind["fact"], "agg": ind["fact_agg"], "where": [], "where_mode": "all", "dyn": None},
                          name, grid, ctx)
    if plan is None:
        ctx.warn.append(f"В {ind['plan']} нет числа плана")
    if fact is None:
        ctx.warn.append(f"В {ind['fact']} нет числа факта")
    return {"plan": _num_out(plan, ind["digits"]), "fact": _num_out(fact, ind["digits"]),
            "name": ind["label"], "unit": ind["unit"], "caption": name if len(res.grids) == 1 else None}


def _run_series(ind, res, ctx):
    warn = ctx.warn
    name0, grid = res.grids[-1]
    if len(res.grids) > 1:
        warn.append(f"Для графика взят последний лист из найденных: «{name0}»")
    labels = [str(x).strip() for x in _col_values(grid, ind["labels"])]
    series = []
    for s in ind["series"]:
        vals = [to_number(x) for x in _col_values(grid, s["range"])]
        vals = (vals + [None] * len(labels))[:len(labels)]
        series.append({"name": s["name"], "values": [_num_out(v) for v in vals], "color": s["color"] or None,
                       "dashed": s["dashed"], "area": s["area"]})
    if not any(v is not None for s in series for v in s["values"]):
        warn.append("В рядах нет чисел. Проверьте адреса.")
    return {"labels": labels, "series": series, "unit": ind["unit"]}


def _fmt_week(a: dt.date, b: dt.date, mode: str, title: str) -> str:
    if mode == "title":
        return title
    if mode == "number":
        return f"Нед. {a.isocalendar()[1]}"
    return f"{a:%d.%m}" if a == b else f"{a:%d.%m} – {b:%d.%m}"


def _run_sheets_series(ind, res, ctx: Ctx, source, today):
    """Одно число с каждого листа-недели: факт нарастающим итогом и ровная линия плана."""
    warn = ctx.warn
    items = []
    for name, grid in res.grids:
        v = _value_of_grid(ind, name, grid, ctx)
        per = sheet_period(name, ctx.today)
        items.append({"title": name, "v": v, "per": per, "grid": grid})
    if items and all(i["per"] for i in items):
        items.sort(key=lambda i: i["per"][0])
        if ind["fill_weeks"] and ctx.period is not None and ind["label_mode"] != "title":
            have = {week_start(i["per"][0]) for i in items}
            d = week_start(ctx.period.start)
            while d <= ctx.period.end:
                if d not in have:
                    items.append({"title": "", "v": None, "per": (d, d + dt.timedelta(days=4)), "grid": None})
                d += dt.timedelta(days=7)
            items.sort(key=lambda i: i["per"][0])
    labels, vals, run, seen = [], [], 0.0, False
    grouped = ind.get("group") == "month" and bool(items) and all(i["per"] for i in items)
    if grouped:
        # за год удобнее смотреть по месяцам: недельные числа складываются в месячные
        buckets: dict[tuple[int, int], dict] = {}
        order: list[tuple[int, int]] = []
        for i in items:
            key = (i["per"][0].year, i["per"][0].month)
            if key not in buckets:
                buckets[key] = {"v": None, "title": i["title"], "per": (i["per"][0], i["per"][1])}
                order.append(key)
            b = buckets[key]
            if i["v"] is not None:
                b["v"] = i["v"] if b["v"] is None else b["v"] + i["v"]
        items = [{"title": buckets[k]["title"], "v": buckets[k]["v"], "per": buckets[k]["per"], "grid": None} for k in order]
        for i in items:
            d0 = i["per"][0]
            labels.append(f"{MONTHS_SHORT[d0.month - 1]} {d0.year}")
            if i["v"] is None:
                vals.append(None)
            else:
                run = run + i["v"] if ind["cumulative"] else i["v"]
                vals.append(_num_out(run))
    if not grouped:
        for i in items:
            labels.append(_fmt_week(i["per"][0], i["per"][1], ind["label_mode"], i["title"]) if i["per"] else i["title"])
            if i["v"] is None:
                vals.append(None)
                if i["grid"] is not None:
                    warn.append(f"На листе «{i['title']}» нет числа")
            else:
                run = run + i["v"] if ind["cumulative"] else i["v"]
                vals.append(_num_out(run))
    series = [{"name": ind["fact_name"] + (", нарастающим" if ind["cumulative"] else ""), "values": vals, "color": "mint", "dashed": False, "area": True}]
    pl = ind["plan"]
    if pl["on"]:
        pv = None
        if pl["mode"] == "value":
            pv = pl["value"]
        elif pl["mode"] == "cell":
            r = parse_range(pl["range"])
            for i in reversed(items):
                if i["grid"] is None:
                    continue
                cell = cut(i["grid"], (r[0], r[1], r[0], r[1]))
                pv = to_number(cell[0][0]) if cell and cell[0] else None
                if pv is not None:
                    break
        else:
            cfg = ctx.cfg or {}
            tgt = next((x for x in cfg.get("indicators", []) if x["id"] == pl["indicator"]), None)
            if tgt is None or tgt["type"] not in NUMERIC_TYPES:
                raise AppError("Показатель плана не найден или это не число", "E-IND")
            src = next((s for s in cfg.get("sources", []) if s["id"] == tgt["source"]), None) if tgt["type"] != "calc" else None
            sub = run_indicator(tgt, src, ctx.client, today, ctx.period, cfg, ctx.stack)
            pv = sub["data"].get("value")
        if pv is None:
            warn.append("Плана не нашёл — линия плана не нарисована")
        else:
            series.insert(0, {"name": pl["name"], "values": [_num_out(pv)] * len(labels), "color": "blue", "dashed": True, "area": False})
    if not labels:
        warn.append("Нет листов за период")
    return {"labels": labels, "series": series, "unit": ind["unit"]}


def _match(cell: str, op: str, val: str) -> bool:
    c = str(cell).strip()
    cl, vl = c.casefold(), val.strip().casefold()
    if op == "empty":
        return not c
    if op == "not_empty":
        return bool(c)
    if op == "eq":
        return cl == vl
    if op == "ne":
        return cl != vl
    if op == "contains":
        return vl in cl
    if op == "not_contains":
        return vl not in cl
    if op == "in":
        return cl in {x.strip().casefold() for x in val.split(",") if x.strip()}
    a, b = to_number(c), to_number(val)
    if a is None or b is None:
        return False
    return {"gt": a > b, "ge": a >= b, "lt": a < b, "le": a <= b}[op]


def _run_table(ind, res, warn):
    rng = parse_range(ind["range"])
    rows_out: list[list[str]] = []
    header: list[str] | None = None
    for name, grid in res.grids:
        block = cut(grid, rng)
        if ind["header"] and block:
            header = header or block[0]
            block = block[1:]
        rows_out += [r for r in block if any(str(c).strip() for c in r)]
    width = (len(rows_out[0]) if rows_out else (len(header) if header else 1)) if rng[2] >= BIG else rng[2] - rng[0] + 1
    if header is None:
        header = [idx_to_col(rng[0] + i) for i in range(width)]
    for f in ind["filters"]:
        if not f["col"]:
            continue
        k = col_to_idx(f["col"]) - rng[0]
        if not 0 <= k < width:
            warn.append(f"Фильтр: колонки {f['col']} нет в диапазоне {ind['range']}")
            continue
        rows_out = [r for r in rows_out if _match(r[k], f["op"], f["value"])]
    s = ind["sort"]
    if s["col"]:
        k = col_to_idx(s["col"]) - rng[0]
        if 0 <= k < width:
            def key(r):
                n = to_number(r[k])
                return (0, n, "") if n is not None else (1, 0, str(r[k]).casefold())
            rows_out.sort(key=key, reverse=s["dir"] == "desc")
    pick = [c - rng[0] for c in parse_cols(ind["columns"]) if 0 <= c - rng[0] < width] or list(range(width))
    total = len(rows_out)
    rows_out = rows_out[:ind["limit"]]
    vf = [c - rng[0] for c in parse_cols(ind["viewer_filters"]) if 0 <= c - rng[0] < width]
    out_cols = [header[i] if i < len(header) else idx_to_col(rng[0] + i) for i in pick]
    filters = []
    for i in vf:
        if i in pick:
            vals = sorted({str(r[i]).strip() for r in rows_out if str(r[i]).strip()}, key=str.casefold)[:200]
            filters.append({"col": pick.index(i), "name": out_cols[pick.index(i)], "values": vals})
    if total > ind["limit"]:
        warn.append(f"Строк {total}, показано первых {ind['limit']}")
    return {"columns": out_cols, "rows": [[r[i] for i in pick] for r in rows_out], "filters": filters, "total": total}


# ---------- под виджет ----------
def shape(wtype: str, ind: dict, out: dict) -> dict:
    d = out["data"]
    if ind["type"] == "planfact":                 # план и факт: цилиндры, полосы, проценты
        plan, fact = d.get("plan"), d.get("fact")
        pct = round(fact / plan * 100, 1) if plan and fact is not None else None
        if wtype in ("vbar", "progress"):
            return {"rows": [{"label": d.get("name") or "План", "value": fact or 0, "total": plan or 0}], "unit": d.get("unit")}
        if wtype == "eff":
            return {"value": fact, "total": plan, "pct": pct, "label": d.get("name"), "unit": d.get("unit")}
        cap = d.get("caption") or ""
        if fact is not None and plan:
            cap = f"{fact:g} из {plan:g}" + (f" · {cap}" if cap else "")
        return {"value": pct, "unit": "%", "caption": cap}
    if wtype in ("kpi", "gauge", "pbar", "fpy", "custom"):
        return d
    if wtype in ("bars", "columns"):
        cats = d["categories"]
        return {"categories": cats, "unit": d["unit"], **({"max": d["max"]} if d["max"] else {}),
                "rows": [{"label": r["label"], "values": {c: (r["vals"][i] or 0) for i, c in enumerate(cats)}} for r in d["rows"]]}
    if wtype == "progress":
        top = d["max"] or 100
        return {"rows": [{"label": r["label"], "value": r["vals"][0] or 0, "total": r["total"] if r["total"] is not None else top}
                         for r in d["rows"]]}
    if wtype == "vbar":
        top = d["max"] or 100
        return {"rows": [{"label": r["label"], "value": r["vals"][0] or 0, "total": r["total"] if r["total"] is not None else top}
                         for r in d["rows"]]}
    if wtype == "hbars":                          # горизонтальные полосы: значение и красный остаток до нормы
        return {"rows": [{"label": r["label"], "value": r["vals"][0] or 0, "total": r["total"]} for r in d["rows"]],
                "unit": d.get("unit")}
    if wtype == "eff":                            # эффективность: крупное число и мини-гистограмма по строкам
        if "rows" not in d:                       # показатель — одно число: только крупное значение
            return d
        return {"rows": [{"label": r["label"], "value": r["vals"][0] or 0} for r in d["rows"]], "unit": d.get("unit")}
    if wtype == "pie":
        return {"slices": [{"label": r["label"], "value": r["vals"][0] or 0} for r in d["rows"] if (r["vals"][0] or 0) > 0],
                "unit": d["unit"]}
    if wtype == "stages":
        return {"stages": [{"name": r["label"], "count": r["vals"][0] or 0} for r in d["rows"]]}
    return d


def fetch_widget(cfg: dict, widget: dict, scope: list[str] | None, client, today: dt.date | None = None, period: Period | None = None) -> dict:
    """Данные для виджета с источником-таблицей."""
    q = widget.get("query") or {}
    ind = next((i for i in cfg.get("indicators", []) if i["id"] == q.get("indicator")), None)
    if ind is None:
        raise AppError("Не выбран показатель. Откройте настройку виджета и выберите, откуда брать цифры.", "E-NOIND")
    if ind["type"] not in IND_FOR_WIDGET.get(widget["type"], []):
        raise AppError("Тип показателя не подходит этому виджету. Выберите другой показатель.", "E-IND")
    src = next((s for s in cfg["sources"] if s["id"] == ind["source"]), None)
    if src is None and ind["type"] != "calc":
        raise AppError("У показателя не выбран источник", "E-NOSRC")
    if ind.get("section") and scope is not None and ind["section"] not in scope:
        raise AppError("Этот показатель относится к другому участку и не входит в выбранный раздел", "E-SCOPE")
    out = run_indicator(ind, src, client, today, period, cfg)
    return shape(widget["type"], ind, out)
