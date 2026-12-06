"""Ошибки приложения. Код ошибки показывается пользователю мелким шрифтом,
чтобы разработчику было проще понять, что случилось."""


class AppError(Exception):
    code = "E-APP"

    def __init__(self, message: str = "", code: str | None = None):
        super().__init__(message)
        if code:
            self.code = code


class NetworkError(AppError):
    """Нет интернета, таймаут, временный сбой сервиса Google."""
    code = "E-NET"


class AccessDenied(AppError):
    """Нет прав на таблицу, таблица не найдена, ключ не подходит."""
    code = "E-DENIED"


class AccessFormatError(AppError):
    """Таблица доступа устроена не так, как ожидается."""
    code = "E-FORMAT"


class KeyMissingError(AppError):
    """Не найден файл ключа сервисной учётки."""
    code = "E-KEY"
