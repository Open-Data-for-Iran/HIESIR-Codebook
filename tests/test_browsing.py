"""Annual browsing contract, including every recorded questionnaire path."""

from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import Category, Codebook, Item
from hiesir_codebook.classifications import Assignment, Classification
from hiesir_codebook.classifications import Category as Definition

RESULTS = Path(__file__).resolve().parents[1] / "output" / "5_results"


@pytest.fixture(scope="module")
def cb():
    return Codebook(RESULTS)


def test_every_item_round_trips_through_annual_lookup_and_membership(cb):
    groups = dict(cb.tables.groups.select("group_id", "code").iter_rows())
    observed = 0
    for year in cb.years:
        q = cb[year]
        annual = q.items()
        records = cb.tables.items.filter(pl.col("year") == year).iter_rows(named=True)
        members = {category: {i.code for i in category.items} for category in q.categories()}
        for item, row in zip(annual, records, strict=True):
            observed += 1
            assert item == q.item(row["expenditure_code"]) == cb.item(year, item.raw_code)
            assert item.year == year and item.code == row["expenditure_code"]
            path = tuple(groups[key] for n in (2, 3, 4) if (key := row[f"group_l{n}"]))
            assert tuple(c.code for c in item.categories) == path
            assert tuple(item.category.path) == tuple(item.categories)
            for category in item.categories:
                assert category == q.category(category.code)
                assert item.code in members[category]
        assert set(q.categories(level=2)) == {c for c in members if c.parent is None}
    assert observed == len(cb.items()) == cb.tables.items.height


def test_labels_source_recall_and_alerts(cb):
    item = cb.item(1395, 11241)
    assert isinstance(item, Item)
    assert item == cb[1395].item("011241") != cb[1388].item("011241")
    assert item.label == item.label_en and "hamburger" in item.label
    assert item.numeric_code == item.raw_code == int(item.code)
    assert item.label_fa and item.printed and item.intended
    assert item.section == 1 and item.recall_period == "month"
    assert item.source.page == 8 and item.source.url.endswith("questionnaire_1395.pdf")
    left, top, right, bottom = item.source.bbox
    assert left < right and top < bottom
    assert not item.alerts
    assert cb[1397].item("063147").alerts[0].year == 1397
    missing = cb.item(1383, "021111")
    assert missing.source.page is missing.source.bbox is missing.printed is None
    assert missing.intended and missing.source.note_en and missing.source.note_fa


def test_hierarchy_and_inferred_headers(cb):
    q = cb[1403]
    leaf = q.category("01111, 01112")
    assert isinstance(leaf, Category)
    assert leaf.parent == q.category("0111")
    assert leaf in leaf.parent.children and not leaf.children
    assert leaf in q.category("011").descendants
    assert tuple(leaf.ancestors) == (q.category("011"), leaf.parent)
    assert leaf.has_printed_location and leaf.printed and leaf.source.bbox
    assert q.item("011111").category_at(4) == leaf
    assert q.category("0314 M") != q.category("0314 A")
    assert q.category("01211").source is None
    assert not q.category("01211").printed
    short = cb.item(1383, "33112")
    assert short.category.level == 3
    with pytest.raises(KeyError):
        short.category_at(4)
    with pytest.raises(KeyError):
        q.category("01111")
    with pytest.raises(KeyError):
        q.item("11111")
    with pytest.raises(ValueError, match="1381"):
        cb[1381]


def test_search_labels_codes_and_frames(cb):
    q = cb[1403]
    item = q.item("011111")
    for query in ("برنج", "RiCe", "۰۱۱۱۱۱", "٠١١١١١", 11111):
        assert item in q.search(query, kind="item")
    assert q.item("011113") in q.search("بي نام")
    assert q.item("011113") in q.search("بینام")
    assert all("priced" not in x.label_en for x in q.search("rice"))
    assert q.category("01111, 01112") in q.search("01112", kind="category")
    assert all(isinstance(c, Category) for c in q.search("011", kind="category"))
    matches = cb.search("011111", kind="item")
    assert tuple(m.year for m in matches) == tuple(range(1383, 1404))
    frame = matches[-2:].to_frame()
    assert frame["code"].to_list() == ["011111", "011111"]
    assert frame["year"].to_list() == list(cb.years[-2:])
    assert q.search("   ").to_frame().schema == frame.schema
    assert q.search("unmatchable_name").to_frame().is_empty()
    assert q.categories(level=3).to_frame()["level"].unique().to_list() == [3]
    with pytest.raises(ValueError, match="kind"):
        q.search("rice", kind="unknown")


def test_independent_classifications_partial_items_and_nonconsecutive_search():
    cb = Codebook(RESULTS, language="fa")
    for year in (1401, 1403):
        cb.register(
            Classification(
                "commodity",
                year,
                exclusive=False,
                universe=["011111", "011112", "011113"],
                categories=[
                    Definition("food", "Food", "خوراک"),
                    Definition("rice", "Rice", "برنج", "food"),
                    Definition("staple", "Staple", "اساسی", "food"),
                ],
                assignments=[
                    Assignment("011111", "rice"),
                    Assignment("011111", "staple"),
                    Assignment("011112", "rice", "partial"),
                    Assignment("011113", "rice", "unknown"),
                ],
            )
        )
    hits = cb.search("rice", classification="commodity")
    assert [c.year for c in hits] == [1401, 1403]
    rice = cb.category(1403, "rice", classification="commodity")
    assert rice in cb[1403].search("برنج")
    assert [i.year for i in cb.search("011111", classification="commodity", kind="item")] == [1401, 1403]
    assert hits[-1] == rice and rice.label == "برنج"
    assert rice.level == 2 and rice.parent.level == 1 and rice.source is None
    item = cb[1403].item("011111")
    assert item.label == item.label_fa
    assert [c.code for c in item.categories_in("commodity")] == ["food", "rice", "staple"]
    assert list(rice.parent.items) == [item]
    assert item.category.classification == "questionnaire"
    assert not cb[1403].item("011114").categories_in("commodity")
    for status, code in [("partial", "011112"), ("unknown", "011113")]:
        member = cb[1403].item(code)
        assert list(rice.members(status=status)) == [member]
        assert rice in member.categories_in("commodity", status=status)
        assert member not in rice.items
    with pytest.raises(KeyError):
        cb.category(1402, "rice", classification="commodity")


def test_earlier_classification_matches_usage_and_resumes_annual_headers(cb):
    usage = pl.read_csv(RESULTS.parents[1] / "data/code_usage.csv", infer_schema=False)
    codes = usage.filter(pl.col("year") == "1382")["expenditure_code"]
    q = cb[1382]
    items = q.items()
    assert len(items) == len(set(codes)) == 655
    assert {i.code for i in items} == set(codes)
    assert len(q.categories()) == 127
    assert all(c.label_fa and c.label_en for c in q.categories())
    for item in items:
        assert item.label_fa and item.label_en
        parent, child = item.categories
        assert parent.code == item.code[:2]
        assert item.code[:3] in child.code.split(", ")
        assert item.recall_period == ("month" if item.section <= 8 else "12_months")
    car = q.item("61118")
    assert car.section == 9 and [c.code for c in car.categories] == ["61", "611"]
    assert q.item("11233").label_fa == "برنج بی‌نام"
    assert "ریال" not in q.item("15176").printed
