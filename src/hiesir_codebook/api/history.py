"""A reference and the annual evidence reached from it, without a comparability claim."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from .category import Category
from .change import Change
from .collections import Collection
from .item import Item
from .source import Alert

if TYPE_CHECKING:
    from ..display.formatting import Period
    from ..display.timeline import Timeline
    from .bundle import Bundle

Detail = Literal["summary", "standard", "all"]


@dataclass(frozen=True, slots=True, repr=False)
class History:
    """Annual rows are restricted to requested years. Events cover the route to the reference."""

    reference: Item | Category | str
    years: tuple[int, ...]
    items: Collection[Item]
    categories: Collection[Category]
    changes: tuple[Change, ...]
    alerts: tuple[Alert, ...]
    related_items: Collection[Item]
    detail: Detail = "summary"

    def __post_init__(self):
        if self.detail not in ("summary", "standard", "all"):
            raise ValueError("detail must be 'summary', 'standard' or 'all'")

    @property
    def bundles(self) -> tuple[Bundle, ...]:
        """Find ranked bundles for the original reference over the requested years."""
        if isinstance(self.reference, str):
            raise ValueError("Choose an annual item or category as the reference for bundle discovery")
        return self.reference._cb.bundles(self.reference, self.years)

    def with_detail(self, detail: Detail) -> History:
        """Switch presentation without querying again or dropping evidence."""
        return replace(self, detail=detail)

    @property
    def visible_changes(self) -> tuple[Change, ...]:
        from ..display.formatting import visible

        return tuple(c for c in self.changes if visible(c, self.detail))

    @property
    def periods(self) -> tuple[Period, ...]:
        from ..display.formatting import periods

        return periods(self)

    def _annual_items(self) -> dict[int, dict[str, Item]]:
        """Index complete members by canonical code. An observed category can be empty."""
        annual = {c.year: {} for c in self.categories}
        for item in self.items:
            annual.setdefault(item.year, {})[item.code] = item
        return annual

    @property
    def missing_years(self) -> tuple[int, ...]:
        """Requested years without an observed item or category on the path."""
        present = self._annual_items()
        return tuple(y for y in self.years if y not in present)

    def __repr__(self) -> str:
        from ..display.text import render

        return render(self)

    def _repr_html_(self) -> str:
        from ..display.html import render

        return render(self)

    def plot(self) -> Timeline:
        """Return a self-contained SVG timeline for a notebook or a file."""
        from ..display.timeline import Timeline

        return Timeline(self)
