"""A single annual questionnaire item."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..classifications import check_status
from .collections import Collection
from .source import Alert, Source

if TYPE_CHECKING:
    from ..classifications import Status
    from .category import Category
    from .codebook import Codebook
    from .history import Detail, History


@dataclass(frozen=True, slots=True, repr=False)
class Item:
    _cb: Codebook
    year: int
    code: str
    _row: dict = field(compare=False)

    def __repr__(self) -> str:
        return f"Item({self.year}, {self.code!r}, {self.label!r})"

    @property
    def numeric_code(self) -> int:
        """Numeric questionnaire code. Household records may require year-specific corrections."""
        return int(self.code)

    raw_code = numeric_code  # Compatibility with the original experimental API.

    @property
    def label(self) -> str:
        return self.label_fa if self._cb.language == "fa" else self.label_en

    @property
    def label_fa(self) -> str:
        return self._row["label_fa"]

    @property
    def label_en(self) -> str:
        return self._row["label_en"]

    @property
    def printed(self) -> str | None:
        return self._row["printed"]

    @property
    def intended(self) -> str:
        return self._row["intended"]

    @property
    def section(self) -> int:
        return self._row["section"]

    @property
    def recall_period(self) -> str:
        return self._cb._index.recall[self._row["series_id"]]

    @property
    def source(self) -> Source:
        index = self._cb._index
        corrections = [
            *index.corrections.get((self.year, "item", self.code), ()),
            *index.corrections.get((self.year, "section", str(self.section)), ()),
        ]
        return Source.from_row(
            self._row, index.pdf_urls.get(self.year), index.sections[self.year, self.section], corrections
        )

    @property
    def alerts(self) -> tuple[Alert, ...]:
        rows = self._cb._index.alerts.get(self._row["series_id"], ())
        return tuple(
            Alert(
                r["alert_id"],
                r["year"],
                r["title_fa"],
                r["title_en"],
                r["text_fa"],
                r["text_en"],
                r["checked"],
            )
            for r in rows
        )

    @property
    def category(self) -> Category:
        return self.categories[-1]

    @property
    def categories(self) -> Collection[Category]:
        """Questionnaire path, starting at level 2."""
        return self.categories_in("questionnaire")

    def category_at(self, level: int) -> Category:
        for category in self.categories:
            if category.level == level:
                return category
        raise KeyError((self.year, self.code, level))

    def history(self, years: Iterable[int] | None = None, *, detail: Detail = "summary") -> History:
        """Follow this annual item backward and forward through recorded changes."""
        from ..query.history import history

        return history(self._cb, self, years, detail)

    def _repr_html_(self) -> str:
        from ..display.html import card

        return card(self)

    def previous(self, *, change: bool = False) -> Collection[Item]:
        return self._cb._changes.adjacent(self, -1, change)

    def next(self, *, change: bool = False) -> Collection[Item]:
        return self._cb._changes.adjacent(self, 1, change)

    def categories_in(self, classification: str, *, status: Status = "full") -> Collection[Category]:
        """Membership across all branches of a registered annual scheme."""
        scheme = self._cb.classification(classification, year=self.year)
        if self.code not in scheme.universe:
            check_status(status)
            return Collection(())
        return Collection(
            self._cb.category(self.year, code, classification=classification)
            for code in scheme.categories_for(self.code, status=status)
        )
