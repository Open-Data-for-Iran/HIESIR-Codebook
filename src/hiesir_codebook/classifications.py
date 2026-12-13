"""Annual membership in questionnaire and researcher-defined classifications.

The item universe is explicit. A narrow research selection can leave items
unassigned. Only full assignments contribute codes to an aggregate.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from . import RESULTS, read_table

LAST_OLD_SCHEME_YEAR = 1382


def same_scheme(a: int, b: int) -> bool:
    """Only use automatic links within one questionnaire classification."""
    return (a <= LAST_OLD_SCHEME_YEAR) == (b <= LAST_OLD_SCHEME_YEAR)


Status = Literal["full", "partial", "unknown"]


def check_status(status: Status) -> None:
    if status not in ("full", "partial", "unknown"):
        raise ValueError(f"unknown assignment status: {status}")


@dataclass(frozen=True)
class CategoryDefinition:
    """A definition reusable across years within one classification."""

    code: str
    label_en: str
    label_fa: str
    parent: str | None = None


Category = CategoryDefinition  # Previous name for reusable definitions.


@dataclass(frozen=True)
class Assignment:
    """One annual item and its relationship to a category."""

    item: str
    category: str
    status: Status = "full"


class Classification:
    """One year's assignments. The same item can occur in independent schemes."""

    def __init__(
        self,
        name: str,
        year: int,
        *,
        universe: Iterable[str],
        categories: Iterable[CategoryDefinition],
        assignments: Iterable[Assignment],
        exclusive: bool = True,
    ):
        if not name.strip():
            raise ValueError("classification needs a name")
        self.name = name
        self.year = year
        self.exclusive = exclusive
        self.universe = frozenset(universe)
        definitions = {}
        for category in categories:
            if not category.code.strip() or category.code in definitions:
                raise ValueError(f"empty or duplicate category: {category.code!r}")
            definitions[category.code] = category
        self.categories = MappingProxyType(definitions)
        self.hierarchical = any(c.parent is not None for c in definitions.values())
        paths = {code: self._path(code) for code in definitions}

        by_item: dict[str, dict[str, Status]] = defaultdict(dict)
        for row in assignments:
            if row.item not in self.universe:
                raise ValueError(f"{year}: unknown item {row.item}")
            if row.category not in definitions:
                raise ValueError(f"{year}: unknown category {row.category}")
            check_status(row.status)
            direct = by_item[row.item]
            if row.category in direct:
                raise ValueError(f"duplicate assignment: {row.item} in {row.category}")
            direct[row.category] = row.status

        self._members: dict[str, dict[str, Status]] = {code: {} for code in definitions}
        self._paths = paths
        self._children: dict[str, list[str]] = defaultdict(list)
        for code, definition in definitions.items():
            if definition.parent is not None:
                self._children[definition.parent].append(code)
        for item, direct in by_item.items():
            full = {code for code, status in direct.items() if status == "full"}
            if exclusive and len(full) > 1:
                raise ValueError(f"{year}: multiple full assignments for {item} in {name}")
            for code, status in direct.items():
                path = paths[code]
                if direct.keys() & set(path[:-1]):
                    raise ValueError(f"{item}: assign the most specific category only, near {code}")
                if exclusive and full and status == "partial":
                    raise ValueError(f"{year}: conflicting full and partial assignments for {item}")
                for ancestor in path:
                    # Two partial claims never prove full coverage of their parent.
                    members = self._members[ancestor]
                    if item not in members or status == "full" or members[item] == "unknown":
                        members[item] = status

        self.unassigned = self.universe.difference(by_item)
        self.unresolved = frozenset(item for item, rows in by_item.items() if "full" not in rows.values())
        self.exhaustive = not self.unassigned and not self.unresolved
        self._memberships: dict[str, dict[str, Status]] = defaultdict(dict)
        for code in sorted(paths, key=lambda c: (len(paths[c]), c)):
            for item, status in self._members[code].items():
                self._memberships[item][code] = status

    def _path(self, code: str) -> tuple[str, ...]:
        path = []
        current: str | None = code
        while current is not None:
            if current in path:
                raise ValueError(f"category parent cycle at {current}")
            if current not in self.categories:
                raise ValueError(f"{code}: unknown parent {current}")
            path.append(current)
            current = self.categories[current].parent
        return tuple(reversed(path))

    def membership(self, category: str) -> Mapping[str, Status]:
        """Read-only item statuses, including inherited assignments."""
        return MappingProxyType(self._members[category])

    def codes(self, category: str, *, status: Status = "full") -> tuple[str, ...]:
        """Unique item codes including descendants, filtered by membership status."""
        check_status(status)
        return tuple(sorted(item for item, value in self._members[category].items() if value == status))

    def path(self, code: str) -> tuple[str, ...]:
        """Ordered category codes from root through the selected category."""
        return self._paths[code]

    def children(self, code: str) -> tuple[str, ...]:
        if code not in self.categories:
            raise KeyError(code)
        return tuple(sorted(self._children.get(code, ())))

    def categories_for(self, item: str, *, status: Status = "full") -> tuple[str, ...]:
        """All categories at the requested status, parents first."""
        check_status(status)
        if item not in self.universe:
            raise KeyError(item)
        return tuple(code for code, value in self._memberships.get(item, {}).items() if value == status)


def questionnaire(year: int, results: Path = RESULTS) -> Classification:
    """Read actual annual paths. A historical group's parent can vary by year."""
    groups = {row["group_id"]: row for row in read_table(results / "groups.csv").iter_rows(named=True)}
    items = read_table(results / "items.csv").filter(year=str(year))
    return questionnaire_from_rows(year, items.iter_rows(named=True), groups)


def questionnaire_from_rows(year: int, rows: Iterable[dict], groups: dict[str, dict]) -> Classification:
    """Build from one year's observations and the historical header lookup."""
    categories: dict[str, CategoryDefinition] = {}
    assignments = []
    for row in rows:
        item = row["expenditure_code"]
        parent = None
        for level in (2, 3, 4):
            group_id = row[f"group_l{level}"]
            if not group_id and level == 4:
                break
            group = groups.get(group_id)
            if not group or int(group["level"]) != level:
                raise ValueError(f"items.csv: {year} {item}: invalid group_l{level} {group_id!r}")
            category = CategoryDefinition(group["code"], group["label_en"], group["label_fa"], parent)
            if categories.setdefault(category.code, category) != category:
                raise ValueError(f"{year}: ambiguous questionnaire category {category.code}")
            parent = category.code
        assignments.append(Assignment(item, parent))
    if not assignments:
        raise ValueError(f"no questionnaire items for {year}")
    return Classification(
        "questionnaire",
        year,
        universe=(a.item for a in assignments),
        categories=categories.values(),
        assignments=assignments,
    )
