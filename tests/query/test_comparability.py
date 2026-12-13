"""Check the recorded evidence behind the Step 7 examples before building the solver."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from hiesir_codebook import Codebook


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")


def test_postal_category_reference_membership(cb):
    retained = {"081111", "081112", "081113"}
    postal = cb.category(1385, "0811")
    assert {item.code for item in postal.items} == retained | {"081114"}
    assert {item.code for item in cb.category(1386, "0811").items} == retained
    history = postal.history([1385, 1386])
    assert any(
        change.type == "discontinued" and [i.code for i in change.before] == ["081114"]
        for change in history.changes
    )


@pytest.mark.parametrize(
    ("year", "kind", "before", "after"),
    [
        (1389, "merged", {"011241", "011242", "011243"}, {"011241"}),
        (1395, "split", {"061111"}, {"061119", "061121"}),
        (1387, "regrouped", {"011114", "011115"}, {"011114", "011115"}),
    ],
)
def test_complete_item_decision(cb, year, kind, before, after):
    events = cb.changes(year, kind="item", type=kind, origin="decision")
    (event,) = [e for e in events if {item.code for item in e.before} == before]
    assert sorted((i.year, i.code) for i in event.before) == sorted((year - 1, c) for c in before)
    assert sorted((i.year, i.code) for i in event.after) == sorted((year, c) for c in after)


def test_merge_split_fixture_coverage():
    path = Path(__file__).resolve().parents[1] / "fixtures" / "merge_split.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    merge, split = fixture["changes"]
    assert merge["after"] == split["before"]
    available = {"1388": merge["before"], "1389": merge["after"], "1390": split["after"]}
    for case in fixture["cases"]:
        annual = case["annual"]
        assert annual.keys() == available.keys()
        assert annual[str(case["reference_year"])] == case["reference"]
        assert set(case["missing"]) == {y for y, codes in annual.items() if codes is None}
        for year, codes in annual.items():
            if codes is not None:
                assert codes and set(codes) <= set(available[year])
        assert case["exact_all"] == all(annual.values())
        assert case["exact_endpoints"] == all(annual[y] for y in ("1388", "1390"))
        if case["reference"] == ["A"]:
            assert case["missing"]["1389"] == "inseparable"
            assert case["exact_endpoints"] == ("A" in case["confirmed_identity"])


@pytest.mark.parametrize(
    ("bundle", "similarity", "limit", "accepted"),
    [
        ("ABC", Fraction(100, 101), Fraction("0.0099"), False),
        ("ABC", Fraction(100, 101), Fraction("0.01"), True),
        ("A", Fraction(3, 5), Fraction("0.01"), False),
        ("A", Fraction(3, 5), Fraction("0.40"), True),
    ],
)
def test_documented_jaccard_examples(bundle, similarity, limit, accepted):
    weights = {"A": 60, "B": 40, "C": 1}
    reference = {"A", "B"}
    common = sum(weights[i] for i in reference.intersection(bundle))
    union = sum(weights[i] for i in reference.union(bundle))
    assert Fraction(common, union) == similarity
    assert (Fraction(union - common, union) <= limit) is accepted


def test_documented_tie_across_tolerances():
    scores = {"A": Fraction(50, 100), "ABC": Fraction(100, 200)}
    assert set(scores.values()) == {Fraction(1, 2)}
    for limit, accepted in [(Fraction("0.40"), False), (Fraction("0.50"), True)]:
        decisions = {bundle: 1 - score <= limit for bundle, score in scores.items()}
        assert decisions == {"A": accepted, "ABC": accepted}


def test_directional_coverage_and_weight_base(cb):
    before = cb.item(1388, "011241")
    after = cb.item(1389, "011241")
    r = cb.compatibility(before, after)
    assert not r.exact and r.weight_year == 1388
    assert r.source_coverage.lower == r.source_coverage.upper == 1
    assert r.target_coverage == r.similarity
    assert r.similarity.lower == r.similarity.upper == pytest.approx(0.94394159676)
    reverse = cb.compatibility(after, before, weight_year=1388)
    assert reverse.source_coverage == r.target_coverage
    assert reverse.target_coverage == r.source_coverage
    assert reverse.similarity == r.similarity
    uncertain = cb.compatibility(after, before)
    assert uncertain.similarity.lower == 0 and uncertain.similarity.upper == 1


def test_full_merge_across_years(cb):
    earlier = [cb.item(1383, code) for code in ("011241", "011242", "011243")]
    later = cb.item(1395, "011241")
    for source, target in [(earlier, later), (later, earlier)]:
        result = cb.compatibility(source, target)
        assert result.exact and result.similarity.lower == 1
        assert [e.year for e in result.changes] == [1384, 1389]


def test_rice_partial_and_whole(cb):
    def rice(year):
        return [cb.item(year, c) for c in ("011114", "011115")]

    a, b = rice(1386), rice(1387)
    result = cb.compatibility(a[1], b[1])
    assert not result.exact and "Partial" in result.reason
    assert result.similarity.lower == 0 and result.similarity.upper == 1
    assert cb.compatibility(a, b).exact
    # Unaffected items still provide a positive lower bound.
    mixed = cb.compatibility([a[1], cb.item(1386, "011111")], [b[1], cb.item(1387, "011111")])
    assert 0 < mixed.similarity.lower < mixed.similarity.upper == 1


def test_selection_validation_and_duplicates(cb):
    category = cb.category(1385, "0811")
    r = cb.compatibility([category, category.items[0]], category.items)
    assert len(r.source) == 4 and r.exact and r.similarity.lower == 1
    with pytest.raises(ValueError, match="exactly one year"):
        cb.compatibility([], category)
    with pytest.raises(ValueError, match="exactly one year"):
        cb.compatibility([category, cb.category(1386, "0811")], category)
    with pytest.raises(ValueError, match="weight_year"):
        cb.compatibility(category, category, weight_year=1384)


def test_unknown_and_boundary(cb):
    r = cb.compatibility(cb.item(1382, "33112"), cb.item(1383, "33112"))
    assert not r.exact and r.similarity is None and "boundary" in r.reason
    postal = cb.compatibility(cb.category(1385, "0811"), cb.category(1386, "0811"))
    assert not postal.exact and postal.relationship == "unknown"
    assert postal.source_coverage == postal.similarity
    assert postal.similarity.lower == pytest.approx(0.9988943013)
    assert postal.similarity.upper == postal.target_coverage.lower == postal.target_coverage.upper == 1
    assert any(e.type == "discontinued" for e in postal.changes)


def test_missing_weights_do_not_erase_scope_evidence(cb, monkeypatch):
    item = cb.item(1388, "011241")
    monkeypatch.delitem(cb._expenditure, (1388, 11241))
    r = cb.compatibility(item, item)
    assert r.exact and r.similarity is None and "Missing" in r.reason
