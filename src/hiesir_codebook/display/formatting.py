"""Shared selection and labeling rules for text, notebook and timeline views."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..api.category import Category
from ..api.item import Item

if TYPE_CHECKING:
    from ..api.change import Change
    from ..api.history import Detail, History


def visible(change: Change, detail: Detail) -> bool:
    if detail == "all" or change.recall or change.detail in ("label_broadened", "label_narrowed"):
        return True
    if change.type not in ("relabeled", "continued"):
        return True
    if [x.code for x in change.before] != [x.code for x in change.after]:
        return True
    if change.detail == "minor":
        return False
    if detail == "standard":
        return True
    if change.type == "continued" and change.origin == "composition":
        return change.score != 1
    return change.detail != "label_reworded"


@dataclass(frozen=True)
class Period:
    first_year: int
    last_year: int
    codes: tuple[str, ...]
    categories: tuple[str, ...]
    recall: tuple[str, ...]

    @property
    def span(self) -> str:
        return (
            str(self.first_year)
            if self.first_year == self.last_year
            else f"{self.first_year}–{self.last_year}"
        )


def periods(h: History) -> tuple[Period, ...]:
    """A break, a missing year or a skipped year always ends a run."""
    items = defaultdict(list)
    categories = defaultdict(list)
    for item in h.items:
        items[item.year].append(item)
    for category in h.categories:
        categories[category.year].append(category.code)
    breaks = {e.year for e in (*h.visible_changes, *h.alerts)}
    result = []
    previous = None
    for y in h.years:
        codes = tuple(i.code for i in items[y])
        groups = tuple(categories[y])
        recalls = tuple(i.recall_period for i in items[y])
        key = (codes, groups, recalls)
        if h.detail != "all" and key == previous and y not in breaks and result[-1].last_year == y - 1:
            result[-1] = replace(result[-1], last_year=y)
        else:
            result.append(Period(y, y, codes, groups, tuple(sorted(set(recalls)))))
        previous = key
    return tuple(result)


def title(h: History) -> str:
    ref = h.reference
    if isinstance(ref, str):
        return f"Bundle {ref}"
    prefix = f"{ref.classification} · " if isinstance(ref, Category) else ""
    return f"{prefix}{ref.code} · {ref.year} · {ref.label}"


def short_codes(codes, limit: int = 8) -> str:
    codes = tuple(codes)
    extra = f" (+{len(codes) - limit})" if len(codes) > limit else ""
    return ", ".join(codes[:limit]) + extra if codes else "—"


def event_label(c: Change) -> str:
    labels = {
        "label_broadened": "scope broadened",
        "label_narrowed": "scope narrowed",
        "label_reworded": "reworded",
        "minor": "minor wording",
    }
    name = c.type.replace("_", " ")
    if c.detail:
        name += " · " + labels.get(c.detail, c.detail.replace("_", " "))
    if c.recall:
        name += " · " + c.recall
    return name


def sides(c: Change) -> str:
    if c.type in ("relabeled", "definition_changed") and len(c.before) == len(c.after) == 1:
        a, b = c.before[0], c.after[0]
        return f"{a.code} {a.label_fa} → {b.code} {b.label_fa}"
    return " → ".join(short_codes(i.code for i in group) for group in (c.before, c.after))


def annual(h: History):
    """Original evidence, with whitespace differences identified even for an invisible ZWNJ."""
    last = {}
    for entry in (*h.categories, *h.items):
        notes = []
        source = entry.source
        if isinstance(entry, Item):
            old = last.get(entry.code)
            if (
                old
                and old.year + 1 == entry.year
                and old.printed
                and entry.printed
                and old.printed != entry.printed
            ) and re.sub(r"[\s\u200c]+", "", old.printed) == re.sub(r"[\s\u200c]+", "", entry.printed):
                notes.append("Spacing changed")
            last[entry.code] = entry
            if entry.printed and entry.printed != entry.intended:
                notes.append("Corrected wording")
        if source:
            if source.note_en:
                notes.append(source.note_en)
            for fix in source.corrections:
                if fix.reason not in notes:
                    notes.append(f"{fix.original or '—'} → {fix.replacement} · {fix.reason}")
        yield entry, source, " · ".join(notes)
