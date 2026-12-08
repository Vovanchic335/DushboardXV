"""Трансляция окна программы на ТВ: локальный HLS-поток (ffmpeg) + HTTP-плеер для браузера ТВ.

Зачем так: Miracast/AirPlay/DLNA закрыты внутри ОС и из Python недоступны, а почти любой
Smart-TV умеет открыть http:// и играть HLS. Для Chromecast тот же поток отдаётся напрямую —
там браузер не нужен (см. app/tv.py).

Показывается только окно DushboardXV (захват по заголовку окна), а не весь экран: на компьютере
могут быть открыты чужие окна и переписка, им не место на общем телевизоре.

Требуется ffmpeg в PATH (winget install ffmpeg). Других зависимостей нет.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .constants import APP_TITLE

log = logging.getLogger(__name__)

PORT = 9867                      # порт трансляции (если занят — берётся любой свободный)
FFMPEG = "ffmpeg"                # можно переопределить переменной окружения FFMPEG
WINDOW_TITLE = APP_TITLE         # заголовок окна программы: по нему ffmpeg выбирает область захвата

# Плеер для ТВ: одна кнопка, полноэкранное видео, понятные ошибки.
_PLAYER_HTML = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DushboardXV — трансляция</title>
<style>
html,body{margin:0;height:100%;background:#000;color:#eaeef7;font-family:system-ui,-apple-system,sans-serif;overflow:hidden}
#wrap{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px;padding:24px}
video{position:fixed;inset:0;width:100%;height:100%;object-fit:contain;background:#000;display:none}
button{font-size:clamp(20px,3.2vw,34px);padding:18px 44px;border-radius:16px;border:0;cursor:pointer;
  background:linear-gradient(135deg,#2b6cb0,#4c9be8);color:#fff;box-shadow:0 10px 30px rgba(43,108,176,.45)}
button:active{transform:translateY(1px)}
#msg{font-size:clamp(15px,1.9vw,21px);opacity:.8;text-align:center;line-height:1.55;max-width:760px}
#msg b{opacity:1}
.hide{display:none!important}
</style></head><body>
<video id="v" playsinline muted></video>
<div id="wrap">
  <button id="play">&#9654;&nbsp; Показать экран</button>
  <div id="msg">Нажмите кнопку, чтобы начать показ.<br>Первые секунды идёт подготовка потока.</div>
</div>
<script src="/hls.js"></script>
<script>window.Hls||document.write('<script src="https://cdn.jsdelivr.net/npm/hls.js@1/dist/hls.min.js"><\\/script>')</script>
<script>
(function(){
  var SRC = "stream.m3u8" + location.search;
  var v = document.getElementById('v'), btn = document.getElementById('play'),
      msg = document.getElementById('msg'), wrap = document.getElementById('wrap'), hls = null;
  function fail(t){ msg.innerHTML = t; btn.classList.remove('hide'); wrap.style.display = ''; }
  function show(){
    btn.classList.add('hide'); msg.innerHTML = 'Подключаюсь к потоку…';
    if (window.Hls && Hls.isSupported()) {
      if (hls) { hls.destroy(); }
      hls = new Hls({maxBufferLength: 12, liveSyncDurationCount: 3, enableWorker: true});
      hls.loadSource(SRC); hls.attachMedia(v);
      hls.on(Hls.Events.MANIFEST_PARSED, function(){ v.play().catch(function(){}); });
      hls.on(Hls.Events.ERROR, function(e, d){
        if (!d.fatal) return;
        if (d.type === Hls.ErrorTypes.NETWORK_ERROR) { setTimeout(function(){ try { hls.startLoad(); } catch(_){} }, 1500); return; }
        fail('Связь прервана. Нажмите кнопку ещё раз или обновите страницу.');
      });
    } else if (v.canPlayType('application/vnd.apple.mpegurl')) {
      v.src = SRC; v.play().catch(function(){});
    } else { fail('Этот браузер не умеет HLS.<br>Поставьте на телевизор <b>TV Bro</b> или Chrome.'); return; }
    v.style.display = 'block'; wrap.style.display = 'none';
    if (v.requestFullscreen) { v.requestFullscreen().catch(function(){}); }
    v.play().catch(function(){});
  }
  v.addEventListener('playing', function(){ wrap.style.display = 'none'; v.style.display = 'block'; });
  btn.onclick = show;
  if (location.search.indexOf('auto=1') >= 0) { setTimeout(show, 300); }
})();
</script></body></html>"""


def _cached_ip(prefer: str = "", seconds: float = 10.0):
    """lan_ip() с кэшем: статус опрашивается каждые 2 секунды из панели."""
    box = _cached_ip.box
    now = time.time()
    if box and box[0] == prefer and now - box[2] < seconds:
        return box[1]
    ip = lan_ip(prefer)
    _cached_ip.box = (prefer, ip, now)
    return ip


_cached_ip.box = None  # type: ignore[attr-defined]


def _ip_score(ip: str) -> int:
    """Насколько адрес похож на «настоящий» адрес домашней сети (а не виртуальный адаптер)."""
    try:
        a, b, c, _d = (int(x) for x in ip.split("."))
    except ValueError:
        return -100
    if a == 127 or (a == 169 and b == 254):
        return -100                                  # loopback / APIPA
    if a == 172 and 16 <= b <= 31:
        return -50                                   # Docker, WSL, Hyper-V
    if a == 192 and b == 168:
        return 0 if c in (56, 99) else 30            # .56/.99 — VirtualBox/виртуалки
    if a == 10:
        return 20
    return 10


def _local_ips() -> list[str]:
    out: set[str] = set()
    try:
        out |= {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pass
    try:
        out |= set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return [ip for ip in out if _ip_score(ip) > -100]


def lan_ip(prefer: str = "") -> str:
    """IPv4 компьютера, который видит `prefer` (адрес телевизора), иначе — лучший адрес домашней сети."""
    if prefer:                                       # узнаём адрес интерфейса, через который виден ТВ
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((prefer, 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            pass
        finally:
            s.close()
    ips = _local_ips()
    if ips:
        return max(ips, key=_ip_score)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))                   # пакет не уходит, но маршрут выбирается правильный
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def free_port(preferred: int = PORT) -> int:
    for p in (preferred, 0):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("0.0.0.0", p))
            port = s.getsockname()[1]
        except OSError:
            continue
        finally:
            s.close()
        return port
    raise RuntimeError("Нет свободного TCP-порта")


def ffmpeg_path() -> str | None:
    """ffmpeg из PATH, из установки winget или рядом с программой (для сборки .exe)."""
    exe = os.environ.get("FFMPEG") or FFMPEG
    p = shutil.which(exe)
    if p:
        return p
    local = os.environ.get("LOCALAPPDATA") or ""
    bases = [Path(sys.executable).resolve().parent, Path(__file__).resolve().parent.parent]
    if local:                                     # winget ставит пакет, но не всегда добавляет в PATH
        bases += [Path(local) / "Microsoft" / "WinGet" / "Links"]
        bases += sorted((Path(local) / "Microsoft" / "WinGet" / "Packages").glob("Gyan.FFmpeg*/*/bin"))
    for base in bases:
        for name in ("ffmpeg.exe", "ffmpeg"):
            f = base / name
            if f.is_file():
                return str(f)
    return None


@lru_cache(maxsize=None)
def _caps(flag: str) -> frozenset[str]:
    """Имена из `ffmpeg -demuxers` / `-devices` / `-encoders`."""
    exe = ffmpeg_path()
    if not exe:
        return frozenset()
    try:
        r = subprocess.run([exe, "-hide_banner", f"-{flag}"], capture_output=True, timeout=20)
    except Exception:  # noqa: BLE001
        return frozenset()
    text = (r.stdout + r.stderr).decode("utf-8", "replace")
    return frozenset(re.findall(r"[a-z0-9_]{3,}", text))


@lru_cache(maxsize=None)
def _supports(what: str) -> bool:
    """Есть ли у ffmpeg такой demuxer/устройство/кодировщик: «demuxer=gdigrab», «device=wasapi»."""
    kind, _, name = what.partition("=")
    flag = {"demuxer": "demuxers", "device": "devices", "encoder": "encoders"}.get(kind, kind + "s")
    return bool(name) and name in _caps(flag)


def audio_supported() -> bool:
    """Можно ли захватить звук системы (WASAPI) этим ffmpeg."""
    return _supports("demuxer=wasapi") or _supports("device=wasapi")


def window_handle() -> int:
    """HWND окна программы по заголовку (0 — окно не найдено)."""
    if os.name != "nt":
        return 0
    try:
        import ctypes
        return int(ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE) or 0)
    except Exception:  # noqa: BLE001
        return 0


def window_found() -> bool:
    """Видно ли окно программы: без него захватывать нечего."""
    return window_handle() != 0


def _physical():  # noqa: D401
    """Переводит текущий поток в per-monitor DPI и возвращает функцию отката (или None).

    gdigrab снимает в физических пикселях, а процесс по умолчанию DPI-unaware: тот же окно
    приходит как 1489x906 вместо 1862x1132, и кадр уезжает. Читаем область окна в том же
    режиме, что и захват, иначе ffmpeg падает с «extends outside window area».
    """
    try:
        import ctypes

        fn = ctypes.windll.user32.SetThreadDpiAwarenessContext
        fn.restype = ctypes.c_void_p
        fn.argtypes = [ctypes.c_void_p]
        prev = fn(ctypes.c_void_p(-4))            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    except Exception:  # noqa: BLE001            # Windows старше 10 1703: остаёмся как есть
        return None
    if not prev:
        return None

    def restore():
        try:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(prev))
        except Exception:  # noqa: BLE001
            pass
    return restore


def _clip(rect: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Обрезает область по границам рабочего стола: окно у края экрана иначе уронит gdigrab."""
    try:
        import ctypes

        u = ctypes.windll.user32
        sx, sy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
        sw, sh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    except Exception:  # noqa: BLE001
        return rect
    x, y, w, h = rect
    x0, y0 = max(x, sx), max(y, sy)
    x1, y1 = min(x + w, sx + sw), min(y + h, sy + sh)
    if x1 - x0 < 64 or y1 - y0 < 64:
        return None
    return x0, y0, x1 - x0, y1 - y0


def window_rect() -> tuple[int, int, int, int] | None:
    """Клиентская область окна программы в пикселях gdigrab: (x, y, ширина, высота).

    Захват идёт по области экрана, а не по самому окну: WebView2 рисует через DirectComposition,
    и gdigrab с `title=` получает от него пустой кадр. Поэтому берём координаты окна и снимаем
    эту область рабочего стола — при условии, что окно не перекрыто (см. api.cast_start).
    """
    hwnd = window_handle()
    if not hwnd:
        return None
    restore = _physical()
    try:
        import ctypes
        import ctypes.wintypes as wt

        u = ctypes.windll.user32
        if u.IsIconic(hwnd):                      # свёрнутое окно не рисуется — снимать нечего
            return None
        u.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
        cr, pt = wt.RECT(), wt.POINT(0, 0)
        if not u.GetClientRect(hwnd, ctypes.byref(cr)) or not u.ClientToScreen(hwnd, ctypes.byref(pt)):
            return None
        if cr.right < 64 or cr.bottom < 64:
            return None
        return _clip((int(pt.x), int(pt.y), int(cr.right), int(cr.bottom)))
    except Exception:  # noqa: BLE001
        log.debug("Не удалось узнать область окна", exc_info=True)
        return None
    finally:
        if restore:
            restore()


def hls_js_path() -> Path | None:
    """Локальная копия hls.min.js (ТВ без интернета): рядом с cast.py, в app/ui/vendor, в .exe."""
    here = Path(__file__).resolve().parent
    bases = [here, here / "ui" / "vendor", here / "vendor"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases += [Path(meipass) / "app", Path(meipass) / "app" / "ui" / "vendor"]
    for base in bases:
        f = base / "hls.min.js"
        if f.is_file():
            return f
    return None


class _Handler(BaseHTTPRequestHandler):
    server_version = "DushboardXV-Cast"

    def log_message(self, fmt, *args):
        log.debug("cast http: " + fmt, *args)

    def _send(self, code: int, body, ctype: str):
        data = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):     # ТВ закрыл вкладку посреди ответа
            pass

    def do_GET(self):  # noqa: N802
        srv, u = self.server, urlparse(self.path)
        token = parse_qs(u.query).get("t", [None])[0]
        if u.path in ("/", "/tv"):
            if srv.cast_token and token != srv.cast_token:
                return self._send(403, "Нет доступа", "text/plain; charset=utf-8")
            return self._send(200, _PLAYER_HTML, "text/html; charset=utf-8")
        if u.path == "/hls.js":
            p = hls_js_path()
            if p is not None:
                return self._send(200, p.read_bytes(), "application/javascript")
            return self._send(404, "not found", "text/plain")
        if u.path.endswith(".m3u8") and srv.cast_token and token != srv.cast_token:
            return self._send(403, "Нет доступа", "text/plain; charset=utf-8")
        name = os.path.basename(u.path)
        if not name or not name.startswith(("stream.", "seg_")):
            return self._send(404, "not found", "text/plain")
        f = srv.cast_dir / name                    # сегменты: только имя, без путей
        if f.is_file():
            ctype = "application/vnd.apple.mpegurl" if f.suffix == ".m3u8" else "video/mp2t"
            return self._send(200, f.read_bytes(), ctype)
        return self._send(404, "not found", "text/plain")


class CastManager:
    """Один на приложение: ffmpeg-процесс + HTTP-сервер + папка с сегментами."""

    def __init__(self):
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._err = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._dir: Path | None = None
        self._port = 0
        self._token = ""
        self._url = ""
        self._audio = False
        self._error = ""
        self._prefer = ""          # адрес телевизора: по нему выбирается правильный сетевой интерфейс
        self._geom = None          # область окна, которую сейчас снимает ffmpeg
        self._watch: threading.Thread | None = None
        self._watch_stop = threading.Event()

    # ---------- внутреннее ----------
    def _cmd(self, d: Path, with_audio: bool) -> list[str]:
        exe = ffmpeg_path() or FFMPEG
        # Снимаем ровно область окна программы: рабочий стол и чужие окна в кадр не попадают.
        # Размеры округляем до чётных: H.264 (yuv420p) не принимает нечётные.
        rect = window_rect()
        if rect:
            x, y, w, h = rect
            src = ["-offset_x", str(x), "-offset_y", str(y),
                   "-video_size", f"{w - w % 2}x{h - h % 2}"]
            inp = "desktop"
        else:                                     # окно пропало — ffmpeg честно упадёт, см. _launch
            src, inp = [], f"title={WINDOW_TITLE}"
        video = ["-f", "gdigrab", "-framerate", "30", "-draw_mouse", "0", *src, "-i", inp,
                 "-vf", "scale=trunc(min(1920\\,iw)/2)*2:-2"]   # 4K грузит кодек — режем по ширине
        audio = ["-f", "wasapi", "-i", "default"] if with_audio else []
        return [exe, "-hide_banner", "-loglevel", "warning", *video, *audio,
                "-map", "0:v", *(["-map", "1:a"] if with_audio else []),
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
                "-pix_fmt", "yuv420p", "-crf", "26", "-maxrate", "8M", "-bufsize", "16M",
                "-g", "60", "-keyint_min", "30",
                *(["-c:a", "aac", "-b:a", "128k", "-ac", "2"] if with_audio else ["-an"]),
                "-f", "hls", "-hls_time", "2", "-hls_list_size", "6",
                "-hls_flags", "delete_segments+append_list+independent_segments",
                "-hls_segment_filename", str(d / "seg_%05d.ts"), str(d / "stream.m3u8")]

    def _launch(self, with_audio: bool) -> dict:
        d = self._dir
        assert d is not None
        self._err = open(d / "ffmpeg.log", "wb")
        self._audio = with_audio
        self._geom = window_rect()
        self._proc = subprocess.Popen(self._cmd(d, with_audio), cwd=str(d), stderr=self._err)
        m3u8 = d / "stream.m3u8"
        for _ in range(60):                                   # ждём первый сегмент до ~15 с
            if m3u8.is_file() and m3u8.stat().st_size > 0:
                log.info("Трансляция запущена: %s (аудио: %s)", self._url, with_audio)
                return {"ok": True, "url": self._url, "media": self.media_url(), "audio": with_audio}
            if self._proc.poll() is not None:
                break
            time.sleep(0.25)
        log_file = d / "ffmpeg.log"
        tail = log_file.read_text(encoding="utf-8", errors="replace")[-700:] if log_file.is_file() else ""
        self._cleanup()
        if with_audio:                                        # частая причина падения — звук
            log.warning("Трансляция без звука: ffmpeg с wasapi не запустился (%s)", tail.strip()[-150:])
            return self._launch(with_audio=False)
        if not window_rect():
            self._error = (f"Не вижу окно «{WINDOW_TITLE}» — транслируется только оно. "
                           "Разверните окно программы и нажмите ещё раз.")
        else:
            self._error = ("Не удалось захватить окно программы. "
                           "Разверните его и попробуйте снова.") + (f"\n{tail.strip()[-300:]}" if tail.strip() else "")
        return {"ok": False, "error": self._error}

    # ---------- слежение за окном ----------
    def _watch_loop(self) -> None:
        """Окно двигают и растягивают: перезапускаем захват, чтобы на ТВ шло именно оно."""
        last = self._geom
        while not self._watch_stop.wait(1.5):
            rect = window_rect()
            if rect is None:                     # свёрнуто/скрыто: ждём, пока вернётся
                continue
            if last and max(abs(a - b) for a, b in zip(rect, last)) < 16:
                continue
            if self._watch_stop.wait(0.9):       # окно ещё тянут — дождёмся, пока остановится
                return
            rect = window_rect()
            if rect is None:
                continue
            last = rect
            with self._lock:                     # сам перезапуск — коротко и под замком
                if self._proc is None or self._proc.poll() is not None or self._dir is None:
                    continue
                log.info("Окно изменило размер или положение — перезапускаю захват: %s", rect)
                self._cleanup()
                for f in self._dir.glob("seg_*.ts"):     # новый поток начнёт нумерацию заново
                    try:
                        f.unlink()
                    except OSError:
                        pass
                try:
                    (self._dir / "stream.m3u8").unlink()
                except OSError:
                    pass
                self._err = open(self._dir / "ffmpeg.log", "wb")
                self._geom = rect
                self._proc = subprocess.Popen(self._cmd(self._dir, self._audio),
                                              cwd=str(self._dir), stderr=self._err)

    def _watch_start(self) -> None:
        self._watch_stop.clear()
        if self._watch is None or not self._watch.is_alive():
            self._watch = threading.Thread(target=self._watch_loop, daemon=True)
            self._watch.start()

    def _watch_end(self) -> None:
        self._watch_stop.set()
        t, self._watch = self._watch, None
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=3)


    def _cleanup(self):
        p, self._proc = self._proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    log.warning("ffmpeg не завершился — оставляю системе")
        if self._err:
            try:
                self._err.close()
            except OSError:
                pass
            self._err = None

    def media_url(self) -> str:
        """Прямая ссылка на плейлист (для Chromecast — без страницы-плеера)."""
        if not self._port or not self._token:
            return ""
        return f"http://{_cached_ip(self._prefer)}:{self._port}/stream.m3u8?t={self._token}"

    # ---------- API ----------
    def status(self) -> dict:
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            if not running and self._proc is not None:
                self._error = self._error or f"ffmpeg завершился с кодом {self._proc.poll()}"
                self._proc = None
            return {"ok": True, "running": running, "url": self._url if running else "",
                    "media": self.media_url() if running else "", "port": self._port,
                    "ip": _cached_ip(self._prefer), "audio": self._audio,
                    "audio_possible": audio_supported(), "ffmpeg": bool(ffmpeg_path()),
                    "hls_js": hls_js_path() is not None, "error": self._error,
                    "window": window_found()}

    def start(self, with_audio: bool = False, prefer: str = "") -> dict:
        with self._lock:
            st = self.status()
            if st["running"]:
                return {"ok": True, "url": self._url, "media": self.media_url(),
                        "already": True, "audio": self._audio}
            self._error = ""
            if not ffmpeg_path():
                self._error = "Не найден ffmpeg. Установите его: winget install ffmpeg (потом перезапустите программу)."
                return {"ok": False, "error": self._error}
            if not window_rect():
                self._error = (f"Не вижу окно «{WINDOW_TITLE}» — транслируется только оно. "
                               "Разверните окно программы и нажмите ещё раз.")
                return {"ok": False, "error": self._error}
            self._dir = Path(tempfile.mkdtemp(prefix="dushboard_cast_"))
            self._prefer = prefer or ""
            self._port, self._token = free_port(), secrets.token_hex(4)
            self._url = f"http://{_cached_ip(self._prefer)}:{self._port}/tv?t={self._token}"
            # Папка и токен назначаются ДО старта сервера: иначе первый запрос ТВ получит 404.
            self._server = ThreadingHTTPServer(("0.0.0.0", self._port), _Handler)
            self._server.cast_dir = self._dir
            self._server.cast_token = self._token
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            r = self._launch(with_audio=bool(with_audio) and audio_supported())
            if r.get("ok"):
                self._watch_start()
            return r

    def stop(self) -> dict:
        self._watch_stop.set()          # сначала останавливаем слежение — вне замка, иначе join ждёт его
        self._watch_end()
        with self._lock:
            self._cleanup()
            if self._server is not None:
                try:
                    self._server.shutdown()
                    self._server.server_close()
                except Exception:  # noqa: BLE001
                    log.exception("Не удалось остановить HTTP-сервер трансляции")
                self._server = None
            if self._dir and self._dir.is_dir():
                shutil.rmtree(self._dir, ignore_errors=True)
            self._dir, self._url, self._port, self._token, self._prefer = None, "", 0, "", ""
            self._geom = None
            log.info("Трансляция остановлена")
            return {"ok": True}


cast_manager = CastManager()
