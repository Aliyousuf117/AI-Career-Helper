"""Jinja2 template environment shared by all page routers."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from app.core.config import get_settings
from app.core.i18n import gettext, request_lang

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["settings"] = get_settings()
templates.env.globals["_"] = gettext
templates.env.globals["request_lang"] = request_lang


def _license_label(code: str | None) -> str:
    from app.services.oer import license_label  # services import models; keep templating light

    return license_label(code) if code else ""


templates.env.filters["license_label"] = _license_label


def md_lite(text: str | None) -> Markup:
    """Escape, then allow only **bold**, "- " bullet lists and line breaks (mirrors chat.js)."""
    html: list[str] = []
    in_list = False
    for line in str(escape(text or "")).split("\n"):
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", line)
        bullet = re.match(r"^\s*[-*•]\s+(.*)$", line)
        if bullet:
            if not in_list:
                html.append('<ul class="list-disc space-y-1 pl-5">')
                in_list = True
            html.append(f"<li>{bullet.group(1)}</li>")
            continue
        if in_list:
            html.append("</ul>")
            in_list = False
        html.append(f"{line}<br>" if line.strip() else "<br>")
    if in_list:
        html.append("</ul>")
    return Markup(re.sub(r"(<br>)+$", "", "".join(html)))


templates.env.filters["md_lite"] = md_lite


def is_htmx(request: Request) -> bool:
    """True when the request was issued by HTMX (so we can return partials)."""
    return request.headers.get("HX-Request") == "true"
