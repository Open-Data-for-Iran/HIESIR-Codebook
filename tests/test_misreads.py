from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import CSV_COLUMNS, write_table
from hiesir_codebook.correction.corrections import Correction, apply_corrections
from hiesir_codebook.correction.misreads import COLUMNS, MISREADS, Misread, apply_misreads, read_misreads

ROOT = Path(__file__).resolve().parents[1]


def _row(section, kind, code, sub, desc):
    return {
        "section": str(section),
        "kind": kind,
        "level": "5" if kind == "item" else "",
        "code": code,
        "sub": sub,
        "expenditure_code": code + sub if kind == "item" else "",
        "description": desc,
        "page": "1",
    }


def _frame(rows) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=dict.fromkeys(rows[0], pl.String))


ROWS = _frame(
    [
        _row(4, "header", "0422", "", "اجاره احتسابی"),
        _row(4, "item", "0422", "12", "برآورد ارزش اجاری محل سکونت (رهنی) مبلغ رهن(ریال)"),
        _row(3, "item", "0311", "19", "چرم،پوست وجیر طبیعی ومصنوعی)"),
    ]
)


def _m(years, code, find, replace, kind="caption"):
    return Misread(years, code, find, replace, kind, "the page")


def test_caption_goes_and_spaces_are_tidied():
    out = apply_misreads(1383, ROWS, [_m(frozenset({1383}), "042212", " مبلغ رهن(ریال)", "")])
    assert out["description"][1] == "برآورد ارزش اجاری محل سکونت (رهنی)"
    assert out["description"][2] == ROWS["description"][2]


def test_lost_mark_put_back():
    out = apply_misreads(1384, ROWS, [_m(None, "031119", "وجیر طبیعی", "وجیر (طبیعی", "lost_mark")])
    assert out["description"][2] == "چرم،پوست وجیر (طبیعی ومصنوعی)"


def test_header_by_its_code():
    out = apply_misreads(1, ROWS, [_m(None, "0422", "احتسابی", "احتسابی مسکن")])
    assert out["description"][0] == "اجاره احتسابی مسکن"


def test_other_years_untouched():
    assert apply_misreads(1390, ROWS, [_m(frozenset({1383}), "042212", " مبلغ رهن(ریال)", "")]).equals(ROWS)


@pytest.mark.parametrize(
    "misread",
    [
        _m(None, "042212", "مبلغ وام", ""),  # not in the label
        _m(None, "031119", " مبلغ رهن(ریال)", ""),  # in another row's label
        _m(None, "042212", "ر", ""),  # more than once in the label
    ],
)
def test_stale_or_ambiguous_stops(misread):
    with pytest.raises(ValueError, match="stale"):
        apply_misreads(1383, ROWS, [misread])


def test_read_checks_kind_and_reason(tmp_path):
    path = tmp_path / "misreads.csv"
    write_table(
        pl.DataFrame(
            [{"years": "", "code": "1", "find": "x", "replace": "", "kind": "typo", "reason": "r"}],
            schema=COLUMNS,
        ),
        path,
    )
    with pytest.raises(ValueError, match="unknown kind"):
        read_misreads(path)
    write_table(
        pl.DataFrame(
            [{"years": "", "code": "1", "find": "x", "replace": "", "kind": "caption", "reason": " "}],
            schema=COLUMNS,
        ),
        path,
    )
    with pytest.raises(ValueError, match="needs"):
        read_misreads(path)
    assert read_misreads(tmp_path / "none.csv") == []


def test_copied_section_gets_its_year_misreads(tmp_path):
    write_table(
        pl.DataFrame(
            [_row(2, "section", "", "", "دخانیات"), _row(2, "item", "0221", "12", "سیگار بهمن مبلغ")],
            schema=CSV_COLUMNS,
        ),
        tmp_path / "questionnaire_2.csv",
    )
    rows = _frame([_row(1, "item", "0111", "11", "برنج"), _row(3, "item", "0312", "11", "پیراهن")])
    out = apply_corrections(
        1,
        rows,
        [Correction(1, "add_section", "", "2", "2", "page blank")],
        tmp_path,
        [_m(frozenset({2}), "022112", " مبلغ", "")],
    )
    assert out["description"][2] == "سیگار بهمن"


def test_curated_file_reads():
    """Every row of curated/2_corrected/misreads.csv is well formed; the build
    checks that each still matches."""
    rows = read_misreads(ROOT / MISREADS)
    assert rows and all(m.years for m in rows)
