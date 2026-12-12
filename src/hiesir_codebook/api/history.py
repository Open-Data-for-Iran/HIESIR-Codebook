"""A reference and the annual evidence reached from it, without a comparability claim."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

import polars as pl

from ..query.events import alerts_for, local_events, member_events
from ..query.traversal import local_categories, trace
from .category import Category
from .change import Change
from .collections import Collection
from .item import Item
from .source import Alert

if TYPE_CHECKING:
    from ..display.formatting import Period
    from ..display.timeline import Timeline
    from .codebook import Codebook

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

    @property
    def missing_years(self) -> tuple[int, ...]:
        """Requested years without an observed item or category on the path."""
        entries = self.categories if isinstance(self.reference, Category) else self.items
        present = {entry.year for entry in entries}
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


def _event_order(event: Change) -> tuple:
    return (
        event.year,
        event.kind,
        event.type,
        event.id or "",
        tuple(p.code for p in (*event.before, *event.after)),
    )


def _requested_years(cb: Codebook, years: Iterable[int] | None) -> set[int]:
    selected = set(cb.years if years is None else years)
    if not selected:
        raise ValueError("History requires at least one year")
    for year in selected:
        cb._index.check_year(year)
    return selected


def bundle_history(cb: Codebook, bundle_id: str, years: Iterable[int] | None) -> History:
    """Use recorded annual contributors without assuming equivalence or solving a new bundle."""
    rows = cb.tables.bundle_years.filter(pl.col("bundle_id") == bundle_id)
    if rows.is_empty():
        raise KeyError(bundle_id)
    selected = _requested_years(cb, rows["year"] if years is None else years)
    start, end = min(selected), max(selected)
    items = {
        cb.item(year, code)
        for year, codes in rows.select("year", "codes").iter_rows()
        if start <= year <= end
        for code in codes.split()
    }
    events = set(member_events(cb._changes.events, items, start, end))
    return _assemble(bundle_id, selected, items, [], events, start, end)


def history(reference: Item | Category, years: Iterable[int] | None) -> History:
    cb = reference._cb
    selected = _requested_years(cb, years)
    start = min(min(selected), reference.year)
    end = max(max(selected), reference.year)

    if isinstance(reference, Category) and reference.classification != "questionnaire":
        categories = local_categories(reference, start, end)
        events = set(local_events(categories))
        items = set()
    else:
        entries, events = trace(reference, start, end)
        categories = [entry for entry in entries if isinstance(entry, Category)]
        items = {entry for entry in entries if isinstance(entry, Item)}

    if isinstance(reference, Category):
        items = {item for category in categories for item in category.items}
        events.update(member_events(cb._changes.events, items, start, end))

    return _assemble(reference, selected, items, categories, events, start, end)


def _assemble(
    reference: Item | Category | str,
    selected: set[int],
    items: set[Item],
    categories: list[Category],
    events: set[Change],
    start: int,
    end: int,
) -> History:
    related = {
        participant
        for event in events
        for participant in (*event.before, *event.after)
        if isinstance(participant, Item) and participant not in items
    }

    def requested(entries):
        rows = (entry for entry in entries if entry.year in selected)
        return Collection(sorted(rows, key=lambda entry: (entry.year, entry.code)))

    return History(
        reference=reference,
        years=tuple(sorted(selected)),
        items=requested(items),
        categories=requested(categories),
        changes=tuple(sorted(events, key=_event_order)),
        alerts=alerts_for(items, start, end),
        related_items=requested(related),
    )
