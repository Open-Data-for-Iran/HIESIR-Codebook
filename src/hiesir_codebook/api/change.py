"""Annual participants in recorded changes and unlinked questionnaire boundaries."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .category import Category
from .collections import Collection
from .item import Item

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

    @property
    def _flow(self) -> Flow | None:
        """A calculated link can also appear as evidence for a header decision."""
        for header in self.header_ids:
            for flow in self.before[0]._cb.change(header).flows:
                if flow.change is self:
                    return flow
        return None

    def _repr_html_(self) -> str:
        from ..display.html import change_card

        return change_card(self)
