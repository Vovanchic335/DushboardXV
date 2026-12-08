"""Структура настроек дашборда и их проверка.

Общий конфиг (для всех): источники данных, вкладки, виджеты и их места на сетке, общая тема.
Личные настройки: тема только для меня, скрытые виджеты.
Конфиги лежат в JSON; всё, что пришло извне, проходит через validate_*.
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from ..data.engine import clean_indicator
from ..data.rules import clean_period, clean_rule

GRID_COLS = 12          # столбцов сетки по умолчанию; у каждой вкладки своё число (MIN_COLS…MAX_COLS)
MIN_COLS, MAX_COLS = 6, 48
DEFAULT_ROWS = 24
MIN_ROWS, MAX_ROWS = 12, 120
MAX_Y = 400            # виджеты могут уходить ниже экрана: окно тогда прокручивается
SCHEMA = 6
FS_MIN, FS_MAX = 60, 240          # размер шрифта виджета, % от обычного
REFRESH_CHOICES = (30, 60, 300, 900)
ROTATE_CHOICES = (0, 15, 30, 60, 120)
DEFAULT_SECTION = {"id": "altey01", "title": "Алтей - 01", "kind": "section", "include": []}
TOTAL_SECTION_ID = "all"
DEFAULT_TOTAL = {"id": TOTAL_SECTION_ID, "title": "Производство", "kind": "total", "include": ["altey01"]}

# Типы виджетов: размеры по умолчанию и минимальные (в клетках сетки)
WIDGET_TYPES = {
    "kpi":      {"title": "Показатель",           "w": 3, "h": 4,  "min_w": 2, "min_h": 3},
    "progress": {"title": "Полосы прогресса",     "w": 5, "h": 6,  "min_w": 3, "min_h": 4},
    "vbar":     {"title": "Цилиндр прогресса",    "w": 4, "h": 8,  "min_w": 3, "min_h": 5},
    "stages":   {"title": "Этапы",                "w": 5, "h": 10, "min_w": 3, "min_h": 6},
    "line":     {"title": "График-линия",         "w": 7, "h": 10, "min_w": 4, "min_h": 6},
    "bars":     {"title": "Столбцы по категориям", "w": 7, "h": 10, "min_w": 4, "min_h": 6},
    "table":    {"title": "Таблица",              "w": 7, "h": 10, "min_w": 4, "min_h": 5},
    "pie":      {"title": "Круговая диаграмма",   "w": 4, "h": 10, "min_w": 3, "min_h": 6},
    "columns":  {"title": "Столбчатая диаграмма", "w": 6, "h": 10, "min_w": 3, "min_h": 6},
    "gauge":    {"title": "Спидометр",            "w": 4, "h": 8,  "min_w": 3, "min_h": 5},
    "pbar":     {"title": "Прогресс-бар",         "w": 6, "h": 4,  "min_w": 3, "min_h": 3},
    "fpy":      {"title": "FPY (брак, %)",        "w": 4, "h": 5,  "min_w": 3, "min_h": 4},
    "custom":   {"title": "Свой виджет",          "w": 4, "h": 6,  "min_w": 2, "min_h": 3},
    "hbars":    {"title": "Горизонтальные полосы", "w": 6, "h": 10, "min_w": 3, "min_h": 5},
    "eff":      {"title": "Эффективность",        "w": 4, "h": 6,  "min_w": 2, "min_h": 4},
}
RULE_OPS = ("gt", "ge", "lt", "le", "eq", "ne")
RULE_COLORS = ("ok", "bad", "peach", "blue", "mint", "lav", "text")

SOURCE_TYPES = {
    "demo": "Тестовые данные",
    "sheets": "Google-таблица",
    "manual": "Ручной ввод (как в таблице)",
}
IMPLEMENTED_SOURCES = {"demo", "sheets", "manual"}

ACCENTS = ("blue", "mint", "peach", "lav", "gold", "bad")
PALETTE_KEYS = ("bg", "panel", "panel2", "text", "muted", "blue", "mint", "peach", "lav", "ok", "bad")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _int(v, default: int, lo: int, hi: int) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = default
    return max(lo, min(hi, n))


def _str(v, default: str = "", limit: int = 80) -> str:
    return (default if v is None else str(v)).strip()[:limit]


def validate_theme(raw, allow_none_mode: bool) -> dict:
    t = raw if isinstance(raw, dict) else {}
    mode = t.get("mode")
    if mode not in ("dark", "light"):
        mode = None if allow_none_mode else "dark"
    palette = {}
    pal = t.get("palette")
    if isinstance(pal, dict):
        for k, v in pal.items():
            if k in PALETTE_KEYS and isinstance(v, str) and HEX.match(v):
                palette[k] = v.lower()
    return {"mode": mode, "palette": palette, "image": validate_image(t.get("image"))}


def validate_image(raw) -> dict:
    """Фон программы: файл из папки с картинками. Имя файла — только имя (без пути): так нельзя выйти за пределы папки."""
    r = raw if isinstance(raw, dict) else {}
    name = str(r.get("file") or "").strip()[:200]
    if name != Path(name).name or name in (".", ".."):
        name = ""
    return {"file": name, "folder": str(r.get("folder") or "").strip()[:400],
            "dim": _int(r.get("dim"), 35, 0, 90), "blur": _int(r.get("blur"), 0, 0, 24), "card": _int(r.get("card"), 100, 40, 100)}


def _validate_widget(raw, rows: int, cols: int, source_ids: list[str], seen: set[str]) -> dict | None:
    if not isinstance(raw, dict):
        return None
    wtype = raw.get("type")
    meta = WIDGET_TYPES.get(wtype)
    if not meta:
        return None
    wid = _str(raw.get("id"), limit=60) or new_id("w")
    if wid in seen:
        wid = new_id("w")
    seen.add(wid)
    k = cols / GRID_COLS                      # размеры по умолчанию и минимумы заданы для 12 столбцов
    min_w = min(cols, max(1, round(meta["min_w"] * k)))
    w = _int(raw.get("w"), min(cols, round(meta["w"] * k)), min_w, cols)
    h = _int(raw.get("h"), meta["h"], meta["min_h"], rows)
    x = _int(raw.get("x"), 0, 0, cols - w)
    y = _int(raw.get("y"), 0, 0, MAX_Y - h)
    source = raw.get("source")
    if source not in source_ids:
        source = source_ids[0]
    style = raw.get("style") if isinstance(raw.get("style"), dict) else {}
    accent = style.get("accent") if style.get("accent") in ACCENTS else None
    query = raw.get("query") if isinstance(raw.get("query"), dict) else {}
    params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
    params = _json_safe(params)
    rules = clean_rules(raw.get("params", {}).get("rules") if isinstance(raw.get("params"), dict) else None)
    if rules:
        params["rules"] = rules
    for key in ("min", "max"):                      # шкалы спидометра и прогресс-бара
        v = params.get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
            params.pop(key)
    out_style = {"accent": accent} if accent else {}
    for key in ("c1", "c2"):                       # свои цвета: точная настройка RGB в интерфейсе
        v = style.get(key)
        if isinstance(v, str) and HEX.match(v):
            out_style[key] = v.lower()
    if style.get("grad") is True and "c1" in out_style:
        out_style["grad"] = True
        out_style["angle"] = _int(style.get("angle"), 90, 0, 360)
    for key in ("fs", "fsn"):
        if style.get(key) not in (None, ""):
            v = _int(style.get(key), 100, FS_MIN, FS_MAX)
            if v != 100:
                out_style[key] = v
    return {
        "id": wid, "type": wtype, "title": _str(raw.get("title"), meta["title"]) or meta["title"],
        "source": source, "query": _json_safe(query), "params": params,
        "style": out_style,
        "x": x, "y": y, "w": w, "h": h,
    }


def clean_rules(raw) -> list[dict]:
    """Условия цвета числа: «если больше 90 — зелёный». Первое подошедшее правило красит число."""
    out = []
    for r in (raw if isinstance(raw, list) else [])[:10]:
        if not isinstance(r, dict) or r.get("op") not in RULE_OPS or r.get("color") not in RULE_COLORS:
            continue
        try:
            val = float(str(r.get("value")).replace(",", "."))
        except ValueError:
            continue
        out.append({"op": r["op"], "value": int(val) if val.is_integer() else val, "color": r["color"]})
    return out


def _plain(v, depth: int = 0):
    """Простое значение: строка/число/логическое/список/словарь простых (ячейки ручной таблицы, блоки виджета)."""
    if isinstance(v, str):
        return v[:500]
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, list) and depth < 3:
        return [_plain(x, depth + 1) for x in v[:200]]
    if isinstance(v, dict) and depth < 3:
        return {str(k)[:60]: _plain(x, depth + 1) for k, x in list(v.items())[:50]}
    return None


def _json_safe(d: dict, depth: int = 0) -> dict:
    """Оставляем только простые значения (строки, числа, логические, списки, словари)."""
    out = {}
    for k, v in d.items():
        k = str(k)[:60]
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v[:500] if isinstance(v, str) else v
        elif isinstance(v, list) and depth < 3:
            out[k] = [_plain(x, 0) for x in v[:200]]
        elif isinstance(v, dict) and depth < 3:
            out[k] = _json_safe(v, depth + 1)
    return out


def validate_config(raw) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Настройки должны быть объектом")
    cfg: dict = {"schema": SCHEMA, "revision": _int(raw.get("revision"), 0, 0, 10**9)}

    sources, seen_src = [], set()
    for s in raw.get("sources") or []:
        if not isinstance(s, dict):
            continue
        sid = _str(s.get("id"), limit=60) or new_id("src")
        if sid in seen_src:
            sid = new_id("src")
        seen_src.add(sid)
        stype = s.get("type") if s.get("type") in SOURCE_TYPES else ("demo" if s.get("type") == "demo" or not s.get("type") else "sheets")
        opts = s.get("options") if isinstance(s.get("options"), dict) else {}
        sources.append({"id": sid, "name": _str(s.get("name"), "Источник") or "Источник", "type": stype,
                        "url": _str(s.get("url"), limit=500), "rule": clean_rule(s.get("rule")), "options": _json_safe(opts)})
    if not sources:
        sources.append({"id": "demo", "name": "Тестовые данные", "type": "demo", "url": "", "options": {}})
    cfg["sources"] = sources
    source_ids = [s["id"] for s in sources]
    inds, seen_ind = [], set()
    for i in raw.get("indicators") or []:
        ci = clean_indicator(i, source_ids, seen_ind)
        if ci:
            inds.append(ci)
    cfg["indicators"] = inds

    sections, seen_sec = [], set()
    for sec in raw.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        sid = _str(sec.get("id"), limit=60) or new_id("sec")
        if sid in seen_sec:
            sid = new_id("sec")
        seen_sec.add(sid)
        kind = "total" if sec.get("kind") == "total" and not any(x["kind"] == "total" for x in sections) else "section"
        sections.append({"id": sid, "title": _str(sec.get("title"), "Участок", 40) or "Участок", "kind": kind,
                         "include": [str(i) for i in (sec.get("include") or []) if isinstance(i, str)]})
    if not any(x["kind"] == "section" for x in sections):
        sections.append(dict(DEFAULT_SECTION))
    if not any(x["kind"] == "total" for x in sections):
        sections.insert(0, dict(DEFAULT_TOTAL, include=[x["id"] for x in sections]))
    plain = [x["id"] for x in sections if x["kind"] == "section"]
    for x in sections:                      # в «Производство» входят только настоящие участки
        x["include"] = [i for i in x["include"] if i in plain] if x["kind"] == "total" else []
    cfg["sections"] = sections
    section_ids = [x["id"] for x in sections]

    tabs, seen_tabs, seen_w = [], set(), set()
    for t in raw.get("tabs") or []:
        if not isinstance(t, dict):
            continue
        tid = _str(t.get("id"), limit=60) or new_id("tab")
        if tid in seen_tabs:
            tid = new_id("tab")
        seen_tabs.add(tid)
        rows = _int(t.get("rows"), DEFAULT_ROWS, MIN_ROWS, MAX_ROWS)
        cols = _int(t.get("cols"), GRID_COLS, MIN_COLS, MAX_COLS)
        widgets = []
        for w in t.get("widgets") or []:
            vw = _validate_widget(w, rows, cols, source_ids, seen_w)
            if vw:
                widgets.append(vw)
        section = t.get("section") if t.get("section") in section_ids else section_ids[0]
        tabs.append({"id": tid, "section": section, "title": _str(t.get("title"), "Вкладка", 40) or "Вкладка",
                     "rows": rows, "cols": cols, "widgets": widgets})
    if not tabs:
        tabs.append({"id": new_id("tab"), "section": section_ids[0], "title": "Главная", "rows": DEFAULT_ROWS, "cols": GRID_COLS, "widgets": []})
    cfg["tabs"] = tabs
    cfg["theme"] = validate_theme(raw.get("theme"), allow_none_mode=False)
    return cfg


def validate_personal(raw) -> dict:
    p = raw if isinstance(raw, dict) else {}
    hidden = [str(x)[:60] for x in (p.get("hidden") or []) if isinstance(x, str)][:500]
    tab = p.get("tab")
    refresh = _int(p.get("refresh"), 300, 5, 86400)
    return {"theme": validate_theme(p.get("theme"), allow_none_mode=True),
            "hidden": hidden, "tab": tab[:60] if isinstance(tab, str) else None,
            "period": clean_period(p.get("period")),
            "refresh": refresh if refresh in REFRESH_CHOICES else 300,        # автообновление данных, секунд
            "font": _int(p.get("font"), 100, 70, 160),                         # общий размер шрифта данных, %
            "rotate": _int(p.get("rotate"), 0, 0, 600) if _int(p.get("rotate"), 0, 0, 600) in ROTATE_CHOICES else 0}   # листание вкладок в режиме показа, сек


def default_personal() -> dict:
    return validate_personal({})
