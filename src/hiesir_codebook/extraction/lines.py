"""What the parser works on: a page's lines and their segments, its table rules, and the notes of an
extraction. :mod:`dabir_text` makes them from the PDFs; :mod:`parse` turns them into rows.

Positions are in points, measured from the top left of the page.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Glyph:
    text: str
    x0: float
    x1: float
    y0: float
    y1: float
    size: float
    ends_word: bool = False  # drawn in a final/isolated contextual form

    @property
    def mid(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Note:
    """One line of the extraction report: text left out, a glyph that could
    not be read, or a print quirk repaired (``layout.QUIRKS``)."""

    page: int  # 0-based
    y: float | None  # the line's height on the page, in points (None: whole page)
    reason: str
    text: str
    count: int = 1


@dataclass
class Notes:
    """The notes of an extraction, written for one page at a time."""

    page: int = -1
    items: list[Note] = field(default_factory=list)

    def add(self, y: float | None, reason: str, text: str, count: int = 1) -> None:
        self.items.append(Note(self.page, y, reason, text, count))


@dataclass
class Segment:
    text: str
    x0: float
    x1: float


@dataclass
class Line:
    text: str
    y: float
    x0: float
    x1: float
    glyphs: list[Glyph] = field(default_factory=list, repr=False)
    # pieces of the line separated by wide gaps (different table columns),
    # right-most (first in reading order) first
    segments: list[Segment] = field(default_factory=list, repr=False)


@dataclass
class Rule:
    """A horizontal table rule: its height and horizontal extent."""

    y: float
    x0: float
    x1: float


@dataclass
class VRule:
    """A vertical table rule (a column border) with its vertical extent."""

    x: float
    y0: float
    y1: float
