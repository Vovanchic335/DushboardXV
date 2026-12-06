"""Проверка компонентов Windows и понятные сообщения об ошибках запуска.

Если чего-то не хватает, пользователь видит окно: что именно не установлено
и ссылка на официальный сайт Microsoft. Окно показывается средствами Windows (MessageBox),
поэтому работает, даже если наш интерфейс запуститься не смог.
"""
from __future__ import annotations

import sys
import webbrowser
from dataclasses import dataclass

from .constants import APP_TITLE

VC_URL = "https://aka.ms/vc14/vc_redist.x64.exe"
WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2#download-the-webview2-runtime"
DOTNET_URL = "https://dotnet.microsoft.com/download/dotnet-framework"

WEBVIEW2_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
NET462_RELEASE = 394802      # .NET Framework 4.6.2
MIN_WIN10_BUILD = 10240


@dataclass(frozen=True)
class Problem:
    key: str
    name: str      # что не хватает
    text: str      # пояснение
    url: str = ""  # официальная ссылка на скачивание


P_VC = Problem(
    "vc", "Microsoft Visual C++ Redistributable 2015–2022 (x64)",
    "Это системная библиотека, без неё не запускаются многие программы.", VC_URL)
P_WEBVIEW = Problem(
    "webview2", "Microsoft Edge WebView2 Runtime",
    "Этот компонент рисует окно программы.", WEBVIEW2_URL)
P_DOTNET = Problem(
    "dotnet", "Microsoft .NET Framework 4.6.2 или новее",
    "Системный компонент Windows, нужный для окна программы.", DOTNET_URL)
P_OS = Problem(
    "os", "Windows 10 или Windows 11",
    "На этой версии Windows программа не поддерживается.", "")


class WinRegistry:
    """Чтение реестра Windows. На других системах всегда возвращает None."""

    def get(self, root: str, path: str, name: str):
        try:
            import winreg
        except ImportError:
            return None
        hive = winreg.HKEY_LOCAL_MACHINE if root == "HKLM" else winreg.HKEY_CURRENT_USER
        try:
            with winreg.OpenKey(hive, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None


def _windows_build() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        return sys.getwindowsversion().build  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return None


def has_vc_runtime(reg) -> bool:
    return reg.get("HKLM", r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64", "Installed") == 1


def has_webview2(reg) -> bool:
    paths = [
        ("HKLM", rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
        ("HKLM", rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
        ("HKCU", rf"Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
    ]
    for root, path in paths:
        pv = reg.get(root, path, "pv")
        if isinstance(pv, str) and pv.strip() and pv.strip() != "0.0.0.0":
            return True
    return False


def has_dotnet(reg) -> bool:
    rel = reg.get("HKLM", r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release")
    return isinstance(rel, int) and rel >= NET462_RELEASE


def check(reg=None, build: int | None = None, is_windows: bool | None = None) -> list[Problem]:
    """Обязательные компоненты. Если вернулся непустой список, запускать окно нельзя."""
    if is_windows is None:
        is_windows = sys.platform == "win32"
    if not is_windows:
        return []   # проверки только для Windows (при разработке на другой системе пропускаем)
    reg = reg or WinRegistry()
    build = build if build is not None else _windows_build()
    problems: list[Problem] = []
    if build is not None and build < MIN_WIN10_BUILD:
        problems.append(P_OS)
        return problems
    if not has_webview2(reg):
        problems.append(P_WEBVIEW)
    if not has_dotnet(reg):
        problems.append(P_DOTNET)
    return problems


def soft_problems(reg=None, is_windows: bool | None = None) -> list[Problem]:
    """Компоненты, которые обычно уже лежат внутри программы. Сообщаем о них,
    только если программа не запустилась (иначе можно ошибочно запретить рабочий запуск)."""
    if is_windows is None:
        is_windows = sys.platform == "win32"
    if not is_windows:
        return []
    reg = reg or WinRegistry()
    return [] if has_vc_runtime(reg) else [P_VC]


def diagnose_exception(exc: BaseException, soft: list[Problem] | None = None) -> list[Problem]:
    """По тексту ошибки запуска определяет, чего не хватает."""
    text = f"{type(exc).__name__}: {exc}".lower()
    soft = soft or []
    if any(k in text for k in ("vcruntime", "msvcp", "vcomp", "0xc000007b", "api-ms-win-crt")):
        return [P_VC]
    if "webview2" in text or "edgechromium" in text or "webview2loader" in text:
        return [P_WEBVIEW]
    if "dll load failed" in text and soft:
        return soft
    if any(k in text for k in ("pythonnet", "clr_loader", "python.runtime", ".net")) or text.startswith("importerror: no module named 'clr'"):
        return [P_DOTNET]
    return []


def format_message(problems: list[Problem], log_path: str = "", detail: str = "") -> str:
    if not problems:
        lines = [f"Не удалось запустить {APP_TITLE}.", "", "Сообщите разработчику приложения."]
        if detail:
            lines += ["", f"Причина: {detail}"]
        if log_path:
            lines += ["", f"Подробности записаны в файл:\n{log_path}"]
        return "\n".join(lines)
    lines = [f"Не удалось запустить {APP_TITLE}.", ""]
    if len(problems) == 1:
        lines.append(f"Не хватает: {problems[0].name}.")
    else:
        lines.append("Не хватает:")
        lines += [f"  • {p.name}" for p in problems]
    lines.append("")
    texts = [p.text for p in problems if p.text]
    if texts:
        lines.append(texts[0])
    urls = [p for p in problems if p.url]
    if urls:
        lines.append("Скачайте и установите с официального сайта Microsoft:")
        for p in urls:
            lines.append(p.url)
        lines += ["", "После установки запустите программу снова."]
    if log_path:
        lines += ["", f"Подробности записаны в файл:\n{log_path}"]
    return "\n".join(lines)


def show_problems(problems: list[Problem], log_path: str = "", detail: str = "") -> None:
    """Показывает окно с описанием проблемы. Если есть ссылка, предлагает открыть страницу загрузки."""
    msg = format_message(problems, log_path, detail)
    urls = [p.url for p in problems if p.url]
    if sys.platform == "win32":
        import ctypes
        MB_YESNO, MB_OK, ICON_ERR = 0x4, 0x0, 0x10
        if urls:
            answer = ctypes.windll.user32.MessageBoxW(
                0, msg + "\n\nОткрыть страницу загрузки сейчас?", APP_TITLE, MB_YESNO | ICON_ERR)
            if answer == 6:   # IDYES
                for u in urls:
                    webbrowser.open(u)
        else:
            ctypes.windll.user32.MessageBoxW(0, msg, APP_TITLE, MB_OK | ICON_ERR)
    else:
        print(msg, file=sys.stderr)
