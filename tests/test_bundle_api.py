"""Discover, inspect and use comparable selections through the public API."""

from fractions import Fraction
from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import Bundle, Codebook
from hiesir_codebook.classifications import Assignment, Category, Classification


@pytest.fixture(scope="module")
def cb():
    return Codebook(Path(__file__).resolve().parents[1] / "output" / "5_results")


def test_hamburger_mapping_uses_requested_years_and_canonical_codes(cb):
    history = cb.item(1395, "011241").history(years=[1389, 1388, 1388])
    (bundle,) = history.bundles
    assert isinstance(bundle, Bundle)
    assert bundle.years == (1388, 1389)
    assert bundle.rank == bundle.similarity == 1
    assert not bundle.added and not bundle.dropped
    assert bundle.codes(1388) == ("011241", "011242", "011243")
    assert bundle.codes(1389) == ("011241",)
    assert list(bundle[1388]) == [cb.item(1388, code) for code in bundle.codes(1388)]
    with pytest.raises(KeyError):
        bundle.codes(1395)
    with pytest.raises(KeyError):
        bundle[1395]
    mapping = bundle.mapping()
    assert mapping.schema == {"year": pl.Int64, "code": pl.String}
    assert mapping.rows() == [
        (1388, "011241"),
        (1388, "011242"),
        (1388, "011243"),
        (1389, "011241"),
    ]
    assert mapping.equals(bundle.items.to_frame().select("year", "code"))


def test_expansion_keeps_intervening_merge_and_original_reference(cb):
    cutlets = cb.item(1388, "011242")
    (bundle,) = cutlets.history([1395]).bundles
    assert bundle.codes(1395) == ("011241",)
    assert [(i.year, i.code) for i in bundle.added] == [(1388, "011241"), (1388, "011243")]
    assert not bundle.dropped
    assert [(c.year, c.type) for c in bundle.changes] == [(1389, "merged")]
    (short,) = cutlets.history([1387, 1388]).bundles
    assert short.codes(1387) == ("011242",) and not short.added


def test_category_drops_discontinued_item_and_empty_search_returns_no_options(cb):
    postal = cb.category(1385, "0811")
    (bundle,) = postal.history([1385, 1386]).bundles
    lost = cb.item(1385, "081114")
    assert list(bundle.dropped) == [lost]
    assert set(bundle[1385]) == set(postal.items) - {lost}
    assert lost.history([1386]).bundles == ()


def test_mixed_change_mapping_includes_expansion_and_omits_discontinued_item(cb):
    lost = cb.item(1385, "081114")
    cutlets = cb.item(1385, "011242")
    (bundle,) = cb.bundles([lost, cutlets], [1385, 1389])
    assert list(bundle.dropped) == [lost]
    assert [i.code for i in bundle.added] == ["011241", "011243"]
    assert set(bundle[1385]) == {cutlets, *bundle.added}
    assert bundle.codes(1389) == ("011241",)
    assert (1385, lost.code) not in bundle.mapping().rows()


def test_registered_category_uses_reference_members_even_without_target_category():
    cb = Codebook(Path(__file__).resolve().parents[1] / "output" / "5_results")
    cb.register(
        Classification(
            "mine",
            1388,
            universe=["011242"],
            categories=[Category("meat", "Meat", "گوشت")],
            assignments=[Assignment("011242", "meat", "full")],
        )
    )
    history = cb.category(1388, "meat", classification="mine").history([1389])
    assert history.missing_years == (1389,)
    assert history.bundles == cb.bundles(cb.item(1388, "011242"), [1389])
    assert history.bundles[0].codes(1389) == ("011241",)


def test_custom_request_preserves_ties_and_unscored_options(cb, monkeypatch):
    request = [cb.item(1388, c) for c in ("011111", "011242")]
    weights = {(1388, 11111): 3, (1388, 11242): 3, (1388, 11241): 1, (1388, 11243): 5}
    monkeypatch.setattr(cb, "_expenditure", weights)
    drop, expand = cb.bundles(iter(request), years=[1389])
    assert drop.rank == expand.rank == 1
    assert drop.similarity == expand.similarity == Fraction(1, 2)
    assert drop.codes(1389) == ("011111",)
    assert expand.codes(1389) == ("011111", "011241")
    del weights[1388, 11243]
    scored, unscored = cb.bundles(request, [1389])
    assert scored == drop and unscored.rank is unscored.similarity is None
    assert unscored.mapping().equals(expand.mapping())


def test_alerts_include_intervening_year_once_and_exclude_outside_years(cb):
    request = [cb.item(1396, c) for c in ("063143", "063147")]
    (bundle,) = cb.bundles(request, [1396, 1398])
    assert [(a.year, a.id) for a in bundle.alerts] == [(1397, "A0001")]
    assert not cb.bundles(request, [1396])[0].alerts


def test_legacy_bundle_needs_an_annual_reference(legacy_release):
    history = Codebook(legacy_release("0.5.0")).bundle_history("B0056")
    with pytest.raises(ValueError, match="annual item or category"):
        _ = history.bundles
