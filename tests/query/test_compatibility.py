"""Public fixed-selection comparisons and conservative bounds."""

from itertools import product
from pathlib import Path
from xml.etree import ElementTree

import pytest

from hiesir_codebook import Codebook
from hiesir_codebook.query.compatibility import Bounds, _metrics


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")


@pytest.mark.parametrize(
    ("left", "right", "relation", "inverse"),
    [
        ("12", "12", "equivalent", "equivalent"),
        ("1", "12", "broadened", "narrowed"),
        ("12", "23", "overlapping", "overlapping"),
        ("1", "2", "disjoint", "disjoint"),
    ],
)
def test_scope(cb, left, right, relation, inverse):
    def pick(digits):
        return [cb.item(1388, "01124" + d) for d in digits]

    a, b = pick(left), pick(right)
    result = cb.compatibility(a, b)
    assert result.relationship == relation
    assert cb.compatibility(b, a).relationship == inverse
    assert result.exact == (relation == "equivalent")


def test_merge_containment_independent_of_weights(cb):
    a, b = cb.item(1388, "011242"), cb.item(1389, "011241")
    for year in (1388, 1389):
        assert cb.compatibility(a, b, weight_year=year).relationship == "broadened"
        assert cb.compatibility(b, a, weight_year=year).relationship == "narrowed"


@pytest.mark.parametrize(
    ("code", "year", "weight", "minimum", "event"),
    [
        ("0811", 1385, 1385, 0.9988943013, "discontinued"),
        ("01116", 1388, 1389, 0.9979025, "introduced"),
    ],
)
def test_local_uncertainty(cb, code, year, weight, minimum, event):
    a, b = cb.category(year, code), cb.category(year + 1, code)
    forward = cb.compatibility(a, b, weight_year=weight)
    backward = cb.compatibility(b, a, weight_year=weight)
    assert forward.relationship == backward.relationship == "unknown"
    assert forward.similarity == backward.similarity
    assert forward.similarity.lower == pytest.approx(minimum)
    assert forward.similarity.upper == 1
    assert forward.source_coverage == backward.target_coverage
    assert forward.target_coverage == backward.source_coverage
    assert forward.diagnostics()["by_type"][event]["share"] == pytest.approx(1 - minimum, abs=1e-6)
    other = cb.compatibility(a, b, weight_year=year if weight != year else year + 1)
    assert other.similarity is None and "no allocation" in other.reason


def test_unlinked_alone_and_reused_code(cb):
    single = cb.compatibility(cb.item(1385, "081114"), cb.category(1386, "0811"))
    assert single.relationship == "unknown" and single.similarity is None
    reused = cb.compatibility(cb.item(1383, "011247"), cb.item(1384, "011247"))
    assert reused.relationship == "unknown" and reused.similarity is None


def test_fixed_reference_across_losses(cb):
    source = [cb.item(1383, c) for c in ("011111", "044211", "081114")]
    targets = [[cb.item(1384, c) for c in ("011111", "081114")], cb.item(1386, "011111")]
    series = cb.compatibility_series(iter(source), targets)
    assert tuple(series) == (1384, 1386)
    assert series[1386] == cb.compatibility(source, targets[-1])
    assert series[1386].similarity.lower < series[1384].similarity.lower
    assert series[1386].diagnostics()["affected_codes"] == ("044211", "081114")
    with pytest.raises(ValueError, match="Multiple"):
        cb.compatibility_series(source, targets * 2)


def test_partial_flow_is_not_a_weight(cb):
    a, b = cb.category(1383, "044 M"), cb.category(1384, "056 M")
    for source, target in [(a, b), (b, a)]:
        result = cb.compatibility(source, target)
        assert result.relationship == "unknown"
        assert result.similarity is None
        assert any(e.type == "regrouped" for e in result.changes)


def test_exposure_and_rendering(cb):
    source = [cb.item(1383, c) for c in ("011241", "011242", "011243")]
    r = cb.compatibility(source, cb.item(1389, "011241"))
    d = r.diagnostics()
    assert (d["source_count"], d["target_count"]) == (3, 1)
    assert d["by_type"]["merged"]["share"] == d["affected_share"] == 1
    assert d["by_type"]["relabeled"]["share"] > 0
    assert d["unchanged_share"] == 0 and len(d["pending_review"]) == 2
    html = r._repr_html_()
    ElementTree.fromstring(html)
    for view in [repr(r), html]:
        for text in ["equivalent", "100.00%", "1383 weights", "011242", "merged", "awaiting human review"]:
            assert text in view


def test_recall_reporting_and_recoding(cb):
    r = cb.compatibility(cb.item(1383, "105112"), cb.item(1384, "105112"))
    assert r.exact and r.diagnostics()["recall_changed"]
    assert "12_months" in str(r)
    alert = cb.compatibility(cb.item(1396, "063147"), cb.item(1398, "063147"))
    assert alert.alerts and "Surgeon fees" in str(alert)
    assert cb.compatibility(cb.item(1383, "011932"), cb.item(1384, "011846")).exact


def test_zero_and_missing_weights(cb, monkeypatch):
    a, b = cb.item(1388, "011241"), cb.item(1389, "011241")
    monkeypatch.setitem(cb._expenditure, (1388, 11241), 0)
    r = cb.compatibility(a, a)
    assert r.exact and r.similarity is None and r.diagnostics()["affected_share"] is None
    monkeypatch.delitem(cb._expenditure, (1388, 11241))
    assert cb.compatibility(a, b).relationship == "broadened"


def test_conservative_bounds_contain_every_feasible_allocation():
    weights = dict(enumerate([1, 2, 4, 8]))

    def mass(s):
        return sum(weights[i] for i in s)

    # Each atom is absent, possible but absent, possible and present, or certain.
    for status in product(range(4), repeat=4):
        lower, actual, upper = ({i for i, s in enumerate(status) if s >= k} for k in (3, 2, 1))
        if not actual:
            continue
        for mask in range(1, 16):
            base = {i for i in weights if mask & (1 << i)}
            common = mass(base & actual)
            bounds = _metrics(base, lower, upper, weights)
            for bound, denominator in zip(
                bounds, [mass(base), mass(actual), mass(base | actual)], strict=True
            ):
                if bound is not None:
                    assert 0 <= bound.lower <= common / denominator <= bound.upper <= 1
            if lower == upper:
                score = common / mass(base | actual)
                assert bounds[-1] == Bounds(score, score)


def test_all_recorded_aggregate_links(cb):
    for event in cb.changes(kind="item", origin="decision"):
        assert cb.compatibility(event.before, event.after).exact, event.id
        assert cb.compatibility(event.after, event.before).exact, event.id
