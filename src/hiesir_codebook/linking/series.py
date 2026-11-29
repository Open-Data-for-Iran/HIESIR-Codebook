"""Matching, stage 1: series.

A *series* is one expenditure code with one label, followed through the
corrected questionnaires (``output/2_corrected/``) for as long as both stay
the same.  The label compared is the normalized one (``description``), and
labels count as the same when they differ only in spacing, ZWNJ,
punctuation, hamza or digit style (``same`` in
:func:`hiesir_codebook.linking.compare.compare`).

A series ends when its code disappears for more than ``MAX_GAP``
questionnaires in a row, when its label or its code changes in any other
way, or when the recall period of its section changes (the last month, the
last 12 months: households that report an item over a year are many more
than over a month, so the counts are not comparable); what follows is a new
series.  So every series has exactly one code, one text and one recall
period, and every item of every year belongs to exactly one series.  A
section that prints no recall period (education, from 1384) changes none.  That
needs each code printed once a year, which the structure check of
``output/2_corrected/`` guarantees; a code printed twice is an error.

How series relate to each other (a broadened label, a new code, a merge) is
the job of the next stage, :mod:`hiesir_codebook.linking.changes`.

Normalization decides what counts as the same label; every fold that is not
a matter of writing is an explicit row of ``curated/2_corrected/``
(``wordings.csv``, ``writing.csv``).

Output (``output/3_items/``): ``series.csv``, one row per series.  A
series' id is ``S-``, its code and its first year: ``S-011111-1383``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .. import CORRECTED, ITEMS, csv_io
from .compare import MAX_GAP, YEARS, Item, load_year, relate


@dataclass
class Series:
    id: str
    section: int
    code: str
    text: str
    years: list[int] = field(default_factory=list)
    recall: str = ""  # month, 12_months, or "" (its sections print none)


def build_series(items_by_year: dict[int, list[Item]], max_gap: int = MAX_GAP) -> list[Series]:
    """Series of the items of every year.  Each code is printed once a year:
    the structure check of ``output/2_corrected/`` guarantees it (``duplicate``)."""
    years = sorted(items_by_year)
    series: list[Series] = []
    current: dict[str, Series] = {}  # code -> its latest series

    for yi, year in enumerate(years):
        window = set(years[max(0, yi - max_gap - 1) : yi])
        codes = [it.code for it in items_by_year[year]]
        if len(set(codes)) != len(codes):
            twice = sorted({c for c in codes if codes.count(c) > 1})
            raise ValueError(f"{year}: codes printed twice {twice}; fix them in curated/2_corrected/")
        for it in items_by_year[year]:
            s = current.get(it.code)
            same_recall = s is not None and (not s.recall or not it.recall or s.recall == it.recall)
            if (
                s is not None
                and s.years[-1] in window
                and relate(s.text, it.text).kind == "same"
                and same_recall
            ):
                s.years.append(year)
                s.text = it.text
                s.recall = s.recall or it.recall
            else:
                s = current[it.code] = Series(
                    f"S-{it.code}-{year}", it.section, it.code, it.text, [year], recall=it.recall
                )
                series.append(s)
    return series


def missing_years(s: Series, years: list[int]) -> list[int]:
    return [y for y in years if s.years[0] <= y <= s.years[-1] and y not in s.years]


def write_series(series: list[Series], path: Path, years: list[int]) -> None:
    header = [
        "series_id",
        "section",
        "expenditure_code",
        "first_year",
        "last_year",
        "missing_years",
        "recall_period",
        "text",
    ]
    with csv_io.writer(path, header) as w:
        for s in sorted(series, key=lambda s: (s.section, s.code, s.years[0])):
            missing = " ".join(map(str, missing_years(s, years)))
            w.writerow([s.id, s.section, s.code, s.years[0], s.years[-1], missing, s.recall, s.text])


def read_series(path: Path, years: list[int] = YEARS) -> list[Series]:
    """Series back from ``series.csv`` (years rebuilt from the span and the
    missing years)."""
    out = []
    for r in csv_io.read(path):
        first, last = int(r["first_year"]), int(r["last_year"])
        missing = {int(y) for y in r["missing_years"].split()}
        ys = [y for y in years if first <= y <= last and y not in missing]
        out.append(
            Series(
                r["series_id"],
                int(r["section"]),
                r["expenditure_code"],
                r["text"],
                ys,
                recall=r.get("recall_period", ""),
            )
        )
    return out


def main(*, source: Path = CORRECTED, out: Path = ITEMS, max_gap: int = MAX_GAP) -> None:
    """Matching stage 1: series, output/2_corrected/ -> output/3_items/series.csv.

    Parameters
    ----------
    source
        The yearly CSVs.
    out
        Where series.csv goes.
    max_gap
        Questionnaires a series may skip.
    """
    series = build_series({y: load_year(y, source) for y in YEARS}, max_gap)
    write_series(series, out / "series.csv", YEARS)
    print(
        f"{len(series)} series, {sum(s.years[-1] == YEARS[-1] for s in series)} still asked in {YEARS[-1]} "
        f"-> {(out / 'series.csv').as_posix()}"
    )
