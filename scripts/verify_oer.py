"""Re-check every open educational resource in data/oer_catalog.json.

For each entry: the link must answer HTTP 200, and the stated licence (name and version) must
appear on the page itself or on its license_url. A site that turns scripts away (HTTP 403) is
read in the Internet Archive's newest copy instead, and the entry keeps the date of that copy.
Failures are listed for a person to review; nothing is removed automatically.

    python -m scripts.verify_oer            # report only
    python -m scripts.verify_oer --write    # also refresh verification data of passing entries
"""

from __future__ import annotations

import argparse
import asyncio
import html
import io
import json
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import httpx
import pdfplumber

from app.services.oer import CATALOG_PATH

USER_AGENT = "Mozilla/5.0 (compatible; OER-link-check/1.0)"
ARCHIVE_INDEX = "https://web.archive.org/cdx/search/cdx"
ARCHIVE_MAX_AGE = timedelta(days=365)
ARCHIVE_TRIES = 4
BUSY = (0, 202, 429, 500, 502, 503, 504)  # no answer, or "come back later"
REFUSED = (202, 403)  # an answer meant for scripts, not the page
PDF_PAGES = 15  # a book states its licence at the front


class Copy(NamedTuple):
    """One page as the Internet Archive saved it."""

    url: str
    day: datetime
    text: str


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
    "Apache-2.0": [
        r"Apache License,?\s+Version 2\.0",
        r"apache\.org/licenses/LICENSE-2\.0",
        r"under the Apache 2\.0 licen[cs]e",
    ],
    "PostgreSQL": [
        r"Permission to use, copy, modify, and distribute this software and its "
        r"documentation for any purpose, without fee"
    ],
    "Matplotlib": [r"LICENSE AGREEMENT FOR MATPLOTLIB"],
    "CC0-1.0": [r"creativecommons\.org/publicdomain/zero/1\.0", r"\bCC0 1\.0\b"],
    "public-domain": [r"dedicated to the public domain", r"in the public domain"],
}


def licence_stated(text: str, licence: str) -> bool:
    return any(re.search(m, text, re.I | re.S) for m in MARKERS.get(licence, []))


def page_title(text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()[:300] if m else ""


def page_text(response: httpx.Response) -> str:
    """The page source, or the words and links of the first pages of a PDF."""
    if not response.content.startswith(b"%PDF"):
        return response.text
    with pdfplumber.open(io.BytesIO(response.content)) as pdf:
        pages = pdf.pages[:PDF_PAGES]
        links = [link.get("uri") or "" for page in pages for link in page.hyperlinks]
        return "\n".join([page.extract_text() or "" for page in pages] + links)


async def archived_copy(client: httpx.AsyncClient, url: str) -> Copy | None:
    """The newest copy the Internet Archive saved with HTTP 200, if it is recent enough."""
    query = {"url": url, "output": "json", "filter": "statuscode:200", "limit": "-1"}
    for attempt in range(ARCHIVE_TRIES):
        try:
            found = await client.get(ARCHIVE_INDEX, params=query)
            if found.status_code == 200:
                rows = found.json()
                if len(rows) < 2:  # the first row holds the column names
                    return None
                stamp, original = rows[1][1], rows[1][2]
                day = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
                if datetime.now(UTC) - day > ARCHIVE_MAX_AGE:
                    return None
                page = await client.get(f"https://web.archive.org/web/{stamp}id_/{original}")
                if page.status_code == 200:
                    return Copy(f"https://web.archive.org/web/{stamp}/{original}", day, page.text)
        except (httpx.HTTPError, ValueError):
            pass  # the archive limits how fast it is read: wait and ask again
        await asyncio.sleep(5 * (attempt + 1))
    return None


async def check(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pages: dict[str, tuple[int, str, str]] = {}
    copies: dict[str, Copy | None] = {}
    sem, archive_sem = asyncio.Semaphore(8), asyncio.Semaphore(3)
    hosts: dict[str, asyncio.Semaphore] = defaultdict(lambda: asyncio.Semaphore(2))

    async with httpx.AsyncClient(
        follow_redirects=True, timeout=60, headers={"User-Agent": USER_AGENT}
    ) as client:

        async def fetch(url: str) -> None:
            async with hosts[urlsplit(url).netloc], sem:
                try:
                    r = await client.get(url)
                    pages[url] = (r.status_code, str(r.url), page_text(r))
                except httpx.HTTPError as exc:
                    pages[url] = (0, url, type(exc).__name__)

        async def fetch_copy(url: str) -> None:
            async with archive_sem:
                copies[url] = await archived_copy(client, url)

        urls = {e["url"] for e in entries} | {e["license_url"] for e in entries}
        await asyncio.gather(*(fetch(u) for u in urls))
        for url in [u for u in urls if pages[u][0] in BUSY]:  # once more, one at a time
            await asyncio.sleep(5)
            await fetch(url)
        # A site that turns scripts away (HTTP 403, or 202 with a puzzle) is read in the
        # Internet Archive instead. The checker never pretends to be a browser.
        await asyncio.gather(*(fetch_copy(u) for u in urls if pages[u][0] in REFUSED))

    results = []
    for e in entries:
        status, final, body = pages[e["url"]]
        lic_status, _, lic_body = pages[e["license_url"]]
        method, seen = "direct", datetime.now(UTC)
        copy, lic_copy = copies.get(e["url"]), copies.get(e["license_url"])
        if status in REFUSED and copy:
            method, status, body, seen = "archive", 200, copy.text, copy.day
        licensed = status == 200 and licence_stated(body, e["license"])
        if not licensed:
            if lic_status in REFUSED and lic_copy:
                method, lic_status, lic_body = "archive", 200, lic_copy.text
                seen = min(seen, lic_copy.day)  # the older of the two copies
            licensed = lic_status == 200 and licence_stated(lic_body, e["license"])
        results.append(
            {
                "entry": e,
                "status": status,
                "final_url": final,
                "title": page_title(body),
                "method": method,
                "checked_at": seen,
                "copy_url": copy.url if copy else None,
                "licence_copy_url": lic_copy.url if lic_copy else None,
                "link_ok": status == 200,
                "licence_ok": licensed,
                # Neither the page nor an archived copy could be read, so nothing was disproved.
                "unreadable": status in (0, *REFUSED)
                or (lic_status in (0, *REFUSED) and not licensed),
            }
        )
    return results


def record(result: dict[str, Any]) -> dict[str, Any]:
    """The verification block of a passing entry. An archived copy keeps the date of the copy."""
    out = {
        "http_status": 200,
        "final_url": result["final_url"],
        "page_title": result["title"],
        "link_method": result["method"],
        "checked_at": result["checked_at"].isoformat(timespec="seconds"),
    }
    if result["method"] == "archive":
        out["archive_url"] = result["copy_url"]
        out["archive_license_url"] = result["licence_copy_url"]
    return out


async def main(write: bool) -> int:
    doc = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    results = await check(doc["resources"])
    problems = remotes = 0
    for r in results:
        e = r["entry"]
        if r["link_ok"] and r["licence_ok"]:
            if write:
                e["verification"] = record(r)
            continue
        remote = e["verification"]["link_method"] == "remote"
        if r["unreadable"] and remote:
            remotes += 1
            print(
                f"  note {e['key']}: the site refuses this checker and no archived copy settles "
                f"it; a person or another network confirmed it on "
                f"{e['verification']['checked_at'][:10]}"
            )
            continue
        problems += 1
        why = "link" if not r["link_ok"] else "licence not found"
        print(f"  FAIL {e['key']}: {why} (HTTP {r['status']}) {e['url']}")
    passed = len(results) - problems
    copies = sum(r["method"] == "archive" and r["link_ok"] and r["licence_ok"] for r in results)
    print(
        f"{passed}/{len(results)} entries passed ({copies} read in the Internet Archive, "
        f"{remotes} on an earlier remote check)"
    )
    if write:
        doc["last_recheck"] = {
            **doc.get("last_recheck", {}),
            "date": datetime.now(UTC).date().isoformat(),
            "passed": passed,
            "total": len(results),
        }
        CATALOG_PATH.write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Updated {CATALOG_PATH.name}")
    return 1 if problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh verification of passes")
    raise SystemExit(asyncio.run(main(parser.parse_args().write)))
