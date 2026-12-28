"""Export the open educational resources library as a standalone database and a PDF report.

Reads data/oer_catalog.json and data/taxonomy.json only, so it needs no running app.

    python -m scripts.oer_report

Writes to docs/oer/:
    oer_database.sqlite        tables, relations and correlation views
    oer_resources.csv          one row per resource
    OER_Database_Report.pdf    metadata, correlations by field, skill, format and level, catalogue

The PDF uses the website's own fonts (IBM Plex Sans and IBM Plex Sans Arabic). Reading them needs
brotli, and joining Arabic letters needs uharfbuzz; both are in requirements.txt.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import TTFFont

from app.core.config import PROJECT_ROOT
from app.services.oer import (
    LICENSE_LABELS,
    TAXONOMY_PATH,
    allows_commercial_use,
    career_fields,
    entry_fields,
    license_family,
    load_catalog,
    skill_catalog,
)

OUT_DIR = PROJECT_ROOT / "docs" / "oer"
FONT_DIR = PROJECT_ROOT / "app" / "static" / "fonts"
FONTS = {  # family, style -> the website's font file
    ("Plex", ""): "ibm-plex-sans-400.woff2",
    ("Plex", "B"): "ibm-plex-sans-600.woff2",
    ("PlexArabic", ""): "ibm-plex-sans-arabic-400.woff2",
    ("PlexArabic", "B"): "ibm-plex-sans-arabic-600.woff2",
}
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
    taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    return {
        "doc": doc, "skills": skills, "by_key": by_key, "resources": resources, "links": links,
        "roles": taxonomy["roles"], "taught": {s["key"] for s in taxonomy["skills"]},
    }  # fmt: skip


# ================================================================ exports
SCHEMA = """
CREATE TABLE about (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE skills (
    key TEXT PRIMARY KEY, name TEXT NOT NULL, career_field TEXT NOT NULL,
    in_roadmaps INTEGER NOT NULL, sort_order INTEGER NOT NULL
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
    ai_ingestion INTEGER NOT NULL,
    http_status INTEGER NOT NULL,
    link_method TEXT NOT NULL CHECK (link_method IN ('direct', 'archive', 'remote')),
    archive_url TEXT,
    archive_licence_url TEXT,
    page_title TEXT,
    verified_at TEXT NOT NULL
);
CREATE TABLE oer_resource_fields (
    resource_key TEXT NOT NULL REFERENCES oer_resources(key),
    career_field TEXT NOT NULL,
    PRIMARY KEY (resource_key, career_field)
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
    SELECT s.career_field, s.key AS skill_key, s.name AS skill, r.format, COUNT(*) AS resources
    FROM oer_resource_skills rs JOIN skills s ON s.key = rs.skill_key
    JOIN oer_resources r ON r.key = rs.resource_key
    GROUP BY s.key, r.format ORDER BY s.sort_order, r.format;
CREATE VIEW v_skill_level AS
    SELECT s.career_field, s.key AS skill_key, s.name AS skill, r.level, COUNT(*) AS resources
    FROM oer_resource_skills rs JOIN skills s ON s.key = rs.skill_key
    JOIN oer_resources r ON r.key = rs.resource_key
    GROUP BY s.key, r.level ORDER BY s.sort_order, r.level;
CREATE VIEW v_format_level AS
    SELECT format, level, COUNT(*) AS resources FROM oer_resources GROUP BY format, level;
CREATE VIEW v_field_summary AS
    SELECT f.career_field, COUNT(*) AS resources, SUM(r.language = 'ar') AS arabic
    FROM oer_resource_fields f JOIN oer_resources r ON r.key = f.resource_key
    GROUP BY f.career_field ORDER BY resources DESC;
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
                ("flagged_for_review", " ".join(doc["last_recheck"]["notes"])),
                ("inclusion_criteria", doc["inclusion_criteria"]),
                ("generated_on", date.today().isoformat()),
            ],
        )
        con.executemany(
            "INSERT INTO skills VALUES (?, ?, ?, ?, ?)",
            [
                (s["key"], s["name"], s["field"], int(s["key"] in data["taught"]), i)
                for i, s in enumerate(data["skills"])
            ],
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
                f"INSERT INTO oer_resources VALUES ({','.join('?' * 20)})",
                (
                    r["key"], r["title"], r["url"], r["provider"], r["description"], r["level"],
                    r["format"], r["resource_type"], r["language"], r["cost"], r["license"],
                    r["license_url"], r.get("license_note"), int(r.get("ai_ingestion", True)),
                    v["http_status"], v["link_method"], v.get("archive_url"),
                    v.get("archive_license_url"), v.get("page_title"), v["checked_at"],
                ),
            )  # fmt: skip
            con.executemany(
                "INSERT INTO oer_resource_skills VALUES (?, ?)",
                [(r["key"], k) for k in r["skills"]],
            )
            con.executemany(
                "INSERT INTO oer_resource_fields VALUES (?, ?)",
                [(r["key"], f) for f in sorted(entry_fields(r))],
            )
            con.executemany(
                "INSERT INTO oer_resource_media VALUES (?, ?)", [(r["key"], m) for m in r["media"]]
            )
        con.commit()
    finally:
        con.close()


def write_csv(data: dict[str, Any], path: Path) -> None:
    by_key = data["by_key"]
    # The byte-order mark lets Excel show the Arabic titles.
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(
            ["key", "title", "provider", "url", "skills", "skill_keys", "career_fields", "level",
             "format", "media", "resource_type", "language", "cost", "licence", "licence_name",
             "licence_url", "licence_note", "ai_ingestion", "link_method", "archive_url",
             "verified_at"]
        )  # fmt: skip
        for r in data["resources"]:
            w.writerow(
                [
                    r["key"], r["title"], r["provider"], r["url"],
                    "; ".join(by_key[k]["name"] for k in r["skills"]), "; ".join(r["skills"]),
                    "; ".join(sorted(entry_fields(r))),
                    r["level"], r["format"], "; ".join(r["media"]), r["resource_type"],
                    r["language"], r["cost"], r["license"], LICENSE_LABELS[r["license"]],
                    r["license_url"], r.get("license_note") or "",
                    "yes" if r.get("ai_ingestion", True) else "no",
                    r["verification"]["link_method"], r["verification"].get("archive_url", ""),
                    r["verification"]["checked_at"],
                ]
            )  # fmt: skip


# ================================================================ PDF
class Report(FPDF):
    def __init__(self, checked_on: str, font_dir: Path) -> None:
        super().__init__(format="A4")
        self.checked_on = checked_on
        self.sections: dict[str, int] = {}  # heading -> page, for the contents list
        for (family, style), name in FONTS.items():
            self.add_font(family, style, font_dir / f"{Path(name).stem}.ttf")
        self.set_fallback_fonts(["PlexArabic"])  # Arabic titles inside Latin text
        self.set_text_shaping(True)
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, 16)
        self.set_title("Open Educational Resources Database - AI Career Helper")
        self.set_author("AI Career Helper project team")

    # ---- page furniture
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Plex", "", 8)
        self.set_text_color(*rgb(FAINT))
        self.cell(0, 5, "AI Career Helper - Open Educational Resources Database",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)  # fmt: skip
        self.set_draw_color(*rgb(RULE))
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Plex", "", 8)
        self.set_text_color(*rgb(FAINT))
        self.cell(0, 5, f"Checked {self.checked_on}  |  Page {self.page_no()}", align="C")

    # ---- text
    @property
    def body_w(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def h1(self, text: str) -> None:
        if self.get_y() > self.h - 60:
            self.add_page()
        self.ln(2)
        self.sections[text] = self.page_no()
        self.start_section(text)
        self.set_font("Plex", "B", 15)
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
        self.set_font("Plex", "B", 11)
        self.set_text_color(*rgb(INK))
        self.cell(0, 7, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def para(self, text: str, size: float = 9.5, color: str = MUTED, gap: float = 2) -> None:
        self.set_font("Plex", "", size)
        self.set_text_color(*rgb(color))
        self.multi_cell(0, size * 0.5, text, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(gap)

    def bullets(self, items: list[str], size: float = 9.5) -> None:
        self.set_font("Plex", "", size)
        self.set_text_color(*rgb(MUTED))
        for item in items:
            self.set_x(self.l_margin + 2)
            self.cell(4, size * 0.5, "•")
            self.multi_cell(self.body_w - 6, size * 0.5, item, align="L", new_x=XPos.LMARGIN,
                            new_y=YPos.NEXT)  # fmt: skip
            self.ln(0.8)
        self.ln(1.5)

    # ---- tables
    def _line_count(self, text: str, width: float, line_h: float) -> int:
        lines = self.multi_cell(width, line_h, text, dry_run=True, output="LINES")
        return len(lines) if isinstance(lines, list) else 1

    def data_table(self, headers: list[str], rows: list[list[str]], widths: list[float],
              size: float = 8, align: list[str] | None = None,
              urls: list[str] | None = None) -> None:  # fmt: skip
        """A ruled table; `urls` makes the first column of each row a link."""
        align = align or ["L"] * len(headers)
        line_h = size * 0.48

        def head() -> None:
            self.set_font("Plex", "B", size)
            self.set_text_color(*rgb(MUTED))
            self.set_fill_color(*rgb("#f1f5f9"))
            for h, w, a in zip(headers, widths, align, strict=True):
                self.cell(w, line_h + 2.4, h, fill=True, align=a)
            self.ln()

        head()
        self.set_font("Plex", "", size)
        for i, row in enumerate(rows):
            lines = max(
                self._line_count(str(v), w - 1.5, line_h) for v, w in zip(row, widths, strict=True)
            )
            height = lines * line_h + 2
            if self.get_y() + height > self.h - self.b_margin:
                self.add_page()
                head()
                self.set_font("Plex", "", size)
            y, x = self.get_y(), self.l_margin
            for col, (v, w, a) in enumerate(zip(row, widths, align, strict=True)):
                link = urls[i] if urls and col == 0 else ""
                self.set_text_color(*rgb(ACCENT if link else INK))
                self.set_xy(x + 0.75, y + 1)
                self.multi_cell(w - 1.5, line_h, str(v), align=a, link=link)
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
            self.set_font("Plex", "B", 7.5)
            self.set_text_color(*rgb(MUTED))
            self.set_x(self.l_margin + label_w)
            for title, cols in groups:
                self.cell(cell_w * len(cols), 4.5, title, align="C")
                self.cell(gap, 4.5, "")
            self.ln()
            self.set_x(self.l_margin + label_w)
            self.set_font("Plex", "", 7.5)
            for _, cols in groups:
                for c in cols:
                    self.cell(cell_w, 4.5, c, align="C")
                self.cell(gap, 4.5, "")
            if totals:
                self.set_font("Plex", "B", 7.5)
                self.cell(cell_w, 4.5, "Total", align="C")
            self.ln(5)

        column_headers()
        for label, row in zip(row_labels, values, strict=True):
            needed = row_h * (2 if row is None else 1)  # keep a heading with its first row
            if self.get_y() + needed > self.h - self.b_margin:
                self.add_page()
                column_headers()
            if row is None:  # a heading row: label only
                self.set_font("Plex", "B", 7.5)
                self.set_text_color(*rgb(MUTED))
                self.cell(label_w, row_h, label, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                continue
            self.set_font("Plex", "", 8)
            self.set_text_color(*rgb(INK))
            self.cell(label_w, row_h, label)
            i = 0
            for _, cols in groups:
                for _ in cols:
                    self.set_font("Plex", "", 8)
                    self.heat_cell(cell_w - 0.6, row_h - 0.6, row[i], vmax)
                    self.cell(0.6, row_h, "")
                    i += 1
                self.cell(gap, row_h, "")
            if totals:
                self.set_font("Plex", "B", 8)
                self.set_text_color(*rgb(INK))
                self.cell(cell_w, row_h, str(sum(row[: len(groups[0][1])])), align="C")
            self.ln(row_h)
        self.ln(2)
        self.legend_ramp(vmax)

    def legend_ramp(self, vmax: int) -> None:
        self.set_font("Plex", "", 7)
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
            self.set_font("Plex", "", 8)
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
            self.set_font("Plex", "B", 17)
            self.set_text_color(*rgb(INK))
            self.cell(w, 8, value, align="C")
            self.set_xy(x, y + 12)
            self.set_font("Plex", "", 7.5)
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
    ("skills", "list of skill keys", "Skills it teaches, the main one first (table "
     "oer_resource_skills).", "schema:teaches"),
    ("field", "text, optional", "Career field it was chosen for, when its skills don't say it.",
     "schema:about"),
    ("level", "enum", "beginner | intermediate | advanced: the learner level it targets.",
     "schema:educationalLevel"),
    ("format", "enum", "Main medium: video | text | interactive | mixed (course combining media).",
     "dcterms:format / LRMI"),
    ("media", "list", "Components included: video, text, code, exercises, slides, visualisations.",
     "schema:hasPart (types)"),
    ("resource_type", "text", "course | textbook | tutorial | lesson | reference | slides | "
     "article.",
     "schema:learningResourceType"),
    ("language", "ISO 639-1", "Language of instruction.", "dcterms:language / schema:inLanguage"),
    ("cost", "text", "Always Free in this catalogue.", "schema:isAccessibleForFree"),
    ("license", "SPDX-style code", "Open licence, e.g. CC-BY-NC-SA-4.0, MIT, public-domain.",
     "dcterms:license / schema:license"),
    ("license_url", "URL", "Page where the licence is stated (the evidence checked).",
     "dcterms:rights"),
    ("license_note", "text, optional", "What the licence leaves out, or where it is stated.",
     "dcterms:rights"),
    ("ai_ingestion", "boolean, optional", "false when the publisher asks that the text not be put "
     "into AI tools; the site only links to it.", "dcterms:accessRights"),
    ("http_status", "integer", "Result of the link check (200 for every entry).", "provenance"),
    ("link_method", "enum", "direct (this project's checker read the page) | archive (it read "
     "Internet Archive copies) | remote (read page by page from another network).", "provenance"),
    ("archive_url, archive_license_url", "URL, optional", "The archived copies that were read.",
     "provenance"),
    ("page_title", "text", "Title of the page at check time, to confirm it is the right page.",
     "provenance"),
    ("verified_at", "date-time", "When the link and licence were last confirmed; for archived "
     "copies, the date of the older copy.",
     "dcterms:dateAccepted"),
    ("added_on", "date, optional", "Day it joined the library, kept in the catalogue file; the "
     "first edition's entries have none.", "provenance"),
]  # fmt: skip


CONTENTS = [
    "1. Scope and how the website uses it",
    "2. Inclusion criteria and verification",
    "3. Data source and database structure",
    "4. Metadata dictionary",
    "5. Correlations: field, skill, multimedia format and level",
    "6. Licences, providers and media",
    "7. Coverage gaps",
    "8. Full catalogue by skill",
    "9. What the expansions added",
    "Appendix: reproducing the database",
]


def listing(items: list[str]) -> str:
    """'a, b and c'."""
    return " and ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


def date_range(first: str, last: str) -> str:
    return first if first == last else f"{first} to {last}"


def unpack_fonts(folder: Path) -> None:
    """The website's compressed fonts, as the plain files fpdf2 can embed."""
    for name in FONTS.values():
        font = TTFont(FONT_DIR / name)
        font.flavor = None
        font.save(folder / f"{Path(name).stem}.ttf")


def build_pdf(data: dict[str, Any], path: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        unpack_fonts(Path(folder))
        # Twice: the first run finds the page of each section for the contents list.
        draft = render(data, Path(folder), {})
        final = render(data, Path(folder), draft.sections)
        final.output(str(path))
        for font in [*draft.fonts.values(), *final.fonts.values()]:
            if isinstance(font, TTFFont):
                font.ttfont.close()  # Windows can't delete an open file


def render(data: dict[str, Any], font_dir: Path, pages: dict[str, int]) -> Report:
    doc, resources, links, skills = data["doc"], data["resources"], data["links"], data["skills"]
    roles, taught = data["roles"], data["taught"]
    recheck, notes = doc["last_recheck"], doc["review_notes"]
    pdf = Report(recheck["date"], font_dir)
    fields: dict[str, list[dict[str, str]]] = {name: [] for name in career_fields().values()}
    for s in skills:
        fields[s["field"]].append(s)
    in_field = {f: [r for r in resources if f in entry_fields(r)] for f in fields}
    per_skill = Counter(s["key"] for _, s in links)
    languages = Counter(r["language"] for r in resources)
    methods = Counter(r["verification"]["link_method"] for r in resources)
    prov = Counter(r["provider"] for r in resources)
    link_only = [r for r in resources if not r.get("ai_ingestion", True)]
    flagged = recheck["total"] - recheck["passed"]
    n_own = len(skills) - len(taught)

    # ---------------------------------------------------------------- cover
    pdf.add_page()
    pdf.ln(14)
    pdf.set_font("Plex", "B", 9)
    pdf.set_text_color(*rgb(ACCENT))
    pdf.cell(0, 6, "AI CAREER HELPER  |  ILT GRADUATION PROJECT", new_x=XPos.LMARGIN,
             new_y=YPos.NEXT)  # fmt: skip
    pdf.set_font("Plex", "B", 24)
    pdf.set_text_color(*rgb(INK))
    pdf.multi_cell(0, 11, "Open Educational Resources Database", new_x=XPos.LMARGIN,
                   new_y=YPos.NEXT)  # fmt: skip
    pdf.set_font("Plex", "", 12)
    pdf.set_text_color(*rgb(MUTED))
    pdf.multi_cell(0, 6.5, "Contents, metadata, and how the resources correlate with career "
                   "field, skill, multimedia format and level", new_x=XPos.LMARGIN,
                   new_y=YPos.NEXT)  # fmt: skip
    pdf.ln(7)
    pdf.stat_tiles([
        (str(len(resources)), "open resources"),
        (str(len(fields)), "career fields"),
        (str(len(skills)), "skills"),
        (str(len(prov)), "providers"),
        (str(languages["ar"]), "in Arabic"),
    ])  # fmt: skip
    pdf.para(
        "Every resource below is free and openly licensed. Its page answered (HTTP 200) and its "
        "licence was found stated on the page or on its licence page before it was added. The "
        "database lives in the website (Learn > Open library, and next to web results on each "
        "roadmap stage) and comes with this report as a standalone SQLite file and a CSV export.",
        size=10,
    )
    expansions = notes["expansions"]
    first_edition = len(resources) - sum(x["added"] for x in expansions)
    growth = listing([f"{x['added']} were added on {x['date']}" for x in expansions])
    pdf.para(
        f"The first edition held {first_edition} resources. Since then {growth}, with {n_own} "
        f"skills beyond the roadmap's {len(taught)} (section 9). The library is built from one "
        "file in the project, not from an outside database (section 3). In the latest check, on "
        f"{recheck['date']}, "
        f"{recheck['passed']} of {recheck['total']} entries passed"
        + (f" and {flagged} are flagged for review" if flagged else "")
        + " (section 2).",
        size=10,
    )
    pdf.ln(2)
    pdf.h2("Contents")
    pdf.set_font("Plex", "", 9.5)
    for title in CONTENTS:
        pdf.set_text_color(*rgb(MUTED))
        page = pages.get(title)
        link = pdf.add_link(page=page) if page else ""
        pdf.cell(pdf.body_w - 12, 5.8, title, link=link)
        pdf.cell(12, 5.8, str(page or ""), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # ---------------------------------------------------------------- 1 scope
    pdf.add_page()
    pdf.h1(CONTENTS[0])
    pdf.para(
        f"AI Career Helper builds each learner a three-stage roadmap over {len(taught)} skills "
        "(Python, web, databases, data, tools, DevOps and soft skills), which make up "
        f"{len(roles)} target roles. The open educational resources (OER) database gives every "
        "one of those skills a curated set of openly licensed courses, textbooks and tutorials."
    )
    pdf.para(
        f"The library is wider than the roadmap: {n_own} more skills, from accounting and "
        f"nursing to renewable energy and tourism, bring it to {len(skills)} skills in "
        f"{len(fields)} career fields. They can be browsed in the library only. The setup "
        f"steps, the level check, the roadmap and the target roles still use the {len(taught)} "
        "skills above."
    )
    pdf.bullets([
        "Open library page (Learn > Open library): browse all resources, filtered by career "
        "field, skill, format, level and language, with a live format-by-level summary of the "
        "current selection.",
        "Roadmap resources: when a learner looks for resources for a stage, matching OER join "
        "the ranking next to web-search results, carrying their known level, 'Free' and an "
        "'Open licence' badge that links to where the licence is stated.",
        "Dashboard: the 'Open library picks' widget shows free resources for the skills a "
        "learner chose in setup, in the formats they prefer.",
        "Language: Arabic resources are suggested to learners who use the site in Arabic or "
        "prefer Arabic, ahead of the English ones. The library page lists both languages for "
        "everyone, and its Arabic version describes the Arabic resources in Arabic.",
        "API: GET /api/v1/oer?field=&skill=&format=&level=&language= returns the same metadata "
        "as JSON.",
        "Source: one file in the project, data/oer_catalog.json. Section 3 shows how it reaches "
        "the website.",
    ])  # fmt: skip

    # ---------------------------------------------------------------- 2 criteria
    pdf.h1(CONTENTS[1])
    pdf.para(doc["inclusion_criteria"])
    pdf.h2("How each entry was verified")
    pdf.bullets([
        "Link: the page was requested and had to answer HTTP 200; the final address and page "
        "title were recorded to confirm it is the intended page.",
        "Licence: the licence name and version had to appear on the page itself, in its PDF, or "
        "on the licence page in license_url (for example a repository LICENSE file). Matching is "
        "exact, so CC BY 3.0 cannot pass as CC BY 4.0.",
        "Sites that refuse automated checks are not worked around. Their pages are read in "
        "Internet Archive copies less than a year old, or by reading the live pages from another "
        "network. The table shows how many entries rest on each method.",
        f"Link only: {len(link_only)} books, mostly from OpenStax, are openly licensed, but "
        "their publishers ask that the text not be put into AI tools. They are marked "
        "ai_ingestion = false; the website links to them and sends none of the books' text to an "
        "AI model.",
    ])  # fmt: skip
    checked: dict[str, list[str]] = {}
    for r in resources:
        check = r["verification"]
        checked.setdefault(check["link_method"], []).append(check["checked_at"][:10])
    period = {m: date_range(min(d), max(d)) for m, d in checked.items()}
    meaning = {
        "direct": "This project's checker read the page and the licence itself",
        "archive": "It read Internet Archive copies; the date is that of the older copy",
        "remote": "Live pages read one by one from another network (OpenLearn)",
    }
    pdf.data_table(
        ["Method", "What it means", "Entries", "Checked"],
        [[m, meaning[m], str(methods[m]),
          period[m]]
         for m in meaning],
        [20, pdf.body_w - 84, 20, 44], align=["L", "L", "C", "L"],
    )  # fmt: skip
    pdf.h2(f"Latest check: {recheck['date']}")
    pdf.para(
        f"{recheck['passed']} of {recheck['total']} entries passed: {methods['direct'] - flagged} "
        f"read directly, {methods['archive']} in archived copies and {methods['remote']} on "
        "their earlier reading. "
        + (
            f"{flagged} are flagged for review and keep their earlier date."
            if flagged
            else "None is flagged for review."
        )
    )
    pdf.bullets(list(recheck["notes"]))
    pdf.h2("Corrections made by verification")
    pdf.para(
        "Where the first recorded value turned out to be wrong, the verified value is used. "
        "These are the corrections to the first edition; section 9 counts those made to the added "
        "entries."
    )
    pdf.data_table(
        ["Resource", "First recorded", "Verified", "Evidence"],
        [[c["resource"], c["first_recorded"], c["verified"], c["evidence"]]
         for c in notes["corrections"]],
        [46, 30, 42, pdf.body_w - 118],
    )  # fmt: skip
    pdf.h2("Candidates excluded")
    pdf.data_table(
        ["Resource", "Reason"],
        [[e["title"], e["reason"]] for e in notes["excluded"]],
        [70, pdf.body_w - 70],
        urls=[e["url"] for e in notes["excluded"]],
    )

    # ---------------------------------------------------------------- 3 structure
    pdf.h1(CONTENTS[2])
    pdf.h2("Where the resources come from")
    pdf.para(
        "Every resource comes from one structured file kept in the project, "
        "data/oer_catalog.json. Nothing is imported from an outside database or an automatic "
        "feed. The entries point to the providers' own public pages: "
        f"{first_edition} were chosen for the first edition and {len(resources) - first_edition} "
        "came from the project's two resource lists, after checking "
        "(section 9). The website copies the file into its own database and reads from "
        "there."
    )
    pdf.data_table(
        ["Step", "What happens", "Where"],
        [
            ["1. Record", "Each resource is one entry with the same fields (section 4).",
             "data/oer_catalog.json"],
            ["2. Check", "The link must answer and the licence must be found stated. Entries that "
             "fail are listed for a person to review; none is removed automatically.",
             "scripts/verify_oer.py"],
            ["3. Load", "Entries are added or updated by their key; one no longer in the file is "
             "hidden, not deleted. The live site does this when a new version starts; on one's "
             "own computer, python -m scripts.seed does it.",
             "oer_resources, oer_resource_skills"],
            ["4. Show", "The library page, the dashboard, roadmap resources and the API read the "
             "database. The roadmap also tests each link again before suggesting it.",
             "The website"],
        ],
        [20, pdf.body_w - 80, 60],
    )  # fmt: skip
    pdf.para(
        "To add or correct a resource, edit the file, not the database: the next load overwrites "
        "the database with the file. The website stores each resource's link and details (section "
        "4); the courses and books themselves stay on their providers' sites."
    )
    pdf.h2("Tables")
    pdf.para(
        "In the website the data sits in two tables. A resource can teach several skills, so "
        "skills live in a link table rather than a column; this is what makes the skill "
        "correlations below a simple query. Career fields group the skills and are read from the "
        "catalogue file."
    )
    pdf.data_table(
        ["Table", "Holds", "Key columns"],
        [
            ["oer_resources", f"One row per resource ({len(resources)} rows).",
             "id (UUID), key (unique), level, format, license (indexed)"],
            ["oer_resource_skills", f"One row per resource-skill pair ({len(links)} rows).",
             "resource_id -> oer_resources.id, skill_key"],
        ],
        [38, 70, pdf.body_w - 108],
    )  # fmt: skip
    pdf.para(
        "The standalone export (oer_database.sqlite) adds the tables skills, licences, "
        "oer_resource_fields, oer_resource_media and about, and four ready-made views: "
        "v_skill_format, v_skill_level, v_format_level and v_field_summary."
    )

    # ---------------------------------------------------------------- 4 metadata
    pdf.h1(CONTENTS[3])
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
            ["link_method", example["verification"]["link_method"]],
            ["verified_at", example["verification"]["checked_at"]],
        ],
        [32, pdf.body_w - 32], size=7.6,
    )  # fmt: skip

    # ---------------------------------------------------------------- 5 correlations
    pdf.add_page()
    pdf.h1(CONTENTS[4])
    columns = [
        ("Multimedia format", [FORMAT_NAMES[f] for f in FORMATS]),
        ("Level", ["Beg.", "Int.", "Adv."]),
    ]

    def counts(rows: list[dict[str, Any]]) -> list[int]:
        """Resources in each format, then at each level."""
        fmt, lvl = Counter(r["format"] for r in rows), Counter(r["level"] for r in rows)
        return [fmt[f] for f in FORMATS] + [lvl[lv] for lv in LEVELS]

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
    ranked = Counter(r["format"] for r in resources).most_common()
    by_level = Counter(r["level"] for r in resources)
    pdf.para(
        f"{FORMAT_NAMES[ranked[0][0]]} is the largest format ({ranked[0][1]} resources), followed "
        f"by {listing([f'{FORMAT_NAMES[f].lower()} ({n})' for f, n in ranked[1:]])}; mixed means "
        "a full course that combines media. By level: "
        f"{listing([f'{by_level[lv]} {lv}' for lv in LEVELS])}, matching a career-starter "
        "audience."
    )

    pdf.h2("5.2 Career field by format and by level", space=140)
    pdf.para(
        "Each row counts the resources that serve a career field, once per field. A resource can "
        "serve several fields, so the rows are not meant to be added up."
    )
    by_size = sorted(fields, key=lambda f: -len(in_field[f]))
    pdf.heatmap(by_size, columns, [counts(in_field[f]) for f in by_size],
                label_w=62, cell_w=14.5, row_h=5.2)  # fmt: skip
    computing = {r["key"] for f in ("Software & web", "Data & AI") for r in in_field[f]}
    pdf.para(
        f"Software and data still lead, with {len(computing)} of the {len(resources)} resources, "
        "because the roadmap is built on them. "
        f"{len(resources) - len(computing)} resources serve only other fields."
    )

    pdf.h2("5.3 Skill by format and by level", space=120)
    pdf.para(
        f"Each resource is counted under every skill it teaches ({len(links)} skill links), so "
        "a row shows what a learner of that skill can choose from. An asterisk marks the skills "
        "that only the library covers. Both column groups use one shared shading scale."
    )
    labels: list[str] = []
    values: list[list[int] | None] = []
    of_skill = {s["key"]: [r for r, x in links if x["key"] == s["key"]] for s in skills}
    for field, items in fields.items():
        labels.append(field.upper())
        values.append(None)
        for s in items:
            labels.append(f"   {s['name']}{'' if s['key'] in taught else ' *'}")
            values.append(counts(of_skill[s["key"]]))
    pdf.heatmap(labels, columns, values, label_w=62, cell_w=14.5, row_h=5.2)

    pdf.h2("5.4 Language by career field", space=110)
    translated = [r for r in resources if r["description"].startswith("AI (machine) translation")]
    arabic = [r for r in resources if r["language"] == "ar"]
    pdf.para(
        f"{languages['en']} resources are in English and {languages['ar']} in Arabic. "
        f"{len(translated)} of the Arabic ones are machine translations of Microsoft's 'for "
        "Beginners' courses, and their cards say so; the other "
        f"{len(arabic) - len(translated)} are books from Hsoub Academy."
    )
    with_arabic = [f for f in by_size if any(r["language"] == "ar" for r in in_field[f])]
    pdf.data_table(
        ["Career field", "Arabic", "English", "Arabic resources teach"],
        [[f, str(sum(r["language"] == "ar" for r in in_field[f])),
          str(sum(r["language"] == "en" for r in in_field[f])),
          ", ".join(s["name"] for s in fields[f]
                    if any(r["language"] == "ar" for r in of_skill[s["key"]]))
          or "Skills listed under other fields"]
         for f in with_arabic],
        [48, 16, 16, pdf.body_w - 80], align=["L", "C", "C", "L"],
    )  # fmt: skip

    pdf.h2("5.5 Target role by format and by level", space=110)
    pdf.para(
        f"The website offers {len(roles)} target roles. Each row counts the resources that teach "
        "at least one skill the role needs, once per role; the number of skills is in brackets."
    )
    labels, values = [], []
    role_totals: dict[str, int] = {}
    for group in dict.fromkeys(r["field"] for r in roles):
        labels.append(group.upper())
        values.append(None)
        for role in (r for r in roles if r["field"] == group):
            needs = {q["skill"] for q in role["requirements"]}
            serving = [r for r in resources if needs & set(r["skills"])]
            role_totals[role["name"]] = len(serving)
            labels.append(f"   {role['name']} ({len(needs)})")
            values.append(counts(serving))
    pdf.heatmap(labels, columns, values, label_w=62, cell_w=14.5, row_h=5.2)
    most = max(role_totals, key=role_totals.__getitem__)
    least = min(role_totals, key=role_totals.__getitem__)
    pdf.para(
        f"{most} has the most resources ({role_totals[most]}) and {least} the fewest "
        f"({role_totals[least]}). Every skill a role needs has at least "
        f"{min(per_skill[k] for k in taught)} resources."
    )

    # ---------------------------------------------------------------- 6 licences etc.
    pdf.add_page()
    pdf.h1(CONTENTS[5])
    pdf.h2("6.1 Licences")
    lic = Counter(r["license"] for r in resources)
    pdf.hbars([(LICENSE_LABELS[c], n) for c, n in lic.most_common()], label_w=46)
    fam = Counter(license_family(r["license"]) for r in resources)
    commercial = sum(allows_commercial_use(r["license"]) for r in resources)
    pdf.para(
        f"{fam['Creative Commons']} resources use Creative Commons licences, "
        f"{fam['Open-source licence']} use an open-source licence covering their documentation "
        f"and {fam['Public domain']} are in the public domain or dedicated to it (CC0). All allow "
        f"adaptation; {commercial} also allow commercial reuse, while "
        f"{len(resources) - commercial} are limited to non-commercial use (NC), which suits an "
        "educational project."
    )
    pdf.h2("6.2 Providers (top 15 by number of resources)", space=95)
    pdf.hbars(prov.most_common(15), label_w=72)
    top = prov.most_common(3)
    pdf.para(
        f"{len(prov)} providers in total. The three largest, "
        f"{listing([p for p, _ in top])}, supply {sum(n for _, n in top)} of the "
        f"{len(resources)} resources."
    )
    pdf.h2("6.3 Media components", space=60)
    media = Counter(m for r in resources for m in r["media"])
    pdf.para("How many resources include each component (a resource usually has several):")
    pdf.hbars(media.most_common(), label_w=30)
    rtype = Counter(r["resource_type"] for r in resources)
    pdf.h2("6.4 Resource types", space=55)
    pdf.hbars(rtype.most_common(), label_w=30)

    # ---------------------------------------------------------------- 7 gaps
    pdf.h1(CONTENTS[6])
    row_of = {s["key"]: counts(of_skill[s["key"]]) for s in skills}  # formats, then levels
    no_video = [s["name"] for s in skills if not row_of[s["key"]][0] + row_of[s["key"]][3]]
    no_adv = [s["name"] for s in skills if not row_of[s["key"]][-1]]
    wanted = {q["skill"] for r in roles for q in r["requirements"] if q["min_level"] == "advanced"}
    unmet = [s["name"] for s in skills if s["key"] in wanted and not row_of[s["key"]][-1]]
    one, two = ([s["name"] for s in skills if per_skill[s["key"]] == n] for n in (1, 2))
    in_arabic = {k for r in arabic for k in r["skills"]}
    no_arabic = [f for f in fields if f not in with_arabic]
    pdf.para("Computed from the matrix in section 5.3; they show where to look next.")
    pdf.bullets([
        f"Skills with only one resource: {listing(one) if one else 'none'}.",
        f"Skills with only two resources ({len(two)}): {listing(two) if two else 'none'}. The "
        f"median is {sorted(per_skill.values())[len(per_skill) // 2]}.",
        f"Skills with no video or mixed-media course ({len(no_video)}): {listing(no_video)}.",
        f"Skills with no advanced resource: {len(no_adv)} of {len(skills)}. This is expected for "
        "a beginner-to-job-ready library, but advanced material could be added for the "
        "Professional stage.",
        f"Most useful additions: at least one target role asks for an advanced level in "
        f"{len(wanted)} skills, and "
        + (f"{len(unmet)} of those have no advanced resource yet: {listing(unmet)}."
           if unmet else "every one of them now has an advanced resource."),
        f"Arabic: {len(in_arabic)} of {len(skills)} skills have an Arabic resource. "
        f"{len(no_arabic)} career fields have none: {listing(no_arabic)}.",
    ])  # fmt: skip

    # ---------------------------------------------------------------- 8 catalogue
    pdf.add_page()
    pdf.h1(CONTENTS[7])
    pdf.para(
        "Titles are links. Resources that teach several skills appear under each of them. "
        "Licence codes are explained in section 6.1; every address is also in the CSV and SQLite "
        "exports."
    )
    for field, items in fields.items():
        pdf.h2(field, space=50)
        for s in items:
            entries = sorted(
                of_skill[s["key"]], key=lambda r: (LEVELS.index(r["level"]), r["title"].lower())
            )
            if pdf.get_y() > pdf.h - 40:
                pdf.add_page()
            pdf.set_font("Plex", "B", 8.5)
            pdf.set_text_color(*rgb(INK))
            pdf.cell(0, 6, f"{s['name']}  ({len(entries)})", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.data_table(
                ["Title", "Provider", "Level", "Format", "Licence"],
                [[r["title"], r["provider"], LEVEL_NAMES[r["level"]], FORMAT_NAMES[r["format"]],
                  LICENSE_LABELS[r["license"]]] for r in entries],
                [64, 44, 19, 19, pdf.body_w - 146], size=7.4,
                urls=[r["url"] for r in entries],
            )  # fmt: skip

    # ---------------------------------------------------------------- 9 update
    pdf.add_page()
    pdf.h1(CONTENTS[8])
    added = [r for r in resources if r.get("added_on")]  # the first edition has no date
    for x in expansions:
        pdf.h2(x["date"], space=70)
        pdf.para(
            f"{x['source']} proposed {x['proposed']} resources. Each was checked by the same rules "
            f"as the first edition's {first_edition}: {x['added']} were added and "
            f"{x['left_out']} were left out, for the reasons listed in section 2. {x['replaced']}"
        )
        pdf.para(
            f"In {x['corrected']} of the added entries at least one value was corrected or "
            "completed before they went in. Entries changed, by value:"
        )
        pdf.hbars([(name, n) for name, n in x["corrections"]], label_w=58)
    pdf.h2("Resources per career field, before and after", space=120)
    rows = []
    for f in by_size:
        now, new = len(in_field[f]), sum(bool(r.get("added_on")) for r in in_field[f])
        rows.append([f, str(now - new), f"+{new}", str(now)])
    rows.append(["All (each resource once)", str(len(resources) - len(added)), f"+{len(added)}",
                 str(len(resources))])  # fmt: skip
    pdf.data_table(["Career field", "Before", "Added", "Now"], rows, [80, 24, 24, 24],
                   align=["L", "C", "C", "C"])  # fmt: skip
    pdf.para(
        "The provider-by-provider evidence for the first expansion (live links, licence pages, "
        "metadata and translations) is in the project repository: "
        "reports/OER expansion verification.md."
    )

    # ---------------------------------------------------------------- appendix
    pdf.h1(CONTENTS[9])
    pdf.bullets([
        "python -m scripts.verify_oer re-checks every link and licence (add --write to record "
        "fresh dates for the entries that pass).",
        "python -m scripts.seed loads the catalogue into the website's database (it also loads "
        "itself on first use, and the live site updates itself when the file changes).",
        "python -m scripts.oer_report regenerates this PDF, the SQLite file and the CSV.",
    ])  # fmt: skip
    pdf.h2("Example queries on oer_database.sqlite", space=70)
    pdf.set_text_shaping(False)  # the built-in Courier doesn't take it
    pdf.set_font("Courier", "", 8)
    pdf.set_text_color(*rgb(INK))
    pdf.set_fill_color(*rgb("#f8fafc"))
    for q in [
        "-- Beginner resources in Arabic, with their career fields\n"
        "SELECT r.title, group_concat(f.career_field, ', ') FROM oer_resources r\n"
        "JOIN oer_resource_fields f ON f.resource_key = r.key\n"
        "WHERE r.language = 'ar' AND r.level = 'beginner' GROUP BY r.key;",
        "-- Skill x format matrix\nSELECT skill, format, resources FROM v_skill_format;",
        "-- Resources that allow commercial reuse\n"
        "SELECT r.title, l.name FROM oer_resources r JOIN licences l ON l.code = r.licence\n"
        "WHERE l.commercial_use = 1;",
    ]:
        pdf.multi_cell(0, 4.2, q, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(3)
    pdf.set_font("Plex", "", 8)
    pdf.set_text_shaping(True)
    return pdf


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = load()
    build_pdf(data, OUT_DIR / "OER_Database_Report.pdf")  # first: it is the one that can fail
    write_sqlite(data, OUT_DIR / "oer_database.sqlite")
    write_csv(data, OUT_DIR / "oer_resources.csv")
    print(f"Wrote {len(data['resources'])} resources to {OUT_DIR.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
