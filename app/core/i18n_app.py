"""Arabic text for the signed-in app (the landing page's text is in `i18n.py`).

English is the key. The entries live in `ar_app.json`, grouped by page so they are easy to
review; a test fails if a template's `_()` text has no Arabic here or in `i18n.AR`, or if a
Python-side label (widgets, steps, formats, skills, days) has none.
"""

from __future__ import annotations

import json
from pathlib import Path

_SECTIONS: dict[str, dict[str, str]] = json.loads(
    (Path(__file__).with_name("ar_app.json")).read_text(encoding="utf-8")
)
AR_APP: dict[str, str] = {en: ar for section in _SECTIONS.values() for en, ar in section.items()}
