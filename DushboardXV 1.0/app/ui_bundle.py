"""Сборка интерфейса в одну HTML-страницу (CSS и JS вставляются внутрь).

Так файлы интерфейса не лежат на диске отдельно и не требуют локального веб-сервера.
"""
from __future__ import annotations

from .paths import ui_dir

JS_ORDER = ["00_util.js", "10_bridge.js", "20_theme.js", "30_widgets.js", "40_screens.js",
            "50_dashboard.js", "58_cast.js", "60_panels.js", "70_data.js", "75_picker.js",
            "99_main.js"]


def build_html(dev: bool = False) -> str:
    root = ui_dir()
    html = (root / "index.html").read_text(encoding="utf-8")
    css = (root / "css" / "app.css").read_text(encoding="utf-8")
    scripts = []
    if dev:   # только для dev_server.py: имитация pywebview в обычном браузере
        scripts.append((root / "js" / "dev_shim.js").read_text(encoding="utf-8"))
    for name in JS_ORDER:
        scripts.append((root / "js" / name).read_text(encoding="utf-8"))
    html = html.replace("/*__CSS__*/", css)
    html = html.replace("/*__JS__*/", "\n;\n".join(scripts))
    return html
