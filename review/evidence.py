"""What the items around a decision say about it."""

from __future__ import annotations

from .context import Context


def group_evidence(context: Context, a: list[str], b: list[str], year: int, before: int) -> dict:
    """How much of the groups ``a`` (in ``before``) goes on under the
    groups ``b`` (in ``year``), and how much of ``b`` comes from ``a``:
    the expenditure share of the items carried, each side in its own
    year (by the number of items when no share is known).  An item is
    carried when its series is on both sides, or goes on through an item
    change from the one to the other.  A header change is one line going
    on, so one side at least should be mostly the other: a part split
    off is all of the after side, a part merged in all of the before
    side.  The verdict is on the larger of the two: fits from 0.8,
    partly from 0.4, else does not fit.

    Also, per item, where it goes (an item of ``a``) or comes from (of
    ``b``): ``carried``, the header code it moved to or from, ``ends`` or
    ``new``; and for an item carried, the header(s) of the other side it
    goes to or comes from (``part_from``, ``part_to``)."""
    succ, pred = context.item_links
    level = context.level(a[0]) if a else 2
    src = {
        c: context.items[(before, c)]["series_id"]
        for g in a
        for c in context.members.get(g, {}).get(before, [])
    }
    dst = {
        c: context.items[(year, c)]["series_id"] for g in b for c in context.members.get(g, {}).get(year, [])
    }
    src_s, dst_s = set(src.values()), set(dst.values())
    code_at = {(y, r["series_id"]): c for (y, c), r in context.items.items() if y in (before, year)}

    def forward(s: str) -> set[str]:
        out = {s} if (year, s) in code_at else set()
        return out | {t for t, y in succ.get(s, ()) if before < y <= year}

    def backward(t: str) -> set[str]:
        out = {t} if (before, t) in code_at else set()
        return out | {s for s, y in pred.get(t, ()) if before < y <= year}

    def header(y: int, s: str) -> str:
        r = context.items.get((y, code_at.get((y, s), "")))
        gid = r.get(f"group_l{level}") if r else None
        return context.groups[gid]["code"] if gid in context.groups else ""

    fate_src, fate_dst = {}, {}
    part_src: dict[str, list[str]] = {}
    part_dst: dict[str, list[str]] = {}
    for c, s in src.items():
        nxt = forward(s)
        if nxt & dst_s:
            fate_src[c] = "carried"
            part_src[c] = sorted({header(year, t) for t in nxt & dst_s} - {""})
        else:
            where = sorted({header(year, t) for t in nxt} - {""})
            fate_src[c] = ("→ " + ", ".join(where)) if where else "ends"
    for c, t in dst.items():
        prv = backward(t)
        if prv & src_s:
            fate_dst[c] = "carried"
            part_dst[c] = sorted({header(before, s) for s in prv & src_s} - {""})
        else:
            where = sorted({header(before, s) for s in prv} - {""})
            fate_dst[c] = ("← " + ", ".join(where)) if where else "new"

    def cover(codes: dict[str, str], fate: dict[str, str], y: int) -> float | None:
        if not codes:
            return None
        total = sum(context.share(y, c) for c in codes)
        if total > 0:
            return sum(context.share(y, c) for c in codes if fate[c] == "carried") / total
        return sum(fate[c] == "carried" for c in codes) / len(codes)

    cf, ct = cover(src, fate_src, before), cover(dst, fate_dst, year)
    if cf is None or ct is None:
        verdict, best = "no data", None
    else:
        best = max(cf, ct)
        verdict = "fits" if best >= 0.8 else "partly" if best >= 0.4 else "does not fit"
    pct = lambda v: "–" if v is None else f"{round(100 * v)}%"  # noqa: E731
    return {
        "verdict": verdict,
        "ratio": None if best is None else round(best, 2),
        "from_cover": None if cf is None else round(cf, 3),
        "to_cover": None if ct is None else round(ct, 3),
        "text": f"{pct(cf)} goes on · {pct(ct)} came from it",
        "fate_from": fate_src,
        "fate_to": fate_dst,
        "part_from": part_src,
        "part_to": part_dst,
    }


def recall_peers(context: Context, mine: set[int], year: int, before: int) -> list[dict]:
    """The other codes of the code groups of ``mine`` (code without its
    last two digits) whose recall period changed in ``year`` too, each
    with its households and share in ``year`` over ``before``: how the
    items next to it took the new period. Households move with how often
    an item is bought (x1 every month, up to x12 once a year); shares are
    yearly, so they hold where the item stayed the same."""
    prefixes = {c // 100 for c in mine}

    def ratio(c: int, i: int) -> float | None:
        a = context.usage.get(before, {}).get(c, (None, None))[i]
        b = context.usage.get(year, {}).get(c, (None, None))[i]
        return round(b / a, 2) if a and b is not None else None

    out = []
    for (y, code), r in sorted(context.items.items()):
        c = int(code)
        if y != year or c // 100 not in prefixes or c in mine:
            continue
        prev = context.items.get((before, code))
        if not prev:
            continue
        ra = context.series[prev["series_id"]].get("recall_period", "")
        rb = context.series[r["series_id"]].get("recall_period", "")
        if ra and rb and ra != rb:
            out.append(
                {"code": code, "label": r["label_fa"], "households": ratio(c, 0), "share": ratio(c, 1)}
            )
    return out
