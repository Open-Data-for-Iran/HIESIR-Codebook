"""A comparable selection and its differences from the original request."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

import polars as pl

from ..query.events import alerts_for
from .collections import Collection

if TYPE_CHECKING:
    from ..query.alternatives import Alternative
    from .change import Change
    from .item import Item
    from .source import Alert


@dataclass(frozen=True, slots=True, repr=False)
class Bundle:
    """One comparable selection across all requested years.

    Added and dropped items belong to the reference year. Similarity
    measures how closely this selection matches that original request.
    """

    _option: Alternative

    def __repr__(self) -> str:
        return (
            f"Bundle(years={self.years}, rank={self.rank}, "
            f"added={len(self.added)}, dropped={len(self.dropped)})"
        )

    @property
    def years(self) -> tuple[int, ...]:
        return self._option.years

    @property
    def items(self) -> Collection[Item]:
        return Collection(self._option.items)

    def __getitem__(self, year: int) -> Collection[Item]:
        return Collection(self._option[year])

    def codes(self, year: int) -> tuple[str, ...]:
        """Canonical questionnaire codes, preserving leading zeros."""
        return self._option.codes(year)

    @property
    def changes(self) -> tuple[Change, ...]:
        return self._option.changes

    @property
    def alerts(self) -> tuple[Alert, ...]:
        """Include warnings on intermediate series even when their years are omitted."""
        reference = self._option.kept[0].year
        items = set(self.items)
        for change in self.changes:
            items.update(change.before)
            items.update(change.after)
        return alerts_for(items, min(reference, self.years[0]), max(reference, self.years[-1]))

    @property
    def added(self) -> Collection[Item]:
        return Collection(self._option.added)

    @property
    def dropped(self) -> Collection[Item]:
        return Collection(self._option.dropped)

    @property
    def similarity(self) -> Fraction | None:
        """Reference-year weighted Jaccard score, or None when unscored."""
        return self._option.similarity

    @property
    def rank(self) -> int | None:
        return self._option.rank

    def mapping(self) -> pl.DataFrame:
        """Return one row per requested year and canonical questionnaire code."""
        return pl.DataFrame(
            [(item.year, item.code) for item in self.items],
            schema={"year": pl.Int64, "code": pl.String},
            orient="row",
        )
