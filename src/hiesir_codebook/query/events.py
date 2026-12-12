"""Collect evidence about members without extending a selection to other participants."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import pairwise

from ..api.category import Category
from ..api.change import Change
from ..api.collections import Collection
from ..api.item import Item
from ..api.source import Alert


def member_events(events: Iterable[Change], items: set[Item], start: int, end: int) -> Iterator[Change]:
    """Keep whole changes touching the selected annual observations on either side."""
    for event in events:
        if event.kind != "item" or not start < event.year <= end:
            continue
        if any(p in items for p in (*event.before, *event.after)):
            yield event


def alerts_for(items: Iterable[Item], start: int, end: int) -> tuple[Alert, ...]:
    """One warning per reporting change, even if it concerns several members."""
    alerts = {a.id: a for item in items for a in item.alerts if start < a.year <= end}
    return tuple(sorted(alerts.values(), key=lambda a: (a.year, a.id)))


def local_events(categories: list[Category]) -> Iterator[Change]:
    """Compare adjacent definitions independently of their assigned item codes."""
    for a, b in pairwise(categories):
        if b.year != a.year + 1:
            continue
        before, after = Collection([a]), Collection([b])
        if a._scheme.categories[a.code] != b._scheme.categories[b.code]:
            yield Change(None, b.year, "category", "definition_changed", "observation", before, after)
        if any(
            a._scheme.codes(a.code, status=s) != b._scheme.codes(b.code, status=s)
            for s in ("full", "partial", "unknown")
        ):
            yield Change(None, b.year, "category", "membership_changed", "observation", before, after)
