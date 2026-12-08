"""HTTP-слой трансляции: плеер, плейлист, сегменты, защита от чужих путей.

ffmpeg здесь не нужен: сервер поднимается с готовой папкой сегментов.
"""
import http.client
import threading
from http.server import ThreadingHTTPServer

import pytest

from app import cast


@pytest.fixture
def srv(tmp_path):
    (tmp_path / "stream.m3u8").write_text("#EXTM3U\n#EXT-X-VERSION:3\n", encoding="utf-8")
    (tmp_path / "seg_00000.ts").write_bytes(b"\x47" * 188)
    (tmp_path / "secret.txt").write_text("не отдавать", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), cast._Handler)
    server.cast_dir = tmp_path
    server.cast_token = "tok123"
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def get(server, path):
    c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read(), r.getheader("Content-Type")
    finally:
        c.close()


def test_player_page_with_token(srv):
    code, body, ctype = get(srv, "/tv?t=tok123")
    assert code == 200
    assert "text/html" in ctype
    assert "Показать экран".encode() in body
    assert b"<video" in body


def test_root_alias_is_player(srv):
    assert get(srv, "/?t=tok123")[0] == 200


def test_player_page_requires_token(srv):
    assert get(srv, "/tv")[0] == 403
    assert get(srv, "/tv?t=wrong")[0] == 403


def test_no_token_set_opens_player(srv):
    srv.cast_token = ""
    try:
        assert get(srv, "/tv")[0] == 200
    finally:
        srv.cast_token = "tok123"


def test_playlist_and_segment(srv):
    code, body, ctype = get(srv, "/stream.m3u8?t=tok123")
    assert code == 200
    assert "mpegurl" in ctype
    assert b"#EXTM3U" in body

    # сегменты запрашиваются без токена: hls.js не умеет дописывать query к каждому
    code, body, ctype = get(srv, "/seg_00000.ts")
    assert code == 200
    assert ctype == "video/mp2t"
    assert len(body) == 188


def test_playlist_without_token_is_denied(srv):
    assert get(srv, "/stream.m3u8")[0] == 403


def test_other_files_are_not_served(srv):
    assert get(srv, "/secret.txt")[0] == 404
    assert get(srv, "/../secret.txt")[0] == 404
    assert get(srv, "/..%2F..%2Fsecret.txt")[0] == 404


def test_missing_segment(srv):
    assert get(srv, "/seg_99999.ts")[0] == 404


def test_hls_js_absent_gives_404(srv, monkeypatch):
    monkeypatch.setattr(cast, "hls_js_path", lambda: None)
    assert get(srv, "/hls.js")[0] == 404


def test_hls_js_served_from_disk(srv, tmp_path, monkeypatch):
    lib = tmp_path / "hls.min.js"
    lib.write_text("window.Hls={};", encoding="utf-8")
    monkeypatch.setattr(cast, "hls_js_path", lambda: lib)
    code, body, ctype = get(srv, "/hls.js")
    assert code == 200
    assert "javascript" in ctype
    assert body == b"window.Hls={};"


def test_cors_header_present(srv):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
    try:
        c.request("GET", "/stream.m3u8?t=tok123")
        assert c.getresponse().getheader("Access-Control-Allow-Origin") == "*"
    finally:
        c.close()


@pytest.mark.parametrize("ip,usable", [
    ("192.168.0.77", True), ("10.1.2.3", True), ("172.19.0.1", True),
    ("127.0.0.1", False), ("169.254.5.5", False),
])
def test_ip_score_filters_virtual_adapters(ip, usable):
    assert (cast._ip_score(ip) > -100) is usable


def test_home_network_preferred_over_virtual():
    assert cast._ip_score("192.168.0.77") > cast._ip_score("172.19.0.1")
    assert cast._ip_score("192.168.0.77") > cast._ip_score("192.168.56.1")


def test_free_port_is_usable():
    port = cast.free_port()
    assert 0 < port < 65536


def test_capture_is_limited_to_app_window(tmp_path, monkeypatch):
    """На телевизор попадает только область окна программы, а не весь рабочий стол."""
    monkeypatch.setattr(cast, "window_rect", lambda: (100, 50, 1201, 801))
    cmd = cast.cast_manager._cmd(tmp_path, with_audio=False)
    src = cmd[cmd.index("-i") + 1]
    assert src == "desktop"                       # область экрана, ограниченная окном
    assert cmd[cmd.index("-offset_x") + 1] == "100"
    assert cmd[cmd.index("-offset_y") + 1] == "50"
    assert cmd[cmd.index("-video_size") + 1] == "1200x800"   # чётные размеры для H.264
    assert cmd[cmd.index("-draw_mouse") + 1] == "0"


def test_capture_falls_back_to_window_title(tmp_path, monkeypatch):
    """Если окно пропало, ffmpeg ищет его по заголовку и сам сообщает об ошибке."""
    monkeypatch.setattr(cast, "window_rect", lambda: None)
    cmd = cast.cast_manager._cmd(tmp_path, with_audio=False)
    assert cmd[cmd.index("-i") + 1] == f"title={cast.WINDOW_TITLE}"
    assert "-offset_x" not in cmd


def test_capture_uses_h264_and_hls(tmp_path):
    cmd = cast.cast_manager._cmd(tmp_path, with_audio=False)
    assert cmd[cmd.index("-c:v") + 1] == "libx264"
    assert cmd[cmd.index("-hls_time") + 1] == "2"
    assert cmd[-1].endswith("stream.m3u8")
    assert "-an" in cmd


def test_window_title_matches_app_title():
    from app.constants import APP_TITLE
    assert cast.WINDOW_TITLE == APP_TITLE


def test_start_refuses_without_window(monkeypatch):
    """Без окна транслировать нечего: сразу понятная ошибка, без запуска ffmpeg."""
    monkeypatch.setattr(cast, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(cast, "window_rect", lambda: None)
    r = cast.cast_manager.start()
    assert r["ok"] is False
    assert "окно" in r["error"].lower()


def test_window_rect_is_none_for_unknown_window(monkeypatch):
    monkeypatch.setattr(cast, "window_handle", lambda: 0)
    assert cast.window_rect() is None


def test_window_rect_clips_to_desktop(monkeypatch):
    """Окно у края экрана обрезается: иначе gdigrab падает «outside window area»."""
    import ctypes

    class _User32:
        def __init__(self, rect):
            self._rect = rect

        def GetSystemMetrics(self, i):
            return {76: self._rect[0], 77: self._rect[1],
                    78: self._rect[2], 79: self._rect[3]}[i]

    def fake_windll():
        return type("W", (), {"user32": _User32((0, 0, 1920, 1080))})

    monkeypatch.setattr(ctypes, "windll", fake_windll(), raising=False)
    assert cast._clip((-100, -50, 500, 300)) == (0, 0, 400, 250)
    assert cast._clip((1800, 1000, 500, 300)) == (1800, 1000, 120, 80)
    assert cast._clip((10, 10, 500, 300)) == (10, 10, 500, 300)


def test_clip_drops_area_outside_desktop(monkeypatch):
    import ctypes

    class _User32:
        def GetSystemMetrics(self, i):
            return {76: 0, 77: 0, 78: 1920, 79: 1080}[i]

    monkeypatch.setattr(
        ctypes, "windll", type("W", (), {"user32": _User32()}), raising=False)
    assert cast._clip((5000, 5000, 800, 600)) is None
