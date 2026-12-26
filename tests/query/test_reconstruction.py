"""Strict reconstruction of a fixed request, year by year."""

from itertools import combinations
from pathlib import Path

import pytest

from hiesir_codebook import Codebook
from hiesir_codebook.classifications import Assignment, Category, Classification
from hiesir_codebook.query.comparison import Blocker, local_closures, reconstruct


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")


def pick(cb, year, *codes):
    return [cb.item(year, c) for c in codes]


def test_failure_keeps_nearer_years_and_names_the_cause(cb):
    cutlets = cb.item(1388, "011242")
    r = reconstruct(cb, cutlets, [1395, 1383, 1388, 1389])
    assert r.years == (1383, 1388, 1389, 1395)
    assert r.codes(1383) == r.codes(1388) == ("011242",)
    assert not r.available and r.unavailable_years == (1389, 1395)
    (obstacle,) = r.result(1395).obstacles
    assert obstacle.year == 1389 and obstacle.items == (cutlets,)
    assert obstacle.partners == tuple(pick(cb, 1388, "011241", "011243"))
    assert [e.type for e in obstacle.changes] == ["merged"] and not obstacle.blockers
    assert r.result(1389).inseparable == (cb.item(1389, "011241"),)
    with pytest.raises(ValueError, match="No exact selection in 1389"):
        r.codes(1389)
    with pytest.raises(KeyError):
        r.codes(1390)


def test_complete_aggregate_in_both_directions(cb):
    whole = pick(cb, 1388, "011241", "011242", "011243")
    forward = reconstruct(cb, whole, [1389, 1395])
    assert forward.available and forward.codes(1395) == ("011241",)
    backward = reconstruct(cb, cb.item(1395, "011241"), iter([1388, 1389, 1388]))
    assert backward.available and backward[1388] == tuple(whole)


def test_merge_then_split_does_not_restore_identity(cb):
    r = reconstruct(cb, cb.item(1385, "061212"), [1386, 1389])
    assert [a.reason for a in r.annual] == ["inseparable", "unconfirmed"]
    # Omitting the merged year removes its result but not its consequences.
    assert reconstruct(cb, cb.item(1385, "061212"), [1389]).annual == (r.result(1389),)
    whole = pick(cb, 1385, "061211", "061212", "061213")
    assert reconstruct(cb, whole, [1386, 1389]).available
    # Extending the period brings in items outside this request.
    later = reconstruct(cb, whole, range(1385, 1396))
    assert later.unavailable_years == (1395,)
    (obstacle,) = later.result(1395).obstacles
    assert [i.code for i in obstacle.partners] == ["061215", "061216"]


def test_regrouping_is_unconfirmed(cb):
    r = reconstruct(cb, cb.item(1386, "011114"), [1387]).result(1387)
    assert r.reason == "unconfirmed" and not r.inseparable
    assert [i.code for i in r.obstacles[0].partners] == ["011115"]


def test_category_matches_its_items_and_isolates_the_loss(cb):
    postal = cb.category(1385, "0811")
    r = reconstruct(cb, postal, [1384, 1385, 1386])
    assert r == reconstruct(cb, reversed(list(postal.items)), [1384, 1385, 1386])
    assert r.codes(1384) == tuple(i.code for i in postal.items)
    (obstacle,) = r.result(1386).obstacles
    assert obstacle.items == (cb.item(1385, "081114"),)
    assert obstacle.blockers == (Blocker(1386, "discontinued", "081114"),)
    assert r.result(1386).reason == "unconfirmed"


def test_researcher_defined_set():
    cb = Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")
    codes = ["011241", "011242", "011243"]
    cb.register(
        Classification(
            "mine",
            1388,
            universe=codes,
            categories=[Category("meat", "Prepared meat", "گوشت آماده")],
            assignments=[Assignment(c, "meat", "full") for c in codes],
        )
    )
    r = reconstruct(cb, cb.category(1388, "meat", classification="mine"), [1383, 1389])
    assert r.codes(1383) == tuple(codes) and r.codes(1389) == ("011241",)


def test_blocker_behind_a_required_sibling(cb):
    r = reconstruct(cb, cb.item(1383, "053121"), [1385, 1386])
    assert r.codes(1385) == ("053121",)
    (obstacle,) = r.result(1386).obstacles
    assert obstacle.blockers == (Blocker(1384, "introduced", "053124"),)
    assert [i.code for i in obstacle.partners] == ["053122", "053123"]
    assert [e.id for e in obstacle.changes] == ["C0245"]


@pytest.mark.parametrize(
    ("year", "code", "target", "reason", "boundary"),
    [
        (1383, "011247", 1384, "discontinued", 1384),
        (1384, "011247", 1383, "introduced", 1384),
        (1382, "33112", 1383, "classification boundary", 1383),
        (1383, "33112", 1382, "classification boundary", 1383),
    ],
)
def test_no_inferred_crosswalk(cb, year, code, target, reason, boundary):
    r = reconstruct(cb, cb.item(year, code), [year, target])
    assert r.codes(year) == (code,) and r.unavailable_years == (target,)
    ((blocker,),) = (o.blockers for o in r.result(target).obstacles)
    assert (blocker.reason, blocker.year) == (reason, boundary)


@pytest.mark.parametrize(("start", "target"), [(1385, 1387), (1387, 1385)])
def test_gaps(cb, monkeypatch, start, target):
    seed = cb.item(start, "011111")
    sid = seed._row["series_id"]
    rows = cb._index.observations[sid]
    monkeypatch.setitem(cb._index.observations, sid, tuple(r for r in rows if r[0] != 1386))
    r = reconstruct(cb, seed, [start, target])
    assert r.unavailable_years == (target,)
    assert r.result(target).obstacles[0].blockers == (Blocker(1386, "missing observation", "011111"),)
    monkeypatch.setattr(cb._index, "years", tuple(y for y in cb.years if y != 1386))
    r = reconstruct(cb, seed, [target])
    assert r.result(target).obstacles[0].blockers == (Blocker(1386, "missing questionnaire"),)


def test_missing_questionnaire_after_merge_preserves_first_failure(cb, monkeypatch):
    seed = cb.item(1388, "011242")
    before_gap = reconstruct(cb, seed, [1389]).result(1389)
    monkeypatch.setattr(cb._index, "years", tuple(y for y in cb.years if y != 1390))
    r = reconstruct(cb, seed, [1388, 1389, 1391])
    assert r.unavailable_years == (1389, 1391)
    assert r.result(1389) == before_gap
    assert r.result(1391).reason == "unconfirmed"
    assert r.result(1391).obstacles == r.result(1389).obstacles


def test_observation_gap_only_blocks_its_own_component(cb, monkeypatch):
    source = pick(cb, 1388, "011242", "011111")
    observations = cb._index.observations
    sid = source[1]._row["series_id"]
    monkeypatch.setitem(observations, sid, tuple(row for row in observations[sid] if row[0] != 1389))
    result = reconstruct(cb, source, [1390]).result(1390)
    assert result.inseparable == (cb.item(1390, "011241"),)
    assert {b for o in result.obstacles for b in o.blockers} == {
        Blocker(1389, "missing observation", "011111")
    }

    # A gap in the merged series itself invalidates the evidence beyond it.
    merged = cb.item(1389, "011241")._row["series_id"]
    monkeypatch.setitem(observations, merged, tuple(row for row in observations[merged] if row[0] != 1390))
    assert reconstruct(cb, source, [1391]).result(1391).reason == "unconfirmed"


def test_invalid_requests(cb):
    seed = cb.item(1385, "011111")
    with pytest.raises(ValueError, match="at least one"):
        reconstruct(cb, seed, [])
    with pytest.raises(ValueError, match="Unsupported year"):
        reconstruct(cb, seed, [9999])
    with pytest.raises(ValueError, match="exactly one year"):
        reconstruct(cb, [seed, cb.item(1386, "011111")], [1386])


def test_weights_are_unused(cb, monkeypatch):
    monkeypatch.setattr(cb, "_expenditure", None)
    assert reconstruct(cb, cb.item(1395, "011241"), [1383]).available


@pytest.mark.parametrize("reference", [1383, 1390, 1404])
def test_every_category_agrees_with_closures_and_evaluator(cb, reference):
    years = range(1383, 1405)
    for category in cb.categories(reference):
        r = reconstruct(cb, category, years)
        closures = local_closures(cb, category, years).values()
        kept = {i for c in closures if c.available for i in c[reference]}
        assert r.available == (all(c.available for c in closures) and kept == set(r.source))
        # Failures persist outward, so checking both ends of the available run is enough.
        good = [y for y in r.years if r.result(y).available]
        assert good == list(range(good[0], good[-1] + 1)) and reference in good
        for year in {good[0], good[-1]}:
            assert cb.compatibility(r.source, r[year], weight_year=reference).exact


@pytest.mark.parametrize(
    ("family", "years"),
    [
        ("06121", (1385, 1386)),
        ("06121", (1385, 1389)),
        ("01124", (1388, 1389)),
        ("01111", (1386, 1387)),
        ("05312", (1383, 1386)),
        ("08111", (1385, 1386)),
    ],
)
def test_exhaustive_agreement_on_small_requests(cb, family, years):
    """An exact target exists for a request if and only if reconstruction finds it."""

    def subsets(items):
        return [s for n in range(1, len(items) + 1) for s in combinations(items, n)]

    # Unchanged items are interchangeable, so one control stands in for all of them.
    events = cb.changes(years=range(years[0] + 1, years[1] + 1), kind="item")
    touched = {i._row["series_id"] for e in events for i in (*e.before, *e.after)}
    pools = []
    for year in years:
        items = [i for i in cb.items(year) if i.code.startswith(family)]
        changed = [i for i in items if i._row["series_id"] in touched]
        pools.append(changed + [i for i in items if i not in changed][:1])
    assert all(pools) and sum(map(len, pools)) <= 13
    for a, b in (pools, pools[::-1]):
        for source in subsets(a):
            exact = [set(t) for t in subsets(b) if cb.compatibility(source, t).exact]
            result = reconstruct(cb, source, [b[0].year]).annual[0]
            assert set(result.items) <= set(b)
            assert exact == ([set(result.items)] if result.available else [])
