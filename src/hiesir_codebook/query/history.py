"""Collect annual selections and their complete evidence before any display filtering."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import polars as pl

from ..api.category import Category
from ..api.change import Change
from ..api.collections import Collection
from ..api.history import Detail, History
from ..api.item import Item
from ..classifications import same_scheme
from .events import alerts_for, local_events
from .traversal import local_categories, trace

if TYPE_CHECKING:
    from ..api.codebook import Codebook


def _event_order(event: Change) -> tuple:
    return (
        event.year,
        event.kind,
        event.type,
        event.id or "",
        tuple(p.code for p in (*event.before, *event.after)),
    )


def history(
    cb: Codebook, reference: Item | Category | str, years: Iterable[int] | None, detail: Detail
) -> History:
    """Trace the complete span once, then restrict annual rows to the requested years."""
    if isinstance(reference, str):
        rows = cb.tables.bundle_years.filter(pl.col("bundle_id") == reference)
        if rows.is_empty():
            raise KeyError(reference)
        if years is None:
            years = rows["year"]

    elif years is None and (isinstance(reference, Item) or reference.classification == "questionnaire"):
        years = [year for year in cb.years if same_scheme(reference.year, year)]

    selected = cb._select_years(years)
    if not selected:
        raise ValueError("History requires at least one year")
    span = selected if isinstance(reference, str) else selected | {reference.year}
    start, end = min(span), max(span)

    categories = []
    if isinstance(reference, Item):
        items, events = trace(reference, start, end)
    elif isinstance(reference, Category):
        if reference.classification == "questionnaire":
            categories, events = trace(reference, start, end)
        else:
            categories = local_categories(reference, start, end)
            events = set(local_events(categories))
        items = {item for category in categories for item in category.items}
        events.update(cb._changes.touching(items, start, end))
    else:
        items = {
            cb.item(year, code)
            for year, codes in rows.select("year", "codes").iter_rows()
            if start <= year <= end
            for code in codes.split()
        }
        events = cb._changes.touching(items, start, end)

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
        detail=detail,
    )
