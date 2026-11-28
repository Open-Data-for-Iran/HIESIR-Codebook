"""The last label step: the hand decisions on single rows.

The label steps of :mod:`.correct` settle a word wherever it stands.  What
they leave is the odd row: a label one year prints without a comma or a
bracket that every other year has (``طالبی گرمک، دستنبو`` / ``طالبی، گرمک،
دستنبو``), which no rule can settle, since only the meaning says which side
is right (``سیب‌زمینی ترشی`` is one vegetable, ``طالبی، گرمک`` are two fruits).
``curated/2_corrected/labels.csv`` decides these, one row each, and
:func:`apply_labels` applies them after every other step: the ``label``
column of the traced table, the description of the corrected questionnaires.

Columns of ``labels.csv``:

========== ===================================================================
years      empty for all years, else years and ranges: ``1386``,
           ``1383-1385``, ``1383-1385 1390``
code       the item's expenditure code, or the header's code as in the CSV
           (``095 A``); empty: every row of those years with the label
find       the whole label, as the steps before leave it (the description
           the corrected questionnaire would have without this row)
replace    the label it should be
reason     why
========== ===================================================================

The corrected questionnaires keep the label as printed in ``printed``, so a
row here loses nothing.

After this step no two labels may differ only in how they are written
(:func:`unsettled`: the same :func:`~hiesir_codebook.utils.loose_key`, so
spacing, ZWNJs, punctuation, hamza and digits aside): the stages after this
one then meet one wording for one text.  ``correct`` lists the groups still
unsettled, and a test fails on any: each needs a rule, or a row here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl

from .. import CURATED_CORRECTED, csv_io
from ..utils import loose_key, parse_years

LABELS = CURATED_CORRECTED / "labels.csv"
COLUMNS = ["years", "code", "find", "replace", "reason"]


@dataclass(frozen=True)
class LabelFix:
    years: frozenset[int] | None  # None: every year
    code: str  # "" : any row
    find: str
    replace: str
    reason: str


def read_labels(path: Path = LABELS) -> list[LabelFix]:
    """``labels.csv``, in file order (none when the file is not there); every
    row needs ``find``, ``replace`` and ``reason``."""
    if not path.exists():
        return []
    out = [
        LabelFix(parse_years(r["years"]), r["code"].strip(), r["find"], r["replace"], r["reason"])
        for r in csv_io.read_frame(path).iter_rows(named=True)
    ]
    for fx in out:
        if not fx.find or not fx.replace or not fx.reason.strip():
            raise ValueError(f"{path}: every row needs find, replace and reason ({fx.find or fx.code})")
    return out


def apply_labels(
    df: pl.DataFrame, fixes: list[LabelFix], column: str, hits: list[int] | None = None
) -> pl.DataFrame:
    """``df`` with a ``label`` column: ``column`` with the fixes applied, in
    order, each to the rows of its years and code whose label is its ``find``.
    How many rows each fix changed is added to ``hits``."""
    df = df.with_columns(pl.col(column).alias("label"))
    for fx in fixes:
        match = pl.col("label") == fx.find
        if fx.years is not None:
            match &= pl.col("year").is_in(sorted(fx.years))
        if fx.code:
            match &= pl.when(pl.col("kind") == "item").then("expenditure_code").otherwise("code") == fx.code
        mask = df.select(match.alias("hit")).to_series()
        if hits is not None:
            hits.append(int(mask.sum()))
        df = df.with_columns(pl.when(mask).then(pl.lit(fx.replace)).otherwise("label").alias("label"))
    return df


def unsettled(labels: pl.Series) -> list[list[str]]:
    """The groups of labels that differ only in how they are written (one
    :func:`~hiesir_codebook.utils.loose_key`), each sorted."""
    groups: dict[str, list[str]] = {}
    for text in labels.unique().sort():
        if text:
            groups.setdefault(loose_key(text), []).append(text)
    return [g for g in groups.values() if len(g) > 1]
