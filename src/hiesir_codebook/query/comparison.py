"""Weight-independent local closures and strict reconstruction of a requested selection."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Literal

from ..api.change import Change
from ..api.codebook import Codebook
from ..api.item import Item
from ..classifications import same_scheme
from .compatibility import Selection, _ids, _project, selection


@dataclass(frozen=True, order=True)
class Blocker:
    """An unresolved boundary. The year identifies the first year after the break."""

    year: int
    reason: str
    code: str | None = None


@dataclass(frozen=True)
class Closure:
    """One indivisible selection or the evidence preventing its reconstruction."""

    years: tuple[int, ...]
    items: tuple[Item, ...]
    changes: tuple[Change, ...]
    blockers: tuple[Blocker, ...]

    @property
    def available(self) -> bool:
        return not self.blockers

    def __getitem__(self, year: int) -> tuple[Item, ...]:
        if year not in self.years:
            raise KeyError(year)
        if self.blockers:
            raise ValueError("No exact bundle across the requested years", self.blockers)
        return tuple(i for i in self.items if i.year == year)

    def codes(self, year: int) -> tuple[str, ...]:
        return tuple(i.code for i in self[year])


def _component(
    cb: Codebook, seed: str, start: int, end: int
) -> tuple[set[str], tuple[Change, ...], tuple[Blocker, ...]]:
    """Follow all and only links forced by the seed inside this span.

    A recorded decision conserves the complete aggregate. Touching either
    side therefore requires every participant on both sides. Every addition
    is forced, and reaching a fixed point makes the result minimal under
    these rules. A gap anywhere in this component blocks the whole result.
    """
    index = cb._index
    pending = [seed]
    visited = set()
    changes = {}
    blockers = set()
    while pending:
        sid = pending.pop()
        if sid in visited:
            continue
        visited.add(sid)
        rows = index.observations[sid]
        first, code = rows[0]
        last = rows[-1][0]
        for (left, _), (right, _) in pairwise(rows):
            if left < end and right > start and right != left + 1:
                blockers.add(Blocker(max(start, left + 1), "missing observation", code))

        for boundary, links, reason in (
            (first, index.incoming, "introduced"),
            (last + 1, index.outgoing, "discontinued"),
        ):
            if not start < boundary <= end:
                continue
            ids = links.get(sid, ())
            if not ids:
                blockers.add(Blocker(boundary, reason, code))
            for cid in ids:
                if cid in changes:
                    continue
                event = cb.change(cid)
                changes[cid] = event
                if (
                    event.year != boundary
                    or any(i.year != boundary - 1 for i in event.before)
                    or any(i.year != boundary for i in event.after)
                ):
                    blockers.add(Blocker(boundary, "nonadjacent change", code))
                    continue
                sides = index.participants[cid]
                pending.extend(sides["from"])
                pending.extend(sides["to"])
    return visited, tuple(sorted(changes.values(), key=lambda e: (e.year, e.id))), tuple(sorted(blockers))


def local_closures(cb: Codebook, source: Selection, years: Iterable[int]) -> dict[Item, Closure]:
    """Resolve only requested seeds. Items in one component share a result.

    The reference year anchors the search even if omitted from the output.
    Intervening links still constrain nonconsecutive requests. No independent
    item-identity crosswalks across a merge followed by a split exist yet.
    """
    seeds = selection(cb, source)
    requested = tuple(sorted(cb._select_years(years)))
    if not requested:
        raise ValueError("Closure requires at least one requested year")
    start = min(seeds[0].year, requested[0])
    end = max(seeds[0].year, requested[-1])
    gaps = tuple(
        Blocker(y, "classification boundary" if y in cb.years else "missing questionnaire")
        for y in range(start + 1, end + 1)
        if y not in cb.years or not same_scheme(y - 1, y)
    )
    if gaps:
        return {seed: Closure(requested, (), (), gaps) for seed in seeds}

    resolved = {}
    results = {}
    for seed in seeds:
        sid = seed._row["series_id"]
        if sid not in resolved:
            members, changes, blockers = _component(cb, sid, start, end)
            items = ()
            if not blockers:
                keys = sorted(
                    (year, code)
                    for member in members
                    for year, code in cb._index.observations[member]
                    if year in requested
                )
                items = tuple(cb.item(*key) for key in keys)
            closure = Closure(requested, items, changes, blockers)
            for member in members:
                resolved[member] = closure
        results[seed] = resolved[sid]
    return results


def local_closure(seed: Item, years: Iterable[int]) -> Closure:
    """Find the smallest exact selection containing one annual item."""
    return local_closures(seed._cb, seed, years)[seed]


@dataclass(frozen=True)
class Obstacle:
    """Why some requested items cannot be recovered from this year outward.

    The year is the first unavailable one when moving away from the reference.
    Partners are reference-year items outside the request that the recorded
    changes would require. Changes are the links that first cause the failure.
    """

    year: int
    items: tuple[Item, ...]
    partners: tuple[Item, ...]
    changes: tuple[Change, ...]
    blockers: tuple[Blocker, ...]


@dataclass(frozen=True)
class AnnualResult:
    """The exact selection in one year or the evidence against it.

    Inseparable items are known to combine requested and unrequested scope.
    """

    year: int
    items: tuple[Item, ...]
    obstacles: tuple[Obstacle, ...]
    inseparable: tuple[Item, ...]

    @property
    def available(self) -> bool:
        return not self.obstacles

    @property
    def reason(self) -> Literal["inseparable", "unconfirmed"] | None:
        if self.available:
            return None
        return "inseparable" if self.inseparable else "unconfirmed"


@dataclass(frozen=True)
class Reconstruction:
    """Independent annual results for one unchanged reference selection."""

    source: tuple[Item, ...]
    annual: tuple[AnnualResult, ...]

    @property
    def years(self) -> tuple[int, ...]:
        return tuple(r.year for r in self.annual)

    @property
    def available(self) -> bool:
        """Whether one exact bundle covers every requested year."""
        return all(r.available for r in self.annual)

    @property
    def unavailable_years(self) -> tuple[int, ...]:
        return tuple(r.year for r in self.annual if not r.available)

    def result(self, year: int) -> AnnualResult:
        for r in self.annual:
            if r.year == year:
                return r
        raise KeyError(year)

    def __getitem__(self, year: int) -> tuple[Item, ...]:
        r = self.result(year)
        if not r.available:
            raise ValueError(f"No exact selection in {year}", r.obstacles)
        return r.items

    def codes(self, year: int) -> tuple[str, ...]:
        return tuple(i.code for i in self[year])


def _items_in(cb: Codebook, series: Iterable[str], year: int) -> tuple[Item, ...]:
    keys = sorted(key for sid in series for key in cb._index.observations[sid] if key[0] == year)
    return tuple(cb.item(*key) for key in keys)


def _walk(
    cb: Codebook, source: tuple[Item, ...], stop: int
) -> Iterator[tuple[int, set[str], tuple[Obstacle, ...]]]:
    """Yield each year moving away from the reference, its series and all obstacles so far.

    Extending the span only adds constraints, so an item that fails stays
    unavailable in every later step. Its first failure explains them all.
    """
    reference = source[0].year
    step = 1 if stop > reference else -1
    selected = set(source)
    live = {i._row["series_id"]: i for i in source}
    obstacles = []
    for year in range(reference + step, stop + step, step):
        boundary = max(year, year - step)
        gap = None
        if year not in cb.years:
            gap = Blocker(year, "missing questionnaire")
        elif not same_scheme(year, year - step):
            gap = Blocker(boundary, "classification boundary")
        if gap and live:
            obstacles.append(Obstacle(year, tuple(live.values()), (), (), (gap,)))
            live = {}

        annual = set()
        pending = set(live)
        while pending:
            members, changes, blockers = _component(cb, min(pending), *sorted((reference, year)))
            affected = pending & members
            pending -= affected
            partners = tuple(i for i in _items_in(cb, members, reference) if i not in selected)
            if not partners and not blockers:
                annual |= members
                continue
            items = tuple(sorted((live.pop(s) for s in affected), key=lambda i: i.code))
            causes = tuple(e for e in changes if e.year == boundary)
            obstacles.append(Obstacle(year, items, partners, causes, blockers))
        yield year, annual, tuple(obstacles)


def _inseparable(cb: Codebook, source: tuple[Item, ...], result: AnnualResult) -> tuple[Item, ...]:
    """Find target items whose scope certainly spans both sides of the request.

    A complete merge establishes this. Regroupings and later splits do not,
    because the recorded links leave the internal allocation unknown.
    """
    reference = source[0].year
    lo, hi = sorted((reference, result.year))
    # First failures can precede a gap that prevents any further projection.
    if any(y not in cb.years or not same_scheme(y - 1, y) for y in range(lo + 1, hi + 1)):
        return ()
    events = cb.changes(years=range(lo + 1, hi + 1), kind="item")
    requested = _ids(source)
    failed = [i for o in result.obstacles for i in o.items]
    found = []
    for item in _items_in(cb, _project(failed, events, reference < result.year).possible, result.year):
        scope = _project([item], events, result.year < reference).certain
        if not (scope & requested and scope - requested):
            continue
        # Check only this candidate's component, including gaps after its first failure.
        _, _, blockers = _component(cb, item._row["series_id"], lo, hi)
        if all(b.reason in {"introduced", "discontinued"} for b in blockers):
            found.append(item)
    return tuple(found)


def reconstruct(cb: Codebook, source: Selection, years: Iterable[int]) -> Reconstruction:
    """Recover exactly the requested scope in each year without changing the request.

    Each year is assessed against the reference on its own, so a failure in
    one year leaves nearer years intact. Intervening changes count even when
    their years are omitted.
    """
    seeds = selection(cb, source)
    requested = sorted(cb._select_years(years))
    if not requested:
        raise ValueError("Reconstruction requires at least one requested year")
    reference = seeds[0].year
    found = {reference: AnnualResult(reference, seeds, (), ())}
    for stop in {min(reference, requested[0]), max(reference, requested[-1])} - {reference}:
        for year, series, obstacles in _walk(cb, seeds, stop):
            if year in requested:
                items = () if obstacles else _items_in(cb, series, year)
                result = AnnualResult(year, items, obstacles, ())
                if obstacles:
                    result = replace(result, inseparable=_inseparable(cb, seeds, result))
                found[year] = result
    return Reconstruction(seeds, tuple(found[y] for y in requested))
