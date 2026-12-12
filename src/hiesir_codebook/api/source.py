"""Evidence attached to an annual observation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL.Image import Image


@dataclass(frozen=True, slots=True)
class Correction:
    action: str
    original: str | None
    replacement: str | None
    reason: str


@dataclass(frozen=True, slots=True)
class Source:
    """PDF page and (left, top, right, bottom) in PDF points when available."""

    url: str | None
    page: int | None
    bbox: tuple[float, float, float, float] | None
    note_fa: str | None
    note_en: str | None
    corrections: tuple[Correction, ...] = ()

    @classmethod
    def from_row(cls, row: dict, url: str | None, section: dict, corrections=()) -> Source:
        box = (row["left"], row["top"], row["right"], row["bottom"])
        return cls(
            url,
            row["page"],
            None if row["page"] is None or None in box else box,
            section.get("note_fa"),
            section.get("note_en"),
            tuple(Correction(r["action"], r["original"], r["replacement"], r["reason"]) for r in corrections),
        )

    def show(self, pdf_dir: str | Path | None = None) -> Image | str:
        """Return a notebook-ready crop or an explanation. Never download a PDF."""
        from ..display.pdf import crop

        return crop(self, pdf_dir)


@dataclass(frozen=True, slots=True)
class Alert:
    id: str
    year: int
    title_fa: str
    title_en: str
    text_fa: str
    text_en: str
    checked: bool
