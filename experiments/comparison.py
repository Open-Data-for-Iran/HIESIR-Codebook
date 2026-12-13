"""Step 7 sensitivity study. Run from repo root with python experiments/comparison.py."""

import csv
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

ROOT = Path("output/5_results")


def rows(name):
    with (ROOT / f"{name}.csv").open(encoding="utf-8-sig") as stream:
        yield from csv.DictReader(stream)


fix = {(r["year"], r["raw_code"]): r["expenditure_code"] for r in rows("code_corrections")}
weights = {}
for r in rows("code_usage"):
    y, raw = r["year"], r["raw_code"]
    code = fix.get((y, raw), raw)
    if code and r["expenditure_share"]:
        key = int(y), int(code)
        weights[key] = weights.get(key, 0) + float(r["expenditure_share"])
assert min(weights.values()) >= 0

annual = defaultdict(dict)
groups = defaultdict(lambda: defaultdict(set))
for r in rows("items"):
    year, sid = int(r["year"]), r["series_id"]
    annual[year][sid] = r["expenditure_code"]
    for level in "234":
        if gid := r["group_l" + level]:
            groups[year][gid].add(sid)
events = defaultdict(list)
for r in rows("changes"):
    events[int(r["year"])].append((set(r["from_series"].split()), set(r["to_series"].split())))


def components(lo, hi):
    # A recorded aggregate must be selected in full or omitted. Unlinked
    # starts/ends invalidate their entire component for a continuous panel.
    parts = {s: {s} for y in range(lo, hi + 1) for s in annual[y]}
    blocked = set()
    for y in range(lo + 1, hi + 1):
        ends = annual[y - 1].keys() - annual[y].keys()
        starts = annual[y].keys() - annual[y - 1].keys()
        for left, right in events[y]:
            assert left <= ends and right <= starts
            ends -= left
            starts -= right
            merged = set().union(*(parts[s] for s in left | right))
            for s in merged:
                parts[s] = merged
        blocked.update(ends | starts)
    return parts, blocked


def study(ref, target):
    parts, blocked = components(*sorted((ref, target)))
    codes = annual[ref]
    blocks = {
        s: frozenset(parts[s].intersection(codes)) if parts[s].isdisjoint(blocked) else frozenset()
        for s in codes
    }
    w = {s: weights.get((ref, int(c))) for s, c in codes.items()}

    def show(items):
        return " ".join(sorted(codes[s] for s in items))

    def score(req, candidate):
        union = req | candidate
        if None in (w[s] for s in union):
            return None
        total = sum(w[s] for s in sorted(union))
        return sum(w[s] for s in sorted(req & candidate)) / total if total else None

    for name, req in [(c, {s}) for s, c in codes.items()] + list(groups[ref].items()):
        available = {blocks[s] for s in req if blocks[s]}
        full = set().union(*available)
        core = set().union(*(b for b in available if b <= req))
        optional = [b for b in available if not b <= req]
        status = (
            "none"
            if not full
            else "exact"
            if full == req
            else "expand"
            if req <= full
            else "restrict"
            if full <= req
            else "mixed"
        )
        winners = []
        best, delta, ties = "", "", 0
        if status == "exact":
            best, delta, ties = "exact", 0, 1
        elif full and score(req, full) is not None:
            candidates = []
            for mask in product([False, True], repeat=len(optional)):
                pick = core.union(*(b for b, keep in zip(optional, mask, strict=True) if keep))
                if pick:
                    value = score(req, pick)
                    if value is not None:
                        candidates.append((value, pick))
            if candidates:
                top = max(v for v, p in candidates)
                winners = [p for v, p in candidates if v == top]
                ties = len(winners)
                delta = 100 * (1 - top)
                best = " ".join(
                    sorted({"expand" if req <= p else "restrict" if p <= req else "mixed" for p in winners})
                )
        yield [
            ref,
            target,
            "category" if name.startswith("G-") else "item",
            name,
            status,
            show(req - full),
            show(full - req),
            bool(core),
            best,
            delta,
            ties,
            " | ".join(show(req - p) for p in winners),
            " | ".join(show(p - req) for p in winners),
        ]


if __name__ == "__main__":
    output = Path("reports/comparison.csv")
    output.parent.mkdir(exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "ref",
                "target",
                "kind",
                "name",
                "maximal",
                "maximal_dropped",
                "maximal_added",
                "subset",
                "best",
                "difference_pct",
                "ties",
                "best_dropped",
                "best_added",
            ]
        )
        for span in (1, 5, 10, 20):
            results = [
                row
                for y in range(1383, 1404 - span)
                for a, b in ((y, y + span), (y + span, y))
                for row in study(a, b)
            ]
            writer.writerows(results)
            for k in ("item", "category"):
                data = [r for r in results if r[2] == k]
                print(
                    span,
                    k,
                    len(data),
                    Counter(r[4] for r in data),
                    Counter(r[8] for r in data if r[4] not in ("none", "exact")),
                )
