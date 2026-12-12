"""One year's view of a codebook."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .category import Category
    from .change import Change, Origin
    from .codebook import Codebook
    from .collections import Collection
    from .item import Item
    from .search import Kind


@dataclass(frozen=True, slots=True)
class Questionnaire:
    _cb: Codebook
    year: int

    def item(self, code: str | int) -> Item:
        return self._cb.item(self.year, code)

    def items(self) -> Collection[Item]:
        return self._cb.items(year=self.year)

    def changes(
        self,
        *,
        kind: Kind | None = None,
        type: str | None = None,
        checked: bool | None = None,
        origin: Origin | None = None,
    ) -> tuple[Change, ...]:
        return self._cb.changes(self.year, kind=kind, type=type, checked=checked, origin=origin)

    def category(self, code: str, *, classification: str = "questionnaire") -> Category:
        return self._cb.category(self.year, code, classification=classification)

    def categories(
        self, *, level: int | None = None, classification: str = "questionnaire"
    ) -> Collection[Category]:
        return self._cb.categories(year=self.year, level=level, classification=classification)

    def search(
        self, query: str | int, *, kind: Kind | None = None, classification: str | None = None
    ) -> Collection[Item | Category]:
        return self._cb.search(query, year=self.year, kind=kind, classification=classification)
