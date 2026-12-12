"""Direction, participant scope and interval semantics of annual history queries."""

from pathlib import Path

import pytest

from hiesir_codebook import Codebook, History, csv_io, package
from hiesir_codebook.classifications import Assignment, Category, Classification

RESULTS = Path(__file__).resolve().parents[1] / "output" / "5_results"


@pytest.fixture(scope="module")
def cb():
    return Codebook(RESULTS)


def test_hamburger_history_preserves_both_events(cb):
    reference = cb.item(1395, "011241")
    h = reference.history()
    assert isinstance(h, History) and h.reference is reference
    assert h.years == tuple(range(1383, 1404)) and not h.missing_years
    broadened, merged = h.changes
    assert (broadened.year, broadened.detail) == (1384, "label_broadened")
    assert (merged.year, merged.type) == (1389, "merged")
    assert [i.code for i in merged.before] == ["011241", "011242", "011243"]
    assert [i.code for i in merged.after] == ["011241"]
    assert [i for i in h.items if i.year == 1388] == list(merged.before)
    assert not h.related_items
    assert not h.categories
    assert h._annual_items() == h.with_detail("all")._annual_items()
    assert set(h._annual_items()[1388]) == {"011241", "011242", "011243"}


def test_merge_does_not_pull_in_the_past_of_other_participants(cb):
    cutlet = cb.item(1388, "011242")
    h = cutlet.history()
    (merge,) = h.changes
    assert merge.type == "merged" and merge.year == 1389
    assert set(h.related_items) == set(merge.before) - {cutlet}
    assert {i.code for i in h.items if i.year < 1389} == {"011242"}
    assert set(h.items).isdisjoint(h.related_items)
    assert len(h.items) == len(h.years)


def test_precomputed_bundles_only_in_legacy_data(cb, legacy_release):
    with pytest.raises(ValueError, match="Precomputed bundles"):
        cb.bundle_history("B0056")
    cb = Codebook(legacy_release("0.5.0"))
    bundle = "B0056"
    combined = cb.bundle_history(bundle, years=[1383, 1395])
    assert combined.reference == bundle
    assert [c.year for c in combined.changes] == [1384, 1389]
    assert len(combined.items) == 4 and not combined.related_items
    with pytest.raises(KeyError):
        cb.bundle_history("unknown")


def test_sparse_years_keep_reference_and_intervening_evidence(cb):
    item = cb.item(1395, 11241)
    h = item.history(years=iter([1385, 1383, 1383]))
    assert h.years == (1383, 1385) and h.reference == item
    assert [i.year for i in h.items] == [1383] * 3 + [1385] * 3
    assert [c.year for c in h.changes] == [1384, 1389]
    assert not item.history([1395]).changes
    assert not item.history(range(1390, 1404)).changes
    with pytest.raises(ValueError, match="1381"):
        item.history([1381])
    with pytest.raises(ValueError, match="year"):
        item.history([])


def test_each_recorded_item_transition_from_every_participant(cb):
    for change in cb.changes(kind="item", origin="decision"):
        for side, opposite in ((change.before, change.after), (change.after, change.before)):
            for reference in side:
                h = reference.history([change.year - 1, change.year])
                assert h.changes == (change,)
                assert set(h.items) == {reference, *opposite}
                assert set(h.related_items) == set(side) - {reference}


def test_code_reuse_is_a_stop_in_both_directions(cb):
    old = cb.item(1383, "011247").history([1383, 1384])
    new = cb.item(1384, "011247").history([1383, 1384])
    assert 1384 not in old._annual_items()
    assert old.missing_years == (1384,) and new.missing_years == (1383,)
    assert [c.type for c in old.changes] == ["discontinued"]
    assert [c.type for c in new.changes] == ["introduced"]
    assert not old.related_items and not new.related_items


def test_internal_gap_is_visible_without_an_invented_event(tmp_path):
    folder = package.write(RESULTS, tmp_path, "test", "")
    path = folder / "items.csv"
    rows = [r for r in csv_io.read(path) if (r["year"], r["expenditure_code"]) != ("1390", "011111")]
    csv_io.write(path, csv_io.columns(path), rows, bom=False)
    h = Codebook(folder).item(1389, "011111").history([1389, 1390, 1391])
    assert h.missing_years == (1390,)
    assert [i.year for i in h.items] == [1389, 1391]
    assert not h.changes


def test_category_split_and_member_changes(cb):
    original = cb.category(1383, "124")
    h = original.history([1383, 1384])
    assert set(h.categories) == {original, *original.next()}
    assert {c.code for c in h.categories} == {"124", "124 M", "124 A"}
    assert {(c.kind, c.type) for c in h.changes} == {("category", "split"), ("item", "recall_changed")}
    assert set(h.items) == {i for category in h.categories for i in category.items}
    assert len(h.items) == len(set(h.items))
    branch = cb.category(1384, "124 A")
    assert set(branch.history([1383, 1384]).categories) == {original, branch}
    postal = cb.category(1385, "0811").history([1385, 1386])
    assert any(c.type == "discontinued" and c.before[0].code == "081114" for c in postal.changes)


def test_alerts_retained_across_omitted_year_and_deduplicated(cb):
    first = cb.item(1397, "063147")
    for entry in (first, first.category):
        for years in ([1397], [1397, 1398]):
            assert entry.history(years).alerts == first.alerts
    item = cb.item(1396, "063147")
    for entry in (item, item.category):
        h = entry.history([1396, 1398])
        assert [alert.year for alert in h.alerts] == [1397]
        assert not entry.history([1395, 1396]).alerts


@pytest.mark.parametrize("invalid", [1403.0, "1403", True])
def test_year_type_checked_before_deduplication(cb, invalid):
    with pytest.raises(TypeError, match="integer year"):
        cb.item(1403, "011111").history([1403, invalid])
    with pytest.raises(TypeError, match="integer year"):
        cb.changes(years=[1403, invalid])
    with pytest.raises(TypeError, match="integer year"):
        cb.item(invalid, "011111")


def test_local_definitions_members_and_gaps_are_distinct(cb):
    for year, label, code in [
        (1398, "Sample", "011111"),
        (1399, "Revised", "011111"),
        (1400, "Revised", "011112"),
        (1403, "Later", "011113"),
    ]:
        cb.register(
            Classification(
                "history_test",
                year,
                universe=[code],
                categories=[Category("sample", label, "")],
                assignments=[Assignment(code, "sample")],
            )
        )
    entry = cb.category(1399, "sample", classification="history_test")
    h = entry.history(range(1398, 1404))
    assert h.missing_years == (1401, 1402)
    assert [(e.year, e.type) for e in h.changes] == [
        (1399, "definition_changed"),
        (1400, "membership_changed"),
    ]
    assert [i.code for i in h.items] == ["011111", "011111", "011112", "011113"]
    assert not entry.next()


def test_classification_boundary_keeps_even_matching_codes_separate(cb):
    assert not cb.changes(1382) and not cb.changes(1383)
    for old, new in (
        (cb.item(1382, "33112"), cb.item(1383, "33112")),
        (cb[1382].category("33"), cb[1383].category("33")),
    ):
        assert not old.next() and not new.previous()
        assert old.history().years == (1382,)
        assert "No crosswalk" in str(old.history())
        assert new.history().years == tuple(range(1383, 1404))
        for ref, missing in ((old, 1383), (new, 1382)):
            history = ref.history([1382, 1383])
            assert history.missing_years == (missing,)
            assert not history.changes
            assert "No crosswalk" in history._repr_html_()
            assert "No crosswalk" in history.plot().svg
