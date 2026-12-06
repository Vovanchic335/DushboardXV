"""Таблица доступа «в памяти»: для тестов и для режима разработки (dev_server.py).
В рабочую сборку не входит и к реальной таблице не подключается."""
from __future__ import annotations

import datetime as dt

from ..errors import AccessDenied, NetworkError
from .backend import TableData

HEADER = ["Состояние", "Срок действия", "Название ПО", "Версия ПО", "Защита MAC adress PC",
          "Идентификаторы устройства", "Пароли БОГА", "Пароли Админов", "Роли"]


def make_rows(status="Вкл", expires="2027-03-03", version="0.1", god="god", admin="admin", roles=""):
    return [
        list(HEADER),
        ["Вкл", "2027-03-01", "TablAutoXV", "2.2", "", "", "", "", ""],
        ["Вкл", "2027-03-02", "SpectrAuto", "2.5", "", "", "x", "", ""],
        [status, expires, "DushboardXV", version, "", "", god, admin, roles],
    ]


class MemoryBackend:
    def __init__(self, rows=None, fail: str | None = None, server_now: dt.datetime | None = None):
        self.rows = rows if rows is not None else make_rows()
        self.fail = fail            # None | "network" | "denied"
        self.server_now = server_now
        self.writes: list[tuple[int, int, str]] = []

    def _check(self):
        if self.fail == "network":
            raise NetworkError("нет сети (тест)")
        if self.fail == "denied":
            raise AccessDenied("нет доступа (тест)")

    def read_table(self) -> TableData:
        self._check()
        return TableData([list(r) for r in self.rows], self.server_now)

    def write_cell(self, row: int, col: int, value: str) -> None:
        self._check()
        while len(self.rows) <= row:
            self.rows.append([])
        while len(self.rows[row]) <= col:
            self.rows[row].append("")
        self.rows[row][col] = value
        self.writes.append((row, col, value))
