"""Какие права нужны, чтобы заменить старые общие настройки новыми.

Сравниваем по частям: каждое различие требует своей галочки. Так роль, которой разрешено только двигать виджеты,
не сможет заодно переименовать участок, даже если интерфейс её об этом попросит.
"""
from __future__ import annotations

GEOM = ("x", "y", "w", "h")


def _by_id(items: list[dict]) -> dict[str, dict]:
    return {i["id"]: i for i in items}


def required_perms(old: dict, new: dict) -> set[str]:
    need: set[str] = set()
    if new.get("theme") != old.get("theme"):
        need.add("edit_appearance")
    if new.get("sources") != old.get("sources"):
        need.add("edit_sources")
    if new.get("indicators") != old.get("indicators"):
        need.add("edit_indicators")

    osec, nsec = _by_id(old["sections"]), _by_id(new["sections"])
    added_sec, removed_sec = set(nsec) - set(osec), set(osec) - set(nsec)
    if added_sec:
        need.add("create_sections")
    if removed_sec:
        need.add("delete_sections")
    for sid in set(osec) & set(nsec):
        o, n = osec[sid], nsec[sid]
        if o["title"] != n["title"]:
            need.add("rename_sections")
        if [i for i in o["include"] if i in nsec] != n["include"]:      # удалённый участок сам выпадает из суммы
            need.add("edit_total")
    if [s for s in nsec if s in osec] != [s for s in osec if s in nsec]:
        need.add("rename_sections")                     # порядок участков

    otab, ntab = _by_id(old["tabs"]), _by_id(new["tabs"])
    for tid in set(ntab) - set(otab):                   # новые вкладки: у нового участка они создаются вместе с ним
        if ntab[tid]["section"] not in added_sec:
            need.add("manage_tabs")
    for tid in set(otab) - set(ntab):
        if otab[tid]["section"] not in removed_sec:
            need.add("manage_tabs")
    for tid in set(otab) & set(ntab):
        o, n = otab[tid], ntab[tid]
        if (o["title"], o["rows"], o["cols"], o["section"]) != (n["title"], n["rows"], n["cols"], n["section"]):
            need.add("manage_tabs")
        ow, nw = _by_id(o["widgets"]), _by_id(n["widgets"])
        grew = set(nw) - set(ow)
        gone = set(ow) - set(nw)
        if grew or gone:
            need.add("add_widgets")
        for wid in set(ow) & set(nw):
            a, b = ow[wid], nw[wid]
            if {k: v for k, v in a.items() if k not in GEOM} != {k: v for k, v in b.items() if k not in GEOM}:
                need.add("edit_widgets")
            if any(a[k] != b[k] for k in GEOM) and not (grew or gone):
                need.add("edit_layout")                 # при добавлении/удалении соседей сдвигаются сами
    # порядок вкладок внутри участка
    for sid in nsec:
        oo = [t["id"] for t in old["tabs"] if t["section"] == sid and t["id"] in ntab]
        nn = [t["id"] for t in new["tabs"] if t["section"] == sid and t["id"] in otab]
        if oo != nn:
            need.add("manage_tabs")
    return need
