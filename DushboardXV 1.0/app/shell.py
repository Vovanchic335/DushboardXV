"""Окно программы (pywebview). Здесь только запуск окна, логики нет."""
from __future__ import annotations

import atexit
import logging

from .api import Api
from .cast import cast_manager
from .constants import APP_TITLE, WINDOW_LOGIN
from .keyfile import real_backend_factory, real_sheets_factory, service_email
from .ui_bundle import build_html

log = logging.getLogger(__name__)


def _stop_cast() -> None:
    """Не оставляем ffmpeg и открытый порт после закрытия окна."""
    try:
        from . import tv
        tv.stop_all()
    except Exception:  # noqa: BLE001
        log.debug("Не удалось остановить показ на телевизоре", exc_info=True)
    try:
        cast_manager.stop()
    except Exception:  # noqa: BLE001
        log.debug("Не удалось остановить поток трансляции", exc_info=True)


def run() -> None:
    import webview   # импорт здесь: если библиотеки окна нет, main.py покажет понятное сообщение

    atexit.register(_stop_cast)
    api = Api(real_backend_factory, sheets_factory=real_sheets_factory, email_factory=service_email)
    window = webview.create_window(
        APP_TITLE, html=build_html(), js_api=api,
        width=WINDOW_LOGIN[0], height=WINDOW_LOGIN[1], min_size=(460, 520),
        background_color="#1b1f2a", text_select=False)
    api._attach_window(window)
    webview.start(debug=False)
