"""Resolve annual change participants and navigate recorded transitions."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from ..api.category import Category
from ..api.change import Change, Flow, Kind
from ..api.collections import Collection
from ..api.item import Item
from ..classifications import same_scheme

if TYPE_CHECKING:
    from ..api.codebook import Codebook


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

        self._by_entry = defaultdict(list)
        for event in self.events:
            for entry in (*event.before, *event.after):
                self._by_entry[entry].append(event)

    def touching(self, entries, start: int, end: int) -> set[Change]:
        """Include complete events touching the selection without following other participants."""
        return {c for entry in entries for c in self._by_entry.get(entry, ()) if start < c.year <= end}

    def _endpoint(self, key: str, kind: Kind, position: int) -> Item | Category:
        if kind == "item":
            return self.cb.item(*self.index.observations[key][position])
        return self.cb.category(*self.index.group_observations[key][position])

    def _boundaries(self, kind: Kind):
        """Only true endpoints with a covered adjacent year can be unlinked events."""
        observations = self.index.observations if kind == "item" else self.index.group_observations
        starts = {annual[0]: key for key, annual in observations.items() if key not in self.index.incoming}
        stops = {
            (annual[-1][0] + 1, annual[-1][1]): key
            for key, annual in observations.items()
            if key not in self.index.outgoing
        }
        for year, code in sorted(starts.keys() | stops.keys()):
            if year - 1 not in self.cb.years or year not in self.cb.years or not same_scheme(year - 1, year):
                continue
            old, new = stops.get((year, code)), starts.get((year, code))
            before = Collection([self._endpoint(old, kind, -1)] if old else [])
            after = Collection([self._endpoint(new, kind, 0)] if new else [])
            # Two independent endpoints can share a printed code. Keep them disconnected.
            note = None
            if kind == "item" and old and new:
                note = f"Code {code} reused for a different item · {before[0].label} → {after[0].label}"
            if old:
                yield Change(
                    None, year, kind, "discontinued", "observation", before, Collection(()), note=note
                )
            if new:
                yield Change(None, year, kind, "introduced", "observation", Collection(()), after, note=note)

    def segment(self, entry: Item | Category):
        """Resolve the same questionnaire segment for navigation and history."""
        if isinstance(entry, Item):
            return entry._row["series_id"], self.index.observations, self.cb.item
        return self.index.group_ids[entry.year, entry.code], self.index.group_observations, self.cb.category

    def adjacent(self, entry: Item | Category, step: int, change: bool) -> Collection:
        """Move one survey year or to a recorded transition, possibly across a recode."""
        if isinstance(entry, Category) and entry.classification != "questionnaire":
            return Collection(())
        year = entry.year
        key, observations, lookup = self.segment(entry)
        annual = observations[key]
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
