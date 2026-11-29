"""The last label step: one wording for an item whose labels say the same.

Some items are printed with labels that read differently but cover the same
thing: a word that adds nothing (``خرید`` on a purchase, ``هزینه`` on an
expense, ``توسط خانوار``), a generic word (``انواع``), the same list in
another order, a clarification (``(فشار هوا)``).  No rule settles these, and
the form did choose its words, so they are decisions:
``curated/2_corrected/wordings.csv`` gives such an item one normalized label
in some years, the label of another year, and :func:`apply_wordings` applies
it after every other step.  The ``printed`` and ``intended`` columns keep
what each year's form says.

Columns of ``wordings.csv``:

========== ===================================================================
code       the item's expenditure code, or the header's code as in the CSV
years      the years whose normalized label is replaced: ``1383-1386``
like       the year whose normalized label they take (usually the latest
           wording)
reason     why the two wordings say the same thing
========== ===================================================================

Each of the years, and the ``like`` year, must print the item once; a row
that does not stops the build.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl

from .. import CURATED_CORRECTED, csv_io
from ..utils import parse_years

WORDINGS = CURATED_CORRECTED / "wordings.csv"
COLUMNS = ["code", "years", "like", "reason"]


@dataclass(frozen=True)
class Wording:
    code: str
    years: frozenset[int]
    like: int
    reason: str


def read_wordings(path: Path = WORDINGS) -> list[Wording]:
    """``wordings.csv``, in file order (none when the file is not there)."""
    if not path.exists():
        return []
    out = []
    for r in csv_io.read_frame(path).iter_rows(named=True):
        years = parse_years(r["years"])
        if not r["code"].strip() or not years or not r["like"].strip() or not r["reason"].strip():
            raise ValueError(
                f"{path}: every row needs code, years, like and reason ({r['code']} {r['years']})"
            )
        like = int(r["like"])
        if like in years:
            raise ValueError(f"{path}: {r['code']}: the like year {like} is one of its years")
        out.append(Wording(r["code"].strip(), years, like, r["reason"]))
    return out


def apply_wordings(
    df: pl.DataFrame, wordings: list[Wording], column: str = "label", hits: list[int] | None = None
) -> pl.DataFrame:
    """``df`` with ``column`` replaced, for each wording, by the ``like``
    year's label of the item in each of its years (those of ``df``); how many
    rows each changed is added to ``hits``."""
    code = pl.when(pl.col("kind") == "item").then("expenditure_code").otherwise("code")
    present = set(df["year"].unique())
    for w in wordings:
        mine = df.select((code == w.code).alias("m"), "year")
        if w.like not in present:
            if hits is not None:
                hits.append(0)
            continue
        source = df.filter(mine["m"] & (mine["year"] == w.like))
        years = sorted(w.years & present)
        counts = {y: int((mine["m"] & (mine["year"] == y)).sum()) for y in years}
        if source.height != 1 or any(n != 1 for n in counts.values()):
            raise ValueError(
                f"wordings.csv: {w.code}: the item must be printed once in {w.like} and in each of "
                f"{sorted(w.years)} (found {source.height} in {w.like}, {counts})"
            )
        label = source[column][0]
        mask = mine["m"] & mine["year"].is_in(years)
        if hits is not None:
            hits.append(int((mask & (df[column] != label)).sum()))
        df = df.with_columns(pl.when(mask).then(pl.lit(label)).otherwise(pl.col(column)).alias(column))
    return df
