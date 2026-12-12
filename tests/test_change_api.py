"""Annual navigation, observations and curated evidence in the public API."""

import json
from pathlib import Path

import pytest

from hiesir_codebook import Category, Change, Codebook, Item, csv_io, package
from hiesir_codebook.classifications import Classification

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "output" / "5_results"


@pytest.fixture(scope="module")
def cb():
    return Codebook(RESULTS)


def test_merge_and_nearest_change(cb):
    combined = cb[1389].item("011241")
    (merge,) = [c for c in cb[1389].changes(kind="item", type="merged") if combined in c.after]
    assert isinstance(merge, Change)
    assert cb.change(merge.id) is merge
    assert [i.code for i in merge.before] == ["011241", "011242", "011243"]
    assert tuple(merge.after) == (combined,)
    assert tuple(combined.previous()) == tuple(merge.before)
    for item in merge.before:
        assert item.year == 1388 and tuple(item.next()) == (combined,)
    later = cb.item(1395, 11241)
    assert tuple(later.previous()) == (cb.item(1394, 11241),)
    assert tuple(later.previous(change=True)) == tuple(merge.before)
    assert merge.note and merge.confidence is not None and merge.decision


def test_every_item_decision_round_trips_both_directions(cb):
    for c in cb.changes(kind="item", origin="decision"):
        assert c.id and c.before and c.after
        for item in c.before:
            assert isinstance(item, Item) and item.year == c.year - 1
            assert set(item.next()) == set(c.after)
        for item in c.after:
            assert item.year == c.year
            assert set(item.previous()) == set(c.before)
    assert all(c.recall for c in cb.changes(type="recall_changed"))


def test_header_flows_are_visible_without_duplicate_announcements(cb):
    headers = cb.changes(kind="category", origin="decision")
    flows = cb.changes(origin="composition")
    assert len(flows) == cb.tables.group_changes.height
    assert len(headers) == cb.tables.group_header_changes.height
    default_ids = {c.id for c in cb.changes(kind="category")}
    assert len([f for c in headers for f in c.flows]) == cb.tables.group_header_change_flows.height
    for c in headers:
        assert c.id in default_ids
        for category in c.before:
            assert isinstance(category, Category)
            assert set(c.after) <= set(category.next())
        for category in c.after:
            assert set(c.before) <= set(category.previous())
        for f in c.flows:
            assert f.change.id not in default_ids
            assert f.change is cb.change(f.change.id)
            assert c.id in f.change.header_ids
            assert isinstance(f.exact, bool)
    for flow in flows:
        assert (flow.id in default_ids) == (not flow.header_ids)
        assert flow.checked is None and flow.agent is None


def test_unrelated_code_reuse_and_observed_boundaries(cb):
    soup = cb.item(1383, "011247")
    other = cb.item(1384, "011247")
    assert not soup.next() and not other.previous()
    assert not soup.previous() and not cb.item(1403, "011111").next()
    assert not cb.changes(1383, origin="observation")
    events = cb.changes(1384, kind="item", origin="observation")
    assert any(c.type == "discontinued" and soup in c.before and not c.after for c in events)
    assert any(c.type == "introduced" and other in c.after and not c.before for c in events)
    assert all(c.id is None and c.checked is None for c in events)
    for c in cb.changes(origin="observation"):
        assert c.year in cb.years and c.year - 1 in cb.years


def test_missing_observation_does_not_invent_exit_and_return(tmp_path):
    folder = package.write(RESULTS, tmp_path, "test", "")
    path = folder / "items.csv"
    rows = csv_io.read(path)
    rows = [r for r in rows if (r["year"], r["expenditure_code"]) != ("1390", "011111")]
    csv_io.write(path, csv_io.columns(path), rows, bom=False)
    cb = Codebook(folder)
    assert not cb.item(1389, "011111").next()
    assert not cb.item(1391, "011111").previous()
    for event in cb.changes(years=[1390, 1391], origin="observation", kind="item"):
        assert all(i.code != "011111" for i in (*event.before, *event.after))


def test_local_categories_have_no_implicit_continuity(cb):
    from hiesir_codebook.classifications import Category as Definition

    for year in (1390, 1391):
        cb.register(
            Classification("local", year, universe=[], categories=[Definition("x", "X", "")], assignments=[])
        )
    assert not cb.category(1390, "x", classification="local").next()
    assert not cb.category(1391, "x", classification="local").previous()


def test_review_status_and_filters(cb):
    for kind, path, column in [
        ("item", "3_items/changes.csv", "series"),
        ("category", "4_groups/header_changes.csv", "group"),
    ]:
        rows = csv_io.read(ROOT / "curated" / path)
        accepted = [row for row in rows if row["type"] != "unrelated"]
        events = cb.changes(kind=kind, origin="decision")
        assert len(accepted) == len(events)
        for status in (True, False):
            filtered = cb.changes(checked=status, kind=kind)
            assert len(filtered) == sum(r["checked"] == str(status).lower() for r in accepted)
            assert all(c.checked is status and c.agent for c in filtered)
        for c in events:
            sides = cb._index.participants[c.id]
            (source,) = [
                r
                for r in accepted
                if all(set(r[f"{side}_{column}"].split()) == set(sides[side]) for side in ("from", "to"))
            ]
            assert c.agent == source["agent"] and c.checked == (source["checked"] == "true")
    assert {c.year for c in cb.changes(years=[1384, 1389])} == {1384, 1389}
    assert not cb.changes(years=[])
    with pytest.raises(KeyError):
        cb.change("unknown")
    with pytest.raises(ValueError):
        cb.changes(1383, years=[1383])
    with pytest.raises(ValueError):
        cb.changes(1382)


def test_legacy_release_does_not_imply_unchecked(tmp_path):
    folder = package.write(RESULTS, tmp_path, "test", "")
    path = folder / "datapackage.json"
    manifest = json.loads(path.read_text(encoding="utf8"))
    manifest["version"] = "0.3.0"
    for resource in manifest["resources"]:
        if resource["name"] in {"changes", "group_header_changes"}:
            fields = resource["schema"]["fields"]
            fields[:] = [f for f in fields if f["name"] not in {"agent", "checked"}]
            table = folder / resource["path"]
            columns = [f["name"] for f in fields]
            rows = [{k: r[k] for k in columns} for r in csv_io.read(table)]
            csv_io.write(table, columns, rows, bom=False)
    path.write_text(json.dumps(manifest), encoding="utf8")
    cb = Codebook(folder)
    assert cb.changes(origin="decision")
    assert not cb.changes(checked=False)
    assert all(c.checked is None and c.agent is None for c in cb.changes())
