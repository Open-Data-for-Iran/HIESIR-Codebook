"""Evidence attached to an annual observation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Source:
    """PDF page and (left, top, right, bottom) in PDF points when available."""

    url: str | None
    page: int | None
    bbox: tuple[float, float, float, float] | None
    note_fa: str | None
    note_en: str | None

    @classmethod
    def from_row(cls, row: dict, url: str | None, section: dict) -> Source:
        box = (row["left"], row["top"], row["right"], row["bottom"])
        return cls(
            url,
            row["page"],
            None if row["page"] is None or None in box else box,
            section.get("note_fa"),
            section.get("note_en"),
        )


@dataclass(frozen=True, slots=True)
class Alert:
    id: str
    year: int
    title_fa: str
    title_en: str
    text_fa: str
    text_en: str
    checked: bool
