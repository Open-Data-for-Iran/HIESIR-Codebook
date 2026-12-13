"""Check the annual lookup and merge examples in both concepts guides."""

from pathlib import Path

from hiesir_codebook import read_table
from hiesir_codebook.classifications import questionnaire

RESULTS = Path(__file__).resolve().parents[1] / "output" / "5_results"


def test_numeric_lookup_examples_are_distinct_from_raw_corrections():
    items = read_table(RESULTS / "items.csv").to_dicts()
    numeric = {(row["year"], int(row["expenditure_code"])): row["expenditure_code"] for row in items}
    assert len(numeric) == len(items)
    assert numeric["1389", 11241] == "011241"
    assert numeric["1383", 33112] == "33112"
    assert ("1383", 231) not in numeric
    corrections = read_table(RESULTS / "code_corrections.csv").to_dicts()
    assert any(
        (r["year"], r["raw_code"], r["expenditure_code"]) == ("1383", "231", "023111") for r in corrections
    )


def test_annual_category_keys_preserve_combined_headers_and_suffixes():
    q = questionnaire(1403, RESULTS)
    assert q.categories_for("011111") == ("011", "0111", "01111, 01112")
    assert q.codes("0314 M") and q.codes("0314 A")
    assert set(q.codes("0314 M")).isdisjoint(q.codes("0314 A"))


def test_merge_by_annual_participants_independent_of_build_number():
    items = read_table(RESULTS / "items.csv").to_dicts()
    sides = {}
    for year, codes in [(1388, ["011241", "011242", "011243"]), (1389, ["011241"])]:
        q = questionnaire(year, RESULTS)
        for code in codes:
            assert q.categories_for(code) == ("011", "0112, 0113", "01124")
        sides[year] = {
            row["series_id"] for row in items if int(row["year"]) == year and row["expenditure_code"] in codes
        }
    matches = [
        row
        for row in read_table(RESULTS / "changes.csv").iter_rows(named=True)
        if row["year"] == "1389"
        and row["type"] == "merged"
        and set(row["from_series"].split()) == sides[1388]
        and set(row["to_series"].split()) == sides[1389]
    ]
    assert len(matches) == 1
