"""ТОЛЬКО ДЛЯ РАЗРАБОТКИ. Открывает интерфейс в обычном браузере (http://127.0.0.1:8765)
с таблицей доступа «в памяти». В сборку не входит и к настоящей таблице не подключается.

  python dev_server.py [--scenario ok|update|off|expired|offline|denied] [--port 8765] [--home ПАПКА]

Пароли в тестовой таблице: БОГ = god; учётки: Админ = admin, Старший = senior, Оператор = oper.
"""
import argparse
import datetime as dt
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.access.memory import MemoryBackend, make_rows  # noqa: E402
from app.api import Api  # noqa: E402
from app.data.engine import idx_to_col  # noqa: E402
from app.data.sheets import FakeSheets  # noqa: E402
from app.ui_bundle import build_html  # noqa: E402


DEV_ROLES = json.dumps({"v": 1, "roles": [
    {"name": "Старший", "color": "#f27a85", "perms": ["manage_accounts", "manage_roles", "edit_layout", "edit_appearance", "edit_sources"]},
    {"name": "Админ", "color": "#7aa6ff", "perms": ["edit_layout", "edit_appearance", "manage_sections", "edit_sources"]},
    {"name": "Оператор", "color": "#6fd3b0", "perms": ["edit_layout"]},
    {"name": "Пользователь", "color": "#9aa4bd", "perms": []},
]}, ensure_ascii=False)
DEV_ACCOUNTS = "Админ: admin: Админ\nСтарший: senior: Старший\nОператор: oper: Оператор"


def dev_books() -> dict:
    """Тестовые «таблицы» под три ссылки заказчика: адреса ячеек совпадают с настоящими книгами,
    чтобы окна «Источники» и «Показатели» можно было пробовать без Google."""
    return {
        "1B7W1DkHMbyWvfogQXeX4HHuuhvsQkJdM9YD7nu98CjI": {"title": "Переработки Алтей-01", "sheets": atl_sheets()},
        "1wtexjZxgNFdR1LnQ0dlAqyOAY-rAHMuS6zwq3oOCwSg": {"title": "ХВ+АА Учёт Алтей - 01 v11.5", "sheets": dev_sheets()},
        "19KjwDCtI0mg_snZMDcLXxGI7GYatBkMxE7cflxTD3P0": {"title": "Отчётность ЗРУ устройств Алтей - 01", "sheets": rep_sheets()},
    }


# ---------- раскладка листа «как в настоящей таблице» ----------
def _ci(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _grid(spec: dict, height: int = 0) -> list:
    """{номер строки (с 1): {буква колонки: значение}} → обычный список строк."""
    wide = max([_ci(c) + 1 for cols in spec.values() for c in cols] or [1])
    grid = [[""] * wide for _ in range(max([height] + list(spec) or [0]))]
    for r, cols in spec.items():
        for c, v in cols.items():
            grid[r - 1][_ci(c)] = str(v)
    return grid


PEOPLE = ["Ахапкин Александр Игоревич", "Белова Ирина Сергеевна", "Волков Пётр Николаевич", "Гаврилов Дмитрий Олегович",
          "Егорова Мария Павловна", "Жуков Артём Владиславович", "Зайцева Ольга Михайловна", "Ильин Никита Романович",
          "Ковалёва Анна Юрьевна", "Лебедев Сергей Анатольевич", "Морозова Татьяна Викторовна", "Никитин Илья Сергеевич",
          "Орлова Ксения Дмитриевна", "Петров Максим Андреевич", "Романова Елена Игоревна", "Смирнов Владимир Петрович",
          "Тарасова Наталья Олеговна"]
WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


# ---------- «Переработки Алтей-01»: лист-месяц с днями в шапке ----------
def atl_month(seed: int) -> list:
    spec: dict = {1: {}, 2: {"BM": "Перенос долга часов с предыдущего месяца", "BN": "Остаток часов на конец месяца",
                             "BO": "Переработки по X1.5", "BP": "Переработки по X2", "BQ": "Явка%", "BR": "Количество бзк",
                             "BS": "Эффективность, %", "BT": "прогресс обучения", "BU": "рейтинг сотрудника"}}
    first = dt.date(2026, 12, 1) if seed % 2 else dt.date(2025, 12, 1)
    for d in range(31):
        col = idx_to_col(_ci("C") + d * 2)
        spec[1][col] = WEEKDAYS[(first + dt.timedelta(days=d)).weekday()]
        spec[2][col] = d + 1
    for i, name in enumerate(PEOPLE):
        r = 3 + i * 2
        row: dict = {"A": f"{i + 1}.", "B": name}
        for d in range(31):
            col = idx_to_col(_ci("C") + d * 2)
            wd = (first + dt.timedelta(days=d)).weekday()
            if wd >= 5:
                row[col] = "Выходной день"
            elif d > (seed * 3 + i) % 31:
                row[col] = "-Статус-"
            elif (d + i) % 13 == 0:
                row[col] = "Больничный"
            elif (d + i) % 17 == 0:
                row[col] = "Отпуск"
            else:
                row[col] = "В работе"
        row.update({"BM": f"{(i + seed) % 3 * 8},00", "BN": f"{(i * 2 + seed) % 11 * 4},00",
                    "BO": (i * 3 + seed) % 9, "BP": (i + seed) % 3,
                    "BQ": f"{92 + (i * 3 + seed) % 9},{(i + seed) % 10}%", "BR": (i + seed) % 4,
                    "BS": f"{78 + (i * 5 + seed) % 22},{(i * 7) % 10}%", "BT": f"{45 + (i * 9 + seed) % 55}%",
                    "BU": f"{28 + (i * 7 + seed) % 45}%"})
        spec[r] = row
        spec[r + 1] = {idx_to_col(_ci("C") + d * 2): "-" for d in range(31)}
    return _grid(spec, 65)


def atl_sheets() -> list:
    months = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
    out = []
    for k in range(18):                                   # Июль 25 … Декабрь 26
        y, m = 2025 + (6 + k) // 12, (7 + k - 1) % 12 + 1
        out.append((f"{months[m - 1]} {y % 100}", atl_month(k)))
    out.append(("Эффективность", atl_month(3)))
    out.append(("Шаблон", [["Сотрудник"]]))
    return out


# ---------- «ХВ+АА Учёт Алтей»: недельные листы и служебные ----------
DEV_HEAD = {"A": "компл", "B": "Назначение", "C": "Тип устр", "D": "U Пит", "E": "Ток", "F": "U", "G": "Di-Do",
            "H": "Тип КМ", "I": "DDZ", "J": "IOT", "K": "BW", "L": "Приоритет", "M": "---", "N": "Кол-во",
            "O": "Собрано", "P": "Ск-но", "Q": "Очередь в СТП", "R": "ГОТОВО К СТП", "S": "СТП", "T": "холод/ТК2",
            "U": "Окончательная сборка", "V": "НА ТК3", "W": "Упаковано", "X": "СДАНО", "Y": "Остаток к сдаче",
            "Z": "Нужно собрать", "AA": "Примечание", "AB": "Кол-во готовых крышек", "AD": "Этап", "AE": "Компонент",
            "AF": "Дефект", "AG": "Количество"}
DEV_MODS = ["МТ.АЛТЕЙ-01.220.4I.4U.0.RS.Arc.0.0", "МТ.АЛТЕЙ-АЕ-01.220.4I.4U.IO.RS2TX.0.0",
            "МТ.АЛТЕЙ-01.220.4IT.4U.0.RS.BW.0.0", "МТ.АЛТЕЙ-01.220.DO6.0.0.RS.0.0.0",
            "МТ.АЛТЕЙ-01.220.DI7.0.0.RS.0.0.0", "МТ.АЛТЕЙ-01.220.DI8.4U.0.RSTX.0.0",
            "МТ.АЛТЕЙ-01.220.PSU.4U.0.RS.BW.0.0", "МТ.АЛТЕЙ-01.220.RSTX.0.0.RS.0.0.0",
            "МТ.АЛТЕЙ-01.220.CT4.4U.IO.RS2TX.0.0", "МТ.АЛТЕЙ-01.220.4I.0.0.RS.BW.0.0",
            "МТ.АЛТЕЙ-01.220.ARC.4U.0.RS.0.0.0", "МТ.АЛТЕЙ-01.220.MCU.4U.0.RSTX.0.0"]


def dev_week(i: int) -> list:
    spec: dict = {3: {"A": "Таблица ремонта", "O": "Собрано всего устройств"}, 4: {"O": 60 + (i * 7) % 55}, 5: dict(DEV_HEAD)}
    tot = {c: 0 for c in "NOPQRSTUVYZ"}
    for k, m in enumerate(DEV_MODS):
        r = 6 + k
        need = 6 + (k * 5 + i * 3) % 18
        made = max(1, need - (k + i) % 6)
        spec[r] = {"A": m, "B": "АЛТЕЙ", "C": m.split(".")[3], "N": need, "O": made,
                   "R": (k + i) % 4, "U": (k + i) % 3, "Y": need - made, "Z": need - made}
        for c, v in (("N", need), ("O", made), ("R", (k + i) % 4), ("U", (k + i) % 3), ("Y", need - made), ("Z", need - made)):
            tot[c] += v
    spec[43] = {"C": "Итого", **{c: tot[c] for c in tot}}
    return _grid(spec, 50)


def dev_weeks() -> list:
    out, d = [], dt.date(2025, 7, 21)
    i = 0
    while d <= dt.date(2026, 12, 7):
        b = d + dt.timedelta(days=4)
        out.append((f"{d:%d.%m.%Y} - {b:%d.%m.%Y}", dev_week(i)))
        d, i = d + dt.timedelta(days=7), i + 1
    return out


def dev_data() -> list:
    spec = {1: {"A": "Количество выпущенных устройств за год", "B": "Количество выпущенных устройств за месяц",
                "C": "Прогресс выполнения плана за неделю", "D": "Прогресс выполнения плана за месяц",
                "E": "Эффективность отдела", "F": "Количество сотрудников на текущей неделе",
                "G": "Наименование продукции произведенной", "H": "Количество продукции произведенной",
                "I": "План месяца", "J": "Факт сдано", "K": "Номер недели", "L": "Сдано по неделям"},
            2: {"A": 734, "B": 6030, "C": "100,00%", "D": "104,86%", "E": "94,50%", "F": "9,45",
                "G": DEV_MODS[0], "H": 3, "I": 700, "J": 190, "K": 1, "L": 734}}
    for k, (j, l) in enumerate(((200, 200), (206, 206), (138, 138))):
        spec[3 + k] = {"G": DEV_MODS[k + 1], "H": 3, "I": 700, "J": j, "K": k + 2, "L": l}
    return _grid(spec, 18)


SCRAP_PCT = ["0,00%", "0,00%", "0,00%", "0,00%", "5,91%", "2,16%", "1,04%", "0,69%", "0,00%", "0,00%", "0,00%", "0,00%"]
SCRAP_TYPES = [("4I", 0), ("4IT", 0), ("DO6", 0), ("DI7", 1), ("DI8", 0), ("PSU", 1), ("Клавиатура", 7), ("Светодиод", 1),
               ("Корпус", 0), ("Дисплей", 2), ("Крышка", 0), ("Провод", 0)]


def dev_quality() -> list:
    months = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
    spec = {1: {"A": "Количество выпущенных устройств без брака", "B": "Количество производственного брака",
                "C": "Процент брака на производстве", "D": "Месяц", "E": "Типы брака", "F": "Количество в текущем месяце",
                "G": "Категории брака", "H": "Количество выпущенных устройств за месяц",
                "I": "Процент брака за текущий месяц", "J": "Средний процент брака за текущий год", "K": "FPY"},
            2: {"A": 729, "B": 5, "C": SCRAP_PCT[0], "D": months[0], "E": SCRAP_TYPES[0][0], "F": SCRAP_TYPES[0][1],
                "G": "Исправимый", "H": 734, "I": "0,69%", "J": "0,58%", "K": "99,31%"}}
    for i in range(1, 12):
        spec[2 + i] = {"C": SCRAP_PCT[i], "D": months[i], "E": SCRAP_TYPES[i % len(SCRAP_TYPES)][0],
                       "F": SCRAP_TYPES[i % len(SCRAP_TYPES)][1], "G": "Исправимый"}
    for i in range(12, 21):
        spec[2 + i] = {"E": SCRAP_TYPES[i % len(SCRAP_TYPES)][0], "F": SCRAP_TYPES[i % len(SCRAP_TYPES)][1], "G": "Неисправимый"}
    return _grid(spec, 23)


def dev_repair() -> list:
    heads = ["4u", "DO6", "DO7", "DI7", "DI8", "PSU", "RSTX", "RS2TX", "CT4", "4IT", "4I", "ARC", "бублики", "max",
             "дисплеи", "DI7 (DC)", "DI8 (DC)", "MCU"]
    spec = {1: {**{idx_to_col(_ci("B") + i): f"V0.{i + 1}" for i in range(9)},
                "K": "---", "L": "отремонтировано", "O": "в работе", "Q": "всего", "R": "1с", "S": "разница"}}
    for i, h in enumerate(heads):
        spec[2 + i] = {"A": h, **{idx_to_col(_ci("B") + (i + j) % 9): (i * j + j) % 12 for j in range(3)},
                       "K": (i * 3) % 9, "L": 20 + (i * 7) % 40, "O": 90 + (i * 11) % 160,
                       "Q": 180 + (i * 13) % 220, "R": 170 + (i * 17) % 240, "S": ((i * 5) % 60) - 30}
    return _grid(spec, 28)


def dev_zru() -> list:
    spec = {4: {"F": "РЕМОНТ на участке"}, 7: {"F": "Наименование ЭС", "H": "Кол-во в ремонте", "I": "Отремонтированно"}}
    items = [("MCU v0.3", 142, 0), ("MCU v0.6", 127, 25), ("TN4", 26, 0), ("PCU", 170, 0), ("DI", 187, 0),
             ("DO", 56, 0), ("RSTX", 15, 0), ("DZ", 38, 32), ("CT4-4IT", 64, 0)]
    for i, (n, h, done) in enumerate(items):
        spec[9 + i * 2] = {"F": f"Электронная сборка {n}", "H": h, "I": done}
    return _grid(spec, 25)


def dev_sheets() -> list:
    return dev_weeks() + [("данные", dev_data()), ("данные качество и брак", dev_quality()), ("ремонт", dev_repair()),
                          ("Лист10", dev_zru()), ("ЗРУ", dev_zru()), ("Стенды", [["Стенд", "Годен"]]),
                          ("Шаблон", [["компл"]])]


# ---------- «Отчётность ЗРУ устройств»: один длинный лист ----------
def rep_sheets() -> list:
    heads = ["Модификация", "Серийный номер", "Номер претензии", "Номер задачи", "Описание неисправности", "Принят",
             "Ремонт", "Калибровка", "СТП", "ТК3", "Упакован", "Примечание", "Неисправный элемент", "Дата закрытия",
             "Дата принятия", "Ремонт закрыт"]
    spec: dict = {2: {"A": "Кол-во блоков в ремонте", "B": 26, "E": "Кол-во отремонтированных устройств", "F": 8},
                  6: {idx_to_col(i): h for i, h in enumerate(heads)}}
    faults = ["фиксируются срабатывания МТЗ", "не включается", "ошибка калибровки", "трещина пайки", "не держит заряд",
              "неисправен индикатор"]
    for i in range(1, 61):
        spec[6 + i] = {"A": f"Алтей-01-220-4I-4U-IO-RS-0-0.{(i % 9) + 1:02d}", "B": 5000 + i, "C": f"ER-0000{i:04d}",
                       "D": f"ZAD-{1000 + i}", "E": faults[i % len(faults)],
                       "F": "TRUE", "G": "TRUE" if i % 3 == 0 else "FALSE", "H": "TRUE" if i % 4 == 0 else "FALSE",
                       "I": "TRUE" if i % 5 == 0 else "FALSE", "J": "TRUE" if i % 2 else "FALSE",
                       "K": "TRUE" if i % 7 == 0 else "FALSE", "M": ["MCU", "PCU", "DI", "DO", "клавиатура"][i % 5],
                       "O": f"{11 + i % 2}.{2026 - i % 2}"}
    return [("Лист1", _grid(spec, 120))]


def make_backend(scenario: str):
    if scenario == "update":
        return MemoryBackend(make_rows(version="9.0", admin=DEV_ACCOUNTS, roles=DEV_ROLES))
    if scenario == "off":
        return MemoryBackend(make_rows(status="Выкл"))
    if scenario == "expired":
        return MemoryBackend(make_rows(expires="2020-01-01"))
    if scenario == "offline":
        return MemoryBackend(fail="network")
    if scenario == "denied":
        return MemoryBackend(fail="denied")
    return MemoryBackend(make_rows(admin=DEV_ACCOUNTS, roles=DEV_ROLES))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="ok")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--home", default=None)
    args = ap.parse_args()

    backend = make_backend(args.scenario)
    sheets = FakeSheets(dev_books())
    api = Api(lambda: backend, home=args.home, sheets_factory=lambda: sheets,
              email_factory=lambda: "dashboard-reader@example-project.iam.gserviceaccount.com")
    exposed = {n for n in dir(api) if not n.startswith("_") and callable(getattr(api, n))}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = build_html(dev=True).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            name = self.path.rsplit("/", 1)[-1]
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if name == "__reset_backend":
                backend.fail = None
                result = {"ok": True}
            elif name in exposed:
                result = getattr(api, name)(*payload.get("args", []))
            else:
                result = {"ok": False, "error": "unknown method"}
            body = json.dumps(result, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"DushboardXV dev: http://127.0.0.1:{args.port}  сценарий: {args.scenario}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
