"""Bundles: sets of series whose total is comparable across their years.

A user who wants an item's time series gets a bundle.  Bundles are built from
the series and the changes alone; nothing is decided here.

* A change with one series on each side (a label, code or recall period
  changed) carries the item on: the two series are in the same bundle, one
  after the other.  Series joined this way, or a series with no such change,
  are a bundle of **level** 1, one code a year.
* A change with several series on a side (a merge, split or regroup) makes a
  bundle one level up, holding the bundles on its two sides: comparable only
  as their total.  Same-year changes that touch a common bundle make one
  bundle.  Bundles are built in time order, so a later change that touches an
  earlier bundle takes it in whole, and bundles nest.

Every series is in one bundle of level 1; a bundle with no ``parent`` is as
far as the changes reach.  ``width`` is the most series a bundle holds in one
year: 1 means follow one code, more means add the codes up.  For a time series
over some years, take the series' level 1 bundle, or the first bundle up whose
years the changes inside cover.

Three tables: ``bundles.csv`` (one row per bundle), ``bundle_series.csv``
(every series in each bundle, those of the bundles inside it included) and
``bundle_years.csv`` (each bundle's series and codes in each year: the codes
to add up).
"""

from __future__ import annotations

from collections import defaultdict

COLUMNS = ["bundle_id", "parent", "level", "width", "first_year", "last_year", "year", "changes", "series"]
SERIES_COLUMNS = ["bundle_id", "series_id"]
YEAR_COLUMNS = ["bundle_id", "year", "series", "codes"]


class _Sets:
    """Union-find over hashable keys."""

    def __init__(self) -> None:
        self.parent: dict = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a, b) -> None:
        self.parent[self.find(b)] = self.find(a)


def build(
    series_years: dict[str, list[int]], code: dict[str, str], changes: list[dict]
) -> tuple[list[dict], list[dict], list[dict]]:
    """bundles.csv, bundle_series.csv and bundle_years.csv.

    Parameters
    ----------
    series_years
        The years of each series.
    code
        The code of each series.
    changes
        The rows of changes.csv (``change_id``, ``year``, ``from_series``,
        ``to_series``).
    """
    sides = {c["change_id"]: (c["from_series"].split(), c["to_series"].split()) for c in changes}
    year_of = {c["change_id"]: int(c["year"]) for c in changes}
    unknown = sorted({x for a, b in sides.values() for x in a + b} - series_years.keys())
    if unknown:
        raise ValueError(f"changes name series that do not exist: {' '.join(unknown)}")

    # level 1: series carried on one to one
    chain = _Sets()
    for sid in series_years:
        chain.find(sid)
    one_to_one = defaultdict(list)
    for cid, (a, b) in sides.items():
        if len(a) == len(b) == 1:
            chain.join(a[0], b[0])
            one_to_one[a[0]].append(cid)
    nodes: list[dict] = []
    bottom: dict[str, int] = {}  # chain root -> node
    for sid in sorted(series_years):
        root = chain.find(sid)
        if root not in bottom:
            bottom[root] = len(nodes)
            nodes.append({"level": 1, "year": "", "changes": [], "series": set(), "children": []})
        node = nodes[bottom[root]]
        node["series"].add(sid)
        node["changes"] += one_to_one[sid]

    # higher levels: the changes that widen, in time order
    top = {n: n for n in range(len(nodes))}  # level 1 node -> the highest node holding it
    widening = defaultdict(list)
    for cid, (a, b) in sides.items():
        if not len(a) == len(b) == 1:
            widening[year_of[cid]].append(cid)
    for year in sorted(widening):
        same_year = _Sets()
        touched = {}
        for cid in sorted(widening[year]):
            below = sorted({bottom[chain.find(x)] for x in sides[cid][0] + sides[cid][1]})
            touched[cid] = below
            for n in below:
                same_year.join(("change", cid), ("node", n))
        made = defaultdict(list)
        for cid in sorted(widening[year]):
            made[same_year.find(("change", cid))].append(cid)
        for cids in made.values():
            children = sorted({top[n] for cid in cids for n in touched[cid]})
            node = {
                "level": 1 + max(nodes[k]["level"] for k in children),
                "year": str(year),
                "changes": cids,
                "series": set().union(*(nodes[k]["series"] for k in children)),
                "children": children,
            }
            nodes.append(node)
            new = len(nodes) - 1
            for k in children:
                nodes[k]["parent"] = new
            for n, t in top.items():
                if t in children:
                    top[n] = new

    # ids in order of the first year and series, a bundle after those inside it
    def key(n: int) -> tuple:
        first = min((series_years[s][0], code[s], s) for s in nodes[n]["series"])
        return first, nodes[n]["level"]

    order = sorted(range(len(nodes)), key=key)
    ident = {n: f"B{i:04d}" for i, n in enumerate(order, 1)}

    rows, members, by_year = [], [], []
    for n in order:
        node, bid = nodes[n], ident[n]
        alive = defaultdict(list)
        for s in sorted(node["series"]):
            for y in series_years[s]:
                alive[y].append(s)
        rows.append(
            {
                "bundle_id": bid,
                "parent": ident[node["parent"]] if "parent" in node else "",
                "level": str(node["level"]),
                "width": str(max(len(v) for v in alive.values())),
                "first_year": str(min(alive)),
                "last_year": str(max(alive)),
                "year": node["year"],
                "changes": " ".join(sorted(node["changes"])),
                "series": str(len(node["series"])),
            }
        )
        members += [{"bundle_id": bid, "series_id": s} for s in sorted(node["series"])]
        by_year += [
            {
                "bundle_id": bid,
                "year": str(y),
                "series": " ".join(alive[y]),
                "codes": " ".join(code[s] for s in alive[y]),
            }
            for y in sorted(alive)
        ]
    return rows, members, by_year
