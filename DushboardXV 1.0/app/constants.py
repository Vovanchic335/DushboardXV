"""Общие константы. Версию ПО меняем только здесь."""

APP_NAME = "DushboardXV"
APP_TITLE = "DushboardXV"

# Версия этой сборки. Сравнивается с версией в таблице доступа.
VERSION = "0.6"

# Таблица «Доступ к ПО "ХВ" МТ»
ACCESS_SHEET_ID = "1Ug78JhYpGruH3FqupN-a2g2QP6NhG91tJUifvQnQ2Jo"
ACCESS_SHEET_TAB = None        # None = первый лист таблицы
ACCESS_SHEET_RANGE = "A1:Z200"
SOFTWARE_ROW_NAME = "DushboardXV"   # название нашего ПО в колонке «Название ПО»

# Размеры окна: вход и главное окно
WINDOW_LOGIN = (480, 600)
WINDOW_MAIN = (1504, 944)
WINDOW_MAIN_MIN = (1100, 720)

# Блокировка перебора пароля (удобство, не серьёзная защита)
MAX_PASSWORD_FAILS = 5
LOCK_SECONDS = 30
MIN_ADMIN_PASSWORD_LEN = 4
