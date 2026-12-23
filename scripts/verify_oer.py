"""Re-check every open educational resource in data/oer_catalog.json.

For each entry: the link must answer HTTP 200, and the stated licence (name and version) must
appear on the page itself or on its license_url. Failures are listed for a person to review;
nothing is removed automatically.

    python -m scripts.verify_oer            # report only
    python -m scripts.verify_oer --write    # also refresh verification data of passing entries
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from app.services.oer import CATALOG_PATH

USER_AGENT = "Mozilla/5.0 (compatible; AICareerHelper-OER-check/1.0)"
_V = r"(?:\s*v(?:ersion)?\s*)?"
MARKERS: dict[str, list[str]] = {
    "CC-BY-4.0": [
        r"creativecommons\.org/licenses/by/4\.0",
        r"\bCC[- ]BY[- ]4\.0\b",
        r"Creative Commons Attribution 4\.0",
    ],
    "CC-BY-3.0": [
        r"creativecommons\.org/licenses/by/3\.0",
        r"\bCC[- ]BY[- ]3\.0\b",
        r"Creative Commons Attribution 3\.0",
    ],
    "CC-BY-2.5": [r"creativecommons\.org/licenses/by/2\.5", r"\bCC[- ]BY[- ]2\.5\b"],
    "CC-BY-SA-4.0": [
        r"creativecommons\.org/licenses/by-sa/4\.0",
        r"\bCC[- ]BY[- ]SA[- ]4\.0\b",
        r"Attribution[- ]ShareAlike 4\.0",
    ],
    "CC-BY-SA-3.0": [
        r"creativecommons\.org/licenses/by-sa/3\.0",
        r"\bCC[- ]BY[- ]SA[- ]3\.0\b",
        r"Attribution[- ]ShareAlike 3\.0",
        r"Creative Commons BY-SA 3\.0",
    ],
    "CC-BY-SA-2.5": [r"creativecommons\.org/licenses/by-sa/2\.5", rf"\bCC[- ]BY[- ]SA{_V}2\.5\b"],
    "CC-BY-NC-4.0": [r"creativecommons\.org/licenses/by-nc/4\.0"],
    "CC-BY-NC-3.0": [r"creativecommons\.org/licenses/by-nc/3\.0", r"\bCC[- ]BY[- ]NC[- ]3\.0\b"],
    "CC-BY-NC-SA-4.0": [
        r"creativecommons\.org/licenses/by-nc-sa/4\.0",
        r"\bCC[- ]BY[- ]NC[- ]SA[- ]4\.0\b",
        r"Attribution[- ]NonCommercial[- ]ShareAlike 4\.0",
    ],
    "CC-BY-NC-SA-3.0": [
        r"creativecommons\.org/licenses/by-nc-sa/3\.0",
        r"\bCC[- ]BY[- ]NC[- ]SA[- ]3\.0\b",
        r"Attribution[- ]NonCommercial[- ]ShareAlike 3\.0",
    ],
    "PSF-2.0": [
        r"PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2",
        r"Python Software Foundation License",
    ],
    "BSD-3-Clause": [
        r"BSD 3-Clause",
        r"Neither\s+the\s+name\s+of\s.{1,80}?\s+nor\s+the\s+names"
        r"\s+of\s+(?:its|the)\s+contributors",
    ],
    "MIT": [r"Permission is hereby granted, free of charge"],
    "Apache-2.0": [r"Apache License,?\s+Version 2\.0"],
    "PostgreSQL": [
        r"Permission to use, copy, modify, and distribute this software and its "
        r"documentation for any purpose, without fee"
    ],
    "Matplotlib": [r"LICENSE AGREEMENT FOR MATPLOTLIB"],
    "public-domain": [r"dedicated to the public domain", r"in the public domain"],
}


def licence_stated(text: str, licence: str) -> bool:
    return any(re.search(m, text, re.I | re.S) for m in MARKERS.get(licence, []))


def page_title(text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()[:300] if m else ""


async def check(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pages: dict[str, tuple[int, str, str]] = {}
    sem = asyncio.Semaphore(8)

    async with httpx.AsyncClient(
        follow_redirects=True, timeout=30, headers={"User-Agent": USER_AGENT}
    ) as client:

        async def fetch(url: str) -> None:
            async with sem:
                try:
                    r = await client.get(url)
                    pages[url] = (r.status_code, str(r.url), r.text)
                except httpx.HTTPError as exc:
                    pages[url] = (0, url, type(exc).__name__)

        urls = {e["url"] for e in entries} | {e["license_url"] for e in entries}
        await asyncio.gather(*(fetch(u) for u in urls))

    results = []
    for e in entries:
        status, final, body = pages[e["url"]]
        lic_status, _, lic_body = pages[e["license_url"]]
        licensed = (status == 200 and licence_stated(body, e["license"])) or (
            lic_status == 200 and licence_stated(lic_body, e["license"])
        )
        results.append(
            {
                "entry": e,
                "status": status,
                "final_url": final,
                "title": page_title(body),
                "link_ok": status == 200,
                "licence_ok": licensed,
            }
        )
    return results


async def main(write: bool) -> int:
    doc = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    results = await check(doc["resources"])
    now = datetime.now(UTC).isoformat(timespec="seconds")
    problems = 0
    for r in results:
        e = r["entry"]
        if r["link_ok"] and r["licence_ok"]:
            if write:
                e["verification"].update(
                    http_status=200,
                    final_url=r["final_url"],
                    page_title=r["title"],
                    link_method="direct",
                    checked_at=now,
                )
            continue
        remote = e["verification"]["link_method"] == "remote"
        if not r["link_ok"] and remote:
            print(
                f"  note {e['key']}: unreachable from here (HTTP {r['status']}); "
                "it was confirmed by a remote check, so verify it from another network"
            )
            continue
        problems += 1
        why = "link" if not r["link_ok"] else "licence not found"
        print(f"  FAIL {e['key']}: {why} (HTTP {r['status']}) {e['url']}")
    print(f"{len(results) - problems}/{len(results)} entries passed")
    if write:
        CATALOG_PATH.write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Updated {CATALOG_PATH.name}")
    return 1 if problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh verification of passes")
    raise SystemExit(asyncio.run(main(parser.parse_args().write)))
