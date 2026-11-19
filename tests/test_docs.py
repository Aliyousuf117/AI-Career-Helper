"""Documentation stays in step with the code."""

from __future__ import annotations

import re
from pathlib import Path

from app.main import app

ROOT = Path(__file__).resolve().parents[1]


def test_every_json_operation_is_documented():
    doc = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| (GET|POST|PATCH|PUT|DELETE) \| `([^`]+)` \|", doc, re.M))
    ops = {
        (method.upper(), path)
        for path, item in app.openapi()["paths"].items()
        if path.startswith("/api/")
        for method in item
    }
    assert ops - listed == set(), "add these to docs/api.md"
    assert listed - ops == set(), "these in docs/api.md no longer exist"


def test_docs_links_point_to_existing_files():
    for doc in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        text = doc.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?://|#|mailto:)([^)#\s]+)", text):
            assert (doc.parent / target).exists(), f"{doc.name}: broken link {target}"


def test_env_example_lists_every_setting():
    from app.core.config import Settings

    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    missing = [
        name.upper()
        for name in Settings.model_fields
        if not re.search(rf"^#?\s*{name.upper()}=", example, re.M)
    ]
    assert missing == [], "add these to .env.example"
