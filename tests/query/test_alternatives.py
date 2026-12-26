"""Alternatives to a request, their ranking and the evidence behind them."""

from fractions import Fraction
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from hiesir_codebook import Codebook
from hiesir_codebook.query import alternatives as module
from hiesir_codebook.query.alternatives import alternatives
from hiesir_codebook.query.comparison import Blocker, reconstruct
from hiesir_codebook.query.compatibility import expenditure


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[2] / "output" / "5_results")


def pick(cb, year, *codes):
    return [cb.item(year, c) for c in codes]


def codes(items):
    return tuple(i.code for i in items)


def weigh(cb, monkeypatch, year, **weights):
    values = {(year, int(k[1:])): v for k, v in weights.items()}
    monkeypatch.setattr(cb, "_expenditure", values)


def test_expand_or_drop_as_documented(cb, monkeypatch):
    # A stays, B (cutlets) merges with C in 1389.
    request = pick(cb, 1388, "011111", "011242")
    weigh(cb, monkeypatch, 1388, _011111=60.0, _011242=40.0, _011241=1.0, _011243=0.0)
    r = alternatives(cb, request, [1389, 1388])
    expand, drop = r.options
    assert r.best == (expand,) and (expand.rank, drop.rank) == (1, 2)
    assert codes(expand.added) == ("011241", "011243") and not expand.dropped
    assert expand.codes(1389) == ("011111", "011241")
    assert expand.similarity == Fraction(100, 101) and expand.coverage == 1
    assert codes(drop.dropped) == ("011242",) and not drop.added
    assert drop.codes(1388) == drop.codes(1389) == ("011111",)
    assert drop.similarity == drop.coverage == Fraction(3, 5)
    assert expand.within(0.01) and not expand.within(0.0099)
    assert drop.within(0.4) and not drop.within(0.39)
    assert [e.type for e in expand.changes] == ["merged"] and not drop.changes
    assert not expand.unchanged and not r.unrecoverable


def test_ties_share_a_rank(cb, monkeypatch):
    request = pick(cb, 1388, "011111", "011242")
    weigh(cb, monkeypatch, 1388, _011111=0.3, _011242=0.3, _011241=0.1, _011243=0.5)
    r = alternatives(cb, request, [1389])
    assert [o.rank for o in r.options] == [1, 1] and r.best == r.options
    assert {o.similarity for o in r.options} == {Fraction(1, 2)}
    assert all(o.within(0.5) and not o.within(0.4) for o in r.options)


def test_corrected_weights_preserve_ties_at_inclusive_limit(cb, monkeypatch):
    tables = SimpleNamespace(
        code_corrections=pl.DataFrame(
            {"year": [1388], "raw_code": ["99999"], "expenditure_code": ["011241"]}
        ),
        code_usage=pl.DataFrame(
            {
                "year": [1388] * 5,
                "raw_code": ["011111", "011242", "011241", "99999", "011243"],
                "expenditure_share": [0.15, 0.15, 0.1, 0.2, 0.0],
            }
        ),
    )
    monkeypatch.setattr(cb, "_expenditure", expenditure(SimpleNamespace(tables=tables)))
    r = alternatives(cb, pick(cb, 1388, "011111", "011242"), [1389])
    assert len(r.best) == 2
    assert all(o.similarity == Fraction(1, 2) and o.within(0.5) for o in r.best)


def test_ranking_compares_adjacent_scores_without_rescanning(cb, monkeypatch):
    # Count comparisons instead of relying on machine-dependent timings.
    class Score(Fraction):
        comparisons = 0

        def __eq__(self, other):
            Score.comparisons += 1
            return super().__eq__(other)

    request = pick(cb, 1383, "011115", "011221", "011243", "011245", "012218", "012217")
    scores = iter(Score(n // 2, 32) for n in range(1, 64))
    monkeypatch.setattr(module, "_score", lambda *_: (next(scores), None))
    options = alternatives(cb, request, [1404]).options
    assert len(options) == 63
    assert [o.rank for o in options] == [1 + 2 * (n // 2) for n in range(63)]
    assert Score.comparisons <= 2 * len(options)


def test_missing_and_zero_weights_leave_options_visible(cb, monkeypatch):
    request = pick(cb, 1388, "011111", "011242")
    weigh(cb, monkeypatch, 1388, _011111=60.0, _011242=40.0, _011241=1.0)
    scored, unscored = alternatives(cb, request, [1389]).options
    assert scored.rank == 1 and codes(scored.dropped) == ("011242",)
    assert unscored.rank is unscored.similarity is unscored.within(0.5) is None
    assert unscored.coverage == 1
    weigh(cb, monkeypatch, 1388, _011111=0.0, _011242=0.0, _011241=0.0, _011243=0.0)
    r = alternatives(cb, request, [1389])
    assert len(r.options) == 2 and not r.best
    assert all(o.similarity is None and o.coverage is None for o in r.options)


def test_exact_request_is_the_only_option(cb):
    whole = pick(cb, 1388, "011241", "011242", "011243")
    (only,) = alternatives(cb, whole, range(1383, 1396)).options
    assert only.unchanged and only.similarity == 1 and only.within(0)
    # The 1395 hamburger item, over nonconsecutive years without its own.
    (only,) = alternatives(cb, cb.item(1395, "011241"), [1388, 1389]).options
    assert only.codes(1388) == codes(whole) and only.codes(1389) == ("011241",)
    with pytest.raises(KeyError):
        only.codes(1395)
    # A shorter period avoids the merge.
    (only,) = alternatives(cb, whole[1], range(1383, 1389)).options
    assert only.unchanged and only.codes(1383) == ("011242",)


def test_exact_request_needs_no_weights(cb, monkeypatch):
    monkeypatch.setattr(cb, "_expenditure", {})
    (only,) = alternatives(cb, cb.item(1395, "011241"), [1383]).options
    assert only.unchanged and only.rank == 1 and only.similarity == only.coverage == 1


def test_only_expansion_is_possible(cb):
    (only,) = alternatives(cb, cb.item(1388, "011242"), [1389]).options
    assert codes(only.added) == ("011241", "011243") and not only.dropped


def test_discontinued_item_can_only_be_dropped(cb):
    r = alternatives(cb, cb.category(1385, "0811"), [1385, 1386])
    (option,) = r.options
    assert codes(option.dropped) == ("081114",)
    assert float(option.similarity) == pytest.approx(0.9989, abs=1e-4)
    (lost,) = r.unrecoverable
    assert codes(lost.items) == ("081114",)
    assert lost.blockers == (Blocker(1386, "discontinued", "081114"),)


def test_no_option_when_nothing_can_be_retained(cb):
    r = alternatives(cb, cb.item(1385, "081114"), [1386])
    assert not r.options and not r.best and codes(r.unrecoverable[0].items) == ("081114",)
    r = alternatives(cb, cb.item(1383, "011111"), [1382])
    assert not r.options
    assert [b.reason for b in r.unrecoverable[0].blockers] == ["classification boundary"]


def test_invalid_requests(cb, monkeypatch):
    seed = cb.item(1388, "011242")
    with pytest.raises(ValueError, match="at least one"):
        alternatives(cb, seed, [])
    (option,) = alternatives(cb, seed, [1389]).options
    for limit in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError, match="Tolerance"):
            option.within(limit)
    monkeypatch.setattr(module, "MAX_CHOICES", 0)
    with pytest.raises(ValueError, match="1 groups"):
        alternatives(cb, seed, [1389])


@pytest.mark.parametrize("reference", [1383, 1390, 1404])
def test_every_category(cb, reference):
    """Each option is itself reconstructible, and exact requests need no alternative."""
    years = range(1383, 1405)
    for category in cb.categories(reference):
        r = alternatives(cb, category, years)
        assert reconstruct(cb, category, years).available == any(o.unchanged for o in r.options)
        assert len({o.items for o in r.options}) == len(r.options)
        lost = {i for u in r.unrecoverable for i in u.items}
        for o in r.options:
            assert set(o.kept) | set(o.dropped) == set(r.source) and lost <= set(o.dropped)
            assert o.kept and not set(o.added) & set(r.source)
        for o in {id(o): o for o in (*r.options[:1], *r.options[-1:])}.values():
            again = reconstruct(cb, o[reference], years)
            assert again.available and all(again[y] == o[y] for y in years)


@pytest.mark.parametrize(
    ("family", "reference", "target"),
    [
        ("06121", 1385, 1386),
        ("06121", 1389, 1385),
        ("06121", 1389, 1395),
        ("01124", 1388, 1389),
        ("01111", 1386, 1387),
        # Blocked, expandable and unchanged items together.
        (("053121", "053122", "053123", "053119", "053128", "053129"), 1383, 1386),
        ("08111", 1385, 1386),
    ],
)
def test_best_options_match_exhaustive_search(cb, monkeypatch, family, reference, target):
    """No comparable subset scores higher, and no tie is missing. Each pool holds every linked item."""

    def subsets(items):
        return [set(s) for n in range(1, len(items) + 1) for s in combinations(items, n)]

    pool = [i for i in cb.items(reference) if i.code.startswith(family)]
    assert len(pool) <= 9
    # Small repeating weights produce ties.
    weights = {i: n % 3 + 1 for n, i in enumerate(pool)}
    everything = {(reference, i.numeric_code): 1.0 for i in cb.items(reference)}
    monkeypatch.setattr(
        cb, "_expenditure", everything | {(reference, i.numeric_code): float(w) for i, w in weights.items()}
    )
    comparable = [s for s in subsets(pool) if reconstruct(cb, s, [target]).available]
    for request in subsets(pool):
        scores = [
            (Fraction(sum(weights[i] for i in s & request), sum(weights[i] for i in s | request)), s)
            for s in comparable
            if s & request
        ]
        top = max((score for score, _ in scores), default=None)
        expected = {frozenset(s) for score, s in scores if score == top}
        best = alternatives(cb, request, [reference, target]).best
        found = {frozenset(o[reference]) for o in best}
        assert found == expected
        assert not best or best[0].similarity == top
