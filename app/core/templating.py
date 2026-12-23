"""Jinja2 template environment shared by all page routers."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context
from markupsafe import Markup, escape

from app.core.config import get_settings
from app.core.i18n import (
    context_lang,
    format_date,
    gettext,
    ngettext,
    request_lang,
    short_date,
    translate_known,
)

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["settings"] = get_settings()
templates.env.globals["_"] = gettext
templates.env.globals["_n"] = ngettext
templates.env.globals["request_lang"] = request_lang
templates.env.filters["t"] = translate_known
templates.env.filters["short_date"] = short_date


def _license_label(code: str | None) -> str:
    from app.services.oer import license_label  # services import models; keep templating light

    return license_label(code) if code else ""


templates.env.filters["license_label"] = _license_label


@pass_context
def _local_when(ctx: Context, dt: datetime, tz: str) -> str:
    """'Mon 03 Nov 2026, 18:00' in the given zone, in the page language."""
    from app.services.scheduling import _aware

    return format_date(
        _aware(dt).astimezone(ZoneInfo(tz)), context_lang(ctx), year=True, time=True, day=True
    )


templates.env.globals["local_when"] = _local_when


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
