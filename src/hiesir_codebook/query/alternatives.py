"""Comparable selections close to a request that cannot be reconstructed exactly."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations
from math import isfinite

from ..api.change import Change
from ..api.codebook import Codebook
from ..api.item import Item
from .comparison import Blocker, local_closures
from .compatibility import Selection, selection

# Every choice doubles the options. Survey categories need at most a handful.
MAX_CHOICES = 12


@dataclass(frozen=True)
class Alternative:
    """One selection that is exactly comparable across every requested year.

    Kept, dropped and added are reference-year items. Only their difference
    from the request is approximate. Rank is shared by equally similar
    options. A changed selection is unscored, with no rank, if a required
    weight is missing or the union has zero expenditure.
    """

    years: tuple[int, ...]
    items: tuple[Item, ...]
    kept: tuple[Item, ...]
    dropped: tuple[Item, ...]
    added: tuple[Item, ...]
    changes: tuple[Change, ...]
    similarity: Fraction | None
    coverage: Fraction | None
    rank: int | None = None

    @property
    def unchanged(self) -> bool:
        """Whether this is the request itself."""
        return not self.dropped and not self.added

    @property
    def difference(self) -> Fraction | None:
        return None if self.similarity is None else 1 - self.similarity

    def within(self, tolerance: float) -> bool | None:
        """Compare the unrounded difference with an inclusive limit. None if unscored."""
        limit = _decimal(tolerance)
        if limit is None or not 0 <= limit <= 1:
            raise ValueError("Tolerance must be between 0 and 1")
        return None if self.difference is None else self.difference <= limit

    def __getitem__(self, year: int) -> tuple[Item, ...]:
        if year not in self.years:
            raise KeyError(year)
        return tuple(i for i in self.items if i.year == year)

    def codes(self, year: int) -> tuple[str, ...]:
        return tuple(i.code for i in self[year])


@dataclass(frozen=True)
class Unrecoverable:
    """Requested items that no comparable selection can retain, and why."""

    items: tuple[Item, ...]
    changes: tuple[Change, ...]
    blockers: tuple[Blocker, ...]


@dataclass(frozen=True)
class Alternatives:
    """Options in rank order, with unscored ones last. Empty if nothing can be retained."""

    source: tuple[Item, ...]
    years: tuple[int, ...]
    options: tuple[Alternative, ...]
    unrecoverable: tuple[Unrecoverable, ...]

    @property
    def best(self) -> tuple[Alternative, ...]:
        """Every option tied for first place."""
        return tuple(o for o in self.options if o.rank == 1)


def _decimal(value: float | Fraction | None) -> Fraction | None:
    # The published decimal rather than its binary approximation, so that
    # equal scores tie and a difference equal to the limit passes.
    if isinstance(value, Fraction):
        return value
    if value is None or not isfinite(value):
        return None
    return Fraction(str(value))


def _score(cb: Codebook, source: set[Item], chosen: set[Item]) -> tuple[Fraction | None, Fraction | None]:
    if source == chosen:
        # The request itself, whatever its weights.
        return Fraction(1), Fraction(1)
    weights = {i: _decimal(cb._expenditure.get((i.year, i.numeric_code))) for i in source | chosen}

    def ratio(part, whole):
        values = [weights[i] for i in whole]
        if None in values or not (total := sum(values)):
            return None
        return sum(weights[i] for i in part) / total

    return ratio(source & chosen, source | chosen), ratio(source & chosen, source)


def _order(option: Alternative):
    codes = tuple(i.code for i in (*option.kept, *option.added))
    unscored = option.similarity is None
    return unscored, -(option.similarity or 0), len(option.added), len(option.dropped), codes


def alternatives(cb: Codebook, source: Selection, years: Iterable[int]) -> Alternatives:
    """List the comparable selections that retain part of the request.

    Requested items fall into indivisible components. One that stays inside
    the request costs nothing, so every option keeps it. One that also needs
    unrequested items is a choice between expanding the request and dropping
    those items. All combinations of these choices are listed. A blocked
    component can only be dropped, and one without requested items is never
    added. Weights affect scores and order, never which options exist.
    """
    seeds = selection(cb, source)
    requested = tuple(sorted(cb._select_years(years)))
    if not requested:
        raise ValueError("Alternatives require at least one requested year")
    reference = seeds[0].year
    wanted = set(seeds)

    groups = {}
    for seed, closure in local_closures(cb, seeds, {*requested, reference}).items():
        groups.setdefault(closure, []).append(seed)
    free, choices, lost = [], [], []
    for closure, items in groups.items():
        if not closure.available:
            lost.append(Unrecoverable(tuple(items), closure.changes, closure.blockers))
        elif wanted.issuperset(closure[reference]):
            free.append(closure)
        else:
            choices.append(closure)
    if len(choices) > MAX_CHOICES:
        raise ValueError(
            f"The request touches {len(choices)} groups that need unrequested items. "
            f"At most {MAX_CHOICES} can be combined. Request fewer items or a shorter period."
        )

    found = []
    for size in range(len(choices) + 1):
        for expanded in combinations(choices, size):
            parts = [*free, *expanded]
            if not parts:
                continue
            chosen = {i for c in parts for i in c[reference]}
            similarity, coverage = _score(cb, wanted, chosen)
            found.append(
                Alternative(
                    requested,
                    _sorted(i for c in parts for i in c.items if i.year in requested),
                    _sorted(chosen & wanted),
                    _sorted(wanted - chosen),
                    _sorted(chosen - wanted),
                    tuple(sorted({e for c in parts for e in c.changes}, key=lambda e: (e.year, e.id))),
                    similarity,
                    coverage,
                )
            )
    found.sort(key=_order)
    # Ties share the position of their first member. Unscored options sort last.
    rank = 0
    for index, option in enumerate(found):
        if option.similarity is None:
            break
        if index == 0 or option.similarity != found[index - 1].similarity:
            rank = index + 1
        found[index] = replace(option, rank=rank)
    return Alternatives(seeds, requested, tuple(found), tuple(lost))


def _sorted(items: Iterable[Item]) -> tuple[Item, ...]:
    return tuple(sorted(items, key=lambda i: (i.year, i.code)))
