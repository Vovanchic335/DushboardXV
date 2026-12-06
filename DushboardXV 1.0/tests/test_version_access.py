import datetime as dt

import pytest

from app.access import service as svc
from app.access.backend import GoogleSheetsBackend, col_letter
from app.access.memory import MemoryBackend, make_rows
from app.access.service import AccessState, authenticate, check_access, write_accounts
from app.errors import AccessDenied, AccessFormatError, AppError, NetworkError
from app.version import compare_versions, parse_version

TODAY = dt.date(2026, 11, 14)


# ---------- версии ----------
@pytest.mark.parametrize("a,b,res", [
    ("0.1", "0.1", 0), ("0.1", "0.1.0", 0), ("0.10", "0.1", 0), ("0.10", "0.9", -1), ("2.10", "2.9", -1),
    ("0.9", "1.0", -1), ("1.0", "0.99", 1), ("v2.2", "2.2", 0), ("0,2", "0.1", 1),
    ("0.15", "0.2", -1), ("0.2", "0.21", -1), ("0.3", "0.25", 1), ("0.9", "0.4", 1),
])
def test_compare(a, b, res):
    assert compare_versions(a, b) == res


@pytest.mark.parametrize("bad", ["", "abc", "1..2", "1.2-beta", None])
def test_bad_version(bad):
    with pytest.raises(ValueError):
        parse_version(bad)


# ---------- проверка запуска ----------
def run(rows=None, app="0.1", **kw):
    return check_access(MemoryBackend(rows, **kw), app, today=TODAY)


def test_ok():
    r = run()
    assert r.state == AccessState.OK and r.info.row == 3


def test_app_newer_than_table_is_ok():
    assert run(make_rows(version="0.1"), app="0.2").state == AccessState.OK


def test_update_required():
    r = run(make_rows(version="0.2"), app="0.1")
    assert r.state == AccessState.UPDATE_REQUIRED and r.table_version == "0.2"


def test_off_beats_update():
    assert run(make_rows(status="Выкл", version="9.9")).state == AccessState.BLOCKED


def test_expired_and_last_day():
    assert run(make_rows(expires="2026-11-13")).code == "E-EXPIRED"
    assert run(make_rows(expires="2026-11-14")).state == AccessState.OK   # в последний день ещё можно


@pytest.mark.parametrize("raw", ["", "скоро", "31.02.2027"])
def test_bad_date_blocks(raw):
    assert run(make_rows(expires=raw)).code == "E-DATE"


def test_bad_version_in_table_blocks():
    assert run(make_rows(version="abc")).code == "E-VERSION"


def test_network_and_denied():
    assert run(fail="network").state == AccessState.NO_INTERNET
    r = run(fail="denied")
    assert r.state == AccessState.BLOCKED and r.code == "E-DENIED"


def test_server_date_used():
    now = dt.datetime(2030, 1, 1, tzinfo=dt.timezone.utc)
    r = check_access(MemoryBackend(make_rows(), server_now=now), "0.1")
    assert r.code == "E-EXPIRED"


def test_missing_row_and_header():
    rows = [r for r in make_rows() if r[2] != "DushboardXV"]
    assert run(rows).code == "E-NOROW"
    assert run([["a", "b"], ["c", "d"]]).code == "E-FORMAT"


def test_columns_found_by_header_and_ragged_rows():
    rows = [["Название ПО", "Версия ПО", "Срок действия", "Состояние", "Пароли Админов", "Пароли БОГА"],
            ["DushboardXV", "0.1", "2027-01-01", "Вкл"]]     # хвост строки обрезан, как отдаёт Google
    r = run(rows)
    assert r.state == AccessState.OK and r.info.god_password == "" and r.info.admin_col == 4


# ---------- вход ----------
def test_authenticate():
    info = run().info
    god = authenticate(info, "god")
    assert god.is_god and god.role == "БОГ"
    adm = authenticate(info, "  admin ")            # старый формат: просто пароль → учётка «Админ»
    assert (adm.name, adm.role, adm.is_god) == ("Админ", "Админ", False)
    assert authenticate(info, "nope") is None
    assert authenticate(info, "") is None


def test_empty_passwords_never_match():
    info = run(make_rows(god="", admin="")).info
    assert authenticate(info, "") is None and authenticate(info, " ") is None


def test_god_has_priority():
    info = run(make_rows(god="same", admin="same")).info
    assert authenticate(info, "same").is_god


def test_accounts_cell_format_and_unknown_role():
    info = run(make_rows(admin="Иван: 1234: Админ\nОля: p:a:ss: Оператор\nмусор: без роли")).info
    assert authenticate(info, "1234").name == "Иван"
    ola = authenticate(info, "p:a:ss")                  # двоеточия внутри пароля допустимы
    assert ola.name == "Оля" and ola.role == "Пользователь"   # неизвестная роль = «Пользователь»
    assert authenticate(info, "без роли") is None


def test_write_accounts_writes_cell():
    b = MemoryBackend()
    info = check_access(b, "0.1", today=TODAY).info
    from app.access.roles import Account
    new = write_accounts(b, info, [Account("Иван", "1234", "Админ")])
    assert b.writes == [(3, 7, "Иван: 1234: Админ")]
    assert authenticate(new, "1234").name == "Иван"


def test_write_accounts_without_column():
    rows = [["Состояние", "Срок действия", "Название ПО", "Версия ПО", "Пароли БОГА"],
            ["Вкл", "2027-01-01", "DushboardXV", "0.1", "g"]]
    b = MemoryBackend(rows)
    info = check_access(b, "0.1", today=TODAY).info
    with pytest.raises(AccessFormatError):
        write_accounts(b, info, [])


# ---------- Google-клиент (с подставной сессией) ----------
class Resp:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data or {}, headers or {}

    def json(self):
        return self._data


class Session:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if self.exc:
            raise self.exc
        return self.resp


def test_col_letter():
    assert [col_letter(i) for i in (0, 7, 25, 26, 27)] == ["A", "H", "Z", "AA", "AB"]


def test_google_read_parses_rows_and_date():
    s = Session(Resp(data={"values": [["a", 1, None], []]}, headers={"Date": "Sat, 14 Nov 2026 10:00:00 GMT"}))
    t = GoogleSheetsBackend("ID", s).read_table()
    assert t.rows == [["a", "1", ""], []] and t.server_now.year == 2026
    method, url, kw = s.calls[0]
    assert method == "GET" and "/ID/values/A1%3AZ200" in url and kw["params"]["valueRenderOption"] == "FORMATTED_VALUE"


def test_google_tab_name_is_quoted():
    s = Session(Resp(data={}))
    GoogleSheetsBackend("ID", s, tab="Лист 1").read_table()
    assert "%27%D0%9B%D0%B8%D1%81%D1%82%201%27%21A1" in s.calls[0][1]


def test_google_write_cell_raw_text():
    s = Session(Resp())
    GoogleSheetsBackend("ID", s).write_cell(3, 7, "0123")
    method, url, kw = s.calls[0]
    assert method == "PUT" and url.endswith("/values/H4") and kw["params"] == {"valueInputOption": "RAW"}
    assert kw["json"]["values"] == [["0123"]]


@pytest.mark.parametrize("status,exc", [(403, AccessDenied), (401, AccessDenied), (404, AccessDenied),
                                        (429, NetworkError), (503, NetworkError), (400, AppError)])
def test_google_status_mapping(status, exc):
    with pytest.raises(exc):
        GoogleSheetsBackend("ID", Session(Resp(status))).read_table()


def test_google_network_exceptions():
    class ConnectionError(Exception):  # имя совпадает с requests.exceptions.ConnectionError
        pass

    class TransportError(Exception):   # как google.auth.exceptions.TransportError
        pass

    class RefreshError(Exception):
        pass

    for e in (ConnectionError("x"), TransportError("x"), TimeoutError("x")):
        with pytest.raises(NetworkError):
            GoogleSheetsBackend("ID", Session(exc=e)).read_table()
    with pytest.raises(AccessDenied):
        GoogleSheetsBackend("ID", Session(exc=RefreshError("bad key"))).read_table()


def test_service_module_exports():
    assert svc.parse_date("2027-03-03") == dt.date(2027, 3, 3)
    assert svc.parse_date("03.03.2027") == dt.date(2027, 3, 3)
