"""Сравнение версий.

Правило (утверждено): версия читается как ДЕСЯТИЧНОЕ число.
    0.1 < 0.2 < … < 0.9 < 1.0        0.15 < 0.2 < 0.21        0.10 равно 0.1
Если частей больше двух (1.2.3), всё после первой точки склеивается в дробь: 1.23.
Если правило изменится, менять надо только этот файл.
"""
import re
from decimal import Decimal

_RE = re.compile(r"^\d+(?:\.\d+)*$")


def parse_version(text) -> Decimal:
    s = str(text).strip().replace(",", ".")
    if s[:1] in ("v", "V"):
        s = s[1:]
    if not _RE.match(s):
        raise ValueError(f"Неверный формат версии: {text!r}")
    head, *tail = s.split(".")
    return Decimal(head + ("." + "".join(tail) if tail else ""))


def compare_versions(a, b) -> int:
    """-1: a старше b, 0: равны, 1: a новее b."""
    pa, pb = parse_version(a), parse_version(b)
    return (pa > pb) - (pa < pb)
