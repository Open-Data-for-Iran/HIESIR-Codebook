"""Ordered, sliceable query results with a common tabular representation."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import TYPE_CHECKING, Generic, TypeVar, overload

import polars as pl

if TYPE_CHECKING:
    from .category import Category
    from .item import Item

T = TypeVar("T", bound="Item | Category", covariant=True)


class Collection(Sequence[T], Generic[T]):
    def __init__(self, entries: Iterable[T]):
        self._entries = tuple(entries)

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[T]:
        return iter(self._entries)

    @overload
    def __getitem__(self, key: int) -> T: ...

    @overload
    def __getitem__(self, key: slice) -> Collection[T]: ...

    def __getitem__(self, key: int | slice) -> T | Collection[T]:
        if isinstance(key, slice):
            return Collection(self._entries[key])
        return self._entries[key]

    def __repr__(self) -> str:
        preview = ", ".join(repr(entry) for entry in self._entries[:3])
        return f"Collection({len(self)} results, [{preview}{', ...' if len(self) > 3 else ''}])"

    def _repr_html_(self) -> str:
        from ..display.html import entries

        return entries(self)

    def to_frame(self) -> pl.DataFrame:
        """One row per annual match, with a stable schema even for empty results."""
        from .item import Item

        schema = {
            "year": pl.Int64,
            "kind": pl.String,
            "classification": pl.String,
            "code": pl.String,
            "label_fa": pl.String,
            "label_en": pl.String,
            "level": pl.Int64,
            "section": pl.Int64,
            "recall_period": pl.String,
        }
        rows = []
        for entry in self:
            item = isinstance(entry, Item)
            rows.append(
                (
                    entry.year,
                    "item" if item else "category",
                    None if item else entry.classification,
                    entry.code,
                    entry.label_fa,
                    entry.label_en,
                    None if item else entry.level,
                    entry.section if item else None,
                    entry.recall_period if item else None,
                )
            )
        return pl.DataFrame(rows, schema=schema, orient="row")
