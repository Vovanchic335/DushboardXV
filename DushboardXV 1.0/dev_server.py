"""ТОЛЬКО ДЛЯ РАЗРАБОТКИ. Открывает интерфейс в обычном браузере (http://127.0.0.1:8765)
с таблицей доступа «в памяти». В сборку не входит и к настоящей таблице не подключается.

  python dev_server.py [--scenario ok|update|off|expired|offline|denied] [--port 8765] [--home ПАПКА]

Пароли в тестовой таблице: БОГ = god; учётки: Админ = admin, Старший = senior, Оператор = oper.
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.access.memory import MemoryBackend, make_rows  # noqa: E402
from app.api import Api  # noqa: E402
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
    """Тестовые «таблицы» под три ссылки заказчика: чтобы окна «Источники» и «Показатели» можно было пробовать без Google."""
    people = ["Иванов", "Петров", "Сидорова", "Кузнецов", "Орлова", "Волков", "Зайцева", "Лебедев"]

    def month(seed):
        rows = [["Сотрудник", "Явка", "Переработки, ч", "Эффективность", "Обучение", "Рейтинг"]]
        for i, n in enumerate(people):
            rows.append([n, f"{100 - (i * 3 + seed) % 17},{i}%", str((i * 2 + seed) % 7), f"{80 + (i * 5 + seed) % 19}%",
                         f"{40 + (i * 9 + seed) % 61}%", f"{60 + (i * 7 + seed) % 40}%"])
        rows += [["Итого", "91,5%", "21", "87,4%", "", ""], [], ["Данные"],
                 ["Отгул", "4"], ["Больничный", "9"], ["Отпуск", "12"], ["Донорство", "2"], ["Декретный отпуск", "1"]]
        return rows

    def week(k):
        return [["Конфигурация", "В работе", "СДАНО"], ["Алтей 01-220-4IT-4U-IO-RS2TX-BW", "30", str(10 + k)],
                ["Алтей 01-220-4IT-0-0-RS-BW", "22", str(7 + k)], ["i-REL-220-4I-4U-0-RSTX-BW", "9", str(3 + k)]]

    def days_sheet():
        """Даты по горизонтали (шапка), под ними статусы сотрудников — для проверки «динамического диапазона»."""
        dates = [f"{d:02d}.11.2026" for d in range(1, 31)]
        rows = [["Сотрудник", "Должность"] + dates]
        for i, n in enumerate(people):
            st = []
            for d in range(30):
                wd = (d + 6) % 7              # 1 ноября 2026 — воскресенье
                st.append("" if wd >= 5 else ("Отпуск" if 8 <= d <= 14 and i % 4 == 1 else
                          "Больничный" if d % 11 == i % 11 and i % 3 == 0 else "В работе"))
            rows.append([n, "Сборщик" if i % 2 else "Наладчик"] + st)
        return rows

    zru = [["№", "Устройство", "Заводской №", "Заказчик", "Статус", "Ремонт"]]
    for i in range(1, 61):
        zru.append([str(i), ["Алтей 01-220-4IT-4U", "Алтей 01-220-0-4U-0-RS", "i-REL-220-4I-4U"][i % 3], f"{2600 + i}",
                    ["ЭнергоСбыт", "Сети-Урал", "Теплосеть", "РЖД"][i % 4], ["В работе", "Отгружено", "Ремонт", "Склад"][i % 4],
                    "Да" if i % 7 == 0 else "Нет"])
    repair = [["Блок", "Дата", "Неисправность", "Исполнитель"]] + [[f"БП-{i}", f"{i % 28 + 1}.11.2026", "Пайка" if i % 2 else "Компонент", people[i % 8]] for i in range(1, 25)]
    return {
        "1B7W1DkHMbyWvfogQXeX4HHuuhvsQkJdM9YD7nu98CjI": {"title": "Переработки Алтей-01", "sheets": [("Сентябрь", month(1)), ("Октябрь", month(3)), ("Ноябрь", month(5)), ("Ноябрь 26", days_sheet())]},
        "1wtexjZxgNFdR1LnQ0dlAqyOAY-rAHMuS6zwq3oOCwSg": {"title": "Учёт устройств", "sheets": [
            ("26.10-30.10", week(0)), ("02.11-06.11", week(2)), ("09.11-13.11", week(4)), ("ЗРУ", zru), ("Брак", [["Причина", "Шт."], ["Пайка", "4"], ["Компонент", "2"]])]},
        "19KjwDCtI0mg_snZMDcLXxGI7GYatBkMxE7cflxTD3P0": {"title": "Ремонт блоков", "sheets": [("Лист1", repair)]},
    }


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
