"""Annual participants in recorded changes and unlinked questionnaire boundaries."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from .category import Category
from .collections import Collection
from .item import Item

if TYPE_CHECKING:
    from .codebook import Codebook

Origin = Literal["decision", "composition", "observation"]
Kind = Literal["item", "category"]


@dataclass(frozen=True, slots=True)
class Flow:
    """How much of two categories participated in a header change."""

    change: Change
    type: str
    from_share: float | None
    to_share: float | None
    exact: bool
    outside: str | None
    items: int


@dataclass(frozen=True, slots=True)
class Change:
    """One event, preserving all participants on each side together."""

    id: str | None
    year: int
    kind: Kind
    type: str
    origin: Origin
    before: Collection[Item | Category]
    after: Collection[Item | Category]
    detail: str | None = None
    recall: str | None = None
    note: str | None = field(default=None, repr=False)
    decision: str | None = None
    agent: str | None = None
    checked: bool | None = None
    confidence: float | None = None
    score: float | None = None
    flows: tuple[Flow, ...] = field(default=(), repr=False)
    header_ids: tuple[str, ...] = ()

    def _repr_html_(self) -> str:
        from ..display.html import change_card

        return change_card(self)


class ChangeLog:
    """Resolve release-local links once. Never infer continuity from a repeated code."""

    def __init__(self, cb: Codebook):
        self.cb = cb
        self.index = cb._index
        self.by_id: dict[str, Change] = {}
        flow_rows = defaultdict(list)
        headers = defaultdict(list)
        for row in cb.tables.group_header_change_flows.iter_rows(named=True):
            flow_rows[row["change_id"]].append(row)
            headers[row["group_change_id"]].append(row["change_id"])

        # Build calculated links first so each header can reference its evidence.
        for table, kind, origin in (
            (cb.tables.group_changes, "category", "composition"),
            (cb.tables.group_header_changes, "category", "decision"),
            (cb.tables.changes, "item", "decision"),
        ):
            for row in table.iter_rows(named=True):
                cid = row["change_id"]
                sides = self.index.participants[cid]
                before = Collection(self._endpoint(key, kind, -1) for key in sides["from"])
                after = Collection(self._endpoint(key, kind, 0) for key in sides["to"])
                recall = row.get("recall")
                if kind == "category" and row["type"] == "recall_changed":
                    periods = [
                        "+".join(sorted({i.recall_period for category in side for i in category.items}))
                        for side in (before, after)
                    ]
                    recall = " -> ".join(periods)
                flows = tuple(
                    Flow(
                        self.by_id[f["group_change_id"]],
                        f["type"],
                        f["from_share"],
                        f["to_share"],
                        f["exact"],
                        f["outside"],
                        f["items"],
                    )
                    for f in flow_rows[cid]
                )
                self.by_id[cid] = Change(
                    id=cid,
                    year=row["year"],
                    kind=kind,
                    type=row["type"],
                    origin=origin,
                    before=before,
                    after=after,
                    detail=row.get("detail"),
                    recall=recall,
                    note=row.get("note"),
                    agent=row.get("agent"),
                    checked=row.get("checked"),
                    decision=row.get("decision"),
                    confidence=row.get("confidence"),
                    score=row.get("score"),
                    flows=flows,
                    header_ids=tuple(headers[cid]),
                )
        self.events = sorted(
            [*self.by_id.values(), *self._boundaries("item"), *self._boundaries("category")],
            key=lambda event: (event.year, event.kind, event.id or "", event.type),
        )

    def _endpoint(self, key: str, kind: Kind, position: int) -> Item | Category:
        if kind == "item":
            return self.cb.item(*self.index.observations[key][position])
        return self.cb.category(*self.index.group_observations[key][position])

    def _boundaries(self, kind: Kind):
        """Only true endpoints with a covered adjacent year can be unlinked events."""
        observations = self.index.observations if kind == "item" else self.index.group_observations
        for key, annual in observations.items():
            first, last = annual[0][0], annual[-1][0]
            if first - 1 in self.cb.years and key not in self.index.incoming:
                yield Change(
                    None,
                    first,
                    kind,
                    "introduced",
                    "observation",
                    Collection(()),
                    Collection([self._endpoint(key, kind, 0)]),
                )
            if last + 1 in self.cb.years and key not in self.index.outgoing:
                yield Change(
                    None,
                    last + 1,
                    kind,
                    "discontinued",
                    "observation",
                    Collection([self._endpoint(key, kind, -1)]),
                    Collection(()),
                )

    def adjacent(self, entry: Item | Category, step: int, change: bool) -> Collection:
        """Move one survey year, or to the nearest recorded transition on this segment."""
        year = entry.year
        if isinstance(entry, Item):
            key = entry._row["series_id"]
            annual = self.index.observations[key]
            lookup = self.cb.item
        else:
            if entry.classification != "questionnaire":
                return Collection(())
            key = self.index.group_ids[year, entry.code]
            annual = self.index.group_observations[key]
            lookup = self.cb.category
        edge = annual[-1 if step == 1 else 0][0]
        if not change and year != edge:
            target = (year + step, entry.code)
            return Collection([lookup(*target)] if target in annual else [])

        adjacent = {}
        for event in self.transitions(key, step):
            for participant in event.after if step == 1 else event.before:
                if change or participant.year == year + step:
                    adjacent[participant] = None
        return Collection(adjacent)

    def transitions(self, key: str, step: int) -> list[Change]:
        """Prefer header decisions to incidental flows in both navigation and history."""
        links = self.index.outgoing if step == 1 else self.index.incoming
        events = [self.by_id[cid] for cid in links.get(key, ())]
        return [event for event in events if event.origin == "decision"] or events
