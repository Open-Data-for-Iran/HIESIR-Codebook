"""Follow each direction independently so a merge never turns into a path back up a sibling."""

from __future__ import annotations

from ..api.category import Category
from ..api.change import Change
from ..api.item import Item


def trace(reference: Item | Category, start: int, end: int) -> tuple[set[Item | Category], set[Change]]:
    """Collect observations inside the span, including intervening years and complete events."""
    cb = reference._cb
    index = cb._index
    if isinstance(reference, Item):
        anchor = reference._row["series_id"]
        observations = index.observations
        lookup = cb.item
    else:
        anchor = index.group_ids[reference.year, reference.code]
        observations = index.group_observations
        lookup = cb.category

    keys = {anchor}
    changes = set()
    for step, side in ((-1, "from"), (1, "to")):
        pending = [anchor]
        visited = set()
        while pending:
            key = pending.pop()
            if key in visited:
                continue
            visited.add(key)
            keys.add(key)
            for event in cb._changes.transitions(key, step):
                if start < event.year <= end:
                    changes.add(event)
                    pending.extend(index.participants[event.id][side])

    # An internal gap in one series stays empty even if its later rows are reachable.
    entries = {lookup(year, code) for key in keys for year, code in observations[key] if start <= year <= end}
    for event in cb._changes.events:
        if event.origin != "observation" or not start < event.year <= end:
            continue
        if any(p in entries for p in (*event.before, *event.after)):
            changes.add(event)
    return entries, changes


def local_categories(reference: Category, start: int, end: int) -> list[Category]:
    """Collect registered annual snapshots by key without asserting a historical link."""
    cb = reference._cb
    name = reference.classification
    return [
        cb.category(year, reference.code, classification=name)
        for year in cb._years(None, name)
        if start <= year <= end and reference.code in cb.classification(name, year=year).categories
    ]
