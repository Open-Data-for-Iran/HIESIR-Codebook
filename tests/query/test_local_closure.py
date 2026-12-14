"""Minimal comparability under recorded whole-aggregate decisions."""

from itertools import combinations, product
from pathlib import Path

import pytest

from hiesir_codebook import Codebook
from hiesir_codebook.query.comparison import Blocker, local_closure, local_closures


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")


def test_short_periods_do_not_inherit_later_or_earlier_merges(cb):
    for code in ("061211", "061212", "061213"):
        r = local_closure(cb.item(1385, code), range(1383, 1386))
        assert r.available and not r.changes
        assert all(r.codes(y) == (code,) for y in r.years)
    for code in ("061211", "061212"):
        r = local_closure(cb.item(1389, code), [1389, 1394])
        assert r.codes(1394) == (code,)
    single = local_closure(cb.item(1386, "061211"), [1386])
    assert single.codes(1386) == ("061211",) and not single.changes


def test_merge_split_and_transitive_expansion(cb):
    seed = cb.item(1385, "061212")
    result = local_closure(seed, range(1385, 1396))
    assert result.codes(1385) == ("061211", "061212", "061213", "061215", "061216")
    assert result.codes(1386) == ("061211", "061215", "061216")
    assert result.codes(1389) == ("061211", "061212", "061215", "061216")
    assert result.codes(1395) == ("061211", "061221")
    assert [e.id for e in result.changes] == ["C0098", "C0099", "C0100"]
    for item in result.items:
        assert local_closure(item, result.years) == result
    for year in result.years:
        assert cb.compatibility(result[1385], result[year]).exact


def test_omitted_years_still_constrain_identity(cb):
    result = local_closure(cb.item(1385, "061212"), iter([1389, 1385, 1389]))
    assert result.years == (1385, 1389)
    assert result.codes(1385) == ("061211", "061212", "061213")
    assert result.codes(1389) == ("061211", "061212")
    assert [e.year for e in result.changes] == [1386, 1389]
    assert {i.year for i in result.items} == set(result.years)
    with pytest.raises(KeyError):
        result.codes(1386)


def test_anchor_outside_output_and_history_unchanged(cb):
    item = cb.item(1395, "011241")
    result = local_closure(item, [1388, 1389])
    assert result.codes(1388) == ("011241", "011242", "011243")
    assert result.codes(1389) == ("011241",)
    cutlet = cb.item(1388, "011242")
    assert local_closure(cutlet, [1388, 1389]) == result
    assert {i.code for i in cutlet.history([1388, 1389]).items if i.year == 1388} == {"011242"}
    earlier = local_closure(item, [1388])
    assert earlier.codes(1388) == result.codes(1388)
    assert earlier.changes == result.changes


def test_batch_is_local_and_reuses_components(cb, monkeypatch):
    from hiesir_codebook.query import comparison

    visited = []
    original = comparison._component

    def tracked(book, seed, start, end):
        visited.append(seed)
        return original(book, seed, start, end)

    monkeypatch.setattr(comparison, "_component", tracked)
    monkeypatch.setattr(cb, "_expenditure", None)
    items = [cb.item(1388, c) for c in ("011241", "011242", "011243", "011111")]
    results = local_closures(cb, [*items, items[0]], [1388, 1389])
    assert len(visited) == 2 and len(results) == 4
    assert results[items[0]] is results[items[1]] is results[items[2]]
    assert set(results[items[0]].items).isdisjoint(results[items[3]].items)


def test_selection_with_blocked_components(cb):
    results = local_closures(cb, cb.category(1385, "0811"), [1385, 1386])
    assert len(results) == 4
    assert sum(r.available for r in results.values()) == 3
    postcard = results[cb.item(1385, "081114")]
    assert postcard.blockers == (Blocker(1386, "discontinued", "081114"),)
    assert not postcard.items
    with pytest.raises(ValueError, match="No exact bundle"):
        postcard.codes(1386)


@pytest.mark.parametrize(
    ("year", "code", "target", "reason", "boundary"),
    [
        (1383, "011247", 1384, "discontinued", 1384),
        (1384, "011247", 1383, "introduced", 1384),
        (1389, "011166", 1388, "introduced", 1389),
        (1382, "33112", 1383, "classification boundary", 1383),
        (1383, "33112", 1382, "classification boundary", 1383),
    ],
)
def test_no_inferred_crosswalk(cb, year, code, target, reason, boundary):
    r = local_closure(cb.item(year, code), [target])
    assert not r.available and not r.items
    assert (r.blockers[0].reason, r.blockers[0].year) == (reason, boundary)


def test_blocker_reached_through_a_required_sibling(cb):
    item = cb.item(1383, "053121")
    r = local_closure(item, [1383, 1386])
    assert r.blockers == (Blocker(1384, "introduced", "053124"),)
    assert [e.id for e in r.changes] == ["C0245"]
    assert local_closure(cb.item(1386, "053121"), [1383, 1386]) == r
    assert local_closure(item, [1383, 1385]).available


def test_gaps_in_omitted_years_and_invalid_requests(cb, monkeypatch):
    seed = cb.item(1385, "011111")
    with pytest.raises(ValueError, match="at least one"):
        local_closure(seed, [])
    with pytest.raises(ValueError, match="Unsupported year"):
        local_closure(seed, [9999])
    sid = seed._row["series_id"]
    observations = cb._index.observations
    monkeypatch.setitem(observations, sid, tuple(r for r in observations[sid] if r[0] != 1386))
    assert local_closure(seed, [1387]).blockers == (Blocker(1386, "missing observation", "011111"),)
    monkeypatch.setattr(cb._index, "years", tuple(y for y in cb.years if y != 1386))
    assert local_closure(seed, [1387]).blockers == (Blocker(1386, "missing questionnaire"),)


def test_exhaustive_minimality_for_small_real_selections(cb):
    # Enumerate every nonempty subset on both sides, including an unrelated
    # item. Compare with the independently implemented fixed-pair evaluator.
    for change in ("C0013", "C0099", "C0001"):
        e = cb.change(change)

        def subsets(items):
            return [s for n in range(1, len(items) + 1) for s in combinations(items, n)]

        left = (*e.before, cb.item(e.year - 1, "011111"))
        right = (*e.after, cb.item(e.year, "011111"))
        valid = [
            set(a + b) for a, b in product(subsets(left), subsets(right)) if cb.compatibility(a, b).exact
        ]
        for seed in (*left, *right):
            result = local_closure(seed, [e.year - 1, e.year])
            assert set(result.items) in valid
            assert all(set(result.items) <= candidate for candidate in valid if seed in candidate)
