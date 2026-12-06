"""Правило выбора листа: какой лист (или листы) таблицы брать сегодня.

Листы в таблицах меняются от недели к неделе и от месяца к месяцу, поэтому лист задаётся не именем, а правилом:

  fixed     конкретный лист (по названию или по gid из ссылки)
  template  название строится из сегодняшней даты: «{Месяц}», «{Месяц} {ГГГГ}», «Неделя {Нед}»
  latest    самый свежий лист, в названии которого программа узнала дату или месяц
  period    ВСЕ листы за период (текущий месяц, год…) — для сумм по неделям
  contains  лист, в названии которого есть заданный текст
  position  по месту среди вкладок: «последний», «2-й с конца»…
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass

from ..errors import AppError
from .sheets import SheetInfo

MODES = {
    "fixed": "Конкретный лист",
    "template": "По шаблону названия и дате",
    "latest": "Самый свежий по дате в названии",
    "period": "Все листы за период",
    "contains": "Название содержит текст",
    "position": "По месту среди вкладок",
}
UNITS = {"day": "день", "week": "неделя", "month": "месяц", "year": "год"}
PERIOD_UNITS = {**UNITS, "auto": "как выбрано вверху"}   # для режима «все листы за период»

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
MONTHS_NOM = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"]
MONTHS_SHORT = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]
_MONTH_RE = re.compile(r"(?<![а-яё])(янв|фев|мар|апр|мая|май|июн|июл|авг|сен|окт|ноя|дек)[а-яё]*", re.I)
_MONTH_IDX = {"янв": 1, "фев": 2, "мар": 3, "апр": 4, "мая": 5, "май": 5, "июн": 6, "июл": 7, "авг": 8,
              "сен": 9, "окт": 10, "ноя": 11, "дек": 12}

DEFAULT_RULE = {"mode": "fixed", "name": "", "gid": None, "template": "{Месяц}", "unit": "month", "shift": 0,
                "text": "", "from": "end", "n": 1, "week_len": 5, "year": None, "follow": True}


def clean_rule(raw) -> dict:
    r = dict(DEFAULT_RULE)
    if isinstance(raw, dict):
        if raw.get("mode") in MODES:
            r["mode"] = raw["mode"]
        for k in ("name", "template", "text"):
            if isinstance(raw.get(k), str):
                r[k] = raw[k].strip()[:120]
        if raw.get("unit") in PERIOD_UNITS:
            r["unit"] = raw["unit"]
        if "follow" in raw:
            r["follow"] = bool(raw["follow"])
        if raw.get("from") in ("start", "end"):
            r["from"] = raw["from"]
        for k, lo, hi in (("shift", -120, 120), ("n", 1, 200), ("week_len", 1, 7)):
            try:
                r[k] = max(lo, min(hi, int(raw.get(k, r[k]))))
            except (TypeError, ValueError):
                pass
        g = raw.get("gid")
        r["gid"] = int(g) if isinstance(g, (int, float, str)) and str(g).strip().lstrip("-").isdigit() else None
        y = raw.get("year")
        r["year"] = int(y) if isinstance(y, (int, str)) and str(y).isdigit() and 2000 <= int(y) <= 2100 else None
    return r


# ---------- период всего дашборда («эта неделя», «прошлый месяц»…) ----------
PERIOD_KINDS = {"this_week": "Эта неделя", "last_week": "Прошлая неделя", "this_month": "Этот месяц",
                "last_month": "Прошлый месяц", "this_year": "Этот год", "last_year": "Прошлый год", "custom": "Свой период"}
DEFAULT_PERIOD = {"kind": "this_month", "from": "", "to": ""}


def clean_period(raw) -> dict:
    p = dict(DEFAULT_PERIOD)
    if isinstance(raw, dict) and raw.get("kind") in PERIOD_KINDS:
        p["kind"] = raw["kind"]
        if p["kind"] == "custom":
            try:
                a, b = dt.date.fromisoformat(str(raw.get("from"))), dt.date.fromisoformat(str(raw.get("to")))
                p["from"], p["to"] = (min(a, b).isoformat(), max(a, b).isoformat())
            except ValueError:
                p["kind"] = DEFAULT_PERIOD["kind"]
    return p


@dataclass(frozen=True)
class Period:
    kind: str
    start: dt.date
    end: dt.date
    ref: dt.date          # «сегодня» для правил выбора листа: сегодня, если период идёт сейчас, иначе его край
    label: str


def fmt_range(a: dt.date, b: dt.date, today: dt.date) -> str:
    if a == b:
        return f"{a.day} {MONTHS[a.month - 1]}" + ("" if a.year == today.year else f" {a.year}")
    if a.year == b.year and a.month == b.month:
        s = f"{a.day}–{b.day} {MONTHS[b.month - 1]}"
    else:
        s = f"{a.day} {MONTHS_SHORT[a.month - 1]} – {b.day} {MONTHS_SHORT[b.month - 1]}"
    return s + ("" if b.year == today.year else f" {b.year}")


def resolve_period(raw, today: dt.date) -> Period:
    p = clean_period(raw)
    k = p["kind"]
    if k == "custom":
        a, b = dt.date.fromisoformat(p["from"]), dt.date.fromisoformat(p["to"])
    else:
        unit, shift = {"this_week": ("week", 0), "last_week": ("week", -1), "this_month": ("month", 0),
                       "last_month": ("month", -1), "this_year": ("year", 0), "last_year": ("year", -1)}[k]
        a, b = period_of(today, unit, shift, 7)
    ref = today if a <= today <= b else (b if b < today else a)
    if k.endswith("month"):
        label = f"{MONTHS_NOM[a.month - 1]} {a.year}"
    elif k.endswith("year"):
        label = f"{a.year} год"
    else:
        label = fmt_range(a, b, today)
    return Period(k, a, b, ref, label)


def period_options(today: dt.date) -> list[dict]:
    out = []
    for k, title in PERIOD_KINDS.items():
        if k == "custom":
            out.append({"kind": k, "title": title, "label": ""})
            continue
        out.append({"kind": k, "title": title, "label": resolve_period({"kind": k}, today).label})
    return out


# ---------- периоды ----------
def week_start(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


def period_of(today: dt.date, unit: str, shift: int, week_len: int = 5) -> tuple[dt.date, dt.date]:
    """Календарный период (начало, конец) относительно сегодняшнего дня; shift = -1 это предыдущий."""
    if unit == "day":
        d = today + dt.timedelta(days=shift)
        return d, d
    if unit == "week":
        s = week_start(today) + dt.timedelta(weeks=shift)
        return s, s + dt.timedelta(days=week_len - 1)
    if unit == "year":
        y = today.year + shift
        return dt.date(y, 1, 1), dt.date(y, 12, 31)
    m = today.year * 12 + today.month - 1 + shift
    y, mo = divmod(m, 12)
    mo += 1
    return dt.date(y, mo, 1), dt.date(y, mo, calendar.monthrange(y, mo)[1])


def _nearest_year(month: int, day: int, today: dt.date) -> int:
    best, bd = today.year, None
    for y in (today.year - 1, today.year, today.year + 1):
        try:
            d = dt.date(y, month, min(day, calendar.monthrange(y, month)[1]))
        except ValueError:
            continue
        dist = abs((d - today).days)
        if bd is None or dist < bd:
            best, bd = y, dist
    return best


_DATE = r"(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?"
_RANGE_RE = re.compile(_DATE + r"\s*(?:-|–|—|по|\.\.)\s*" + _DATE)
_DATE_RE = re.compile(r"(?<!\d)" + _DATE + r"(?!\d)")
_DAYS_RUS = re.compile(r"(\d{1,2})\s*(?:-|–|—)\s*(\d{1,2})\s+([а-яё]+)", re.I)
_YEAR_RE = re.compile(r"(?<!\d)(20\d\d)(?!\d)")


def _mk(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def _yr(y, today, m, d):
    if y is None:
        return _nearest_year(m, d, today)
    y = int(y)
    return y + 2000 if y < 100 else y


def sheet_period(title: str, today: dt.date, year_hint: int | None = None) -> tuple[dt.date, dt.date] | None:
    """Узнаёт дату или период в названии листа. Понимает:
    «09.11-13.11», «9.11.2026», «9–13 ноября», «Ноябрь», «ноя 2026», «2026-11». Иначе None."""
    s = title.strip()
    m = _RANGE_RE.search(s)
    if m:
        d1, m1, y1, d2, m2, y2 = m.groups()
        ya = _yr(year_hint or y1 or y2, today, int(m1), int(d1))
        a = _mk(ya, int(m1), int(d1))
        yb = _yr(year_hint or y2 or y1, today, int(m2), int(d2))
        if a and not (y1 or y2 or year_hint) and int(m2) < int(m1):
            yb = ya + 1
        b = _mk(yb, int(m2), int(d2))
        if a and b and a <= b:
            return a, b
    m = _DAYS_RUS.search(s)
    if m:
        mm = _MONTH_RE.match(m.group(3))
        if mm:
            mo = _MONTH_IDX[mm.group(1).lower()]
            y = year_hint or _yr(_YEAR_RE.search(s).group(1) if _YEAR_RE.search(s) else None, today, mo, int(m.group(1)))
            a, b = _mk(y, mo, int(m.group(1))), _mk(y, mo, int(m.group(2)))
            if a and b and a <= b:
                return a, b
    m = _DATE_RE.search(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        yy = year_hint or _yr(y, today, mo, d)
        a = _mk(yy, mo, d)
        if a:
            return a, a
    m = re.search(r"(?<!\d)(20\d\d)[-./](\d{1,2})(?!\d)", s)
    if m and 1 <= int(m.group(2)) <= 12:
        y, mo = int(m.group(1)), int(m.group(2))
        return dt.date(y, mo, 1), dt.date(y, mo, calendar.monthrange(y, mo)[1])
    m = re.search(r"(?:нед(?:еля|\.)?\s*№?\s*(\d{1,2})|(?<!\d)(\d{1,2})\s*-?\s*(?:я\s+)?нед)", s, re.I)
    if m:
        w = int(m.group(1) or m.group(2))
        y = year_hint or today.year
        try:
            a = dt.date.fromisocalendar(y, w, 1)
            return a, a + dt.timedelta(days=4)
        except ValueError:
            pass
    m = _MONTH_RE.search(s)
    if m:
        mo = _MONTH_IDX[m.group(1).lower()]
        ym = _YEAR_RE.search(s)
        y = year_hint or (int(ym.group(1)) if ym else _nearest_year(mo, 15, today))
        return dt.date(y, mo, 1), dt.date(y, mo, calendar.monthrange(y, mo)[1])
    return None


# ---------- шаблон названия ----------
_TOKEN = re.compile(r"\{(?:(С|По):)?([^{}:]+)\}")


def _fmt(token: str, d: dt.date) -> str | None:
    t = token.strip()
    table = {
        "ГГГГ": f"{d.year}", "YYYY": f"{d.year}", "ГГ": f"{d.year % 100:02d}", "YY": f"{d.year % 100:02d}",
        "ММ": f"{d.month:02d}", "MM": f"{d.month:02d}", "М": f"{d.month}", "M": f"{d.month}",
        "ДД": f"{d.day:02d}", "DD": f"{d.day:02d}", "Д": f"{d.day}", "D": f"{d.day}",
        "Месяц": MONTHS_NOM[d.month - 1].capitalize(), "месяц": MONTHS_NOM[d.month - 1],
        "МЕСЯЦ": MONTHS_NOM[d.month - 1].upper(),
        "Месяца": MONTHS[d.month - 1].capitalize(), "месяца": MONTHS[d.month - 1],
        "Мес": MONTHS_SHORT[d.month - 1].capitalize(), "мес": MONTHS_SHORT[d.month - 1],
        "Нед": f"{d.isocalendar()[1]}", "НН": f"{d.isocalendar()[1]:02d}",
    }
    return table.get(t)


def render_template(tpl: str, start: dt.date, end: dt.date) -> str:
    def rep(m):
        which, token = m.group(1), m.group(2)
        v = _fmt(token, end if which == "По" else start)
        if v is None:
            raise ValueError(f"В шаблоне неизвестная подстановка {{{token}}}")
        return v
    return _TOKEN.sub(rep, tpl)


# ---------- выбор листов ----------
def describe(sheets: list[SheetInfo], today: dt.date, year_hint: int | None = None) -> list[dict]:
    out = []
    for s in sheets:
        p = sheet_period(s.title, today, year_hint)
        out.append({"title": s.title, "gid": s.gid, "hidden": s.hidden,
                    "period": [p[0].isoformat(), p[1].isoformat()] if p else None})
    return out


def pick_sheets(rule: dict, sheets: list[SheetInfo], today: dt.date, span: tuple[dt.date, dt.date] | None = None) -> list[str]:
    """Возвращает названия листов, которые подходят правилу (1 или несколько). Если ничего — понятная ошибка."""
    rule = clean_rule(rule)
    vis = [s for s in sheets if not s.hidden] or list(sheets)
    mode = rule["mode"]
    names = [s.title for s in vis]
    if not vis:
        raise AppError("В таблице нет листов", "E-NOSHEET")

    if mode == "fixed":
        if rule["name"]:
            hit = [s.title for s in sheets if s.title == rule["name"]] or [s.title for s in sheets if s.title.strip().casefold() == rule["name"].casefold()]
            if hit:
                return hit[:1]
            raise AppError(f"Лист «{rule['name']}» не найден. Есть: {_few(names)}", "E-NOSHEET")
        if rule["gid"] is not None:
            hit = [s.title for s in sheets if s.gid == rule["gid"]]
            if hit:
                return hit[:1]
            raise AppError("Лист с таким номером (gid) не найден — возможно, его удалили или переименовали", "E-NOSHEET")
        return [vis[0].title]

    if mode == "template":
        start, end = period_of(today, "month" if rule["unit"] == "auto" else rule["unit"], rule["shift"], rule["week_len"])
        try:
            want = render_template(rule["template"], start, end)
        except ValueError as e:
            raise AppError(str(e), "E-RULE") from e
        hit = [t for t in names if t == want] or [t for t in names if t.strip().casefold() == want.strip().casefold()]
        if hit:
            return hit[:1]
        raise AppError(f"Лист «{want}» не найден. Есть: {_few(names)}", "E-NOSHEET")

    if mode == "contains":
        text = rule["text"].casefold()
        if not text:
            raise AppError("Укажите текст, который должен быть в названии листа", "E-RULE")
        hit = [t for t in names if text in t.casefold()]
        if not hit:
            raise AppError(f"Нет листа, в названии которого есть «{rule['text']}». Есть: {_few(names)}", "E-NOSHEET")
        return [hit[0] if rule["from"] == "start" else hit[-1]]

    if mode == "position":
        n = rule["n"]
        if n > len(names):
            raise AppError(f"В таблице всего {len(names)} лист(ов), а нужен № {n}", "E-NOSHEET")
        return [names[n - 1] if rule["from"] == "start" else names[-n]]

    periods = [(s.title, sheet_period(s.title, today, rule["year"])) for s in vis]
    dated = [(t, p) for t, p in periods if p]
    if mode == "latest":
        past = sorted([(p[0], p[1], i, t) for i, (t, p) in enumerate(dated) if p[0] <= today], key=lambda x: (x[0], x[2]))
        k = rule["shift"]
        idx = len(past) - 1 + (k if k < 0 else 0)          # shift -1 = предыдущий по дате
        if not past or idx < 0:
            raise AppError("Не нашёл листов с датой в названии. Подключите лист вручную (режим «Конкретный лист»).", "E-NOSHEET")
        return [past[idx][3]]

    if mode == "period":
        if rule["unit"] == "auto":
            a, b = span or period_of(today, "month", rule["shift"])
        else:
            a, b = period_of(today, rule["unit"], rule["shift"], 7 if rule["unit"] == "week" else 5)
        hit = [t for t, p in dated if p[0] <= b and p[1] >= a]
        if not hit:
            raise AppError(f"Нет листов за период {a:%d.%m.%Y}–{b:%d.%m.%Y}", "E-NOSHEET")
        return hit
    raise AppError("Неизвестное правило выбора листа", "E-RULE")


def _few(names: list[str], n: int = 6) -> str:
    return ", ".join(f"«{x}»" for x in names[:n]) + (" …" if len(names) > n else "")
