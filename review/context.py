"""The tables a decision is judged against, and how a decision is named."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from hiesir_codebook import CURATED_GROUPS, CURATED_ITEMS, DATA_DIR, GROUPS, ITEMS, RESULTS, read_table
from hiesir_codebook.linking.compare import YEARS
from hiesir_codebook.usage import read_usage

# kind -> (curated file, output folder, the two key columns); the build's
# results and suggestions have the curated file's name
KINDS = {
    "items": (CURATED_ITEMS / "changes.csv", ITEMS, ("from_series", "to_series")),
    "groups": (CURATED_GROUPS / "header_changes.csv", GROUPS, ("from_group", "to_group")),
}


def span(r: dict[str, str]) -> str:
    """The years a series or group is printed in, first to last."""
    a, b = r["first_year"], r["last_year"]
    return a if a == b else f"{a}–{b}"


def key_of(row: dict[str, str], kind: str) -> str:
    """A decision's key as one string: the two sides, ``from -> to``, each
    side's ids sorted, so the order a file lists them in does not matter."""
    a, b = KINDS[kind][2]
    return f"{' '.join(sorted(row[a].split()))} -> {' '.join(sorted(row[b].split()))}"


class Context:
    """The tables a decision is judged against, read once from ``root``."""

    def __init__(self, root: Path = Path()) -> None:
        self.root = root

    @cached_property
    def usage(self) -> dict[int, dict[int, tuple[int | None, float | None]]]:
        """{year: {code: (households, share)}} for the codebook's years."""
        path = self.root / DATA_DIR / "code_usage.csv"
        out: dict[int, dict[int, tuple[int | None, float | None]]] = {}
        if not path.exists():
            return out
        for y, c, n, s in read_usage(path).iter_rows():
            if y in YEARS:
                out.setdefault(y, {})[c] = (n, s)
        return out

    @cached_property
    def series(self) -> dict[str, dict[str, str]]:
        return {r["series_id"]: r for r in read_table(self.root / ITEMS / "series.csv").iter_rows(named=True)}

    @cached_property
    def groups(self) -> dict[str, dict[str, str]]:
        return {r["group_id"]: r for r in read_table(self.root / GROUPS / "groups.csv").iter_rows(named=True)}

    @cached_property
    def alerts(self) -> dict[str, list[dict[str, str]]]:
        """series id -> the alerts of ``5_results/alerts.csv`` that name it."""
        path = self.root / RESULTS / "alerts.csv"
        out: dict[str, list[dict[str, str]]] = {}
        for r in read_table(path).iter_rows(named=True) if path.exists() else []:
            for x in r["series"].split():
                out.setdefault(x, []).append(r)
        return out

    @cached_property
    def flows(self) -> dict[str, list[dict[str, str]]]:
        """A header change's sides (``from -> to``, ids sorted) -> its flows
        in ``4_groups/header_change_flows.csv``."""
        path = self.root / GROUPS / "header_change_flows.csv"
        if not path.exists():
            return {}
        sides = {
            r["change_id"]: key_of(r, "groups")
            for r in read_table(self.root / GROUPS / "header_changes.csv").iter_rows(named=True)
        }
        out: dict[str, list[dict[str, str]]] = {}
        for r in read_table(path).iter_rows(named=True):
            out.setdefault(sides[r["change_id"]], []).append(r)
        return out

    @cached_property
    def items(self) -> dict[tuple[int, str], dict[str, str]]:
        """(year, expenditure code) -> its row in ``5_results/items.csv``."""
        return {
            (int(r["year"]), r["expenditure_code"]): r
            for r in read_table(self.root / RESULTS / "items.csv").iter_rows(named=True)
        }

    @cached_property
    def headers(self) -> dict[tuple[int, str], dict[str, str]]:
        """(year, group id) -> its row in ``5_results/headers.csv``."""
        return {
            (int(r["year"]), r["group_id"]): r
            for r in read_table(self.root / RESULTS / "headers.csv").iter_rows(named=True)
        }

    @cached_property
    def members(self) -> dict[str, dict[int, list[str]]]:
        """group id -> {year: the codes of the items under it}."""
        out: dict[str, dict[int, list[str]]] = {}
        for r in read_table(self.root / GROUPS / "members.csv").iter_rows(named=True):
            for lv in ("level_2", "level_3", "level_4"):
                if r[lv]:
                    out.setdefault(r[lv], {}).setdefault(int(r["year"]), []).append(r["expenditure_code"])
        return out

    @cached_property
    def item_links(self) -> tuple[dict[str, set[tuple[str, int]]], dict[str, set[tuple[str, int]]]]:
        """The item changes the build keeps, as links between series: each
        series -> {(series it goes on as, year)}, and each series ->
        {(series it comes from, year)}."""
        succ: dict[str, set[tuple[str, int]]] = {}
        pred: dict[str, set[tuple[str, int]]] = {}
        for r in read_table(self.root / ITEMS / "changes.csv").iter_rows(named=True):
            y = int(r["year"])
            for s in r["from_series"].split():
                for t in r["to_series"].split():
                    succ.setdefault(s, set()).add((t, y))
                    pred.setdefault(t, set()).add((s, y))
        return succ, pred

    def years_of(self, sid: str) -> list[int]:
        r = self.series[sid]
        missing = {int(y) for y in r["missing_years"].split()}
        return [y for y in YEARS if int(r["first_year"]) <= y <= int(r["last_year"]) and y not in missing]

    def group_years(self, gid: str) -> list[int]:
        return sorted(self.members.get(gid, {}))

    def group_before(self, a: list[str], year: int) -> int:
        """The last year the groups ``a`` are printed before ``year``."""
        ys = [y for g in a for y in self.group_years(g) if y < year]
        return max(ys) if ys else max((y for y in YEARS if y < year), default=year)

    def level(self, gid: str) -> int:
        return int(self.groups[gid]["level"])

    def share(self, y: int, code: str) -> float:
        return self.usage.get(y, {}).get(int(code), (None, None))[1] or 0.0
