# Code review and impact analysis: proposed `scripts/add_oer.py` and `data/oer_expansion.json` (38 new skills, 183 resources)

How this was checked: I read both uploaded files and the codebase at commit `0904f10`, then exported the tracked files with `git archive HEAD` into scratch copies under `C:\Users\alsaq\AppData\Local\Temp\claude\s\395784387698\scratchpad\research\codecheck\`. The real repository was not modified; the only file written there is this note. The uploaded script ran with `scripts.verify_oer.check` mocked, so no network requests were made, in three scenarios: every link passes; every `openstax.org` URL fails like a TCP reset (status 0); and a second run after a partial first one. The full `pytest` suite ran on the baseline copy, on the merged copy, and on a merged copy with the proposed fixes. Alias matching was probed with the real `find_skills_in_text`, `skills_grounded` and `score_job`, and `scripts.oer_report` was run on the merged data. Repo links below are relative to the repo root (`../../` from this file). The uploaded files and scratch logs are local `file:///` paths, which a temp cleanup may delete; the drivers in `codecheck/tools/` reproduce every result.

## 1. Is `add_oer.py` correct (check() shape, catalog and taxonomy schema, dedupe, two-resource rule, dropped fields, formatting, header fields, exit code)?

### Takeaway
The merge core is sound. It reads `verify_oer.check()`'s results correctly and writes catalog entries and taxonomy skills in exactly the existing schemas. It has seven defects, though:

- It always exits 0.
- It rewrites `taxonomy.json` into a different layout (+657/-83 lines).
- It always records `link_method` as "direct" (see section 2).
- It doesn't dedupe entries inside the expansion.
- Its two-resource rule doesn't converge across runs: two entries permanently lose a skill.
- It writes files even when nothing changed.
- It leaves `verified_on`, `inclusion_criteria` and `review_notes` stale.

A corrected version below fixes these. It passes ruff, ruff format and mypy and was validated in scratch copies.

### Cited Findings
**Return shape**
- `check()` returns one dict per entry with the keys `entry, status, final_url, title, link_ok, licence_ok` ([scripts/verify_oer.py L111-128](../../scripts/verify_oer.py)). `add_oer.py` reads exactly these keys ([add_oer.py L39-46, L58-64, L78-81](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- A connection error (any `httpx.HTTPError`) is stored as status 0, with the exception class name as the page body ([verify_oer.py L100-106](../../scripts/verify_oer.py)).
- The licence passes if its marker appears on the page or on `license_url` ([verify_oer.py L115-117](../../scripts/verify_oer.py)).

**Catalog schema**
- All 103 catalog entries share the same 16 keys: `cost, description, format, key, language, level, license, license_note, license_url, media, provider, resource_type, skills, title, url, verification`. `verification` always holds `checked_at, final_url, http_status, link_method, page_title` ([data/oer_catalog.json](../../data/oer_catalog.json)).
- All 183 expansion entries have the 15 non-verification fields plus `profession, kind, evidence` ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)). `merge()` removes those three and adds the five-field `verification` ([add_oer.py L54, L58-64](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- After the merge, the corrected run showed all 286 entries sharing one keyset. The merged catalog loads through `sync_catalog` and passes every field check in `tests/test_oer.py` except the language assertion (section 4) ([scratch run](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/merged_pytest.txt)).

**Fields it drops**
- `profession` has 20 values, for example "Career & workplace skills" 24, "Data & AI" 25 and "Accounting & finance" 12.
- `kind` values: textbook 66, course 47, video 37, tutorial 23, slides 6, article 4.
- `evidence` values: catalogue 110, source 55, page 18 ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)).
- The script's comment says these fields are "used by the browsing page only" ([add_oer.py L26](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)). No template or Python file in `app/` or `scripts/` reads `profession`. The only grep hits are the unrelated words in [app/services/job_matching.py L59](../../app/services/job_matching.py) and [app/services/roadmap.py L63](../../app/services/roadmap.py).
- `license_note` is kept; 80 of the 183 entries have one, for example "Licence as given in OpenStax's own book catalogue." ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)).

**Taxonomy schema**
- Existing skills are `{key, name, category, aliases}`, with `aliases` as one comma-separated string ([data/taxonomy.json L3-38](../../data/taxonomy.json)). The 38 new skills use the same four fields and format, and none collides with an existing key.
- The 183 resources reference 17 existing skills (for example `soft.communication` 13, `data.statistics` 9, `data.ml_basics` 7) plus the 38 new ones. No skill key is unknown ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)).
- The `skills` table uses key `String(100)`, name `String(120)` and category `String(80)` ([app/models/skill.py L16-18](../../app/models/skill.py)). The longest new name is 39 characters ("Artificial intelligence & generative AI") and the longest new key is 27.

**Dedupe**
- Dedupe runs only against the catalog: by exact key, and by `url.rstrip("/")` ([add_oer.py L37-46](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- No expansion entry duplicates the catalog, even after normalising scheme, `www.`, trailing slash, `index.html` and fragments. The expansion has no duplicate keys or URLs either (scratch analysis). Duplicates inside the expansion are never checked, though.
- `sync_catalog` builds `existing` once, before the loop, and creates a new `OERResource(key=...)` for every key it doesn't find ([app/services/oer.py L87-91](../../app/services/oer.py)). `oer_resources.key` is unique ([app/models/oer.py L28](../../app/models/oer.py)).

**Two-resource rule**
- The script counts passing entries per new skill. Skills with fewer than 2 are left out and stripped from their entries; entries left with no skills are skipped ([add_oer.py L49-57](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)). This is the same threshold the test enforces ([tests/test_oer.py L50-53](../../tests/test_oer.py)).
- With every link passing, all 38 new skills qualify. Seven have exactly 2 resources (`career.freelancing, data.gis, eng.safety, finance.personal, hospitality.food, hospitality.tourism, social.services`); `career.job_search` has the most, 10 (scratch analysis).
- With the 36 OpenStax entries failing, the script printed: "147/183 entries passed … Added 147 resources. The library now has 250. Skills left out (fewer than two passing resources): finance.economics, health.nursing, law.business, social.psychology" ([scratch run](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/mock_merge.py)).
- A second run of the uploaded script with everything reachable printed "Added 36 resources. The library now has 286." But the result has 398 skill links instead of 400:
  - `openlearn-understanding-depression-and-anxiety` permanently lacks `social.psychology`.
  - `ocw-15-481x-adaptive-markets-financial-market-dynamics-and-human-behavior-fall-2022` permanently lacks `finance.economics`.
  - Both skills are in the taxonomy by then. Entries already in the catalog are excluded from `passed` ([add_oer.py L44](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)), so they are never counted or repaired.

**Formatting and diff noise**
- The catalog is written as `json.dumps(indent=2, ensure_ascii=False) + "\n"` ([add_oer.py L71-72](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)). That is the writer `verify_oer` uses ([verify_oer.py L160-162](../../scripts/verify_oer.py)), so the catalog diff is append-only: +5393/-0 (scratch `git diff --numstat`).
- `taxonomy.json` is laid out by hand: one skill per line, blank lines between categories, 122 lines ([data/taxonomy.json L1-40](../../data/taxonomy.json)). `save()` rewrites it with `indent=2`, producing +657/-83 lines. The corrected writer produces +55/-1 for one run and +58/-1 for two (scratch `git diff --numstat`).
- Line endings:
  - The working copy of `data/oer_catalog.json` contains 3,155 CR characters, so it is CRLF (written on Windows); `taxonomy.json` contains none.
  - This repo has `core.autocrlf=true`, so git normalises line endings and they don't show in diffs (repo inspection).
  - `Path.write_text` only takes an explicit `newline=` argument since Python 3.10 ([pathlib docs](https://docs.python.org/3/library/pathlib.html#pathlib.Path.write_text)).

**Header fields and review notes**
- The catalog header holds `verified_on: "2026-12-23"`, and `inclusion_criteria` ends: "Every entry passed a link check (HTTP 200) and its licence was found stated on the page or on the licence page given in license_url." ([data/oer_catalog.json L3-4](../../data/oer_catalog.json)).
- `add_oer.py` changes neither field, but stamps new entries with the merge time ([add_oer.py L36, L63, L84-88](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- The library page prints "Every link and licence was checked on {{ verified_on }}" ([app/templates/library/index.html L8](../../app/templates/library/index.html)), filled from the header ([app/api/oer.py L58](../../app/api/oer.py)).
- The catalog has a top-level `review_notes` with `excluded` (10) and `corrections` (5) ([data/oer_catalog.json](../../data/oer_catalog.json)), and the PDF report prints both tables ([scripts/oer_report.py L548-562](../../scripts/oer_report.py)). `add_oer.py` only prints failures ([add_oer.py L78-82](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).

**Exit code, messages, writes**
- `main()` returns 0 unconditionally ([add_oer.py L92](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)). With 36 failures, both the report-only run and the `--write` run printed "147/183 entries passed" and returned 0 (scratch run). `verify_oer`, by contrast, returns 1 when there are problems ([verify_oer.py L164](../../scripts/verify_oer.py)).
- A connection failure is reported as "HTTP 0" ([add_oer.py L80](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- `--write` saves both files even when nothing was added ([add_oer.py L83-88](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)), so a run with the network down still reformats `taxonomy.json`.

**CI gates**
- CI runs `ruff check .`, `ruff format --check .` and `mypy app scripts` ([.github/workflows/ci.yml L31-36](../../.github/workflows/ci.yml)); ruff's line length is 100 ([pyproject.toml L8](../../pyproject.toml)).
- The uploaded script passes all three. My first corrected draft failed ruff ASYNC240 (blocking `Path` I/O inside `async main`) and two mypy Optional-narrowing checks. Both are fixed below, using `asyncio.to_thread` as [scripts/seed.py L41](../../scripts/seed.py) does and an explicit `far is not None` (scratch run).

### Inferences
- If a future expansion lists the same key twice, the uploaded script appends both entries. `sync_catalog` would then create two `OERResource` rows with that key, and the unique constraint would fail at commit on the first `/library` load (`ensure_catalog`) and in `scripts.seed`; `tests/test_oer.py` L26 would also fail. This follows from [oer.py L87-91](../../app/services/oer.py) but was not run.
- `evidence` is the only record of where each licence claim came from (110 entries say "catalogue"). Keeping it costs nothing: store it as `verification["licence_source"]`, because `sync_catalog` and the report only read named `verification` keys ([oer.py L92-109](../../app/services/oer.py); [oer_report.py L148-165](../../scripts/oer_report.py)). The meaning of the three values is my reading of their names; the file doesn't define them.
- Header recommendations (not validated):
  - (a) On `--write`, set `catalog["verified_on"] = min(r["verification"]["checked_at"][:10] for r in catalog["resources"])`, and change [library/index.html L8](../../app/templates/library/index.html) to "Every link and licence was checked on or after {{ verified_on }}". That stays true when entries were checked on different days, as remote-confirmed ones will be.
  - (b) Add one sentence to `inclusion_criteria`: "Sites that refuse connections from the project's network were checked from a second network (link_method remote)."
  - (c) Append licence failures, but not transient link failures, to `review_notes.excluded`:
    ```python
    notes = catalog.setdefault("review_notes", {}).setdefault("excluded", [])
    seen = {n["url"] for n in notes}
    for r in failed:
        e = r["entry"]
        if r["link_ok"] and e["url"] not in seen:
            notes.append(
                {
                    "title": e["title"],
                    "url": e["url"],
                    "reason": f"The {e['license']} licence was not found on the page or its licence page.",
                }
            )
    ```

#### Proposed fix: corrected `scripts/add_oer.py`
This passes `ruff check`, `ruff format --check` and `mypy`, and was validated in scratch copies. The file is saved as [tools/add_oer_fixed.py](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/add_oer_fixed.py). Changes from the upload:
- Exits 1 when any entry fails.
- Dedupes within the expansion and normalises URLs when comparing.
- Records `link_method` "remote" only from saved second-network results, and only for local connection failures (section 2).
- The two-resource rule counts entries added by earlier runs and gives back skills it had to strip.
- Inserts new skills into `taxonomy.json` without touching any existing line.
- Skips writing when nothing changed.
- Reports "no connection" instead of "HTTP 0".

```python
"""Add the resources in data/oer_expansion.json to the open-resource library.

Every entry goes through the real link and licence check in scripts/verify_oer.py. Only entries that
pass are added to data/oer_catalog.json, with the result of that check. The skills they teach are
added to data/taxonomy.json. Entries that fail are listed for a person to review and are not added.

Some sites refuse this machine's network (openstax.org resets the connection). Run the check on a
second network with --dump, then pass that file here with --remote: an entry that could not be
reached here but passed both checks there is added with link_method "remote".

    python -m scripts.add_oer                              # report only, changes nothing
    python -m scripts.add_oer --dump remote.json           # on a second network: save the results
    python -m scripts.add_oer --write [--remote remote.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.services.oer import CATALOG_PATH, TAXONOMY_PATH
from scripts import verify_oer

EXPANSION_PATH = PROJECT_ROOT / "data" / "oer_expansion.json"
NOT_IN_CATALOG = ("profession", "kind", "evidence")  # staging fields, not part of the catalog
MIN_PER_SKILL = 2  # the library promises at least two resources for every skill


def url_key(url: str) -> str:
    """Compare addresses loosely: scheme, www., host case, trailing slash and fragment ignored."""
    rest = re.sub(r"^https?://(www\.)?", "", url.strip(), flags=re.I).split("#")[0].rstrip("/")
    host, _, path = rest.partition("/")
    return f"{host.lower()}/{path}"


def passed(r: dict[str, Any] | None) -> bool:
    return bool(r and r["link_ok"] and r["licence_ok"])


def merge(
    results: list[dict[str, Any]],
    expansion: dict[str, Any],
    catalog: dict[str, Any],
    taxonomy: dict[str, Any],
    remote: dict[str, dict[str, Any]] | None = None,
) -> tuple[int, list[str]]:
    """Add passing entries and their skills. Returns (entries added, skills left out)."""
    remote = remote or {}
    now = datetime.now(UTC).isoformat(timespec="seconds")
    keys = {r["key"] for r in catalog["resources"]}
    urls = {url_key(r["url"]) for r in catalog["resources"]}
    chosen: list[tuple[dict[str, Any], str]] = []
    for r in results:
        e, far = r["entry"], remote.get(r["entry"]["key"])
        if passed(r):
            check, method = r, "direct"
        elif (
            far is not None and r["status"] == 0 and passed(far) and far["entry"]["url"] == e["url"]
        ):
            check, method = far, "remote"  # no connection from here, confirmed from elsewhere
        else:
            continue
        if e["key"] in keys or url_key(e["url"]) in urls:
            continue  # already in the library, or listed twice in the expansion
        keys.add(e["key"])
        urls.add(url_key(e["url"]))
        chosen.append((check, method))

    known = {s["key"] for s in taxonomy["skills"]}
    new = {s["key"]: s for s in expansion["new_skills"] if s["key"] not in known}
    # Entries an earlier run added count too, so a skill left out once can be added later.
    listed = {e["key"]: e for e in expansion["resources"]}
    earlier = [r for r in catalog["resources"] if r["key"] in listed]
    count = Counter(k for c, _ in chosen for k in c["entry"]["skills"])
    count.update(k for r in earlier for k in listed[r["key"]]["skills"])
    usable = {k for k in new if count[k] >= MIN_PER_SKILL}
    for r in earlier:  # give back skills an earlier run had to leave out
        r["skills"] += [
            k for k in listed[r["key"]]["skills"] if k in usable and k not in r["skills"]
        ]

    added = 0
    for check, method in chosen:
        entry = {k: v for k, v in check["entry"].items() if k not in NOT_IN_CATALOG}
        entry["skills"] = [k for k in entry["skills"] if k in known or k in usable]
        if not entry["skills"]:
            continue
        entry["verification"] = {
            "http_status": check["status"],
            "final_url": check["final_url"],
            "page_title": check["title"],
            "link_method": method,
            "checked_at": check.get("checked_at", now),
        }
        catalog["resources"].append(entry)
        added += 1
    taxonomy["skills"] += [s for k, s in new.items() if k in usable]
    return added, sorted(set(new) - usable)


def save_catalog(data: dict[str, Any]) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"  # same layout as verify_oer
    CATALOG_PATH.write_text(text, encoding="utf-8", newline="\n")


def save_taxonomy(new_skills: list[dict[str, Any]]) -> None:
    """Insert new skills one per line, grouped by category, keeping the file's hand-made layout."""
    if not new_skills:
        return
    text = TAXONOMY_PATH.read_text(encoding="utf-8")
    end = text.index('\n  ],\n  "roles"')
    groups: dict[str, list[str]] = {}
    for s in new_skills:
        groups.setdefault(s["category"], []).append("    " + json.dumps(s, ensure_ascii=False))
    block = ",\n\n".join(",\n".join(lines) for lines in groups.values())
    text = text[:end] + ",\n\n" + block + text[end:]
    TAXONOMY_PATH.write_text(text, encoding="utf-8", newline="\n")


async def main(write: bool, remote_file: Path | None = None, dump_file: Path | None = None) -> int:
    expansion = json.loads(EXPANSION_PATH.read_text(encoding="utf-8"))
    results = await verify_oer.check(expansion["resources"])
    now = datetime.now(UTC).isoformat(timespec="seconds")
    if dump_file:
        dump = [{**r, "checked_at": now} for r in results]
        text = json.dumps(dump, ensure_ascii=False, indent=1)
        await asyncio.to_thread(dump_file.write_text, text, encoding="utf-8")
    remote = {}
    if remote_file:
        saved = json.loads(await asyncio.to_thread(remote_file.read_text, encoding="utf-8"))
        remote = {r["entry"]["key"]: r for r in saved}
    failed = []
    for r in results:
        if passed(r) or (r["status"] == 0 and passed(remote.get(r["entry"]["key"]))):
            continue
        failed.append(r)
        why = (
            "licence not found on the page or its licence page"
            if r["link_ok"]
            else "no connection"
            if r["status"] == 0
            else f"HTTP {r['status']}"
        )
        print(f"  REVIEW {r['entry']['key']}: {why}  {r['entry']['url']}")
    print(f"{len(results) - len(failed)}/{len(results)} entries passed")
    if write:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
        before, n_skills = json.dumps(catalog), len(taxonomy["skills"])
        added, left_out = merge(results, expansion, catalog, taxonomy, remote)
        if json.dumps(catalog) != before:
            save_catalog(catalog)
            save_taxonomy(taxonomy["skills"][n_skills:])
        print(f"Added {added} resources. The library now has {len(catalog['resources'])}.")
        if left_out:
            print("Skills left out (fewer than two passing resources): " + ", ".join(left_out))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="add the entries that pass")
    parser.add_argument("--remote", type=Path, help="results saved with --dump on another network")
    parser.add_argument("--dump", type=Path, help="save this network's results to a file")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.write, args.remote, args.dump)))
```

Validation, mocked and without network:
- One run with remote evidence for OpenStax gives 286 resources, 68 skills, 400 skill links and `link_method {direct: 250, remote: 36}`. The diff is catalog +5393/-0 and taxonomy +55/-1.
- In the two-run flow:
  - Run 1 has no remote evidence. It adds 147, leaves out the same 4 skills and exits 1.
  - Run 2 with `--remote` prints "Added 36 resources. The library now has 286." and exits 0. The final state is identical to the single run, with 400 links and every skill at 2 or more.
  - Run 3 prints "Added 0 resources", exits 0 and leaves the files untouched.
- `tests/test_oer.py` and `tests/test_seed.py` pass on the two-run result (17 passed) ([tools/mock_merge2.py](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/mock_merge2.py)).

### Gaps
- Whether any of the 183 links and licence claims actually pass the real check is unknown: network checks were out of scope.
- The meaning of the `evidence` values is inferred from their names.
- The repository contains no "browsing page" that would use `profession` or `kind`, so whether one is planned is unknown.

## 2. `link_method`: what happens to the 36 OpenStax entries, how the catalog handles "remote" today, and a safe design

### Takeaway
`merge()` always writes `link_method` as "direct". If openstax.org resets connections from this machine, the 36 OpenStax entries fail and are not added, and four new skills drop out. If they are merged from a network that can reach OpenStax, they are labelled "direct", and every later local `verify_oer` run reports them as FAIL and exits 1. The committed catalog has no "remote" entries at all, even though `verify_oer.py` and the PDF report describe them. The safe design: accept a remote confirmation only from a saved run of the same `check()` on another network; only when the local failure was a connection error (status 0); only for the same URL; and record it as "remote" with the remote check's own timestamp.

### Cited Findings
- `merge()` hard-codes `"link_method": "direct"` ([add_oer.py L58-64](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/07f94e7e-add_oer.py)).
- In `verify_oer.main`, a link failure on an entry whose `verification.link_method == "remote"` is printed as a note ("unreachable from here … verify it from another network") and not counted as a problem. `--write` sets `link_method="direct"` on every entry that passes ([scripts/verify_oer.py L136-158](../../scripts/verify_oer.py)).
- The `link_method` column is `String(20)` ([app/models/oer.py L47](../../app/models/oer.py)), and the test accepts "direct" or "remote" ([tests/test_oer.py L42-47](../../tests/test_oer.py)). The report's metadata defines "direct (checked from the project machine) | remote (second network)" ([scripts/oer_report.py L449-450](../../scripts/oer_report.py)).
- All 103 committed entries are "direct", including the five on openstax.org: `openstax-intro-python, openstax-intro-stats, openstax-org-behavior, openstax-principles-mgmt, openstax-workplace-software` ([data/oer_catalog.json](../../data/oer_catalog.json)). [docs/oer/oer_resources.csv](../../docs/oer/oer_resources.csv) also lists them as direct.
- `git log -S '"link_method": "remote"' -- data/oer_catalog.json` finds no commit. The only commit that touched the file is `85fbe41` "OER Library Commit", which had 0 remote entries (git history).
- The PDF text says: "openstax.org resets connections from the project's network, so its five pages were confirmed by a fetch from a second network (link_method = remote)" ([scripts/oer_report.py L543-545](../../scripts/oer_report.py)). That contradicts the committed data.
- The expansion has 36 OpenStax entries. For 28, `license_url` is on raw.githubusercontent.com; for 8, it is on openstax.org ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)). Because the licence check accepts either location ([verify_oer.py L115-117](../../scripts/verify_oer.py)), locally the 28 would get `licence_ok` True but `link_ok` False, and the 8 would fail both.
- With OpenStax mocked as unreachable, the uploaded script adds 147, leaves out `finance.economics, health.nursing, law.business, social.psychology`, and returns 0 (scratch run). The corrected flow is described in section 1 (Validation).

### Inferences
- Design rules for remote confirmation:
  1. **Evidence, not assertion.** A remote pass counts only if it comes from a results file written by the same `check()` on another network (`--dump`). Never from a flag or a hand-edited field.
  2. **Only for connection failures.** Use it only when the local status is 0, i.e. httpx raised an error such as a reset. Never override a local HTTP 403/404/5xx or a licence failure.
  3. **Same resource.** The remote result must have the same key and the same URL.
  4. **Honest provenance.** Record "remote" with the remote check's own `http_status`, `final_url`, `page_title` and `checked_at`. `verify_oer` then reports these entries as notes rather than failures while they are unreachable locally, and flips them back to "direct" once they pass ([verify_oer.py L139-154](../../scripts/verify_oer.py)).
  5. **Fix the five existing OpenStax entries the same way.** They are "direct" today, so if the reset claim is right, every local `verify_oer` run reports them as FAIL and exits 1.
  6. **Keep the evidence and say so.** Keep the remote results file (for example `docs/oer/remote_check_2026-12-24.json`), and add the remote sentence to `inclusion_criteria` (section 1).
- The corrected `merge()` and `main()` in section 1 implement rules 1-4.
- Once remote entries exist, replace the hard-coded OpenStax sentence in the PDF ([oer_report.py L543-545](../../scripts/oer_report.py)) with one computed from the `link_method` counts (section 6).

### Gaps
- I could not confirm that openstax.org resets connections from the developer's machine. That claim rests on the brief and on the PDF text ([oer_report.py L543-545](../../scripts/oer_report.py)), and no network check was allowed. Nor could I confirm that the 36 OpenStax pages and licence files pass from any network.

## 3. Schema and model impact, and the `/library` page

### Takeaway
Every new value fits the models, the API schema and the service constants:
- Formats and levels are enum members.
- All six licences the expansion uses are labelled and have licence markers.
- `resource_type`, `media` and `language` are free strings with plenty of room; the longest key is exactly at the 100-character limit.

The real impacts are elsewhere:
- **Arabic entries.** Language "ar" breaks one test. The library shows no language badge and does no RTL handling. Arabic entries fill roadmap stages for every learner, whatever their language.
- **Skill dropdown.** It grows to 21 optgroups, six of them with a single option.
- **Deployed sites.** A live site that never re-seeds won't load the new entries at all.

### Cited Findings
**Column limits against the expansion's longest values**

| Field | Limit ([app/models/oer.py](../../app/models/oer.py)) | Longest in expansion |
|---|---|---|
| key | String(100), L28 | 100, two MIT OCW keys, e.g. `ocw-hst-s14-health-information-systems-to-improve-quality-of-care-in-resource-poor-settings-spring-2` |
| title | String(300), L29 | 79 |
| url / license_url | String(1000), L30 and L44 | 233 |
| provider | String(160), L31 | 47 |
| resource_type | String(30), L40 | 8 |
| language | String(10), L41 | 2 |
| cost | String(40), L42 | 4 |
| license | String(40), L43 | 15 |
| skill_key | String(100), L90 | 27 |

**Enums and licences**
- Formats: text 70, mixed 53, video 37, interactive 23. All are `OERFormat` members ([app/models/base.py L105-111](../../app/models/base.py)).
- Levels: beginner 123, intermediate 45, advanced 15. All are in `LEVELS` ([app/services/oer.py L25](../../app/services/oer.py)).
- Licences: CC-BY-NC-SA-4.0 147, CC-BY-4.0 15, MIT 14, CC-BY-NC-4.0 3, public-domain 3, CC-BY-SA-4.0 1. All six are in `LICENSE_LABELS` ([oer.py L32-50](../../app/services/oer.py)) and in `MARKERS` ([verify_oer.py L27-80](../../scripts/verify_oer.py)).
- CC-BY-NC-4.0 has only the deed-URL marker `creativecommons\.org/licenses/by-nc/4\.0` ([verify_oer.py L51](../../scripts/verify_oer.py)). A page that writes "CC BY-NC 4.0" without linking the deed fails the check. Three entries use this licence: `uark-scm, bc-digital-age, happy-git`.
- The MIT marker is the licence text "Permission is hereby granted, free of charge" (L72). The public-domain markers are "dedicated to the public domain" and "in the public domain" (L79).
- `OEROut` types `resource_type`, `language` and `format` as plain `str` and `level` as `SkillLevel` ([app/schemas/resources.py L69-85](../../app/schemas/resources.py)).

**resource_type and media**
- New `resource_type` values: "article" (4) and "slides" (6). The catalog already uses textbook, course, lesson, tutorial and reference.
- When OER fill a roadmap stage, `kind=e.resource_type` ([app/services/resources.py L481](../../app/services/resources.py)). `Resource.kind` is `String(30)` with no enum ([app/models/roadmap.py L100-102](../../app/models/roadmap.py)). The card prints `{{ r.kind }}` as-is and only special-cases workshop and event ([app/templates/resources/_card.html L10, L44](../../app/templates/resources/_card.html)), so the new values render safely.
- `media` "slides" and "code" are not new values: the current catalog already has code 51 and slides 2, besides text 101, exercises 57, video 28 and visualisations 1. The expansion has text 177, exercises 136, video 37, code 23 and slides 6.

**language "ar"**
- 27 entries: 19 from Hsoub Academy and 8 Microsoft "for Beginners" Arabic translations on github.com ([oer_expansion.json](file:///C:/Users/alsaq/.claude/uploads/11a4650c-3952-4b1f-84ba-9e8cc4f65fcf/608ac285-oer_expansion.json)).
- The column is `String(10)` ([app/models/oer.py L41](../../app/models/oer.py)), but the test requires "en" ([tests/test_oer.py L34](../../tests/test_oer.py)).
- The library card shows format, level, licence, provider and `resource_type`, but not language ([library/index.html L57-73](../../app/templates/library/index.html)). `base.html` sets `lang`/`dir` from the interface language only ([app/templates/base.html L4](../../app/templates/base.html)).

**Roadmap stage resources**
- `oer_candidates` does no language check ([app/services/resources.py L469-492](../../app/services/resources.py)). `preferred_language` only shapes the web-search query ([resources.py L520-530](../../app/services/resources.py)).
- 14 Arabic expansion entries teach role-required skills, for example `hsoub-15` (`python.syntax, python.functions, python.data_structures`) and `ms-web-dev-for-beginners-ar` (`web.html_css, web.javascript`). They would be offered on those stages to every learner.
- 37 English expansion entries also join those rankings (scratch analysis).

**Library page**
- Skill optgroups are built from `skill_catalog()` in file order ([app/api/oer.py L38-40](../../app/api/oer.py); [library/index.html L14-21](../../app/templates/library/index.html)).
- After the merge there are 21 groups: Python 8, Web 6, Databases 3, Data 8, Tools 2, DevOps 3, Soft skills 4, Career 3, Business 6, Finance 4, Law 1, Health 4, Education 1, Engineering 5, Environment 1, Hospitality 2, Design 1, Social 2, IT 2, Languages 1, Foundations 1 (scratch analysis).
- The new `soft.leadership` and `data.ai`/`data.r`/`data.gis` skills join their existing groups, because grouping is by category name.
- The format × level table is a fixed 4 × 3 grid ([oer.py L167-176](../../app/services/oer.py); [library/index.html L79-101](../../app/templates/library/index.html)), so it doesn't grow with skills.
- There is no pagination: every matching card is rendered ([library/index.html L54-76](../../app/templates/library/index.html)), so "All skills" shows 286 cards (103 today).

**Loading and caching**
- `skill_catalog()` and `load_catalog()` are `lru_cache`d ([oer.py L67-76](../../app/services/oer.py)), so a running server needs a restart after the JSON changes.
- `ensure_catalog` only loads into an empty table ([oer.py L123-127](../../app/services/oer.py)).
- Docker runs `python -m scripts.seed` (taxonomy plus `sync_catalog`) on every start ([Dockerfile L32-33](../../Dockerfile); [scripts/seed.py L114-120](../../scripts/seed.py)).
- The Vercel entry point only imports `app.main` ([api/index.py L14](../../api/index.py)), whose `lifespan` creates tables but doesn't seed ([app/main.py L49-63](../../app/main.py)).

### Inferences
- Consider a database that already holds the 103 rows and 30 skills, such as a persistent production database behind Vercel. The 183 new rows and 38 skills won't appear until `python -m scripts.seed` runs against it. Meanwhile the dropdown, which reads the JSON, already lists 68 skills, so choosing a new one shows "No open resources match these filters." Docker deploys refresh themselves.
- Proposed template change (untested). Add a language badge and let the browser pick the text direction:
  ```html
  {% if r.language != "en" %}<span class="badge bg-amber-50 text-amber-800" lang="{{ r.language }}">{{ {"ar": "العربية"}.get(r.language, r.language|upper) }}</span>{% endif %}
  <h2 class="mt-2 font-semibold leading-snug" dir="auto" lang="{{ r.language }}">…</h2>
  <p class="mt-2 text-sm text-slate-700" dir="auto">{{ r.description }}</p>
  ```
- Proposed language rule for stage resources (a sketch). Put it after `oer = await oer_service.by_skill(...)` ([resources.py L693](../../app/services/resources.py)), wherever the user's profile is loaded in `find_for_stage`:
  ```python
  wants_ar = (profile.preferred_language or "").strip().lower() in {"ar", "arabic", "العربية"}
  oer = {
      k: [e for e in rows if e.language == "en" or (wants_ar and e.language == "ar")]
      for k, rows in oer.items()
  }
  ```
  Add a library language filter alongside format and level.
- Consider fewer, broader categories, so the dropdown has no single-option groups. For example "Business & finance" (Business, Finance, Law), "Health & social care" (Health, Social), "Engineering & environment" and "Career & languages".

### Gaps
- Not checked: the production database engine (SQLite doesn't enforce VARCHAR length, Postgres does; all values fit either way) and whether it persists.
- Not measured: page weight with 286 cards. Not inspected: how mixed RTL/LTR cards look in a browser.

## 4. Test impact (scratch copy, mocked link checks)

### Takeaway
The baseline is 342 passed, 2 skipped. After merging with the uploaded script and every link mocked as passing, two tests fail:
- One is expected: a test asserts every entry's language is "en".
- The other is a real behaviour regression: a new Personal-finance alias, "saving", makes the grounding check reject a correct AI-written CV bullet.

The assessment, stage-check, seed, gap-analysis and resources tests don't assume every skill has bank items, and they pass. With the proposed fixes, the suite is back to 342 passed, 2 skipped.

### Cited Findings
- Baseline: "342 passed, 2 skipped in 135.60s" ([baseline log](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/baseline_pytest.txt)).
- Merged with the uploaded script, everything passing: "2 failed, 340 passed, 2 skipped in 139.71s" ([merged log](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/merged_pytest.txt)):
  1. `tests/test_oer.py::test_catalog_entries_are_complete_and_use_known_values`:
     ```
     tests\test_oer.py:34: in test_catalog_entries_are_complete_and_use_known_values
         assert e["cost"] == "Free" and e["language"] == "en"
     E   AssertionError: assert ('Free' == 'Free'
     E       Free and 'ar' == 'en'
     ```
  2. `tests/test_career.py::test_ai_draft_is_grounded_in_records`:
     ```
     tests\test_career.py:208: in test_ai_draft_is_grounded_in_records
         assert v.content["experiences"][0]["bullets"] == [
     E   AssertionError: assert ['Built a rep...s at Google.'] == ['Built a Pyt...hours a week']
     E     At index 0 diff: 'Built a report generator in Python.' != 'Built a Python report generator, saving 3 hours a week'
     E     Left contains 2 more items, first extra item: 'Cut report time by 3 hours a week.'
     ```
     The mocked AI bullet "Built a Python report generator, saving 3 hours a week" ([tests/test_career.py L191](../../tests/test_career.py)) now matches `{'python.syntax': 'python', 'finance.personal': 'saving'}` instead of `{'python.syntax': 'python'}`. The user holds no `finance.personal`, so `skills_grounded` rejects the bullet ([app/services/career_profile.py L382-394](../../app/services/career_profile.py)) and the template bullets are used instead (scratch probe).
- Tests that pass, and why:
  - `test_every_taxonomy_skill_has_open_resources` ([tests/test_oer.py L50-53](../../tests/test_oer.py)): the script's rule guarantees at least 2 resources per skill.
  - `test_library_page_lists_and_filters` (L107-115): the page now contains ">286<".
  - `test_seed_is_idempotent` ([tests/test_seed.py L11-17](../../tests/test_seed.py)): counts come from the file.
  - `test_question_bank_is_well_formed` ([tests/test_assessment.py L94-103](../../tests/test_assessment.py)): it only checks the bank's own skills and that there are at least 10.
  - `test_bank_entries_are_well_formed` ([tests/test_stage_check.py L39-52](../../tests/test_stage_check.py)): it only checks that bank skill keys are in the taxonomy.
  - `test_gap_analysis`, `test_resources`, `test_documents` and `test_jobs` all pass ([merged log](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/merged_pytest.txt)).
- With fixes: "342 passed, 2 skipped in 127.18s" ([fixed log](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/fixed_pytest.txt)). The fixed copy had:
  - (a) the test change below;
  - (b) the alias table in section 5;
  - (c) `leadership`, `team lead` and `supervising` added to `GENERIC_ALIASES`;
  - (d) the corrected script, with OpenStax mocked as unreachable plus remote evidence.

  That suite ran before the final lint-only edits to the script (`asyncio.to_thread` and the explicit `is not None`), which don't change behaviour. After those edits, `test_oer.py` and `test_seed.py` were re-run on the two-run result: 17 passed.

### Inferences
- Test change for [tests/test_oer.py L34](../../tests/test_oer.py):
  ```python
          assert e["cost"] == "Free" and e["language"] in ("en", "ar")
  ```
- Tests worth adding, all without network:
  - `tests/test_add_oer.py`, monkeypatching `verify_oer.check` as the scratch drivers do. Assert: any failure exits 1; a key listed twice is added once; a local 404 is never overridden by a remote pass; a skill left out in run 1 is added and re-attached in run 2; existing `taxonomy.json` lines are unchanged (only appended lines in the diff).
  - An alias guard test: run `find_skills_in_text` over a fixture Python-developer CV and assert that no skill outside the tech and soft-skill categories is detected.

### Gaps
- I didn't identify the 2 skipped tests; they were the same in every run.
- LLM paths are mocked in the suite, so the real Claude/Ollama behaviour with the larger taxonomy was not exercised.

## 5. Side effects of 38 new taxonomy skills (alias matching; assessment, stage checks, roadmap, resource search)

### Takeaway
The deterministic alias matcher is the largest risk.
- With the expansion's aliases, 20 ordinary sentences from an IT graduate's CV produced 27 new-skill detections; about 22 are false by my reading. For example "data structures" became Mechanical engineering, "development environment" Sustainability, "CRUD operations" Operations & logistics and "Power BI" Electrical engineering.
- The same matcher defines what a job post asks for, so a junior Python job dropped from 87.9 to 70.7 and gained five irrelevant "missing" skills.
- The grounding check rejects AI text containing "process", "environment" or "saving".
- The bare alias "r" is inert, because aliases shorter than 2 characters are skipped.

Assessment, stage checks, roadmaps and resource search all tolerate skills without bank items, starter-list entries or role requirements, mainly because no role uses the new skills. With the proposed alias table, the same 20 lines give 4 detections, all true, and the job post gives none.

### Cited Findings
**How matching works**
- The matcher lowercases the text, tries the skill's name and each alias, skips aliases shorter than 2 characters, and requires non-alphanumeric boundaries ([app/services/taxonomy_service.py L133-144](../../app/services/taxonomy_service.py)). Aliases are split on commas ([app/models/skill.py L26-28](../../app/models/skill.py)).
- CV extraction adds every hit as a "beginner" skill with the evidence `Mentioned in the document ("<alias>"); level not stated` ([app/services/documents.py L255-264](../../app/services/documents.py)).
- Job matching uses the hits as the skills the job asks for ([app/services/job_matching.py L1-10, L332-341](../../app/services/job_matching.py)).
- The profile-draft and outreach grounding checks reject AI text that names a skill the user doesn't hold, unless the matched alias is in `GENERIC_ALIASES` ([career_profile.py L382-394](../../app/services/career_profile.py); [app/services/outreach.py L341-354](../../app/services/outreach.py)).
- `GENERIC_ALIASES` holds only the old everyday words, such as lists, testing, cloud, communication and teamwork ([career_profile.py L325-379](../../app/services/career_profile.py)). CV extraction and job matching don't consult it.

**Probe results** ([tools/alias_probe.py](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/alias_probe.py); I wrote the sentences for this probe; they are not real CVs)

| CV sentence | New-skill hits with the expansion's aliases |
|---|---|
| Curriculum Vitae (CV) - Python Developer, Muscat | career.job_search ("cv") |
| Strong knowledge of data structures and algorithms; built REST APIs with FastAPI. | eng.mechanical ("structures") |
| Set up the development environment with Docker and the production environment on AWS. | env.sustainability ("environment") |
| Built a Power BI dashboard to track monthly sales for the marketing team. | business.marketing ("marketing"), eng.electrical_energy ("power") |
| Implemented CRUD operations and state management in a React app with a clean UI. | business.management ("management"), business.operations ("operations"), design.ui_ux ("ui") |
| Database management with PostgreSQL; wrote the ETL process for weekly reporting. | business.management ("management"), eng.process ("process") |
| Languages: Arabic (native), English (fluent). | lang.english ("english"), true |
| Worked at a startup building an AI-powered chatbot. | business.entrepreneurship ("startup"), data.ai ("ai"), arguable |
| Handled DOM events and form validation in JavaScript. | hospitality.tourism ("events") |
| Used object-relational mapping (SQLAlchemy) to persist data. | data.gis ("mapping") |
| Graduation project team lead; showed leadership in a team of four. | soft.leadership ("leadership"), true |
| Interests: travel, football, volunteering with a local charity. | hospitality.tourism ("travel"), social.services ("charity") |
| Internship: built an HR leave-request system in Django. | business.hr ("hr") |
| Risk assessment and compliance checks for GDPR on the customer database. | finance.investing ("risk"), law.business ("compliance") |
| Wrote smart contracts in Solidity; designed API contracts with OpenAPI. | law.business ("contracts") |
| Coursework: calculus, linear algebra, discrete mathematics. | math.foundations ("mathematics"), true |
| Implemented task scheduling with Celery and cron jobs. | business.project_management ("scheduling") |
| Followed a code review process and saving of model checkpoints. | finance.personal ("saving"), eng.process ("process") |
| Proficient in R and Python for statistics. | none: the bare "r" alias is skipped |
| Designed screens in Figma and ran usability tests (UX). | design.ui_ux ("ux"), true |

- In total: 27 new-skill hits over 20 lines, with 4 clearly true and 1 arguable.
- The new skills' short aliases are: ai, cad, cv, esg, fea, gis, hr, hse, ict, iot, law, llm, ngo, pmo, pmp, r, seo, ui, ux. Only "r" is skipped.

**Job matching** ([tools/job_probe.py](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/job_probe.py))
- The probe scored a "Junior Python Developer" post: "…work in an agile environment, improve our deployment process and build internal tools for the HR and sales teams. Experience with Power BI is a plus."
- With the current taxonomy it names 4 skills and scores 87.9. With the merged taxonomy it names 9 skills and scores 70.7, with `missing=['business.marketing', 'business.hr', 'eng.electrical_energy', 'eng.process', 'env.sustainability']`.
- The cause is the fit formula `(credit + 0.5*PRIOR)/(len(job_skills) + PRIOR)` with `PRIOR = 2`, weighted 50 % of the score ([job_matching.py L49, L157-188](../../app/services/job_matching.py)).

**Grounding**
- The AI sentence "Motivated graduate with strong leadership, comfortable in a fast-paced environment, who improves every process they touch." is grounded with the current taxonomy. With the merged one it is not: it detects `soft.leadership, eng.process, env.sustainability`. After the fixes it is grounded again (scratch probe).

**Prompt size**
- The chatbot system prompt lists every skill ([app/agents/chatbot.py L163-173](../../app/agents/chatbot.py)), and the `record_skills` tool's enum lists every key ([chatbot.py L59-105, L432](../../app/agents/chatbot.py)). The CV-extraction prompt lists every skill with its aliases ([documents.py L224-233](../../app/services/documents.py)).
- Growth from 30 to 68 skills:
  - Chatbot skill lines: 1,087 to 2,617 characters (about 271 to 654 tokens).
  - CV taxonomy text: 2,590 to 6,187 characters (about 647 to 1,546 tokens).
  - Tool enum: 512 to 1,242 characters.
- Token figures are rough, at 4 characters per token. Ollama's context window is set to 8,192 ([app/core/config.py L53](../../app/core/config.py)).

**Assessment, stage checks, roadmap, resource search**
- Assessment: `choose_skills` takes the matched role's requirements, otherwise the user's skills plus `DEFAULT_SKILLS` (python.syntax, python.data_structures, db.sql, tools.git, web.http_apis). Without an LLM, `build_quiz` keeps only skills that have bank questions, and falls back to `DEFAULT_SKILLS` ([app/services/assessment.py L47-48, L140-150, L210-221, L245-249](../../app/services/assessment.py)). Nothing crashes.
- Stage checks: skills with no bank item are listed as "untested". If no question can be built, `start` raises "There's no automatic check for this stage's skills yet…" with status 409 ([app/services/stage_check.py L101-187, L420-425](../../app/services/stage_check.py)).
- Roadmaps are generated from a role ([app/services/roadmap.py L366](../../app/services/roadmap.py)). All role requirements use the original 30 skills, and no role references a new skill ([data/taxonomy.json roles](../../data/taxonomy.json)). `step_hours` works for any key ([roadmap.py L68-70](../../app/services/roadmap.py)).
- Resource search: the starter list uses `.get(skill_key, [])` ([resources.py L454-466](../../app/services/resources.py)). OER come from `by_skill` for the stage's skills ([resources.py L693](../../app/services/resources.py)).
- After the fixes: 4 new-skill hits over the same 20 lines (english, leadership, mathematics, figma), no new skills in the job post (score back to 87.9), and the AI sentence is grounded (scratch probes).

### Inferences
- Proposed alias changes for `new_skills` in `oer_expansion.json`, validated in the fixed copy. Skills not listed keep their aliases.

| Skill | Expansion aliases | Proposed aliases | False positive removed |
|---|---|---|---|
| career.job_search | cv, resume, interview, job application | cv writing, resume writing, job interview, interview skills, job application, job search | "CV" heads every CV |
| business.management | management, business administration, business analysis | business management, business administration, business analysis | project, database and state management |
| business.marketing | marketing, sales, seo, digital marketing, branding | digital marketing, marketing strategy, seo, sales skills, branding | "sales data", "marketing team" |
| business.entrepreneurship | entrepreneurship, startup, business plan | entrepreneurship, business plan, lean startup, small business | "worked at a startup" |
| business.project_management | project management, pmp, pmo, scheduling | project management, pmp, project planning | task scheduling (Celery/cron) |
| business.hr | hr, human resources, recruitment, talent | human resources, hr management, recruitment, talent acquisition | "built an HR system", "24 hr" |
| business.operations | logistics, supply chain, procurement, warehousing, operations | logistics, supply chain, procurement, warehousing, operations management | "CRUD operations" |
| finance.investing | corporate finance, investment, financial analysis, risk | corporate finance, investment, financial analysis, financial risk | "risk assessment" |
| finance.personal | budgeting, saving, personal finance | budgeting, personal finance, money management | "saving 3 hours" (breaks test_career) |
| law.business | law, contracts, compliance, intellectual property, ethics | business law, contract law, regulatory compliance, intellectual property, business ethics | smart/API contracts, GDPR compliance |
| eng.mechanical | mechanical engineering, structures, dynamics, fea | mechanical engineering, structural engineering, structural analysis, fea | "data structures" |
| eng.electrical_energy | electrical engineering, power, electronics, renewable energy, iot | electrical engineering, power systems, electronics, renewable energy, iot | "Power BI" |
| eng.process | chemical engineering, thermodynamics, process, chemistry | chemical engineering, process engineering, thermodynamics | ETL and review "process"; "chemistry" also removed (optional) |
| env.sustainability | sustainability, climate, environment, esg | sustainability, climate change, environmental science, esg | development or production "environment" |
| hospitality.tourism | tourism, hospitality, hotel, travel, events | tourism, hospitality, hotel management, event management | "DOM events", travel as an interest |
| design.ui_ux | ui, ux, user experience, interface design, figma | ui design, ux design, ui/ux, user experience, interface design, figma | "clean UI" in any frontend CV |
| social.services | charity, ngo, social work, volunteering | social work, ngo, nonprofit, community development | volunteering as an interest |
| data.ai | ai, generative ai, deep learning, llm, ai agents | artificial intelligence, generative ai, deep learning, llm, llms, ai agents | "AI-powered" in most job posts |
| data.r | r, rstudio, tidyverse | r programming, rstudio, tidyverse, ggplot2, dplyr | bare "r" never matches |
| data.gis | gis, geospatial, arcgis, qgis, mapping | gis, geospatial, arcgis, qgis, web mapping | "object-relational mapping" |

- Keep "english", "leadership", "mathematics" and "teaching": they were true positives. A job post that asks for "fluent English" will list English as required, and that is a real requirement.
- Grounding: add the new soft-skill words to `GENERIC_ALIASES`, matching how communication and teamwork are already treated ([career_profile.py L374](../../app/services/career_profile.py)):
  ```python
  ("critical thinking",)
  ("leadership",)
  ("team lead",)
  ("supervising",)
  ```
- Relevance to the planned onboarding step ("choose the skills you want to learn"). The 38 new skills have no role, no assessment questions, no stage tests and no starter-list entries. Take a user whose recorded skills are only new ones and who matches no role. Without an LLM, the level check falls back to `DEFAULT_SKILLS`, so a nursing student would be quizzed on Python, SQL, Git and HTTP ([assessment.py L245-249](../../app/services/assessment.py)), and they can't get a roadmap. This follows from the code; it was not run.
- **Uncommitted parallel work changes this.** The analysis above is at commit `0904f10`. The working tree now has uncommitted changes from parallel work:
  - The new setup wizard offers every taxonomy skill as a checkbox, grouped by category in first-seen order, and accepts any key that exists in the `skills` table ([app/services/setup.py L85-94](../../app/services/setup.py); [app/templates/welcome/skills.html L14-20](../../app/templates/welcome/skills.html)).
  - `taxonomy_service.py` gains `CustomRole`, described as "A roadmap target made of the skills a person chose in setup (no taxonomy role)", with each chosen skill set to intermediate and all core (`git diff app/services/taxonomy_service.py`).

  After the merge and a re-seed, then, all 68 skills in 21 groups appear in setup, and a chosen new skill, such as Nursing care, becomes a roadmap target. Its stages would have OER resources, because the rule guarantees at least 2 per skill. But stage checks have no bank items for these skills. They become "untested", and if every stage skill is new and no LLM is configured, `start` returns 409 ([stage_check.py L420-425](../../app/services/stage_check.py)). The level check still falls back to `DEFAULT_SKILLS`. I did not run these uncommitted changes.
- About 1,500 extra prompt characters on every chat request, and about 3,600 on every CV extraction, add latency and context pressure for the local llama3.1 model.

### Gaps
- Line numbers and behaviour were checked at commit `0904f10`. Several cited files are being changed by uncommitted parallel work (including `app/services/taxonomy_service.py`, `app/services/roadmap.py`, `app/services/gap_analysis.py`, `app/main.py` and `app/core/config.py`), so their line numbers may shift. `find_skills_in_text` itself is unchanged in that diff.
- The sentences are synthetic; the false-positive rate on real user CVs and job posts is unknown.
- The LLM extraction path (Claude or Ollama), which may make the same mistakes or fix them, was not exercised.

## 6. Does `scripts/oer_report.py` still work and stay readable with 286 resources and 68 skills?

### Takeaway
It crashes. The PDF uses the core Helvetica font, which can't encode Arabic, and it fails on the first Arabic provider name. By then it has already overwritten the SQLite and CSV exports. With a Unicode font set-up (a Latin main font, the repo's Arabic font as fallback, and uharfbuzz shaping) it builds 28 pages instead of 16. The skill heatmap grows to 89 rows over about two pages, and categories appear in taxonomy-file order. Several hard-coded sentences become wrong.

### Cited Findings
- The crash, from running `python -m scripts.oer_report` on the merged copy (exit code 1) ([report log](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/report_merged_err.txt)):
  ```
  File "...\scripts\oer_report.py", line 696, in build_pdf
  File "...\scripts\oer_report.py", line 393, in hbars
  fpdf.errors.FPDFUnicodeEncodingException: Character "أ" at index 15 in text is outside the range of characters supported by the font used: "helvetica". Please consider using a Unicode font.
  ```
  Line 696 is the "Providers (top 12)" chart ([scripts/oer_report.py L694-698](../../scripts/oer_report.py)). "Hsoub Academy (" is exactly 15 characters, so the failing text is the provider "Hsoub Academy (أكاديمية حسوب)", with 19 resources.
- Every `set_font` call uses "Helvetica" (for example L208, L218, L231, L244, L249 and L255; the SQL appendix uses "Courier", L764). Arabic titles are also printed in section 8 ([oer_report.py L728-751](../../scripts/oer_report.py)).
- `main()` writes the SQLite file, then the CSV, then the PDF ([oer_report.py L783-789](../../scripts/oer_report.py)). In the scratch copy the crash left `docs/oer/oer_database.sqlite` and `oer_resources.csv` rewritten with 286 entries, while the PDF still described 103 (scratch `git status`).
- The repo's Arabic fonts, `app/static/fonts/ibm-plex-sans-arabic-400.woff2` and `-700.woff2`, are subsets of 115 glyphs. They cover the Arabic block but not Latin letters or digits (fontTools `cmap` check).
- `uharfbuzz` is already pinned "for text shaping in PDFs (Arabic and other joined scripts)" ([requirements.txt L28-29](../../requirements.txt)). `brotli`, which fontTools needs to read WOFF2, is installed on this machine but not pinned.
- Page counts: the committed PDF has 16 pages. Rebuilt with a Latin TTF (Verdana, as a stand-in), the Arabic Plex font as fallback and `set_text_shaping(True)`, the baseline gives 16 pages and the merged data 28, with no missing-glyph warnings ([tools/report_fix_probe2.py](file:///C:/Users/alsaq/AppData/Local/Temp/claude/s/395784387698/scratchpad/research/codecheck/tools/report_fix_probe2.py)).
- An earlier build using the Arabic-only Plex font as the main font "worked" (25 pages), but only because the Latin glyphs were missing. That count is not valid.
- Section 5.2 heatmap: one row per skill plus a heading row per category, at a row height of 5.2 mm ([oer_report.py L643-658](../../scripts/oer_report.py)). That is 68 + 21 = 89 rows, about 463 mm, against about 265 mm of usable height on A4 with 16 mm margins, so roughly two pages. Column headers repeat on each page (L344-347).
- Category order follows the taxonomy file ([oer_report.py L461-463](../../scripts/oer_report.py)): Python, Web, Databases, Data, Tools, DevOps, Soft skills, Career, Business, Finance, Law, Health, Education, Engineering, Environment, Hospitality, Design, Social, IT, Languages, Foundations.
- Section 8 lists each resource under every skill it teaches ([L734-751](../../scripts/oer_report.py)): 400 rows after the merge, up from 144. Most of the growth is here.
- The licence chart still has 17 bars, because all six expansion licences are already used. "Resource types" gains article and slides (L703-705).
- Hard-coded text that becomes wrong:
  - L517-520: "…a three-stage roadmap over 30 skills in 7 categories (Python, Web, Databases, Data, Tools, DevOps and Soft skills)".
  - L543-545: the OpenStax "five pages … (link_method = remote)" sentence, already false today (section 2).
  - L576: "One row per resource-skill pair (144 rows)." It becomes 400.
  - L438: the `resource_type` list "course | textbook | tutorial | lesson | reference." It lacks article and slides.
  - L689-690: "{n} is in the public domain". It becomes "4 is in the public domain".
  - L723-724: "Language: all resources are in English…". 27 are Arabic.
  - L546: "Result: {n} of {n} entries passed both checks." This was always true by construction.

### Inferences
- Font fix (the approach was validated with a stand-in Latin font). Add an OFL Latin font to the repo, for example IBM Plex Sans TTF to pair with the existing Plex Arabic, then:
  ```python
  FONT_DIR = PROJECT_ROOT / "app" / "static" / "fonts"
  BODY = "Body"  # Latin text; Arabic falls back to IBM Plex Sans Arabic


  class Report(FPDF):
      def __init__(self, verified_on: str) -> None:
          super().__init__(format="A4")
          self.add_font(BODY, "", str(FONT_DIR / "IBMPlexSans-Regular.ttf"))  # to add (OFL)
          self.add_font(BODY, "B", str(FONT_DIR / "IBMPlexSans-Bold.ttf"))
          self.add_font("Arabic", "", str(FONT_DIR / "ibm-plex-sans-arabic-400.woff2"))
          self.add_font("Arabic", "B", str(FONT_DIR / "ibm-plex-sans-arabic-700.woff2"))
          self.set_fallback_fonts(["Arabic"])
          self.set_text_shaping(True)  # uharfbuzz: joins Arabic letters and orders them right to left
          ...
  ```
  Replace every `set_font("Helvetica", …)` with `set_font(BODY, …)`, and pin `brotli` or convert the Arabic font to TTF.
- Write the PDF first in `main()`, so a crash leaves all three exports as they were (`pdf.output` only runs at the end of `build_pdf`):
  ```python
  build_pdf(data, OUT_DIR / "OER_Database_Report.pdf")
  write_sqlite(data, OUT_DIR / "oer_database.sqlite")
  write_csv(data, OUT_DIR / "oer_resources.csv")
  ```
- Compute the stale sentences from the data:
  - `f"over {len(skills)} skills in {len(categories)} categories"`
  - `f"({len(links)} rows)"`
  - the `resource_type` list from `sorted({r["resource_type"] for r in resources})`
  - the OpenStax sentence only when `sum(r["verification"]["link_method"] == "remote" …)` is non-zero, using that count
  - a plural-aware public-domain sentence
  - the language sentence from `Counter(r["language"] for r in resources)`
- For readability, order categories from a fixed list instead of file order and merge the single-skill categories (section 3). Also consider a per-category summary in section 8, leaving the full per-skill list to the CSV.

### Gaps
- The rebuilt PDFs were not inspected visually, because no PDF renderer was available. Only page counts and missing-glyph warnings were checked.
- Verdana was only a stand-in for the experiment and can't be shipped. The chosen OFL Latin font will slightly change the page count.
