from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import SUPPORTED_YEARS, read_table, write_table
from hiesir_codebook.correction.correct import COLUMNS, corrected
from hiesir_codebook.correction.labels import (
    LabelFix,
    apply_labels,
    read_labels,
    unsettled,
    unsettled_by_scheme,
)
from hiesir_codebook.utils import parse_years

ROOT = Path(__file__).resolve().parents[1]

ROWS = pl.DataFrame(
    [
        (1383, "item", "0116", "011643", "طالبی گرمک، دستنبو"),
        (1386, "item", "0116", "011643", "طالبی گرمک، دستنبو"),
        (1383, "item", "0116", "011644", "طالبی گرمک"),
        (1383, "header", "0116", "", "طالبی گرمک"),
    ],
    schema=["year", "kind", "code", "expenditure_code", "typos"],
    orient="row",
)


def _fix(years: str, code: str, find: str = "طالبی گرمک", replace: str = "طالبی، گرمک") -> LabelFix:
    return LabelFix(parse_years(years), code, find, replace, "two fruits")


def test_a_row_decision_changes_only_its_stretch_in_its_years_and_code():
    hits: list[int] = []
    out = apply_labels(ROWS, [_fix("1383", "011643")], "typos", hits)
    assert out["intended"].to_list() == [
        "طالبی، گرمک، دستنبو",
        "طالبی گرمک، دستنبو",
        "طالبی گرمک",
        "طالبی گرمک",
    ]
    assert hits == [1]
    assert out["typos"].equals(ROWS["typos"])  # the step before is kept


def test_a_header_is_found_by_its_code():
    out = apply_labels(ROWS, [_fix("1383", "0116")], "typos")["intended"].to_list()
    assert out == ["طالبی گرمک، دستنبو", "طالبی گرمک، دستنبو", "طالبی گرمک", "طالبی، گرمک"]


def test_a_decision_must_find_its_stretch_once_in_every_year():
    fixed_1386 = ROWS.with_columns(
        pl.when(pl.col("year") == 1386).then(pl.lit("طالبی، گرمک، دستنبو")).otherwise("typos").alias("typos")
    )
    with pytest.raises(ValueError, match=r"not found in \[1386\]"):
        apply_labels(fixed_1386, [_fix("1383 1386", "011643")], "typos")
    with pytest.raises(ValueError, match="not found"):
        apply_labels(ROWS, [_fix("1386", "011643", "انگور", "x")], "typos")
    with pytest.raises(ValueError, match="occurs 2 times"):
        apply_labels(
            ROWS.with_columns(pl.lit("طالبی گرمک، طالبی گرمک").alias("typos")),
            [_fix("1383", "011644")],
            "typos",
        )


def test_every_row_needs_a_code_and_a_reason(tmp_path):
    path = tmp_path / "labels.csv"
    for row in (
        {"years": "", "code": "011643", "find": "الف", "replace": "ب", "reason": ""},
        {"years": "", "code": "", "find": "الف", "replace": "ب", "reason": "why"},
    ):
        write_table(pl.DataFrame([row], schema=list(row)), path)
        with pytest.raises(ValueError, match="needs code, find and reason"):
            read_labels(path)
    assert read_labels(tmp_path / "none.csv") == []


def test_unsettled_finds_labels_that_differ_only_in_how_they_are_written():
    labels = pl.Series(["طالبی گرمک", "طالبی، گرمک", "طالبی", ""])
    assert unsettled(labels) == [["طالبی گرمک", "طالبی، گرمک"]]


def test_the_corrected_labels_are_settled_and_every_decision_is_used():
    """Within a scheme no two corrected descriptions differ only in how they are written, and
    every row of curated/2_corrected/labels.csv changes a description; if this
    fails, `uv run hiesir-codebook correct` lists what to decide."""
    hits: list[int] = []
    worded: list[int] = []
    df = corrected(SUPPORTED_YEARS, ROOT / "output" / "1_extracted", label_hits=hits, wording_hits=worded)
    assert unsettled_by_scheme(df) == []
    assert all(hits), [fx.find for fx, n in zip(read_labels(), hits, strict=True) if not n]
    from hiesir_codebook.correction.wordings import read_wordings

    assert all(worded), [w.code for w, n in zip(read_wordings(), worded, strict=True) if not n]


def test_a_corrected_questionnaire_keeps_the_label_as_printed():
    year = SUPPORTED_YEARS[1]
    name = f"questionnaire_{year}.csv"
    out = read_table(ROOT / "output" / "2_corrected" / name)
    assert out.columns == COLUMNS
    # the label as read, with the misreads put right (misreads.csv)
    from hiesir_codebook.correction.misreads import apply_misreads, read_misreads

    read = read_table(ROOT / "output" / "1_extracted" / name)
    printed = set(apply_misreads(year, read, read_misreads())["description"])
    assert set(out["printed"]) - {""} <= printed


def test_intended_differs_from_printed_only_where_a_fix_says_so():
    """``intended`` is ``printed`` unless a row correction (corrections.csv),
    a typo (typos.csv) or a row decision (labels.csv) changed it, and the
    corrected questionnaires hold it."""
    from hiesir_codebook.correction.correct import INTENDED

    df = corrected(SUPPORTED_YEARS, ROOT / "output" / "1_extracted", upto=INTENDED)
    printed = df.filter(pl.col("printed") != "")
    unexplained = printed.filter(
        (pl.col("printed") != pl.col("intended"))
        & (pl.col("description") == pl.col("printed"))  # no row correction
        & (pl.col(f"{INTENDED}_hits").list.len() == 0)  # no typo
        & (pl.col(INTENDED) == pl.col("intended"))  # no row decision
    )
    assert unexplained.height == 0, unexplained.select("year", "printed", "intended").rows()[:5]
    written = pl.concat(
        read_table(ROOT / "output" / "2_corrected" / f"questionnaire_{y}.csv").select("intended")
        for y in SUPPORTED_YEARS
    )
    assert written["intended"].to_list() == df["intended"].to_list()
