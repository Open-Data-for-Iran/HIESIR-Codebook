"""The offline research interface to one local data snapshot."""

from __future__ import annotations

from collections.abc import Iterable
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from ..classifications import Classification
from ..storage.index import Index
from ..storage.loader import Tables, load
from .category import Category
from .change import Change, ChangeLog, Origin
from .collections import Collection
from .item import Item
from .questionnaire import Questionnaire
from .search import Kind, search

if TYPE_CHECKING:
    from .history import Detail, History


class Codebook:
    """Open a results directory or an unpacked release without building or downloading."""

    def __init__(self, path: str | Path, *, language: Literal["en", "fa"] = "en"):
        if language not in ("en", "fa"):
            raise ValueError("language must be 'en' or 'fa'")
        self.language = language
        self._version, self._tables = load(Path(path))
        self._index = Index(self._tables)
        self._items = self._tables.items

    @property
    def version(self) -> str | None:
        """Data release version, or None for a local build without a descriptor."""
        return self._version

    @property
    def years(self) -> tuple[int, ...]:
        """Covered years only. The full inventory is in tables.years."""
        return self._index.years

    @property
    def tables(self) -> Tables:
        """Typed Polars tables by name, for example cb.tables.items."""
        return self._tables

    @property
    def classifications(self) -> tuple[str, ...]:
        return tuple(sorted({name for name, _ in self._index.classifications}))

    def classification(self, name: str = "questionnaire", *, year: int) -> Classification:
        """Get one annual membership view by name and year."""
        self._index.check_year(year)
        return self._index.classifications[name, year]

    def register(self, classification: Classification) -> None:
        """Add a local annual scheme to this instance without replacing existing data."""
        self._index.register(classification)

    def __getitem__(self, year: int) -> Questionnaire:
        self._index.check_year(year)
        return Questionnaire(self, year)

    @cached_property
    def _changes(self) -> ChangeLog:
        return ChangeLog(self)

    def change(self, change_id: str) -> Change:
        """Look up a recorded item, header or composition link in this release."""
        return self._changes.by_id[change_id]

    def bundle_history(
        self, bundle_id: str, years: Iterable[int] | None = None, *, detail: Detail = "summary"
    ) -> History:
        """Inspect the contributors to an existing bundle in this release."""
        from .history import bundle_history

        return bundle_history(self, bundle_id, years).with_detail(detail)

    def changes(
        self,
        year: int | None = None,
        *,
        years: Iterable[int] | None = None,
        kind: Kind | None = None,
        type: str | None = None,
        checked: bool | None = None,
        origin: Origin | None = None,
    ) -> tuple[Change, ...]:
        """Events by destination year. Request origin='composition' for all raw flows."""
        if year is not None and years is not None:
            raise ValueError("Specify either year or years")
        if kind not in (None, "item", "category"):
            raise ValueError("kind must be 'item' or 'category'")
        if origin not in (None, "decision", "composition", "observation"):
            raise ValueError("origin must be 'decision', 'composition' or 'observation'")
        selected = set(years) if years is not None else set(self._years(year))
        for y in selected:
            self._index.check_year(y)
        return tuple(
            event
            for event in self._changes.events
            if event.year in selected
            and (kind is None or event.kind == kind)
            and (type is None or event.type == type)
            and (checked is None or event.checked is checked)
            and (event.origin == origin if origin else not event.header_ids)
        )

    def _item_at(self, offset: int) -> Item:
        row = self._items.row(offset, named=True)
        return Item(self, row["year"], row["expenditure_code"], row)

    def item(self, year: int, code: str | int) -> Item:
        """Look up an exact string or the numeric form of an expenditure code."""
        return self._item_at(self._index.item_offset(year, code))

    def _years(self, year: int | None, classification: str = "questionnaire") -> tuple[int, ...]:
        if year is not None:
            self.classification(classification, year=year)
            return (year,)
        if classification not in self.classifications:
            raise KeyError(classification)
        return tuple(y for y in self.years if (classification, y) in self._index.classifications)

    def items(self, year: int | None = None) -> Collection[Item]:
        return Collection(
            self._item_at(offset) for y in self._years(year) for offset in self._index.annual_offsets[y]
        )

    def category(self, year: int, code: str, *, classification: str = "questionnaire") -> Category:
        scheme = self.classification(classification, year=year)
        if code not in scheme.categories:
            raise KeyError((classification, year, code))
        return Category(self, year, code, classification)

    def categories(
        self, year: int | None = None, *, level: int | None = None, classification: str = "questionnaire"
    ) -> Collection[Category]:
        entries = (
            Category(self, y, code, classification)
            for y in self._years(year, classification)
            for code in self.classification(classification, year=y).categories
        )
        return Collection(c for c in entries if level is None or c.level == level)

    def search(
        self,
        query: str | int,
        *,
        year: int | None = None,
        kind: Kind | None = None,
        classification: str | None = None,
    ) -> Collection[Item | Category]:
        """Search items and all registered categories. A named scheme defaults to categories."""
        if kind not in (None, "item", "category"):
            raise ValueError("kind must be 'item' or 'category'")
        name = classification if classification is not None else "questionnaire"
        years = self._years(year, name)

        def candidates():
            for y in years:
                scheme = self.classification(name, year=y)
                if kind == "item" or (kind is None and classification is None):
                    for item in self.items(y):
                        if classification is None or (
                            item.code in scheme.universe and scheme.categories_for(item.code)
                        ):
                            yield item
                if kind != "item":
                    names = self.classifications if classification is None else (name,)
                    for scheme_name in names:
                        if (scheme_name, y) in self._index.classifications:
                            yield from self.categories(y, classification=scheme_name)

        return search(query, candidates())
