"""Searching the questionnaires, items and group headers, as printed."""

from __future__ import annotations

import re

import polars as pl

from hiesir_codebook.linking.compare import YEARS
from hiesir_codebook.utils import loose_key

from .context import Context


def search(
    context: Context, query: str, years: tuple[int, int] | None = None, headers: bool = True
) -> pl.DataFrame:
    """The rows of the questionnaires that match ``query``, items and
    (with ``headers``) the group headers, one row per year as printed,
    by code and year.  Each word of ``query`` must match: a number the
    start of the code (``0631``), any other word a part of the Persian
    label (spaces, ZWNJ and letter forms ignored, as :func:`loose_key`)
    or the start of a word of the English one.  ``years``: first and last year kept."""
    words = query.split()
    if not words:
        return pl.DataFrame()
    nums = [w for w in words if w.isdigit()]
    keys = [loose_key(w) for w in words if not w.isdigit()]
    # an English word matches the start of a word: "car" not in "macaroni"
    starts = [re.compile(rf"\b{re.escape(w)}", re.IGNORECASE) for w in words if not w.isdigit()]

    def hit(code: str, fa: str, en: str) -> bool:
        if any(not code.startswith(n) for n in nums):
            return False
        kf = loose_key(fa)
        return all((k and k in kf) or e.search(en) for k, e in zip(keys, starts, strict=True))

    def label(gid: str, y: int) -> str:
        r = context.headers.get((y, gid))
        return r["label_fa"] if r else ""

    lo, hi = years or (min(YEARS), max(YEARS))
    out = []
    for (y, code), r in context.items.items():
        if lo <= y <= hi and hit(code, r["label_fa"], r.get("label_en", "")):
            s = context.series.get(r["series_id"], {})
            out.append(
                {
                    "kind": "item",
                    "year": y,
                    "code": code,
                    "label": r["label_fa"],
                    "label_en": r.get("label_en", ""),
                    "under": label(r["group_l4"] or r["group_l3"], y),
                    "recall": s.get("recall_period", ""),
                    "id": r["series_id"],
                }
            )
    if headers:
        for (y, gid), r in context.headers.items():
            if lo <= y <= hi and hit(r["code"], r["label_fa"], ""):
                out.append(
                    {
                        "kind": f"header (level {r['level']})",
                        "year": y,
                        "code": r["code"],
                        "label": r["label_fa"],
                        "label_en": "",
                        "under": "",
                        "recall": "",
                        "id": gid,
                    }
                )
    if not out:
        return pl.DataFrame()
    return pl.DataFrame(out).sort(["code", "year", "kind"])


def collapse(found: pl.DataFrame) -> pl.DataFrame:
    """The rows of :func:`search` that are printed alike (same code,
    label, header above and recall period) as one, with the years they
    are printed in (``1384–1395, 1397``), the first and the last."""
    if not found.height:
        return found
    keys = ["kind", "code", "label", "under", "recall", "label_en", "id"]

    def spans(ys: list[int]) -> str:
        ys, out, start = sorted(ys), [], None
        for i, y in enumerate(ys):
            start = y if start is None else start
            nxt = ys[i + 1] if i + 1 < len(ys) else None
            # the codebook's years: consecutive when no year of it lies between
            if nxt is None or any(start <= v and y < v < nxt for v in YEARS):
                out.append(str(start) if start == y else f"{start}–{y}")
                start = None
        return ", ".join(out)

    return (
        found.group_by(keys, maintain_order=True)
        .agg(pl.col("year").alias("years_list"), first=pl.col("year").min(), last=pl.col("year").max())
        .with_columns(years=pl.col("years_list").map_elements(spans, return_dtype=pl.String))
        .drop("years_list")
        .sort(["code", "first", "kind"])
    )
