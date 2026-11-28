"""The first thing the correction stage does: the label as the page prints it.

``output/1_extracted/`` holds each label as the PDF reader reads it, and the
reader sometimes gets the page wrong: the caption of an amount box printed in
the description cell joins the label (``... (رهنی) مبلغ رهن(ریال)``), a
printed bracket in a text array it cannot parse is lost, squeezed glyphs come
apart (``قابل‌حمل‌ب‌چه``).  ``curated/2_corrected/misreads.csv`` puts back what
the page shows, one row each, and :func:`apply_misreads` applies it before
anything else, so the ``printed`` column of the corrected questionnaires is the
label as printed.  A misspelling or a word cut at the cell edge that the page
really prints is not a misread: the label steps fix it (:mod:`.correct`).

Columns of ``misreads.csv``:

========== ===================================================================
years      empty for all years, else years and ranges: ``1386``,
           ``1383-1385``, ``1383-1385 1390``
code       the item's expenditure code, or the header's code as in the CSV
           (``095 A``)
find       the stretch of the label as read; it must occur exactly once in
           the label of one row of each of the years
replace    what the page prints there (empty: the stretch goes)
kind       ``caption``: text of another box read into the label;
           ``lost_mark``: a printed mark the reader leaves out;
           ``split_glyphs``: the letters of a word read apart
reason     what the page shows, with the page number
========== ===================================================================

A row that no longer matches (the extraction changed, or the row is wrong)
stops the build, as a row of ``corrections.csv`` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl

from .. import CURATED_CORRECTED, csv_io
from ..utils import collapse_whitespace, parse_years

MISREADS = CURATED_CORRECTED / "misreads.csv"
COLUMNS = ["years", "code", "find", "replace", "kind", "reason"]
KINDS = ("caption", "lost_mark", "split_glyphs")


@dataclass(frozen=True)
class Misread:
    years: frozenset[int] | None  # None: every year
    code: str
    find: str
    replace: str
    kind: str
    reason: str


def read_misreads(path: Path = MISREADS) -> list[Misread]:
    """``misreads.csv``, in file order (none when the file is not there)."""
    if not path.exists():
        return []
    out = [
        Misread(parse_years(r["years"]), r["code"].strip(), r["find"], r["replace"], r["kind"], r["reason"])
        for r in csv_io.read_frame(path).iter_rows(named=True)
    ]
    for m in out:
        if not m.code or not m.find or not m.reason.strip():
            raise ValueError(f"{path}: every row needs code, find and reason ({m.code} {m.find})")
        if m.kind not in KINDS:
            raise ValueError(
                f"{path}: unknown kind {m.kind!r} ({m.code} {m.find}); one of {', '.join(KINDS)}"
            )
    return out


def _key() -> pl.Expr:
    """The code a row is known by: an item's expenditure code, a header's code."""
    return pl.when(pl.col("kind") == "item").then(pl.col("expenditure_code")).otherwise(pl.col("code"))


def apply_misreads(year: int, rows: pl.DataFrame, misreads: list[Misread]) -> pl.DataFrame:
    """One questionnaire as read, with that year's misreads put right, in
    order: ``find`` replaced by ``replace`` in the description of the row of
    ``code``, then the spaces tidied.  Each misread of the year must match one
    row, where ``find`` occurs once."""
    for m in misreads:
        if m.years is not None and year not in m.years:
            continue
        found = rows.select(
            ((_key() == m.code) & pl.col("description").str.contains(m.find, literal=True)).alias("hit"),
            pl.col("description").str.count_matches(m.find, literal=True).alias("n"),
        )
        hit = found["hit"]
        if hit.sum() != 1 or found.filter(hit)["n"][0] != 1:
            raise ValueError(
                f"misreads.csv: {year} {m.code} {m.find!r} matches {int(hit.sum())} rows, expected one row "
                "where it occurs once (stale: the extraction changed, or the row is wrong)"
            )
        fixed = collapse_whitespace(rows.filter(hit)["description"][0].replace(m.find, m.replace, 1))
        rows = rows.with_columns(
            pl.when(hit).then(pl.lit(fixed)).otherwise("description").alias("description")
        )
    return rows
