from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import write_table
from hiesir_codebook.correction.wordings import COLUMNS, WORDINGS, Wording, apply_wordings, read_wordings

ROOT = Path(__file__).resolve().parents[1]

ROWS = pl.DataFrame(
    [
        (1383, "item", "0914", "091412", "خرید انواع فیلم عکاسی"),
        (1386, "item", "0914", "091412", "خرید انواع فیلم عکاسی"),
        (1387, "item", "0914", "091412", "انواع فیلم عکاسی"),
        (1387, "item", "0914", "091413", "خرید انواع فیلم"),
        (1383, "header", "0914", "", "وسایل ضبط"),
        (1387, "header", "0914", "", "وسایل ضبط تصویر"),
    ],
    schema=["year", "kind", "code", "expenditure_code", "label"],
    orient="row",
)


def _w(code: str, years: set[int], like: int) -> Wording:
    return Wording(code, frozenset(years), like, "the same")


def test_the_years_take_the_label_of_the_like_year():
    hits: list[int] = []
    out = apply_wordings(ROWS, [_w("091412", {1383, 1386}, 1387)], "label", hits)
    assert out["label"].to_list()[:4] == ["انواع فیلم عکاسی"] * 3 + ["خرید انواع فیلم"]
    assert out["label"].to_list()[4:] == ROWS["label"].to_list()[4:]  # other rows untouched
    assert hits == [2]


def test_a_header_is_found_by_its_code():
    out = apply_wordings(ROWS, [_w("0914", {1383}, 1387)], "label")
    assert out["label"].to_list()[4] == "وسایل ضبط تصویر"
    assert out["label"].to_list()[0] == ROWS["label"][0]  # the item 091412 is not the header


def test_years_outside_the_table_are_left_alone():
    out = apply_wordings(ROWS, [_w("091412", {1383, 1390}, 1387)], "label")
    assert out["label"][0] == "انواع فیلم عکاسی"


def test_a_wording_must_find_the_item_once_in_each_year():
    with pytest.raises(ValueError, match="printed once"):
        apply_wordings(ROWS, [_w("091413", {1383}, 1387)], "label")  # not printed in 1383
    with pytest.raises(ValueError, match="printed once"):
        apply_wordings(ROWS, [_w("091413", {1387}, 1383)], "label")  # not printed in the like year


def test_read_checks_the_rows(tmp_path):
    path = tmp_path / "wordings.csv"
    write_table(
        pl.DataFrame([{"code": "091412", "years": "1383", "like": "1383", "reason": "x"}], schema=COLUMNS),
        path,
    )
    with pytest.raises(ValueError, match="like year"):
        read_wordings(path)
    write_table(
        pl.DataFrame([{"code": "091412", "years": "1383", "like": "1387", "reason": " "}], schema=COLUMNS),
        path,
    )
    with pytest.raises(ValueError, match="needs"):
        read_wordings(path)
    assert read_wordings(tmp_path / "none.csv") == []


def test_curated_file_reads():
    assert read_wordings(ROOT / WORDINGS)
