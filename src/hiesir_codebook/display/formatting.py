"""Shared selection and labeling rules for text, notebook and timeline views."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..api.category import Category
from ..api.item import Item
from ..classifications import LAST_OLD_SCHEME_YEAR, same_scheme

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
    label: str = ""

    @property
    def span(self) -> str:
        return (
            str(self.first_year)
            if self.first_year == self.last_year
            else f"{self.first_year}–{self.last_year}"
        )


def periods(h: History) -> tuple[Period, ...]:
    """A break, a missing year or a skipped year always ends a run."""
    annual_items = h._annual_items()
    categories = defaultdict(list)
    for category in h.categories:
        categories[category.year].append(category.code)
    breaks = {e.year for e in (*h.visible_changes, *h.alerts)}
    result = []
    previous = None
    for y in h.years:
        items = annual_items.get(y, {})
        codes = tuple(items)
        groups = tuple(categories[y])
        recalls = tuple(i.recall_period for i in items.values())
        key = (codes, groups, recalls)
        if h.detail != "all" and key == previous and y not in breaks and result[-1].last_year == y - 1:
            result[-1] = replace(result[-1], last_year=y)
        else:
            label = items[codes[0]].label if isinstance(h.reference, Item) and len(codes) == 1 else ""
            result.append(Period(y, y, codes, groups, tuple(sorted(set(recalls))), label))
        previous = key
    return tuple(result)


def classification_warning(h: History) -> str | None:
    ref = h.reference
    if isinstance(ref, str) or (isinstance(ref, Category) and ref.classification != "questionnaire"):
        return None
    if any(not same_scheme(ref.year, y) for y in h.years):
        return "Classification changed in 1383. No crosswalk links the two questionnaires."
    if ref.year == LAST_OLD_SCHEME_YEAR:
        return "1382 uses the earlier classification. No crosswalk to 1383 is recorded."
    return None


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
        "label_broadened": "label broadened",
        "label_narrowed": "label narrowed",
        "label_reworded": "reworded",
        "minor": "minor wording",
    }
    name = c.type.replace("_", " ")
    if c.detail:
        name += " · " + labels.get(c.detail, c.detail.replace("_", " "))
    if c.recall:
        name += " · " + c.recall
    if c.origin == "decision":
        status = {True: "human checked", False: "awaiting human review", None: "review unknown"}
        name += " · " + status[c.checked]
    elif c.origin == "composition":
        name += " · calculated"
    return name


def sides(c: Change) -> str:
    if c.type == "definition_changed":
        a, b = c.before[0], c.after[0]
        old, new = a._scheme.categories[a.code], b._scheme.categories[b.code]
        return (
            a.code
            + " · "
            + " · ".join(
                f"{field} {x or '—'} → {y or '—'}"
                for field in ("label_en", "label_fa", "parent")
                if (x := getattr(old, field)) != (y := getattr(new, field))
            )
        )
    if c.type == "membership_changed" or (c.origin == "composition" and c.before[0].code == c.after[0].code):
        a, b = c.before[0], c.after[0]
        old, new = a._scheme.membership(a.code), b._scheme.membership(b.code)
        changes = []
        for code in sorted(old.keys() | new.keys()):
            if old.get(code) == new.get(code):
                continue
            if old.get(code) == "full" and code not in new:
                changes.append(f"removed {code}")
            elif new.get(code) == "full" and code not in old:
                changes.append(f"added {code}")
            else:
                changes.append(f"{code} {old.get(code, 'absent')} → {new.get(code, 'absent')}")
        return a.code + " · " + (short_codes(changes) if changes else "unchanged item codes")
    if c.type == "relabeled" and len(c.before) == len(c.after) == 1:
        a, b = c.before[0], c.after[0]
        return f"{a.code} {a.label_fa} → {b.code} {b.label_fa}"
    return " → ".join(short_codes(i.code for i in group) for group in (c.before, c.after))


def event_notes(h: History, c: Change):
    """Context shared by all history displays, without expanding the query."""
    if c.origin == "observation" and c.note:
        yield c.note
    if c.origin == "composition":
        if c.score is not None and h.detail != "summary":
            yield f"Composition score {c.score:g}"
        flow = c._flow
        if flow and flow.from_share is not None and flow.to_share is not None:
            qualifier = "" if flow.exact else " (upper bounds)"
            yield (
                f"Expenditure share{qualifier} {flow.from_share:.1%} of source · "
                f"{flow.to_share:.1%} of destination"
            )
        if flow and (flow.type != "moved" or not flow.exact):
            yield "Partial link · history includes whole categories"
    if c.kind == "item" and c.type in ("merged", "split"):
        related = [f"{i.code} {i.label}" for i in (*c.before, *c.after) if i in h.related_items]
        if related:
            yield "Related only through this change · " + short_codes(related)
        if any(i.code == j.code for i in c.before for j in c.after):
            yield "Same code, changed coverage"


def _spacing(old: Item, new: Item) -> str | None:
    a, b = old.printed, new.printed
    if old.year + 1 != new.year or not a or not b or a == b:
        return None
    if re.sub(r"[\s\u200c]+", "", a) != re.sub(r"[\s\u200c]+", "", b):
        return None
    note = "Spacing changed in printed text"
    if a.replace(" ", "\u200c") == b.replace(" ", "\u200c"):
        space, half = "space (U+0020)", "half-space (U+200C)"
        if a.count(" ") > b.count(" "):
            return f"{note} · {space} → {half}"
        if a.count(" ") < b.count(" "):
            return f"{note} · {half} → {space}"
    return note


def annual(h: History):
    """Original evidence, with whitespace differences identified even for an invisible ZWNJ."""
    last = {}
    for entry in (*h.categories, *h.items):
        notes = []
        source = entry.source
        if isinstance(entry, Item):
            old = last.get(entry.code)
            if old and (spacing := _spacing(old, entry)):
                notes.append(spacing)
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
