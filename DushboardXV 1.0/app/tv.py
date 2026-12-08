"""Телевизоры в локальной сети: поиск и запуск на них трансляции.

Два пути, они не конфликтуют:
  • Chromecast / Android TV / Google TV — находим по mDNS и запускаем поток прямо на ТВ
    (пульт не нужен, браузер не нужен). Библиотека pychromecast.
  • Miracast (любой ТВ с «Беспроводным дисплеем») — Windows не даёт сторонним программам
    открывать сессию самому, поэтому кнопка открывает системную панель «Подключить».
    Список видимых приёмников пробуем получить через WinRT (best-effort).

Поиск и показ разделены намеренно: при поиске запоминаются только адрес и имя телевизора,
а подключение при показе идёт напрямую по адресу. Иначе закрытое mDNS-соединение после
поиска ломает запуск (pychromecast не умеет перезапускать свой поток).
"""
from __future__ import annotations

import base64
import logging
import os
import re
import subprocess
import sys
import threading
import time

log = logging.getLogger(__name__)

DISCOVER_SECONDS = 6.0            # сколько ждём ответа Chromecast
CAST_PORT = 8009                  # стандартный порт приёма команд Chromecast

_lock = threading.RLock()
_cache: dict[str, dict] = {}       # uuid → {name, model, host, port}: только данные, без соединений
_active = None                     # объект Chromecast, на котором сейчас играет поток

_PS_DISCOVER = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null
  $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($op, $type) {
    $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $t.Wait(6000) | Out-Null
    $t.Result
  }
  [void][Windows.Devices.Enumeration.DeviceInformation,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
  [void][Windows.Devices.WiFiDirect.WiFiDirectDevice,Windows.Devices.WiFiDirect,ContentType=WindowsRuntime]
  $sel = [Windows.Devices.WiFiDirect.WiFiDirectDevice]::GetDeviceSelector()
  $devs = Await ([Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($sel)) ([Windows.Devices.Enumeration.DeviceInformationCollection])
  foreach ($d in $devs) { 'OK|' + $d.Name + '|' + $d.Id }
} catch { 'ERR|' + $_.Exception.Message }
"""


def _powershell(script: str, timeout: float = 12.0) -> str:
    """Выполняет PowerShell-скрипт (кодировка через -EncodedCommand, чтобы не ломать кириллицу)."""
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", enc],
            capture_output=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        raw = r.stdout + r.stderr
        for enc_name in ("utf-8", "cp1251", "cp866"):      # скрипты сами ставят UTF-8, остальное — запас
            try:
                return raw.decode(enc_name)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        log.debug("PowerShell не ответил", exc_info=True)
        return ""


def _wifi_present() -> bool:
    """Есть ли Wi-Fi адаптер (без него Miracast невозможен)."""
    now = time.time()
    box = _wifi_present.box
    if box and now - box[1] < 60:
        return box[0]
    out = _powershell("(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | "
                      "Where-Object { $_.PhysicalMediaType -match '802.11' }).Count", timeout=10)
    ok = bool(re.search(r"\b[1-9]\d*\b", out))
    _wifi_present.box = (ok, now)  # type: ignore[attr-defined]
    return ok


_wifi_present.box = None  # type: ignore[attr-defined]


def miracast_devices() -> list[dict]:
    """Видимые Wi-Fi Direct приёмники (включая Miracast-телевизоры). Может быть пусто."""
    out = _powershell(_PS_DISCOVER)
    rows = []
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("OK|"):
            continue
        parts = line.split("|", 2)
        if len(parts) < 3 or not parts[1]:
            continue
        rows.append({"id": parts[2], "name": parts[1], "kind": "miracast"})
    return rows


def miracast_supported() -> bool:
    return os.name == "nt" and _wifi_present()


def open_miracast_panel() -> dict:
    """Системная панель Windows «Подключить» (та же, что Win+K)."""
    if os.name != "nt":
        return {"ok": False, "error": "Miracast доступен только в Windows"}
    for opener in (lambda: os.startfile("ms-avdiscovery:"),          # type: ignore[attr-defined]
                   lambda: subprocess.Popen(["explorer.exe", "ms-avdiscovery:"])):
        try:
            opener()
            return {"ok": True, "panel": True}
        except Exception:  # noqa: BLE001
            continue
    return {"ok": False, "error": "Не удалось открыть панель «Подключить». Нажмите Win+K."}


def discover_chromecasts(timeout: float = DISCOVER_SECONDS) -> list[dict]:
    """Ищет Chromecast/Android TV и запоминает их адреса для мгновенного запуска."""
    try:
        import pychromecast
        import zeroconf
    except ImportError:
        log.warning("pychromecast не установлен")
        return []
    zconf = None
    browser = None
    try:
        zconf = zeroconf.Zeroconf()
        browser = pychromecast.CastBrowser(pychromecast.SimpleCastListener(), zconf)
        browser.start_discovery()
        time.sleep(max(0.5, timeout))
        found = list(browser.devices.values())
    except Exception:  # noqa: BLE001
        log.warning("Не удалось найти Chromecast", exc_info=True)
        return []
    finally:
        if browser is not None:
            try:
                browser.stop_discovery()
            except Exception:  # noqa: BLE001
                pass
        if zconf is not None:
            try:
                zconf.close()
            except Exception:  # noqa: BLE001
                pass
    rows = []
    with _lock:
        for info in found:
            try:
                key = str(info.uuid)
                row = {"id": key, "name": info.friendly_name or "Телевизор",
                       "model": info.model_name or "", "host": info.host or "",
                       "port": int(info.port or CAST_PORT), "kind": "chromecast"}
            except Exception:  # noqa: BLE001
                log.debug("Пропускаю устройство без адреса", exc_info=True)
                continue
            if not row["host"]:
                continue
            _cache[key] = row
            rows.append({k: row[k] for k in ("id", "name", "model", "host", "kind")})
    return sorted(rows, key=lambda r: r["name"].casefold())


def _connect(device_id: str):
    """Подключение к телевизору по сохранённому адресу (без mDNS — так надёжнее)."""
    import uuid as uuidlib

    import pychromecast
    with _lock:
        row = _cache.get(device_id)
    if row is None:
        return None, "Телевизор не найден в сети. Нажмите «Найти телевизоры» ещё раз."
    try:
        target = pychromecast.get_chromecast_from_host(
            (row["host"], row["port"], uuidlib.UUID(device_id),
             row.get("model") or None, row.get("name") or None),
            tries=2, timeout=8)
        target.wait(timeout=12)
        return target, ""
    except Exception as e:  # noqa: BLE001
        log.warning("Не удалось подключиться к «%s»", row.get("name"), exc_info=True)
        return None, f"Не удалось подключиться к «{row.get('name') or 'телевизору'}»: {e}"


def play_chromecast(device_id: str, media_url: str) -> dict:
    """Запускает живой HLS-поток на выбранном Chromecast/Android TV."""
    if not media_url:
        return {"ok": False, "error": "Поток ещё не готов"}
    if not device_id:
        return {"ok": False, "error": "Телевизор не выбран"}
    with _lock:
        known = device_id in _cache
    if not known:
        discover_chromecasts()
    target, err = _connect(device_id)
    if target is None:
        return {"ok": False, "error": err}
    try:
        mc = target.media_controller
        mc.play_media(media_url, "application/vnd.apple.mpegurl", stream_type="LIVE",
                      title="DushboardXV")
        mc.block_until_active(timeout=15)
    except Exception as e:  # noqa: BLE001
        log.warning("Не удалось запустить поток на телевизоре", exc_info=True)
        try:
            target.disconnect()
        except Exception:  # noqa: BLE001
            pass
        return {"ok": False, "error": f"Телевизор не принял поток: {e}"}
    global _active
    with _lock:
        old, _active = _active, target
    if old is not None:
        try:
            old.disconnect()
        except Exception:  # noqa: BLE001
            pass
    name = _cache.get(device_id, {}).get("name") or target.name
    log.info("Поток отправлен на «%s»", name)
    return {"ok": True, "device": name}


def stop_all() -> None:
    """Останавливает показ на ТВ и отпускает соединение."""
    global _active
    with _lock:
        target, _active = _active, None
    if target is not None:
        try:
            target.media_controller.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            target.quit_app()
        except Exception:  # noqa: BLE001
            pass
        try:
            target.disconnect()
        except Exception:  # noqa: BLE001
            pass


def host_of(device_id: str) -> str:
    """IP найденного телевизора — по нему подбирается правильный сетевой интерфейс."""
    with _lock:
        return str((_cache.get(device_id) or {}).get("host") or "")


def active_name() -> str:
    """Имя телевизора, на котором сейчас играет поток."""
    with _lock:
        if _active is None:
            return ""
        try:
            return str(_active.name or "")
        except Exception:  # noqa: BLE001
            return ""


def devices() -> dict:
    """Полный список для панели: Chromecast + Miracast + что доступно на этом ПК."""
    from .cast import ffmpeg_path, hls_js_path
    return {"ok": True,
            "chromecast": discover_chromecasts(),
            "miracast": miracast_devices(),
            "miracast_supported": miracast_supported(),
            "wifi": _wifi_present(),
            "ffmpeg": bool(ffmpeg_path()),
            "hls_js": hls_js_path() is not None,
            "platform": sys.platform}
