from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import SUPPORTED_YEARS, csv_io
from hiesir_codebook.correction.correct import COLUMNS, corrected
from hiesir_codebook.correction.labels import LabelFix, apply_labels, read_labels, unsettled
from hiesir_codebook.utils import parse_years

ROOT = Path(__file__).resolve().parents[1]

ROWS = pl.DataFrame(
    [
        (1383, "item", "0116", "011643", "طالبی گرمک"),
        (1386, "item", "0116", "011643", "طالبی گرمک"),
        (1383, "item", "0116", "011644", "طالبی گرمک"),
        (1383, "header", "0116", "", "طالبی گرمک"),
    ],
    schema=["year", "kind", "code", "expenditure_code", "spelling"],
    orient="row",
)


def _fix(years: str, code: str) -> LabelFix:
    return LabelFix(parse_years(years), code, "طالبی گرمک", "طالبی، گرمک", "two fruits")


def test_a_row_decision_changes_only_its_years_and_code():
    hits: list[int] = []
    out = apply_labels(ROWS, [_fix("1383-1385", "011643")], "spelling", hits)
    assert out["label"].to_list() == ["طالبی، گرمک", "طالبی گرمک", "طالبی گرمک", "طالبی گرمک"]
    assert hits == [1]
    assert out["spelling"].equals(ROWS["spelling"])  # the step before is kept


def test_a_header_is_found_by_its_code_and_no_code_means_every_row():
    assert apply_labels(ROWS, [_fix("", "0116")], "spelling")["label"].to_list()[3] == "طالبی، گرمک"
    assert apply_labels(ROWS, [_fix("", "0116")], "spelling")["label"].to_list()[0] == "طالبی گرمک"
    assert apply_labels(ROWS, [_fix("1383", "")], "spelling")["label"].to_list().count("طالبی، گرمک") == 3


def test_every_row_needs_a_reason(tmp_path):
    path = tmp_path / "labels.csv"
    row = {"years": "", "code": "", "find": "الف", "replace": "ب", "reason": ""}
    csv_io.write(path, list(row), [row])
    with pytest.raises(ValueError, match="needs find, replace and reason"):
        read_labels(path)
    assert read_labels(tmp_path / "none.csv") == []


def test_unsettled_finds_labels_that_differ_only_in_how_they_are_written():
    labels = pl.Series(["طالبی گرمک", "طالبی، گرمک", "طالبی", ""])
    assert unsettled(labels) == [["طالبی گرمک", "طالبی، گرمک"]]


def test_the_corrected_labels_are_settled_and_every_decision_is_used():
    """No two corrected descriptions differ only in how they are written, and
    every row of curated/2_corrected/labels.csv changes a description; if this
    fails, `uv run hiesir-codebook correct` lists what to decide."""
    hits: list[int] = []
    df = corrected(SUPPORTED_YEARS, ROOT / "output" / "1_extracted", label_hits=hits)
    assert unsettled(df["label"]) == []
    assert all(hits), [fx.find for fx, n in zip(read_labels(), hits, strict=True) if not n]


def test_a_corrected_questionnaire_keeps_the_label_as_printed():
    year = SUPPORTED_YEARS[1]
    name = f"questionnaire_{year}.csv"
    out = csv_io.read_frame(ROOT / "output" / "2_corrected" / name)
    assert out.columns == COLUMNS
    printed = set(csv_io.read_frame(ROOT / "output" / "1_extracted" / name)["description"])
    assert set(out["printed"]) - {""} <= printed
