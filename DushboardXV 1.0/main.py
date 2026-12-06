"""Точка входа DushboardXV.

Порядок: журнал, проверка компонентов Windows, окно. Любая ошибка запуска превращается
в понятное сообщение (что не хватает и где скачать), а не в «вылет без объяснений».
"""
import logging
import sys
from logging.handlers import RotatingFileHandler


def _setup_logging() -> str:
    from app.paths import log_file
    path = log_file()
    handler = RotatingFileHandler(path, maxBytes=500_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    return str(path)


def main() -> int:
    log_path = _setup_logging()
    log = logging.getLogger("main")
    from app import prereq

    def hook(exc_type, exc, tb):
        log.error("Необработанная ошибка", exc_info=(exc_type, exc, tb))
        prereq.show_problems(prereq.diagnose_exception(exc), log_path, f"{exc_type.__name__}: {exc}")
    sys.excepthook = hook

    problems = prereq.check()
    if problems:
        log.error("Не хватает компонентов: %s", [p.key for p in problems])
        prereq.show_problems(problems, log_path)
        return 1
    try:
        from app.shell import run
        run()
    except Exception as e:  # noqa: BLE001
        log.exception("Ошибка запуска окна")
        found = prereq.diagnose_exception(e, prereq.soft_problems())
        prereq.show_problems(found, log_path, f"{type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
