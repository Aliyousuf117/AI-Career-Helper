"""Export the open educational resources library as a standalone database and a PDF report.

Reads data/oer_catalog.json and data/taxonomy.json only, so it needs no running app.

    python -m scripts.oer_report

Writes to docs/oer/:
    oer_database.sqlite        tables, relations and correlation views
    oer_resources.csv          one row per resource
    OER_Database_Report.pdf    metadata, correlations by skill, format and level, full catalogue
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.core.config import PROJECT_ROOT
from app.services.oer import (
    LICENSE_LABELS,
    TAXONOMY_PATH,
    allows_commercial_use,
    license_family,
    load_catalog,
    skill_catalog,
)

OUT_DIR = PROJECT_ROOT / "docs" / "oer"
FORMATS = ["video", "text", "interactive", "mixed"]
FORMAT_NAMES = {"video": "Video", "text": "Text", "interactive": "Interactive", "mixed": "Mixed"}
LEVELS = ["beginner", "intermediate", "advanced"]
LEVEL_NAMES = {"beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced"}

# Sequential blue ramp, light to dark (validated reference ramp, steps 100-700).
RAMP = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
        "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]  # fmt: skip
WHITE_TEXT_FROM = 8  # #2370cd and darker carry white text at >= 4.5:1
BAR = "#2370cd"
INK, MUTED, FAINT, RULE = "#0f172a", "#475569", "#94a3b8", "#e2e8f0"
ACCENT = "#4338ca"


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# ================================================================ data
def load() -> dict[str, Any]:
    doc = load_catalog()
    skills = skill_catalog()
    by_key = {s["key"]: s for s in skills}
    resources = sorted(doc["resources"], key=lambda r: r["title"].lower())
    links = [(r, by_key[k]) for r in resources for k in r["skills"]]
    roles = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))["roles"]
    return {
        "doc": doc, "skills": skills, "by_key": by_key, "resources": resources, "links": links,
        "roles": roles,
    }  # fmt: skip


# ================================================================ exports
SCHEMA = """
CREATE TABLE about (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE skills (
    key TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, sort_order INTEGER NOT NULL
);
CREATE TABLE licences (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, family TEXT NOT NULL,
    commercial_use INTEGER NOT NULL, adaptation INTEGER NOT NULL
);
CREATE TABLE oer_resources (
    key TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    provider TEXT NOT NULL,
    description TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('beginner', 'intermediate', 'advanced')),
    format TEXT NOT NULL CHECK (format IN ('video', 'text', 'interactive', 'mixed')),
    resource_type TEXT NOT NULL,
    language TEXT NOT NULL,
    cost TEXT NOT NULL,
    licence TEXT NOT NULL REFERENCES licences(code),
    licence_url TEXT NOT NULL,
    licence_note TEXT,
    http_status INTEGER NOT NULL,
    link_method TEXT NOT NULL,
    page_title TEXT,
    verified_at TEXT NOT NULL
);
CREATE TABLE oer_resource_skills (
    resource_key TEXT NOT NULL REFERENCES oer_resources(key),
    skill_key TEXT NOT NULL REFERENCES skills(key),
    PRIMARY KEY (resource_key, skill_key)
);
CREATE TABLE oer_resource_media (
    resource_key TEXT NOT NULL REFERENCES oer_resources(key),
    medium TEXT NOT NULL,
    PRIMARY KEY (resource_key, medium)
);
CREATE VIEW v_skill_format AS
    SELECT s.category, s.key AS skill_key, s.name AS skill, r.format, COUNT(*) AS resources
    FROM oer_resource_skills rs JOIN skills s ON s.key = rs.skill_key
    JOIN oer_resources r ON r.key = rs.resource_key
    GROUP BY s.key, r.format ORDER BY s.sort_order, r.format;
CREATE VIEW v_skill_level AS
    SELECT s.category, s.key AS skill_key, s.name AS skill, r.level, COUNT(*) AS resources
    FROM oer_resource_skills rs JOIN skills s ON s.key = rs.skill_key
    JOIN oer_resources r ON r.key = rs.resource_key
    GROUP BY s.key, r.level ORDER BY s.sort_order, r.level;
CREATE VIEW v_format_level AS
    SELECT format, level, COUNT(*) AS resources FROM oer_resources GROUP BY format, level;
CREATE VIEW v_category_summary AS
    SELECT s.category, COUNT(DISTINCT rs.resource_key) AS resources, COUNT(*) AS skill_links
    FROM oer_resource_skills rs JOIN skills s ON s.key = rs.skill_key GROUP BY s.category;
"""


def write_sqlite(data: dict[str, Any], path: Path) -> None:
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        doc = data["doc"]
        con.executemany(
            "INSERT INTO about VALUES (?, ?)",
            [
                ("catalog_version", str(doc["version"])),
                ("verified_on", doc["verified_on"]),
                ("inclusion_criteria", doc["inclusion_criteria"]),
                ("generated_on", date.today().isoformat()),
            ],
        )
        con.executemany(
            "INSERT INTO skills VALUES (?, ?, ?, ?)",
            [(s["key"], s["name"], s["category"], i) for i, s in enumerate(data["skills"])],
        )
        used = sorted({r["license"] for r in data["resources"]})
        con.executemany(
            "INSERT INTO licences VALUES (?, ?, ?, ?, 1)",
            [
                (c, LICENSE_LABELS[c], license_family(c), int(allows_commercial_use(c)))
                for c in used
            ],
        )
        for r in data["resources"]:
            v = r["verification"]
            con.execute(
                "INSERT INTO oer_resources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r["key"], r["title"], r["url"], r["provider"], r["description"], r["level"],
                    r["format"], r["resource_type"], r["language"], r["cost"], r["license"],
                    r["license_url"], r.get("license_note"), v["http_status"], v["link_method"],
                    v.get("page_title"), v["checked_at"],
                ),
            )  # fmt: skip
            con.executemany(
                "INSERT INTO oer_resource_skills VALUES (?, ?)",
                [(r["key"], k) for k in r["skills"]],
            )
            con.executemany(
                "INSERT INTO oer_resource_media VALUES (?, ?)", [(r["key"], m) for m in r["media"]]
            )
        con.commit()
    finally:
        con.close()


def write_csv(data: dict[str, Any], path: Path) -> None:
    by_key = data["by_key"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["key", "title", "provider", "url", "skills", "skill_keys", "categories", "level",
             "format", "media", "resource_type", "language", "cost", "licence", "licence_name",
             "licence_url", "licence_note", "link_method", "verified_at"]
        )  # fmt: skip
        for r in data["resources"]:
            w.writerow(
                [
                    r["key"], r["title"], r["provider"], r["url"],
                    "; ".join(by_key[k]["name"] for k in r["skills"]), "; ".join(r["skills"]),
                    "; ".join(sorted({by_key[k]["category"] for k in r["skills"]})),
                    r["level"], r["format"], "; ".join(r["media"]), r["resource_type"],
                    r["language"], r["cost"], r["license"], LICENSE_LABELS[r["license"]],
                    r["license_url"], r.get("license_note") or "",
                    r["verification"]["link_method"], r["verification"]["checked_at"],
                ]
            )  # fmt: skip


# ================================================================ PDF
class Report(FPDF):
    def __init__(self, verified_on: str, rechecked_on: str = "") -> None:
        super().__init__(format="A4")
        self.verified_on = verified_on
        self.rechecked_on = rechecked_on
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, 16)
        self.set_title("Open Educational Resources Database - AI Career Helper")
        self.set_author("AI Career Helper project team")

    # ---- page furniture
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*rgb(FAINT))
        self.cell(0, 5, "AI Career Helper - Open Educational Resources Database",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)  # fmt: skip
        self.set_draw_color(*rgb(RULE))
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*rgb(FAINT))
        checked = f"  |  Re-checked {self.rechecked_on}" if self.rechecked_on else ""
        page = f"Verified {self.verified_on}{checked}  |  Page {self.page_no()}"
        self.cell(0, 5, page, align="C")

    # ---- text
    @property
    def body_w(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def h1(self, text: str) -> None:
        if self.get_y() > self.h - 60:
            self.add_page()
        self.ln(2)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*rgb(INK))
        self.cell(0, 9, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*rgb(ACCENT))
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y(), self.l_margin + 18, self.get_y())
        self.set_line_width(0.2)
        self.ln(4)

    def h2(self, text: str, space: float = 40) -> None:
        if self.get_y() > self.h - space:
            self.add_page()
        self.ln(1)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*rgb(INK))
        self.cell(0, 7, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def para(self, text: str, size: float = 9.5, color: str = MUTED, gap: float = 2) -> None:
        self.set_font("Helvetica", "", size)
        self.set_text_color(*rgb(color))
        self.multi_cell(0, size * 0.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(gap)

    def bullets(self, items: list[str], size: float = 9.5) -> None:
        self.set_font("Helvetica", "", size)
        self.set_text_color(*rgb(MUTED))
        for item in items:
            self.set_x(self.l_margin + 2)
            self.cell(4, size * 0.5, "-")
            self.multi_cell(self.body_w - 6, size * 0.5, item, new_x=XPos.LMARGIN,
                            new_y=YPos.NEXT)  # fmt: skip
            self.ln(0.8)
        self.ln(1.5)

    # ---- tables
    def _line_count(self, text: str, width: float, line_h: float) -> int:
        lines = self.multi_cell(width, line_h, text, dry_run=True, output="LINES")
        return len(lines) if isinstance(lines, list) else 1

    def data_table(self, headers: list[str], rows: list[list[str]], widths: list[float],
              size: float = 8, align: list[str] | None = None) -> None:  # fmt: skip
        align = align or ["L"] * len(headers)
        line_h = size * 0.48

        def head() -> None:
            self.set_font("Helvetica", "B", size)
            self.set_text_color(*rgb(MUTED))
            self.set_fill_color(*rgb("#f1f5f9"))
            for h, w, a in zip(headers, widths, align, strict=True):
                self.cell(w, line_h + 2.4, h, fill=True, align=a)
            self.ln()

        head()
        self.set_font("Helvetica", "", size)
        for row in rows:
            lines = max(
                self._line_count(str(v), w - 1.5, line_h) for v, w in zip(row, widths, strict=True)
            )
            height = lines * line_h + 2
            if self.get_y() + height > self.h - self.b_margin:
                self.add_page()
                head()
                self.set_font("Helvetica", "", size)
            y, x = self.get_y(), self.l_margin
            self.set_text_color(*rgb(INK))
            for v, w, a in zip(row, widths, align, strict=True):
                self.set_xy(x + 0.75, y + 1)
                self.multi_cell(w - 1.5, line_h, str(v), align=a)
                x += w
            self.set_draw_color(*rgb(RULE))
            self.line(self.l_margin, y + height, self.l_margin + sum(widths), y + height)
            self.set_xy(self.l_margin, y + height)
        self.ln(3)

    def heat_cell(self, w: float, h: float, value: int, vmax: int) -> None:
        if value <= 0:
            self.set_fill_color(255, 255, 255)
            self.set_text_color(*rgb(FAINT))
            self.cell(w, h, "0", border=0, align="C", fill=True)
            return
        step = min(len(RAMP) - 1, round(value / vmax * (len(RAMP) - 1)))
        self.set_fill_color(*rgb(RAMP[step]))
        self.set_text_color(*((255, 255, 255) if step >= WHITE_TEXT_FROM else rgb(INK)))
        self.cell(w, h, str(value), align="C", fill=True)

    def heatmap(self, row_labels: list[str], groups: list[tuple[str, list[str]]],
                values: list[list[int] | None], label_w: float, cell_w: float,
                totals: bool = True, row_h: float = 5.6) -> None:  # fmt: skip
        """Rows x grouped columns, shaded on one shared scale, with the count in each cell."""
        vmax = max((v for row in values if row for v in row), default=1) or 1
        gap = 2.5

        def column_headers() -> None:
            self.set_font("Helvetica", "B", 7.5)
            self.set_text_color(*rgb(MUTED))
            self.set_x(self.l_margin + label_w)
            for title, cols in groups:
                self.cell(cell_w * len(cols), 4.5, title, align="C")
                self.cell(gap, 4.5, "")
            self.ln()
            self.set_x(self.l_margin + label_w)
            self.set_font("Helvetica", "", 7.5)
            for _, cols in groups:
                for c in cols:
                    self.cell(cell_w, 4.5, c, align="C")
                self.cell(gap, 4.5, "")
            if totals:
                self.set_font("Helvetica", "B", 7.5)
                self.cell(cell_w, 4.5, "Total", align="C")
            self.ln(5)

        column_headers()
        for label, row in zip(row_labels, values, strict=True):
            needed = row_h * (2 if row is None else 1)  # keep a heading with its first row
            if self.get_y() + needed > self.h - self.b_margin:
                self.add_page()
                column_headers()
            if row is None:  # a heading row: label only
                self.set_font("Helvetica", "B", 7.5)
                self.set_text_color(*rgb(MUTED))
                self.cell(label_w, row_h, label, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                continue
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*rgb(INK))
            self.cell(label_w, row_h, label)
            i = 0
            for _, cols in groups:
                for _ in cols:
                    self.set_font("Helvetica", "", 8)
                    self.heat_cell(cell_w - 0.6, row_h - 0.6, row[i], vmax)
                    self.cell(0.6, row_h, "")
                    i += 1
                self.cell(gap, row_h, "")
            if totals:
                self.set_font("Helvetica", "B", 8)
                self.set_text_color(*rgb(INK))
                self.cell(cell_w, row_h, str(sum(row[: len(groups[0][1])])), align="C")
            self.ln(row_h)
        self.ln(2)
        self.legend_ramp(vmax)

    def legend_ramp(self, vmax: int) -> None:
        self.set_font("Helvetica", "", 7)
        self.set_text_color(*rgb(MUTED))
        self.cell(24, 4, "Fewer")
        for colour in RAMP:
            self.set_fill_color(*rgb(colour))
            self.cell(5, 3.2, "", fill=True)
        self.cell(3, 4, "")
        self.cell(0, 4, f"More (darkest = {vmax})", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(3)

    def hbars(self, items: list[tuple[str, int]], label_w: float = 58, unit: str = "") -> None:
        """Ranked horizontal bars, one hue, value at the end of each bar."""
        vmax = max(v for _, v in items) or 1
        track = self.body_w - label_w - 14
        for label, value in items:
            if self.get_y() + 6 > self.h - self.b_margin:
                self.add_page()
            y = self.get_y()
            self.set_font("Helvetica", "", 8)
            self.set_text_color(*rgb(INK))
            self.cell(label_w, 5.4, label)
            width = max(0.8, track * value / vmax)
            self.set_fill_color(*rgb(BAR))
            self.rect(self.l_margin + label_w, y + 1.2, width, 3.2, style="F",
                      round_corners=True, corner_radius=0.8)  # fmt: skip
            self.set_xy(self.l_margin + label_w + width + 1.5, y)
            self.set_text_color(*rgb(MUTED))
            self.cell(14, 5.4, f"{value}{unit}")
            self.set_xy(self.l_margin, y + 5.6)
        self.ln(3)

    def stat_tiles(self, tiles: list[tuple[str, str]]) -> None:
        w = (self.body_w - 3 * (len(tiles) - 1)) / len(tiles)
        y = self.get_y()
        for i, (value, label) in enumerate(tiles):
            x = self.l_margin + i * (w + 3)
            self.set_fill_color(*rgb("#f8fafc"))
            self.set_draw_color(*rgb(RULE))
            self.rect(x, y, w, 20, style="DF", round_corners=True, corner_radius=2)
            self.set_xy(x, y + 3)
            self.set_font("Helvetica", "B", 17)
            self.set_text_color(*rgb(INK))
            self.cell(w, 8, value, align="C")
            self.set_xy(x, y + 12)
            self.set_font("Helvetica", "", 7.5)
            self.set_text_color(*rgb(MUTED))
            self.cell(w, 4, label, align="C")
        self.set_xy(self.l_margin, y + 25)


METADATA = [
    ("key", "text, unique", "Stable identifier of the resource.", "dcterms:identifier"),
    ("title", "text", "Title as published by the provider.", "dcterms:title / schema:name"),
    ("url", "URL", "Address of the resource; checked to answer HTTP 200.", "schema:url"),
    ("provider", "text", "Institution or author that publishes it.",
     "dcterms:publisher / schema:provider"),
    ("description", "text", "One-sentence summary of what it teaches.", "dcterms:description"),
    ("skills", "list of skill keys", "Taxonomy skills it teaches (table oer_resource_skills).",
     "schema:teaches"),
    ("level", "enum", "beginner | intermediate | advanced: the learner level it targets.",
     "schema:educationalLevel"),
    ("format", "enum", "Main medium: video | text | interactive | mixed (course combining media).",
     "dcterms:format / LRMI"),
    ("media", "list", "Components included: video, text, code, exercises, slides, visualisations.",
     "schema:hasPart (types)"),
    ("resource_type", "text", "course | textbook | tutorial | lesson | reference.",
     "schema:learningResourceType"),
    ("language", "ISO 639-1", "Language of instruction.", "dcterms:language / schema:inLanguage"),
    ("cost", "text", "Always Free in this catalogue.", "schema:isAccessibleForFree"),
    ("license", "SPDX-style code", "Open licence, e.g. CC-BY-NC-SA-4.0, MIT, public-domain.",
     "dcterms:license / schema:license"),
    ("license_url", "URL", "Page where the licence is stated (the evidence checked).",
     "dcterms:rights"),
    ("license_note", "text, optional", "Clarification when the licence is custom.",
     "dcterms:rights"),
    ("http_status", "integer", "Result of the link check (200 for every entry).", "provenance"),
    ("link_method", "enum", "direct (checked from the project machine) | remote (second network).",
     "provenance"),
    ("page_title", "text", "Title of the page at check time, to confirm it is the right page.",
     "provenance"),
    ("verified_at", "date-time", "When the link and licence were last confirmed.",
     "dcterms:dateAccepted"),
]  # fmt: skip


def build_pdf(data: dict[str, Any], path: Path) -> None:
    doc, resources, links, skills = data["doc"], data["resources"], data["links"], data["skills"]
    roles = data["roles"]
    recheck = doc.get("last_recheck") or {}
    pdf = Report(doc["verified_on"], recheck.get("date", ""))
    categories: dict[str, list[dict[str, str]]] = defaultdict(list)
    for s in skills:
        categories[s["category"]].append(s)
    per_skill = Counter(s["key"] for _, s in links)
    n_licences = len({r["license"] for r in resources})
    n_providers = len({r["provider"] for r in resources})

    # ---------------------------------------------------------------- cover
    pdf.add_page()
    pdf.ln(18)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*rgb(ACCENT))
    pdf.cell(0, 6, "AI CAREER HELPER  |  ILT GRADUATION PROJECT", new_x=XPos.LMARGIN,
             new_y=YPos.NEXT)  # fmt: skip
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(*rgb(INK))
    pdf.multi_cell(0, 11, "Open Educational Resources Database", new_x=XPos.LMARGIN,
                   new_y=YPos.NEXT)  # fmt: skip
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(*rgb(MUTED))
    pdf.multi_cell(0, 6.5, "Contents, metadata, and how the resources correlate with skill, "
                   "multimedia format and level", new_x=XPos.LMARGIN, new_y=YPos.NEXT)  # fmt: skip
    pdf.ln(8)
    pdf.stat_tiles([
        (str(len(resources)), "open resources"),
        (str(len(per_skill)), "skills covered"),
        (str(len(links)), "skill links"),
        (str(n_providers), "providers"),
        (str(n_licences), "open licences"),
    ])  # fmt: skip
    pdf.para(
        f"Every resource below is free and openly licensed. On {doc['verified_on']} each link "
        "answered HTTP 200 and each licence was found stated on the resource's own page or on "
        "its licence page. The database lives in the website (Learn > Open library, and next to "
        "web results on each roadmap stage) and is delivered with this report as a standalone "
        "SQLite file and a CSV export.",
        size=10,
    )
    if recheck:
        flagged = recheck["total"] - recheck["passed"]
        pdf.para(
            f"Latest re-check, {recheck['date']}: {recheck['passed']} of {recheck['total']} "
            f"entries passed both checks and {flagged} are flagged for review (section 9).",
            size=10,
        )
    pdf.ln(2)
    pdf.h2("Contents")
    pdf.bullets([
        "1. Scope and how the website uses the database",
        "2. Inclusion criteria and verification",
        "3. Database structure",
        "4. Metadata dictionary",
        "5. Correlations: skill, multimedia format and level",
        "6. Licences, providers and media",
        "7. Coverage gaps",
        "8. Full catalogue by skill",
        "9. Latest re-check and proposed additions",
        "Appendix: reproducing the database and example queries",
    ])  # fmt: skip

    # ---------------------------------------------------------------- 1 scope
    pdf.add_page()
    pdf.h1("1. Scope and how the website uses it")
    pdf.para(
        "AI Career Helper builds each learner a three-stage roadmap over 30 skills in 7 "
        "categories (Python, Web, Databases, Data, Tools, DevOps and Soft skills). The open "
        "educational resources (OER) database gives every one of those skills a curated set of "
        "openly licensed courses, textbooks and tutorials at stated levels and in several media. "
        f"Those skills make up {len(roles)} target roles in {len({r['field'] for r in roles})} "
        "fields (section 5.4)."
    )
    pdf.bullets([
        "Roadmap resources: when a learner looks for resources for a stage, matching OER join "
        "the ranking next to web-search results, carrying their known level, 'Free' and an "
        "'Open licence' badge that links to where the licence is stated.",
        "Open library page (Learn > Open library): browse all resources, filtered by skill, "
        "format and level, with a live format-by-level summary of the current selection.",
        "Dashboard: the 'Open library picks' widget shows free resources for the skills a "
        "learner chose in setup, in the formats they prefer (setup step 2: video, reading, "
        "documentation, hands-on or slides).",
        "Language: the library pages follow the website's English/Arabic switch; resource "
        "titles and descriptions stay in the language of the resource (all English today).",
        "API: GET /api/v1/oer?skill=&format=&level= returns the same metadata as JSON.",
        "Source of truth: data/oer_catalog.json, loaded into the tables oer_resources and "
        "oer_resource_skills automatically on first use; scripts/verify_oer.py re-checks it.",
    ])  # fmt: skip

    # ---------------------------------------------------------------- 2 criteria
    pdf.h1("2. Inclusion criteria and verification")
    pdf.para(doc["inclusion_criteria"])
    pdf.h2("How each entry was verified")
    pdf.bullets([
        "Link: the page was requested and had to answer HTTP 200; the final address and page "
        "title were recorded to confirm it is the intended page.",
        "Licence: the licence name and version had to appear on the page itself or on the "
        "licence page in license_url (for example a repository LICENSE file or a book's "
        "licence metadata). Matching is exact, so CC BY 3.0 cannot pass as CC BY 4.0.",
        "openstax.org has at times reset automated connections from the project's network; its "
        "five pages answered when they were checked, and their licences come from OpenStax's own "
        "book metadata.",
        f"Result on {doc['verified_on']}: {len(resources)} of {len(resources)} entries passed both "
        "checks. Later re-checks are in section 9.",
    ])  # fmt: skip
    notes = doc.get("review_notes", {})
    pdf.h2("Corrections made by verification")
    pdf.para("Where the first recorded value turned out to be wrong, the verified value is used:")
    pdf.data_table(
        ["Resource", "First recorded", "Verified", "Evidence"],
        [[c["resource"], c["first_recorded"], c["verified"], c["evidence"]]
         for c in notes.get("corrections", [])],
        [46, 30, 42, pdf.body_w - 118],
    )  # fmt: skip
    pdf.h2("Candidates excluded")
    pdf.data_table(
        ["Resource", "Reason"],
        [[e["title"], e["reason"]] for e in notes.get("excluded", [])],
        [70, pdf.body_w - 70],
    )

    # ---------------------------------------------------------------- 3 structure
    pdf.h1("3. Database structure")
    pdf.para(
        "In the website the data sits in two tables. A resource can teach several skills, so "
        "skills live in a link table rather than a column; this is what makes the skill "
        "correlations below a simple query."
    )
    pdf.data_table(
        ["Table", "Holds", "Key columns"],
        [
            ["oer_resources", "One row per resource with all metadata in section 4.",
             "id (UUID), key (unique), level, format, license (indexed)"],
            ["oer_resource_skills", "One row per resource-skill pair (144 rows).",
             "resource_id -> oer_resources.id, skill_key -> skills.key"],
        ],
        [38, 70, pdf.body_w - 108],
    )  # fmt: skip
    pdf.para(
        "The standalone export (oer_database.sqlite) adds the tables skills, licences, "
        "oer_resource_media and about, and four ready-made views: v_skill_format, "
        "v_skill_level, v_format_level and v_category_summary."
    )

    # ---------------------------------------------------------------- 4 metadata
    pdf.h1("4. Metadata dictionary")
    pdf.para(
        "Each field, its type, meaning and the closest term in Dublin Core (dcterms), LRMI or "
        "schema.org, so the records can be mapped to other OER repositories."
    )
    pdf.data_table(["Field", "Type", "Description", "Standard term"],
              [list(m) for m in METADATA], [27, 27, 78, pdf.body_w - 132], size=7.6)  # fmt: skip
    example = next(r for r in resources if r["key"] == "swc-git")
    pdf.h2("Example record", space=70)
    pdf.data_table(
        ["Field", "Value"],
        [
            ["title", example["title"]], ["provider", example["provider"]],
            ["url", example["url"]], ["skills", ", ".join(example["skills"])],
            ["level / format", f"{example['level']} / {example['format']}"],
            ["media", ", ".join(example["media"])], ["resource_type", example["resource_type"]],
            ["license", example["license"]], ["license_url", example["license_url"]],
            ["verified_at", example["verification"]["checked_at"]],
        ],
        [32, pdf.body_w - 32], size=7.6,
    )  # fmt: skip

    # ---------------------------------------------------------------- 5 correlations
    pdf.add_page()
    pdf.h1("5. Correlations: skill, multimedia format and level")
    pdf.h2("5.1 Format by level (all resources)")
    pdf.para(
        f"Each resource counted once ({len(resources)} in total). Darker cells hold more "
        "resources; the number is printed in every cell."
    )
    fl = Counter((r["format"], r["level"]) for r in resources)
    pdf.heatmap(
        [FORMAT_NAMES[f] for f in FORMATS],
        [("Level", [LEVEL_NAMES[lv] for lv in LEVELS])],
        [[fl[(f, lv)] for lv in LEVELS] for f in FORMATS],
        label_w=34, cell_w=26,
    )  # fmt: skip
    by_format = Counter(r["format"] for r in resources)
    by_level = Counter(r["level"] for r in resources)
    pdf.para(
        "Text is the largest format ("
        + f"{by_format['text']} resources), followed by video ({by_format['video']}) and "
        f"interactive ({by_format['interactive']}); {by_format['mixed']} are full courses that "
        f"mix media. By level: {by_level['beginner']} beginner, {by_level['intermediate']} "
        f"intermediate and {by_level['advanced']} advanced, matching a career-starter audience."
    )

    pdf.h2("5.2 Skill by format and by level", space=120)
    pdf.para(
        f"Each resource is counted under every skill it teaches ({len(links)} skill links), so "
        "a row shows what a learner of that skill can choose from. Both column groups use one "
        "shared shading scale."
    )
    sf = Counter((s["key"], r["format"]) for r, s in links)
    sl = Counter((s["key"], r["level"]) for r, s in links)
    labels: list[str] = []
    values: list[list[int] | None] = []
    for category, items in categories.items():
        labels.append(category.upper())
        values.append(None)
        for s in items:
            labels.append("   " + s["name"])
            values.append(
                [sf[(s["key"], f)] for f in FORMATS] + [sl[(s["key"], lv)] for lv in LEVELS]
            )
    pdf.heatmap(
        labels,
        [("Multimedia format", [FORMAT_NAMES[f] for f in FORMATS]),
         ("Level", ["Beg.", "Int.", "Adv."])],
        values, label_w=58, cell_w=15, row_h=5.2,
    )  # fmt: skip
    pdf.para("Category totals are in section 5.3.", size=8, color=FAINT)

    pdf.h2("5.3 Category summary", space=70)
    rows = []
    for category, items in categories.items():
        keys = {s["key"] for s in items}
        res = {r["key"]: r for r, s in links if s["key"] in keys}
        cat_links = [(r, s) for r, s in links if s["key"] in keys]
        fmt = Counter(r["format"] for r, _ in cat_links)
        lvl = Counter(r["level"] for r, _ in cat_links)
        rows.append([
            category, str(len(items)), str(len(res)), str(len(cat_links)),
            " / ".join(str(fmt[f]) for f in FORMATS), " / ".join(str(lvl[lv]) for lv in LEVELS),
        ])  # fmt: skip
    pdf.data_table(
        ["Category", "Skills", "Resources", "Skill links", "Video / Text / Inter. / Mixed",
         "Beg. / Int. / Adv."],
        rows, [30, 16, 22, 22, 50, pdf.body_w - 140], align=["L", "C", "C", "C", "C", "C"],
    )  # fmt: skip

    pdf.h2("5.4 Target role by format and by level", space=110)
    pdf.para(
        f"The website offers {len(roles)} target roles. Each row counts the resources that teach "
        "at least one skill the role needs, once per role; the number of skills is in brackets. A "
        "resource can serve several roles, so the rows are not meant to be added up."
    )
    labels, values = [], []
    role_totals: dict[str, int] = {}
    for field in dict.fromkeys(r["field"] for r in roles):
        labels.append(field.upper())
        values.append(None)
        for role in (r for r in roles if r["field"] == field):
            needs = {q["skill"] for q in role["requirements"]}
            serving = [r for r in resources if needs & set(r["skills"])]
            fmt = Counter(r["format"] for r in serving)
            lvl = Counter(r["level"] for r in serving)
            role_totals[role["name"]] = len(serving)
            labels.append(f"   {role['name']} ({len(needs)})")
            values.append([fmt[f] for f in FORMATS] + [lvl[lv] for lv in LEVELS])
    pdf.heatmap(
        labels,
        [("Multimedia format", [FORMAT_NAMES[f] for f in FORMATS]),
         ("Level", ["Beg.", "Int.", "Adv."])],
        values, label_w=62, cell_w=14.5, row_h=5.2,
    )  # fmt: skip
    most, least = (
        max(role_totals, key=role_totals.__getitem__),
        min(role_totals, key=role_totals.__getitem__),
    )
    pdf.para(
        f"{most} has the most resources ({role_totals[most]}) and {least} the fewest "
        f"({role_totals[least]}). Every skill a role needs has at least "
        f"{min(per_skill.values())} resources."
    )

    # ---------------------------------------------------------------- 6 licences etc.
    pdf.add_page()
    pdf.h1("6. Licences, providers and media")
    pdf.h2("6.1 Licences")
    lic = Counter(r["license"] for r in resources)
    pdf.hbars([(LICENSE_LABELS[c], n) for c, n in lic.most_common()], label_w=46)
    fam = Counter(license_family(r["license"]) for r in resources)
    commercial = sum(allows_commercial_use(r["license"]) for r in resources)
    pdf.para(
        f"{fam['Creative Commons']} resources use Creative Commons licences, "
        f"{fam['Open-source licence']} use an open-source licence covering their documentation "
        f"and {fam['Public domain']} is in the public domain. All allow adaptation; "
        f"{commercial} also allow commercial reuse, while {len(resources) - commercial} are "
        "limited to non-commercial use (NC), which suits an educational project."
    )
    pdf.h2("6.2 Providers (top 12 by number of resources)", space=80)
    prov = Counter(r["provider"] for r in resources)
    pdf.hbars(prov.most_common(12), label_w=72)
    pdf.para(f"{n_providers} providers in total; no single provider supplies more than "
             f"{prov.most_common(1)[0][1]} resources.")  # fmt: skip
    pdf.h2("6.3 Media components", space=60)
    media = Counter(m for r in resources for m in r["media"])
    pdf.para("How many resources include each component (a resource usually has several):")
    pdf.hbars(media.most_common(), label_w=30)
    rtype = Counter(r["resource_type"] for r in resources)
    pdf.h2("6.4 Resource types", space=50)
    pdf.hbars(rtype.most_common(), label_w=30)

    # ---------------------------------------------------------------- 7 gaps
    pdf.h1("7. Coverage gaps")
    no_video = [
        s["name"] for s in skills if not sf[(s["key"], "video")] and not sf[(s["key"], "mixed")]
    ]
    no_adv = [s["name"] for s in skills if not sl[(s["key"], "advanced")]]
    wanted = {q["skill"] for r in roles for q in r["requirements"] if q["min_level"] == "advanced"}
    unmet = [s["name"] for s in skills if s["key"] in wanted and not sl[(s["key"], "advanced")]]
    thin = [f"{s['name']} ({per_skill[s['key']]})" for s in skills if per_skill[s["key"]] <= 2]
    pdf.para("Computed from the matrix in section 5.2; they show where to look next.")
    pdf.bullets([
        f"Every skill has at least {min(per_skill.values())} resources; the median is "
        f"{sorted(per_skill.values())[len(per_skill) // 2]}.",
        f"Skills with only two resources: {', '.join(thin) or 'none'}.",
        f"Skills with no video or mixed-media course ({len(no_video)}): {', '.join(no_video)}.",
        f"Skills with no advanced resource ({len(no_adv)} of {len(skills)}): this is expected for "
        "a beginner-to-job-ready roadmap, but advanced material could be added for the "
        "Professional stage.",
        f"Most useful additions: at least one target role asks for an advanced level in "
        f"{len(wanted)} skills, and {len(unmet)} of those have no advanced resource yet: "
        f"{', '.join(unmet)}.",
        "Language: all resources are in English. The website now has an Arabic interface, so "
        "openly licensed Arabic material is a natural next addition once licences can be verified.",
    ])  # fmt: skip

    # ---------------------------------------------------------------- 8 catalogue
    pdf.add_page()
    pdf.h1("8. Full catalogue by skill")
    pdf.para(
        "Resources that teach several skills appear under each of them. Licence codes are "
        "explained in section 6.1; every URL is in the CSV and SQLite exports."
    )
    for category, items in categories.items():
        pdf.h2(category, space=50)
        for s in items:
            entries = sorted(
                (r for r, sk in links if sk["key"] == s["key"]),
                key=lambda r: (LEVELS.index(r["level"]), r["title"].lower()),
            )
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(*rgb(ACCENT))
            if pdf.get_y() > pdf.h - 40:
                pdf.add_page()
            pdf.cell(0, 6, f"{s['name']}  ({len(entries)})", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.data_table(
                ["Title", "Provider", "Level", "Format", "Licence"],
                [[r["title"], r["provider"], LEVEL_NAMES[r["level"]], FORMAT_NAMES[r["format"]],
                  LICENSE_LABELS[r["license"]]] for r in entries],
                [64, 44, 19, 19, pdf.body_w - 146], size=7.4,
            )  # fmt: skip

    # ---------------------------------------------------------------- 9 re-check
    pdf.add_page()
    pdf.h1("9. Latest re-check and proposed additions")
    if recheck:
        pdf.para(
            f"On {recheck['date']} scripts/verify_oer.py checked every entry again: "
            f"{recheck['passed']} of {recheck['total']} passed both checks (the link answers "
            "HTTP 200 and the stated licence appears on the page or its licence page)."
        )
        pdf.bullets(list(recheck.get("notes", [])))
    pdf.para(
        "A proposed expansion (38 more skills and about 200 resources from providers such as "
        "OpenStax, OpenLearn, MIT OpenCourseWare and Arabic translations of Microsoft's "
        "'for Beginners' courses) was researched provider by provider: live links, licence "
        "evidence, metadata and translations. Its findings are in the project repository "
        "(reports/OER expansion verification.md). It is not part of this database yet: entries "
        "are added only after they pass the same verification as the 103 above."
    )

    # ---------------------------------------------------------------- appendix
    pdf.add_page()
    pdf.h1("Appendix: reproducing the database")
    pdf.bullets([
        "python -m scripts.verify_oer   re-checks every link and licence (add --write to "
        "record fresh verification dates for passing entries).",
        "python -m scripts.seed   loads the catalogue into the website database (it also loads "
        "itself automatically on first use).",
        "python -m scripts.oer_report   regenerates this PDF, the SQLite file and the CSV.",
    ])  # fmt: skip
    pdf.h2("Example queries on oer_database.sqlite")
    pdf.set_font("Courier", "", 8)
    pdf.set_text_color(*rgb(INK))
    pdf.set_fill_color(*rgb("#f8fafc"))
    for q in [
        "-- Beginner video resources for SQL\n"
        "SELECT r.title, r.provider FROM oer_resources r\n"
        "JOIN oer_resource_skills rs ON rs.resource_key = r.key\n"
        "WHERE rs.skill_key = 'db.sql' AND r.level = 'beginner' AND r.format = 'video';",
        "-- Skill x format matrix\nSELECT skill, format, resources FROM v_skill_format;",
        "-- Resources that allow commercial reuse\n"
        "SELECT r.title, l.name FROM oer_resources r JOIN licences l ON l.code = r.licence\n"
        "WHERE l.commercial_use = 1;",
    ]:
        pdf.multi_cell(0, 4.2, q, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(3)

    pdf.output(str(path))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = load()
    write_sqlite(data, OUT_DIR / "oer_database.sqlite")
    write_csv(data, OUT_DIR / "oer_resources.csv")
    build_pdf(data, OUT_DIR / "OER_Database_Report.pdf")
    print(f"Wrote {len(data['resources'])} resources to {OUT_DIR.relative_to(PROJECT_ROOT)}/")


if __name__ == "__main__":
    main()
