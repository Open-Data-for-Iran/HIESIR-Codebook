from pathlib import Path

import pytest

from hiesir_codebook import SUPPORTED_YEARS, read_table
from hiesir_codebook.classifications import Assignment, Category, Classification, questionnaire

RESULTS = Path(__file__).resolve().parents[1] / "output" / "5_results"


def test_all_annual_paths_match_results():
    groups = {
        row["group_id"]: row["code"] for row in read_table(RESULTS / "groups.csv").iter_rows(named=True)
    }
    rows = read_table(RESULTS / "items.csv").to_dicts()
    for year in SUPPORTED_YEARS:
        scheme = questionnaire(year, RESULTS)
        assert scheme.exhaustive and scheme.exclusive and scheme.hierarchical
        annual = [row for row in rows if int(row["year"]) == year]
        assert len(scheme.universe) == len(annual)
        for row in annual:
            path = tuple(groups[key] for level in (2, 3, 4) if (key := row[f"group_l{level}"]))
            assert scheme.categories_for(row["expenditure_code"]) == path


def test_combined_clothing_preserves_questionnaire_and_canonical_codes():
    original = questionnaire(1403, RESULTS)
    monthly, annual = original.codes("031 M"), original.codes("031 A")
    combined = Classification(
        "harmonized",
        original.year,
        universe=original.universe,
        categories=[Category("clothing", "Clothing", "پوشاک")],
        assignments=[Assignment(code, "clothing") for code in monthly + annual],
    )
    assert not combined.hierarchical and not combined.exhaustive
    assert set(combined.codes("clothing")) == set(monthly) | set(annual)
    assert original.categories_for("031231")[0] == "031 A"
    assert original.categories_for("031111")[0] == "031 M"
    assert combined.categories_for("031231") == ("clothing",)
    assert "011111" in combined.unassigned


def test_missing_year_does_not_create_an_empty_classification():
    with pytest.raises(ValueError, match="1381"):
        questionnaire(1381, RESULTS)


FOOD = Category("food", "Food", "خوراک")
RICE = Category("rice", "Rice", "برنج", "food")
STAPLES = Category("staples", "Staples", "اقلام اساسی", "food")


def test_overlap_rolls_up_once_and_uncertain_membership_stays_visible():
    scheme = Classification(
        "research",
        1403,
        universe=["01", "02", "03", "04"],
        categories=[FOOD, RICE, STAPLES],
        exclusive=False,
        assignments=[
            Assignment("01", "rice"),
            Assignment("01", "staples"),
            Assignment("02", "rice", "partial"),
            Assignment("02", "staples", "partial"),
            Assignment("03", "rice", "unknown"),
        ],
    )
    assert scheme.codes("food") == ("01",)
    assert scheme.categories_for("01") == ("food", "rice", "staples")
    assert scheme.codes("food", status="partial") == ("02",)
    assert scheme.codes("rice", status="unknown") == ("03",)
    assert scheme.unresolved == {"02", "03"}
    assert scheme.unassigned == {"04"}
    assert not scheme.exhaustive


@pytest.mark.parametrize(
    ("categories", "assignments", "message"),
    [
        ([RICE], [], "unknown parent"),
        ([Category("a", "A", "", "a")], [], "cycle"),
        ([FOOD, FOOD], [], "duplicate category"),
        ([FOOD], [Assignment("01", "rice")], "unknown category"),
        ([FOOD], [Assignment("02", "food")], "unknown item"),
        ([FOOD], [Assignment("01", "food")] * 2, "duplicate assignment"),
        ([FOOD], [Assignment("01", "food", "mixed")], "unknown assignment status"),
        ([FOOD, RICE, STAPLES], [Assignment("01", "rice"), Assignment("01", "staples")], "multiple full"),
        ([FOOD, RICE], [Assignment("01", "rice", "partial"), Assignment("01", "food")], "most specific"),
    ],
)
def test_invalid_definitions_fail(categories, assignments, message):
    with pytest.raises(ValueError, match=message):
        Classification("test", 1403, universe=["01"], categories=categories, assignments=assignments)
