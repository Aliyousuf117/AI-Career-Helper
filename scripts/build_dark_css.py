"""Generate app/static/css/dark.css: dark-mode colours for the Tailwind classes the templates use.

The pages are written with light-mode utilities (``text-slate-600``, ``bg-amber-50``). Instead of
adding a ``dark:`` twin to every class in every template, this script scans the templates and emits
one ``.dark .<class>`` rule per colour class, so a page gets dark mode without being touched.
Yellow accents and ``text-white`` are kept as they are; solid blues get a lit version.

    python -m scripts.build_dark_css            # rewrite dark.css
    python -m scripts.build_dark_css --check    # exit 1 if dark.css is out of date (CI / tests)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "app" / "templates", ROOT / "app" / "static" / "js"]
OUTPUT = ROOT / "app" / "static" / "css" / "dark.css"

KINDS = ("bg", "text", "border", "ring", "divide", "decoration")
HUES = tuple(
    "white black slate gray zinc neutral stone red orange amber yellow lime green emerald "
    "teal cyan sky blue indigo violet purple fuchsia pink rose".split()
)
TOKEN = re.compile(
    rf"(?<![\w\-\[:/])((?:[a-z\-]+:)*(?:{'|'.join(KINDS)})-(?:{'|'.join(HUES)})(?:-\d{{2,3}})?(?:/\d{{1,3}})?)(?![\w\-])"
)

# The brand's hues on a dark ground (see tailwind.config.js for what each name means).
# 200 and 300 are text, 400 borders, 500 the base of tints.
RGB = {
    "indigo": {200: "192 211 255", 300: "157 186 255", 400: "127 149 203", 500: "60 110 255"},
    "emerald": {200: "192 211 255", 300: "157 186 255", 400: "127 149 203", 500: "60 110 255"},
    "sky": {200: "223 230 250", 300: "205 215 240", 400: "127 149 203", 500: "127 149 203"},
    "amber": {200: "255 240 170", 300: "255 234 133", 400: "255 234 133", 500: "255 211 0"},
    "rose": {200: "255 198 205", 300: "255 154 165", 400: "255 154 165", 500: "255 70 95"},
}
# Solid accents that are too dark to see on a dark card. White text still passes on them.
SOLID = {"indigo": "#1757ea", "emerald": "#1757ea"}

# Neutral surfaces and text (slate). Cards are Deep Ink; insets (bg-slate-50) sit a step darker.
SLATE = {
    "bg": {50: "#0b1326", 100: "#1a2850", 200: "#2c3b67", 300: "#475a8f", 400: "#7f95cb"},
    "bg:hover": {50: "#1a2850", 100: "#223263", 200: "#2c3b67"},
    "text": {
        900: "#f3f6ff",
        800: "#dfe6fa",
        700: "#cdd7f0",
        600: "#b4c1e2",
        500: "#b4c1e2",
        400: "#8fa3d6",
    },
    "border": {100: "#22305a", 200: "#2c3b67", 300: "#475a8f", 400: "#7f95cb"},
    "divide": {100: "#22305a", 200: "#2c3b67"},
    "ring": {100: "#1a2850", 200: "#2c3b67"},
    "decoration": {300: "#475a8f"},
}
CARD = "#101c38"

PSEUDO = {
    "hover": ":hover",
    "focus": ":focus",
    "focus-visible": ":focus-visible",
    "active": ":active",
    "disabled": ":disabled",
    "file": "::file-selector-button",
    "placeholder": "::placeholder",
}
PROPERTY = {
    "bg": "background-color",
    "text": "color",
    "border": "border-color",
    "ring": "--tw-ring-color",
    "divide": "border-color",
    "decoration": "text-decoration-color",
}
KEEP = object()  # sentinel: the light value already works on a dark background


class UnmappedClass(ValueError):
    pass


def scan(sources: list[Path] = SOURCES) -> set[str]:
    found: set[str] = set()
    for base in sources:
        for path in sorted(base.rglob("*")):
            if path.suffix not in (".html", ".js"):
                continue
            text = path.read_text(encoding="utf-8")
            text = re.sub(
                r"<style\b.*?</style>", "", text, flags=re.S
            )  # component layer has dark: already
            found.update(m for m in TOKEN.findall(text) if "dark:" not in m)
    return found


def _tint(hue: str, shade: int, alpha: float) -> str:
    return f"rgb({RGB[hue][shade]} / {alpha:g})"


def dark_value(token: str):
    """The dark-mode value for one class, KEEP if none is needed, or UnmappedClass."""
    *variants, util = token.split(":")
    m = re.fullmatch(r"([a-z]+)-([a-z]+)(?:-(\d+))?(?:/(\d+))?", util)
    if not m or m.group(1) not in PROPERTY:
        raise UnmappedClass(token)
    kind, hue, shade_s, alpha_s = m.groups()
    shade = int(shade_s) if shade_s else 0
    scale = int(alpha_s) / 100 if alpha_s else 1.0
    hover = "hover" in variants

    if hue in ("white", "black"):
        if kind == "bg" and hue == "white" and not alpha_s:
            return CARD
        return KEEP
    if hue == "slate":
        table = SLATE.get(f"{kind}:hover" if hover and kind == "bg" else kind, {})
        if shade in table:
            return table[shade]
        if kind == "ring" and "focus" in variants:
            return KEEP
        raise UnmappedClass(token)
    if hue in RGB:
        if kind == "text":
            if shade >= 800:
                return f"rgb({RGB[hue][200]})"
            if shade >= 600:
                return f"rgb({RGB[hue][200 if hover else 300]})"
            return KEEP
        if kind == "bg":
            if shade == 50:
                return _tint(
                    hue, 500, round((0.2 if hover or "file" in variants else 0.12) * scale, 3)
                )
            if shade == 100:
                return _tint(hue, 500, round(0.28 * scale if hover else 0.2 * scale, 3))
            if shade >= 500 and hue in SOLID:
                return SOLID[hue]
            if shade >= 400:
                return KEEP  # solid accents (dots, bars)
            raise UnmappedClass(token)
        if kind in ("border", "divide"):
            alpha = {100: 0.22, 200: 0.3, 300: 0.5}.get(shade)
            if alpha is not None:
                return _tint(hue, 400, alpha + (0.15 if hover else 0))
            if shade >= 500 and hue in SOLID:
                return f"rgb({RGB[hue][300]})"
            if shade >= 400:
                return KEEP
            raise UnmappedClass(token)
        if kind == "ring":
            alpha = {50: 0.15, 100: 0.2, 200: 0.35, 300: 0.5}.get(shade)
            if alpha is not None:
                return _tint(hue, 400, alpha)
            return KEEP
        if kind == "decoration":
            return KEEP
    raise UnmappedClass(token)


def selector(token: str) -> str:
    *variants, util = token.split(":")
    escaped = token.replace(":", r"\:").replace("/", r"\/")
    classes = [PSEUDO[v] for v in variants if v in PSEUDO and not PSEUDO[v].startswith("::")]
    elements = [PSEUDO[v] for v in variants if v in PSEUDO and PSEUDO[v].startswith("::")]
    unknown = [v for v in variants if v not in PSEUDO]
    if unknown:
        raise UnmappedClass(f"{token} (variant {unknown[0]!r})")
    sel = f".dark .{escaped}{''.join(classes)}{''.join(elements)}"
    if util.startswith("divide-"):
        sel += " > :not([hidden]) ~ :not([hidden])"
    return sel


def build(tokens: set[str] | None = None) -> str:
    tokens = scan() if tokens is None else tokens
    lines = [
        "/* Generated by scripts/build_dark_css.py from the colour classes in app/templates.",
        "   Do not edit; run `python -m scripts.build_dark_css` after adding colour classes. */",
        "",
    ]
    for token in sorted(tokens, key=lambda t: (t.count(":"), t)):
        value = dark_value(token)
        if value is KEEP:
            continue
        prop = PROPERTY[token.split(":")[-1].split("-")[0]]
        lines.append(f"{selector(token)} {{ {prop}: {value}; }}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    css = build()
    if "--check" in argv:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != css:
            print("dark.css is out of date: run python -m scripts.build_dark_css", file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(css, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({css.count(chr(10)) - 3} rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
