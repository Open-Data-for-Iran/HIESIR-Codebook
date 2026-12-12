"""An annual category and its place in a single classification."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .collections import Collection
from .source import Source

if TYPE_CHECKING:
    from ..classifications import Classification, Status
    from .codebook import Codebook
    from .history import Detail, History
    from .item import Item


@dataclass(frozen=True, slots=True, repr=False)
class Category:
    _cb: Codebook
    year: int
    code: str
    classification: str

    def __repr__(self) -> str:
        return f"Category({self.year}, {self.code!r}, {self.classification!r}, {self.label!r})"

    @property
    def _scheme(self) -> Classification:
        return self._cb.classification(self.classification, year=self.year)

    def _related(self, code: str) -> Category:
        return self._cb.category(self.year, code, classification=self.classification)

    @property
    def label(self) -> str:
        return self.label_fa if self._cb.language == "fa" else self.label_en

    @property
    def label_fa(self) -> str:
        return self._scheme.categories[self.code].label_fa

    @property
    def label_en(self) -> str:
        return self._scheme.categories[self.code].label_en

    @property
    def level(self) -> int:
        """Questionnaire levels start at 2. Local schemes start at 1."""
        return len(self._scheme.path(self.code)) + int(self.classification == "questionnaire")

    @property
    def parent(self) -> Category | None:
        parent = self._scheme.categories[self.code].parent
        return self._related(parent) if parent is not None else None

    @property
    def children(self) -> Collection[Category]:
        return Collection(self._related(code) for code in self._scheme.children(self.code))

    @property
    def ancestors(self) -> Collection[Category]:
        return Collection(self._related(code) for code in self._scheme.path(self.code)[:-1])

    @property
    def path(self) -> Collection[Category]:
        return Collection(self._related(code) for code in self._scheme.path(self.code))

    @property
    def descendants(self) -> Collection[Category]:
        return Collection(
            self._related(code)
            for code in sorted(self._scheme.categories)
            if self.code in self._scheme.path(code)[:-1]
        )

    @property
    def items(self) -> Collection[Item]:
        return self.members()

    def members(self, *, status: Status = "full") -> Collection[Item]:
        return Collection(
            self._cb.item(self.year, code) for code in self._scheme.codes(self.code, status=status)
        )

    def history(self, years: Iterable[int] | None = None, *, detail: Detail = "summary") -> History:
        """Inspect annual category membership and changes affecting its members."""
        from ..query.history import history

        return history(self._cb, self, years, detail)

    def _repr_html_(self) -> str:
        from ..display.html import card

        return card(self)

    def previous(self, *, change: bool = False) -> Collection[Category]:
        return self._cb._changes.adjacent(self, -1, change)

    def next(self, *, change: bool = False) -> Collection[Category]:
        return self._cb._changes.adjacent(self, 1, change)

    @property
    def source(self) -> Source | None:
        if self.classification != "questionnaire":
            return None
        index = self._cb._index
        header = index.headers.get((self.year, self.code))
        if header is None:
            return None
        return Source.from_row(
            header,
            index.pdf_urls.get(self.year),
            index.sections[self.year, header["section"]],
            index.corrections.get((self.year, "category", self.code), ()),
        )

    @property
    def has_printed_location(self) -> bool:
        source = self.source
        return source is not None and source.page is not None

    printed = has_printed_location  # Compatibility with the original experimental API.
