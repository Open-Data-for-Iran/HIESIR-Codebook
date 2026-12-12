"""Dependency-free SVG timeline of observed rows, with the actual survey years on the axis."""

from __future__ import annotations

from html import escape
from pathlib import Path
from textwrap import wrap
from typing import TYPE_CHECKING

from ..api.category import Category
from ..classifications import LAST_OLD_SCHEME_YEAR
from .formatting import classification_warning, event_label, event_notes, sides, title

if TYPE_CHECKING:
    from ..api.history import History


class Timeline:
    """Display inline in a notebook or save the same SVG to disk."""

    def __init__(self, history: History):
        self.svg = _svg(history)

    def _repr_svg_(self) -> str:
        return self.svg

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.svg, encoding="utf-8")


def _svg(h: History) -> str:
    category = isinstance(h.reference, Category)
    entries = h.categories if category else h.items
    lanes = {code: n for n, code in enumerate(sorted({e.code for e in entries}))}
    reference = None if isinstance(h.reference, str) else h.reference.year
    first, last = min(h.years), max(h.years)
    if reference is not None:
        first, last = min(first, reference), max(last, reference)
    years = range(first, last + 1)
    left = max(114, max((len(c) for c in lanes), default=0) * 8 + 28)
    step = max(42, 600 // len(years))
    width = left + step * len(years) + 24
    bottom = 102 + 30 * max(1, len(lanes))
    events = []
    if warning := classification_warning(h):
        events.append((min(last, max(first, LAST_OLD_SCHEME_YEAR + 1)), warning, "#a23131"))
    for c in h.visible_changes:
        description = " · ".join([event_label(c), sides(c), *event_notes(h, c)])
        events.append((c.year, description, "#80551a"))
    events.extend((a.year, a.title_en, "#a23131") for a in h.alerts)
    lines = [
        (year if n == 0 else "", line, color)
        for year, label, color in sorted(events)
        for n, line in enumerate(wrap(label, (width - 90) // 9))
    ]
    height = bottom + 46 + 23 * len(lines)

    def x(year):
        return left + step * (year - first)

    def text(px, py, label, color="#193347", size=13, weight=400):
        return (
            f'<text x="{px}" y="{py}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}">{escape(str(label))}</text>'
        )

    heading = title(h)
    result = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="max-width:100%;height:auto;font-family:system-ui">',
        f"<title>{escape(heading)}</title>",
        '<rect width="100%" height="100%" rx="10" fill="#f8fbfb"/>',
        text(
            18,
            29,
            heading if len(heading) < width // 10 else heading[: width // 10 - 1] + "…",
            size=16,
            weight=650,
        ),
        text(
            18,
            53,
            "Teal = observed    ·    Gray = omitted year    ·    White = absent from this history",
            "#476170",
            12,
        ),
        text(18, 83, "Category" if category else "Item", weight=650),
    ]
    for year in years:
        pos = x(year)
        fill = "#ffffff" if year in h.years else "#e2e9ec"
        result.append(f'<rect x="{pos}" y="92" width="{step - 1}" height="{bottom - 92}" fill="{fill}"/>')
        result.append(
            text(
                pos + step // 2 - 15,
                83,
                year,
                "#086a61" if year == reference else "#476170",
                12,
                750 if year == reference else 400,
            )
        )
    for code, lane in lanes.items():
        result.append(text(18, 114 + lane * 30, code, weight=600))
    for entry in entries:
        label = escape(f"{entry.year} · {entry.code} · {entry.label}")
        result.append(
            f'<rect x="{x(entry.year) + 1}" y="{99 + 30 * lanes[entry.code]}" rx="3" '
            f'width="{step - 3}" height="20" fill="#127c73"><title>{label}</title></rect>'
        )
    for year in sorted({y for y, _, _ in events}):
        result.append(f'<path d="M{x(year)} 88 V{bottom}" stroke="#c27b22" stroke-width="2"/>')
    for n, (year, label, color) in enumerate(lines):
        y = bottom + 25 + n * 23
        result.extend([text(18, y, year, color, 13, 650), text(72, y, label, color)])
    return "".join(result) + "</svg>"
