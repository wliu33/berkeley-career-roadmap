"""Self-contained interactive HTML roadmap (no external scripts or CDNs)."""

from __future__ import annotations

import html
import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("template.html")


def render_html(data: dict, path: Path, back_link: str | None = None) -> Path:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.read_text()
    page = page.replace("__TITLE__", html.escape(f"{data['career']['name']} Roadmap"))
    link = f'<a class="back" href="{html.escape(back_link)}">&larr; All careers</a>' if back_link else ""
    page = page.replace("__BACK_LINK__", link)
    page = page.replace("/*__DATA__*/", payload)
    path.write_text(page, encoding="utf-8")
    return path
