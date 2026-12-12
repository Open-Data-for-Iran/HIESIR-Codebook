"""The hand decisions on single rows: the last step of the label as intended.

A label one year prints without a comma or a bracket that every other year
has (``طالبی گرمک، دستنبو`` / ``طالبی، گرمک، دستنبو``) is no typo a word list
can fix, and no rule can settle it, since only the meaning says which side is
right (``سیب‌زمینی ترشی`` is one vegetable, ``طالبی، گرمک`` are two fruits).
``curated/2_corrected/labels.csv`` decides these, one row each, and
:func:`apply_labels` applies them right after the typos, before the steps
that normalize: the label they leave is the ``intended`` column of the
corrected questionnaires.  A row names only the stretch it changes, as the
label reads at that point (written as printed, the typos fixed):
``طالبی گرمک`` -> ``طالبی، گرمک``.

Columns of ``labels.csv``:

========== ===================================================================
years      empty for all years, else years and ranges: ``1386``,
           ``1383-1385``, ``1383-1385 1390``
code       the item's expenditure code, or the header's code as in the CSV
           (``095 A``)
find       the stretch of the label to change; it must occur exactly once in
           the label of the row, in each of the years
replace    what it should be
reason     why
========== ===================================================================

A row whose ``find`` no longer occurs in some year (the print, the misreads
or the typos changed) stops the build: a row here must say exactly where it
acts.

Within each classification, no two normalized labels may differ only in writing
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
from ..classifications import LAST_OLD_SCHEME_YEAR
from ..utils import loose_key, parse_years

LABELS = CURATED_CORRECTED / "labels.csv"
COLUMNS = ["years", "code", "find", "replace", "reason"]


@dataclass(frozen=True)
class LabelFix:
    years: frozenset[int] | None  # None: every year
    code: str
    find: str
    replace: str
    reason: str


def read_labels(path: Path = LABELS) -> list[LabelFix]:
    """``labels.csv``, in file order (none when the file is not there); every
    row needs ``code``, ``find`` and ``reason``."""
    if not path.exists():
        return []
    out = [
        LabelFix(parse_years(r["years"]), r["code"].strip(), r["find"], r["replace"], r["reason"])
        for r in csv_io.read_frame(path).iter_rows(named=True)
    ]
    for fx in out:
        if not fx.code or not fx.find or not fx.reason.strip():
            raise ValueError(f"{path}: every row needs code, find and reason ({fx.code} {fx.find})")
    return out


def apply_labels(
    df: pl.DataFrame,
    fixes: list[LabelFix],
    column: str,
    hits: list[int] | None = None,
    out: str = "intended",
) -> pl.DataFrame:
    """``df`` with an ``out`` column: ``column`` with the fixes applied, in
    order, each replacing its ``find`` with its ``replace`` in the label of
    the row of its code, in each of its years (and of the years of ``df``).
    The find must occur once in that label, and every one of those years
    must have such a row; how many rows each fix changed is added to ``hits``."""
    df = df.with_columns(pl.col(column).alias(out))
    code = pl.when(pl.col("kind") == "item").then("expenditure_code").otherwise("code")
    present = set(df["year"].unique())
    for fx in fixes:
        mine = code == fx.code
        if fx.years is not None:
            mine &= pl.col("year").is_in(sorted(fx.years))
        found = df.select(
            (mine & pl.col(out).str.contains(fx.find, literal=True)).alias("hit"),
            pl.col(out).str.count_matches(fx.find, literal=True).alias("n"),
            "year",
        )
        mask = found["hit"]
        twice = found.filter(mask & (pl.col("n") != 1))
        missed = (present if fx.years is None else fx.years & present) - set(found.filter(mask)["year"])
        if twice.height or (fx.years is not None and missed):
            raise ValueError(
                f"labels.csv: {fx.code} {fx.find!r} -> {fx.replace!r}: "
                + (
                    f"occurs {twice['n'][0]} times in the label"
                    if twice.height
                    else f"not found in {sorted(missed)}"
                )
            )
        if hits is not None:
            hits.append(int(mask.sum()))
        fixed = pl.col(out).str.replace(fx.find, fx.replace, literal=True)
        df = df.with_columns(pl.when(mask).then(fixed).otherwise(pl.col(out)).alias(out))
    return df


def unsettled(labels: pl.Series) -> list[list[str]]:
    """The groups of labels that differ only in how they are written (one
    :func:`~hiesir_codebook.utils.loose_key`), each sorted."""
    groups: dict[str, list[str]] = {}
    for text in labels.unique().sort():
        if text:
            groups.setdefault(loose_key(text), []).append(text)
    return [g for g in groups.values() if len(g) > 1]


def unsettled_by_scheme(df: pl.DataFrame) -> list[list[str]]:
    """Compare punctuation within a classification, where labels share context."""
    return [
        group
        for _, rows in df.group_by(pl.col("year") <= LAST_OLD_SCHEME_YEAR, maintain_order=True)
        for group in unsettled(rows["label"])
    ]
