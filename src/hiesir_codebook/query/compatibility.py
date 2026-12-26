"""Compare fixed selections, keeping scope evidence independent of weights."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite
from typing import TYPE_CHECKING, Literal

from ..api.category import Category
from ..api.item import Item
from ..classifications import same_scheme

if TYPE_CHECKING:
    from ..api.change import Change
    from ..api.codebook import Codebook
    from ..api.source import Alert

Selection = Item | Category | Iterable[Item | Category]
Relationship = Literal["equivalent", "broadened", "narrowed", "overlapping", "disjoint", "unknown"]


@dataclass(frozen=True)
class Bounds:
    """Inclusive fractions. Equal endpoints indicate a point value."""

    lower: float
    upper: float


@dataclass(frozen=True, repr=False)
class Compatibility:
    """Evidence for two fixed annual selections, in source-to-target order."""

    source: tuple[Item, ...]
    target: tuple[Item, ...]
    weight_year: int
    relationship: Relationship
    source_coverage: Bounds | None
    target_coverage: Bounds | None
    similarity: Bounds | None
    changes: tuple[Change, ...]
    alerts: tuple[Alert, ...]
    reason: str | None
    _affected: tuple[tuple[str, ...], ...]
    _gap: bool

    @property
    def exact(self) -> bool:
        """Whether scope equivalence is established, regardless of weights."""
        return self.relationship == "equivalent"

    def diagnostics(self) -> dict:
        """Shares describe selected items exposed to recorded changes, counted once."""
        items = self.source if self.weight_year == self.source[0].year else self.target
        weights = {i.code: i._cb._expenditure.get((i.year, i.numeric_code)) for i in items}
        total = None
        if not self._gap and all(v is not None and isfinite(v) for v in weights.values()):
            total = fsum(weights.values())

        def share(codes):
            if not total:
                return None
            return fsum(weights[c] for c in codes) / total

        by_type = defaultdict(set)
        for event, codes in zip(self.changes, self._affected, strict=True):
            by_type[event.type].update(codes)
        affected = set().union(*by_type.values())
        return {
            "source_count": len(self.source),
            "target_count": len(self.target),
            "weight_year": self.weight_year,
            "affected_codes": tuple(sorted(affected)),
            "affected_share": share(affected),
            "unchanged_share": share(weights.keys() - affected),
            "by_type": {
                k: {"codes": tuple(sorted(v)), "share": share(v) if v else None} for k, v in by_type.items()
            },
            "recall_changed": any(e.recall or e.type == "recall_changed" for e in self.changes),
            "pending_review": tuple(
                e.id for e in self.changes if e.origin == "decision" and e.checked is not True
            ),
        }

    def __repr__(self):
        from ..display.compatibility import render

        return render(self)

    def _repr_html_(self):
        from ..display.compatibility import render

        return render(self, html=True)


def selection(cb: Codebook, entries: Selection) -> tuple[Item, ...]:
    items = set()
    for entry in (entries,) if isinstance(entries, (Item, Category)) else entries:
        if not isinstance(entry, (Item, Category)):
            raise TypeError("Select items or categories")
        if entry._cb is not cb:
            raise ValueError("Both selections must belong to this codebook")
        items.update(entry.items if isinstance(entry, Category) else (entry,))
    if len({i.year for i in items}) != 1:
        raise ValueError("Each selection must contain items from exactly one year")
    return tuple(sorted(items, key=lambda i: i.code))


def expenditure(cb: Codebook):
    fixes = {
        (y, raw): code
        for y, raw, code in cb.tables.code_corrections.select(
            "year", "raw_code", "expenditure_code"
        ).iter_rows()
    }
    result = {}
    for year, raw, value in cb.tables.code_usage.select("year", "raw_code", "expenditure_share").iter_rows():
        code = fixes.get((year, raw), raw)
        if code:
            key = year, int(code)
            # Combine corrected codes exactly before any binary floating-point addition.
            if value is None or not isfinite(value) or value < 0:
                result[key] = float("nan")
            else:
                result[key] = result.get(key, 0) + Fraction(str(value))
    return result


def _ids(items):
    return {item._row["series_id"] for item in items}


@dataclass
class _Projection:
    certain: set[str]
    possible: set[str]
    origins: dict[Change, set[str]]


def _project(items, events, forward):
    """Carry full links and possible participants, retaining original item provenance."""
    certain = _ids(items)
    origins = {s: {s} for s in certain}
    touched = {}
    for event in events if forward else reversed(events):
        start, end = (event.before, event.after) if forward else (event.after, event.before)
        old = _ids(start)
        if not old.intersection(origins):
            continue
        touched[event] = set().union(*(origins.pop(s, set()) for s in old))
        new = _ids(end)
        if old <= certain:
            certain.update(new)
        certain -= old
        for sid in new:
            origins[sid] = touched[event]
    return _Projection(certain, set(origins), touched)


def _relationship(a, b, ab, ba) -> Relationship:
    # A determinate projection in either direction is sufficient. For example
    # one component of a merge cannot itself be projected forward precisely.
    if ba.certain == ba.possible:
        x, y = a, ba.certain
    elif ab.certain == ab.possible:
        x, y = ab.certain, b
    else:
        if not a & ba.possible:
            return "disjoint"
        if a - ba.possible and b - ab.possible and (a & ba.certain or b & ab.certain):
            return "overlapping"
        return "unknown"
    if x == y:
        return "equivalent"
    if x < y:
        return "broadened"
    if y < x:
        return "narrowed"
    return "overlapping" if x & y else "disjoint"


def _metrics(base, lower, upper, weights):
    # Worst case keeps certain matches and includes every possible extra.
    def mass(ids):
        return fsum(weights[s] for s in ids)

    size = mass(base)
    least, most = mass(base & lower), mass(base & upper)
    extra_min, extra_max = mass(lower - base), mass(upper - base)
    direct = Bounds(least / size, most / size) if size else None
    reverse = None
    if mass(lower):
        reverse = Bounds(least / (least + extra_max), most / (most + extra_min))
    similarity = None
    if size + extra_min:
        similarity = Bounds(least / (size + extra_max), most / (size + extra_min))
    return direct, reverse, similarity


def _gap(cb, lo, hi, series):
    for sid in series:
        rows = cb._index.observations[sid]
        start, stop = max(lo, rows[0][0]), min(hi, rows[-1][0])
        if sum(lo <= year <= hi for year, _ in rows) != stop - start + 1:
            return True
    return False


def evaluate(cb: Codebook, source: Selection, target: Selection, weight_year: int | None) -> Compatibility:
    a, b = selection(cb, source), selection(cb, target)
    y, z = a[0].year, b[0].year
    year = y if weight_year is None else weight_year
    if year not in (y, z):
        raise ValueError("weight_year must be the source or target year")
    lo, hi = sorted((y, z))
    gap = None
    if not same_scheme(y, z):
        gap = "No crosswalk across the classification boundary"
    elif not set(range(lo, hi + 1)) <= set(cb.years):
        gap = "Missing questionnaire year"
    events = cb.changes(years=range(lo + 1, hi + 1), kind="item") if not gap and lo < hi else ()
    ab, ba = _project(a, events, y < z), _project(b, events, z < y)
    changes = tuple(e for e in events if e in ab.origins or e in ba.origins)
    involved = set(a + b)
    for event in changes:
        involved.update(event.before)
        involved.update(event.after)
    if not gap and _gap(cb, lo, hi, _ids(involved)):
        gap = "Gap in annual item evidence"
    alerts = {alert.id: alert for item in involved for alert in item.alerts if lo <= alert.year <= hi}
    base, outgoing, incoming = (_ids(a), ab, ba) if year == y else (_ids(b), ba, ab)

    def code(s):
        return cb._index.observations[s][0][1]

    affected = tuple(tuple(sorted(code(s) for s in outgoing.origins.get(e, ()))) for e in changes)
    unlinked = [e for e in changes if e.origin == "observation"]
    relationship = "unknown" if gap or unlinked else _relationship(_ids(a), _ids(b), ab, ba)
    reasons = []
    lower, upper = incoming.certain, incoming.possible.copy()
    direct = reverse = similarity = None
    if gap:
        reasons.append(gap)
    elif any(e in incoming.origins for e in unlinked):
        reasons.append(f"Unlinked scope has no allocation in {year}. Try the other weighting year.")
    elif unlinked and not base & lower:
        reasons.append("Unlinked scope without a confirmed common selection")
    else:
        if lower != upper:
            reasons.append("Partial aggregate with unknown internal allocation")
        if unlinked:
            # The continuing items may also cover part or all of the unlinked
            # scope. Only the affected weighting-year origins can vary.
            for e in unlinked:
                upper.update(outgoing.origins[e])
            reasons.append("Unlinked scope may be retained within continuing items")
        weights = {}
        for sid in sorted(base | upper):
            value = cb._expenditure.get((year, int(code(sid))))
            if value is None or not isfinite(value):
                reasons.append(f"Missing expenditure weight for {code(sid)} in {year}")
                break
            weights[sid] = value
        else:
            direct, reverse, similarity = _metrics(base, lower, upper, weights)
            if direct is None or reverse is None:
                reasons.append("A coverage denominator is zero or may be zero")
    if year != y:
        direct, reverse = reverse, direct
    return Compatibility(
        a,
        b,
        year,
        relationship,
        direct,
        reverse,
        similarity,
        changes,
        tuple(alerts[k] for k in sorted(alerts)),
        ". ".join(reasons) or None,
        affected,
        bool(gap),
    )
