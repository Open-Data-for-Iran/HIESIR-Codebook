"""Local, weight-independent building blocks for exact bundle discovery."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise

from ..api.change import Change
from ..api.codebook import Codebook
from ..api.item import Item
from ..classifications import same_scheme
from .compatibility import Selection, selection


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
