"""Безопасные формулы «как в Экселе» для вычисляемых показателей.

Примеры:  факт / план * 100
          если(факт >= план; 100; факт / план * 100)
          если(и(день > 5; план > 0); окр(факт / план * 100; 1); 0)
          макс(0; план - факт)

Что понимает: числа, имена переменных, + - * / ^ (степень) %, скобки, сравнения (> < >= <= = <> !=),
«и», «или», «не» (и просто and / or / not), функции (по-русски и по-английски):
  если(условие; да; нет)  и(...)  или(...)  не(x)  окр(x; знаков)  мин(...)  макс(...)  сумма(...)  среднее(...)
  модуль(x)  корень(x)  пол(x)  потолок(x)
Разделитель аргументов — «;» или «,». Десятичную запятую (0,5) понимает только формула без функций; в остальных случаях пишите точку: 0.5.

Выполняется НЕ через eval: формула разбирается в дерево, и допускаются только разрешённые узлы.
"""
from __future__ import annotations

import ast
import math
import re

MAX_LEN = 240
MAX_NODES = 200
NAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁё_][A-Za-zА-Яа-яЁё_0-9]{0,29}$")


class FormulaError(ValueError):
    """Ошибка в формуле: текст понятен человеку."""


def _if(c, a=None, b=0):
    return a if c else b


def _and(*a):
    return all(a)


def _or(*a):
    return any(a)


def _not(x):
    return not x


def _round(x, n=0):
    n = int(n)
    m = 10 ** n
    return math.floor(abs(x) * m + 0.5) / m * (1 if x >= 0 else -1)   # «школьное» округление, как в Экселе


def _min(*a):
    return min(a)


def _max(*a):
    return max(a)


def _sum(*a):
    return sum(a)


def _avg(*a):
    return sum(a) / len(a)


def _sqrt(x):
    if x < 0:
        raise FormulaError("Корень из отрицательного числа")
    return math.sqrt(x)


FUNCS = {
    "_if_": _if, "если": _if, "if": _if,
    "и": _and, "and": _and, "или": _or, "or": _or, "не": _not, "not": _not,
    "окр": _round, "round": _round,
    "мин": _min, "min": _min, "макс": _max, "max": _max,
    "сумма": _sum, "sum": _sum, "среднее": _avg, "avg": _avg,
    "модуль": abs, "abs": abs, "корень": _sqrt, "sqrt": _sqrt,
    "пол": math.floor, "floor": math.floor, "потолок": math.ceil, "ceil": math.ceil,
}
FUNC_LIST = ["если", "и", "или", "не", "окр", "мин", "макс", "сумма", "среднее", "модуль", "корень", "пол", "потолок"]
CONSTS = {"истина": 1, "ложь": 0, "true": 1, "false": 0, "пи": math.pi, "pi": math.pi}


def _prepare(expr: str) -> str:
    s = str(expr or "").strip()
    if not s:
        raise FormulaError("Формула пустая")
    if len(s) > MAX_LEN:
        raise FormulaError(f"Формула слишком длинная (не больше {MAX_LEN} знаков)")
    s = s.replace("×", "*").replace("÷", "/").replace("−", "-").replace("≥", ">=").replace("≤", "<=").replace("≠", "!=")
    s = s.replace("<>", "!=").replace(";", ",").replace("^", "**")        # «^» — степень, и она сильнее «+»
    s = re.sub(r"(?<=\d),(?=\d)(?![^()]*\d,\s*\d)", ".", s) if re.fullmatch(r"[\d,\s+\-*/().]*", s) else s
    s = re.sub(r"(?<![<>=!])=(?!=)", "==", s)
    s = re.sub(r"(?<![\w.])если\s*\(", "_if_(", s, flags=re.I)
    s = re.sub(r"(?<=\d)%", "/100", s)
    return s


_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b}
_CMP = {ast.Gt: lambda a, b: a > b, ast.Lt: lambda a, b: a < b, ast.GtE: lambda a, b: a >= b,
        ast.LtE: lambda a, b: a <= b, ast.Eq: lambda a, b: abs(a - b) < 1e-9, ast.NotEq: lambda a, b: abs(a - b) >= 1e-9}


def _parse(expr: str) -> ast.Expression:
    s = _prepare(expr)
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError:
        raise FormulaError("Формула написана неверно: проверьте скобки, знаки и «;» между аргументами") from None
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise FormulaError("Формула слишком сложная")
    return tree


def names_in(expr: str) -> set[str]:
    """Имена переменных, которые использует формула (без функций и констант)."""
    out: set[str] = set()
    for n in ast.walk(_parse(expr)):
        if isinstance(n, ast.Name) and n.id.casefold() not in CONSTS and n.id != "_if_":
            out.add(n.id)
    funcs = {n.func.id for n in ast.walk(_parse(expr)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return {x for x in out if x not in funcs}


def _eval(node, env):
    if isinstance(node, ast.Expression):
        return _eval(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return int(node.value)
        if isinstance(node.value, (int, float)):
            return node.value
        raise FormulaError("Текст в формулах пока не поддерживается — только числа")
    if isinstance(node, ast.Name):
        key = node.id
        if key in env:
            return env[key]
        low = {k.casefold(): v for k, v in env.items()}
        if key.casefold() in low:
            return low[key.casefold()]
        if key.casefold() in CONSTS:
            return CONSTS[key.casefold()]
        raise FormulaError(f"Неизвестное имя «{key}»")
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -v
        if isinstance(node.op, ast.UAdd):
            return +v
        if isinstance(node.op, ast.Not):
            return not v
        raise FormulaError("Такая операция не поддерживается")
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, env), _eval(node.right, env)
        t = type(node.op)
        if t in _BIN:
            return _BIN[t](a, b)
        if t in (ast.Div, ast.FloorDiv, ast.Mod):
            if b == 0:
                raise FormulaError("Деление на ноль")
            return a / b if t is ast.Div else (a // b if t is ast.FloorDiv else a % b)
        if t in (ast.Pow, ast.BitXor):               # «^» как в Экселе
            if abs(b) > 10 or abs(a) > 1e9:
                raise FormulaError("Слишком большая степень")
            return a ** b
        raise FormulaError("Такая операция не поддерживается")
    if isinstance(node, ast.BoolOp):
        vals = [_eval(v, env) for v in node.values]
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, env)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval(comp, env)
            f = _CMP.get(type(op))
            if f is None:
                raise FormulaError("Такое сравнение не поддерживается")
            if not f(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        return _eval(node.body, env) if _eval(node.test, env) else _eval(node.orelse, env)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise FormulaError("Так вызывать функции нельзя")
        fn = FUNCS.get(node.func.id) or FUNCS.get(node.func.id.casefold())
        if fn is None:
            raise FormulaError(f"Неизвестная функция «{node.func.id}». Есть: {', '.join(FUNC_LIST)}")
        if fn is _if:                                # «ленивое» если: ветка, которая не нужна, не считается (деление на ноль в ней не мешает)
            a = node.args
            if not 2 <= len(a) <= 3:
                raise FormulaError("если(условие; да; нет) — нужно 2 или 3 аргумента")
            return _eval(a[1], env) if _eval(a[0], env) else (_eval(a[2], env) if len(a) == 3 else 0)
        args = [_eval(a, env) for a in node.args]
        try:
            return fn(*args)
        except FormulaError:
            raise
        except (TypeError, ValueError, ZeroDivisionError):
            raise FormulaError(f"Функция «{node.func.id}» вызвана неверно") from None
    raise FormulaError("В формуле есть то, что не поддерживается")


def evaluate(expr: str, env: dict[str, float]) -> float:
    """Считает формулу. env: имя → число. Возвращает число (логическое превращается в 1/0)."""
    v = _eval(_parse(expr), env)
    if isinstance(v, bool):
        v = int(v)
    if not isinstance(v, (int, float)) or math.isnan(v) or math.isinf(v):
        raise FormulaError("Формула не даёт числа")
    return float(v)


def check(expr: str, keys: list[str]) -> None:
    """Проверка при настройке: формула разбирается, все имена известны. Деление на ноль здесь не считается ошибкой."""
    tree = _parse(expr)
    known = {k.casefold() for k in keys} | set(CONSTS)
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id.casefold() not in known and n.id not in FUNCS and n.id.casefold() not in FUNCS and n.id != "_if_":
            raise FormulaError(f"В формуле есть «{n.id}», но такой переменной нет. Добавьте её в список переменных.")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id not in FUNCS and n.func.id.casefold() not in FUNCS:
                raise FormulaError(f"Неизвестная функция «{n.func.id}». Есть: {', '.join(FUNC_LIST)}")
    probe = {k: 1.0 for k in keys}
    try:
        _eval(tree, probe)
    except FormulaError as e:
        if "Деление на ноль" not in str(e):
            raise
